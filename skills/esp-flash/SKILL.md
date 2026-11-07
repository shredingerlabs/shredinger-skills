---
name: esp-flash
description: Use when flashing or re-flashing any Espressif ESP board (ESP32, S2, S3, C2, C3, C5, C6, H2, P4, 8266), when detecting/resetting a chip with esptool, rescuing a boot-looped or wedged board, putting a board into download mode, or capturing its serial boot console. Trigger on: ESP32, esptool, chip_id, arduino-cli upload, ESP-IDF flash, boot-loop, download mode, BOOT button, serial monitor/capture, VID/PID.
---

# ESP boards — flash / reset / capture (board-agnostic)

esptool 5.x + pyserial cover the ESP8266/ESP32 family here. Rig-agnostic: any
/dev/tty*or passthrough alias. Rig-specific variants of these flows (bench
watches, HIL shim) live in `esp32-bench-flash`. Any rig touch → invoke
`hardware-in-loop` first. Scripts live in `scripts/` next to this file; the
skill dir is EPHEMERAL — durable master is `build/esp-flash/skill/` under
`/home/dev/project` (restore steps in its `README.md`).

## Identify the port — `scripts/probe_serial.py`

```
skills/esp-flash/scripts/probe_serial.py            # one identity card per port
skills/esp-flash/scripts/probe_serial.py /dev/hil/ttyACM*   # include passthrough aliases
```

Cards list VID:PID from sysfs plus a family hint (Espressif USB-Serial/JTAG,
USB-OTG CDC, CP210x/CH340/FTDI bridges). Hints are family-level only — confirm
the chip itself with `chip_id`. One candidate → use it; many → filter
(`--port-filter vid=/pid=/serial=` is native to esptool 5); still ambiguous →
ask the user, never guess.

## Detect / reset the chip

```
skills/esp-flash/scripts/esptool_flash.sh chip-id --port /dev/ttyACM0
```

`chip_id` resets the chip (hard-reset after). Non-zero after `--tries` tries →
fail fast, then interpret: BOOT state? (ask the user); wedged/boot-loop image?
(reflash, keep-law); port flap? (re-plug, confirm rig).

## Flash

Use the board's own build system when it has one: `arduino-cli upload --fqbn …`
or `idf.py flash` (they know offsets/partitions). Driving esptool by hand:

```
skills/esp-flash/scripts/esptool_flash.sh --port <port> [--chip <chip>] write-flash \
  [offsets..., bootloader/partition/app/boot_app0 per the build layout]
```

On `write-flash` the script applies the keep-law unless the user's own args
already carry values. For Arduino ESP32 layouts prefer the core's
`tools/flasher.py --esptool <wrapper> --build-dir <build> --no-fast-flash`
(canonical pattern proven in `esp32-bench-flash`).

Done when: exit 0, then `reset_capture.py --port <port>` shows the board's own
banner (marker of success is firmware-specific — ask or check the sketch).

## Reset + capture — `scripts/reset_capture.py`

```
skills/esp-flash/scripts/reset_capture.py --port /dev/ttyACM0 --out /tmp/opencode/boot.log
skills/esp-flash/scripts/reset_capture.py --port /dev/ttyACM0 --expect 'MicroPython v' --seconds 40
skills/esp-flash/scripts/reset_capture.py --port /dev/ttyACM0 --no-reset    # stream a running board
```

Done when: `--expect` marker(s) seen (exit 0), or data captured without them
(exit 0 with a no-marker note). Built-in notices: `rst:` reset lines echoed,
`Guru Meditation` → panic, `waiting for download` → BOOT law, `MicroPython v` →
MP firmware (extend the window with `--marker "Type \"help()\""`).

## The laws

- **VID/PID law** — descriptors can be hidden (hypervisors, socat, HIL shims).
  esptool then falls back to UART reset timing and OTG block caps: a wedged chip
  may never be rescued. `scripts/esptool_vidpatch.py` restores the truth:
  sysfs idVendor/idProduct first, then `ESP_VID`/`ESP_PID` env (hex), else fail
  fast with the fix. It is the `--esptool` target for core flashers too.
- **`keep` law** — when hand-writing a boot bundle (bootloader/partitions/app),
  always `--flash-mode keep --flash-freq keep --flash-size keep` unless you know
  the board's exact parameters. Hand-set values have truncated the boot image
  signature → boot-loop (`TG0WDT_SYS_RST`-style restarts). Broken image
  recovery: re-flash keep over the same layout — no erase. Erase is destructive:
  only with explicit user approval (it destroys config/secrets).
- **BOOT law** — download mode is strapped: hold the board's BOOT pin, tap
  RESET/EN, release BOOT. The pin is family-specific (GPIO0 on ESP32/S2/S3, GPIO9
  on most C-series — read the silkscreen; every board labels it BOOT/IO0/IO9).
  While held (or after flashing with BOOT held) the chip pins into
  `rst:0x… DOWNLOAD … waiting for download` until the user releases and
  power-cycles. When output is silent and you expect a boot banner: ASK for the
  BOOT state before anything else.
- **handle-death law** — a fresh serial handle DIES when the chip's USB-Serial/
  JTAG port re-enumerates on reset (`device disconnected or multiple access`);
  classic UART bridges (CP210x/CH340) keep the port. The open-retry loop in
  `reset_capture.py` is load-bearing — keep it when editing.

## Secrets

Variant firmware builds (per device/per environment): sketch sources with
credentials live in a gitignored build tree; compile reads them, scripts never
print or embed credentials/PSKs — redact anything copied that names them.
