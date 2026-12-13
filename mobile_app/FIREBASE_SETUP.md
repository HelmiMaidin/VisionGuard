# Configure your own Firebase project

The public repository contains **no identifiers from the owner's real Firebase development project**. It contains non-operational examples and a compile-valid `lib/firebase_options.dart` stub. The existing notification service still uses `DefaultFirebaseOptions.currentPlatform`; the stub throws a clear setup error until replaced locally. No application architecture or Firebase security boundary has changed.

## Files and generation

| Public source | File generated locally for your project |
| --- | --- |
| android/app/google-services.json.example | android/app/google-services.json |
| ios/Runner/GoogleService-Info.plist.example | ios/Runner/GoogleService-Info.plist |
| firebase.json.example | firebase.json (FlutterFire metadata) |
| lib/firebase_options.dart (safe throwing stub) | lib/firebase_options.dart (FlutterFire output replacing stub locally) |

The examples document shape only; do not simply rename them and expect Firebase/FCM to work. Generate/download real values from **your own** Firebase project. Android builds are intentionally blocked until your actual google-services.json exists; no owner configuration is restored for a green build.

1. Create your own Firebase project in the Firebase console.
2. Register an Android app matching `com.visionguard.visionguard_mobile`, unless you deliberately change the source application ID first.
3. For later iOS work, register the bundle ID used by the source, `com.visionguard.visionguardMobile`, or update source/config consistently. iOS Step 6 remains unverified/on hold.
4. Install the Firebase CLI using the official [CLI guide](https://firebase.google.com/docs/cli). Sign in under your own account, then install FlutterFire CLI:

```bash
firebase login
dart pub global activate flutterfire_cli
cd ~/VisionGuard/mobile_app
flutter pub get
flutterfire configure --project=YOUR_FIREBASE_PROJECT_ID --platforms=android --out=lib/firebase_options.dart
```

Put the Dart global executable directory on PATH if `flutterfire` is not found. Confirm the generated Android file is `android/app/google-services.json`. If the CLI does not create it, download it from your Firebase project's Android app settings and place it there. The package name and FirebaseOptions must refer to that same app/project. FlutterFire also generates project metadata in firebase.json.

For future iOS setup, rerun configuration with `--platforms=android,ios` and obtain `ios/Runner/GoogleService-Info.plist` from your registered iOS app if necessary. This does not verify an iOS build or push delivery. Follow the official [Flutter setup](https://firebase.google.com/docs/flutter/setup) and [FCM client setup](https://firebase.google.com/docs/cloud-messaging/flutter/client), including Apple capabilities/APNs prerequisites before iOS testing.

## FCM and server credentials

Use a compatible Android device/emulator with Google Play services, configure Cloud Messaging in your own project, and grant notification permission when requested. Firebase Admin on the laptop must belong to the same Firebase project as your phone configuration. Never put Admin JSON in Flutter assets or this repository.

Create/download your own Admin service-account credential through the Firebase console, keep it in a private folder **outside** `~/VisionGuard`, restrict access, and pass its path in your local shell:

```bash
cd ~/VisionGuard
env VISIONGUARD_HOST=0.0.0.0 VISIONGUARD_FIREBASE_CREDENTIALS="$HOME/VisionGuard_Secrets/firebase-admin.json" .venv/bin/python app.py
```

The example is generic and does not supply a key. Do not copy the project owner's credential or use their project. Do not commit shell history, credential files, pairing registration or FCM tokens. Firebase client identifiers are not Admin secrets, but this public release intentionally avoids unnecessary project identifiers anyway.

## Build and pairing

```bash
cd ~/VisionGuard/mobile_app
flutter analyze
flutter test
flutter build apk --debug
flutter devices
flutter run -d <android-device-id>
```

Phone and laptop must share a trusted reachable network. Open Settings -> Mobile App Connection on the **laptop's localhost dashboard**, generate a temporary invitation with your laptop address and pair by QR or manual code. Emulator host alias is documented in the root README. Do not wipe an existing emulator or registration to follow these new-checkout instructions.

## Keep personal configuration out of publication

The three generated native/metadata files are ignored. The compile-valid Dart stub is tracked because analysis/tests must work without a real Firebase project. FlutterFire overwrites that file locally: review `git diff -- mobile_app/lib/firebase_options.dart` and restore the safe stub before redistributing a sanitized source copy. Never blindly stage generated personal configuration. Runtime push is unavailable until real local setup is completed.

No Firebase CLI login, project creation, app registration or actual push was performed as part of public-copy verification.
