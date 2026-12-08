"""Render launchd definitions for the current checkout. Installation is separate."""
import getpass
import plistlib
from pathlib import Path

root = Path(__file__).resolve().parents[1]
output = root / "data/launchd"
output.mkdir(parents=True, exist_ok=True)
python = str(root / ".venv/bin/python")
common = {
    "UserName": getpass.getuser(),
    "WorkingDirectory": str(root),
    "Umask": 0o077,
}
backup_path = Path.home() / "Library/Mobile Documents/com~apple~CloudDocs/Sidera/backups"
jobs = {
    "backend": {
        "ProgramArguments": [python, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8765"],
        "RunAtLoad": True,
        "KeepAlive": True,
        "ThrottleInterval": 10,
    },
    "backup": {
        "ProgramArguments": [python, "-m", "app.backup"],
        "StartCalendarInterval": {"Hour": 12, "Minute": 0},
        "EnvironmentVariables": {"SIDERA_BACKUP_DIR": str(backup_path)},
    },
}
for name, job in jobs.items():
    label = f"com.sidera.{name}"
    config = dict(common, **job, Label=label, StandardErrorPath=str(output / f"{name}.log"))
    (output / f"{label}.plist").write_bytes(plistlib.dumps(config))
