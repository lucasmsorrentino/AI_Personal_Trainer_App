/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:wger/l10n/generated/app_localizations.dart';
import 'package:wger/l10n/localizations_delegates.dart';
import 'package:wger/personal/wellness/data/wellness_models.dart';
import 'package:wger/personal/wellness/widgets/pain_input.dart';

/// What the field reported, in order
class _Reports {
  final values = <List<Pain>?>[];
  List<Pain>? get last => values.last;
}

Future<_Reports> _mount(WidgetTester tester, {Locale locale = const Locale('pt')}) async {
  tester.view.physicalSize = const Size(1000, 3000);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);

  final reports = _Reports();
  await tester.pumpWidget(
    MaterialApp(
      locale: locale,
      localizationsDelegates: appLocalizationsDelegates,
      supportedLocales: AppLocalizations.supportedLocales,
      home: Scaffold(
        body: SingleChildScrollView(child: PainInput(onChanged: reports.values.add)),
      ),
    ),
  );
  return reports;
}

/// The card of the pain at [index], where its own taps are looked up
Finder _pain(int index) => find.byKey(ValueKey('pain-$index'));

Future<void> _tapIn(WidgetTester tester, int index, String text) async {
  await tester.tap(find.descendant(of: _pain(index), matching: find.text(text)));
  await tester.pump();
}

void _expectPain(Pain? pain, int intensity, BodyRegion region, BodySide side, String note) {
  expect(pain, isNotNull);
  expect(pain!.intensity, intensity);
  expect(pain.region, region);
  expect(pain.side, side);
  expect(pain.note, note);
}

