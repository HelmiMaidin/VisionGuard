# Architecture and security boundaries

## Source responsibilities

| Area | Modules |
| --- | --- |
| Flask routes and assembly | app.py, server_startup.py |
| Capture, release, discovery | video_source.py, camera_config.py, camera_discovery.py |
| AI and persistent tracks | yolo_detector.py, tracker.py, config/botsort_visionguard.yaml |
| Behaviour rules | behaviour_detector.py, loitering_detector.py, movement_detector.py |
| Incident grouping and persistence | incident_manager.py, database.py, alert_config.py |
| Evidence | evidence_frames.py, snapshot_store.py, evidence_enhancement.py |
| Validated shared settings | settings_store.py, low_light.py, performance_config.py |
| Phone exposure and authentication | mobile_api.py, mobile_config.py, mobile_pairing.py |
| Mobile incident serialization / QR | mobile_incidents.py, mobile_qr.py |
| Delivery and deduplication | push_notification_service.py |

Camera capture, AI, behaviour and storage logic are unchanged from the audited working source. No new surveillance feature is introduced by this release copy.

## Detection, zones and incidents

A shared pretrained YOLOv8n model supplies only allowed person/vehicle classes and native appearance features. Per-stream BoT-SORT state persists across frames. Configuration retains a 75 processed-frame lost-track buffer: elapsed retention depends on processing rate, not camera FPS. This is not permanent identity recognition.

Browser zone coordinates account for the displayed video content and are normalized before backend scaling to the processing frame. Person feet are the bounding-box bottom centre; OpenCV polygon inclusion accepts the boundary. Missing IDs are handled per detection without disabling all monitoring. Explicit start/stop governs behaviour rules. Intrusion emits entry transitions; exit permits a later new visit. Loitering and movement use existing track state.

Within a fixed 10-second window, behaviours for one track/session/camera update one master incident and logical push; different tracks stay separate. Cooldowns and repeat-behaviour deduplication remain active. Evidence comes from up to five recent valid subject frames using sharpness scoring. Original camera resolution is retained where available; primary JPEG quality is 93. Optional controlled OpenCV enhancement writes a clearly named derivative, not a replacement original.

## Network boundary

Normal Flask dashboard, administrative APIs, camera controls and web evidence are laptop-only. Actual peer address, Host, Origin and fetch metadata are checked without trusting forwarded headers. Only explicit mobile endpoints are exposed on a trusted LAN. Pairing is short-lived, rate-limited and single-use; protected mobile routes require the paired bearer credential.

Mobile credentials are stored in OS-backed secure storage. Pairing hashes, FCM registrations, preferences and incident state belong in private local SQLite. The public copy includes none of these runtime values. Opening incident details/evidence does not automatically review an incident; explicit review is required.

Evidence retrieval validates authentication, incident ownership and safe filenames/paths. Original and derivative share access/deletion protections. FCM uses external server credentials; the app receives client configuration only. Test notification is an explicit laptop CLI operation, not a public remote route.

Debug LAN HTTP is for trusted development only. Release app transport requires HTTPS, but a production deployment has not been designed or verified. Do not expose the Flask development server publicly or relax the allowlist to make phone web browsing work.

## Publication boundary

No architecture/security policy was weakened for the public copy. Rebuild generates fresh private storage, not a demonstration database. GitHub Pages can host a separate static overview; it cannot run the Python camera/AI/database server. APK release requires licensing, signing, HTTPS, Firebase ownership and native SDK review.
