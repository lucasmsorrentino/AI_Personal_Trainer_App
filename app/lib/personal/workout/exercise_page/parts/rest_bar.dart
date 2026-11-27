/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'dart:async';

import 'package:clock/clock.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart';
import 'package:wger/personal/workout/exercise_page/exercise_rows.dart';
import 'package:wger/personal/workout/rest/rest_provider.dart';
import 'package:wger/personal/workout/rest/rest_strings.dart';

/// The rest after the set of [row], below the row: only on the row that
/// started the running rest. Shows a bar that fills with the time, the time
/// left, the label of a transition and nothing else; there are no buttons —
/// tapping it ends the rest, without an alert (RF-04).
///
/// The space of the bar is in every row, with a rest running and without:
/// one line under the fields, empty when there is nothing to show. A rest
/// that starts, that moves to another row or that ends moves no check of
/// place (RF-03: one tap, where the check was when the person looked). The
/// bar is one line in every case — the label of the transition shares the
/// line with the bar and the time —, so the transition takes no more space
/// than any other rest.
class RestBar extends ConsumerStatefulWidget {
  const RestBar({super.key, required this.row});

  final SetRowInfo row;

  @override
  ConsumerState<RestBar> createState() => _RestBarState();
}

class _RestBarState extends ConsumerState<RestBar> {
  /// The once-a-second rebuild while the bar shows, as the wger timers do
  Timer? _uiTimer;

  @override
  void initState() {
    super.initState();
    ref.listenManual(restProvider.select((rest) => rest?.setKey), (_, setKey) {
      _syncTicker(setKey);
    });
    _syncTicker(ref.read(restProvider)?.setKey);
  }

  @override
  void dispose() {
    _uiTimer?.cancel();
    super.dispose();
  }

  void _syncTicker(String? activeKey) {
    final showing = activeKey == widget.row.key;
    if (showing && _uiTimer == null) {
      _uiTimer = Timer.periodic(const Duration(seconds: 1), (_) {
        if (mounted) {
          setState(() {});
        }
      });
    } else if (!showing && _uiTimer != null) {
      _uiTimer!.cancel();
      _uiTimer = null;
    }
  }

  @override
  Widget build(BuildContext context) {
    final rest = ref.watch(restProvider);
    // The rest running on this row, null when there is nothing to show here
    final running = rest?.setKey == widget.row.key ? rest : null;
    final theme = Theme.of(context);
    final timeStyle = theme.textTheme.titleSmall?.copyWith(color: theme.colorScheme.primary);

    final left = running?.endsAt.difference(clock.now()) ?? Duration.zero;
    // Rounded up, so the first second shows the whole rest and the drifting
    // milliseconds of a rebuild do not eat into it
    final secondsLeft = left.isNegative ? 0 : (left.inMilliseconds / 1000).ceil();
    final progress = running == null
        ? 0.0
        : (clock.now().difference(running.startedAt).inMilliseconds /
                  running.duration.inMilliseconds)
              .clamp(0.0, 1.0);

    // The same line with a rest and without. Without one the time is a
    // space: a text with only a space keeps the exact height of the line at
    // every font scale (an empty one is a pixel off at some), so the space
    // of the bar follows the font of the phone as the bar does
    final line = Row(
      children: [
        if (running?.transition ?? false) ...[
          // Up to three quarters of the line: with a narrow screen or a large
          // font the label is cut with «…», and the bar keeps its quarter
          Flexible(
            flex: 3,
            child: Text(
              RestStrings.of(context).transitionLabel,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: theme.textTheme.bodySmall?.copyWith(color: theme.hintColor),
            ),
          ),
          const SizedBox(width: 8),
        ],
        Expanded(
          child: SizedBox(
            height: 6,
            child: running == null
                ? const SizedBox.shrink()
                : LinearProgressIndicator(value: progress),
          ),
        ),
        const SizedBox(width: 8),
        Text(
          running == null
              ? ' '
              : DateFormat('m:ss').format(DateTime(2000, 1, 1).add(Duration(seconds: secondsLeft))),
          style: timeStyle,
        ),
      ],
    );

    return Padding(
      padding: const EdgeInsets.only(top: 6),
      child: running == null
          ? ExcludeSemantics(child: line)
          : GestureDetector(
              key: ValueKey('rest-bar-${widget.row.key}'),
              behavior: HitTestBehavior.opaque,
              onTap: () => ref.read(restProvider.notifier).end(),
              child: line,
            ),
    );
  }
}
