"""VisionGuard: local Flask surveillance dashboard and modular camera input."""

import atexit
import faulthandler
import logging
from pathlib import Path
from threading import RLock

from flask import Flask, Response, abort, jsonify, render_template, request, send_file, url_for

from video_source import VideoSource, VideoUnavailable, generate_frames, is_file_source
from yolo_detector import DetectionUnavailable, YoloDetector
from tracker import TrackingManager
from low_light import LowLightEnhancer
from snapshot_store import SnapshotStore
from settings_store import SettingsStore
from behaviour_detector import IntrusionManager
from database import Database, DetectionRecorder, REPORT_PERIODS
from incident_manager import behaviour_names
from alert_config import EVENT_SEVERITY
from camera_config import CAMERA_SCAN_LIMIT
from performance_config import ALERT_POLL_INTERVAL, VIDEO_STATUS_POLL_INTERVAL, STARTUP_DIAGNOSTICS
from mobile_config import HOST as LISTEN_HOST, DATABASE_PATH, SYSTEM_NAME as MOBILE_SYSTEM_NAME
from mobile_pairing import PairingStore
from mobile_api import register_mobile_api
from mobile_incidents import MobileIncidents
from push_notification_service import PushStore, PushService
from server_startup import ensure_server_not_running

app = Flask(__name__)

# Local server configuration. Change the port here only.
# macOS Control Center occupies port 5000 on this development machine.
app.config.update(
    HOST=LISTEN_HOST,
    PORT=5050,
    SYSTEM_NAME="VisionGuard",
    VERSION="0.2.0",
    MODE="demo",
    DATABASE_PATH=DATABASE_PATH,
    DATABASE_TIMEZONE='Asia/Kuala_Lumpur',
    EVENT_SEVERITY=EVENT_SEVERITY.copy(),  # Shared defaults in alert_config.py.
    CAMERA_SCAN_LIMIT=CAMERA_SCAN_LIMIT,
    YOLO_MODEL_PATH=Path(__file__).resolve().parent / "models" / "yolov8n.pt",
    YOLO_IMAGE_SIZE=640,
    TRACKER_CONFIG_PATH=Path(__file__).resolve().parent / "config" / "botsort_visionguard.yaml",
    # Low-light tuning lives here. Restart Flask after changing these defaults.
    LOW_LIGHT_DARK_THRESHOLD=55,  # Auto turns ON below this mean grey brightness.
    LOW_LIGHT_BRIGHT_THRESHOLD=75,  # Auto turns OFF above this value.
    LOW_LIGHT_CONFIRM_FRAMES=3,  # Require consecutive readings to change Auto state.
    LOW_LIGHT_GAMMA=1.35,  # Above 1 gently brightens dark midtones.
    LOW_LIGHT_CLAHE_CLIP=1.5,
    LOW_LIGHT_CLAHE_BLEND=0.20,  # Small contrast boost limits noise amplification.
    INTRUSION_EVENT_LIMIT=100,  # Temporary memory only; oldest records drop at this limit.
    LOITERING_LOSS_GRACE=2,  # Seconds to retain a timer during brief tracking loss.
    MOVEMENT_CONFIRM_FRAMES=3,  # Consecutive speed readings above the threshold.
    MOVEMENT_RESET_SECONDS=1.0,  # Normal movement before allowing another event.
)

if __name__ == '__main__':
    ensure_server_not_running(app.config['PORT'], app.config['HOST'])

video_source = VideoSource(None, require_selection=True)  # Owns the selected index; no hard-coded default.
camera_control_lock = RLock()  # Serialize Start/Stop; never hold during AI inference.
snapshots = SnapshotStore(app.static_folder, app.config['DATABASE_TIMEZONE'])
database = Database(app.config['DATABASE_PATH'], app.config['DATABASE_TIMEZONE'],
                    app.config['EVENT_SEVERITY'], snapshots=snapshots)
