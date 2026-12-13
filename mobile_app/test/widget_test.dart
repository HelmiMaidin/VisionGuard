import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:visionguard_mobile/screens/pairing_screen.dart';
import 'package:visionguard_mobile/services/api_service.dart';

void main() {
  testWidgets('Pairing screen validates manual input and exposes QR option', (
    tester,
  ) async {
    var paired = false;
    await tester.pumpWidget(
      MaterialApp(
        home: PairingScreen(
          api: ApiService(),
          onPaired: (_) async {
            paired = true;
          },
        ),
      ),
    );
    expect(find.text('VISIONGUARD'), findsOneWidget);
    expect(find.text('Connect to VisionGuard'), findsOneWidget);
    final qr = tester.widget<OutlinedButton>(
      find.widgetWithText(OutlinedButton, 'Scan QR Code'),
    );
    expect(qr.onPressed, isNotNull);
    await tester.enterText(
      find.byType(TextFormField).at(0),
      'http://192.168.1.20:5050',
    );
    await tester.enterText(find.byType(TextFormField).at(2), 'BAD');
    await tester.ensureVisible(find.text('Connect'));
    await tester.tap(find.text('Connect'));
    await tester.pump();
    expect(find.text('Enter the complete VG-XXXX-XXXX code.'), findsOneWidget);
    expect(paired, isFalse);
  });
}
