import argparse
import contextlib
import io
import shutil
import tempfile
import unittest
from pathlib import Path

from test_ftv_youtube_pin import HERE, PIN, m

OCR = HERE / "ocr"
SCREENS = {
    "picker": "picker.txt",
    "pin": "pin.txt",
    "home": "home.txt",
    "welcome": "signed-out-welcome.txt",
    "sign_in": "signed-out-sign-in.txt",
}
SHOTS = Path.home() / "Documents" / "makers" / "create-ftv-youtube-pin"
REAL = {"r3/p0.png": "picker", "r3/p1.png": "pin", "r3/p2.png": "home", "r2/s45.png": "signed_out"}
PIN_KEYS = [f"KEYCODE_{d}" for d in PIN]


def lines(name):
    return m.parse_ocr((OCR / SCREENS[name]).read_text(encoding="utf-8"))


class ClassifyTest(unittest.TestCase):
    def test_real_screens(self):
        want = {"picker": "picker", "pin": "pin", "home": "home",
                "welcome": "signed_out", "sign_in": "signed_out"}
        for name, state in want.items():
            self.assertEqual(m.classify(lines(name)), state, name)

    def test_english_and_unknown(self):
        def one(*texts):
            return [(0.1, 0.1 * i, 0.1, 0.05, t) for i, t in enumerate(texts)]

        self.assertEqual(m.classify(one("Enter your parent code")), "pin")
        self.assertEqual(m.classify(one("Who's watching?", "Add account")), "picker")
        self.assertEqual(m.classify(one("Search", "Home")), "home")
        self.assertEqual(m.classify(one("Get started")), "signed_out")
        self.assertEqual(m.classify([]), "unknown")
        self.assertEqual(m.classify(one("Kinderkonto hinzufügen")), "unknown")


class ProfilesTest(unittest.TestCase):
    def setUp(self):
        self.names = m.picker_profiles(lines("picker"))

    def test_row_left_to_right(self):
        self.assertEqual(self.names, ["3dge Dase VIch...", "Kjell", "Tim"])

    def test_fuzzy_names(self):
        self.assertEqual(m.choose_profile(self.names, "Alchemist"), (1, None))
        self.assertEqual(m.choose_profile(self.names, "Ǝdge Ɔase Ɐlchemist"), (1, None))
        self.assertEqual(m.choose_profile(self.names, "Kjell"), (2, None))
        self.assertEqual(m.choose_profile(self.names, "tim"), (3, None))

    def test_no_match_and_ambiguous(self):
        index, reason = m.choose_profile(self.names, "Klaus")
        self.assertIsNone(index)
        self.assertIn("3dge Dase VIch...", reason)
        index, reason = m.choose_profile(["Tim A", "Tim B"], "Tim")
        self.assertIsNone(index)
        self.assertIn("more than one", reason)

    def test_pin_screen_name(self):
        name = m.pin_screen_name(lines("pin"))
        self.assertEqual(name, "Idge Jase Vlchemist")
        self.assertGreaterEqual(m.match_score("Alchemist", name), m.MATCH_MIN)
        self.assertLess(m.match_score("Kjell", name), m.MATCH_MIN)


class FakeDevice:
    dry_run = False

    def __init__(self):
        self.keys = []

    def key(self, keycode, secret=True):
        self.keys.append(keycode)

    def run(self, args, **kw):
        return "mCurrentFocus=Window{1 u0 com.amazon.firetv.youtube/x}"


def args(**kw):
    base = dict(list_profiles=False, profile=None, profile_index=None,
                method="keys", enter=False)
    base.update(kw)
    return argparse.Namespace(**base)


