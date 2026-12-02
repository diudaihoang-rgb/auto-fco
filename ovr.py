"""Read the numeric OVR label from a calibrated FC Online crop."""

import csv
from io import BytesIO
import os
from pathlib import Path
import re
import shutil
import subprocess

from PIL import Image, ImageOps

from options import MAX_OVR, MIN_OVR

MIN_CONFIDENCE = 70


def valid_ovr_box(box, size):
    if not isinstance(box, (list, tuple)) or len(box) != 4 or any(type(value) is not int for value in box):
        return False
    x, y, width, height = box
    return (
        x >= 0 and y >= 0
        and 6 <= width <= 160 and 6 <= height <= 90
        and x + width <= size[0] and y + height <= size[1]
    )


def ovr_from_tsv(payload):
    words = [row for row in csv.DictReader(payload.splitlines(), delimiter="\t") if (row.get("text") or "").strip()]
    if len(words) != 1:
        return None
    word = words[0]
    label = word["text"].strip()
    if not re.fullmatch(r"[1-9][0-9]{0,2}", label):
        return None
    try:
        confidence = float(word.get("conf", ""))
    except (TypeError, ValueError):
        return None
    value = int(label)
    if MIN_CONFIDENCE <= confidence <= 100 and MIN_OVR <= value <= MAX_OVR:
        return value
    return None


def tesseract_path():
    executable = shutil.which("tesseract")
    if executable:
        return executable
    for variable in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        directory = os.environ.get(variable)
        if directory:
            candidates = [Path(directory) / "Tesseract-OCR" / "tesseract.exe"]
            if variable == "LOCALAPPDATA":
                candidates.append(Path(directory) / "Programs" / "Tesseract-OCR" / "tesseract.exe")
            for candidate in candidates:
                if candidate.is_file():
                    return str(candidate)
    raise RuntimeError("Cần cài Tesseract OCR kèm dữ liệu tiếng Anh để đọc OVR.")


class OvrReader:
    def __init__(self):
        self.executable = tesseract_path()

    def _recognize(self, image):
        buffer = BytesIO()
        ImageOps.expand(image, border=20, fill=255).save(buffer, format="PNG")
        environment = os.environ.copy()
        environment.setdefault("OMP_THREAD_LIMIT", "1")
        try:
            result = subprocess.run(
                [
                    self.executable, "stdin", "stdout", "-l", "eng", "--psm", "7",
                    "-c", "tessedit_char_whitelist=0123456789", "tsv",
                ],
                input=buffer.getvalue(),
                capture_output=True,
                check=True,
                timeout=4,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                env=environment,
            )
        except (OSError, subprocess.SubprocessError) as error:
            raise RuntimeError("Tesseract không đọc được ảnh OVR. Kiểm tra cài đặt và dữ liệu tiếng Anh.") from error
        return ovr_from_tsv(result.stdout.decode("utf-8", errors="replace"))

    def read(self, image):
        normalized = ImageOps.autocontrast(ImageOps.grayscale(image), cutoff=1)
        scale = max(1, min(10, round(96 / image.height)))
        scaled = normalized.resize((image.width * scale, image.height * scale), Image.Resampling.LANCZOS)
        grayscale = self._recognize(ImageOps.invert(scaled))
        if grayscale is None:
            raise RuntimeError("Không đọc chắc chắn được OVR. Hãy khoanh đúng phần chữ số trong cột OVR.")
        threshold = self._recognize(scaled.point(lambda pixel: 0 if pixel >= 110 else 255))
        if grayscale != threshold:
            raise RuntimeError("Hai lần đọc OVR cho kết quả khác nhau. Hãy khoanh lại phần chữ số.")
        return grayscale
