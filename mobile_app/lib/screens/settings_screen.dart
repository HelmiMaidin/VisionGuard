import 'package:flutter/material.dart';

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
      child: ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.all(24),
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  'Settings',
                  style: Theme.of(context).textTheme.headlineMedium,
                ),
              ),
              IconButton(
                tooltip: 'Refresh Settings',
                onPressed: _busy ? null : _load,
                icon: const Icon(Icons.refresh),
              ),
            ],
          ),
          const Text(
            'Shared with laptop Settings. Refresh replaces unsaved edits.',
          ),
          if (_busy) const LinearProgressIndicator(),
          if (saved != null)
            Form(
              key: _form,
              child: Card(
                child: Padding(
                  padding: const EdgeInsets.all(16),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Text(
                        'Detection',
                        style: Theme.of(context).textTheme.titleLarge,
                      ),
                      Text(
                        'Detection Confidence: ${_confidence.toStringAsFixed(2)}',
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
                        'Unusual Movement (processed pixels/second)',
                        _movement,
                      ),
                      const Text(
                        'Image-coordinate speed, not physical speed. Higher values are less sensitive.',
                      ),
                      const SizedBox(height: 16),
                      DropdownButtonFormField<String>(
                        key: ValueKey('low-light-$_mode'),
                        initialValue: _mode,
                        decoration: const InputDecoration(
                          labelText: 'Low-Light Mode',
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
                      const SizedBox(height: 16),
                      FilledButton(
                        onPressed: _busy || _changes.isEmpty ? null : _save,
                        child: Text(_busy ? 'Please wait…' : 'Save Changes'),
                      ),
                    ],
                  ),
                ),
              ),
            ),
          if (_error != null) ...[
            Text(
              '$_error Your saved pairing has been kept.',
              key: const ValueKey('settings-error'),
            ),
            TextButton(
              onPressed: _busy ? null : _load,
              child: const Text('Retry Settings'),
            ),
          ],
          Semantics(
            liveRegion: true,
            child: Text(
              _error == null
                  ? _message
                  : 'Changes were not saved. Retry or refresh.',
            ),
          ),
          const SizedBox(height: 20),
          if (widget.notifications != null)
            NotificationSettingsPanel(notifications: widget.notifications!),
          const Text(
            'Notification preferences save separately using the existing phone subscription. No remote camera or monitoring controls.',
          ),
        ],
      ),
    );
  }
}
