#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import signal
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable


SESSION_PATH_RE = re.compile(r"/\.codex/sessions/.+\.jsonl$")
UUID_RE = re.compile(
    r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b"
)


@dataclass
class ProcessInfo:
    pid: int
    ppid: int
    tty: str
    command: str


@dataclass
class WindowInfo:
    window_id: int
    tty: str
    busy: bool
    title: str
    launcher_pids: list[int] = field(default_factory=list)
    native_pids: list[int] = field(default_factory=list)
    session_path: str | None = None
    session_id: str | None = None
    cwd: str | None = None
    prompt_preview: str | None = None

    @property
    def has_codex(self) -> bool:
        return bool(self.launcher_pids or self.native_pids)

    @property
    def recoverable(self) -> bool:
        return self.has_codex and self.session_id is not None


def run(cmd: list[str], input_text: str | None = None) -> str:
    result = subprocess.run(
        cmd,
        input=input_text,
        text=True,
        capture_output=True,
        check=True,
    )
    return result.stdout.strip()


def run_shell(cmd: str) -> str:
    return run(["/bin/zsh", "-lc", cmd])


def terminal_windows() -> list[WindowInfo]:
    script = """
tell application "Terminal"
  set rows to {}
  repeat with w in windows
    repeat with t in tabs of w
      set end of rows to ((id of w as text) & "|" & (tty of t as text) & "|" & (busy of t as text) & "|" & (custom title of t as text))
    end repeat
  end repeat
end tell
set AppleScript's text item delimiters to linefeed
return rows as text
""".strip()
    output = run(["osascript", "-"], input_text=script)
    windows: list[WindowInfo] = []
    if not output:
        return windows
    for line in output.splitlines():
        parts = line.split("|", 3)
        if len(parts) != 4:
            continue
        window_id, tty, busy, title = parts
        windows.append(
            WindowInfo(
                window_id=int(window_id),
                tty=Path(tty).name,
                busy=busy.lower() == "true",
                title=title,
            )
        )
    return windows


def process_table() -> list[ProcessInfo]:
    output = run_shell("ps -Ao pid=,ppid=,tty=,command=")
    processes: list[ProcessInfo] = []
    for line in output.splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split(None, 3)
        if len(parts) != 4:
            continue
        pid, ppid, tty, command = parts
        processes.append(ProcessInfo(pid=int(pid), ppid=int(ppid), tty=tty, command=command))
    return processes


def is_launcher_command(command: str) -> bool:
    if "/bin/codex" in command:
        return True
    if re.search(r"(^| )codex( |$)", command) and "/codex-darwin-" not in command:
        return True
    return False


def is_native_codex_command(command: str) -> bool:
    return "/codex-darwin-" in command or "/vendor/" in command and "/codex/codex" in command


def codex_processes_by_tty(processes: Iterable[ProcessInfo]) -> dict[str, dict[str, list[int]]]:
    mapping: dict[str, dict[str, list[int]]] = {}
    for proc in processes:
        if not proc.tty.startswith("ttys"):
            continue
        bucket = mapping.setdefault(proc.tty, {"launcher": [], "native": []})
        if is_launcher_command(proc.command):
            bucket["launcher"].append(proc.pid)
        elif is_native_codex_command(proc.command):
            bucket["native"].append(proc.pid)
    return mapping


def latest_session_path(pids: Iterable[int]) -> str | None:
    session_paths: dict[str, float] = {}
    for pid in pids:
        try:
            output = run_shell(f"lsof -p {pid} 2>/dev/null")
        except subprocess.CalledProcessError:
            continue
        for line in output.splitlines():
            path = line.rsplit(None, 1)[-1]
            if not SESSION_PATH_RE.search(path):
                continue
            try:
                session_paths[path] = Path(path).stat().st_mtime
            except FileNotFoundError:
                continue
    if not session_paths:
        return None
    return max(session_paths, key=session_paths.get)


def session_id_from_command(commands: Iterable[str]) -> str | None:
    for command in commands:
        match = UUID_RE.search(command)
        if match:
            return match.group(0)
    return None


