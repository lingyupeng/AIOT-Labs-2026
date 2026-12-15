from test_size_options import *
rows=[]
for i in (2,4):
    s=requests.post(url+'/api/voice-to-text',files={'audio':Path(f'samples/{i}.wav').read_bytes()}).json()['text']
    for q in [s,s+'请仔细核对，只给出简短答案。']:
        rows.append([q,query('small',q)])
Path('evidence/flow.json').write_text(json.dumps(rows,ensure_ascii=False))
agent_rows=[[q,query('small',q,True)] for q,_ in rows[::2]]
Path('evidence/flow-agent.json').write_text(json.dumps(agent_rows,ensure_ascii=False))
