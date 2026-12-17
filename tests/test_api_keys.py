import sys
import types
import zipfile

from telegramAccess import apiKeys

import build_addon

FAKE_HASH = "0123456789abcdef0123456789abcdef"


def test_own_keys_win_over_built_in(monkeypatch):
    monkeypatch.setitem(
        sys.modules, "telegramAccess.builtInApi", types.SimpleNamespace(API_ID=111, API_HASH=FAKE_HASH)
    )
    assert apiKeys.credentials(0, "") == (111, FAKE_HASH)
    assert apiKeys.credentials(222, "f" * 32) == (222, "f" * 32)
    assert apiKeys.available(0, "")


def test_a_build_without_keys_asks_the_user(monkeypatch):
    monkeypatch.setitem(sys.modules, "telegramAccess.builtInApi", None)
    assert apiKeys.builtIn() == (0, "")
    assert not apiKeys.available(0, "")
    assert apiKeys.available(5, FAKE_HASH)


def test_what_counts_as_keys():
    assert apiKeys.isValid("12345", FAKE_HASH)
    assert not apiKeys.isValid("12a45", FAKE_HASH)
    assert not apiKeys.isValid("0", FAKE_HASH)
    assert not apiKeys.isValid("12345", "short")
    assert not apiKeys.isValid("12345", "z" * 32)


def test_the_build_puts_keys_in_only_when_given(monkeypatch, tmp_path):
    monkeypatch.setattr(build_addon, "API_FILE", tmp_path / "missing.json")
    monkeypatch.delenv("TELEGRAM_API_ID", raising=False)
    monkeypatch.delenv("TELEGRAM_API_HASH", raising=False)
    with zipfile.ZipFile(build_addon.build()) as archive:
        assert build_addon.BUILT_IN_API not in archive.namelist()
    monkeypatch.setenv("TELEGRAM_API_ID", "12345")
    monkeypatch.setenv("TELEGRAM_API_HASH", FAKE_HASH)
    with zipfile.ZipFile(build_addon.build()) as archive:
        source = archive.read(build_addon.BUILT_IN_API).decode()
    assert "API_ID = 12345" in source and FAKE_HASH in source
    monkeypatch.delenv("TELEGRAM_API_ID")
    # The next build must not keep a test key.
    build_addon.build()
