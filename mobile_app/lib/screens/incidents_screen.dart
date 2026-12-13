import 'package:flutter/material.dart';

import '../models/incident.dart';
import '../models/paired_device.dart';
import '../services/api_service.dart';
import 'incident_details_screen.dart';

class IncidentsScreen extends StatefulWidget {
  const IncidentsScreen({
    super.key,
    required this.device,
    required this.api,
    required this.onUnauthorized,
  });
  final PairedDevice device;
  final ApiService api;
  final Future<void> Function(ApiFailure) onUnauthorized;
  @override
  State<IncidentsScreen> createState() => _IncidentsScreenState();
}

class _IncidentsScreenState extends State<IncidentsScreen> {
  final List<Incident> _items = [];
  bool _loading = false, _hasMore = false;
  int _offset = 0;
  String? _error;
  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load({bool more = false}) async {
    if (_loading) return;
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final page = await widget.api.getIncidents(
        widget.device,
        offset: more ? _offset : 0,
      );
      if (!mounted) return;
      setState(() {
        if (!more) _items.clear();
        final known = _items.map((i) => i.id).toSet();
        _items.addAll(page.items.where((i) => known.add(i.id)));
        _offset = page.offset + page.items.length;
        _hasMore = page.hasMore;
      });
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
          _error = 'Incidents could not be loaded. Please retry.';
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
  Widget build(BuildContext context) => RefreshIndicator(
    onRefresh: _load,
    child: ListView(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.all(20),
      children: [
        Row(
          children: [
            Expanded(
              child: Text(
                'Incidents',
                style: Theme.of(context).textTheme.headlineMedium,
              ),
            ),
            IconButton(
              onPressed: _loading ? null : _load,
              tooltip: 'Refresh Incidents',
              icon: const Icon(Icons.refresh),
            ),
          ],
        ),
        const Text('Master incidents · Malaysia time'),
        const SizedBox(height: 16),
        if (_loading) const LinearProgressIndicator(),
        if (_error != null) ...[
          Text(_error!),
          TextButton(
            onPressed: _loading ? null : _load,
            child: const Text('Retry'),
          ),
        ],
        if (!_loading && _error == null && _items.isEmpty)
          const Padding(
            padding: EdgeInsets.symmetric(vertical: 48),
            child: Text(
              'No incidents yet. New incidents will appear after refreshing.',
            ),
          ),
        if (_error != null && _items.isNotEmpty)
          const Text('Showing previously loaded incidents.'),
        ..._items.map(
          (incident) => Card(
            child: ListTile(
              contentPadding: const EdgeInsets.all(16),
              onTap: () => _open(incident),
              title: Text(incident.label),
              subtitle: Padding(
                padding: const EdgeInsets.only(top: 8),
                child: Text(
                  '${incident.camera} · Track ${incident.trackId}\n${incidentTime(incident.timestamp)}\n${incident.reviewed ? 'REVIEWED' : 'NEW'} · ${incident.severity}${incident.hasEvidence ? ' · Evidence' : ''}',
                ),
              ),
              trailing: const Icon(Icons.chevron_right),
            ),
          ),
        ),
        if (_hasMore)
          Padding(
            padding: const EdgeInsets.only(top: 16),
            child: OutlinedButton(
              onPressed: _loading ? null : () => _load(more: true),
              child: const Text('Load More'),
            ),
          ),
      ],
    ),
  );
}
