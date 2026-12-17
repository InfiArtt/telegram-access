# Telegram Access add-on
# Copyright (C) 2026 InfiArtt
# This file is covered by the GNU General Public License.

"""Volumes changed from the keyboard, as in WhatsApp Access: F6 chooses which one, F7 and F8 lower and raise it
at once."""

from collections.abc import Callable

import config
import ui
import wx
from logHandler import log

from . import sounds
from .configSpec import CONFIG_SECTION
from .localization import gettext as _

KINDS = ("effectsVolume", "notificationVolume", "voiceVolume", "callVolume")
STEP = 5
# Saving waits until the keys have rested, so holding F7 does not write the file at every step.
SAVE_DELAY_MS = 2000

_kind = KINDS[0]
"""The volume F7 and F8 change, kept while NVDA runs."""
_saveTimer: wx.CallLater | None = None


def _save() -> None:
	global _saveTimer
	_saveTimer = None
	# Only when NVDA would save on exit anyway: whoever turned that off saves their settings themselves.
	if not config.conf["general"]["saveConfigurationOnExit"]:
		return
	try:
		config.conf.save()
	except Exception as e:  # noqa: BLE001 - kept until NVDA exits
		log.debugWarning(f"Telegram Access: saving the volume: {e}")


def saveSoon() -> None:
	"""Keep a changed volume, so it is not lost if NVDA does not exit normally."""
	global _saveTimer
	if _saveTimer is not None:
		_saveTimer.Stop()
	_saveTimer = wx.CallLater(SAVE_DELAY_MS, _save)


def kindName(kind: str) -> str:
	return {
		# Translators: A volume chosen with F6: the add-on's sounds such as sent and recording.
		"effectsVolume": _("Sound effects"),
		# Translators: A volume chosen with F6: new message sounds and the ring.
		"notificationVolume": _("Notifications"),
		# Translators: A volume chosen with F6: voice messages played in the window.
		"voiceVolume": _("Voice messages"),
		# Translators: A volume chosen with F6: the other person in a call.
		"callVolume": _("In call"),
	}[kind]


def nextKind() -> None:
	"""F6: the next volume, said with its value."""
	global _kind
	_kind = KINDS[(KINDS.index(_kind) + 1) % len(KINDS)]
	value = config.conf[CONFIG_SECTION][_kind]
	# Translators: Said after F6 chooses a volume, such as "Voice messages volume, 80 percent".
	ui.message(_("{name} volume, {value} percent").format(name=kindName(_kind), value=value))


def change(step: int, setVoiceVolume: Callable[[float], None] | None) -> None:
	"""F7 and F8: lower or raise the chosen volume by STEP percent; it applies at once."""
	settings = config.conf[CONFIG_SECTION]
	value = max(0, min(100, int(settings[_kind]) + step))
	settings[_kind] = value
	saveSoon()
	# Translators: Said after F7 or F8 changes a volume, such as "75 percent".
	ui.message(_("{value} percent").format(value=value))
	if _kind == "effectsVolume":
		sounds.play(sounds.TICK)
	elif _kind == "notificationVolume":
		sounds.play(sounds.RECEIVED, notification=True)
	elif _kind == "callVolume":
		from . import callAudio

		callAudio.volume = value / 100
	elif setVoiceVolume is not None:
		setVoiceVolume(value / 100)


def handleKey(keyCode: int, modifiers: int, setVoiceVolume: Callable[[float], None] | None = None) -> bool:
	"""F6, F7 and F8 without modifiers. Returns whether the key was one of them."""
	if modifiers != wx.MOD_NONE:
		return False
	if keyCode == wx.WXK_F6:
		nextKind()
	elif keyCode == wx.WXK_F7:
		change(-STEP, setVoiceVolume)
	elif keyCode == wx.WXK_F8:
		change(STEP, setVoiceVolume)
	else:
		return False
	return True
