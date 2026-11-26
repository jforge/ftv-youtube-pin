import argparse
import contextlib
import io
import re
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
    "picker5": "picker-5-profiles.txt",
    "loading": "loading.txt",
    "search": "search.txt",
    "typed": "search-typed.txt",
    "results": "results.txt",
}
MEDIA = """Sessions Stack - have 2 sessions:
    Other com.other.app/Other (userId=0)
      package=com.other.app
      state=PlaybackState {state=2, position=0, buffered position=0, speed=0.0}
      metadata: size=0, description=null
    YouTube com.amazon.firetv.youtube/YouTube (userId=0)
      package=com.amazon.firetv.youtube
      active=true
      state=PlaybackState {state=3, position=1200, buffered position=0, speed=1.0}
      metadata: size=7, description=Try Not To Laugh & Funniest Cats, Janinestoll, null
"""
SHOTS = Path.home() / "Documents" / "makers" / "create-ftv-youtube-pin"
REAL = {"r3/p0.png": "picker", "r3/p1.png": "pin", "r3/p2.png": "home", "r2/s45.png": "signed_out"}
PIN_KEYS = [f"KEYCODE_{d}" for d in PIN]


def lines(name):
    return m.parse_ocr((OCR / SCREENS[name]).read_text(encoding="utf-8"))


class ClassifyTest(unittest.TestCase):
    def test_real_screens(self):
        want = {"picker": "picker", "pin": "pin", "home": "home",
                "welcome": "signed_out", "sign_in": "signed_out", "picker5": "picker",
                "loading": "unknown", "search": "search", "typed": "search",
                "results": "results"}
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

    def test_five_profiles_cut_at_edge(self):
        # The add-account label is cut to "Kon" at the right edge (live, second Cube).
        self.assertEqual(m.picker_profiles(lines("picker5")),
                         ["3dge Jase VIch...", "Tim", "Kjell", "Nina Ölmann", "Anna Beispiel"])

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

    def __init__(self, frames=None):
        self.keys, self.texts, self.frames = [], [], frames

    def key(self, keycode, secret=True):
        self.keys.append(keycode)

    def screencap(self):
        return next(self.frames).encode()

    def run(self, args, **kw):
        if args[:3] == ["shell", "input", "text"]:
            self.texts.append(args[3])
        if args[-1] == "media_session":
            return MEDIA
        return "mCurrentFocus=Window{1 u0 com.amazon.firetv.youtube/x}"


def args(**kw):
    base = dict(list_profiles=False, profile=None, profile_index=None,
                method="keys", enter=False, search=None, play_first=False)
    base.update(kw)
    return argparse.Namespace(**base)


