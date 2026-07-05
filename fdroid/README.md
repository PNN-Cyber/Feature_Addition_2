# F-Droid FSM-I Release Kit

This directory contains the F-Droid handoff files for the Android client release process. This backend repository does not contain an Android project, so it cannot build a signed APK by itself. Copy or vendor these files into the Android app repository, then wire them into that repository's release pipeline.

## Files

- `config.yml` - public F-Droid repository metadata.
- `metadata/org.swecha.internshiptracker.yml` - binary-repository metadata for the app package.
- `metadata/org.swecha.internshiptracker.yml.template` - source-build metadata template for an Android app repo.
- `fastlane/metadata/android/en-US/` - fastlane-compatible listing metadata.
- `repo/`, `archive/`, and `icons/` - placeholders for APKs, archived releases, and repository icons.
- `gitlab-ci.android.yml` - reusable GitLab CI example for signed Android APK builds and F-Droid publication.
- `../scripts/publish_fdroid_release.sh` - release helper that copies a built APK and metadata into the FSM-I F-Droid repository, runs `fdroid update`, commits, and pushes a release branch.

## Required CI secrets

Set these variables in the Android repository CI settings:

| Variable | Purpose |
|---|---|
| `ANDROID_KEYSTORE` | Base64 encoded release keystore or GitLab file variable path. |
| `ANDROID_KEYSTORE_PASSWORD` | Release keystore password. |
| `ANDROID_KEY_ALIAS` | Release key alias. |
| `ANDROID_KEY_PASSWORD` | Release key password. |
| `FDROID_REPO_URL` | FSM-I F-Droid repository clone URL. Use a deploy token/key with write access. |
| `FDROID_REPO_BRANCH` | Target branch, default `main`. |
| `FDROID_APP_ID` | Android package id, for example `org.swecha.internshiptracker`. |
| `ANDROID_RELEASE_TASK` | Gradle task to build, default `assembleRelease`. F-Droid publication expects an APK. |
| `ANDROID_RELEASE_ARTIFACT_GLOB` | Artifact selector, default `app/build/outputs/apk/release/*.apk`. |
| `FDROID_UPDATE_ARGS` | Extra arguments for `fdroid update`, default `--create-metadata`. |
| `FDROID_PUSH_MODE` | `push` for direct branch push or `mr` to open a merge request. |
| `GITLAB_API_URL` | Required only for `FDROID_PUSH_MODE=mr`. |
| `GITLAB_TOKEN` | Required only for `FDROID_PUSH_MODE=mr`. |
| `FDROID_PROJECT_ID` | Required only for `FDROID_PUSH_MODE=mr`. |
| `FDROID_GIT_USER_NAME` | Commit author name for CI commits. |
| `FDROID_GIT_USER_EMAIL` | Commit author email for CI commits. |

Keep signing keys in CI secret storage only. Do not commit keystores, passwords, or deploy tokens.

The Android Gradle project must wire these project properties into its release
signing config:

- `RELEASE_STORE_FILE`
- `RELEASE_STORE_PASSWORD`
- `RELEASE_KEY_ALIAS`
- `RELEASE_KEY_PASSWORD`

The provided CI exports them as `ORG_GRADLE_PROJECT_*` variables so Gradle can
read them with `providers.gradleProperty(...)` or `project.findProperty(...)`.

## Release flow

1. Bump the Android app version code and version name.
2. Tag the Android repository, for example `v1.2.3`.
3. CI builds a signed release APK from the tag if signing variables are present, or an unsigned release APK if they are missing.
4. CI runs `scripts/publish_fdroid_release.sh` with the release artifact path.
5. The script copies the artifact and metadata into the FSM-I F-Droid repo.
6. The script runs `fdroid update`, commits the result, and pushes a release branch.
7. A maintainer reviews and merges the branch, unless the FSM-I repository explicitly allows direct release pushes.

For a direct-push workflow, set `FDROID_RELEASE_BRANCH` to the FSM-I release
branch name and allow the CI deploy key to push to that branch. For the safer
review workflow, keep the default `release/<app-id>/<tag>` branch naming and
open a merge request from that branch in the FSM-I F-Droid repository.

## Policy decisions

- Prefer release tags as the source of truth for public F-Droid builds.
- Publish signed release artifacts to the public F-Droid repository. Unsigned release artifacts are useful for CI validation only unless FSM-I maintainers explicitly accept them.
- Use debug or unsigned builds only in a separate testing channel, never in the public release repo.
- Prefer merge request automation over direct pushes unless the FSM-I maintainers grant trusted CI write access.
