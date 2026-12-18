import 'package:flutter/material.dart';

import '../models/incident.dart';
import 'visionguard_theme.dart';
import 'visionguard_motion.dart';

enum VgTone { neutral, good, warning, danger }

Color vgToneColor(VgTone tone) => switch (tone) {
  VgTone.good => VgColors.accent,
  VgTone.warning => VgColors.warning,
  VgTone.danger => VgColors.danger,
  VgTone.neutral => VgColors.muted,
};

class VgBadge extends StatelessWidget {
  const VgBadge(this.label, {super.key, this.tone = VgTone.neutral, this.icon});
  final String label;
  final VgTone tone;
  final IconData? icon;
  @override
  Widget build(BuildContext context) {
    final color = vgToneColor(tone);
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 6),
      decoration: BoxDecoration(
        color: color.withValues(alpha: .08),
        border: Border.all(color: color.withValues(alpha: .3)),
        borderRadius: BorderRadius.circular(24),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (icon != null) ...[
            Icon(icon, size: 15, color: color),
            const SizedBox(width: 6),
          ],
          Flexible(
            child: Text(
              label,
              style: TextStyle(
                color: color,
                fontSize: 12,
                fontWeight: FontWeight.w600,
                height: 1.3,
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class VgPanel extends StatelessWidget {
  const VgPanel({
    super.key,
    required this.child,
    this.padding = const EdgeInsets.all(18),
  });
  final Widget child;
  final EdgeInsetsGeometry padding;
  @override
  Widget build(BuildContext context) => Container(
    margin: const EdgeInsets.only(bottom: 16),
    decoration: BoxDecoration(
      borderRadius: BorderRadius.circular(26),
      border: Border.all(color: VgColors.border.withValues(alpha: .8)),
      gradient: const LinearGradient(
        begin: Alignment.topLeft,
        end: Alignment.bottomRight,
        colors: [Color(0xFF1A303D), VgColors.surface, Color(0xFF101B28)],
      ),
      boxShadow: [
        BoxShadow(
          color: Colors.black.withValues(alpha: .16),
          blurRadius: 22,
          offset: const Offset(0, 8),
        ),
      ],
    ),
    child: Padding(padding: padding, child: child),
  );
}

class VgHeading extends StatelessWidget {
  const VgHeading(this.title, {super.key, this.subtitle, this.trailing});
  final String title;
  final String? subtitle;
  final Widget? trailing;
  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(bottom: 20),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Expanded(
              child: Text(
                title,
                style: Theme.of(context).textTheme.headlineMedium,
              ),
            ),
            ?trailing,
          ],
        ),
        if (subtitle != null) ...[const SizedBox(height: 8), Text(subtitle!)],
      ],
    ),
  );
}

class VgSectionTitle extends StatelessWidget {
  const VgSectionTitle(
    this.title, {
    super.key,
    required this.icon,
    this.subtitle,
  });
  final String title;
  final IconData icon;
  final String? subtitle;
  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(bottom: 16),
    child: Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Container(
          padding: const EdgeInsets.all(10),
          decoration: BoxDecoration(
            color: VgColors.accent.withValues(alpha: .08),
            borderRadius: BorderRadius.circular(14),
            border: Border.all(color: VgColors.accent.withValues(alpha: .16)),
          ),
          child: Icon(icon, color: VgColors.accent, size: 22),
        ),
        const SizedBox(width: 12),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(title, style: Theme.of(context).textTheme.titleLarge),
              if (subtitle != null) ...[
                const SizedBox(height: 4),
                Text(subtitle!),
              ],
            ],
          ),
        ),
      ],
    ),
  );
}

class VgNotice extends StatelessWidget {
  const VgNotice(
    this.message, {
    super.key,
    this.tone = VgTone.neutral,
    this.icon = Icons.info_outline,
  });
  final String message;
  final VgTone tone;
  final IconData icon;
  @override
  Widget build(BuildContext context) => Container(
    margin: const EdgeInsets.only(bottom: 12),
    padding: const EdgeInsets.all(14),
    decoration: BoxDecoration(
      color: vgToneColor(tone).withValues(alpha: .06),
      border: Border.all(color: vgToneColor(tone).withValues(alpha: .25)),
      borderRadius: BorderRadius.circular(12),
    ),
    child: Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Icon(icon, size: 19, color: vgToneColor(tone)),
        const SizedBox(width: 10),
        Expanded(
          child: Text(
            message,
            style: TextStyle(
              color: vgToneColor(tone),
              fontSize: 14,
              height: 1.5,
            ),
          ),
        ),
      ],
    ),
  );
}

