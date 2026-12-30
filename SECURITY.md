# Security and responsible testing

ShotSeam QC is a local review tool, not a security sandbox. Use trusted local clips and maintained Python and FFmpeg/FFprobe builds. The reader has protocol/format restrictions, file and resolution bounds and subprocess timeouts, but neither a whole-process resource sandbox nor isolation from a malicious filesystem or parser exploit. Metadata checks catch ordinary concurrent changes, not all races or deliberate tampering. Remote Windows paths and symlinks are rejected; a POSIX mount may be remote.

For defects, provide a minimal synthetic fixture and a description of observed behavior. Do not include production footage, private paths, credentials, personal information or raw logs containing sensitive information. For security vulnerabilities, use a private reporting channel if available; avoid posting sensitive exploit details or personal data in a public issue.

Never treat a missing or unknown measurement as authorization. No automatic edit, publication, upload or GPU execution is implemented.
