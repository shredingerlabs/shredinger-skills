#!/usr/bin/env python3
"""Enumerate serial ports with the identity details esptool needs.

Covers /dev/ttyACM*, /dev/ttyUSB*, /dev/serial/by-id/*, /dev/hil/* passthrough
aliases, plus $ESP_SERIAL_GLOBS (colon-separated) and any extra glob
passed. For each port: sysfs idVendor:idProduct and a family-level hint.

Missing descriptors = esptool falls back to UART reset paths and OTG block
caps (hypervisor / socat / HIL passthrough quirk) — see esptool_vidpatch.py.

usage:
    probe_serial.py                     # one identity card per port
    probe_serial.py <glob>...           # extra port globs
    probe_serial.py --json              # machine-readable

Hints are family-level only — confirm the actual chip with esptool chip_id.
"""
import glob
import json
import os
import sys
from pathlib import Path

# Family-level hints only; the chip itself is confirmed by chip_id.
HINTS = {
    "303A:1001": "Espressif USB-Serial/JTAG (S3/C3/C6/H2/P4-class HWCDC)",
    "303A:0002": "Espressif USB-OTG CDC (S2-class)",
    "10C4:EA60": "CP210x USB-UART bridge",
    "1A86:7523": "CH340 USB-UART bridge",
    "0403:6001": "FTDI FT232 bridge",
    "0403:6010": "FTDI FT2232 bridge",
}

DEFAULT_GLOBS = ("/dev/ttyACM*", "/dev/ttyUSB*", "/dev/serial/by-id/*",
                 "/dev/hil/ttyACM*", "/dev/hil/ttyUSB*")  # /dev/hil* = passthrough rigs
# Extra namespaces (colon-separated), for rigs that expose ports elsewhere:
#   export ESP_SERIAL_GLOBS=/dev/mcu/tty*:/dev/espsn/*


def default_globs():
    extra = os.environ.get("ESP_SERIAL_GLOBS", "").split(":")
    return DEFAULT_GLOBS + tuple(g for g in extra if g)


def sysfs_devid(tty_basename: str):
    """(VID, PID) as upper-hex strings, or (None, None) when absent."""
    for cand in (f"/sys/class/tty/{tty_basename}/device",
                 f"/sys/class/tty/{tty_basename}/device/.."):
        iv = Path(cand) / "idVendor"
        if iv.exists():
            try:
                return (iv.read_text().strip().upper(),
                        (Path(cand) / "idProduct").read_text().strip().upper())
            except OSError:
                pass
    return (None, None)


def entries(extra=()):
    ports = []
    for pattern in tuple(default_globs()) + tuple(extra):
        ports.extend(glob.glob(pattern))
    out = []
    for port in sorted(set(ports)):
        link = Path(port)
        realpath = link.parent / link.readlink().name if link.is_symlink() else link
        vid, pid = sysfs_devid(realpath.name)
        if vid:
            hint = HINTS.get(f"{vid}:{pid}", "unknown VID:PID (confirm with chip_id)")
        else:
            hint = "no descriptors visible — esptool needs a patch (esptool_vidpatch.py)"
        out.append({"port": port, "realpath": str(realpath), "vid": vid, "pid": pid, "hint": hint})
    return out


def main(argv):
    is_json = "--json" in argv
    extra = [a for a in argv if not a.startswith("--")]
    rows = entries(extra)
    if is_json:
        print(json.dumps(rows, indent=2))
    elif rows:
        for r in rows:
            print(f"{r['port']} [{r['vid'] or '??'}:{r['pid'] or '??'}] {r['hint']}")
    else:
        print("no serial ports found (/dev/ttyACM*, /dev/ttyUSB*, /dev/serial/by-id/*)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
