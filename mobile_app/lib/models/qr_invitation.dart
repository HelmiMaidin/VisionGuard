import 'dart:io';

import '../services/api_service.dart';

/// Untrusted QR input. Only private IP literals, never browser/deep-link launch.
class QrInvitation {
  const QrInvitation(this.payload, this.address, this.code, this.systemId);
  final String payload, address, code, systemId;

  static QrInvitation parse(String raw, ApiService api) {
    const message = 'Invalid VisionGuard QR. Generate a new QR on the laptop.';
    try {
      if (raw.isEmpty || raw.length > 1024 || RegExp(r'\s').hasMatch(raw)) {
        throw const FormatException();
      }
      final uri = Uri.parse(raw);
      if (uri.scheme != 'visionguard' ||
          uri.authority != 'pair' ||
          uri.path.isNotEmpty ||
          uri.hasFragment) {
        throw const FormatException();
      }
      final query = uri.queryParametersAll;
      const keys = {'v', 'scheme', 'host', 'port', 'code', 'system'};
      if (query.length != keys.length ||
          !keys.every(query.containsKey) ||
          query.values.any((v) => v.length != 1 || v.single.isEmpty)) {
        throw const FormatException();
      }
      final fields = query.map((k, v) => MapEntry(k, v.single));
      if (fields['v'] != '1') {
        throw const ApiFailure(
          'This QR version is not supported. Generate a current VisionGuard QR.',
        );
      }
      final code = fields['code']!, system = fields['system']!;
      if (!RegExp(r'^VG-[A-HJ-NP-Z2-9]{4}-[A-HJ-NP-Z2-9]{4}$').hasMatch(code) ||
          !RegExp(
            r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$',
          ).hasMatch(system)) {
        throw const FormatException();
      }
      final host = fields['host']!, portText = fields['port']!;
      final ip = InternetAddress.tryParse(host), port = int.tryParse(portText);
      if (ip == null ||
          host.contains('%') ||
          port == null ||
          '$port' != portText ||
          port < 1 ||
          port > 65535) {
        throw const FormatException();
      }
      final b = ip.rawAddress;
      final private = b.length == 4
          ? b[0] == 10 ||
                (b[0] == 172 && b[1] >= 16 && b[1] <= 31) ||
                (b[0] == 192 && b[1] == 168)
          : b[0] & 0xfe == 0xfc;
      if (!private) throw const FormatException();
      final base = api.parseBaseUrl(
        '${fields['scheme']}://${b.length == 16 ? '[$host]' : host}:$port',
      );
      return QrInvitation(raw, base.toString(), code, system);
    } on ApiFailure {
      rethrow;
    } catch (_) {
      throw const ApiFailure(message);
    }
  }
}
