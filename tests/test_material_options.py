import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from PIL import Image, ImageDraw

import core
from ovr import ovr_from_tsv

WINDOW = core.Window(1, "FC test", (0, 0, 100, 80))
BOX = (10, 10, 40, 24)


def result_frame(color):
    image = Image.new("RGB", WINDOW.profile["size"])
    ImageDraw.Draw(image).rectangle((10, 10, 29, 33), fill=color)
    return image


BEFORE = result_frame("white")
SUCCESS = result_frame("green")
FAILURE = result_frame("red")


def make_profile():
    return {
        "window": WINDOW.profile,
        "levels": {
            "6": {
                "steps": [
                    {
                        "guard": core.make_guard(BEFORE, BOX),
                        "point": [20, 20],
                        "uses_material": True,
                    },
                    {"guard": core.make_guard(BEFORE, BOX), "point": [80, 20]},
                ],
                "success": {"guard": core.make_guard(SUCCESS, BOX)},
                "failure": {"guard": core.make_guard(FAILURE, BOX)},
            }
        },
    }


def make_ovr_profile():
    profile = make_profile()
    profile["levels"]["6"]["steps"][0]["ovr_box"] = [45, 55, 16, 12]
    profile["options"] = {
        "enforce_ovr": True,
        "material_ovr": {"7": {"min": 55, "max": 80}},
    }
    return profile


class MaterialOptionsTests(unittest.TestCase):
    def test_existing_profile_needs_no_options_or_step_labels(self):
        profile = make_profile()
        del profile["levels"]["6"]["steps"][0]["uses_material"]
        _, levels = core.validate_profile(profile, 6, 7)
        self.assertFalse(levels[6].steps[0].uses_material)

    def test_material_count_is_keyed_by_destination(self):
        profile = make_profile()
        profile["options"] = {"enforce_material_counts": True, "material_counts": {"6": 5, "7": 1}}
        _, levels = core.validate_profile(profile, 6, 7)
        self.assertTrue(levels[6].steps[0].uses_material)

    def test_wrong_count_stops_before_screen_input(self):
        profile = make_profile()
        profile["options"] = {"enforce_material_counts": True, "material_counts": {"7": 2}}
        with patch.object(core, "WindowsScreen") as screen:
            with self.assertRaisesRegex(RuntimeError, r"\+6 lên \+7"):
                core.run_profile(profile, 6, 7, 1, Event(), Mock())
            screen.assert_not_called()

    def test_invalid_count_is_rejected(self):
        profile = make_profile()
        profile["options"] = {"material_counts": {"7": 6}}
        with self.assertRaisesRegex(ValueError, r"\+7"):
            core.validate_profile(profile, 6, 7)

    def test_ovr_range_requires_calibration_for_each_material_step(self):
        profile = make_ovr_profile()
        del profile["levels"]["6"]["steps"][0]["ovr_box"]
        with self.assertRaisesRegex(RuntimeError, "khoanh vùng OVR"):
            core.validate_profile(profile, 6, 7)

    def test_ovr_rejects_uncertain_or_multiple_numbers(self):
        self.assertEqual(ovr_from_tsv("conf\ttext\n95\t73"), 73)
        self.assertIsNone(ovr_from_tsv("conf\ttext\n50\t73"))
        self.assertIsNone(ovr_from_tsv("conf\ttext\n95\t73\n90\t68"))

    def test_out_of_range_ovr_stops_before_click(self):
        screen = Mock()
        screen.foreground.return_value = WINDOW
        screen.stop_requested.return_value = False
        screen.snapshot.return_value = BEFORE
        with (
            patch.object(core, "WindowsScreen", return_value=screen),
            patch.object(core, "OvrReader") as reader,
            patch.object(core, "POLL_INTERVAL", 0),
        ):
            reader.return_value.read.return_value = 81
            with self.assertRaisesRegex(RuntimeError, "OVR 81 nằm ngoài khoảng"):
                core.run_profile(make_ovr_profile(), 6, 7, 1, Event(), Mock())
        screen.click.assert_not_called()

    def test_valid_ovr_clicks_material_and_submits_upgrade(self):
        screen = Mock()
        screen.foreground.return_value = WINDOW
        screen.stop_requested.return_value = False
        screen.snapshot.side_effect = [BEFORE] * 7 + [SUCCESS] * 2
        with (
            patch.object(core, "WindowsScreen", return_value=screen),
            patch.object(core, "OvrReader") as reader,
            patch.object(core, "POLL_INTERVAL", 0),
        ):
            reader.return_value.read.return_value = 73
            core.run_profile(make_ovr_profile(), 6, 7, 1, Event(), Mock())
        self.assertEqual(screen.click.call_count, 2)
        reader.return_value.read.assert_called_once()

    def test_ovr_changing_after_read_stops_before_click(self):
        screen = Mock()
        screen.foreground.return_value = WINDOW
        screen.stop_requested.return_value = False
        new_frame = BEFORE.copy()
        ImageDraw.Draw(new_frame).point((46, 56), fill="white")
        screen.snapshot.side_effect = [BEFORE] * 3 + [new_frame]
        with (
            patch.object(core, "WindowsScreen", return_value=screen),
            patch.object(core, "OvrReader") as reader,
            patch.object(core, "POLL_INTERVAL", 0),
        ):
            reader.return_value.read.return_value = 73
            with self.assertRaisesRegex(RuntimeError, "đã đổi trong lúc đọc"):
                core.run_profile(make_ovr_profile(), 6, 7, 1, Event(), Mock())
        screen.click.assert_not_called()

    def test_failed_result_saves_the_matched_frame_before_stopping(self):
        profile = make_profile()
        profile["options"] = {"save_result_images": True, "beep_on_result": True}
        screen = Mock()
        screen.foreground.return_value = WINDOW
        screen.stop_requested.return_value = False
        screen.snapshot.side_effect = [BEFORE] * 6 + [FAILURE] * 2
        beep = Mock()
        sound = SimpleNamespace(PlaySound=beep, SND_ALIAS=1, SND_ASYNC=2, SND_NODEFAULT=4)

        with (
            TemporaryDirectory() as directory,
            patch.dict(os.environ, {"LOCALAPPDATA": directory}),
            patch.dict(sys.modules, {"winsound": sound}),
            patch.object(core, "WindowsScreen", return_value=screen),
            patch.object(core, "POLL_INTERVAL", 0),
        ):
            with self.assertRaisesRegex(RuntimeError, "Nâng cấp thất bại"):
                core.run_profile(profile, 6, 7, 1, Event(), Mock())
            paths = list((Path(directory) / "FCUpgrade" / "results").glob("*-tu-6-that-bai.png"))
            self.assertEqual(len(paths), 1)
            with Image.open(paths[0]) as saved:
                self.assertEqual(saved.tobytes(), FAILURE.tobytes())
        self.assertEqual(screen.click.call_count, 2)
        beep.assert_called_once_with("SystemExclamation", 7)


if __name__ == "__main__":
    unittest.main()
