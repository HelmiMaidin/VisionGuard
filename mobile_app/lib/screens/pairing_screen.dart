import 'package:flutter/material.dart';

import '../models/paired_device.dart';
import '../services/api_service.dart';
import '../services/secure_storage_service.dart';
import '../models/qr_invitation.dart';
import 'qr_scanner_screen.dart';

class PairingScreen extends StatefulWidget {
  const PairingScreen({
    super.key,
    required this.api,
    required this.onPaired,
    this.notice,
    this.scan,
  });
  final ApiService api;
  final Future<void> Function(PairedDevice) onPaired;
  final String? notice;
  final Future<String?> Function(BuildContext)? scan;
  @override
  State<PairingScreen> createState() => _PairingScreenState();
}

class _PairingScreenState extends State<PairingScreen> {
  final _form = GlobalKey<FormState>();
  final _address = TextEditingController(text: ApiService.configuredBaseUrl);
  final _code = TextEditingController();
  final _name = TextEditingController(text: 'My Phone');
  bool _busy = false, _scanning = false;
  String? _message;

  @override
  void dispose() {
    _address.dispose();
    _code.dispose();
    _name.dispose();
    super.dispose();
  }

  Future<void> _connect({String? qrPayload}) async {
    if (_busy || (qrPayload == null && !_form.currentState!.validate())) return;
    FocusScope.of(context).unfocus();
    setState(() {
      _busy = true;
      _message = qrPayload == null
          ? null
          : 'VisionGuard found at ${_address.text}. Connecting…';
    });
    PairedDevice? registration;
    try {
      registration = qrPayload == null
          ? await widget.api.pair(
              address: _address.text,
              code: _code.text,
              name: _name.text,
            )
          : await widget.api.pairQr(payload: qrPayload, name: _name.text);
      await widget.onPaired(registration);
    } on SecureStorageFailure {
      // Registration succeeded but local persistence did not. Revoke best-effort;
      // never fall back to ordinary preferences or leave the credential on screen.
      if (registration != null) {
        try {
          await widget.api.disconnect(registration);
        } catch (_) {
          /* Laptop can revoke the orphan registration. */
        }
      }
      if (mounted) {
        setState(() {
          _message = 'Secure storage failed. Check Paired Devices on the laptop and revoke any unused entry, then try a new code.';
        });
      }
    } on ApiFailure catch (error) {
      if (mounted) {
        setState(() {
          _message = error.message;
        });
      }
    } catch (_) {
      if (mounted) {
        setState(() {
          _message = 'Could not complete pairing. Check Paired Devices on the laptop before generating another code.';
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

  Future<void> _scan() async {
    if (_busy || _scanning) return;
    if (_name.text.trim().isEmpty) {
      setState(() {
        _message = 'Enter a name for this phone before scanning.';
      });
      return;
    }
    setState(() {
      _scanning = true;
    });
    try {
      final raw =
          await (widget.scan?.call(context) ??
              Navigator.of(context).push<String>(
                MaterialPageRoute(
                  builder: (_) => QrScannerScreen(api: widget.api),
                ),
              ));
      if (raw == null || !mounted) return;
      final invitation = QrInvitation.parse(raw, widget.api);
      setState(() {
        _address.text = invitation.address;
        _code.text = invitation.code;
        _message = 'VisionGuard found at ${invitation.address}. Connecting…';
      });
      await _connect(qrPayload: raw);
    } on ApiFailure catch (error) {
      if (mounted) {
        setState(() {
          _message = error.message;
        });
      }
    } catch (_) {
      if (mounted) {
        setState(() {
          _message =
              'Scanner is unavailable. Retry or enter the code manually.';
        });
      }
    } finally {
      if (mounted) {
        setState(() {
          _scanning = false;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    body: SafeArea(
      child: Center(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(24),
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 480),
            child: Form(
              key: _form,
              child: AutofillGroup(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    const Icon(
                      Icons.shield_outlined,
                      size: 56,
                      color: Color(0xFF2DD4BF),
                    ),
                    const SizedBox(height: 12),
                    Text(
                      'VISIONGUARD',
                      textAlign: TextAlign.center,
                      style: Theme.of(context).textTheme.headlineMedium,
                    ),
                    const SizedBox(height: 8),
                    const Text(
                      'Connect to VisionGuard',
                      textAlign: TextAlign.center,
                    ),
                    const SizedBox(height: 12),
                    const Text(
                      'Scan the temporary laptop QR, or enter the pairing code manually.',
                      textAlign: TextAlign.center,
                    ),
                    const SizedBox(height: 16),
                    OutlinedButton.icon(
                      onPressed: _busy || _scanning ? null : _scan,
                      icon: const Icon(Icons.qr_code_scanner),
                      label: const Text('Scan QR Code'),
                    ),
                    if (widget.notice != null)
                      Padding(
                        padding: const EdgeInsets.only(top: 16),
                        child: Text(
                          widget.notice!,
                          semanticsLabel: widget.notice,
                        ),
                      ),
                    const SizedBox(height: 28),
                    TextFormField(
                      controller: _address,
                      enabled: !_busy,
                      autocorrect: false,
                      keyboardType: TextInputType.url,
                      maxLength: 512,
                      decoration: const InputDecoration(
                        labelText: 'VisionGuard laptop address',
                        hintText: 'http://192.168.1.20:5050',
                        helperText: 'Same Wi-Fi · use the laptop LAN address, not the phone localhost.',
                      ),
                      validator: (value) {
                        try {
                          widget.api.parseBaseUrl(value ?? '');
                          return null;
                        } on ApiFailure catch (error) {
                          return error.message;
                        }
                      },
                    ),
                    const SizedBox(height: 16),
                    TextFormField(
                      controller: _name,
                      enabled: !_busy,
                      maxLength: 80,
                      decoration: const InputDecoration(
                        labelText: 'Device name',
                        hintText: 'My iPhone / My Android',
                      ),
                      validator: (value) =>
                          value == null || value.trim().isEmpty
                          ? 'Enter a name for this phone.'
                          : null,
                    ),
                    const SizedBox(height: 16),
                    TextFormField(
                      controller: _code,
                      enabled: !_busy,
                      autocorrect: false,
                      enableSuggestions: false,
                      textCapitalization: TextCapitalization.characters,
                      maxLength: 12,
                      decoration: const InputDecoration(
                        labelText: 'Pairing Code',
                        hintText: 'VG-7F92-KQ28',
                      ),
                      onFieldSubmitted: (_) => _connect(),
                      validator: (value) =>
                          RegExp(r'^VG-[A-HJ-NP-Z2-9]{4}-[A-HJ-NP-Z2-9]{4}$')
                              .hasMatch((value ?? '').trim().toUpperCase())
                          ? null
                          : 'Enter the complete VG-XXXX-XXXX code.',
                    ),
                    const SizedBox(height: 20),
                    FilledButton.icon(
                      onPressed: _busy ? null : _connect,
                      icon: _busy
                          ? const SizedBox(
                              width: 18,
                              height: 18,
                              child: CircularProgressIndicator(strokeWidth: 2),
                            )
                          : const Icon(Icons.link),
                      label: Text(_busy ? 'Connecting…' : 'Connect'),
                    ),
                    const SizedBox(height: 12),
                    const SizedBox(height: 16),
                    if (_message != null)
                      Semantics(
                        liveRegion: true,
                        child: Text(
                          _message!,
                          style: TextStyle(
                            color: Theme.of(context).colorScheme.error,
                          ),
                        ),
                      ),
                    const SizedBox(height: 16),
                    const Text(
                      'Your secure pairing connects status, incidents, notifications and approved settings.',
                      textAlign: TextAlign.center,
                    ),
                    const SizedBox(height: 8),
                    const Text(
                      'HTTP is for trusted local-network debug testing only. It does not encrypt pairing traffic.',
                      textAlign: TextAlign.center,
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    ),
  );
}
