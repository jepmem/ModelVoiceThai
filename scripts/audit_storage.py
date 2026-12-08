"""Read-only size inventory: never follows reparse points or deletes any file."""
import os
import sys
import json
import heapq
from collections import defaultdict
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from local_config import ROOT


def inventory(root):
    root=root.resolve();groups=defaultdict(lambda:dict(bytes=0,files=0));largest=[]
    total=0;count=0;errors=[];skipped=[];stack=[root];seen={};duplicates=0
    while stack:
        folder=stack.pop()
        try:
            with os.scandir(folder) as entries:
                for entry in entries:
                    path=Path(entry.path)
                    try:
                        stat=entry.stat(follow_symlinks=False)
                        if getattr(stat,'st_file_attributes',0)&0x400 or entry.is_symlink():
                            skipped.append(str(path.relative_to(root)));continue
                        if entry.is_dir(follow_symlinks=False):stack.append(path);continue
                        if not entry.is_file(follow_symlinks=False):continue
                        relative=path.relative_to(root);parts=relative.parts;size=stat.st_size
                        count+=1;total+=size
                        for depth in (1,2,3):
                            key='/'.join(parts[:depth]) if len(parts)>depth else '/'.join(parts[:-1])+('/[files]' if len(parts)>1 else '[root files]')
                            # Exactly one group per depth; prefix depth distinguishes parents.
                            group=groups[f'{depth}:{key}'];group['bytes']+=size;group['files']+=1
                        if stat.st_ino:
                            key=(stat.st_dev,stat.st_ino)
                            if key in seen:duplicates+=size
                            else:seen[key]=size
                        item=(size,str(relative))
                        if len(largest)<35:heapq.heappush(largest,item)
                        elif item>largest[0]:heapq.heapreplace(largest,item)
                    except OSError as exc:errors.append(dict(path=str(path),error=str(exc)))
        except OSError as exc:errors.append(dict(path=str(folder),error=str(exc)))
    rows=[dict(depth=int(key.split(':',1)[0]),path=key.split(':',1)[1],**value) for key,value in groups.items()]
    return dict(root=str(root),total_bytes=total,file_count=count,hardlink_duplicate_bytes=duplicates,
                unique_file_id_bytes=total-duplicates,method='Sum of logical file sizes; hardlink deduplication within this folder only, not allocated disk space',
                groups=sorted(rows,key=lambda r:(r['depth'],-r['bytes'])),
                largest_files=[dict(bytes=size,path=path) for size,path in sorted(largest,reverse=True)],
                skipped_reparse_points=skipped,errors=errors)


if __name__=='__main__':
    report=inventory(ROOT)
    target=ROOT/'data/diagnostics/storage-20261201.json';target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='groups' and k!='largest_files'},ensure_ascii=False))
    for row in report['groups']:
        if row['depth']==1 or (row['depth']==2 and row['bytes']>150*1024**2):print(json.dumps(row,ensure_ascii=False))
