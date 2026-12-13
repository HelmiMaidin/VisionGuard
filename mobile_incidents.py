"""Mobile-safe adapters over existing master incidents and cached runtime state.

No capture, inference, schema changes or independent incident storage. Every route
is registered behind the existing paired-device bearer authentication decorator.
"""
from math import isfinite

from flask import g, jsonify, request, send_file

from incident_manager import behaviour_names
from mobile_pairing import PairingError


class MobileIncidents:
    def __init__(self, database, snapshots, camera_state, monitoring_state):
        self.database = database
        self.snapshots = snapshots
        self.camera_state = camera_state
        self.monitoring_state = monitoring_state

    def record(self, incident_id):
        row = self.database.get_event_by_id(incident_id)
        if row is None:
            if self.database.error:
                raise PairingError('storage_unavailable', 'Incident storage is unavailable. Try again.', 503)
            raise PairingError('incident_not_found', 'This incident is no longer available.', 404)
        if not behaviour_names(row['event_type']):
            raise PairingError('incident_not_found', 'This incident is no longer available.', 404)
        return row

    def evidence(self, row, enhanced=False):
        reference = row.get('snapshot_path')
        if self.snapshots.belongs_to(reference, row['event_id']):
            return self.snapshots.enhanced(reference) if enhanced else self.snapshots.resolve(reference)
        return None

    def payload(self, row):
        confidence = row.get('confidence')
        valid_confidence = (isinstance(confidence, (int, float)) and isfinite(confidence)
                            and 0 <= confidence <= 1)
        return dict(id=row['id'], behaviours=behaviour_names(row['event_type']),
                    track_id=row['tracking_id'], camera=row['camera_source'],
                    timestamp=self.database.local_time(row['timestamp']),
                    severity=row['severity'], status=row['status'],
                    reviewed=row['status'] == 'Reviewed', has_evidence=self.evidence(row) is not None,
                    has_enhanced_evidence=self.evidence(row, enhanced=True) is not None,
                    confidence=confidence if valid_confidence else None)


def register_incident_routes(blueprint, authenticated, body, service):
    def data():
        if service is None:
            raise PairingError('unavailable', 'Mobile incident access is not configured.', 503)
        return service

    @blueprint.get('/status')
    @authenticated
    def status():
        adapter = data()
        summary = adapter.database.incident_summary()
        if summary is None:
            raise PairingError('storage_unavailable', 'Incident storage is unavailable. Try again.', 503)
        camera = adapter.camera_state()
        monitoring = adapter.monitoring_state()
        return jsonify(success=True,
            system=dict(name=g.mobile_registration['system']['system_name'], online=True),
            camera=dict(active=camera.get('camera') == 'connected',
                        state=camera.get('camera', 'waiting'), source=camera.get('source')),
            monitoring=dict(active=monitoring.get('monitoring_enabled', False),
                            state=monitoring.get('behaviour_monitoring', 'stopped')),
            incidents=dict(today=summary['today']), timezone=str(adapter.database.timezone),
            latest_incident=adapter.payload(summary['latest']) if summary['latest'] else None)

    @blueprint.get('/incidents')
    @authenticated
    def incidents():
        if set(request.args) - {'limit', 'offset'} or any(len(request.args.getlist(k)) != 1 for k in request.args):
            raise PairingError('invalid_request', 'Use one limit and offset parameter.')
        def number(key, default, low, high):
            raw = request.args.get(key, str(default))
            if not raw.isascii() or not raw.isdigit() or len(raw) > 7 or not low <= int(raw) <= high:
                raise PairingError('invalid_request', f'Invalid {key}.')
            return int(raw)
        limit, offset = number('limit', 50, 1, 100), number('offset', 0, 0, 1000000)
        adapter = data()
        page = adapter.database.incident_page(limit, offset)
        if page is None:
            raise PairingError('storage_unavailable', 'Incident storage is unavailable. Try again.', 503)
        return jsonify(success=True, incidents=[adapter.payload(row) for row in page['rows']],
                       limit=limit, offset=offset, has_more=page['has_more'],
                       timezone=str(adapter.database.timezone))

    @blueprint.get('/incidents/<int:incident_id>')
    @authenticated
    def incident(incident_id):
        adapter = data()
        return jsonify(success=True, incident=adapter.payload(adapter.record(incident_id)))

    @blueprint.get('/incidents/<int:incident_id>/evidence')
    @authenticated
    def evidence(incident_id):
        if (set(request.args) - {'variant'} or len(request.args.getlist('variant')) > 1
                or request.args.get('variant', 'original') not in ('original', 'enhanced')):
            raise PairingError('invalid_request', 'Choose original or enhanced evidence.')
        adapter = data()
        path = adapter.evidence(adapter.record(incident_id), enhanced=request.args.get('variant') == 'enhanced')
        if path is None:
            raise PairingError('evidence_not_found', 'Evidence is not available for this incident.', 404)
        try:
            # Full authenticated responses only: never redirect to public static URLs.
            return send_file(path, mimetype='image/jpeg', conditional=False, etag=False, max_age=0)
        except OSError:
            raise PairingError('evidence_not_found', 'Evidence is no longer available.', 404) from None

    @blueprint.post('/incidents/<int:incident_id>/review')
    @authenticated
    def review(incident_id):
        if body():
            raise PairingError('invalid_request', 'Send an empty JSON object to mark reviewed.')
        adapter = data()
        adapter.record(incident_id)
        result = adapter.database.mark_incident_reviewed(incident_id)
        if result is None:
            raise PairingError('storage_unavailable', 'Review could not be saved. Try again.', 503)
        if not result:
            raise PairingError('incident_not_found', 'This incident is no longer available.', 404)
        return jsonify(success=True, incident=adapter.payload(adapter.record(incident_id)))
