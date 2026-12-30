"""Native-frame RGB boundary sampling for the independent ShotSeam pilot."""
from pathlib import Path
import math,re,subprocess,zlib
from statistics import median
from seam_cli import local_clip,probe_info,fingerprint,verify_unchanged,PROTOCOLS,FORMATS
from seam_rgb import inspect_rgb,RGB_BYTES
MAX_NATIVE=96
def sample_native(value,edge):
    p=local_clip(value);identity=fingerprint(p);geometry=probe_info(p);duration=geometry["duration_seconds"]
    if edge not in ("start","end"):raise ValueError("edge")
    window=min(.75,duration);offset=geometry["video_start_offset_seconds"]
    end=(offset+duration) if geometry["duration_source"]=="video_stream" else duration
    start=max(offset,end-window) if edge=="end" else offset
    args=["ffmpeg","-v","info","-xerror","-nostdin","-hwaccel","none","-threads","1","-filter_threads","1","-protocol_whitelist",PROTOCOLS,"-format_whitelist",FORMATS,"-ss",f"{start:.6f}","-i",str(p)]
    # For the end, decode until actual EOF instead of claiming the first few frames of a tail are the boundary.
    if edge=="start":args+=["-t",f"{window:.6f}"]
    args+=["-map","0:V:0","-an","-sn","-dn","-vf","scale=64:64,format=rgb24,showinfo","-fps_mode","passthrough","-frames:v",str(MAX_NATIVE),"-f","rawvideo","-pix_fmt","rgb24","pipe:1"]
    proc=subprocess.run(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=False,timeout=15)
    if proc.returncode:raise ValueError("local RGB media reader refused input")
    raw=proc.stdout
    if not raw or len(raw)%RGB_BYTES:raise ValueError("incomplete RGB native-frame sample")
    count=len(raw)//RGB_BYTES
    if not 2<=count<MAX_NATIVE:raise ValueError("too few native frames or source frame limit reached; boundary unknown")
    frames=[raw[i:i+RGB_BYTES] for i in range(0,len(raw),RGB_BYTES)]
    # Preserve consecutive real samples, not resampled duplicates; cap analysis cost.
    selected=frames[-8:] if edge=="end" else frames[:8]
    # showinfo records original native-frame timing after seeking; only within-clip intervals are compared.
    observed=[]
    for match in re.finditer(rb"\bn:\s*(\d+)\s+pts:\s*[^ ]+\s+pts_time:\s*([-+0-9.eE]+)[^\r\n]*?\bchecksum:([0-9A-Fa-f]{8})",proc.stderr):
        try:observed.append((int(match.group(1)),float(match.group(2)),int(match.group(3),16)))
        except ValueError:pass
    # Filters may log one extra input at the -t cutoff. Prove mapping to emitted frames via index+checksum.
    prefix=observed[:count]
    valid_map=(len(prefix)==count and all(n==i and checksum==zlib.adler32(frames[i],0) for i,(n,pts,checksum) in enumerate(prefix)))
    if edge=="end" and len(observed)>count:raise ValueError("tail filter emitted additional unreturned frames; boundary unknown")
    pts=[t for _,t,_ in prefix] if valid_map else []
    pts=pts[-8:] if edge=="end" else pts[:8]
    deltas=[b-a for a,b in zip(pts,pts[1:])]
    valid=len(deltas)>=1 and all(math.isfinite(x) and x>0 for x in deltas)
    med=median(deltas) if valid else None
    stable=bool(valid and max(abs(x-med) for x in deltas)<=max(.001,.12*med))
    timing=dict(state="STABLE_NATIVE_INTERVALS" if stable else ("VARIABLE_OR_UNSTABLE" if valid else "UNKNOWN"),median_seconds=round(med,6) if med is not None else None,intervals=len(deltas))
    verify_unchanged(p,identity)
    return selected,dict(decoded_native_frames=count,selected_consecutive_frames=len(selected),edge=edge,sampling="native_passthrough",limit=MAX_NATIVE,timing=timing,geometry=geometry)
def compare_native(left,right,intent="unknown"):
    a_path,b_path=local_clip(left),local_clip(right)
    a_id,b_id=fingerprint(a_path),fingerprint(b_path)
    a,aa=sample_native(a_path,"end");b,bb=sample_native(b_path,"start")
    verify_unchanged(a_path,a_id);verify_unchanged(b_path,b_id)
    ta,tb=aa["timing"],bb["timing"]
    compatible=(ta["state"]==tb["state"]=="STABLE_NATIVE_INTERVALS" and min(ta["median_seconds"],tb["median_seconds"])>0 and max(ta["median_seconds"],tb["median_seconds"])/min(ta["median_seconds"],tb["median_seconds"])<=1.15)
    ga,gb=aa["geometry"],bb["geometry"]
    ar1,ar2=ga["display_aspect_ratio"],gb["display_aspect_ratio"]
    geometry_compatible=bool(ar1 and ar2 and max(ar1,ar2)/min(ar1,ar2)<=1.01)
    d=inspect_rgb(a,b,intent,timing_compatible=compatible,geometry_compatible=geometry_compatible)
    d["sampling"]=dict(before=aa,after=bb,translation_timing_compatible=compatible,geometry_compatible=geometry_compatible,notes="Consecutive native frames; no resampling duplicates. Geometric candidates withheld if display aspect ratios differ or are unknown; translation also requires compatible observed timing. Exact inter-clip elapsed time is unknown.")
    return d

