# VisionGuard publication manifest - AGPL / Firebase template candidate

Updated 13 December 2026. Intended GitHub account/location: HelmiMaidin/VisionGuard. This is the reviewed source inventory for the owner-authorized initial academic Final Year Project release. VisionGuard-specific work is GNU AGPL-3.0-only; third-party terms remain intact. Mobile Step 6 remains ON HOLD.

## Exact source scope and preservation

The original working project is untouched. Of the 198 initially selected application/config/test files, 194 remain byte-identical in this copy. The four Firebase configuration inputs were replaced: three real native/metadata files removed and replaced with .example documents; the Dart file is now a non-operational public stub. No other application architecture or processing logic changed.

LICENSE contains the complete official GNU AGPL version 3 text, 34,523 bytes, identical to the downloaded official document. Existing upstream copyright/license reference texts are preserved. The root license does not relicense dependencies/models/native SDKs. README and notices document AGPL scope and generic fresh setup.

## Verification after sanitization

- Complete backend suite: 245 passed; JavaScript: eight test files passed.
- Flutter analyze: no issues; Flutter tests: 53 passed with the public stub.
- Android debug build attempted: blocked as expected by missing google-services.json at processDebugGoogleServices. Users must generate own Firebase configuration before building. No real owner config was restored, and no Google Services plugin bypass was added.
- Disposable database/snapshots, mocked push/camera, temporary read-only non-private model fixture reference; no original database, phone credential, real incident, camera, emulator or FCM delivery used.
- Generated output and temporary model reference removed physically after tests. No APK/build/cache/local SDK path retained.
- Final privacy scan: no actual secrets, removed Firebase values, private network information or personal runtime material in source/PDF. Three approved UI images unchanged.

## Pre-publication Git review

The owner authorized publication to HelmiMaidin/VisionGuard on main. Before the initial commit, the exact payload is compared with this manifest and the staged file list, with private/generated files excluded physically. This document records the reviewed source inventory, not a promise that the later published repository has no commits or remote. See repository history for the actual publication commit. Local .git administration is excluded from this source count/list.

## Intentionally excluded

Server Admin credentials and any external Secrets directory; real Firebase development-project client configuration; private keys/signing/APNs/provisioning material; live database/journals/backups; pairing hashes/credentials/codes, FCM registrations and device state; private evidence/personal videos/academic documents; historical private PDFs; emulator data; venv/runtime/cache/log/IDE/SDK paths; all APK/AAB/IPA/build outputs; pretrained weights and installed dependencies.

The private Step 2 fixture-copy tool, obsolete HTTP helper and optional debug QR-image harness remain excluded. Normal application QR source/tests remain. The small required Gradle bootstrap wrapper JAR/scripts, platform icons, approved PNGs and this task's sanitized PDF are deliberate non-private source/documentation exceptions, not application build output.

## Firebase public setup

- mobile_app/android/app/google-services.json.example: placeholders only.
- mobile_app/ios/Runner/GoogleService-Info.plist.example: placeholders only.
- mobile_app/firebase.json.example: placeholders only.
- mobile_app/lib/firebase_options.dart: safe throwing configuration stub.
- mobile_app/FIREBASE_SETUP.md: own-project registration, FlutterFire/FCM setup and generated-file handling.

Generated native/metadata client files are ignored. The tracked Dart stub is overwritten locally by FlutterFire and must be reviewed/restored before republishing sanitized source. No real Firebase project identifiers remain. Shared package/bundle IDs in platform source/examples are application identifiers, not private project registrations.

## Files requiring manual publication review

- LICENSE and LICENSE_NOTICE.md: owner-selected AGPL scope/attribution.
- THIRD_PARTY_NOTICES.md and docs/licenses/: dependency notices and downstream obligations.
- README.md and mobile_app/FIREBASE_SETUP.md: clone/setup/build/network guidance.
- The three .example files and mobile_app/lib/firebase_options.dart listed above.
- docs/VERIFICATION.md and docs/PUBLICATION_SCAN.md: results/limits and scan reference inventory.
- docs/VisionGuard_Publication_Preparation_Report.md and .pdf: current 16-section report.
- PUBLICATION_MANIFEST.md and .gitignore: exact payload and exclusion rules.
- screenshots/README.md: records the owner's prior approval of the unchanged three UI screenshots.

Verdict: READY WITH WARNINGS for source publication review. Own-project Firebase generation/build/runtime verification and previously documented platform/binary limits remain. The owner has authorized initial source publication; Pages, APK Releases, backend deployment and Mobile Step 6 remain excluded. No Step 6 work is started.

## Files included - exact proposed tracked list

Payload file count: **237**, excluding local .git metadata.

