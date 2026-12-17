# Telegram Access add-on
# Copyright (C) 2026 InfiArtt
# This file is covered by the GNU General Public License.

"""Calls as the user hears them: what NVDA says as a call rings, connects and ends, and a small window to answer,
mute and hang up, as in WhatsApp Access. From anywhere, NVDA+Alt+A answers or shows the call, NVDA+Alt+H declines or
ends it, and NVDA+Alt+M turns the microphone off or on: the same keys as WhatsApp Access's, shared through companion.
"""

import time
from typing import TYPE_CHECKING

import config
import ui
import wx

from . import callEngine, gestureKeys, messageText, recorder, sounds, volumes
from .configSpec import CONFIG_SECTION
from .localization import gettext as _

if TYPE_CHECKING:
	from . import GlobalPlugin


def devices() -> tuple[str, str]:
	"""The microphone's name and the speaker's Windows id chosen in the settings; empty for Windows' own."""
	settings = config.conf[CONFIG_SECTION]
	return settings["microphone"], settings["speaker"]


def callStatus(call: dict, connectedAt: float | None) -> str:
	"""One line about the call: who, and where it stands, with its length once connected."""
	if call.get("ended"):
		# Translators: The state of a call that has ended.
		state = _("ended")
	elif call.get("connected") and connectedAt:
		state = messageText.duration(time.monotonic() - connectedAt)
	elif call.get("incoming"):
		# Translators: The state of a call someone is making to the user, before it connects.
		state = _("ringing") if call.get("ringing") else _("connecting…")
	elif call.get("ringing"):
		# Translators: The state of the user's call once the other person's phone rings.
		state = _("ringing")
	else:
		# Translators: The state of a call the user is making, before the other person's phone rings.
		state = _("calling…")
	# Translators: One line about a call: who it is with, and where it stands, such as "Budi, voice call, ringing".
	return _("{name}, voice call, {state}").format(name=call.get("name", ""), state=state)


def endedText(call: dict, connectedAt: float | None) -> str:
	"""What to say when a call ends, by why it ended."""
	name = call.get("name", "")
	reason = call.get("reason", "")
	if connectedAt and reason in ("hangup", "failed"):
		duration = messageText.duration(time.monotonic() - connectedAt)
		if reason == "failed":
			# Translators: Said when a call was cut off, such as by the internet, with how long it lasted.
			return _("Call cut off, {duration}. Check the internet connection.").format(duration=duration)
		# Translators: Said when a call ends, with how long it lasted.
		return _("Call ended, {duration}").format(duration=duration)
	if reason == "declined":
		# Translators: Said after the user declined a call, or when the person called declined it.
		return _("Declined") if call.get("incoming") else _("{name} declined the call").format(name=name)
	if reason == "busy":
		# Translators: Said when the person called is in another call.
		return _("{name} is busy").format(name=name)
	if reason == "missed":
		# Translators: Said when a call to the user stopped ringing before it was answered.
		return _("Missed call from {name}").format(name=name) if call.get("incoming") else _("No answer")
	if reason == "noAnswer":
		# Translators: Said when the person called did not answer.
		return _("No answer")
	if reason == "failed":
		# Translators: Said when a call could not connect.
		return _("The call could not connect. Check the internet connection.")
	if reason == "elsewhere":
		# Translators: Said when the user answered the call on another device.
		return _("Answered on another device")
	if reason == "error":
		# The error itself says why.
		return ""
	# Translators: Said when a call ends before it connected.
	return _("Call ended")


def quickReplies() -> list[str]:
	"""The answers Telegram's apps offer when declining a call."""
	return [
		# Translators: A quick answer sent when declining a call.
		_("Can't talk now. What's up?"),
		# Translators: A quick answer sent when declining a call.
		_("I'll call you right back."),
		# Translators: A quick answer sent when declining a call.
		_("I'll call you later."),
		# Translators: A quick answer sent when declining a call.
		_("Can't talk now. Call me later?"),
	]


