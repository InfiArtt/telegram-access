# Telegram Access add-on
# Copyright (C) 2026 InfiArtt
# This file is covered by the GNU General Public License.

"""Recording voice messages from a microphone, through Windows' own recording functions (winmm).

Sound is taken at 48 kHz, 16-bit, in mono or stereo, as libopus wants it, so nothing is resampled. Recording
runs in its own thread; NVDA never waits for it.
"""

import ctypes
import threading
import time
from ctypes import wintypes

SAMPLE_RATE = 48000
_WAVE_MAPPER = 0xFFFFFFFF
_WAVE_FORMAT_PCM = 1
_CALLBACK_NULL = 0
_WHDR_DONE = 0x1
# Buffers of 100 ms; several, so none is lost while one is being emptied.
_BUFFER_MS = 100
_BUFFERS = 8

_winmm = ctypes.WinDLL("winmm")


class _WaveFormat(ctypes.Structure):
	_fields_ = [
		("wFormatTag", wintypes.WORD),
		("nChannels", wintypes.WORD),
		("nSamplesPerSec", wintypes.DWORD),
		("nAvgBytesPerSec", wintypes.DWORD),
		("nBlockAlign", wintypes.WORD),
		("wBitsPerSample", wintypes.WORD),
		("cbSize", wintypes.WORD),
	]


class _WaveHeader(ctypes.Structure):
	pass


_WaveHeader._fields_ = [
	("lpData", ctypes.c_void_p),
	("dwBufferLength", wintypes.DWORD),
	("dwBytesRecorded", wintypes.DWORD),
	("dwUser", ctypes.c_size_t),
	("dwFlags", wintypes.DWORD),
	("dwLoops", wintypes.DWORD),
	("lpNext", ctypes.POINTER(_WaveHeader)),
	("reserved", ctypes.c_size_t),
]


class _InCaps(ctypes.Structure):
	_fields_ = [
		("wMid", wintypes.WORD),
		("wPid", wintypes.WORD),
		("vDriverVersion", wintypes.UINT),
		("szPname", wintypes.WCHAR * 32),
		("dwFormats", wintypes.DWORD),
		("wChannels", wintypes.WORD),
		("wReserved1", wintypes.WORD),
	]


_HWAVEIN = wintypes.HANDLE
_winmm.waveInOpen.argtypes = [
	ctypes.POINTER(_HWAVEIN),
	wintypes.UINT,
	ctypes.POINTER(_WaveFormat),
	ctypes.c_size_t,
	ctypes.c_size_t,
	wintypes.DWORD,
]
for _name in ("waveInPrepareHeader", "waveInAddBuffer", "waveInUnprepareHeader"):
	getattr(_winmm, _name).argtypes = [_HWAVEIN, ctypes.POINTER(_WaveHeader), wintypes.UINT]
for _name in ("waveInStart", "waveInStop", "waveInReset", "waveInClose"):
	getattr(_winmm, _name).argtypes = [_HWAVEIN]
_winmm.waveInGetDevCapsW.argtypes = [ctypes.c_size_t, ctypes.POINTER(_InCaps), wintypes.UINT]


class RecordingError(Exception):
	"""The microphone could not be opened. The message is Windows' error number."""


def microphones() -> list[tuple[str, int]]:
	"""The microphones Windows has, as (name, channels). Windows cuts names to 31 characters."""
	found = []
	for device in range(_winmm.waveInGetNumDevs()):
		caps = _InCaps()
		if _winmm.waveInGetDevCapsW(device, ctypes.byref(caps), ctypes.sizeof(caps)) == 0:
			found.append((caps.szPname, caps.wChannels))
	return found


def _deviceId(name: str) -> int:
	if name:
		for index, (deviceName, _channels) in enumerate(microphones()):
			if deviceName == name:
				return index
	return _WAVE_MAPPER


