"""Independent CPU-only seam baseline; synthetic development, no studio code/assets.
A seam alert is review guidance, not proof of quality, identity or continuity.
"""
from statistics import median
from hashlib import sha256
import math
WIDTH=64
HEIGHT=64
PIXELS=WIDTH*HEIGHT
MODES=("continuous","intentional_cut","unknown")
def valid_frames(frames):
    if not isinstance(frames,(list,tuple)) or not 2<=len(frames)<=16:
        raise ValueError("two to sixteen sampled frames required per clip")
    if any(type(f) is not bytes or len(f)!=PIXELS for f in frames):
        raise ValueError("frames must be 64x64 8-bit grayscale")
    return frames
def absdiff(a,b):
    return sum(abs(x-y) for x,y in zip(a,b))/len(a)
def brightness(f):
    return sum(f)/len(f)
def adjacent(frames):
    return [absdiff(a,b) for a,b in zip(frames,frames[1:])]
def inspect(before,after,mode="unknown"):
    valid_frames(before);valid_frames(after)
    if mode not in MODES:raise ValueError("intent must be continuous, intentional_cut or unknown")
    a,b=before[-1],after[0]
    seam=absdiff(a,b)
    motion=median(adjacent(before)+adjacent(after))
    margin=max(9.0,2.7*motion+4.0)
    suspect=seam>margin
    # Repeated image at exact boundary is not always wrong (a designed hold).
    identical=a==b
    start_repeats=0
    for f in after:
        if f==a:start_repeats+=1
        else:break
    end_repeats=0
    for f in reversed(before):
        if f==a:end_repeats+=1
        else:break
    possible_hold=identical and start_repeats+end_repeats>=4
    if mode=="intentional_cut":verdict="INTENTIONAL_CUT_REVIEW_ONLY"
    elif mode=="unknown":verdict="INTENT_UNSPECIFIED"
    elif suspect or possible_hold:verdict="REVIEW_RECOMMENDED"
    else:verdict="NO_LARGE_LUMA_JUMP_MEASURED"
    return dict(schema="shotseam-baseline-0.1",intent=mode,verdict=verdict,
        seam_luma_mad=round(seam,3),within_clip_median_mad=round(motion,3),review_threshold=round(margin,3),
        brightness_delta=round(brightness(b)-brightness(a),3),large_luma_jump=suspect,
        identical_boundary=identical,repeated_boundary_candidate=possible_hold,
        before_samples=len(before),after_samples=len(after),
        before_edge_sha256=sha256(a).hexdigest(),after_edge_sha256=sha256(b).hexdigest(),
        automatic_approval=False,automatic_trim=False,external_actions=0,
        limitations=["Grayscale only: color, objects, identity, pose, camera geometry and sound are not verified.","Heuristics calibrated only on synthetic fixtures; real-world false positives/negatives remain unmeasured.","Planned cuts are not defects; repeated frames may be intentional holds."])

