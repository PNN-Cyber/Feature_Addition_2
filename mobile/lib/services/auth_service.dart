import 'dart:convert';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:http/http.dart' as http;
import 'package:intern_tracker_mobile/services/api_service.dart';

class AuthService {
  static const _storage = FlutterSecureStorage();
  static const _tokenKey = 'auth_token';
  static const _roleKey = 'user_role';

  Future<String> login(String phone, String password) async {
    final url = Uri.parse('${ApiService.baseUrl}/api/corpus/login');
    final response = await http.post(
      url,
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({'phone': phone, 'password': password}),
    );
    if (response.statusCode == 200) {
      final data = jsonDecode(response.body) as Map<String, dynamic>;
      final token = data['access_token'] as String;
      await _storage.write(key: _tokenKey, value: token);
      // Store role if returned
      final roles = data['roles'] as List<dynamic>?;
      if (roles != null && roles.isNotEmpty) {
        await _storage.write(key: _roleKey, value: roles.first.toString());
      }
      return token;
    } else {
      final body = jsonDecode(response.body);
      final detail = body is Map ? body['detail'] ?? response.body : response.body;
      throw Exception('Login failed: $detail');
    }
  }

  Future<void> logout() async {
    final token = await _storage.read(key: _tokenKey);
    if (token != null) {
      try {
        await http.post(
          Uri.parse('${ApiService.baseUrl}/api/corpus/logout'),
          headers: {
            'Content-Type': 'application/json',
            'Authorization': 'Bearer $token',
          },
        );
      } catch (_) {
        // Best‑effort logout
      }
    }
    await _storage.delete(key: _tokenKey);
    await _storage.delete(key: _roleKey);
  }

  Future<String?> getToken() async {
    return await _storage.read(key: _tokenKey);
  }

  Future<String?> getRole() async {
    return await _storage.read(key: _roleKey);
  }
}
