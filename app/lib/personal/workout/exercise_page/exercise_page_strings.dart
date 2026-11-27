/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter/widgets.dart';
import 'package:wger/personal/l10n/personal_locale.dart';

/// Os textos da tela do exercício, em português e inglês
/// (convenção de `lib/personal/l10n/README.md`).
abstract class ExercisePageStrings {
  factory ExercisePageStrings.of(BuildContext context) => localized(
    context,
    pt: const _ExercisePageStringsPt(),
    en: const _ExercisePageStringsEn(),
  );

  const ExercisePageStrings._();

  /// Título da coluna do número da série.
  String get setColumn;

  /// Título da coluna das repetições.
  String get repsColumn;

  /// Título da coluna da carga.
  String get loadColumn;

  /// Título da coluna do RiR.
  String get rirColumn;

  /// Antes do número de uma série do lado esquerdo.
  String get left;

  /// Antes do número de uma série do lado direito.
  String get right;

  /// A linha com as séries do treino anterior de um exercício; [exercise]
  /// só numa tela com mais de um exercício.
  String lastTime(String date, String sets, {String? exercise});

  /// A linha «Última vez» enquanto as séries anteriores são lidas.
  String lastTimeLoading({String? exercise});

  /// A linha «Última vez» quando as séries anteriores não puderam ser lidas.
  String lastTimeFailed({String? exercise});

  /// No lugar dos campos de uma linha, enquanto a última série do exercício
  /// é lida («valores da última série»).
  String get rowLoading;

  /// O aviso quando a última série do exercício não pôde ser lida
  /// («valores da última série»): as linhas começam com o plano.
  String stickyFailed({String? exercise});

  /// A dica da unidade da carga enquanto as unidades são lidas.
  String get unitsLoading;

  /// A dica da unidade da carga quando as unidades não puderam ser lidas.
  String get unitsFailed;

  /// O botão que aparece com todas as linhas marcadas.
  String get nextExercise;

  /// A dica do check de uma linha ainda não marcada.
  String get checkSet;

  /// A dica do check de uma linha marcada.
  String get setDone;

  /// A dica do check de uma linha marcada com um valor mudado.
  String get saveChange;

  /// O aviso quando a série não pôde ser gravada.
  String get saveFailed;

  /// A dica do botão da unidade da carga.
  String get loadUnit;
}

class _ExercisePageStringsPt extends ExercisePageStrings {
  const _ExercisePageStringsPt() : super._();

  @override
  String get setColumn => 'Série';

  @override
  String get repsColumn => 'Reps';

  @override
  String get loadColumn => 'Carga';

  @override
  String get rirColumn => 'RiR';

  @override
  String get left => 'Esq.';

  @override
  String get right => 'Dir.';

  @override
  String lastTime(String date, String sets, {String? exercise}) =>
      exercise == null ? 'Última vez ($date): $sets' : '$exercise · última vez ($date): $sets';

  @override
  String lastTimeLoading({String? exercise}) =>
      exercise == null ? 'Última vez: carregando…' : '$exercise · última vez: carregando…';

  @override
  String lastTimeFailed({String? exercise}) => exercise == null
      ? 'Última vez: não deu para ler as séries anteriores.'
      : '$exercise · última vez: não deu para ler as séries anteriores.';

  @override
  String get rowLoading => 'Carregando a última série…';

  @override
  String stickyFailed({String? exercise}) => exercise == null
      ? 'Não deu para ler a última série; as linhas começam com o plano.'
      : '$exercise: não deu para ler a última série; as linhas começam com o plano.';

  @override
  String get unitsLoading => 'Carregando as unidades…';

  @override
  String get unitsFailed => 'Não deu para ler as unidades.';

  @override
  String get nextExercise => 'Próximo exercício';

  @override
  String get checkSet => 'Marcar a série';

  @override
  String get setDone => 'Série feita';

  @override
  String get saveChange => 'Salvar';

  @override
  String get saveFailed => 'Não deu para salvar a série. Tente de novo.';

  @override
  String get loadUnit => 'Unidade da carga';
}

class _ExercisePageStringsEn extends ExercisePageStrings {
  const _ExercisePageStringsEn() : super._();

  @override
  String get setColumn => 'Set';

  @override
  String get repsColumn => 'Reps';

  @override
  String get loadColumn => 'Load';

  @override
  String get rirColumn => 'RiR';

  @override
  String get left => 'L';

  @override
  String get right => 'R';

  @override
  String lastTime(String date, String sets, {String? exercise}) =>
      exercise == null ? 'Last time ($date): $sets' : '$exercise · last time ($date): $sets';

  @override
  String lastTimeLoading({String? exercise}) =>
      exercise == null ? 'Last time: loading…' : '$exercise · last time: loading…';

  @override
  String lastTimeFailed({String? exercise}) => exercise == null
      ? 'Last time: could not read the earlier sets.'
      : '$exercise · last time: could not read the earlier sets.';

  @override
  String get rowLoading => 'Loading the last set…';

  @override
  String stickyFailed({String? exercise}) => exercise == null
      ? 'Could not read the last set; the rows start with the plan.'
      : '$exercise: could not read the last set; the rows start with the plan.';

  @override
  String get unitsLoading => 'Loading the units…';

  @override
  String get unitsFailed => 'Could not read the units.';

  @override
  String get nextExercise => 'Next exercise';

  @override
  String get checkSet => 'Check the set';

  @override
  String get setDone => 'Set done';

  @override
  String get saveChange => 'Save';

  @override
  String get saveFailed => 'Could not save the set. Try again.';

  @override
  String get loadUnit => 'Load unit';
}
