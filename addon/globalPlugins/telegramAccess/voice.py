# Telegram Access add-on
# Copyright (C) 2026 InfiArtt
# This file is covered by the GNU General Public License.

"""Playing voice messages in the window, with pause and moving back and on, through NVDA's own audio output.

The whole message is turned into sound first (libopus is fast: a minute takes well under a second), then fed in
pieces of 100 ms, so the position is always known and pausing is immediate. Faster speeds are made with Sonic
(sonic.py) from the whole message too; positions are always said in the message's own time.
"""

import threading
from collections.abc import Callable

import nvwave
from logHandler import log

from . import sonic, sounds

SAMPLE_RATE = 48000
CHANNELS = 2
_BYTES_PER_SECOND = SAMPLE_RATE * CHANNELS * 2
_CHUNK = _BYTES_PER_SECOND // 10


class VoicePlayer:
	"""Plays one recording. Calls onEnd on its own thread when it reaches the end by itself."""

	def __init__(self, pcm: bytes, volume: float, onEnd: Callable[[], None], speed: float = 1.0) -> None:
		self._original = pcm
		self._speed = 1.0
		self._pcm = pcm
		self._onEnd = onEnd
		self._volume = volume
		self._position = 0
		self._generation = 0
		self._paused = False
		self._lock = threading.Lock()
		self._player = nvwave.WavePlayer(
			channels=CHANNELS,
			samplesPerSec=SAMPLE_RATE,
			bitsPerSample=16,
			outputDevice=sounds.voiceDevice(),
			wantDucking=False,
			purpose=nvwave.AudioPurpose.SOUNDS,
		)
		self._player.setVolume(all=volume)
		self._applySpeed(speed)

	def _applySpeed(self, speed: float) -> None:
		if speed != 1 and not sonic.available():
			speed = 1.0
		try:
			self._pcm = sonic.changeSpeed(self._original, speed, SAMPLE_RATE, CHANNELS)
		except (OSError, MemoryError):
			log.debugWarning("Telegram Access: changing a voice message's speed", exc_info=True)
			speed, self._pcm = 1.0, self._original
		self._speed = speed

	@property
	def duration(self) -> float:
		return len(self._original) / _BYTES_PER_SECOND

	@property
	def position(self) -> float:
		"""Where it is, in the message's own seconds whatever the speed."""
		return min(self._position / _BYTES_PER_SECOND * self._speed, self.duration)

	@property
	def speed(self) -> float:
		return self._speed

	def setSpeed(self, speed: float) -> None:
		"""Play faster or slower from where it is, keeping it paused if it was."""
		if speed == self._speed:
			return
		position, wasPaused = self.position, self._paused
		with self._lock:
			self._generation += 1
			self._player.stop()
		self._applySpeed(speed)
		self.play(position)
		if wasPaused:
			self.togglePause()

	@property
	def paused(self) -> bool:
		return self._paused

	def play(self, fromSeconds: float = 0.0) -> None:
		"""Play from this point, stopping whatever was playing."""
		with self._lock:
			self._generation += 1
			generation = self._generation
			self._player.stop()
			start = int(max(0.0, min(fromSeconds, self.duration)) / self._speed * _BYTES_PER_SECOND)
			start = min(start, len(self._pcm))
			self._position = start - start % (CHANNELS * 2)
			self._paused = False
		threading.Thread(
			target=self._feed, args=(generation,), name="telegramAccess.voice", daemon=True
		).start()

	def _feed(self, generation: int) -> None:
		offset = self._position
		try:
			while offset < len(self._pcm):
				if generation != self._generation:
					return
				chunk = self._pcm[offset : offset + _CHUNK]
				end = offset + len(chunk)
				self._player.feed(chunk, onDone=lambda end=end: self._played(generation, end))
				offset = end
			self._player.idle()
		except Exception:  # noqa: BLE001 - the sound device went away; the message just stops
			log.debugWarning("Telegram Access: playing a voice message", exc_info=True)
			return
		if generation == self._generation:
			self._generation += 1
			self._onEnd()

	def _played(self, generation: int, end: int) -> None:
		if generation == self._generation:
			self._position = end

	def togglePause(self) -> bool:
		"""Pause or go on; whether it is paused now."""
		self._paused = not self._paused
		self._player.pause(self._paused)
		return self._paused

	def seek(self, seconds: float) -> None:
		"""Move back (negative) or on by this many seconds, keeping it paused if it was."""
		wasPaused = self._paused
		self.play(self.position + seconds)
		if wasPaused:
			self.togglePause()

	def setVolume(self, volume: float) -> None:
		self._volume = volume
		self._player.setVolume(all=volume)

	def stop(self) -> None:
		with self._lock:
			self._generation += 1
			self._paused = False
			self._player.stop()
		try:
			self._player.close()
		except Exception:  # noqa: BLE001 - closing an output that already went away
			log.debugWarning("Telegram Access: closing the voice player", exc_info=True)
