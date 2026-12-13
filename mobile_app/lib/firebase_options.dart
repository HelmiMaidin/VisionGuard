// Public configuration stub: no Firebase project, app ID, sender ID or API key.
// Replace locally using FlutterFire CLI; see ../FIREBASE_SETUP.md.
// Do not commit a personal generated configuration over this public stub.
import 'package:firebase_core/firebase_core.dart' show FirebaseOptions;

/// Same configuration entry point used by the existing notification service.
/// An unconfigured checkout cannot accidentally contact the owner's project.
class DefaultFirebaseOptions {
  static FirebaseOptions get currentPlatform => throw UnsupportedError(
    'Firebase is not configured. From mobile_app run flutterfire configure '
    'for your own Firebase project; see FIREBASE_SETUP.md.',
  );
}
