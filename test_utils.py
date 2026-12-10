"""Unit tests for pyScan/utils.py.

All subprocess calls are mocked, so these run anywhere - no scanner, no SANE.
    python3 -m unittest test_utils -v
"""
import pathlib
import re
import unittest
from types import SimpleNamespace
from unittest import mock

import utils


def fake_proc(stdout="", stderr="", returncode=0):
    return SimpleNamespace(stdout=stdout, stderr=stderr, returncode=returncode)


# Representative `scanimage -d <dev> -A` sensor lines for an fi-6130.
AOPTS = """
Options specific to device `fujitsu:fi-6130dj:123456':
  Sensors and Buttons:
    --page-loaded[=(yes|no)] [no] [hardware]
    --function 0..15 [1] [hardware]
    --top-edge[=(yes|no)] [yes] [hardware]
    --scan-sw[=(yes|no)] [no] [hardware]
  Geometry:
    -l 0..224mm [0]
"""


class TestLineToDict(unittest.TestCase):
    def test_parses_sensor_line(self):
        d = utils.line_to_dict("--page-loaded[=(yes|no)] [no] [hardware]")
        self.assertEqual(d["key"], "page-loaded")
        self.assertEqual(d["value"], "no")

    def test_parses_function_line(self):
        d = utils.line_to_dict("--function 0..15 [1] [hardware]")
        self.assertEqual(d["key"], "function")
        self.assertEqual(d["value"], "1")

    def test_returns_none_on_junk(self):
        # Must not raise AttributeError on a non-matching line (old bug).
        self.assertIsNone(utils.line_to_dict("Geometry:"))
        self.assertIsNone(utils.line_to_dict(""))


class TestExpand(unittest.TestCase):
    def test_substitutes_date(self):
        out = utils._expand('scanimage --batch="/c/[date].pdf"')
        self.assertNotIn("[date]", out)
        self.assertRegex(out, r"/c/\d{4}-\d{2}-\d{2}_\d{6}\.pdf")

    def test_substitutes_datetime_alias(self):
        self.assertNotIn("[datetime]", utils._expand("x_[datetime]_y"))

    def test_leaves_other_text_untouched(self):
        self.assertEqual(utils._expand("scanimage --mode=Color"),
                         "scanimage --mode=Color")

    def test_dir_is_script_folder(self):
        here = str(pathlib.Path(utils.__file__).resolve().parent)
        self.assertEqual(utils._expand("[dir]/scan_sides.sh x"), here + "/scan_sides.sh x")


class TestGetAllScanners(unittest.TestCase):
    def test_parses_and_strips(self):
        with mock.patch.object(utils.sub, "run",
                               return_value=fake_proc(stdout="dev:a\ndev:b\n\n")):
            self.assertEqual(utils.get_all_scanners(), ["dev:a", "dev:b"])

    def test_ignores_stderr_noise_when_stdout_present(self):
        with mock.patch.object(utils.sub, "run",
                               return_value=fake_proc(stdout="dev:a\n",
                                                      stderr="warning: foo",
                                                      returncode=0)):
            self.assertEqual(utils.get_all_scanners(), ["dev:a"])

    def test_returns_empty_on_hard_failure(self):
        with mock.patch.object(utils.sub, "run",
                               return_value=fake_proc(stdout="", stderr="no dev",
                                                      returncode=1)):
            self.assertEqual(utils.get_all_scanners(), [])


class TestCheck(unittest.TestCase):
    scanner = {"device": "fujitsu:fi-6130dj:123456", "sensors": "hardware"}

    def test_builds_sensor_dict_despite_stderr(self):
        with mock.patch.object(utils.sub, "run",
                               return_value=fake_proc(stdout=AOPTS,
                                                      stderr="scanning noise",
                                                      returncode=0)):
            s = utils.check(self.scanner)
        self.assertIsInstance(s, dict)
        self.assertEqual(s["page-loaded"]["value"], "no")
        self.assertEqual(s["function"]["value"], "1")
        self.assertNotIn("l", s)  # non-hardware geometry line excluded

    def test_error_when_failed_and_no_output(self):
        with mock.patch.object(utils.sub, "run",
                               return_value=fake_proc(stdout="", returncode=1)):
            self.assertEqual(utils.check(self.scanner), "error")


