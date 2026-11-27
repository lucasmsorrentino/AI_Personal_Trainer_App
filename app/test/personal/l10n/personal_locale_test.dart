/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:wger/l10n/generated/app_localizations.dart';
import 'package:wger/l10n/localizations_delegates.dart';
import 'package:wger/personal/l10n/example_strings.dart';
import 'package:wger/personal/l10n/personal_locale.dart';

void main() {
  // Oráculo: os textos literais do aceite, escritos à mão.
  const ptText = 'Texto em português';
  const enText = 'Text in English';

  // Os delegados do app (o `appLocalizationsDelegates` do wger) suportam todos
  // os locales usados aqui — a sondagem de `isSupported` disso dá prova — mas
  // o check de debug do SDK acusa os defaults en-only que o próprio
  // MaterialApp acrescenta, e reporta o aviso de locale não suportado quando
  // o teste lê o `Locale` da tela. O report é uma mensagem de debug
  // (o check sempre retorna true), sem efeito no app; se não for esse aviso,
  // segue para o handler do framework. Tem que ser instalado DENTRO do corpo
  // do teste, depois de o binding instalar o handler dele.
  void discardUnsupportedLocaleReport() {
    final frameworkHandler = FlutterError.onError;
    FlutterError.onError = (FlutterErrorDetails details) {
      const marker = 'is not supported by all of its localization delegates';
      if (details.exception is String && details.exception.toString().contains(marker)) {
        return;
      }
      frameworkHandler?.call(details);
    };
    addTearDown(() => FlutterError.onError = frameworkHandler);
  }

  /// Chama [localized] dentro de um [MaterialApp] com o [locale] dado e
  /// devolve o texto que ele escolheu.
  Future<String> localizedText(WidgetTester tester, Locale locale) async {
    late String picked;
    await tester.pumpWidget(
      MaterialApp(
        locale: locale,
        localizationsDelegates: appLocalizationsDelegates,
        supportedLocales: AppLocalizations.supportedLocales,
        home: Builder(
          builder: (BuildContext context) {
            picked = localized(context, pt: ptText, en: enText);
            return const SizedBox.shrink();
          },
        ),
      ),
    );
    return picked;
  }

  /// Chama `ExampleStrings.of` dentro de um [MaterialApp] com o [locale]
  /// dado e devolve o texto do plural para [n].
  Future<String> exampleMinutes(WidgetTester tester, Locale locale, int n) async {
    late String text;
    await tester.pumpWidget(
      MaterialApp(
        locale: locale,
        localizationsDelegates: appLocalizationsDelegates,
        supportedLocales: AppLocalizations.supportedLocales,
        home: Builder(
          builder: (BuildContext context) {
            text = ExampleStrings.of(context).minutes(n);
            return const SizedBox.shrink();
          },
        ),
      ),
    );
    return text;
  }

  testWidgets('Portuguese locales pick the pt text', (WidgetTester tester) async {
    discardUnsupportedLocaleReport();
    expect(await localizedText(tester, const Locale('pt')), ptText);
    expect(await localizedText(tester, const Locale('pt', 'BR')), ptText);
  });

  testWidgets('any other locale picks the en text', (WidgetTester tester) async {
    discardUnsupportedLocaleReport();
    expect(await localizedText(tester, const Locale('en')), enText);
    expect(await localizedText(tester, const Locale('de')), enText);
  });

  testWidgets(
    'the example plural follows the count in both languages',
    (WidgetTester tester) async {
      discardUnsupportedLocaleReport();
      expect(await exampleMinutes(tester, const Locale('pt'), 1), '1 minuto');
      expect(await exampleMinutes(tester, const Locale('pt'), 2), '2 minutos');
      expect(await exampleMinutes(tester, const Locale('en'), 1), '1 minute');
      expect(await exampleMinutes(tester, const Locale('en'), 2), '2 minutes');
    },
  );
}
