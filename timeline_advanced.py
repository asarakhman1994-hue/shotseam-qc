"""Conservative window trends and periodic image-field evidence (standard library).
The algorithms do not classify scene intent, object motion, or the cause of image changes.
"""
from array import array
import math
from statistics import median
from seam_rgb import split

TILE_SIZE=16
MIN_HZ=.5
MAX_HZ=6.0
MIN_CYCLES=2.5
MIN_PERIODIC_AMPLITUDE=5.0
MIN_EXPLAINED=.68
MIN_SPATIAL_SUPPORT=.70
MIN_TREND_CHANGE=12.0
REGULAR_TOL=.12
CHANNELS=("LUMA","CHROMA_CB","CHROMA_CR")

# Fixed 4x4 grid plus a full-frame scope. Pixel regions are explicit in sample coordinates.
REGIONS=[(None, tuple(range(4096)))]+[((x,y,x+TILE_SIZE,y+TILE_SIZE),
          tuple(j*64+i for j in range(y,y+TILE_SIZE) for i in range(x,x+TILE_SIZE)))
          for y in range(0,64,TILE_SIZE) for x in range(0,64,TILE_SIZE)]

def valid_regular_timing(seconds):
    if len(seconds)<3 or any(v is None or not isinstance(v,(float,int)) or not math.isfinite(v) for v in seconds):
        return None,"UNKNOWN_TIMING"
    diffs=[b-a for a,b in zip(seconds,seconds[1:])]
    if any(d<=0 for d in diffs):return None,"UNKNOWN_TIMING"
    dt=median(diffs)
    # 1.5 ms absolute allowance for millisecond container timebases.
    if max(abs(d-dt) for d in diffs)>min(.35*dt,max(.0015,REGULAR_TOL*dt)):
        return None,"UNKNOWN_IRREGULAR_PTS"
    if abs((seconds[-1]-seconds[0])/(len(seconds)-1)-dt)>max(.001,REGULAR_TOL*dt):
        return None,"UNKNOWN_IRREGULAR_PTS"
    return dt,"MEASURED_REGULAR_PTS"

def detrend(values,x):
    mean=sum(values)/len(values)
    denom=sum(v*v for v in x)
    slope=sum(a*b for a,b in zip(values,x))/denom if denom else 0
    return [v-mean-slope*t for v,t in zip(values,x)]

def dot(a,b):
    return sum(x*y for x,y in zip(a,b))

def frequency_bases(times,dt):
    # At least 2.5 observed cycles. Stay strictly below Nyquist for ordinary sine estimates.
    span=times[-1]-times[0]
    lo=max(MIN_HZ,MIN_CYCLES/span)
    hi=min(MAX_HZ,.49/dt)
    if span<=0 or hi<lo:return [],None
    step=max(.05,1/(4*span))
    count=1+int((hi-lo)/step)
    fs=[lo+k*step for k in range(count)]
    if hi-fs[-1]>1e-8:fs.append(hi)
    mean_t=sum(times)/len(times);x=[t-mean_t for t in times]
    bases=[]
    for f in fs:
        w=2*math.pi*f
        s=detrend([math.sin(w*(t-times[0])) for t in times],x)
        c=detrend([math.cos(w*(t-times[0])) for t in times],x)
        ss,cc,sc=dot(s,s),dot(c,c),dot(s,c)
        det=ss*cc-sc*sc
        if det<=1e-9:continue
        bases.append((f,s,c,ss,cc,sc,det))
    return bases,[round(lo,5),round(hi,5)] if bases else None

def fit_periodic(values,times,bases):
    mean_t=sum(times)/len(times);x=[t-mean_t for t in times]
    residual=detrend(values,x);total=dot(residual,residual)
    if total<1e-8:return None
    # Alternating samples are a separate discrete pattern: true frequency is not identifiable at Nyquist.
    if len(values)>=8:
        parity=detrend([1.0 if i%2 else -1.0 for i in range(len(values))],x)
        pp=dot(parity,parity);a=dot(residual,parity)/pp if pp else 0
        explained=a*a*pp/total
        if abs(a)>=MIN_PERIODIC_AMPLITUDE and explained>=MIN_EXPLAINED:
            return dict(mode="SAMPLE_ALTERNATING",frequency_hz=None,amplitude=abs(a),explained=min(explained,1),
                        observed_cycles=(len(values)-1)/2,model=[a*v for v in parity])
    best=None
    for f,s,c,ss,cc,sc,det in bases:
        sy,cy=dot(s,residual),dot(c,residual)
        a=(sy*cc-cy*sc)/det;b=(cy*ss-sy*sc)/det
        explained=(a*sy+b*cy)/total;amp=math.hypot(a,b)
        if amp<MIN_PERIODIC_AMPLITUDE or explained<MIN_EXPLAINED:continue
        if best is None or explained>best["explained"]:
            best=dict(mode="PERIODIC_SINE_FIT",frequency_hz=f,amplitude=amp,explained=min(explained,1),
                      observed_cycles=f*(times[-1]-times[0]),model=[a*u+b*v for u,v in zip(s,c)])
    return best