settings_store = SettingsStore(database)
# No pairing schema writes on import/startup: run the documented setup manually.
detector = YoloDetector(app.config["YOLO_MODEL_PATH"],
                        settings_store.snapshot()["detection_confidence"], app.config["YOLO_IMAGE_SIZE"],
                        settings_provider=settings_store.snapshot)
tracking = TrackingManager(app.config["TRACKER_CONFIG_PATH"])
low_light = LowLightEnhancer(mode=settings_store.snapshot()["low_light_mode"],
                            settings_provider=settings_store.snapshot,
                            gamma=app.config["LOW_LIGHT_GAMMA"],
                            clahe_clip=app.config["LOW_LIGHT_CLAHE_CLIP"],
                            clahe_blend=app.config["LOW_LIGHT_CLAHE_BLEND"],
                            dark_threshold=app.config["LOW_LIGHT_DARK_THRESHOLD"],
                            bright_threshold=app.config["LOW_LIGHT_BRIGHT_THRESHOLD"],
                            confirm_frames=app.config["LOW_LIGHT_CONFIRM_FRAMES"])
atexit.register(video_source.close_all)
intrusion = IntrusionManager(lost_buffer=tracking.buffer_frames,
                             event_limit=app.config["INTRUSION_EVENT_LIMIT"],
                             loitering_threshold=settings_store.snapshot()["loitering_threshold"],
                             loitering_loss_grace=app.config["LOITERING_LOSS_GRACE"],
                             movement_threshold=settings_store.snapshot()["unusual_movement_threshold"],
                             movement_confirm_frames=app.config["MOVEMENT_CONFIRM_FRAMES"],
                             movement_reset_seconds=app.config["MOVEMENT_RESET_SECONDS"], database=database,
                             settings_provider=settings_store.snapshot, snapshots=snapshots)

pairing_store = PairingStore(app.config['DATABASE_PATH'], MOBILE_SYSTEM_NAME)
push_store = PushStore(database, pairing_store)
push_service = PushService(push_store)
register_mobile_api(app, pairing_store,
                    MobileIncidents(database, snapshots, video_source.info, intrusion.status), push_store, settings_store)


@app.get("/health")
def health():
    """Check that Flask responds; this does not check future services."""
    return jsonify(status="ok")


@app.get("/")
def dashboard():
    return render_template("dashboard.html", video=video_source.info(), **stored_overview())


def stored_overview():
    """Keep SQL in Database; preserve any read error across subsequent good reads."""
    statistics = database.get_dashboard_statistics()
    errors = [database.error] if not statistics['available'] else []
    activity = database.get_activity_counts()
    if not activity['available']:
        errors.append(database.error)
    events = database.get_recent_events(20)
    if database.error:
        errors.append(database.error)
    alerts = database.get_recent_alerts(5)
    if database.error:
        errors.append(database.error)
    return dict(statistics=statistics, activity=activity, overview_events=events,
                alert_records=alerts, overview_error=next((error for error in errors if error), None))


@app.get("/live")
def live():
    return render_template("live.html", video=video_source.info(), low_light=low_light.status(),
                           intrusion_events=intrusion.recent_events()[:10], zone_state=intrusion.status(),
                           loitering_events=intrusion.recent_loitering_events()[:10],
                           movement_events=intrusion.recent_movement_events()[:10])


@app.post("/api/zone/setup")
def setup_zone():
    return jsonify(intrusion.begin_setup())


@app.post("/api/zone")
def save_zone():
    data = request.get_json(silent=True)
    try:
        if not isinstance(data, dict) or set(data) != {"zone"}:
            raise ValueError('Send the rectangle as {"zone": [left, top, right, bottom]}.')
        return jsonify(intrusion.save_zone(data["zone"]))
    except ValueError as error:
        return jsonify(error=str(error)), 400


@app.delete("/api/zone")
def clear_zone():
    return jsonify(intrusion.clear_zone())


@app.post("/api/monitoring/start")
def start_monitoring():
    try:
        return jsonify(intrusion.start_monitoring())
    except ValueError as error:
        return jsonify(error=str(error)), 409


