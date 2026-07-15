import 'package:intern_tracker_mobile/services/api_service.dart';

class DashboardService {
  Future<Map<String, dynamic>> getInternDashboard() async {
    final data = await ApiService.get('/api/me');
    return data as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> getMentorDashboard() async {
    final data = await ApiService.get('/api/me');
    return data as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> getSessionState() async {
    final data = await ApiService.get('/api/session');
    return data as Map<String, dynamic>;
  }
}
