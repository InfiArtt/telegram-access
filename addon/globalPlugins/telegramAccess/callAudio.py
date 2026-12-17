# Telegram Access add-on
# Copyright (C) 2026 InfiArtt
# This file is covered by the GNU General Public License.

"""The other person in a call, played by the add-on so F7 and F8 can make it quieter or louder.

ntgcalls hands the sound over in pieces of 10 ms (MediaSource.EXTERNAL) instead of playing it itself; they go
through NVDA's own audio output to the chosen speaker, at the "In call" volume.
"""

import queue
import threading

import nvwave
from logHandler import log

from . import sounds

SAMPLE_RATE = 48000
CHANNELS = 2
# Pieces kept waiting at most: more means the sound fell behind, and the oldest are dropped to catch up.
MAX_WAITING = 30

volume = 1.0
"""The "In call" volume, 0 to 1, changed by F7 and F8 while a call goes on."""


class CallOutput:
	"""Plays the pieces of sound written to it, on its own thread, until closed."""

	def __init__(self, deviceId: str) -> None:
		self._queue: queue.Queue[bytes | None] = queue.Queue()
		self._player = nvwave.WavePlayer(
			channels=CHANNELS,
			samplesPerSec=SAMPLE_RATE,
			bitsPerSample=16,
			outputDevice=deviceId or sounds.outputDevice(),
			wantDucking=False,
			purpose=nvwave.AudioPurpose.SOUNDS,
		)
		self._closed = False
		self._thread = threading.Thread(target=self._play, name="telegramAccess.callAudio", daemon=True)
		self._thread.start()

	def write(self, pcm: bytes) -> None:
		"""From ntgcalls' thread: one piece of 16-bit stereo sound at 48 kHz."""
		if self._closed:
			return
		if self._queue.qsize() > MAX_WAITING:
			try:
				self._queue.get_nowait()
			except queue.Empty:
				pass
		self._queue.put(pcm)

	def _play(self) -> None:
		try:
			while True:
				pcm = self._queue.get()
				if pcm is None:
					break
				self._player.feed(sounds.scaled(pcm, 2, volume) if volume < 1 else pcm)
		except Exception:  # noqa: BLE001 - the speaker went away; the call goes on without sound
			log.debugWarning("Telegram Access: playing a call", exc_info=True)
		finally:
			try:
				self._player.stop()
				self._player.close()
			except Exception:  # noqa: BLE001 - closing an output that already went away
				log.debugWarning("Telegram Access: closing a call's sound", exc_info=True)

	def close(self) -> None:
		if self._closed:
			return
		self._closed = True
		self._queue.put(None)
