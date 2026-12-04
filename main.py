#!/usr/bin/env python3
"""One dated illustrated newspaper. Python standard library, offline."""
import math
import os
import struct
import zlib
import json
from pathlib import Path
from functools import lru_cache

ROOT = Path(__file__).resolve().parent
W = H = 1024
S = 2
PAPER = (248, 242, 226)
INK = (35, 45, 48)
RED = (164, 46, 40)
TEAL = (34, 105, 112)
GOLD = (183, 129, 44)
MUTED = (100, 103, 93)
RULE = (202, 191, 168)
WHITE = (255, 251, 240)


class TrueType:
    """Read the shipped glyf font, including compound accented glyphs."""
    def __init__(self, path):
        self.data = path.read_bytes()
        d = self.data
        n = struct.unpack_from('>H', d, 4)[0]
        self.tables = {}
        for i in range(n):
            tag, check, off, length = struct.unpack_from('>4sIII', d, 12 + i * 16)
            self.tables[tag.decode('ascii')] = (off, length)
        head = self.tables['head'][0]
        self.units = self.u16(head + 18)
        long_offsets = self.i16(head + 50)
        count = self.u16(self.tables['maxp'][0] + 4)
        loc = self.tables['loca'][0]
        self.locations = [self.u32(loc + 4*i) if long_offsets else self.u16(loc + 2*i)*2 for i in range(count + 1)]
        self.glyf = self.tables['glyf'][0]
        self.metrics = self.tables['hmtx'][0]
        self.metric_count = self.u16(self.tables['hhea'][0] + 34)
        cmap = self.tables['cmap'][0]
        choices = []
        for i in range(self.u16(cmap + 2)):
            platform, enc, offset = struct.unpack_from('>HHI', d, cmap + 4 + 8*i)
            pos = cmap + offset
            if self.u16(pos) == 4:
                choices.append((platform == 3, enc == 1, pos))
        self.cmap = max(choices)[2]

    def u16(self, p):
        return struct.unpack_from('>H', self.data, p)[0]

    def i16(self, p):
        return struct.unpack_from('>h', self.data, p)[0]

    def u32(self, p):
        return struct.unpack_from('>I', self.data, p)[0]

    @lru_cache(maxsize=None)
    def glyph_id(self, ch):
        c = ord(ch)
        p = self.cmap
        n = self.u16(p + 6)//2
        ends = p + 14
        starts = ends + n*2 + 2
        deltas = starts + n*2
        offsets = deltas + n*2
        for i in range(n):
            if self.u16(ends + 2*i) >= c:
                if self.u16(starts + 2*i) > c:
                    return 0
                delta = self.i16(deltas + 2*i)
                r = self.u16(offsets + 2*i)
                if not r:
                    return (c + delta) & 65535
                g = self.u16(offsets + 2*i + r + 2*(c-self.u16(starts+2*i)))
                return ((g+delta)&65535) if g else 0
        return 0

    def advance(self, ch, size):
        g = self.glyph_id(ch)
        return self.u16(self.metrics + min(g,self.metric_count-1)*4)*size/self.units

    @lru_cache(maxsize=None)
    def contours(self, g):
        a, b = self.locations[g:g+2]
        if a == b:
            return ()
        p = self.glyf + a
        n = self.i16(p)
        if n < 0:
            out = []
            q = p + 10
            while True:
                flags, child = struct.unpack_from('>HH', self.data, q)
                q += 4
                if flags & 1:
                    arg1, arg2 = struct.unpack_from('>hh', self.data, q)
                    q += 4
                else:
                    arg1, arg2 = struct.unpack_from('>bb', self.data, q)
                    q += 2
                if not flags & 2:
                    raise ValueError('Point-matched compound glyph not supported')
                xx = yy = 1.0
                xy = yx = 0.0
                if flags & 8:
                    xx = yy = self.i16(q)/16384
                    q += 2
                elif flags & 64:
                    xx, yy = self.i16(q)/16384, self.i16(q+2)/16384
                    q += 4
                elif flags & 128:
                    xx, xy, yx, yy = [self.i16(q+j*2)/16384 for j in range(4)]
                    q += 8
                for contour in self.contours(child):
                    out.append(tuple((xx*x+xy*y+arg1, yx*x+yy*y+arg2, on) for x,y,on in contour))
                if not flags & 32:
                    break
            return tuple(out)
        q = p + 10
        ends = [self.u16(q+2*i) for i in range(n)]
        q += 2*n
        instructions = self.u16(q)
        q += 2 + instructions
        total = ends[-1]+1 if ends else 0
        flags = []
        while len(flags) < total:
            f = self.data[q]
            q += 1
            repeat = 1
            if f & 8:
                repeat += self.data[q]
                q += 1
            flags.extend([f]*repeat)
        axes = []
        for shortbit, samebit in [(2,16),(4,32)]:
            vals = []
            v = 0
            for f in flags:
                if f & shortbit:
                    delta = self.data[q]
                    q += 1
                    v += delta if f & samebit else -delta
                elif not f & samebit:
                    v += self.i16(q)
                    q += 2
                vals.append(v)
            axes.append(vals)
        contours = []
        start = 0
        for end in ends:
            contours.append(tuple((axes[0][i],axes[1][i],bool(flags[i]&1)) for i in range(start,end+1)))
            start = end+1
        return tuple(contours)

    @lru_cache(maxsize=None)
    def outline(self, ch):
        result = []
        for contour in self.contours(self.glyph_id(ch)):
            expanded = []
            for i, point in enumerate(contour):
                expanded.append(point)
                nxt = contour[(i+1)%len(contour)]
                if not point[2] and not nxt[2]:
                    expanded.append(((point[0]+nxt[0])/2,(point[1]+nxt[1])/2,True))
            start = next((i for i,p in enumerate(expanded) if p[2]),0)
            points = expanded[start:] + expanded[:start]
            points.append(points[0])
            poly = [points[0][:2]]
            j = 1
            while j < len(points):
                if points[j][2]:
                    poly.append(points[j][:2])
                    j += 1
                else:
                    ax, ay = poly[-1]
                    bx, by = points[j][:2]
                    cx, cy = points[j+1][:2]
                    for step in range(1,9):
                        t = step/8
                        poly.append(((1-t)**2*ax+2*t*(1-t)*bx+t*t*cx,(1-t)**2*ay+2*t*(1-t)*by+t*t*cy))
                    j += 2
            result.append(tuple(poly))
        return tuple(result)


