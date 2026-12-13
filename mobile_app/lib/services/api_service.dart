import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter/foundation.dart';

import '../models/paired_device.dart';
import '../models/incident.dart';
import '../models/system_status.dart';
import '../models/runtime_settings.dart';
import '../models/qr_invitation.dart';

class ApiFailure implements Exception {
  const ApiFailure(this.message, {this.unauthorized = false});
  final String message;
  final bool unauthorized;
}

class ApiService {
  static const configuredBaseUrl = String.fromEnvironment(
    'VISIONGUARD_BASE_URL',
  );

  Uri parseBaseUrl(String input) {
    final uri = Uri.tryParse(input.trim());
    if (uri == null ||
        !uri.hasAuthority ||
        uri.host.isEmpty ||
        uri.userInfo.isNotEmpty ||
        uri.hasQuery ||
        uri.hasFragment ||
        (uri.path.isNotEmpty && uri.path != '/') ||
        !['http', 'https'].contains(uri.scheme)) {
      throw const ApiFailure(
        'Enter the laptop address, for example http://192.168.1.20:5050.',
      );
    }
    if (uri.scheme == 'http' && !kDebugMode) {
      throw const ApiFailure(
        'Release builds require HTTPS. Use a debug build for trusted local-network testing.',
      );
    }
    return uri.replace(path: '');
  }

  Future<Map<String, dynamic>> _request(
    Uri base,
    String path, {
    String method = 'GET',
    Map<String, dynamic>? body,
    String? credential,
  }) async {
    return _withClient(
      (client) => _send(client, base.resolve(path), method, body, credential),
    );
  }

  Future<T> _withClient<T>(Future<T> Function(HttpClient) action) async {
    final client = HttpClient()
      ..connectionTimeout = const Duration(seconds: 10);
    try {
      return await action(client).timeout(const Duration(seconds: 15));
    } on ApiFailure {
      rethrow;
    } on TimeoutException {
      throw const ApiFailure(
        'Connection timed out. Check the laptop and Wi-Fi, then try again.',
      );
    } on HandshakeException {
      throw const ApiFailure(
        'Could not verify the secure laptop connection. Check its HTTPS certificate.',
      );
    } on SocketException {
      throw const ApiFailure(
        'Cannot reach VisionGuard. Check the laptop address, server and shared Wi-Fi.',
      );
    } on FormatException {
      throw const ApiFailure(
        'VisionGuard returned an incomplete response. Check the laptop setup and try again.',
      );
    } catch (_) {
      throw const ApiFailure(
        'Connection failed. Check VisionGuard on the laptop and try again.',
      );
    } finally {
      client.close(force: true);
    }
  }

  Future<Map<String, dynamic>> _send(
    HttpClient client,
    Uri uri,
    String method,
    Map<String, dynamic>? body,
    String? credential,
  ) async {
    final response = await _open(client, uri, method, body, credential);
    final bytes = await _read(response, 65536);
    final decoded = jsonDecode(utf8.decode(bytes));
    if (decoded is! Map<String, dynamic>) throw const FormatException();
    _validateResponse(response.statusCode, decoded);
    return decoded;
  }

  Future<HttpClientResponse> _open(
    HttpClient client,
    Uri uri,
    String method,
    Map<String, dynamic>? body,
    String? credential,
  ) async {
    final request = await client.openUrl(method, uri);
    request.followRedirects =
        false; // Never forward a credential to a redirected host.
    request.headers.set(HttpHeaders.acceptHeader, 'application/json');
    if (credential != null) {
      request.headers.set(
        HttpHeaders.authorizationHeader,
        'Bearer $credential',
      );
    }
    if (body != null) {
      request.headers.contentType = ContentType.json;
      request.write(jsonEncode(body));
    }
    return request.close();
  }

  Future<Uint8List> _read(HttpClientResponse response, int limit) async {
    final bytes = <int>[];
    await for (final chunk in response) {
      if (bytes.length + chunk.length > limit) throw const FormatException();
      bytes.addAll(chunk);
    }
    return Uint8List.fromList(bytes);
  }

