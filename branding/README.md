# CARDINAL OS visual assets

Approved direction: geometric gold C/compass emblem, dark navy, gold, cool gray.
The previous boot-menu.webp was a 480x360, highly compressed derivative of approved artwork and is retained for reference. It is not used by v0.1.3-dev or later build rendering.
render_boot.py reconstructs the approved layout as resolution-independent geometry and typography, with the version read from VERSION. The source is not a pixel-identical copy of the previous image. It draws directly at double target resolution and uses a single antialiasing downsample.
GRUB: 1600x1200 RGB PNG; preferred 1600x1200 firmware mode with 1024x768, 800x600, 640x480 and auto fallbacks. ISOLINUX: native 640x480 RGB PNG for legacy vesamenu. A lower firmware mode or Hyper-V window scaling can still limit visible detail.
Preview: python branding/render_boot.py build/output/boot-preview.png
The real boot menu is provided by the bootloader, not painted into the background. The version is never baked into the source artwork.