@app.post("/api/monitoring/stop")
def stop_monitoring():
    return jsonify(intrusion.stop_monitoring())


@app.get("/api/video/status")
def video_status():
    data = video_source.info()
    data.update(detector.status())
    data.update(tracking.status())
    data.update(low_light.status())
    data.update(intrusion.status())
    data["intrusion_events"] = intrusion.recent_events()[:10]
    data["loitering_events"] = intrusion.recent_loitering_events()[:10]
    data["movement_events"] = intrusion.recent_movement_events()[:10]
    response = jsonify(data)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.post("/api/low-light")
def set_low_light():
    """Toggle preprocessing only; never reopen the camera or reset tracking."""
    data = request.get_json(silent=True)
    if isinstance(data, dict) and set(data) == {"enabled"} and type(data["enabled"]) is bool:
        # Preserve existing boolean clients: enabled maps to manual On/Off.
        mode = "on" if data["enabled"] else "off"
    elif isinstance(data, dict) and set(data) == {"mode"} and isinstance(data["mode"], str) and data["mode"] in LowLightEnhancer.MODES:
        mode = data["mode"]
    else:
        return jsonify(error='Send {"mode": "auto"}, {"mode": "on"}, or {"mode": "off"}.'), 400
    try:
        settings_store.update({"low_light_mode": mode})
    except OSError as error:
        return jsonify(error=str(error)), 503
    response = jsonify(low_light.status())
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get('/api/cameras')
def list_cameras():
    # Discovery owns its short-lived probes; status routes do not probe hardware.
    try:
        cameras = video_source.discover(app.config['CAMERA_SCAN_LIMIT'])
        response = jsonify(success=True, cameras=cameras, warnings=video_source.discovery_warnings)
    except (VideoUnavailable, ValueError) as error:
        response = jsonify(success=False, cameras=[], error=str(error))
        response.status_code = 409
    except Exception:
        app.logger.exception('Camera discovery failed')
        response = jsonify(success=False, cameras=[], error='Unable to check cameras. Check the Python environment and camera permission.')
        response.status_code = 503
    response.headers['Cache-Control'] = 'no-store'
    return response


@app.post("/api/camera/start", endpoint="start_camera")
@app.post("/api/video/start")
def prepare_video():
    app.logger.debug("Start request received; waiting for camera control lock")
    with camera_control_lock:
        app.logger.debug("Camera control lock acquired")
        return prepare_selected_video()


@app.post('/api/video/stop')
def stop_video():
    data = request.get_json(silent=True)
    if (not isinstance(data, dict) or set(data) != {'source_revision'}
            or type(data['source_revision']) is not int or data['source_revision'] < 0):
        return jsonify(error='Send the current camera stream version before stopping.'), 400
    with camera_control_lock:
        current = video_source.info()
        if current['stream_open'] and data['source_revision'] != current['source_revision']:
            return jsonify(error='Camera stream changed in another page. Refresh Live View before retrying Stop Camera.', **current), 409
        intrusion.stop_monitoring()
        if not video_source.request_stop():
            # Return the updated stream version so a retry does not use a stale one.
            return jsonify(error='Stop requested. Waiting for in-progress processing to finish; the camera has not yet been released. Wait and retry Stop Camera.',
                           **video_source.info()), 409
        response = jsonify(**video_source.info(), **intrusion.status())
        response.headers['Cache-Control'] = 'no-store'
        return response


