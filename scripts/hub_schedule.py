#!/usr/bin/env python3
"""Weekly read-only upstream check, scheduled with launchd (macOS) or cron (Linux).

The job only runs `playbook-relay update --check` and writes the report to .hub-update-report.txt. It never adopts updates:
that stays a deliberate `playbook-relay update --upstream`.
"""

from __future__ import annotations

import os
import plistlib
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

import hub
import hub_global
import relay_private

LABEL = "com.playbook-relay.update-check"
CRON_TAG = "# playbook-relay update-check"
LEGACY_LABEL = "com.skills-hub.update-check"  # written before the rename; removed on install and remove
LEGACY_CRON_TAG = "# skills-hub update-check"
DAYS = {"sun": 0, "mon": 1, "tue": 2, "wed": 3, "thu": 4, "fri": 5, "sat": 6}


def report_path() -> Path:
    return hub.ROOT / ".playbook-relay-update-report.txt"


def plist_path() -> Path:
    return hub_global.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"


def _legacy_plist() -> Path:
    return plist_path().with_name(f"{LEGACY_LABEL}.plist")


def _drop_legacy_plist() -> bool:
    legacy = _legacy_plist()
    if not legacy.exists():
        return False
    if not relay_private.env("PLAYBOOK_RELAY_HOME", "HUB_HOME"):
        subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}", str(legacy)], capture_output=True)
    legacy.unlink()
    return True


def _is_ours(line: str) -> bool:
    return CRON_TAG in line or LEGACY_CRON_TAG in line


def _command() -> list[str]:
    return [str(hub.ROOT / "playbook-relay"), "update", "--check"]


def _shell_line() -> str:
    return f'{" ".join(shlex.quote(part) for part in _command())} > {shlex.quote(str(report_path()))} 2>&1'


def build_plist(day: str, hour: int) -> bytes:
    shell = _shell_line()
    return plistlib.dumps({
        "Label": LABEL,
        "ProgramArguments": ["/bin/sh", "-c", shell],
        "StartCalendarInterval": {"Weekday": DAYS[day], "Hour": hour, "Minute": 0},
        "RunAtLoad": False,
    })


def cron_line(day: str, hour: int) -> str:
    return f"0 {hour} * * {DAYS[day]} {_shell_line().replace('%', chr(92) + '%')} {CRON_TAG}"  # cron treats an unescaped % as a newline


def _use_launchd() -> bool:
    return sys.platform == "darwin"


NO_CRONTAB = ("`crontab` was not found, so no weekly check was scheduled. Install cron (Debian/Ubuntu: `sudo apt install cron`; "
              "Fedora: `sudo dnf install cronie`) or run `playbook-relay update --check` yourself now and then.")


def _crontab() -> str:
    if not shutil.which("crontab"):
        return ""
    result = subprocess.run(["crontab", "-l"], capture_output=True, text=True)
    return result.stdout if result.returncode == 0 else ""


def install(day: str, hour: int, dry_run: bool) -> list[str]:
    if day not in DAYS or not 0 <= hour <= 23:
        raise ValueError(f"--day must be one of {', '.join(DAYS)} and --hour 0-23")
    if _use_launchd():
        out = [f"launchd agent {plist_path()} (every {day} at {hour:02d}:00)"]
        if dry_run:
            return out + [build_plist(day, hour).decode("utf-8", "ignore")]
        plist_path().parent.mkdir(parents=True, exist_ok=True)
        _drop_legacy_plist()
        plist_path().write_bytes(build_plist(day, hour))
        if not relay_private.env("PLAYBOOK_RELAY_HOME", "HUB_HOME"):  # a scratch HOME is a rehearsal: never touch the real launchd
            subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}", str(plist_path())], capture_output=True)
            result = subprocess.run(["launchctl", "bootstrap", f"gui/{os.getuid()}", str(plist_path())], capture_output=True, text=True)
            if result.returncode:
                out.append(f"launchctl bootstrap failed: {result.stderr.strip()[:160]}")
        return out + [f"Report is written to {report_path()}"]
    line = cron_line(day, hour)
    if dry_run:
        return ["crontab line:", f"  {line}"]
    if relay_private.env("PLAYBOOK_RELAY_HOME", "HUB_HOME"):
        return ["Rehearsal HOME: the real crontab was not changed.", "crontab line:", f"  {line}"]
    if not shutil.which("crontab"):
        return [NO_CRONTAB]
    kept = [l for l in _crontab().splitlines() if not _is_ours(l)]
    subprocess.run(["crontab", "-"], input="\n".join(kept + [line]) + "\n", text=True, check=True)
    return [f"crontab updated (every {day} at {hour:02d}:00)", f"Report is written to {report_path()}"]


def remove() -> list[str]:
    out = []
    if _use_launchd():
        if _drop_legacy_plist():
            out.append("legacy launchd agent removed")
        if plist_path().exists():
            if not relay_private.env("PLAYBOOK_RELAY_HOME", "HUB_HOME"):
                subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}", str(plist_path())], capture_output=True)
            plist_path().unlink()
            out.append("launchd agent removed")
    elif relay_private.env("PLAYBOOK_RELAY_HOME", "HUB_HOME"):
        return ["Rehearsal HOME: the real crontab was not changed."]
    elif shutil.which("crontab"):
        current = _crontab()
        if any(_is_ours(l) for l in current.splitlines()):
            subprocess.run(["crontab", "-"], input="\n".join(l for l in current.splitlines() if not _is_ours(l)) + "\n",
                           text=True, check=True)
            out.append("crontab entry removed")
    return out or ["No schedule was installed."]


def status() -> list[str]:
    scheduled = (plist_path().exists() or _legacy_plist().exists()) if _use_launchd() else any(_is_ours(l) for l in _crontab().splitlines())
    out = [f"scheduled: {'yes' if scheduled else 'no'}"]
    if report_path().is_file():
        age_days = (time.time() - report_path().stat().st_mtime) / 86400
        first = report_path().read_text(encoding="utf-8").splitlines()[:1]
        out.append(f"last report ({age_days:.1f} days ago): {first[0] if first else 'empty'}")
    else:
        out.append("no report yet")
    return out


def cmd_schedule(args) -> None:
    try:
        if args.action == "install":
            lines = install(args.day, args.hour, args.dry_run)
        elif args.action == "remove":
            lines = remove()
        else:
            lines = status()
    except (ValueError, subprocess.SubprocessError, OSError) as exc:
        print(f"hub: {exc}", file=sys.stderr)
        sys.exit(1)
    print("\n".join(lines))
