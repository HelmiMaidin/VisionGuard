import 'dart:math' as math;

import 'package:flutter/material.dart';

import 'visionguard_theme.dart';

bool vgReduceMotion(BuildContext context) =>
    MediaQuery.disableAnimationsOf(context) ||
    MediaQuery.accessibleNavigationOf(context);

/// Finite motion: settles after entry and never polls or keeps a device awake.
class VgReveal extends StatelessWidget {
  const VgReveal({super.key, required this.child, this.order = 0});
  final Widget child;
  final int order;
  @override
  Widget build(BuildContext context) => TweenAnimationBuilder<double>(
    tween: Tween(begin: 0, end: 1),
    duration: vgReduceMotion(context)
        ? Duration.zero
        : Duration(milliseconds: 500 + order.clamp(0, 5) * 65),
    curve: Curves.easeOutCubic,
    child: child,
    builder: (_, value, child) => Opacity(
      opacity: value,
      child: Transform.translate(
        offset: Offset(0, 22 * (1 - value)),
        child: child,
      ),
    ),
  );
}

class VgBeacon extends StatelessWidget {
  const VgBeacon({
    super.key,
    required this.active,
    this.icon = Icons.shield_outlined,
    this.size = 124,
  });
  final bool active;
  final IconData icon;
  final double size;
  @override
  Widget build(BuildContext context) => ExcludeSemantics(
    child: TweenAnimationBuilder<double>(
      key: ValueKey(active),
      tween: Tween(begin: 0, end: 1),
      duration: vgReduceMotion(context)
          ? Duration.zero
          : const Duration(milliseconds: 2400),
      builder: (_, value, _) {
        final pulse = math.sin(value * math.pi * 4).abs() * (1 - value);
        final color = active ? VgColors.accent : VgColors.muted;
        return SizedBox(
          width: size,
          height: size,
          child: Stack(
            alignment: Alignment.center,
            children: [
              for (final fraction in [.98, .78, .58])
                Container(
                  width: size * fraction,
                  height: size * fraction,
                  decoration: BoxDecoration(
                    shape: BoxShape.circle,
                    border: Border.all(
                      color: color.withValues(alpha: .12 + pulse * .12),
                    ),
                    gradient: fraction == .58
                        ? RadialGradient(
                            colors: [
                              color.withValues(alpha: .2),
                              color.withValues(alpha: .03),
                            ],
                          )
                        : null,
                    boxShadow: fraction == .58 && active
                        ? [
                            BoxShadow(
                              color: color.withValues(alpha: .09 + pulse * .1),
                              blurRadius: 32,
                            ),
                          ]
                        : null,
                  ),
                ),
              Transform.scale(
                scale: 1 + pulse * .08,
                child: Icon(icon, size: size * .29, color: color),
              ),
              Positioned(
                right: size * .12,
                top: size * .17,
                child: Container(
                  width: 8,
                  height: 8,
                  decoration: BoxDecoration(
                    color: color,
                    shape: BoxShape.circle,
                    boxShadow: [
                      BoxShadow(
                        color: color.withValues(alpha: .5),
                        blurRadius: 10,
                      ),
                    ],
                  ),
                ),
              ),
            ],
          ),
        );
      },
    ),
  );
}

class VgCount extends StatelessWidget {
  const VgCount(this.value, {super.key});
  final int value;
  @override
  Widget build(BuildContext context) => TweenAnimationBuilder<double>(
    tween: Tween(begin: 0, end: value.toDouble()),
    duration: vgReduceMotion(context)
        ? Duration.zero
        : const Duration(milliseconds: 800),
    curve: Curves.easeOutCubic,
    builder: (_, number, _) => Text(
      '${number.round()}',
      style: const TextStyle(
        fontSize: 44,
        fontWeight: FontWeight.w700,
        height: 1.15,
        letterSpacing: -2,
        color: VgColors.text,
      ),
    ),
  );
}

class VgPress extends StatefulWidget {
  const VgPress({super.key, required this.child});
  final Widget child;
  @override
  State<VgPress> createState() => _VgPressState();
}

class _VgPressState extends State<VgPress> {
  bool down = false;
  @override
  Widget build(BuildContext context) => Listener(
    onPointerDown: (_) => setState(() => down = true),
    onPointerUp: (_) => setState(() => down = false),
    onPointerCancel: (_) => setState(() => down = false),
    child: AnimatedScale(
      scale: down ? .98 : 1,
      duration: vgReduceMotion(context)
          ? Duration.zero
          : const Duration(milliseconds: 140),
      child: widget.child,
    ),
  );
}

class VgPageTransitions extends PageTransitionsBuilder {
  const VgPageTransitions();
  @override
  Widget buildTransitions<T>(
    PageRoute<T> route,
    BuildContext context,
    Animation<double> animation,
    Animation<double> secondaryAnimation,
    Widget child,
  ) {
    if (vgReduceMotion(context)) return child;
    final eased = CurvedAnimation(
      parent: animation,
      curve: Curves.easeOutCubic,
    );
    return FadeTransition(
      opacity: eased,
      child: SlideTransition(
        position: Tween(
          begin: const Offset(.035, .02),
          end: Offset.zero,
        ).animate(eased),
        child: child,
      ),
    );
  }
}

/// Decorative scanner frame; does not interact with camera capture/permissions.
class VgScanFrame extends StatelessWidget {
  const VgScanFrame({super.key, this.size = 140});
  final double size;
  @override
  Widget build(BuildContext context) => ExcludeSemantics(
    child: SizedBox(
      width: size,
      height: size,
      child: TweenAnimationBuilder<double>(
        tween: Tween(begin: 0, end: 1),
        duration: vgReduceMotion(context)
            ? Duration.zero
            : const Duration(milliseconds: 2000),
        builder: (_, value, _) => Stack(
          children: [
            Positioned.fill(
              child: Container(
                decoration: BoxDecoration(
                  borderRadius: BorderRadius.circular(26),
                  color: VgColors.accent.withValues(alpha: .04),
                  border: Border.all(
                    color: VgColors.accent.withValues(alpha: .3),
                  ),
                ),
              ),
            ),
            Center(
              child: Icon(
                Icons.qr_code_2_rounded,
                size: size * .58,
                color: VgColors.accent,
              ),
            ),
            if (value < 1 && !vgReduceMotion(context))
              Positioned(
                left: 18,
                right: 18,
                top: 16 + (size - 32) * value,
                child: Container(
                  height: 2,
                  decoration: BoxDecoration(
                    color: VgColors.accent,
                    boxShadow: [
                      BoxShadow(
                        color: VgColors.accent.withValues(alpha: .7),
                        blurRadius: 14,
                      ),
                    ],
                  ),
                ),
              ),
          ],
        ),
      ),
    ),
  );
}