class CallWindow(wx.Dialog):
	"""Answer or decline a call, then mute and hang up. Escape only hides it; the call goes on."""

	def __init__(self, parent: wx.Window, calls: "CallAnnouncer") -> None:
		# Translators: The title of the call window.
		super().__init__(parent, title=_("Telegram call"))
		self.calls = calls
		self.call: dict | None = None
		self.connectedAt: float | None = None
		sizer = wx.BoxSizer(wx.VERTICAL)
		# Translators: The label of the box in the call window that says who is calling and how it goes.
		sizer.Add(wx.StaticText(self, label=_("Call:")), 0, wx.LEFT | wx.RIGHT | wx.TOP, 8)
		# Multiline: wx leaves a one-line read-only box out of Tab's order.
		self.statusBox = wx.TextCtrl(
			self, style=wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_NO_VSCROLL, size=(420, 44)
		)
		sizer.Add(self.statusBox, 0, wx.EXPAND | wx.ALL, 8)
		buttons = wx.BoxSizer(wx.HORIZONTAL)
		self.answerButton = wx.Button(self, label="")
		self.answerButton.Bind(wx.EVT_BUTTON, lambda evt: self.calls.answer())
		self.declineButton = wx.Button(self, label="")
		self.declineButton.Bind(wx.EVT_BUTTON, lambda evt: self.calls.hangUp())
		# Translators: A button that declines a ringing call and sends the caller a short message.
		self.messageButton = wx.Button(self, label=_("Decline with a &message…"))
		self.messageButton.Bind(wx.EVT_BUTTON, lambda evt: self._declineWithMessage())
		self.muteButton = wx.Button(self, label="")
		self.muteButton.Bind(wx.EVT_BUTTON, lambda evt: self.calls.toggleMute())
		# Translators: A button in a call: says the four emoji of the call's encryption key.
		self.keyButton = wx.Button(self, label=_("Encryption &key (Ctrl+K)"))
		self.keyButton.Bind(wx.EVT_BUTTON, lambda evt: self.calls.sayKey())
		# Translators: A button in a call: choose the microphone and the speaker or headphones.
		self.devicesButton = wx.Button(self, label=_("Microphone and &speaker…"))
		self.devicesButton.Bind(wx.EVT_BUTTON, lambda evt: self._showDevices())
		self.endButton = wx.Button(self, label="")
		self.endButton.Bind(wx.EVT_BUTTON, lambda evt: self.calls.hangUp())
		for button in (
			self.answerButton,
			self.declineButton,
			self.messageButton,
			self.muteButton,
			self.keyButton,
			self.devicesButton,
			self.endButton,
		):
			buttons.Add(button, 0, wx.RIGHT, 6)
		sizer.Add(buttons, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)
		self.SetSizerAndFit(sizer)
		self.CentreOnScreen()
		self.Bind(wx.EVT_CHAR_HOOK, self._onKey)
		self.Bind(wx.EVT_CLOSE, self._onClose)
		# The call's time each second. Not a wx.Timer owned by this window: one firing after the window was
		# destroyed, as on reloading plugins, crashes NVDA. A CallLater checks the window is still there.
		self.timer = wx.CallLater(1000, self._tick)

	def update(self, call: dict, connectedAt: float | None) -> None:
		self.call = call
		self.connectedAt = connectedAt
		# The title names the caller, so NVDA says who it is as the window comes forward.
		self.SetTitle(
			# Translators: The title of the call window: who the call is with.
			_("Telegram call: {name}").format(name=call.get("name", ""))
		)
		self._refresh()
		self._updateButtons()

	def _tick(self) -> None:
		if not self:
			return
		self._refresh()
		self.timer = wx.CallLater(1000, self._tick)

	def _refresh(self) -> None:
		if self.call:
			text = callStatus(self.call, self.connectedAt)
			if self.statusBox.GetValue() != text:
				self.statusBox.SetValue(text)

	def _updateButtons(self) -> None:
		focused = wx.Window.FindFocus()
		if focused is not None and focused.GetTopLevelParent() is not self:
			focused = None
		call = self.call or {}
		ringingIn = bool(call.get("incoming") and call.get("ringing"))
		active = not call.get("ended") and not ringingIn
		connected = active and bool(call.get("connected"))
		# The keys the user has for these from anywhere, which they may have moved in Input Gestures.
		plugin = self.calls.plugin
		answerKey = gestureKeys.scriptKey(plugin, "answerCall")
		hangUpKey = gestureKeys.scriptKey(plugin, "hangUpCall")
		# Translators: A button that answers a call; the key that does it from anywhere follows it.
		self.answerButton.SetLabel(gestureKeys.withKey(_("&Answer"), answerKey))
		# Translators: A button that declines a ringing call; the key that does it from anywhere follows it.
		self.declineButton.SetLabel(gestureKeys.withKey(_("&Decline"), hangUpKey))
		# Translators: A button that ends the call; the key that does it from anywhere follows it.
		self.endButton.SetLabel(gestureKeys.withKey(_("&End call"), hangUpKey))
		self.muteButton.SetLabel(
			# Translators: A button that turns the microphone back on during a call.
			_("Microphone &on (Ctrl+M)")
			if call.get("muted")
			# Translators: A button that turns the microphone off during a call.
			else _("&Mute (Ctrl+M)")
		)
		for button, show in (
			(self.answerButton, ringingIn),
			(self.declineButton, ringingIn),
			(self.messageButton, ringingIn),
			(self.muteButton, connected),
			(self.keyButton, connected and bool(call.get("emojis"))),
			(self.devicesButton, active),
			(self.endButton, active),
		):
			button.Show(show)
		self.Layout()
		self.Fit()
		if focused is not None and not focused.IsShown():
			# The button that had focus went away, as Answer once answered: focus moves to what is there now.
			self.focusAction()

	def focusAction(self) -> None:
		"""Focus what the user most likely wants now: Answer while ringing, End during a call."""
		for button in (self.answerButton, self.endButton):
			if button.IsShown():
				button.SetFocus()
				return
		self.statusBox.SetFocus()

	def _declineWithMessage(self) -> None:
		"""Telegram's quick answers to a call, or one the user writes."""
		menu = wx.Menu()
		for text in quickReplies():
			item = menu.Append(wx.ID_ANY, text)
			self.Bind(wx.EVT_MENU, lambda evt, text=text: self.calls.declineWithMessage(text), item)
		# Translators: The last item of the quick answers to a call: the user writes their own.
		own = menu.Append(wx.ID_ANY, _("&Write your own…"))
		self.Bind(wx.EVT_MENU, lambda evt: self._writeOwn(), own)
		self.messageButton.PopupMenu(menu)
		menu.Destroy()

	def _writeOwn(self) -> None:
		with wx.TextEntryDialog(
			self,
			# Translators: The label of the box with the message sent when declining a call.
			_("Message to send:"),
			# Translators: The title of the window that writes a message when declining a call.
			_("Decline with a message"),
		) as dialog:
			if dialog.ShowModal() == wx.ID_OK and dialog.GetValue().strip():
				self.calls.declineWithMessage(dialog.GetValue().strip())

	def _showDevices(self) -> None:
		dialog = CallDevicesDialog(self, self.calls)
		try:
			dialog.ShowModal()
		finally:
			dialog.Destroy()

	def _onKey(self, evt: wx.KeyEvent) -> None:
		key, modifiers = evt.GetKeyCode(), evt.GetModifiers()
		if volumes.handleKey(key, modifiers):
			return
		if key == wx.WXK_ESCAPE and not evt.HasAnyModifiers():
			# Hiding the window leaves the call going; NVDA+Alt+A brings it back.
			self.Hide()
			return
		if modifiers == wx.MOD_CONTROL and key == ord("M"):
			self.calls.toggleMute()
			return
		if modifiers == wx.MOD_CONTROL and key == ord("K"):
			self.calls.sayKey()
			return
		if modifiers == wx.MOD_CONTROL and key == ord("I"):
			self._refresh()
			ui.message(self.statusBox.GetValue())
			return
		evt.Skip()

	def _onClose(self, evt: wx.CloseEvent) -> None:
		self.timer.Stop()
		self.calls.windowClosed()
		self.Destroy()


