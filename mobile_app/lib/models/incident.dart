/// One master incident, including its combined behaviours. No paths/credentials.
class Incident {
  const Incident({
    required this.id,
    required this.behaviours,
    required this.trackId,
    required this.camera,
    required this.timestamp,
    required this.severity,
    required this.reviewed,
    required this.hasEvidence,
    this.hasEnhancedEvidence = false,
    this.confidence,
  });
  final int id, trackId;
  final List<String> behaviours;
  final String camera, severity;
  final DateTime timestamp;
  final bool reviewed, hasEvidence, hasEnhancedEvidence;
  final double? confidence;
  String get label => behaviours.join(' • ');

  factory Incident.fromJson(Map<String, dynamic> json) {
    final id = json['id'], track = json['track_id'], names = json['behaviours'];
    final camera = json['camera'],
        severity = json['severity'],
        time = json['timestamp'];
    final reviewed = json['reviewed'],
        evidence = json['has_evidence'],
        confidence = json['confidence'];
    final enhanced = json['has_enhanced_evidence'] ?? false;
    const allowed = ['Intrusion', 'Loitering', 'Unusual Movement'];
    if (id is! int ||
        id < 1 ||
        track is! int ||
        track < 0 ||
        names is! List ||
        names.isEmpty ||
        names.any((v) => !allowed.contains(v)) ||
        names.toSet().length != names.length ||
        camera is! String ||
        camera.isEmpty ||
        severity is! String ||
        severity.isEmpty ||
        time is! String ||
        reviewed is! bool ||
        evidence is! bool ||
        enhanced is! bool ||
        (enhanced && !evidence)) {
      throw const FormatException('Incomplete incident.');
    }
    // Legacy naive timestamps belong to Malaysia, never the phone's local zone.
    final zoned = RegExp(r'(Z|[+-]\d\d:\d\d)$').hasMatch(time)
        ? time
        : '$time+08:00';
    final timestamp = DateTime.tryParse(zoned);
    if (timestamp == null) {
      throw const FormatException('Invalid incident time.');
    }
    return Incident(
      id: id,
      behaviours: List<String>.unmodifiable(names.cast<String>()),
      trackId: track,
      camera: camera,
      timestamp: timestamp.toUtc(),
      severity: severity,
      reviewed: reviewed,
      hasEvidence: evidence,
      hasEnhancedEvidence: enhanced,
      confidence:
          confidence is num &&
              confidence.isFinite &&
              confidence >= 0 &&
              confidence <= 1
          ? confidence.toDouble()
          : null,
    );
  }
}

/// Display the incident in Malaysia time regardless of the phone's timezone.
String incidentTime(DateTime value) {
  final t = value.toUtc().add(const Duration(hours: 8));
  const months = [
    'Jan',
    'Feb',
    'Mar',
    'Apr',
    'May',
    'Jun',
    'Jul',
    'Aug',
    'Sep',
    'Oct',
    'Nov',
    'Dec',
  ];
  final hour = t.hour % 12 == 0 ? 12 : t.hour % 12;
  return '${t.day} ${months[t.month - 1]} ${t.year} · $hour:${t.minute.toString().padLeft(2, '0')} ${t.hour < 12 ? 'AM' : 'PM'} MYT';
}

class IncidentPage {
  const IncidentPage(this.items, this.hasMore, this.offset);
  final List<Incident> items;
  final bool hasMore;
  final int offset;
  factory IncidentPage.fromJson(Map<String, dynamic> json) {
    final rows = json['incidents'],
        more = json['has_more'],
        offset = json['offset'];
    if (rows is! List ||
        more is! bool ||
        offset is! int ||
        offset < 0 ||
        rows.length > 100) {
      throw const FormatException('Invalid incident page.');
    }
    return IncidentPage(
      List<Incident>.unmodifiable(
        rows.map((row) {
          if (row is! Map<String, dynamic>) {
            throw const FormatException('Invalid incident.');
          }
          return Incident.fromJson(row);
        }),
      ),
      more,
      offset,
    );
  }
}
