# Security Policy

## Reporting

Please report security concerns privately through GitHub rather than opening a public issue with exploit details.

## Sensitive Data

This skill inspects local Terminal windows, process tables, and Codex session files. Do not publish outputs that contain:

- API keys
- Session IDs you consider private
- User prompts with confidential project details
- Local usernames or private paths
- SSH, VPN, or cloud credentials

## Safe Defaults

The restore script does not bypass Codex approvals or sandboxing by default.

The `--bypass-approvals-and-sandbox` flag is available only as an explicit opt-in for trusted local recovery.

