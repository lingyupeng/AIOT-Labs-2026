"""基于本次主实验输出生成对照页，浏览器截图存入 results。"""
from html import escape
from pathlib import Path
import json
from statistics import mean
from playwright.sync_api import sync_playwright
records=json.load(open('results/records.json'))
html="""<!doctype html><meta charset=utf-8><title>馆藏与本地推理 · 三路问答对照</title>
<style>body{background:#eff3f2;color:#18363d;margin:0;font-family:Arial,"PingFang SC",sans-serif}
section{padding:34px 40px 42px}h1{font-size:31px;margin:12px 0 24px}
small{font:17px monospace;letter-spacing:1px;color:#156e69}main{display:grid;grid-template-columns:repeat(3,1fr);gap:18px}
article{background:white;border-top:5px solid #18796e;padding:24px;border-radius:6px;min-height:260px}
article:nth-child(2){border-color:#b87430}article:nth-child(3){border-color:#4466a3}h2{font-size:24px;margin:0 0 14px}
strong{font-size:20px;float:right}p{font-size:21px;white-space:pre-wrap;line-height:1.6;margin-bottom:0}
aside{font-size:16px;color:#456269;overflow-wrap:anywhere}</style>"""
for i in range(5):
    subset=records[i*3:i*3+3]
    html+=f'<section id="q{i+1}"><small>LAB 03　 /　 {i+1:02}　·　{subset[0]["type"].upper()}　·　QWEN3.5-2B</small><h1>{escape(subset[0]["q"])}</h1><main>'
    for name,row in zip(['LLM Wiki','GraphRAG','向量 RAG'],subset):
        detail=dict(wiki='全文档案',graph='一跳关系记录',vector='Top K 文档',**{'graph-global':'社区摘要'})[row['mode']]
        html+=f'<article><h2>{name}<strong>{row["seconds"]:.3f} s</strong></h2><aside>{detail}　{row["count"]} 条　{escape(" / ".join(row["hits"]))}</aside><p>{escape(row["answer"])}</p></article>'
    html+='</main></section>'
path=Path('results/compare.html');path.write_text(html)
with sync_playwright() as pw:
    b=pw.chromium.launch(channel='chrome')
    page=b.new_page(viewport={'width':1500,'height':990})
    page.goto(path.resolve().as_uri())
    for n in range(1,6):page.locator('#q'+str(n)).screenshot(path=f'results/q{n}.png')
    b.close()
