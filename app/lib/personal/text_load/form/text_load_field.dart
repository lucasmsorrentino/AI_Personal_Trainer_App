/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project/>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:collection/collection.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';
import 'package:wger/features/routines/models/log.dart';
import 'package:wger/features/routines/providers/workout_logs_repository.dart';
import 'package:wger/personal/text_load/form/text_load_strings.dart';

/// The text load the given exercise was last done with, in any routine, or
/// null when it never was: what [TextLoadField] opens with once the load unit
/// of the row becomes the unit `texto` (RF-20).
final lastTextLoadProvider = StreamProvider.autoDispose.family<String?, int>(
  (ref, exerciseId) => ref
      .watch(workoutLogRepositoryProvider)
      .watchLogsByExerciseDrift(exerciseId: exerciseId)
      .map(
        (logs) => logs
            .map((log) => log.weightText)
            .firstWhereOrNull((text) => text != null && text.isNotEmpty),
      ),
);

/// A short-text load field (RF-20): the load of a row whose unit is `texto`,
/// e.g. «elástico verde». Sits in the set row in place of the numeric field.
///
/// The field follows [value] when it changes from outside (a seed, a carried
/// load); what the user types goes out through [onChanged], null when the
/// field is empty. The text is capped at `Log.maxWeightTextChars`.
class TextLoadField extends StatefulWidget {
  const TextLoadField({super.key, required this.value, required this.onChanged});

  /// The text load of the row, null when there is none
  final String? value;

  /// The text the user typed, null when the field is empty
  final ValueChanged<String?> onChanged;

  @override
  State<TextLoadField> createState() => _TextLoadFieldState();
}

class _TextLoadFieldState extends State<TextLoadField> {
  late final TextEditingController _controller;

  @override
  void initState() {
    super.initState();
    _controller = TextEditingController(text: widget.value ?? '');
  }

  @override
  void didUpdateWidget(covariant TextLoadField oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.value == oldWidget.value) {
      return;
    }
    // Setting the text notifies the field, which can't rebuild during this
    // build: done after the frame, like the number field of the row
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) {
        return;
      }
      if (_controller.text != (widget.value ?? '')) {
        _controller.text = widget.value ?? '';
      }
    });
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return TextField(
      controller: _controller,
      keyboardType: TextInputType.text,
      maxLength: Log.maxWeightTextChars,
      maxLengthEnforcement: MaxLengthEnforcement.enforced,
      textAlign: TextAlign.center,
      decoration: InputDecoration(
        isDense: true,
        border: const OutlineInputBorder(),
        contentPadding: const EdgeInsets.symmetric(horizontal: 4, vertical: 10),
        hintText: TextLoadStrings.of(context).hint,
        counterText: '',
      ),
      onChanged: (text) => widget.onChanged(text.isEmpty ? null : text),
    );
  }
}
