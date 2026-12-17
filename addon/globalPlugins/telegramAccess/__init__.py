# Telegram Access add-on
# Copyright (C) 2026 InfiArtt
# This file is covered by the GNU General Public License.

"""Telegram in a simple window made for NVDA, laid out as WhatsApp Access, with Telegram's own features.

It talks to Telegram directly through Telegram's client API, with no browser and no Telegram app running. It is
a different window onto the user's own account, not a bot: it sends only what the user writes, when the user
chooses to send it.
"""

import config
import globalPluginHandler
import globalVars
import gui
import languageHandler
import ui
import wx
from gui.settingsDialogs import NVDASettingsDialog
from logHandler import log
from scriptHandler import script

from . import apiKeys, companion, dataFolder, localization, messageText, sounds
from .chats import ChatStore
from .configSpec import CONFIG_SECTION, CONFIG_SPEC
from .localization import gettext as _
from .settingsPanel import TelegramSettingsPanel

# Translators: The name of the category of this add-on's commands in the Input Gestures dialog.
SCRCAT_TELEGRAM = _("Telegram Access")
# Connecting with NVDA waits a little, so NVDA's own start is not slowed down.
AUTO_START_DELAY_MS = 4000
# A connection that failed, such as before the internet is up after the computer starts, is tried again.
RETRY_MS = 60000
RETRIES = 5


def _ensureConfigSection() -> None:
	if CONFIG_SECTION not in config.conf.spec:
		config.conf.spec[CONFIG_SECTION] = CONFIG_SPEC
		return
	sectionSpec = config.conf.spec[CONFIG_SECTION]
	for key, spec in CONFIG_SPEC.items():
		if sectionSpec.get(key) != spec:
			sectionSpec[key] = spec


def _disabledOnSecureScreens(
	pluginClass: type[globalPluginHandler.GlobalPlugin],
) -> type[globalPluginHandler.GlobalPlugin]:
	"""On the sign-in screen and other secure screens the add-on does nothing: Telegram is not the user's to
	open on a shared screen."""
	if globalVars.appArgs.secure:
		return globalPluginHandler.GlobalPlugin
	return pluginClass


if not globalVars.appArgs.secure:
	_ensureConfigSection()
	localization.setLanguage(config.conf[CONFIG_SECTION]["interfaceLanguage"], languageHandler.getLanguage())


class Account:
	"""One Telegram account: its login and files, its connection and its chats.

	Every account stays connected, so new messages and calls arrive on all of them; the window shows one,
	the active one.
	"""

	def __init__(self, plugin: "GlobalPlugin", dataPath: str) -> None:
		from .telegram import TelegramSession

		self.dataPath = dataPath
		self.store = ChatStore()
		self.session = TelegramSession(
			wx.CallAfter, lambda kind, data: plugin._onEvent(self, kind, data), self._saveSession
		)
		from .callAudio import CallOutput

		# The add-on plays the other person in a call itself, so F7 and F8 change how loud.
		self.session.calls.makeOutput = CallOutput
		self.connected = False
		self.connecting = False
		self.chatsLoaded = False
		self.retries = 0

	@property
	def name(self) -> str:
		me = self.session.me
		return me.get("name") or me.get("phone") or ""

	@property
	def hasLogin(self) -> bool:
		return bool(dataFolder.readSession(self.dataPath))

	def _saveSession(self, session: str) -> None:
		try:
			dataFolder.writeSession(self.dataPath, session)
		except OSError:
			log.exception("Telegram Access: saving the login")