class FlowTest(unittest.TestCase):
    def run_flow(self, screens, **kw):
        """screens: fixture names in order; '' is a screen OCR cannot read."""
        frames = iter(screens)
        dev = FakeDevice()
        text = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(text):
            code = m.flow(dev, PIN, args(**kw), Path(tmp), lambda: next(frames).encode(),
                          lambda png: lines(png.decode()) if png else [])
            files = sorted(p.name for p in Path(tmp).iterdir())
        self.assertNotIn(PIN, text.getvalue())
        return code, dev.keys, text.getvalue(), files

    def test_picker_pin_home(self):
        code, keys, out, files = self.run_flow(["picker", "pin", "home"])
        self.assertEqual(code, 0)
        self.assertEqual(keys, m.profile_plan(1) + PIN_KEYS)
        self.assertIn("PASS", out)
        self.assertEqual(files, ["01-picker.ocr.txt", "01-picker.png", "02-pin.ocr.txt",
                                 "02-pin.png", "03-home.ocr.txt", "03-home.png"])

    def test_profile_by_name(self):
        code, keys, _, _ = self.run_flow(["picker", "pin", "home"], profile="Alchemist")
        self.assertEqual((code, keys), (0, m.profile_plan(1) + PIN_KEYS))

    def test_wrong_profile_on_pin_screen(self):
        # Kjell is chosen on the picker, but the PIN screen shows the Alchemist account.
        code, keys, out, _ = self.run_flow(["picker", "pin"], profile="Kjell")
        self.assertEqual(code, 1)
        self.assertEqual(keys, m.profile_plan(2) + ["KEYCODE_BACK"])
        self.assertIn("PIN was not sent", out)

    def test_no_match_sends_no_key(self):
        code, keys, out, _ = self.run_flow(["picker"], profile="Klaus")
        self.assertEqual((code, keys), (1, []))
        self.assertIn("Kjell", out)

    def test_index_wins(self):
        # The index decides the keys; the name is still checked on the PIN screen.
        code, keys, _, _ = self.run_flow(["picker", "pin", "home"], profile_index=3,
                                         profile="Alchemist")
        self.assertEqual((code, keys), (0, m.profile_plan(3) + PIN_KEYS))

    def test_direct_pin(self):
        code, keys, _, _ = self.run_flow(["pin", "home"])
        self.assertEqual((code, keys), (0, PIN_KEYS))

    def test_direct_home(self):
        code, keys, out, _ = self.run_flow(["home"])
        self.assertEqual((code, keys), (0, []))
        self.assertIn("No PIN was asked", out)

    def test_signed_out(self):
        code, keys, out, _ = self.run_flow(["welcome"])
        self.assertEqual((code, keys), (3, []))
        self.assertIn("REVIEW", out)

    def test_unknown_goes_legacy(self):
        code, keys, _, _ = self.run_flow([""])
        self.assertEqual((code[0], code[2], keys), ("legacy", False, []))
        code, keys, _, _ = self.run_flow(["picker", ""])
        self.assertEqual((code[0], code[2]), ("legacy", True))

    def test_unknown_after_pin_uses_old_verdict(self):
        code, keys, out, _ = self.run_flow(["pin", ""])
        self.assertEqual((code, keys), (0, PIN_KEYS))
        self.assertIn("screen changed", out)

    def test_pin_twice_fails(self):
        code, _, out, _ = self.run_flow(["pin", "pin"])
        self.assertEqual(code, 1)
        self.assertIn("Is the PIN right", out)

    def test_list_profiles(self):
        code, keys, out, _ = self.run_flow(["picker"], list_profiles=True)
        self.assertEqual((code, keys), (0, []))
        self.assertIn("Profile 1: 3dge Dase VIch...", out)
        self.assertIn("Profile 3: Tim", out)
        code, keys, _, _ = self.run_flow(["home"], list_profiles=True)
        self.assertEqual((code, keys), (3, []))


@unittest.skipUnless(shutil.which("swiftc") or shutil.which("swift"), "no swift on this machine")
class RealOcrTest(unittest.TestCase):
    """Integration check: the real OCR helper on the real screenshots."""

    def test_screenshots(self):
        cmd = m.ocr_command()
        self.assertIsNotNone(cmd)
        for rel, state in REAL.items():
            path = SHOTS / rel
            if not path.is_file():
                self.skipTest(f"screenshot {path} not here")
            found = m.run_ocr(cmd, path)
            self.assertEqual(m.classify(found), state, rel)
            if state == "picker":
                self.assertEqual(m.choose_profile(m.picker_profiles(found), "Alchemist"), (1, None))
            if state == "pin":
                self.assertGreaterEqual(
                    m.match_score("Alchemist", m.pin_screen_name(found)), m.MATCH_MIN)


if __name__ == "__main__":
    unittest.main()
