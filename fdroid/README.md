# F-Droid Repository Configuration

This directory contains the project-side F-Droid release configuration used by CI.

Current status:

- CI integration is configured in `.gitlab-ci.yml`.
- `config.py` defines repository-level F-Droid settings.
- Android package metadata is intentionally not generated yet because this checkout does not contain an Android Gradle project, `AndroidManifest.xml`, or an `applicationId`.

TODO:

- Add the Android app module or run the release pipeline from the Android project repository.
- Create `metadata/<applicationId>.yml` using the real Android package name from the app.
- Replace placeholder screenshots and icons with release-ready assets.
- Configure `FDROID_REPO_URL` to point to the FSM-I F-Droid repository.

Do not commit signing keys or generated keystores. CI expects signing material through masked variables only.
