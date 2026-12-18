// Presentation-only fixtures. Never talks to Flask, Firebase, secure storage or a camera.
import 'dart:io';
import 'dart:ui' as ui;

import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:visionguard_mobile/models/incident.dart';
import 'package:visionguard_mobile/models/paired_device.dart';
import 'package:visionguard_mobile/models/runtime_settings.dart';
import 'package:visionguard_mobile/models/system_status.dart';
import 'package:visionguard_mobile/screens/home_screen.dart';
import 'package:visionguard_mobile/screens/incidents_screen.dart';
import 'package:visionguard_mobile/screens/incident_details_screen.dart';
import 'package:visionguard_mobile/screens/settings_screen.dart';
import 'package:visionguard_mobile/screens/connection_screen.dart';
import 'package:visionguard_mobile/screens/pairing_screen.dart';
import 'package:visionguard_mobile/services/push_notifications.dart';
import 'package:visionguard_mobile/ui/visionguard_theme.dart';
import 'package:visionguard_mobile/ui/visionguard_widgets.dart';

import 'status_incidents_test.dart' as baseline;
import 'settings_test.dart' as settings;
import 'push_notifications_test.dart' as push_fixture;

const demo = PairedDevice(
  baseUrl: 'https://laptop.example.test',
  deviceId: 'synthetic-device',
  deviceName: 'Demo Phone',
  platform: 'android',
  systemId: 'synthetic-system',
  systemName: 'VisionGuard Demo Laptop',
  credential: 'not-a-real-credential',
);

class UiApi extends baseline.FakeApi {
  Uint8List? picture;
  @override
  Future<SystemStatus> getStatus(PairedDevice device) async => SystemStatus(
    name: demo.systemName,
    cameraActive: true,
    cameraState: 'running',
    monitoringActive: true,
    monitoringState: 'active',
    today: 3,
    source: 'Demo camera',
    latest: Incident.fromJson(record()),
  );
  Map<String, dynamic> record({int id = 25, bool reviewed = false}) => {
    ...baseline.row(reviewed: reviewed, evidence: true),
    'id': id,
    'timestamp': '2026-12-18T10:42:00+08:00',
    'camera': 'Demo camera',
    'has_enhanced_evidence': true,
  };
  @override
  Future<IncidentPage> getIncidents(
    PairedDevice device, {
    int offset = 0,
  }) async => IncidentPage(
    [
      Incident.fromJson(record()),
      Incident.fromJson({
        ...record(id: 26, reviewed: true),
        'behaviours': ['Unusual Movement'],
        'track_id': 8,
        'severity': 'Medium',
        'confidence': null,
        'timestamp': '2026-12-18T10:35:00+08:00',
      }),
    ],
    false,
    offset,
  );
  @override
  Future<Incident> getIncident(PairedDevice device, int id) async =>
      Incident.fromJson(record());
  @override
  Future<Uint8List> getIncidentEvidence(PairedDevice device, int id) async {
    images++;
    return picture ?? super.getIncidentEvidence(device, id);
  }

  @override
  Future<RuntimeSettings> getSettings(PairedDevice device) async =>
      RuntimeSettings.fromJson(
        settings.payload({
          'detection_confidence': .5,
          'loitering_threshold': 5,
          'unusual_movement_threshold': 300,
          'low_light_mode': 'auto',
        }),
      );
  @override
  Future<void> updatePush(
    PairedDevice device, {
    String? token,
    required bool enabled,
    required bool sound,
    required bool vibration,
  }) async {}
}

