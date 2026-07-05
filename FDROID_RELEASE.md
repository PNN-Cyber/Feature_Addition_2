# F-Droid FSM-I Release Automation

This repository is a Python/FastAPI backend. It does not contain a Flutter,
React Native, Kotlin, Java, Capacitor, or other Android client project, so it
cannot produce a real APK by itself.

The release tooling in this repository is production-ready handoff automation:
copy it into the Android app repository, or include the same scripts from a
companion mobile release repository. In this backend repository the Android
jobs detect that no Android project exists and skip without breaking backend CI.

## What Was Implemented

- Android project detection for Flutter, React Native, Capacitor, and native Gradle projects.
- Release APK build script with optional AAB support.
- Optional signing through environment/GitLab CI variables.
- Unsigned release build fallback when signing variables are absent.
- F-Droid metadata, config, changelog, fastlane metadata, screenshot placeholders, and icon placeholder.
- F-Droid workdir generation with `fdroid init` and `fdroid update --create-metadata`.
- FSM-I repository publication helper with two modes:
  - `FDROID_PUSH_MODE=push`
  - `FDROID_PUSH_MODE=mr`
- GitLab CI stages for `lint`, `test`, `build`, `release`, and `fdroid`.

## Android Detection

Run:

```bash
bash scripts/detect_android_project.sh
```

Possible frameworks:

- `flutter`
- `react-native`
- `capacitor`
- `native-gradle`
- `none`

This backend repo returns `ANDROID_FRAMEWORK=none`.

## Signing

Signing secrets are never committed. The build script reads these variables:

| Variable | Required | Description |
|---|---:|---|
| `ANDROID_KEYSTORE` | No | Base64-encoded keystore content, or a path to a keystore file. |
| `ANDROID_KEYSTORE_PASSWORD` | No | Keystore password. |
| `ANDROID_KEY_ALIAS` | No | Release key alias. |
| `ANDROID_KEY_PASSWORD` | No | Release key password. |

For backward compatibility, `ANDROID_KEYSTORE_BASE64` is also accepted.

If any signing variable is missing, the script builds an unsigned release APK
instead of failing. The Android Gradle project should wire these properties into
its release signing config:

- `RELEASE_STORE_FILE`
- `RELEASE_STORE_PASSWORD`
- `RELEASE_KEY_ALIAS`
- `RELEASE_KEY_PASSWORD`

The CI exports them as `ORG_GRADLE_PROJECT_RELEASE_*`.

## Versioning

Release versioning is tag-based. A tag like:

```bash
git tag v1.0.0
git push origin v1.0.0
```

sets:

- `ANDROID_VERSION_NAME=1.0.0`
- `ANDROID_VERSION_CODE`, from `ANDROID_VERSION_CODE` if provided, otherwise a UTC timestamp.

The Android project may consume these as Gradle properties:

- `versionName`
- `versionCode`
- `ORG_GRADLE_PROJECT_VERSION_NAME`
- `ORG_GRADLE_PROJECT_VERSION_CODE`

## Build Locally

From an Android app repository that contains these scripts:

```bash
bash scripts/detect_android_project.sh
bash scripts/build_android_release.sh
```

With signing:

```bash
export ANDROID_KEYSTORE="$(base64 -w0 release.keystore)"
export ANDROID_KEYSTORE_PASSWORD="..."
export ANDROID_KEY_ALIAS="..."
export ANDROID_KEY_PASSWORD="..."
bash scripts/build_android_release.sh
```

Optional AAB:

```bash
export ANDROID_BUILD_AAB=true
bash scripts/build_android_release.sh
```

## F-Droid Local Validation

With `fdroidserver` installed and a release APK available:

```bash
export FDROID_APP_ID=org.swecha.internshiptracker
export RELEASE_ARTIFACT_PATH=build/android-release/org.swecha.internshiptracker-1.0.0.apk
bash scripts/prepare_fdroid_repo.sh
```

