---
name: setup-hardware-in-loop
description: Use when setting up hardware-in-the-loop (HIL) mode — first-time bench setup, the rig not visible in the container (/dev/hil missing or empty), USB/serial permission errors (nobody:nogroup, LIBUSB_ERROR_ACCESS, PermissionError on the scope), or the user asks to enable HIL mode. Embeds the udev rule template, materializes it into the workspace, and walks the user through the host-side install step by step. Pairs with hardware-in-loop, which assumes HIL mode already works.
---

# Setup: Hardware in the Loop

HIL mode is a **start-time workspace mode**: host-side udev rules create device
nodes under `/dev/hil` (serial MCUs) plus a `/dev/scope0` bus anchor (PicoScope),
and the sandbox start mounts them live into the container. This skill sets that
up. The agent **cannot do the host-side steps itself** — it materializes files,
tells the user exactly what to run on the host, and verifies the container side
after each step.

Work top to bottom. Every step is idempotent: check first, skip what's done.
After every user step, verify from inside the container before moving on.

## State check (run first)

Container-side, by the agent:

```bash
ls -l /dev/hil/ 2>/dev/null          # serial nodes: HIL mode on + rule active + device seen
ls -ld /dev/bus/usb/* 2>/dev/null    # mounted scope bus dir (libusb access)
command -v mpremote esptool          # toolchain units present
```

- `/dev/hil` with nodes → HIL works. Only fix the specific gap.
- `/dev/hil` missing → the rule isn't installed on the host, HIL mode is off, or
  no device has ever been plugged in. The user-side steps below disambiguate.
- `<workspace>/hil-setup.md` may exist from a previous run — read it first; it
  records what was installed, which IDs, which ports.

## 1. Preflight

- **Linux host only.** HIL mode doesn't support macOS (QEMU provider only) or
  WSL2 (needs manual `usbipd-win` attach). If the host isn't Linux, say so and stop.
- Ask the user for the rig inventory — which MCU board(s) and scope — and for
  the host's `lsusb` output (`vendor:product` IDs). The template's scope rule
  assumes PicoScope 2000 (`0ce9:1007`); the serial rules are generic (all
  `ttyUSB*`/`ttyACM*`).

## 2. Materialize the udev rule

Copy the template that ships next to this SKILL.md
(`~/.config/opencode/skills/setup-hardware-in-loop/99-hil.rules`) to
`<workspace>/udev/99-hil.rules`, creating `udev/` if needed.

- The workspace copy is the **canonical, editable** one. Never edit
  `dist/udev/99-hil.rules` — it's product-managed and overwritten on update.
- If `<workspace>/udev/99-hil.rules` already exists, diff it against the
  template and ask the user — never overwrite their edited IDs.

## 3. Adjust IDs (user reports, agent edits)

Ask the user to run `lsusb` on the **host** and read back the rig's
`vendor:product` lines. Edit the workspace copy:

- Scope rule (`idVendor`/`idProduct`): only if the scope isn't a PicoScope 2000.
- Serial rules (`ttyUSB*`/`ttyACM*`): usually nothing to change — they match all
  USB serial devices.
- If several identical boards share one port, the template's header comment
  explains the per-board rule workaround.

## 4. Install the rule on the host (user)

Tell the user to run **on the host**, from the workspace directory:

```bash
sudo cp udev/99-hil.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules
sudo udevadm trigger
ls -l /dev/scope0 /dev/hil/    # host-side verify; empty /dev/hil is fine until replug
```

If `/dev/hil/` is still empty, have the user unplug and replug the board
(the rule fires on the ADD event), then re-check.

## 5. Enable HIL mode (user)

Start-time flag; enabling it restarts the sandbox (the session continues after
the restart — have the user say "continue" afterwards).

- WebUI/TUI: **Workspace Settings → Modes → HIL**. Selecting any hardware
  toolchain presets this toggle.
- CLI: start the workspace with `--hil_mode`.

## 6. Permissions (only if needed)

If devices show up as `nobody:nogroup` in the container (`PermissionError`,
`LIBUSB_ERROR_ACCESS`), the host `dialout` GID (20) isn't mapped into the
rootless user namespace. User, **on the host**:

```bash
echo "$(id -un):20:1" | sudo tee -a /etc/subgid   # persistent; then re-login + restart
```

One-session alternative (resets on replug): `sudo chmod a+rw /dev/bus/usb/XXX/YYY`.

## 7. Tools (check and point)

`mpremote`/`esptool` (MicroPython), `libusb` (scope), `arduino-cli`/`pio` come
from the workspace's **toolchain units** and only apply on a restart, never
live. If a needed tool is missing, name the units the rig needs (e.g.
`micropython`, `usb`, `picoscope`) and point the user at
**Workspace Settings → Toolchains**. Don't install anything here.

## 8. Verify from the container

```bash
ls -l /dev/hil/                                    # nodes exist, group-readable
ls -ld /dev/bus/usb/* 2>/dev/null                  # scope bus mounted
mpremote connect /dev/hil/<node> exec "import sys; print(sys.implementation.version)"
```

Prefer the stable symlink (`/dev/hil/<VID>_<MODEL>_<SERIAL>`) over the kernel
name — it survives replug. Once a version string comes back, hand over to the
[hardware-in-loop](../hardware-in-loop/SKILL.md) skill: run its loop from
step 1 (announce the rig).

## 9. Record the setup

Write or update `<workspace>/hil-setup.md`: date, rule installed (which IDs),
subgid fix applied (yes/no), HIL mode enabled, toolchain units, device symlinks
and ports seen. This is what `hardware-in-loop`'s verification compares against
next session.
