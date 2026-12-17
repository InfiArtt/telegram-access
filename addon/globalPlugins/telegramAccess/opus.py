# Telegram Access add-on
# Copyright (C) 2026 InfiArtt
# This file is covered by the GNU General Public License.

"""libopus, which codes the sound of voice messages, through ctypes.

The add-on carries libopus built from Xiph's own source (tools/build_opus.py), one copy for 64-bit NVDA and one
for 32-bit, in lib/opus. Without it, voice messages can still be opened in another program, but not recorded
or played in the window. It imports nothing from NVDA, so it can be tested on its own.
"""

import ctypes
import os
import struct

SAMPLE_RATE = 48000
FRAME_SAMPLES = 960
# OPUS_APPLICATION_AUDIO: for clear sound of any kind, not only speech, as asked for voice messages.
_APPLICATION_AUDIO = 2049
_SET_BITRATE = 4002
_SET_VBR = 4006
_SET_COMPLEXITY = 4010
_SET_SIGNAL = 4024
_GET_LOOKAHEAD = 4027
_SIGNAL_MUSIC = 3002
# The longest packet libopus makes.
_MAX_PACKET = 1500

LIB_FOLDER = os.path.join(os.path.dirname(__file__), "lib", "opus")


class OpusUnavailable(Exception):
	"""libopus is not in the add-on, or could not be loaded."""


def libraryPath() -> str:
	bits = struct.calcsize("P") * 8
	return os.path.join(LIB_FOLDER, "opus-x64.dll" if bits == 64 else "opus-x86.dll")


_library: ctypes.CDLL | None = None


def _lib() -> ctypes.CDLL:
	global _library
	if _library is not None:
		return _library
	path = libraryPath()
	if not os.path.isfile(path):
		raise OpusUnavailable(path)
	try:
		library = ctypes.CDLL(path)
	except OSError as e:
		raise OpusUnavailable(str(e)) from e
	library.opus_encoder_create.restype = ctypes.c_void_p
	library.opus_encoder_create.argtypes = [
		ctypes.c_int32,
		ctypes.c_int,
		ctypes.c_int,
		ctypes.POINTER(ctypes.c_int),
	]
	library.opus_encode.restype = ctypes.c_int32
	library.opus_encode.argtypes = [
		ctypes.c_void_p,
		ctypes.c_char_p,
		ctypes.c_int,
		ctypes.c_char_p,
		ctypes.c_int32,
	]
	library.opus_encoder_destroy.argtypes = [ctypes.c_void_p]
	library.opus_decoder_create.restype = ctypes.c_void_p
	library.opus_decoder_create.argtypes = [ctypes.c_int32, ctypes.c_int, ctypes.POINTER(ctypes.c_int)]
	library.opus_decode.restype = ctypes.c_int
	library.opus_decode.argtypes = [
		ctypes.c_void_p,
		ctypes.c_char_p,
		ctypes.c_int32,
		ctypes.c_char_p,
		ctypes.c_int,
		ctypes.c_int,
	]
	library.opus_decoder_destroy.argtypes = [ctypes.c_void_p]
	library.opus_get_version_string.restype = ctypes.c_char_p
	_library = library
	return library


def available() -> bool:
	try:
		_lib()
	except OpusUnavailable:
		return False
	return True


def version() -> str:
	return _lib().opus_get_version_string().decode("ascii", "replace")


class Encoder:
	"""Turns 16-bit sound at 48 kHz into Opus packets of 20 ms."""

	def __init__(self, channels: int, kbps: int) -> None:
		library = _lib()
		error = ctypes.c_int()
		self._handle = library.opus_encoder_create(
			SAMPLE_RATE, channels, _APPLICATION_AUDIO, ctypes.byref(error)
		)
		if not self._handle or error.value:
			raise OpusUnavailable(f"opus_encoder_create: {error.value}")
		self.channels = channels
		# opus_encoder_ctl takes variable arguments; ctypes passes them as C ints.
		library.opus_encoder_ctl(ctypes.c_void_p(self._handle), _SET_BITRATE, ctypes.c_int(kbps * 1000))
		library.opus_encoder_ctl(ctypes.c_void_p(self._handle), _SET_VBR, ctypes.c_int(1))
		library.opus_encoder_ctl(ctypes.c_void_p(self._handle), _SET_COMPLEXITY, ctypes.c_int(10))
		library.opus_encoder_ctl(ctypes.c_void_p(self._handle), _SET_SIGNAL, ctypes.c_int(_SIGNAL_MUSIC))
		lookahead = ctypes.c_int()
		library.opus_encoder_ctl(ctypes.c_void_p(self._handle), _GET_LOOKAHEAD, ctypes.byref(lookahead))
		self.preSkip = lookahead.value
		self._out = ctypes.create_string_buffer(_MAX_PACKET)

	def encode(self, pcm: bytes) -> bytes:
		"""One frame: exactly FRAME_SAMPLES samples for each channel."""
		size = _lib().opus_encode(self._handle, pcm, FRAME_SAMPLES, self._out, _MAX_PACKET)
		if size < 0:
			raise ValueError(f"opus_encode: {size}")
		return self._out.raw[:size]

	def close(self) -> None:
		if self._handle:
			_lib().opus_encoder_destroy(self._handle)
			self._handle = None

	__del__ = close


class Decoder:
	"""Turns Opus packets back into 16-bit sound at 48 kHz."""

	# The longest Opus packet holds 120 ms.
	_MAX_FRAME = 5760

	def __init__(self, channels: int) -> None:
		library = _lib()
		error = ctypes.c_int()
		self._handle = library.opus_decoder_create(SAMPLE_RATE, channels, ctypes.byref(error))
		if not self._handle or error.value:
			raise OpusUnavailable(f"opus_decoder_create: {error.value}")
		self.channels = channels
		self._out = ctypes.create_string_buffer(self._MAX_FRAME * channels * 2)

	def decode(self, packet: bytes) -> bytes:
		samples = _lib().opus_decode(self._handle, packet, len(packet), self._out, self._MAX_FRAME, 0)
		if samples < 0:
			raise ValueError(f"opus_decode: {samples}")
		return self._out.raw[: samples * self.channels * 2]

	def close(self) -> None:
		if self._handle:
			_lib().opus_decoder_destroy(self._handle)
			self._handle = None

	__del__ = close


def encodeOgg(pcm: bytes, channels: int, kbps: int) -> tuple[bytes, float]:
	"""A whole recording as an Ogg Opus file, and how long it is in seconds."""
	from .ogg import OggWriter

	encoder = Encoder(channels, kbps)
	frameBytes = FRAME_SAMPLES * channels * 2
	# The encoder's lookahead is skipped when played; silence at the end lets the last sound out.
	padded = (
		pcm + bytes(frameBytes - len(pcm) % frameBytes if len(pcm) % frameBytes else 0) + bytes(frameBytes)
	)
	writer = OggWriter(channels, encoder.preSkip)
	for start in range(0, len(padded), frameBytes):
		writer.addPacket(encoder.encode(padded[start : start + frameBytes]))
	encoder.close()
	return writer.finish(), len(pcm) / (channels * 2 * SAMPLE_RATE)


def decodeOgg(data: bytes, channels: int = 2) -> bytes:
	"""A whole Ogg Opus file as 16-bit sound at 48 kHz, with this many channels (mono is made stereo)."""
	from .ogg import readOpus

	_fileChannels, preSkip, packets = readOpus(data)
	decoder = Decoder(channels)
	pcm = b"".join(decoder.decode(packet) for packet in packets)
	decoder.close()
	return pcm[preSkip * channels * 2 :]
