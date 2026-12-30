from pathlib import Path
import base64,zlib,struct,subprocess,json,html,time
from seam_rgb_cli import compare_native,sample_native
from test_seam_rgb import square,field
ROOT=Path(__file__).resolve().parent
def png_rgb(f):
    def chunk(t,v):return struct.pack(">I",len(v))+t+v+struct.pack(">I",zlib.crc32(t+v)&0xffffffff)
    raw=b"".join(b"\x00"+f[i:i+192] for i in range(0,len(f),192))
    return "data:image/png;base64,"+base64.b64encode(b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">2I5B",64,64,8,2,0,0,0))+chunk(b"IDAT",zlib.compress(raw))+chunk(b"IEND",b"")).decode()
def clip(path,frames,fps):
    p=subprocess.run(["ffmpeg","-v","error","-nostdin","-threads","1","-f","rawvideo","-pixel_format","rgb24","-video_size","64x64","-framerate",str(fps),"-i","pipe:0","-an","-c:v","ffv1",str(path)],input=b"".join(frames),capture_output=True,timeout=15)
    if p.returncode:raise RuntimeError("synthetic encode failed")
    return path
def c(name,label,desc,before,after,expected_flag=None,verdict=None,fps=(8,8),timing=None):
    return dict(name=name,label=label,description=desc,before=before,after=after,expected_flag=expected_flag,verdict=verdict,fps=fps,timing=timing)
