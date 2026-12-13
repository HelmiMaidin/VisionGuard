"""Combine behaviour callbacks, without changing their detection algorithms."""
from datetime import datetime, timezone

from alert_config import INCIDENT_WINDOW_SECONDS

BEHAVIOURS = ('Intrusion', 'Loitering', 'Unusual Movement')


def behaviour_names(value):
    """Canonical, unique, supported names; also reads existing single-type rows."""
    names = value.split(',') if isinstance(value, str) else list(value or ())
    names = {name.strip() for name in names if isinstance(name, str)}
    return [name for name in BEHAVIOURS if name in names]


class IncidentGrouper:
    def __init__(self, window=INCIDENT_WINDOW_SECONDS):
        self.window = window
        self.active = {}

    def clear(self):
        self.active.clear()

    def begin_new_visit(self, session_id, camera, track_id):
        """A confirmed exit followed by re-entry is a new intrusion incident."""
        self.active.pop((session_id, camera, track_id), None)

    def add(self, event, confidence):
        moment = datetime.fromisoformat(event['timestamp'])
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
        # Include session and camera: IDs are temporary and can restart at 1.
        key = (event['session_id'], event['camera'], event['person_id'])
        self.active = {key: incident for key, incident in self.active.items()
                       if 0 <= (moment - incident['start']).total_seconds() <= self.window}
        incident = self.active.get(key)
        if incident is None:
            saved = dict(event)
            saved['behaviours'] = behaviour_names(event['event_type'])
            incident = dict(start=moment, event=saved, confidence=confidence,
                            evidence_type=event['event_type'], evidence_score=None)
            self.active[key] = incident
        else:
            saved = incident['event']
            saved['behaviours'] = behaviour_names(saved['behaviours'] + [event['event_type']])
            if confidence is not None:
                incident['confidence'] = max(incident['confidence'] or 0, confidence)
            for field in ('dwell_duration', 'movement_speed'):
                if event.get(field) is not None:
                    saved[field] = max(saved.get(field) or 0, event[field])
        saved = incident['event']
        saved['event_type'] = ', '.join(saved['behaviours'])
        # The original UUID and timestamp are the stable incident identity/start.
        return incident
