#!/usr/bin/env bash
set -euo pipefail

log() {
  echo "[android-release] $*"
}

require_cmd() {
  local name="$1"
  if ! command -v "${name}" >/dev/null 2>&1; then
    echo "Missing required command: ${name}" >&2
    exit 2
  fi
}

release_ref="${CI_COMMIT_TAG:-${RELEASE_VERSION:-0.0.0-local}}"
version_name="${release_ref#v}"
version_code="${ANDROID_VERSION_CODE:-}"
if [[ -z "${version_code}" ]]; then
  version_code="$(date -u +%Y%m%d%H)"
fi

eval "$("$(dirname "$0")/detect_android_project.sh" --shell)"

if [[ "${ANDROID_FRAMEWORK}" == "none" ]]; then
  log "No Android project detected. Skipping APK build."
  mkdir -p build/android-release
  printf 'ANDROID_FRAMEWORK=none\nRELEASE_ARTIFACT_PATH=\n' > build/android-release/release.env
  exit 0
fi

if [[ -z "${ANDROID_GRADLE_CMD}" && "${ANDROID_FRAMEWORK}" != "flutter" ]]; then
  echo "Android project detected, but no Gradle wrapper or gradle command is available." >&2
  exit 2
fi

mkdir -p signing build/android-release

keystore_path=""
if [[ -n "${ANDROID_KEYSTORE:-}" ]]; then
  keystore_path="signing/release.keystore"
  if [[ -f "${ANDROID_KEYSTORE}" ]]; then
    cp "${ANDROID_KEYSTORE}" "${keystore_path}"
  else
    printf '%s' "${ANDROID_KEYSTORE}" | base64 -d > "${keystore_path}"
  fi
elif [[ -n "${ANDROID_KEYSTORE_BASE64:-}" ]]; then
  keystore_path="signing/release.keystore"
  printf '%s' "${ANDROID_KEYSTORE_BASE64}" | base64 -d > "${keystore_path}"
fi

signing_ready=false
if [[ -n "${keystore_path}" && -n "${ANDROID_KEYSTORE_PASSWORD:-}" && -n "${ANDROID_KEY_ALIAS:-}" && -n "${ANDROID_KEY_PASSWORD:-}" ]]; then
  signing_ready=true
  export ORG_GRADLE_PROJECT_RELEASE_STORE_FILE="${PWD}/${keystore_path}"
  export ORG_GRADLE_PROJECT_RELEASE_STORE_PASSWORD="${ANDROID_KEYSTORE_PASSWORD}"
  export ORG_GRADLE_PROJECT_RELEASE_KEY_ALIAS="${ANDROID_KEY_ALIAS}"
  export ORG_GRADLE_PROJECT_RELEASE_KEY_PASSWORD="${ANDROID_KEY_PASSWORD}"
  log "Signing variables detected. Building signed release if Gradle project is configured for RELEASE_* properties."
else
  log "Signing variables incomplete or absent. Building unsigned release APK."
fi

export ANDROID_VERSION_NAME="${version_name}"
export ANDROID_VERSION_CODE="${version_code}"
export ORG_GRADLE_PROJECT_VERSION_NAME="${version_name}"
export ORG_GRADLE_PROJECT_VERSION_CODE="${version_code}"

case "${ANDROID_FRAMEWORK}" in
  flutter)
    require_cmd flutter
    flutter build apk --release --build-name "${version_name}" --build-number "${version_code}"
    if [[ "${ANDROID_BUILD_AAB:-false}" == "true" ]]; then
      flutter build appbundle --release --build-name "${version_name}" --build-number "${version_code}"
    fi
    ;;
  react-native|capacitor|native-gradle)
    pushd "${ANDROID_PROJECT_DIR}" >/dev/null
    gradle_runner="${ANDROID_GRADLE_CMD}"
    if [[ "${gradle_runner}" == */gradlew ]]; then
      if [[ -x "./gradlew" ]]; then
        gradle_runner="./gradlew"
      else
        gradle_runner="../gradlew"
      fi
    fi
    "${gradle_runner}" --no-daemon clean "${ANDROID_RELEASE_TASK:-assembleRelease}" \
      -PversionName="${version_name}" \
      -PversionCode="${version_code}"
    if [[ "${ANDROID_BUILD_AAB:-false}" == "true" ]]; then
      "${gradle_runner}" --no-daemon "${ANDROID_BUNDLE_TASK:-bundleRelease}" \
        -PversionName="${version_name}" \
        -PversionCode="${version_code}"
    fi
    popd >/dev/null
    ;;
  *)
    echo "Unsupported Android framework: ${ANDROID_FRAMEWORK}" >&2
    exit 2
    ;;
esac

artifact_glob="${ANDROID_RELEASE_ARTIFACT_GLOB:-}"
if [[ -z "${artifact_glob}" ]]; then
  if [[ "${ANDROID_FRAMEWORK}" == "flutter" ]]; then
    artifact_glob="build/app/outputs/flutter-apk/*release*.apk"
  elif [[ "${ANDROID_PROJECT_DIR}" == "." ]]; then
    artifact_glob="**/build/outputs/apk/release/*.apk"
  else
    artifact_glob="${ANDROID_PROJECT_DIR}/**/build/outputs/apk/release/*.apk"
  fi
fi

artifact_path="$(find . -path "./${artifact_glob}" -o -path "${artifact_glob}" | head -n 1)"
if [[ -z "${artifact_path}" ]]; then
  artifact_path="$(find . -path '*/build/outputs/apk/release/*.apk' -print -quit)"
fi

if [[ -z "${artifact_path}" ]]; then
  echo "Release APK was not generated." >&2
  exit 2
fi

cp "${artifact_path}" "build/android-release/${FDROID_APP_ID:-app}-${version_name}.apk"
{
  echo "ANDROID_FRAMEWORK=${ANDROID_FRAMEWORK}"
  echo "ANDROID_VERSION_NAME=${version_name}"
  echo "ANDROID_VERSION_CODE=${version_code}"
  echo "ANDROID_SIGNED=${signing_ready}"
  echo "RELEASE_ARTIFACT_PATH=build/android-release/${FDROID_APP_ID:-app}-${version_name}.apk"
} > build/android-release/release.env

log "Release APK ready: build/android-release/${FDROID_APP_ID:-app}-${version_name}.apk"
