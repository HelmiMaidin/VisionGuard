# VisionGuard Publication Preparation Report

Updated 13 December 2026 for the owner-selected GNU AGPL-3.0 release and Firebase template setup. Intended GitHub account: HelmiMaidin. No GitHub repository, remote, commit or push was created. Mobile Step 6 remains ON HOLD.

## 1. Publication goal

Prepare the existing sanitized VisionGuard_Public source candidate for the intended GitHub location https://github.com/HelmiMaidin/VisionGuard. The source remains an academic Final Year Project for trusted local-network operation, not production Internet hosting.

This update selects the requested project license, removes real Firebase client project identifiers, supplies generic fresh-checkout setup and reruns verification. The private working project, database, pairing, evidence, emulator state and server Admin credential remain untouched. Publication still requires explicit owner approval.

## 2. Source selection and preservation

The earlier allowlist contained 198 application/config/test/platform files. This update preserves 194 unchanged files and replaces only the four Firebase configuration inputs with non-operational examples/stub. No YOLO, tracker, behaviour, database, security, API, UI or application architecture was changed.

The private originals of all 198 originally selected files still match their recorded source hashes. Third-party copyright/license text files and the three approved screenshots remain unchanged. No environment, runtime state, credential, model weight or personal file is copied into the release.

## 3. Public folder structure

```text
VisionGuard_Public/
  LICENSE / LICENSE_NOTICE.md / THIRD_PARTY_NOTICES.md
  README.md / PUBLICATION_MANIFEST.md / .gitignore
  requirements.txt / root Python modules
  config/ / templates/ / static/css/ / static/js/
  tests/ / tools/ / models/README.md
  mobile_app/lib/ / mobile_app/test/
  mobile_app/android/ / mobile_app/ios/
  mobile_app/FIREBASE_SETUP.md
  docs/ / docs/licenses/ / screenshots/
```

Android/iOS source, Gradle bootstrap wrapper and required assets remain. Local SDK paths, generated registrants, build output and signing material are excluded. Firebase configuration examples retain the normal source layout and explain local generation rather than pretending to be functional credentials.

## 4. Private exclusions

No Admin JSON, private key, real client Firebase configuration, pairing registration/hash, FCM token, temporary invitation, SQLite database/journal, evidence image, personal video, academic Word file, private historical PDF, emulator state or signing key is present.

After this verification, 145 generated files totaling 347,983,738 bytes were removed physically from the public copy. Git administration was preserved. The temporary non-private model reference was removed. No build artifacts are being retained merely because Git would ignore them.

## 5. README and fresh setup

The README uses the full FYP title and intended clone URL for HelmiMaidin/VisionGuard, with generic ~/VisionGuard paths. It documents Python environment/requirements, official YOLO weight download, laptop startup, own-project Firebase setup, Flutter setup and Android build, trusted same-network use, QR/manual pairing and limitations.

The detailed mobile_app/FIREBASE_SETUP.md maps examples/stub to generated local files, explains Android/iOS app registration and FCM prerequisites, keeps Admin credentials outside the project, and warns that the tracked Dart stub is overwritten locally by FlutterFire. No owner-specific absolute setup path is used.

## 6. Secret and privacy scan

The final scan checks credential/key markers, actual removed Firebase identifiers, token/pairing fields, secret/admin file shapes, forbidden databases/evidence/videos/academic files, absolute owner paths, runtime/build output and signing material. Reported findings contain paths/categories only, never secret values.

No actual private material remains. Expected matches are implementation names, synthetic tests, generic placeholders, license prose and documentation. Real Firebase project IDs, Firebase app IDs, API keys, sender number and bucket values are absent, including from PDF text. No Admin credential was copied or opened. Details are recorded in docs/PUBLICATION_SCAN.md.

## 7. Paths, networks and screenshots

Generic ~/VisionGuard and private local credential placeholders replace machine-specific paths. Documentation network addresses are standard localhost/all-interface bind, the Android emulator host alias and public DNS workaround, not the owner's LAN/home network. Test fixture/private-address input examples remain deliberate synthetic source data.

The same three explicitly approved Android UI screenshots remain: app notification preferences, Android channel settings and labelled Test Notification. They contain no camera evidence, pairing credential or network address. PNG metadata contains only standard sRGB color information. No additional screenshot was added or altered.

## 8. GNU AGPL and third-party notices

The owner selected GNU Affero General Public License version 3 only (AGPL-3.0-only) for VisionGuard-specific academic FYP source. LICENSE is the complete official text fetched from https://www.gnu.org/licenses/agpl-3.0.txt: 34,523 bytes, retained verbatim and verified against the downloaded bytes. No project-wide MIT license was guessed.

LICENSE_NOTICE.md explains scope and no warranty. THIRD_PARTY_NOTICES.md retains dependency/model/platform attribution and terms; the project license does not relicense them. Existing upstream notice texts are unchanged. Ultralytics BoT-SORT remains governed by the actual imported distribution, not just the original algorithm repository's license.

