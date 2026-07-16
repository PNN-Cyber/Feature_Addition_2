#!/usr/bin/env bash
set -euo pipefail

require_cmd() {
  local name="$1"
  if ! command -v "${name}" >/dev/null 2>&1; then
    echo "Missing required command: ${name}" >&2
    exit 2
  fi
}

require_cmd fdroid

fdroid_dir="${FDROID_WORK_DIR:-fdroid-work}"
metadata_dir="${FDROID_METADATA_DIR:-fdroid/metadata}"
app_id="${FDROID_APP_ID:-org.swecha.internshiptracker}"
artifact="${RELEASE_ARTIFACT_PATH:-}"

mkdir -p "${fdroid_dir}/repo" "${fdroid_dir}/metadata"

pushd "${fdroid_dir}" >/dev/null
if [[ ! -f "config.yml" ]]; then
  fdroid init
fi
popd >/dev/null

if ! grep -q "FSM-I release metadata" "${fdroid_dir}/config.yml"; then
  {
    echo
    echo "# FSM-I release metadata"
    cat fdroid/config.yml
  } >> "${fdroid_dir}/config.yml"
fi

if [[ -f "${metadata_dir}/${app_id}.yml" ]]; then
  cp "${metadata_dir}/${app_id}.yml" "${fdroid_dir}/metadata/${app_id}.yml"
elif [[ -f "${metadata_dir}/${app_id}.yml.template" ]]; then
  cp "${metadata_dir}/${app_id}.yml.template" "${fdroid_dir}/metadata/${app_id}.yml"
fi

if [[ -n "${artifact}" ]]; then
  if [[ ! -f "${artifact}" ]]; then
    echo "Release artifact does not exist: ${artifact}" >&2
    exit 2
  fi
  cp "${artifact}" "${fdroid_dir}/repo/"
fi

pushd "${fdroid_dir}" >/dev/null
fdroid update --create-metadata
popd >/dev/null

echo "F-Droid repository prepared at ${fdroid_dir}."
