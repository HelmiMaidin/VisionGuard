"""Explicit laptop CLI: safe labelled FCM test, never creates an incident."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from database import Database
from mobile_config import DATABASE_PATH
from mobile_pairing import PairingStore
from push_notification_service import PushStore, PushService

if __name__ == '__main__':
    service=PushService(PushStore(Database(DATABASE_PATH),PairingStore(DATABASE_PATH)))
    try:
        result=service.test_notification()
        print('VisionGuard Test Notification: targets=%s, FCM-accepted=%s' % (result['targets'],result['accepted']))
    except Exception:
        print('Test not sent. Configure Firebase credentials and an enabled paired phone first.')
        raise SystemExit(1) from None
