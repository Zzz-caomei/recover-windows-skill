---
name: recover-windows
description: Restore previously open Codex Terminal windows and resume the correct interactive sessions after API, base URL, or shell environment changes. Use when Codex windows were started with stale `OPENAI_API_KEY` or `OPENAI_BASE_URL`, when Terminal windows were duplicated or interrupted, or when Codex needs to reopen the right project chats by mapping each Terminal window to its tty, live Codex process, session file, and matching `codex resume` command.
---

# Recover Windows

Use this skill to safely recover historical Codex Terminal windows without guessing which session belongs to which project.

Run the bundled script first to inspect the live window map. Restore only after the `window id`, `tty`, `session id`, and prompt preview look correct.

## Quick Start

List recoverable Codex windows:

```bash
python3 scripts/restore_codex_windows.py list
```

Restore all detected Codex windows and keep the current control window untouched:

```bash
python3 scripts/restore_codex_windows.py restore \
  --all-codex \
  --exclude-window-id <current-window-id> \
  --prompt "继续当前项目，先基于新的 API 环境恢复工作，并继续处理用户最后一条需求；API 配置已统一，无需再处理 API 切换。"
```

Restore and then shut down the stale windows:

```bash
python3 scripts/restore_codex_windows.py restore \
  --all-codex \
  --exclude-window-id <current-window-id> \
  --stop-old \
  --close-old \
  --wait-seconds 2
```

If you are on a trusted local machine and need to preserve the old bypass mode, opt in explicitly:

```bash
python3 scripts/restore_codex_windows.py restore \
  --all-codex \
  --exclude-window-id <current-window-id> \
  --bypass-approvals-and-sandbox
```

## Workflow

1. Run `python3 scripts/restore_codex_windows.py list`.
2. Confirm each candidate shows the right `window id`, `tty`, `session id`, `cwd`, and prompt preview.
3. Choose either `--all-codex` or explicit `--window-id` values.
4. Pass `--exclude-window-id` for any window that must remain open, especially the control window you are currently using.
5. Restore first.
6. Add `--stop-old --close-old` only after the mapping is correct.

## Safety Rules

- Prefer `list` before `restore`.
- Exclude the current control window unless the user explicitly wants it recreated too.
- Keep the default safe restore mode unless the user explicitly requests bypass mode for a trusted local session.
- Do not close windows that are not mapped to a live Codex session.
- Do not kill unrelated workloads on other `tty`s.
- If a window has no `session id` or the prompt preview is wrong, inspect it manually instead of forcing recovery.

## Script

Use `scripts/restore_codex_windows.py`.

It does all of the following:

- Query macOS Terminal for live `window id`, `tty`, busy state, and title.
- Map each `tty` to live Codex launcher processes from `ps`.
- Resolve the active session from `~/.codex/sessions/...jsonl` via `lsof` or from the `codex resume` command line.
- Recover `cwd` and the latest meaningful user prompt from the session file.
- Open fresh Terminal windows with `source ~/.zshrc` and `codex resume`.
- Optionally stop old Codex launcher processes and close the stale shell windows.

## Output Expectations

Use the script output as the source of truth for recovery decisions.

- `list` should show one row per Terminal tab.
- `restore` should print which windows were recreated and which stale windows were stopped or skipped.
- If recovery is ambiguous, stop and inspect instead of guessing.
