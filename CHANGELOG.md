# Changelog

## 0.3.0 RC3

- MIT license and release metadata; zipapp includes the license notice.
- English-language demo, comparative validation and known limitations documented.

- Robust window-median Theil-Sen drift with endpoint and coherence checks; tolerates quantization plateaus.
- Detrended global and tiled periodic evidence, bounded observed frequency band and independent spatial support; discrete sample-alternation detection without a physical frequency claim.
- Explicit advanced UNKNOWN for inadequate duration, irregular PTS, suspected cut/content transition, or spatial disagreement.
- Prior RC2 transition signals and intent semantics retained; new synthetic tests and independent known-case benchmark recorded externally. RC2 remains immutable.

## 0.3.0 RC2

- Added a one-clip global RGB-derived luma/chroma timeline with native frame ordinals and PTS evidence.
- Distinguish abrupt jumps, opposing-transition oscillation, and gradual endpoint drift; report worst transitions, spatial coherence and ambiguous/intentional/unknown cases.
- Bound full-clip native decode at 600 frames (no partial-prefix report), 45-second decoder timeout, checksum-correlated PTS, no automatic approval.
- Synthetic unit tests and actual MP4 compressed input, exact cap/rejection, and zipapp integration; separate 4-case timeline demo.
- RC1 code and archive preserved.

## 0.3.0 RC1

- Default RGB profile; both profiles now use native frame samples rather than gray FPS resampling.
- Explicit coverage, geometry metadata, aspect compatibility, and UNKNOWN when geometry is incompatible; display ratio accounts for orthogonal rotation metadata.
- Video-stream duration preferred when available (tested with MP4 whose audio is longer than its video).
- Detect ordinary changes to input file metadata during and across reads.
- CLI version, structured media errors, no absolute input path echo for ordinary file failures.
- Dependency-free Python zipapp builder, compared to direct invocation on synthetic clips.
- Select actual video, excluding attached images; fail on decoder errors.
- Real-entrypoint regression tests, portable source/docs, fixed ignore-file newlines.
- Synthetic demonstration remains ten cases; no real-world accuracy claim.

## 0.2 preview

- RGB chroma/luma, native boundary samples and timing compatibility, coarse translation and repeated boundary review.
