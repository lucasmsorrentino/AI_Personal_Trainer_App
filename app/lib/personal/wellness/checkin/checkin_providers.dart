/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:wger/core/network/auth_credentials_storage.dart';
import 'package:wger/features/measurements/providers/measurement_repository.dart';
import 'package:wger/personal/wellness/data/wellness_repository.dart';

/// The repository the check-in saves through. Tests override it.
final wellnessRepositoryProvider = FutureProvider<WellnessRepository>((ref) async {
  final userId = await ref.read(authCredentialsStorageProvider).dbOwnerUserId();
  if (userId == null) {
    throw StateError('No signed-in user');
  }
  return WellnessRepository(ref.read(measurementRepositoryProvider), userId: userId);
});
