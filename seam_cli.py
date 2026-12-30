"""Bounded local clip decoder for the independent ShotSeam pilot. CPU-only, no audio."""
import argparse,json,math,subprocess,os,stat,sys
from pathlib import Path
from seam_baseline import inspect,PIXELS
ALLOWED={".mp4",".mov",".mkv",".webm",".avi"}
PROTOCOLS="file,pipe"
FORMATS="mov,matroska,webm,avi"
VERSION="0.3.0rc3"
def _reject_path(raw):
    if not isinstance(raw,(str,os.PathLike)):raise ValueError("path required")
    text=os.fspath(raw)
    if not isinstance(text,str) or not text or text.startswith(("\\","//")) or "://" in text or text.lower().startswith(("file:","smb:")):
        raise ValueError("supported local video file required")
    return text
def _local_windows_drive(p):
    if os.name!="nt":return
    import ctypes
    if not p.drive or p.drive.startswith("\\"):raise ValueError("local Windows drive required")
    # DRIVE_FIXED=3, DRIVE_REMOVABLE=2. Reject remote, unknown and device paths.
    if ctypes.windll.kernel32.GetDriveTypeW(p.anchor) not in (2,3):raise ValueError("network or unsupported drive refused")
def local_clip(value):
    text=_reject_path(value)
    q=Path(text).expanduser()
    if q.suffix.lower() not in ALLOWED:raise ValueError("supported local video file required")
    p=q.absolute()
    _local_windows_drive(p)
    # Reject symlinks/junctions before resolving; no transparent remote redirection.
    for part in reversed((p,*p.parents)):
        st=part.lstat()
        if stat.S_ISLNK(st.st_mode) or getattr(st,"st_file_attributes",0)&getattr(stat,"FILE_ATTRIBUTE_REPARSE_POINT",0):
            raise ValueError("symlink or reparse path refused")
    p=p.resolve(strict=True);_reject_path(str(p));_local_windows_drive(p)
    if not p.is_file():raise ValueError("supported local video file required")
    if p.stat().st_size>500_000_000:raise ValueError("pilot file size limit 500 MB")
    return p
def run(args,timeout):
    p=subprocess.run(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=False,timeout=timeout)
    if p.returncode:raise ValueError("local media reader refused input")
    return p.stdout
def fingerprint(p):
    """Cheap identity check, not a cryptographic integrity guarantee."""
    st=p.stat()
    return (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns)
def verify_unchanged(p,identity):
    if fingerprint(p)!=identity:raise ValueError("input changed during inspection")
def probe_info(p):
    data=json.loads(run(["ffprobe","-v","error","-protocol_whitelist",PROTOCOLS,"-format_whitelist",FORMATS,"-select_streams","V:0","-show_entries","stream=width,height,start_time,duration,sample_aspect_ratio:stream_side_data=rotation:format=duration,start_time","-of","json",str(p)],8))
    duration=float(data["format"]["duration"])
    streams=data.get("streams",[])
    if not math.isfinite(duration) or not .5<=duration<=120 or len(streams)!=1:raise ValueError("pilot accepts single selected video stream and 0.5–120 s duration")
    w,h=streams[0]["width"],streams[0]["height"]
    if type(w) is not int or type(h) is not int or not 1<=w<=4096 or not 1<=h<=4096 or w*h>9_000_000:raise ValueError("video resolution exceeds pilot limits")
    stream=streams[0]
    # Container duration can include a longer audio track; prefer valid video duration.
    try:vd=float(stream.get("duration"))
    except (TypeError,ValueError):vd=None
    duration_source="container"
    if vd is not None and math.isfinite(vd) and vd>0:
        if not .5<=vd<=120:raise ValueError("video stream duration outside limits")
        duration=vd
        duration_source="video_stream"
    # ffmpeg -ss is relative to container start; a video stream may begin after audio.
    offset=0.0
    try:
        vs=float(stream.get("start_time"));cs=float(data["format"].get("start_time"))
        offset=vs-cs if math.isfinite(vs) and math.isfinite(cs) else 0.0
        if offset<0 or offset>120:raise ValueError("video stream start offset outside limits")
    except (TypeError,KeyError):offset=0.0
    except ValueError:
        if stream.get("start_time") not in (None,"N/A") and data["format"].get("start_time") not in (None,"N/A"):raise
        offset=0.0
    sar=stream.get("sample_aspect_ratio")
    if sar in (None,"N/A","0:1"):sar="1:1"
    try:
        n,d=map(int,sar.split(":"))
        aspect=(w*n)/(h*d) if n>0 and d>0 else None
    except (ValueError,TypeError,ZeroDivisionError):aspect=None
    rotations=[side["rotation"] for side in stream.get("side_data_list",[]) if "rotation" in side]
    rotation=0
    if rotations:
        try:
            value=float(rotations[0])
            if not math.isfinite(value) or abs(value/90-round(value/90))>1e-3:raise ValueError()
            rotation=int(round(value/90)*90)%360
            if rotation in (90,270) and aspect is not None:aspect=1/aspect
        except (ValueError,TypeError):
            rotation=None;aspect=None
    if aspect is not None and (not math.isfinite(aspect) or aspect<=0):aspect=None
    return dict(duration_seconds=duration,duration_source=duration_source,video_start_offset_seconds=offset,width=w,height=h,display_aspect_ratio=aspect,display_rotation_degrees=rotation)
