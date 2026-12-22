# Telegram Access add-on
# Copyright (C) 2026 InfiArtt
# This file is covered by the GNU General Public License.

"""Makes Telethon encrypt with OpenSSL's libcrypto, which NVDA brings along, instead of in Python.

Everything to and from Telegram is encrypted with AES-IGE. Telethon looks for OpenSSL under a name Windows does
not use, and otherwise does it in Python: about 90 KB a second, holding Python's lock, so NVDA stuttered as long
as a file went. libcrypto does it some 300 times faster, and ctypes lets go of the lock meanwhile.
"""

import ctypes
import os
import sys
from collections.abc import Callable

# Python 3.11 to 3.13 bring OpenSSL 3, older builds 1.1; 64-bit ones may have the longer names.
DLL_NAMES = ("libcrypto-3.dll", "libcrypto-3-x64.dll", "libcrypto-1_1.dll", "libcrypto-1_1-x64.dll")
BLOCK = 16
_KEY_SIZES = (16, 24, 32)

Cipher = Callable[[bytes, bytes, bytes], bytes]


class _AesKey(ctypes.Structure):
	"""OpenSSL's AES_KEY."""

	_fields_ = [("rd_key", ctypes.c_uint32 * 60), ("rounds", ctypes.c_int)]


def _findLibrary() -> ctypes.CDLL | None:
	# Only by full path, in the folders of the running program, so no other libcrypto is ever loaded.
	for folder in (os.path.dirname(sys.executable), os.path.join(sys.base_prefix, "DLLs")):
		for name in DLL_NAMES:
			path = os.path.join(folder, name)
			if os.path.isfile(path):
				try:
					return ctypes.CDLL(path)
				except OSError:
					continue
	return None


def _ciphers(library: ctypes.CDLL) -> tuple[Cipher, Cipher]:
	"""The functions that encrypt and decrypt (data, key, iv) with this library."""
	for setKey in (library.AES_set_encrypt_key, library.AES_set_decrypt_key):
		setKey.argtypes = (ctypes.c_char_p, ctypes.c_int, ctypes.POINTER(_AesKey))
		setKey.restype = ctypes.c_int
	ige = library.AES_ige_encrypt
	ige.argtypes = (
		ctypes.c_char_p,
		ctypes.c_char_p,
		ctypes.c_size_t,
		ctypes.POINTER(_AesKey),
		ctypes.c_char_p,
		ctypes.c_int,
	)
	ige.restype = None

	def run(data: bytes, key: bytes, iv: bytes, encrypt: bool) -> bytes:
		if len(key) not in _KEY_SIZES or len(iv) != 2 * BLOCK:
			raise ValueError("wrong key or iv length")
		# Whole blocks only, as Telethon's own Python code: OpenSSL would end the program on anything else.
		length = len(data) - len(data) % BLOCK
		schedule = _AesKey()
		setKey = library.AES_set_encrypt_key if encrypt else library.AES_set_decrypt_key
		if setKey(bytes(key), len(key) * 8, ctypes.byref(schedule)) != 0:
			raise ValueError("OpenSSL refused the key")
		out = ctypes.create_string_buffer(length)
		# OpenSSL writes the next iv into this one, so it gets a copy.
		nextIv = ctypes.create_string_buffer(bytes(iv), len(iv))
		ige(bytes(data), out, length, ctypes.byref(schedule), nextIv, int(encrypt))
		return out.raw

	return (
		lambda data, key, iv: run(data, key, iv, True),
		lambda data, key, iv: run(data, key, iv, False),
	)


def install() -> bool:
	"""Give Telethon the fast functions. Without a library that works, Telethon stays as it is.

	:return: Whether Telethon now uses compiled code.
	"""
	from telethon.crypto import aes, libssl

	if aes.cryptg or libssl.encrypt_ige:
		return True
	library = _findLibrary()
	if library is None:
		return False
	key, iv, data = bytes(range(32)), bytes(range(32, 64)), bytes(range(64))
	# Compared with Telethon's own Python code before it is trusted with the user's messages.
	expected = aes.AES.encrypt_ige(data, key, iv)
	try:
		encrypt, decrypt = _ciphers(library)
		if encrypt(data, key, iv) != expected or decrypt(expected, key, iv) != data:
			return False
	except (AttributeError, OSError, ValueError):
		return False
	libssl.encrypt_ige, libssl.decrypt_ige = encrypt, decrypt
	return True