```text
.gitignore
LICENSE
LICENSE_NOTICE.md
PUBLICATION_MANIFEST.md
README.md
THIRD_PARTY_NOTICES.md
alert_config.py
app.py
behaviour_detector.py
camera_config.py
camera_discovery.py
config/botsort_visionguard.yaml
database.py
detection_utils.py
docs/ARCHITECTURE_AND_SECURITY.md
docs/PUBLICATION_SCAN.md
docs/VERIFICATION.md
docs/VisionGuard_Publication_Preparation_Report.md
docs/VisionGuard_Publication_Preparation_Report.pdf
docs/licenses/Flask.txt
docs/licenses/Flutter.txt
docs/licenses/Gradle.txt
docs/licenses/OpenCV-third-party.txt
docs/licenses/PyTorch.txt
docs/licenses/PyYAML.txt
docs/licenses/README.md
docs/licenses/firebase-admin.txt
docs/licenses/firebase_core-5.2.0.txt
docs/licenses/firebase_messaging-17.1.0.txt
docs/licenses/flutter_lints-6.0.0.txt
docs/licenses/flutter_local_notifications-23.0.4.txt
docs/licenses/flutter_secure_storage-11.2.0.txt
docs/licenses/lap.txt
docs/licenses/mobile_scanner-7.5.0.txt
docs/licenses/numpy.txt
docs/licenses/opencv-python.txt
docs/licenses/qrcode.txt
docs/licenses/shared_preferences-2.5.6.txt
docs/licenses/torchvision.txt
docs/licenses/ultralytics.txt
evidence_enhancement.py
evidence_frames.py
incident_manager.py
loitering_detector.py
low_light.py
mobile_api.py
mobile_app/FIREBASE_SETUP.md
mobile_app/README.md
mobile_app/analysis_options.yaml
mobile_app/android/app/build.gradle.kts
mobile_app/android/app/google-services.json.example
mobile_app/android/app/src/debug/AndroidManifest.xml
mobile_app/android/app/src/main/AndroidManifest.xml
mobile_app/android/app/src/main/kotlin/com/visionguard/visionguard_mobile/MainActivity.kt
mobile_app/android/app/src/main/res/drawable-v21/launch_background.xml
mobile_app/android/app/src/main/res/drawable/launch_background.xml
mobile_app/android/app/src/main/res/mipmap-hdpi/ic_launcher.png
mobile_app/android/app/src/main/res/mipmap-mdpi/ic_launcher.png
mobile_app/android/app/src/main/res/mipmap-xhdpi/ic_launcher.png
mobile_app/android/app/src/main/res/mipmap-xxhdpi/ic_launcher.png
mobile_app/android/app/src/main/res/mipmap-xxxhdpi/ic_launcher.png
mobile_app/android/app/src/main/res/values-night/styles.xml
mobile_app/android/app/src/main/res/values/styles.xml
mobile_app/android/app/src/profile/AndroidManifest.xml
mobile_app/android/build.gradle.kts
mobile_app/android/gradle.properties
mobile_app/android/gradle/wrapper/gradle-wrapper.jar
mobile_app/android/gradle/wrapper/gradle-wrapper.properties
mobile_app/android/gradlew
mobile_app/android/gradlew.bat
mobile_app/android/settings.gradle.kts
mobile_app/firebase.json.example
mobile_app/ios/Flutter/AppFrameworkInfo.plist
mobile_app/ios/Flutter/Debug.xcconfig
mobile_app/ios/Flutter/Release.xcconfig
mobile_app/ios/Runner.xcodeproj/project.pbxproj
mobile_app/ios/Runner.xcodeproj/project.xcworkspace/contents.xcworkspacedata
mobile_app/ios/Runner.xcodeproj/xcshareddata/xcschemes/Runner.xcscheme
mobile_app/ios/Runner.xcworkspace/contents.xcworkspacedata
mobile_app/ios/Runner/AppDelegate.swift
mobile_app/ios/Runner/Assets.xcassets/AppIcon.appiconset/Contents.json
mobile_app/ios/Runner/Assets.xcassets/AppIcon.appiconset/Icon-App-1024x1024@1x.png
mobile_app/ios/Runner/Assets.xcassets/AppIcon.appiconset/Icon-App-20x20@1x.png
mobile_app/ios/Runner/Assets.xcassets/AppIcon.appiconset/Icon-App-20x20@2x.png
mobile_app/ios/Runner/Assets.xcassets/AppIcon.appiconset/Icon-App-20x20@3x.png
mobile_app/ios/Runner/Assets.xcassets/AppIcon.appiconset/Icon-App-29x29@1x.png
mobile_app/ios/Runner/Assets.xcassets/AppIcon.appiconset/Icon-App-29x29@2x.png
mobile_app/ios/Runner/Assets.xcassets/AppIcon.appiconset/Icon-App-29x29@3x.png
mobile_app/ios/Runner/Assets.xcassets/AppIcon.appiconset/Icon-App-40x40@1x.png
mobile_app/ios/Runner/Assets.xcassets/AppIcon.appiconset/Icon-App-40x40@2x.png
mobile_app/ios/Runner/Assets.xcassets/AppIcon.appiconset/Icon-App-40x40@3x.png
mobile_app/ios/Runner/Assets.xcassets/AppIcon.appiconset/Icon-App-60x60@2x.png
mobile_app/ios/Runner/Assets.xcassets/AppIcon.appiconset/Icon-App-60x60@3x.png
mobile_app/ios/Runner/Assets.xcassets/AppIcon.appiconset/Icon-App-76x76@1x.png
mobile_app/ios/Runner/Assets.xcassets/AppIcon.appiconset/Icon-App-76x76@2x.png
mobile_app/ios/Runner/Assets.xcassets/AppIcon.appiconset/Icon-App-83.5x83.5@2x.png
mobile_app/ios/Runner/Assets.xcassets/LaunchImage.imageset/Contents.json
mobile_app/ios/Runner/Assets.xcassets/LaunchImage.imageset/LaunchImage.png
mobile_app/ios/Runner/Assets.xcassets/LaunchImage.imageset/LaunchImage@2x.png
mobile_app/ios/Runner/Assets.xcassets/LaunchImage.imageset/LaunchImage@3x.png
mobile_app/ios/Runner/Assets.xcassets/LaunchImage.imageset/README.md
mobile_app/ios/Runner/Base.lproj/LaunchScreen.storyboard
mobile_app/ios/Runner/Base.lproj/Main.storyboard
mobile_app/ios/Runner/GoogleService-Info.plist.example
mobile_app/ios/Runner/Info-Debug.plist
mobile_app/ios/Runner/Info.plist
mobile_app/ios/Runner/Runner-Bridging-Header.h
mobile_app/ios/Runner/Runner.entitlements
mobile_app/ios/Runner/SceneDelegate.swift
mobile_app/ios/RunnerTests/RunnerTests.swift
mobile_app/lib/firebase_options.dart
mobile_app/lib/main.dart
mobile_app/lib/models/incident.dart
mobile_app/lib/models/paired_device.dart
mobile_app/lib/models/qr_invitation.dart
mobile_app/lib/models/runtime_settings.dart
mobile_app/lib/models/system_status.dart
mobile_app/lib/screens/connection_screen.dart
mobile_app/lib/screens/home_screen.dart
mobile_app/lib/screens/incident_details_screen.dart
mobile_app/lib/screens/incidents_screen.dart
mobile_app/lib/screens/notification_settings.dart
mobile_app/lib/screens/pairing_screen.dart
mobile_app/lib/screens/qr_scanner_screen.dart
mobile_app/lib/screens/settings_screen.dart
mobile_app/lib/services/android_alert_sound.dart
mobile_app/lib/services/api_service.dart
mobile_app/lib/services/push_notifications.dart
mobile_app/lib/services/secure_storage_service.dart
mobile_app/pubspec.lock
mobile_app/pubspec.yaml
mobile_app/test/android_alert_sound_test.dart
mobile_app/test/paired_device_test.dart
mobile_app/test/push_notifications_test.dart
mobile_app/test/qr_pairing_test.dart
mobile_app/test/settings_test.dart
mobile_app/test/status_incidents_test.dart
mobile_app/test/widget_test.dart
mobile_config.py
mobile_incidents.py
mobile_pairing.py
mobile_qr.py
models/README.md
movement_detector.py
performance_config.py
push_notification_service.py
requirements.txt
screenshots/README.md
screenshots/android-alert-channel.png
screenshots/android-notification-settings.png
screenshots/android-test-notification.png
server_startup.py
settings_store.py
snapshot_store.py
static/css/dashboard.css
static/css/error.css
static/css/mobile_pairing.css
static/css/style.css
static/event_snapshots/README.md
static/js/alerts.js
static/js/browser_compat.js
static/js/camera_selection.js
static/js/dashboard.js
static/js/enhancements.js
static/js/evidence.js
static/js/live.js
static/js/mobile_pairing.js
static/js/record_deletion.js
static/js/records.js
static/js/reports.js
static/js/script.js
static/js/settings.js
static/js/ui.js
static/js/zone_editor.js
static/videos/README.md
templates/alerts.html
templates/base.html
templates/components.html
templates/dashboard.html
templates/detections.html
templates/error.html
templates/history.html
templates/icons.html
templates/live.html
templates/mobile_pairing.html
templates/reports.html
templates/settings.html
templates/users.html
tests/test_alerts.py
tests/test_baseline_validation.py
tests/test_botsort_reid.py
tests/test_browser_compat.cjs
tests/test_camera_selection.cjs
tests/test_camera_selection.py
tests/test_camera_workflow.py
tests/test_combined_incidents.py
tests/test_dashboard_data.py
tests/test_database.py
tests/test_detection_cache.py
tests/test_event_snapshots.py
tests/test_evidence.cjs
tests/test_evidence_enhancement.py
tests/test_evidence_frames.py
tests/test_functional_settings.py
tests/test_intrusion.py
tests/test_intrusion_debug.py
tests/test_intrusion_polygon_state.py
tests/test_live_controls.cjs
tests/test_loitering.py
tests/test_master_deletion_clean_evidence.py
tests/test_mobile_incidents.py
tests/test_mobile_pairing.py
tests/test_mobile_qr.py
tests/test_mobile_settings.py
tests/test_movement.py
tests/test_push_notifications.py
tests/test_record_deletion.cjs
tests/test_record_deletion.py
tests/test_records.cjs
tests/test_reports.cjs
tests/test_reports.py
tests/test_server_startup.py
tests/test_tracking_low_light.py
tests/test_tracking_persistence.py
tests/test_usb_camera.py
tests/test_zone_editor.cjs
tests/test_zone_setup.py
tools/benchmark_low_light.py
tools/benchmark_tracking.py
tools/check_camera.py
tools/initialize_mobile_pairing.py
tools/mobile_step5_runtime_fixture.py
tools/run_backend_tests.py
tools/test_push_notification.py
tracker.py
video_source.py
yolo_detector.py
```

