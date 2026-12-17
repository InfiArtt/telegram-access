# Telegram Access add-on
# Copyright (C) 2026 InfiArtt
# This file is covered by the GNU General Public License.

"""Recording, listening to and sending voice messages, and playing received ones in the window.

Keys, as in WhatsApp Access: Ctrl+R records, and while recording stops and plays it back; Ctrl+Shift+R sends;
Ctrl+Shift+D pauses or resumes recording; Ctrl+D throws the recording away. On a voice message, Enter plays or
pauses, Left and Right Arrow move back and on by 5 seconds.
"""

import os
import tempfile
import threading
from typing import TYPE_CHECKING

import config
import ui
import wx
from logHandler import log

from . import dataFolder, messageText, ogg, opus, sounds
from .configSpec import CONFIG_SECTION, VOICE_SPEEDS
from .localization import gettext as _
from .recorder import Recorder, RecordingError
from .telegram import TelegramError
from .voice import VoicePlayer

if TYPE_CHECKING:
	from .chatWindow import ChatWindow

SEEK_SECONDS = 5
# The pause between one voice message and the next one playing by itself.
NEXT_DELAY_MS = 350
# Recordings shorter than this are taken as a key pressed by mistake, as Telegram's own apps do.
SHORTEST_SECONDS = 0.5


def _settings() -> config.AggregatedSection:
	return config.conf[CONFIG_SECTION]


def _volume() -> float:
	return _settings()["voiceVolume"] / 100


def _speed() -> float:
	return float(_settings()["voiceSpeed"])


def _unavailable() -> bool:
	"""Say so when libopus is missing; whether it is."""
	if opus.available():
		return False
	# Translators: Said when voice messages cannot be recorded or played because a part of the add-on is missing.
	ui.message(_("Voice messages need the add-on's Opus library, which is missing. Reinstall the add-on."))
	return True


