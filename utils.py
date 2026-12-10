import subprocess as sub
from subprocess import PIPE

import re
import pathlib
import time
import os
import threading
from datetime import datetime


def get_all_scanners():
    # run a subprocess to scanimages as formatted list: return only device-name
    proc = sub.run(
        ["scanimage -f %d%n"],
        capture_output=True,
        text=True,
        shell=True,
    )

    # scanimage prints harmless warnings to stderr even on success;
    # only treat it as a failure if nothing usable came back.
    if proc.returncode != 0 and not proc.stdout.strip():
        print(proc.stderr.strip())
        return []

    return [d for d in proc.stdout.split("\n") if d.strip()]


def init_scanner(scanner: dict) -> bool:
    """Send the settings from devices.toml "init" (e.g. "--sleeptimer 60") once when the scanner
    appears. scanimage -n sets the options and exits without scanning. Retried a few times:
    pyScan's own poll may hold the device for a moment."""
    opts = scanner.get("init")
    if not opts:
        return True
    for _ in range(3):
        proc = sub.run([f'scanimage -d {scanner["device"]} {opts} -n'],
                       capture_output=True, text=True, shell=True)
        if proc.returncode == 0:
            print(f'init {scanner["device"]}: {opts}')
            return True
        time.sleep(1)
    print(f'init {scanner["device"]} failed: {proc.stderr.strip()}')
    return False


def resolve_devices(devices) -> None:
    """A scanner table without "device" (or with an empty one) uses $SANE_DEFAULT_DEVICE,
    so devices.toml carries no serial number and works for any scanner of the same model."""
    default = os.environ.get("SANE_DEFAULT_DEVICE", "")
    for scanner in devices.values():
        if isinstance(scanner, dict) and not scanner.get("device"):
            if not default:
                raise SystemExit("devices.toml: no device and SANE_DEFAULT_DEVICE not set "
                                 "(see scanimage -L)")
            scanner["device"] = default


def notify_remote_prepare():
    """Scanner just appeared: tell the OCR notebook (PYSCAN_REMOTE) to get ready - it shows a
    desktop notification and warns if it is short on RAM. Fire-and-forget in a thread with a
    short timeout: an absent or sleeping notebook must never delay scanning."""
    remote = os.environ.get("PYSCAN_REMOTE")
    if not remote:
        return None
    key = os.environ.get("PYSCAN_REMOTE_KEY", os.path.expanduser("~/.ssh/pyscan_notebook"))
    cmd = ["ssh", "-i", key, "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes",
           "-o", "ConnectTimeout=3", remote, "prepare"]

    def run():
        try:
            proc = sub.run(cmd, capture_output=True, text=True, timeout=15, stdin=sub.DEVNULL)
            print(f"notebook prepare: {(proc.stdout or proc.stderr).strip() or proc.returncode}")
        except Exception as e:  # timeout, ssh missing, ...
            print(f"notebook prepare failed: {e}")

    t = threading.Thread(target=run, daemon=True)
    t.start()
    return t


def line_to_dict(x: str):
    regexp = r'--(?P<key>[a-z0-9-]*)[ \[](?P<info>.*?)[\] ]*?\[(?P<value>.*?)\] ?(?P<group>\[.*\])?'

    m = re.match(regexp, x)
    return m.groupdict() if m else None


def check(scanner: dict):

    proc = sub.run(
        [f'scanimage -d {scanner["device"]} -A --format="pnm"'],
        capture_output=True,
        text=True,
        shell=True,
    )

    # -A (list all options) returns its data on stdout; stderr is noise.
    # Only bail if the command truly failed with no output to parse.
    if proc.returncode != 0 and not proc.stdout.strip():
        print(proc.stderr.strip())
        return "error"

    status = proc.stdout.split("\n")

    sensors = [
        d
        for d in (line_to_dict(x.strip(" ")) for x in status if scanner["sensors"] in x)
        if d is not None  # drop lines the regex didn't match
    ]

    sensors_dict = {item['key']: item for item in sensors}

    if len(sensors_dict) == 0:
        return status

    return sensors_dict


