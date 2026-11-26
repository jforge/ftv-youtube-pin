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


class ProfileTest(unittest.TestCase):
    def test_first_profile(self):
        self.assertEqual(m.profile_plan(1), ["KEYCODE_DPAD_LEFT"] * 10 + ["KEYCODE_DPAD_CENTER"])

    def test_many_profiles(self):
        self.assertEqual(m.profile_plan(5, 12).count("KEYCODE_DPAD_LEFT"), 14)

    def test_third_profile(self):
        self.assertEqual(
            m.profile_plan(3),
            ["KEYCODE_DPAD_LEFT"] * 10 + ["KEYCODE_DPAD_RIGHT"] * 2 + ["KEYCODE_DPAD_CENTER"],
        )


class ConfigTest(unittest.TestCase):
    def conf(self, text):
        with tempfile.NamedTemporaryFile("w", delete=False) as f:
            f.write(text)
        self.addCleanup(os.unlink, f.name)
        return m.read_config(Path(f.name))

    def args(self, argv=()):
        import argparse
        ns = argparse.Namespace(profile=None, profile_index=None, pin_file=None, device=None)
        for k, v in argv:
            setattr(ns, k, v)
        return ns

    def test_parse(self):
        conf = self.conf("# c\nprofile_index = 2\nprofile=Kjell\n\npin_file=~/p\ndevice=Cube\n")
        self.assertEqual(conf, {"profile_index": "2", "profile": "Kjell", "pin_file": "~/p",
                                "device": "Cube"})

    def test_old_profile_name_key(self):
        self.assertEqual(self.conf("profile_name=Kjell\n"), {"profile": "Kjell"})

    def test_missing_file(self):
        self.assertEqual(m.read_config(Path("/nonexistent/ftv/config")), {})

    def test_bad_key(self):
        with self.assertRaises(ValueError):
            self.conf("pin=1234\n")  # a PIN never belongs in the config

    def test_cli_wins(self):
        conf = {"profile_index": "2", "profile": "Kjell", "pin_file": "/a"}
        args = m.apply_config(self.args([("profile_index", "1")]), conf)
        self.assertEqual((args.profile_index, args.profile, args.pin_file), (1, "Kjell", "/a"))

    def test_bad_index(self):
        for bad in ("0", "x"):
            with self.assertRaises(ValueError):
                m.apply_config(self.args([("profile_index", bad)]), {})


class FakeRun:
    def __init__(self, code=0, out="", exc=None):
        self.code, self.out, self.exc = code, out, exc

    def __call__(self, cmd, **kw):
        if self.exc:
            raise self.exc
        import subprocess
        return subprocess.CompletedProcess(cmd, self.code, self.out, "")


class CinderIpTest(unittest.TestCase):
    def test_one_ip(self):
        self.assertEqual(m.ip_from_cinder("c", FakeRun(0, "192.168.178.128\n")), "192.168.178.128")

    def test_fallbacks(self):
        self.assertEqual(m.ip_from_cinder("c", FakeRun(2, "usage: cinder ...")), "")
        self.assertEqual(m.ip_from_cinder("c", FakeRun(0, "")), "")
        self.assertEqual(m.ip_from_cinder("c", FakeRun(0, "1.2.3.4 5.6.7.8")), "")
        self.assertEqual(m.ip_from_cinder("c", FakeRun(exc=FileNotFoundError())), "")

    def test_name(self):
        seen = []

        def run(cmd, **kw):
            seen.append(cmd)
            return FakeRun(0, "10.0.0.7\n")(cmd)

        self.assertEqual(m.ip_from_cinder("c", run, name="Cube"), "10.0.0.7")
        self.assertEqual(seen, [["c", "ip", "--name", "Cube"]])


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


class FakeClock:
    def __init__(self):
        self.t = 0.0

    def now(self):
        return self.t

    def sleep(self, seconds):
        self.t += seconds


def frames(*items):
    it = iter(items)
    return lambda: next(it)


class SettleTest(unittest.TestCase):
    def test_settles_on_two_equal_frames(self):
        clock = FakeClock()
        png, settled = m.wait_settled(frames(b"a", b"b", b"c", b"c", b"x"), 60,
                                      sleep=clock.sleep, now=clock.now)
        self.assertEqual((png, settled), (b"c", True))
        self.assertEqual(clock.t, 6.0)

    def test_timeout_returns_last_frame(self):
        clock = FakeClock()
        png, settled = m.wait_settled(frames(*(bytes([i]) for i in range(100))), 5,
                                      sleep=clock.sleep, now=clock.now)
        self.assertFalse(settled)
        self.assertEqual(png, bytes([3]))  # frames at t=0,2,4,6; stop at 6 >= 5


class GateTest(unittest.TestCase):
    def never(self):
        raise AssertionError("must not ask")

    def test_yes_skips_question(self):
        self.assertTrue(m.pin_gate(False, True, self.never))
        self.assertTrue(m.pin_gate(True, True, self.never))

    def test_no_tty_no_yes_skips_pin(self):
        self.assertFalse(m.pin_gate(False, False, self.never))

    def test_answers(self):
        for answer, want in (("y", True), ("YES\n", True), ("", False), ("n", False), ("x", False)):
            self.assertEqual(m.pin_gate(True, False, lambda: answer), want, answer)


class VerdictTest(unittest.TestCase):
    def test_pass(self):
        self.assertTrue(m.verdict("com.amazon.firetv.youtube", b"a", b"b")[0])

    def test_same_screen_fails(self):
        ok, reason = m.verdict("com.amazon.firetv.youtube", b"a", b"a")
        self.assertFalse(ok)
        self.assertIn("did not change", reason)

    def test_wrong_focus_fails(self):
        ok, reason = m.verdict("com.amazon.tv.launcher", b"a", b"b")
        self.assertFalse(ok)
        self.assertIn("com.amazon.tv.launcher", reason)




class CaptureTest(unittest.TestCase):
    def test_failed_dump_keeps_png_and_continues(self):
        dev = m.Device("x:5555", dry_run=False)
        calls = []

        def fail(args, **kw):
            calls.append(args)
            raise RuntimeError("no file")

        dev.run = fail
        sleep, m.time.sleep = m.time.sleep, lambda s: None
        try:
            with tempfile.TemporaryDirectory() as tmp:
                self.assertEqual(dev.capture(Path(tmp), "pin", b"PNG"), "")
                self.assertEqual((Path(tmp) / "pin.png").read_bytes(), b"PNG")
        finally:
            m.time.sleep = sleep
        self.assertEqual(len(calls), 3)


if __name__ == "__main__":
    unittest.main()
