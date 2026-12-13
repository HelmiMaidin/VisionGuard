# VisionGuard mobile companion

Android prototype Steps 1-5: secure manual/QR pairing, authenticated status and incidents, original/enhanced evidence, explicit review, FCM notifications, shared remote settings and Android-managed alert sound.

Follow the [root setup guide](../README.md). Run `flutter pub get`, `flutter analyze`, `flutter test` and `flutter build apk --debug` here. Platform source/configuration and the Gradle bootstrap wrapper are included; SDK paths, build outputs, signing keys and generated registrants are not. Flutter regenerates local files during setup/build.

VisionGuard-specific academic FYP source is GNU AGPL-3.0-only; dependencies retain their own licenses. Real Firebase development configuration is omitted. See [FIREBASE_SETUP.md](FIREBASE_SETUP.md) to generate your own client files; public examples and the throwing Dart stub cannot connect to a project. Android build requires that setup first. Server Admin JSON is never an app asset. Keep permanent pairing registration in OS-backed secure storage. Debug LAN HTTP is a testing concession; release requires HTTPS. Web admin/camera routes remain laptop-only.

Original evidence stays authoritative. Enhanced is a separately labelled viewing derivative fetched on demand. Android sound selection is phone-owned channel configuration, subject to system permission, volume and Do Not Disturb. Physical audio/vibration and optical QR verification are not claimed. iOS runtime/APNs/signing checks and Mobile Step 6 remain ON HOLD. No mobile live video or remote camera control is implemented.

The original development phone/emulator pairing is not part of this public source copy. Follow setup for a separate registration without clearing your existing emulator storage.
