import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mobile_scanner/mobile_scanner.dart';
import 'package:visionguard_mobile/models/qr_invitation.dart';
import 'package:visionguard_mobile/models/paired_device.dart';
import 'package:visionguard_mobile/screens/pairing_screen.dart';
import 'package:visionguard_mobile/screens/qr_scanner_screen.dart';
import 'package:visionguard_mobile/services/api_service.dart';
import 'package:visionguard_mobile/services/secure_storage_service.dart';

import 'status_incidents_test.dart' as baseline;

const qr =
    'visionguard://pair?v=1&scheme=http&host=192.168.1.20&port=5050&code=VG-ABCD-2345&system=12345678-1234-1234-1234-123456789abc';

class PairingApi extends ApiService {
  String? payload, manualCode;
  ApiFailure? failure;
  @override
  Future<PairedDevice> pairQr({
    required String payload,
    required String name,
  }) async {
    this.payload = payload;
    if (failure != null) throw failure!;
    return baseline.phone;
  }

  @override
  Future<PairedDevice> pair({
    required String address,
    required String code,
    required String name,
  }) async {
    manualCode = code;
    if (failure != null) throw failure!;
    return baseline.phone;
  }

  bool revoked = false;
  @override
  Future<void> disconnect(PairedDevice device) async {
    revoked = true;
  }
}

class DeniedCamera extends MobileScannerPlatform {
  int starts = 0, stops = 0;
  @override
  Stream<BarcodeCapture?> get barcodesStream => const Stream.empty();
  @override
  Stream<TorchState> get torchStateStream => const Stream.empty();
  @override
  Stream<double> get zoomScaleStateStream => const Stream.empty();
  @override
  Future<MobileScannerViewAttributes> start(StartOptions options) async {
    starts++;
    throw const MobileScannerException(
      errorCode: MobileScannerErrorCode.permissionDenied,
    );
  }

  @override
  Future<void> stop() async {
    stops++;
  }

  @override
  Future<void> dispose() async {}
}

