"""Bounded global color/brightness time series; diagnostic, never auto-approval."""
import math
from statistics import median
from seam_baseline import PIXELS
from seam_rgb import split,RGB_BYTES
from timeline_advanced import inspect_advanced

VERSION="shotseam-timeline-0.2"
INTENTS=("stable_light","intentional_change","unknown")
MAX_FRAMES=600
MIN_JUMP=6.0
MIN_DRIFT=12.0
MIN_COHERENCE=.70

def delta(a,b):
    """Signed global changes plus spatial coherence; color channels are RGB-derived proxies."""
    yd=[int(y)-int(x) for x,y in zip(a[0],b[0])]
    bd=[y-x for x,y in zip(a[1],b[1])]
    rd=[y-x for x,y in zip(a[2],b[2])]
    l=sum(yd)/PIXELS;cb=sum(bd)/PIXELS;cr=sum(rd)/PIXELS
    norm=math.hypot(cb,cr)
    sign=1 if l>=0 else -1
    lc=sum(d*sign>=2 for d in yd)/PIXELS if abs(l)>=2 else 0.0
    cc=sum((x*cb+y*cr)/norm>=2 for x,y in zip(bd,rd))/PIXELS if norm>=2 else 0.0
    return dict(luma=l,chroma_cb=cb,chroma_cr=cr,chroma=norm,
                luma_mad=sum(map(abs,yd))/PIXELS,
                chroma_mad=(sum(map(abs,bd))+sum(map(abs,rd)))/(2*PIXELS),
                luma_coherence=lc,chroma_coherence=cc)

def timing_ok(seconds):
    if any(v is None or not isinstance(v,(int,float)) or not math.isfinite(v) for v in seconds):return False
    diffs=[b-a for a,b in zip(seconds,seconds[1:])]
    return bool(diffs) and all(t>0 for t in diffs)

