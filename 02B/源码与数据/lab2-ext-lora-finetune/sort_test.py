"""仅验证本次已逐行读过的三段快排回答。"""
import subprocess,sys,json
from pathlib import Path
for version in ['baseline','epoch1','finetuned']:
    code=json.loads(Path('output/'+version+'.json').read_text())[-1]['a'].replace('```python','').replace('```','')
    for seq in ([2,2],[2,1,2],[1],[]):
        call='print(quick_sort_with_duplicates(x))' if version=='baseline' else 'quick_sort(x,0,len(x)-1);print(x)'
        try:
            r=subprocess.run([sys.executable,'-I','-c',code+'\nx='+repr(seq)+'\n'+call],timeout=1,capture_output=True,text=True)
            result=r.stdout.strip() or r.stderr[-100:]
        except subprocess.TimeoutExpired:result='timeout after 1 s'
        print(version,seq,result)
