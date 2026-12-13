"""Pairing-only configuration; restart the laptop backend after changes."""
from pathlib import Path
import os

DATABASE_PATH = Path(__file__).resolve().parent / 'data' / 'visionguard.db'
# Default remains local-only. Set VISIONGUARD_HOST=0.0.0.0 for trusted LAN testing.
HOST = os.environ.get('VISIONGUARD_HOST', '127.0.0.1')
SYSTEM_NAME = os.environ.get('VISIONGUARD_SYSTEM_NAME', 'VisionGuard Laptop')
PAIRING_LIFETIME_SECONDS = 300
PAIRING_ATTEMPTS_PER_MINUTE = 5  # Per source address; no forwarded-header trust.
PAIRING_GLOBAL_ATTEMPTS = 60
PAIRING_GLOBAL_WINDOW_SECONDS = 600
PAIRING_REQUEST_BYTES = 4096
