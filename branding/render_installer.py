#!/usr/bin/env python3
"""Generate native GTK installer banner. Real installer controls remain interactive."""
from pathlib import Path
import math
import sys
from PIL import Image, ImageDraw, ImageFont

def render(version, font_path=None, product=None):
    if font_path is None:
        font_path = (r"C:\Windows\Fonts\arial.ttf" if sys.platform == "win32"
                     else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    font_path = Path(font_path)
    bold_path = font_path.with_name("arialbd.ttf" if font_path.name == "arial.ttf"
                                  else "DejaVuSans-Bold.ttf")
    if not bold_path.is_file():
        bold_path = font_path
    # Match Debian Installer's native 800x75 banner; reserve right area
    # for cdebconf's dynamic step/status label, never bake it into the image.
    scale = 3
    im = Image.new("RGB", (800*scale,75*scale), "#0A111C")
    d = ImageDraw.Draw(im)
    def p(x,y): return (round(x*scale),round(y*scale))
    def line(points, color, width=1):
        d.line([p(*a) for a in points], fill=color, width=round(width*scale), joint="curve")
    def hexagon(radius):
        return [(42+radius*math.cos(math.radians(-90+i*60)),
                 37+radius*math.sin(math.radians(-90+i*60))) for i in range(6)]
    for radius,color,width in ((29,"#6F603F",1),(24,"#DCAF64",1.3)):
        pts=hexagon(radius); line(pts+[pts[0]],color,width)
    line([(52,30),(42,24),(31,30),(31,44),(42,50),(52,44)],"#F5D99A",2.5)
    line([(0,73),(800,73)],"#DCAF64",1)
    def text(x,y,value,size,bold=False,color="#E5E7EB"):
        f=ImageFont.truetype(str(bold_path if bold else font_path),size*scale)
        d.text(p(x,y),value,font=f,fill=color,anchor="lm")
    text(82,23,"CARDINAL OS",23,True,"#F5D99A")
    text(83,49,f"{product or 'INSTALLER'}  |  v{version}",12,False)
    # Right of x=340: uniform dark backdrop for runtime translated labels.
    return im.resize((800,75),Image.Resampling.LANCZOS)

def prepare(repo, config):
    version=(repo/"VERSION").read_text().strip()
    root=config/"includes.installer"
    target=root/"usr/share/graphics"
    target.mkdir(parents=True,exist_ok=True)
    im=render(version, product="BASTION F 200" if (repo/"PROFILE").read_text().strip()=="bastion-f200" else None)
    for name in ("logo_debian.png","logo_debian_dark.png"):
        im.save(target/name)
    # Upstream logo_installer*.png are symlinks to these files.
    (target/"logo_debian.ini").write_text("[banner]\nlabel-position = right\nexpand-direction = right\n", encoding="utf-8")
    theme=root/"usr/share/themes/Clearlooks/gtk-2.0/gtkrc"
    theme.parent.mkdir(parents=True,exist_ok=True)
    theme.write_bytes((repo/"branding/installer.gtkrc").read_bytes())
    # Keep upstream dark accessibility theme, original font and installer logic.
    return im

if __name__=="__main__":
    root=Path(__file__).resolve().parents[1]
    if len(sys.argv)==3 and sys.argv[1]=="--prepare":
        prepare(root,Path(sys.argv[2]))
    else:
        target=Path(sys.argv[1]) if len(sys.argv)>1 else root/"build/output/installer-banner.png"
        target.parent.mkdir(parents=True,exist_ok=True)
        render((root/"VERSION").read_text().strip()).save(target)
        print(f"{target}: 800x75")
