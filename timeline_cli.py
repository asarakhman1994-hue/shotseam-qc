"""Native bounded full-clip timeline CLI."""
import argparse,json,math,re,subprocess,zlib
from seam_cli import local_clip,probe_info,fingerprint,verify_unchanged,PROTOCOLS,FORMATS,error_payload
from seam_rgb import RGB_BYTES
from timeline import inspect_timeline,INTENTS,MAX_FRAMES

def sample_clip(value):
    p=local_clip(value);identity=fingerprint(p);geometry=probe_info(p)
    # A MAX_FRAMES+1 sentinel means full clip is beyond the cap: do not report a misleading prefix.
    args=["ffmpeg","-v","info","-xerror","-nostdin","-hwaccel","none","-threads","1","-filter_threads","1",
          "-protocol_whitelist",PROTOCOLS,"-format_whitelist",FORMATS,"-i",str(p),
          "-map","0:V:0","-an","-sn","-dn","-vf","scale=64:64,format=rgb24,showinfo",
          "-fps_mode","passthrough","-frames:v",str(MAX_FRAMES+1),"-f","rawvideo","-pix_fmt","rgb24","pipe:1"]
    proc=subprocess.run(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=45,check=False)
    if proc.returncode:raise ValueError("local timeline decoder refused input")
    raw=proc.stdout
    if not raw or len(raw)%RGB_BYTES:raise ValueError("incomplete timeline sample")
    count=len(raw)//RGB_BYTES
    if count>MAX_FRAMES:raise ValueError("timeline frame cap reached; shorten the clip to 600 native frames or fewer")
    if count<3:raise ValueError("timeline requires three or more native frames")
    frames=[raw[i:i+RGB_BYTES] for i in range(0,len(raw),RGB_BYTES)]
    observed=[]
    for match in re.finditer(rb"\bn:\s*(\d+)\s+pts:\s*(-?\d+)\s+pts_time:\s*([-+0-9.eE]+)[^\r\n]*?\bchecksum:([0-9A-Fa-f]{8})",proc.stderr):
        try:observed.append((int(match.group(1)),int(match.group(2)),float(match.group(3)),int(match.group(4),16)))
        except ValueError:pass
    valid_map=len(observed)==count and all(i==ordinal and checksum==zlib.adler32(frames[i],0) and math.isfinite(t) for i,(ordinal,_,t,checksum) in enumerate(observed))
    verify_unchanged(p,identity)
    return frames,[row[2] for row in observed] if valid_map else None,[row[1] for row in observed] if valid_map else None,geometry

def compare_clip(clip,intent="unknown"):
    frames,seconds,pts,geometry=sample_clip(clip)
    result=inspect_timeline(frames,seconds,intent,pts)
    result["sampling"]={"method":"native_64x64_rgb24","geometry":geometry,"complete_clip":True,"native_frame_cap":MAX_FRAMES,"decoder_timeout_seconds":45}
    return result

def main(argv=None):
    parser=argparse.ArgumentParser(description="Review native-frame global luma/chroma changes within one local clip")
    parser.add_argument("clip")
    parser.add_argument("--intent",choices=INTENTS,default="unknown")
    args=parser.parse_args(argv)
    try:print(json.dumps(compare_clip(args.clip,args.intent),indent=2,allow_nan=False))
    except (ValueError,OSError,KeyError,TypeError,subprocess.SubprocessError) as e:
        print(json.dumps(error_payload(e)));return 2
    return 0
if __name__=="__main__":raise SystemExit(main())
