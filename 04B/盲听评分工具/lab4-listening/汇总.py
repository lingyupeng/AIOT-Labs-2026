from pathlib import Path
import csv,statistics as s
ratings={}
for f in Path(__file__).parent.glob('listener-*.csv'):
    with f.open(encoding='utf-8-sig') as fh:
        rows=list(csv.reader(fh))
    for pid,clip,*vals in rows[1:]:
        if (pid,clip) in ratings:raise SystemExit('重复记录 '+pid+' '+clip)
        ratings[pid,clip]=list(map(int,vals))
people={k[0] for k in ratings}
if len(people)<5 or len(ratings)!=6*len(people):raise SystemExit('还未收齐至少 5 名听众的六段评分。')
with Path(__file__).with_name('盲听统计.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.writer(f);w.writerow(['音频','听众人数','维度','均值','样本标准差'])
    for c in 'ABCDEF':
        for i,dim in enumerate(['自然度','语音舒适度','整体偏好','角色贴合','情绪匹配']):
            xs=[ratings[p,c][i] for p in people]
            w.writerow([c,len(people),dim,round(s.mean(xs),2),round(s.stdev(xs),2)])
