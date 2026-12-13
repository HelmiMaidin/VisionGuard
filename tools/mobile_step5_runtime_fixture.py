"""Isolated QR acceptance server on 5051; no live database, camera or AI imports.

Use only with the disposable Android user. Never pair My Phone with this fixture.
All runtime settings, pairing and subscription writes go into TemporaryDirectory.
No synthetic incidents or FCM sends are produced by this tool.
"""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))


def main():
    from flask import Flask, render_template
    from database import Database
    from snapshot_store import SnapshotStore
    from mobile_pairing import PairingStore
    from mobile_api import register_mobile_api
    from mobile_incidents import MobileIncidents
    from push_notification_service import PushStore
    from settings_store import SettingsStore
    from server_startup import ensure_server_not_running
    ensure_server_not_running(5051,'0.0.0.0')
    with TemporaryDirectory(prefix='visionguard-step5-') as directory:
        root=Path(directory)
        database=Database(root/'test.db')
        pairing=PairingStore(root/'test.db','Disposable QR Acceptance')
        pairing.initialize()
        push=PushStore(database,pairing);push.initialize()
        settings=SettingsStore(database)
        snapshots=SnapshotStore(root/'static')
        app=Flask(__name__,template_folder=str(ROOT/'templates'),static_folder=str(ROOT/'static'))
        register_mobile_api(app,pairing,MobileIncidents(database,snapshots,
            lambda:dict(camera='waiting',source='No test camera'),
            lambda:dict(monitoring_enabled=False,behaviour_monitoring='stopped')),push,settings)
        @app.get('/settings')
        def settings_page():
            return render_template('mobile_pairing.html')
        print('DISPOSABLE QR acceptance on 5051: no live records or original pairing writes.',flush=True)
        app.run(host='0.0.0.0',port=5051,debug=False,use_reloader=False)


if __name__=='__main__':main()
