#!/usr/bin/env python3
"""Resolution-independent CARDINAL boot artwork; no raster upscaling."""
from pathlib import Path
import math
import sys
from PIL import Image, ImageDraw, ImageFont, ImageFilter

def render(size, version, font_path=None, product='Foundation'):
    w, h = size
    if w * 3 != h * 4 or w < 640:
        raise ValueError("Expected 4:3 image at least 640 pixels wide")
    if font_path is None:
        font_path = (r"C:\Windows\Fonts\arial.ttf" if sys.platform == "win32"
                     else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    font_path = Path(font_path)
    bold_path = font_path.with_name("arialbd.ttf" if font_path.name == "arial.ttf"
                                   else "DejaVuSans-Bold.ttf")
    if not bold_path.is_file():
        bold_path = font_path
    # Draw vector-like geometry at twice the target resolution; downsample once.
    s = w * 2 / 800
    W, H = w * 2, h * 2
    def p(x, y):
        return (round(x * s), round(y * s))
    def box(x0,y0,x1,y1):
        return (*p(x0,y0), *p(x1,y1))
    # Smooth low-frequency gradient only; all text and geometry are drawn at full size.
    gradient = Image.new("RGB", (160,120))
    pixels = []
    for y in range(120):
        for x in range(160):
            v = math.exp(-((x-80)/75)**2 - ((y-37)/48)**2)
            pixels.append((round(5+7*v),round(12+13*v),round(23+24*v)))
    gradient.putdata(pixels)
    im = gradient.resize((W,H), Image.Resampling.BICUBIC)
    glow = Image.new("RGB",(W,H))
    gd = ImageDraw.Draw(glow)
    for coords in (((-30,175),(260,-35)),((530,635),(835,400))):
        gd.line([p(*a) for a in coords],fill=(130,88,30),width=max(1,round(10*s)))
    glow = glow.filter(ImageFilter.GaussianBlur(14*s))
    from PIL import ImageChops
    im = ImageChops.add(im, glow)
    d = ImageDraw.Draw(im)
    gold = "#DCAF64"
    pale = "#F5D99A"
    muted = "#65788F"
    def line(points, color, width=1):
        d.line([p(*q) for q in points], fill=color, width=max(1,round(width*s)),joint="curve")
    def polygon(points,color,width=1):
        line(points+[points[0]],color,width)
    def hexagon(radius, angle=-90):
        return [(400+radius*math.cos(math.radians(angle+i*60)),
                 96+radius*math.sin(math.radians(angle+i*60))) for i in range(6)]
    for points in [[(0,142),(176,0)],[(624,600),(800,456)]]:
        line(points,"#6D562F",1.3)
    for ox,oy,dx,dy in [(12,12,1,1),(788,12,-1,1),(12,588,1,-1),(788,588,-1,-1)]:
        line([(ox,oy+23*dy),(ox,oy),(ox+30*dx,oy)],"#34475C",1.5)
        for i in range(3):
            cx,cy=ox+(8+i*7)*dx,oy+8*dy
            d.ellipse(box(cx-1,cy-1,cx+1,cy+1),fill=muted)
    line([(96,110),(206,110),(224,96),(294,96)],"#334B64",1.5)
    line([(506,96),(576,96),(594,110),(704,110)],"#334B64",1.5)
    line([(96,116),(201,116),(221,102),(286,102)],"#1E3045",1)
    line([(514,102),(579,102),(599,116),(704,116)],"#1E3045",1)
    for x in (294,506):
        d.ellipse(box(x-2,94,x+2,98), fill=gold)
    for r,c,lw in ((68,"#35475A",1),(60,"#756445",1.2),(52,"#C6A15D",2)):
        d.ellipse(box(400-r,96-r,400+r,96+r),outline=c,width=max(1,round(lw*s)))
    for r,c,lw in ((61,gold,2),(43,pale,2.4)):
        polygon(hexagon(r),c,lw)
    # Open, angular C in the centre of the compass.
    line([(421,81),(400,69),(377,82),(377,109),(400,122),(421,110)],pale,5.3)
    for dx,dy in [(0,-1),(1,0),(0,1),(-1,0)]:
        a=(400+dx*57,96+dy*57)
        b=(400+dx*76,96+dy*76)
        line([a,b],gold,1.8)
        d.ellipse(box(b[0]-1.5,b[1]-1.5,b[0]+1.5,b[1]+1.5),fill=pale)
    def text(txt,y,fs,color,bold=False,tracking=0):
        font=ImageFont.truetype(str(bold_path if bold else font_path), max(1,round(fs*s)))
        if not tracking:
            d.text(p(400,y),txt,font=font,fill=color,anchor="mm")
            return
        widths=[d.textlength(c,font=font) for c in txt]
        gap=tracking*s
        x=(W-sum(widths)-gap*(len(txt)-1))/2
        for c, cw in zip(txt,widths):
            d.text((round(x),p(0,y)[1]),c,font=font,fill=color,anchor="lm")
            x += cw+gap
    text("CARDINAL OS",184,35,pale,True,5.0)
    text("NETWORK SECURITY OPERATING SYSTEM",214,13,"#BBC8D7",True,1.5)
    line([(200,238),(600,238)],"#756445",1)
    line([(336,238),(464,238)],gold,1.5)
    text("Control. Protect. Maintain.",260,16,"#D9C08C")
    if version:
        text(f"v{version} | {product} - lab preview",296,15,"#E5E7EB")
    # Keep lower area intentionally empty for real, interactive bootloader entries.
    return im.resize(size,Image.Resampling.LANCZOS)

if __name__ == "__main__":
    root=Path(__file__).resolve().parents[1]
    version=(root/"VERSION").read_text().strip()
    target=Path(sys.argv[1]) if len(sys.argv)>1 else root/"branding"/"boot-menu.png"
    target.parent.mkdir(parents=True,exist_ok=True)
    render((1600,1200),version).save(target)
    print(f"{target}: 1600x1200")
