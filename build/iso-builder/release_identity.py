#!/usr/bin/env python3
"""Profile-qualified artifact and release names."""
import re
import sys
from pathlib import Path

def identity(profile, version):
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+-dev", version):
        raise ValueError("Invalid development version")
    if profile != "foundation" and not re.fullmatch(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)+", profile):
        raise ValueError("Invalid profile ID")
    prefix = "" if profile == "foundation" else profile + "-"
    product = "CARDINAL-OS" if profile == "foundation" else "CARDINAL-OS-" + profile.upper()
    return f"{prefix}v{version}", f"{product}-v{version}-amd64.iso"

if __name__ == "__main__":
    root=Path(sys.argv[1])
    print(*identity((root/"PROFILE").read_text().strip(), (root/"VERSION").read_text().strip()), sep="\n")