  void _validateResponse(int status, Map<String, dynamic> decoded) {
    if (status < 200 || status >= 300 || decoded['success'] != true) {
      final code = decoded['code'];
      final messages = <String, String>{
        'invalid_code':
            'Invalid pairing code. Check the latest code on your laptop.',
        'expired_code':
            'This code expired. Generate a new code on your laptop.',
        'used_code': 'This code was already used. Generate another code.',
        'invalidated_code':
            'A newer code replaced this one. Use the latest code.',
        'invalid_device': 'Enter a device name with 1–80 characters.',
        'rate_limited': 'Too many attempts. Wait a minute before trying again; repeated attempts may need a longer cooldown.',
        'storage_unavailable': 'VisionGuard storage is unavailable. Check the laptop and try again.',
        'unauthorized': 'Your device connection was revoked or is no longer valid. Please pair again.',
        'incident_not_found':
            'This incident is no longer available. Refresh the incident list.',
        'evidence_not_found': 'Evidence is not available for this incident.',
        'invalid_settings': 'Settings were rejected. Check the displayed ranges and refresh before retrying.',
        'invalid_qr':
            'Invalid VisionGuard QR. Generate a new QR on the laptop.',
        'wrong_system': 'This invitation belongs to a different VisionGuard system. Scan its latest QR.',
      };
      throw ApiFailure(
        messages[code] ?? 'VisionGuard could not complete this request. Check the laptop and try again.',
        unauthorized: status == 401,
      );
    }
  }

  Future<T> _parse<T>(
    Future<Map<String, dynamic>> request,
    T Function(Map<String, dynamic>) parse,
  ) async {
    try {
      return parse(await request);
    } on FormatException {
      throw const ApiFailure(
        'VisionGuard returned incomplete data. Refresh and try again.',
      );
    }
  }

  Future<SystemStatus> getStatus(PairedDevice device) => _parse(
    _request(
      parseBaseUrl(device.baseUrl),
      '/api/mobile/status',
      credential: device.credential,
    ),
    SystemStatus.fromJson,
  );

  Future<RuntimeSettings> getSettings(PairedDevice device) => _parse(
    _request(
      parseBaseUrl(device.baseUrl),
      '/api/mobile/settings',
      credential: device.credential,
    ),
    RuntimeSettings.fromJson,
  );

  Future<RuntimeSettings> updateSettings(
    PairedDevice device,
    Map<String, dynamic> changes,
  ) => _parse(
    _request(
      parseBaseUrl(device.baseUrl),
      '/api/mobile/settings',
      method: 'PATCH',
      body: changes,
      credential: device.credential,
    ),
    RuntimeSettings.fromJson,
  );

  Future<IncidentPage> getIncidents(PairedDevice device, {int offset = 0}) =>
      _parse(
        _request(
          parseBaseUrl(device.baseUrl),
          '/api/mobile/incidents?limit=50&offset=$offset',
          credential: device.credential,
        ),
        IncidentPage.fromJson,
      );

  Incident _incident(Map<String, dynamic> json) {
    final row = json['incident'];
    if (row is! Map<String, dynamic>) throw const FormatException();
    return Incident.fromJson(row);
  }

  Future<Incident> getIncident(PairedDevice device, int id) => _parse(
    _request(
      parseBaseUrl(device.baseUrl),
      '/api/mobile/incidents/$id',
      credential: device.credential,
    ),
    _incident,
  );

  Future<Incident> markIncidentReviewed(PairedDevice device, int id) => _parse(
    _request(
      parseBaseUrl(device.baseUrl),
      '/api/mobile/incidents/$id/review',
      method: 'POST',
      body: {},
      credential: device.credential,
    ),
    _incident,
  );

  Future<Uint8List> getIncidentEvidence(PairedDevice device, int id) =>
      _incidentEvidence(device, id, false);

  Future<Uint8List> getEnhancedIncidentEvidence(PairedDevice device, int id) =>
      _incidentEvidence(device, id, true);