void main() {
  testWidgets('starts unanswered and reports null', (tester) async {
    final reports = await _mount(tester);

    expect(find.text('Não respondido'), findsOneWidget);
    expect(find.text('Sem dor'), findsOneWidget);
    expect(find.text('Com dor'), findsOneWidget);
    expect(find.text('Adicionar outra dor'), findsNothing);
    expect(reports.values, isEmpty);

    // answering and taking the answer back is "not answered" again
    await tester.tap(find.text('Sem dor'));
    await tester.pump();
    await tester.tap(find.text('Sem dor'));
    await tester.pump();
    expect(reports.last, isNull);
    expect(find.text('Não respondido'), findsOneWidget);
  });

  testWidgets('no pain reports an empty list', (tester) async {
    final reports = await _mount(tester);

    await tester.tap(find.text('Sem dor'));
    await tester.pump();

    expect(reports.last, isNotNull);
    expect(reports.last, isEmpty);
    expect(find.text('Não respondido'), findsNothing);
  });

  testWidgets('a pain reports intensity, region, side and note', (tester) async {
    final reports = await _mount(tester);

    await tester.tap(find.text('Com dor'));
    await tester.pump();
    // nothing complete yet: still not answered
    expect(reports.values.isEmpty || reports.last == null, isTrue);

    // every region of the list, by its name
    for (final name in [
      'Pescoço',
      'Ombro',
      'Cotovelo',
      'Punho ou mão',
      'Meio das costas',
      'Lombar',
      'Quadril',
      'Joelho',
      'Tornozelo ou pé',
    ]) {
      expect(find.descendant(of: _pain(0), matching: find.text(name)), findsOneWidget);
    }

    await _tapIn(tester, 0, '7');
    await _tapIn(tester, 0, 'Joelho');
    expect(find.descendant(of: _pain(0), matching: find.text('Esquerdo')), findsOneWidget);
    expect(find.descendant(of: _pain(0), matching: find.text('Direito')), findsOneWidget);
    expect(find.descendant(of: _pain(0), matching: find.text('Os dois')), findsOneWidget);
    await _tapIn(tester, 0, 'Esquerdo');
    await tester.enterText(
      find.descendant(of: _pain(0), matching: find.byType(TextField)),
      'ao subir escada',
    );
    await tester.pump();

    expect(reports.last, hasLength(1));
    _expectPain(reports.last!.single, 7, BodyRegion.knee, BodySide.left, 'ao subir escada');

    await _tapIn(tester, 0, 'Os dois');
    _expectPain(reports.last!.single, 7, BodyRegion.knee, BodySide.both, 'ao subir escada');
  });

  testWidgets('the note takes at most 100 characters', (tester) async {
    await _mount(tester);

    await tester.tap(find.text('Com dor'));
    await tester.pump();
    final note = find.descendant(of: _pain(0), matching: find.byType(TextField));
    await tester.enterText(note, 'a' * 130);
    await tester.pump();

    expect(tester.widget<TextField>(note).controller!.text.length, 100);
  });

  testWidgets('central regions hide the side and report both', (tester) async {
    final reports = await _mount(tester);

    await tester.tap(find.text('Com dor'));
    await tester.pump();
    await _tapIn(tester, 0, '5');

    for (final (name, region) in [
      ('Pescoço', BodyRegion.neck),
      ('Meio das costas', BodyRegion.thoracicSpine),
      ('Lombar', BodyRegion.lumbarSpine),
    ]) {
      await _tapIn(tester, 0, name);
      expect(find.text('Esquerdo'), findsNothing, reason: name);
      expect(find.text('Direito'), findsNothing, reason: name);
      expect(find.text('Os dois'), findsNothing, reason: name);
      _expectPain(reports.last!.single, 5, region, BodySide.both, '');
    }

    await _tapIn(tester, 0, 'Quadril');
    expect(find.text('Esquerdo'), findsOneWidget);
  });

  testWidgets('up to three pains can be added and each can be removed', (tester) async {
    final reports = await _mount(tester);

    await tester.tap(find.text('Com dor'));
    await tester.pump();
    await _tapIn(tester, 0, '3');
    await _tapIn(tester, 0, 'Ombro');
    await _tapIn(tester, 0, 'Direito');

    await tester.tap(find.text('Adicionar outra dor'));
    await tester.pump();
    await _tapIn(tester, 1, '8');
    await _tapIn(tester, 1, 'Lombar');

    await tester.tap(find.text('Adicionar outra dor'));
    await tester.pump();
    await _tapIn(tester, 2, '1');
    await _tapIn(tester, 2, 'Quadril');
    await _tapIn(tester, 2, 'Esquerdo');

    // the third is the last one
    expect(find.text('Remover'), findsNWidgets(3));
    expect(find.text('Adicionar outra dor'), findsNothing);
    expect(reports.last, hasLength(3));
    _expectPain(reports.last![0], 3, BodyRegion.shoulder, BodySide.right, '');
    _expectPain(reports.last![1], 8, BodyRegion.lumbarSpine, BodySide.both, '');
    _expectPain(reports.last![2], 1, BodyRegion.hip, BodySide.left, '');

    // removing the middle one keeps the others, in order
    await tester.tap(find.descendant(of: _pain(1), matching: find.text('Remover')));
    await tester.pump();
    expect(find.text('Remover'), findsNWidgets(2));
    expect(find.text('Adicionar outra dor'), findsOneWidget);
    expect(reports.last, hasLength(2));
    _expectPain(reports.last![0], 3, BodyRegion.shoulder, BodySide.right, '');
    _expectPain(reports.last![1], 1, BodyRegion.hip, BodySide.left, '');

    // removing the pains one by one, down to none, is "not answered" again
    await tester.tap(find.descendant(of: _pain(1), matching: find.text('Remover')));
    await tester.pump();
    await tester.tap(find.descendant(of: _pain(0), matching: find.text('Remover')));
    await tester.pump();
    expect(reports.last, isNull);
    expect(find.text('Não respondido'), findsOneWidget);
  });

  testWidgets('shows english texts in an english locale', (tester) async {
    await _mount(tester, locale: const Locale('en'));

    expect(find.text('Not answered'), findsOneWidget);
    expect(find.text('No pain'), findsOneWidget);
    expect(find.text('Não respondido'), findsNothing);
  });
}
