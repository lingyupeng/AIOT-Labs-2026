import requests,json,re,time
from pathlib import Path
rows=[]
for noise in ['','_noise']:
    for i,q in enumerate(Path('samples/phrases.txt').read_text().splitlines(),1):
        t=time.perf_counter()
        r=requests.post('http://127.0.0.1:5055/api/voice-to-text',files={'audio':Path(f'samples/{i}{noise}.wav').read_bytes()})
        r.raise_for_status()
        s=r.json()['text']
        rows.append([q,s,re.sub(r'[^一-龥0-9]','',s)==q,round(time.perf_counter()-t,3)])
        print(rows[-1],flush=True)
Path('evidence/voice.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2))
