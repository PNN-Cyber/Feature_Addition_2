# Release Process

This repository currently contains the FastAPI backend for Internship Activity Tracker. Android release automation has been scaffolded in GitLab CI, but the signed Android build cannot run until the Android Gradle project is present in this checkout or the same CI configuration is moved to the Android app repository.

## Version Bump

1. Update the Android app version in the app module:
   - `versionCode`
   - `versionName`
2. Commit the version bump.
3. Create a Git tag for production releases, or set `RELEASE_ANDROID=true` on a protected default-branch release pipeline.

TODO: Document the exact Gradle file path after the Android module is available.

## Signed Release Build

The `android-release` GitLab CI job builds a signed release artifact on Git tags, or on the default branch when `RELEASE_ANDROID=true`.

CI decodes `KEYSTORE_BASE64` into a temporary `release.keystore` file and exposes signing values to Gradle as environment variables and Gradle project properties:

- `RELEASE_STORE_FILE`
- `RELEASE_STORE_PASSWORD`
- `RELEASE_KEY_ALIAS`
- `RELEASE_KEY_PASSWORD`
- `ORG_GRADLE_PROJECT_RELEASE_STORE_FILE`
- `ORG_GRADLE_PROJECT_RELEASE_STORE_PASSWORD`
- `ORG_GRADLE_PROJECT_RELEASE_KEY_ALIAS`
- `ORG_GRADLE_PROJECT_RELEASE_KEY_PASSWORD`

The job fails before building if any signing credential is missing. The keystore is never committed.

By default CI runs:

```sh
./gradlew --no-daemon clean assembleRelease
```

Set `ANDROID_RELEASE_TASK=bundleRelease` if the app already publishes AABs. F-Droid deployment still requires an APK, so an APK-producing release task is required for repository publishing.

## Deployment

The `fdroid-deploy` GitLab CI job runs only after a successful signed release job on release refs. It:

1. Clones the repository configured by `FDROID_REPO_URL`.
2. Copies the generated signed APK into `repo/`.
3. Copies this repository's `fdroid/` configuration into the F-Droid checkout.
4. Runs `fdroid update`.
5. Commits and pushes the updated index and APK.

`FDROID_REPO_URL` must use CI-managed authentication, such as a masked HTTPS token in the URL or an SSH deploy key configured in GitLab CI. Do not hardcode tokens in the repository.

## Rollback

To roll back a release:

1. Revert the F-Droid repository commit that added the bad APK and index update.
2. Run `fdroid update` in the F-Droid repository.
3. Commit and push the corrected index.
4. If the app version itself is faulty, create a new Android release with a higher `versionCode`; Android clients cannot install a lower `versionCode` as an update.

## Required CI/CD Variables

Configure these variables as masked and protected in GitLab:

- `KEYSTORE_BASE64`
- `KEYSTORE_PASSWORD`
- `KEY_ALIAS`
- `KEY_PASSWORD`
- `FDROID_REPO_URL`

Optional variables:

- `ANDROID_RELEASE_TASK`
- `RELEASE_ANDROID`

## Security Notes

- Never commit keystores, passwords, deploy keys, or tokens.
- Keep release variables protected so they are only available to protected branches and tags.
- Deploy jobs do not run for debug builds.
- Missing credentials fail the release safely before any deployment occurs.
