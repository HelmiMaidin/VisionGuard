import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:visionguard_mobile/models/incident.dart';
import 'package:visionguard_mobile/models/paired_device.dart';
import 'package:visionguard_mobile/models/system_status.dart';
import 'package:visionguard_mobile/screens/home_screen.dart';
import 'package:visionguard_mobile/screens/incidents_screen.dart';
import 'package:visionguard_mobile/screens/incident_details_screen.dart';
import 'package:visionguard_mobile/services/api_service.dart';

const phone = PairedDevice(
  baseUrl: 'http://10.0.2.2:5050',
  deviceId: 'test-device',
  deviceName: 'Test Phone',
  platform: 'android',
  systemId: 'test-system',
  systemName: 'Test Laptop',
  credential: 'test-only',
);
Map<String, dynamic> row({bool reviewed = false, bool evidence = false}) => {
  'id': 25,
  'behaviours': ['Intrusion', 'Loitering'],
  'track_id': 7,
  'camera': 'Camera 1',
  'timestamp': '2026-12-12T22:42:00+08:00',
  'severity': 'High',
  'reviewed': reviewed,
  'has_evidence': evidence,
  'confidence': .94,
};
SystemStatus status() => SystemStatus.fromJson({
  'system': {'name': 'Test Laptop', 'online': true},
  'camera': {'active': false, 'state': 'waiting', 'source': 'Camera 1'},
  'monitoring': {'active': false, 'state': 'stopped'},
  'incidents': {'today': 3},
  'latest_incident': row(),
});

class FakeApi extends ApiService {
  ApiFailure? failure;
  bool empty = false, evidence = false, reviewed = false, enhanced = false;
  int reviews = 0, images = 0;
  Completer<IncidentPage>? pending;
  void fail() {
    if (failure != null) throw failure!;
  }

  @override
  Future<void> check(PairedDevice device) async {
    fail();
  }

  @override
  Future<SystemStatus> getStatus(PairedDevice device) async {
    fail();
    return status();
  }

  @override
  Future<IncidentPage> getIncidents(
    PairedDevice device, {
    int offset = 0,
  }) async {
    fail();
    if (pending != null) return pending!.future;
    return IncidentPage(
      empty ? [] : [Incident.fromJson(row(reviewed: reviewed))],
      false,
      offset,
    );
  }

  @override
  Future<Incident> getIncident(PairedDevice device, int id) async {
    fail();
    return Incident.fromJson({
      ...row(reviewed: reviewed, evidence: evidence),
      'has_enhanced_evidence': enhanced,
    });
  }

  @override
  Future<Uint8List> getIncidentEvidence(PairedDevice device, int id) async {
    fail();
    images++;
    return base64Decode(
      'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a1ZkAAAAASUVORK5CYII=',
    );
  }

  @override
  Future<Uint8List> getEnhancedIncidentEvidence(PairedDevice device, int id) =>
      getIncidentEvidence(device, id);

  @override
  Future<Incident> markIncidentReviewed(PairedDevice device, int id) async {
    fail();
    reviewed = true;
    reviews++;
    return Incident.fromJson(row(reviewed: true, evidence: evidence));
  }
}

