/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project/>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:wger/core/consts.dart';
import 'package:wger/database/powersync/database.dart';
import 'package:wger/database/powersync/tables/routines.dart';
import 'package:wger/features/exercises/models/category.dart';
import 'package:wger/features/exercises/models/exercise.dart';
import 'package:wger/features/routines/models/log.dart';
import 'package:wger/features/routines/models/repetition_unit.dart';
import 'package:wger/features/routines/models/set_config_data.dart';
import 'package:wger/features/routines/models/weight_unit.dart';
import 'package:wger/features/routines/providers/gym_log_notifier.dart';
import 'package:wger/features/routines/providers/workout_logs_notifier.dart';
import 'package:wger/features/routines/providers/workout_logs_repository.dart';
import 'package:wger/features/routines/validators.dart';
import 'package:wger/features/routines/widgets/logs/log_edit_dialog.dart';
import 'package:wger/l10n/generated/app_localizations.dart';
import 'package:wger/l10n/generated/app_localizations_en.dart';
import 'package:wger/l10n/localizations_delegates.dart';
import 'package:wger/powersync/api_client.dart';
import 'package:wger/powersync/connector.dart';

import '../../../helpers/in_memory_drift.dart';

void main() {
  // Carga em texto (RF-20, decisão do dono de 16/11/2026): a série carrega
  // «elástico verde» em vez de «20 kg». Os oráculos são literais escritos à
  // mão, como a pessoa leria no caderno do treino.
  const elastic = 'elástico verde';
  const textUnit = WeightUnit(id: 90, name: 'texto');
  const reps = RepetitionUnit(id: REP_UNIT_REPETITIONS_ID, name: 'Repetitions');
  const seconds = RepetitionUnit(id: 3, name: 'Seconds');

  late DriftPowersyncDatabase db;
  late WorkoutLogRepository repo;

  setUp(() async {
    db = await openTestDatabase();
    repo = WorkoutLogRepository(db);
  });

  tearDown(() async {
    await db.close();
  });

  Log makeTextLog({String? text = elastic, String id = 'log-1', DateTime? date}) {
    return Log(
      id: id,
      exerciseId: 1,
      routineId: 100,
      weight: null,
      weightUnitId: textUnit.id,
      weightUnitObj: textUnit,
      weightText: text,
      repetitions: 12,
      repetitionsUnitId: reps.id,
      repetitionsUnitObj: reps,
      date: date ?? DateTime.utc(2026, 11, 18, 10),
    );
  }

  Future<Log> readBack(String id) async => (await repo.getLogsByIds([id])).single;

  group('stored and read back', () {
    test('a set with a text load is stored and read back', () async {
      final log = makeTextLog();
      await repo.addLocalDrift(log);

      final read = await readBack(log.id!);
      expect(read.weightText, elastic);
      expect(read.weight, isNull);
    });

    test('clearing the text load clears the stored column', () async {
      final log = makeTextLog();
      await repo.addLocalDrift(log);
      expect((await readBack(log.id!)).weightText, elastic);

      // The edit flow copies the log and clears the text: the update has to
      // erase the column, not leave yesterday's text behind
      final cleared = (await readBack(log.id!)).copyWith(weightText: null);
      await repo.updateLocalDrift(cleared);

      expect((await readBack(log.id!)).weightText, isNull);
    });

    test('editing another field keeps the stored text load', () async {
      final log = makeTextLog();
      await repo.addLocalDrift(log);

      // copyWith without weightText is «leave it as it is», not «clear it»
      await repo.updateLocalDrift((await readBack(log.id!)).copyWith(repetitions: 15));

      final read = await readBack(log.id!);
      expect(read.repetitions, 15);
      expect(read.weightText, elastic);
    });

    test('editing another field in the set form keeps the text load', () {
      final container = ProviderContainer.test();
      final form = container.read(gymLogProvider.notifier);
      form.setLog(makeTextLog());

      form.setRepetitions(10);
      form.setRepetitionUnit(seconds);

      final edited = container.read(gymLogProvider)!;
      expect(edited.repetitions, 10);
      expect(edited.weightText, elastic);
    });

    test('an old row without the column reads as no text', () async {
      // A row replicated before the column existed: its ps_data has no
      // `weight_text` key, so the column reads NULL and the set works as today
      await db.customStatement(
        'INSERT INTO manager_workoutlog (id, exercise_id, routine_id, date, repetitions, repetitions_unit_id, weight, weight_unit_id) '
        "VALUES ('old-row', 1, 100, '2026-01-10 10:00:00', 12, 1, 20, 1)",
      );

      final read = await readBack('old-row');

      expect(read.weightText, isNull);
      expect(read.repetitions, 12);
      expect(read.weight, 20);
    });

    test('a set built from the plan starts with no text', () {
      const exercise = Exercise(
        id: 1,
        uuid: 'test-uuid',
        category: ExerciseCategory(id: 1, name: 'Test'),
      );
      final setConfig = SetConfigData(
        exerciseId: exercise.id,
        slotEntryId: 7,
        exercise: exercise,
      );

      expect(Log.fromSetConfigData(setConfig).weightText, isNull);
    });
  });

  group('upload', () {
    test('the upload payload carries weight_text', () async {
      final log = makeTextLog();
      await repo.addLocalDrift(log);

      // What PowerSync hands the connector: the sync-schema columns of the row
      // that was written. A column missing from the sync schema never reaches
      // the upload, so this is the seam that proves the key travels.
      final row = (await db.customSelect('SELECT * FROM manager_workoutlog').get()).single.data;
      final opData = {
        for (final column in PowersyncWorkoutLogTable.columns) column.name: row[column.name],
      };

      final connector = DjangoConnector(
        baseUrl: 'http://example.invalid',
        apiClient: ApiClient('http://example.invalid'),
      );
      final payload = connector.genericTransform('manager_workoutlog', opData, log.id!);

      expect(payload['weight_text'], elastic);
    });
  });

  group('repText', () {
    Future<String> repTextOf(WidgetTester tester, Log log) async {
      late BuildContext captured;
      await tester.pumpWidget(
        MaterialApp(
          localizationsDelegates: appLocalizationsDelegates,
          supportedLocales: AppLocalizations.supportedLocales,
          locale: const Locale('en'),
          home: Builder(
            builder: (context) {
              captured = context;
              return const Scaffold(body: SizedBox());
            },
          ),
        ),
      );
      return log.repText(captured);
    }

    testWidgets('repText shows the text in place of weight and unit', (tester) async {
      final log = makeTextLog();

      expect(await repTextOf(tester, log), '12 × elástico verde');
    });

    testWidgets('repText keeps the RiR line and the seconds unit', (tester) async {
      final log = makeTextLog(text: 'polia no furo 7')
        ..repetitions = 30
        ..repetitionsUnitId = seconds.id
        ..repetitionsUnitObj = seconds
        ..rir = 2;

      // The RiR stays on its own line exactly as today: the space before the
      // newline is what repTextNoNl turns into «... (2 RiR)»
      expect(await repTextOf(tester, log), '30 Seconds × polia no furo 7 \n(2 RiR)');
    });

    testWidgets('a set without text shows exactly what it showed before', (tester) async {
      final log = Log(
        exerciseId: 1,
        weight: 20,
        weightUnitId: 1,
        weightUnitObj: const WeightUnit(id: 1, name: 'kg'),
        repetitions: 12,
        repetitionsUnitId: reps.id,
        repetitionsUnitObj: reps,
        date: DateTime.utc(2026, 11, 18),
      );

      expect(await repTextOf(tester, log), '12 × 20 kg');
    });
  });

  group('text load unit', () {
    test('isTextWeightUnit is true only for the unit named texto', () {
      expect(isTextWeightUnit(textUnit), isTrue);
      expect(isTextWeightUnit(const WeightUnit(id: 1, name: 'kg')), isFalse);
      // The server ships the exact name `texto`, case matters
      expect(isTextWeightUnit(const WeightUnit(id: 91, name: 'Texto')), isFalse);
      expect(isTextWeightUnit(null), isFalse);
    });

    test('the text load is capped at 60 characters', () {
      // RF-20: «texto curto, de até 60 caracteres»
      expect(Log.maxWeightTextChars, 60);
    });
  });

  group('completeness', () {
    test('a set with only a text load is complete', () {
      // Today's rule asks for repetitions or weight; a text load counts as
      // the weight (RF-20)
      expect(
        isWorkoutLogComplete(repetitions: null, weight: null, weightText: elastic),
        isTrue,
      );
    });

    test('the form validation accepts a set with only a text load', () {
      expect(
        validateWorkoutLogCrossField(
          repetitions: null,
          weight: null,
          weightText: elastic,
          i18n: AppLocalizationsEn(),
        ),
        isNull,
      );
    });

    test('the form validation still refuses a set with nothing', () {
      final i18n = AppLocalizationsEn();

      expect(
        validateWorkoutLogCrossField(repetitions: null, weight: null, i18n: i18n),
        i18n.weightOrRepsRequired,
      );
      expect(
        validateWorkoutLogCrossField(
          repetitions: null,
          weight: null,
          weightText: '',
          i18n: i18n,
        ),
        i18n.weightOrRepsRequired,
      );
    });
  });

  group('past sets', () {
    late ProviderContainer container;

    setUp(() {
      container = ProviderContainer.test(
        overrides: [workoutLogRepositoryProvider.overrideWithValue(repo)],
      );
    });

    /// The past sets of the exercise as the set screen lists them, newest first
    Future<List<String>> pastSets() async {
      final provider = pastExerciseLogsProvider(routineId: 100, exerciseId: 1);
      container.listen(provider, (_, _) {});
      final logs = await container.read(provider.future);
      return logs.map((l) => l.weightText ?? 'numeric ${l.weight}').toList();
    }

    test('sets with different text loads all stay in the list', () async {
      await repo.addLocalDrift(
        makeTextLog(id: 'blue', text: 'elástico azul', date: DateTime.utc(2026, 11, 18)),
      );
      await repo.addLocalDrift(makeTextLog(id: 'green', date: DateTime.utc(2026, 11, 17)));

      expect(await pastSets(), ['elástico azul', 'elástico verde']);
    });

    test('sets with the same text load and values are listed once', () async {
      await repo.addLocalDrift(makeTextLog(id: 'new', date: DateTime.utc(2026, 11, 18)));
      await repo.addLocalDrift(makeTextLog(id: 'old', date: DateTime.utc(2026, 11, 10)));

      expect(await pastSets(), ['elástico verde']);
    });

    test('a numeric set is listed next to a text one', () async {
      await repo.addLocalDrift(makeTextLog(id: 'text', date: DateTime.utc(2026, 11, 18)));
      await repo.addLocalDrift(
        Log(
          id: 'numeric',
          exerciseId: 1,
          routineId: 100,
          weight: 20,
          weightUnitId: 1,
          repetitions: 12,
          repetitionsUnitId: reps.id,
          date: DateTime.utc(2026, 11, 17),
        ),
      );

      expect(await pastSets(), ['elástico verde', 'numeric 20.0']);
    });
  });

  group('edit dialog', () {
    late _RecordingRepository recorder;

    setUp(() {
      recorder = _RecordingRepository();
    });

    Future<void> pumpDialog(WidgetTester tester, Log log) async {
      await tester.pumpWidget(
        ProviderScope(
          overrides: [workoutLogRepositoryProvider.overrideWithValue(recorder)],
          child: MaterialApp(
            localizationsDelegates: appLocalizationsDelegates,
            supportedLocales: AppLocalizations.supportedLocales,
            locale: const Locale('en'),
            home: Scaffold(body: LogEditDialog(log: log)),
          ),
        ),
      );
      await tester.pumpAndSettle();
    }

    testWidgets('saving a set with only a text load keeps the text', (tester) async {
      await pumpDialog(tester, makeTextLog()..repetitions = null);

      await tester.tap(find.byKey(const ValueKey('edit-save-button')));
      await tester.pumpAndSettle();

      expect(recorder.updated, hasLength(1));
      expect(recorder.updated.single.weightText, elastic);
      expect(recorder.updated.single.repetitions, isNull);
    });

    testWidgets('saving a set with nothing in it is refused', (tester) async {
      await pumpDialog(tester, makeTextLog(text: null)..repetitions = null);

      await tester.tap(find.byKey(const ValueKey('edit-save-button')));
      await tester.pumpAndSettle();

      expect(recorder.updated, isEmpty);
    });
  });
}

/// Stands in for the database at the edge of the edit dialog: it only records
/// what the dialog asks to update.
class _RecordingRepository extends Fake implements WorkoutLogRepository {
  final updated = <Log>[];

  @override
  Future<void> updateLocalDrift(Log log) async => updated.add(log);
}