def probe(p):
    return probe_info(p)["duration_seconds"]
def sample(value,edge):
    from seam_rgb_cli import sample_native
    from seam_rgb import split
    frames,_=sample_native(value,edge)
    return [split(f)[0] for f in frames]
def compare_files(left,right,intent="unknown"):
    from seam_rgb_cli import sample_native
    from seam_rgb import split
    a_path,b_path=local_clip(left),local_clip(right)
    a_id,b_id=fingerprint(a_path),fingerprint(b_path)
    a,aa=sample_native(a_path,"end");b,bb=sample_native(b_path,"start")
    verify_unchanged(a_path,a_id);verify_unchanged(b_path,b_id)
    result=inspect([split(f)[0] for f in a],[split(f)[0] for f in b],intent)
    result["sampling"]={"before":aa,"after":bb,"notes":"Native frames; equal luma is not proof of identical RGB."}
    return result
def error_payload(e):
    if isinstance(e,FileNotFoundError):message="input file or required FFmpeg executable not found"
    elif isinstance(e,subprocess.TimeoutExpired):message="media reader timeout; boundary unknown"
    elif isinstance(e,(OSError,KeyError,TypeError,json.JSONDecodeError)):message="cannot inspect input metadata or local file"
    elif isinstance(e,ValueError):message=str(e)[:160]
    else:message="media reader failed; boundary unknown"
    return {"schema":"shotseam-error-0.1","state":"UNKNOWN","error":message,"automatic_approval":False,"automatic_trim":False,"external_actions":0}
def main():
    if len(sys.argv)>1 and sys.argv[1]=="timeline":
        from timeline_cli import main as timeline_main
        return timeline_main(sys.argv[2:])
    parser=argparse.ArgumentParser(description="Review-only local video join baseline",epilog="For one-clip temporal color review: seam_cli.py timeline CLIP --intent stable_light")
    parser.add_argument("--version",action="version",version=VERSION);parser.add_argument("left");parser.add_argument("right");parser.add_argument("--intent",choices=("continuous","intentional_cut","unknown"),default="unknown");parser.add_argument("--profile",choices=("gray","rgb"),default="rgb")
    args=parser.parse_args()
    try:
        if args.profile=="rgb":
            from seam_rgb_cli import compare_native
            result=compare_native(args.left,args.right,args.intent)
        else:result=compare_files(args.left,args.right,args.intent)
        print(json.dumps(result,indent=2))
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError) as e:
        print(json.dumps(error_payload(e)));return 2
    return 0
if __name__=="__main__":raise SystemExit(main())

