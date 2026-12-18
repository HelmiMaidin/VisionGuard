import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:visionguard_mobile/ui/visionguard_motion.dart';
import 'package:visionguard_mobile/ui/visionguard_theme.dart';
import 'package:visionguard_mobile/screens/home_screen.dart';

import 'mobile_ui_refresh_test.dart' as fixture;

void main() {
  testWidgets(
    'tab entrance motion preserves unsaved settings when app resumes',
    (tester) async {
      await tester.pumpWidget(
        MaterialApp(
          theme: visionGuardTheme(),
          home: HomeScreen(
            device: fixture.demo,
            api: fixture.UiApi(),
            onDisconnected: (_) async {},
          ),
        ),
      );
      await tester.pumpAndSettle();
      await tester.tap(find.text('Settings').last);
      await tester.pumpAndSettle();
      final field = find.byKey(const ValueKey('loitering_threshold'));
      await tester.ensureVisible(field);
      await tester.pumpAndSettle();
      await tester.enterText(field, '9');
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.hidden);
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.paused);
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.hidden);
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
      await tester.pumpAndSettle();
      expect(tester.widget<TextFormField>(field).controller!.text, '9');
      await tester.pumpWidget(const SizedBox.shrink());
    },
  );
  testWidgets('entry, beacon, scan and counter motion settle without polling', (
    tester,
  ) async {
    await tester.pumpWidget(
      MaterialApp(
        theme: visionGuardTheme(),
        home: const Scaffold(
          body: Column(
            children: [
              VgReveal(child: Text('Ready')),
              VgBeacon(active: true),
              VgScanFrame(),
              VgCount(7),
            ],
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('7'), findsOneWidget);
    expect(tester.binding.hasScheduledFrame, isFalse);
    expect(tester.takeException(), isNull);
  });
  testWidgets('reduced motion immediately presents the authoritative count', (
    tester,
  ) async {
    await tester.pumpWidget(
      MaterialApp(
        home: MediaQuery(
          data: const MediaQueryData(disableAnimations: true),
          child: const Scaffold(
            body: Column(
              children: [
                VgReveal(child: Text('Ready')),
                VgBeacon(active: true),
                VgCount(19),
              ],
            ),
          ),
        ),
      ),
    );
    await tester.pump();
    expect(find.text('19'), findsOneWidget);
    expect(tester.binding.hasScheduledFrame, isFalse);
    expect(
      tester
          .widget<Opacity>(
            find.descendant(
              of: find.byType(VgReveal),
              matching: find.byType(Opacity),
            ),
          )
          .opacity,
      1,
    );
  });
  testWidgets('motion widgets preserve child identity across rebuilds', (
    tester,
  ) async {
    var builds = 0;
    final key = GlobalKey();
    await tester.pumpWidget(
      MaterialApp(
        home: VgReveal(
          child: Builder(
            key: key,
            builder: (_) {
              builds++;
              return const Text('Authenticated content');
            },
          ),
        ),
      ),
    );
    final element = key.currentContext;
    await tester.pumpAndSettle();
    expect(key.currentContext, same(element));
    expect(builds, 1);
  });
}
