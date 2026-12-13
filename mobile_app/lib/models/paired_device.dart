/// One registration for this installation. Serialized ONLY into secure storage.
class PairedDevice {
  const PairedDevice({required this.baseUrl, required this.deviceId,
    required this.deviceName, required this.platform, required this.systemId,
    required this.systemName, required this.credential});

  final String baseUrl, deviceId, deviceName, platform, systemId, systemName;
  final String credential;
  static final _uuid = RegExp(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$');
  static final _credential = RegExp(r'^[A-Za-z0-9_-]{43}$');

  static String text(Map<String, dynamic> data, String key, int limit) {
    final value = data[key];
    if (value is! String || value.isEmpty || value.length > limit) {
      throw const FormatException('Incomplete connection response.');
    }
    return value;
  }

  factory PairedDevice.fromPairing(Map<String, dynamic> response, Uri base) {
    final device = response['device'], system = response['system'];
    if (response['success'] != true || device is! Map<String, dynamic> || system is! Map<String, dynamic> || device['active'] != true) {
      throw const FormatException('Incomplete pairing response.');
    }
    final value = PairedDevice(baseUrl: base.toString(),
      deviceId: text(device, 'device_id', 36), deviceName: text(device, 'device_name', 80),
      platform: text(device, 'platform', 7), systemId: text(system, 'system_id', 36),
      systemName: text(system, 'system_name', 80), credential: text(response, 'device_credential', 100));
    value.validate();
    return value;
  }

  factory PairedDevice.fromStorage(Map<String, dynamic> data) {
    final value = PairedDevice(baseUrl:text(data,'base_url',512), deviceId:text(data,'device_id',36),
      deviceName:text(data,'device_name',80), platform:text(data,'platform',7),
      systemId:text(data,'system_id',36), systemName:text(data,'system_name',80),
      credential:text(data,'credential',100));
    value.validate();
    return value;
  }

  void validate() {
    final base = Uri.tryParse(baseUrl);
    if (!_uuid.hasMatch(deviceId) || !_uuid.hasMatch(systemId) || !_credential.hasMatch(credential)
        || !['android','ios'].contains(platform) || base == null || !base.hasAuthority
        || !['http','https'].contains(base.scheme) || base.userInfo.isNotEmpty
        || base.hasQuery || base.hasFragment || (base.path.isNotEmpty && base.path != '/')) {
      throw const FormatException('Invalid saved connection.');
    }
  }

  Map<String, dynamic> toStorage() => {'base_url':baseUrl, 'device_id':deviceId,
    'device_name':deviceName, 'platform':platform, 'system_id':systemId,
    'system_name':systemName, 'credential':credential};
  // Deliberately no toString() containing the credential.
}
