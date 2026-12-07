import unittest
from pathlib import Path
from branding.render_boot import render

class BootBrandingTest(unittest.TestCase):
    def test_native_image_dimensions(self):
        for size in ((1600,1200),(640,480)):
            with self.subTest(size=size):
                im=render(size, "0.1.3-dev")
                self.assertEqual(im.size,size)
                self.assertEqual(im.mode,"RGB")
                self.assertGreater(len(im.getcolors(im.width*im.height)),100)
    def test_version_affects_artwork(self):
        a=render((640,480),"0.1.3-dev")
        b=render((640,480),"0.1.4-dev")
        self.assertNotEqual(a.tobytes(),b.tobytes())
    def test_invalid_aspect_ratio(self):
        with self.assertRaises(ValueError):
            render((1000,600),"0.1.3-dev")
    def test_identity_configuration(self):
        repo=Path(__file__).resolve().parents[1]
        version=(repo/"VERSION").read_text().strip()
        self.assertRegex(version,r"^\d+\.\d+\.\d+-dev$")
        build=(repo/"build/iso-builder/build.sh").read_text()
        identity=(repo/"build/iso-builder/config/hooks/live/0950-cardinal-identity.hook.chroot").read_text()
        self.assertIn("hostname=cardinal quiet",build)
        self.assertIn("LIVE_HOSTNAME=cardinal",identity)
        self.assertIn("ID=cardinal\n",identity)
        self.assertNotIn("cardinals",identity)

if __name__=="__main__":
    unittest.main()
