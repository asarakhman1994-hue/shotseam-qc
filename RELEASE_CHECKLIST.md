# Release checklist

For maintainers preparing a release:

- Record the version and changes in CHANGELOG.md.
- Run the automated tests, both synthetic demos and standalone zipapp from a clean source snapshot on supported environments.
- Confirm the MIT license is present in the source and standalone archives.
- Verify that the source manifest matches the distributed files.
- Keep generated video, personal data, credentials, logs and local working artifacts out of release archives.
- Document any unverified environment, known limitation, compatibility issue or failed test.
- Review applicable third-party rights; FFmpeg and Python are external prerequisites and not bundled.
- Confirm the proposed CI workflow runs successfully before claiming hosted CI verification.
- Describe benchmark scope honestly. Tests are diagnostic evidence, not a creative-quality certification.
