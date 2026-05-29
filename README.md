# recover-codex-sessions-skill

A Codex skill for recovering interrupted or stale macOS Terminal sessions and resuming the right project conversations after API key, base URL, or shell environment changes.

## What It Does

`recover-windows` helps a new Codex window inspect old macOS Terminal tabs, map each tab to its live Codex process and session file, and reopen the correct `codex resume` commands.

It is useful when:

- You changed `OPENAI_API_KEY`, `OPENAI_BASE_URL`, or other shell environment settings.
- Existing Codex windows keep using stale API settings.
- Multiple Terminal tabs or windows are open and it is unclear which session belongs to which project.
- A project was half-finished in an old window and you want a new window to continue from the correct conversation.
- You want to recreate active Codex windows, then optionally stop and close the stale ones.

## Contents

```text
recover-windows/
  SKILL.md
  agents/openai.yaml
  scripts/restore_codex_windows.py
```

## Requirements

- macOS Terminal.app
- Python 3
- Codex CLI available as `codex`
- Codex session files under `~/.codex/sessions`

The bundled script uses AppleScript, `ps`, `lsof`, and `codex resume`.

## Install

Copy the skill folder into your Codex skills directory:

```bash
mkdir -p ~/.codex/skills
cp -R recover-windows ~/.codex/skills/recover-windows
```

Then start a new Codex session and ask it to use `$recover-windows`.

## Usage

List recoverable windows first:

```bash
cd ~/.codex/skills/recover-windows
python3 scripts/restore_codex_windows.py list
```

Restore selected windows:

```bash
python3 scripts/restore_codex_windows.py restore \
  --window-id 12345 \
  --prompt "Continue the current project with the updated API environment."
```

Restore every recoverable Codex window while keeping the current control window open:

```bash
python3 scripts/restore_codex_windows.py restore \
  --all-codex \
  --exclude-window-id 12345 \
  --prompt "Continue the current project with the updated API environment."
```

Opt in to bypass mode only on a trusted local machine:

```bash
python3 scripts/restore_codex_windows.py restore \
  --all-codex \
  --exclude-window-id 12345 \
  --bypass-approvals-and-sandbox
```

Only close old windows after the restored windows look correct:

```bash
python3 scripts/restore_codex_windows.py restore \
  --all-codex \
  --exclude-window-id 12345 \
  --stop-old \
  --close-old
```

## Safety Notes

- Always run `list` before `restore`.
- Exclude the current control window when restoring multiple windows.
- The default restore mode does not bypass Codex approvals or sandboxing.
- Use `--bypass-approvals-and-sandbox` only when you explicitly want that behavior on your own trusted machine.
- Do not use `--stop-old` or `--close-old` until the mapping looks correct.
- Do not use this on unrelated Terminal workloads.
- Review script output before allowing it to open or close Terminal tabs or windows.

## Limitations

- This skill is designed for macOS Terminal.app.
- It expects active Codex sessions to be discoverable through process and session-file metadata.
- Ambiguous windows should be inspected manually.

## License

MIT License.
