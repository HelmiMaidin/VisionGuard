import 'package:flutter/material.dart';

import 'dart:async';

import 'models/paired_device.dart';
import 'screens/home_screen.dart';
import 'screens/pairing_screen.dart';
import 'services/api_service.dart';
import 'services/secure_storage_service.dart';
import 'services/push_notifications.dart';
import 'screens/incident_details_screen.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(const VisionGuardApp());
}

class VisionGuardApp extends StatefulWidget {
  const VisionGuardApp({super.key, this.scan});
  // Test injection only; normal main() always uses the native camera scanner.
  final Future<String?> Function(BuildContext)? scan;
  @override
  State<VisionGuardApp> createState() => _VisionGuardAppState();
}

class _VisionGuardAppState extends State<VisionGuardApp> {
  final _storage = SecureStorageService();
  final _api = ApiService();
  final _navigator = GlobalKey<NavigatorState>();
  late final PushCoordinator _push;
  int? _openingNotification;
  PairedDevice? _device;
  bool _loading = true, _storageError = false;
  String? _notice;
  @override
  void initState() {
    super.initState();
    _push = PushCoordinator(api: _api);
    _push.unauthorized = (error) async {
      _navigator.currentState?.popUntil((route) => route.isFirst);
      await _disconnected(error.message);
    };
    _push.tapped = _notificationTap;
    _load();
  }

  @override
  void dispose() {
    unawaited(_push.close());
    super.dispose();
  }

  void _notificationTap(Map<String, dynamic> data) {
    WidgetsBinding.instance.addPostFrameCallback((_) async {
      final device = _device, navigator = _navigator.currentState;
      if (!mounted || device == null || navigator == null) return;
      if (data['kind'] == 'test') {
        navigator.popUntil((route) => route.isFirst);
        ScaffoldMessenger.of(navigator.context).showSnackBar(
          const SnackBar(
            content: Text(
              'VisionGuard Test Notification opened. No incident was created.',
            ),
          ),
        );
        return;
      }
      final id = int.tryParse('${data['incident_id']}');
      if (id == null || id < 1 || _openingNotification == id) return;
      navigator.popUntil((route) => route.isFirst);
      _openingNotification = id;
      try {
        await navigator.push<void>(
          MaterialPageRoute(
            builder: (_) => IncidentDetailsScreen(
              id: id,
              device: device,
              api: _api,
              onUnauthorized: (error) async {
                navigator.popUntil((route) => route.isFirst);
                await _disconnected(error.message);
              },
            ),
          ),
        );
      } finally {
        if (_openingNotification == id) _openingNotification = null;
      }
    });
    WidgetsBinding.instance.ensureVisualUpdate();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _storageError = false;
    });
    try {
      final device = await _storage.read();
      if (mounted) {
        setState(() {
          _device = device;
        });
      }
      if (device != null) unawaited(_push.attach(device));
    } catch (_) {
      if (mounted) {
        setState(() {
          _storageError = true;
        });
      }
    } finally {
      if (mounted) {
        setState(() {
          _loading = false;
        });
      }
    }
  }

  Future<void> _paired(PairedDevice device) async {
    await _storage.save(device);
    if (mounted) {
      setState(() {
        _device = device;
        _notice = null;
      });
    }
    unawaited(_push.attach(device));
  }

  Future<void> _disconnected(String message) async {
    await _storage.clear();
    _push.detach();
    if (mounted) {
      setState(() {
        _device = null;
        _notice = message;
      });
    }
  }

  Future<void> _resetStorage() async {
    try {
      await _storage.clear();
      await _load();
    } catch (_) {
      if (mounted) {
        setState(() {
          _notice = 'Could not clear secure storage. Retry after unlocking the phone.';
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    Widget screen;
    if (_loading) {
      screen = const Scaffold(body: Center(child: CircularProgressIndicator()));
    } else if (_storageError) {
      screen = Scaffold(
        body: SafeArea(
          child: Center(
            child: Padding(
              padding: const EdgeInsets.all(24),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  const Text(
                    'Secure storage is unavailable or the saved connection is invalid. Unlock your phone and retry.',
                  ),
                  if (_notice != null) Text(_notice!),
                  TextButton(
                    onPressed: _load,
                    child: const Text('Retry Secure Storage'),
                  ),
                  TextButton(
                    onPressed: _resetStorage,
                    child: const Text('Clear Saved Connection'),
                  ),
                  const Text(
                    'Clearing only this phone does not revoke an unreachable laptop registration. Revoke it in laptop Settings if needed.',
                  ),
                ],
              ),
            ),
          ),
        ),
      );
    } else if (_device != null) {
      screen = HomeScreen(
        key: ValueKey(_device!.deviceId),
        device: _device!,
        api: _api,
        onDisconnected: _disconnected,
        notifications: _push,
      );
    } else {
      screen = PairingScreen(
        api: _api,
        onPaired: _paired,
        notice: _notice,
        scan: widget.scan,
      );
    }
    return MaterialApp(
      navigatorKey: _navigator,
      title: 'VisionGuard',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        useMaterial3: true,
        brightness: Brightness.dark,
        colorScheme: ColorScheme.fromSeed(
          seedColor: const Color(0xFF2DD4BF),
          brightness: Brightness.dark,
        ),
        scaffoldBackgroundColor: const Color(0xFF081216),
        inputDecorationTheme: const InputDecorationTheme(
          border: OutlineInputBorder(),
        ),
        filledButtonTheme: FilledButtonThemeData(
          style: FilledButton.styleFrom(minimumSize: const Size(0, 52)),
        ),
      ),
      home: screen,
    );
  }
}
