# Public source verification

## Final pre-push verification - 13 December 2026

The owner authorized publication of the sanitized source to HelmiMaidin/VisionGuard. All established source-only checks were rerun before the initial commit:

| Check | Final pre-push result |
| --- | --- |
| Complete backend suite | 245 passed, zero failures/errors, 11.120 seconds |
| JavaScript suite | Eight test files passed, zero failures |
| Flutter analyze | No issues found, 1.4 seconds |
| Flutter tests | 53 passed |
| Android | Own-project Firebase generation remains required; real configuration was not restored and no APK was generated |
| Private project | Not accessed or modified for this verification |

Backend dependencies were installed into an external temporary environment, with available system packages used read only. Public source imported from this checkout; storage was disposable and camera/push were mocked. Real-model fixtures used freshly downloaded official pretrained weights in temporary storage. No existing private project environment, model, database or pairing was used. The temporary model reference and generated source-test output were removed before staging.

The final dependency resolution included Ultralytics 8.4.236, torch 2.15.0, NumPy 2.5.5 and system OpenCV 4.11.0.86, within the existing requirement ranges. No application architecture was changed. The older package/license reference inventory below describes the earlier preparation baseline; dependency packages/weights are not bundled.

The complete official AGPL license and public Firebase templates/stub were checked. The exact 237-file manifest was compared with the payload and staged index, with a repeated value-suppressed privacy scan. No real Firebase identifiers, Admin key, private runtime data, generated build output or personal files are intended for publication. GitHub publication and remote verification are a separate final operation after this pre-push record.

## Earlier preparation record - historical

Updated 13 December 2026. These checks were rerun from VisionGuard_Public **after** the license/configuration changes. No private development Firebase files were restored.

| Check | Current result |
| --- | --- |
| Complete backend suite | 245 passed, zero failures/errors, 5.954 seconds |
| JavaScript suite | Eight test files passed, zero failures |
| Flutter analyze | No issues found, 1.3 seconds |
| Flutter tests | 53 passed, with the safe Firebase Dart stub |
| Android debug build | Attempted; blocked at :app:processDebugGoogleServices because google-services.json is intentionally absent; exit 1, Gradle 12.9 seconds |
| License | Complete official GNU AGPL-3.0 text; 34,523 bytes, identical to GNU download |
| Original source | All 198 originally selected files unchanged in private project |
| Public application fidelity | 194 copied application/config/test files unchanged; only four Firebase configuration inputs replaced/removed |
| Firebase identifiers | Removed; placeholders/stub only; no real key, project ID, sender number, Firebase app ID or bucket retained |
| Git | Local main branch; untracked source only; nothing staged/committed; no remote/push |

## What the build result means

The Android build configuration is unchanged and requires its normal Google Services client file. Public users must create their own Firebase project/app, generate FlutterFire options and download their own google-services.json before building. The setup guide documents this. The example JSON is deliberately non-operational. No plugin was bypassed, no fake working configuration was used and the owner's real development configuration was not restored.

A prior candidate built successfully when it still included real client configuration. That earlier result is historical only; it is **not** the build result of this sanitized template checkout. No APK is shipped. A fresh configured build and live FCM acceptance must be done using the new user's project. Release signing/iOS runtime remain unverified.

## Isolation and cleanup

The existing Python environment supplied dependencies, while tests imported this public source and redirected database/snapshots to temporary storage. Real-model integration fixtures temporarily referenced a non-private pretrained model read only, then removed the reference. No live database, phone credential, webcam, emulator, real incident or FCM send was used. A fresh checkout must download official model weights before the full backend suite.

Flutter used its existing dependency lockfile and cached packages; no dependency upgrade or installation into the public payload was retained. Twelve newer incompatible package versions were informational, not analyzer failures. This task did not test a fresh clean-machine Python dependency installation.

After verification, 145 generated files (347,983,738 bytes) were physically removed from the public copy. Generated SDK paths, registrants, caches and build outputs are excluded. Run flutter pub get before rebuilding. Required source assets and Gradle bootstrap tooling remain.

## Platform/runtime boundaries

No new physical camera/QR/push/audio acceptance was performed. Existing Android milestones 1-5 are implementation history, not fresh template-checkout runtime acceptance. Physical optical QR scanning and physical sound/vibration are unverified. iOS runtime/APNs/signing/scanner and Mobile Step 6 remain ON HOLD. No application architecture or security boundary was changed.