CASES=[
c("smooth","Smooth motion","The shape continues moving right.",[square(x) for x in range(12,28)],[square(x) for x in range(28,44)],verdict="NO_LARGE_MEASURED_CHANGE"),
c("luma","Brightness jump","A sharp luma change across two nearly static clips.",[field(20+i,20+i,20+i) for i in range(16)],[field(210-i,210-i,210-i) for i in range(16)],"LUMA_DISCONTINUITY","REVIEW_RECOMMENDED"),
c("chroma","Color change with similar brightness","Saturated red changes to green with a similar luma.",[field(255,0,0)]*16,[field(0,131,0)]*16,"CHROMA_DISCONTINUITY","REVIEW_RECOMMENDED"),
c("translation","Unexpected translation","A static shape jumps eight pixels between clips.",[square(24)]*16,[square(32)]*16,"EXCESS_TRANSLATION","REVIEW_RECOMMENDED",timing=True),
c("spread","Edge-field spread change","The shape grows abruptly; the metric measures the spread of edges, not identity.",[square(size=12)]*16,[square(size=24)]*16,"EDGE_FIELD_SPREAD_CHANGE","REVIEW_RECOMMENDED"),
c("hold","Repeated boundary","The final and initial images match. This may be an intentional hold.",[square()]*16,[square()]*16,"REPEATED_BOUNDARY","REVIEW_RECOMMENDED"),
c("cut","Intentional cut","The same color transition is explicitly marked as an intentional cut.",[field(255,0,0)]*16,[field(0,131,0)]*16,"CHROMA_DISCONTINUITY","INTENTIONAL_CUT_REVIEW_ONLY"),
c("low_texture","Low texture","A uniform field has insufficient detail to measure translation and edge spread.",[field(30+i,30+i,30+i) for i in range(16)],[field(46+i,46+i,46+i) for i in range(16)],verdict="NO_LARGE_MEASURED_CHANGE"),
c("mixed_fps","Different cadence","8 FPS on the left and 4 FPS on the right; excess displacement comparison is unreliable.",[square(24)]*16,[square(32)]*8,verdict=None,fps=(8,4),timing=False),
c("unknown_intent","Unknown intent","No join intent is specified: it could be continuous or deliberate.",[square(20)]*16,[square(38)]*16,verdict="INTENT_UNSPECIFIED")
]
def make():
    out=ROOT/("DEMO_"+str(time.time_ns()));out.mkdir()
    rows=[];cards=[]
    for case in CASES:
        left=clip(out/(case["name"]+"_A.mkv"),case["before"],case["fps"][0])
        right=clip(out/(case["name"]+"_B.mkv"),case["after"],case["fps"][1])
        mode="intentional_cut" if case["name"]=="cut" else "unknown" if case["name"]=="unknown_intent" else "continuous"
        d=compare_native(left,right,mode)
        expected=(case["verdict"] is None or d["verdict"]==case["verdict"]) and (case["expected_flag"] is None or case["expected_flag"] in d["flags"])
        if case["timing"] is not None:expected=expected and d["sampling"]["translation_timing_compatible"]==case["timing"]
        if case["name"]=="chroma":expected=expected and "LUMA_DISCONTINUITY" not in d["flags"]
        if case["name"]=="mixed_fps":expected=expected and d["translation"]["candidate"] is None and "EXCESS_TRANSLATION" not in d["flags"]
        if case["name"]=="low_texture":expected=expected and d["translation"]["candidate"] is None and d["edge_spread"]["candidate"] is None
        row=dict(case=case["name"],label=case["label"],expected_invariant=expected,result=d)
        rows.append(row)
        a,_=sample_native(left,"end");b,_=sample_native(right,"start")
        H=html.escape
        status="Expected condition met" if expected else "Expected condition not met"
        flags=", ".join(d["flags"]) or "No large measured signals"
        motion=d["translation"]["seam"]
        timing="compatible" if d["sampling"]["translation_timing_compatible"] else "not confirmed"
        cards.append(f"""<section class="card"><div class="top"><h2>{H(case['label'])}</h2><span class="pill {'pass' if expected else 'bad'}">{status}</span></div><p>{H(case['description'])}</p>
        <div class="frames"><div><img src="{png_rgb(a[-1])}"><small>Last frame of clip A</small></div><b>→</b><div><img src="{png_rgb(b[0])}"><small>First frame of clip B</small></div></div>
        <div class="metrics"><div><strong>{d['luma']['seam_mad']:.1f}</strong><small>Luma difference</small></div><div><strong>{d['chroma']['seam_mad']:.1f}</strong><small>Chroma difference</small></div><div><strong>{H(str(motion.get('magnitude','UNKNOWN')))}</strong><small>Translation (32x32 sample)</small></div></div>
        <p><b>{H(d['verdict'])}</b><br>{H(flags)}<br>Timing compatibility: {timing}</p></section>""")
    passed=sum(r["expected_invariant"] for r in rows)
    (out/"results.json").write_text(json.dumps(dict(profile="shotseam-rgb-0.3",suite="synthetic_only",cases=rows,expected_conditions_met=passed,total=len(rows),automatic_approval=False,external_actions=0),ensure_ascii=False,indent=2),"utf-8")
    page="""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>ShotSeam QC · Synthetic Lab</title>
<style>*{box-sizing:border-box}body{margin:0;background:#0b0f18;color:#f0f3f8;font:15px/1.5 system-ui,sans-serif}main{max-width:1180px;margin:auto;padding:40px 24px}header{margin-bottom:26px}h1{font-size:clamp(28px,5vw,46px);margin:7px 0;color:#e3c781}h2{font-size:19px;margin:0}p{color:#ced9e7}small{display:block;color:#9eafbf;font-size:12px}.tag{color:#e3c781;font:12px monospace;letter-spacing:1.6px}.banner{border:1px solid #695b31;background:#262116;border-radius:12px;padding:14px;margin:18px 0}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(304px,1fr));gap:16px}.card{padding:18px;background:#141d2a;border:1px solid #293849;border-radius:14px}.top{display:flex;justify-content:space-between;align-items:flex-start;gap:10px}.pill{font-size:11px;padding:4px 8px;border-radius:12px;white-space:nowrap}.pass{background:#183c31;color:#b5edca}.bad{background:#502623;color:#ffb6b0}.frames{display:flex;align-items:center;gap:12px;margin:16px 0}.frames div{flex:1}.frames img{display:block;width:100%;aspect-ratio:1;object-fit:contain;image-rendering:pixelated;background:#141414;border:1px solid #415066;border-radius:8px}.metrics{display:grid;grid-template-columns:repeat(3,1fr);gap:9px}.metrics div{background:#0b111c;padding:9px;border-radius:8px}.metrics strong{font:18px monospace}.card p{overflow-wrap:anywhere}footer{margin-top:24px;color:#aab8ca}</style>
<main><header><span class="tag">INDEPENDENT CPU LAB · SYNTHETIC ONLY</span><h1>ShotSeam QC 0.3.0 RC3</h1><p>Reviewing adjacent video clips: luma, chroma, unexpected displacement, edge spread and repeated frames.</p>"""+f'<div class="banner"><strong>{passed}/{len(rows)} expected conditions met on synthetic clips.</strong> This is not a real-world accuracy score. No automatic approval, trimming, GPU use or external actions.</div></header><div class="grid">'+''.join(cards)+"""</div><footer>Limitations: small RGB samples; signals do not verify subject identity, physics, 3D camera geometry or sound. UNKNOWN is not a pass. General real-world accuracy is not calibrated. A planned cut is never automatically treated as an error.</footer></main></html>"""
    (out/"index.html").write_text(page,"utf-8")
    print(json.dumps(dict(report=str(out/"index.html"),json=str(out/"results.json"),passed=passed,cases=len(rows)),ensure_ascii=False))
    if passed!=len(rows):raise SystemExit(2)
if __name__=="__main__":make()

