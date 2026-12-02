"""Screen matching and foreground-only input for the Windows utility."""

import base64
import binascii
import ctypes
from contextlib import contextmanager
from ctypes import wintypes
from dataclasses import dataclass
from datetime import datetime
from io import BytesIO
from math import sqrt
import os
from pathlib import Path
import sys
from time import monotonic

from PIL import Image, ImageChops, ImageGrab

from options import read_options
from ovr import OvrReader, valid_ovr_box

MATCH_ERROR = 13
STEP_TIMEOUT = 15.0
RESULT_TIMEOUT = 25.0
POLL_INTERVAL = 0.22


class UserStopped(RuntimeError):
    pass


@dataclass(frozen=True)
class Window:
    handle: int
    title: str
    area: tuple[int, int, int, int]

    @property
    def profile(self):
        left, top, right, bottom = self.area
        return {"title": self.title, "size": [right - left, bottom - top]}


class MouseInput(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class Input(ctypes.Structure):
    # MouseInput is the largest member of the Win32 INPUT union.
    _fields_ = [("type", wintypes.DWORD), ("mouse", MouseInput)]


class WindowsScreen:
    def __init__(self):
        if sys.platform != "win32":
            raise RuntimeError("Cần mở công cụ trên Windows để chụp màn hình hoặc chạy tự động.")
        self.api = ctypes.WinDLL("user32", use_last_error=True)
        self._declare("GetForegroundWindow", [], wintypes.HWND)
        self._declare("GetWindowTextLengthW", [wintypes.HWND], ctypes.c_int)
        self._declare("GetWindowTextW", [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int], ctypes.c_int)
        self._declare("GetClientRect", [wintypes.HWND, ctypes.POINTER(wintypes.RECT)], wintypes.BOOL)
        self._declare("ClientToScreen", [wintypes.HWND, ctypes.POINTER(wintypes.POINT)], wintypes.BOOL)
        self._declare("GetAsyncKeyState", [ctypes.c_int], ctypes.c_short)
        self._declare("SetCursorPos", [ctypes.c_int, ctypes.c_int], wintypes.BOOL)
        self._declare("WindowFromPoint", [wintypes.POINT], wintypes.HWND)
        self._declare("GetAncestor", [wintypes.HWND, wintypes.UINT], wintypes.HWND)
        self._declare("SendInput", [wintypes.UINT, ctypes.POINTER(Input), ctypes.c_int], wintypes.UINT)

    def _declare(self, name, argument_types, result_type):
        function = getattr(self.api, name)
        function.argtypes = argument_types
        function.restype = result_type

    def foreground(self):
        handle = self.api.GetForegroundWindow()
        if not handle:
            raise RuntimeError("Không tìm thấy cửa sổ đang hoạt động.")
        length = self.api.GetWindowTextLengthW(handle)
        title = ctypes.create_unicode_buffer(length + 1)
        self.api.GetWindowTextW(handle, title, length + 1)
        bounds, origin = wintypes.RECT(), wintypes.POINT()
        if not self.api.GetClientRect(handle, ctypes.byref(bounds)):
            raise RuntimeError("Không đo được vùng hiển thị của cửa sổ.")
        if not self.api.ClientToScreen(handle, ctypes.byref(origin)):
            raise RuntimeError("Không xác định được vị trí cửa sổ.")
        if not title.value or bounds.right <= 0 or bounds.bottom <= 0:
            raise RuntimeError("Hãy đưa cửa sổ game lên trước khi hết đếm ngược.")
        area = (origin.x, origin.y, origin.x + bounds.right, origin.y + bounds.bottom)
        return Window(handle, title.value, area)

    def snapshot(self, window):
        image = ImageGrab.grab(bbox=window.area, all_screens=True).convert("RGB")
        self.require_window(window)
        return image

    def require_window(self, expected):
        if self.foreground() != expected:
            raise RuntimeError("Cửa sổ game mất tiêu điểm hoặc thay đổi vị trí/kích thước.")

    def stop_requested(self):
        return bool(self.api.GetAsyncKeyState(0x77) & 0x8001)  # F8

    def click(self, window, point):
        left, top, _, _ = window.area
        self.require_window(window)
        position = wintypes.POINT(left + point[0], top + point[1])
        if not self.api.SetCursorPos(position.x, position.y):
            raise RuntimeError("Windows không cho di chuyển con trỏ đến vị trí đã lưu.")
        self.require_window(window)
        clicked_window = self.api.WindowFromPoint(position)
        if not clicked_window or self.api.GetAncestor(clicked_window, 2) != window.handle:
            raise RuntimeError("Vị trí bấm đang bị cửa sổ khác che.")
        if self.stop_requested():
            raise UserStopped("Đã dừng bằng F8.")
        events = (Input * 2)(
            Input(0, MouseInput(0, 0, 0, 0x0002, 0, 0)),
            Input(0, MouseInput(0, 0, 0, 0x0004, 0, 0)),
        )
        sent = self.api.SendInput(len(events), events, ctypes.sizeof(Input))
        if sent != len(events):
            if sent == 1:
                release = Input(0, MouseInput(0, 0, 0, 0x0004, 0, 0))
                self.api.SendInput(1, ctypes.byref(release), ctypes.sizeof(Input))
            raise RuntimeError("Windows không gửi được thao tác bấm chuột.")


def enable_dpi_awareness():
    """Call before creating any top-level Tk windows."""
    if sys.platform == "win32":
        api = ctypes.WinDLL("user32", use_last_error=True)
        try:
            set_awareness = api.SetProcessDpiAwarenessContext
            set_awareness.argtypes = [ctypes.c_void_p]
            set_awareness.restype = wintypes.BOOL
            if set_awareness(ctypes.c_void_p(-4)):
                return
        except AttributeError:
            pass
        api.SetProcessDPIAware()


@contextmanager
def single_instance():
    if sys.platform != "win32":
        yield True
        return
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    kernel.CreateMutexW.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    handle = kernel.CreateMutexW(None, False, r"Local\CodexFCUpgradeWindow")
    if not handle:
        raise RuntimeError("Windows không kiểm tra được công cụ đã mở hay chưa.")
    try:
        yield ctypes.get_last_error() != 183  # ERROR_ALREADY_EXISTS
    finally:
        kernel.CloseHandle(handle)


def capture_window():
    screen = WindowsScreen()
    window = screen.foreground()
    return window.profile, screen.snapshot(window)


def pair(value):
    return isinstance(value, (list, tuple)) and len(value) == 2 and all(type(n) is int for n in value)


def valid_box(box, size):
    if not isinstance(box, (list, tuple)) or len(box) != 4 or any(type(n) is not int for n in box):
        return False
    x, y, width, height = box
    return (
        x >= 0
        and y >= 0
        and 12 <= width <= 600
        and 10 <= height <= 600
        and x + width <= size[0]
        and y + height <= size[1]
    )


def crop(image, box):
    x, y, width, height = box
    return image.crop((x, y, x + width, y + height))


def make_guard(image, box):
    if not valid_box(box, image.size):
        raise ValueError("Vùng nhận diện phải nằm trong cửa sổ và có kích thước từ 12×10 đến 600×600 px.")
    data = BytesIO()
    crop(image, box).convert("RGB").save(data, format="PNG")
    return {"box": list(box), "png": base64.b64encode(data.getvalue()).decode("ascii")}


@dataclass(frozen=True)
class Guard:
    box: tuple[int, int, int, int]
    image: Image.Image

    def error(self, frame):
        return self.distance(crop(frame, self.box))

    def distance(self, image):
        comparison = ImageChops.difference(self.image, image)
        histogram = comparison.histogram()
        squared = sum((value % 256) ** 2 * count for value, count in enumerate(histogram))
        return sqrt(squared / (3 * self.image.width * self.image.height))

    def matches(self, frame):
        return self.error(frame) <= MATCH_ERROR


@dataclass(frozen=True)
class Action:
    guard: Guard
    point: tuple[int, int] | None = None
    label: str = ""
    uses_material: bool = False
    ovr_box: tuple[int, int, int, int] | None = None


@dataclass(frozen=True)
class Level:
    steps: tuple[Action, ...]
    success: Action
    failure: Action
    success_jump: Action | None


def decode_guard(raw, size, name):
    if not isinstance(raw, dict) or not valid_box(raw.get("box"), size):
        raise RuntimeError(f"{name}: vùng nhận diện bị thiếu hoặc không hợp lệ.")
    encoded = raw.get("png")
    if not isinstance(encoded, str) or len(encoded) > 1_600_000:
        raise RuntimeError(f"{name}: ảnh nhận diện bị thiếu hoặc quá lớn.")
    box = tuple(raw["box"])
    try:
        data = base64.b64decode(encoded, validate=True)
        with Image.open(BytesIO(data), formats=["PNG"]) as image:
            if image.size != box[2:]:
                raise ValueError
            reference = image.convert("RGB")
    except (binascii.Error, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise RuntimeError(f"{name}: ảnh nhận diện không hợp lệ.") from exc
    if max(high - low for low, high in reference.getextrema()) < 20:
        raise RuntimeError(f"{name}: vùng nhận diện quá đồng màu. Hãy chọn vùng có chữ hoặc biểu tượng.")
    return Guard(box, reference)


def decode_action(raw, size, name, required_point=False):
    if not isinstance(raw, dict):
        raise RuntimeError(f"Chưa ghi mẫu {name}.")
    point = raw.get("point")
    if point is not None or required_point:
        if not pair(point) or not (0 <= point[0] < size[0] and 0 <= point[1] < size[1]):
            raise RuntimeError(f"{name}: chưa chọn vị trí bấm hợp lệ.")
        point = tuple(point)
    label = raw.get("label")
    uses_material = raw.get("uses_material", False)
    if type(uses_material) is not bool:
        raise RuntimeError(f"Dấu bước chọn phôi trong «{name}» không hợp lệ.")
    ovr_box = raw.get("ovr_box")
    if ovr_box is not None and not valid_ovr_box(ovr_box, size):
        raise RuntimeError(f"Vùng OVR trong «{name}» không hợp lệ.")
    return Action(
        decode_guard(raw.get("guard"), size, name),
        point,
        label.strip() if isinstance(label, str) else "",
        uses_material,
        tuple(ovr_box) if ovr_box is not None else None,
    )


def profile_window(profile):
    window = profile.get("window") if isinstance(profile, dict) else None
    if not isinstance(window, dict) or not isinstance(window.get("title"), str) or not window["title"]:
        raise RuntimeError("Hãy chụp cửa sổ game để tạo hồ sơ trước.")
    size = window.get("size")
    if not pair(size) or not all(1 <= length <= 16384 for length in size):
        raise RuntimeError("Kích thước cửa sổ trong hồ sơ không hợp lệ.")
    return {"title": window["title"], "size": list(size)}


def raw_level(profile, number):
    levels = profile.get("levels")
    raw = levels.get(str(number)) if isinstance(levels, dict) else None
    if not isinstance(raw, dict) or not isinstance(raw.get("steps"), list) or not raw["steps"]:
        raise RuntimeError(f"Chưa ghi các bước từ thẻ +{number}.")
    if len(raw["steps"]) > 40:
        raise RuntimeError(f"Cấp +{number}: mỗi cấp hỗ trợ tối đa 40 bước.")
    return raw


def validate_profile(profile, start, target):
    if type(start) is not int or type(target) is not int or not 1 <= start < target <= 13:
        raise RuntimeError("Chọn cấp bắt đầu nhỏ hơn cấp đích, trong khoảng +1 đến +13.")
    window = profile_window(profile)
    options = read_options(profile)
    size = window["size"]
    levels = {}
    for number in range(start, target):
        raw = raw_level(profile, number)
        steps = tuple(
            decode_action(step, size, f"+{number} bước {index}", required_point=True)
            for index, step in enumerate(raw["steps"], 1)
        )
        if options["enforce_material_counts"]:
            destination = number + 1
            expected_count = options["material_counts"][str(destination)]
            actual_count = sum(step.uses_material for step in steps)
            if actual_count != expected_count:
                raise RuntimeError(
                    f"+{number} lên +{destination} có {actual_count} bước chọn phôi. "
                    f"Hồ sơ yêu cầu đủ {expected_count} bước."
                )
        if options["enforce_ovr"]:
            materials = [step for step in steps if step.uses_material]
            if not materials or any(step.ovr_box is None for step in materials):
                raise RuntimeError(f"Cấp +{number} cần đánh dấu bước chọn phôi và khoanh vùng OVR cho từng bước đó.")
        success = decode_action(raw.get("success"), size, f"thành công +{number + 1}")
        failure = decode_action(raw.get("failure"), size, f"thất bại ở +{number}")
        jump = None
        if number <= 11 and raw.get("success_jump") is not None:
            jump = decode_action(raw["success_jump"], size, f"thành công +{number + 2}")
        guards = [success.guard, failure.guard]
        if jump:
            guards.append(jump.guard)
        for index, guard in enumerate(guards):
            for other in guards[index + 1:]:
                if guard.box == other.box and guard.distance(other.image) <= 2 * MATCH_ERROR:
                    raise RuntimeError(
                        f"+{number}: hai ảnh kết quả quá giống nhau. Chọn phần chữ hoặc cấp thẻ khác nhau."
                    )
        levels[number] = Level(steps, success, failure, jump)
    return window, levels


def match_window(screen, expected):
    window = screen.foreground()
    if window.profile != expected:
        raise RuntimeError(
            f"Cửa sổ phải là «{expected['title']}» với kích thước "
            f"{expected['size'][0]}×{expected['size'][1]} như lúc ghi mẫu."
        )
    return window


def abort_if_stopped(screen, stop_event):
    if stop_event.is_set() or screen.stop_requested():
        raise UserStopped("Đã dừng.")


def wait_for_action(screen, window, choices, duration, stop_event, timeout_message):
    deadline = monotonic() + duration
    previous = None
    while monotonic() <= deadline:
        abort_if_stopped(screen, stop_event)
        screen.require_window(window)
        frame = screen.snapshot(window)
        matches = [(name, action) for name, action in choices if action.guard.matches(frame)]
        if len(matches) > 1:
            raise RuntimeError("Hai mẫu kết quả cùng khớp. Hãy ghi lại vùng kết quả rõ hơn.")
        if matches:
            name, action = matches[0]
            if previous == name:
                return name, action, frame
            previous = name
        else:
            previous = None
        stop_event.wait(POLL_INTERVAL)
    raise RuntimeError(timeout_message)


def click_after_check(screen, window, action, stop_event, other_choices=(), *, ovr=None, on_status=None):
    abort_if_stopped(screen, stop_event)
    screen.require_window(window)
    frame = screen.snapshot(window)
    if not action.guard.matches(frame) or any(other.guard.matches(frame) for _, other in other_choices):
        raise RuntimeError("Màn hình đã đổi trước khi bấm. Đã dừng.")
    if ovr is not None:
        reader, bounds = ovr
        number_image = crop(frame, action.ovr_box)
        value = reader.read(number_image)
        minimum, maximum = bounds["min"], bounds["max"]
        if not minimum <= value <= maximum:
            raise RuntimeError(f"OVR {value} nằm ngoài khoảng {minimum}–{maximum}. Đã dừng trước khi chọn phôi.")
        abort_if_stopped(screen, stop_event)
        current = screen.snapshot(window)
        if not action.guard.matches(current) or crop(current, action.ovr_box).tobytes() != number_image.tobytes():
            raise RuntimeError("Màn hình hoặc số OVR đã đổi trong lúc đọc. Đã dừng trước khi chọn phôi.")
        if on_status is not None:
            on_status(f"OVR {value} nằm trong khoảng {minimum}–{maximum}.")
    abort_if_stopped(screen, stop_event)
    screen.click(window, action.point)


def check_first_step(profile, start, stop_event, on_status):
    if type(start) is not int or not 1 <= start <= 12:
        raise RuntimeError("Chọn cấp bắt đầu từ +1 đến +12 để kiểm tra.")
    expected = profile_window(profile)
    raw = raw_level(profile, start)
    first = decode_action(raw["steps"][0], expected["size"], f"+{start} bước 1", required_point=True)
    screen = WindowsScreen()
    window = match_window(screen, expected)
    wait_for_action(
        screen, window, [(0, first)], STEP_TIMEOUT, stop_event,
        f"Không nhận diện được bước đầu của thẻ +{start}.",
    )
    on_status(f"Đã nhận diện bước đầu của thẻ +{start}. Chế độ kiểm tra chưa gửi thao tác bấm.")


def report_result(options, frame, current, result, on_status):
    if options["save_result_images"]:
        try:
            local_data = os.environ.get("LOCALAPPDATA")
            if not local_data:
                raise OSError("Thiếu thư mục LOCALAPPDATA của Windows.")
            directory = Path(local_data) / "FCUpgrade" / "results"
            directory.mkdir(parents=True, exist_ok=True)
            timestamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
            outcome = "that-bai" if result == "failure" else f"len-{result}"
            path = directory / f"{timestamp}-tu-{current}-{outcome}.png"
            frame.save(path, format="PNG")
            on_status(f"Đã lưu ảnh tại {path}")
        except OSError as error:
            on_status(f"Không lưu được ảnh. {error}")

    if options["beep_on_result"]:
        try:
            import winsound

            sound = "SystemExclamation" if result == "failure" else "SystemAsterisk"
            winsound.PlaySound(sound, winsound.SND_ALIAS | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        except (ImportError, RuntimeError):
            on_status("Windows không phát được âm báo.")


def run_profile(profile, start, target, max_attempts, stop_event, on_status):
    if type(max_attempts) is not int or not 1 <= max_attempts <= 12:
        raise RuntimeError("Số lần thử phải từ 1 đến 12.")
    expected, levels = validate_profile(profile, start, target)
    options = read_options(profile)
    ovr_reader = OvrReader() if options["enforce_ovr"] else None
    screen = WindowsScreen()
    window = match_window(screen, expected)
    current = start
    for attempt in range(1, max_attempts + 1):
        level = levels[current]
        on_status(f"Lượt {attempt}/{max_attempts} · Thẻ +{current}")
        for index, step in enumerate(level.steps, 1):
            name = step.label or f"Bước {index}"
            on_status(f"Đang chờ nhận diện · {name}")
            wait_for_action(
                screen, window, [(index, step)], STEP_TIMEOUT, stop_event,
                f"+{current} · Không nhận diện được «{name}». Kiểm tra lại màn hình và hồ sơ.",
            )
            ovr = None
            if step.uses_material and ovr_reader is not None:
                ovr = (ovr_reader, options["material_ovr"][str(current + 1)])
            click_after_check(screen, window, step, stop_event, ovr=ovr, on_status=on_status)

        results = [(current + 1, level.success), ("failure", level.failure)]
        if level.success_jump:
            results.append((current + 2, level.success_jump))
        on_status("Đã gửi lượt nâng cấp. Đang chờ kết quả.")
        result, action, frame = wait_for_action(
            screen, window, results, RESULT_TIMEOUT, stop_event,
            "Chưa xác định được kết quả. Hãy kiểm tra cấp thẻ trong game trước khi chạy lại.",
        )
        report_result(options, frame, current, result, on_status)
        if result == "failure":
            raise RuntimeError("Nâng cấp thất bại. Hãy kiểm tra cấp thẻ trong game trước khi chạy lại.")
        current = result
        on_status(f"Đã nhận diện thẻ +{current}.")
        if current >= target:
            if current > target:
                on_status(f"Game tăng hai cấp, vượt mục tiêu +{target}.")
            return
        if attempt == max_attempts:
            break
        if action.point is not None:
            other_results = [(name, other) for name, other in results if name != result]
            click_after_check(screen, window, action, stop_event, other_results)
    on_status(f"Đã hết số lần thử. Cấp cuối cùng nhận diện được là +{current}.")
