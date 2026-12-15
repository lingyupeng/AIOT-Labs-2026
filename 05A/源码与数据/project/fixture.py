from PIL import Image,ImageDraw,ImageFont
im=Image.new('RGB',(1600,1600),'#e8ebe6')
d=ImageDraw.Draw(im)
def label(x,y,s,size,color='#163c43'):
    d.text((x,y),s,font=ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial Bold.ttf',size),fill=color,anchor='mm')
d.rounded_rectangle((65,65,1535,1535),68,'white')
d.rounded_rectangle((115,115,1485,385),38,'#164950')
label(800,250,'VISION   /   LAB  05',116,'white')
for x,y in [(115,435),(825,435),(115,965),(825,965)]:
    d.rounded_rectangle((x,y,x+660,y+465),26,'#f0f3f4')
for x in [250,380,510,640]:
    d.ellipse((x-42,625,x+42,709),'#e72529')
d.polygon([(1155,594),(1080,735),(1230,735)],'#209549')
d.rectangle((255,1130,387,1262),'#1658cc')
d.ellipse((505,1125,647,1267),'#ff9900')
label(1155,1175,'SAMPLE',56)
label(1155,1250,'K7P42',29)
label(1370,1481,'836291',24)
im.save('samples/card.png')
im.save('samples/card.jpg',quality=96)
