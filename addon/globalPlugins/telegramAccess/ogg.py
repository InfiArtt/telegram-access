# Telegram Access add-on
# Copyright (C) 2026 InfiArtt
# This file is covered by the GNU General Public License.

"""Ogg Opus files, the format of Telegram's voice messages (RFC 7845), written and read in plain Python.

The sound itself is coded by libopus (opus.py); this only puts its packets in Ogg pages, takes them out again,
and draws the waveform Telegram shows for a voice message. It imports nothing from NVDA, so it can be tested on
its own.
"""

import random
import struct
from array import array

SAMPLE_RATE = 48000
# One Opus packet per 20 ms, the length Telegram's own apps use.
FRAME_SAMPLES = 960
# Up to this many packets in one page, about a second of sound.
PACKETS_PER_PAGE = 50
# Telegram's waveform: 100 bars of 5 bits each (0 to 31).
WAVEFORM_BARS = 100
WAVEFORM_MAX = 31


def _crcTable() -> list[int]:
	table = []
	for index in range(256):
		crc = index << 24
		for _bit in range(8):
			crc = ((crc << 1) ^ 0x04C11DB7) if crc & 0x80000000 else (crc << 1)
		table.append(crc & 0xFFFFFFFF)
	return table


_CRC_TABLE = _crcTable()


def crc(data: bytes) -> int:
	"""Ogg's checksum: CRC-32 with polynomial 0x04C11DB7, not reflected, starting at 0."""
	value = 0
	for byte in data:
		value = ((value << 8) & 0xFFFFFFFF) ^ _CRC_TABLE[((value >> 24) ^ byte) & 0xFF]
	return value


class OggWriter:
	"""Builds an Ogg Opus file in memory: the two header packets, then the sound, then bytes()."""

	def __init__(self, channels: int, preSkip: int, vendor: str = "Telegram Access") -> None:
		self._serial = random.getrandbits(32)
		self._sequence = 0
		self._pages: list[bytes] = []
		self._packets: list[bytes] = []
		self._granule = 0
		head = b"OpusHead" + struct.pack("<BBHIhB", 1, channels, preSkip, SAMPLE_RATE, 0, 0)
		self._page([head], granule=0, flags=0x02)
		vendorBytes = vendor.encode("utf-8")
		tags = b"OpusTags" + struct.pack("<I", len(vendorBytes)) + vendorBytes + struct.pack("<I", 0)
		self._page([tags], granule=0)
		self._granule = preSkip

	def _page(self, packets: list[bytes], granule: int, flags: int = 0) -> None:
		lacing = bytearray()
		for packet in packets:
			size = len(packet)
			lacing.extend([255] * (size // 255))
			lacing.append(size % 255)
		header = struct.pack(
			"<4sBBqIIIB", b"OggS", 0, flags, granule, self._serial, self._sequence, 0, len(lacing)
		)
		page = bytearray(header + bytes(lacing) + b"".join(packets))
		struct.pack_into("<I", page, 22, crc(bytes(page)))
		self._pages.append(bytes(page))
		self._sequence += 1

	def addPacket(self, packet: bytes, samples: int = FRAME_SAMPLES) -> None:
		"""One Opus packet and how many samples (at 48 kHz) it holds."""
		self._packets.append(packet)
		self._granule += samples
		# A page holds at most 255 lacing values; Opus packets of up to 254 bytes each take one.
		if len(self._packets) >= PACKETS_PER_PAGE or sum(len(p) // 255 + 1 for p in self._packets) > 200:
			self._flush(last=False)

	def _flush(self, last: bool) -> None:
		if self._packets or last:
			self._page(self._packets, self._granule, flags=0x04 if last else 0)
			self._packets = []

	def finish(self) -> bytes:
		self._flush(last=True)
		return b"".join(self._pages)


def readOpus(data: bytes) -> tuple[int, int, list[bytes]]:
	"""The channels, pre-skip and sound packets of an Ogg Opus file.

	:raise ValueError: When it is not an Ogg Opus file, or a page is damaged.
	"""
	packets: list[bytes] = []
	pending = b""
	position = 0
	while position < len(data):
		if data[position : position + 4] != b"OggS":
			raise ValueError("not an Ogg page")
		count = data[position + 26]
		lacing = data[position + 27 : position + 27 + count]
		bodyStart = position + 27 + count
		bodySize = sum(lacing)
		page = bytearray(data[position : bodyStart + bodySize])
		expected = struct.unpack_from("<I", page, 22)[0]
		struct.pack_into("<I", page, 22, 0)
		if crc(bytes(page)) != expected:
			raise ValueError("damaged Ogg page")
		offset = bodyStart
		for size in lacing:
			pending += data[offset : offset + size]
			offset += size
			if size < 255:
				packets.append(pending)
				pending = b""
		position = bodyStart + bodySize
	if len(packets) < 2 or not packets[0].startswith(b"OpusHead"):
		raise ValueError("not an Opus file")
	channels = packets[0][9]
	preSkip = struct.unpack_from("<H", packets[0], 10)[0]
	return channels, preSkip, packets[2:]


def waveform(pcm: bytes, channels: int) -> list[int]:
	"""Telegram's waveform for 16-bit sound: the loudest moment of each hundredth, from 0 to 31."""
	samples = array("h")
	samples.frombytes(pcm[: len(pcm) - len(pcm) % 2])
	frames = len(samples) // max(channels, 1)
	if not frames:
		return [0] * WAVEFORM_BARS
	peaks = []
	for bar in range(WAVEFORM_BARS):
		start = bar * frames // WAVEFORM_BARS * channels
		end = max((bar + 1) * frames // WAVEFORM_BARS * channels, start + channels)
		# Every 8th sample is enough to find the loud parts, and much faster.
		peaks.append(max((abs(s) for s in samples[start:end:8]), default=0))
	loudest = max(peaks) or 1
	return [min(WAVEFORM_MAX, round(peak * WAVEFORM_MAX / loudest)) for peak in peaks]
