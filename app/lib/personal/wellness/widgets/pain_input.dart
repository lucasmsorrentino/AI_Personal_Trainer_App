/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:material_ui/material_ui.dart';
import 'package:wger/personal/wellness/data/wellness_models.dart';
import 'package:wger/personal/wellness/widgets/pain_strings.dart';

const _mostPains = 3;
const _longestNote = 100;

/// The regions where "both sides" is the only side there is
const _centralRegions = {
  BodyRegion.neck,
  BodyRegion.thoracicSpine,
  BodyRegion.lumbarSpine,
};

/// A pain being filled in: it only becomes a [Pain] once complete.
class _Draft {
  int? intensity;
  BodyRegion? region;
  BodySide? side;
  final note = TextEditingController();

  _Draft();

  _Draft.from(Pain pain)
    : intensity = pain.intensity,
      region = pain.region,
      side = pain.side {
    note.text = pain.note;
  }

  Pain? get pain {
    if (intensity == null || region == null || side == null) {
      return null;
    }
    return Pain(intensity: intensity!, region: region!, side: side!, note: note.text);
  }
}

/// The field of pains the check-in and the closing use (RF-07, RF-08).
///
/// Starts "not answered". [onChanged] gets null for not answered, an empty
/// list for no pain and the pains otherwise. A pain still missing its
/// intensity, region or side is not reported; with none complete the answer
/// is still null.
class PainInput extends StatefulWidget {
  final ValueChanged<List<Pain>?> onChanged;

  /// What the field shows at first, with the same meaning as [onChanged]
  final List<Pain>? initial;

  const PainInput({super.key, required this.onChanged, this.initial});

  @override
  State<PainInput> createState() => _PainInputState();
}

class _PainInputState extends State<PainInput> {
  /// Null: not answered
  bool? _hasPain;
  final _drafts = <_Draft>[];

  @override
  void initState() {
    super.initState();
    final initial = widget.initial;
    if (initial != null) {
      _hasPain = initial.isNotEmpty;
      _drafts.addAll(initial.map(_Draft.from));
    }
  }

  @override
  void dispose() {
    for (final draft in _drafts) {
      draft.note.dispose();
    }
    super.dispose();
  }

  void _report() {
    final List<Pain>? answer;
    if (_hasPain == null) {
      answer = null;
    } else if (!_hasPain!) {
      answer = const [];
    } else {
      final pains = [for (final draft in _drafts) ?draft.pain];
      answer = pains.isEmpty ? null : pains;
    }
    widget.onChanged(answer);
  }

  void _change(VoidCallback change) {
    setState(change);
    _report();
  }

  void _chooseHasPain(bool? value) => _change(() {
    _hasPain = value;
    if (value ?? false) {
      if (_drafts.isEmpty) {
        _drafts.add(_Draft());
      }
    } else {
      for (final draft in _drafts) {
        draft.note.dispose();
      }
      _drafts.clear();
    }
  });

  void _chooseRegion(_Draft draft, BodyRegion region) => _change(() {
    final wasCentral = _centralRegions.contains(draft.region);
    draft.region = region;
    if (_centralRegions.contains(region)) {
      draft.side = BodySide.both;
    } else if (wasCentral) {
      // the "both" was not the person's choice
      draft.side = null;
    }
  });

  void _remove(int index) => _change(() {
    _drafts.removeAt(index).note.dispose();
    if (_drafts.isEmpty) {
      _hasPain = null;
    }
  });

  @override
  Widget build(BuildContext context) {
    final strings = PainStrings.of(context);

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        SegmentedButton<bool>(
          emptySelectionAllowed: true,
          showSelectedIcon: false,
          selected: {?_hasPain},
          onSelectionChanged: (selection) =>
              _chooseHasPain(selection.isEmpty ? null : selection.first),
          segments: [
            ButtonSegment(value: false, label: Text(strings.noPain)),
            ButtonSegment(value: true, label: Text(strings.withPain)),
          ],
        ),
        if (_hasPain == null)
          Padding(
            padding: const EdgeInsets.only(top: 4),
            child: Text(strings.notAnswered, style: Theme.of(context).textTheme.bodySmall),
          ),
        if (_hasPain ?? false) ...[
          for (var i = 0; i < _drafts.length; i++) _pain(context, strings, i),
          if (_drafts.length < _mostPains)
            TextButton.icon(
              icon: const Icon(Icons.add),
              label: Text(strings.addAnother),
              onPressed: () => _change(() => _drafts.add(_Draft())),
            ),
        ],
      ],
    );
  }

  Widget _pain(BuildContext context, PainStrings strings, int index) {
    final draft = _drafts[index];
    final label = Theme.of(context).textTheme.labelLarge;

    Widget chips<T>(
      Iterable<T> values,
      T? selected,
      String Function(T) text,
      void Function(T) onSelected,
    ) => Wrap(
      spacing: 6,
      children: [
        for (final value in values)
          ChoiceChip(
            label: Text(text(value)),
            selected: value == selected,
            onSelected: (_) => onSelected(value),
          ),
      ],
    );

    return Card(
      key: ValueKey('pain-$index'),
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(strings.intensity, style: label),
            chips<int>(
              List.generate(10, (i) => i + 1),
              draft.intensity,
              (value) => '$value',
              (value) => _change(() => draft.intensity = value),
            ),
            const SizedBox(height: 8),
            Text(strings.region, style: label),
            chips<BodyRegion>(
              BodyRegion.values,
              draft.region,
              strings.regionName,
              (value) => _chooseRegion(draft, value),
            ),
            if (draft.region != null && !_centralRegions.contains(draft.region)) ...[
              const SizedBox(height: 8),
              Text(strings.side, style: label),
              chips<BodySide>(
                BodySide.values,
                draft.side,
                strings.sideName,
                (value) => _change(() => draft.side = value),
              ),
            ],
            const SizedBox(height: 8),
            TextField(
              controller: draft.note,
              maxLength: _longestNote,
              decoration: InputDecoration(labelText: strings.note),
              onChanged: (_) => _report(),
            ),
            Align(
              alignment: Alignment.centerRight,
              child: TextButton(onPressed: () => _remove(index), child: Text(strings.remove)),
            ),
          ],
        ),
      ),
    );
  }
}
