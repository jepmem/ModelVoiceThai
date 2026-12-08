"""Join existing job IDs into one local WAV and an editable timeline JSON."""
import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from local_config import ROOT
from audio_assembly import assemble_jobs

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scene',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--sample-rate',type=int,default=48000)
    args=parser.parse_args()
    scene=json.loads(args.scene.read_text(encoding='utf-8-sig'))
    output=args.output.resolve()
    if not output.is_relative_to(ROOT/'outputs') or output.suffix.lower()!='.wav':
        parser.error('--output must be a new .wav inside the project outputs folder')
    print(json.dumps(assemble_jobs(ROOT,scene['tracks'],output,args.sample_rate),ensure_ascii=True))
