"""The background schedule: a launchd agent on macOS, a systemd user timer on Linux."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from dotkeep.config import Config
from dotkeep.shell import HOME, run

MACOS = sys.platform == "darwin"
LABEL = "dotkeep.daemon"
PLIST = HOME / "Library/LaunchAgents" / f"{LABEL}.plist"
SYSTEMD = HOME / ".config/systemd/user"


def command() -> list[str]:
    exe = shutil.which("dotkeep")
    return [exe] if exe else [sys.executable, "-m", "dotkeep"]


def enabled() -> bool:
    return PLIST.exists() or (SYSTEMD / "dotkeep.timer").exists()


def scheduler_path() -> str:
    """The scheduler starts jobs with a bare PATH. Record the PATH of the shell that ran
    `daemon on`, so a background sync finds the same tools as one by hand and writes the same
    lists. The usual tool folders follow, in case a versioned folder in that PATH goes away."""
    parts = [p for p in os.environ.get("PATH", "").split(os.pathsep) if p]
    if brew := shutil.which("brew"):
        prefix = Path(brew).resolve().parent.parent
        parts += [str(prefix / "bin"), str(prefix / "sbin")]
    parts += [
        str(HOME / ".local/bin"),
        str(HOME / ".local/share/mise/shims"),
        "/usr/local/bin",
        "/usr/bin",
        "/bin",
        "/usr/sbin",
        "/sbin",
    ]
    return os.pathsep.join(dict.fromkeys(parts))


def turn_on(config: Config) -> None:
    args = [*command(), "daemon", "run"]
    interval = config.interval_hours * 3600
    if MACOS:
        program = "".join(f"<string>{a}</string>" for a in args)
        PLIST.parent.mkdir(parents=True, exist_ok=True)
        PLIST.write_text(f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key><string>{LABEL}</string>
    <key>ProgramArguments</key><array>{program}</array>
    <key>EnvironmentVariables</key><dict><key>PATH</key><string>{scheduler_path()}</string></dict>
    <key>RunAtLoad</key><true/>
    <key>StartInterval</key><integer>{interval}</integer>
    <key>ProcessType</key><string>Background</string>
    <key>LowPriorityIO</key><true/>
</dict>
</plist>
""")
        domain = f"gui/{os.getuid()}"
        run("launchctl", "bootout", f"{domain}/{LABEL}")
        subprocess.run(["launchctl", "bootstrap", domain, str(PLIST)], check=True)
        return
    SYSTEMD.mkdir(parents=True, exist_ok=True)
    (SYSTEMD / "dotkeep.service").write_text(f"""[Unit]
Description=dotkeep sync and update

[Service]
Type=oneshot
Environment=PATH={scheduler_path()}
ExecStart={" ".join(args)}
""")
    (SYSTEMD / "dotkeep.timer").write_text(f"""[Unit]
Description=dotkeep sync and update at login and every {config.interval_hours}h

[Timer]
OnStartupSec=2min
OnUnitActiveSec={interval}s

[Install]
WantedBy=timers.target
""")
    subprocess.run(["systemctl", "--user", "daemon-reload"], check=True)
    subprocess.run(["systemctl", "--user", "enable", "--now", "dotkeep.timer"], check=True)


def turn_off() -> None:
    if MACOS:
        run("launchctl", "bootout", f"gui/{os.getuid()}/{LABEL}")
        PLIST.unlink(missing_ok=True)
        return
    run("systemctl", "--user", "disable", "--now", "dotkeep.timer")
    (SYSTEMD / "dotkeep.service").unlink(missing_ok=True)
    (SYSTEMD / "dotkeep.timer").unlink(missing_ok=True)
    run("systemctl", "--user", "daemon-reload")


def notify(message: str) -> None:
    if MACOS:
        text = message.replace("\\", "").replace('"', "'")
        run("osascript", "-e", f'display notification "{text}" with title "dotkeep"')
    elif shutil.which("notify-send"):
        run("notify-send", "dotkeep", message)


def run_scheduled(config: Config, src: Path) -> None:
    """Waits for the network after login, never prompts, logs everything, and sends a
    notification only when a run fails."""
    config.log.parent.mkdir(parents=True, exist_ok=True)
    config.state_dir.mkdir(parents=True, exist_ok=True)
    with config.log.open("a") as log:
        os.dup2(log.fileno(), sys.stdout.fileno())
        os.dup2(log.fileno(), sys.stderr.fileno())
    print(f"=== {datetime.now():%Y-%m-%d %H:%M}", flush=True)

    lock = config.state_dir / "lock"
    try:
        lock.mkdir()
    except FileExistsError:
        pid = (lock / "pid").read_text().strip() if (lock / "pid").exists() else ""
        if pid and _alive(int(pid)):
            print("another run is in progress", flush=True)
            return
    (lock / "pid").write_text(str(os.getpid()))
    try:
        _run_locked(config, src)
    finally:
        shutil.rmtree(lock, ignore_errors=True)
        _trim(config.log, 2000)


def _run_locked(config: Config, src: Path) -> None:
    for attempt in range(5):
        if run("git", "fetch", "-q", cwd=src).returncode == 0:
            break
        if attempt == 4:
            print("offline, skipped", flush=True)
            config.record("daemon", "skipped, offline")
            return
        time.sleep(30)
    for args in (["sync", "--background"], ["update", "--background"]):
        # The log is no terminal, so Rich would wrap at 80 columns and cut status's last lines.
        wide = os.environ | {"COLUMNS": "200"}
        if subprocess.run([sys.executable, "-m", "dotkeep", *args], env=wide).returncode != 0:
            reason = config.last(args[0])[18:].removeprefix("failed: ") or "see the log"
            config.record("daemon", f"failed in {args[0]}: {reason}")
            notify(f"Background {args[0]} failed: {reason}. Run: dotkeep fix")
            return
    config.record("daemon", "ok")


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def _trim(path: Path, keep: int) -> None:
    lines = path.read_text().splitlines(keepends=True)
    if len(lines) > keep:
        path.write_text("".join(lines[-keep:]))
