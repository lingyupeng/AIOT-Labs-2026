from pathlib import Path
from playwright.sync_api import sync_playwright
import json,time
with sync_playwright() as pw:
    b=pw.chromium.launch(channel='chrome',args=['--use-fake-device-for-media-stream','--use-fake-ui-for-media-stream','--use-file-for-fake-audio-capture='+str(Path('samples/2.wav').resolve())+'%noloop'])
    page=b.new_page(viewport={'width':1280,'height':850})
    page.goto('http://127.0.0.1:5055')
    def snap(name):
        page.wait_for_timeout(300)
        page.screenshot(path=f'evidence/{name}.png',full_page=True)
    def send(q,name):
        page.fill('#q',q)
        page.click('#go')
        page.wait_for_selector('#go:enabled',timeout=90000)
        print(name,page.inner_text('#output'),flush=True)
        snap(name)
    snap('home')
    page.set_input_files('#file','samples/card.png')
    page.click('#mic')
    page.wait_for_timeout(3500)
    page.click('#mic')
    page.wait_for_function("document.querySelector('#q').value.length>0",timeout=50000)
    snap('voice')
    send(page.input_value('#q')+'请仔细核对，只给出简短答案。','joint')
    page.select_option('#size','tiny')
    q='最右下角的六位数字是什么？只答数字。'
    send(q,'direct')
    page.check('#agent')
    send(q,'crop')
    send(json.load(open('evidence/limit.json'))[0],'limit')
    page.context.set_offline(True)
    send('请描述图片','offline')
    b.close()
