"""Run all backend tests against disposable storage, never the user's database."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    with TemporaryDirectory(prefix='visionguard-tests-') as directory:
        import mobile_config
        mobile_config.DATABASE_PATH = Path(directory) / 'test.db'
        # app.py constructs its stores on import; redirect before discovery imports it.
        import app
        from snapshot_store import SnapshotStore
        app.snapshots = SnapshotStore(Path(directory) / 'static')
        app.database.snapshots = app.snapshots
        app.intrusion.snapshots = app.snapshots
        suite = unittest.defaultTestLoader.discover(str(ROOT / 'tests'))
        return not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful()


if __name__ == '__main__':
    sys.exit(main())
