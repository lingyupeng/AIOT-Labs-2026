from PIL import Image, ImageDraw, ImageEnhance, ImageOps, ImageFont

def crop_zoom(img,bbox,scale=2):
    if len(bbox)!=4 or any(not 0<=x<=1000 for x in bbox):
        raise ValueError('bbox 越界')
    left,top,right,bottom=[round(x*s/1000) for x,s in zip(bbox,img.size*2)]
    if right-left<8 or bottom-top<8:
        raise ValueError('bbox 方向错误或不足 8 像素')
    part=img.crop((left,top,right,bottom))
    return ImageOps.contain(part,(min(2048,max(512,int(max(part.size)*scale))),)*2,Image.Resampling.LANCZOS)

def grid_overlay(img,step=100):
    result=img.copy()
    draw=ImageDraw.Draw(result)
    font=ImageFont.load_default(size=max(12,min(img.size)//40))
    for n in range(0,1000,step):
        x,y=n*img.width//1000,n*img.height//1000
        draw.line((x,0,x,img.height),'red',2)
        draw.line((0,y,img.width,y),'blue',2)
        draw.text((x+3,4),str(n),'red',font=font)
        draw.text((3,y+4),str(n),'blue',font=font)
    return result

def enhance(img,sharpness=1.6,contrast=1.3):
    return ImageEnhance.Contrast(ImageEnhance.Sharpness(img).enhance(sharpness)).enhance(contrast)

TOOLS={f.__name__:f for f in (crop_zoom,grid_overlay,enhance)}
