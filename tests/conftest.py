"""Test setup: every test run uses a fresh, temporary data folder."""
import os
import sys
import tempfile
from pathlib import Path

os.environ["APP_DATA_DIR"] = tempfile.mkdtemp(prefix="info490_test_")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
