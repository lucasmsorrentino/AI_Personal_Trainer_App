/*
 * This file is part of wger Workout Manager <https://github.com/wger-project>.
 * Copyright (c) 2026 - 2026 wger Team
 *
 * wger Workout Manager is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as published by
 * the Free Software Foundation, either version 3 of the License, or
 * (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU Affero General Public License for more details.
 *
 * You should have received a copy of the GNU Affero General Public License
 * along with this program.  If not, see <http://www.gnu.org/licenses/>.
 */

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:logging/logging.dart';
import 'package:material_ui/material_ui.dart';
import 'package:wger/core/i18n.dart';
import 'package:wger/core/snackbar.dart';
import 'package:wger/features/routines/models/log.dart';
import 'package:wger/features/routines/models/repetition_unit.dart';
import 'package:wger/features/routines/models/weight_unit.dart';
import 'package:wger/features/routines/providers/routines_notifier.dart';
import 'package:wger/features/routines/providers/workout_logs_notifier.dart';
import 'package:wger/features/routines/widgets/forms/repetitions.dart';
import 'package:wger/features/routines/widgets/forms/rir.dart';
import 'package:wger/features/routines/widgets/forms/weight.dart';
import 'package:wger/l10n/generated/app_localizations.dart';
// PERSONAL: T-139 — o campo e a validação da carga em texto (RF-20), de lib/personal/
import 'package:wger/personal/text_load/form/text_load_field.dart';
import 'package:wger/personal/workout/exercise_page/parts/row_validation.dart';

/// Show the edit dialog for the given [log].
///
/// Returns when the dialog is dismissed (either via cancel or after a
/// successful save).
Future<void> showLogEditDialog(BuildContext context, Log log) {
  return showDialog<void>(
    context: context,
    builder: (_) => LogEditDialog(log: log),
  );
}

/// Edit form for an already-existing [Log].
///
/// Holds local state for the editable fields so the original log is only
/// touched when the user confirms. Mirrors the gym-mode log form layout
/// (compact reps + weight by default, expanded units + RiR behind a
/// switch) and reuses the controlled input widgets from
/// `lib/widgets/routines/forms/`.
class LogEditDialog extends ConsumerStatefulWidget {
  final Log log;

  const LogEditDialog({super.key, required this.log});

  @override
  ConsumerState<LogEditDialog> createState() => _LogEditDialogState();
}

class _LogEditDialogState extends ConsumerState<LogEditDialog> {
  final _logger = Logger('LogEditDialog');
  final _form = GlobalKey<FormState>();

  // Editable draft state. Only applied to the original log on save, so a
  // cancel leaves the original untouched.
  num? _repetitions;
  num? _weight;
  num? _rir;
  RepetitionUnit? _repetitionUnit;
  WeightUnit? _weightUnit;

  // PERSONAL: T-139 — a carga em texto (RF-20) é editável como o peso
  String? _weightText;

  bool _saving = false;

  @override
  void initState() {
    super.initState();
    _repetitions = widget.log.repetitions;
    _weight = widget.log.weight;
    _rir = widget.log.rir;
    _repetitionUnit = widget.log.repetitionsUnitObj;
    _weightUnit = widget.log.weightUnitObj;
    _weightText = widget.log.weightText;
  }

  // PERSONAL: T-139 — escolher a unidade `texto` (RF-20) derruba o peso, e
  // voltar a uma unidade numérica derruba o texto: gravado fica só um dos dois
  void _onWeightUnitChanged(WeightUnit? unit) {
    if (unit == null) {
      return;
    }
    setState(() {
      if (isTextWeightUnit(unit)) {
        _weight = null;
      } else {
        _weightText = null;
      }
      _weightUnit = unit;
    });
  }

