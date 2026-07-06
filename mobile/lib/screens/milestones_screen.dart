import 'package:flutter/material.dart';

class MilestonesScreen extends StatelessWidget {
  static const String routeName = '/milestones';
  const MilestonesScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Milestones')),
      body: const Center(child: Text('Milestones Screen Placeholder')),
    );
  }
}
