import 'package:flutter/material.dart';

class AttendanceScreen extends StatelessWidget {
  static const String routeName = '/attendance';
  const AttendanceScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Attendance')),
      body: const Center(
        child: Text('Attendance Screen'),
      ),
    );
  }
}
