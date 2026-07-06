import 'package:flutter/foundation.dart';
import 'package:intern_tracker_mobile/services/dashboard_service.dart';

class DashboardProvider extends ChangeNotifier {
  bool loading = false;
  String? error;
  Map<String, dynamic>? internData;
  Map<String, dynamic>? mentorData;

  final DashboardService _service = DashboardService();

  Future<void> loadInternDashboard() async {
    loading = true;
    error = null;
    notifyListeners();
    try {
      internData = await _service.getInternDashboard();
    } catch (e) {
      error = e.toString();
    }
    loading = false;
    notifyListeners();
  }

  Future<void> loadMentorDashboard() async {
    loading = true;
    error = null;
    notifyListeners();
    try {
      mentorData = await _service.getMentorDashboard();
    } catch (e) {
      error = e.toString();
    }
    loading = false;
    notifyListeners();
  }
}
