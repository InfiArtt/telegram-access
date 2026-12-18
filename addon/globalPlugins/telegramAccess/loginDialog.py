# Telegram Access add-on
# Copyright (C) 2026 InfiArtt
# This file is covered by the GNU General Public License.

"""Logging in to Telegram, one step at a time: the API ID, the phone number, the code, and the password.

Each step is one page with one question, so the user always knows where they are. What the user types goes
only to Telegram; the add-on keeps the login Telegram gives back, never the code or the password.
"""

import webbrowser
from collections.abc import Callable

import config
import ui
import wx

from . import apiKeys, messageText
from .configSpec import CONFIG_SECTION
from .localization import gettext as _
from .telegram import TelegramError, TelegramSession

API_PAGE = "https://my.telegram.org/apps"
EXPLAIN_DELAY_MS = 700


class LoginDialog(wx.Dialog):
	"""Steps: "api" (only for a build without an API ID, when the user has none either), "phone", "code",
	"password"."""

	def __init__(
		self,
		parent: wx.Window,
		session: TelegramSession,
		connect: Callable[[Callable[[bool], None], Callable[[TelegramError], None]], None],
		onLoggedIn: Callable[[], None],
	) -> None:
		# Translators: The title of the dialog for logging in to Telegram.
		super().__init__(parent, title=_("Log in to Telegram"))
		self.session = session
		self._connect = connect
		self._onLoggedIn = onLoggedIn
		self._busy = False
		self._step = ""
		main = wx.BoxSizer(wx.VERTICAL)
		self.book = wx.Simplebook(self)
		self.pages: dict[str, wx.Panel] = {}
		self._explanations: dict[str, str] = {}
		"""What each step asks, read out when it shows: NVDA does not read text in a panel by itself."""
		self._buildApiPage()
		self._buildPhonePage()
		self._buildCodePage()
		self._buildPasswordPage()
		main.Add(self.book, 1, wx.EXPAND | wx.ALL, 10)
		# What went wrong, read out and shown under the question so it can be read again.
		self.problem = wx.StaticText(self, label="")
		main.Add(self.problem, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 10)
		buttons = wx.BoxSizer(wx.HORIZONTAL)
		# Translators: The button that goes to the next step of logging in.
		self.nextButton = wx.Button(self, wx.ID_OK, label=_("&Next"))
		self.nextButton.Bind(wx.EVT_BUTTON, lambda evt: self._next())
		self.nextButton.SetDefault()
		buttons.Add(self.nextButton, 0, wx.RIGHT, 6)
		# Translators: The button that goes back to the previous step of logging in.
		self.backButton = wx.Button(self, label=_("&Back"))
		self.backButton.Bind(wx.EVT_BUTTON, lambda evt: self._back())
		buttons.Add(self.backButton, 0, wx.RIGHT, 6)
		# Translators: The button that stops logging in.
		cancelButton = wx.Button(self, wx.ID_CANCEL, label=_("Cancel"))
		cancelButton.Bind(wx.EVT_BUTTON, lambda evt: self.Close())
		buttons.Add(cancelButton)
		self.Bind(wx.EVT_CLOSE, lambda evt: self.Destroy())
		main.Add(buttons, 0, wx.ALL, 10)
		self.SetSizerAndFit(main)
		self.CentreOnScreen()
		settings = config.conf[CONFIG_SECTION]
		# With an API ID, built in or the user's own, logging in starts at the phone number, as in Telegram's apps.
		self._asksApi = not apiKeys.available(settings["apiId"], settings["apiHash"])
		self._show("api" if self._asksApi else "phone")

	# Pages ------------------------------------------------------------------------------------------------

	def _page(self, name: str, text: str) -> tuple[wx.Panel, wx.BoxSizer]:
		panel = wx.Panel(self.book)
		sizer = wx.BoxSizer(wx.VERTICAL)
		explanation = wx.StaticText(panel, label=text)
		explanation.Wrap(520)
		sizer.Add(explanation, 0, wx.BOTTOM, 10)
		panel.SetSizer(sizer)
		self.book.AddPage(panel, name)
		self.pages[name] = panel
		self._explanations[name] = text
		return panel, sizer

	def _field(self, panel: wx.Panel, sizer: wx.BoxSizer, label: str, style: int = 0) -> wx.TextCtrl:
		sizer.Add(wx.StaticText(panel, label=label))
		box = wx.TextCtrl(panel, style=style, size=(360, -1))
		sizer.Add(box, 0, wx.EXPAND | wx.BOTTOM, 8)
		return box

	def _buildApiPage(self) -> None:
		panel, sizer = self._page(
			"api",
			# Translators: The first step of logging in, explaining the API ID and API hash.
			_(
				"Programs that use Telegram as you, not as a bot, need their own API ID and API hash from "
				"Telegram. They are free. Open my.telegram.org, log in with your phone number, choose API "
				"development tools, and create an application with any name, such as NVDA. Then copy the "
				"API ID and API hash here. They are not your password; keep them to yourself all the same."
			),
		)
		# Translators: A button that opens my.telegram.org in the web browser.
		openButton = wx.Button(panel, label=_("&Open my.telegram.org"))
		openButton.Bind(wx.EVT_BUTTON, lambda evt: webbrowser.open(API_PAGE))
		sizer.Add(openButton, 0, wx.BOTTOM, 10)
		settings = config.conf[CONFIG_SECTION]
		# Translators: The label of the box for the API ID, a number from my.telegram.org.
		self.apiIdBox = self._field(panel, sizer, _("API &ID:"))
		if settings["apiId"]:
			self.apiIdBox.SetValue(str(settings["apiId"]))
		# Translators: The label of the box for the API hash, from my.telegram.org.
		self.apiHashBox = self._field(panel, sizer, _("API &hash:"))
		self.apiHashBox.SetValue(settings["apiHash"])

	def _buildPhonePage(self) -> None:
		panel, sizer = self._page(
			"phone",
			# Translators: The step of logging in that asks for the phone number.
			_("Type the phone number of your Telegram account. Telegram sends a login code to it."),
		)
		# Translators: The label of the box for the phone number.
		label = _("&Phone number, with country code, such as +62 812 3456 7890:")
		self.phoneBox = self._field(panel, sizer, label)

	def _buildCodePage(self) -> None:
		panel, sizer = self._page(
			"code",
			# Translators: The step of logging in that asks for the code Telegram sent.
			_(
				"Telegram sent a login code, usually as a message in the Telegram app on your phone, from "
				"Telegram itself. Never give this code to anyone."
			),
		)
		# Translators: The label of the box for the login code.
		self.codeBox = self._field(panel, sizer, _("Login &code:"))

	def _buildPasswordPage(self) -> None:
		panel, sizer = self._page(
			"password",
			# Translators: The step of logging in that asks for the two-step verification password.
			_("Your account has two-step verification. Type its password, the one you chose in Telegram."),
		)
		# Translators: The label of the box for the two-step verification password.
		self.passwordBox = self._field(panel, sizer, _("Pass&word:"), wx.TE_PASSWORD)

	# Steps ------------------------------------------------------------------------------------------------

	def _show(self, step: str, explanation: str = "") -> None:
		"""Go to step; explanation, when given, is said and shown in place of the step's usual one."""
		self._step = step
		self.book.SetSelection(list(self.pages).index(step))
		self.problem.SetLabel(explanation)
		self.problem.Wrap(520)
		self.Layout()
		self.backButton.Enable(step not in ("api", "phone") or (step == "phone" and self._asksApi))
		# Translators: The button that finishes logging in, on the last step.
		self.nextButton.SetLabel(_("&Log in") if step in ("code", "password") else _("&Next"))
		box = {
			"api": self.apiIdBox,
			"phone": self.phoneBox,
			"code": self.codeBox,
			"password": self.passwordBox,
		}[step]
		box.SetFocus()
		box.SelectAll()
		# After NVDA has said the dialog and the box, which would otherwise cut it off.
		wx.CallLater(EXPLAIN_DELAY_MS, self._explain, step, explanation)

	def _explain(self, step: str, explanation: str = "") -> None:
		if self and self._step == step:
			ui.message(explanation or self._explanations[step])

	def _back(self) -> None:
		if self._busy:
			return
		self._show({"phone": "api", "code": "phone", "password": "code"}.get(self._step, "api"))

	def _say(self, text: str) -> None:
		self.problem.SetLabel(text)
		self.problem.Wrap(520)
		self.Layout()
		ui.message(text)

	def _failed(self, error: TelegramError) -> None:
		self._busy = False
		self.nextButton.Enable()
		if error.code == "passwordNeeded":
			self._show("password")
			return
		if error.code == "codeAlreadySent":
			# The code sent before still works: go on to typing it, and say why no new one came.
			self._show("code", messageText.errorText(error.code))
			return
		if error.code == "unknown":
			from logHandler import log

			log.error(f"Telegram Access: logging in: {error.detail}")
		self._say(messageText.errorText(error.code, error.detail))

	def _working(self, text: str) -> None:
		self._busy = True
		self.nextButton.Disable()
		self.problem.SetLabel(text)
		ui.message(text)

	def _next(self) -> None:
		if self._busy:
			return
		if self._step == "api":
			self._saveApi()
		elif self._step == "phone":
			self._sendCode()
		elif self._step == "code":
			self._signIn()
		elif self._step == "password":
			self._checkPassword()

	def _saveApi(self) -> None:
		apiId = self.apiIdBox.GetValue().strip()
		apiHash = self.apiHashBox.GetValue().strip()
		if not apiKeys.isValid(apiId, apiHash):
			# Translators: Reported when the API ID is not a number or the API hash is not 32 characters long.
			self._say(_("The API ID is a number, and the API hash is 32 letters and digits. Check both."))
			return
		settings = config.conf[CONFIG_SECTION]
		settings["apiId"] = int(apiId)
		settings["apiHash"] = apiHash
		self._show("phone")

	def _sendCode(self) -> None:
		phone = "".join(c for c in self.phoneBox.GetValue() if c.isdigit() or c == "+")
		if len(phone.lstrip("+")) < 7:
			self._say(messageText.errorText("phoneInvalid"))
			return
		if not phone.startswith("+"):
			phone = "+" + phone
		# Translators: Said while the add-on connects to Telegram and asks it for a login code.
		self._working(_("Asking Telegram for a code…"))

		def connected(loggedIn: bool) -> None:
			if loggedIn:
				self._done()
				return
			self.session.sendCode(phone, codeSent, self._failed)

		def codeSent(where: str) -> None:
			self._busy = False
			self.nextButton.Enable()
			self._show("code")
			if where == "sms":
				# Translators: Said when Telegram sent the login code by SMS.
				ui.message(_("Code sent by SMS"))
			else:
				# Translators: Said when Telegram sent the login code to the Telegram app.
				ui.message(_("Code sent to the Telegram app"))

		self._connect(connected, self._failed)

	def _signIn(self) -> None:
		code = self.codeBox.GetValue().strip()
		if not code:
			self._say(messageText.errorText("codeInvalid"))
			return
		# Translators: Said while the add-on logs in.
		self._working(_("Logging in…"))
		self.session.signIn(code, lambda result: self._done(), self._failed)

	def _checkPassword(self) -> None:
		password = self.passwordBox.GetValue()
		if not password:
			self._say(messageText.errorText("passwordInvalid"))
			return
		# Translators: Said while the add-on logs in.
		self._working(_("Logging in…"))
		self.session.checkPassword(password, lambda result: self._done(), self._failed)

	def _done(self) -> None:
		self._busy = False
		self.passwordBox.SetValue("")
		self.codeBox.SetValue("")
		self.Destroy()
		self._onLoggedIn()
