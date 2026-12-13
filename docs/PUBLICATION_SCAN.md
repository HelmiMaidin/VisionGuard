# Publication scan - final AGPL/template candidate

Updated 13 December 2026. Scope: all final public text/source/configuration and Git candidates, PDF extracted text, approved PNG metadata, forbidden artifact names and removed real Firebase identifier values. No secret values are printed in this report.

## Result

No live Firebase Admin credential, private key, password, bearer registration, FCM registration, pairing credential/code/hash database, private evidence, personal video, academic document, signing material, local database, private owner path or runtime/build output remains in the public payload. The original working project remains untouched.

Real Firebase project-specific configuration has been removed. Three safe .example files and a compile-valid throwing Dart stub replace it. Real project IDs, sender number, Firebase app IDs, API keys and bucket identifiers were checked for absence without exposing their values. Required generic Android package/iOS bundle IDs remain source identifiers, not credentials or real Firebase project registrations.

## Final pre-push review

The 237 manifest paths were reread and scanned before staging. The staged index is checked against that exact inventory and file hashes before commit. Final source tests used external temporary dependencies and official model fixtures without accessing the private working project. Generated verification output was removed physically. This scan reports categories/paths only and does not disclose any matched values.

## Interpretation

| Category | Disposition |
| --- | --- |
| Private key / Admin account objects | No actual material; package/configuration names and security documentation are expected |
| Bearer/password/credential/token words | Authentication/schema code, license prose and synthetic/mocked tests; no live values |
| Pairing / FCM registrations | Only implementation names and synthetic tests; no runtime registration store |
| Actual removed Firebase identifiers | Zero occurrences in final payload, including extracted PDF text |
| Client configuration | Non-operational examples and stub; generate your own files locally |
| Private paths/runtime files | No owner-specific absolute path; only relative cache names and generic setup placeholders |
| Network information in documentation | Standard loopback, all-interface bind, Android emulator host alias and public DNS workaround only; no owner's LAN/home address |
| Evidence/video/academic files | No private content; three expressly approved UI screenshots and source icons only |
| PNG metadata | Standard sRGB color information only; no personal/location text metadata |
| Build output/signing/database files | Absent physically, not merely ignored |
| Git objects/staging/remotes | No commit or staged files; no remote or pushed data |

Generic fixture IPs in tests, the placeholder pairing-address input, the Android host alias and public DNS addresses are not observations of the owner's network. Source API field names, test credentials and example placeholders are not real credentials. The complete GNU license and upstream notices remain intact even when they contain security-related words.

The native/metadata Firebase generated files are ignored. The tracked Dart stub is intentionally safe; FlutterFire overwrites it locally, so its diff must be reviewed/restored before republishing a sanitized copy. No .firebaserc or secret environment file is bundled. Gitignore covers APNs/signing material as well as Android keys.

This is a focused source/privacy review, not an absolute guarantee against every possible secret pattern or a production security certification. Review any newly added material before staging or publication.

## Path/category reference inventory

Expected functional, synthetic-test, placeholder or notice references; no live values.

| File | Categories |
| --- | --- |
| `.gitignore` | admin-or-key-reference, relative-runtime-reference |
| `LICENSE` | auth/password-reference |
| `PUBLICATION_MANIFEST.md` | admin-or-key-reference, auth/password-reference, pairing/hash-reference |
| `README.md` | admin-or-key-reference, auth/password-reference, pairing/hash-reference |
| `THIRD_PARTY_NOTICES.md` | admin-or-key-reference, auth/password-reference |
| `docs/ARCHITECTURE_AND_SECURITY.md` | auth/password-reference |
| `docs/PUBLICATION_SCAN.md` | admin-or-key-reference, auth/password-reference, pairing/hash-reference |
| `docs/VERIFICATION.md` | auth/password-reference |
| `docs/VisionGuard_Publication_Preparation_Report.md` | admin-or-key-reference, auth/password-reference, push-token-reference |
| `docs/VisionGuard_Publication_Preparation_Report.pdf` | admin-or-key-reference, auth/password-reference |
| `docs/licenses/numpy.txt` | auth/password-reference, relative-runtime-reference |
| `docs/licenses/ultralytics.txt` | auth/password-reference |
| `mobile_api.py` | auth/password-reference, pairing/hash-reference, push-token-reference |
| `mobile_app/FIREBASE_SETUP.md` | admin-or-key-reference, auth/password-reference, push-token-reference |
| `mobile_app/lib/models/incident.dart` | auth/password-reference |
| `mobile_app/lib/models/paired_device.dart` | auth/password-reference |
| `mobile_app/lib/screens/connection_screen.dart` | auth/password-reference, pairing/hash-reference |
| `mobile_app/lib/screens/pairing_screen.dart` | auth/password-reference, pairing/hash-reference |
| `mobile_app/lib/services/api_service.dart` | auth/password-reference, pairing/hash-reference, push-token-reference |
| `mobile_app/lib/services/push_notifications.dart` | auth/password-reference, push-token-reference |
| `mobile_app/pubspec.yaml` | auth/password-reference |
| `mobile_app/test/paired_device_test.dart` | auth/password-reference |
| `mobile_app/test/push_notifications_test.dart` | auth/password-reference |
| `mobile_app/test/qr_pairing_test.dart` | auth/password-reference, pairing/hash-reference |
| `mobile_app/test/status_incidents_test.dart` | auth/password-reference |
| `mobile_incidents.py` | auth/password-reference |
| `mobile_pairing.py` | auth/password-reference, pairing/hash-reference |
| `mobile_qr.py` | auth/password-reference, pairing/hash-reference |
| `push_notification_service.py` | auth/password-reference, push-token-reference |
| `requirements.txt` | admin-or-key-reference |
| `screenshots/README.md` | auth/password-reference, pairing/hash-reference |
| `static/css/mobile_pairing.css` | pairing/hash-reference |
| `static/js/mobile_pairing.js` | pairing/hash-reference |
| `templates/mobile_pairing.html` | pairing/hash-reference |
| `tests/test_evidence_enhancement.py` | auth/password-reference, pairing/hash-reference |
| `tests/test_mobile_incidents.py` | auth/password-reference, pairing/hash-reference |
| `tests/test_mobile_pairing.py` | auth/password-reference, pairing/hash-reference |
| `tests/test_mobile_qr.py` | auth/password-reference, pairing/hash-reference |
| `tests/test_mobile_settings.py` | auth/password-reference, push-token-reference |
| `tests/test_push_notifications.py` | auth/password-reference, pairing/hash-reference, push-token-reference |
| `tools/test_push_notification.py` | auth/password-reference |
| `yolo_detector.py` | relative-runtime-reference |
