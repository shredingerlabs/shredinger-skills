#!/usr/bin/env python3
"""esptool wrapper that restores VID/PID where descriptors are hidden.

Passthroughs (hypervisors, socat bridges, HIL shims) can expose the chip
without USB descriptors. esptool then falls back to classic UART reset timing
(it cannot take its USB-Serial/JTAG reset paths) and caps transfer block size:
a wedged or boot-looping chip may never be rescued that way. This wrapper
supplies the true VID:PID, in order:

  1. sysfs of the port's tty node    (read-only fact; present on most setups)
  2. ESP_VID / ESP_PID env vars      (hex, e.g. ESP_VID=0x303A ESP_PID=0x1001)
  3. otherwise fail fast non-Hil-namespace ports pass through unchanged (the
     original pyserial answer stands — UART bridges legitimately report theirs).

Usage identical to esptool; also usable as the `--esptool` target of Arduino
core flashers (must be `chmod +x`; executes via its shebang). Show the mapping
without touching any port:

    esptool_vidpatch.py --show /dev/ttyACM0 [/dev/hil/ttyACM1 ...]
"""
import os
import sys
from pathlib import Path

import esptool.loader as L  # noqa: E402

_orig_get_port_vid_pid = L.get_port_vid_pid


def sysfs_vidpid(port: str):
    """(vid, pid) ints from sysfs, or None when the tty has no USB ids."""
    name = Path(str(port)).name
    for cand in (f"/sys/class/tty/{name}/device", f"/sys/class/tty/{name}/device/.."):
        iv = Path(cand) / "idVendor"
        if iv.exists():
            try:
                return (int(iv.read_text().strip(), 16),
                        int((Path(cand) / "idProduct").read_text().strip(), 16))
            except (OSError, ValueError):
                return None
    return None


def resolve(port: str):
    """((vid, pid), source) or ((None, None), 'none') — never guess."""
    s = sysfs_vidpid(port)
    if s is not None:
        return s, "sysfs"
    env = (os.environ.get("ESP_VID"), os.environ.get("ESP_PID"))
    if all(env):
        return (int(env[0], 16), int(env[1], 16)), "env"
    return (None, None), "none"


def hil_hint(port: str):
    sys.exit(
        f"{port}: no VID/PID from sysfs and no ESP_VID/ESP_PID set.\n"
        "  This passthrough hides USB descriptors, so esptool cannot take its USB-JTAG\n"
        "  reset paths on a wedged/boot-looping chip. Fix either way:\n"
        "    export ESP_VID=0x303A ESP_PID=0x1001   # Espressif USB-Serial/JTAG (HWCDC)\n"
        "  or use the rig-specific wrapper when one exists (esp32-bench-flash skill)."
    )


def _patched_get_port_vid_pid(port, *args, **kwargs):
    (vid, pid), source = resolve(str(port))
    if source == "sysfs":
        return (vid, pid)
    if source == "env":
        return (vid, pid)
    if str(port).startswith("/dev/hil"):
        hil_hint(str(port))
    print(f"# VID/PID unavailable for {port} — esptool will use UART reset paths; "
          "export ESP_VID/ESP_PID if this chip needs USB-JTAG resets", file=sys.stderr)
    return _orig_get_port_vid_pid(port, *args, **kwargs)


L.get_port_vid_pid = _patched_get_port_vid_pid
try:  # covers modules that imported the name directly
    import esp_pylib.serial_ports as _sp

    _sp.get_port_vid_pid = _patched_get_port_vid_pid
except Exception:
    pass

import esptool  # noqa: E402


def main():
    argv = sys.argv[1:]
    if argv and argv[0] == "--show":
        for port in argv[1:] or ["(no ports named)"]:
            (ids, source) = resolve(port) if not port.startswith("(") else ((None, None), "none")
            print(f"{port}: {ids} via {source}")
        return 0
    sys.argv[1:] = argv
    esptool._main()


if __name__ == "__main__":
    main()
