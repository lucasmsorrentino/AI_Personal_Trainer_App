/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';
import 'package:wger/personal/wellness/closing/closing_providers.dart';
import 'package:wger/personal/wellness/closing/closing_strings.dart';
import 'package:wger/personal/wellness/widgets/pain_input.dart';

/// The closing questions above the session form: overall effort, 0 to 10, and
/// pains. Nothing in it is required; what is answered lives in
/// [closingDraftProvider].
class ClosingSection extends ConsumerWidget {
  const ClosingSection({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final strings = ClosingStrings.of(context);
    final draft = ref.watch(closingDraftProvider);
    final notifier = ref.read(closingDraftProvider.notifier);
    final theme = Theme.of(context);

    // The page puts its sections in a column, between an empty space and the
    // form. Taking nearly all of that space (the empty one keeps a sliver), the
    // section sits at the bottom, right above the form, when it fits, and when
    // it does not (a pain open, a small screen, the keyboard) it scrolls inside
    // what is left, so the form is never pushed out of reach
    return Flexible(
      flex: 1000,
      fit: FlexFit.tight,
      child: Align(
        alignment: Alignment.bottomCenter,
        child: SingleChildScrollView(
          padding: const EdgeInsets.symmetric(horizontal: 15, vertical: 8),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(strings.effort, style: theme.textTheme.labelLarge),
              // One tap each; tapping the chosen one takes it back
              Wrap(
                spacing: 6,
                children: [
                  for (var n = 0; n <= 10; n++)
                    ChoiceChip(
                      key: ValueKey('closing-effort-$n'),
                      label: Text('$n'),
                      selected: draft.effort == n,
                      onSelected: (selected) => notifier.setEffort(selected ? n : null),
                    ),
                ],
              ),
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  Text(strings.effortLow, style: theme.textTheme.bodySmall),
                  Text(strings.effortHigh, style: theme.textTheme.bodySmall),
                ],
              ),
              const SizedBox(height: 12),
              Text(strings.pains, style: theme.textTheme.labelLarge),
              PainInput(initial: draft.pains, onChanged: notifier.setPains),
            ],
          ),
        ),
      ),
    );
  }
}
