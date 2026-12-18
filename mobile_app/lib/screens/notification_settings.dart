import 'dart:io';

import 'package:flutter/material.dart';

import '../ui/visionguard_widgets.dart';

import '../services/push_notifications.dart';
import '../services/android_alert_sound.dart';

class NotificationSettingsPanel extends StatelessWidget {
  const NotificationSettingsPanel({super.key, required this.notifications});
  final PushCoordinator notifications;
  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: notifications,
    builder: (context, _) {
      final p = notifications.preferences;
      return Card(
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const VgSectionTitle(
                'Notifications',
                icon: Icons.notifications_outlined,
                subtitle: 'Delivery preferences for this phone.',
              ),
              SwitchListTile(
                contentPadding: EdgeInsets.zero,
                secondary: const Icon(Icons.notifications_outlined),
                title: const Text('VisionGuard notifications'),
                value: p.enabled,
                onChanged: notifications.busy || !notifications.ready
                    ? null
                    : (value) => notifications.update(
                        PushPreferences(
                          enabled: value,
                          sound: p.sound,
                          vibration: p.vibration,
                        ),
                      ),
              ),
              SwitchListTile(
                contentPadding: EdgeInsets.zero,
                secondary: const Icon(Icons.volume_up_outlined),
                title: const Text('Sound'),
                value: p.sound,
                onChanged: notifications.busy
                    ? null
                    : (value) => notifications.update(
                        PushPreferences(
                          enabled: p.enabled,
                          sound: value,
                          vibration: p.vibration,
                        ),
                      ),
              ),
              if (AndroidAlertSound.supported) ...[
                const ListTile(
                  contentPadding: EdgeInsets.zero,
                  leading: Icon(Icons.music_note_outlined),
                  title: Text('Alert Sound'),
                  subtitle: Text('Managed by Android'),
                ),
                const Text(
                  'Select the sound used by VisionGuard Security Alerts in your phone notification settings. This applies to the current vibration mode. Sound Off uses a separate silent channel.',
                ),
                TextButton.icon(
                  onPressed:
                      notifications.busy || !notifications.ready || !p.sound
                      ? null
                      : () async {
                          try {
                            await AndroidAlertSound.open(
                              vibration: p.vibration,
                            );
                          } catch (_) {
                            if (context.mounted) {
                              ScaffoldMessenger.of(context).showSnackBar(
                                const SnackBar(
                                  content: Text(
                                    'Android sound settings could not be opened. Your pairing and notification registration are unchanged.',
                                  ),
                                ),
                              );
                            }
                          }
                        },
                  icon: const Icon(Icons.music_note),
                  label: const Text('Choose Alert Sound'),
                ),
                if (!p.sound)
                  const Text(
                    'Turn Sound on to choose its Android alert sound.',
                  ),
              ],
              SwitchListTile(
                contentPadding: EdgeInsets.zero,
                secondary: const Icon(Icons.vibration),
                title: const Text('Vibration'),
                value: p.vibration,
                subtitle: Platform.isIOS
                    ? const Text(
                        'iOS vibration follows system notification settings.',
                      )
                    : null,
                onChanged: notifications.busy || Platform.isIOS
                    ? null
                    : (value) => notifications.update(
                        PushPreferences(
                          enabled: p.enabled,
                          sound: p.sound,
                          vibration: value,
                        ),
                      ),
              ),
              Semantics(
                liveRegion: true,
                child: VgNotice(notifications.message),
              ),
              TextButton(
                onPressed: notifications.busy ? null : notifications.retry,
                child: const Text('Retry Notification Registration'),
              ),
              const Text(
                'Operating-system permission and channel settings are authoritative. No remote camera controls.',
              ),
            ],
          ),
        ),
      );
    },
  );
}
