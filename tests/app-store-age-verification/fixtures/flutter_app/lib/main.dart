import 'package:flutter/material.dart';
import 'package:age_range_signals/age_range_signals.dart';

Future<void> pickDate(BuildContext context) async {
  await showDatePicker(context: context, initialDate: DateTime.now(), firstDate: DateTime(1900), lastDate: DateTime.now());
}
