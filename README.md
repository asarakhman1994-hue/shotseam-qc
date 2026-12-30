# ShotSeam QC 0.3.0 RC3

A small CPU-only command-line utility to review a join between two video clips. It compares actual boundary frames against intra-clip changes and returns a JSON report. Useful for editing, generated video continuity reviews, reproducible regression checks and identifying candidate discontinuities before watching the original full-resolution video.

**Not an automatic quality gate.** Flags indicate measurements worth reviewing, not proven creative defects. No flag is not an approval. UNKNOWN is not a pass. No automatic editing, upload, GPU, account or network service is required.

## Try it locally

Install Python 3.10+ and FFmpeg/FFprobe on PATH. Source-only usage uses the Python standard library. RC3's detector and MIT packaging were tested on Windows / Python 3.14.11 / FFmpeg 9.1 and Debian 13 / Python 3.12.16 / FFmpeg 7.1.6. See VALIDATION_SUMMARY.md for the verified checks and limited comparative evidence. Other environments remain unverified.

    python -B check.py
    python -B demo_report.py
    python -B seam_cli.py left.mkv right.mkv --intent continuous

Use --intent intentional_cut for a deliberate cut or --intent unknown when the join is unspecified. The default profile is RGB; add --profile gray for the simpler luma-only profile. Both use native samples in this release.

Build and use the standalone (stdlib-only) Python archive:

    python -B build_zipapp.py shotseam.pyz
    python shotseam.pyz --version
    python shotseam.pyz left.mkv right.mkv --intent continuous

The standalone archive includes the MIT license. No virtual environment or package installation is necessary. To save a report, use shell redirection, for example:

    python shotseam.pyz left.mkv right.mkv --intent continuous > report.json

This writes standard output to a local file; it does not modify the video.

## One-clip temporal timeline

Review global brightness/chroma changes within one video instead of a join:

    python -B seam_cli.py timeline clip.mp4 --intent stable_light
    python shotseam.pyz timeline clip.mp4 --intent stable_light
    python -B demo_timeline.py

Select intent stable_light when unplanned global color changes are worth reviewing, intentional_change for deliberate fades/transitions/palette changes, or unknown (default). Declared intent controls the review verdict; it does not change observations or approve a clip. The one-clip command reads **3-600 consecutive native frames**, with a 601st frame sentinel. Clips exceeding this cap return JSON UNKNOWN rather than silently analyzing a partial prefix. For long clips, inspect separately prepared sections; their ordinal/PTS are relative to the supplied section. Timeline decoder timeout is 45 seconds. All general input-file/format/resolution/duration limits still apply.

The JSON schema shotseam-timeline-0.2 includes 0-based frame ordinals, native PTS and decoded seconds when an exact checksum-correlated mapping is available, signed global luma deltas, chroma-vector magnitude, mean absolute changes, spatial coherence, per-transition evidence state, conservative worst transitions and candidate signals. If PTS cannot be associated reliably, temporal timing is UNKNOWN with seconds/PTS null. Intended or unknown creative changes never become automatic acceptance.

- LUMA/CHROMA_JUMP_CANDIDATE: large coherent change relative to the median adjacent changes, with a synthetic minimum threshold.
- LUMA/CHROMA_OSCILLATION_CANDIDATE: two roughly opposite, coherent changes around a center frame; center ordinal and PTS are reported. This detects some alternating color flicker missed by a median-only test; it is not a frequency detector.
- LUMA/CHROMA_GRADUAL_DRIFT_CANDIDATE: sizable coherent endpoint change with most steps aligned in the same direction and no detected jump. A smooth gradient is not falsely labeled abrupt or oscillation.
- UNKNOWN_CONTENT_CHANGE_REVIEW: spatially incoherent significant change when no stronger candidate exists; may reflect movement or framing rather than lighting. Per-transition unknown_reasons and evidence_state provide detail.
- NO_LARGE_GLOBAL_CHANGE_MEASURED: no large global signal observed within measured samples, not a quality pass.

These are global, coarse RGB-derived signals. A camera move or lit object can change global brightness naturally; unchanged means can conceal local flicker. This tool cannot reliably distinguish lighting intent, content changes, compression artifacts or model artifacts alone. Thresholds are synthetic. The supplied compressed H.264 example demonstrates locating a known step after encoding, not robustness to every codec or bitrate. See examples/timeline_synthetic.json for an actual synthetic timeline output.

### Advanced temporal evidence (RC3)

The JSON advanced_temporal block adds conservative whole-clip measurements while retaining the original transition and reversal signals. See examples/advanced_synthetic.json for an actual compressed 2.5 Hz synthetic example.

