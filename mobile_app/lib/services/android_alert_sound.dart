import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';

/// Android owns the selected audio URI; it never leaves the phone.
class AndroidAlertSound {
  static const channel = MethodChannel('visionguard/notification_settings');
  static bool get supported =>
      !kIsWeb && defaultTargetPlatform == TargetPlatform.android;

  static Future<void> open({required bool vibration}) =>
      channel.invokeMethod<void>('openAlertSound', {'vibration': vibration});
}