def prepare_selected_video():
    """Open only the selected local camera; hand the same capture to /video_feed."""
    selection = request.get_json(silent=True)
    if (not request.is_json or not isinstance(selection, dict)
            or set(selection) != {'camera_index'}
            or type(selection['camera_index']) is not int
            or not 0 <= selection['camera_index'] < app.config['CAMERA_SCAN_LIMIT']):
        return jsonify(success=False, error='Please select a valid camera first.'), 400
    current = video_source.info()
    if current['stream_open']:
        return jsonify(success=False, error='Stop the current camera and wait for release before starting another.', **current), 409
    # app.py prepares YOLO once on the main thread; no cold import in Start.
    ai = detector.status()
    if ai['ai'] not in ('ready', 'active'):
        return jsonify(success=False, error=ai['ai_message'] or 'YOLO is not ready. Start VisionGuard with .venv/bin/python app.py and wait for YOLO ready.', **ai), 503
    index = selection['camera_index']
    try:
        if video_source.source != index:
            intrusion.clear_zone()  # A zone from another view cannot be reused safely.
        else:
            intrusion.stop_monitoring()
        low_light.reset_scene()
        data = video_source.start_camera(index)
    except ValueError as error:
        return jsonify(success=False, error=str(error)), 400
    except VideoUnavailable as error:
        return jsonify(success=False, error=str(error), **video_source.info()), 503
    except Exception:
        app.logger.exception('Selected camera startup failed')
        return jsonify(success=False, error='Unable to open selected camera. Check the Flask terminal.'), 503
    data.update(ai)
    data.update(tracking.status())
    data.update(low_light.status())
    data.update(intrusion.status())
    response = jsonify(success=True, **data)
    response.headers['Cache-Control'] = 'no-store'
    return response


@app.get("/video_feed")
def video_feed():
    return open_selected_feed()


def open_selected_feed():
    try:
        revision = request.args.get('source_revision')
        if revision is not None:
            revision = int(revision)
            if revision < 0:
                raise ValueError()
        # Reserve the capture atomically, then let Stop acquire this lock while
        # tracker initialization / first inference runs outside it.
        with camera_control_lock:
            capture, first_frame = video_source.claim_prepared(expected_revision=revision)
    except ValueError:
        return jsonify(error='Invalid camera stream revision.'), 400
    except VideoUnavailable as error:
        return jsonify(error=str(error)), 503
    track_session = None
    intrusion_session = None
    frames = None
    frame_state = {}  # Bounded, per-stream CPU box cache; no video-frame history.
    traceback_armed = False

    def cancel_if_stopped():
        if video_source.stop_requested():
            raise VideoUnavailable("Camera startup cancelled by Stop Camera.")

    def reset_sequence():
        track_session.reset()
        intrusion_session.reset(reason="ended")
        detection_recorder.reset()
        frame_state.clear()

    def clean_failed_start(error=None):
        # A secondary cleanup error must not skip releasing the owned camera.
        actions = [frame_state.clear]
        if frames is not None:
            actions.insert(0, frames.close)
        if track_session is not None:
            actions.append(lambda: tracking.close_session(track_session))
        if intrusion_session is not None:
            actions.append(lambda: intrusion.close_session(intrusion_session))
        try:
            for action in actions:
                try:
                    action()
                except Exception:
                    app.logger.exception('Video session cleanup failed; continuing camera release')
        finally:
            video_source.release(capture, error=error)

    try:
        # Optional startup diagnostics, disabled in the normal baseline.
        try:
            if STARTUP_DIAGNOSTICS:
                faulthandler.dump_traceback_later(30, repeat=False)
                traceback_armed = True
        except (RuntimeError, OSError, ValueError):
            app.logger.debug('Startup traceback diagnostics unavailable', exc_info=True)
        cancel_if_stopped()
        low_light.reset_scene()
        print("[VisionGuard stream] Camera open; initializing BoT-SORT tracker", flush=True)
        track_session = tracking.new_session()
        print("[VisionGuard stream] Tracker initialization returned", flush=True)
        cancel_if_stopped()
        intrusion_session = intrusion.new_session(video_source.info()["source"])
        detection_recorder = DetectionRecorder(database, video_source.info()['source'])
        intrusion_session.detection_provider = detection_recorder.incident_detection
        frames = generate_frames(capture, first_frame,
                                 processor=lambda frame, source_frame: detector.annotate(low_light.apply(frame), tracker=track_session,
                                                                           behaviour=intrusion_session,
                                                                           detection_recorder=detection_recorder,
                                                                           frame_state=frame_state,
                                                                           evidence_frame=source_frame),
                                 loop=is_file_source(video_source.source), on_loop=reset_sequence,
                                 should_stop=video_source.stop_requested, include_source_frame=True,
                                 release_on_close=False)
        print("[VisionGuard stream] Preparing first YOLO/processed JPEG frame", flush=True)
        first_chunk = next(frames)
        cancel_if_stopped()
        print("[VisionGuard stream] First JPEG ready; returning /video_feed", flush=True)
    except (DetectionUnavailable, VideoUnavailable, StopIteration) as error:
        message = str(error) or "Camera stopped before the first video frame was ready."
        clean_failed_start(message)
        return jsonify(error=message), 503
    except Exception:
        clean_failed_start()
        raise
    finally:
        if traceback_armed:
            faulthandler.cancel_dump_traceback_later()
    detector.stream_started()
    closed = False
    stream_error = None

    def close_stream():
        nonlocal closed
        if not closed:
            closed = True
            try:
                clean_failed_start(stream_error)
            finally:
                detector.stream_stopped()
                low_light.reset_scene()

    def stream():
        nonlocal stream_error
        try:
            yield first_chunk
            yield from frames
        except (DetectionUnavailable, VideoUnavailable) as error:
            stream_error = str(error)
            app.logger.warning("Video stream stopped: %s", error)
        finally:
            close_stream()

    response = Response(stream(),
                        mimetype="multipart/x-mixed-replace; boundary=frame")
    response.headers["Cache-Control"] = "no-store"
    # Also release if a response is closed before its generator starts.
    response.call_on_close(close_stream)
    return response


