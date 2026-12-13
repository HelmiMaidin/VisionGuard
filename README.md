# VisionGuard: A Web-Based Real-Time Surveillance System for Behaviour Monitoring and Intelligent Alerting

VisionGuard is a Final Year Project (FYP) academic prototype. A laptop processes a local camera feed, detects and tracks people/vehicles, applies configurable behaviour rules, and saves real incidents and evidence in SQLite. A securely paired Android companion provides incident access, notifications and remote settings.

**Academic AGPL-3.0 release, not a production service.** VisionGuard-specific source is released under the [GNU AGPL version 3 only](LICENSE); dependencies retain their own licenses and notices. This source-only copy contains no surveillance records, pairing registration, server credentials, real Firebase project configuration, model weights or prebuilt application. Mobile Step 6 (iOS verification) remains **ON HOLD**.

## Features

- **Detection and tracking:** pretrained YOLOv8n with persistent Ultralytics BoT-SORT and native appearance features; person, car, motorcycle, bus and truck only. IDs are temporary tracks, not permanent identity recognition.
- **Restricted zones:** draw/save a zone on Live View before explicitly starting monitoring. Normalized coordinates scale to the current OpenCV processing frame.
- **Intrusion:** tracked person's bottom-centre point enters the restricted polygon. Exit resets entry state; continuous occupancy does not create an alert every frame.
- **Loitering:** tracked occupancy exceeds the configured dwell threshold, with short tracking-loss tolerance.
- **Unusual movement:** processed-image speed exceeds the configured threshold for consecutive observations. This is a rule-based indicator, not physical speed or intent recognition.
- **Combined incidents:** behaviours for the same track, stream session and camera combine within a fixed 10-second incident window; different tracks remain separate.
- **Low-light enhancement:** Auto/On/Off, brightness thresholds with hysteresis, lightweight gamma/CLAHE processing before YOLO. A normal camera cannot see in complete darkness.
- **Original + Enhanced Evidence:** a five-frame buffer prefers a sharp valid full-camera-resolution subject frame. Original JPEGs remain authoritative; optional clearly labelled OpenCV enhancement copies assist viewing and do not reconstruct missing detail.
- **Web dashboard:** SQLite-backed statistics, detections, Alerts, Event History, Reports and persistent Settings; Dark/Light themes, glass-style components and animations. User Management is a demonstration; report export is not implemented.

## Android mobile milestones

1. Secure manual pairing, credential storage and disconnect.
2. Authenticated status, incidents, evidence and explicit review.
3. Firebase Cloud Messaging (FCM), incident notification opening and preferences.
4. Shared, validated remote runtime settings.
5. Temporary single-use QR pairing, scanner permission and manual fallback.

Android custom alert sound opens Android's settings for the active sound-enabled notification channel. The selected audio stays on the phone. Sound Off uses a separate silent channel; volume, notification permission and Do Not Disturb remain authoritative. No mobile live feed or remote camera/monitoring controls are included.

## Architecture

```mermaid
flowchart TD
    C[Selected camera] --> O[OpenCV capture]
    O --> L[Automatic low-light processing]
    L --> Y[Pretrained YOLOv8n]
    Y --> T[Persistent BoT-SORT]
    T --> B[Explicit zone and behaviour rules]
    B --> I[Combined master incident]
    I --> D[(SQLite)]
    I --> E[Original and optional enhanced evidence]
    D --> F[Flask web dashboard]
    D --> A[Authenticated mobile API]
    E --> A
    I --> P[Firebase Admin / FCM]
    P --> M[Paired Flutter Android app]
    A --> M
```

The Flask admin/dashboard stays laptop-only. Only the explicit mobile endpoint allowlist is LAN-accessible, with paired bearer authentication on protected endpoints. See [architecture and security](docs/ARCHITECTURE_AND_SECURITY.md).

## Technology stack

