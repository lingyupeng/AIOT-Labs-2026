from test_size_options import *
report={}
for name,files,data in [('empty',{},{}),('txt',{'image':('bad.txt',b'hello')},{}),('big',{'image':('big.jpg',photo.ljust(15*1024**2,b' '))},{}),('text',{},dict(prompt='一加一等于几？')),('jpg',{'image':('card.jpg',Path('samples/card.jpg').read_bytes())},{})]:
    r=requests.post(url+'/api/query',files=files,data=data)
    report[name]=[r.status_code,r.json()]
r=requests.post(url+'/generate_async',files={'image':photo},data={'prompt':'图上有什么图形？'}).json()
report['async']=[r]
while r['status']=='processing':
    time.sleep(.25)
    r=requests.get(url+'/get_async_result/'+report['async'][0]['task_id']).json()
report['async'].append(r)
Path('evidence/api.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
