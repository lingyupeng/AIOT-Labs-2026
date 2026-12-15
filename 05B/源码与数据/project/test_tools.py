from tools import grid_overlay,enhance,crop_zoom,Image
img=Image.open('samples/card.png')
for name,result in [('grid',grid_overlay(img)),('enhance',enhance(img)),('zoom',crop_zoom(img,[575,575,1000,1000]))]:
    print(name,result.size)
    result.save('evidence/'+name+'.png')
