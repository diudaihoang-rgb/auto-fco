"""Validate optional settings in persisted upgrade profiles."""

DESTINATION_LEVELS = range(2, 14)
MAX_MATERIALS = 5
DEFAULT_MATERIAL_COUNT = 5
MIN_OVR = 1
MAX_OVR = 199
DEFAULT_MIN_OVR = 55
DEFAULT_MAX_OVR = 130


def read_options(profile):
    saved = profile.get("options", {})
    if not isinstance(saved, dict):
        raise ValueError("Cài đặt trong hồ sơ không đúng định dạng.")

    flags = {}
    for key in ("enforce_material_counts", "enforce_ovr", "beep_on_result", "save_result_images"):
        value = saved.get(key, False)
        if type(value) is not bool:
            raise ValueError("Các công tắc trong hồ sơ phải có giá trị bật hoặc tắt.")
        flags[key] = value

    saved_counts = saved.get("material_counts", {})
    if not isinstance(saved_counts, dict):
        raise ValueError("Bảng số phôi trong hồ sơ không đúng định dạng.")
    saved_ranges = saved.get("material_ovr", {})
    if not isinstance(saved_ranges, dict):
        raise ValueError("Bảng OVR trong hồ sơ không đúng định dạng.")

    counts = {}
    ranges = {}
    for level in DESTINATION_LEVELS:
        count = saved_counts.get(str(level), DEFAULT_MATERIAL_COUNT)
        if type(count) is not int or not 1 <= count <= MAX_MATERIALS:
            raise ValueError(f"Số phôi cho thẻ đích +{level} phải từ 1 đến {MAX_MATERIALS}.")
        counts[str(level)] = count
        bounds = saved_ranges.get(str(level), {})
        if not isinstance(bounds, dict):
            raise ValueError(f"Khoảng OVR cho thẻ đích +{level} không hợp lệ.")
        minimum = bounds.get("min", DEFAULT_MIN_OVR)
        maximum = bounds.get("max", DEFAULT_MAX_OVR)
        if type(minimum) is not int or type(maximum) is not int or not MIN_OVR <= minimum <= maximum <= MAX_OVR:
            raise ValueError(f"Khoảng OVR cho thẻ đích +{level} phải tăng dần trong khoảng {MIN_OVR}–{MAX_OVR}.")
        ranges[str(level)] = {"min": minimum, "max": maximum}
    return {**flags, "material_counts": counts, "material_ovr": ranges}
