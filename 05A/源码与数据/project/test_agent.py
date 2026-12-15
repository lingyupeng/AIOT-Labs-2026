from test_size_options import query,Path,json
cases=[('最右下角的六位数字是什么？只答数字。','836291'),('右下浅灰框内 SAMPLE 下方的字母数字编号是什么？只答编号。','K7P42'),('左上浅灰框里有几个红色圆形？只答数字。','4'),('右上浅灰框内的三角形是什么颜色？','绿'),('左下框内蓝色正方形在橙色圆形的左边还是右边？','左')]
if __name__=='__main__':
    rows=[]
    for q,truth in cases:
        row=[q,truth]
        for flag in [False,True]:
            data=query('tiny',q,flag)
            print(q,data.get('answer',data.get('response')),data.get('error'),[a['action'] for a in data.get('trace',[])],flush=True)
            row.append(data)
        rows.append(row)
        Path('evidence/agent.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2))