| Layer | Technology |
| --- | --- |
| Backend | Python, Flask, SQLite |
| Vision | OpenCV, NumPy, Ultralytics YOLOv8n, BoT-SORT |
| Frontend | HTML, CSS, JavaScript |
| Mobile | Flutter/Dart, Android native settings bridge |
| Notifications | Firebase Admin Python, Firebase Messaging, local notifications |
| Pairing | Short-lived QR/manual codes, OS-backed secure storage |
| Verification | Python unittest, Node test runner, Flutter tests/analyzer |

## Screenshots

Only owner-approved UI screenshots are included. They contain no camera evidence, pairing codes or network address.

| Notification preferences | Android alert channel | Safe test notification |
| --- | --- | --- |
| ![Notification controls](screenshots/android-notification-settings.png) | ![System sound channel](screenshots/android-alert-channel.png) | ![Labelled test delivery](screenshots/android-test-notification.png) |

The test notification is explicitly labelled and is not a surveillance incident. Additional screenshots need privacy review; see [the screenshot checklist](screenshots/README.md).

## Backend setup - new checkout only

Clone the public source and configure a fresh installation as follows.

Validated development baseline: Python 3.13.4, Flutter 3.47.9 / Dart 3.13.7, Android debug. Dependency ranges are in `requirements.txt`; exact versions used for this verification are recorded in [third-party notices](THIRD_PARTY_NOTICES.md). Other versions are not promised equivalent.

```bash
git clone https://github.com/HelmiMaidin/VisionGuard.git ~/VisionGuard
cd ~/VisionGuard
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Review Ultralytics/model terms, then download official pretrained `yolov8n.pt` into `models/`:

```bash
.venv/bin/python -c "from yolo_detector import ROOT; from ultralytics import YOLO; YOLO(str(ROOT / 'models' / 'yolov8n.pt'), task='detect')"
```

The weights are intentionally omitted. No training is required. For Windows, use `.venv\Scripts\python.exe` in place of `.venv/bin/python`.

```bash
.venv/bin/python app.py
```

Open `http://127.0.0.1:5050` on the laptop. Run one server only. The application creates its own new local storage on first use. No real working-project data is bundled. Camera and monitoring remain stopped until the user starts them.

Live View flow: list/select the intended camera -> Start Camera -> Set Restricted Zone -> draw -> Save Zone -> Start Monitoring. Stop before changing camera. Device indices do not reliably identify USB versus built-in cameras. macOS may require Camera permission for the application running Python. Zones are temporary; configure again after restarting/changing camera.

## Firebase and trusted-LAN mobile setup

Create your own Firebase project and Android Firebase app. The real development-project configuration is deliberately omitted. Public `.example` files show native/metadata file shapes; `lib/firebase_options.dart` is a compile-valid stub that reports missing setup. It cannot connect to an existing project. See [the complete Firebase setup guide](mobile_app/FIREBASE_SETUP.md).

