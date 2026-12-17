"""Build Sonic for the add-on, for 64-bit and 32-bit NVDA.

Voice messages play faster (up to three times) without a higher voice through Sonic, Bill Cox's small C library
for speeding up speech (Apache 2.0), as Android's TalkBack and eSpeak use it. This downloads sonic.c and sonic.h
at a fixed commit from GitHub, checks them against the checksums below, and compiles them with Zig's C compiler
like tools/build_opus.py. The DLLs go into the add-on's git-ignored lib/sonic folder with Sonic's licence.

Run: python tools/build_sonic.py
"""

import hashlib
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# release-0.2.0
COMMIT = "60eeb064f62a106069d2ce148fabd724f9df9780"
BASE = f"https://raw.githubusercontent.com/waywardgeek/sonic/{COMMIT}/"
FILES = {
    "sonic.c": "03e78c5ab90aeff4b4232a1d58f47714957069ac1f74dc7f9b3fe3d8bd30c3ea",
    "sonic.h": "4567e5cdea3c8065a41c857554c6f3d9ef48c4c9e6a5432a2701382d514ca974",
    "COPYING": "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30",
}
BUILD = ROOT / "build" / "sonic"
OUTPUT = ROOT / "addon" / "globalPlugins" / "telegramAccess" / "lib" / "sonic"
TARGETS = {"sonic-x64.dll": "x86_64-windows-gnu", "sonic-x86.dll": "x86-windows-gnu"}


def source() -> None:
    BUILD.mkdir(parents=True, exist_ok=True)
    for name, digest in FILES.items():
        path = BUILD / name
        if not path.is_file():
            print(f"Downloading {BASE}{name}")
            with urllib.request.urlopen(BASE + name) as response:
                path.write_bytes(response.read())
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            path.unlink()
            raise SystemExit(f"{name} does not match its checksum; it was removed.")


def build() -> None:
    source()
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
                "-O2",
                "-target",
                target,
                "sonic.c",
                "-o",
                str(OUTPUT / name),
            ],
            cwd=BUILD,
            check=True,
        )
        for extra in OUTPUT.iterdir():
            if extra.suffix not in (".dll", ".txt"):
                extra.unlink()
    (OUTPUT / "sonic-LICENSE.txt").write_bytes((BUILD / "COPYING").read_bytes())
    print(f"Sonic is in {OUTPUT}")


if __name__ == "__main__":
    build()
