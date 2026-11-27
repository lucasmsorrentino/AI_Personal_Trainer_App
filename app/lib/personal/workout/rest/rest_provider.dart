/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'dart:async';

import 'package:clock/clock.dart';
import 'package:flutter/services.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:wger/features/routines/providers/gym_state_notifier.dart';

const _backgroundStates = {
  AppLifecycleState.hidden,
  AppLifecycleState.paused,
  AppLifecycleState.detached,
};

/// Whether the app is out of view (hidden, paused or detached): no short
/// vibration then, the notice of the background covers the alert.
bool appIsInBackground() => _backgroundStates.contains(WidgetsBinding.instance.lifecycleState);

/// The rest that is running: started by a check, read back from the clock.
class RestRunning {
  const RestRunning({
    required this.setKey,
    required this.startedAt,
    required this.duration,
    required this.transition,
  });

  /// The key of the log slot page of the set that started the rest, the row
  /// whose bar shows it
  final String setKey;

  /// The moment the rest started, what is left is counted from here
  final DateTime startedAt;

  final Duration duration;

  /// Whether this is the transition to the next exercise
  final bool transition;

  DateTime get endsAt => startedAt.add(duration);
}

/// The rest of the exercise screen that is running, null without one
/// (RF-04). The start and the duration live here; what is left is calculated
/// from them with the clock, so closing the screen, leaving the app and
/// coming back still show the right time.
final restProvider = NotifierProvider<RestNotifier, RestRunning?>(RestNotifier.new);

class RestNotifier extends Notifier<RestRunning?> {
  Timer? _endTimer;
  bool _endedByTime = false;

  /// Whether the last rest left by running out, and not by being ended or
  /// replaced: the notice scheduled for that very moment is then the alert,
  /// and nothing may cancel it.
  bool get endedByTime => _endedByTime;

  @override
  RestRunning? build() {
    ref.onDispose(() => _endTimer?.cancel());
    return null;
  }

  /// Makes a new rest run for [setKey], counted from [startedAt] (now by
  /// default); it replaces whatever is running. A rest that already ran out
  /// by now does not start: nothing runs then, and there is no alert.
  void start({
    required String setKey,
    required Duration duration,
    required bool transition,
    DateTime? startedAt,
  }) {
    final from = startedAt ?? clock.now();
    final left = from.add(duration).difference(clock.now());
    _endTimer?.cancel();
    _endTimer = null;
    _endedByTime = false;
    if (left <= Duration.zero) {
      if (state != null) {
        state = null;
      }
      return;
    }
    state = RestRunning(
      setKey: setKey,
      startedAt: from,
      duration: duration,
      transition: transition,
    );
    _endTimer = Timer(left, _onEnded);
  }

  /// Ends the running rest without the alert of its end.
  void end() {
    _endTimer?.cancel();
    _endTimer = null;
    _endedByTime = false;
    if (state != null) {
      state = null;
    }
  }

  /// The rest ran out: the bar is gone and, with the end alert on and the
  /// app in view, one short vibration. With the app out of view the notice
  /// scheduled for this moment says it instead.
  void _onEnded() {
    _endTimer = null;
    final alert = ref.read(gymStateProvider).alertOnCountdownEnd;
    _endedByTime = true;
    state = null;
    if (alert && !appIsInBackground()) {
      HapticFeedback.vibrate();
    }
  }
}
