"""针对参数丢失的补充实验。去除完全重复的关系，将 Top 3 文本和一跳子图同时送入。"""
from main_ext import *
g=json.loads(file.read_text())
lookup=vectors()
q=questions[0]['q']
t=time.perf_counter()
hits,sub=search(g,q)
selected=lookup(q)
context='\n'.join(dict.fromkeys(' | '.join(x) for x in sub))+'\n'+'\n'.join(docs[x] for x in selected)
prompt=Path('prompts/wiki_prompt.txt').read_text().format(kb=context,query=q,source='一跳子图与向量原文')
text,reason=ask(prompt,limit=480)
save('results/hybrid.json',dict(question=q,hits=hits,sources=selected,answer=text,seconds=round(time.perf_counter()-t,3)))
