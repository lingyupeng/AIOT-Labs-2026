const $=id=>document.getElementById(id)
let file,rec,preview
function show(f){
 if(preview)URL.revokeObjectURL(preview)
 file=f
 $('pic').hidden=!f
 $('empty').hidden=!!f
 $('info').textContent=f?f.name:'支持纯文本提问'
 if(f)$('pic').src=preview=URL.createObjectURL(f)
}
$('file').onchange=e=>show(e.target.files[0])
$('clear').onclick=()=>{show(null);$('file').value=''}
$('sample').onclick=async()=>show(new File([await (await fetch('/static/card.png')).blob()],'card.png',{type:'image/png'}))
async function post(url,body){
 const r=await fetch(url,{method:'POST',body})
 return await r.json()
}
$('mic').onclick=async()=>{
 if(rec?.state==='recording'){rec.stop();return}
 try{
  const stream=await navigator.mediaDevices.getUserMedia({audio:true})
  const data=[]
  rec=new MediaRecorder(stream)
  rec.ondataavailable=e=>data.push(e.data)
  rec.onstop=async()=>{
   stream.getTracks().forEach(t=>t.stop())
   $('mic').disabled=true;$('mic').textContent='识别中…'
   const body=new FormData()
   body.append('audio',new Blob(data,{type:rec.mimeType}),'recording.webm')
   try{
    const r=await post('/api/voice-to-text',body)
    if(r.text)$('q').value=r.text
    else $('answer').textContent=r.error||'没有识别到语音'
   }catch{$('answer').textContent='网络异常，请检查连接'}
   finally{$('mic').disabled=false;$('mic').textContent='◉　开始录音'}
  }
  rec.start();$('mic').textContent='■　停止录音'
 }catch{$('answer').textContent='无法录音，请检查麦克风权限'}
}
$('go').onclick=async()=>{
 const body=new FormData()
 if(file)body.append('image',file)
 body.append('prompt',$('q').value)
 body.append('image_size',$('size').value)
 $('go').disabled=true;$('clock').textContent='';$('trace').replaceChildren()
 $('answer').textContent='正在分析…'
 try{
  const r=await post($('agent').checked?'/api/agent_query':'/api/query',body)
  $('answer').textContent=r.error||r.response
  if(r.response_time)$('clock').textContent=r.response_time.toFixed(2)+' s　/　'+r.image_size
  for(const [i,t] of (r.trace||[]).entries()){
   const div=document.createElement('div'),img=new Image()
   div.className='step';img.src=t.preview
   div.append(img,document.createTextNode([String(i+1).padStart(2,'0')+'　'+t.action,t.bbox?.join(' , '),t.reason].filter(Boolean).join('\n')))
   $('trace').append(div)
  }
  if(r.note){let el=document.createElement('small');el.textContent=r.note;$('trace').append(el)}
 }catch{$('answer').textContent='网络异常，请检查连接'}
 finally{$('go').disabled=false}
}
