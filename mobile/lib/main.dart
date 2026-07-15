import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:intern_tracker_mobile/screens/splash_screen.dart';
import 'package:intern_tracker_mobile/screens/login_screen.dart';
import 'package:intern_tracker_mobile/screens/dashboard_screen.dart';
import 'package:intern_tracker_mobile/screens/attendance_screen.dart';
import 'package:intern_tracker_mobile/screens/standup_screen.dart';
import 'package:intern_tracker_mobile/screens/leave_screen.dart';
import 'package:intern_tracker_mobile/screens/milestones_screen.dart';
import 'package:intern_tracker_mobile/screens/profile_screen.dart';
import 'package:intern_tracker_mobile/providers/auth_provider.dart';

void main() {
  runApp(const InternTrackerApp());
}

class InternTrackerApp extends StatelessWidget {
  const InternTrackerApp({super.key});

  @override
  Widget build(BuildContext context) {
    return ChangeNotifierProvider(
      create: (_) => AuthProvider(),
      child: MaterialApp(
        title: 'Intern Tracker',
        theme: ThemeData(
          colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xFF0066FF)),
          useMaterial3: true,
        ),
        initialRoute: SplashScreen.routeName,
        routes: {
          SplashScreen.routeName: (_) => const SplashScreen(),
          LoginScreen.routeName: (_) => const LoginScreen(),
          DashboardScreen.routeName: (_) => const DashboardScreen(),
          AttendanceScreen.routeName: (_) => const AttendanceScreen(),
          StandupScreen.routeName: (_) => const StandupScreen(),
          LeaveScreen.routeName: (_) => const LeaveScreen(),
          MilestonesScreen.routeName: (_) => const MilestonesScreen(),
          ProfileScreen.routeName: (_) => const ProfileScreen(),
        },
      ),
    );
  }
}
