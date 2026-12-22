"""Telegram's encryption by OpenSSL gives what Telethon's own Python code gives."""

import os

import pytest
from telegramAccess import fastAes, telegram
from telethon.crypto import AES, libssl

KEY, IV = bytes(range(32)), bytes(range(100, 132))


def in_python(monkeypatch, function, data):
    with monkeypatch.context() as patch:
        patch.setattr(libssl, "encrypt_ige", None)
        patch.setattr(libssl, "decrypt_ige", None)
        return function(data, KEY, IV)


def test_the_connection_uses_it():
    assert telegram.fastAes.install()
    assert libssl.encrypt_ige and libssl.decrypt_ige


@pytest.mark.parametrize("length", [16, 48, 4096])
def test_same_result_as_python(monkeypatch, length):
    data = os.urandom(length)
    encrypted = AES.encrypt_ige(data, KEY, IV)
    assert encrypted == in_python(monkeypatch, AES.encrypt_ige, data)
    assert AES.decrypt_ige(encrypted, KEY, IV) == data
    assert in_python(monkeypatch, AES.decrypt_ige, encrypted) == data


def test_a_length_openssl_would_crash_on(monkeypatch):
    data = os.urandom(40)
    assert AES.decrypt_ige(data, KEY, IV) == in_python(monkeypatch, AES.decrypt_ige, data)
    assert AES.decrypt_ige(b"", KEY, IV) == b""


def test_a_library_with_wrong_results_is_not_used(monkeypatch):
    monkeypatch.setattr(libssl, "encrypt_ige", None)
    monkeypatch.setattr(libssl, "decrypt_ige", None)
    monkeypatch.setattr(fastAes, "_ciphers", lambda library: (lambda *a: b"", lambda *a: b""))
    assert not fastAes.install()
    assert libssl.encrypt_ige is None


def test_without_a_library_telethon_stays_as_it_is(monkeypatch):
    monkeypatch.setattr(libssl, "encrypt_ige", None)
    monkeypatch.setattr(libssl, "decrypt_ige", None)
    monkeypatch.setattr(fastAes, "DLL_NAMES", ())
    assert not fastAes.install()
    assert libssl.encrypt_ige is None
