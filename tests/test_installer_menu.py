import tempfile
import unittest
from pathlib import Path
import importlib.util
spec = importlib.util.spec_from_file_location("verify_installer_menu",
    Path(__file__).resolve().parents[1] / "build/iso-builder/verify_installer_menu.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

class InstallerMenuTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.main = "# initrd /install/gtk/initrd.gz\nsource /boot/grub/install_start.cfg\nsource /boot/grub/install.cfg\n"
        self.start = "menuentry 'Install CARDINAL OS (graphical)' --hotkey=i {\n linux /install/gtk/vmlinuz vga=788 --- quiet\n initrd /install/gtk/initrd.gz\n}\n"
        self.advanced = "menuentry 'Install' {\n linux /install/vmlinuz\n initrd /install/initrd.gz\n}\nmenuentry 'Dark' {\n linux /install/gtk/vmlinuz theme=dark\n initrd /install/gtk/initrd.gz\n}\n"

    def run_verify(self):
        for name, content in (("grub.cfg",self.main),("install_start.cfg",self.start),("install.cfg",self.advanced)):
            (self.root/name).write_text(content, encoding="utf-8")
        module.verify(self.root)

    def test_split_configs(self):
        self.run_verify()

    def test_commented_primary_rejected(self):
        self.start = "\n".join("# "+line for line in self.start.splitlines())
        with self.assertRaises(ValueError):
            self.run_verify()

    def test_wrong_initrd_rejected(self):
        self.start=self.start.replace("/install/gtk/initrd.gz","/install/initrd.gz")
        with self.assertRaises(ValueError):
            self.run_verify()

    def test_missing_source_rejected(self):
        self.main=self.main.replace("source /boot/grub/install_start.cfg","# source /boot/grub/install_start.cfg")
        with self.assertRaises(ValueError):
            self.run_verify()

    def test_missing_text_fallback_rejected(self):
        self.advanced=self.advanced.replace("initrd /install/initrd.gz","# initrd /install/initrd.gz")
        with self.assertRaises(ValueError):
            self.run_verify()

    def test_missing_dark_fallback_rejected(self):
        self.advanced=self.advanced.replace("theme=dark","")
        with self.assertRaises(ValueError):
            self.run_verify()
