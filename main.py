#! /usr/bin/env python

import pathlib
import tomlkit
import time

from utils import get_all_scanners, process

if __name__ == "__main__":
    # todo: argparse devices.toml
    devices_toml = str(pathlib.Path(__file__).resolve().parent / "devices.toml")

    # todo: argparse scan_interval
    scan_interval = 1  # seconds

    # LIST OF DEVICES
    with open(devices_toml, "r") as devices_file:
        devices = tomlkit.load(devices_file)
    print(devices)

    # Poll forever. A transient error in one iteration (scanner unplugged,
    # scanimage hiccup) is logged and skipped - it must not kill the daemon.
    try:
        while True:
            try:
                avail = get_all_scanners()
                for scanner in devices.values():
                    if isinstance(scanner, dict) and scanner.get("device") in avail:
                        process(scanner)
            except Exception as e:
                print(f"loop error: {e}")

            time.sleep(scan_interval)
    except KeyboardInterrupt:
        print("stopped")

    exit(0)
