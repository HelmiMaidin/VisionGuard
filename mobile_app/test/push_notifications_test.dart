import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:visionguard_mobile/models/paired_device.dart';
import 'package:visionguard_mobile/services/api_service.dart';
import 'package:visionguard_mobile/services/push_notifications.dart';
import 'package:visionguard_mobile/screens/notification_settings.dart';

const phone = PairedDevice(
  baseUrl: 'http://10.0.2.2:5050',
  deviceId: 'phone',
  deviceName: 'Phone',
  platform: 'android',
  systemId: 'system',
  systemName: 'Laptop',
  credential: 'synthetic',
);

class MemoryPreferences implements PushPreferenceStore {
  PushPreferences value = const PushPreferences(enabled: true);
  @override
  Future<PushPreferences> read() async => value;
  @override
  Future<void> save(PushPreferences p) async {
    value = p;
  }
}

class TestApi extends ApiService {
  final List<bool> enabled = [];
  ApiFailure? failure;
  @override
  Future<void> updatePush(
    PairedDevice device, {
    String? token,
    required bool enabled,
    required bool sound,
    required bool vibration,
  }) async {
    if (failure != null) throw failure!;
    this.enabled.add(enabled);
  }
}

class TestDriver implements PushDriver {
  bool fail = false, permission = true;
  int shown = 0, requests = 0;
  String current = 'synthetic-push-registration-token';
  late void Function(String) refreshed;
  @override
  Future<void> initialize({
    required void Function(Map<String, dynamic>) onTap,
    required void Function(Map<String, dynamic>, String, String) onMessage,
    required void Function(String) onToken,
  }) async {
    if (fail) throw Exception('not configured');
    refreshed = onToken;
  }

  @override
  Future<bool> allowed({bool request = false}) async {
    if (request) requests++;
    return permission;
  }

  @override
  Future<String?> token() async => current;
  @override
  Future<void> show(
    Map<String, dynamic> data,
    String title,
    String body,
    PushPreferences preferences,
  ) async {
    shown++;
  }

  @override
  Future<void> close() async {}
}

void main() {
  late TestApi api;
  late TestDriver driver;
  late MemoryPreferences storage;
  late PushCoordinator push;
  setUp(() {
    api = TestApi();
    driver = TestDriver();
    storage = MemoryPreferences();
    push = PushCoordinator(api: api, driver: driver, storage: storage);
  });
  final incident = {
    'kind': 'incident',
    'system_id': 'system',
    'incident_id': '7',
  };

  test(
    'explicit safe test checks can be repeated without incident deduplication',
    () async {
      await push.attach(phone);
      final data = {'kind': 'test', 'system_id': 'system'};
      await push.foreground(data, 'Test', 'No incident');
      await push.foreground(data, 'Test', 'No incident');
      expect(driver.shown, 2);
    },
  );

  test(
    'Firebase initialization failure leaves pairing callbacks untouched',
    () async {
      driver.fail = true;
      var unauthorized = false;
      push.unauthorized = (_) async {
        unauthorized = true;
      };
      await push.attach(phone);
      expect(push.ready, false);
      expect(unauthorized, false);
      expect(push.message, contains('pairing still work'));
      driver.fail = false;
      await push.retry();
      expect(push.ready, true);
    },
  );
  test('permission denial registers disabled subscription without prompting on launch', () async {
    driver.permission = false;
    await push.attach(phone);
    expect(driver.requests, 0);
    expect(api.enabled, [false]);
    expect(push.message, contains('operating system'));
  });
  test(
    'token initialization and refresh sync existing paired device',
    () async {
      await push.attach(phone);
      expect(api.enabled, [true]);
      driver.current = 'new-synthetic-registration-token';
      driver.refreshed(driver.current);
      await Future<void>.delayed(Duration.zero);
      expect(api.enabled, [true, true]);
    },
  );
  test(
    'one foreground logical alert per incident and foreign systems ignored',
    () async {
      await push.attach(phone);
      await push.foreground(incident, 'Alert', 'Body');
      await push.foreground(incident, 'Alert', 'Updated body');
      await push.foreground(
        {...incident, 'system_id': 'different'},
        'Alert',
        'Body',
      );
      expect(driver.shown, 1);
      push.detach();
      await push.foreground({...incident, 'incident_id': '8'}, 'Alert', 'Body');
      expect(driver.shown, 1);
    },
  );
  test('notification tap validates system and incident identity', () async {
    final opened = <Map<String, dynamic>>[];
    push.tapped = opened.add;
    await push.attach(phone);
    push.handleTap(incident);
    push.handleTap({...incident, 'incident_id': '../path'});
    push.handleTap({...incident, 'system_id': 'foreign'});
    push.handleTap({'kind': 'test', 'system_id': 'system'});
    expect(opened.length, 2);
    expect(opened.first['incident_id'], '7');
    expect(opened.last['kind'], 'test');
  });
  test('cold tap waits for saved pairing then resolves via authenticated app navigation', () async {
    final opened = <Map<String, dynamic>>[];
    push.tapped = opened.add;
    push.handleTap(incident);
    expect(opened, isEmpty);
    await push.attach(phone);
    expect(opened.single['incident_id'], '7');
  });
  test('off preference syncs backend without disconnecting pairing', () async {
    await push.attach(phone);
    await push.update(
      const PushPreferences(enabled: false, sound: false, vibration: false),
    );
    expect(api.enabled, [true, false]);
    expect(storage.value.sound, false);
    await push.foreground(incident, 'Alert', 'Body');
    expect(driver.shown, 0);
  });
  test(
    'revoked device callback is used but network failure retains pairing',
    () async {
      var revoked = false;
      push.unauthorized = (_) async {
        revoked = true;
      };
      api.failure = const ApiFailure('Network unavailable.');
      await push.attach(phone);
      expect(revoked, false);
      api.failure = const ApiFailure('Revoked.', unauthorized: true);
      await push.sync();
      expect(revoked, true);
    },
  );
  testWidgets(
    'notification settings show truthful unavailable state and toggles',
    (tester) async {
      driver.fail = true;
      await push.attach(phone);
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: SingleChildScrollView(
              child: NotificationSettingsPanel(notifications: push),
            ),
          ),
        ),
      );
      expect(find.text('VisionGuard notifications'), findsOneWidget);
      expect(find.textContaining('Push unavailable'), findsOneWidget);
      expect(find.byType(SwitchListTile), findsNWidgets(3));
      final toggle = tester.widget<SwitchListTile>(
        find.byType(SwitchListTile).first,
      );
      expect(toggle.onChanged, isNull);
    },
  );
}
