"""Build a standalone Python zipapp containing only the runtime modules."""
from pathlib import Path
import argparse, shutil, tempfile, zipapp
ROOT=Path(__file__).resolve().parent
MODULES=("seam_baseline.py","seam_cli.py","seam_rgb.py","seam_rgb_cli.py","timeline.py","timeline_cli.py","timeline_advanced.py")
def build(output):
    output=Path(output).absolute()
    if output.exists():raise FileExistsError("output already exists")
    with tempfile.TemporaryDirectory() as tmp:
        stage=Path(tmp)
        for name in (*MODULES,"LICENSE"):shutil.copyfile(ROOT/name,stage/name)
        (stage/"__main__.py").write_text("from seam_cli import main\nraise SystemExit(main())\n",encoding="utf-8")
        zipapp.create_archive(stage,output,interpreter="/usr/bin/env python3",compressed=True)
    return output
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("output")
    print(build(p.parse_args().output))
