import os
import sys
from pathlib import Path

os.environ.setdefault("SIM_SPEED", "10")
os.environ.setdefault("DEMO", "1")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
