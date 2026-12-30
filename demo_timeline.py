"""Generate a small synthetic, silent temporal diagnostic example."""
from pathlib import Path
import json,subprocess,sys,time
from test_seam_rgb import field
ROOT=Path(__file__).resolve().parent
def run():
    output=ROOT/("DEMO_TIMELINE_"+str(time.time_ns()));output.mkdir()
    gray=lambda n:field(n,n,n)
    scenarios=[
      ("encoded_luma_step",[gray(40)]*8+[gray(95)]*8,"stable_light","LUMA_JUMP_CANDIDATE","REVIEW_RECOMMENDED",True),
      ("alternating_luma",[gray(v) for v in (30,50,30,50,30,50,30,50)],"stable_light","LUMA_OSCILLATION_CANDIDATE","REVIEW_RECOMMENDED",False),
      ("intended_drift",[gray(v) for v in range(30,58,2)],"intentional_change","LUMA_GRADUAL_DRIFT_CANDIDATE","INTENTIONAL_CHANGE_REVIEW_ONLY",False),
      ("ambiguous_content",[gray(30)]*3+[bytes((180,180,180))*1024+bytes((30,30,30))*3072]*3,"stable_light",None,"UNKNOWN_CONTENT_CHANGE_REVIEW",False)]
    summary=[]
    for name,frames,intent,flag,verdict,mp4 in scenarios:
        target=output/(name+(".mp4" if mp4 else ".mkv"))
        cmd=["ffmpeg","-v","error","-nostdin","-threads","1","-f","rawvideo","-pixel_format","rgb24","-video_size","64x64","-framerate","8","-i","pipe:0","-an","-c:v","libx264" if mp4 else "ffv1"]
        if mp4:cmd+=["-pix_fmt","yuv420p","-crf","25"]
        proc=subprocess.run(cmd+[str(target)],input=b"".join(frames),capture_output=True,timeout=30)
        if proc.returncode:raise RuntimeError("synthetic encode failed")
        proc=subprocess.run([sys.executable,"-B",str(ROOT/"seam_cli.py"),"timeline",str(target),"--intent",intent],capture_output=True,timeout=60)
        if proc.returncode:raise RuntimeError("synthetic timeline failed")
        report=json.loads(proc.stdout)
        passed=report["verdict"]==verdict and (flag is None or flag in report["signals"]) and not report["automatic_approval"]
        if name=="encoded_luma_step":passed=passed and report["worst_luma_transition"]["to_frame"]==8 and abs(report["worst_luma_transition"]["pts_seconds"]-1)<.001
        (output/(name+".json")).write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
        summary.append({"case":name,"expected_invariant":passed,"verdict":report["verdict"]})
    passed=sum(row["expected_invariant"] for row in summary)
    (output/"summary.json").write_text(json.dumps({"synthetic_only":True,"cases":summary,"passed":passed,"total":len(summary)},indent=2)+"\n",encoding="utf-8")
    print(json.dumps({"output":str(output),"passed":passed,"cases":len(summary)}))
    return 0 if passed==len(summary) else 2
if __name__=="__main__":raise SystemExit(run())