def read_session_meta(session_path: str | None) -> tuple[str | None, str | None, str | None]:
    if not session_path:
        return None, None, None
    path = Path(session_path)
    if not path.exists():
        return None, None, None

    session_id: str | None = None
    cwd: str | None = None
    prompt_preview: str | None = None

    try:
        with path.open("r", encoding="utf-8") as handle:
            for raw_line in handle:
                line = raw_line.strip()
                if not line:
                    continue
                try:
                    item = json.loads(line)
                except json.JSONDecodeError:
                    continue

                if item.get("type") == "session_meta":
                    payload = item.get("payload", {})
                    session_id = payload.get("id") or session_id
                    cwd = payload.get("cwd") or cwd

                if item.get("type") != "response_item":
                    continue
                payload = item.get("payload", {})
                if payload.get("type") != "message" or payload.get("role") != "user":
                    continue
                texts: list[str] = []
                for part in payload.get("content", []):
                    text = part.get("text")
                    if text:
                        texts.append(text)
                combined = " ".join(texts).strip()
                if not combined:
                    continue
                if "<environment_context>" in combined:
                    continue
                if "<subagent_notification>" in combined:
                    continue
                if combined.startswith("<image ") or combined.startswith("[Image #"):
                    continue
                prompt_preview = combined.replace("\n", " ")
    except OSError:
        return session_id, cwd, prompt_preview

    return session_id, cwd, prompt_preview


def read_process_cwd(pids: Iterable[int]) -> str | None:
    for pid in pids:
        try:
            output = run_shell(f"lsof -a -p {pid} -d cwd -Fn 2>/dev/null")
        except subprocess.CalledProcessError:
            continue
        for line in output.splitlines():
            if line.startswith("n"):
                return line[1:]
    return None


def enrich_windows(windows: list[WindowInfo]) -> list[WindowInfo]:
    processes = process_table()
    by_tty = codex_processes_by_tty(processes)
    commands_by_tty: dict[str, list[str]] = {}
    for proc in processes:
        commands_by_tty.setdefault(proc.tty, []).append(proc.command)

    for window in windows:
        tty_info = by_tty.get(window.tty, {})
        window.launcher_pids = sorted(set(tty_info.get("launcher", [])))
        window.native_pids = sorted(set(tty_info.get("native", [])))
        pid_candidates = window.native_pids + window.launcher_pids
        window.session_path = latest_session_path(pid_candidates)
        session_id, cwd, prompt_preview = read_session_meta(window.session_path)
        if session_id is None:
            session_id = session_id_from_command(commands_by_tty.get(window.tty, []))
        if cwd is None:
            cwd = read_process_cwd(window.launcher_pids or window.native_pids)
        window.session_id = session_id
        window.cwd = cwd
        window.prompt_preview = prompt_preview
    return windows


def format_preview(text: str | None, limit: int = 72) -> str:
    if not text:
        return "-"
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def print_list(windows: list[WindowInfo]) -> None:
    header = (
        f"{'window':>6}  {'tty':<7}  {'busy':<5}  {'codex':<5}  {'recover':<7}  "
        f"{'session':<36}  {'cwd':<28}  preview"
    )
    print(header)
    print("-" * len(header))
    for window in sorted(windows, key=lambda item: item.window_id):
        session = window.session_id or "-"
        cwd = window.cwd or "-"
        cwd = cwd if len(cwd) <= 28 else "..." + cwd[-25:]
        print(
            f"{window.window_id:>6}  "
            f"{window.tty:<7}  "
            f"{str(window.busy).lower():<5}  "
            f"{('yes' if window.has_codex else 'no'):<5}  "
            f"{('yes' if window.recoverable else 'no'):<7}  "
            f"{session:<36}  "
            f"{cwd:<28}  "
            f"{format_preview(window.prompt_preview)}"
        )


def applescript_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def terminal_do_script(commands: list[str]) -> None:
    lines = ['tell application "Terminal"', "activate"]
    for command in commands:
        lines.append(f'do script "{applescript_escape(command)}"')
    lines.append("end tell")
    run(["osascript", "-"], input_text="\n".join(lines))


def terminal_close_windows(window_ids: Iterable[int]) -> None:
    ids = sorted(set(window_ids))
    if not ids:
        return
    lines = ['tell application "Terminal"']
    for window_id in ids:
        lines.append(f"close (every window whose id is {window_id}) saving no")
    lines.append("end tell")
    run(["osascript", "-"], input_text="\n".join(lines))


