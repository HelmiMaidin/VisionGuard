# Third-party notices and publication review

Review date: 13 December 2026. VisionGuard is an academic Final Year Project released under GNU AGPL-3.0-only; see LICENSE. This inventory is not legal advice or a claim that the root license relicenses third-party work. Exact upstream license texts from the installed distributions are in [docs/licenses/](docs/licenses/). Retain upstream copyright/attribution; do not replace dependency licenses with a root project label.

## Direct backend dependencies and important vision dependencies

| Component | Verified installed version | License considerations / primary source |
| --- | --- | --- |
| Ultralytics / YOLOv8n | 8.4.223 | AGPL-3.0 distribution; alternative Enterprise terms require an agreement. [License](https://github.com/ultralytics/ultralytics/blob/main/LICENSE), [vendor licensing](https://www.ultralytics.com/license). Pretrained weights are not bundled. |
| Ultralytics BoT-SORT implementation | Imported from Ultralytics 8.4.223 | [Actual implementation](https://github.com/ultralytics/ultralytics/blob/main/ultralytics/trackers/bot_sort.py) is in the Ultralytics distribution. Original [BoT-SORT](https://github.com/NirAharon/BoT-SORT/blob/main/LICENSE) is MIT; that does not supersede the imported distribution's terms. The project YAML stores application settings. |
| PyTorch / torch | 2.15.0 | Main project BSD-style notices plus many bundled third-party licenses. Installed metadata reports a composite SPDX expression including Apache-2.0, LLVM exception, BSD-2/3-Clause, BSL-1.0, ISC, MIT and Zlib. [Upstream license](https://github.com/pytorch/pytorch/blob/main/LICENSE). Do not describe a wheel/APK dependency bundle as one simple BSD license. |
| torchvision | 0.29.2 | BSD-style distribution with separate dependencies. [License](https://github.com/pytorch/vision/blob/main/LICENSE). |
| OpenCV core | via opencv-python 4.14.0.94 | Current OpenCV core Apache-2.0; [core license](https://github.com/opencv/opencv/blob/4.x/LICENSE). Bundled codec/native third-party notices require separate review. |
| opencv-python packaging | 4.14.0.94 | Wrapper/build project MIT; [packaging license](https://github.com/opencv/opencv-python/blob/4.x/LICENSE.txt). This is distinct from OpenCV core and bundled components. |
| Flask | 3.1.3 | BSD-3-Clause; [license](https://github.com/pallets/flask/blob/main/LICENSE.txt). |
| NumPy | 2.5.5 | BSD-3-Clause core; installed metadata also lists 0BSD, MIT, Zlib and CC0-1.0 components. [License](https://github.com/numpy/numpy/blob/main/LICENSE.txt). |
| lap | 0.5.14 | BSD-2-Clause per installed license; [source](https://github.com/gatagat/lap). |
| PyYAML | 6.0.4 | MIT; [license](https://github.com/yaml/pyyaml/blob/main/LICENSE). |
| Firebase Admin Python | 7.8.0 | Apache-2.0; [license](https://github.com/firebase/firebase-admin-python/blob/master/LICENSE). SDK license does not replace Firebase service terms. No Admin JSON is included. |
| qrcode | 8.2 (pinned) | BSD-style primary license plus retained MIT attribution for inherited QR implementation; [complete upstream text](https://github.com/lincolnloop/python-qrcode/blob/main/LICENSE). |

`requirements.txt` uses the existing ranges; this list records the environment actually used, not a new Python lockfile. A future installation may resolve different versions. Native/wheel transitive licenses must be rechecked for the exact versions distributed.

## Direct mobile dependencies

| Component | Version used | License / primary source |
| --- | --- | --- |
| Flutter SDK / flutter_test | 3.47.9 | BSD-3-Clause framework; [license](https://github.com/flutter/flutter/blob/master/LICENSE). Engine, Dart and bundled third-party assets have their own notices. |
| Dart SDK | 3.13.7 | BSD-style SDK plus third-party notices; [license](https://github.com/dart-lang/sdk/blob/main/LICENSE). |
| firebase_core | 5.2.0 | BSD-3-Clause FlutterFire plugin; [repository license](https://github.com/firebase/flutterfire/blob/main/LICENSE). |
| firebase_messaging | 17.1.0 | BSD-3-Clause FlutterFire plugin; underlying Android/iOS SDK and service terms are separate. |
| flutter_local_notifications | 23.0.4 | BSD-3-Clause; [source/license](https://github.com/MaikuB/flutter_local_notifications/blob/master/flutter_local_notifications/LICENSE). |
| flutter_secure_storage | 11.2.0 | BSD-3-Clause; [source/license](https://github.com/juliansteenbakker/flutter_secure_storage/blob/develop/flutter_secure_storage/LICENSE). |
| shared_preferences | 2.5.6 | BSD-3-Clause; [license](https://github.com/flutter/packages/blob/main/packages/shared_preferences/shared_preferences/LICENSE). |
| mobile_scanner | 7.5.0 (pinned) | BSD-3-Clause plugin; [license](https://github.com/juliansteenbakker/mobile_scanner/blob/master/LICENSE). Uses Google ML Kit on Android and native Apple facilities on iOS; the plugin license does not relicense those SDKs. |
| flutter_lints | 6.0.0 | BSD-3-Clause; [license](https://github.com/flutter/packages/blob/main/packages/flutter_lints/LICENSE). Development dependency. |
| Gradle wrapper | Distribution 9.3.1 | Apache-2.0; [Gradle source](https://github.com/gradle/gradle). Required bootstrap scripts/JAR retained; no build outputs or local SDK paths included. |

`mobile_app/pubspec.lock` records resolved Dart packages. Android Gradle/Google Services plugins and desugar libraries are referenced by build configuration, not vendored SDKs. Before any binary release, inventory their resolved licenses alongside the full native runtime dependency graph. Flutter's in-app license registry is useful but is not a complete native/ML/model compliance audit.

## Firebase client configuration and native service terms

Real development-project configuration has been removed. Public native/metadata `.example` files and a non-operational Dart stub provide setup guidance without Firebase project IDs, app IDs, sender numbers or real API keys. Generate your own files following [FIREBASE_SETUP.md](mobile_app/FIREBASE_SETUP.md). Server Admin credentials, token registrations and pairing state remain outside this copy.

Firebase client API configuration is not the Admin credential; see the [security checklist](https://firebase.google.com/support/guides/security-checklist). This release nevertheless avoids unnecessary real client identifiers. Use your own project and review API restrictions, access controls, quotas and service terms. Review [Firebase service terms](https://firebase.google.com/terms) and [ML Kit terms/privacy](https://developers.google.com/ml-kit/terms); plugin licenses do not relicense native SDKs or services.

## Other shipped material

Python, SQLite and standard-library facilities remain subject to their upstream terms. Material icons, Flutter default platform assets and Gradle-generated scaffolding retain upstream rights; no logo ownership claim is made over the Flutter icon in Android settings. No external web icon/chart library is loaded by the current templates/CSS/JS. This copy does not vendor third-party application implementations, pretrained weights, personal videos or datasets.

The three owner-approved screenshots depict app/system UI and a labelled test notification only. They do not grant rights to private surveillance images; none are included. Generated documentation is publication-specific and contains no historical private report.

## Release license and remaining responsibilities

The owner selected GNU AGPL-3.0-only for VisionGuard-specific academic FYP source. The complete official text is in LICENSE and its scope is explained in LICENSE_NOTICE.md. All dependency/model/platform copyright and license notices remain unchanged; the project license does not override them.

Before redistribution, meet applicable source-availability, attribution, notice and model obligations. Confirm institutional ownership requirements and review exact native/transitive components, signing and service terms before any APK distribution. The owner has authorized the initial public source release. This does not approve an APK release or production deployment; those require separate review.