Applicable source-availability, attribution/model and native/transitive obligations still apply. Confirm institutional rights and review exact binary/signing/service terms before any APK distribution. The license decision is now made; an unperformed publication approval or binary compliance review is not being claimed complete.

## 9. Current tests and Android build

| Check | Result after Firebase removal |
| --- | --- |
| Complete backend suite | 245 passed, no failures/errors, 5.954 seconds |
| JavaScript | Eight test files passed, no failures |
| Flutter analyze | Clean, no issues, 1.3 seconds |
| Flutter tests | 53 passed with public configuration stub |
| Android debug attempt | Blocked at processDebugGoogleServices: own google-services.json required; exit 1, Gradle 12.9 seconds |
| Source fidelity | 194 unchanged app/config/test files; original private source unchanged |

Tests used disposable storage/mocked push/camera; real-model fixtures borrowed non-private pretrained weights read only and removed the reference afterward. No real incident, pairing credential, camera, server, emulator or push was used. No fresh clean-machine dependency install is claimed.

The missing-Firebase Android result is intentional and documented. No real development configuration was restored, placeholder renamed to bypass the check, plugin disabled or application architecture changed. A user must generate their own Firebase files before building. Earlier successful configured builds are historical, not this checkout's current result.

## 10. Firebase template approach

| Public file | Local generated counterpart |
| --- | --- |
| android/app/google-services.json.example | android/app/google-services.json |
| ios/Runner/GoogleService-Info.plist.example | ios/Runner/GoogleService-Info.plist |
| firebase.json.example | firebase.json |
| lib/firebase_options.dart | FlutterFire-generated options replace safe throwing stub locally |

These paths are relative to mobile_app. Examples document shape only and cannot connect to a project. The three generated native/metadata files are ignored. The stub remains tracked so analysis/tests work without identifiers; users must inspect its generated diff and restore the safe stub before republishing sanitized source.

Register Android and optional later iOS apps in your own Firebase project, generate FlutterFire configuration, configure FCM and use a matching Admin credential outside the repository. Shared package/bundle IDs are source identifiers, not retained Firebase project registrations. No Firebase account operation was performed by this update.

## 11. Git preview and exact inventory

The existing local main branch remains without commits, staged files or remotes. No GitHub repository was created and no push occurred. PUBLICATION_MANIFEST.md lists the exact payload/candidate paths and excluded categories; actual files are compared with Git candidates.

Required source/config examples, lockfile, Gradle bootstrap and LICENSE are included. Real generated Firebase files, SDK/cache/build directories, keys/databases/evidence and private documents are absent physically. Ignore probes verify protection for generated Firebase files and signing material. The original project Git state remains unchanged.

## 12. Known limitations

Trusted-LAN academic prototype only; no production Internet deployment or hardening claim. YOLO can be wrong and temporary track IDs can change; rule-based movement uses processed-image speed, not physical intent. Low-light cannot recover complete darkness. Enhanced Evidence remains a derivative aid and original pixels remain authoritative.

This public checkout has no working Firebase subscription until a user completes own-project setup. Physical optical QR, sound/vibration and iOS runtime/APNs/scanner/signing remain unverified. Mobile Step 6 is ON HOLD. Mobile live feed/remote camera controls and report export are not included; User Management remains a demonstration.

## 13. Remaining manual review and publication checklist

Review LICENSE, LICENSE_NOTICE.md, THIRD_PARTY_NOTICES.md, README.md, mobile_app/FIREBASE_SETUP.md, the three examples and safe Dart stub, docs/VERIFICATION.md, docs/PUBLICATION_SCAN.md, this report and PUBLICATION_MANIFEST.md. Confirm intended attribution and academic rights requirements.

Before a later commit, compare the exact staged list with the manifest and scan again after any edits. Never stage local generated Firebase options over the public stub, private data or keys. Obtain explicit owner approval before a GitHub repository, remote, commit or push. None is performed here.

## 14. GitHub Pages recommendation

A later separately approved Pages site can host a static overview, architecture and approved screenshots/source links. Pages cannot run the Flask/OpenCV/YOLO camera server, SQLite or Firebase Admin. Do not publish private evidence/credentials or expose the laptop server to make a static site appear live.

No Pages site or deployment was configured by this update.

## 15. GitHub Release and APK recommendation

Keep APKs out of source control. Generate your own Firebase configuration, verify a configured build and runtime delivery, configure release signing and review exact native/transitive/model notices before an approved APK release. Include checksum, source reference and honest platform/setup limitations.

No APK, server key or signing file is included. No Release was created. Debug transport and signing choices are not production certification. iOS work remains on hold.

## 16. Final verdict

READY WITH WARNINGS for owner review as an AGPL-3.0-only source publication candidate. Real Firebase identifiers are removed; source-only tests and Flutter analysis pass. Android building requires the documented own-project Firebase generation step and the unconfigured build attempt stops honestly at that requirement.

There is no remaining undecided root-license or real-client-identifier publication gate. Existing platform/runtime and binary-release limitations remain documented. Nothing is staged, committed, remotely configured, uploaded or pushed. Wait for explicit publication approval; do not begin Mobile Step 6.
