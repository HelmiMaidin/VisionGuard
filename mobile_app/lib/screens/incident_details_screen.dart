import 'dart:typed_data';

import 'package:flutter/material.dart';

import '../models/incident.dart';
import '../models/paired_device.dart';
import '../services/api_service.dart';

class IncidentDetailsScreen extends StatefulWidget {
  const IncidentDetailsScreen({
    super.key,
    required this.id,
    required this.device,
    required this.api,
    required this.onUnauthorized,
  });
  final int id;
  final PairedDevice device;
  final ApiService api;
  final Future<void> Function(ApiFailure) onUnauthorized;
  @override
  State<IncidentDetailsScreen> createState() => _IncidentDetailsScreenState();
}

class _IncidentDetailsScreenState extends State<IncidentDetailsScreen> {
  Incident? _incident;
  Uint8List? _evidence;
  String? _error, _imageError, _reviewError;
  bool _loading = false, _reviewing = false;
  bool _enhanced = false, _imageLoading = false;
  int _imageGeneration = 0;
  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _failure(ApiFailure error) async {
    if (error.unauthorized) await widget.onUnauthorized(error);
  }

  Future<void> _load() async {
    if (_loading || _reviewing) return;
    setState(() {
      _loading = true;
      _error = null;
      _imageError = null;
      _evidence = null;
      _enhanced = false;
      _imageLoading = false;
      _imageGeneration++;
    });
    try {
      final incident = await widget.api.getIncident(widget.device, widget.id);
      if (!mounted) return;
      setState(() {
        _incident = incident;
      });
      if (incident.hasEvidence) {
        try {
          final bytes = await widget.api.getIncidentEvidence(
            widget.device,
            widget.id,
          );
          if (mounted) {
            setState(() {
              _evidence = bytes;
            });
          }
        } on ApiFailure catch (error) {
          await _failure(error);
          if (mounted) {
            setState(() {
              _imageError = error.message;
            });
          }
        }
      }
    } on ApiFailure catch (error) {
      await _failure(error);
      if (mounted) {
        setState(() {
          _incident = null;
          _error = error.message;
        });
      }
    } catch (_) {
      if (mounted) {
        setState(() {
          _error = 'Incident could not be loaded. Please retry.';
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

  Future<void> _review() async {
    if (_reviewing || _loading) return;
    setState(() {
      _reviewing = true;
      _reviewError = null;
    });
    try {
      final incident = await widget.api.markIncidentReviewed(
        widget.device,
        widget.id,
      );
      if (mounted) {
        setState(() {
          _incident = incident;
        });
      }
    } on ApiFailure catch (error) {
      await _failure(error);
      if (mounted) {
        setState(() {
          _reviewError = error.message;
        });
      }
    } catch (_) {
      if (mounted) {
        setState(() {
          _reviewError = 'Review was not saved. Please retry.';
        });
      }
    } finally {
      if (mounted) {
        setState(() {
          _reviewing = false;
        });
      }
    }
  }

  Future<void> _selectEvidence(bool enhanced) async {
    if (_loading || _imageLoading || _reviewing) return;
    final generation = ++_imageGeneration;
    setState(() {
      _enhanced = enhanced;
      _evidence = null;
      _imageError = null;
      _imageLoading = true;
    });
    try {
      final bytes = enhanced
          ? await widget.api.getEnhancedIncidentEvidence(
              widget.device,
              widget.id,
            )
          : await widget.api.getIncidentEvidence(widget.device, widget.id);
      if (mounted && generation == _imageGeneration) {
        setState(() {
          _evidence = bytes;
        });
      }
    } on ApiFailure catch (error) {
      await _failure(error);
      if (mounted && generation == _imageGeneration) {
        setState(() {
          _imageError = error.message;
        });
      }
    } catch (_) {
      if (mounted && generation == _imageGeneration) {
        setState(() {
          _imageError = 'Evidence could not be loaded. Please retry.';
        });
      }
    } finally {
      if (mounted && generation == _imageGeneration) {
        setState(() {
          _imageLoading = false;
        });
      }
    }
  }

  Widget _field(String label, String text) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 8),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label, style: Theme.of(context).textTheme.labelLarge),
        const SizedBox(height: 3),
        Text(text),
      ],
    ),
  );

