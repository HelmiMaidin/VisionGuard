import 'package:flutter/material.dart';

import '../models/paired_device.dart';
import '../models/system_status.dart';
import '../models/incident.dart';
import '../services/api_service.dart';
import 'incidents_screen.dart';
import 'incident_details_screen.dart';
import 'connection_screen.dart';
import '../services/push_notifications.dart';
import 'settings_screen.dart';

/// Paired-app navigation; no background polling or remote camera controls.
class HomeScreen extends StatefulWidget {
  const HomeScreen({
    super.key,
    required this.device,
    required this.api,
    required this.onDisconnected,
    this.notifications,
  });
  final PairedDevice device;
  final ApiService api;
  final Future<void> Function(String) onDisconnected;
  final PushCoordinator? notifications;
  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> with WidgetsBindingObserver {
  int _tab = 0, _generation = 0;
  bool _clearing = false;
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed && mounted) {
      setState(() {
        _generation++;
      });
      widget.notifications?.sync();
    }
  }

  Future<void> _unauthorized(ApiFailure error) async {
    if (_clearing || !mounted) return;
    _clearing = true;
    Navigator.of(context).popUntil((route) => route.isFirst);
    try {
      await widget.onDisconnected(error.message);
    } catch (_) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text(
              'Secure-storage cleanup failed. Retry Disconnect from Connection.',
            ),
          ),
        );
      }
    } finally {
      _clearing = false;
    }
  }

  @override
  Widget build(BuildContext context) {
    final key = ValueKey('$_tab:$_generation');
    final Widget body = switch (_tab) {
      1 => IncidentsScreen(
        key: key,
        device: widget.device,
        api: widget.api,
        onUnauthorized: _unauthorized,
      ),
      2 => SettingsScreen(
        key: ValueKey('settings-${widget.device.deviceId}'),
        device: widget.device,
        api: widget.api,
        onUnauthorized: _unauthorized,
        notifications: widget.notifications,
      ),
      3 => ConnectionScreen(
        key: key,
        device: widget.device,
        api: widget.api,
        onDisconnected: widget.onDisconnected,
      ),
      _ => _StatusPanel(
        key: key,
        device: widget.device,
        api: widget.api,
        onUnauthorized: _unauthorized,
      ),
    };
    return Scaffold(
      appBar: AppBar(title: const Text('VisionGuard')),
      body: SafeArea(child: body),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tab,
        onDestinationSelected: (index) {
          if (index != _tab) {
            setState(() {
              _tab = index;
            });
          }
        },
        destinations: const [
          NavigationDestination(
            icon: Icon(Icons.shield_outlined),
            label: 'Home',
          ),
          NavigationDestination(icon: Icon(Icons.history), label: 'Incidents'),
          NavigationDestination(
            icon: Icon(Icons.settings_outlined),
            label: 'Settings',
          ),
          NavigationDestination(icon: Icon(Icons.link), label: 'Connection'),
        ],
      ),
    );
  }
}

class _StatusPanel extends StatefulWidget {
  const _StatusPanel({
    super.key,
    required this.device,
    required this.api,
    required this.onUnauthorized,
  });
  final PairedDevice device;
  final ApiService api;
  final Future<void> Function(ApiFailure) onUnauthorized;
  @override
  State<_StatusPanel> createState() => _StatusPanelState();
}

class _StatusPanelState extends State<_StatusPanel> {
  SystemStatus? _status;
  bool _busy = false;
  String? _error;
  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    if (_busy) return;
    setState(() {
      _busy = true;
      _error = null;
      _status = null;
    });
    try {
      await widget.api.check(widget.device);
      final status = await widget.api.getStatus(widget.device);
      if (mounted) {
        setState(() {
          _status = status;
        });
      }
    } on ApiFailure catch (error) {
      if (error.unauthorized) await widget.onUnauthorized(error);
      if (mounted) {
        setState(() {
          _error = error.message;
        });
      }
    } catch (_) {
      if (mounted) {
        setState(() {
          _error = 'Status could not be loaded. Please retry.';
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

  Future<void> _open(Incident incident) async {
    await Navigator.push<void>(
      context,
      MaterialPageRoute(
        builder: (_) => IncidentDetailsScreen(
          id: incident.id,
          device: widget.device,
          api: widget.api,
          onUnauthorized: widget.onUnauthorized,
        ),
      ),
    );
    if (mounted) await _load();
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
  Widget build(BuildContext context) {
    final status = _status;
    return RefreshIndicator(
      onRefresh: _load,
      child: ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.all(24),
        children: [
          Text(
            'Surveillance overview',
            style: Theme.of(context).textTheme.headlineMedium,
          ),
          const SizedBox(height: 16),
          if (_busy) const LinearProgressIndicator(),
          if (_error != null) ...[
            Text(
              'VisionGuard unavailable. $_error Your saved pairing has been kept.',
            ),
            TextButton(
              onPressed: _busy ? null : _load,
              child: const Text('Retry'),
            ),
          ],
          Card(
            child: Padding(
              padding: const EdgeInsets.all(20),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  _row(
                    'Connection',
                    _busy
                        ? 'Checking…'
                        : status != null
                        ? 'Connected'
                        : 'Disconnected',
                  ),
                  _row(
                    'VisionGuard System',
                    status?.name ?? widget.device.systemName,
                  ),
                  _row('Laptop', status != null ? 'Online' : 'Unavailable'),
                  _row(
                    'Camera',
                    status == null
                        ? 'Unavailable'
                        : status.cameraActive
                        ? 'Active'
                        : 'Stopped',
                  ),
                  if (status?.source != null)
                    _row('Camera Source', status!.source!),
                  if (status != null &&
                      ['not_connected', 'error'].contains(status.cameraState))
                    const Text('Camera disconnected or unavailable.'),
                  _row(
                    'Monitoring',
                    status == null
                        ? 'Unavailable'
                        : status.monitoringActive
                        ? 'Active'
                        : 'Stopped',
                  ),
                  if (status != null &&
                      status.monitoringState == 'waiting_for_tracking')
                    const Text(
                      'Monitoring enabled; waiting for tracked detections.',
                    ),
                  if (status != null && status.monitoringState == 'error')
                    const Text('Monitoring needs attention on the laptop.'),
                  _row(
                    "Today's Incidents",
                    status == null ? 'Unavailable' : '${status.today}',
                  ),
                ],
              ),
            ),
          ),
          if (status != null) ...[
            const SizedBox(height: 16),
            Text(
              'Latest Incident',
              style: Theme.of(context).textTheme.titleLarge,
            ),
            if (status.latest == null)
              const Padding(
                padding: EdgeInsets.symmetric(vertical: 16),
                child: Text('No incidents recorded.'),
              )
            else
              Card(
                child: ListTile(
                  title: Text(status.latest!.label),
                  subtitle: Text(
                    '${status.latest!.camera}\n${incidentTime(status.latest!.timestamp)}',
                  ),
                  isThreeLine: true,
                  trailing: const Icon(Icons.chevron_right),
                  onTap: () => _open(status.latest!),
                ),
              ),
          ],
          const SizedBox(height: 20),
          FilledButton.icon(
            onPressed: _busy ? null : _load,
            icon: const Icon(Icons.refresh),
            label: Text(_busy ? 'Refreshing…' : 'Refresh'),
          ),
          const SizedBox(height: 16),
          const Text(
            'Status reflects the last refresh. Manage notifications in Settings.',
          ),
        ],
      ),
    );
  }
}