@app.get("/detections")
def detections():
    rows = database.get_recent_detections(500)
    return render_template("detections.html", records=rows, storage=database.status())


@app.get("/alerts")
def alerts():
    return render_template("alerts.html", alert_records=database.get_alerts(100))


def snapshot_url(reference, enhanced=False):
    image = snapshots.enhanced(reference) if enhanced else snapshots.resolve(reference)
    return url_for('event_evidence', filename=image.name) if image is not None else None


app.jinja_env.globals['snapshot_url'] = snapshot_url
app.jinja_env.globals['behaviour_names'] = behaviour_names


@app.get('/evidence/<filename>')
def event_evidence(filename):
    image = snapshots.resolve('event_snapshots/' + filename)
    if image is None:
        abort(404)
    try:
        response = send_file(image, mimetype='image/jpeg', conditional=True, max_age=0)
    except OSError:
        abort(404)  # A file may be removed after resolving it.
    response.headers['Cache-Control'] = 'no-store'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    return response


def alert_payload(record):
    """Expose a retrievable reference and safe URL, never arbitrary local files."""
    data = dict(record)
    data['behaviours'] = behaviour_names(data.get('event_type'))
    data['snapshot_url'] = snapshot_url(data.get('snapshot_path'))
    data['enhanced_snapshot_url'] = snapshot_url(data.get('snapshot_path'), enhanced=True)
    return data


def alert_json(data, status=200):
    response = jsonify(data)
    response.status_code = status
    response.headers['Cache-Control'] = 'no-store'
    return response


def alert_unavailable():
    return alert_json(dict(error='Alert storage is unavailable. Surveillance can continue.',
                           **database.status()), 503)


@app.get('/api/alerts')
def alerts_api():
    try:
        limit = int(request.args.get('limit', '100'))
        raw_cursor = request.args.get('after_id')
        after_id = int(raw_cursor) if raw_cursor is not None else None
        if not 1 <= limit <= 1000 or (after_id is not None and not 0 <= after_id <= 9_007_199_254_740_991):
            raise ValueError()
    except ValueError:
        return alert_json(dict(error='Use limit 1–1000 and a safe non-negative integer after_id.'), 400)
    state = database.get_alert_state(after_id, limit)
    if state is None:
        return alert_unavailable()
    state['alerts'] = [alert_payload(row) for row in state['alerts']]
    state['new_alerts'] = [alert_payload(row) for row in state['new_alerts']]
    state['storage_warning'] = database.status()['database_message']
    return alert_json(state)


