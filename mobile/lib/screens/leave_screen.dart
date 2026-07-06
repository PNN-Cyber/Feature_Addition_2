import 'package:flutter/material.dart';

class LeaveScreen extends StatelessWidget {
  static const String routeName = '/leave';
  const LeaveScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Leave')),
      body: const Center(child: Text('Leave Screen Placeholder')),
    );
  }
}
