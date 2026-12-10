#! /usr/bin/env python

import pathlib
import tomlkit
import time

from utils import get_all_scanners, init_scanner, notify_remote_prepare, process, resolve_devices

if __name__ == "__main__":
    # todo: argparse devices.toml
    devices_toml = str(pathlib.Path(__file__).resolve().parent / "devices.toml")

    # todo: argparse scan_interval
    scan_interval = 1  # seconds

    # LIST OF DEVICES
    with open(devices_toml, "r") as devices_file:
        devices = tomlkit.load(devices_file)
    resolve_devices(devices)  # empty device -> $SANE_DEFAULT_DEVICE
    print(devices)

    # Poll forever. A transient error in one iteration (scanner unplugged,
    # scanimage hiccup) is logged and skipped - it must not kill the daemon.
    try:
        initialized = set()  # devices whose "init" settings were sent since they appeared
        while True:
            try:
                avail = get_all_scanners()
                for scanner in devices.values():
                    if not isinstance(scanner, dict):
                        continue
                    dev = scanner.get("device")
                    if dev not in avail:
                        initialized.discard(dev)  # gone (switched off): send init again next time
                        continue
                    if dev not in initialized:
                        init_scanner(scanner)  # failure is logged; scanning still works
                        notify_remote_prepare()  # OCR notebook: notification + RAM check, async
                        initialized.add(dev)
                    process(scanner)
            except Exception as e:
                print(f"loop error: {e}")

            time.sleep(scan_interval)
    except KeyboardInterrupt:
        print("stopped")

    exit(0)