void main() {
  final binding = TestWidgetsFlutterBinding.ensureInitialized();
  const capture = bool.fromEnvironment('VG_UI_SCREENSHOTS');
  final boundary = GlobalKey();

  Future<void> open(
    WidgetTester tester,
    Widget screen, {
    double width = 390,
    double scale = 1,
  }) async {
    tester.view.devicePixelRatio = 1;
    tester.view.physicalSize = Size(width, 920);
    await tester.pumpWidget(
      RepaintBoundary(
        key: boundary,
        child: MaterialApp(
          debugShowCheckedModeBanner: false,
          theme: visionGuardTheme(),
          builder: (context, child) => MediaQuery(
            data: MediaQuery.of(context)
                .copyWith(textScaler: TextScaler.linear(scale)),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                if (capture)
                  const Material(
                    color: VgColors.background,
                    child: SafeArea(
                      bottom: false,
                      child: Padding(
                        padding: EdgeInsets.symmetric(
                          vertical: 8,
                          horizontal: 12,
                        ),
                        child: Text(
                          'UI PREVIEW · SYNTHETIC DATA',
                          style: TextStyle(
                            fontFamily: 'Roboto',
                            fontSize: 10,
                            color: VgColors.muted,
                            letterSpacing: 1.5,
                          ),
                        ),
                      ),
                    ),
                  ),
                Expanded(child: child!),
              ],
            ),
          ),
          home: screen,
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);
  }

  Future<void> reset(WidgetTester tester) async {
    await tester.pumpWidget(const SizedBox.shrink());
    tester.view.resetPhysicalSize();
    tester.view.resetDevicePixelRatio();
  }

  test('text and status colors meet normal-text contrast against panels', () {
    double ratio(Color a, Color b) {
      final x = a.computeLuminance(), y = b.computeLuminance();
      return ((x > y ? x : y) + .05) / ((x < y ? x : y) + .05);
    }

    for (final color in [
      VgColors.text,
      VgColors.muted,
      VgColors.accent,
      VgColors.warning,
      VgColors.danger,
    ]) {
      expect(ratio(color, VgColors.surface), greaterThanOrEqualTo(4.5));
      expect(ratio(color, VgColors.raised), greaterThanOrEqualTo(4.5));
    }
  });

  testWidgets('320px screens and 200% text preserve layout and navigation', (
    tester,
  ) async {
    final api = UiApi();
    final screens = <Widget>[
      HomeScreen(device: demo, api: api, onDisconnected: (_) async {}),
      Scaffold(
        body: IncidentsScreen(
          device: demo,
          api: api,
          onUnauthorized: (_) async {},
        ),
      ),
      IncidentDetailsScreen(
        id: 25,
        device: demo,
        api: api,
        onUnauthorized: (_) async {},
      ),
      Scaffold(
        body: SettingsScreen(
          device: demo,
          api: api,
          onUnauthorized: (_) async {},
        ),
      ),
      ConnectionScreen(device: demo, api: api, onDisconnected: (_) async {}),
      PairingScreen(api: api, onPaired: (_) async {}),
    ];
    for (final screen in screens) {
      await open(tester, screen, width: 320, scale: 2);
      // Exercise content below the first viewport too.
      final scroll = find.byType(Scrollable).first;
      for (var i = 0; i < 8; i++) {
        await tester.drag(scroll, const Offset(0, -500));
        await tester.pumpAndSettle();
        expect(
          tester.takeException(),
          isNull,
          reason: screen.runtimeType.toString(),
        );
      }
      await reset(tester);
    }
  });

  testWidgets('pairing actions meet Android tap-target and label guidelines', (
    tester,
  ) async {
    final semantics = tester.ensureSemantics();
    await open(tester, PairingScreen(api: UiApi(), onPaired: (_) async {}));
    await expectLater(tester, meetsGuideline(androidTapTargetGuideline));
    await expectLater(tester, meetsGuideline(labeledTapTargetGuideline));
    semantics.dispose();
    await reset(tester);
  });

  testWidgets(
    'refreshed incident cards show badges, confidence and evidence truthfully',
    (tester) async {
      await open(
        tester,
        Scaffold(
          body: IncidentsScreen(
            device: demo,
            api: UiApi(),
            onUnauthorized: (_) async {},
          ),
        ),
      );
      expect(find.byType(VgIncidentCard), findsNWidgets(2));
      expect(find.text('Unreviewed'), findsOneWidget);
      expect(find.text('REVIEWED'), findsOneWidget);
      expect(find.text('94% confidence'), findsOneWidget);
      expect(find.text('Evidence available'), findsNWidgets(2));
      await reset(tester);
    },
  );

  testWidgets(
    'disconnect still needs confirmation and cancel preserves pairing',
    (tester) async {
      var disconnected = false;
      await open(
        tester,
        ConnectionScreen(
          device: demo,
          api: UiApi(),
          onDisconnected: (_) async {
            disconnected = true;
          },
        ),
      );
      await tester.scrollUntilVisible(
        find.text('Disconnect from VisionGuard'),
        180,
      );
      await tester.ensureVisible(find.text('Disconnect from VisionGuard'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Disconnect from VisionGuard'));
      await tester.pumpAndSettle();
      expect(find.text('Disconnect from VisionGuard?'), findsOneWidget);
      await tester.tap(find.text('Cancel'));
      await tester.pumpAndSettle();
      expect(disconnected, false);
      expect(find.text(demo.deviceName), findsOneWidget);
      await reset(tester);
    },
  );

  testWidgets('notification controls remain reachable at 320px and 200% text', (
    tester,
  ) async {
    final coordinator = PushCoordinator(
      api: UiApi(),
      driver: push_fixture.TestDriver(),
      storage: push_fixture.MemoryPreferences(),
    );
    await coordinator.attach(demo);
    await open(
      tester,
      Scaffold(
        body: SettingsScreen(
          device: demo,
          api: UiApi(),
          notifications: coordinator,
          onUnauthorized: (_) async {},
        ),
      ),
      width: 320,
      scale: 2,
    );
    await tester.ensureVisible(find.text('Choose Alert Sound'));
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);
    final chooser = tester.widget<TextButton>(
      find.widgetWithText(TextButton, 'Choose Alert Sound'),
    );
    expect(chooser.onPressed, isNotNull);
    expect(
      tester
          .getSize(find.widgetWithText(TextButton, 'Choose Alert Sound'))
          .height,
      greaterThanOrEqualTo(48),
    );
    await reset(tester);
    await coordinator.close();
  });

  if (capture) {
    testWidgets(
      'capture six sanitized presentation screens and notification section',
      (tester) async {
        await tester.runAsync(() async {
          final sdk = Platform.resolvedExecutable.split('/bin/cache/').first;
          final fonts = Directory('$sdk/bin/cache/artifacts/material_fonts');
          for (final name in ['Roboto', 'MaterialIcons']) {
            final loader = FontLoader(name);
            loader.addFont(
              Future.value(
                ByteData.sublistView(
                  await File(
                    '${fonts.path}/${name == 'Roboto' ? 'Roboto-Regular.ttf' : 'MaterialIcons-Regular.otf'}',
                  ).readAsBytes(),
                ),
              ),
            );
            await loader.load();
          }
        });
        final recorder = ui.PictureRecorder();
        final canvas = Canvas(recorder);
        canvas.drawRect(
          const Rect.fromLTWH(0, 0, 640, 300),
          Paint()..color = const Color(0xFF162E3B),
        );
        for (var x = 0.0; x < 640; x += 40) {
          canvas.drawLine(
            Offset(x, 0),
            Offset(x, 300),
            Paint()..color = const Color(0xFF274452),
          );
        }
        for (var y = 0.0; y < 300; y += 40) {
          canvas.drawLine(
            Offset(0, y),
            Offset(640, y),
            Paint()..color = const Color(0xFF274452),
          );
        }
        final paragraph =
            (ui.ParagraphBuilder(
                    ui.ParagraphStyle(
                      fontFamily: 'Roboto',
                      fontSize: 26,
                      textAlign: TextAlign.center,
                    ),
                  )
                  ..pushStyle(ui.TextStyle(color: const Color(0xFFD8EAEF)))
                  ..addText('ILLUSTRATIVE PLACEHOLDER\nNo camera footage'))
                .build()
              ..layout(const ui.ParagraphConstraints(width: 600));
        canvas.drawParagraph(paragraph, const Offset(20, 110));
        final picture = recorder.endRecording();
        late Uint8List png;
        await tester.runAsync(() async {
          final image = await picture.toImage(640, 300);
          png = (await image.toByteData(format: ui.ImageByteFormat.png))!.buffer
              .asUint8List();
          image.dispose();
        });
        picture.dispose();
        final api = UiApi()..picture = png;
        final notifications = PushCoordinator(
          api: api,
          driver: push_fixture.TestDriver(),
          storage: push_fixture.MemoryPreferences(),
        );
        await notifications.attach(demo);
        final screens = <String, Widget>{
          'home': HomeScreen(
            device: demo,
            api: api,
            notifications: notifications,
            onDisconnected: (_) async {},
          ),
          'incidents': Scaffold(
            appBar: AppBar(title: const Text('VisionGuard')),
            body: IncidentsScreen(
              device: demo,
              api: api,
              onUnauthorized: (_) async {},
            ),
          ),
          'incident_details': IncidentDetailsScreen(
            id: 25,
            device: demo,
            api: api,
            onUnauthorized: (_) async {},
          ),
          'settings': Scaffold(
            appBar: AppBar(title: const Text('VisionGuard')),
            body: SettingsScreen(
              device: demo,
              api: api,
              notifications: notifications,
              onUnauthorized: (_) async {},
            ),
          ),
          'connection': Scaffold(
            appBar: AppBar(title: const Text('VisionGuard')),
            body: ConnectionScreen(
              device: demo,
              api: api,
              onDisconnected: (_) async {},
            ),
          ),
          'pairing': PairingScreen(api: api, onPaired: (_) async {}),
        };
        Future<void> save(String name) async {
          await tester.pumpAndSettle();
          await tester.runAsync(() async {
            final render =
                boundary.currentContext!.findRenderObject()!
                    as RenderRepaintBoundary;
            final image = await render.toImage(pixelRatio: 2);
            final bytes = await image.toByteData(
              format: ui.ImageByteFormat.png,
            );
            final folder = Directory(
              const String.fromEnvironment(
                'VG_SCREENSHOT_DIR',
                defaultValue: '../docs/screenshots/mobile_ui_v1_1',
              ),
            )..createSync(recursive: true);
            await File('${folder.path}/$name.png')
                .writeAsBytes(bytes!.buffer.asUint8List());
            image.dispose();
          });
        }

        for (final entry in screens.entries) {
          await open(tester, entry.value, width: 412);
          if (entry.key == 'incident_details') {
            await tester.runAsync(
              () => precacheImage(MemoryImage(png), boundary.currentContext!),
            );
            await tester.pumpAndSettle();
          }
          await save(entry.key);
          if (entry.key == 'incident_details') {
            await tester.tap(find.text('Enhanced'));
            await tester.pumpAndSettle();
            await save('incident_details_enhanced');
          }
          if (entry.key == 'settings') {
            await tester.ensureVisible(find.text('Notifications'));
            await tester.pumpAndSettle();
            await save('settings_notifications');
          }
          await reset(tester);
        }
        await notifications.close();
      },
    );
  }
  // Keep a reference to the normal automated binding; no live-device test driver.
  assert(binding is AutomatedTestWidgetsFlutterBinding);
}