REG = TrueType(ROOT/'fonts'/'LiberationSerif-Regular.ttf')
BOLD = TrueType(ROOT/'fonts'/'LiberationSerif-Bold.ttf')


class Canvas:
    def __init__(self):
        self.width = W*S
        self.height = H*S
        self.pixels = bytearray(bytes(PAPER)*(self.width*self.height))
        self.labels = []

    def rect(self,x,y,w,h,color):
        x0,x1 = max(0,round(x*S)),min(self.width,round((x+w)*S))
        y0,y1 = max(0,round(y*S)),min(self.height,round((y+h)*S))
        if x1 <= x0 or y1 <= y0:
            return
        row = bytes(color)*(x1-x0)
        for yy in range(y0,y1):
            k = (yy*self.width+x0)*3
            self.pixels[k:k+len(row)] = row

    def polys(self,polygons,color):
        polygons = [[(x*S,y*S) for x,y in p] for p in polygons if len(p)>2]
        edges = []
        for p in polygons:
            for a,b in zip(p,p[1:]+p[:1]):
                if a[1] != b[1]:
                    edges.append((a,b))
        if not edges:
            return
        lo = max(0,math.floor(min(min(a[1],b[1]) for a,b in edges)))
        hi = min(self.height,math.ceil(max(max(a[1],b[1]) for a,b in edges)))
        for yy in range(lo,hi):
            scan = yy + 0.5
            xs = sorted(a[0]+(scan-a[1])*(b[0]-a[0])/(b[1]-a[1]) for a,b in edges if min(a[1],b[1]) <= scan < max(a[1],b[1]))
            for l,r in zip(xs[::2],xs[1::2]):
                x0 = max(0,math.ceil(l-0.5))
                x1 = min(self.width,math.ceil(r-0.5))
                if x1>x0:
                    k = (yy*self.width+x0)*3
                    self.pixels[k:k+3*(x1-x0)] = bytes(color)*(x1-x0)

    def poly(self,p,color):
        self.polys([p],color)

    def line(self,x0,y0,x1,y1,color,width=1):
        dx,dy = x1-x0,y1-y0
        norm = math.hypot(dx,dy) or 1
        nx,ny = -dy*width/(2*norm),dx*width/(2*norm)
        self.poly([(x0+nx,y0+ny),(x1+nx,y1+ny),(x1-nx,y1-ny),(x0-nx,y0-ny)],color)

    def ellipse(self,x,y,rx,ry,color):
        self.poly([(x+rx*math.cos(i*math.pi/20),y+ry*math.sin(i*math.pi/20)) for i in range(40)],color)

    def measure(self,text,size,bold=False):
        font = BOLD if bold else REG
        return sum(font.advance(ch,size) for ch in text)

    def text(self,text,x,y,size=12,color=INK,bold=False,maxwidth=None,align='left',minimum=None):
        if maxwidth is not None and self.measure(text,size,bold)>maxwidth:
            fit = size*maxwidth/self.measure(text,size,bold)
            if minimum is not None and fit<minimum:
                raise ValueError('Text too small: '+text)
            size = fit
        width = self.measure(text,size,bold)
        if align == 'center':
            x -= width/2
        if align == 'right':
            x -= width
        font = BOLD if bold else REG
        left = x
        baseline = y+size*0.80
        bounds = []
        for ch in text:
            if ch != ' ' and not font.glyph_id(ch):
                raise ValueError('Missing glyph '+repr(ch))
            polys = [[(x+gx*size/font.units,baseline-gy*size/font.units) for gx,gy in p] for p in font.outline(ch)]
            self.polys(polys,color)
            bounds.extend(pt for p in polys for pt in p)
            x += font.advance(ch,size)
        box = [min(p[0] for p in bounds),min(p[1] for p in bounds),max(p[0] for p in bounds),max(p[1] for p in bounds)] if bounds else [left,y,left,y]
        if box[0]<0 or box[1]<0 or box[2]>W or box[3]>H:
            raise ValueError('Text outside canvas: '+text)
        self.labels.append({'text':text,'box':[round(v,2) for v in box],'size':round(size,2)})
        return size

    def png(self):
        rows = bytearray()
        stride = self.width*3
        p = self.pixels
        for y in range(H):
            rows.append(0)
            for x in range(W):
                k = (2*y*self.width+2*x)*3
                for c in range(3):
                    rows.append((p[k+c]+p[k+3+c]+p[k+stride+c]+p[k+stride+3+c]+2)//4)
        def chunk(tag,data):
            return struct.pack('>I',len(data))+tag+data+struct.pack('>I',zlib.crc32(tag+data)&0xffffffff)
        return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',W,H,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(bytes(rows),9))+chunk(b'IEND',b'')


SCENES = [
    (1,'UKRAINE · WAR','CONFIRMED','Kyiv mall strike kills four',('Russian hit on shopping centre;','city officials report four dead.'),'AP / Reuters','Civilian spaces remain exposed.','mall'),
    (2,'GLOBAL · CLIMATE','OFFICIAL','El Niño into March',('WMO expects the pattern to','persist into March 2027.'),'WMO','More time to prepare for extremes.','climate'),
    (3,'INDIA · DEMOCRACY','REPORTED','India clears quota bills',('33% for women; delimitation.','Rollout intended for 2029.'),'The Week / AP','Seats and boundaries reshape power.','parliament'),
    (4,'GAZA · HUMANITARIAN','REPORTED','Flooded tent camps',('4,902 families hit, the','emergency committee says.'),'Al Jazeera','', 'flood'),
    (5,'NEPAL · DISASTER','CONFIRMED','Missing declared dead',('3,915 from August floods;','families can seek benefits.'),'AP / AFP','', 'nepal'),
    (6,'USA · TECHNOLOGY','REPORTED','Huang faces Senate',('Questions over AI chips','reaching restricted China.'),'NPR / KPBS','', 'hearing'),
    (7,'ETHIOPIA · POLITICS','REPORTED','Presidential shift',('Constitutional vote clears','a future transition for Abiy.'),'Reuters','', 'ethiopia'),
    (8,'EUROPE · SECURITY','OFFICIAL','Nuclear cooperation',('France and Denmark agree','a deterrence framework.'),'Danish PM office','', 'diplomacy'),
    (9,'CANADA · CLIMATE','REPORTED','Targets will be missed',('Carney outlines a new','investment-led approach.'),'AP','', 'canada'),
    (10,'INDONESIA · RESOURCES','CLAIM','Rare-earth claim',('Prabowo values deposits','at over $200 billion.'),'Reuters','', 'mine'),
    (11,'ARGENTINA · MINING','REPORTED','Copper go-ahead',('BHP and Lundin approve','Vicuña project first stage.'),'Reuters','', 'copper'),
    (12,'EU · REGULATION','REPORTED','Meta ad objections',('EU preliminary findings;','Meta rejects the findings.'),'AP','', 'meta'),
    (13,'SPACE · EXPLORATION','REPORTED','Clipper Earth assist',('PLANNED 20:14 UTC;','gravity boost to Jupiter.'),'EarthSky','', 'space'),
]

BRIEFS = [
    (14,'Kim ends China visit (Aju Press)'),
    (15,'Muhyiddin sedition acquittal (Reuters)'),
    (16,'Brazil Oct. output −0.2% (Reuters)'),
    (17,'Venezuela rebuild: $21.95bn (Reuters)'),
    (18,'S. Africa coalition in balance (Reuters)'),
    (19,'Egypt Nov. PMI 46.4 (Reuters)'),
    (20,'China services PMI 51.4 (Reuters)'),
    (21,'Eurozone PMI 51.4 (Trading Econ.)'),
    (22,'US care skipped over cost (AP)'),
    (23,'Gaza force in 60 days? (Reuters)'),
    (24,'Eisenkot talks get backing (Reuters)'),
    (25,'Dollar hits 21-month high (Reuters)'),
    (26,'Disability day: CRPD at 20 (UN)'),
    (27,'Spain poultry curbs begin (Reuters)'),
    (28,'Vatican abuse panel report (Reuters)'),
    (29,'EU tightens Russian visas (EU Council)'),
    (30,'Rassvet satellites launched (Reuters)'),
    (31,'Berlin summons Russian envoy (Reuters)'),
    (32,'Ancient wallaby voyages (Bishop Mus.)'),
    (33,'Scorchers reach WBBL final (Cricket W.)'),
    (34,'Algerian zellige listed (AFP)'),
    (35,'N. Korea Taekwon-Do listed (Yonhap)'),
    (36,'S. Africa Nov. PMI 48.8 (S&P Global)'),
    (37,'WHO health sovereignty call (WHO)'),
    (38,'US jobless claims 181,000 (AP)'),
]


def picture(c,kind,x,y,w,h):
    """Original complete little scenes, each on its own ground plane."""
    def rect(a,b,d,e,col): c.rect(x+a*w,y+b*h,d*w,e*h,col)
    def poly(points,col): c.poly([(x+a*w,y+b*h) for a,b in points],col)
    def line(a,b,d,e,col,width=0.8): c.line(x+a*w,y+b*h,x+d*w,y+e*h,col,width)
    def oval(a,b,rx,ry,col): c.ellipse(x+a*w,y+b*h,rx*w,ry*h,col)
    sky = (221,233,228)
    rect(0,0,1,1,sky)
    rect(0,.78,1,.22,(204,203,181))
    def person(a,b,scale=1,col=INK):
        oval(a,b,.025*scale,.06*scale,(194,145,111))
        poly([(a-.035*scale,b+.07*scale),(a+.035*scale,b+.07*scale),(a+.05*scale,b+.25*scale),(a-.05*scale,b+.25*scale)],col)
        line(a-.018*scale,b+.25*scale,a-.025*scale,b+.37*scale,col,1.1)
        line(a+.018*scale,b+.25*scale,a+.025*scale,b+.37*scale,col,1.1)
    if kind == 'mall':
        for a,b,rx,ry in [(.64,.19,.14,.15),(.77,.12,.11,.11),(.84,.25,.13,.17)]:
            oval(a,b,rx,ry,(134,137,126))
        rect(.06,.29,.83,.49,(177,171,148))
        poly([(.06,.29),(.16,.18),(.95,.18),(.89,.29)],(131,145,140))
        poly([(.89,.29),(.95,.18),(.95,.68),(.89,.78)],(111,119,110))
        rect(.09,.35,.75,.12,(42,87,99))
        c.text('SHOPPING CENTRE',x+.12*w,y+.37*h,max(5,h*.095),WHITE,True,maxwidth=.67*w)
        for row in range(2):
            for col in range(7):
                a=.10+col*.105
                b=.51+row*.12
                rect(a,b,.08,.085,(70,104,110))
                line(a+.04,b,a+.04,b+.085,(194,211,202),.6)
        rect(.38,.61,.16,.17,(37,69,77))
        for a in [.61,.69,.77]:
            poly([(a-.065,.58),(a-.04,.39),(a-.005,.44),(a+.02,.21),(a+.07,.51),(a+.04,.65)],(208,79,37))
            poly([(a-.025,.60),(a,.40),(a+.033,.57)],(249,177,52))
        rect(.05,.85,.22,.08,RED)
        rect(.20,.79,.10,.14,RED)
        rect(.22,.80,.055,.055,(181,221,220))
        oval(.10,.94,.026,.043,INK)
        oval(.25,.94,.026,.043,INK)
        for a,b in [(.38,.78),(.45,.84),(.57,.79),(.67,.86),(.81,.81)]:
            poly([(a,b),(a+.045,b+.025),(a+.02,b+.055)],(125,122,107))
        person(.91,.67,.57,TEAL)
        line(.88,.80,.69,.59,(226,236,216),1.5)
    elif kind == 'climate':
        rect(0,.43,1,.57,(67,140,154))
        for i in range(5):
            line(.02,.51+i*.09,.98,.51+i*.09,(173,210,205),.8)
        poly([(.0,.20),(.20,.16),(.29,.30),(.23,.40),(.30,.53),(.20,.79),(.10,.68),(0,.68)],(92,131,94))
        poly([(.77,.14),(.97,.16),(1,.63),(.86,.71),(.81,.51),(.70,.38)],(92,131,94))
        oval(.53,.50,.24,.115,(212,111,62))
        oval(.55,.50,.17,.065,(235,159,85))
        for i in range(3):
            a=.35+i*.16
            line(a,.67,a+.08,.67,WHITE,1)
            poly([(a+.08,.67),(a+.045,.64),(a+.045,.70)],WHITE)
        oval(.63,.19,.075,.10,(236,191,75))
        for a in [.40,.46,.52]:
            oval(a,.17,.07,.055,WHITE)
    elif kind in ('parliament','ethiopia'):
        base = (183,147,107) if kind=='parliament' else (171,163,128)
        rect(.08,.40,.84,.39,base)
        oval(.50,.40,.29,.20,base)
        rect(.08,.47,.84,.10,(224,204,169))
        for i in range(11):
            rect(.12+i*.071,.55,.028,.24,(240,224,190))
        rect(.40,.58,.20,.21,(82,85,73))
        for i in range(3): rect(.03-i*.008,.80+i*.04,.94+i*.016,.025,(154,141,112))
        line(.50,.06,.50,.28,INK,.6)
        colors = [(219,132,55),WHITE,(65,128,77)] if kind=='parliament' else [(65,137,71),(232,189,63),(177,55,47)]
        for i,col in enumerate(colors): rect(.50,.07+i*.035,.18,.035,col)
        for i in range(3): person(.18+i*.30,.72,.45,TEAL)
    elif kind == 'flood':
        rect(0,0,1,1,(190,207,203))
        rect(0,.63,1,.37,(85,141,148))
        for a in [.02,.38,.70]:
            poly([(a,.66),(a+.16,.23),(a+.34,.66)],(237,224,189))
            poly([(a+.16,.23),(a+.16,.66),(a+.34,.66)],(191,181,153))
            poly([(a+.12,.66),(a+.16,.43),(a+.22,.66)],(74,87,82))
        for i in range(10):
            a=.04+i*.10
            line(a,.06,a-.035,.24,(113,148,150),.7)
        for i in range(4): line(.02,.73+i*.07,.98,.73+i*.07,(190,218,208),.7)
        person(.58,.50,.72,RED)
    elif kind == 'nepal':
        poly([(0,.66),(.23,.08),(.46,.65),(.66,.17),(1,.70)],(120,145,140))
        poly([(.14,.31),(.23,.08),(.34,.36),(.23,.28)],WHITE)
        poly([(.54,.36),(.66,.17),(.79,.39),(.67,.32)],WHITE)
        rect(.05,.67,.33,.20,(163,126,90))
        poly([(.02,.67),(.22,.51),(.42,.67)],(114,87,69))
        rect(.66,.41,.26,.43,WHITE)
        for b in [.53,.60,.67]: line(.70,b,.87,b,RULE,.8)
        oval(.82,.76,.04,.05,RED)
        person(.51,.53,.8,TEAL)
    elif kind == 'hearing':
        rect(.05,.12,.90,.52,(190,157,111))
        for i in range(9): rect(.09+i*.10,.12,.026,.50,(153,119,80))
        person(.48,.27,1.13,INK)
        rect(.14,.67,.73,.14,(114,76,50))
        line(.57,.67,.59,.45,INK,1)
        oval(.59,.45,.025,.018,INK)
        rect(.23,.68,.23,.06,(241,222,180))
        rect(.72,.48,.19,.17,TEAL)
        for i in range(4): line(.75+i*.04,.49,.75+i*.04,.63,(137,182,168),.5)
    elif kind == 'diplomacy':
        rect(.08,.17,.025,.62,INK)
        rect(.76,.17,.025,.62,INK)
        for i,col in enumerate([(50,78,133),WHITE,RED]): rect(.11+i*.07,.18,.07,.29,col)
        rect(.79,.18,.19,.29,RED)
        rect(.84,.18,.026,.29,WHITE)
        rect(.79,.30,.19,.035,WHITE)
        rect(.21,.68,.57,.07,(141,99,69))
        rect(.29,.75,.035,.13,INK)
        rect(.68,.75,.035,.13,INK)
        person(.38,.30,.9,TEAL)
        person(.62,.30,.9,INK)
        line(.40,.50,.52,.62,(192,145,110),2)
        line(.60,.50,.52,.62,(192,145,110),2)
        rect(.45,.68,.18,.035,WHITE)
    elif kind == 'canada':
        poly([(0,.70),(.18,.38),(.34,.62),(.54,.24),(.75,.62),(.90,.42),(1,.68)],(136,164,151))
        rect(.52,.46,.37,.33,(164,151,122))
        rect(.66,.24,.08,.55,(144,133,107))
        poly([(.64,.24),(.70,.14),(.76,.24)],(83,104,102))
        for i in range(5): rect(.55+i*.065,.55,.025,.13,(64,99,100))
        rect(.10,.69,.20,.16,TEAL)
        person(.20,.39,.65,INK)
        line(.39,.17,.39,.60,INK,.5)
        rect(.40,.18,.16,.15,WHITE)
        rect(.40,.18,.035,.15,RED)
        rect(.53,.18,.035,.15,RED)
        poly([(.47,.22),(.49,.25),(.51,.24),(.50,.29),(.47,.31),(.45,.27)],RED)
    elif kind in ('mine','copper'):
        poly([(0,.60),(.25,.19),(.52,.52),(.79,.10),(1,.49),(1,1),(0,1)],(177,152,109))
        for i in range(4):
            line(.07,.62+i*.075,.88,.62+i*.075,(125,106,78),1)
        poly([(.20,.81),(.53,.50),(.75,.51),(.47,.81)],(221,193,142))
        rect(.57,.69,.23,.11,GOLD)
        rect(.74,.60,.13,.20,GOLD)
        rect(.77,.62,.075,.07,(67,100,108))
        oval(.63,.83,.045,.055,INK)
        oval(.80,.83,.045,.055,INK)
        line(.24,.71,.32,.37,INK,1.2)
        line(.32,.37,.45,.54,INK,1.2)
        poly([(.43,.52),(.52,.61),(.42,.64)],INK)
        if kind == 'mine':
            for a,b in [(.10,.88),(.20,.90),(.33,.89)]: poly([(a,b),(a+.03,b-.08),(a+.06,b+.02)],(94,134,122))
    elif kind == 'meta':
        rect(.10,.16,.61,.52,INK)
        rect(.13,.20,.55,.41,(245,238,211))
        rect(.37,.68,.065,.12,INK)
        rect(.24,.79,.33,.04,INK)
        rect(.19,.29,.19,.12,(202,148,99))
        for b in [.32,.39,.46]: line(.44,b,.61,b,TEAL,1)
        poly([(.66,.78),(.80,.38),(.95,.78)],GOLD)
        line(.80,.51,.80,.65,WHITE,1.8)
        oval(.80,.71,.013,.018,WHITE)
        rect(.02,.85,.35,.025,(136,151,142))
    elif kind == 'space':
        rect(0,0,1,1,(27,55,76))
        for a,b in [(.10,.15),(.35,.09),(.87,.16),(.76,.65),(.10,.73),(.52,.86)]: oval(a,b,.006,.009,WHITE)
        oval(.22,.54,.22,.30,(70,140,165))
        poly([(.06,.42),(.19,.30),(.30,.43),(.27,.58),(.16,.66),(.12,.56)],(105,160,119))
        oval(.92,.88,.18,.23,(182,148,114))
        line(.50,.56,.81,.31,(222,199,143),1)
        for a,b in [(.39,.61),(.63,.39)]:
            poly([(a-.07,b-.07),(a+.05,b-.15),(a+.10,b-.04),(a-.03,b+.04)],(76,125,164))
            line(a-.035,b-.09,a+.04,b+.0,(158,185,192),.6)
        poly([(.51,.46),(.60,.41),(.65,.51),(.56,.57)],(215,194,139))
        oval(.61,.52,.025,.025,(233,221,186))
    else:
        raise ValueError(kind)


def panel(c,story,x,y,w,h,large=False):
    n,kicker,status,title,body,source,why,kind = story
    c.rect(x,y,w,h,WHITE)
    c.rect(x,y,w,2,RED if n==1 else TEAL)
    c.text(f'{n:02d}  '+kicker,x+6,y+6,9 if large else 7.3,TEAL,True,maxwidth=w-75)
    sw = c.measure(status,6.7,True)+8
    c.rect(x+w-sw-5,y+5,sw,10,(232,223,199) if status!='CLAIM' else (239,211,178))
    c.text(status,x+w-sw-1,y+6,6.7,RED if status=='CLAIM' else MUTED,True)
    if large:
        c.text(title,x+7,y+23,23 if n==1 else 18,INK,True,maxwidth=w-14,minimum=15)
        pw = w*.51
        picture(c,kind,x+7,y+51,pw,86)
        tx = x+pw+15
        for i,line in enumerate(body):
            c.text(line,tx,y+56+i*17,12,INK,maxwidth=w-pw-22,minimum=8.7)
        c.text('WHY IT MATTERS  '+why,x+7,y+143,9.4,RED,True,maxwidth=w-14,minimum=8)
        c.text('Source: '+source+' · 3 Dec',x+7,y+158,8.5,MUTED,maxwidth=w-14)
    else:
        pw = 79
        picture(c,kind,x+5,y+18,pw,h-23)
        tx = x+pw+10
        tw = w-pw-15
        words = title.split()
        a = ''
        titles = []
        for word in words:
            if a and c.measure(a+' '+word,12,True)>tw:
                titles.append(a)
                a=word
            else:
                a = (a+' '+word).strip()
        titles.append(a)
        if len(titles)>2:
            titles = [' '.join(words[:len(words)//2]),' '.join(words[len(words)//2:])]
        for i,line in enumerate(titles): c.text(line,tx,y+18+i*11.5,12,INK,True,maxwidth=tw,minimum=10)
        by = y+18+len(titles)*11.5+2
        for i,line in enumerate(body): c.text(line,tx,by+i*9,9,INK,maxwidth=tw,minimum=7.1)
        c.text(source,tx,y+h-9,7.5,MUTED,maxwidth=tw)


LAND = [
    [(-168,68),(-151,72),(-141,64),(-127,58),(-124,48),(-116,33),(-105,24),(-97,18),(-88,20),(-83,10),(-77,9),(-81,23),(-80,32),(-69,45),(-60,49),(-59,56),(-74,62),(-91,70),(-114,73),(-145,70)],
    [(-74,59),(-52,60),(-32,73),(-41,83),(-61,81)],
    [(-81,12),(-72,10),(-61,6),(-49,-1),(-35,-7),(-41,-23),(-53,-34),(-68,-55),(-76,-44),(-72,-18),(-80,-4)],
    [(-17,35),(-2,36),(12,33),(32,31),(43,12),(51,11),(42,-1),(39,-17),(30,-33),(18,-35),(12,-18),(8,4),(-2,5),(-16,16)],
    [(-10,36),(-9,44),(1,51),(10,55),(6,61),(17,71),(31,70),(40,58),(57,56),(66,67),(91,76),(127,72),(152,61),(178,65),(168,51),(143,48),(135,34),(122,23),(111,17),(103,4),(99,13),(90,22),(78,8),(69,25),(55,26),(43,12),(33,30),(28,41),(15,38),(5,43),(0,37)],
    [(95,5),(107,-6),(119,-9),(130,-5),(139,-7),(131,-1),(116,1),(105,8)],
    [(130,32),(141,42),(145,44),(140,32)],
    [(112,-12),(128,-11),(136,-15),(145,-14),(154,-27),(147,-39),(133,-36),(120,-35),(113,-25)],
    [(47,-13),(50,-17),(49,-25),(44,-25),(43,-18)],
    [(166,-34),(178,-38),(173,-46),(166,-46)],
]
PINS = [(1,30,50,10,-12),(2,6,46,-23,1),(3,77,29,2,16),(4,34,31,10,15),(5,85,28,16,-2),(6,-77,39,4,14),(7,39,9,7,10),(8,2,49,-3,-25),(9,-76,45,-21,-4),(10,107,-6,10,10),(11,-69,-29,-6,13),(12,4,51,23,-18),(13,-145,-25,0,0)]


def world_map(c,x,y,w,h):
    c.rect(x,y,w,h,(234,237,222))
    c.rect(x,y,w,2,TEAL)
    c.text('THE DAY ON THE MAP',x+10,y+9,16,TEAL,True)
    c.text('13 SCENES · SCHEMATIC LOCATORS',x+w-10,y+14,8,MUTED,True,align='right')
    mx,my,mw,mh = x+10,y+34,w-20,207
    def project(lon,lat): return mx+(lon+180)*mw/360,my+(85-lat)*mh/145
    c.rect(mx,my,mw,mh,(218,231,221))
    for lat in [-40,0,40,80]:
        a,b = project(-180,lat); d,e = project(180,lat)
        c.line(a,b,d,e,(192,210,195),.55)
    for lon in [-120,-60,0,60,120]:
        a,b = project(lon,85); d,e = project(lon,-60)
        c.line(a,b,d,e,(192,210,195),.55)
    for poly in LAND: c.poly([project(a,b) for a,b in poly],(153,176,146))
    for n,lon,lat,dx,dy in PINS:
        a,b = project(lon,lat)
        px,py = a+dx,b+dy
        c.line(a,b,px,py,RED,.8)
        c.ellipse(a,b,1.7,1.7,RED)
        c.ellipse(px,py,7.2,7.2,RED if n==1 else TEAL)
        c.text(str(n),px,py-4.9,10,WHITE,True,align='center')
    names = ['Kyiv · mall','Geneva · WMO','Delhi · quota','Gaza · floods','Nepal · decree','US · chip hearing','Ethiopia · vote','France–Denmark','Canada · targets','Indonesia · claim','Argentina · copper','Brussels · Meta','Earth · planned assist']
    for i,name in enumerate(names):
        col,row = i%3,i//3
        c.text(f'{i+1:02d}  '+name,x+12+col*(w-24)/3,y+253+row*15,10.5,INK,True,maxwidth=(w-28)/3)
    c.text('Pins locate reports, not boundaries. Earth assist pin is symbolic.',x+12,y+h-16,8.5,MUTED,maxwidth=w-24)


def render():
    c = Canvas()
    c.line(16,9,1008,9,INK,1.5)
    c.text('THE WORLD IN ONE DAY',16,15,21,INK,True)
    c.text('AN ILLUSTRATED DAILY / 03.XII.2026',1008,22,9.5,TEAL,True,align='right')
    c.text('38 DATED STORIES · 12 REGIONS + SPACE · 13 DRAWN SCENES · EVERY REPORT FROM THURSDAY 3 DECEMBER 2026',512,41,10,TEAL,True,maxwidth=992,align='center')
    c.text('Thursday',512,55,28,INK,True,align='center')
    c.text('3 December 2026',512,77,103,INK,True,maxwidth=992,align='center')
    c.text('Kyiv mall strike · El Niño into March · India 850-seat bill',512,160,21,RED,True,maxwidth=992,align='center')
    c.line(16,184,1008,184,RED,1.8)
    numbers = [('4','killed at Kyiv mall'),('550→850','India seat ceiling'),('181,000','US weekly jobless claims'),('4,902','Gaza families affected'),('3,915','Nepal missing declared dead'),('$8.7bn','Argentina copper approval')]
    for i,(number,label) in enumerate(numbers):
        x = 16+i*992/6
        if i: c.line(x,191,x,231,RULE,.7)
        c.text(number,x+992/12,189,30,RED if i==0 else TEAL,True,maxwidth=158,align='center')
        c.text(label,x+992/12,221,9.2,INK,True,maxwidth=158,align='center')
    c.rect(16,240,992,28,(232,224,200))
    c.text('3 DEC · DAY STRIP',23,248,10,RED,True)
    strip = [('KYIV','Mall strike'),('GENEVA','WMO outlook'),('DELHI','Quota passage'),('KATHMANDU','Legal declaration'),('20:14 UTC','Clipper assist · PLANNED')]
    for i,(a,b) in enumerate(strip):
        xx=167+i*166
        c.text(a,xx,243,8,TEAL,True,maxwidth=160)
        c.text(b,xx,253,9,INK,True,maxwidth=160)
    panel(c,SCENES[0],16,277,384,171,True)
    panel(c,SCENES[1],410,277,294,171,True)
    panel(c,SCENES[2],714,277,294,171,True)
    world_map(c,16,457,554,354)
    for i,story in enumerate(SCENES[3:]):
        col,row = i%2,i//2
        panel(c,story,580+col*219,457+row*71.2,209,66.2)
    c.line(16,818,1008,818,INK,1.4)
    c.text('ALSO ON THURSDAY 3 DECEMBER',16,823,15,TEAL,True)
    c.text('25 ONE-LINE BRIEFS / SOURCES IN PARENTHESES',1008,828,8,MUTED,True,align='right')
    for i,(n,line) in enumerate(BRIEFS):
        col,row = (0,i) if i<7 else (1+(i-7)//6,(i-7)%6)
        xx,yy = 16+col*250,845+row*13.5
        c.text(f'{n:02d}  '+line,xx,yy,10.7,INK,True,maxwidth=240,minimum=9)
    c.rect(16,946,992,42,(250,234,215))
    for a,b,d,e in [(16,946,1008,946),(16,988,1008,988),(16,946,16,988),(1008,946,1008,988)]: c.line(a,b,d,e,RED,1.2)
    c.text('DATE CHECK / NOT TODAY’S EVENTS',23,951,10.5,RED,True)
    c.text('2 Dec: Kyiv embassy blast · preliminary +2°C data · Gaia DR4.',23,966,10,INK,maxwidth=979)
    c.text('1 Dec: Epstein vote / naval boarding · 30 Nov: Estonia border story. Left out, not relabelled.',23,978,9.2,INK,maxwidth=979)
    c.text('HOW SURE: OFFICIAL / CONFIRMED 2+ outlets / REPORTED 1 outlet / CLAIM unverified',16,996,9,TEAL,True,maxwidth=992)
    c.text('Scenes are drawings, not photos · times UTC · Only Clipper has a verified event time; other day-strip items are not chronological.',16,1009,8.2,MUTED,maxwidth=992)
    return c


def audit_layout(canvas):
    """Fail closed on actual ink collisions, not estimated line boxes."""
    collisions = []
    for i, label in enumerate(canvas.labels):
        l,t,r,b = label['box']
        for other in canvas.labels[i+1:]:
            ll,tt,rr,bb = other['box']
            if min(r,rr)-max(l,ll) > 0.5 and min(b,bb)-max(t,tt) > 0.5:
                collisions.append([label['text'],other['text']])
    if collisions:
        raise ValueError('Overlapping text ink: '+repr(collisions))
    return {'stories':38,'scenes':13,'briefs':25,'text_collisions':collisions,
            'map_section':[16,457,570,811], 'labels':canvas.labels}


def main():
    assert len(SCENES)==13 and len(BRIEFS)==25
    assert sorted(s[0] for s in SCENES)+sorted(b[0] for b in BRIEFS)==list(range(1,39))
    canvas = render()
    audit = audit_layout(canvas)
    out = Path(os.environ.get('MAKEFUN_OUTPUT_DIR','/output'))
    out.mkdir(parents=True,exist_ok=True)
    png = canvas.png()
    if len(png)>1048576:
        raise ValueError('PNG exceeds one MiB')
    (out/'entry.png').write_bytes(png)
    if os.environ.get('MAKEFUN_LAYOUT_AUDIT')=='1':
        (out/'layout-audit.json').write_text(json.dumps(audit,indent=2),encoding='utf-8')
    print(f'Wrote {out / "entry.png"}: 1024x1024, {len(png)} bytes')


if __name__=='__main__':
    main()