class TestProcess(unittest.TestCase):
    def make_scanner(self):
        return {
            "device": "fujitsu:fi-6130dj:123456",
            "sensors": "hardware",
            "actions": {"scan_F1": {"page-loaded": "yes", "function": "1"}},
            "commandos": {"scan_F1": 'scanimage --batch="/consume/[date].pdf"'},
        }

    def test_runs_scan_when_triggers_match(self):
        sensors = {"page-loaded": {"value": "yes"}, "function": {"value": "1"}}
        with mock.patch.object(utils, "check", return_value=sensors), \
             mock.patch.object(utils.sub, "run") as run:
            utils.process(self.make_scanner())
        run.assert_called_once()
        cmd = run.call_args[0][0][0]
        self.assertTrue(cmd.startswith("scanimage"))
        self.assertNotIn("[date]", cmd)          # placeholder expanded
        self.assertRegex(cmd, r"\d{4}-\d{2}-\d{2}_\d{6}")

    def test_no_scan_when_triggers_mismatch(self):
        sensors = {"page-loaded": {"value": "no"}, "function": {"value": "1"}}
        with mock.patch.object(utils, "check", return_value=sensors), \
             mock.patch.object(utils.sub, "run") as run:
            utils.process(self.make_scanner())
        run.assert_not_called()

    def test_no_scan_when_sensor_key_absent(self):
        sensors = {"function": {"value": "1"}}  # page-loaded missing
        with mock.patch.object(utils, "check", return_value=sensors), \
             mock.patch.object(utils.sub, "run") as run:
            utils.process(self.make_scanner())
        run.assert_not_called()

    def test_tolerates_non_dict_status(self):
        # check() returning "error"/list must not raise or scan (old crash path).
        for bad in ("error", ["some", "lines"]):
            with mock.patch.object(utils, "check", return_value=bad), \
                 mock.patch.object(utils.sub, "run") as run:
                utils.process(self.make_scanner())
            run.assert_not_called()

    def test_logs_press_without_action(self):
        # panel on C = function 10, nothing configured: log it instead of staying silent
        line = utils.line_to_dict("--function <int> [10] [hardware]")
        self.assertEqual(line["value"], "10")
        sensors = {"page-loaded": {"value": "yes"}, "scan": {"value": "yes"}, "function": line}
        with mock.patch.object(utils, "check", return_value=sensors), \
             mock.patch.object(utils.sub, "run") as run, \
             mock.patch("builtins.print") as out:
            utils.process(self.make_scanner())
        run.assert_not_called()
        out.assert_called_once_with("no action for function 10 (scan pressed)")

    def test_quiet_when_nothing_pressed(self):
        # the 1 s poll must not log every second just because paper lies in the feeder
        sensors = {"page-loaded": {"value": "yes"}, "scan": {"value": "no"}, "function": {"value": "10"}}
        with mock.patch.object(utils, "check", return_value=sensors), \
             mock.patch("builtins.print") as out:
            utils.process(self.make_scanner())
        out.assert_not_called()


class TestInitScanner(unittest.TestCase):
    scanner = {"device": "fujitsu:fi-6130dj:123456", "init": "--sleeptimer 60"}

    def test_sends_init_options_without_scanning(self):
        with mock.patch.object(utils.sub, "run", return_value=fake_proc()) as run, \
             mock.patch("builtins.print"):
            self.assertTrue(utils.init_scanner(self.scanner))
        self.assertEqual(run.call_args[0][0][0],
                         "scanimage -d fujitsu:fi-6130dj:123456 --sleeptimer 60 -n")

    def test_retries_busy_device_then_gives_up(self):
        busy = fake_proc(stderr="Device busy", returncode=1)
        with mock.patch.object(utils.sub, "run", return_value=busy) as run, \
             mock.patch.object(utils.time, "sleep"), mock.patch("builtins.print"):
            self.assertFalse(utils.init_scanner(self.scanner))
        self.assertEqual(run.call_count, 3)

    def test_nothing_to_do_without_init(self):
        with mock.patch.object(utils.sub, "run") as run:
            self.assertTrue(utils.init_scanner({"device": "x"}))
        run.assert_not_called()