def stop_old_codex(windows: Iterable[WindowInfo]) -> None:
    for window in windows:
        for pid in window.launcher_pids:
            try:
                os.kill(pid, signal.SIGTERM)
            except ProcessLookupError:
                continue


def select_windows(
    windows: list[WindowInfo],
    target_ids: set[int],
    exclude_ids: set[int],
    all_codex: bool,
) -> list[WindowInfo]:
    if all_codex:
        selected = [window for window in windows if window.recoverable]
    else:
        selected = [window for window in windows if window.window_id in target_ids]
    return [window for window in selected if window.window_id not in exclude_ids]


def restore_command(window: WindowInfo, prompt: str | None, bypass_approvals_and_sandbox: bool = False) -> str:
    cwd = window.cwd or str(Path.home())
    codex_cmd = [
        "codex",
        "resume",
    ]
    if bypass_approvals_and_sandbox:
        codex_cmd.append("--dangerously-bypass-approvals-and-sandbox")
    if window.session_id:
        codex_cmd.append(window.session_id)
    if prompt:
        codex_cmd.append(prompt)
    pieces = [
        "source ~/.zshrc",
        f"cd {shlex.quote(cwd)}",
        " ".join(shlex.quote(part) for part in codex_cmd),
    ]
    return "; ".join(piece for piece in pieces if piece)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="List and restore Codex Terminal windows by mapping tty to live session files."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("list", help="List Terminal windows and recoverable Codex sessions.")

    restore_parser = subparsers.add_parser("restore", help="Open fresh Terminal windows with codex resume.")
    restore_parser.add_argument("--all-codex", action="store_true", help="Restore every recoverable Codex window.")
    restore_parser.add_argument(
        "--window-id",
        action="append",
        type=int,
        default=[],
        help="Restore only the specified Terminal window id. Repeat as needed.",
    )
    restore_parser.add_argument(
        "--exclude-window-id",
        action="append",
        type=int,
        default=[],
        help="Never restore or close the specified Terminal window id. Repeat as needed.",
    )
    restore_parser.add_argument("--prompt", help="Extra prompt to send when resuming the session.")
    restore_parser.add_argument(
        "--bypass-approvals-and-sandbox",
        action="store_true",
        help="Opt in to Codex's dangerous bypass mode for trusted local recovery only.",
    )
    restore_parser.add_argument("--stop-old", action="store_true", help="Stop the stale Codex launcher processes.")
    restore_parser.add_argument(
        "--close-old",
        action="store_true",
        help="Close the stale Terminal windows after their old Codex processes are stopped.",
    )
    restore_parser.add_argument(
        "--wait-seconds",
        type=float,
        default=1.5,
        help="Seconds to wait between opening new windows and stopping old ones.",
    )
    restore_parser.add_argument("--dry-run", action="store_true", help="Print planned actions without executing them.")

    args = parser.parse_args()

    windows = enrich_windows(terminal_windows())

    if args.command == "list":
        print_list(windows)
        return 0

    if args.close_old and not args.stop_old:
        parser.error("--close-old requires --stop-old")

    selected = select_windows(
        windows=windows,
        target_ids=set(args.window_id),
        exclude_ids=set(args.exclude_window_id),
        all_codex=args.all_codex,
    )

    if not args.all_codex and not args.window_id:
        parser.error("pass --all-codex or at least one --window-id")

    if not selected:
        print("No recoverable windows matched the selection.", file=sys.stderr)
        return 1

    commands = [
        restore_command(window, args.prompt, args.bypass_approvals_and_sandbox)
        for window in selected
        if window.session_id
    ]
    if not commands:
        print("Selected windows do not have recoverable session ids.", file=sys.stderr)
        return 1

    print("Planned restore targets:")
    print_list(selected)

    if args.dry_run:
        return 0

    terminal_do_script(commands)
    print(f"Opened {len(commands)} restored Terminal window(s).")

    if args.stop_old:
        time.sleep(args.wait_seconds)
        stop_old_codex(selected)
        print("Stopped stale Codex launcher processes.")

    if args.close_old:
        time.sleep(max(args.wait_seconds, 1.0))
        terminal_close_windows(window.window_id for window in selected)
        print("Closed stale Terminal windows.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
