"""Package the NVDA add-on into ``dist/<name>-<version>.nvda-addon``.

It copies Telethon into the add-on when it is not there yet (tools/vendor.py), builds libopus for voice messages
and Sonic for faster playback when they are missing (tools/build_opus.py, tools/build_sonic.py), compiles the translations, turns
the READMEs into the add-on's help pages, and adds the license.
The add-on's own API ID and hash (see addon/globalPlugins/telegramAccess/apiKeys.py) are put in as builtInApi.py,
from the TELEGRAM_API_ID and TELEGRAM_API_HASH environment variables, or else from telegram_api.json in the
repository's root folder ({"api_id": 12345, "api_hash": "..."}), which git ignores. Without either, the add-on
asks each user for their own.

Usage: python build_addon.py
       python build_addon.py --local    also writes builtInApi.py into addon/, to try the add-on from NVDA's
                                        scratchpad
       python build_addon.py --require-api    fails without the API ID, as releases do
Needs the ``markdown`` package, which ``pip install -e ".[dev]"`` installs.
"""

import ast
import configparser
import html
import re
import struct
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ADDON_DIR = ROOT / "addon"
DIST_DIR = ROOT / "dist"
EXCLUDED_SUFFIXES = {".po", ".pyc"}
# Development-only files that live next to the add-on code. Hidden files and folders (caches) are skipped too.
EXCLUDED_NAMES = {"ruff.toml", "builtInApi.py"}
API_FILE = ROOT / "telegram_api.json"
BUILT_IN_API = "globalPlugins/telegramAccess/builtInApi.py"
# The help page for each language, made from these files. NVDA opens doc/<language>/readme.html.
HELP_SOURCES = {
    "en": ROOT / "README.md",
    "id": ROOT / "docs" / "README.id.md",
    "tr": ROOT / "docs" / "README.tr.md",
}
LICENSE_FILE = ROOT / "COPYING.txt"
# Markdown links that are not web addresses or anchors, such as docs/using.md.
_RELATIVE_LINK = re.compile(r"\]\((?!https?:|#|mailto:)([^)\s]+)\)")


def parse_po(path: Path) -> dict[str, str]:
    """Read msgid/msgstr pairs from a .po file. Supports the subset this project uses: no plurals or contexts."""
    catalog: dict[str, str] = {}
    current: dict[str, str] = {}
    field = None
    for raw_line in path.read_text(encoding="utf-8").splitlines() + [""]:
        line = raw_line.strip()
        if line.startswith("msgid "):
            if "msgstr" in current:
                catalog[current["msgid"]] = current["msgstr"]
            current, field = {"msgid": ""}, "msgid"
            line = line[len("msgid ") :]
        elif line.startswith("msgstr "):
            current["msgstr"], field = "", "msgstr"
            line = line[len("msgstr ") :]
        elif not line.startswith('"'):
            continue
        current[field] += ast.literal_eval(line)
    if "msgstr" in current:
        catalog[current["msgid"]] = current["msgstr"]
    return catalog


def write_mo(catalog: dict[str, str], path: Path) -> None:
    """Write a GNU .mo file, the format Python's gettext reads."""
    ids = sorted(catalog)
    id_bytes = [msgid.encode("utf-8") for msgid in ids]
    str_bytes = [catalog[msgid].encode("utf-8") for msgid in ids]
    header_size = 7 * 4
    ids_table = header_size
    strs_table = ids_table + len(ids) * 8
    data_start = strs_table + len(ids) * 8
    offsets, data = [], b""
    for entry in id_bytes + str_bytes:
        offsets.append((len(entry), data_start + len(data)))
        data += entry + b"\0"
    header = struct.pack("<7I", 0x950412DE, 0, len(ids), ids_table, strs_table, 0, 0)
    tables = b"".join(struct.pack("<2I", length, offset) for length, offset in offsets)
    path.write_bytes(header + tables + data)


def read_manifest() -> configparser.SectionProxy:
    parser = configparser.ConfigParser()
    parser.read_string("[manifest]\n" + (ADDON_DIR / "manifest.ini").read_text(encoding="utf-8"))
    return parser["manifest"]


def help_page(markdown_path: Path, language: str, title: str, repository_url: str) -> str:
    """A standalone HTML help page from a Markdown file.

    Links to other files in the repository point to them on GitHub, since only this page is in the add-on.
    """
    import markdown

    text = markdown_path.read_text(encoding="utf-8")
    base = markdown_path.parent.relative_to(ROOT).as_posix()
    prefix = f"{repository_url}/blob/main/" + (f"{base}/" if base != "." else "")
    text = _RELATIVE_LINK.sub(lambda match: f"]({prefix}{match.group(1)})", text)
    body = markdown.markdown(text, extensions=["tables", "fenced_code", "toc"])
    return (
        "<!DOCTYPE html>\n"
        f'<html lang="{language}">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{html.escape(title)}</title>\n"
        "<style>body{font-family:sans-serif;max-width:50em;margin:auto;padding:1em;line-height:1.5}"
        "table{border-collapse:collapse}th,td{border:1px solid #888;padding:.3em .6em;text-align:left}"
        "pre{overflow-x:auto;background:#f4f4f4;padding:.6em}</style>\n"
        f"</head>\n<body>\n{body}\n</body>\n</html>\n"
    )


