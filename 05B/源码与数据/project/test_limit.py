from test_size_options import *
q='请依次用三次 enhance 工具，每次只输出一个增强动作。完成第三次增强才回答：左上方有几个红点？'
v=query('tiny',q,True)
Path('evidence/limit.json').write_text(json.dumps([q,v],ensure_ascii=False))
print(v.get('answer'),v.get('note'))
