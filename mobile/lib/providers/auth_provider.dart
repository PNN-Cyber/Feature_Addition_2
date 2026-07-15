import 'package:flutter/foundation.dart';
import 'package:intern_tracker_mobile/services/auth_service.dart';

class AuthProvider extends ChangeNotifier {
  final AuthService _authService = AuthService();

  bool _isAuthenticated = false;
  bool _loading = false;
  String? _error;
  String? _token;
  String? _role;

  bool get isAuthenticated => _isAuthenticated;
  bool get loading => _loading;
  String? get error => _error;
  String? get token => _token;
  String? get role => _role;

  Future<void> initialize() async {
    _loading = true;
    notifyListeners();
    try {
      _token = await _authService.getToken();
      _role = await _authService.getRole();
      _isAuthenticated = _token != null && _token!.isNotEmpty;
    } catch (e) {
      _isAuthenticated = false;
    }
    _loading = false;
    notifyListeners();
  }

  Future<void> login(String phone, String password) async {
    _loading = true;
    _error = null;
    notifyListeners();
    try {
      _token = await _authService.login(phone, password);
      _isAuthenticated = true;
    } catch (e) {
      _error = e.toString();
      _isAuthenticated = false;
    }
    _loading = false;
    notifyListeners();
  }

  Future<void> logout() async {
    await _authService.logout();
    _token = null;
    _role = null;
    _isAuthenticated = false;
    notifyListeners();
  }
}