def collect_features(frames):
    # Retain compact signed chroma buffers, not Python tuples for all 600 frames.
    samples=[];series=[[[] for _ in CHANNELS] for _ in REGIONS]
    for frame in frames:
        y,cb,cr=split(frame);parts=(y,array("h",cb),array("h",cr));samples.append(parts)
        for k,(_,indices) in enumerate(REGIONS):
            for channel,values in enumerate(parts):
                total=sum(values) if k==0 else sum(values[i] for i in indices)
                series[k][channel].append(total/len(indices))
    return samples,series

def spatial_support(samples,means,fit,indices,channel):
    """Meaningful model-aligned transitions must be coherent inside the region.
    Residual after removing a constant shift acts as a content/motion ambiguity gate.
    """
    model=fit["model"];changes=[b-a for a,b in zip(model,model[1:])]
    max_delta=max(map(abs,changes),default=0)
    active_threshold=max(.45,min(2.0,.35*max_delta))
    active=0;good=0;fractions=[];residuals=[]
    for i,expected in enumerate(changes,1):
        if abs(expected)<active_threshold:continue
        active+=1;actual=means[i]-means[i-1]
        if abs(actual)<.4 or actual*expected<=0:
            fractions.append(0.0);continue
        a,b=samples[i-1][channel],samples[i][channel]
        sign=1 if actual>0 else -1
        threshold=max(.5,.2*abs(actual))
        diffs=[b[j]-a[j] for j in indices]
        fraction=sum(d*sign>=threshold for d in diffs)/len(indices)
        residual=sum(abs(d-actual) for d in diffs)/len(indices)
        fractions.append(fraction);residuals.append(residual)
        if fraction>=MIN_SPATIAL_SUPPORT and residual<=max(1.75,.65*abs(actual)):good+=1
    support=good/active if active else 0
    return dict(state="MEASURED_COHERENT" if active>=6 and support>=MIN_SPATIAL_SUPPORT else "UNKNOWN_SPATIAL_MOTION_OR_CONTENT",
                active_transitions=active,coherent_transition_fraction=round(support,4),
                median_pixel_support=round(median(fractions),4) if fractions else None,
                median_shift_residual=round(median(residuals),4) if residuals else None)