  Future<void> _onSave() async {
    if (!(_form.currentState?.validate() ?? false)) {
      return;
    }
    _form.currentState!.save();

    // copyWith falls back to the old value on null, so the fields the user can
    // clear are assigned directly
    final updated =
        widget.log.copyWith(
            repetitionsUnitObj: _repetitionUnit,
            weightUnitObj: _weightUnit,
          )
          ..repetitions = _repetitions
          ..weight = _weight
          ..rir = _rir
          // PERSONAL: T-139 — o texto editado substitui o da série (RF-20)
          ..weightText = _weightText;

    // PERSONAL: T-139 — a regra da linha da série: com a unidade `texto` a
    // carga é o texto, e ele não pode ficar vazio (RF-20); nas outras, a
    // validação cruzada de sempre
    final error = rowError(context, updated);
    if (error != null) {
      showSnackbar(context, error);
      return;
    }

    setState(() => _saving = true);

    final i18n = AppLocalizations.of(context);

    try {
      await ref.read(workoutLogProvider).updateEntry(updated);
      if (!mounted) {
        return;
      }
      showSnackbar(
        context,
        i18n.successfullySaved,
        center: true,
        duration: const Duration(seconds: 2),
      );
      Navigator.of(context).pop();
    } catch (error, stack) {
      _logger.warning('Could not update log ${widget.log.id}', error, stack);
      if (mounted) {
        setState(() => _saving = false);
      }
      rethrow;
    }
  }

  @override
  Widget build(BuildContext context) {
    final i18n = AppLocalizations.of(context);

    return AlertDialog(
      contentPadding: const EdgeInsets.symmetric(horizontal: 10),
      title: Text(i18n.edit),
      content: Form(
        key: _form,
        child: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              RepetitionInputWidget(
                key: const ValueKey('edit-reps-widget'),
                value: _repetitions,
                onChanged: (v) => setState(() => _repetitions = v),
                unit: _repetitionUnit,
                onUnitChanged: (v) => setState(() => _repetitionUnit = v),
              ),
              const SizedBox(height: 12),
              // PERSONAL: T-139 — com a unidade `texto` (RF-20) a carga é um
              // texto curto no campo da tela do treino, e o menu das unidades
              // fica ao lado; nas outras unidades, o campo numérico de sempre
              if (isTextWeightUnit(_weightUnit))
                Row(
                  children: [
                    Expanded(
                      child: TextLoadField(
                        key: const ValueKey('edit-text-load-widget'),
                        value: _weightText,
                        onChanged: (text) => setState(() => _weightText = text),
                      ),
                    ),
                    _textUnitMenu(context),
                  ],
                )
              else
                WeightInputWidget(
                  key: const ValueKey('edit-weight-widget'),
                  value: _weight,
                  onChanged: (v) => setState(() => _weight = v),
                  unit: _weightUnit,
                  onUnitChanged: _onWeightUnitChanged,
                ),
              const SizedBox(height: 12),
              RiRInputWidget(
                key: const ValueKey('edit-rir-widget'),
                _rir,
                onChanged: (v) => setState(() {
                  _rir = v.isEmpty ? null : num.parse(v);
                }),
              ),
            ],
          ),
        ),
      ),
      actions: [
        TextButton(
          key: const ValueKey('edit-cancel-button'),
          onPressed: _saving ? null : () => Navigator.of(context).pop(),
          child: Text(MaterialLocalizations.of(context).cancelButtonLabel),
        ),
        FilledButton(
          key: const ValueKey('edit-save-button'),
          onPressed: _saving ? null : _onSave,
          child: Text(i18n.save),
        ),
      ],
    );
  }

  // PERSONAL: T-139 — o menu das unidades ao lado do campo de texto, no
  // padrão da célula da carga da tela do treino (RF-20)
  Widget _textUnitMenu(BuildContext context) {
    final unitName = _weightUnit == null
        ? ''
        : getServerStringTranslation(_weightUnit!.name, context);
    final units = ref.watch(routineWeightUnitProvider).asData?.value ?? const <WeightUnit>[];
    final label = Padding(
      padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 12),
      child: Text(unitName),
    );
    if (units.isEmpty) {
      // Still reading the units, or the read failed: the unit of the set
      // stays, without the menu
      return label;
    }
    return PopupMenuButton<WeightUnit>(
      key: const ValueKey('edit-weight-unit-menu'),
      tooltip: AppLocalizations.of(context).weightUnit,
      onSelected: _onWeightUnitChanged,
      itemBuilder: (context) => [
        for (final unit in units)
          PopupMenuItem<WeightUnit>(
            value: unit,
            child: Text(getServerStringTranslation(unit.name, context)),
          ),
      ],
      child: label,
    );
  }
}
