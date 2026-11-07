#!/usr/bin/env python3
"""Reset an Espressif board and capture its serial boot output (board-agnostic).

Nothing board-specific is hardcoded: defaults stream the boot and read from
what the ROM/firmware actually prints. A fresh serial handle DIES when the
chip's USB-Serial/JTAG port re-enumerates on reset — the open-retry loop below
is load-bearing (classic UART bridges keep the port; USB-Serial/JTAG does not,
so the retry reopens until it settles).

1. `chip_id` via scripts/esptool_vidpatch.py (VID/PID law; resets the chip,
   hard-reset after). `--tries` consecutive failures -> fail fast, never a
   retry-storm (shims flap when the chip boot-loops).
2. Opens the port with the open-retry loop and streams the boot.
3. Extends the window +10 s on every `--marker` and each built-in event
   (`Guru Meditation`, `waiting for download`, `MicroPython v`).

usage:
    reset_capture.py --port /dev/ttyACM0 --out /tmp/opencode/boot.log
    reset_capture.py --port /dev/ttyACM0 --expect 'MicroPython v' --seconds 40
    reset_capture.py --port /dev/ttyACM0 --no-reset      # stream a running board
    reset_capture.py                                     # exactly-one-device auto-detect
Options:
    --chip <esptool>  esp8266/esp32/esp32s3/esp32c3/… (default: esptool auto-detect)
    --baud N          chip_id baud (default 460800)
    --marker TEXT     extra +10 s event marker (repeatable)
    --expect TEXT     required marker: exit 0 only when seen (repeatable)
    --seconds N       base capture window, default 75 (ROM boot + firmware banner)
    --tries N         chip_id attempts before failing fast, default 2
    --espvid/--esppid forward as ESP_VID/ESP_PID when sysfs has no descriptors —
                      better exported in the environment (esptool_vidpatch.py)
"""
import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import serial  # noqa: E402
from probe_serial import entries  # noqa: E402

# Built-in events (universal strings of the ESP32-family ROM + common runtimes).
BUILTIN_MARKERS = (
    b"rst:0x",                 # ROM reset-reason line — a boot happened
    b"Guru Meditation",        # panic
    b"waiting for download",   # BOOT law: pinned in download mode
    b"MicroPython v",          # MP firmware banner
)

EXTEND_SECONDS = 10


def resolve_port(args):
    """Explicit port wins; else the one real device present; else fail with the list."""
    if args.port:
        return args.port
    rows = entries()
    seen, devices = set(), []
    for row in rows:
        if row["realpath"] in seen:
            continue
        seen.add(row["realpath"])
        devices.append(row)
    if len(devices) == 1:
        port = devices[0]["realpath"] or devices[0]["port"]
        print(f"# auto-detected port: {port}")
        return port
    if not devices:
        sys.exit("no serial ports found — plug the board in / run probe_serial.py")
    sys.exit("several ports present — pass --port explicitly (probe_serial.py prints the cards)")


def fail_fast(tries, port):
    sys.exit(
        f"chip_id failed {tries} consecutive times on {port} — FAILING FAST.\n"
        "  - BOOT held? The chip is then pinned in 'rst:0x… DOWNLOAD … waiting for download'.\n"
        "    ASK the user for the BOOT state; they release BOOT and power-cycle (re-plug;\n"
        "    no reset button on many boards).\n"
        "  - Wedged/boot-looping image? Re-flash with all-`keep` over the same layout (no erase).\n"
        "  - Descriptors hidden (HIL shim/hypervisor/socat)? See the esptool_vidpatch.py doc:\n"
        "    export ESP_VID/ESP_PID (hex) and retry sparingly, or re-plug the rig.\n"
        "  - After any BOOT-state or rig change, re-confirm with hardware-in-loop."
    )


