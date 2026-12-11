"""Manual local update with SQLite backup; stop the app before use."""
import os
import sqlite3
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parent

def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()

def main():
    if git("branch", "--show-current") != "main":
        raise RuntimeError("Switch to main first.")
    if git("status", "--porcelain", "--untracked-files=no"):
        raise RuntimeError("Tracked files have local changes. Commit or review them first.")
    if git("remote", "get-url", "origin") not in {
        "https://github.com/kuba2ha/sociai-commerce.git",
        "https://kuba2ha@github.com/kuba2ha/sociai-commerce.git",
        "git@github.com:kuba2ha/sociai-commerce.git",
        "https://github.com/kuba2ha/sociai-commerce",
    }:
        raise RuntimeError("Unexpected origin URL. Review your Git remote.")
    before = git("rev-parse", "HEAD")
    print("Current commit:", before, flush=True)
    db = Path(os.environ.get("SOCIAI_DB", ROOT / "catalog.sqlite3")).resolve()
    if db.exists():
        folder = ROOT / "backups"
        folder.mkdir(exist_ok=True)
        target = folder / (datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid4().hex[:8] + ".sqlite3")
        with sqlite3.connect(db.as_uri() + "?mode=ro", uri=True) as src:
            with sqlite3.connect(target) as dst:
                src.backup(dst)
        print("Database backup:", target, flush=True)
    subprocess.run(["git", "pull", "--ff-only"], cwd=ROOT, check=True)
    subprocess.run([sys.executable, "-m", "unittest", "-v"], cwd=ROOT, check=True)
    print("Update complete:", git("rev-parse", "HEAD"))
    print("Start START_WINDOWS.bat manually.")

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("Update stopped:", exc, file=sys.stderr)
        print("No automatic rollback. Review the error before restarting.", file=sys.stderr)
        sys.exit(1)
