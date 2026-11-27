/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart';
import 'package:wger/core/formatting/formatting.dart';
import 'package:wger/core/number_input.dart';

/// A compact numeric field of a row, in the number format of the screen.
///
/// The field follows [value] when it changes from outside (a seed, a carried
/// load); what the user types goes out through [onChanged], null when the
/// field is empty. Text that is not a number yet (a lone separator) is held
/// back until it is.
class NumberField extends StatefulWidget {
  const NumberField({
    super.key,
    required this.value,
    required this.onChanged,
    this.suffixText,
  });

  final num? value;
  final ValueChanged<num?> onChanged;

  /// Shown after the number, e.g. a unit
  final String? suffixText;

  @override
  State<NumberField> createState() => _NumberFieldState();
}

class _NumberFieldState extends State<NumberField> {
  late final TextEditingController _controller;
  late NumberFormat _format;
  bool _seeded = false;

  @override
  void initState() {
    super.initState();
    _controller = TextEditingController();
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _format = localizedNumberFormat(context);
    // Seeded here and not in initState: the text uses the number format of
    // the screen, which needs the context
    if (!_seeded) {
      _seeded = true;
      _controller.text = _text(widget.value);
    }
  }

  @override
  void didUpdateWidget(covariant NumberField oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.value == oldWidget.value) {
      return;
    }
    // Setting the text notifies the field, which can't rebuild during this
    // build: done after the frame, like the weight field of wger
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) {
        return;
      }
      final (isNumber, typed) = _parse(_controller.text);
      if (!isNumber || typed != widget.value) {
        _controller.text = _text(widget.value);
      }
    });
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  String _text(num? value) => value == null ? '' : _format.format(value);

  /// Whether [text] is a number (or empty), and the number
  (bool, num?) _parse(String text) {
    if (text.trim().isEmpty) {
      return (true, null);
    }
    try {
      return (true, _format.parse(text));
    } on FormatException {
      return (false, null);
    }
  }

  @override
  Widget build(BuildContext context) {
    return TextField(
      controller: _controller,
      keyboardType: const TextInputType.numberWithOptions(decimal: true),
      inputFormatters: [LocalizedDecimalInputFormatter(_format.symbols.DECIMAL_SEP)],
      textAlign: TextAlign.center,
      decoration: InputDecoration(
        isDense: true,
        border: const OutlineInputBorder(),
        contentPadding: const EdgeInsets.symmetric(horizontal: 4, vertical: 10),
        suffixText: widget.suffixText,
      ),
      onChanged: (text) {
        final (isNumber, value) = _parse(text);
        if (isNumber) {
          widget.onChanged(value);
        }
      },
    );
  }
}
