---
name: python-envs
description: Use when installing or running Python packages in this container. System pip is externally managed (PEP 668), so pip install fails — create or reuse a persistent venv in ~/workspace instead. Trigger on: pip, package install, ModuleNotFoundError, python3 -m pip, venv, or requirements.
---

# Python Environments

This container's system Python is externally managed (PEP 668): bare `pip install` fails with `externally-managed-environment`. The persistent fix is a venv in `~/workspace` — files under `$HOME/workspace` survive across sessions in this container, so packages installed there are installed for good. Nothing else persists: not `$HOME` outside the workspace, not `/tmp`.

## The loop

### 1. Reuse or create `~/workspace/.venv`

One shared venv for the container lives at `~/workspace/.venv`. Check it exists:

```bash
ls ~/workspace/.venv/bin/python
```

Missing → create it once, then keep it out of version control:

```bash
python3 -m venv ~/workspace/.venv
```

If the project is git-managed and `.venv/` isn't already ignored, add it to `.gitignore`. A venv directory is tens of thousands of files no repo wants.

A project needing isolated dependencies may create its own venv next to the code instead; the persistent-location rule is unchanged — under `~/workspace`, and git-ignored.

### 2. Install via the venv's pip

Call pip by its path — activation is optional:

```bash
~/workspace/.venv/bin/pip install <package>
```

### 3. Run via the venv's python

```bash
~/workspace/.venv/bin/python script.py
~/workspace/.venv/bin/python -m pytest
```

Done when the package both installs and imports through `~/workspace/.venv/bin/python`. If a step fails on a fresh venv, assume stale state: delete `~/workspace/.venv`, recreate, reinstall.

## Gotchas

- `python` without a venv resolves to system Python without the installed packages — use the venv's interpreter by path.
- `pip --user` installs hit the same externally-managed wall as system pip; the venv is the way.