@app.get('/api/alerts/recent')
def recent_alerts_api():
    rows = database.get_recent_alerts(5)
    if database.error:
        return alert_unavailable()
    return alert_json(dict(alerts=[alert_payload(row) for row in rows]))


@app.get('/api/alerts/count')
def alert_count_api():
    summary = database.get_alert_summary()
    return alert_json(summary) if summary is not None else alert_unavailable()


@app.get('/api/alerts/<int:alert_id>')
def alert_detail_api(alert_id):
    record = database.get_alert_by_id(alert_id)
    if database.error:
        return alert_unavailable()
    return alert_json(dict(alert=alert_payload(record))) if record else alert_json(dict(error='Alert not found.'), 404)


@app.post('/api/alerts/<int:alert_id>/review')
def review_alert_api(alert_id):
    if not request.is_json:
        return alert_json(dict(error='Send a JSON request to review an alert.'), 400)
    updated = database.mark_alert_reviewed(alert_id)
    if database.error:
        return alert_unavailable()
    if not updated:
        return alert_json(dict(error='Alert not found.'), 404)
    record = database.get_alert_by_id(alert_id)
    summary = database.get_alert_summary()
    if record is None or summary is None:
        return alert_unavailable()
    return alert_json(dict(summary, alert=alert_payload(record)))


@app.get("/history")
def history():
    rows = database.get_recent_events(500)
    return render_template("history.html", records=rows, storage=database.status())


@app.get("/reports")
def reports():
    try:
        report = database.get_report_data(request.args.get('period', 'all'))
    except ValueError as error:
        return render_template('error.html', code=400, heading='Invalid report period', message=str(error)), 400
    # Reuse the existing local-image checks; never expose arbitrary filesystem paths.
    report['recent_incidents'] = [alert_payload(record) for record in report['recent_incidents']]
    response = app.make_response(render_template('reports.html', report=report, periods=REPORT_PERIODS))
    response.headers['Cache-Control'] = 'no-store'
    return response


@app.get("/settings")
def settings():
    response = app.make_response(render_template("settings.html"))
    response.headers["Cache-Control"] = "no-store"
    return response


@app.route('/api/settings', methods=['GET', 'PUT', 'POST'])
def application_settings():
    if request.method == 'GET':
        available = settings_store.reload()
        response = jsonify(settings=settings_store.snapshot(), warning=settings_store.error,
                           available=available)
        response.status_code = 200 if available else 503
    else:
        changes = request.get_json(silent=True)
        try:
            values = settings_store.update(changes)
            response = jsonify(settings=values, message='Settings saved successfully.')
        except ValueError as error:
            response = jsonify(error=str(error))
            response.status_code = 400
        except OSError as error:
            response = jsonify(error=str(error))
            response.status_code = 503
    response.headers['Cache-Control'] = 'no-store'
    return response


@app.get("/users")
def users():
    return render_template("users.html")


@app.post('/api/<collection>/delete', endpoint='delete_records')
@app.post('/api/<collection>/delete-all', endpoint='delete_all_records')
def delete_stored_records(collection):
    """Deletion is opt-in JSON POST; GET and missing confirmations cannot delete."""
    methods = {
        'detections': (database.delete_detections, database.delete_all_detections),
        'alerts': (database.delete_alerts, database.delete_all_alerts),
        'events': (database.delete_events, database.delete_all_events),
    }
    if collection not in methods:
        return alert_json(dict(error='Unknown record collection.'), 404)
    data = request.get_json(silent=True) if request.is_json else None
    if not isinstance(data, dict):
        return alert_json(dict(error='Send a confirmed JSON deletion request.'), 400)
    delete_all = request.path.endswith('/delete-all')
    try:
        if delete_all:
            if set(data) != {'confirmation'} or data['confirmation'] != 'DELETE_ALL':
                raise ValueError('Explicit Delete All confirmation is required.')
            result = methods[collection][1]()
        else:
            if set(data) != {'ids', 'confirmation'} or data['confirmation'] != 'DELETE_SELECTED':
                raise ValueError('Send selected IDs and explicit deletion confirmation.')
            result = methods[collection][0](data['ids'])
    except ValueError as error:
        return alert_json(dict(error=str(error)), 400)
    if result is None:
        return alert_json(dict(error='Records could not be deleted. Please retry when storage is available.'), 503)
    return alert_json(dict(collection=collection, **result))


