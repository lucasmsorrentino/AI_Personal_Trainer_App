/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter/widgets.dart';

/// Verdadeiro quando o idioma da tela é português, qualquer país.
bool isPortuguese(BuildContext context) => Localizations.localeOf(context).languageCode == 'pt';

/// Devolve [pt] quando o idioma da tela é português; senão, [en].
///
/// O texto em português vem primeiro na chamada: é o que o dono lê. O texto
/// em inglês é o que aparece em qualquer outro idioma.
T localized<T>(BuildContext context, {required T pt, required T en}) =>
    isPortuguese(context) ? pt : en;
