/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

/// What carries the weight in a free-weight exercise (RF-03, SPEC-004
/// version 3). It says what the number of the load means: in a dumbbell and
/// in a kettlebell it is the weight of each one; on the barbell it is the
/// total, counting the bar.
enum Implement {
  /// `barra`
  barbell,

  /// `1 halter`
  oneDumbbell,

  /// `2 halteres`
  twoDumbbells,

  /// `kettlebell`
  kettlebell,

  /// A dumbbell without saying how many: only what the wger equipment of the
  /// exercise gives, never what a note says.
  dumbbell,
}
