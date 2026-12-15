from pathlib import Path
import json,requests,time,subprocess,os,sys
folder=Path('output')
samples=[json.loads(line)['messages'] for line in open('data/public_chat.jsonl')]
probes=['你好，请用一句话介绍你自己。',20,12,84,26,'水的沸点是多少？高海拔地区会有什么变化？请用两句话回答。','请把“雨停了”扩写成一句不超过三十字的句子。','用 Python 写一个快速排序函数，保留重复元素。只输出代码。']
base=os.getenv('GGUF','../Qwen3.5-0.8B-Q8_0.gguf')
server=os.getenv('LLAMA_SERVER','../../lab2/tools/llama-b12774/llama-server')
url='http://127.0.0.1:18082'
def run(label):
    args=[server,'-m',base,'--host','127.0.0.1','--port','18082','-c','4096','--alias','lab2','--jinja','--reasoning','off','-np','1']
    if label=='finetuned':args+=['--lora','output/lab2-lora.gguf']
    with open(folder/(label+'.log'),'w') as log:
        print(args,file=log,flush=True)
        proc=subprocess.Popen(args,stdout=log,stderr=log)
        try:
            for i in range(90):
                if proc.poll()!=None:raise RuntimeError('检查 '+label+'.log')
                try:
                    if requests.get(url+'/health',timeout=2).ok:break
                except requests.RequestException:pass
                time.sleep(.5)
            records=[]
            with open(folder/(label+'_test.txt'),'w') as f:
                for j,probe in enumerate(probes,1):
                    row=probe if isinstance(probe,int) else None
                    q=samples[row-1][1]['content'] if row else probe
                    messages=[samples[0][0],dict(role='user',content=q)]
                    r=requests.post(url+'/v1/chat/completions',json=dict(model='lab2',messages=messages,temperature=0,seed=42,max_tokens=400,chat_template_kwargs=dict(enable_thinking=False)),timeout=90)
                    r.raise_for_status();choice=r.json()['choices'][0];a=choice['message']['content']
                    records.append(dict(q=q,a=a,row=row,finish=choice['finish_reason']))
                    print(j,q,a,sep='\n',end='\n\n',file=f,flush=True)
                    print(label,j,a[:45],flush=True)
            (folder/(label+'.json')).write_text(json.dumps(records,ensure_ascii=False,indent=2))
        finally:
            proc.terminate();proc.wait()
for label in sys.argv[1:] or ['baseline','finetuned']:run(label)
