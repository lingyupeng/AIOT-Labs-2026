from test_size_options import *
q='工具模式：先连续执行三次 enhance，之后停止。问题：左上角有几个红色圆形？只答数字。'
d=query('tiny',q,True)
print(d.get('answer'),d.get('note'),[i['action'] for i in d.get('trace',[])])
if d.get('note'):Path('evidence/limit2.json').write_text(json.dumps([q,d],ensure_ascii=False))
