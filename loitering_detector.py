"""Per-track dwell timing in the existing user-selected zone; memory only."""
from datetime import datetime, timezone
import logging
from time import monotonic
from uuid import uuid4

LOGGER = logging.getLogger(__name__)


def utc_time():
    return datetime.now(timezone.utc).isoformat()


class LoiteringSession:
    def __init__(self, threshold, loss_grace, events, source, session_id, clock=monotonic, event_sink=None):
        self.threshold = threshold
        self.loss_grace = loss_grace
        self.events = events
        self.source = source
        self.session_id = session_id
        self.clock = clock
        self.people = {}
        self.visible = {}
        self.error = None
        self.event_sink = event_sink

    def finish(self, person_id, reason):
        state = self.people.pop(person_id)
        if state['event'] is not None:
            state['event'].update(status=reason, ended_at=utc_time())

    def update(self, observed):
        """observed maps tracked PERSON IDs to inside/outside. Never fire unseen."""
        try:
            self._update(observed)
            self.error = None
        except Exception as error:
            if self.error is None:
                LOGGER.warning('Loitering timing failed; intrusion/detection continue: %s', error)
            self.error = f'Loitering unavailable: {error}. Intrusion and object detection continue.'
            self.visible = {}

    def _update(self, observed):
        now = self.clock()
        for person_id, state in list(self.people.items()):
            if observed.get(person_id) is False:
                self.finish(person_id, 'resolved')
            elif now - state['last_seen'] > self.loss_grace:
                self.finish(person_id, 'ended')
            elif person_id not in observed and state['event'] is not None:
                state['event']['status'] = 'temporarily_lost'
        self.visible = {}
        for person_id, inside in observed.items():
            if not inside:
                continue
            if person_id not in self.people:
                self.people[person_id] = dict(entered=now, entry_time=utc_time(), last_seen=now, event=None)
            state = self.people[person_id]
            state['last_seen'] = now
            dwell = max(0, now - state['entered'])
            if dwell >= self.threshold and state['event'] is None:
                detected_at = utc_time()
                state['event'] = dict(event_id=uuid4().hex, session_id=self.session_id,
                                      person_id=person_id, event_type='Loitering',
                                      entry_time=state['entry_time'], detection_time=detected_at,
                                      timestamp=detected_at, dwell_duration=round(dwell, 1),
                                      camera=self.source, status='active')
                self.events.append(state['event'])
                if self.event_sink is not None:
                    self.event_sink(state['event'])
            if state['event'] is not None:
                state['event'].update(status='active', dwell_duration=round(dwell, 1))
            self.visible[person_id] = dict(person_id=person_id, dwell_seconds=round(dwell, 1),
                                            loitering=state['event'] is not None)

    def reset(self, reason='stopped'):
        for person_id in list(self.people):
            self.finish(person_id, reason)
        self.visible.clear()
        self.error = None
