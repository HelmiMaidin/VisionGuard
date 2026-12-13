import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:visionguard_mobile/services/android_alert_sound.dart';
import 'package:visionguard_mobile/services/push_notifications.dart';
import 'package:visionguard_mobile/screens/notification_settings.dart';

import 'push_notifications_test.dart' as fixture;

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  tearDown(() {
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(AndroidAlertSound.channel, null);
    debugDefaultTargetPlatformOverride = null;
  });
  test('Android bridge selects only the current vibration variant', () async {
    final calls = <MethodCall>[];
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(AndroidAlertSound.channel, (call) async {
          calls.add(call);
          return null;
        });
    await AndroidAlertSound.open(vibration: true);
    await AndroidAlertSound.open(vibration: false);
    expect(calls.map((c) => c.method), ['openAlertSound', 'openAlertSound']);
    expect(calls[0].arguments, {'vibration': true});
    expect(calls[1].arguments, {'vibration': false});
  });
  test(
    'channel failure is reported and iOS does not advertise Android picker',
    () async {
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
          .setMockMethodCallHandler(AndroidAlertSound.channel, (_) async {
            throw PlatformException(code: 'unavailable');
          });
      await expectLater(
        AndroidAlertSound.open(vibration: true),
        throwsA(isA<PlatformException>()),
      );
      debugDefaultTargetPlatformOverride = TargetPlatform.iOS;
      expect(AndroidAlertSound.supported, false);
    },
  );
  testWidgets(
    'chooser failure preserves subscription and sound-off disables chooser',
    (tester) async {
      final api = fixture.TestApi();
      final storage = fixture.MemoryPreferences();
      final push = PushCoordinator(
        api: api,
        driver: fixture.TestDriver(),
        storage: storage,
      );
      await push.attach(fixture.phone);
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
          .setMockMethodCallHandler(AndroidAlertSound.channel, (_) async {
            throw PlatformException(code: 'unavailable');
          });
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: SingleChildScrollView(
              child: NotificationSettingsPanel(notifications: push),
            ),
          ),
        ),
      );
      await tester.ensureVisible(find.text('Choose Alert Sound'));
      await tester.tap(find.text('Choose Alert Sound'));
      await tester.pumpAndSettle();
      expect(
        find.textContaining('Android sound settings could not be opened.'),
        findsOneWidget,
      );
      expect(storage.value.sound, true);
      expect(api.enabled, [true]);
      await push.update(
        const PushPreferences(enabled: true, sound: false, vibration: true),
      );
      await tester.pumpAndSettle();
      final button = tester.widget<TextButton>(
        find.widgetWithText(TextButton, 'Choose Alert Sound'),
      );
      expect(button.onPressed, isNull);
      expect(storage.value.vibration, true);
    },
  );
}
