import 'package:flutter_test/flutter_test.dart';
import 'package:visionguard_mobile/models/paired_device.dart';

void main() {
  Map<String,dynamic> fixture() => {
    'success':true,
    'system':{'system_id':'11111111-1111-4111-8111-111111111111','system_name':'Test Laptop'},
    'device':{'device_id':'22222222-2222-4222-8222-222222222222','device_name':'Test Phone','platform':'ios','active':true},
    'device_credential':List.filled(43,'A').join(), // Synthetic fixture, not a real credential.
  };
  test('Secure-storage serialization retains complete registration', () {
    final device = PairedDevice.fromPairing(fixture(), Uri.parse('https://visionguard.example'));
    final restored = PairedDevice.fromStorage(device.toStorage());
    expect(restored.deviceId, device.deviceId);
    expect(restored.credential, device.credential);
  });
  test('Missing permanent credential cannot become a saved registration', () {
    final response = fixture()..remove('device_credential');
    expect(() => PairedDevice.fromPairing(response, Uri.parse('https://visionguard.example')), throwsFormatException);
  });
}
