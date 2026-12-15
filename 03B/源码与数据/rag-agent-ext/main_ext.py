import os,sys,time,json,re
from pathlib import Path
import requests,networkx as nx
base=os.getenv('LLM_BASE_URL','http://127.0.0.1:18083/v1')
docs={p.stem:p.read_text().strip() for p in sorted(Path('data').glob('*.txt'))}
questions=json.loads(Path('data/test_questions.json').read_text())
file=Path('graph/graph.json')
refuse='抱歉，资料中未找到该问题的相关答案。'
def save(p,obj):Path(p).write_text(json.dumps(obj,ensure_ascii=False,indent=2))
def ask(q,extract=False,limit=350):
    args=dict(model='qwen3.5-2b',messages=[dict(role='user',content=q)],temperature=0,max_tokens=limit,chat_template_kwargs=dict(enable_thinking=False))
    if extract:args['json_schema']=dict(type='array',items=dict(type='array',items=dict(type='string'),minItems=3,maxItems=3),minItems=2,maxItems=8)
    r=requests.post(base+'/chat/completions',json=args,timeout=180)
    r.raise_for_status()
    a=r.json()['choices'][0]
    return a['message']['content'].strip(),a['finish_reason']
def build():
    triples=[];G=nx.Graph()
    for src,text in docs.items():
        ins='提取2到8条事实三元组，每条为[主体,关系,客体]。只输出JSON二维数组。保留具体参数、数值和作用，不输出网址。'
        if src.startswith('npm'):
            title=re.search('《(.*?)》',text)[1]
            ins+='每条主体统一用'+title+'，只抽作者、本幅尺寸、本幅质地、主题、技法。'
        elif src=='course-1':ins+='主体统一用llama.cpp，关系写参数名，客体写作用。'
        else:ins+='主体用组件名，关系写用途，客体写作用。'
        t=time.perf_counter()
        for extra in ['', '缩短每条内容，最多五条。']:
            raw,reason=ask(ins+extra+'\n'+text.split('資料提供')[0],True,420)
            try:
                ts=json.loads(raw);break
            except ValueError:
                if extra:raise
        for s,r,o in ts:
            s=s.strip('《》 ')
            triples.append([s,r,o,src]);G.add_edge(s,o)
        print(src,len(ts),round(time.perf_counter()-t,2),flush=True)
    groups=nx.community.louvain_communities(G,seed=42)
    communities=[]
    for group in groups:
        subset=[x for x in triples if x[0] in group or x[2] in group]
        desc=ask('依据以下事实归纳成一段简体中文社区摘要。保留作品、技术组件名称与作用，不编造。最多100字。\n'+str(subset),limit=230)[0]
        communities.append(dict(nodes=sorted(group),summary=desc))
        print('社区',len(group),desc,flush=True)
    save(file,dict(entities=sorted(G.nodes),triples=triples,communities=communities))
def vectors():
    import onnxruntime as ort,numpy as np
    from tokenizers import Tokenizer
    folder=Path(os.getenv('MINILM_DIR',str(Path.home()/'.cache/chroma/onnx_models/all-MiniLM-L6-v2/onnx')))
    tok=Tokenizer.from_file(str(folder/'tokenizer.json'));tok.enable_padding();tok.enable_truncation(max_length=256)
    sess=ort.InferenceSession(str(folder/'model.onnx'),providers=['CPUExecutionProvider'])
    def embed(texts):
        batch=tok.encode_batch(texts)
        inputs={k:np.array([getattr(x,v) for x in batch],dtype=np.int64) for k,v in [('input_ids','ids'),('attention_mask','attention_mask'),('token_type_ids','type_ids')]}
        h=sess.run(None,inputs)[0]
        h=(h*inputs['attention_mask'][:,:,None]).sum(1)
        return h/np.linalg.norm(h,axis=1,keepdims=True)
    matrix=embed(list(docs.values()))
    def retrieve(q):
        sims=matrix@embed([q])[0]
        titles=re.findall('《(.*?)》',q)
        order=sorted(range(len(docs)),key=lambda i:(any('《'+s+'》' in list(docs.values())[i] for s in titles),sims[i]),reverse=True)
        return [list(docs)[i] for i in order[:3]]
    return retrieve
def search(g,q):
    hits=[s for s in g['entities'] if s and s in q]
    if not hits:
        pairs=lambda s:set(zip(s,s[1:]))
        hits=[s for s in g['entities'] if pairs(s)&pairs(q)]
    hits=sorted(hits,key=len,reverse=True)[:5]
    return hits,[x for x in g['triples'] if x[0] in hits or x[2] in hits]
def answer(mode,q):
    t=time.perf_counter();hits=[];source=mode
    if mode=='wiki':
        source='知识库 Wiki 全文';kb='\n'.join(docs.values());count=len(docs)
    elif mode=='vector':
        hits=retrieve(q);kb='\n'.join(docs[x] for x in hits);source='、'.join(hits);count=len(hits)
    elif mode=='graph-global':
        kb='\n'.join(c['summary'] for c in graph['communities']);count=len(graph['communities']);source='图谱社区摘要'
    else:
        hits,sub=search(graph,q);kb='\n'.join(' | '.join(x) for x in sub);count=len(sub);source='一跳子图'
    prompt=Path('prompts/wiki_prompt.txt').read_text().format(kb=kb,query=q,source=source)
    text,reason=ask(prompt,limit=480) if kb else (refuse,'no_match')
    return dict(mode=mode,hits=hits,count=count,seconds=round(time.perf_counter()-t,3),answer=text,finish=reason)
if __name__=='__main__':
    mode=sys.argv[1]
    if mode=='graph-build':build();sys.exit()
    if mode in ('vector','compare'):retrieve=vectors()
    if mode not in ('wiki','vector'):graph=json.loads(file.read_text())
    if mode!='compare':print(answer(mode,sys.argv[2]));sys.exit()
    records=[];md='# 三种知识增强方案实测\n'
    for x in questions:
        md+='\n## '+x['q']+'\n'
        for name in ['wiki','graph-global' if x['type']=='global' else 'graph','vector']:
            item=answer(name,x['q']);records.append(dict(**x,**item));print(item,flush=True)
            md+=f"\n### {name} · {item['seconds']} s · 召回 {item['count']}\n\n"+item['answer']+'\n'
            save('results/records.json',records)
            Path('results/comparison.md').write_text(md)