This creates `fdroid-work/`, runs `fdroid init`, copies metadata and the APK,
and runs:

```bash
fdroid update --create-metadata
```

## CI Publishing

The main `.gitlab-ci.yml` now contains:

- `lint`
- `typecheck`
- `test`
- `build`
- `release`
- `fdroid`

On tags matching `vX.Y.Z`, CI:

1. Detects Android framework.
2. Builds a release APK if Android sources exist.
3. Signs the APK if signing variables are present.
4. Stores release artifacts.
5. Runs F-Droid index generation.
6. Publishes to the FSM-I F-Droid repo if `FDROID_REPO_URL` is configured.

## GitLab Variables

Required for signing:

- `ANDROID_KEYSTORE`
- `ANDROID_KEYSTORE_PASSWORD`
- `ANDROID_KEY_ALIAS`
- `ANDROID_KEY_PASSWORD`

Required for F-Droid publishing:

- `FDROID_REPO_URL`
- `FDROID_APP_ID`

Optional:

- `FDROID_REPO_BRANCH`, default `main`
- `FDROID_RELEASE_BRANCH`, default `release/<app-id>/<tag>`
- `FDROID_PUSH_MODE`, `push` or `mr`, default `push`
- `FDROID_GIT_USER_NAME`
- `FDROID_GIT_USER_EMAIL`
- `FDROID_UPDATE_ARGS`, default `--create-metadata`
- `ANDROID_RELEASE_TASK`, default `assembleRelease`
- `ANDROID_BUNDLE_TASK`, default `bundleRelease`
- `ANDROID_BUILD_AAB`, default `false`
- `ANDROID_RELEASE_ARTIFACT_GLOB`
- `ANDROID_VERSION_CODE`

Required only for `FDROID_PUSH_MODE=mr`:

- `GITLAB_API_URL`, for example `https://code.swecha.org/api/v4`
- `GITLAB_TOKEN`
- `FDROID_PROJECT_ID`, URL-encoded path or numeric project id of the FSM-I F-Droid repo

## Push Modes

Direct branch push:

```bash
export FDROID_PUSH_MODE=push
```

Merge request mode:

```bash
export FDROID_PUSH_MODE=mr
export GITLAB_API_URL=https://code.swecha.org/api/v4
export GITLAB_TOKEN=...
export FDROID_PROJECT_ID=...
```

Both modes push a release branch. MR mode then opens a merge request into
`FDROID_REPO_BRANCH`.

## Rollback

1. Revert or remove the release branch/MR in the FSM-I F-Droid repository.
2. Remove the APK from the F-Droid repository `repo/` directory.
3. Run `fdroid update`.
4. Commit and push the regenerated index.
5. If a bad signing key was used, rotate the release key and publish a recovery build.

## Key Rotation

1. Generate a new release keystore on a trusted maintainer machine.
2. Store it as a protected, masked GitLab CI variable.
3. Update `ANDROID_KEY_ALIAS`, `ANDROID_KEYSTORE_PASSWORD`, and `ANDROID_KEY_PASSWORD`.
4. Coordinate with FSM-I maintainers before publishing, because Android updates require signature continuity.

## Manual Publish

```bash
export FDROID_REPO_URL=git@code.swecha.org:fsmi/fdroid.git
export FDROID_REPO_BRANCH=main
export FDROID_APP_ID=org.swecha.internshiptracker
export RELEASE_ARTIFACT_PATH=build/android-release/org.swecha.internshiptracker-1.0.0.apk
export FDROID_PUSH_MODE=mr
bash scripts/publish_fdroid_release.sh
```

## Remaining Manual Steps

- Copy these scripts and `fdroid/` metadata into the actual Android app repository.
- Replace placeholder source and issue tracker URLs in `fdroid/metadata/org.swecha.internshiptracker.yml`.
- Add real screenshots and `fdroid-icon.png`.
- Configure the Android Gradle signing block to consume the exported `RELEASE_*` properties.
- Add FSM-I deploy credentials as protected GitLab variables.
