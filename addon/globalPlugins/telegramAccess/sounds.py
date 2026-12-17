# Telegram Access add-on
# Copyright (C) 2026 InfiArtt
# This file is covered by the GNU General Public License.

"""The add-on's short sounds, so the user hears what happened without waiting for speech.

They are the same sounds as WhatsApp Access, so someone using both hears the same thing for the same event.
"""

import array
import os
import sys
import threading
import time
import wave

import config
import nvwave
from logHandler import log

from . import dataFolder
from .configSpec import CONFIG_SECTION

SOUNDS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "sounds")

SENT = "sent"
RECEIVED = "received"
GROUP_RECEIVED = "notifyKalimba"
CHAT_OPEN = "chatOpen"
CHAT_CLOSE = "chatClose"
OPEN_CHAT_MESSAGE = "openChatMessage"
DISCARD = "discard"
RECORD_START = "recordStart"
RECORD_STOP = "recordStop"
PAUSE = "pause"
TICK = "tick"
VOICE_NEXT = "voiceNext"
VOICE_END = "voiceEnd"
RING = "ring"
MIC_ON = "micOn"
MIC_OFF = "micOff"
# How long the ring lasts at most, and the pause between rings, as in WhatsApp Access.
RING_GAP_SECONDS = 1.0
RING_LIMIT_SECONDS = 75.0
# The sounds offered for new messages, as in WhatsApp Access.
MESSAGE_SOUNDS = ("received", "notifyBell", "notifyKalimba", "notifyFlute")

# Which volume setting a sound follows: new messages, or everything else.
NOTIFICATION = "notificationVolume"
EFFECTS = "effectsVolume"
NOTIFICATION_SOUNDS = {*MESSAGE_SOUNDS, OPEN_CHAT_MESSAGE}


def ownSoundsFolder() -> str:
	"""The user's own sounds: a WAV file here named as one of the add-on's, such as sent.wav, plays instead."""
	base = dataFolder.addonDataPath()
	return os.path.join(base, "mySounds") if base else ""


def soundPath(name: str) -> str:
	"""Where a sound is: a WAV file's own path, the user's own sound of that name, or the add-on's."""
	if os.path.isabs(name):
		return name
	folder = ownSoundsFolder()
	own = os.path.join(folder, f"{name}.wav") if folder else ""
	if own and os.path.isfile(own):
		return own
	return os.path.join(SOUNDS_DIR, f"{name}.wav")


def outputDevice() -> str:
	"""NVDA's own audio device, which the add-on's sounds use too."""
	return config.conf["audio"]["outputDevice"]


def voiceDevice() -> str:
	"""The device chosen for voice messages, or NVDA's."""
	return config.conf[CONFIG_SECTION]["speaker"] or outputDevice()


def speakers() -> list[tuple[str, str]]:
	"""Windows' speakers and headphones, as (id, name); empty when this NVDA cannot list them."""
	try:
		from utils import mmdevice

		return [(device.id, device.friendlyName) for device in mmdevice.getOutputDevices()]
	except Exception:  # noqa: BLE001 - older NVDA versions; the choice then offers NVDA's device only
		log.debugWarning("Telegram Access: listing speakers", exc_info=True)
		return []


_preview: "nvwave.WavePlayer | None" = None


def scaled(frames: bytes, sampleWidth: int, volume: float) -> bytes:
	"""16-bit PCM made quieter; other sample widths are left as they are."""
	if volume >= 1 or sampleWidth != 2:
		return frames
	samples = array.array("h")
	samples.frombytes(frames)
	if sys.byteorder != "little":
		samples.byteswap()
	samples = array.array("h", (int(s * volume) for s in samples))
	if sys.byteorder != "little":
		samples.byteswap()
	return samples.tobytes()