void main() {
  test(
    'legacy incidents default to original and malformed derivative flags fail',
    () {
      expect(Incident.fromJson(row()).hasEnhancedEvidence, false);
      expect(
        () => Incident.fromJson({...row(), 'has_enhanced_evidence': true}),
        throwsFormatException,
      );
    },
  );
  testWidgets(
    'original loads first; enhanced is fetched only on explicit selection',
    (tester) async {
      final api = FakeApi()
        ..evidence = true
        ..enhanced = true;
      await tester.pumpWidget(
        MaterialApp(
          home: IncidentDetailsScreen(
            id: 25,
            device: phone,
            api: api,
            onUnauthorized: (_) async {},
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(api.images, 1);
      expect(find.text('Original Evidence'), findsOneWidget);
      await tester.tap(find.text('Enhanced'));
      await tester.pumpAndSettle();
      expect(api.images, 2);
      expect(find.text('Enhanced Evidence'), findsOneWidget);
      expect(api.reviews, 0);
      await tester.tap(find.text('Original'));
      await tester.pumpAndSettle();
      expect(api.images, 3);
      expect(api.reviews, 0);
    },
  );
  testWidgets(
    'deleted incident opened from a notification stays friendly and unreviewed',
    (tester) async {
      final api = FakeApi()
        ..failure = const ApiFailure('This incident is no longer available.');
      await tester.pumpWidget(
        MaterialApp(
          home: IncidentDetailsScreen(
            id: 25,
            device: phone,
            api: api,
            onUnauthorized: (_) async {},
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(
        find.text('This incident is no longer available.'),
        findsOneWidget,
      );
      expect(api.reviews, 0);
      expect(api.images, 0);
    },
  );
  test(
    'combined incident parsing, optional confidence and Malaysia timestamps',
    () {
      final incident = Incident.fromJson(row());
      expect(incident.label, 'Intrusion • Loitering');
      expect(incidentTime(incident.timestamp), '12 Dec 2026 · 10:42 PM MYT');
      final naive = Incident.fromJson({
        ...row(),
        'timestamp': '2026-12-12T22:42:00',
        'confidence': 'invalid',
      });
      expect(naive.timestamp, incident.timestamp);
      expect(naive.confidence, isNull);
      final utc = Incident.fromJson({
        ...row(),
        'timestamp': '2026-12-12T14:42:00Z',
      });
      expect(utc.timestamp, incident.timestamp);
    },
  );
  test('malformed incidents and page payloads are rejected safely', () {
    for (final invalid in [
      {...row(), 'id': null},
      {
        ...row(),
        'behaviours': ['Intrusion', 'Intrusion'],
      },
      {...row(), 'timestamp': 'oops'},
      {...row(), 'reviewed': 'New'},
      {
        ...row(),
        'behaviours': ['Unknown'],
      },
    ]) {
      expect(() => Incident.fromJson(invalid), throwsFormatException);
    }
    expect(
      () => IncidentPage.fromJson({
        'incidents': [null],
        'offset': 0,
        'has_more': false,
      }),
      throwsFormatException,
    );
  });
  test(
    'status keeps camera and monitoring independent and requires real fields',
    () {
      expect(status().today, 3);
      expect(status().cameraActive, false);
      expect(status().monitoringActive, false);
      expect(
        () => SystemStatus.fromJson({'system': {}}),
        throwsFormatException,
      );
    },
  );

  testWidgets('Home shows real status and navigation preserves Connection', (
    tester,
  ) async {
    final api = FakeApi();
    await tester.pumpWidget(
      MaterialApp(
        home: HomeScreen(device: phone, api: api, onDisconnected: (_) async {}),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('Connected'), findsOneWidget);
    expect(find.text('3'), findsOneWidget);
    expect(find.text('Stopped'), findsNWidgets(2));
    await tester.tap(find.text('Incidents').last);
    await tester.pumpAndSettle();
    expect(find.text('Intrusion • Loitering'), findsOneWidget);
    await tester.tap(find.text('Connection').last);
    await tester.pumpAndSettle();
    expect(find.text('Test Phone'), findsOneWidget);
    expect(find.text('Active · last check successful'), findsOneWidget);
  });

  testWidgets(
    'offline Home keeps pairing and reports unavailable rather than fake zeros',
    (tester) async {
      var disconnected = false;
      final api = FakeApi()..failure = const ApiFailure('Laptop offline.');
      await tester.pumpWidget(
        MaterialApp(
          home: HomeScreen(
            device: phone,
            api: api,
            onDisconnected: (_) async {
              disconnected = true;
            },
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.text('Disconnected'), findsOneWidget);
      expect(find.text('0'), findsNothing);
      expect(disconnected, false);
      expect(
        find.textContaining('saved pairing has been kept'),
        findsOneWidget,
      );
    },
  );

  testWidgets('revoked registration requests a return to pairing', (
    tester,
  ) async {
    var disconnected = false;
    final api = FakeApi()
      ..failure = const ApiFailure('Revoked.', unauthorized: true);
    await tester.pumpWidget(
      MaterialApp(
        home: HomeScreen(
          device: phone,
          api: api,
          onDisconnected: (_) async {
            disconnected = true;
          },
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(disconnected, true);
  });

  testWidgets(
    'list supports loading, empty, error, retry and one combined row',
    (tester) async {
      final api = FakeApi()..pending = Completer<IncidentPage>();
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: IncidentsScreen(
              device: phone,
              api: api,
              onUnauthorized: (_) async {},
            ),
          ),
        ),
      );
      await tester.pump();
      expect(find.byType(LinearProgressIndicator), findsOneWidget);
      api.pending!.complete(const IncidentPage([], false, 0));
      await tester.pumpAndSettle();
      expect(find.textContaining('No incidents yet'), findsOneWidget);
      api.pending = null;
      api.failure = const ApiFailure('Temporary error.');
      await tester.tap(find.byTooltip('Refresh Incidents'));
      await tester.pumpAndSettle();
      expect(find.text('Temporary error.'), findsOneWidget);
      api.failure = null;
      await tester.tap(find.text('Retry'));
      await tester.pumpAndSettle();
      expect(find.text('Intrusion • Loitering'), findsOneWidget);
    },
  );

  testWidgets(
    'details downloads authenticated evidence and reviews without duplicate calls',
    (tester) async {
      final api = FakeApi()..evidence = true;
      await tester.pumpWidget(
        MaterialApp(
          home: IncidentDetailsScreen(
            id: 25,
            device: phone,
            api: api,
            onUnauthorized: (_) async {},
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(api.images, 1);
      expect(find.byType(Image), findsOneWidget);
      await tester.scrollUntilVisible(
        find.text('Mark as Reviewed'),
        200,
        scrollable: find.byType(Scrollable).first,
      );
      // Settle the taller refreshed details layout before hitting its action.
      await tester.pumpAndSettle();
      await tester.tap(find.text('Mark as Reviewed'));
      await tester.pumpAndSettle();
      expect(api.reviews, 1);
      final reviewed = tester.widget<FilledButton>(
        find.widgetWithText(FilledButton, 'Reviewed'),
      );
      expect(reviewed.onPressed, isNull);
    },
  );

  testWidgets('returning from details refreshes the reviewed list row', (
    tester,
  ) async {
    final api = FakeApi();
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: IncidentsScreen(
            device: phone,
            api: api,
            onUnauthorized: (_) async {},
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.text('Intrusion • Loitering'));
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(
      find.text('Mark as Reviewed'),
      200,
      scrollable: find.byType(Scrollable).last,
    );
    await tester.tap(find.text('Mark as Reviewed'));
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Back'));
    await tester.pumpAndSettle();
    expect(find.textContaining('REVIEWED'), findsOneWidget);
  });
}
