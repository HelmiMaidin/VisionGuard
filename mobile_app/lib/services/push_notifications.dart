import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:firebase_core/firebase_core.dart';
import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../firebase_options.dart';
import '../models/paired_device.dart';
import 'api_service.dart';

@pragma('vm:entry-point')
Future<void> visionGuardBackgroundMessage(RemoteMessage message) async {
  // Notification+data is presented by the OS in background. Never show a second
  // local alert or read pairing credentials from this background isolate.
  try {
    await Firebase.initializeApp(
      options: DefaultFirebaseOptions.currentPlatform,
    );
  } catch (_) {}
}

class PushPreferences {
  const PushPreferences({
    this.enabled = false,
    this.sound = true,
    this.vibration = true,
  });
  final bool enabled, sound, vibration;
  Map<String, dynamic> toJson() => {
    'enabled': enabled,
    'sound': sound,
    'vibration': vibration,
  };
}

abstract class PushPreferenceStore {
  Future<PushPreferences> read();
  Future<void> save(PushPreferences value);
}

class LocalPushPreferences implements PushPreferenceStore {
  @override
  Future<PushPreferences> read() async {
    final p = await SharedPreferences.getInstance();
    return PushPreferences(
      enabled: p.getBool('vg.push.enabled') ?? false,
      sound: p.getBool('vg.push.sound') ?? true,
      vibration: p.getBool('vg.push.vibration') ?? true,
    );
  }

  @override
  Future<void> save(PushPreferences value) async {
    final p = await SharedPreferences.getInstance();
    await p.setBool('vg.push.enabled', value.enabled);
    await p.setBool('vg.push.sound', value.sound);
    await p.setBool('vg.push.vibration', value.vibration);
  }
}

abstract class PushDriver {
  Future<void> initialize({
    required void Function(Map<String, dynamic>) onTap,
    required void Function(Map<String, dynamic>, String, String) onMessage,
    required void Function(String) onToken,
  });
  Future<bool> allowed({bool request = false});
  Future<String?> token();
  Future<void> show(
    Map<String, dynamic> data,
    String title,
    String body,
    PushPreferences preferences,
  );
  Future<void> close();
}

class FirebasePushDriver implements PushDriver {
  final _local = FlutterLocalNotificationsPlugin();
  final List<StreamSubscription<dynamic>> _subscriptions = [];
  late FirebaseMessaging _messaging;
  @override
  Future<void> initialize({
    required void Function(Map<String, dynamic>) onTap,
    required void Function(Map<String, dynamic>, String, String) onMessage,
    required void Function(String) onToken,
  }) async {
    await Firebase.initializeApp(
      options: DefaultFirebaseOptions.currentPlatform,
    );
    _messaging = FirebaseMessaging.instance;
    FirebaseMessaging.onBackgroundMessage(visionGuardBackgroundMessage);
    await _local.initialize(
      settings: const InitializationSettings(
        android: AndroidInitializationSettings('@mipmap/ic_launcher'),
        iOS: DarwinInitializationSettings(
          requestAlertPermission: false,
          requestSoundPermission: false,
          requestBadgePermission: false,
        ),
      ),
      onDidReceiveNotificationResponse: (response) {
        try {
          final value = jsonDecode(response.payload ?? '');
          if (value is Map<String, dynamic>) onTap(value);
        } catch (_) {}
      },
    );
    final android = _local
        .resolvePlatformSpecificImplementation<
          AndroidFlutterLocalNotificationsPlugin
        >();
    for (final sound in [false, true]) {
      for (final vibrate in [false, true]) {
        await android?.createNotificationChannel(
          AndroidNotificationChannel(
            'visionguard_alerts_s${sound ? 1 : 0}v${vibrate ? 1 : 0}',
            'VisionGuard Security Alerts (${sound ? 'sound' : 'silent'}, ${vibrate ? 'vibrate' : 'no vibration'})',
            description: 'Confirmed surveillance incidents',
            importance: Importance.high,
            playSound: sound,
            enableVibration: vibrate,
          ),
        );
      }
    }
    await _messaging.setForegroundNotificationPresentationOptions(
      alert: false,
      badge: false,
      sound: false,
    );
    // Registration-token API deliberately matches the backend's FCM token contract.
    // FlutterFire 17 also offers FIDs; never send a FID to a token-only backend.
    _subscriptions.add(
      // ignore: deprecated_member_use
      _messaging.onTokenRefresh.listen(onToken, onError: (_) {}),
    );
    _subscriptions.add(
      FirebaseMessaging.onMessage.listen(
        (m) => onMessage(
          m.data,
          m.notification?.title ?? 'VisionGuard Alert',
          m.notification?.body ?? 'New incident',
        ),
      ),
    );
    _subscriptions.add(
      FirebaseMessaging.onMessageOpenedApp.listen((m) => onTap(m.data)),
    );
    final initial = await _messaging.getInitialMessage();
    if (initial != null) onTap(initial.data);
    final launch = await _local.getNotificationAppLaunchDetails();
    if (launch?.didNotificationLaunchApp == true) {
      try {
        final value = jsonDecode(launch?.notificationResponse?.payload ?? '');
        if (value is Map<String, dynamic>) onTap(value);
      } catch (_) {}
    }
  }

