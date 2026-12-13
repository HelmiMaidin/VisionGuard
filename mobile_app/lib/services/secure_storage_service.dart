import 'dart:convert';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import '../models/paired_device.dart';

class SecureStorageFailure implements Exception {
  const SecureStorageFailure();
}

class SecureStorageService {
  static const _key = 'visionguard.registration.v1';
  final FlutterSecureStorage _storage = const FlutterSecureStorage(
    iOptions: IOSOptions(accessibility: KeychainAccessibility.unlocked_this_device,
      synchronizable: false),
    aOptions: AndroidOptions(),
  );

  Future<PairedDevice?> read() async {
    try {
      final raw = await _storage.read(key:_key);
      if (raw == null) return null;
      final data = jsonDecode(raw);
      if (data is! Map<String, dynamic>) throw const FormatException();
      return PairedDevice.fromStorage(data);
    } catch (_) { throw const SecureStorageFailure(); }
  }

  Future<void> save(PairedDevice device) async {
    try {
      final encoded = jsonEncode(device.toStorage());
      await _storage.write(key:_key, value:encoded);
      if (await _storage.read(key:_key) != encoded) throw const SecureStorageFailure();
    } catch (_) {
      try { await _storage.delete(key:_key); } catch (_) { /* UI reports failure; no plain-text fallback. */ }
      throw const SecureStorageFailure();
    }
  }

  Future<void> clear() async {
    try { await _storage.delete(key:_key); }
    catch (_) { throw const SecureStorageFailure(); }
  }
}
