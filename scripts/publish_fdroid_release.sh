#!/usr/bin/env bash
set -euo pipefail

require_env() {
  local name="$1"
  if [[ -z "${!name:-}" ]]; then
    echo "Missing required environment variable: ${name}" >&2
    exit 2
  fi
}

require_cmd() {
  local name="$1"
  if ! command -v "${name}" >/dev/null 2>&1; then
    echo "Missing required command: ${name}" >&2
    exit 2
  fi
}

require_env "FDROID_REPO_URL"
require_env "FDROID_APP_ID"
require_env "RELEASE_ARTIFACT_PATH"

require_cmd "git"
require_cmd "fdroid"
if [[ "${FDROID_PUSH_MODE:-push}" == "mr" ]]; then
  require_cmd "curl"
fi

FDROID_REPO_BRANCH="${FDROID_REPO_BRANCH:-main}"
FDROID_METADATA_DIR="${FDROID_METADATA_DIR:-fdroid/metadata}"
FDROID_GIT_USER_NAME="${FDROID_GIT_USER_NAME:-F-Droid Release Bot}"
FDROID_GIT_USER_EMAIL="${FDROID_GIT_USER_EMAIL:-fdroid-release-bot@example.invalid}"
RELEASE_REF="${CI_COMMIT_TAG:-$(git rev-parse --short HEAD)}"
RELEASE_BRANCH="${FDROID_RELEASE_BRANCH:-release/${FDROID_APP_ID}/${RELEASE_REF}}"
FDROID_UPDATE_ARGS="${FDROID_UPDATE_ARGS:---create-metadata}"
FDROID_PUSH_MODE="${FDROID_PUSH_MODE:-push}"

if [[ ! -f "${RELEASE_ARTIFACT_PATH}" ]]; then
  echo "Release artifact does not exist: ${RELEASE_ARTIFACT_PATH}" >&2
  exit 2
fi

case "${RELEASE_ARTIFACT_PATH}" in
  *.apk) ;;
  *)
    echo "F-Droid release artifact must be a signed .apk file: ${RELEASE_ARTIFACT_PATH}" >&2
    exit 2
    ;;
esac

artifact_abs="$(cd "$(dirname "${RELEASE_ARTIFACT_PATH}")" && pwd -P)/$(basename "${RELEASE_ARTIFACT_PATH}")"
artifact_ext="${RELEASE_ARTIFACT_PATH##*.}"
artifact_name="${FDROID_APP_ID}-${RELEASE_REF}.${artifact_ext}"

metadata_file="${FDROID_METADATA_DIR}/${FDROID_APP_ID}.yml"
if [[ ! -f "${metadata_file}" ]]; then
  echo "F-Droid metadata file does not exist: ${metadata_file}" >&2
  exit 2
fi
metadata_abs="$(cd "$(dirname "${metadata_file}")" && pwd -P)/$(basename "${metadata_file}")"

workdir="$(mktemp -d)"
cleanup() {
  rm -rf "${workdir}"
}
trap cleanup EXIT

git clone --branch "${FDROID_REPO_BRANCH}" "${FDROID_REPO_URL}" "${workdir}/fdroid-repo"
cd "${workdir}/fdroid-repo"

git config user.name "${FDROID_GIT_USER_NAME}"
git config user.email "${FDROID_GIT_USER_EMAIL}"
git checkout -B "${RELEASE_BRANCH}"

mkdir -p repo metadata
cp "${artifact_abs}" "repo/${artifact_name}"
cp "${metadata_abs}" "metadata/${FDROID_APP_ID}.yml"

# shellcheck disable=SC2086
fdroid update ${FDROID_UPDATE_ARGS}

git add repo metadata
for index_file in index.jar index-v1.jar index.xml index-v1.json; do
  if [[ -e "${index_file}" ]]; then
    git add "${index_file}"
  fi
done

if git diff --cached --quiet; then
  echo "No F-Droid repository changes to publish."
  exit 0
fi

git commit -m "Release ${FDROID_APP_ID} ${RELEASE_REF}"
git push origin "${RELEASE_BRANCH}"

if [[ "${FDROID_PUSH_MODE}" == "mr" ]]; then
  require_env "GITLAB_API_URL"
  require_env "GITLAB_TOKEN"
  require_env "FDROID_PROJECT_ID"
  curl --fail --request POST \
    --header "PRIVATE-TOKEN: ${GITLAB_TOKEN}" \
    --form "source_branch=${RELEASE_BRANCH}" \
    --form "target_branch=${FDROID_REPO_BRANCH}" \
    --form "title=Release ${FDROID_APP_ID} ${RELEASE_REF}" \
    --form "remove_source_branch=true" \
    "${GITLAB_API_URL%/}/projects/${FDROID_PROJECT_ID}/merge_requests"
  echo "Published ${artifact_name} and opened a merge request from ${RELEASE_BRANCH}."
elif [[ "${FDROID_PUSH_MODE}" == "push" ]]; then
  echo "Published ${artifact_name} to branch ${RELEASE_BRANCH}."
else
  echo "Unsupported FDROID_PUSH_MODE: ${FDROID_PUSH_MODE}" >&2
  exit 2
fi