  @override
  Future<bool> allowed({bool request = false}) async {
    var state = await _messaging.getNotificationSettings();
    if (request &&
        state.authorizationStatus == AuthorizationStatus.notDetermined) {
      state = await _messaging.requestPermission(
        alert: true,
        badge: true,
        sound: true,
      );
    }
    final authorized = [
      AuthorizationStatus.authorized,
      AuthorizationStatus.provisional,
    ].contains(state.authorizationStatus);
    final android = _local
        .resolvePlatformSpecificImplementation<
          AndroidFlutterLocalNotificationsPlugin
        >();
    if (Platform.isAndroid && request && authorized) {
      await android?.requestNotificationsPermission();
    }
    return authorized && (await android?.areNotificationsEnabled() ?? true);
  }

  @override
  Future<String?> token() async {
    if (Platform.isIOS && await _messaging.getAPNSToken() == null) return null;
    // ignore: deprecated_member_use
    return _messaging.getToken();
  }

  @override
  Future<void> show(
    Map<String, dynamic> data,
    String title,
    String body,
    PushPreferences preferences,
  ) async {
    final id = int.tryParse('${data['incident_id']}') ?? 0;
    await _local.show(
      id: id,
      title: title,
      body: body,
      payload: jsonEncode(data),
      notificationDetails: NotificationDetails(
        android: AndroidNotificationDetails(
          'visionguard_alerts_s${preferences.sound ? 1 : 0}v${preferences.vibration ? 1 : 0}',
          'VisionGuard Security Alerts',
          importance: Importance.high,
          priority: Priority.high,
          playSound: preferences.sound,
          enableVibration: preferences.vibration,
          onlyAlertOnce: true,
          tag: 'visionguard-$id',
        ),
        iOS: DarwinNotificationDetails(
          presentAlert: true,
          presentSound: preferences.sound,
          presentBadge: true,
        ),
      ),
    );
  }

  @override
  Future<void> close() async {
    for (final subscription in _subscriptions) {
      await subscription.cancel();
    }
    _subscriptions.clear();
  }
}

class PushCoordinator extends ChangeNotifier {
  PushCoordinator({
    required this.api,
    PushDriver? driver,
    PushPreferenceStore? storage,
  }) : driver = driver ?? FirebasePushDriver(),
       storage = storage ?? LocalPushPreferences();
  final ApiService api;
  final PushDriver driver;
  final PushPreferenceStore storage;
  PushPreferences preferences = const PushPreferences();
  String message = 'Notifications are off.';
  bool ready = false, permission = false, busy = false, _initialized = false;
  PairedDevice? _device;
  String? _token;
  Future<void> Function(ApiFailure)? unauthorized;
  void Function(Map<String, dynamic>)? tapped;
  Map<String, dynamic>? _pendingTap;
  final Set<String> _seen = {};
  Future<void> _syncTail = Future<void>.value();

