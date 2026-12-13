import 'incident.dart';

class SystemStatus {
  const SystemStatus({
    required this.name,
    required this.cameraActive,
    required this.cameraState,
    required this.monitoringActive,
    required this.monitoringState,
    required this.today,
    this.source,
    this.latest,
  });
  final String name, cameraState, monitoringState;
  final bool cameraActive, monitoringActive;
  final int today;
  final String? source;
  final Incident? latest;

  factory SystemStatus.fromJson(Map<String, dynamic> json) {
    final system = json['system'],
        camera = json['camera'],
        monitoring = json['monitoring'];
    final incidents = json['incidents'], latest = json['latest_incident'];
    if (system is! Map<String, dynamic> ||
        camera is! Map<String, dynamic> ||
        monitoring is! Map<String, dynamic> ||
        incidents is! Map<String, dynamic> ||
        system['online'] != true ||
        system['name'] is! String ||
        (system['name'] as String).isEmpty ||
        camera['active'] is! bool ||
        monitoring['active'] is! bool ||
        camera['state'] is! String ||
        monitoring['state'] is! String ||
        incidents['today'] is! int ||
        (incidents['today'] as int) < 0 ||
        (camera['source'] != null && camera['source'] is! String) ||
        (latest != null && latest is! Map<String, dynamic>)) {
      throw const FormatException('Incomplete system status.');
    }
    return SystemStatus(
      name: system['name'] as String,
      cameraActive: camera['active'] as bool,
      cameraState: camera['state'] as String,
      monitoringActive: monitoring['active'] as bool,
      monitoringState: monitoring['state'] as String,
      today: incidents['today'] as int,
      source: camera['source'] as String?,
      latest: latest == null
          ? null
          : Incident.fromJson(latest as Map<String, dynamic>),
    );
  }
}