- Window-median Theil-Sen trend estimates: median brightness/chroma over 4–12 temporal windows and a robust median of pairwise slopes, with monotonic direction, residual, endpoint and spatial-coherence checks. Quantization plateaus do not automatically defeat a gradual-drift candidate.
- Detrended sinusoidal fit on global and fixed 16×16 sample tiles: requested 0.5–6 Hz, actual tested band is narrowed by the observed duration (at least 2.5 cycles) and approximate Nyquist. Results include mode, estimated amplitude/observed frequency, cycles, explained fraction, scope/tile, first/last frame and PTS. Independent support checks compare model-aligned pixel transitions and residual after a constant shift. A periodic fit without sufficient spatial support stays UNKNOWN rather than being promoted to a new candidate.
- Alternating native frames are evaluated separately. For a sample-alternating signal, frequency_hz is null: real frequency cannot be inferred at the Nyquist boundary or if aliased; the evidence is only alternating samples. Fixed tile coordinates refer to the 64×64 downsampled frame.
- Inadequate duration, unknown/irregular timing, suspected cuts/large content transitions or motion disagreement are explicit UNKNOWN states in the advanced block. Existing short-frame transition measurements may still be available, but are not an advanced pass.

The algorithm cannot establish that apparent brightness change is caused by model flicker rather than intentional animation, moving content, or actual light. It does not segment subjects or estimate a physical scene. A spatially coherent moving region can still resemble illumination change. Frequency/position/thresholds are coarse review evidence, not universal defect detection. Real-world calibration remains separate.

## Reading the result

- Exit 0: a structured report was produced, not that the join passed.
- Exit 2: invalid/unsupported/unreadable media, insufficient samples, timeout, detected modification, or invalid CLI arguments. Media failures are JSON with state UNKNOWN; argument usage errors are normal argparse stderr.
- LUMA_DISCONTINUITY and CHROMA_DISCONTINUITY: mean absolute sample change exceeds a contextual heuristic.
- EXCESS_TRANSLATION: coarse image registration estimates more displacement at the join than in the neighboring frames. It does not track objects or certify camera motion.
- EDGE_FIELD_SPREAD_CHANGE: contrast edge distribution changed. This measures the field, not subject scale or identity.
- REPEATED_BOUNDARY: repeated exact downsampled RGB frames could indicate a hold; never trim automatically. Gray profile measures equal luma, not identical RGB.
- DISPLAY_ASPECT_MISMATCH: display geometry differs or could not be established; geometric candidates are withheld. Other measurements still require visual context.
- measurement_coverage: MEASURED or UNKNOWN for each RGB metric. UNKNOWN may appear even with a no-large-change verdict.
- automatic_approval and automatic_trim are always false. A reported candidate is not an edit instruction.

The sample report in examples/report_synthetic.json shows a deliberate synthetic color change. It is not a benchmark score. RGB uses up to 8 consecutive frames per clip, read from approximately 0.75 seconds near each boundary and downsampled to 64 x 64. Timing comparison uses decoded frame timestamps correlated with checksums. Translation uses only compatible local frame intervals; the actual elapsed time *between* clips is unknown. A known display aspect ratio comparison includes orthogonal rotation metadata and sample aspect ratio. A mismatched ratio withholds translation/spread flags; comparing images of different crop/framing may still produce misleading luma or chroma flags.

When the container includes a longer audio track, a valid video-stream duration takes precedence; when that field is unavailable, the container duration is used. A known positive video start offset is applied to boundary seeking. Failures to obtain a tail sample return UNKNOWN rather than substituting an earlier clip section. File metadata identity is checked before and after each read and after the pair is compared. It can catch ordinary concurrent modifications, but is not a cryptographic provenance guarantee or security sandbox.

## Limits

Local MP4, MOV, MKV, WebM and AVI; 500 MB per file, container duration 0.5-120 seconds, at most 4096 pixels per dimension and 9 megapixels. Probe 8 seconds; decode 15 seconds per boundary. RGB refuses samples at the native frame cap. Unsupported codecs, unavailable tools and unusual timestamp/stream layouts may be rejected. Windows UNC, remote drives, symlinks and reparse points are rejected; POSIX mounted network filesystems cannot reliably be distinguished. File/pipe protocols and a format allowlist reduce exposure, but FFmpeg is an external parser, **not sandboxed**. Use trusted local files. No whole-process RAM limit, parser isolation, or hostile filesystem protection is implemented.

No audio analysis, object identity, optical-flow tracking, exact 3D geometry, semantic shot approval, or established real-world false-positive/negative rate. The supplied executable tests and JSON examples are synthetic; limited comparative benchmark observations are summarized separately in VALIDATION_SUMMARY.md. Review native full-resolution media before approving a cut.

## Development

See CONTRIBUTING.md, SECURITY.md, CHANGELOG.md, VALIDATION_SUMMARY.md, RELEASE_METADATA.json and RELEASE_CHECKLIST.md. The included CI workflow has not yet been verified on hosted runners.

## License

MIT (see LICENSE). FFmpeg/FFprobe and Python are external prerequisites, not bundled dependencies.