  Future<void> attach(PairedDevice device) async {
    _device = device;
    if (busy) return;
    busy = true;
    notifyListeners();
    try {
      preferences = await storage.read();
      if (!_initialized) {
        await driver.initialize(
          onTap: handleTap,
          onMessage: (data, title, body) {
            unawaited(foreground(data, title, body));
          },
          onToken: (token) {
            _token = token;
            unawaited(sync());
          },
        );
        _initialized = true;
      }
      ready = true;
      await sync();
      final pending = _pendingTap;
      _pendingTap = null;
      if (pending != null) handleTap(pending);
    } catch (_) {
      ready = false;
      await driver.close();
      message = 'Push unavailable: complete Firebase setup. Incidents and pairing still work.';
    } finally {
      busy = false;
      notifyListeners();
    }
  }

  Future<void> sync({bool requestPermission = false}) {
    // Token refresh, resume and preference changes must reach the laptop in order.
    final next = _syncTail.then(
      (_) => _performSync(requestPermission: requestPermission),
    );
    _syncTail = next.catchError((Object _) {});
    return next;
  }

  Future<void> _performSync({bool requestPermission = false}) async {
    final device = _device;
    if (!ready || device == null) return;
    try {
      permission = await driver.allowed(request: requestPermission);
      _token = await driver.token();
      if (_device?.deviceId != device.deviceId) return;
      final enabled = preferences.enabled && permission && _token != null;
      await api.updatePush(
        device,
        token: _token,
        enabled: enabled,
        sound: preferences.sound,
        vibration: preferences.vibration,
      );
      message = enabled
          ? 'Notifications registered. System sound/vibration settings apply.'
          : !permission
          ? 'Notifications blocked or not allowed by the operating system.'
          : preferences.enabled
          ? 'Waiting for a Firebase/APNs registration token.'
          : 'Notifications are off.';
    } on ApiFailure catch (error) {
      if (error.unauthorized) {
        await unauthorized?.call(error);
      }
      message = 'Notification registration needs retry. ${error.message}';
    } catch (_) {
      message = 'Notification registration unavailable. Retry when the laptop is reachable.';
    }
    notifyListeners();
  }

  Future<void> retry() async {
    final device = _device;
    if (device == null) return;
    if (!ready) {
      await attach(device);
    } else {
      await sync();
    }
  }

  Future<void> update(PushPreferences value) async {
    if (busy) return;
    busy = true;
    notifyListeners();
    try {
      await storage.save(value);
      preferences = value;
      await sync(requestPermission: value.enabled);
    } catch (_) {
      message = 'Notification preferences could not be saved.';
    } finally {
      busy = false;
      notifyListeners();
    }
  }

  bool valid(Map<String, dynamic> data) =>
      _device != null &&
      data['system_id'] == _device!.systemId &&
      (data['kind'] == 'test' ||
          data['kind'] == 'incident' &&
              int.tryParse('${data['incident_id']}') != null &&
              int.parse('${data['incident_id']}') > 0);

  void handleTap(Map<String, dynamic> data) {
    if (_device == null || tapped == null) {
      _pendingTap = data;
      return;
    }
    if (valid(data)) tapped!(data);
  }

  Future<void> foreground(
    Map<String, dynamic> data,
    String title,
    String body,
  ) async {
    if (!valid(data) || !preferences.enabled || !permission) return;
    final key = '${data['system_id']}:${data['kind']}:${data['incident_id']}';
    if (data['kind'] == 'incident') {
      if (!_seen.add(key)) return;
      if (_seen.length > 256) _seen.remove(_seen.first);
    }
    try {
      await driver.show(data, title, body, preferences);
    } catch (_) {
      message = 'Foreground alert could not be displayed.';
      notifyListeners();
    }
  }

  void detach() {
    _device = null;
    _token = null;
    _pendingTap = null;
    _seen.clear();
  }

  Future<void> close() => driver.close();
}
