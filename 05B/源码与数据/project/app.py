import base64, io, json, os, re, subprocess, time, uuid, threading
from concurrent.futures import ThreadPoolExecutor
import requests, imageio_ffmpeg, numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError
from dotenv import load_dotenv
from flask import Flask, request, render_template, jsonify
from tools import TOOLS

load_dotenv()
app=Flask(__name__)
sizes=dict(tiny=250,small=512,medium=768,large=1024)
pool=ThreadPoolExecutor(1)
jobs={}
lock=threading.Lock()
model=None

@app.get('/')
def home():
    return render_template('index.html')

def encode(img,side):
    view=ImageOps.contain(img,(side,side),Image.Resampling.LANCZOS)
    buf=io.BytesIO()
    view.save(buf,'JPEG',quality=93)
    return 'data:image/jpeg;base64,'+base64.b64encode(buf.getvalue()).decode()

def ask(question,photo=None,system='用中文简短回答。',structured=False):
    content=[dict(type='text',text=question)]
    if photo:
        content.append(dict(type='image_url',image_url={'url':photo}))
    args=dict(model=os.getenv('MODEL_NAME'),messages=[dict(role='system',content=system),
              dict(role='user',content=content)],temperature=0,max_tokens=240,cache_prompt=False)
    if structured:
        names=['crop_zoom','grid_overlay','enhance']
        if structured=='next':
            names.append('final')
        args['json_schema']={'type':'object','properties':{
            'action':{'type':'string','enum':names},
            'bbox':{'type':'array','items':{'type':'integer','minimum':0,'maximum':1000},'minItems':4,'maxItems':4},
            'answer':{'type':'string'},'reason':{'type':'string'}},
            'required':['action'],'additionalProperties':False}
    r=requests.post(os.environ['LLAMA_API']+'/chat/completions',json=args,timeout=100)
    r.raise_for_status()
    return r.json()['choices'][0]['message']['content'].strip()

policy="""你是局部视觉检查员。只输出一个JSON对象。第一轮必须调用一个工具，局部、小字、颜色或计数应选 crop_zoom 放大目标所在区域，留足边距。坐标是当前视图的千分比，左上为0,0，右下为1000,1000。可选动作如下
{"action":"crop_zoom","bbox":[0,0,500,500],"reason":"放大左上区域"}
{"action":"grid_overlay","reason":"定位"}
{"action":"enhance","reason":"增强对比"}
第二轮起已经看清就直接输出 {"action":"final","answer":"简短答案"}。回灌图已经裁掉周围背景，请根据当前局部内容回答，不再按原来的方位寻找。"""

def agent(img,q,side,decide=ask):
    trace=[]
    for step in range(3):
        context='已执行 '+str([t['action'] for t in trace])+'。' if trace else '原图。'
        raw=decide(context+q,encode(img,side),policy,'next' if step else 'first')
        try:
            action=json.loads(raw)
            name=action['action']
            if name=='final':
                return dict(answer=action['answer'],trace=trace)
            if name not in TOOLS:
                return dict(error='未知工具：'+str(name),trace=trace)
            args={'bbox':action['bbox']} if name=='crop_zoom' else {}
            if name=='crop_zoom':
                raw_box=action['bbox']
                if len(raw_box)!=4 or any(not 0<=x<=1000 for x in raw_box):
                    raise ValueError('bbox 越界')
                x,y,r,b=raw_box
                if (r-x)*img.width<8000 or (b-y)*img.height<8000:
                    raise ValueError('bbox 无效或过小')
                args['bbox']=[max(0,x-125),max(0,y-125),min(1000,r+125),min(1000,b+125)]
            img=TOOLS[name](img,**args)
            trace.append(dict(action=name,requested=action.get('bbox'),**args,reason=action.get('reason',''),preview=encode(img,320)))
        except (ValueError,TypeError,KeyError,IndexError) as e:
            return dict(error='工具执行失败：'+str(e),trace=trace)
    return dict(answer=decide(q,encode(img,side)),trace=trace,note='达到 3 步上限，已用最后视图直接回答')

def inputs():
    q=request.form.get('prompt','').strip()
    level=request.form.get('image_size','small')
    if level not in sizes: raise ValueError('图片尺寸无效')
    f=request.files.get('image')
    img=None
    if f:
        raw=f.read()
        if len(raw)>10*1024**2: raise ValueError('图片大小限制10MB')
        try:
            with Image.open(io.BytesIO(raw),formats=['JPEG','PNG']) as src:
                img=ImageOps.exif_transpose(src).convert('RGB')
        except (UnidentifiedImageError,OSError):
            raise ValueError('仅支持 JPG/PNG 格式图片')
    if not q and img is None: raise ValueError('请输入文本或上传图片')
    return q or '请简述画面内容',img,level

def run(q,img,level,mode=False):
    t=time.perf_counter()
    side=sizes[level]
    if mode:
        if img is None: raise ValueError('视觉工具需要图片')
        result=agent(img,q,side)
        result['response']=result.get('answer','')
    else:
        result={'response':ask(q,encode(img,side) if img else None)}
    result.update(response_time=round(time.perf_counter()-t,4),image_size=level)
    return result

@app.errorhandler(ValueError)
def bad(e):
    return jsonify(error=str(e)),400

@app.errorhandler(requests.RequestException)
def unavailable(e):
    msg='AI服务未启动，请先启动llama-server' if isinstance(e,requests.ConnectionError) else '模型请求超时或失败，请检查服务日志'
    return jsonify(error=msg),503

@app.post('/api/query')
@app.post('/api/agent_query')
def query():
    result=run(*inputs(),mode=request.path.endswith('agent_query'))
    return jsonify(result),422 if 'error' in result else 200

@app.post('/generate_async')
def submit():
    args=inputs()
    key=uuid.uuid4().hex
    def work():
        try:
            value=run(*args)
            return dict(status='completed',result=value['response'],**value)
        except requests.RequestException as e:
            return dict(status='failed',error=str(e))
    jobs[key]=pool.submit(work)
    return jsonify(status='processing',task_id=key)

@app.get('/get_async_result/<key>')
def poll(key):
    job=jobs.get(key)
    if not job: return jsonify(error='任务不存在'),404
    return jsonify(job.result() if job.done() else dict(status='processing'))

@app.post('/api/voice-to-text')
def voice():
    global model
    if 'audio' not in request.files: raise ValueError('未收到音频数据')
    p=subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),'-loglevel','error','-i','pipe:0','-ar','16000','-ac','1','-f','f32le','pipe:1'],
        input=request.files['audio'].read(),capture_output=True)
    if p.returncode or not p.stdout: raise ValueError('无法解码音频')
    with lock:
        if model is None:
            import whisper,torch
            torch.set_num_threads(4)
            model=whisper.load_model(os.environ['WHISPER_MODEL'],device='cpu')
        text=model.transcribe(np.frombuffer(p.stdout,'<f4').copy(),language='zh',fp16=False,temperature=0,
            initial_prompt='以下是一段普通话提问，使用简体中文。')['text'].strip()
    return jsonify(text=text)

if __name__=='__main__':
    app.run(host='127.0.0.1',port=int(os.getenv('PORT','5055')))
