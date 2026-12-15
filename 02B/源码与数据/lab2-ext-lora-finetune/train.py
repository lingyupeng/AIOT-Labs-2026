import random,json,csv,re,time,platform,importlib.metadata as meta
from pathlib import Path
import mlx.core as mx, mlx.nn as nn, mlx.optimizers as optim
from mlx.utils import tree_flatten
from mlx_lm import load
from mlx_lm.tuner.lora import LoRALinear
random.seed(42);mx.random.seed(42)
print(platform.python_version(),mx.default_device(),{k:meta.version(k) for k in ['mlx','mlx-lm','transformers','gguf']})
model,tok=load('../hf')
model.freeze()
base=sum(v.size for k,v in tree_flatten(model.parameters()))
block=model.layers[-1]
for obj,key in [(block.mlp,'gate_proj'),(block.mlp,'down_proj'),(block.mlp,'up_proj'),(block.self_attn,'o_proj')]:
    setattr(obj,key,LoRALinear.from_base(getattr(obj,key),r=16,scale=2.0,dropout=.05))
model.train()
def params():return dict(tree_flatten(model.trainable_parameters()))
n=sum(v.size for v in params().values())
print('trainable',n,'total',base+n,'ratio',n/(base+n)*100, list(params()))
system='你是一个乐于助人的中文 AI 助手，回答要简洁准确。'
rows=list(csv.DictReader(open('../train.csv',encoding='utf-8-sig')))
seen=set(); pool=[]
for r in rows:
    q=(r['instruction']+'\n'+r['input']).strip()
    a=r['output'].strip()
    if q in seen or not a or len(q)+len(a)>100 or not all(re.search('[一-龥]',s) for s in (q,a)):continue
    seen.add(q);pool.append((q,a))
print('raw',len(rows),'eligible',len(pool))
random.shuffle(pool)
examples=[]
with open('data/public_chat.jsonl','w') as f:
    for q,a in pool:
        msgs=[dict(role=r,content=s) for r,s in zip(['system','user','assistant'],[system,q,a])]
        prompt=tok.apply_chat_template(msgs[:2],tokenize=False,add_generation_prompt=True,enable_thinking=False)
        ids=tok.encode(prompt,add_special_tokens=False)
        target=tok.encode(a+'<|im_end|>',add_special_tokens=False)
        if len(ids)+len(target)>128:continue
        examples.append((ids,target))
        print(json.dumps({'messages':msgs},ensure_ascii=False),file=f)
        if len(examples)==500:break
print('samples',len(examples),'tokens',sum(len(x)+len(y) for x,y in examples),'batch 4 epochs 2 r16 alpha32 dropout 0.05 adamw lr 0.0001')
def loss(m,x,ii,jj,labels):
    net=m.language_model.model
    h=net(x)[ii,jj]
    logits=net.embed_tokens.as_linear(h)
    return nn.losses.cross_entropy(logits.astype(mx.float32),labels,reduction='mean')
grad=nn.value_and_grad(model,loss)
opt=optim.AdamW(learning_rate=1e-4)
t=time.time()
for epoch in [1,2]:
    random.shuffle(examples);ls=[]
    for i in range(0,len(examples),4):
        batch=examples[i:i+4]
        width=max(len(p)+len(a) for p,a in batch)
        ids=[];ii=[];jj=[];labels=[]
        for k,(p,a) in enumerate(batch):
            ids.append(p+a+[0]*(width-len(p)-len(a)))
            ii.extend([k]*len(a));jj.extend(range(len(p)-1,len(p)+len(a)-1));labels.extend(a)
        val,g=grad(model,*map(mx.array,(ids,ii,jj,labels)))
        opt.update(model,g)
        mx.eval(val,model.trainable_parameters(),opt.state)
        ls.append(val.item())
        if i==0 or (i//4+1)%5==0:print('epoch',epoch,'step',i//4+1,'loss',round(ls[-1],5),'mean5',round(sum(ls[-5:])/len(ls[-5:]),5),'elapsed',round(time.time()-t,2))
    print('epoch mean',sum(ls)/len(ls),'peak GB',mx.get_peak_memory()/1e9)
    mx.save_safetensors('output/adapter.safetensors',params())
    if epoch==1:mx.save_safetensors("output/epoch1.safetensors",params())
