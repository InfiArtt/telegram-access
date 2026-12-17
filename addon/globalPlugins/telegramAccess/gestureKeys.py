# Telegram Access add-on
# Copyright (C) 2026 InfiArtt
# This file is covered by the GNU General Public License.

"""The key the user has for one of the add-on's commands, to name it on buttons and in hints.

Users often move the add-on's global keys in NVDA's Input Gestures dialog, as they clash with other add-ons'
(WhatsApp Access has NVDA+Alt+A, H and M); a button saying the default key would then be wrong.
"""

from logHandler import log


def scriptKey(plugin: object, scriptName: str) -> str:
	"""Such as "NVDA+alt+i": the user's own key for the command when they set one, else its default; "" when it
	has none."""
	try:
		import inputCore

		pluginClass = type(plugin)

		def isPlugin(cls: object) -> bool:
			return cls is pluginClass or (
				getattr(cls, "__name__", None) == pluginClass.__name__
				and getattr(cls, "__module__", None) == pluginClass.__module__
			)

		added: list[str] = []
		removed: set[str] = set()
		for cls, gesture, script in inputCore.manager.userGestureMap.getScriptsForAllGestures():
			if not isPlugin(cls):
				continue
			if script == scriptName:
				added.append(gesture)
			elif script is None:
				removed.add(gesture)
		defaults = [
			gesture
			for gesture, function in getattr(plugin, "_gestureMap", {}).items()
			if getattr(function, "__name__", "") == f"script_{scriptName}" and gesture not in removed
		]
		for gesture in added + defaults:
			try:
				return inputCore.getDisplayTextForGestureIdentifier(gesture)[1]
			except LookupError:
				continue
	except Exception:  # noqa: BLE001 - only the key's name is missing from a label
		log.debugWarning("Telegram Access: finding a command's key", exc_info=True)
	return ""


def withKey(label: str, key: str) -> str:
	"""A button's label with its key after it, such as "Answer (NVDA+alt+i)"."""
	return f"{label} ({key})" if key else label
