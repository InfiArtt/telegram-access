"""Put Telethon and what it needs into the add-on, which NVDA cannot install packages for.

Usage: python tools/vendor.py [--calls]
They go to addon/globalPlugins/telegramAccess/lib, which git ignores; build_addon.py runs this when it is
missing. Telethon and its helpers are pure Python, so the same copy works on 32-bit and 64-bit NVDA.

Calls need ntgcalls (Telegram's calls over WebRTC, LGPL-3), a compiled module: only its build for 64-bit
Python 3.13, NVDA 2026.1 and later, goes in lib/calls. On older, 32-bit NVDA calls are not offered.
"""

import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIB = ROOT / "addon" / "globalPlugins" / "telegramAccess" / "lib"
# Exact versions, so every build has the same code; raise them on purpose and test.
PACKAGES = ["telethon==1.46.0", "pyaes==1.6.1", "rsa==4.9.1", "pyasn1==0.6.5"]
CALLS = LIB / "calls"
CALLS_PACKAGE = "ntgcalls==3.0.7"
CALLS_PYTHON = "3.13"


def vendor() -> Path:
    if LIB.exists():
        shutil.rmtree(LIB)
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--quiet",
            "--no-deps",
            "--no-compile",
            "--target",
            str(LIB),
            *PACKAGES,
        ],
        check=True,
    )
    # Only the code is needed in the add-on: not the scripts or the packages' records.
    for path in list(LIB.iterdir()):
        if path.name == "bin" or path.name.endswith(".dist-info"):
            if path.name.endswith(".dist-info"):
                # Keep the licenses, which these packages' terms ask to be passed on.
                for license in path.rglob("*"):
                    if license.is_file() and license.name.upper().startswith(("LICENSE", "COPYING")):
                        shutil.copy(license, LIB / f"{path.name.split('-')[0]}-{license.name}")
            shutil.rmtree(path)
    return LIB


def vendorCalls() -> Path:
    """ntgcalls' module for 64-bit Python 3.13 and its licenses, into lib/calls."""
    if CALLS.exists():
        shutil.rmtree(CALLS)
    CALLS.mkdir(parents=True)
    with tempfile.TemporaryDirectory() as folder:
        subprocess.run(
            [
                sys.executable,
                "-m",
                "pip",
                "download",
                "--quiet",
                "--no-deps",
                "--only-binary=:all:",
                "--platform",
                "win_amd64",
                "--python-version",
                CALLS_PYTHON,
                "--dest",
                folder,
                CALLS_PACKAGE,
            ],
            check=True,
        )
        (wheel,) = Path(folder).glob("ntgcalls-*.whl")
        with zipfile.ZipFile(wheel) as archive:
            for name in archive.namelist():
                base = name.rsplit("/", 1)[-1]
                if name.endswith(".pyd"):
                    (CALLS / base).write_bytes(archive.read(name))
                elif "/licenses/" in name:
                    (CALLS / f"ntgcalls-{base}").write_bytes(archive.read(name))
    return CALLS


if __name__ == "__main__":
    if "--calls" in sys.argv:
        print(f"Vendored ntgcalls into {vendorCalls()}")
    else:
        print(f"Vendored into {vendor()}")