@_disabledOnSecureScreens
class GlobalPlugin(globalPluginHandler.GlobalPlugin):
	def __init__(self) -> None:
		super().__init__()
		_ensureConfigSection()
		from . import callAudio

		callAudio.volume = int(config.conf[CONFIG_SECTION]["callVolume"]) / 100
		self.rootPath = dataFolder.addonDataPath()
		self.accounts = [Account(self, self.rootPath)]
		self.accounts += [Account(self, path) for path in dataFolder.extraAccounts(self.rootPath)]
		self.account = self.accounts[0]
		"""The account the window shows."""
		from .callWindow import CallAnnouncer

		self.calls = CallAnnouncer(self)
		# With WhatsApp Access: the same call keys for both, and NVDA+Control+Tab between the two windows.
		self.infiArttCompanion = companion.Companion(
			addonName="telegramAccess",
			hasCall=lambda: self.calls.active,
			answerOrShowCall=self.calls.answerOrShow,
			hangUpCall=self.calls.hangUp,
			toggleCallMute=self.calls.toggleMute,
			windowInFront=self._windowInFront,
			showWindow=lambda: self.script_openTelegram(None),
		)
		self.window = None
		self._loginDialog = None
		self._openWhenReady = False
		self._terminated = False
		NVDASettingsDialog.categoryClasses.append(TelegramSettingsPanel)
		from . import updateCheck

		self._updateTimer = updateCheck.scheduleAutoCheck()
		settings = config.conf[CONFIG_SECTION]
		if settings["startWithNVDA"] and apiKeys.available(settings["apiId"], settings["apiHash"]):
			for account in self.accounts:
				if account.hasLogin:
					wx.CallLater(AUTO_START_DELAY_MS, self._connect, account)

	# The active account, as the window and the other parts use it.

	@property
	def session(self):
		return self.account.session

	@property
	def store(self) -> ChatStore:
		return self.account.store

	@property
	def dataPath(self) -> str:
		return self.account.dataPath

	@property
	def chatsLoaded(self) -> bool:
		return self.account.chatsLoaded

	def terminate(self) -> None:
		self._terminated = True
		try:
			NVDASettingsDialog.categoryClasses.remove(TelegramSettingsPanel)
		except ValueError:
			pass
		if self._updateTimer is not None:
			self._updateTimer.Stop()
		self.calls.terminate()
		for window in (self.window, self._loginDialog):
			if window:
				window.Destroy()
		for account in self.accounts:
			account.session.stop()
		super().terminate()

	# Connecting -------------------------------------------------------------------------------------------

	def _connect(self, account: Account, onDone=None, onError=None) -> None:
		"""Connect with the saved login; load the chats once logged in."""
		if self._terminated or account not in self.accounts:
			return
		settings = config.conf[CONFIG_SECTION]
		account.connecting = True

		def connected(loggedIn: bool) -> None:
			account.connecting = False
			account.retries = 0
			if loggedIn:
				account.connected = True
				self._loadChats(account)
			if onDone:
				onDone(loggedIn)
			elif not loggedIn and self._openWhenReady and account is self.account:
				self._openWhenReady = False
				self._showLogin(account)

		def failed(error) -> None:
			account.connecting = False
			if onError:
				onError(error)
				return
			if error.code == "network" and account.retries < RETRIES:
				account.retries += 1
				wx.CallLater(RETRY_MS, self._connect, account)
			if self._openWhenReady and account is self.account:
				self._openWhenReady = False
				ui.message(messageText.errorText(error.code, error.detail))
			log.debugWarning(f"Telegram Access: connecting: {error}")

		account.session.connect(
			*apiKeys.credentials(settings["apiId"], settings["apiHash"]),
			dataFolder.readSession(account.dataPath),
			connected,
			failed,
		)

	def _loadChats(self, account: Account) -> None:
		def got(chats: list[dict]) -> None:
			account.store.setChats(chats, archived=False)
			account.chatsLoaded = True
			if account is not self.account:
				return
			if self.window:
				self.window.refreshChats()
			if self._openWhenReady:
				self._openWhenReady = False
				self._showWindow()

		def failed(error) -> None:
			log.debugWarning(f"Telegram Access: loading chats: {error}")
			if self._openWhenReady and account is self.account:
				self._openWhenReady = False
				ui.message(messageText.errorText(error.code, error.detail))

		account.session.loadChats(False, got, failed)

	def loadArchived(self) -> None:
		account = self.account

		def got(chats: list[dict]) -> None:
			account.store.setChats(chats, archived=True)
			if self.window and account is self.account:
				self.window.refreshChats()

		account.session.loadChats(True, got, lambda error: None)

	def logOut(self) -> None:
		"""Log the active account out; with others, the window goes on with the next one."""
		account = self.account

		def done(result: object) -> None:
			account.session.stop()
			if account.dataPath == self.rootPath:
				dataFolder.forgetSession(account.dataPath)
			else:
				dataFolder.removeAccountFolder(account.dataPath)
			if self.window:
				self.window.Destroy()
				self.window = None
			others = [a for a in self.accounts if a is not account]
			if account.dataPath == self.rootPath or not others:
				# The first account's place stays, ready for the next login.
				fresh = Account(self, account.dataPath) if account.dataPath == self.rootPath else None
				self.accounts = ([fresh] if fresh else []) + others
			else:
				self.accounts = others
			self.account = next((a for a in self.accounts if a.hasLogin), self.accounts[0])
			# Translators: Said after logging out of Telegram on this computer.
			ui.message(_("Logged out of Telegram"))
			if self.account.hasLogin and self.account.chatsLoaded:
				self._showWindow()

		def failed(error) -> None:
			# Even when Telegram cannot be reached, the login is forgotten here.
			done(None)

		account.session.logOut(done, failed)

	# Accounts ---------------------------------------------------------------------------------------------

	def switchAccount(self, account: Account) -> None:
		"""Show another account in the window."""
		if account is self.account:
			return
		self.account = account
		if self.window:
			self.window.Destroy()
			self.window = None
		# Translators: Said after switching to another Telegram account, with its name.
		ui.message(_("Switched to {account}").format(account=account.name))
		if account.connected and account.chatsLoaded:
			self._showWindow()
			return
		self._openWhenReady = True
		if not account.connecting:
			self._connect(account)

	def addAccount(self) -> None:
		"""Log in to one more account, kept in a folder of its own."""
		import time

		path = dataFolder.newAccountFolder(self.rootPath, time.time())
		account = Account(self, path)
		self.accounts.append(account)
		self._showLogin(account)

	def otherAccounts(self) -> list[Account]:
		return [a for a in self.accounts if a is not self.account and a.hasLogin]

	# The window -------------------------------------------------------------------------------------------

	@script(
		# Translators: The description of the command that opens the Telegram window.
		description=_("Opens Telegram"),
		category=SCRCAT_TELEGRAM,
		gesture="kb:NVDA+control+shift+t",
	)
	def script_openTelegram(self, gesture) -> None:
		if self._loginDialog:
			self._loginDialog.Raise()
			return
		if self.window:
			self.window.bringToFront()
			return
		account = self.account
		if account.connected and account.chatsLoaded:
			self._showWindow()
			return
		self._openWhenReady = True
		settings = config.conf[CONFIG_SECTION]
		if not apiKeys.available(settings["apiId"], settings["apiHash"]) or not account.hasLogin:
			self._openWhenReady = False
			self._showLogin(account)
			return
		if account.connected:
			# Translators: Said while the chats load, before the window opens.
			ui.message(_("Loading chats…"))
			return
		# Translators: Said while the add-on connects to Telegram.
		ui.message(_("Connecting to Telegram…"))
		if not account.connecting:
			self._connect(account)

	# Calls, from any program -----------------------------------------------------------------------------

	@script(
		# Translators: The description of a command: answers a Telegram call, or shows the call's window.
		description=_("Answers a Telegram call, or shows the window of the call in progress"),
		category=SCRCAT_TELEGRAM,
		gesture="kb:NVDA+alt+a",
	)
	def script_answerCall(self, gesture) -> None:
		# The same key answers a WhatsApp Access call too, whichever add-on NVDA gives it to.
		if not companion.answerOrShowCall(self.infiArttCompanion):
			self._sayNoCall()

	@script(
		# Translators: The description of a command: declines a ringing Telegram call or ends the call.
		description=_("Declines a ringing Telegram call, or ends the call in progress"),
		category=SCRCAT_TELEGRAM,
		gesture="kb:NVDA+alt+h",
	)
	def script_hangUpCall(self, gesture) -> None:
		if not companion.hangUpCall(self.infiArttCompanion):
			self._sayNoCall()

	@script(
		# Translators: The description of a command: turns the microphone off or on during a Telegram call.
		description=_("Turns the microphone off or on again during a Telegram call, from any program"),
		category=SCRCAT_TELEGRAM,
		gesture="kb:NVDA+alt+m",
	)
	def script_toggleCallMute(self, gesture) -> None:
		if not companion.toggleCallMute(self.infiArttCompanion):
			# Translators: Said when the user asks to mute the microphone but no call is going on.
			ui.message(_("Not in a call"))

	def _sayNoCall(self) -> None:
		if companion.others(self.infiArttCompanion):
			# Translators: Said when neither Telegram Access nor WhatsApp Access has a call to answer or end.
			ui.message(_("No WhatsApp or Telegram call"))
		else:
			# Translators: Said when there is no Telegram call to answer or show.
			ui.message(_("No Telegram call"))

	@script(
		# Translators: The description of a command: from the Telegram window to WhatsApp Access's, and back.
		description=_("In the Telegram or WhatsApp Access window, moves to the other one"),
		category=SCRCAT_TELEGRAM,
		gesture="kb:NVDA+control+tab",
	)
	def script_switchApp(self, gesture) -> None:
		missing = companion.switchWindow(self.infiArttCompanion)
		if missing is None:
			return
		name = companion.ADDONS[missing]
		if companion.isInstalled(missing):
			ui.message(
				# Translators: Said by NVDA+Control+Tab when the other add-on is installed but not running.
				_("{addon} is installed but not running. Enable it in NVDA's Add-on Store").format(addon=name)
			)
		else:
			# Translators: Said by NVDA+Control+Tab when the other add-on, such as WhatsApp Access, is not installed.
			ui.message(_("{addon} is not installed").format(addon=name))

	def getScript(self, gesture):
		script = super().getScript(gesture)
		# NVDA+Control+Tab only in the two windows; elsewhere NVDA looks on, as if this add-on had no such key.
		if getattr(script, "__name__", "") == "script_switchApp" and not companion.switchHere(
			self.infiArttCompanion
		):
			return None
		return script

	def _windowInFront(self) -> bool:
		"""Whether the user is in the Telegram window, the call's window, or one of their dialogs."""
		windows = [w for w in (self.window, self.calls.window) if w]
		active = wx.GetActiveWindow()
		while windows and active is not None:
			if active in windows:
				return True
			active = active.GetParent()
		return False

	def _showLogin(self, account: Account) -> None:
		from .loginDialog import LoginDialog

		gui.mainFrame.prePopup()
		self._loginDialog = LoginDialog(
			gui.mainFrame,
			account.session,
			lambda onDone, onError: self._connect(account, onDone, onError),
			lambda: self._loggedIn(account),
		)
		self._loginDialog.Bind(wx.EVT_WINDOW_DESTROY, lambda evt: self._loginClosed(evt, account))
		self._loginDialog.Show()
		gui.mainFrame.postPopup()

	def _loginClosed(self, evt: wx.WindowDestroyEvent, account: Account) -> None:
		evt.Skip()
		if evt.GetEventObject() is self._loginDialog:
			self._loginDialog = None
		# An added account whose login was given up leaves nothing behind.
		if not account.connected and not account.hasLogin and account.dataPath != self.rootPath:
			account.session.stop()
			if account in self.accounts:
				self.accounts.remove(account)
			dataFolder.removeAccountFolder(account.dataPath)

	def _loggedIn(self, account: Account) -> None:
		account.connected = True
		self._loginDialog = None
		if account is not self.account:
			self.account = account
			if self.window:
				self.window.Destroy()
				self.window = None
		# Translators: Said after logging in to Telegram.
		ui.message(_("Logged in to Telegram. Loading chats…"))
		self._openWhenReady = True
		self._loadChats(account)

	def _showWindow(self) -> None:
		from .chatWindow import ChatWindow

		if self.window:
			self.window.bringToFront()
			return
		gui.mainFrame.prePopup()
		self.window = ChatWindow(gui.mainFrame, self)
		self.window.Show()
		gui.mainFrame.postPopup()
		self.window.chatList.SetFocus()
		self.calls.updateChatWindow()

	def windowClosed(self) -> None:
		self.window = None

	def openAddonSettings(self) -> None:
		gui.mainFrame.popupSettingsDialog(NVDASettingsDialog, TelegramSettingsPanel)

	# What happens while connected -------------------------------------------------------------------------

	def _onEvent(self, account: Account, kind: str, data: dict) -> None:
		if self._terminated or account not in self.accounts:
			return
		active = account is self.account
		window = self.window if active else None
		store = account.store
		if kind == "message":
			self._onMessage(account, data)
		elif kind == "edited":
			store.edited(data)
			if window:
				window.onEdited(data)
		elif kind == "deleted":
			if window:
				window.onDeleted(data["chatId"], data["ids"])
		elif kind == "readOutbox":
			store.readOutbox(data["chatId"], data["maxId"])
			if window:
				window.onReadOutbox(data["chatId"], data["maxId"])
		elif kind == "readInbox":
			store.readInbox(data["chatId"], data["maxId"])
			if window:
				window.refreshChatsSoon()
		elif kind == "typing":
			if window:
				window.onTyping(data["chatId"], data["name"], data["typing"])
		elif kind == "status":
			chat = store.get(data["chatId"])
			if chat is not None:
				chat["online"] = data["online"]
				chat["lastSeen"] = data["lastSeen"] or chat.get("lastSeen", 0)
			if window:
				window.onStatus(data["chatId"])
		elif kind == "call":
			self.calls.onCall(data, account.session)
		elif kind == "loggedOut":
			if self.calls.session is account.session:
				self.calls.connectionGone()
			account.connected = False
			ui.message(self._fromAccount(account, messageText.errorText("notLoggedIn")))

	def _fromAccount(self, account: Account, text: str) -> str:
		"""With several accounts, what another account than the window's says starts with its name."""
		if account is self.account or len(self.accounts) < 2 or not account.name:
			return text
		return f"{account.name}: {text}"

	def _onMessage(self, account: Account, message: dict) -> None:
		window = self.window if account is self.account else None
		seen = bool(window and window.isSeen(message))
		chat = account.store.addMessage(message, seen)
		if chat is None:
			# A chat that is not in the list yet, such as someone writing for the first time.
			def got(newChat: dict) -> None:
				newChat["last"] = message
				newChat["unread"] = 0 if message.get("out") else 1
				account.store.add(newChat)
				self._announce(account, message, newChat, seen)
				if self.window and account is self.account:
					self.window.onMessage(message)

			account.session.openChat(message["chatId"], got, lambda error: None)
			return
		self._announce(account, message, chat, seen)
		if window:
			window.onMessage(message)

	def _announce(self, account: Account, message: dict, chat: dict, seen: bool) -> None:
		if message.get("out") or message.get("kind") == "service" and message.get("action") == "other":
			return
		settings = config.conf[CONFIG_SECTION]
		if not messageText.shouldAnnounce(settings["announce"], chat, seen):
			return
		if seen:
			sounds.play(sounds.OPEN_CHAT_MESSAGE)
		else:
			isGroup = chat.get("kind") in ("group", "channel")
			sounds.play(settings["groupSound" if isGroup else "personalSound"], notification=True)
		if seen or settings["announceStyle"] != "sound":
			text = messageText.announcement(message, chat, seen, settings["announceStyle"])
			ui.message(self._fromAccount(account, text))
