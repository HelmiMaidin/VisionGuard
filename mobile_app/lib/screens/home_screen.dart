import 'package:flutter/material.dart';

import '../ui/visionguard_theme.dart';
import '../ui/visionguard_motion.dart';
import '../ui/visionguard_widgets.dart';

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
    this.pairedNow = false,
  });
  final bool pairedNow;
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
      appBar: AppBar(
        leading: const Padding(
          padding: EdgeInsets.all(14),
          child: Icon(Icons.shield_outlined, color: VgColors.accent),
        ),
        title: const Text('VisionGuard'),
        actions: [
          if (MediaQuery.sizeOf(context).width >= 380 &&
              MediaQuery.textScalerOf(context).scale(14) <= 18)
            const Padding(
              padding: EdgeInsets.only(right: 18),
              child: Center(
                child: Text(
                  'COMPANION',
                  style: TextStyle(
                    fontSize: 10,
                    letterSpacing: 1.8,
                    color: VgColors.muted,
                  ),
                ),
              ),
            ),
        ],
      ),
      body: SafeArea(
        child: Column(
          children: [
            if (widget.pairedNow && _tab == 0)
              const Padding(
                padding: EdgeInsets.symmetric(horizontal: 20),
                child: VgReveal(
                  child: VgNotice(
                    'Pairing complete. Your trusted link is ready.',
                    tone: VgTone.good,
                    icon: Icons.check_circle_outline,
                  ),
                ),
              ),
            Expanded(
              child: VgReveal(
                key: _tab == 2
                    ? ValueKey('settings-motion-${widget.device.deviceId}')
                    : key,
                child: body,
              ),
            ),
          ],
        ),
      ),
      bottomNavigationBar: Padding(
        padding: const EdgeInsets.fromLTRB(12, 0, 12, 10),
        child: ClipRRect(
          borderRadius: BorderRadius.circular(26),
          child: NavigationBar(
            animationDuration: vgReduceMotion(context)
                ? Duration.zero
                : const Duration(milliseconds: 400),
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
                icon: Icon(Icons.space_dashboard_outlined),
                selectedIcon: Icon(Icons.space_dashboard),
                label: 'Home',
              ),
              NavigationDestination(
                icon: Icon(Icons.receipt_long_outlined),
                selectedIcon: Icon(Icons.receipt_long),
                label: 'Incidents',
              ),
              NavigationDestination(
                icon: Icon(Icons.settings_outlined),
                selectedIcon: Icon(Icons.settings),
                label: 'Settings',
              ),
              NavigationDestination(
                icon: Icon(Icons.link_outlined),
                selectedIcon: Icon(Icons.link),
                label: 'Connection',
              ),
            ],
          ),
        ),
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

  @override
  Widget build(BuildContext context) {
    final status = _status;
    final connected = status != null;
    final metrics = [
      VgMetric(
        'Laptop',
        connected ? 'Online' : 'Unavailable',
        icon: Icons.laptop_mac_outlined,
        active: connected,
      ),
      VgMetric(
        'Camera',
        status == null
            ? 'Unavailable'
            : status.cameraActive
            ? 'Active'
            : 'Stopped',
        icon: Icons.videocam_outlined,
        active: status?.cameraActive ?? false,
      ),
      VgMetric(
        'Monitoring',
        status == null
            ? 'Unavailable'
            : status.monitoringActive
            ? 'Active'
            : 'Stopped',
        icon: Icons.radar,
        active: status?.monitoringActive ?? false,
      ),
      VgMetric(
        "Today's Incidents",
        status == null ? 'Unavailable' : '${status.today}',
        icon: Icons.receipt_long_outlined,
      ),
    ];
    return RefreshIndicator(
      onRefresh: _load,
      child: ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.all(20),
        children: [
          const VgHeading('Control centre', subtitle: 'YOUR SPACE. IN SIGHT.'),
          if (_busy) const LinearProgressIndicator(),
          if (_error != null) ...[
            VgNotice(
              'VisionGuard unavailable. $_error Your saved pairing has been kept.',
              tone: VgTone.warning,
            ),
            TextButton(
              onPressed: _busy ? null : _load,
              child: const Text('Retry'),
            ),
          ],
          VgPanel(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          const Text(
                            'SYSTEM LINK',
                            style: TextStyle(
                              fontSize: 10,
                              letterSpacing: 2,
                              color: VgColors.accent,
                            ),
                          ),
                          const SizedBox(height: 10),
                          Text(
                            connected
                                ? 'System online'
                                : _busy
                                ? 'Establishing link'
                                : 'System unavailable',
                            style: Theme.of(context).textTheme.headlineSmall,
                          ),
                          const SizedBox(height: 12),
                          VgBadge(
                            _busy
                                ? 'Checking…'
                                : connected
                                ? 'Connected'
                                : 'Disconnected',
                            tone: connected ? VgTone.good : VgTone.neutral,
                            icon: connected
                                ? Icons.check_circle_outline
                                : Icons.link_off,
                          ),
                        ],
                      ),
                    ),
                    VgBeacon(
                      active: connected,
                      size: MediaQuery.textScalerOf(context).scale(14) > 20
                          ? 68
                          : 104,
                    ),
                  ],
                ),
                const Divider(),
                Text(
                  status?.name ?? widget.device.systemName,
                  style: Theme.of(context).textTheme.titleMedium,
                ),
                const SizedBox(height: 4),
                const Text('Securely paired · last refreshed system state'),
              ],
            ),
          ),
          LayoutBuilder(
            builder: (context, size) {
              final single =
                  size.maxWidth < 300 ||
                  MediaQuery.textScalerOf(context).scale(14) > 20;
              final width = single ? size.maxWidth : (size.maxWidth - 12) / 2;
              return Wrap(
                spacing: 12,
                children: metrics.indexed
                    .map(
                      (entry) => SizedBox(
                        width: width,
                        child: VgReveal(order: entry.$1 + 1, child: entry.$2),
                      ),
                    )
                    .toList(),
              );
            },
          ),
          if (status?.source != null)
            VgField(
              'Camera Source',
              status!.source!,
              icon: Icons.video_settings,
            ),
          if (status != null &&
              ['not_connected', 'error'].contains(status.cameraState))
            const VgNotice(
              'Camera disconnected or unavailable.',
              tone: VgTone.warning,
            ),
          if (status != null &&
              status.monitoringState == 'waiting_for_tracking')
            const VgNotice(
              'Monitoring enabled; waiting for tracked detections.',
            ),
          if (status != null && status.monitoringState == 'error')
            const VgNotice(
              'Monitoring needs attention on the laptop.',
              tone: VgTone.warning,
            ),
          if (status != null) ...[
            const SizedBox(height: 14),
            const VgSectionTitle('Latest Incident', icon: Icons.schedule),
            if (status.latest == null)
              const VgPanel(child: Text('No incidents recorded.'))
            else
              VgIncidentCard(
                incident: status.latest!,
                onTap: () => _open(status.latest!),
              ),
          ],
          const SizedBox(height: 12),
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
