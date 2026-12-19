import sys
from pathlib import Path

# Make `import rykn_engine` work with a plain `pytest engine` from the repo root (no install needed).
ENGINE_DIR = Path(__file__).resolve().parents[1]
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))