def api_keys() -> tuple[int, str] | None:
    """The add-on's API ID and hash, from the environment or telegram_api.json; None when neither has them."""
    import json
    import os

    api_id, api_hash = os.environ.get("TELEGRAM_API_ID", ""), os.environ.get("TELEGRAM_API_HASH", "")
    if not (api_id and api_hash) and API_FILE.is_file():
        stored = json.loads(API_FILE.read_text(encoding="utf-8"))
        api_id, api_hash = str(stored.get("api_id", "")), str(stored.get("api_hash", ""))
    if not (api_id and api_hash):
        return None
    api_id, api_hash = api_id.strip(), api_hash.strip()
    if (
        not api_id.isdigit()
        or len(api_hash) != 32
        or any(c not in "0123456789abcdefABCDEF" for c in api_hash)
    ):
        raise SystemExit("The API ID must be a number and the API hash 32 hexadecimal digits.")
    return int(api_id), api_hash


def built_in_api_source(keys: tuple[int, str]) -> str:
    return (
        "# Made by build_addon.py: the add-on's API ID and hash. Never commit this file.\n"
        f"API_ID = {keys[0]}\n"
        f'API_HASH = "{keys[1]}"\n'
    )


def build() -> Path:
    import subprocess
    import sys

    lib = ADDON_DIR / "globalPlugins" / "telegramAccess" / "lib"
    if not (lib / "telethon").is_dir():
        subprocess.run([sys.executable, str(ROOT / "tools" / "vendor.py")], check=True)
    if not any((lib / "calls").glob("ntgcalls*.pyd")):
        subprocess.run([sys.executable, str(ROOT / "tools" / "vendor.py"), "--calls"], check=True)
    if not all((lib / "opus" / name).is_file() for name in ("opus-x64.dll", "opus-x86.dll")):
        subprocess.run([sys.executable, str(ROOT / "tools" / "build_opus.py")], check=True)
    if not all((lib / "sonic" / name).is_file() for name in ("sonic-x64.dll", "sonic-x86.dll")):
        subprocess.run([sys.executable, str(ROOT / "tools" / "build_sonic.py")], check=True)
    for po_path in ADDON_DIR.glob("locale/*/LC_MESSAGES/*.po"):
        write_mo(parse_po(po_path), po_path.with_suffix(".mo"))
    manifest = read_manifest()
    name, version = manifest["name"].strip('"'), manifest["version"].strip('"')
    summary, url = manifest["summary"].strip('"'), manifest["url"].strip('"')
    doc_file_name = manifest["docFileName"].strip('"')
    DIST_DIR.mkdir(exist_ok=True)
    output = DIST_DIR / f"{name}-{version}.nvda-addon"
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(ADDON_DIR.rglob("*")):
            relative = path.relative_to(ADDON_DIR)
            if (
                path.is_dir()
                or path.suffix in EXCLUDED_SUFFIXES
                or path.name in EXCLUDED_NAMES
                or "__pycache__" in relative.parts
                or relative.suffix == ".pyi"
                or any(part.startswith(".") for part in relative.parts)
            ):
                continue
            archive.write(path, relative.as_posix())
        for language, source in HELP_SOURCES.items():
            archive.writestr(f"doc/{language}/{doc_file_name}", help_page(source, language, summary, url))
        archive.write(LICENSE_FILE, LICENSE_FILE.name)
        keys = api_keys()
        if keys:
            archive.writestr(BUILT_IN_API, built_in_api_source(keys))
    return output


if __name__ == "__main__":
    import sys

    if "--require-api" in sys.argv[1:] and api_keys() is None:
        # For releases: a release without the add-on's own API ID would ask every user for theirs.
        raise SystemExit("No API ID: set the TELEGRAM_API_ID and TELEGRAM_API_HASH secrets.")
    if "--local" in sys.argv[1:]:
        keys = api_keys()
        if keys is None:
            raise SystemExit(
                "No API ID: set TELEGRAM_API_ID and TELEGRAM_API_HASH, or write telegram_api.json."
            )
        (ADDON_DIR / BUILT_IN_API).write_text(built_in_api_source(keys), encoding="utf-8")
        print(f"Wrote {ADDON_DIR / BUILT_IN_API}")
    built = build()
    print(f"Built {built}" + ("" if api_keys() else " without an API ID: each user will need their own."))