Install the [Firebase CLI](https://firebase.google.com/docs/cli), then run under your own account:

```bash
firebase login
dart pub global activate flutterfire_cli
cd ~/VisionGuard/mobile_app
flutter pub get
flutterfire configure --project=YOUR_FIREBASE_PROJECT_ID --platforms=android --out=lib/firebase_options.dart
```

Use the source Android package ID `com.visionguard.visionguard_mobile`, or change it consistently before registration. Confirm `android/app/google-services.json` and the locally generated Dart options belong to your own project; download the Android file from Firebase console if needed. Do not rename the placeholder example and expect it to work. FlutterFire creates `firebase.json` metadata. For later iOS configuration, register the source bundle ID `com.visionguard.visionguardMobile`, rerun with `--platforms=android,ios`, and obtain `ios/Runner/GoogleService-Info.plist`. iOS runtime/APNs/signing remain unverified/on hold.

The native/metadata generated files are ignored. FlutterFire overwrites the tracked Dart stub locally; inspect that diff and restore the safe stub before republishing a sanitized copy. No owner Firebase identifiers are supplied or required. No package upgrade is needed; the Firebase plugins are already in pubspec.yaml.

For FCM use your own Cloud Messaging project and an Android device/emulator with Google Play services. Keep your own matching Firebase Admin JSON **outside** the repository, for example in a private sibling folder; never bundle it in the app:

```bash
cd ~/VisionGuard
env VISIONGUARD_HOST=0.0.0.0 VISIONGUARD_FIREBASE_CREDENTIALS="$HOME/VisionGuard_Secrets/firebase-admin.json" .venv/bin/python app.py
```

For a new database only, initialize pairing before use:

```bash
cd ~/VisionGuard
.venv/bin/python tools/initialize_mobile_pairing.py
cd mobile_app
flutter devices
flutter run -d <android-device-id>
```

Phone and laptop must share a trusted reachable local network. Open the laptop dashboard at `http://127.0.0.1:5050`, then Settings -> Mobile App Connection. Generate a short-lived invitation using **your own** laptop LAN address; scan the QR or enter the manual code. Permanent registration stays in secure storage. This copy has no My Phone registration and does not alter the private installation. Physical optical QR verification remains pending.

Android emulator uses the standard host alias `http://10.0.2.2:5050`; this is a generic emulator address, not the owner's network. Normal web/admin pages remain laptop-only. Debug HTTP is for trusted local testing; release builds require HTTPS. Do not expose port 5050 to the Internet or disable route/Host/Origin protections.

For an existing `Pixel_4a` AVD, use `flutter emulators --launch Pixel_4a`. If emulator DNS prevents Firebase connectivity on macOS:

```bash
"$HOME/Library/Android/sdk/emulator/emulator" -avd Pixel_4a -dns-server 8.8.8.8,1.1.1.1 -no-snapshot-load
```

Do not wipe emulator storage. Android's sound choice belongs to the current sound-enabled vibration channel and remains subject to system settings.

## Testing

Download the local weights before running the complete backend suite. Use the disposable runner; do not run broad discovery against an imported live application:

```bash
.venv/bin/python tools/run_backend_tests.py
node --test tests/*.cjs
cd mobile_app
flutter analyze
flutter test
flutter build apk --debug
```

The analyzer and unit/widget tests can run with the public Firebase stub. **Android builds require your own generated Firebase files first.** The public-copy build attempt without them is expected to stop at Google Services configuration; real owner configuration is never restored to bypass this. See [public-copy verification](docs/VERIFICATION.md) for actual results and limits. Automated tests use temporary records and mocked camera access; real-model fixture inference uses the installed Ultralytics sample image, not a personal video. Manual camera, push and pairing tools are user-invoked only. They are not part of automatic test execution.

## Android APK / distribution

No APK is included here. A successful debug build is not a production release. Release signing currently needs owner configuration; do not distribute debug signing keys. After source/license-obligation, security and notification checks, put an explicitly approved APK and checksum in a GitHub Release rather than source control. Never put the server Admin credential in an APK. Recheck exact native/transitive license notices before binary distribution.

## Security and limitations

This is an academic trusted-LAN prototype, not production hardened. No Internet deployment or security certification is claimed. Detection can be wrong; track IDs can change after occlusion/absence; behaviour thresholds depend on view, lighting and frame rate. Enhanced evidence is a derivative viewing aid, not a substitute for original pixels.

Android runtime/push acceptance was completed in prior development; this release preparation reruns isolated automated tests/build only. Physical optical QR scanning and physical sound/vibration confirmation remain unverified. iOS runtime, APNs, signing and scanner checks remain unverified; Mobile Step 6 is ON HOLD. No real camera or notification is activated by publication tests.

Privacy: obtain consent and comply with applicable institutional/local rules before monitoring people. Keep databases, evidence, tokens, backups, signing material and server keys private. See [publication manifest](PUBLICATION_MANIFEST.md) and [AGPL license notice](LICENSE_NOTICE.md).

## Author

Developed by [HelmiMaidin](https://github.com/HelmiMaidin) as an academic Final Year Project. VisionGuard-specific source is released under GNU AGPL-3.0-only; third-party work retains its own terms. Student ID, personal contact information, private academic documents and home/network details are intentionally omitted. Confirm institutional ownership/attribution requirements before publication.
