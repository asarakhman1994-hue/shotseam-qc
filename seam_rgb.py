"""Independent CPU-only RGB seam diagnostics. Synthetic calibration, review only."""
from hashlib import sha256
from statistics import median
import math
from seam_baseline import WIDTH,HEIGHT,PIXELS,MODES,inspect as gray_inspect
RGB_BYTES=PIXELS*3
GRID=32
SHIFT=5
def split(frame):
    if type(frame) is not bytes or len(frame)!=RGB_BYTES:raise ValueError("64x64 RGB24 frame required")
    y=bytes((77*r+150*g+29*b+128)//256 for r,g,b in zip(frame[0::3],frame[1::3],frame[2::3]))
    cb=tuple(b-v for b,v in zip(frame[2::3],y));cr=tuple(r-v for r,v in zip(frame[0::3],y))
    return y,cb,cr
def validate(rows):
    if not isinstance(rows,(list,tuple)) or not 2<=len(rows)<=16:raise ValueError("two to sixteen RGB samples per edge")
    return [split(f) for f in rows]
def chroma_mad(a,b):
    return sum(abs(x-y)+abs(u-v) for x,y,u,v in zip(a[1],b[1],a[2],b[2]))/(2*PIXELS)
def down(gray):
    return tuple((gray[(y*2)*WIDTH+x*2]+gray[(y*2)*WIDTH+x*2+1]+gray[(y*2+1)*WIDTH+x*2]+gray[(y*2+1)*WIDTH+x*2+1])//4 for y in range(GRID) for x in range(GRID))
def estimate_shift(a,b):
    # Compare one fixed central crop against translated right image; no adaptive crop size.
    # Sign reports movement of content from image A toward image B; units are pixels at 32x32.
    a,b=down(a),down(b);s=SHIFT;n=GRID
    inner=[a[y*n+x] for y in range(s,n-s) for x in range(s,n-s)]
    if max(inner)-min(inner)<18:return dict(state="UNKNOWN_LOW_TEXTURE")
    edges=sum(abs(a[y*n+x]-a[y*n+x-1])>=12 or abs(a[y*n+x]-a[(y-1)*n+x])>=12 for y in range(s,n-s) for x in range(s,n-s))
    if edges<10:return dict(state="UNKNOWN_LOW_TEXTURE")
    scored=[]
    for dy in range(-s,s+1):
        for dx in range(-s,s+1):
            values=(b[(y+dy)*n+x+dx] for y in range(s,n-s) for x in range(s,n-s))
            mad=sum(abs(v-w) for v,w in zip(inner,values))/len(inner)
            scored.append((mad,dx,dy))
    scored.sort()
    mad,dx,dy=scored[0];gap=scored[1][0]-mad
    if gap<.20:return dict(state="UNKNOWN_AMBIGUOUS",residual=round(mad,3))
    if abs(dx)==s or abs(dy)==s:return dict(state="UNKNOWN_SEARCH_LIMIT",residual=round(mad,3))
    if mad>18:return dict(state="UNKNOWN_HIGH_RESIDUAL",residual=round(mad,3))
    return dict(state="MEASURED",dx=dx,dy=dy,magnitude=round(math.hypot(dx,dy),3),residual=round(mad,3),uniqueness=round(gap,3),units="32x32 sample pixels")
def spread(gray):
    # Contrast-edge distribution around weighted centroid. Measures the image field, not a subject.
    pts=[]
    for y in range(1,HEIGHT):
        for x in range(1,WIDTH):
            i=y*WIDTH+x
            w=max(abs(gray[i]-gray[i-1]),abs(gray[i]-gray[i-WIDTH]))
            if w>=18:pts.append((x,y,w))
    total=sum(w for _,_,w in pts)
    if len(pts)<12 or total<=0:return None
    cx=sum(x*w for x,y,w in pts)/total;cy=sum(y*w for x,y,w in pts)/total
    radius=math.sqrt(sum(w*((x-cx)**2+(y-cy)**2) for x,y,w in pts)/total)
    return radius if radius>=1 else None
def changes(rows,fn):
    return [fn(a,b) for a,b in zip(rows,rows[1:])]
def spatial_change(a,b):
    a,b=spread(a),spread(b)
    return None if a is None or b is None else abs(math.log(b/a))
def inspect_rgb(before,after,mode="unknown",timing_compatible=True,geometry_compatible=True):
    if type(timing_compatible) is not bool or type(geometry_compatible) is not bool:raise ValueError("compatibility flag")
    if mode not in MODES:raise ValueError("unsupported intent")
    aa,bb=validate(before),validate(after)
    ga=[a[0] for a in aa];gb=[b[0] for b in bb]
    base=gray_inspect(ga,gb,mode)
    chroma=chroma_mad(aa[-1],bb[0]);chroma_motion=median(changes(aa,chroma_mad)+changes(bb,chroma_mad))
    chroma_threshold=max(12,2.7*chroma_motion+5)
    color_flag=chroma>chroma_threshold
    m_before=changes(ga,estimate_shift);m_after=changes(gb,estimate_shift);m=estimate_shift(ga[-1],gb[0])
    measured=[v for v in m_before+m_after if v["state"]=="MEASURED"]
    movement_flag=None;motion_baseline=None;motion_threshold=None
    if geometry_compatible and timing_compatible and m["state"]=="MEASURED" and len(measured)>=2:
        # Only excess displacement, not a camera or subject identity claim.
        motion_baseline=median([v["magnitude"] for v in measured]);motion_threshold=max(2.5,2.5*motion_baseline+1.5)
        movement_flag=m["magnitude"]>motion_threshold
    s=spatial_change(ga[-1],gb[0]);sample_spread=changes(ga,spatial_change)+changes(gb,spatial_change)
    sample_spread=[v for v in sample_spread if v is not None];spread_threshold=None;spread_flag=None
    if geometry_compatible and s is not None and len(sample_spread)>=2:
        spread_threshold=max(math.log(1.45),2.7*median(sample_spread)+.11);spread_flag=s>spread_threshold
    # Hold signal requires EXACT RGB samples, not equal luma.
    edge=before[-1];identical=edge==after[0];nleft=nright=0
    for f in reversed(before):
        if f!=edge:break
        nleft+=1
    for f in after:
        if f!=edge:break
        nright+=1
    hold=identical and nleft+nright>=4
    flags=[]
    if not geometry_compatible:flags.append("DISPLAY_ASPECT_MISMATCH")
    if base["large_luma_jump"]:flags.append("LUMA_DISCONTINUITY")
    if color_flag:flags.append("CHROMA_DISCONTINUITY")
    if movement_flag is True:flags.append("EXCESS_TRANSLATION")
    if spread_flag is True:flags.append("EDGE_FIELD_SPREAD_CHANGE")
    if hold:flags.append("REPEATED_BOUNDARY")
    # No evidence-based automatic acceptance, even if measured flags are absent.
    if mode=="intentional_cut":verdict="INTENTIONAL_CUT_REVIEW_ONLY"
    elif mode=="unknown":verdict="INTENT_UNSPECIFIED"
    elif flags:verdict="REVIEW_RECOMMENDED"
    else:verdict="NO_LARGE_MEASURED_CHANGE"
    return dict(schema="shotseam-rgb-0.3",intent=mode,verdict=verdict,flags=flags,
        luma=dict(seam_mad=base["seam_luma_mad"],within_median_mad=base["within_clip_median_mad"],threshold=base["review_threshold"]),
        chroma=dict(seam_mad=round(chroma,3),within_median_mad=round(chroma_motion,3),threshold=round(chroma_threshold,3),candidate=color_flag),
        translation=dict(seam=m,baseline_sample_count=len(measured),within_median=motion_baseline,threshold=motion_threshold,candidate=movement_flag,timing_compatible=timing_compatible,geometry_compatible=geometry_compatible),
        edge_spread=dict(log_ratio=round(s,4) if s is not None else None,threshold=round(spread_threshold,4) if spread_threshold is not None else None,candidate=spread_flag),
        identical_boundary=identical,repeated_boundary_candidate=hold,before_samples=len(before),after_samples=len(after),
        before_edge_sha256=sha256(before[-1]).hexdigest(),after_edge_sha256=sha256(after[0]).hexdigest(),
        measurement_coverage=dict(luma="MEASURED",chroma="MEASURED",translation="MEASURED" if movement_flag is not None else "UNKNOWN",edge_spread="MEASURED" if spread_flag is not None else "UNKNOWN"),
        automatic_approval=False,automatic_trim=False,external_actions=0,
        limitations=["64x64 approximation and 32x32 integer translation are coarse image signals; not object tracking, identity or camera proof.","Movement, scene scale, exposure, occlusion and intentional transitions can produce flags. UNKNOWN is not a pass.","Synthetic-only calibration; real footage performance and audio continuity are not verified.","Repeated frames can be deliberate holds; never remove automatically."])