class TestResolveDevices(unittest.TestCase):
    def test_empty_device_uses_sane_default(self):
        devs = {"title": "x", "fi6130": {"device": "", "sensors": "hardware"}}
        with mock.patch.dict(utils.os.environ, {"SANE_DEFAULT_DEVICE": "fujitsu:fi-6130dj:123456"}):
            utils.resolve_devices(devs)
        self.assertEqual(devs["fi6130"]["device"], "fujitsu:fi-6130dj:123456")

    def test_explicit_device_wins(self):
        devs = {"fi6130": {"device": "fujitsu:other"}}
        with mock.patch.dict(utils.os.environ, {"SANE_DEFAULT_DEVICE": "fujitsu:fi-6130dj:123456"}):
            utils.resolve_devices(devs)
        self.assertEqual(devs["fi6130"]["device"], "fujitsu:other")

    def test_no_device_anywhere_stops(self):
        with mock.patch.dict(utils.os.environ, {}, clear=True):
            with self.assertRaises(SystemExit):
                utils.resolve_devices({"fi6130": {"device": ""}})


class TestNotifyRemotePrepare(unittest.TestCase):
    def test_nothing_without_remote(self):
        with mock.patch.dict(utils.os.environ, {}, clear=True), \
             mock.patch.object(utils.sub, "run") as run:
            self.assertIsNone(utils.notify_remote_prepare())
        run.assert_not_called()

    def test_sends_prepare_to_notebook(self):
        env = {"PYSCAN_REMOTE": "user@192.0.2.10", "PYSCAN_REMOTE_KEY": "/k"}
        with mock.patch.dict(utils.os.environ, env, clear=True), \
             mock.patch.object(utils.sub, "run", return_value=fake_proc(stdout="ready")) as run, \
             mock.patch("builtins.print"):
            utils.notify_remote_prepare().join(5)
        cmd = run.call_args[0][0]
        self.assertEqual(cmd[-2:], ["user@192.0.2.10", "prepare"])
        self.assertIn("/k", cmd)
        self.assertIn("ConnectTimeout=3", cmd)

    def test_unreachable_notebook_is_only_logged(self):
        env = {"PYSCAN_REMOTE": "user@192.0.2.10"}
        with mock.patch.dict(utils.os.environ, env, clear=True), \
             mock.patch.object(utils.sub, "run", side_effect=utils.sub.TimeoutExpired("ssh", 15)), \
             mock.patch("builtins.print") as pr:
            utils.notify_remote_prepare().join(5)
        self.assertIn("failed", pr.call_args[0][0])


class TestShareButton(unittest.TestCase):
    """Send to (= "email" sensor) + function N runs the scan_FN command plus --share."""

    def make_scanner(self, share=True):
        sc = {
            "device": "fujitsu:fi-6130dj:123456",
            "sensors": "hardware",
            "actions": {"scan_F1": {"page-loaded": "yes", "scan": "yes", "function": "1"},
                        "scan_F2": {"page-loaded": "yes", "scan": "yes", "function": "2"}},
            "commandos": {"scan_F1": str(pathlib.Path(utils.__file__).resolve().parent) + "/scan_docs.sh [date] --mode color",
                          "scan_F2": str(pathlib.Path(utils.__file__).resolve().parent) + "/scan_docs.sh [date] --mode gray"},
        }
        if share:
            sc["share"] = {"button": "email", "replaces": "scan", "append": "--share"}
        return sc

    def run_with(self, sensors, scanner):
        with mock.patch.object(utils, "check", return_value=sensors), \
             mock.patch.object(utils.sub, "run") as run:
            utils.process(scanner)
        return [c[0][0][0] for c in run.call_args_list]

    def sensors(self, scan, email, function="2"):
        return {"page-loaded": {"value": "yes"}, "scan": {"value": scan},
                "email": {"value": email}, "function": {"value": function}}

    def test_scan_button_runs_plain_command(self):
        cmds = self.run_with(self.sensors("yes", "no"), self.make_scanner())
        self.assertEqual(len(cmds), 1)
        self.assertIn("--mode gray", cmds[0])
        self.assertNotIn("--share", cmds[0])

    def test_share_button_appends_share(self):
        cmds = self.run_with(self.sensors("no", "yes"), self.make_scanner())
        self.assertEqual(len(cmds), 1)
        self.assertTrue(cmds[0].endswith("--mode gray --share"))

    def test_both_buttons_run_only_once(self):
        cmds = self.run_with(self.sensors("yes", "yes"), self.make_scanner())
        self.assertEqual(len(cmds), 1)

    def test_share_button_ignored_without_share_table(self):
        cmds = self.run_with(self.sensors("no", "yes"), self.make_scanner(share=False))
        self.assertEqual(cmds, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