class VgField extends StatelessWidget {
  const VgField(this.label, this.value, {super.key, this.icon});
  final String label, value;
  final IconData? icon;
  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 9),
    child: Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        if (icon != null) ...[
          Icon(icon, size: 20, color: VgColors.muted),
          const SizedBox(width: 12),
        ],
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(label, style: Theme.of(context).textTheme.bodySmall),
              const SizedBox(height: 4),
              Text(value, style: Theme.of(context).textTheme.bodyLarge),
            ],
          ),
        ),
      ],
    ),
  );
}

class VgMetric extends StatelessWidget {
  const VgMetric(
    this.label,
    this.value, {
    super.key,
    required this.icon,
    this.active = false,
  });
  final String label, value;
  final IconData icon;
  final bool active;
  @override
  Widget build(BuildContext context) => VgPanel(
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Icon(
              icon,
              color: active ? VgColors.accent : VgColors.muted,
              size: 21,
            ),
            const SizedBox(width: 10),
            Expanded(child: Text(label)),
          ],
        ),
        const SizedBox(height: 22),
        if (label == "Today's Incidents" && int.tryParse(value) != null)
          VgCount(int.parse(value))
        else
          Text(
            value,
            style: Theme.of(context).textTheme.titleLarge
                ?.copyWith(color: active ? VgColors.accent : VgColors.text),
          ),
      ],
    ),
  );
}

class VgBehaviourBadges extends StatelessWidget {
  const VgBehaviourBadges(this.behaviours, {super.key});
  final List<String> behaviours;
  @override
  Widget build(BuildContext context) => Wrap(
    spacing: 7,
    runSpacing: 7,
    children: behaviours
        .map(
          (name) => VgBadge(
            name,
            tone: name == 'Intrusion'
                ? VgTone.danger
                : name == 'Loitering'
                ? VgTone.warning
                : VgTone.good,
            icon: switch (name) {
              'Intrusion' => Icons.gpp_maybe_outlined,
              'Loitering' => Icons.timer_outlined,
              _ => Icons.show_chart,
            },
          ),
        )
        .toList(),
  );
}

class VgIncidentCard extends StatelessWidget {
  const VgIncidentCard({
    super.key,
    required this.incident,
    required this.onTap,
  });
  final Incident incident;
  final VoidCallback onTap;
  @override
  Widget build(BuildContext context) => VgReveal(
    child: VgPress(
      child: Card(
        child: InkWell(
          onTap: onTap,
          child: Padding(
            padding: const EdgeInsets.all(20),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Expanded(
                      child: Text(
                        incident.label,
                        style: Theme.of(context).textTheme.titleMedium,
                      ),
                    ),
                    const SizedBox(width: 10),
                    const Icon(Icons.chevron_right, color: VgColors.muted),
                  ],
                ),
                const SizedBox(height: 12),
                const Divider(height: 1),
                const SizedBox(height: 16),
                VgBehaviourBadges(incident.behaviours),
                const SizedBox(height: 14),
                Text(incidentTime(incident.timestamp)),
                const SizedBox(height: 5),
                Text('${incident.camera} · Track ${incident.trackId}'),
                const SizedBox(height: 14),
                Wrap(
                  spacing: 7,
                  runSpacing: 7,
                  children: [
                    VgBadge(
                      incident.reviewed ? 'REVIEWED' : 'Unreviewed',
                      tone: incident.reviewed ? VgTone.good : VgTone.warning,
                      icon: incident.reviewed
                          ? Icons.done_all
                          : Icons.pending_outlined,
                    ),
                    VgBadge(
                      incident.severity,
                      tone:
                          incident.severity.toLowerCase() == 'high' ||
                              incident.severity.toLowerCase() == 'critical'
                          ? VgTone.danger
                          : VgTone.warning,
                    ),
                    if (incident.confidence != null)
                      VgBadge(
                        '${(incident.confidence! * 100).toStringAsFixed(0)}% confidence',
                      ),
                    VgBadge(
                      incident.hasEvidence
                          ? 'Evidence available'
                          : 'No evidence',
                      icon: Icons.image_outlined,
                    ),
                  ],
                ),
              ],
            ),
          ),
        ),
      ),
    ),
  );
}
