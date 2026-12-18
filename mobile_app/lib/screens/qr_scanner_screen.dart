import 'dart:async';

import 'package:flutter/material.dart';
import 'package:mobile_scanner/mobile_scanner.dart';

import '../ui/visionguard_motion.dart';
import '../models/qr_invitation.dart';
import '../services/api_service.dart';

String scannerErrorMessage(MobileScannerErrorCode code) =>
    code == MobileScannerErrorCode.permissionDenied
    ? 'Camera permission was denied. Allow Camera in phone Settings, or go back and enter the code manually.'
    : 'Camera scanner is unavailable. Go back and enter the code manually, or reopen the scanner to retry.';

class QrScannerScreen extends StatefulWidget {
  const QrScannerScreen({super.key, required this.api});
  final ApiService api;
  @override
  State<QrScannerScreen> createState() => _QrScannerScreenState();
}

class _QrScannerScreenState extends State<QrScannerScreen>
    with WidgetsBindingObserver {
  // Constructed only after an explicit Scan QR Code tap, never at app startup.
  final _controller = MobileScannerController(
    autoStart: false,
    formats: [BarcodeFormat.qrCode],
  );
  bool _accepted = false;
  String? _message;
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    WidgetsBinding.instance.addPostFrameCallback((_) => _start());
  }

  Future<void> _start() async {
    if (!mounted || _accepted) return;
    try {
      await _controller.start();
    } catch (_) {
      if (mounted) {
        setState(() {
          _message = scannerErrorMessage(
            _controller.value.error?.errorCode ??
                MobileScannerErrorCode.genericError,
          );
        });
      }
    }
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (!_controller.value.hasCameraPermission || _accepted) return;
    if (state == AppLifecycleState.resumed) {
      unawaited(_start());
    } else {
      unawaited(_controller.stop().catchError((Object _) {}));
    }
  }

  Future<void> _detect(BarcodeCapture capture) async {
    if (_accepted || !mounted) return;
    for (final barcode in capture.barcodes) {
      final raw = barcode.rawValue;
      if (raw == null) continue;
      try {
        QrInvitation.parse(raw, widget.api);
        _accepted =
            true; // Exactly one exchange, even when many frames detect the QR.
        await _controller.stop();
        if (mounted) Navigator.of(context).pop(raw);
        return;
      } on ApiFailure catch (error) {
        if (_message != error.message) {
          setState(() {
            _message = error.message;
          });
        }
      } catch (_) {
        if (mounted) {
          setState(() {
            _message =
                'Scanner could not finish. Go back and use manual pairing.';
          });
        }
      }
    }
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    unawaited(_controller.dispose().catchError((Object _) {}));
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Scan VisionGuard QR')),
    body: Column(
      children: [
        const Padding(
          padding: EdgeInsets.all(16),
          child: Text(
            'Scan the temporary QR shown in laptop Settings. Camera is used only on this screen.',
          ),
        ),
        Expanded(
          child: Stack(
            fit: StackFit.expand,
            children: [
              MobileScanner(
                controller: _controller,
                onDetect: _detect,
                errorBuilder: (_, error) => Center(
                  child: Padding(
                    padding: const EdgeInsets.all(24),
                    child: Text(scannerErrorMessage(error.errorCode)),
                  ),
                ),
              ),
              ValueListenableBuilder<MobileScannerState>(
                valueListenable: _controller,
                builder: (_, state, _) => state.isRunning && state.error == null
                    ? const Center(
                        child: IgnorePointer(
                          child: Opacity(
                            opacity: .45,
                            child: VgScanFrame(size: 240),
                          ),
                        ),
                      )
                    : const SizedBox.shrink(),
              ),
            ],
          ),
        ),
        if (_message != null)
          Padding(
            padding: const EdgeInsets.all(16),
            child: Text(_message!, semanticsLabel: _message),
          ),
        TextButton(
          onPressed: () => Navigator.of(context).pop(),
          child: const Text('Use Manual Code Instead'),
        ),
        const SizedBox(height: 16),
      ],
    ),
  );
}
