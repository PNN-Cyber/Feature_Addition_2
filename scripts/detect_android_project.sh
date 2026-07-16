#!/usr/bin/env bash
set -euo pipefail

mode="plain"
root="."
if [[ "${1:-}" == "--shell" ]]; then
  mode="shell"
elif [[ -n "${1:-}" ]]; then
  root="$1"
fi
cd "${root}"

framework="none"
android_dir=""
gradle_cmd=""

if [[ -f "pubspec.yaml" ]] && grep -qiE 'flutter:' "pubspec.yaml" && [[ -d "android" ]]; then
  framework="flutter"
  android_dir="android"
elif [[ -f "package.json" ]] && [[ -d "android" ]] && grep -qiE '"react-native"|@react-native' "package.json"; then
  framework="react-native"
  android_dir="android"
elif [[ -f "capacitor.config.ts" || -f "capacitor.config.json" ]] && [[ -d "android" ]]; then
  framework="capacitor"
  android_dir="android"
elif [[ -f "settings.gradle" || -f "settings.gradle.kts" || -f "build.gradle" || -f "build.gradle.kts" ]]; then
  framework="native-gradle"
  android_dir="."
elif [[ -f "android/settings.gradle" || -f "android/settings.gradle.kts" ]]; then
  framework="native-gradle"
  android_dir="android"
fi

if [[ -n "${android_dir}" ]]; then
  if [[ -x "${android_dir}/gradlew" ]]; then
    gradle_cmd="${android_dir}/gradlew"
  elif [[ -x "./gradlew" ]]; then
    gradle_cmd="./gradlew"
  elif command -v gradle >/dev/null 2>&1; then
    gradle_cmd="gradle"
  fi
fi

case "${mode}" in
  shell)
    printf 'ANDROID_FRAMEWORK=%q\n' "${framework}"
    printf 'ANDROID_PROJECT_DIR=%q\n' "${android_dir}"
    printf 'ANDROID_GRADLE_CMD=%q\n' "${gradle_cmd}"
    ;;
  *)
    echo "ANDROID_FRAMEWORK=${framework}"
    echo "ANDROID_PROJECT_DIR=${android_dir}"
    echo "ANDROID_GRADLE_CMD=${gradle_cmd}"
    ;;
esac