def chip_id(port, chip, baud, tries):
    """Run esptool chip_id through the VID/PID wrapper, fail fast after --tries."""
    cmd = [
        sys.executable, str(HERE / "esptool_vidpatch.py"),
        "--port", port, "--baud", str(baud), "--after", "hard-reset", "chip_id",
    ]
    if chip:
        cmd[3:3] = ["--chip", chip]
    for n in range(1, tries + 1):
        print(f"# chip_id try {n}/{tries} on {port}", flush=True)
        try:
            run = subprocess.run(cmd, capture_output=True, timeout=90, env=os.environ)
        except subprocess.TimeoutExpired:
            continue
        if run.returncode == 0:
            for line in run.stdout.decode(errors="replace").splitlines():
                text = line.strip()
                if any(k in text for k in ("Chip is", "MAC:", "Crystal is", "USB mode")):
                    print(f"# {text}")
            return
        err = run.stderr.decode(errors="replace").strip()
        if err:
            print(f"# esptool said: {err.splitlines()[-1]}")
    fail_fast(tries, port)


def capture(port, out: Path | None, seconds: int, extra_markers):
    t_end = time.time() + 30
    s = None
    while time.time() < t_end and s is None:
        try:
            s = serial.Serial(port, 115200, timeout=0.5)
        except Exception:
            time.sleep(0.05)
    if not s:
        sys.exit(f"no port after reset: {port}")

    sink = out.open("wb") if out else None
    markers = [bytes(m, "utf-8") for m in extra_markers] + list(BUILTIN_MARKERS)
    buf = b""

    def push(d: bytes) -> None:
        print(d.decode(errors="replace"), end="", flush=True)
        if sink:
            sink.write(d)
            sink.flush()

    t_end = max(t_end, time.time() + seconds)
    while time.time() < t_end:
        try:
            d = s.read(4096)
        except Exception:
            try:
                s.close()
            except Exception:
                pass
            time.sleep(0.1)
            try:
                s = serial.Serial(port, 115200, timeout=0.5)
            except Exception:
                continue
            continue
        if d:
            push(d)
            buf += d
            if any(m in buf for m in markers):
                t_end = max(t_end, time.time() + EXTEND_SECONDS)
    s.close()
    if sink:
        sink.close()
        print(f"\n# transcript saved: {out}")
    return buf


def report(buf: bytes, expects):
    print()
    if b"waiting for download" in buf:
        print("# BOOT law: chip is pinned in DOWNLOAD mode — ask the user to release BOOT")
        print("#   and power-cycle (re-plug; no reset button on many boards).")
    if b"Guru Meditation" in buf:
        print("# panic captured ('Guru Meditation Error') — grab the traceback from the transcript.")
    if not buf.strip():
        print("# nothing captured — output was likely missed across re-enumeration; rerun.")
        return
    missing = [e for e in expects if bytes(e, "utf-8") not in buf]
    if missing:
        print(f"# expected markers NOT seen: {missing}")
    elif expects:
        print(f"# expected markers all seen: {expects}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port")
    ap.add_argument("--chip")
    ap.add_argument("--baud", type=int, default=460800)
    ap.add_argument("--no-reset", action="store_true", help="skip chip_id, just open and stream")
    ap.add_argument("--marker", action="append", default=[], help="extra +10 s event marker")
    ap.add_argument("--expect", action="append", default=[], help="required marker (exit 0 only if seen)")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--seconds", type=int, default=75)
    ap.add_argument("--tries", type=int, default=2)
    ap.add_argument("--espvid", help="ESP_VID override (hex) for esptool_vidpatch")
    ap.add_argument("--esppid", help="ESP_PID override (hex) for esptool_vidpatch")
    args = ap.parse_args()

    if args.espvid:
        os.environ["ESP_VID"] = args.espvid
    if args.esppid:
        os.environ["ESP_PID"] = args.esppid
    port = resolve_port(args)
    if not args.no_reset:
        chip_id(port, args.chip, args.baud, args.tries)
    buf = capture(port, args.out, args.seconds, args.marker)
    report(buf, args.expect)
    if not args.expect:
        sys.exit(0 if buf.strip() else 2)
    ok = all(bytes(e, "utf-8") in buf for e in args.expect)
    sys.exit(0 if ok else 2)


if __name__ == "__main__":
    main()