@app.context_processor
def page_labels():
    names = {
        "dashboard": "Dashboard", "live": "Live View",
        "detections": "Detections", "alerts": "Alerts",
        "history": "Event History", "reports": "Reports",
        "settings": "Settings", "users": "User Management",
    }
    name = names.get(request.endpoint, "VisionGuard")
    overview = request.endpoint == "dashboard"
    alert_summary = database.get_alert_summary()
    return {
        "alert_poll_interval": ALERT_POLL_INTERVAL,
        "video_status_poll_interval": VIDEO_STATUS_POLL_INTERVAL,
        "alert_summary": alert_summary,
        "alert_storage": database.status(),
        "page_name": name,
        "page_heading": "Surveillance overview" if overview else name,
        "page_subtitle": "A clear view of your monitored space." if overview
        else "Stored local records · Malaysia time (UTC+08:00)" if request.endpoint in ('history','detections','alerts','reports')
        else "Camera preview and behaviour monitoring" if request.endpoint == 'live'
        else "Persistent AI, behaviour and image-processing settings" if request.endpoint == "settings"
        else "Interactive front-end demonstration · sample data only",
    }


@app.get("/api/status")
def system_status():
    """Report cached camera/AI/behaviour state and local storage availability."""
    # Cached source state: status polling never opens or interrupts the camera.
    # SQLite persists detections, behaviour triggers, and internal alerts.
    response = jsonify(
        system=app.config["SYSTEM_NAME"],
        version=app.config["VERSION"],
        mode=app.config["MODE"],
        status="running",
        camera=video_source.info()["camera"],
        video_source=video_source.info()["source"],
        ai=detector.status()["ai"],
        **tracking.status(),
        **low_light.status(),
        **intrusion.status(),
        **database.status(),
        alerts="active" if database.status()['database'] == 'connected' else "error",
    )
    response.headers["Cache-Control"] = "no-store"
    return response


@app.errorhandler(404)
def page_not_found(error):
    return render_template("error.html", code=404,
                           heading="Page not found",
                           message="The page you requested is unavailable. Return to the dashboard to continue."), 404


@app.errorhandler(500)
def internal_server_error(error):
    # Flask logs the underlying exception; do not expose it in the page.
    return render_template("error.html", code=500,
                           heading="Something went wrong",
                           message="VisionGuard could not complete this request. Try again or return to the dashboard."), 500


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    try:
        push_store.initialize()
        push_service.start()
        atexit.register(push_service.close)
    except Exception:
        logging.getLogger(__name__).warning('Push setup unavailable; surveillance remains operational.')
    # Import, weight loading and first prediction run before serving requests.
    # This prepares ONLY the existing shared model: no camera or monitoring starts.
    # Later prepare() calls in /api/video/start return immediately when loaded.
    print("[VisionGuard startup] Preparing YOLO on the main thread before starting Flask", flush=True)
    try:
        detector.prepare()
        detector.warmup()
    except DetectionUnavailable as error:
        # Keep dashboard/error reporting available if dependencies/weights fail.
        print(f"[VisionGuard startup] YOLO unavailable: {error}", flush=True)
        print("[VisionGuard startup] Starting Flask so the dashboard can report the error", flush=True)
    else:
        tracking_error = tracking.prepare()
        if tracking_error:
            print(f"[VisionGuard startup] Tracking startup check: {tracking_error}", flush=True)
        else:
            print("[VisionGuard startup] BoT-SORT libraries ready", flush=True)
        print("[VisionGuard startup] YOLO ready; starting Flask (camera remains stopped)", flush=True)
    app.run(host=app.config["HOST"], port=app.config["PORT"])