class VoiceMessages:
	"""The voice message parts of one chat window."""

	def __init__(self, window: "ChatWindow") -> None:
		self.window = window
		self._recorder: Recorder | None = None
		self._recorded: bytes | None = None
		"""A finished recording not sent yet, as 16-bit sound at 48 kHz."""
		self._channels = 1
		self._preview: VoicePlayer | None = None
		self._player: VoicePlayer | None = None
		self._playing: tuple[int, int] | None = None
		"""(chat, message) of the voice message the player holds."""
		self._chained = False
		"""Whether the voice message playing was started by the one before it ending."""
		self._target: tuple[dict, dict | None, dict | None] | None = None
		"""The chat, thread and message replied to, when recording started: where the recording goes."""

	# Recording ------------------------------------------------------------------------------------------

	@property
	def hasRecording(self) -> bool:
		return self._recorder is not None or self._recorded is not None

	def record(self) -> None:
		"""Ctrl+R: start recording, or stop and play back what was recorded, or play it back again."""
		window = self.window
		if self._recorder is not None:
			self._stopRecording()
			self._listen()
			return
		if self._recorded is not None:
			self._listen()
			return
		if window.chat is None or not window.composeBox.IsShown() or _unavailable():
			return
		self.stopPlaying()
		settings = _settings()
		microphone = settings["microphone"]
		self._channels = 2 if settings["stereoVoice"] else 1
		recorder = Recorder(microphone, self._channels)
		try:
			recorder.start()
		except RecordingError as e:
			log.debugWarning(f"Telegram Access: opening the microphone: {e}")
			ui.message(
				# Translators: Said when the microphone could not be opened for a voice message.
				_("The microphone could not be opened. Check the microphone in the add-on's settings.")
			)
			return
		self._recorder = recorder
		self._target = (window.chat, window.thread, window._replyTo)
		sounds.play(sounds.RECORD_START)
		# Translators: Said when recording a voice message starts.
		ui.message(_("Recording. Ctrl+R stops and plays it back, Ctrl+Shift+R sends."))

	def _stopRecording(self) -> None:
		recorder, self._recorder = self._recorder, None
		if recorder is None:
			return
		pcm = recorder.stop()
		self._recorded = (self._recorded or b"") + pcm
		sounds.play(sounds.RECORD_STOP)

	def _listen(self) -> None:
		if not self._recorded:
			return
		if self._preview is not None:
			if self._preview.togglePause():
				# Translators: Said when playing back a recording is paused.
				ui.message(_("Paused"))
			return
		pcm = self._recorded if self._channels == 2 else _stereo(self._recorded)
		self._preview = VoicePlayer(pcm, _volume(), lambda: wx.CallAfter(self._previewEnded))
		self._preview.play()

	def _previewEnded(self) -> None:
		if self._preview is not None:
			self._preview.stop()
			self._preview = None

	def pauseRecording(self) -> None:
		"""Ctrl+Shift+D: pause or go on recording."""
		recorder = self._recorder
		if recorder is None:
			if self._recorded is not None:
				# Translators: Said when Ctrl+Shift+D is pressed after the recording was stopped.
				ui.message(_("The recording is stopped. Ctrl+Shift+R sends it, Ctrl+D throws it away."))
			return
		sounds.play(sounds.PAUSE)
		if recorder.paused:
			recorder.resume()
			# Translators: Said when recording a voice message goes on after a pause.
			ui.message(_("Recording"))
		else:
			recorder.pause()
			ui.message(
				# Translators: Said when recording a voice message is paused, with how long it is so far.
				_("Recording paused, {duration}").format(duration=messageText.duration(recorder.seconds))
			)

	def discard(self, quiet: bool = False) -> bool:
		"""Ctrl+D, or closing the chat: throw the recording away. Whether there was one."""
		if not self.hasRecording:
			return False
		if self._recorder is not None:
			self._recorder.discard()
			self._recorder = None
		self._recorded = None
		self._target = None
		self._previewEnded()
		if not quiet:
			sounds.play(sounds.DISCARD)
			# Translators: Said when a voice message recording was thrown away.
			ui.message(_("Voice message deleted"))
		return True

	def send(self) -> None:
		"""Ctrl+Shift+R: send the recording, stopping it first."""
		if self._recorder is not None:
			self._stopRecording()
		pcm, target, channels = self._recorded, self._target, self._channels
		if not pcm or target is None:
			return
		self._previewEnded()
		if len(pcm) / (channels * 2 * ogg.SAMPLE_RATE) < SHORTEST_SECONDS:
			# Translators: Said when a voice message is too short to send.
			ui.message(_("Too short to send. Hold on a little longer."))
			self.discard(quiet=True)
			return
		self._recorded = None
		self._target = None
		chat, thread, replyTo = target
		if replyTo is not None and self.window._replyTo is replyTo:
			self.window._cancelReplyOrEdit(quiet=True)
		kbps = _settings()["voiceKbps"]
		# Translators: Said while a voice message is being sent.
		ui.message(_("Sending voice message…"))
		threading.Thread(
			target=self._encodeAndSend,
			args=(pcm, channels, kbps, chat, thread, replyTo),
			name="telegramAccess.voiceEncode",
			daemon=True,
		).start()

	def _encodeAndSend(
		self, pcm: bytes, channels: int, kbps: int, chat: dict, thread: dict | None, replyTo: dict | None
	) -> None:
		try:
			data, seconds = opus.encodeOgg(pcm, channels, kbps)
			bars = ogg.waveform(pcm, channels)
			handle, path = tempfile.mkstemp(prefix="voice-", suffix=".ogg")
			with os.fdopen(handle, "wb") as stream:
				stream.write(data)
		except Exception as e:  # noqa: BLE001 - shown to the user; the recording is kept to try again
			log.error("Telegram Access: making a voice message", exc_info=True)
			wx.CallAfter(
				self._sendFailed, pcm, channels, (chat, thread, replyTo), TelegramError("unknown", str(e))
			)
			return
		wx.CallAfter(self._upload, path, seconds, bars, pcm, channels, chat, thread, replyTo)

	def _upload(
		self,
		path: str,
		seconds: float,
		bars: list[int],
		pcm: bytes,
		channels: int,
		chat: dict,
		thread: dict | None,
		replyTo: dict | None,
	) -> None:
		window = self.window

		def sent(message: dict) -> None:
			_remove(path)
			message["justSent"] = True
			sounds.play(sounds.SENT)
			if window and window.chat is chat and window.thread == thread:
				window._addMessage(message)
				window.messageList.SetSelection(len(window._messages) - 1)
			if thread is None:
				window.store.addMessage(message, True)
				window.refreshChatsSoon()

		def failed(error: TelegramError) -> None:
			_remove(path)
			self._sendFailed(pcm, channels, (chat, thread, replyTo), error)

		window.session.sendVoice(
			replyTo["chatId"] if replyTo else chat["id"],
			path,
			seconds,
			bars,
			replyTo["id"] if replyTo else None,
			thread,
			sent,
			failed,
		)

	def _sendFailed(self, pcm: bytes, channels: int, target: tuple, error: TelegramError) -> None:
		# Kept, so Ctrl+Shift+R can try again, unless a new recording was started meanwhile.
		if not self.hasRecording:
			self._recorded, self._channels, self._target = pcm, channels, target
		self.window._showError(error)
		# Translators: Said after a voice message could not be sent; it was kept.
		ui.message(_("The voice message was kept. Ctrl+Shift+R tries again."))

	# Playing received messages --------------------------------------------------------------------------

	def isPlaying(self, message: dict) -> bool:
		return self._player is not None and self._playing == (message["chatId"], message["id"])

	def play(self, message: dict, chained: bool = False) -> None:
		"""Enter on a voice message: play it, or pause and go on if it is the one playing."""
		self._chained = chained
		if self.isPlaying(message):
			if self._player.togglePause():
				ui.message(
					# Translators: Said when a voice message is paused, with where it stopped.
					_("Paused, {position}").format(position=messageText.duration(self._player.position))
				)
			return
		if _unavailable():
			return
		self.stopPlaying()
		key = (message["chatId"], message["id"])
		self._playing = key
		folder = os.path.join(dataFolder.downloadsPath(self.window.plugin.dataPath), "voice")

		def got(path: str) -> None:
			threading.Thread(
				target=self._decode, args=(key, path), name="telegramAccess.voiceDecode", daemon=True
			).start()

		def failed(error: TelegramError) -> None:
			if self._playing == key:
				self._playing = None
			self.window._showError(error)

		self.window.session.download(message["chatId"], message["id"], folder, got, failed)

	def _decode(self, key: tuple[int, int], path: str) -> None:
		try:
			with open(path, "rb") as stream:
				pcm = opus.decodeOgg(stream.read())
		except (OSError, ValueError, opus.OpusUnavailable):
			log.debugWarning("Telegram Access: reading a voice message", exc_info=True)
			# Translators: Said when a voice message could not be played in the window.
			wx.CallAfter(ui.message, _("This voice message could not be played. Alt+D saves it."))
			return
		wx.CallAfter(self._startPlaying, key, pcm)

	def _startPlaying(self, key: tuple[int, int], pcm: bytes) -> None:
		if self._playing != key or self._player is not None:
			return

		def ended() -> None:
			wx.CallAfter(self._playerEnded, key)

		self._player = VoicePlayer(pcm, _volume(), ended, _speed())
		self._player.play()

	def _playerEnded(self, key: tuple[int, int]) -> None:
		if self._playing != key:
			return
		self.stopPlaying()
		following = self._nextVoice(key)
		if following is None:
			if self._chained:
				sounds.play(sounds.VOICE_END)
			self._chained = False
			return
		# As WhatsApp does: the next voice message straight after plays too, and the list moves to it.
		self._chained = True
		sounds.play(sounds.VOICE_NEXT)
		window = self.window
		index = window._messages.index(following)
		window.messageList.SetSelection(index)
		ui.message(window.messageList.GetString(index))
		wx.CallLater(NEXT_DELAY_MS, lambda: window and self.play(following, chained=True))

	def _nextVoice(self, key: tuple[int, int]) -> dict | None:
		"""The voice message right after the one that ended, when the setting is on and it follows it."""
		if not _settings()["playNextVoice"]:
			return None
		messages = self.window._messages
		index = next((i for i, m in enumerate(messages) if (m["chatId"], m["id"]) == key), -1)
		if 0 <= index < len(messages) - 1 and messages[index + 1].get("kind") == "voice":
			return messages[index + 1]
		return None

	def seek(self, message: dict, step: int) -> bool:
		"""Left or Right Arrow on the playing voice message. Whether it was the one playing."""
		if not self.isPlaying(message):
			return False
		self._player.seek(step * SEEK_SECONDS)
		ui.message(messageText.duration(self._player.position))
		return True

	def setVolume(self, volume: float) -> None:
		"""F7 and F8 on the voice messages volume: the one playing follows at once."""
		for player in (self._player, self._preview):
			if player is not None:
				player.setVolume(volume)

	def nextSpeed(self) -> None:
		"""Ctrl+S: voice messages play at 1, 1.5, 2, 2.5 or 3 times, the one playing too. Kept for next time."""
		settings = _settings()
		current = settings["voiceSpeed"]
		index = VOICE_SPEEDS.index(current) if current in VOICE_SPEEDS else 0
		speed = VOICE_SPEEDS[(index + 1) % len(VOICE_SPEEDS)]
		settings["voiceSpeed"] = speed
		if self._player is not None:
			self._player.setSpeed(float(speed))
		# Translators: Said after Ctrl+S changed how fast voice messages play, such as "2x".
		ui.message(_("{speed}x").format(speed=speed))

	def stopPlaying(self) -> None:
		if self._player is not None:
			self._player.stop()
		self._player = None
		self._playing = None

	def close(self) -> None:
		"""The window closes: stop everything, and throw away a recording not sent."""
		self.stopPlaying()
		self.discard(quiet=True)


def _stereo(mono: bytes) -> bytes:
	"""Mono 16-bit sound as stereo, the same in both ears."""
	from array import array

	samples = array("h")
	samples.frombytes(mono)
	doubled = array("h", bytes(len(mono) * 2))
	doubled[0::2] = samples
	doubled[1::2] = samples
	return doubled.tobytes()


def _remove(path: str) -> None:
	try:
		os.remove(path)
	except OSError:
		log.debugWarning(f"Telegram Access: removing {path}", exc_info=True)