def inspect_timeline(frames,pts_seconds=None,intent="unknown",native_pts=None):
    if intent not in INTENTS:raise ValueError("unsupported timeline intent")
    if not isinstance(frames,(list,tuple)) or not 3<=len(frames)<=MAX_FRAMES:raise ValueError("timeline requires 3-600 consecutive native frames")
    if any(type(f) is not bytes or len(f)!=RGB_BYTES for f in frames):raise ValueError("64x64 RGB24 frame required")
    n=len(frames)
    if pts_seconds is None:pts_seconds=[None]*n
    if native_pts is None:native_pts=[None]*n
    if len(pts_seconds)!=n or len(native_pts)!=n:raise ValueError("timestamp count mismatch")
    timed=timing_ok(pts_seconds)
    first=previous=split(frames[0]);series=[]
    for i,frame in enumerate(frames[1:],1):
        current=split(frame);d=delta(previous,current);previous=current
        d.update(from_frame=i-1,to_frame=i,pts_seconds=pts_seconds[i] if timed else None,native_pts=native_pts[i] if timed else None,
                 signals=[],unknown_reasons=[])
        series.append(d)
    lbase=median(abs(d["luma"]) for d in series)
    cbase=median(d["chroma"] for d in series)
    lt=max(MIN_JUMP,3*lbase+2);ct=max(MIN_JUMP,3*cbase+2)
    aggregate=set();unknown=set()
    def mark(row,signal):
        row["signals"].append(signal);aggregate.add(signal)
    def uncertain(row,reason):
        row["unknown_reasons"].append(reason);unknown.add(reason)
    for d in series:
        for val,threshold,coherence,label in ((abs(d["luma"]),lt,d["luma_coherence"],"LUMA"),
                                             (d["chroma"],ct,d["chroma_coherence"],"CHROMA")):
            if val>=threshold:
                if coherence>=MIN_COHERENCE:mark(d,label+"_JUMP_CANDIDATE")
                else:uncertain(d,label+"_CHANGE_NOT_SPATIALLY_COHERENT")
    # Local peaks/dips can repeat often; global adjacent median alone would miss alternating flicker.
    # Require two opposite coherent transitions around a center frame; report the center (not the next frame).
    oscillations=[]
    for left,right in zip(series,series[1:]):
        center=left["to_frame"]
        for label in ("LUMA","CHROMA"):
            key=label.lower()
            v1=abs(left["luma"]) if label=="LUMA" else left["chroma"]
            v2=abs(right["luma"]) if label=="LUMA" else right["chroma"]
            if min(v1,v2)<MIN_JUMP or max(v1,v2)>2*min(v1,v2):continue
            if label=="LUMA":reverse=left["luma"]*right["luma"]<0
            else:
                dot=left["chroma_cb"]*right["chroma_cb"]+left["chroma_cr"]*right["chroma_cr"]
                reverse=dot/(v1*v2)<=-.8
            if not reverse:continue
            if min(left[key+"_coherence"],right[key+"_coherence"])<MIN_COHERENCE:
                unknown.add(label+"_OSCILLATION_NOT_SPATIALLY_COHERENT");continue
            signal=label+"_OSCILLATION_CANDIDATE"
            aggregate.add(signal);oscillations.append(dict(signal=signal,frame=center,pts_seconds=pts_seconds[center] if timed else None))
    net=delta(first,previous)
    drift=[]
    # Distinguish net drift from abrupt changes; 70% steps must follow the net direction.
    for label in ("LUMA","CHROMA"):
        key=label.lower();val=abs(net["luma"]) if label=="LUMA" else net["chroma"]
        if val<MIN_DRIFT:continue
        if key=="luma":aligned=sum(d["luma"]*net["luma"]>0 for d in series)/len(series)
        else:aligned=sum(d["chroma_cb"]*net["chroma_cb"]+d["chroma_cr"]*net["chroma_cr"]>0 for d in series)/len(series)
        if aligned>=.7 and net[key+"_coherence"]>=MIN_COHERENCE and not any(label+"_JUMP_CANDIDATE" in d["signals"] for d in series):
            signal=label+"_GRADUAL_DRIFT_CANDIDATE";aggregate.add(signal)
            drift.append(dict(signal=signal,first_frame=0,last_frame=n-1,aligned_fraction=round(aligned,3)))
    # A large spatial transition may be a cut even when global mean is unchanged.
    # This gate is not a cut classifier: it withholds new whole-clip estimates.
    cut_l=max(18,4*median(d["luma_mad"] for d in series)+6)
    cut_c=max(18,4*median(d["chroma_mad"] for d in series)+6)
    suspect_content_transition=any(d["luma_mad"]>=cut_l or d["chroma_mad"]>=cut_c for d in series)
    advanced=inspect_advanced(frames,pts_seconds,net,aggregate,suspect_content_transition)
    advanced["suspect_content_transition_thresholds"]={"luma_mad":round(cut_l,4),"chroma_mad":round(cut_c,4)}
    for result in advanced["window_trends"]:
        signal=result["signal"]
        if signal not in aggregate:aggregate.add(signal);drift.append(result)
    for result in advanced["periodic_findings"]:aggregate.add(result["signal"])
    # Preserve the old measured signals. New unknowns cannot become an automatic pass.
    # Inadequate duration is explicit in the advanced block (the short-frame legacy diagnostics remain).
    if advanced["periodicity_state"] in ("UNKNOWN_IRREGULAR_PTS","UNKNOWN_SPATIAL_MOTION_OR_CONTENT","UNKNOWN_CUT_OR_CONTENT_TRANSITION"):
        unknown.add(advanced["periodicity_state"])
    if advanced["trend_state"]=="UNKNOWN_TREND_CONTENT_OR_MIXED":unknown.add(advanced["trend_state"])
    for d in series:d["evidence_state"]="UNKNOWN_AMBIGUOUS" if d["unknown_reasons"] else "MEASURED_IMAGE_SIGNAL"
    if not timed:unknown.add("NATIVE_PRESENTATION_TIMING_UNKNOWN")
    if intent=="unknown":verdict="INTENT_UNSPECIFIED"
    elif intent=="intentional_change":verdict="INTENTIONAL_CHANGE_REVIEW_ONLY"
    elif not timed:verdict="UNKNOWN_TIMING_REVIEW"
    elif aggregate:verdict="REVIEW_RECOMMENDED"
    elif unknown:verdict="UNKNOWN_CONTENT_CHANGE_REVIEW"
    else:verdict="NO_LARGE_GLOBAL_CHANGE_MEASURED"
    def compact(row):
        return {k:round(v,5) if isinstance(v,float) else v for k,v in row.items()}
    worst_l=max(series,key=lambda d:abs(d["luma"]));worst_c=max(series,key=lambda d:d["chroma"])
    return dict(schema=VERSION,intent=intent,verdict=verdict,native_frames=n,
        timing_state="MEASURED_NATIVE_PTS" if timed else "UNKNOWN",
        frame_index_origin=0,signals=sorted(aggregate),unknown_reasons=sorted(unknown),
        thresholds=dict(min_jump=MIN_JUMP,min_net_drift=MIN_DRIFT,min_coherence=MIN_COHERENCE,luma_jump=round(lt,4),chroma_jump=round(ct,4),
                        within_luma_median_abs=round(lbase,4),within_chroma_median=round(cbase,4)),
        worst_luma_transition=compact(worst_l),worst_chroma_transition=compact(worst_c),
        oscillation_centers=oscillations,gradual_drift=drift,advanced_temporal=advanced,endpoint_change=compact(net),timeline=[compact(d) for d in series],
        automatic_approval=False,automatic_trim=False,external_actions=0,
        limitations=["64x64 RGB-derived luma/chroma proxies, not Lab or physically calibrated exposure.",
                     "Global coherent changes can occur naturally because of lighting, cuts, camera movements, occlusions or framing; a candidate is not a defect.",
                     "Abrupt/reversal/gradual thresholds are synthetic heuristics; real-world accuracy is unknown.",
                     "Native timestamps refer to decoded input timeline, not a synchronized external clock; UNKNOWN never constitutes approval.",
                     "Local/tiled and global periodic estimates are coarse image signals; insufficient duration, irregular PTS, cuts and content motion can make advanced results unknown. Low-contrast or small-region flicker may still be missed; audio and identity are not analyzed."])
