import 'package:flutter/material.dart';

/// Cores canônicas do OmegaDrakon — tema **FIXO ESCURO**.
///
/// Fonte: `conhecimento/cores_sistema.md` (Manual de Identidade Visual,
/// legado). O site e o painel ficaram fixos em 12/12/2026 e o app em
/// 15/12/2026: **a cor do sistema não muda** — não existe mais botão de
/// claro/escuro nem preferência de tema no perfil.
///
/// As 5 cores canônicas são `preto`/`azul`/`grafite`/`branco`/`vermelho`;
/// o resto são as derivadas funcionais do `od.css`, com os mesmos valores,
/// para o app e o site falarem a mesma língua.
class OdCores {
  const OdCores._();

  // -- As 5 canônicas ---------------------------------------------------
  static const Color preto = Color(0xFF0A0A0A);
  static const Color azul = Color(0xFF0088FF);
  static const Color grafite = Color(0xFF2C2C2C);
  static const Color branco = Color(0xFFF2F2F2);
  static const Color vermelho = Color(0xFFFF0000);

  // -- Derivadas funcionais (idênticas às do `od.css`) ------------------
  static const Color bg2 = Color(0xFF111111);
  static const Color bg3 = Color(0xFF171717);
  static const Color bg4 = Color(0xFF1F1F1F);
  static const Color textoDim = Color(0xFFB8BEC8);
  static const Color muted = Color(0xFF9AA3B2);
  static const Color borderLit = Color(0xFF3A4A5C);
  static const Color azulHover = Color(0xFF00A0FF);
  static const Color azulSoft = Color(0x240088FF); // rgba(0,136,255,.14)

  // -- Estados ----------------------------------------------------------
  static const Color sucesso = Color(0xFF00D47E); // Verde Sistema
  static const Color aviso = Color(0xFFFFB800);
  static const Color erro = vermelho;
  static const Color info = azul;
}

/// O `ThemeData` único do app (Material 3, escuro fixo).
///
/// O esquema é montado à mão em cima das cores canônicas — `fromSeed` gera
/// superfícies azuladas que não são as do sistema; aqui só o que o seed
/// resolve (tons de estado) é aproveitado.
ThemeData temaOd() {
  final base = ColorScheme.fromSeed(
    seedColor: OdCores.azul,
    brightness: Brightness.dark,
  );

  final esquema = base.copyWith(
    primary: OdCores.azul,
    onPrimary: Colors.white,
    primaryContainer: const Color(0xFF00325C),
    onPrimaryContainer: OdCores.branco,
    secondary: OdCores.azulHover,
    onSecondary: OdCores.preto,
    tertiary: OdCores.sucesso,
    onTertiary: OdCores.preto,
    error: OdCores.vermelho,
    onError: Colors.white,
    surface: OdCores.preto,
    onSurface: OdCores.branco,
    onSurfaceVariant: OdCores.textoDim,
    surfaceContainerLowest: OdCores.preto,
    surfaceContainerLow: OdCores.bg2,
    surfaceContainer: OdCores.bg3,
    surfaceContainerHigh: OdCores.bg4,
    surfaceContainerHighest: OdCores.bg4,
    outline: OdCores.grafite,
    outlineVariant: OdCores.borderLit,
    inverseSurface: OdCores.branco,
    onInverseSurface: OdCores.preto,
  );

  return ThemeData(
    useMaterial3: true,
    brightness: Brightness.dark,
    colorScheme: esquema,
    scaffoldBackgroundColor: OdCores.preto,
    canvasColor: OdCores.preto,
    dividerColor: OdCores.grafite,
    splashFactory: InkSparkle.splashFactory,
    appBarTheme: const AppBarTheme(
      backgroundColor: OdCores.preto,
      foregroundColor: OdCores.branco,
      surfaceTintColor: Colors.transparent,
      elevation: 0,
      scrolledUnderElevation: 0,
      centerTitle: false,
    ),
    cardTheme: CardThemeData(
      color: OdCores.bg3,
      surfaceTintColor: Colors.transparent,
      elevation: 0,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(12),
        side: const BorderSide(color: OdCores.grafite),
      ),
    ),
    navigationBarTheme: NavigationBarThemeData(
      backgroundColor: OdCores.bg2,
      surfaceTintColor: Colors.transparent,
      indicatorColor: OdCores.azulSoft,
      labelTextStyle: WidgetStateProperty.all(
        const TextStyle(fontSize: 12, color: OdCores.branco),
      ),
    ),
    dialogTheme: const DialogThemeData(
      backgroundColor: OdCores.bg3,
      surfaceTintColor: Colors.transparent,
    ),
    snackBarTheme: const SnackBarThemeData(
      backgroundColor: OdCores.bg4,
      contentTextStyle: TextStyle(color: OdCores.branco),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: OdCores.bg2,
      border: OutlineInputBorder(
        borderRadius: BorderRadius.circular(10),
        borderSide: const BorderSide(color: OdCores.grafite),
      ),
      enabledBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(10),
        borderSide: const BorderSide(color: OdCores.grafite),
      ),
      focusedBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(10),
        borderSide: const BorderSide(color: OdCores.azul, width: 1.5),
      ),
    ),
    textSelectionTheme: const TextSelectionThemeData(
      cursorColor: OdCores.azul,
      selectionColor: OdCores.azulSoft,
      selectionHandleColor: OdCores.azul,
    ),
    progressIndicatorTheme: const ProgressIndicatorThemeData(
      color: OdCores.azul,
      linearTrackColor: OdCores.grafite,
    ),
    floatingActionButtonTheme: const FloatingActionButtonThemeData(
      backgroundColor: OdCores.azul,
      foregroundColor: Colors.white,
    ),
  );
}
