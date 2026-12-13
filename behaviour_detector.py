"""Coordinate person-only intrusion, loitering, and movement; temporary state only."""

from collections import deque
from contextlib import nullcontext
from datetime import datetime, timezone
import logging
from math import isfinite
from threading import RLock
from time import monotonic
from uuid import uuid4

from detection_utils import tracking_id

import cv2
import numpy as np
from loitering_detector import LoiteringSession
from movement_detector import MovementSession
from evidence_frames import EvidenceFrameBuffer
from incident_manager import IncidentGrouper
from alert_config import INCIDENT_EVIDENCE_IMPROVEMENT, INCIDENT_EVIDENCE_MIN_GAIN

LOGGER = logging.getLogger(__name__)
# Enable temporarily and restart manually for detailed terminal diagnostics.
# Normal operation leaves DEBUG output off; sampled coordinate logs are 1 Hz.
INTRUSION_DEBUG = False
if INTRUSION_DEBUG:
    LOGGER.setLevel(logging.DEBUG)
    LOGGER.addHandler(logging.StreamHandler())
    LOGGER.propagate = False


def timestamp():
    return datetime.now(timezone.utc).isoformat()


class IntrusionSession:
    """Use the existing track IDs; never infer identity from an untracked box."""

    def __init__(self, manager, source):
        self.manager = manager
        self.source = source
        self.session_id = uuid4().hex
        self.people = {}
        self.frame_number = 0
        self.visible_ids = set()
        self.started = False
        self.tracking_available = False
        self.error = None
        self.confidences = {}
        self.pending_evidence = {}  # New events from this inference frame only.
        self.evidence_frames = EvidenceFrameBuffer()
        self.incidents = IncidentGrouper()
        self.detection_provider = None  # Supplies an actual saved detection ID from this stream.
        self.debug_frame = None
        self.debug_people = []
        self.last_intrusion = None
        self._debug_at = float('-inf')
        self._warning_at = float('-inf')
        self.movement = (MovementSession(manager.movement_threshold, manager.movement_confirm_frames,
                         manager.movement_reset_seconds, manager.movement_events, source, self.session_id,
                         event_sink=self.save_behaviour_event)
                         if manager.movement_threshold is not None else None)
        self.loitering = (LoiteringSession(manager.loitering_threshold, manager.loitering_loss_grace,
                                          manager.loitering_events, source, self.session_id,
                                          event_sink=self.save_behaviour_event)
                          if manager.loitering_threshold is not None else None)

    def zone_polygon(self, width, height):
        """Normalized browser rectangle -> actual processing-frame pixel polygon."""
        left, top, right, bottom = self.manager.zone
        return np.array([[left * width, top * height], [right * width, top * height],
                         [right * width, bottom * height], [left * width, bottom * height]], dtype=np.float32)

    def is_inside_zone(self, point, width, height):
        return cv2.pointPolygonTest(self.zone_polygon(width, height), tuple(map(float, point)), False) >= 0

    def warn_skipped_person(self, reason):
        if self.manager.monitoring_enabled and monotonic() - self._warning_at >= 10:
            LOGGER.warning('Intrusion skipped a person: %s. Other valid tracked people are still evaluated.', reason)
            self._warning_at = monotonic()

    def save_behaviour_event(self, event):
        incident = self.incidents.add(event, self.confidences.get(event['person_id']))
        saved = incident['event']
        LOGGER.debug('Intrusion/behaviour track_id=%s trigger=%s incident=%s action=%s behaviours=%s',
                     event['person_id'], event['event_type'], saved['event_id'],
                     'new_incident' if saved['event_id'] == event['event_id'] else 'combined_incident_update',
                     saved['event_type'])
        # Retain the raw trigger for frame eligibility; saved event_type may be combined.
        if self.manager.snapshots is not None:
            self.pending_evidence[saved['event_id']] = (incident, dict(event))
            return 'pending_evidence'
        return self._store_event(saved, incident['confidence'])

    def _store_event(self, event, confidence):
        if self.manager.database is not None:
            try:
                if self.detection_provider is not None:
                    try:
                        link = self.detection_provider(event['person_id'])
                    except Exception as error:
                        LOGGER.warning('Detection link unavailable; incident will still be saved: %s', error)
                        link = None
                    event.pop('detection_id', None)
                    event.pop('detection_session_id', None)
                    if link is not None:
                        event.update(detection_id=link['id'], detection_session_id=link['session_id'])
                saved = self.manager.database.save_behaviour_event(event, confidence)
                LOGGER.debug('Intrusion/behaviour storage incident=%s track_id=%s behaviours=%s result=%s',
                             event['event_id'], event['person_id'], event['event_type'],
                             'saved' if saved else 'pending_retry')
                return 'saved' if saved else 'pending_retry'
            except Exception as error:
                LOGGER.warning('Event storage failed; behaviour detection continues: %s', error)
                return 'failed'
        return 'memory_only'

    def remember_evidence_frame(self, frame, result):
        with self.manager.lock:
            if self.manager.snapshots is not None:
                self.evidence_frames.remember(frame, result, self.manager.revision)

    def finish_frame(self, clean_frame=None):
        """One database incident and one primary JPEG for all grouped callbacks."""
        with self.manager.lock:
            pending = list(self.pending_evidence.values())
            self.pending_evidence.clear()
            for incident, trigger in pending:
                event = incident['event']
                guard = (self.manager.database.incident_write_guard(event)
                         if self.manager.database is not None else nullcontext(True))
                with guard as allowed:
                    if not allowed:
                        LOGGER.debug('Intrusion/behaviour incident=%s suppressed=master_record_deleted', event['event_id'])
                        continue
                    original_path = event.get('snapshot_path')
                    existing = original_path and self.manager.snapshots.resolve(original_path) is not None
                    selected = None
                    score = None
                    if clean_frame is not None:
                        try:
                            trigger['evidence_behaviours'] = event['event_type']
                            selected = self.evidence_frames.select(trigger, self.manager.zone)
                            score = self.evidence_frames.last_score if selected is not None else None
                        except Exception as error:
                            LOGGER.warning('Evidence selection failed; using trigger clean_frame: %s', error)
                    previous_score = incident['evidence_score']
                    improved = (score is not None and previous_score is not None
                                and score >= previous_score * INCIDENT_EVIDENCE_IMPROVEMENT
                                and score - previous_score >= INCIDENT_EVIDENCE_MIN_GAIN)
                    # Unknown quality cannot justify replacing valid original evidence.
                    if not existing or improved:
                        try:
                            evidence = selected if selected is not None else clean_frame
                            identity = dict(event, event_type=incident['evidence_type'])
                            if evidence is not None:
                                path = (self.manager.snapshots.capture(evidence, identity, replace=True) if existing
                                        else self.manager.snapshots.capture(evidence, identity))
                                if path:
                                    event['snapshot_path'] = path
                                    incident['evidence_score'] = score
                        except Exception as error:
                            LOGGER.warning('Evidence unavailable; incident storage continues: %s', error)
                    storage = self._store_event(event, incident['confidence'])
                    if self.last_intrusion and self.last_intrusion['person_id'] == event['person_id']:
                        self.last_intrusion.update(storage=storage, incident_id=event['event_id'])


    def observe_people(self, result, frame_shape=None):
        """One bad/untracked box cannot suppress other valid tracked people."""
        result_height, result_width = result.orig_shape
        height, width = frame_shape if frame_shape is not None else result.orig_shape
        if min(height, width, result_height, result_width) <= 0:
            raise ValueError('Invalid processing-frame resolution.')
        scale_x, scale_y = width / result_width, height / result_height
        self.debug_frame = dict(width=int(width), height=int(height),
                                result_width=int(result_width), result_height=int(result_height))
        polygon = self.zone_polygon(width, height) if self.manager.zone is not None else None
        observed, positions, confidences, readings = {}, {}, {}, []
        for box in result.boxes:
            try:
                if float(box.cls.item()) != 0:
                    continue
                x1, y1, x2, y2 = map(float, box.xyxy[0].tolist())
                confidence = float(box.conf.item())
                if (not all(isfinite(value) for value in (x1, y1, x2, y2, confidence))
                        or x2 <= x1 or y2 <= y1 or not 0 <= confidence <= 1):
                    raise ValueError('Non-finite or invalid person box/confidence')
                # Normally result.orig_shape == frame_shape. Explicitly handle a
                # differently sized Results object instead of mixing coordinates.
                bounds = [x1 * scale_x, y1 * scale_y, x2 * scale_x, y2 * scale_y]
                point = ((bounds[0] + bounds[2]) / 2, bounds[3])
                test = float(cv2.pointPolygonTest(polygon, point, False)) if polygon is not None else None
                inside = test >= 0 if test is not None else None
                person_id = None
                reason = None
                if not box.is_track or box.id is None:
                    reason = 'Missing tracking ID; waiting for a confirmed track'
                else:
                    person_id = tracking_id(box)
                    if person_id is None:
                        reason = 'Invalid tracking ID; waiting for a valid integer track'
                reading = dict(person_id=person_id, bounding_box=bounds,
                               bottom_centre=list(point), inside=inside, polygon_result=test,
                               confidence=confidence, skipped_reason=reason,
                               action='skipped' if reason else 'observed')
                readings.append(reading)
                if reason:
                    self.warn_skipped_person(reason)
                    continue
                observed[person_id] = inside
                positions[person_id] = point
                confidences[person_id] = confidence
            except (ValueError, TypeError, AttributeError, IndexError, OverflowError, cv2.error) as error:
                reason = 'Malformed person detection: ' + str(error)
                readings.append(dict(person_id=None, bounding_box=None, bottom_centre=None,
                                     inside=None, polygon_result=None, confidence=None,
                                     skipped_reason=reason, action='skipped'))
                self.warn_skipped_person(reason)
        self.debug_people = readings
        self.confidences = confidences
        if LOGGER.isEnabledFor(logging.DEBUG) and monotonic() - self._debug_at >= 1:
            self._debug_at = monotonic()
            LOGGER.debug('Intrusion frame=%sx%s result=%sx%s monitoring=%s tracking=%s zone_polygon=%s',
                         width, height, result_width, result_height, self.manager.monitoring_enabled,
                         self.tracking_available, polygon.tolist() if polygon is not None else None)
            for reading in readings:
                state = self.people.get(reading['person_id'])
                suppressed = bool(state and state['inside'] and reading['inside'])
                LOGGER.debug('Intrusion track_id=%s bbox=%s foot=%s polygon_result=%s inside=%s '
                             'suppressed_already_inside=%s skipped=%s',
                             reading['person_id'], reading['bounding_box'], reading['bottom_centre'],
                             reading['polygon_result'], reading['inside'], suppressed, reading['skipped_reason'])
        return observed, positions

    def detect_intrusion(self, result, frame_shape=None):
        observed, positions = self.observe_people(result, frame_shape)
        self.frame_number += 1
        readings_by_id = {reading['person_id']: reading for reading in self.debug_people
                          if reading['person_id'] is not None}
        for person_id, inside in observed.items():
            previous = self.people.get(person_id)
            was_inside = previous is not None and previous['inside']
            event = previous['event'] if previous else None
            if inside and not was_inside:
                if previous is not None and previous['event'] is not None:
                    self.incidents.begin_new_visit(self.session_id, self.source, person_id)
                event = dict(event_id=uuid4().hex, session_id=self.session_id,
                             person_id=person_id, event_type='Intrusion',
                             timestamp=timestamp(), camera=self.source, status='active')
                self.manager.events.append(event)
                storage = self.save_behaviour_event(event)
                self.last_intrusion = dict(event_id=event['event_id'], person_id=person_id,
                                           timestamp=event['timestamp'], storage=storage)
                action = 'entry_event_created'
                LOGGER.debug('Intrusion track_id=%s action=%s event=%s storage=%s', person_id, action, event['event_id'], storage)
            elif was_inside and not inside:
                event.update(status='resolved', ended_at=timestamp())
                action = 'exit_state_reset'
                LOGGER.debug('Intrusion track_id=%s action=%s; next entry starts a new visit', person_id, action)
            else:
                action = 'suppressed_already_inside' if inside else 'outside'
            if inside:
                event['status'] = 'active'
            readings_by_id[person_id].update(action=action, suppressed_by_state=bool(inside and was_inside))
            self.people[person_id] = dict(inside=inside, event=event,
                                         last_seen=self.frame_number)
        # Create entry incidents first so behaviours confirmed on this same frame
        # join the correct visit rather than a previous visit's combined incident.
        if self.movement is not None:
            self.movement.update(positions, frame_shape if frame_shape is not None else result.orig_shape)
        if self.loitering is not None:
            self.loitering.update(observed)
        # Brief loss does not count as leaving the zone or reset entry state.
        for person_id, state in list(self.people.items()):
            if person_id in observed:
                continue
            expired = self.frame_number - state['last_seen'] > self.manager.lost_buffer
            if state['inside']:
                state['event']['status'] = 'ended' if expired else 'temporarily_lost'
                if expired:
                    state['event']['ended_at'] = timestamp()
            if expired:
                del self.people[person_id]
        return {person_id for person_id, inside in observed.items() if inside}

    def draw_zone(self, frame, intruders):
        height, width = frame.shape[:2]
        polygon = self.zone_polygon(width, height)
        first = tuple(min(limit - 1, max(0, round(value))) for value, limit in zip(polygon[0], (width, height)))
        last = tuple(min(limit - 1, max(0, round(value))) for value, limit in zip(polygon[2], (width, height)))
        color = (75, 75, 245) if intruders else (50, 190, 235)
        cv2.rectangle(frame, first, last, color, 2)
        cv2.putText(frame, 'RESTRICTED ZONE', (first[0], max(18, first[1] - 8)),
                    cv2.FONT_HERSHEY_SIMPLEX, .55, color, 2, cv2.LINE_AA)
        # Temporary diagnostic marker: this point, not box overlap, is tested.
        if self.manager.monitoring_enabled:
            for person in self.debug_people:
                if person['person_id'] is None:
                    continue
                x, y = person['bottom_centre']
                point = (max(0, min(width - 1, round(x))), max(0, min(height - 1, round(y))))
                cv2.circle(frame, point, 5, (75, 75, 245) if person['inside'] else (80, 220, 100), -1)
        if intruders:
            cv2.rectangle(frame, (0, 0), (width - 1, 64), (20, 20, 65), -1)
            cv2.putText(frame, 'INTRUSION DETECTED', (12, 25),
                        cv2.FONT_HERSHEY_SIMPLEX, .65, color, 2, cv2.LINE_AA)
            ids = ', '.join(map(str, sorted(intruders)))
            cv2.putText(frame, f'Person ID: {ids}', (12, 51),
                        cv2.FONT_HERSHEY_SIMPLEX, .55, color, 2, cv2.LINE_AA)
        return frame

    def annotate(self, frame, result, tracking_available=True):
        """Intrusion failures cannot suppress YOLO boxes or stop video delivery."""
        with self.manager.lock:
            try:
                self.manager.sync_settings()
                self.tracking_available = tracking_available
                self.started = True
                if not self.manager.monitoring_enabled:
                    self.observe_people(result, frame.shape[:2])
                    for reading in self.debug_people:
                        if reading['person_id'] is not None:
                            reading['action'] = 'monitoring_stopped'
                    self.visible_ids.clear()
                    self.error = None
                    output = (self.draw_zone(frame.copy(), set())
                              if self.manager.zone is not None and not self.manager.configuring else frame)
                    return output, set()
                if not tracking_available:
                    self.observe_people(result, frame.shape[:2])
                    for reading in self.debug_people:
                        if reading['person_id'] is not None:
                            reading['action'] = 'tracking_unavailable'
                    if self.movement is not None:
                        self.movement.update({}, frame.shape[:2])
                    if self.loitering is not None:
                        self.loitering.update({})
                    for state in self.people.values():
                        if state['inside']:
                            state['event']['status'] = 'tracking_unavailable'
                intruders = self.detect_intrusion(result, frame.shape[:2]) if tracking_available else set()
                # Work on a copy: failed drawing must not damage the normal output.
                output = self.draw_zone(frame.copy(), intruders)
                output = self.draw_loitering(output)
                output = self.draw_movement(output, intruders)
                self.visible_ids = intruders
                self.started = True
                self.error = None
                return output, intruders
            except Exception as error:
                if self.error is None:
                    LOGGER.warning('Intrusion monitoring failed; normal detection continues: %s', error)
                self.error = f'Intrusion monitoring unavailable: {error}. Normal detection continues.'
                self.visible_ids = set()
                if self.movement is not None:
                    self.movement.reset('behaviour_error')
                return frame, set()

    def draw_cached(self, frame):
        """Render the previous observation on fresh video; never update event state."""
        with self.manager.lock:
            intruders = set(self.visible_ids) if self.manager.monitoring_enabled else set()
            if self.manager.zone is not None and not self.manager.configuring:
                frame = self.draw_zone(frame, intruders)
            if self.manager.monitoring_enabled:
                frame = self.draw_loitering(frame)
                frame = self.draw_movement(frame, intruders)
            return frame, intruders

    def dwell_for(self, person_id):
        with self.manager.lock:
            return self.loitering.visible.get(person_id) if self.loitering is not None else None

    def banner_height(self):
        with self.manager.lock:
            height = 122 if self.loitering and any(person['loitering'] for person in self.loitering.visible.values()) else 64 if self.visible_ids else 0
            return height + 58 if self.movement and any(person['unusual'] for person in self.movement.visible.values()) else height

    def movement_for(self, person_id):
        with self.manager.lock:
            return self.movement.visible.get(person_id) if self.movement is not None else None

    def draw_movement(self, frame, intruders):
        if self.movement is None:
            return frame
        ids = sorted(person_id for person_id, state in self.movement.visible.items() if state['unusual'])
        if not ids:
            return frame
        try:
            output = frame.copy()
            top = 122 if self.loitering and any(person['loitering'] for person in self.loitering.visible.values()) else 64 if intruders else 0
            color = (235, 150, 245)
            cv2.rectangle(output, (0, top), (output.shape[1]-1, top+57), (45, 20, 45), -1)
            cv2.putText(output, 'UNUSUAL MOVEMENT DETECTED', (12, top+23),
                        cv2.FONT_HERSHEY_SIMPLEX, .6, color, 2, cv2.LINE_AA)
            cv2.putText(output, 'Person ID: ' + ', '.join(map(str, ids)), (12, top+47),
                        cv2.FONT_HERSHEY_SIMPLEX, .5, color, 2, cv2.LINE_AA)
            return output
        except Exception as error:
            LOGGER.warning('Movement overlay failed; other detection continues: %s', error)
            return frame

    def draw_loitering(self, frame):
        """Separate optional overlay: its failure cannot hide the intrusion overlay."""
        if self.loitering is None:
            return frame
        detected = [person_id for person_id, state in self.loitering.visible.items() if state['loitering']]
        if not detected:
            return frame
        try:
            output = frame.copy()
            width = output.shape[1]
            cv2.rectangle(output, (0, 65), (width - 1, 121), (50, 25, 12), -1)
            cv2.putText(output, 'LOITERING DETECTED', (12, 87), cv2.FONT_HERSHEY_SIMPLEX,
                        .65, (40, 190, 255), 2, cv2.LINE_AA)
            details = ', '.join(f"ID {person_id}: {self.loitering.visible[person_id]['dwell_seconds']:.1f}s" for person_id in detected)
            cv2.putText(output, details, (12, 111), cv2.FONT_HERSHEY_SIMPLEX,
                        .5, (40, 190, 255), 2, cv2.LINE_AA)
            return output
        except Exception as error:
            LOGGER.warning('Loitering overlay failed; intrusion/detection continue: %s', error)
            return frame

    def reset(self, reason='stopped'):
        with self.manager.lock:
            self.finish_frame()  # Preserve an unfinished event without using a later frame.
            self.evidence_frames.clear()
            self.incidents.clear()
            for state in self.people.values():
                if state['inside']:
                    state['event'].update(status=reason, ended_at=timestamp())
            self.people.clear()
            self.frame_number = 0
            self.visible_ids.clear()
            self.started = False
            self.tracking_available = False
            self.error = None
            self.debug_frame = None
            self.debug_people = []
            self._debug_at = self._warning_at = float('-inf')
            self.confidences.clear()
            self.last_intrusion = None
            if self.loitering is not None:
                self.loitering.reset(reason)
            if self.movement is not None:
                self.movement.reset(reason)