  void _zoom() {
    showDialog<void>(
      context: context,
      builder: (context) => Dialog(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(_enhanced ? 'Enhanced Evidence' : 'Original Evidence'),
            Align(
              alignment: Alignment.centerRight,
              child: IconButton(
                tooltip: 'Close evidence',
                onPressed: () => Navigator.pop(context),
                icon: const Icon(Icons.close),
              ),
            ),
            Flexible(
              child: InteractiveViewer(
                maxScale: 5,
                child: Image.memory(
                  _evidence!,
                  fit: BoxFit.contain,
                  errorBuilder: (_, _, _) =>
                      const Text('Evidence could not be displayed.'),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final incident = _incident;
    return Scaffold(
      appBar: AppBar(
        title: const Text('Incident Details'),
        actions: [
          IconButton(
            onPressed: _loading || _reviewing ? null : _load,
            tooltip: 'Refresh',
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: _load,
        child: ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          padding: const EdgeInsets.all(20),
          children: [
            if (_loading) const LinearProgressIndicator(),
            if (_error != null) ...[
              Text(_error!),
              TextButton(
                onPressed: _loading ? null : _load,
                child: const Text('Retry'),
              ),
            ],
            if (incident != null) ...[
              Text(
                incident.label,
                style: Theme.of(context).textTheme.headlineSmall,
              ),
              const SizedBox(height: 16),
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(12),
                  child: Column(
                    children: [
                      Text(
                        _enhanced ? 'Enhanced Evidence' : 'Original Evidence',
                      ),
                      if (incident.hasEnhancedEvidence)
                        Wrap(
                          spacing: 8,
                          children: [
                            TextButton(
                              onPressed: _loading || _imageLoading
                                  ? null
                                  : () => _selectEvidence(false),
                              child: const Text('Original'),
                            ),
                            TextButton(
                              onPressed: _loading || _imageLoading
                                  ? null
                                  : () => _selectEvidence(true),
                              child: const Text('Enhanced'),
                            ),
                          ],
                        ),
                      const Text(
                        'Original is authoritative. Enhancement cannot reliably recover detail lost to severe motion blur.',
                      ),
                      if (_imageLoading) const LinearProgressIndicator(),
                      if (_evidence != null)
                        InkWell(
                          onTap: _zoom,
                          child: Image.memory(
                            _evidence!,
                            fit: BoxFit.contain,
                            semanticLabel:
                                '${_enhanced ? 'Enhanced' : 'Original'} evidence. Tap to enlarge.',
                            errorBuilder: (_, _, _) =>
                                const Text('Evidence could not be displayed.'),
                          ),
                        )
                      else
                        Text(
                          _imageError ??
                              (incident.hasEvidence && _loading
                                  ? 'Loading evidence…'
                                  : 'No evidence available.'),
                        ),
                      if (_imageError != null)
                        TextButton(
                          onPressed: () => _selectEvidence(_enhanced),
                          child: const Text('Retry Evidence'),
                        ),
                    ],
                  ),
                ),
              ),
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(20),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Wrap(
                        spacing: 8,
                        runSpacing: 4,
                        children: incident.behaviours
                            .map((name) => Chip(label: Text(name)))
                            .toList(),
                      ),
                      _field('Incident', '#${incident.id}'),
                      _field('Track ID', '${incident.trackId}'),
                      _field('Camera', incident.camera),
                      _field(
                        'First detected',
                        incidentTime(incident.timestamp),
                      ),
                      _field('Severity', incident.severity),
                      _field('Status', incident.reviewed ? 'Reviewed' : 'New'),
                      if (incident.confidence != null)
                        _field(
                          'Confidence',
                          '${(incident.confidence! * 100).toStringAsFixed(0)}%',
                        ),
                    ],
                  ),
                ),
              ),
              if (_reviewError != null) Text(_reviewError!),
              const SizedBox(height: 16),
              FilledButton.icon(
                onPressed: incident.reviewed || _reviewing || _loading
                    ? null
                    : _review,
                icon: const Icon(Icons.done_all),
                label: Text(
                  _reviewing
                      ? 'Saving Review…'
                      : incident.reviewed
                      ? 'Reviewed'
                      : 'Mark as Reviewed',
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }
}