class FlowTest(unittest.TestCase):
    def setUp(self):
        focus, m.focused_key = m.focused_key, lambda png, lines: ("button", m.SUBMIT)
        self.addCleanup(setattr, m, "focused_key", focus)

    def run_flow(self, screens, **kw):
        """screens: fixture names in order; '' is a screen OCR cannot read."""
        frames = iter(screens)
        dev = FakeDevice(frames)
        text = io.StringIO()
        self.naps = []
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(text):
            code = m.flow(dev, PIN, args(**kw), Path(tmp), lambda: next(frames).encode(),
                          lambda png: lines(png.decode()) if png else [], self.naps.append)
            files = sorted(p.name for p in Path(tmp).iterdir())
        self.assertNotIn(PIN, text.getvalue())
        for bad in ("KEYCODE_ENTER", "KEYCODE_SEARCH"):
            self.assertNotIn(bad, dev.keys)
        self.texts = dev.texts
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
        code, keys, _, _ = self.run_flow([""] * 5)
        self.assertEqual((code[0], code[2], keys), ("legacy", False, []))
        self.assertEqual(self.naps, [m.RETRY_DELAY] * m.UNKNOWN_RETRIES)
        code, keys, _, _ = self.run_flow(["picker"] + [""] * 5)
        self.assertEqual((code[0], code[2]), ("legacy", True))

    def test_loading_skeleton_then_home(self):
        # Live: picker -> the loading skeleton looked settled -> home a few seconds later.
        code, keys, out, files = self.run_flow(["picker5", "loading", "loading", "home"])
        self.assertEqual((code, keys), (0, m.profile_plan(1, 5)))
        self.assertIn("No PIN was asked", out)
        self.assertIn("02-home.png", files)

    def test_unknown_after_pin_uses_old_verdict(self):
        code, keys, out, _ = self.run_flow(["pin"] + [""] * 5)
        self.assertEqual((code, keys), (0, PIN_KEYS))
        self.assertIn("screen changed", out)

    def test_pin_twice_fails(self):
        code, _, out, _ = self.run_flow(["pin", "pin"])
        self.assertEqual(code, 1)
        self.assertIn("Is the PIN right", out)

    def test_search(self):
        code, keys, out, files = self.run_flow(["home", "search", "typed", "typed", "results"],
                                               search="cat")
        self.assertEqual(code, 0)
        self.assertEqual(keys, m.SEARCH_OPEN + ["KEYCODE_DPAD_CENTER"])  # focus already on SUCHEN
        self.assertEqual(self.texts, ["cat"])
        self.assertIn("First result: Try Not To Laugh Funniest Cats Compilation of Maximum", out)
        self.assertIn("04-results.png", files)

    def test_search_and_play(self):
        code, keys, out, _ = self.run_flow(["home", "search", "typed", "typed", "results"],
                                           search="cat", play_first=True)
        self.assertEqual(code, 0)
        self.assertEqual(keys[-1], "KEYCODE_DPAD_CENTER")
        self.assertIn("Playing: Try Not To Laugh & Funniest Cats, Janinestoll", out)
        self.assertEqual(self.naps, [1.0, m.PLAY_WAIT])  # one 1 s look for the results, then play

    def test_search_bar_mismatch_is_not_submitted(self):
        code, keys, out, _ = self.run_flow(["home", "search", "typed"], search="dog")
        self.assertEqual((code, keys), (1, m.SEARCH_OPEN))
        self.assertIn("'cat', not 'dog'", out)

    def test_search_page_not_open(self):
        code, keys, _, _ = self.run_flow(["home", "home"], search="cat")
        self.assertEqual((code, keys), (1, m.SEARCH_OPEN))

    def test_list_profiles(self):
        code, keys, out, _ = self.run_flow(["picker"], list_profiles=True)
        self.assertEqual((code, keys), (0, []))
        self.assertIn("Profile 1: 3dge Dase VIch...", out)
        self.assertIn("Profile 3: Tim", out)
        code, keys, _, _ = self.run_flow(["home"], list_profiles=True)
        self.assertEqual((code, keys), (3, []))


class SearchPartsTest(unittest.TestCase):
    def test_query(self):
        self.assertEqual(m.validate_query("  cat   videos "), "cat videos")
        self.assertEqual(m.validate_query("lo-fi 24"), "lo-fi 24")
        for bad in ("", "-x", "cat;rm", "Übung", "a'b", "x" * 61, None):
            with self.assertRaises(ValueError):
                m.validate_query(bad)

    def test_key_plans(self):
        D, R, C, U = (f"KEYCODE_DPAD_{k}" for k in ("DOWN", "RIGHT", "CENTER", "UP"))
        self.assertEqual(m.SEARCH_OPEN, [U, C])

    def test_bar_and_title(self):
        self.assertEqual(m.search_bar_text(lines("typed")), "cat")
        self.assertEqual(m.search_bar_text(lines("search")), "Suche")
        self.assertEqual(m.first_result_title(lines("results")),
                         "Try Not To Laugh Funniest Cats Compilation of Maximum")

    def test_media_session(self):
        self.assertEqual(m.media_session(MEDIA),
                         (3, "Try Not To Laugh & Funniest Cats, Janinestoll"))
        self.assertEqual(m.media_session(""), (None, ""))


