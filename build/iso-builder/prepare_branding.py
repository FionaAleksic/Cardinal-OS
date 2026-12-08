#!/usr/bin/env python3
"""Prepare branded boot assets from the approved CARDINALOS artwork."""
import re
import sys
from pathlib import Path
import importlib.util

def prepare(repo, config, upstream=Path("/usr/share/live/build/bootloaders"), font_path="/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
    version = (repo / "VERSION").read_text().strip()
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[a-zA-Z0-9.]+)?", version):
        raise ValueError("Invalid release version")
    spec = importlib.util.spec_from_file_location("cardinal_boot_art", repo / "branding/render_boot.py")
    artwork = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(artwork)
    product = "BASTION F 200" if (repo / "PROFILE").read_text().strip() == "bastion-f200" else "Foundation"
    source = artwork.render((1600, 1200), version, font_path, product)
    for folder, size in (("grub-pc", (1600, 1200)), ("syslinux_common", (640, 480))):
        target = config / "bootloaders" / folder
        target.mkdir(parents=True, exist_ok=True)
        im = source if size == source.size else artwork.render(size, version, font_path, product)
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
    theme = re.sub(r'^desktop-image-scale-method:.*$', '', theme, flags=re.M)
    theme = 'desktop-image-scale-method: "stretch"\n' + theme
    grub.write_text(theme, encoding="utf-8")
    # Prefer the source image's native mode, retain safe firmware fallbacks.
    theme_cfg = (upstream / "grub-pc/theme.cfg").read_text()
    mode = "1600x1200,1024x768,800x600,640x480,auto"
    theme_cfg, count = re.subn(r'(?m)^([ \t]*set[ \t]+gfxmode=).+$',
                               lambda m: m.group(1) + mode, theme_cfg)
    if count == 0:
        theme_cfg = f"set gfxmode={mode}\n" + theme_cfg
    (config / "bootloaders/grub-pc/theme.cfg").write_text(theme_cfg, encoding="utf-8")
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
    # The primary installer must launch the actual graphical initrd.
    for folder, name in (("grub-pc", "install_start_gui.cfg"),
                         ("syslinux_common", "install_gui.cfg")):
        content = (upstream / folder / name).read_text()
        if folder == "grub-pc":
            content = content.replace("'Start installer'", "'Install CARDINAL OS (graphical)'")
        else:
            content = content.replace("Start ^installer", "Install ^CARDINAL OS (graphical)")
        (config / "bootloaders" / folder / name).write_text(content, encoding="utf-8")
    root = config / "includes.chroot"
    (root / "etc").mkdir(parents=True, exist_ok=True)
    ascii_art = ' #####   ###   ####  ####  ##### #   #  ###  #\n #      #   #  #   # #   #   #   ##  # #   # #\n #      #####  ####  #   #   #   # # # ##### #\n #      #   #  #  #  #   #   #   #  ## #   # #\n #####  #   #  #   # ####  ##### #   # #   # #####\n'
    banner = (ascii_art + f"\nCARDINAL OS v{version} | {product}\n"
              "Network Security Operating System\nControl. Protect. Maintain.\n"
              "Development image - isolated lab use only.\n"
              "Run cardinal-console to open CARDINAL CONTROL.\n"
              "Run cardinal-network interfaces to list network devices.\n\n")
    for name in ("issue", "issue.net"):
        (root / "etc" / name).write_text(("\x1b[2J\x1b[H" if name == "issue" else "") + banner, encoding="utf-8")
    assets = root / "usr/share/cardinal/branding"
    assets.mkdir(parents=True, exist_ok=True)
    source.save(assets / "boot-menu.png")
    installed_theme = root / "usr/share/grub/themes/cardinal"
    installed_theme.mkdir(parents=True, exist_ok=True)
    source.save(installed_theme / "background.png")
    (installed_theme / "theme.txt").write_bytes((repo / "branding/installed-grub-theme.txt").read_bytes())
    (assets / "version").write_text(version + "\n")

if __name__ == "__main__":
    prepare(Path(sys.argv[1]), Path(sys.argv[2]))