## Directories included

```text
config/
docs/
docs/licenses/
mobile_app/
mobile_app/android/
mobile_app/android/app/
mobile_app/android/app/src/
mobile_app/android/app/src/debug/
mobile_app/android/app/src/main/
mobile_app/android/app/src/main/kotlin/
mobile_app/android/app/src/main/kotlin/com/
mobile_app/android/app/src/main/kotlin/com/visionguard/
mobile_app/android/app/src/main/kotlin/com/visionguard/visionguard_mobile/
mobile_app/android/app/src/main/res/
mobile_app/android/app/src/main/res/drawable-v21/
mobile_app/android/app/src/main/res/drawable/
mobile_app/android/app/src/main/res/mipmap-hdpi/
mobile_app/android/app/src/main/res/mipmap-mdpi/
mobile_app/android/app/src/main/res/mipmap-xhdpi/
mobile_app/android/app/src/main/res/mipmap-xxhdpi/
mobile_app/android/app/src/main/res/mipmap-xxxhdpi/
mobile_app/android/app/src/main/res/values-night/
mobile_app/android/app/src/main/res/values/
mobile_app/android/app/src/profile/
mobile_app/android/gradle/
mobile_app/android/gradle/wrapper/
mobile_app/ios/
mobile_app/ios/Flutter/
mobile_app/ios/Runner.xcodeproj/
mobile_app/ios/Runner.xcodeproj/project.xcworkspace/
mobile_app/ios/Runner.xcodeproj/xcshareddata/
mobile_app/ios/Runner.xcodeproj/xcshareddata/xcschemes/
mobile_app/ios/Runner.xcworkspace/
mobile_app/ios/Runner/
mobile_app/ios/Runner/Assets.xcassets/
mobile_app/ios/Runner/Assets.xcassets/AppIcon.appiconset/
mobile_app/ios/Runner/Assets.xcassets/LaunchImage.imageset/
mobile_app/ios/Runner/Base.lproj/
mobile_app/ios/RunnerTests/
mobile_app/lib/
mobile_app/lib/models/
mobile_app/lib/screens/
mobile_app/lib/services/
mobile_app/test/
models/
screenshots/
static/
static/css/
static/event_snapshots/
static/js/
static/videos/
templates/
tests/
tools/
```

## v1.1.0 animated Android UI source additions

Owner-authorized UI-only update. Backend APIs, Firebase architecture, authentication, incident rules and notification services are unchanged. Android prerelease is a debug-signed academic FYP build. Firebase client configuration remains template-only in source; generated build files and APKs are not committed.

- mobile_app/lib/ui/visionguard_motion.dart
- mobile_app/lib/ui/visionguard_theme.dart
- mobile_app/lib/ui/visionguard_widgets.dart
- mobile_app/test/animated_ui_test.dart
- mobile_app/test/mobile_ui_refresh_test.dart