class DryRunTest(unittest.TestCase):
    def test_search_and_play(self):
        text = io.StringIO()
        env = {"FTV_PIN": PIN}
        old = {k: m.os.environ.get(k) for k in env}
        m.os.environ.update(env)
        read_config, m.read_config = m.read_config, dict  # ignore the user's own config file
        try:
            with contextlib.redirect_stdout(text):
                code = m.main(["--dry-run", "--ip", "1.2.3.4", "--search", "cat videos",
                               "--play-first", "--out", "/tmp/ftv-dry"])
        finally:
            m.read_config = read_config
            for k, v in old.items():
                m.os.environ.pop(k) if v is None else m.os.environ.__setitem__(k, v)
        out = text.getvalue()
        self.assertEqual(code, 0)
        self.assertNotIn(PIN, out)
        self.assertIn("shell input text cat%svideos", out)
        self.assertIn("dumpsys media_session", out)
        self.assertNotIn("KEYCODE_ENTER", out)
        self.assertNotIn("KEYCODE_SEARCH", out)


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



class PlainPlayerLayerTest(unittest.TestCase):
    """Live 2026-11-26: white protected player layer, media session playing without a title."""
    NO_TITLE = MEDIA.replace("state=3, position=1200", "state=3, position=46800300")

    def dev(self, media):
        dev = FakeDevice()
        dev.run = lambda args, **kw: media
        return dev

    def test_back_only_for_plain_untitled_playback(self):
        titled = self.dev(MEDIA)
        untitled = self.dev(re.sub(r"(package=com.amazon.firetv.youtube[\s\S]*?description=).*",
                                   r"\1null, null, null", MEDIA))
        small, big = b"x" * 8146, b"x" * 1664418
        self.assertTrue(m.plain_player_layer(untitled, small, []))
        self.assertFalse(m.plain_player_layer(untitled, small, [(0, 0, 0, 0, "Suche")]))
        self.assertFalse(m.plain_player_layer(untitled, big, []))
        self.assertFalse(m.plain_player_layer(titled, small, []))
        self.assertFalse(m.plain_player_layer(untitled, b"", []))



class KeyboardFocusTest(unittest.TestCase):
    """Real screenshots: YouTube keeps the keyboard focus between visits (2026-11-26)."""

    def focus(self, name):
        png = (OCR / f"{name}.png").read_bytes()
        return m.focused_key(png, m.parse_ocr((OCR / f"{name}.txt").read_text(encoding="utf-8")))

    def test_real_screens(self):
        self.assertEqual(self.focus("focus-letter-b"), ("letter", 0, 1))
        self.assertEqual(self.focus("focus-loeschen"), ("button", 1))
        self.assertEqual(self.focus("focus-suchen"), ("button", m.SUBMIT))
        self.assertEqual(self.focus("focus-suggestion"), ("suggestion", "cat tv"))

    def test_no_keyboard_no_focus(self):
        self.assertIsNone(m.focused_key(b"not a png", lines("home")))

    def test_submit_moves_then_checks(self):
        focus_seq = iter([("suggestion", "cat tv"), ("letter", 0, 1), ("button", 1), ("button", m.SUBMIT)])
        dev = FakeDevice(iter(["a", "b", "c", "d"]))
        old, m.focused_key = m.focused_key, lambda png, lines: next(focus_seq)
        try:
            ok, _ = m.submit_search(dev, lambda png: [], lambda s: None)
        finally:
            m.focused_key = old
        D, R, C = (f"KEYCODE_DPAD_{k}" for k in ("DOWN", "RIGHT", "CENTER"))
        self.assertTrue(ok)
        self.assertEqual(dev.keys, [R] + [D] * 4 + [R] + [C])

    def test_submit_never_presses_without_focus(self):
        dev = FakeDevice(iter(["a"]))
        old, m.focused_key = m.focused_key, lambda png, lines: None
        try:
            ok, reason = m.submit_search(dev, lambda png: [], lambda s: None)
        finally:
            m.focused_key = old
        self.assertFalse(ok)
        self.assertEqual(dev.keys, [])


if __name__ == "__main__":
    unittest.main()
