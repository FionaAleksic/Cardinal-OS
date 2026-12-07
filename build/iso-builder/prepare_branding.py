#!/usr/bin/env python3
"""Prepare branded boot assets from the approved CARDINALOS artwork."""
import re
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

def prepare(repo, config, upstream=Path("/usr/share/live/build/bootloaders"), font_path="/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
    version = (repo / "VERSION").read_text().strip()
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[a-zA-Z0-9.]+)?", version):
        raise ValueError("Invalid release version")
    art = repo / "branding" / "boot-menu.png"
    if not art.is_file():
        art = repo / "branding" / "boot-menu.webp"
    source = Image.open(art).convert("RGB")
    if source.width * 3 != source.height * 4:
        raise ValueError("Boot image must have 4:3 aspect ratio")
    for folder, size in (("grub-pc", (800, 600)), ("syslinux_common", (640, 480))):
        target = config / "bootloaders" / folder
        target.mkdir(parents=True, exist_ok=True)
        im = source.resize(size, Image.Resampling.LANCZOS)
        draw = ImageDraw.Draw(im)
        font = ImageFont.truetype(font_path, round(size[1] * .023))
        draw.text((size[0] / 2, size[1] * .487), f"v{version} | Foundation - lab preview",
                  anchor="mm", font=font, fill="#E5E7EB")
        im.save(target / "splash.png")
    # Keep upstream menu logic, font and keyboard instructions. Change only presentation.
    grub = config / "bootloaders/grub-pc/live-theme/theme.txt"
    grub.parent.mkdir(parents=True, exist_ok=True)
    theme = (upstream / "grub-pc/live-theme/theme.txt").read_text()
    theme = re.sub(r'^title-text:.*$', 'title-text: ""', theme, flags=re.M)
    theme = theme.replace('top = 52%', 'top = 55%').replace('height = 48%-80', 'height = 45%-70')
    theme = theme.replace('item_color = "#a8a8a8"', 'item_color = "#E5E7EB"')
    theme = theme.replace('selected_item_color= "#ffffff"', 'selected_item_color= "#F2C878"')
    theme = theme.replace('fg_color = "#ffffff"', 'fg_color = "#DCAF64"')
    grub.write_text(theme, encoding="utf-8")
    sysmenu = config / "bootloaders/syslinux_common/stdmenu.cfg"
    text = (upstream / "syslinux_common/stdmenu.cfg").read_text()
    text = text.replace('#76a1d0ff', '#B0403020').replace('#ffdddd00', '#FFDCAF64')
    text = text.replace('menu vshift 12', 'menu vshift 14').replace('menu rows 10','menu rows 8')
    text = text.replace('menu tabmsgrow 18','menu tabmsgrow 15').replace('menu cmdlinerow 16','menu cmdlinerow 14').replace('menu timeoutrow 16','menu timeoutrow 14')
    sysmenu.write_text(text, encoding="utf-8")
    # Preserve the source boot options; alter only visible labels.
    for folder, names in (("grub-pc", ("install_start_text.cfg",)), ("syslinux_common", ("menu.cfg", "install_text.cfg", "live.cfg.in"))):
        for name in names:
            content = (upstream / folder / name).read_text()
            content = content.replace("Start installer", "Install CARDINAL OS").replace("Boot menu", "CARDINAL OS")
            content = content.replace("Live system", "CARDINAL OS Live")
            (config / "bootloaders" / folder / name).write_text(content, encoding="utf-8")
    root = config / "includes.chroot"
    (root / "etc").mkdir(parents=True, exist_ok=True)
    banner = (f"CARDINAL OS v{version} | Foundation\n"
              "Network Security Operating System\nControl. Protect. Maintain.\n"
              "Development image - isolated lab use only.\n"
              "Run cardinal-network interfaces to list network devices.\n\n")
    for name in ("issue", "issue.net"):
        (root / "etc" / name).write_text(banner, encoding="utf-8")
    assets = root / "usr/share/cardinal/branding"
    assets.mkdir(parents=True, exist_ok=True)
    source.save(assets / "boot-menu.png")
    (assets / "version").write_text(version + "\n")

if __name__ == "__main__":
    prepare(Path(sys.argv[1]), Path(sys.argv[2]))
