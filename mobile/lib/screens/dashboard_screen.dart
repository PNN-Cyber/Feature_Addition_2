import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:intern_tracker_mobile/providers/dashboard_provider.dart';
import 'package:intern_tracker_mobile/widgets/dashboard_card.dart';

class DashboardScreen extends StatelessWidget {
  static const String routeName = '/dashboard';
  const DashboardScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return ChangeNotifierProvider(
      create: (_) => DashboardProvider()..loadInternDashboard(),
      child: Scaffold(
        appBar: AppBar(title: const Text('Dashboard')),
        body: Consumer<DashboardProvider>(
          builder: (context, provider, _) {
            if (provider.loading) {
              return const Center(child: CircularProgressIndicator());
            }
            if (provider.error != null) {
              return Center(child: Text('Error: ${provider.error}'));
            }
            final data = provider.internData ?? {};
            return RefreshIndicator(
              onRefresh: () async => provider.loadInternDashboard(),
              child: ListView(
                children: [
                  DashboardCard(title: 'Name', value: data['name'] ?? '-'),
                  DashboardCard(title: 'Attendance', value: '${data['attendance'] ?? '-'}%'),
                  DashboardCard(title: 'Leave Balance', value: '${data['leave_balance'] ?? '-'} days'),
                  DashboardCard(title: 'Pending Leaves', value: '${data['pending_leaves'] ?? '-'}'),
                  DashboardCard(title: "Today's Standup", value: data['standup_status'] ?? '-'),
                  DashboardCard(title: 'Upcoming Milestones', value: data['upcoming_milestones'] ?? '-'),
                  DashboardCard(title: 'Weekly Performance', value: data['weekly_performance'] ?? '-'),
                ],
              ),
            );
          },
        ),
      ),
    );
  }
}