def slope_fit(times,values):
    # Theil-Sen over equally populated temporal windows (median values/time).
    # Aggregation prevents quantization plateaus from defeating a small per-frame drift.
    n=len(values);bins=min(12,max(4,n//6))
    tx=[];vy=[]
    for k in range(bins):
        a,b=k*n//bins,(k+1)*n//bins
        if b<=a:continue
        tx.append(median(times[a:b]));vy.append(median(values[a:b]))
    slopes=[(vy[j]-vy[i])/(tx[j]-tx[i]) for i in range(len(tx)) for j in range(i+1,len(tx))]
    slope=median(slopes);intercept=median([v-slope*t for t,v in zip(tx,vy)])
    span=times[-1]-times[0];change=slope*span
    residual=median(abs(v-(intercept+slope*t)) for t,v in zip(tx,vy))
    direction=1 if change>=0 else -1
    diffs=[direction*(b-a) for a,b in zip(vy,vy[1:])]
    aligned=sum(d>=-.75 for d in diffs)/len(diffs)
    strictly=sum(d>.25 for d in diffs)/len(diffs)
    return dict(estimated_change=round(change,4),estimated_slope_per_second=round(slope,4),
                slope=slope,window_count=len(tx),aligned_window_fraction=round(aligned,4),
                strictly_progressing_fraction=round(strictly,4),median_window_residual=round(residual,4))

def robust_trend(values,times,net,existing_signals):
    # Only claim coherent endpoint change, not abstract fit to an oscillating signal.
    results=[];uncertain=[]
    for label,components in (("LUMA",(0,)),("CHROMA",(1,2))):
        if label+"_JUMP_CANDIDATE" in existing_signals or label+"_OSCILLATION_CANDIDATE" in existing_signals:continue
        if label=="LUMA":
            vals=values[0];endpoint=net["luma"]
        else:
            norm=net["chroma"]
            if norm<MIN_TREND_CHANGE:continue
            u,v=net["chroma_cb"]/norm,net["chroma_cr"]/norm
            vals=[u*x+v*y for x,y in zip(values[1],values[2])];endpoint=norm
        if abs(endpoint)<MIN_TREND_CHANGE:continue
        evidence=slope_fit(times,vals);change=evidence["estimated_change"]
        coherence=net[label.lower()+"_coherence"]
        ok=(abs(change)>=MIN_TREND_CHANGE and change*endpoint>0 and
            abs(change-endpoint)<=max(4,.25*abs(endpoint)) and
            evidence["aligned_window_fraction"]>=.8 and evidence["strictly_progressing_fraction"]>=.65 and
            evidence["median_window_residual"]<=max(2,.12*abs(change)) and coherence>=MIN_SPATIAL_SUPPORT)
        if ok:
            evidence.pop("slope")
            results.append(dict(signal=label+"_GRADUAL_DRIFT_CANDIDATE",method="WINDOW_MEDIAN_THEIL_SEN",
                                first_frame=0,last_frame=len(times)-1,**evidence))
        else:
            uncertain.append(label+"_NET_CHANGE_WITHOUT_COHERENT_WINDOW_TREND")
    return results,uncertain

def inspect_advanced(frames,seconds,net,existing_signals,suspect_content_transition=False):
    dt,timing=valid_regular_timing(seconds)
    out={"schema":"shotseam-advanced-temporal-0.1","timing_state":timing,
         "trend_state":"UNKNOWN_TIMING", "periodicity_state":"UNKNOWN_TIMING","frequency_band_requested_hz":[MIN_HZ,MAX_HZ],
         "frequency_band_measured_hz":None,"window_trends":[],"periodic_findings":[],"ambiguous_findings":[]}
    if dt is None:
        out["trend_state"]=out["periodicity_state"]=timing
        return out
    # Coherent jumps or strong incoherent changes can be cuts. Never characterize a cross-cut oscillation.
    if any(s.endswith("_JUMP_CANDIDATE") for s in existing_signals):
        out["trend_state"]=out["periodicity_state"]="UNKNOWN_CUT_OR_JUMP"
        return out
    if suspect_content_transition:
        out["trend_state"]=out["periodicity_state"]="UNKNOWN_CUT_OR_CONTENT_TRANSITION"
        return out
    if len(frames)<8 or seconds[-1]-seconds[0]<.35:
        out["trend_state"]=out["periodicity_state"]="UNKNOWN_INSUFFICIENT_DURATION"
        return out
    samples,series=collect_features(frames)
    times=[s-seconds[0] for s in seconds]
    bases,band=frequency_bases(times,dt);out["frequency_band_measured_hz"]=band
    out["trend_state"]="MEASURED" if len(frames)>=12 and times[-1]>=1 else "UNKNOWN_INSUFFICIENT_DURATION"
    out["periodicity_state"]="MEASURED" if bases else "UNKNOWN_INSUFFICIENT_DURATION_FOR_FREQUENCY_BAND"
    if out["trend_state"]=="MEASURED":
        out["window_trends"],uncertain=robust_trend(series[0],times,net,existing_signals)
        for finding in out["window_trends"]:
            finding["first_pts_seconds"]=seconds[0];finding["last_pts_seconds"]=seconds[-1]
        if uncertain:
            out["trend_state"]="UNKNOWN_TREND_CONTENT_OR_MIXED"
            out["ambiguous_findings"].extend({"kind":"TREND","reason":u} for u in uncertain)
    # Global findings take precedence; if none, inspect fixed tiles.
    for ch,label in enumerate(CHANNELS):
        found_global=False
        for ri,(box,indices) in enumerate(REGIONS):
            if ri and found_global:break
            values=series[ri][ch];fit=fit_periodic(values,times,bases)
            if fit is None:continue
            support=spatial_support(samples,values,fit,indices,ch)
            evidence=dict(signal=("LUMA" if ch==0 else "CHROMA")+"_OSCILLATION_CANDIDATE",
              channel=label,scope="GLOBAL" if ri==0 else "TILE",tile_xyxy=box,first_frame=0,last_frame=len(frames)-1,
              first_pts_seconds=seconds[0],last_pts_seconds=seconds[-1],
              frequency_hz=round(fit["frequency_hz"],4) if fit["frequency_hz"] is not None else None,
              amplitude=round(fit["amplitude"],4),explained_fraction=round(fit["explained"],4),
              observed_cycles=round(fit["observed_cycles"],3),mode=fit["mode"],spatial_support=support,
              frequency_note="Sample alternation at Nyquist; physical frequency is unresolved." if fit["mode"]=="SAMPLE_ALTERNATING" else "Approximate observed frequency below Nyquist; aliasing remains possible.")
            if support["state"]!="MEASURED_COHERENT":
                out["ambiguous_findings"].append({"kind":"PERIODICITY","reason":support["state"],**evidence})
                continue
            out["periodic_findings"].append(evidence)
            if ri==0:found_global=True
    if any(e["kind"]=="PERIODICITY" for e in out["ambiguous_findings"]):
        out["periodicity_state"]="PARTIAL_UNKNOWN_SPATIAL_MOTION_OR_CONTENT" if out["periodic_findings"] else "UNKNOWN_SPATIAL_MOTION_OR_CONTENT"
    # Alternating pattern may be admissible even when no ordinary frequency band exists.
    if out["periodic_findings"] and out["periodicity_state"]=="UNKNOWN_INSUFFICIENT_DURATION_FOR_FREQUENCY_BAND":
        out["periodicity_state"]="MEASURED_SAMPLE_ALTERNATION_ONLY"
    return out
