import 'package:flutter/material.dart';

import 'visionguard_motion.dart';

/// Presentation tokens only. No runtime settings or connection state live here.
abstract final class VgColors {
  static const background = Color(0xFF080F18);
  static const surface = Color(0xFF111F2C);
  static const raised = Color(0xFF1A2E3C);
  static const border = Color(0xFF2B414E);
  static const text = Color(0xFFF0F5F8);
  static const muted = Color(0xFFAFBFCD);
  static const accent = Color(0xFF7FE4D1);
  static const warning = Color(0xFFF2CA82);
  static const danger = Color(0xFFFFA5A5);
}

ThemeData visionGuardTheme() {
  final scheme =
      ColorScheme.fromSeed(
        seedColor: VgColors.accent,
        brightness: Brightness.dark,
      ).copyWith(
        primary: VgColors.accent,
        onPrimary: const Color(0xFF07352E),
        surface: VgColors.surface,
        onSurface: VgColors.text,
        onSurfaceVariant: VgColors.muted,
        outline: VgColors.border,
        error: VgColors.danger,
      );
  final base = ThemeData(
    useMaterial3: true,
    colorScheme: scheme,
    fontFamily: 'Roboto',
  );
  return base.copyWith(
    scaffoldBackgroundColor: VgColors.background,
    pageTransitionsTheme: const PageTransitionsTheme(
      builders: {
        TargetPlatform.android: VgPageTransitions(),
        TargetPlatform.iOS: VgPageTransitions(),
      },
    ),
    textTheme: base.textTheme
        .copyWith(
          headlineMedium: const TextStyle(
            fontSize: 32,
            fontWeight: FontWeight.w700,
            letterSpacing: -.7,
            height: 1.2,
            color: VgColors.text,
          ),
          headlineSmall: const TextStyle(
            fontSize: 24,
            fontWeight: FontWeight.w700,
            letterSpacing: -.5,
            height: 1.25,
            color: VgColors.text,
          ),
          titleLarge: const TextStyle(
            fontSize: 20,
            fontWeight: FontWeight.w600,
            height: 1.35,
            color: VgColors.text,
          ),
          titleMedium: const TextStyle(
            fontSize: 16,
            fontWeight: FontWeight.w600,
            height: 1.4,
            color: VgColors.text,
          ),
          bodyLarge: const TextStyle(
            fontSize: 16,
            height: 1.5,
            color: VgColors.text,
          ),
          bodyMedium: const TextStyle(
            fontSize: 14,
            height: 1.5,
            color: VgColors.muted,
          ),
          bodySmall: const TextStyle(
            fontSize: 12,
            height: 1.45,
            color: VgColors.muted,
          ),
          labelLarge: const TextStyle(
            fontSize: 14,
            fontWeight: FontWeight.w600,
            height: 1.4,
          ),
        )
        .apply(fontFamily: 'Roboto'),
    appBarTheme: const AppBarTheme(
      backgroundColor: VgColors.background,
      foregroundColor: VgColors.text,
      surfaceTintColor: Colors.transparent,
      elevation: 0,
      scrolledUnderElevation: 0,
      titleTextStyle: TextStyle(
        fontFamily: 'Roboto',
        fontSize: 19,
        fontWeight: FontWeight.w700,
        letterSpacing: -.3,
        color: VgColors.text,
      ),
    ),
    cardTheme: CardThemeData(
      color: VgColors.surface,
      surfaceTintColor: Colors.transparent,
      elevation: 0,
      margin: const EdgeInsets.only(bottom: 12),
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(26),
        side: const BorderSide(color: VgColors.border),
      ),
      clipBehavior: Clip.antiAlias,
    ),
    navigationBarTheme: NavigationBarThemeData(
      height: 76,
      backgroundColor: VgColors.surface,
      surfaceTintColor: Colors.transparent,
      indicatorColor: const Color(0xFF254B49),
      labelBehavior: NavigationDestinationLabelBehavior.alwaysShow,
      labelTextStyle: WidgetStateProperty.resolveWith(
        (states) => TextStyle(
          fontSize: 12,
          fontWeight: states.contains(WidgetState.selected)
              ? FontWeight.w700
              : FontWeight.w500,
          color: states.contains(WidgetState.selected)
              ? VgColors.accent
              : VgColors.muted,
        ),
      ),
      iconTheme: WidgetStateProperty.resolveWith(
        (states) => IconThemeData(
          size: 24,
          color: states.contains(WidgetState.selected)
              ? VgColors.accent
              : VgColors.muted,
        ),
      ),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: VgColors.background,
      contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 18),
      border: OutlineInputBorder(borderRadius: BorderRadius.circular(16)),
      enabledBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(16),
        borderSide: const BorderSide(color: VgColors.border),
      ),
      focusedBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(16),
        borderSide: const BorderSide(color: VgColors.accent, width: 1.5),
      ),
      helperMaxLines: 4,
      errorMaxLines: 4,
      labelStyle: const TextStyle(color: VgColors.muted),
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(
        minimumSize: const Size(48, 52),
        padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 15),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
      ),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(
        minimumSize: const Size(48, 52),
        padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 15),
        side: const BorderSide(color: VgColors.border),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
      ),
    ),
    textButtonTheme: TextButtonThemeData(
      style: TextButton.styleFrom(
        minimumSize: const Size(48, 48),
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 12),
      ),
    ),
    iconButtonTheme: IconButtonThemeData(
      style: IconButton.styleFrom(minimumSize: const Size(48, 48)),
    ),
    switchTheme: SwitchThemeData(
      trackColor: WidgetStateProperty.resolveWith(
        (s) => s.contains(WidgetState.disabled)
            ? VgColors.border.withValues(alpha: .5)
            : s.contains(WidgetState.selected)
            ? VgColors.accent
            : VgColors.raised,
      ),
      thumbColor: WidgetStateProperty.resolveWith(
        (s) => s.contains(WidgetState.disabled)
            ? VgColors.muted.withValues(alpha: .5)
            : s.contains(WidgetState.selected)
            ? VgColors.background
            : VgColors.muted,
      ),
    ),
    dividerTheme: const DividerThemeData(
      color: VgColors.border,
      space: 24,
      thickness: 1,
    ),
    snackBarTheme: const SnackBarThemeData(behavior: SnackBarBehavior.floating),
  );
}
