import 'package:flutter/material.dart';

import '../ui/visionguard_theme.dart';
import '../ui/visionguard_widgets.dart';
import '../ui/visionguard_motion.dart';

import '../models/paired_device.dart';
import '../services/api_service.dart';

class ConnectionScreen extends StatefulWidget {
  const ConnectionScreen({
    super.key,
    required this.device,
    required this.api,
    required this.onDisconnected,
  });
  final PairedDevice device;
  final ApiService api;
  final Future<void> Function(String) onDisconnected;
  @override
  State<ConnectionScreen> createState() => _ConnectionScreenState();
}

class _ConnectionScreenState extends State<ConnectionScreen>
    with WidgetsBindingObserver {
  bool _busy = false, _connected = false;
  String _message = 'Checking saved registration…';
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _check();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) _check();
    if (state == AppLifecycleState.paused && mounted) {
      setState(() {
        _connected = false;
        _message = 'Connection will be checked when you return.';
      });
    }
  }

  Future<void> _check() async {
    if (_busy) return;
    setState(() {
      _busy = true;
      _connected = false;
      _message = 'Checking connection…';
    });
    try {
      await widget.api.check(widget.device);
      if (mounted) {
        setState(() {
          _connected = true;
          _message = 'Connection verified. Pairing is active.';
        });
      }
    } on ApiFailure catch (error) {
      if (error.unauthorized && mounted) {
        try {
          await widget.onDisconnected(error.message);
        } catch (_) {
          if (mounted) {
            setState(() {
              _message = 'Connection revoked, but secure-storage cleanup failed. Retry Disconnect.';
            });
          }
        }
      } else if (mounted) {
        setState(() {
          _message = '${error.message} Your saved pairing has been kept.';
        });
      }
    } catch (_) {
      if (mounted) {
        setState(() {
          _message = 'Connection could not be checked. Retry; your saved pairing has been kept.';
        });
      }
    } finally {
      if (mounted) {
        setState(() {
          _busy = false;
        });
      }
    }
  }

  Future<void> _disconnect() async {
    if (_busy) return;
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Disconnect from VisionGuard?'),
        content: const Text(
          'This phone will clear its saved connection and return to pairing.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Cancel'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Disconnect'),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;
    setState(() {
      _busy = true;
      _connected = false;
    });
    var message = 'Disconnected. Generate a new pairing code to reconnect.';
    try {
      await widget.api.disconnect(widget.device);
    } on ApiFailure catch (error) {
      if (!error.unauthorized) message = 'Saved phone credentials cleared. The laptop could not be reached; revoke this phone in laptop Settings too.';
    } catch (_) {
      message = 'Saved phone credentials cleared. Revoke this phone in laptop Settings too if it remains listed as active.';
    }
    try {
      await widget.onDisconnected(message);
    } catch (_) {
      if (mounted) {
        setState(() {
          _message =
              'Secure storage could not be cleared. Please retry Disconnect.';
        });
      }
    } finally {
      if (mounted) {
        setState(() {
          _busy = false;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    body: SafeArea(
      child: ListView(
        padding: const EdgeInsets.all(20),
        children: [
          const VgHeading(
            'Connection',
            subtitle: 'One trusted link to your VisionGuard laptop.',
          ),
          VgPanel(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Center(child: VgBeacon(active: _connected, size: 160)),
                const SizedBox(height: 16),
                Wrap(
                  spacing: 10,
                  runSpacing: 10,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    const Icon(
                      Icons.verified_user_outlined,
                      color: VgColors.accent,
                      size: 28,
                    ),
                    VgBadge(
                      _busy
                          ? 'Checking…'
                          : _connected
                          ? 'Connected'
                          : 'Not Connected',
                      tone: _connected ? VgTone.good : VgTone.neutral,
                      icon: _connected
                          ? Icons.check_circle_outline
                          : Icons.link_off,
                    ),
                  ],
                ),
                const SizedBox(height: 16),
                Text(
                  _connected
                      ? 'Connected to VisionGuard'
                      : 'Your trusted connection',
                  style: Theme.of(context).textTheme.titleLarge,
                ),
                const SizedBox(height: 6),
                const Text(
                  'Your registration is stored securely on this phone.',
                ),
                const Divider(),
                VgField(
                  'VisionGuard System',
                  widget.device.systemName,
                  icon: Icons.laptop_mac_outlined,
                ),
                VgField(
                  'Phone',
                  widget.device.deviceName,
                  icon: Icons.smartphone_outlined,
                ),
                VgField(
                  'Laptop address',
                  widget.device.baseUrl,
                  icon: Icons.lan_outlined,
                ),
                VgField(
                  'Mobile Connection',
                  _connected
                      ? 'Active · last check successful'
                      : 'Not verified',
                  icon: Icons.verified_user_outlined,
                ),
              ],
            ),
          ),
          Semantics(
            liveRegion: true,
            child: VgNotice(
              _message,
              tone: _connected ? VgTone.good : VgTone.neutral,
            ),
          ),
          const SizedBox(height: 8),
          FilledButton.icon(
            onPressed: _busy ? null : _check,
            icon: const Icon(Icons.refresh),
            label: Text(_busy ? 'Please wait…' : 'Check Connection'),
          ),
          const SizedBox(height: 12),
          OutlinedButton.icon(
            onPressed: _busy ? null : _disconnect,
            icon: const Icon(Icons.link_off),
            label: const Text('Disconnect from VisionGuard'),
            style: OutlinedButton.styleFrom(foregroundColor: VgColors.danger),
          ),
          const SizedBox(height: 24),
          const VgNotice(
            'Keep the phone and laptop on the same trusted network. If the laptop address changes, check the address in laptop Settings. Disconnect only when you intend to remove this phone’s saved registration.',
          ),
          const Text(
            'To pair another phone, generate a temporary QR invitation on the laptop. Scan it on the new phone, or use manual address and code entry.',
          ),
          const SizedBox(height: 16),
          const Text(
            'Runtime and notification preferences are available in Settings. Mobile live video is not included.',
          ),
        ],
      ),
    ),
  );
}
