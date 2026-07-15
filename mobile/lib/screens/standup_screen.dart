import 'package:flutter/material.dart';

class StandupScreen extends StatelessWidget {
  static const String routeName = '/standup';
  const StandupScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Standup')),
      body: const Center(child: Text('Standup Screen Placeholder')),
    );
  }
}
