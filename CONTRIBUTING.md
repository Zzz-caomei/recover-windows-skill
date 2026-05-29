# Contributing

Contributions are welcome.

## Development

Run syntax checks before opening a pull request:

```bash
python3 -m py_compile recover-windows/scripts/restore_codex_windows.py
```

If you change recovery behavior, test with `--dry-run` first:

```bash
python3 recover-windows/scripts/restore_codex_windows.py restore --all-codex --dry-run
```

## Guidelines

- Keep the default behavior safe.
- Do not make bypass mode the default.
- Do not commit private session files, API keys, SSH keys, VPN profiles, Terminal logs, or local machine identifiers.
- Keep `SKILL.md` concise and focused on the workflow.
- Update `README.md` when command-line flags or install steps change.

