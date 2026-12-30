"""Local test runner; no installation or network actions."""
import shutil,subprocess,sys
from pathlib import Path
if __name__=="__main__":
    modules=['test_seam_baseline', 'test_seam_cli', 'test_seam_rgb', 'test_seam_rgb_cli', 'test_entrypoint', 'test_timeline', 'test_timeline_advanced']
    tools=['ffmpeg', 'ffprobe']
    missing=[t for t in tools if not shutil.which(t)]
    if missing:
        print("Missing preinstalled commands: "+", ".join(missing),file=sys.stderr)
        sys.exit(2)
    print(sys.version.split()[0],flush=True)
    sys.exit(subprocess.call([sys.executable,"-B","-m","unittest","-v",*modules],cwd=Path(__file__).resolve().parent))
