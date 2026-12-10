"""Collect licences that accompany the frozen Python runtime and its bootloader."""
from importlib import metadata
from pathlib import Path
import shutil
import sys
from urllib.request import urlopen

out = Path(sys.argv[1])
for root in {Path(sys.base_prefix), Path(sys.executable).parent}:
    original=root/"LICENSE.txt"
    if original.is_file():
        shutil.copyfile(original,out/"Python-LICENSE.txt")
        break
else:
    # Some hosted Windows Python builds omit this file; retrieve the exact upstream patch version.
    name=".".join(str(part) for part in sys.version_info[:3])
    with urlopen(f"https://raw.githubusercontent.com/python/cpython/v{name}/LICENSE",timeout=25) as reply:
        licence=reply.read(512*1024)
    if b"PYTHON SOFTWARE FOUNDATION LICENSE" not in licence.upper():
        raise SystemExit("Could not verify CPython licence text.")
    (out/"Python-LICENSE.txt").write_bytes(licence)

dist=metadata.distribution("PyInstaller")
for filename in dist.files or ():
    if Path(filename).name.lower() in ("copying.txt","license","license.txt","license.md"):
        original=dist.locate_file(filename)
        if original.is_file():
            shutil.copyfile(original,out/"PyInstaller-BOOTLOADER-NOTICE.txt")
            break
else:
    raise SystemExit("Could not locate PyInstaller licence notice.")
