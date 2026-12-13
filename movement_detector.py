"""Lightweight per-person image-plane speed; no action or identity recognition."""
from datetime import datetime, timezone
import logging
from math import hypot, isfinite
from time import monotonic
from uuid import uuid4

LOGGER = logging.getLogger(__name__)


class MovementSession:
    def __init__(self, threshold, confirm_frames, reset_seconds, events, source,
                 session_id, clock=monotonic, event_sink=None):
        if not isfinite(threshold) or threshold <= 0:
            raise ValueError('Movement speed threshold must be positive pixels/second.')
        if type(confirm_frames) is not int or confirm_frames < 2:
            raise ValueError('Movement confirmation needs at least two readings.')
        if not isfinite(reset_seconds) or reset_seconds <= 0:
            raise ValueError('Movement reset time must be positive seconds.')
        self.threshold = threshold
        self.confirm_frames = confirm_frames
        self.reset_seconds = reset_seconds
        self.events, self.source, self.session_id = events, source, session_id
        self.clock = clock
        self.people = {}
        self.visible = {}
        self.shape = None
        self.error = None
        self.event_sink = event_sink

    def finish(self, person_id, reason):
        state = self.people.pop(person_id)
        if state['event'] is not None:
            state['event'].update(status=reason, ended_at=datetime.now(timezone.utc).isoformat())

    def update(self, positions, shape):
        """Only observed tracked people. Loss/resize reseeds position, never bridges jumps."""
        try:
            self._update(positions, shape)
            self.error = None
        except Exception as error:
            LOGGER.warning('Movement detection failed; other processing continues: %s', error)
            self.reset('error')
            self.error = f'Unusual movement unavailable: {error}. Other detection continues.'

    def _update(self, positions, shape):
        now = self.clock()
        if shape != self.shape:
            self.reset('resolution_changed')
            self.shape = shape
        for person_id in list(self.people):
            if person_id not in positions:
                self.finish(person_id, 'tracking_lost')
        self.visible = {}
        for person_id, point in positions.items():
            if not all(isfinite(value) for value in point):
                raise ValueError('Non-finite movement coordinates.')
            state = self.people.get(person_id)
            # A long processing gap is not evidence of continuous fast movement.
            if state is not None and now - state['last_seen'] > .75:
                self.finish(person_id, 'tracking_gap')
                state = None
            if state is None:
                state = dict(point=point, at=now, last_seen=now, speed=None,
                             count=0, active=False, normal_since=None, event=None)
                self.people[person_id] = state
            else:
                elapsed = now - state['at']
                # Sample at most 20 Hz to limit tiny-dt noise; accumulate travel otherwise.
                if elapsed >= .05:
                    speed = hypot(point[0]-state['point'][0], point[1]-state['point'][1]) / elapsed
                    state.update(point=point, at=now, speed=speed)
                    if speed > self.threshold + 1e-6:  # Ignore floating-point equality noise.
                        state['count'] += 1
                        state['normal_since'] = None
                        if not state['active'] and state['count'] >= self.confirm_frames:
                            state['active'] = True
                            state['event'] = dict(event_id=uuid4().hex, session_id=self.session_id,
                                person_id=person_id, event_type='Unusual Movement',
                                timestamp=datetime.now(timezone.utc).isoformat(),
                                movement_speed=round(speed, 1), unit='px/s',
                                camera=self.source, status='active')
                            self.events.append(state['event'])
                            if self.event_sink is not None:
                                self.event_sink(state['event'])
                    else:
                        state['count'] = 0
                        if state['active']:
                            if state['normal_since'] is None:
                                state['normal_since'] = now
                            if now - state['normal_since'] >= self.reset_seconds:
                                state['active'] = False
                                state['event'].update(status='resolved', ended_at=datetime.now(timezone.utc).isoformat())
                                state['event'] = None
                state['last_seen'] = now
            self.visible[person_id] = dict(person_id=person_id,
                movement_speed=round(state['speed'], 1) if state['speed'] is not None else None,
                unusual=state['active'])

    def reset(self, reason='stopped'):
        for person_id in list(self.people):
            self.finish(person_id, reason)
        self.visible.clear()
        self.shape = None
        self.error = None
