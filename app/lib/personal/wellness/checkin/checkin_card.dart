/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:clock/clock.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:logging/logging.dart';
import 'package:material_ui/material_ui.dart';
import 'package:wger/features/routines/providers/gym_state_notifier.dart';
import 'package:wger/personal/wellness/checkin/checkin_providers.dart';
import 'package:wger/personal/wellness/checkin/checkin_strings.dart';
import 'package:wger/personal/wellness/data/wellness_models.dart';
import 'package:wger/personal/wellness/widgets/pain_input.dart';

final _logger = Logger('CheckIn');

/// What the card remembers between builds: what was saved, until the workout
/// is cleared. It outlives the card, which leaves the tree with the start page.
class CheckInMemory extends ChangeNotifier {
  CheckIn? _saved;
  int _cycle = 0;

  CheckIn? get saved => _saved;

  set saved(CheckIn? value) {
    _saved = value;
    notifyListeners();
  }

  /// Which workout the card belongs to; a reset starts the next one. A save
  /// started in an earlier cycle may finish writing, but its outcome is not
  /// this cycle's, even when the card that started it is gone
  int get cycle => _cycle;

  void reset() {
    _cycle++;
    saved = null;
  }
}

/// The optional pre-workout check-in, a card on the start page. Nothing in it
/// is required and nothing in it holds the workout back.
class CheckInCard extends ConsumerStatefulWidget {
  final CheckInMemory memory;

  const CheckInCard({super.key, required this.memory});

  @override
  ConsumerState<CheckInCard> createState() => _CheckInCardState();
}

class _CheckInCardState extends ConsumerState<CheckInCard> {
  bool _open = false;
  bool _saving = false;
  bool _failed = false;
  int? _sleep;
  int? _energy;
  List<Pain>? _pains;

  /// Changes when the card starts over or lands a save, so the pain field
  /// re-seeds with what was saved, not with what was typed while saving
  int _generation = 0;

  @override
  void initState() {
    super.initState();
    _load(widget.memory.saved);
    widget.memory.addListener(_memoryChanged);
  }

  @override
  void didUpdateWidget(CheckInCard oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.memory != widget.memory) {
      oldWidget.memory.removeListener(_memoryChanged);
      widget.memory.addListener(_memoryChanged);
    }
  }

  @override
  void dispose() {
    widget.memory.removeListener(_memoryChanged);
    super.dispose();
  }

  void _load(CheckIn? checkIn) {
    _sleep = checkIn?.sleep;
    _energy = checkIn?.energy;
    _pains = checkIn?.pains;
  }

  /// A reset starts the card over; a save is handled where it happens
  void _memoryChanged() {
    if (widget.memory.saved == null && mounted) {
      setState(() {
        _open = false;
        _saving = false;
        _failed = false;
        _generation++;
        _load(null);
      });
    }
  }

  bool get _answered => _sleep != null || _energy != null || _pains != null;

  Future<void> _save() async {
    final at = clock.now();
    final checkIn = CheckIn(sleep: _sleep, energy: _energy, pains: _pains);
    final gym = ref.read(gymStateProvider);
    // The card may leave the tree while the repository writes, and its ref
    // with it: what the outcome needs is taken now.
    final memory = widget.memory;
    final container = ProviderScope.containerOf(context, listen: false);
    final cycle = memory.cycle;

    setState(() {
      _saving = true;
      _failed = false;
    });
    try {
      final repository = await container.read(wellnessRepositoryProvider.future);
      await repository.saveCheckIn(
        checkIn,
        at: at,
        routineId: gym.routine.id!,
        dayId: gym.dayId,
      );
      if (cycle != memory.cycle) {
        return;
      }
      memory.saved = checkIn;
      if (mounted) {
        setState(() {
          _saving = false;
          _open = false;
          // What was typed while the repository wrote is gone: reopening
          // shows the answers that were actually saved
          _load(checkIn);
          _generation++;
        });
      }
    } catch (error, stackTrace) {
      _logger.warning('Could not save the check-in', error, stackTrace);
      container.invalidate(wellnessRepositoryProvider);
      if (cycle != memory.cycle) {
        return;
      }
      if (mounted) {
        setState(() {
          _saving = false;
          _failed = true;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final strings = CheckInStrings.of(context);
    final saved = widget.memory.saved;

    return Card(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          ListTile(
            title: Text(strings.title),
            subtitle: !_open && saved != null
                ? Text(
                    strings.saved(
                      sleep: saved.sleep,
                      energy: saved.energy,
                      pains: saved.pains?.length,
                    ),
                  )
                : null,
            trailing: Icon(_open ? Icons.expand_less : Icons.expand_more),
            onTap: () => setState(() => _open = !_open),
          ),
          if (_open)
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  _scale(
                    context,
                    label: strings.sleep,
                    keyName: 'sleep',
                    value: _sleep,
                    low: strings.sleepLow,
                    high: strings.sleepHigh,
                    onChanged: (value) => setState(() => _sleep = value),
                  ),
                  const SizedBox(height: 12),
                  _scale(
                    context,
                    label: strings.energy,
                    keyName: 'energy',
                    value: _energy,
                    low: strings.energyLow,
                    high: strings.energyHigh,
                    onChanged: (value) => setState(() => _energy = value),
                  ),
                  const SizedBox(height: 12),
                  PainInput(
                    key: ValueKey('checkin-pain-$_generation'),
                    initial: _pains,
                    onChanged: (pains) => setState(() => _pains = pains),
                  ),
                  if (_failed)
                    Padding(
                      padding: const EdgeInsets.only(top: 8),
                      child: Text(
                        strings.saveFailed,
                        style: TextStyle(color: Theme.of(context).colorScheme.error),
                      ),
                    ),
                  const SizedBox(height: 12),
                  FilledButton(
                    onPressed: _answered && !_saving ? _save : null,
                    child: Text(strings.save),
                  ),
                ],
              ),
            ),
        ],
      ),
    );
  }

  /// Five options, 1 to 5, one tap each; tapping the chosen one takes it back
  Widget _scale(
    BuildContext context, {
    required String label,
    required String keyName,
    required int? value,
    required String low,
    required String high,
    required ValueChanged<int?> onChanged,
  }) {
    final small = Theme.of(context).textTheme.bodySmall;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label, style: Theme.of(context).textTheme.labelLarge),
        Wrap(
          spacing: 6,
          children: [
            for (var n = 1; n <= 5; n++)
              ChoiceChip(
                key: ValueKey('checkin-$keyName-$n'),
                label: Text('$n'),
                selected: value == n,
                onSelected: (selected) => onChanged(selected ? n : null),
              ),
          ],
        ),
        Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            Text(low, style: small),
            Text(high, style: small),
          ],
        ),
      ],
    );
  }
}