  Future<Uint8List> _incidentEvidence(
    PairedDevice device,
    int id,
    bool enhanced,
  ) => _withClient((client) async {
    final response = await _open(
      client,
      parseBaseUrl(device.baseUrl).resolve(
        '/api/mobile/incidents/$id/evidence${enhanced ? '?variant=enhanced' : ''}',
      ),
      'GET',
      null,
      device.credential,
    );
    if (response.statusCode != 200) {
      final error = jsonDecode(utf8.decode(await _read(response, 65536)));
      if (error is! Map<String, dynamic>) throw const FormatException();
      _validateResponse(response.statusCode, error);
    }
    if (response.headers.contentType?.mimeType != 'image/jpeg') {
      throw const FormatException();
    }
    return _read(
      response,
      15 * 1024 * 1024,
    ); // Memory-only; no public URL or disk cache.
  });

  Future<PairedDevice> pair({
    required String address,
    required String code,
    required String name,
  }) async {
    final base = parseBaseUrl(address);
    if (!Platform.isAndroid && !Platform.isIOS) {
      throw const ApiFailure('Use the Android or iOS VisionGuard app.');
    }
    final response = await _request(
      base,
      '/api/mobile/pair',
      method: 'POST',
      body: {
        'pairing_code': code.trim().toUpperCase(),
        'device_name': name.trim(),
        'platform': Platform.isIOS ? 'ios' : 'android',
      },
    );
    try {
      return PairedDevice.fromPairing(response, base);
    } on FormatException {
      throw const ApiFailure(
        'Pairing response was incomplete. Check Paired Devices on the laptop and generate another code.',
      );
    }
  }

  Future<PairedDevice> pairQr({
    required String payload,
    required String name,
  }) async {
    final invitation = QrInvitation.parse(payload, this);
    if (!Platform.isAndroid && !Platform.isIOS) {
      throw const ApiFailure('Use the Android or iOS VisionGuard app.');
    }
    final base = parseBaseUrl(invitation.address);
    final response = await _request(
      base,
      '/api/mobile/pair',
      method: 'POST',
      body: {
        'qr_payload': invitation.payload,
        'device_name': name.trim(),
        'platform': Platform.isIOS ? 'ios' : 'android',
      },
    );
    try {
      final device = PairedDevice.fromPairing(response, base);
      if (device.systemId != invitation.systemId) {
        // A wrong-system response is never saved as a trusted registration.
        try {
          await disconnect(device);
        } catch (_) {
          /* Laptop admin may revoke an orphan. */
        }
        throw const ApiFailure(
          'QR system identity did not match the laptop response. Generate a new invitation.',
        );
      }
      return device;
    } on FormatException {
      throw const ApiFailure(
        'Pairing response was incomplete. Check Paired Devices on the laptop and retry.',
      );
    }
  }

  Future<void> check(PairedDevice device) async {
    final response = await _request(
      parseBaseUrl(device.baseUrl),
      '/api/mobile/connection',
      credential: device.credential,
    );
    final current = response['device'], system = response['system'];
    if (current is! Map<String, dynamic> ||
        system is! Map<String, dynamic> ||
        current['device_id'] is! String ||
        system['system_id'] is! String ||
        current['active'] != true) {
      throw const ApiFailure(
        'VisionGuard returned an incomplete connection response. Retry the connection check.',
      );
    }
    if (current['device_id'] != device.deviceId ||
        system['system_id'] != device.systemId) {
      throw const ApiFailure(
        'The saved connection does not match this VisionGuard system.',
        unauthorized: true,
      );
    }
  }

  Future<void> disconnect(PairedDevice device) async {
    await _request(
      parseBaseUrl(device.baseUrl),
      '/api/mobile/disconnect',
      method: 'POST',
      body: {},
      credential: device.credential,
    );
  }

  Future<void> updatePush(
    PairedDevice device, {
    String? token,
    required bool enabled,
    required bool sound,
    required bool vibration,
  }) async {
    await _request(
      parseBaseUrl(device.baseUrl),
      '/api/mobile/push-token',
      method: 'POST',
      credential: device.credential,
      body: {
        'push_token': token,
        'platform': device.platform,
        'enabled': enabled,
        'sound': sound,
        'vibration': vibration,
      },
    );
  }
}