void main() {
  test(
    'version 1 payload gives only private target and temporary invitation',
    () {
      final invitation = QrInvitation.parse(qr, ApiService());
      expect(invitation.address, 'http://192.168.1.20:5050');
      expect(invitation.code, 'VG-ABCD-2345');
      expect(invitation.systemId, '12345678-1234-1234-1234-123456789abc');
    },
  );
  test('rejects non VisionGuard malformed or oversized data', () {
    for (final bad in [
      '',
      'https://example.com',
      'x' * 1025,
      '$qr#x',
      '$qr\n',
      qr.replaceFirst('pair?', 'other?'),
    ]) {
      expect(
        () => QrInvitation.parse(bad, ApiService()),
        throwsA(isA<ApiFailure>()),
      );
    }
  });
  test('rejects unsupported version missing duplicate or extra keys', () {
    for (final bad in [
      qr.replaceFirst('v=1', 'v=2'),
      qr.replaceFirst('&code=', '&missing='),
      '$qr&v=1',
      '$qr&credential=x',
    ]) {
      expect(
        () => QrInvitation.parse(bad, ApiService()),
        throwsA(isA<ApiFailure>()),
      );
    }
  });
  test('rejects malformed code and system identity', () {
    for (final bad in [
      qr.replaceFirst('VG-ABCD-2345', 'VG-OOOO-0000'),
      qr.replaceFirst('12345678-1234-1234-1234-123456789abc', 'not-system'),
    ]) {
      expect(
        () => QrInvitation.parse(bad, ApiService()),
        throwsA(isA<ApiFailure>()),
      );
    }
  });
  test('rejects external loopback DNS invalid ports and userinfo', () {
    for (final host in [
      '8.8.8.8',
      '127.0.0.1',
      'localhost',
      'example.com',
      'user@192.168.1.20',
      '192.168.1.20/path',
    ]) {
      expect(
        () => QrInvitation.parse(
          qr.replaceFirst('192.168.1.20', host),
          ApiService(),
        ),
        throwsA(isA<ApiFailure>()),
      );
    }
    for (final port in ['0', '65536', 'bad', '05050']) {
      expect(
        () => QrInvitation.parse(
          qr.replaceFirst('port=5050', 'port=$port'),
          ApiService(),
        ),
        throwsA(isA<ApiFailure>()),
      );
    }
  });

  Future<void> open(
    WidgetTester tester,
    PairingApi api, {
    String? scanned = qr,
    Future<void> Function(PairedDevice)? onPaired,
  }) async {
    await tester.pumpWidget(
      MaterialApp(
        home: PairingScreen(
          api: api,
          scan: (_) async => scanned,
          onPaired: onPaired ?? (_) async {},
        ),
      ),
    );
    await tester.pumpAndSettle();
  }

  Future<void> scan(WidgetTester tester) async {
    await tester.ensureVisible(find.text('Scan QR Code'));
    await tester.tap(find.text('Scan QR Code'));
    await tester.pumpAndSettle();
  }

  testWidgets(
    'scan entry exchanges once and calls existing secure save callback',
    (tester) async {
      final api = PairingApi();
      var saves = 0;
      await open(
        tester,
        api,
        onPaired: (_) async {
          saves++;
        },
      );
      expect(api.payload, isNull);
      await scan(tester);
      expect(api.payload, qr);
      expect(saves, 1);
      expect(api.manualCode, isNull);
    },
  );
  testWidgets('cancel scanner preserves manual inputs', (tester) async {
    final api = PairingApi();
    await open(tester, api, scanned: null);
    await tester.enterText(find.byType(TextFormField).at(2), 'VG-ABCD-2345');
    await scan(tester);
    expect(api.payload, isNull);
    expect(find.text('VG-ABCD-2345'), findsOneWidget);
  });
  testWidgets('invalid scan shows friendly error without request', (
    tester,
  ) async {
    final api = PairingApi();
    await open(tester, api, scanned: 'https://example.com');
    await scan(tester);
    expect(api.payload, isNull);
    expect(find.textContaining('Invalid VisionGuard QR'), findsOneWidget);
  });
  testWidgets('expired response retains address and code for retry', (
    tester,
  ) async {
    final api = PairingApi()
      ..failure = const ApiFailure(
        'This code expired. Generate a new code on your laptop.',
      );
    await open(tester, api);
    await scan(tester);
    expect(
      tester
          .widget<TextFormField>(find.byType(TextFormField).at(0))
          .controller!
          .text,
      'http://192.168.1.20:5050',
    );
    expect(find.text('VG-ABCD-2345'), findsOneWidget);
    expect(find.textContaining('This code expired.'), findsOneWidget);
  });
  testWidgets('used response permits manual fallback', (tester) async {
    final api = PairingApi()
      ..failure = const ApiFailure(
        'This code was already used. Generate another code.',
      );
    await open(tester, api);
    await scan(tester);
    expect(find.textContaining('already used'), findsOneWidget);
    api.failure = null;
    await tester.enterText(find.byType(TextFormField).at(2), 'VG-EFGH-6789');
    await tester.ensureVisible(find.text('Connect'));
    await tester.tap(find.text('Connect'));
    await tester.pumpAndSettle();
    expect(api.manualCode, 'VG-EFGH-6789');
  });
  testWidgets('manual pairing continues independently of scanner', (
    tester,
  ) async {
    final api = PairingApi();
    await open(tester, api);
    await tester.enterText(
      find.byType(TextFormField).at(0),
      'http://192.168.1.20:5050',
    );
    await tester.enterText(find.byType(TextFormField).at(2), 'VG-ABCD-2345');
    await tester.ensureVisible(find.text('Connect'));
    await tester.tap(find.text('Connect'));
    await tester.pumpAndSettle();
    expect(api.manualCode, 'VG-ABCD-2345');
    expect(api.payload, isNull);
  });
  testWidgets('storage failure revokes orphan QR registration as before', (
    tester,
  ) async {
    final api = PairingApi();
    await open(
      tester,
      api,
      onPaired: (_) async {
        throw SecureStorageFailure();
      },
    );
    await scan(tester);
    expect(api.revoked, isTrue);
    expect(find.textContaining('Secure storage failed'), findsOneWidget);
  });
  testWidgets(
    'camera permission is not requested until explicit scanner entry',
    (tester) async {
      final previous = MobileScannerPlatform.instance, camera = DeniedCamera();
      MobileScannerPlatform.instance = camera;
      addTearDown(() {
        MobileScannerPlatform.instance = previous;
      });
      await tester.pumpWidget(
        MaterialApp(
          home: PairingScreen(api: PairingApi(), onPaired: (_) async {}),
        ),
      );
      await tester.pumpAndSettle();
      expect(camera.starts, 0);
      await scan(tester);
      expect(camera.starts, 1);
      expect(
        find.textContaining('Camera permission was denied.'),
        findsWidgets,
      );
      await tester.tap(find.text('Use Manual Code Instead'));
      await tester.pumpAndSettle();
      expect(find.text('Pairing Code'), findsOneWidget);
    },
  );
  test('camera failure messages retain manual path', () {
    expect(
      scannerErrorMessage(MobileScannerErrorCode.permissionDenied),
      contains('phone Settings'),
    );
    expect(
      scannerErrorMessage(MobileScannerErrorCode.unsupported),
      contains('manually'),
    );
  });
  testWidgets('scanner launch failure returns to retry and manual input', (tester) async {
    await tester.pumpWidget(MaterialApp(home: PairingScreen(api:PairingApi(),
      onPaired:(_) async {}, scan:(_) async { throw const ApiFailure('Scanner unavailable. Use manual code.'); })));
    await tester.pumpAndSettle();
    await scan(tester);
    expect(find.text('Scanner unavailable. Use manual code.'),findsOneWidget);
    expect(tester.widget<OutlinedButton>(find.widgetWithText(OutlinedButton,'Scan QR Code')).onPressed,isNotNull);
  });
}