def play(name: str, notification: bool = False) -> None:
	"""Play one of the add-on's sounds by name, or a WAV file by its path, at the volume of its kind, unless
	sounds are off. "none" plays nothing."""
	settings = config.conf[CONFIG_SECTION]
	if not settings["sounds"] or name == "none":
		return
	path = soundPath(name)
	if not os.path.isfile(path):
		log.debugWarning(f"Telegram Access: missing sound {path}")
		return
	kind = NOTIFICATION if notification or name in NOTIFICATION_SOUNDS else EFFECTS
	volume = int(settings[kind]) / 100
	if volume <= 0:
		return
	threading.Thread(target=_play, args=(path, volume), name="telegramAccess.sound", daemon=True).start()


def preview(name: str) -> None:
	"""Play a sound once to hear it in the settings, stopping the one heard before."""
	stopPreview()
	path = soundPath(name)
	if name == "none" or not os.path.isfile(path):
		return
	volume = int(config.conf[CONFIG_SECTION][NOTIFICATION]) / 100
	threading.Thread(
		target=_play, args=(path, volume, True), name="telegramAccess.preview", daemon=True
	).start()


def stopPreview() -> None:
	global _preview
	player, _preview = _preview, None
	if player is not None:
		try:
			player.stop()
		except Exception:  # noqa: BLE001 - it may have just finished
			log.debugWarning("Telegram Access: stopping a sound", exc_info=True)


_ringStop = threading.Event()
_ringPlayer: "nvwave.WavePlayer | None" = None
_ringLock = threading.Lock()


def startRing(name: str) -> None:
	"""Ring with this sound (an add-on sound or a WAV file's path) until stopRing; "none" is silent."""
	stopRing()
	if name == "none" or not config.conf[CONFIG_SECTION]["sounds"]:
		return
	path = soundPath(name or RING)
	if not os.path.isfile(path):
		path = soundPath(RING)
	stop = threading.Event()
	global _ringStop
	_ringStop = stop
	threading.Thread(target=_ring, args=(path, stop), name="telegramAccess.ring", daemon=True).start()


def _ring(path: str, stop: threading.Event) -> None:
	deadline = time.monotonic() + RING_LIMIT_SECONDS
	while not stop.is_set() and time.monotonic() < deadline:
		volume = int(config.conf[CONFIG_SECTION][NOTIFICATION]) / 100
		if volume > 0:
			_play(path, volume, stop=stop)
		stop.wait(RING_GAP_SECONDS)


def stopRing() -> None:
	"""Stop the ring at once, in the middle of the sound too."""
	_ringStop.set()
	with _ringLock:
		player = _ringPlayer
	if player is not None:
		try:
			player.stop()
		except Exception:  # noqa: BLE001 - it may have just finished
			log.debugWarning("Telegram Access: stopping the ring", exc_info=True)


def _play(path: str, volume: float, isPreview: bool = False, stop: threading.Event | None = None) -> None:
	"""Play a WAV file to its end. With stop, it is the ring, which stopRing can cut short: stop is checked
	under the lock just before the player is kept, so a ring stopped while loading never plays."""
	global _preview, _ringPlayer
	try:
		with wave.open(path, "rb") as source:
			channels, width, rate = source.getnchannels(), source.getsampwidth(), source.getframerate()
			frames = scaled(source.readframes(source.getnframes()), width, volume)
		player = nvwave.WavePlayer(
			channels=channels,
			samplesPerSec=rate,
			bitsPerSample=width * 8,
			outputDevice=outputDevice(),
			wantDucking=False,
			purpose=nvwave.AudioPurpose.SOUNDS,
		)
		if isPreview:
			_preview = player
		if stop is not None:
			with _ringLock:
				if stop.is_set():
					return
				_ringPlayer = player
		try:
			player.feed(frames)
			player.idle()
		finally:
			if stop is not None:
				with _ringLock:
					if _ringPlayer is player:
						_ringPlayer = None
	except Exception:  # noqa: BLE001 - a sound that cannot play must never break anything else
		log.debugWarning(f"Telegram Access: could not play {path}", exc_info=True)
