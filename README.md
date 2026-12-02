# shredinger-skills

Agent skills for the [oc-sandbox](https://github.com/shredingerlabs/oc_sandbox/) container environment.

## Skills

- **`skills/esp-flash/`** — flash, detect/reset, and serial-capture any Espressif ESP board via esptool wrapper scripts; board-agnostic, pairs with `hardware-in-loop`.
- **`skills/hardware-in-loop/`** — announce, confirm, and verify the live hardware rig (MCU, scope, wiring) before any flash, upload, or test. Assumes HIL mode is already set up; run `setup-hardware-in-loop` when `/dev/hil` is missing or empty.
- **`skills/setup-hardware-in-loop/`** — first-time HIL mode setup: materialize the udev rule, walk the user through the host-side install, enable the mode, fix permissions.
- **`skills/python-envs/`** — system pip is externally managed (PEP 668); install Python packages persistently in a venv under `~/workspace/.venv`.

All skills assume the oc-sandbox container layout: only `$HOME/workspace` persists, and HIL rig devices appear under `/dev/hil` — never the host's `/dev/ttyACM*` directly.
