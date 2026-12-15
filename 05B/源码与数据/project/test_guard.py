import json
from app import agent,ask,Image
from pathlib import Path
img=Image.open('samples/card.png')
def check(action):
    def fixed(q,p,*rest):
        return json.dumps(action) if rest else ask(q,p)
    return agent(img,'左上方有几个红点？',250,fixed)
data=[check(x) for x in [{'action':'foo'},{'action':'crop_zoom','bbox':[1200,0,1300,100]},{'action':'enhance','reason':'测试注入：连续三次增强'}]]
assert '未知工具' in data[0]['error'] and '越界' in data[1]['error'] and len(data[2]['trace'])==3 and data[2]['note']
Path('evidence/guards.json').write_text(json.dumps(data,ensure_ascii=False))
