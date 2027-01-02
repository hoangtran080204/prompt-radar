#!/usr/bin/env python3
"""Turn the daily macOS job on or off: schedule.py on [hour] | schedule.py off"""
import os, plistlib, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
# macOS blocks background jobs from reading Desktop, so the job runs from a copy kept here.
HOME = Path.home() / ".prompt-radar"
LABEL = "com.promptradar.daily"
PLIST = Path.home() / "Library/LaunchAgents" / f"{LABEL}.plist"
DOMAIN = f"gui/{os.getuid()}"


def main(args):
    if args[:1] == ["on"] and len(args) <= 2:
        hour = int(args[1]) if len(args) == 2 and args[1].isdigit() else 9 if len(args) == 1 else -1
        if not 0 <= hour <= 23:
            return "Hour must be 0 to 23."
        HOME.mkdir(exist_ok=True)
        for name in ("radar.py", "detect.py", "accounts.txt"):
            shutil.copy2(ROOT / name, HOME / name)
        if (ROOT / ".env").exists():  # your Cloudflare token, readable only by you
            (HOME / ".env").touch(mode=0o600)
            (HOME / ".env").chmod(0o600)
            shutil.copyfile(ROOT / ".env", HOME / ".env")
        PLIST.parent.mkdir(parents=True, exist_ok=True)
        log = str(HOME / "collect.log")
        PLIST.write_bytes(plistlib.dumps({
            "Label": LABEL,
            "ProgramArguments": [sys.executable, str(HOME / "radar.py"), "collect"],
            "StartCalendarInterval": {"Hour": hour, "Minute": 0},
            "StandardOutPath": log, "StandardErrorPath": log}))
        subprocess.run(["launchctl", "bootout", f"{DOMAIN}/{LABEL}"], capture_output=True)
        r = subprocess.run(["launchctl", "bootstrap", DOMAIN, str(PLIST)], capture_output=True, text=True)
        if r.returncode:
            return f"Could not schedule: {r.stderr.strip()}"
        print(f"Scheduled daily at {hour}:00. If your Mac is asleep then, it runs when it wakes.")
        return 0
    if args == ["off"]:
        subprocess.run(["launchctl", "bootout", f"{DOMAIN}/{LABEL}"], capture_output=True)
        PLIST.unlink(missing_ok=True)
        print("Schedule removed.")
        return 0
    return __doc__


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
