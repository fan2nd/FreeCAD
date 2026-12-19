"""Draw the feed view from FreeCAD and transverse sections from the exported mesh."""
from PIL import Image, ImageChops, ImageDraw, ImageFont
import numpy as np
from CheckPath import root, d, theta, guides, section, boundaries, parts

dest = root/'previews'
ink, faint, shell = '#17364c','#4f6779','#9eb5c3'
wing, back, brass = '#00877f','#315bae','#db8a19'
page = Image.new('RGB',(1800,1020),'white')
draw = ImageDraw.Draw(page)

def label(x,y,msg,size=28,color=ink,anchor='mm'):
    font = ImageFont.truetype('/System/Library/Fonts/STHeiti Medium.ttc',size)
    draw.text((x,y),msg,font=font,fill=color,anchor=anchor)

def panel(x,z):
    # Section seen from the discharge end. Colour only material in the STL.
    radius = d['Outer']
    scale = 560/radius
    u = np.arange(1200)
    X,Y = (u-600)/scale,(600+(radius-d['Floor'])*scale/2-u)/scale
    lines = section(z,0)
    solid = np.array([np.searchsorted(boundaries(lines,y),X)%2==1 for y in Y])
    img = Image.new('RGB',(1200,1200),'white')
    def paint(mask,color):
        img.paste(color,(0,0,1200,1200),Image.fromarray(mask))
    def local(angle):
        c,s = np.cos(np.radians(angle)),np.sin(np.radians(angle))
        return c*X+s*Y[:,None],-s*X+c*Y[:,None]
    paint(solid,shell)
    for sign,ang,color,base in zip((-1,1),guides(z),(wing,back),(d['Depth'],d['Back'])):
        a,b = local(ang)
        v = b*sign-base-d['Play']
        mask = (a>=d['Start']-.01)&(a<=d['Room'])&(v>=-.01)&(v<=d['Relief']+d['Root']+.01)
        paint(solid&mask&((a<d['Start']+d['Land']+.01)|(v>=d['Relief']-.01)),color)
    a,b = local(theta(z+d['Span']/2))
    for _,start,end,depth in parts:
        paint((a>=start)&(a<=end)&(b>=-depth)&(b<=d['Back']),brass)
    paint((X>=-d['Band'])&(X<=0)&(abs(Y[:,None])<=d['Gauge']/2),ink)
    page.paste(img.resize((420,420),Image.Resampling.LANCZOS),(x-210,539))

def arrow(x1,x2,y):
    draw.line((x1,y,x2,y),fill=wing,width=7)
    draw.polygon([(x2,y),(x2+25,y-14),(x2+25,y+14)],fill=wing)

label(55,57,'杜邦端子剥离器   /   双侧连续导槽',42,ink,'lm')
label(1745,57,f"总长 {d['Length']:g} mm    ·    右进左出",31,wing,'rm')
photo = Image.open(dest/'剥离器.png').convert('RGB')
photo = photo.crop(ImageChops.difference(photo,Image.new('RGB',photo.size,'white')).getbbox())
photo.thumbnail((1040,320),Image.Resampling.LANCZOS)
page.paste(photo,(900-photo.width//2,267-photo.height//2))
for x,msg,sub in [(193,'出带端','端子和废带同端排出'),(1607,'进料端','压线翼朝下，平背朝上')]:
    label(x,197,msg,34,wing)
    arrow(x+128,x-128,259)
    label(x,314,sub,26,faint)
draw.line((54,452,1746,452),fill='#c9d6dd',width=2)
label(55,500,'从出带端看各截面',31,ink,'lm')
for x,name,color in [(675,'翼侧导壁',wing),(961,'背侧导壁',back),(1247,'端子包络',brass),(1533,'壳体',shell)]:
    draw.rounded_rectangle((x,486,x+33,514),radius=5,fill=color)
    label(x+48,501,name,26,ink,'lm')
def at_angle(start,stop,angle):
    for _ in range(45):
        mid = (start+stop)/2
        if (theta(mid)<angle)==(theta(start)<theta(stop)):
            start = mid
        else:
            stop = mid
    return mid-d['Span']/2
target = min(90,d['Peak']*.75) if d['Peak']<90 else 90
turn = d['Lead']+d['Up']
for x,name,z in [(1560,'①  直线导入',(d['Lead']-d['Span'])/2),
                 (1120,'②  向平背面翻折',at_angle(d['Lead'],turn,target)),
                 (680,'③  换向保持',turn+(d['Dwell']-d['Span'])/2),
                 (240,'④  反向回掰',at_angle(d['Throat'],d['Length'],target))]:
    panel(x,z)
    label(x,566,name+f"   {theta(z+d['Span']/2):.0f}°",28)
    label(x,945,f'距入口 {z:.1f} mm',24,faint)
label(900,990,'剖面取自打印模型，橙色为假设端子包络。回掰继续至出口的伸直位置，实际断裂角待试拉。',24,faint)
page.save(dest/'送料方向.png')
