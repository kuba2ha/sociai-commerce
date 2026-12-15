"""Discovery Next 0.6.2: opt-in local experiment, separate from the legacy preview."""
from pathlib import Path

VERSION = "0.6.2"
ROOT = Path(__file__).resolve().parent.parent
# Everything generated or imported lives here; the directory is ignored by Git.
DATA = ROOT / "data" / "discovery-next"
