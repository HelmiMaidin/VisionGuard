"""Persistent per-stream Ultralytics BoT-SORT with native detector-feature ReID."""

from importlib.util import find_spec
import faulthandler
import logging
from pathlib import Path
from threading import RLock
from types import SimpleNamespace
from performance_config import REMOVED_TRACK_LIMIT, STARTUP_DIAGNOSTICS

DEFAULT_CONFIG = Path(__file__).resolve().parent / 'config' / 'botsort_visionguard.yaml'


def load_config(path=DEFAULT_CONFIG):
    from yaml import safe_load

    with Path(path).open(encoding='utf-8') as file:
        config = safe_load(file)
    if not isinstance(config, dict):
        raise ValueError('Tracker configuration must contain a YAML mapping.')
    if config.get('tracker_type') != 'botsort' or not config.get('with_reid') or config.get('model') != 'auto':
        raise ValueError('VisionGuard requires botsort, with_reid: true, and model: auto.')
    buffer = config.get('track_buffer')
    if type(buffer) is not int or not 1 <= buffer <= 1000:
        raise ValueError('Tracker track_buffer must be an integer from 1 to 1000.')
    for key in ('track_high_thresh', 'track_low_thresh', 'new_track_thresh',
                'match_thresh', 'proximity_thresh', 'appearance_thresh'):
        value = config.get(key)
        if type(value) not in (int, float) or not 0 <= value <= 1:
            raise ValueError(f'Tracker {key} must be a number from 0 to 1.')
    return config


class TrackingSession:
    """One BoT-SORT object per stream, reused for every consecutive frame.

    The direct update API has the persistence of model.track(persist=True), while
    keeping different video viewers' track state isolated from the shared model.
    Optional overrides are retained for controlled tests; the app uses YAML only.
    """
    requires_reid = True

    def __init__(self, buffer_frames=None, match_threshold=None, fuse_score=None, config_path=DEFAULT_CONFIG):
        self.started = False
        self.error = None
        self.reid_message = None
        self.reid_feature_count = 0
        self.reid_seen = False
        self._tracker = None
        try:
            if find_spec('lap') is None:
                raise ImportError('Missing lap. Run pip install -r requirements.txt in the project environment.')
            from ultralytics.trackers.bot_sort import BOTSORT

            config = load_config(config_path)
            for key, value in (('track_buffer', buffer_frames), ('match_thresh', match_threshold), ('fuse_score', fuse_score)):
                if value is not None:
                    config[key] = value
            self._tracker = BOTSORT(SimpleNamespace(**config))
        except Exception as error:
            self.error = f'BoT-SORT could not start: {error}. Detection continues without tracking IDs.'

    def update(self, result, features=None):
        """Pass aligned per-detection features; never feed BGR pixels as embeddings."""
        if self._tracker is None or self.error:
            return result
        try:
            self.reid_feature_count = len(features) if features is not None else 0
            self.reid_message = ('Native ReID features unavailable; BoT-SORT motion tracking continues.'
                                 if len(result.boxes) and features is None else None)
            tracks = self._tracker.update(result.boxes.cpu().numpy(), result.orig_img, feats=features)
            # Some Ultralytics releases retain every retired track for the session.
            # Retired tracks are not candidates for association; never trim lost/live IDs.
            retired = getattr(self._tracker, 'removed_stracks', None)
            if isinstance(retired, list) and len(retired) > REMOVED_TRACK_LIMIT:
                del retired[:-REMOVED_TRACK_LIMIT]
            self.reid_seen |= self.reid_feature_count > 0
            self.started = True
            if len(tracks):
                tracked = result[tracks[:, -1].astype(int)]
                tracked.update(boxes=tracks[:, :-1])
                return tracked
            return result
        except Exception as error:
            self.error = f'BoT-SORT failed: {error}. Detection continues without tracking IDs.'
            return result

    def reset(self):
        """Only an explicit file rewind/new sequence resets track state."""
        if self._tracker is not None and not self.error:
            try:
                self._tracker.reset()
                self.started = False
                self.reid_feature_count = 0
                self.reid_seen = False
                self.reid_message = None
            except Exception as error:
                self.error = f'BoT-SORT could not reset: {error}. Detection continues without tracking IDs.'

    def close(self):
        self._tracker = None
        self.started = False
        self.reid_feature_count = 0
        self.reid_seen = False


class TrackingManager:
    """Keep per-viewer state, and report actual ReID use separately from the flag."""

    def __init__(self, config_path=DEFAULT_CONFIG):
        self.config_path = Path(config_path)
        self._config_error = None
        try:
            config = load_config(self.config_path)
            self.buffer_frames = config['track_buffer']
            self.match_threshold = config['match_thresh']
        except Exception as error:
            # Keep Flask/status usable to explain a broken/missing YAML file.
            # This retention value is only a safe behaviour-state cleanup limit;
            # it does not start a tracker with a replacement configuration.
            self.buffer_frames = 75
            self.match_threshold = None
            self._config_error = f'BoT-SORT configuration unavailable: {error}'
        self._sessions = set()
        self._lock = RLock()

    def prepare(self):
        """Import/check BoT-SORT before serving; discard the unused tracker.

        No camera, detections, track updates, monitoring or database writes occur.
        Real streams still create their own persistent tracking session.
        """
        traceback_armed = False
        session = None
        try:
            try:
                if STARTUP_DIAGNOSTICS:
                    faulthandler.dump_traceback_later(30, repeat=False)
                    traceback_armed = True
            except (RuntimeError, OSError, ValueError):
                logging.getLogger(__name__).debug('Tracker traceback diagnostics unavailable', exc_info=True)
            print('[VisionGuard tracking] Preparing BoT-SORT libraries before camera startup', flush=True)
            session = TrackingSession(config_path=self.config_path)
            if session.error:
                self._config_error = session.error
            return session.error
        finally:
            if session is not None:
                session.close()
            if traceback_armed:
                faulthandler.cancel_dump_traceback_later()

    def new_session(self):
        session = TrackingSession(config_path=self.config_path)
        with self._lock:
            self._sessions.add(session)
        return session

    def close_session(self, session):
        with self._lock:
            self._sessions.discard(session)
            session.close()

    def status(self):
        with self._lock:
            error = next((session.error for session in self._sessions if session.error), self._config_error)
            reid_message = next((session.reid_message for session in self._sessions if session.reid_message), None)
            state = 'error' if error else 'active' if any(session.started for session in self._sessions) else 'ready' if self._sessions else 'not_started'
            reid = ('unavailable' if error or reid_message else 'active' if any(session.reid_seen for session in self._sessions)
                    else 'waiting_for_detections' if self._sessions else 'not_started')
            return dict(tracking=state, tracking_message=error, tracker='BoT-SORT',
                        tracking_buffer_frames=self.buffer_frames, tracking_match_threshold=self.match_threshold,
                        reid_enabled=True, reid=reid, reid_message=reid_message,
                        reid_features=sum(session.reid_feature_count for session in self._sessions))