class IntrusionManager:
    """One zone config, independent stream state, bounded in-memory event history."""

    def __init__(self, zone=None, lost_buffer=45, event_limit=100,
                 loitering_threshold=None, loitering_loss_grace=2,
                 movement_threshold=None, movement_confirm_frames=3, movement_reset_seconds=1,
                 database=None, settings_provider=None, snapshots=None):
        if loitering_threshold is not None and (not isfinite(loitering_threshold) or loitering_threshold <= 0):
            raise ValueError('Loitering threshold must be a positive number of seconds.')
        if not isfinite(loitering_loss_grace) or loitering_loss_grace <= 0:
            raise ValueError('Loitering tracking-loss grace must be positive seconds.')
        self.zone = self.validate_zone(zone) if zone is not None else None
        self.database = database
        self.snapshots = snapshots
        self.settings_provider = settings_provider
        self.monitoring_enabled = False
        self.configuring = False
        self.revision = 0
        self.lost_buffer = lost_buffer
        self.lock = RLock()
        self.events = deque(maxlen=event_limit)
        self.loitering_events = deque(maxlen=event_limit)
        self.loitering_threshold = loitering_threshold
        self.loitering_loss_grace = loitering_loss_grace
        self.movement_threshold = movement_threshold
        self.movement_confirm_frames = movement_confirm_frames
        self.movement_reset_seconds = movement_reset_seconds
        self.movement_events = deque(maxlen=event_limit)
        self.sessions = set()

    def sync_settings(self):
        """Called under the manager lock; preserve zones, IDs and existing dwell times."""
        if self.settings_provider is None:
            return
        values = self.settings_provider()
        self.loitering_threshold = values['loitering_threshold']
        self.movement_threshold = values['unusual_movement_threshold']
        for session in self.sessions:
            if session.loitering is not None:
                session.loitering.threshold = self.loitering_threshold
            if session.movement is not None:
                if session.movement.threshold != self.movement_threshold:
                    # Do not combine high-speed readings from different thresholds.
                    for person in session.movement.people.values():
                        person['count'] = 0
                session.movement.threshold = self.movement_threshold

    @staticmethod
    def validate_zone(zone):
        if (not isinstance(zone, (list, tuple)) or len(zone) != 4
                or any(type(value) not in (int, float) or not 0 <= value <= 1 for value in zone)
                or not (0 <= zone[0] < zone[2] <= 1 and 0 <= zone[1] < zone[3] <= 1)):
            raise ValueError('Draw a valid rectangle inside the video first.')
        return tuple(float(value) for value in zone)

    def stop_monitoring(self, reason='stopped'):
        with self.lock:
            self.monitoring_enabled = False
            self.revision += 1
            for session in self.sessions:
                session.reset(reason)
            return self.status()

    def begin_setup(self):
        with self.lock:
            self.stop_monitoring(reason='paused')
            self.configuring = True
            self.revision += 1
            return self.status()

    def save_zone(self, zone):
        zone = self.validate_zone(zone)
        with self.lock:
            self.stop_monitoring(reason='zone_changed')
            self.zone = zone
            self.configuring = False
            self.revision += 1
            return self.status()

    def clear_zone(self):
        with self.lock:
            self.stop_monitoring(reason='zone_cleared')
            self.zone = None
            self.configuring = False
            self.revision += 1
            return self.status()

    def start_monitoring(self):
        with self.lock:
            if self.zone is None:
                raise ValueError('Please set a restricted zone first.')
            if self.configuring:
                raise ValueError('Save the restricted zone before starting monitoring.')
            if not self.sessions:
                raise ValueError('Start the camera preview first.')
            self.monitoring_enabled = True
            self.revision += 1
            return self.status()

    def new_session(self, source):
        with self.lock:
            self.sync_settings()
            session = IntrusionSession(self, source)
            self.sessions.add(session)
            return session

    def close_session(self, session):
        with self.lock:
            session.reset()
            self.sessions.discard(session)
            if not self.sessions:
                self.monitoring_enabled = False
                self.configuring = False
                self.revision += 1

    def status(self):
        with self.lock:
            self.sync_settings()
            error = next((session.error for session in self.sessions if session.error), None) if self.monitoring_enabled else None
            active = [session for session in self.sessions if self.monitoring_enabled and session.started and session.tracking_available and not session.error]
            ids = sorted({person_id for session in active for person_id in session.visible_ids})
            monitoring = 'stopped' if not self.monitoring_enabled else 'error' if error else 'active' if active else 'waiting_for_tracking'
            zone_state = 'not_set' if self.zone is None else 'active' if self.monitoring_enabled else 'ready'
            loitering_error = next((session.loitering.error for session in active if session.loitering and session.loitering.error), None)
            dwell = [dict(person) for session in active if session.loitering for person in session.loitering.visible.values()]
            loitering_ids = sorted({person['person_id'] for person in dwell if person['loitering']})
            movement_error = next((session.movement.error for session in active if session.movement and session.movement.error), None)
            moving = [dict(person) for session in active if session.movement for person in session.movement.visible.values()]
            movement_ids = sorted({person['person_id'] for person in moving if person['unusual']})
            return dict(behaviour_monitoring=monitoring, restricted_zone=zone_state,
                        movement_detection='error' if movement_error else monitoring if self.movement_threshold is not None else 'stopped',
                        movement_status='unavailable' if movement_error else 'detected' if movement_ids else 'normal' if active and self.movement_threshold is not None else 'stopped',
                        movement_threshold=self.movement_threshold, movement_person_ids=movement_ids,
                        movement_people=moving, movement_message=movement_error,
                        movement_event_count=len(self.movement_events),
                        loitering_detection='error' if loitering_error else monitoring if self.loitering_threshold is not None else 'stopped',
                        loitering_threshold=self.loitering_threshold,
                        loitering_status='detected' if loitering_ids else 'unavailable' if loitering_error else 'normal' if active and self.loitering_threshold is not None else 'stopped',
                        loitering_person_ids=loitering_ids, people_currently_monitored=len(dwell),
                        loitering_people=dwell, loitering_message=loitering_error,
                        loitering_event_count=len(self.loitering_events),
                        restricted_zone_coordinates=list(self.zone) if self.zone is not None else None,
                        zone_configuring=self.configuring, monitoring_enabled=self.monitoring_enabled,
                        zone_revision=self.revision,
                        intrusion_status='intrusion_detected' if ids else 'unavailable' if error else 'normal' if active else 'stopped' if not self.monitoring_enabled else 'not_started',
                        intrusion_person_ids=ids, intrusion_message=error,
                        intrusion_event_count=len(self.events),
                        intrusion_debug=dict(monitoring_enabled=self.monitoring_enabled,
                            zone_configuring=self.configuring,
                            zone_normalized=list(self.zone) if self.zone is not None else None,
                            point_rule='bottom-centre: ((x1 + x2) / 2, y2); body overlap alone does not trigger',
                            sessions=[dict(frame=session.debug_frame,
                                tracking_available=session.tracking_available,
                                zone_pixels=([self.zone[0] * session.debug_frame['width'],
                                              self.zone[1] * session.debug_frame['height'],
                                              self.zone[2] * session.debug_frame['width'],
                                              self.zone[3] * session.debug_frame['height']]
                                             if self.zone is not None and session.debug_frame else None),
                                zone_polygon=(session.zone_polygon(session.debug_frame['width'], session.debug_frame['height']).tolist()
                                              if self.zone is not None and session.debug_frame else None),
                                people=session.debug_people, last_intrusion=session.last_intrusion,
                                error=session.error) for session in self.sessions]))

    def recent_events(self):
        with self.lock:
            return [dict(event) for event in reversed(self.events)]

    def recent_loitering_events(self):
        with self.lock:
            return [dict(event) for event in reversed(self.loitering_events)]

    def recent_movement_events(self):
        with self.lock:
            return [dict(event) for event in reversed(self.movement_events)]
