import 'package:flutter/material.dart';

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

  Widget _row(String label, String value) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 9),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label, style: Theme.of(context).textTheme.labelLarge),
        const SizedBox(height: 3),
        Text(value),
      ],
    ),
  );

  @override
  Widget build(BuildContext context) => Scaffold(
    body: SafeArea(
      child: Center(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(24),
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 560),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const Icon(
                  Icons.shield_outlined,
                  size: 52,
                  color: Color(0xFF2DD4BF),
                ),
                const SizedBox(height: 16),
                Text(
                  _connected ? 'Connected' : 'Saved Connection',
                  style: Theme.of(context).textTheme.headlineMedium,
                ),
                const SizedBox(height: 16),
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(20),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        _row('VisionGuard System', widget.device.systemName),
                        _row('Phone', widget.device.deviceName),
                        _row('Laptop address', widget.device.baseUrl),
                        _row(
                          'Mobile Connection',
                          _connected
                              ? 'Active · last check successful'
                              : 'Not verified',
                        ),
                      ],
                    ),
                  ),
                ),
                const SizedBox(height: 12),
                Semantics(liveRegion: true, child: Text(_message)),
                const SizedBox(height: 20),
                FilledButton.icon(
                  onPressed: _busy ? null : _check,
                  icon: const Icon(Icons.refresh),
                  label: Text(_busy ? 'Please wait…' : 'Check Connection'),
                ),
                const SizedBox(height: 12),
                OutlinedButton(
                  onPressed: _busy ? null : _disconnect,
                  child: const Text('Disconnect from VisionGuard'),
                ),
                const SizedBox(height: 16),
                const Text(
                  'Runtime and notification preferences are available in Settings. Mobile live video is not included.',
                ),
              ],
            ),
          ),
        ),
      ),
    ),
  );
}
