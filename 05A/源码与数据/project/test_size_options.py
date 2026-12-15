from pathlib import Path
import psutil,requests,time,statistics,datetime,json,csv,threading
url='http://127.0.0.1:5055'
photo=Path('samples/card.png').read_bytes()
def query(level,q='左上角有几个红色圆形？只答数字。',agent=False):
    r=requests.post(url+('/api/agent_query' if agent else '/api/query'),files={'image':('card.png',photo)},data={'prompt':q,'image_size':level},timeout=300)
    return r.json()
def measure(level,mode):
    process=psutil.Process(int(Path('evidence/model.pid').read_text()))
    readings=[]
    def memory():
        while not stop.wait(.03):readings.append(process.memory_info().rss)
    runs=[]
    for i in range(3):
        stop=threading.Event()
        worker=threading.Thread(target=memory)
        worker.start()
        process.cpu_percent()
        t=time.perf_counter()
        try:
            result=query(level)
            elapsed=time.perf_counter()-t
            cpu=process.cpu_percent()
        finally:
            stop.set()
            worker.join()
        row=[datetime.datetime.now().strftime('%m-%d %H:%M:%S'),'图文计数',level,mode,round(elapsed,4),'—',round(max(readings or [0])/1048576,1),cpu,result.get('response',result.get('error'))]
        print(row,flush=True)
        with open('test_report.csv','a',encoding='utf-8-sig',newline='') as f:csv.writer(f).writerow(row)
        runs.append(row)
    return runs
if __name__=='__main__':
    Path('test_report.csv').write_text('测试时间,测试功能,图片尺寸,推理模式,响应时间(秒),语音识别准确率(%),峰值RSS(MiB),CPU使用率(%),测试结果\n',encoding='utf-8-sig')
    print(query('small','请简短描述图像'))
    for level in ('tiny','small','medium','large'):measure(level,'Metal')