class CallDevicesDialog(wx.Dialog):
	"""Choose the microphone and the speaker; each change takes effect at once, during the call too."""

	def __init__(self, parent: wx.Window, calls: "CallAnnouncer") -> None:
		# Translators: The title of the dialog that chooses the microphone and speaker.
		super().__init__(parent, title=_("Microphone and speaker"))
		self.calls = calls
		settings = config.conf[CONFIG_SECTION]
		# Translators: The first choice in the lists of microphones and speakers: the one Windows uses.
		default = _("Windows default")
		self.microphones = [("", default)] + [(name, name) for name, channels in recorder.microphones()]
		self.speakers = [("", default)] + sounds.speakers()
		for items, key in ((self.microphones, "microphone"), (self.speakers, "speaker")):
			if settings[key] and settings[key] not in [value for value, label in items]:
				items.append((settings[key], settings[key]))
		sizer = wx.BoxSizer(wx.VERTICAL)
		# Translators: The label of the list of microphones in the call's device dialog.
		sizer.Add(wx.StaticText(self, label=_("&Microphone:")), 0, wx.LEFT | wx.RIGHT | wx.TOP, 8)
		self.microphoneChoice = wx.Choice(self, choices=[label for value, label in self.microphones])
		sizer.Add(self.microphoneChoice, 0, wx.EXPAND | wx.ALL, 8)
		# Translators: The label of the list of speakers in the call's device dialog.
		sizer.Add(wx.StaticText(self, label=_("&Speaker:")), 0, wx.LEFT | wx.RIGHT, 8)
		self.speakerChoice = wx.Choice(self, choices=[label for value, label in self.speakers])
		sizer.Add(self.speakerChoice, 0, wx.EXPAND | wx.ALL, 8)
		self.microphoneChoice.SetSelection([v for v, label in self.microphones].index(settings["microphone"]))
		self.speakerChoice.SetSelection([v for v, label in self.speakers].index(settings["speaker"]))
		self.microphoneChoice.Bind(wx.EVT_CHOICE, lambda evt: self._apply())
		self.speakerChoice.Bind(wx.EVT_CHOICE, lambda evt: self._apply())
		# Translators: Closes the microphone and speaker dialog.
		closeButton = wx.Button(self, wx.ID_CLOSE, label=_("Close"))
		closeButton.Bind(wx.EVT_BUTTON, lambda evt: self.EndModal(wx.ID_CLOSE))
		self.SetEscapeId(wx.ID_CLOSE)
		sizer.Add(closeButton, 0, wx.ALIGN_RIGHT | wx.ALL, 8)
		self.SetSizerAndFit(sizer)
		self.CentreOnParent()
		self.microphoneChoice.SetFocus()

	def _apply(self) -> None:
		settings = config.conf[CONFIG_SECTION]
		settings["microphone"] = self.microphones[self.microphoneChoice.GetSelection()][0]
		settings["speaker"] = self.speakers[self.speakerChoice.GetSelection()][0]
		self.calls.devicesChanged()


