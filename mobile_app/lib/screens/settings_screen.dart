import 'package:flutter/material.dart';

import '../ui/visionguard_widgets.dart';
import '../ui/visionguard_theme.dart';

import '../models/paired_device.dart';
import '../models/runtime_settings.dart';
import '../services/api_service.dart';
import '../services/push_notifications.dart';
import 'notification_settings.dart';

class SettingsScreen extends StatefulWidget {
  const SettingsScreen({
    super.key,
    required this.device,
    required this.api,
    required this.onUnauthorized,
    this.notifications,
  });
  final PairedDevice device;
  final ApiService api;
  final Future<void> Function(ApiFailure) onUnauthorized;
  final PushCoordinator? notifications;
  @override
  State<SettingsScreen> createState() => _SettingsScreenState();
}

class _SettingsScreenState extends State<SettingsScreen> {
  final _form = GlobalKey<FormState>();
  final _loiter = TextEditingController(), _movement = TextEditingController();
  RuntimeSettings? _saved;
  double _confidence = .5;
  String _mode = 'auto', _message = 'Loading laptop settings…';
  bool _busy = false;
  String? _error;
  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _loiter.dispose();
    _movement.dispose();
    super.dispose();
  }

  void _fill(RuntimeSettings settings) {
    _saved = settings;
    _confidence = (settings.values['detection_confidence'] as num).toDouble();
    _mode = settings.values['low_light_mode'] as String;
    _loiter.text = '${settings.values['loitering_threshold']}';
    _movement.text = '${settings.values['unusual_movement_threshold']}';
  }

  Map<String, dynamic> get _changes {
    final values = <String, dynamic>{
      'detection_confidence': _confidence,
      'loitering_threshold': double.tryParse(_loiter.text),
      'unusual_movement_threshold': double.tryParse(_movement.text),
      'low_light_mode': _mode,
    };
    values.removeWhere((key, value) => value == _saved?.values[key]);
    return values;
  }

  Future<void> _failure(Object error) async {
    if (error is ApiFailure && error.unauthorized) {
      await widget.onUnauthorized(error);
      return;
    }
    if (!mounted) return;
    setState(() {
      _error = error is ApiFailure
          ? error.message
          : 'Settings are unavailable. Retry when the laptop is reachable.';
    });
  }

  Future<void> _load() async {
    if (_busy) return;
    setState(() {
      _busy = true;
      _error = null;
      _message = 'Loading laptop settings…';
    });
    try {
      final settings = await widget.api.getSettings(widget.device);
      if (mounted) {
        setState(() {
          _fill(settings);
          _message = settings.warning ?? 'Current laptop settings loaded.';
        });
      }
    } catch (error) {
      await _failure(error);
    } finally {
      if (mounted) {
        setState(() {
          _busy = false;
        });
      }
    }
  }

  Future<void> _save() async {
    if (_busy ||
        _saved == null ||
        !_form.currentState!.validate() ||
        _changes.isEmpty) {
      return;
    }
    final changes = _changes;
    setState(() {
      _busy = true;
      _error = null;
      _message = 'Saving changes…';
    });
    try {
      final settings = await widget.api.updateSettings(widget.device, changes);
      if (mounted) {
        setState(() {
          _fill(settings);
          _message = 'Settings saved successfully.';
        });
      }
    } catch (error) {
      await _failure(error);
    } finally {
      if (mounted) {
        setState(() {
          _busy = false;
        });
      }
    }
  }

  Widget _number(String key, String label, TextEditingController controller) {
    final range = _saved!.ranges[key]!;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 12),
      child: TextFormField(
        key: ValueKey(key),
        controller: controller,
        enabled: !_busy,
        keyboardType: const TextInputType.numberWithOptions(decimal: true),
        decoration: InputDecoration(
          labelText: label,
          helperText: 'Range: ${range.$1}–${range.$2}',
        ),
        onChanged: (_) => setState(() {}),
        validator: (text) {
          final value = double.tryParse(text ?? '');
          return value == null ||
                  !value.isFinite ||
                  value < range.$1 ||
                  value > range.$2
              ? 'Enter ${range.$1}–${range.$2}.'
              : null;
        },
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final saved = _saved;
    return RefreshIndicator(
      onRefresh: _load,
      child: Form(
        key: _form,
        child: ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          padding: const EdgeInsets.all(20),
          children: [
            VgHeading(
              'Settings',
              subtitle: 'Shared with laptop Settings. Refresh replaces unsaved edits.',
              trailing: IconButton(
                tooltip: 'Refresh Settings',
                onPressed: _busy ? null : _load,
                icon: const Icon(Icons.refresh),
              ),
            ),
            if (_busy) const LinearProgressIndicator(),
            // A single column keeps the whole form mounted while reaching Save.
            Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                if (saved != null)
                  VgPanel(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        const VgSectionTitle(
                          'Detection',
                          icon: Icons.center_focus_strong,
                          subtitle:
                              'Tune the configuration used by your laptop.',
                        ),
                        Text(
                          'Detection Confidence: ${_confidence.toStringAsFixed(2)}',
                          style: Theme.of(context).textTheme.titleMedium,
                        ),
                        const SizedBox(height: 4),
                        const Text(
                          'Minimum confidence for accepting a detection.',
                        ),
                        Slider(
                          value: _confidence,
                          min: saved.ranges['detection_confidence']!.$1,
                          max: saved.ranges['detection_confidence']!.$2,
                          divisions: 85,
                          label: _confidence.toStringAsFixed(2),
                          onChanged: _busy
                              ? null
                              : (v) => setState(() {
                                  _confidence = v;
                                }),
                        ),
                        _number(
                          'loitering_threshold',
                          'Loitering Threshold (seconds)',
                          _loiter,
                        ),
                        _number(
                          'unusual_movement_threshold',
                          'Unusual Movement Threshold',
                          _movement,
                        ),
                        const Text(
                          'Processed pixels/second, not physical speed. Higher values are less sensitive.',
                        ),
                        const SizedBox(height: 20),
                        DropdownButtonFormField<String>(
                          key: ValueKey('low-light-$_mode'),
                          initialValue: _mode,
                          isExpanded: true,
                          decoration: const InputDecoration(
                            labelText: 'Low-Light Mode',
                            prefixIcon: Icon(Icons.brightness_4_outlined),
                          ),
                          items: ['auto', 'on', 'off']
                              .map(
                                (m) => DropdownMenuItem(
                                  value: m,
                                  child: Text(
                                    m[0].toUpperCase() + m.substring(1),
                                  ),
                                ),
                              )
                              .toList(),
                          onChanged: _busy
                              ? null
                              : (v) => setState(() {
                                  _mode = v!;
                                }),
                        ),
                        const SizedBox(height: 12),
                        const Text(
                          'Auto adapts to dim scenes. A normal camera cannot see in complete darkness.',
                        ),
                      ],
                    ),
                  ),
                if (widget.notifications != null)
                  NotificationSettingsPanel(
                    notifications: widget.notifications!,
                  ),
                VgPanel(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      const VgSectionTitle(
                        'System',
                        icon: Icons.tune,
                        subtitle: 'Laptop configuration and saved state.',
                      ),
                      if (_error != null) ...[
                        VgNotice(
                          '$_error Your saved pairing has been kept.',
                          key: const ValueKey('settings-error'),
                          tone: VgTone.warning,
                        ),
                        TextButton(
                          onPressed: _busy ? null : _load,
                          child: const Text('Retry Settings'),
                        ),
                      ],
                      Semantics(
                        liveRegion: true,
                        child: VgNotice(
                          _error == null
                              ? _message
                              : 'Changes were not saved. Retry or refresh.',
                          tone: _error == null && saved != null
                              ? VgTone.good
                              : VgTone.neutral,
                        ),
                      ),
                      if (saved != null) ...[
                        FilledButton(
                          onPressed: _busy || _changes.isEmpty ? null : _save,
                          child: Text(_busy ? 'Please wait…' : 'Save Changes'),
                        ),
                        const SizedBox(height: 10),
                        Text(
                          _changes.isEmpty
                              ? 'Your detection settings match the laptop.'
                              : 'Unsaved changes · Save to apply them to the laptop.',
                          style: const TextStyle(color: VgColors.muted),
                        ),
                      ],
                      const SizedBox(height: 10),
                      OutlinedButton.icon(
                        onPressed: _busy ? null : _load,
                        icon: const Icon(Icons.refresh),
                        label: const Text('Reload Laptop Settings'),
                      ),
                    ],
                  ),
                ),
                const Text(
                  'Notification preferences save separately using the existing phone subscription. No remote camera or monitoring controls.',
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}
