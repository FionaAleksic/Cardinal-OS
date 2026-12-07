import tempfile
import unittest
from pathlib import Path
from PIL import Image
from branding.render_installer import render, prepare

class InstallerBrandingTest(unittest.TestCase):
    def test_native_banner(self):
        im=render("0.1.5-dev")
        self.assertEqual(im.size,(800,75))
        self.assertEqual(im.mode,"RGB")
        self.assertEqual(im.getpixel((700,35)),(10,17,28))
        self.assertNotEqual(im.tobytes(),render("0.1.6-dev").tobytes())

    def test_overlay(self):
        repo=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            prepare(repo,root)
            base=root/"includes.installer"
            graphics=base/"usr/share/graphics"
            for name in ("logo_debian.png","logo_debian_dark.png"):
                with Image.open(graphics/name) as im:
                    self.assertEqual(im.size,(800,75))
                    im.verify()
            self.assertIn("expand-direction = right",(graphics/"logo_debian.ini").read_text())
            self.assertEqual((base/"usr/share/themes/Clearlooks/gtk-2.0/gtkrc").read_bytes(),
                             (repo/"branding/installer.gtkrc").read_bytes())
            self.assertFalse((base/"preseed.cfg").exists())
            self.assertFalse((base/"usr/share/themes/dark").exists())

    def test_graphical_build_enabled(self):
        repo=Path(__file__).resolve().parents[1]
        build=(repo/"build/iso-builder/build.sh").read_text()
        self.assertIn("--debian-installer live --debian-installer-gui true",build)
        self.assertIn("install/gtk/initrd.gz",build)
        self.assertNotIn("partman-auto",build)

if __name__=="__main__":
    unittest.main()
