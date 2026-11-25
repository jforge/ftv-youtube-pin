import importlib.machinery
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parent / "ftv-youtube-pin"


def load():
    loader = importlib.machinery.SourceFileLoader("ftv_pin", str(SCRIPT))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("ftv_pin", loader))
    loader.exec_module(module)
    return module


m = load()
PIN = "1590"  # test value only, not a real PIN


class PinTest(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(m.validate_pin(" 1590\n"), "1590")

    def test_invalid(self):
        for bad in ("", "123", "12345", "12a4", "١٢٣٤", None):
            with self.assertRaises(ValueError):
                m.validate_pin(bad)

    def test_sources(self):
        with tempfile.NamedTemporaryFile("w", suffix=".pin", delete=False) as f:
            f.write("2468\n")
        try:
            self.assertEqual(m.read_pin(f.name, {"FTV_PIN": "1111"}), "2468")
        finally:
            os.unlink(f.name)
        self.assertEqual(m.read_pin(None, {"FTV_PIN": "1111"}), "1111")


class KeysTest(unittest.TestCase):
    def test_plan(self):
        self.assertEqual(m.keys_plan(PIN), ["KEYCODE_1", "KEYCODE_5", "KEYCODE_9", "KEYCODE_0"])
        self.assertEqual(m.keys_plan(PIN, enter=True)[-1], "KEYCODE_ENTER")


class DpadTest(unittest.TestCase):
    def test_phone_layout(self):
        D, U, L, R, C = (f"KEYCODE_DPAD_{k}" for k in ("DOWN", "UP", "LEFT", "RIGHT", "CENTER"))
        self.assertEqual(
            m.dpad_plan(PIN),
            [C, D, R, C, D, R, C, D, L, C],
        )
        self.assertEqual(m.dpad_plan("1", start="0"), [U, U, U, L, C])

    def test_bad_layout(self):
        with self.assertRaises(ValueError):
            m.dpad_plan("1590", layout="123,456")


class TapsTest(unittest.TestCase):
    def test_centres(self):
        xml = (HERE / "keypad.xml").read_text()
        self.assertEqual(m.taps_plan(PIN, xml), [(150, 150), (250, 250), (350, 350), (250, 450)])
        self.assertEqual(m.digit_centres(xml)["4"], (150, 250))  # content-desc

    def test_cobalt_dump_has_no_keypad(self):
        xml = (HERE / "cobalt-root-only.xml").read_text()
        with self.assertRaises(ValueError) as ctx:
            m.taps_plan(PIN, xml)
        self.assertNotIn(PIN, str(ctx.exception))


class FocusTest(unittest.TestCase):
    def test_parse(self):
        text = (
            "  mCurrentFocus=Window{3c1d2e u0 com.amazon.firetv.youtube/"
            "dev.cobalt.app.MainActivity}\n  mFocusedApp=AppWindowToken{...}"
        )
        self.assertEqual(m.focus_from_dumpsys(text), "com.amazon.firetv.youtube")
        self.assertEqual(m.focus_from_dumpsys("mCurrentFocus=null"), "")


if __name__ == "__main__":
    unittest.main()
