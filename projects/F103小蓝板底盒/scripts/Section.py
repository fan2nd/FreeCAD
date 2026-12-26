"""Dimension a YZ section of the tray and the reference hardware in the GUI."""
from PySide6.QtCore import QByteArray
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer
import FreeCAD as App
import Part


def draw(folder, tray, board, housing, pins, station, *, clip=False, expected_gap):
    # At this station all section segments are straight and pass through two pins.
    # Probe the actual floor at the centre of this section. Side slot roots
    # have their own small horizontal lands at a different elevation.
    probe=Part.makeLine(App.Vector(station,0,-1),App.Vector(station,0,board.BoundBox.ZMin))
    floor=tray.common(probe).BoundBox.ZMax
    seat = board.BoundBox.ZMin
    tip = pins.BoundBox.ZMin
    if abs(tip-floor-expected_gap)>1.e-5:
        raise ValueError('截面针尖间隙与几何检查不一致')
    zero, scale = (824 if clip else 728), 40
    height=zero+104
    name='卡扣截面' if clip else '排针截面'

    def z(h):
        return zero-scale*h

    def y(d):
        return 720+scale*d

    elements = [f'<svg xmlns="http://www.w3.org/2000/svg" width="1440" height="{height}" viewBox="0 0 1440 {height}">',
                f'<rect width="1440" height="{height}" fill="#f8fafb"/>']
    def label(x, v, text, size=26, color='#213b49', anchor='start', weight='400'):
        elements.append(f'<text x="{x}" y="{v}" font-family="PingFang SC" font-size="{size}" '
                        f'font-weight="{weight}" text-anchor="{anchor}" fill="{color}">{text}</text>')

    def line(x, v, u, w, color='#426777', dashed=False):
        dash=' stroke-dasharray="6 6"' if dashed else ''
        elements.append(f'<path d="M{x} {v}L{u} {w}" stroke="{color}" stroke-width="2"{dash}/>')

    def dim(x, a, b):
        line(x,a,x,b)
        for v,sign in ((a,1),(b,-1)):
            elements.append(f'<path d="M{x} {v}l-6 {sign*14}h12Z" fill="#426777"/>')

    label(94,77,'F103 小蓝板  /  '+name,42,weight='600')
    label(1346,73,f'X = {station:.2f} mm',24,'#567380','end')
    line(94,104,1346,104,'#dae4e8')
    items=((tray,'#72b7c4','底盒与卡扣' if clip else '底盒与承托筋'),(board,'#3262af','PCB'),
           (housing,'#374656','排针胶座'),(pins,'#f1b744','针脚'))
    for (shape,fill,title),x in zip(items,(200,528,788,1090)):
        elements.append(f'<rect x="{x}" y="145" width="23" height="23" rx="4" fill="{fill}"/>')
        label(x+37,166,title,24)
        wires=shape.slice(App.Vector(1,0,0),station)
        if not wires or (title=='针脚' and len(wires)!=2):
            raise ValueError((title,len(wires)))
        paths=[]
        for wire in wires:
            if not wire.isClosed():
                raise ValueError('截面未闭合')
            points=wire.discretize(Deflection=.005)
            paths.append('M'+'L'.join(f'{y(p.y):.3f},{z(p.z):.3f}' for p in points)+'Z')
        elements.append(f'<path d="{" ".join(paths)}" stroke="#213b49" stroke-width="2" '
                        f'fill="{fill}" fill-rule="evenodd"/>')

        if clip and shape is tray:
            hook=[v.Point for wire in wires for v in wire.Vertexes if v.Point.z>board.BoundBox.ZMax]
            nose=min((p for p in hook if p.y>0),key=lambda p:(p.y,p.z))
            overlap=board.BoundBox.YMax-nose.y
            for side in (-1,1):
                # Highlight the actual overlap and show the outward release direction.
                x=y(side*nose.y)
                line(x,z(nose.z),720+side*199,z(nose.z),'#135b6d',True)
                line(x,z(nose.z),y(side*board.BoundBox.YMax),z(nose.z),'#d45825')
                u=y(side*tray.BoundBox.YMax)+side*12
                line(u,z(nose.z),u+side*89,z(nose.z),'#135b6d')
                elements.append(f'<path d="M{u+side*98} {z(nose.z)}l{-side*21} -10v20Z" fill="#135b6d"/>')
            label(720,z(nose.z)+10,f'每侧搭接 {overlap:.2f} mm',32,'#135b6d','middle','600')

    dim(583,z(seat)+1,z(floor)-1)
    label(613,z(seat)+161,'板下净高',25)
    label(613,z(seat)+210,f'{seat-floor:.2f} mm',38,'#135b6d',weight='600')
    pin_center=y((pins.BoundBox.YMax-pins.Solids[0].BoundBox.YLength/2))
    line(885,z(tip),pin_center,z(tip),dashed=True)
    dim(899,z(tip),z(floor)-1)
    mid=(z(tip)+z(floor))/2
    label(717,mid+9,'针尖净空',25,anchor='end')
    label(871,mid+11,f'{tip-floor:.2f} mm',34,'#135b6d','end','600')
    footer=('PCB 居中时的截面。两侧向外拨开再提板，承托筋位于截面前后。'
            if clip else '按胶座贴板、长针朝下计算，实际间隙取决于焊接后的伸出量。')
    label(720,zero+64,footer,24,'#45616e','middle')
    data=('\n'.join(elements+['</svg>'])).encode()
    (folder/(name+'.svg')).write_bytes(data)
    render=QSvgRenderer(QByteArray(data))
    if not render.isValid():
        raise ValueError('截面 SVG 无效')
    sheet=QImage(1440,height,QImage.Format_ARGB32)
    paint=QPainter(sheet)
    render.render(paint)
    paint.end()
    if not sheet.save(str(folder/(name+'.png'))):
        raise ValueError('截面预览未保存')
