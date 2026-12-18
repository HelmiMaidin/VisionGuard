import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:visionguard_mobile/models/runtime_settings.dart';
import 'package:visionguard_mobile/models/paired_device.dart';
import 'package:visionguard_mobile/services/api_service.dart';
import 'package:visionguard_mobile/screens/settings_screen.dart';

import 'status_incidents_test.dart' as baseline;

Map<String, dynamic> payload(Map<String, dynamic> values) => {
  'settings': values,
  'ranges': {
    'detection_confidence': {'min': .1, 'max': .95},
    'loitering_threshold': {'min': 1, 'max': 3600},
    'unusual_movement_threshold': {'min': 1, 'max': 10000},
  },
};

class SettingsApi extends ApiService {
  Map<String, dynamic> values = {
    'detection_confidence': .5,
    'loitering_threshold': 5,
    'unusual_movement_threshold': 300,
    'low_light_mode': 'auto',
  };
  ApiFailure? failure;
  Completer<RuntimeSettings>? pending;
  int gets = 0;
  final List<Map<String, dynamic>> patches = [];
  @override
  Future<RuntimeSettings> getSettings(PairedDevice device) async {
    gets++;
    if (failure != null) throw failure!;
    return pending?.future ?? RuntimeSettings.fromJson(payload(values));
  }

  @override
  Future<RuntimeSettings> updateSettings(
    PairedDevice device,
    Map<String, dynamic> changes,
  ) async {
    if (failure != null) throw failure!;
    patches.add({...changes});
    values = {...values, ...changes};
    return RuntimeSettings.fromJson(payload(values));
  }
}

void main() {
  late SettingsApi api;
  bool unauthorized = false;
  setUp(() {
    api = SettingsApi();
    unauthorized = false;
  });
  Future<void> open(WidgetTester tester) async {
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: SettingsScreen(
            device: baseline.phone,
            api: api,
            onUnauthorized: (_) async {
              unauthorized = true;
            },
          ),
        ),
      ),
    );
    await tester.pump();
  }

  Future<void> save(WidgetTester tester) async {
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.text('Save Changes'));
    // System actions now sit below the Detection/Notifications sections.
    await tester.pumpAndSettle();
    await tester.tap(find.text('Save Changes'));
    await tester.pumpAndSettle();
  }

  test('runtime payload is strict and finite', () {
    final valid = payload(api.values);
    expect(RuntimeSettings.fromJson(valid).values['loitering_threshold'], 5);
    for (final values in [
      {...api.values, 'loitering_threshold': true},
      {...api.values, 'low_light_mode': 'night'},
      {...api.values, 'unusual_movement_threshold': double.nan},
      {...api.values, 'camera_index': 0},
    ]) {
      expect(
        () => RuntimeSettings.fromJson(payload(values)),
        throwsFormatException,
      );
    }
  });
  testWidgets(
    'loading then current laptop values and unchanged Save disabled',
    (tester) async {
      api.pending = Completer<RuntimeSettings>();
      await open(tester);
      expect(find.byType(LinearProgressIndicator), findsOneWidget);
      api.pending!.complete(RuntimeSettings.fromJson(payload(api.values)));
      await tester.pumpAndSettle();
      expect(find.text('Detection Confidence: 0.50'), findsOneWidget);
      expect(
        tester
            .widget<TextFormField>(
              find.byKey(const ValueKey('loitering_threshold')),
            )
            .controller!
            .text,
        '5',
      );
      expect(
        tester
            .widget<FilledButton>(
              find.widgetWithText(FilledButton, 'Save Changes'),
            )
            .onPressed,
        isNull,
      );
    },
  );
  testWidgets('editing sends only the changed field and confirms saved', (
    tester,
  ) async {
    await open(tester);
    await tester.pumpAndSettle();
    await tester.enterText(
      find.byKey(const ValueKey('loitering_threshold')),
      '8',
    );
    await save(tester);
    expect(api.patches, [
      {'loitering_threshold': 8.0},
    ]);
    expect(find.text('Settings saved successfully.'), findsOneWidget);
    expect(
      tester
          .widget<FilledButton>(
            find.widgetWithText(FilledButton, 'Save Changes'),
          )
          .onPressed,
      isNull,
    );
  });
  testWidgets('invalid input never saves', (tester) async {
    await open(tester);
    await tester.pumpAndSettle();
    await tester.enterText(
      find.byKey(const ValueKey('loitering_threshold')),
      '0',
    );
    await save(tester);
    expect(api.patches, isEmpty);
    expect(find.textContaining('Enter 1.0'), findsOneWidget);
  });
  testWidgets('refresh picks up a separate laptop change', (tester) async {
    await open(tester);
    await tester.pumpAndSettle();
    api.values = {
      ...api.values,
      'detection_confidence': .7,
      'loitering_threshold': 12,
    };
    await tester.tap(find.byTooltip('Refresh Settings'));
    await tester.pumpAndSettle();
    expect(find.text('Detection Confidence: 0.70'), findsOneWidget);
    expect(
      tester
          .widget<TextFormField>(
            find.byKey(const ValueKey('loitering_threshold')),
          )
          .controller!
          .text,
      '12',
    );
    expect(api.gets, 2);
  });
  testWidgets('offline loading preserves pairing and retry recovers', (
    tester,
  ) async {
    api.failure = const ApiFailure('Laptop offline.');
    await open(tester);
    await tester.pumpAndSettle();
    expect(find.textContaining('saved pairing has been kept'), findsOneWidget);
    expect(unauthorized, false);
    api.failure = null;
    await tester.tap(find.text('Retry Settings'));
    await tester.pumpAndSettle();
    expect(find.text('Detection Confidence: 0.50'), findsOneWidget);
  });
  testWidgets('401 loading invokes existing registration cleanup', (
    tester,
  ) async {
    api.failure = const ApiFailure('Revoked.', unauthorized: true);
    await open(tester);
    await tester.pumpAndSettle();
    expect(unauthorized, true);
  });
  testWidgets('failed save retains user entries', (tester) async {
    await open(tester);
    await tester.pumpAndSettle();
    api.failure = const ApiFailure('Save unavailable.');
    await tester.enterText(
      find.byKey(const ValueKey('loitering_threshold')),
      '9',
    );
    await save(tester);
    expect(api.patches, isEmpty);
    expect(unauthorized, false);
    expect(
      tester
          .widget<TextFormField>(
            find.byKey(const ValueKey('loitering_threshold')),
          )
          .controller!
          .text,
      '9',
    );
    expect(find.textContaining('Save unavailable'), findsOneWidget);
  });
  testWidgets('confidence slider edits locally until Save', (tester) async {
    await open(tester);
    await tester.pumpAndSettle();
    await tester.drag(find.byType(Slider), const Offset(40, 0));
    await tester.pumpAndSettle();
    expect(api.patches, isEmpty);
    await save(tester);
    expect(api.patches.single.keys, ['detection_confidence']);
  });
  testWidgets('401 saving invokes existing registration cleanup', (
    tester,
  ) async {
    await open(tester);
    await tester.pumpAndSettle();
    api.failure = const ApiFailure('Revoked.', unauthorized: true);
    await tester.enterText(
      find.byKey(const ValueKey('loitering_threshold')),
      '9',
    );
    await save(tester);
    expect(unauthorized, true);
  });
}