class Recorder:
	"""One recording. start, then pause and resume as needed, then stop, which gives the sound."""

	def __init__(self, microphone: str, channels: int) -> None:
		self.channels = channels
		self._device = _deviceId(microphone)
		self._handle = wintypes.HANDLE()
		self._chunks: list[bytes] = []
		self._lock = threading.Lock()
		self._running = False
		self._paused = False
		self._thread: threading.Thread | None = None
		self._headers: list[_WaveHeader] = []
		self._buffers: list[ctypes.Array] = []
		self._queue: list[int] = []
		"""The buffers given to Windows, in the order it fills them."""

	@property
	def seconds(self) -> float:
		with self._lock:
			size = sum(len(chunk) for chunk in self._chunks)
		return size / (SAMPLE_RATE * self.channels * 2)

	@property
	def paused(self) -> bool:
		return self._paused

	def start(self) -> None:
		fmt = _WaveFormat(
			_WAVE_FORMAT_PCM,
			self.channels,
			SAMPLE_RATE,
			SAMPLE_RATE * self.channels * 2,
			self.channels * 2,
			16,
			0,
		)
		result = _winmm.waveInOpen(
			ctypes.byref(self._handle), self._device, ctypes.byref(fmt), 0, 0, _CALLBACK_NULL
		)
		if result != 0:
			raise RecordingError(str(result))
		size = SAMPLE_RATE * self.channels * 2 * _BUFFER_MS // 1000
		for _index in range(_BUFFERS):
			buffer = ctypes.create_string_buffer(size)
			header = _WaveHeader()
			header.lpData = ctypes.cast(buffer, ctypes.c_void_p)
			header.dwBufferLength = size
			_winmm.waveInPrepareHeader(self._handle, ctypes.byref(header), ctypes.sizeof(header))
			_winmm.waveInAddBuffer(self._handle, ctypes.byref(header), ctypes.sizeof(header))
			self._buffers.append(buffer)
			self._headers.append(header)
			self._queue.append(len(self._headers) - 1)
		self._running = True
		_winmm.waveInStart(self._handle)
		self._thread = threading.Thread(target=self._collect, name="telegramAccess.recorder", daemon=True)
		self._thread.start()

	def _collect(self) -> None:
		while self._running:
			self._takeDone(requeue=True)
			time.sleep(0.02)

	def _takeDone(self, requeue: bool) -> None:
		"""Take the filled buffers, oldest first, so the sound stays in order."""
		while self._queue and self._headers[self._queue[0]].dwFlags & _WHDR_DONE:
			index = self._queue.pop(0)
			header = self._headers[index]
			if header.dwBytesRecorded and not self._paused:
				with self._lock:
					self._chunks.append(self._buffers[index].raw[: header.dwBytesRecorded])
			header.dwFlags &= ~_WHDR_DONE
			header.dwBytesRecorded = 0
			if requeue and self._running:
				_winmm.waveInAddBuffer(self._handle, ctypes.byref(header), ctypes.sizeof(header))
				self._queue.append(index)

	def pause(self) -> None:
		"""Stop taking sound for a moment; resume goes on in the same recording."""
		self._paused = True

	def resume(self) -> None:
		self._paused = False

	def stop(self) -> bytes:
		"""End the recording and give the sound: 16-bit, 48 kHz, in the channels asked for."""
		if self._handle:
			_winmm.waveInStop(self._handle)
			# Give the thread a moment to collect the last full buffers.
			time.sleep(0.05)
			self._running = False
			if self._thread is not None:
				self._thread.join(1)
			# Reset hands back every buffer, the partly filled one too.
			_winmm.waveInReset(self._handle)
			self._takeDone(requeue=False)
			for header in self._headers:
				_winmm.waveInUnprepareHeader(self._handle, ctypes.byref(header), ctypes.sizeof(header))
			_winmm.waveInClose(self._handle)
			self._handle = wintypes.HANDLE()
		with self._lock:
			return b"".join(self._chunks)

	def discard(self) -> None:
		self.stop()
		with self._lock:
			self._chunks = []
