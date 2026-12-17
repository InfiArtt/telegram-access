# Telegram Access add-on
# Copyright (C) 2026 InfiArtt
# This file is covered by the GNU General Public License.

"""Speeding up voice messages without a higher voice, through Sonic (lib/sonic, built by tools/build_sonic.py).

Sonic is made for speech: at three times the speed words stay clear, where simply playing faster would make the
voice squeak.
"""

import ctypes
import os
import struct

LIB_FOLDER = os.path.join(os.path.dirname(__file__), "lib", "sonic")
_library: ctypes.CDLL | None = None


def _path() -> str:
	bits = struct.calcsize("P") * 8
	return os.path.join(LIB_FOLDER, "sonic-x64.dll" if bits == 64 else "sonic-x86.dll")


def available() -> bool:
	return os.path.isfile(_path())


def _lib() -> ctypes.CDLL:
	global _library
	if _library is None:
		library = ctypes.CDLL(_path())
		stream = ctypes.c_void_p
		library.sonicCreateStream.argtypes = [ctypes.c_int, ctypes.c_int]
		library.sonicCreateStream.restype = stream
		library.sonicDestroyStream.argtypes = [stream]
		library.sonicSetSpeed.argtypes = [stream, ctypes.c_float]
		library.sonicWriteShortToStream.argtypes = [stream, ctypes.c_void_p, ctypes.c_int]
		library.sonicWriteShortToStream.restype = ctypes.c_int
		library.sonicFlushStream.argtypes = [stream]
		library.sonicSamplesAvailable.argtypes = [stream]
		library.sonicSamplesAvailable.restype = ctypes.c_int
		library.sonicReadShortFromStream.argtypes = [stream, ctypes.c_void_p, ctypes.c_int]
		library.sonicReadShortFromStream.restype = ctypes.c_int
		_library = library
	return _library


def changeSpeed(pcm: bytes, speed: float, sampleRate: int, channels: int) -> bytes:
	"""16-bit interleaved sound played speed times faster, at the same pitch. 1 gives it back as it is."""
	if speed == 1 or not pcm:
		return pcm
	library = _lib()
	stream = library.sonicCreateStream(sampleRate, channels)
	if not stream:
		raise MemoryError("Sonic could not start")
	try:
		library.sonicSetSpeed(stream, speed)
		frameBytes = 2 * channels
		frames = len(pcm) // frameBytes
		source = ctypes.create_string_buffer(pcm[: frames * frameBytes], frames * frameBytes)
		if not library.sonicWriteShortToStream(stream, source, frames):
			raise MemoryError("Sonic ran out of memory")
		library.sonicFlushStream(stream)
		available = library.sonicSamplesAvailable(stream)
		out = ctypes.create_string_buffer(max(available, 1) * frameBytes)
		read = library.sonicReadShortFromStream(stream, out, available)
		return out.raw[: read * frameBytes]
	finally:
		library.sonicDestroyStream(stream)