def _expand(commando: str) -> str:
    """Substitute placeholders the devices.toml documents but never got replaced.
    [date]/[datetime] -> a unique timestamp so successive scans don't overwrite;
    [dir] -> this script's folder, so devices.toml works on every machine."""
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    return (commando
            .replace("[dir]", str(pathlib.Path(__file__).resolve().parent))
            .replace("[datetime]", stamp)
            .replace("[date]", stamp))


def __create_device_toml__():
    # run scanimage -L

    # if scanners found, create a document named "scanners.toml"
    # if such a document exists, name "scanners_DATETIME.toml"

    doc = tomlkit.document()
    doc.add(tomlkit.comment("SCANNER-List from SANE"))
    doc.add(tomlkit.nl)

    doc["title"] = "devices"


def check_devices():

    proc = sub.run(
        ["lsusb"],
        capture_output=True,
        text=True,
        shell=True,
    )

    if proc.returncode != 0:
        print(proc.stderr.strip())
        return "error"

    return proc.stdout.split("\n")


def _trigger_sets(action, share):
    """Yield (triggers, extra_args) for one action: the action as written, and - when
    devices.toml has a [<scanner>.share] table - the same action fired by the share button
    (e.g. "email" = "Send to" on the fi-6130) instead of the scan button, with extra args
    appended to the command (e.g. "--share")."""
    yield dict(action), ""
    if share:
        replaces, button = share.get("replaces", "scan"), share["button"]
        if replaces in action:
            alt = {(button if k == replaces else k): v for k, v in action.items()}
            yield alt, " " + share.get("append", "").strip()


def _value(status, key):
    return (status.get(key) or {}).get("value")


def _log_unmatched_press(status, scanner):
    """A button (scan, or the share button) pressed with paper loaded but no action fits, e.g.
    the panel on C (= function 10) with no scan_F10 in devices.toml: say so instead of doing
    nothing silently."""
    buttons = ["scan"] + ([scanner["share"]["button"]] if scanner.get("share") else [])
    pressed = [b for b in buttons if _value(status, b) == "yes"]
    if pressed and _value(status, "page-loaded") == "yes":
        print(f'no action for function {_value(status, "function")} ({"+".join(pressed)} pressed)')


def process(scanner):
    status = check(scanner)

    # check() can return "error" (str) or raw lines (list) when it can't read
    # sensors; without a sensor dict there's nothing to match against.
    if not isinstance(status, dict):
        return

    script_dir = str(pathlib.Path(__file__).resolve().parent) + "/"
    try:
        matched = False
        for action_name, action in scanner["actions"].items():
            for triggers, extra in _trigger_sets(action, scanner.get("share")):

                matching_triggers = [
                    (status.get(key) or {}).get("value") == value
                    for key, value in triggers.items()
                ]
                if not (matching_triggers and all(matching_triggers)):
                    continue

                action_commando = _expand(scanner["commandos"][action_name]) + extra.rstrip()
                print(f'action {action_name}{" (share)" if extra else ""}: run {action_commando}')

                if action_commando.startswith(("scanimage", script_dir)):
                    # run() blocks until the whole ADF stack is scanned, which
                    # also debounces the 1-second poll loop (no overlapping scans
                    # while paper is still loaded / the button still pressed).
                    sub.run([action_commando], shell=True)
                matched = True
                break  # one press = one run, even if both buttons read "yes"

        if not matched:
            _log_unmatched_press(status, scanner)

    except Exception as e:
        # print(status)
        print(f"Error: {e}")


def __backup__():
    A4_WIDTH, A4_HEIGHT = 210, 297

    scanjob = {
        # standard
        "source": ["ADF Front", "ADF Back", "ADF Duplex"][-1],
        "mode": ["Lineart", "Halftone", "Gray", "Color"][-1],
        "resolution": 300,  # 50..600 dpi
        # geometry
        "page-width": A4_WIDTH,
        "page-height": A4_HEIGHT,
        # enhancement
        "brightness": 0,
        "contrast": 0,
        "threshold": 0,
        "rif": ["yes", "no"][1],  # reverse-image-format
        # advanced
        # todo or not todo
    }

    return
