"""在 macOS 上重建语音样本。"""
import subprocess,wave,imageio_ffmpeg,numpy as np
from pathlib import Path
for i,q in enumerate(Path('samples/phrases.txt').read_text().splitlines(),1):
    path='samples/'+str(i)
    subprocess.run(['say','-v','Tingting','-r','175','-o',path+'.aiff',q],check=True)
    raw=subprocess.check_output([imageio_ffmpeg.get_ffmpeg_exe(),'-loglevel','error','-i',path+'.aiff','-ar','16000','-ac','1','-f','s16le','-'])
    x=np.frombuffer(raw,'<i2').astype(float)
    for suffix,y in [('',x),('_noise',x+np.random.default_rng(i).normal(0,np.mean(x*x)**.5/10**.75,len(x)))]:
        with wave.open(path+suffix+'.wav','wb') as w:
            w.setparams((1,2,16000,0,'NONE','NONE'))
            w.writeframes(y.clip(-32768,32767).astype('<i2').tobytes())
