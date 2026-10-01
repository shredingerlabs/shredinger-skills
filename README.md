# shredinger-skills

Agent skills for the [oc-sandbox](https://github.com/shredingerlabs/oc_sandbox/) container environment.

## Skills

- **`skills/hardware-in-loop/`** — announce, confirm, and verify the live hardware rig (MCU, scope, wiring) before any flash, upload, or test.
- **`skills/python-envs/`** — system pip is externally managed (PEP 668); install Python packages persistently in a venv under `~/project/.venv`.

Both skills assume the oc-sandbox container layout (e.g. `$HOME/project` is the only persistent path).
