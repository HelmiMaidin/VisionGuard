"""USER-RUN setup only. No app import, model load, camera or server startup."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mobile_config import DATABASE_PATH, SYSTEM_NAME
from mobile_pairing import PairingStore


if __name__ == '__main__':
    PairingStore(DATABASE_PATH, SYSTEM_NAME).initialize()
    print('Pairing tables and stable system ID are ready. Existing surveillance records were preserved.')