class CallAnnouncer:
	"""Follows the call as the call engine reports it, says what changed, and keeps the call window."""

	def __init__(self, plugin: "GlobalPlugin") -> None:
		self.plugin = plugin
		self.window: CallWindow | None = None
		self.call: dict | None = None
		self.connectedAt: float | None = None
		self._session = None
		"""The account the call is on, which need not be the one the window shows."""

	@property
	def session(self):
		if self.active and self._session is not None:
			return self._session
		return self.plugin.session

	@property
	def active(self) -> bool:
		return bool(self.call and not self.call.get("ended"))

	@property
	def inCall(self) -> bool:
		return bool(self.active and self.call.get("connected"))

	def _failed(self, error) -> None:
		sounds.stopRing()
		ui.message(messageText.errorText(error.code, error.detail))

	# What the user does ---------------------------------------------------------------------------------

	def startCall(self, chat: dict) -> None:
		"""Call the person of a chat."""
		if not callEngine.available():
			# Translators: Said when calls cannot work in this NVDA, which is older or 32-bit.
			ui.message(_("Calls need NVDA 2026.1 or later, 64-bit."))
			return
		if chat.get("kind") != "user":
			# Translators: Said when the user tries to call a group, channel, bot or Saved Messages.
			ui.message(_("Only people can be called."))
			return
		if self.active:
			ui.message(messageText.errorText("inCall"))
			self.showWindow(focus=True)
			return
		self.session.startCall(chat["id"], chat.get("title", ""), devices(), None, self._failed)

	def answer(self) -> None:
		if self.call and self.call.get("incoming") and self.call.get("ringing"):
			sounds.stopRing()
			self.session.acceptCall(devices(), None, self._failed)

	def hangUp(self) -> bool:
		"""Decline the call that rings, or end the call; False when there is none."""
		if not self.active:
			return False
		self.session.hangUpCall(None, self._failed)
		return True

	def declineWithMessage(self, text: str) -> None:
		"""Decline the call that rings and write to the caller, as Telegram's apps do."""
		call = self.call
		if not call or not call.get("incoming") or not call.get("ringing") or call.get("ended"):
			return
		self.hangUp()

		def sent(message: dict) -> None:
			sounds.play(sounds.SENT)
			# Translators: Said after the message was sent to the person whose call was declined.
			ui.message(_("Message sent"))

		self.session.sendText(call["userId"], text, None, None, sent, self._failed)

	def _telegramInFront(self) -> bool:
		"""Whether the user is in the Telegram window, or one of its dialogs, right now."""
		window = self.plugin.window
		active = wx.GetActiveWindow()
		while window and active is not None:
			if active is window:
				return True
			active = active.GetParent()
		return False

	def toggleMute(self) -> None:
		if not self.inCall:
			# Translators: Said when the user asks to mute the microphone but no call is going on.
			ui.message(_("Not in a call"))
			return
		target = not self.call.get("muted")

		def done(muted: bool) -> None:
			sounds.play(sounds.MIC_OFF if muted else sounds.MIC_ON)
			ui.message(
				# Translators: Said when the user's microphone is off during a call.
				_("Microphone off")
				if muted
				# Translators: Said when the user's microphone is on again during a call.
				else _("Microphone on")
			)

		self.session.muteCall(target, done, self._failed)

	def sayKey(self) -> None:
		emojis = (self.call or {}).get("emojis", "")
		if not self.inCall or not emojis:
			return
		ui.message(
			# Translators: Said for a call's encryption key: four emoji, the same on both sides when it is secure.
			_("Encryption key: {emojis}. The same four emoji on both sides mean the call is secure.").format(
				emojis=emojis
			)
		)

	def devicesChanged(self) -> None:
		if self.active:
			self.session.callDevices(devices(), None, self._failed)

	def answerOrShow(self) -> bool:
		"""NVDA+Alt+A: answer a ringing call, or bring back the window of the call."""
		if not self.active:
			return False
		self.showWindow(focus=True)
		if self.call.get("incoming") and self.call.get("ringing"):
			self.answer()
		return True

	# What the call engine says --------------------------------------------------------------------------

	def onCall(self, call: dict, session=None) -> None:
		before = self.call or {}
		if session is not None and session is not self._session and before and not before.get("ended"):
			# A call on another account while one goes on: that caller hears busy, as for a second caller.
			if call.get("incoming") and call.get("ringing") and not call.get("ended"):
				session.hangUpCall(None, None)
			return
		# One call at a time: a call is new when none was going on.
		new = not before or bool(before.get("ended"))
		if not (call.get("incoming") and call.get("ringing")) or call.get("ended"):
			sounds.stopRing()
		if new and not call.get("ended"):
			self.connectedAt = None
			self._session = session
			if call.get("incoming"):
				sounds.startRing(config.conf[CONFIG_SECTION]["ringSound"])
				# Translators: Said when someone calls the user.
				message = _("Voice call from {name}").format(name=call.get("name", ""))
				answerKey = gestureKeys.scriptKey(self.plugin, "answerCall")
				hangUpKey = gestureKeys.scriptKey(self.plugin, "hangUpCall")
				if config.conf[CONFIG_SECTION]["hints"] and answerKey and hangUpKey:
					# Translators: A hint after an incoming call is announced: the keys that answer and decline.
					message += ". " + _("{answer} answers, {decline} declines").format(
						answer=answerKey, decline=hangUpKey
					)
				ui.message(message)
			else:
				# Translators: Said when the user's call starts.
				ui.message(_("Calling {name}…").format(name=call.get("name", "")))
			self.call = call
			# A ringing call does not take the user away from another program; in the Telegram window it
			# comes forward with the caller, Answer, Decline and Decline with a message, as in Telegram's apps.
			self.showWindow(focus=not call.get("incoming") or self._telegramInFront())
		if not call.get("incoming") and call.get("ringing") and not before.get("ringing") and not new:
			# Translators: Said when the other person's phone starts ringing.
			ui.message(_("Ringing"))
		if call.get("connected") and not before.get("connected"):
			self.connectedAt = time.monotonic()
			sounds.play(sounds.SENT)
			# Translators: Said when a call connects.
			ui.message(_("Connected"))
		if call.get("ended") and not before.get("ended"):
			sounds.play(sounds.DISCARD)
			text = endedText(call, self.connectedAt)
			if text:
				ui.message(text)
			self.connectedAt = None
			wx.CallLater(2500, self._closeIfEnded)
		self.call = call
		if self.window:
			self.window.update(call, self.connectedAt)
		self.updateChatWindow()

	def updateChatWindow(self) -> None:
		"""The call bar in the Telegram window follows the call."""
		window = self.plugin.window
		if window:
			window.onCallChanged(self.call if self.active else None, self.connectedAt)

	def connectionGone(self) -> None:
		"""Telegram is gone, as on logging out: no call can go on, so it is forgotten here."""
		sounds.stopRing()
		self.call = None
		if self.window:
			self.window.Close()
		self.updateChatWindow()

	# The window -----------------------------------------------------------------------------------------

	def showWindow(self, focus: bool) -> None:
		import gui

		if self.window is None:
			self.window = CallWindow(gui.mainFrame, self)
		if self.call:
			self.window.update(self.call, self.connectedAt)
		if not focus:
			if not self.window.IsShown():
				self.window.ShowWithoutActivating()
			return
		gui.mainFrame.prePopup()
		self.window.Show()
		self.window.Raise()
		gui.mainFrame.postPopup()
		self.window.focusAction()

	def windowClosed(self) -> None:
		self.window = None

	def _closeIfEnded(self) -> None:
		if self.window and (self.call is None or self.call.get("ended")):
			self.window.Close()

	def terminate(self) -> None:
		"""NVDA exits or the plugins reload: the call is ended, not left running without a window."""
		# The call itself is ended by the session as it stops.
		sounds.stopRing()
		if self.window:
			self.window.Destroy()
			self.window = None
