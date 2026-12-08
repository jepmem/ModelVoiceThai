"""Verify the completed 120 exports, unchanged comparison modes, and replace ZIP."""
import sys,json,hashlib,zipfile,shutil,subprocess
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from local_config import ROOT

def package():
    folder=ROOT/'output_render';manifest=json.loads((folder/'manifest.json').read_text('utf-8'))
    assert manifest['verified'] and manifest['total_files']==120 and len(manifest['files'])==120
    previous=json.loads((ROOT/'.cache/original-before-rerender-manifest.json').read_text('utf-8'))
    old={(r['model'],r['mode'],r['profile_id']):r for r in previous['files']}
    ffmpeg=shutil.which('ffmpeg');assert ffmpeg
    for row in manifest['files']:
        path=(ROOT/row['path']).resolve();assert path.is_relative_to(folder.resolve())
        assert hashlib.sha256(path.read_bytes()).hexdigest()==row['mp3_sha256']
        if row['mode']!='original':
            baseline=old[row['model'],row['mode'],row['profile_id']]['mp3_sha256']
            delivery=row.get('export_loudness',{})
            assert row['mp3_sha256']==baseline or (
                delivery.get('adjusted') and delivery.get('before_sha256')==baseline
                and delivery.get('after_sha256')==row['mp3_sha256'])
        subprocess.run([ffmpeg,'-v','error','-i',str(path),'-f','null','-'],check=True,capture_output=True)
    assert len(list(folder.rglob('*.mp3')))==120 and not list(folder.rglob('*.tmp.mp3'))
    temp=ROOT/'.cache/output_render_20261205.tmp.zip';target=ROOT/'output_render_20261205.zip'
    with zipfile.ZipFile(temp,'w',zipfile.ZIP_DEFLATED) as z:
        for p in sorted(folder.rglob('*')):
            if p.is_file():z.write(p,p.relative_to(ROOT))
    with zipfile.ZipFile(temp) as z:
        assert z.testzip() is None and sum(n.endswith('.mp3') for n in z.namelist())==120
    temp.replace(target)
    print(json.dumps(dict(verified_mp3s=120,volume_adjusted_exports=sum(bool(r.get('export_loudness',{}).get('adjusted')) for r in manifest['files']),zip_bytes=target.stat().st_size)))

if __name__=='__main__':package()
