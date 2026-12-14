"""Discovery Next 0.5.1: opt-in local experiment, separate from the legacy preview."""
from pathlib import Path

VERSION = "0.5.1"
ROOT = Path(__file__).resolve().parent.parent
# Everything generated or imported lives here; the directory is ignored by Git.
DATA = ROOT / "data" / "discovery-next"
