"""Filesystem layout of the project."""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DATA_DIR = ROOT / "data"
CACHE_DIR = DATA_DIR / "cache"
CLONE_DIR = DATA_DIR / "clones"
SAMPLE_DIR = DATA_DIR / "sample"
OUT_DIR = DATA_DIR / "out"
FIG_DIR = ROOT / "figures" / "pilot"

# Machine rule: this PC is also a production server. Never more than 3 parallel workers, and every
# heavy run is started through ../run.sh (memory-capped systemd scope, niced).
WORKERS = max(1, min(6, int(os.environ.get("NTR_WORKERS", "3"))))  # cloning runs take turns (stream.only_one), so this bounds the whole machine
