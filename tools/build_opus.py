"""Build libopus for the add-on from Xiph's own source, for 64-bit and 32-bit NVDA.

Voice messages need libopus, and NVDA's Python has no Opus coder of its own. This downloads the release from
downloads.xiph.org, checks it against the checksum below, and compiles it with Zig's C compiler (the ziglang
package from PyPI, a dev dependency), so no Visual Studio or MinGW is needed. The DLLs go into the add-on's
git-ignored lib/opus folder with Opus's licence.

Run: python tools/build_opus.py
"""

import hashlib
import re
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSION = "1.6.1"
URL = f"https://downloads.xiph.org/releases/opus/opus-{VERSION}.tar.gz"
# From https://downloads.xiph.org/releases/opus/SHA256SUMS.txt
SHA256 = "6ffcb593207be92584df15b32466ed64bbec99109f007c82205f0194572411a1"
BUILD = ROOT / "build" / "opus"
OUTPUT = ROOT / "addon" / "globalPlugins" / "telegramAccess" / "lib" / "opus"
TARGETS = {"opus-x64.dll": "x86_64-windows-gnu", "opus-x86.dll": "x86-windows-gnu"}
SOURCE_LISTS = {
    "silk_sources.mk": ("SILK_SOURCES", "SILK_SOURCES_FLOAT"),
    "celt_sources.mk": ("CELT_SOURCES",),
    "opus_sources.mk": ("OPUS_SOURCES", "OPUS_SOURCES_FLOAT"),
}
FLAGS = [
    "-O2",
    "-DOPUS_BUILD",
    "-DDLL_EXPORT",
    "-DUSE_ALLOCA",
    "-DHAVE_LRINTF",
    "-DHAVE_LRINT",
    f'-DPACKAGE_VERSION="{VERSION}"',
    "-Iinclude",
    "-Isilk",
    "-Icelt",
    "-Isilk/float",
]


def source() -> Path:
    folder = BUILD / f"opus-{VERSION}"
    if folder.is_dir():
        return folder
    BUILD.mkdir(parents=True, exist_ok=True)
    archive = BUILD / f"opus-{VERSION}.tar.gz"
    if not archive.is_file():
        print(f"Downloading {URL}")
        with urllib.request.urlopen(URL) as response:
            archive.write_bytes(response.read())
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    if digest != SHA256:
        archive.unlink()
        raise SystemExit(f"{archive.name} does not match Xiph's checksum; it was removed.")
    with tarfile.open(archive) as tar:
        tar.extractall(BUILD, filter="data")
    return folder


def sources(folder: Path) -> list[str]:
    """The C files of a floating-point build, as Opus's own makefiles list them."""
    files = []
    for makefile, names in SOURCE_LISTS.items():
        text = (folder / makefile).read_text(encoding="utf-8").replace("\\\n", " ")
        for name in names:
            match = re.search(rf"^{name}\s*=(.*)$", text, re.MULTILINE)
            if not match:
                raise SystemExit(f"{name} is missing from {makefile}")
            files.extend(match.group(1).split())
    return files


def build() -> None:
    folder = source()
    files = sources(folder)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    for name, target in TARGETS.items():
        print(f"Building {name} ({target})")
        subprocess.run(
            [
                sys.executable,
                "-m",
                "ziglang",
                "cc",
                "-shared",
                "-target",
                target,
                *FLAGS,
                *files,
                "-o",
                str(OUTPUT / name),
            ],
            cwd=folder,
            check=True,
        )
        # Zig also leaves an import library and debug symbols; the add-on needs only the DLL.
        for extra in OUTPUT.iterdir():
            if extra.suffix not in (".dll", ".txt"):
                extra.unlink()
    shutil.copyfile(folder / "COPYING", OUTPUT / "opus-LICENSE.txt")
    print(f"libopus {VERSION} is in {OUTPUT}")


if __name__ == "__main__":
    build()
