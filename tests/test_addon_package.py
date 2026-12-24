import ast
import configparser
import re
import zipfile
from collections import Counter

import pytest
from conftest import ROOT

import build_addon

ADDON_DIR = ROOT / "addon"
CATALOGS = [
    ADDON_DIR / "locale" / "id" / "LC_MESSAGES" / "nvda.po",
    ADDON_DIR / "locale" / "tr" / "LC_MESSAGES" / "nvda.po",
]


def translatable_strings() -> set[str]:
    """Every string literal passed to _() in the add-on's own code."""
    found = set()
    for path in ADDON_DIR.rglob("*.py"):
        if "lib" in path.relative_to(ADDON_DIR).parts:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "_":
                assert isinstance(node.args[0], ast.Constant), (
                    f"Non-literal _() argument in {path}:{node.lineno}"
                )
                found.add(node.args[0].value)
    return found


@pytest.mark.parametrize("path", CATALOGS)
def test_every_translatable_string_has_a_translation(path):
    catalog = build_addon.parse_po(path)
    missing = translatable_strings() - set(catalog)
    assert not missing, f"Add these to {path}: {missing}"
    assert all(catalog[msgid] for msgid in translatable_strings())


@pytest.mark.parametrize("path", CATALOGS)
def test_translations_keep_placeholders_and_accelerators(path):
    for msgid, msgstr in build_addon.parse_po(path).items():
        assert Counter(re.findall(r"\{\w+\}", msgid)) == Counter(re.findall(r"\{\w+\}", msgstr)), msgid
        assert msgid.count("&") == msgstr.count("&"), msgid


def test_versions_match():
    manifest = configparser.ConfigParser()
    manifest.read_string("[m]\n" + (ADDON_DIR / "manifest.ini").read_text(encoding="utf-8"))
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    version = manifest["m"]["version"].strip('"')
    assert f'version = "{version}"' in pyproject


def test_the_package_has_the_code_telethon_help_and_translations():
    path = build_addon.build()
    with zipfile.ZipFile(path) as archive:
        names = set(archive.namelist())
    assert "manifest.ini" in names
    assert "globalPlugins/telegramAccess/__init__.py" in names
    assert "globalPlugins/telegramAccess/lib/telethon/__init__.py" in names
    assert "globalPlugins/telegramAccess/lib/telethon-LICENSE" in names
    for name in ("opus-x64.dll", "opus-x86.dll", "opus-LICENSE.txt"):
        assert f"globalPlugins/telegramAccess/lib/opus/{name}" in names
    for name in ("sonic-x64.dll", "sonic-x86.dll", "sonic-LICENSE.txt"):
        assert f"globalPlugins/telegramAccess/lib/sonic/{name}" in names
    # Calls: ntgcalls for 64-bit NVDA, with its license.
    assert any(
        n.startswith("globalPlugins/telegramAccess/lib/calls/ntgcalls") and n.endswith(".pyd") for n in names
    )
    assert "globalPlugins/telegramAccess/lib/calls/ntgcalls-LICENSE" in names
    assert "locale/id/LC_MESSAGES/nvda.mo" in names and "locale/tr/LC_MESSAGES/nvda.mo" in names
    assert "doc/en/readme.html" in names and "doc/id/readme.html" in names and "doc/tr/readme.html" in names
    assert "sounds/sent.wav" in names
    assert not any(name.endswith((".po", ".pyc")) or "__pycache__" in name for name in names)
