/// Only approved runtime settings; notification preferences remain in Step 3.
class RuntimeSettings {
  RuntimeSettings(this.values, this.ranges, this.warning);
  final Map<String, dynamic> values;
  final Map<String, (double, double)> ranges;
  final String? warning;
  static const numeric = [
    'detection_confidence',
    'loitering_threshold',
    'unusual_movement_threshold',
  ];
  factory RuntimeSettings.fromJson(Map<String, dynamic> json) {
    final values = json['settings'], limits = json['ranges'];
    if (values is! Map<String, dynamic> ||
        limits is! Map<String, dynamic> ||
        values.length != 4 ||
        !['auto', 'on', 'off'].contains(values['low_light_mode'])) {
      throw const FormatException();
    }
    final ranges = <String, (double, double)>{};
    for (final key in numeric) {
      final value = values[key], range = limits[key];
      if (value is! num ||
          !value.isFinite ||
          range is! Map<String, dynamic> ||
          range['min'] is! num ||
          range['max'] is! num) {
        throw const FormatException();
      }
      final low = (range['min'] as num).toDouble(),
          high = (range['max'] as num).toDouble();
      if (!low.isFinite ||
          !high.isFinite ||
          low >= high ||
          value < low ||
          value > high) {
        throw const FormatException();
      }
      ranges[key] = (low, high);
    }
    return RuntimeSettings(
      Map.unmodifiable(values),
      Map.unmodifiable(ranges),
      json['warning'] is String ? json['warning'] as String : null,
    );
  }
}
