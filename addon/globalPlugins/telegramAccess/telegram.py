# Telegram Access add-on
# Copyright (C) 2026 InfiArtt
# This file is covered by the GNU General Public License.

"""The connection to Telegram, through Telethon, Telegram's client API (MTProto) in pure Python.

Telethon runs in its own thread with its own asyncio loop, so NVDA never waits for the network. Every request
returns at once; its answer, or its failure as a TelegramError, comes to a callback through the dispatcher
given at the start, which in NVDA is wx.CallAfter, so callbacks run on NVDA's main thread. Chats and messages
reach the rest of the add-on as plain dicts (see messageText), never as Telethon objects.

It sends only what the user writes, when the user sends it: it is a different window onto the user's own
Telegram account, not a bot.
"""

import asyncio
import datetime
import os
import random
import re
import sys
import threading
from collections.abc import Callable, Coroutine
from typing import Any

_LIB = os.path.join(os.path.dirname(__file__), "lib")
if _LIB not in sys.path:
	sys.path.insert(0, _LIB)

from telethon import TelegramClient, errors, events, utils
from telethon.extensions import markdown
from telethon.sessions import StringSession
from telethon.tl import functions, types

from . import fastAes, suggestions, transfers

fastAes.install()

MESSAGES_TO_LOAD = 50
# Going to a found message: this many before it, and up to this many after it.
AROUND_OLDER = 25
AROUND_NEWER = 300
SEARCH_RESULTS = 100
# What a chat's info lists besides its people, as Telegram's apps' tabs: Telegram's search filter for each.
SHARED_FILTERS = {
	"media": types.InputMessagesFilterPhotoVideo,
	"files": types.InputMessagesFilterDocument,
	"links": types.InputMessagesFilterUrl,
	"music": types.InputMessagesFilterMusic,
	"voice": types.InputMessagesFilterRoundVoice,
	"gifs": types.InputMessagesFilterGif,
}
SHARED_PAGE = 100
# When exporting a chat, how often to say how many messages are written.
EXPORT_PROGRESS = 1000
# How long to wait for Telegram to turn a voice message into text.
TRANSCRIBE_SECONDS = 90
# Telegram's "muted forever".
MUTE_FOREVER = 2**31 - 1
ARCHIVE_FOLDER = 1
# What the add-on is called in the user's list of devices in Telegram (Settings, Devices).
DEVICE_MODEL = "NVDA"
APP_NAME = "Telegram Access for NVDA"

Dispatch = Callable[..., Any]
OnDone = Callable[[Any], None]
OnError = Callable[["TelegramError"], None]
# Called in Telethon's thread with the bytes gone so far and how many there are.
OnProgress = Callable[[int, int], None]


class TelegramError(Exception):
	"""Something Telegram refused or that failed, with a code the window turns into words.

	Codes: noApi, apiInvalid, phoneInvalid, phoneBanned, codeInvalid, codeExpired, passwordNeeded,
	passwordInvalid, flood (detail: seconds), notLoggedIn, network, cannotWrite, notModified, notFound,
	tooOld, inCall, callDevice, callUnsupported, noLink, cannotClear, premiumNeeded, transcribeFailed,
	paidMessages (detail: Stars per message),
	usernameTaken, usernameInvalid, inviteInvalid, inviteRequested, tooManyChats, tooFresh,
	unknown (detail: what failed).
	"""

	def __init__(self, code: str, detail: str = "") -> None:
		super().__init__(f"{code}: {detail}" if detail else code)
		self.code = code
		self.detail = detail


def _translate(error: BaseException) -> TelegramError:
	"""A TelegramError for what Telethon or the network raised."""
	if isinstance(error, TelegramError):
		return error
	if type(error).__module__ == "ntgcalls" or type(error).__name__ in ("MediaDeviceError", "MediaException"):
		# ntgcalls' own errors: most often the microphone or speaker cannot be opened.
		return TelegramError("callDevice", str(error))
	if isinstance(error, (errors.ParticipantVersionOutdatedError, errors.CallProtocolFlagsInvalidError)):
		return TelegramError("callUnsupported")
	if isinstance(error, errors.FloodWaitError):
		return TelegramError("flood", str(error.seconds))
	if isinstance(error, (errors.ApiIdInvalidError, errors.ApiIdPublishedFloodError)):
		return TelegramError("apiInvalid")
	if isinstance(error, (errors.PhoneNumberInvalidError, errors.PhoneNumberUnoccupiedError)):
		return TelegramError("phoneInvalid")
	if isinstance(error, errors.PhoneNumberBannedError):
		return TelegramError("phoneBanned")
	if isinstance(error, (errors.PhoneCodeInvalidError, errors.PhoneCodeEmptyError)):
		return TelegramError("codeInvalid")
	if isinstance(error, errors.PhoneCodeExpiredError):
		return TelegramError("codeExpired")
	if isinstance(error, errors.SendCodeUnavailableError):
		# Asking again for the same number resends the code, and Telegram has no other way left to send it.
		# The code it sent before still works.
		return TelegramError("codeAlreadySent")
	if isinstance(error, errors.SessionPasswordNeededError):
		return TelegramError("passwordNeeded")
	if isinstance(error, errors.PasswordHashInvalidError):
		return TelegramError("passwordInvalid")
	if isinstance(
		error, (errors.AuthKeyUnregisteredError, errors.SessionRevokedError, errors.UnauthorizedError)
	):
		return TelegramError("notLoggedIn")
	if isinstance(error, errors.ChatAdminRequiredError):
		return TelegramError("notAdmin")
	if isinstance(error, (errors.UserPrivacyRestrictedError, errors.UserNotMutualContactError)):
		return TelegramError("privacy")
	message = getattr(error, "message", "") or ""
	# Telethon gives its known errors a class, and their message then only says "FORBIDDEN" and the like.
	name = type(error).__name__
	if name == "PremiumAccountRequiredError" or message in (
		"PREMIUM_ACCOUNT_REQUIRED",
		"TRANSCRIPTION_QUOTA_EXCEEDED",
	):
		# Voice to text: free accounts have a few tries a week, then it needs Telegram Premium.
		return TelegramError("premiumNeeded")
	if name == "TranscriptionFailedError" or message == "TRANSCRIPTION_FAILED":
		return TelegramError("transcribeFailed")
	if message.startswith("ALLOW_PAYMENT_REQUIRED"):
		# The person charges Stars for each message, such as ALLOW_PAYMENT_REQUIRED_800.
		return TelegramError("paidMessages", message.rsplit("_", 1)[-1] if message[-1:].isdigit() else "")
	if isinstance(error, (errors.ChatWriteForbiddenError, errors.UserIsBlockedError)):
		return TelegramError("cannotWrite")
	if isinstance(error, errors.MessageNotModifiedError):
		return TelegramError("notModified")
	if isinstance(error, (errors.MessageIdInvalidError, errors.MessageEditTimeExpiredError)):
		return TelegramError("tooOld")
	if isinstance(error, errors.UsernameOccupiedError):
		return TelegramError("usernameTaken")
	if isinstance(error, (errors.UsernameInvalidError, errors.UsernameNotOccupiedError)):
		return TelegramError("usernameInvalid")
	if isinstance(error, (errors.InviteHashExpiredError, errors.InviteHashInvalidError)):
		return TelegramError("inviteInvalid")
	if isinstance(error, errors.InviteRequestSentError):
		return TelegramError("inviteRequested")
	if isinstance(error, errors.ChannelsTooMuchError):
		return TelegramError("tooManyChats")
	if isinstance(error, errors.FreshResetAuthorisationForbiddenError):
		return TelegramError("tooFresh")
	if isinstance(error, (ConnectionError, OSError, asyncio.TimeoutError)):
		return TelegramError("network", str(error))
	return TelegramError("unknown", f"{type(error).__name__}: {error}")


def _writeText(path: str, lines: list[str]) -> None:
	"""Write a text file whole, or leave none: a half-written export is removed."""
	partial = path + ".part"
	try:
		# utf-8-sig: Notepad and Word then know the file is UTF-8.
		with open(partial, "w", encoding="utf-8-sig", newline="\r\n") as file:
			file.write("\n".join(lines) + "\n")
		os.replace(partial, path)
	except BaseException:
		try:
			os.remove(partial)
		except OSError:
			pass
		raise


def _debug(text: str) -> None:
	"""Note something that failed without harm in NVDA's log, at debug level."""
	try:
		from logHandler import log

		log.debugWarning(f"Telegram Access: {text}", exc_info=True)
	except ImportError:
		pass


def _timestamp(when: datetime.datetime | None) -> float:
	return when.timestamp() if when else 0.0


def _chatKind(entity: Any) -> str:
	if isinstance(entity, types.User):
		if entity.is_self:
			return "saved"
		return "bot" if entity.bot else "user"
	if isinstance(entity, types.Channel) and entity.broadcast:
		return "channel"
	return "group"


def _canSend(entity: Any) -> bool:
	if isinstance(entity, types.Channel):
		if entity.left:
			return False
		if entity.broadcast:
			return bool(entity.creator or (entity.admin_rights and entity.admin_rights.post_messages))
		banned = entity.banned_rights or entity.default_banned_rights
		return not (banned and banned.send_messages) or bool(entity.creator or entity.admin_rights)
	if isinstance(entity, types.Chat):
		return not (entity.left or entity.deactivated)
	if isinstance(entity, types.User):
		return not entity.deleted
	return True


def _isAdmin(entity: Any) -> bool:
	"""Whether the user created or runs a group or channel."""
	return bool(getattr(entity, "creator", False) or getattr(entity, "admin_rights", None))


def _isMuted(notifySettings: Any) -> bool:
	until = getattr(notifySettings, "mute_until", None)
	if not until:
		return False
	if isinstance(until, datetime.datetime):
		return until > datetime.datetime.now(datetime.UTC)
	return until > datetime.datetime.now().timestamp()


def _displayName(entity: Any) -> str:
	if entity is None:
		return ""
	name = utils.get_display_name(entity)
	if isinstance(entity, types.User) and entity.deleted:
		return name or "Deleted account"
	return name


_ACTIONS: dict[type, str] = {
	types.MessageActionChatAddUser: "add",
	types.MessageActionChatJoinedByLink: "joinedByLink",
	types.MessageActionChatJoinedByRequest: "joinedByLink",
	types.MessageActionChatDeleteUser: "remove",
	types.MessageActionChatCreate: "create",
	types.MessageActionChannelCreate: "create",
	types.MessageActionChatEditTitle: "title",
	types.MessageActionChatEditPhoto: "photo",
	types.MessageActionChatDeletePhoto: "photo",
	types.MessageActionPinMessage: "pin",
	types.MessageActionPhoneCall: "call",
	types.MessageActionScreenshotTaken: "screenshot",
}


# The privacy settings the add-on shows, as Telegram's keys.
PRIVACY_KEYS = {
	"lastSeen": types.InputPrivacyKeyStatusTimestamp,
	"phone": types.InputPrivacyKeyPhoneNumber,
	"photo": types.InputPrivacyKeyProfilePhoto,
	"bio": types.InputPrivacyKeyAbout,
	"forwards": types.InputPrivacyKeyForwards,
	"calls": types.InputPrivacyKeyPhoneCall,
	"groups": types.InputPrivacyKeyChatInvite,
	"birthday": types.InputPrivacyKeyBirthday,
}
# Kinds of chats whose notifications Telegram keeps as one setting each.
NOTIFY_PEERS = {
	"users": types.InputNotifyUsers,
	"chats": types.InputNotifyChats,
	"channels": types.InputNotifyBroadcasts,
}
# A far-off date Telegram takes as muted for good, as its own apps send.
_MUTED_FOREVER = datetime.datetime(2038, 1, 1, tzinfo=datetime.UTC)
_UNMUTED = datetime.datetime.fromtimestamp(0, datetime.UTC)
PRIVACY_VALUES = ("everybody", "contacts", "nobody")
# The General topic of a group with topics: its messages belong to no other topic.
GENERAL_TOPIC = 1


# Telegram Desktop's marks for formatting; links in [text](address) form are left as typed.
FORMAT_MARKS = {
	"**": types.MessageEntityBold,
	"__": types.MessageEntityItalic,
	"~~": types.MessageEntityStrike,
	"||": types.MessageEntitySpoiler,
	"```": types.MessageEntityPre,
	"`": types.MessageEntityCode,
}
_NO_LINKS = re.compile(r"(?!)(.)(.)")
_FORMAT_TYPES = tuple(FORMAT_MARKS.values())


def markedText(text: str, entities: list | None) -> str:
	"""A message's text with its formatting as Telegram Desktop's marks, to edit it without losing it."""
	kept = [e for e in entities or () if isinstance(e, _FORMAT_TYPES)]
	return markdown.unparse(text, kept, delimiters=FORMAT_MARKS) if kept else text


def formatText(text: str) -> tuple[str, list]:
	"""The text without Telegram Desktop's formatting marks, and the formatting they stood for."""
	clean, entities = markdown.parse(text, delimiters=FORMAT_MARKS, url_re=_NO_LINKS)
	return clean, list(entities)


def _topicOf(message: Any) -> int:
	"""Which topic of a group with topics a message is in."""
	header = message.reply_to
	if isinstance(header, types.MessageReplyHeader) and header.forum_topic:
		return header.reply_to_top_id or header.reply_to_msg_id or GENERAL_TOPIC
	if isinstance(message, types.MessageService) and isinstance(
		message.action, types.MessageActionTopicCreate
	):
		return message.id
	return GENERAL_TOPIC


def _quotedId(message: Any) -> int | None:
	"""The message this one answers, if it answers one: in a topic, its first message is not an answer."""
	header = message.reply_to
	if not isinstance(header, types.MessageReplyHeader) or not header.reply_to_msg_id:
		return None
	if header.forum_topic and not header.reply_to_top_id:
		return None
	return header.reply_to_msg_id


def _pollText(text: Any) -> str:
	return getattr(text, "text", text) or ""


class TelegramSession:
	"""The user's Telegram account, logged in through the add-on.

	:param dispatch: Runs a callback on the main thread, such as wx.CallAfter.
	:param onEvent: Called on the main thread with (kind, data) for what happens while connected:
		"message" (a message dict), "edited" (a message dict), "deleted" ({chatId, ids}),
		"readOutbox" ({chatId, maxId}), "readInbox" ({chatId, maxId}), "typing" ({chatId, name, typing}),
		"status" ({chatId, online, lastSeen}), "loggedOut" ({}).
	:param saveSession: Called on the main thread with the login to keep, a string, after logging in.
	"""

	def __init__(
		self,
		dispatch: Dispatch,
		onEvent: Callable[[str, dict], None],
		saveSession: Callable[[str], None],
	) -> None:
		self._dispatch = dispatch
		self._onEvent = onEvent
		self._saveSession = saveSession
		self._loop: asyncio.AbstractEventLoop | None = None
		self._thread: threading.Thread | None = None
		self._client: TelegramClient | None = None
		self._phone = ""
		self._entities: dict[int, Any] = {}
		"""Every chat's Telethon entity, by the chat's id, from the chat list."""
		self._people: dict[int, Any] = {}
		self._documents: dict[int, Any] = {}
		"""Stickers and GIFs offered to send, by document id."""
		"""People found to mention, by user id, so sending can name them to Telegram."""
		self._messages: dict[tuple[int, int], Any] = {}
		"""Telethon messages already shown, by (chat id, message id), for downloads, buttons and forwards."""
		self._readOutbox: dict[int, int] = {}
		from .callEngine import CallEngine

		self.calls = CallEngine(self)
		"""Voice calls, which run in Telethon's thread; see callEngine."""
		self._transcriptions: dict[int, asyncio.Future] = {}
		"""Voice to text Telegram is still working on, by transcription id; see transcribe."""
		self._transcribed: dict[int, str] = {}
		"""Finished texts that arrived before anyone waited for them."""
		self._inlineResults: dict[str, Any] = {}
		"""The last inline bot query's results, by the keys inlineQuery gave."""
		self.me: dict = {}
		self.authorized = False

	# The thread -------------------------------------------------------------------------------------------

	def _ensureLoop(self) -> asyncio.AbstractEventLoop:
		if self._loop is not None:
			return self._loop
		loop = asyncio.new_event_loop()
		ready = threading.Event()

		def run() -> None:
			asyncio.set_event_loop(loop)
			ready.set()
			loop.run_forever()

		self._thread = threading.Thread(target=run, name="telegramAccess.telethon", daemon=True)
		self._thread.start()
		ready.wait()
		self._loop = loop
		return loop

	def _run(
		self,
		coroutine: Coroutine,
		onDone: OnDone | None = None,
		onError: OnError | None = None,
	) -> None:
		"""Run a coroutine in Telethon's thread; give its result or error to the callbacks on the main thread."""
		future = asyncio.run_coroutine_threadsafe(coroutine, self._ensureLoop())

		def finished(done: Any) -> None:
			try:
				result = done.result()
			except BaseException as e:  # noqa: BLE001 - every failure goes to onError
				error = _translate(e)
				if error.code == "notLoggedIn":
					self.authorized = False
					self._dispatch(self._onEvent, "loggedOut", {})
				if onError:
					self._dispatch(onError, error)
				return
			if onDone:
				self._dispatch(onDone, result)

		future.add_done_callback(finished)

	def stop(self) -> None:
		"""Disconnect and end the thread, as NVDA exits or the plugins are reloaded."""
		loop = self._loop
		if loop is None:
			return
		self._loop = None
		transfers.current.forget(self)
		client = self._client
		self._client = None

		async def finish() -> None:
			try:
				# A call must not go on without the add-on: hang up first.
				await asyncio.wait_for(self.calls.hangUp(), 3)
			except Exception:  # noqa: BLE001 - leaving anyway
				_debug("leaving the call anyway")
			if client is not None:
				try:
					await asyncio.wait_for(client.disconnect(), 3)
				except Exception:  # noqa: BLE001 - leaving anyway
					_debug("leaving anyway")
			loop.stop()

		asyncio.run_coroutine_threadsafe(finish(), loop)

	# Logging in -------------------------------------------------------------------------------------------

	def connect(self, apiId: int, apiHash: str, session: str, onDone: OnDone, onError: OnError) -> None:
		"""Connect with the saved login, if any. onDone gets whether the user is logged in."""

		async def run() -> bool:
			if not apiId or not apiHash:
				raise TelegramError("noApi")
			if self._client is None:
				client = TelegramClient(
					StringSession(session or None),
					apiId,
					apiHash,
					device_model=DEVICE_MODEL,
					app_version=APP_NAME,
					system_version="Windows",
				)
				# Messages are sent as the user wrote them: no Markdown, so "_" and "*" stay as they are.
				client.parse_mode = None
				self._addHandlers(client)
				self._client = client
			client = self._client
			if not client.is_connected():
				await client.connect()
			self.authorized = await client.is_user_authorized()
			if self.authorized:
				await self._loadMe()
				# Without this, Telegram sends no updates (new messages) until the first request.
				await client.catch_up()
			return self.authorized

		self._run(run(), onDone, onError)

	async def _loadMe(self) -> None:
		me = await self._client.get_me()
		self.me = {
			"id": me.id,
			"name": _displayName(me),
			"phone": f"+{me.phone}" if me.phone else "",
			"username": me.username or "",
		}

	def sendCode(self, phone: str, onDone: OnDone, onError: OnError) -> None:
		"""Ask Telegram to send a login code to the phone number, in the Telegram app or by SMS."""
		self._phone = phone

		async def run() -> str:
			if self._client is None:
				raise TelegramError("noApi")
			sent = await self._client.send_code_request(phone)
			kind = type(sent.type).__name__
			return "app" if "App" in kind else "sms" if "Sms" in kind else "other"

		self._run(run(), onDone, onError)

	def signIn(self, code: str, onDone: OnDone, onError: OnError) -> None:
		"""Log in with the code. Fails with passwordNeeded when the account has two-step verification."""

		async def run() -> bool:
			await self._client.sign_in(phone=self._phone, code=code.replace(" ", "").replace("-", ""))
			return await self._afterLogin()

		self._run(run(), onDone, onError)

	def checkPassword(self, password: str, onDone: OnDone, onError: OnError) -> None:
		"""Finish logging in with the two-step verification password."""

		async def run() -> bool:
			await self._client.sign_in(password=password)
			return await self._afterLogin()

		self._run(run(), onDone, onError)

	async def _afterLogin(self) -> bool:
		self.authorized = True
		await self._loadMe()
		self._dispatch(self._saveSession, self._client.session.save())
		return True

	def savedSession(self) -> str:
		return self._client.session.save() if self._client is not None else ""

	def logOut(self, onDone: OnDone, onError: OnError) -> None:
		"""Log out here: Telegram forgets this device, and the user logs in again next time."""

		async def run() -> bool:
			if self._client is not None:
				await self._client.log_out()
			self._client = None
			self.authorized = False
			self._entities.clear()
			self._messages.clear()
			return True

		self._run(run(), onDone, onError)

	# Chats ------------------------------------------------------------------------------------------------

	def loadChats(self, archived: bool, onDone: OnDone, onError: OnError) -> None:
		"""The chats, as the chat list shows them: pinned first, then the newest."""

		async def run() -> list[dict]:
			chats = []
			async for dialog in self._client.iter_dialogs(folder=ARCHIVE_FOLDER if archived else 0):
				chats.append(await self._chatFromDialog(dialog, archived))
			return chats

		self._run(run(), onDone, onError)

	async def _chatFromDialog(self, dialog: Any, archived: bool) -> dict:
		entity = dialog.entity
		self._entities[dialog.id] = entity
		raw = dialog.dialog
		readOutbox = getattr(raw, "read_outbox_max_id", 0) or 0
		self._readOutbox[dialog.id] = readOutbox
		chat = {
			"id": dialog.id,
			# Telegram calls the chat with oneself Saved Messages.
			"title": dialog.name or _displayName(entity),
			"username": getattr(entity, "username", None) or "",
			"kind": _chatKind(entity),
			"contact": bool(getattr(entity, "contact", False)),
			"unread": dialog.unread_count,
			"markedUnread": bool(getattr(raw, "unread_mark", False)),
			"mentions": getattr(raw, "unread_mentions_count", 0) or 0,
			"pinned": dialog.pinned,
			"muted": _isMuted(getattr(raw, "notify_settings", None)),
			"archived": archived,
			"canSend": _canSend(entity),
			"readOutboxMaxId": readOutbox,
			"members": getattr(entity, "participants_count", None),
			"forum": bool(getattr(entity, "forum", False)),
			"admin": _isAdmin(entity),
			"draft": getattr(dialog.draft, "text", "") or "",
			"last": None,
		}
		chat.update(self._presence(entity))
		if dialog.message is not None:
			chat["last"] = await self._messageDict(dialog.message, dialog.id, withReply=False)
		return chat

	@staticmethod
	def _presence(entity: Any) -> dict:
		status = getattr(entity, "status", None)
		if isinstance(status, types.UserStatusOnline):
			return {"online": True, "lastSeen": 0}
		if isinstance(status, types.UserStatusOffline):
			return {"online": False, "lastSeen": _timestamp(status.was_online)}
		return {"online": False, "lastSeen": 0}

	def _entity(self, chatId: int) -> Any:
		entity = self._entities.get(chatId)
		return entity if entity is not None else chatId

	def setMuted(self, chatId: int, muted: bool, onDone: OnDone, onError: OnError) -> None:
		async def run() -> bool:
			peer = await self._client.get_input_entity(self._entity(chatId))
			await self._client(
				functions.account.UpdateNotifySettingsRequest(
					peer=types.InputNotifyPeer(peer),
					settings=types.InputPeerNotifySettings(mute_until=MUTE_FOREVER if muted else 0),
				)
			)
			return muted

		self._run(run(), onDone, onError)

	def setArchived(self, chatId: int, archived: bool, onDone: OnDone, onError: OnError) -> None:
		async def run() -> bool:
			await self._client.edit_folder(self._entity(chatId), ARCHIVE_FOLDER if archived else 0)
			return archived

		self._run(run(), onDone, onError)

	def setPinned(self, chatId: int, pinned: bool, onDone: OnDone, onError: OnError) -> None:
		async def run() -> bool:
			peer = await self._client.get_input_entity(self._entity(chatId))
			await self._client(
				functions.messages.ToggleDialogPinRequest(peer=types.InputDialogPeer(peer), pinned=pinned)
			)
			return pinned

		self._run(run(), onDone, onError)

	def markRead(
		self, chatId: int, maxId: int, thread: dict | None = None, onDone: OnDone | None = None
	) -> None:
		"""Tell Telegram the user has read the chat, topic or comments up to this message, and the mentions
		and reactions in it, so their counts go away too."""

		async def run() -> bool:
			entity = self._entity(chatId)
			if (
				thread is None
				or thread["kind"] == "savedFrom"
				or (thread["kind"] == "topic" and thread["id"] == GENERAL_TOPIC)
			):
				return await self._client.send_read_acknowledge(
					entity, max_id=maxId, clear_mentions=True, clear_reactions=True
				)
			peer = await self._client.get_input_entity(entity)
			if thread["kind"] == "topic":
				await self._client(functions.messages.ReadMentionsRequest(peer=peer, top_msg_id=thread["id"]))
				await self._client(
					functions.messages.ReadReactionsRequest(peer=peer, top_msg_id=thread["id"])
				)
			return await self._client(
				functions.messages.ReadDiscussionRequest(peer=peer, msg_id=thread["id"], read_max_id=maxId)
			)

		self._run(run(), onDone, None)

	def markUnread(self, chatId: int, onDone: OnDone, onError: OnError) -> None:
		async def run() -> bool:
			peer = await self._client.get_input_entity(self._entity(chatId))
			await self._client(
				functions.messages.MarkDialogUnreadRequest(peer=types.InputDialogPeer(peer), unread=True)
			)
			return True

		self._run(run(), onDone, onError)

	def deleteChat(self, chatId: int, onDone: OnDone, onError: OnError) -> None:
		"""Leave a group or channel, or delete a personal chat's history for the user."""

		async def run() -> bool:
			await self._client.delete_dialog(self._entity(chatId))
			self._entities.pop(chatId, None)
			return True

		self._run(run(), onDone, onError)

	def clearHistory(self, chatId: int, onDone: OnDone, onError: OnError) -> None:
		"""Clear a chat's messages for the user only; the chat stays in the list."""

		async def run() -> bool:
			entity = self._entity(chatId)
			if isinstance(entity, types.Channel):
				if entity.broadcast:
					raise TelegramError("cannotClear")
				await self._client(
					functions.channels.DeleteHistoryRequest(channel=entity, max_id=0, for_everyone=False)
				)
			else:
				peer = await self._client.get_input_entity(entity)
				while True:
					result = await self._client(
						functions.messages.DeleteHistoryRequest(
							peer=peer, max_id=0, just_clear=True, revoke=False
						)
					)
					# Telegram clears long chats a part at a time.
					if not getattr(result, "offset", 0):
						break
			return True

		self._run(run(), onDone, onError)

	def setAutoDelete(self, chatId: int, seconds: int, onDone: OnDone, onError: OnError) -> None:
		"""Messages sent in the chat from now on disappear after this many seconds; 0 turns it off."""

		async def run() -> int:
			peer = await self._client.get_input_entity(self._entity(chatId))
			await self._client(functions.messages.SetHistoryTTLRequest(peer=peer, period=seconds))
			return seconds

		self._run(run(), onDone, onError)

	def setBlocked(self, chatId: int, blocked: bool, onDone: OnDone, onError: OnError) -> None:
		async def run() -> bool:
			peer = await self._client.get_input_entity(self._entity(chatId))
			request = functions.contacts.BlockRequest if blocked else functions.contacts.UnblockRequest
			await self._client(request(id=peer))
			return blocked

		self._run(run(), onDone, onError)

	def blockedPeople(self, onDone: OnDone, onError: OnError) -> None:
		"""The people and bots the user blocked: [{id, title}]."""

		async def run() -> list[dict]:
			result = await self._client(functions.contacts.GetBlockedRequest(offset=0, limit=200))
			people = []
			for entity in list(result.users) + list(result.chats):
				peerId = utils.get_peer_id(entity)
				self._entities.setdefault(peerId, entity)
				people.append({"id": peerId, "title": _displayName(entity)})
			return people

		self._run(run(), onDone, onError)

	# Your account -----------------------------------------------------------------------------------------

	def profile(self, onDone: OnDone, onError: OnError) -> None:
		"""The user's own profile: firstName, lastName, bio, username, phone."""

		async def run() -> dict:
			full = await self._client(functions.users.GetFullUserRequest(types.InputUserSelf()))
			me = full.users[0]
			return {
				"firstName": me.first_name or "",
				"lastName": me.last_name or "",
				"username": me.username or "",
				"phone": f"+{me.phone}" if me.phone else "",
				"bio": full.full_user.about or "",
			}

		self._run(run(), onDone, onError)

	def saveProfile(self, before: dict, after: dict, onDone: OnDone, onError: OnError) -> None:
		"""Save what changed of the name, bio and username."""

		async def run() -> bool:
			if any(before[k] != after[k] for k in ("firstName", "lastName", "bio")):
				await self._client(
					functions.account.UpdateProfileRequest(
						first_name=after["firstName"], last_name=after["lastName"], about=after["bio"]
					)
				)
			if before["username"] != after["username"]:
				await self._client(functions.account.UpdateUsernameRequest(username=after["username"]))
			await self._loadMe()
			return True

		self._run(run(), onDone, onError)

	def privacy(self, onDone: OnDone, onError: OnError) -> None:
		"""Each privacy setting's value: everybody, contacts or nobody, by PRIVACY_KEYS."""

		async def run() -> dict:
			values = {}
			for name, key in PRIVACY_KEYS.items():
				result = await self._client(functions.account.GetPrivacyRequest(key=key()))
				kinds = {type(rule) for rule in result.rules}
				if types.PrivacyValueAllowAll in kinds:
					values[name] = "everybody"
				elif types.PrivacyValueAllowContacts in kinds:
					values[name] = "contacts"
				else:
					values[name] = "nobody"
			return values

		self._run(run(), onDone, onError)

	def setPrivacy(self, changes: dict, onDone: OnDone, onError: OnError) -> None:
		"""Change privacy settings: {name: everybody, contacts or nobody}. Exceptions for people are replaced."""

		async def run() -> bool:
			rules = {
				"everybody": types.InputPrivacyValueAllowAll,
				"contacts": types.InputPrivacyValueAllowContacts,
				"nobody": types.InputPrivacyValueDisallowAll,
			}
			for name, value in changes.items():
				await self._client(
					functions.account.SetPrivacyRequest(key=PRIVACY_KEYS[name](), rules=[rules[value]()])
				)
			return True

		self._run(run(), onDone, onError)

	def accountSettings(self, onDone: OnDone, onError: OnError) -> None:
		"""The account's other settings, as AccountSettingsDialog shows them.

		onDone gets {"notify": {users, chats, channels: {"on", "preview"}}, "accountTtl": days,
		"messageTtl": seconds, "sessionTtl": days, "archiveUnknown", "keepArchivedUnmuted", "hideReadTime",
		"sensitive", "sensitiveCanChange"}.
		"""

		async def run() -> dict:
			notify = {}
			now = datetime.datetime.now(datetime.UTC)
			for name, peer in NOTIFY_PEERS.items():
				result = await self._client(functions.account.GetNotifySettingsRequest(peer=peer()))
				notify[name] = {
					"on": not (result.mute_until and result.mute_until > now),
					"preview": result.show_previews is not False,
				}
			accountTtl = await self._client(functions.account.GetAccountTTLRequest())
			messageTtl = await self._client(functions.messages.GetDefaultHistoryTTLRequest())
			sessions = await self._client(functions.account.GetAuthorizationsRequest())
			privacy = await self._client(functions.account.GetGlobalPrivacySettingsRequest())
			content = await self._client(functions.account.GetContentSettingsRequest())
			return {
				"notify": notify,
				"accountTtl": accountTtl.days,
				"messageTtl": messageTtl.period,
				"sessionTtl": sessions.authorization_ttl_days,
				"archiveUnknown": bool(privacy.archive_and_mute_new_noncontact_peers),
				"keepArchivedUnmuted": bool(privacy.keep_archived_unmuted),
				"hideReadTime": bool(privacy.hide_read_marks),
				"sensitive": bool(content.sensitive_enabled),
				"sensitiveCanChange": bool(content.sensitive_can_change),
				"_privacy": privacy,
			}

		self._run(run(), onDone, onError)

	def saveAccountSettings(self, before: dict, after: dict, onDone: OnDone, onError: OnError) -> None:
		"""Send the settings that changed between two dicts from accountSettings."""

		async def run() -> bool:
			for name, peer in NOTIFY_PEERS.items():
				if after["notify"][name] != before["notify"][name]:
					wanted = after["notify"][name]
					await self._client(
						functions.account.UpdateNotifySettingsRequest(
							peer=peer(),
							settings=types.InputPeerNotifySettings(
								show_previews=wanted["preview"],
								# Unmuting takes a date in the past; None would leave the old one.
								mute_until=_UNMUTED if wanted["on"] else _MUTED_FOREVER,
							),
						)
					)
			if after["accountTtl"] != before["accountTtl"]:
				await self._client(
					functions.account.SetAccountTTLRequest(ttl=types.AccountDaysTTL(days=after["accountTtl"]))
				)
			if after["messageTtl"] != before["messageTtl"]:
				await self._client(functions.messages.SetDefaultHistoryTTLRequest(period=after["messageTtl"]))
			if after["sessionTtl"] != before["sessionTtl"]:
				await self._client(
					functions.account.SetAuthorizationTTLRequest(authorization_ttl_days=after["sessionTtl"])
				)
			names = ("archiveUnknown", "keepArchivedUnmuted", "hideReadTime")
			if any(after[name] != before[name] for name in names):
				# Sent whole, so the settings this add-on does not show stay as they were.
				privacy = before["_privacy"]
				privacy.archive_and_mute_new_noncontact_peers = after["archiveUnknown"]
				privacy.keep_archived_unmuted = after["keepArchivedUnmuted"]
				privacy.hide_read_marks = after["hideReadTime"]
				await self._client(functions.account.SetGlobalPrivacySettingsRequest(settings=privacy))
			if after["sensitive"] != before["sensitive"] and before["sensitiveCanChange"]:
				await self._client(
					functions.account.SetContentSettingsRequest(sensitive_enabled=after["sensitive"])
				)
			return True

		self._run(run(), onDone, onError)

	def devices(self, onDone: OnDone, onError: OnError) -> None:
		"""Where the account is logged in: [{hash, name, app, place, active, current}]."""

		async def run() -> list[dict]:
			result = await self._client(functions.account.GetAuthorizationsRequest())
			return [
				{
					"hash": a.hash,
					"name": " ".join(filter(None, (a.device_model, a.platform, a.system_version))),
					"app": " ".join(filter(None, (a.app_name, a.app_version))),
					"place": ", ".join(filter(None, (a.region, a.country))),
					"active": _timestamp(a.date_active),
					"current": bool(a.current),
				}
				for a in result.authorizations
			]

		self._run(run(), onDone, onError)

	def endDevice(self, deviceHash: int, onDone: OnDone, onError: OnError) -> None:
		"""Log out another device."""

		async def run() -> bool:
			await self._client(functions.account.ResetAuthorizationRequest(hash=deviceHash))
			return True

		self._run(run(), onDone, onError)

	# Finding chats ----------------------------------------------------------------------------------------

	def resolve(self, text: str, onDone: OnDone, onError: OnError) -> None:
		"""A chat from a phone number, @username or t.me link.

		onDone gets a chat dict, or {"invite": hash, "title", "members", "kind"} for an invite link to a group
		or channel the user is not in, which joinInvite then joins.
		"""

		async def run() -> dict:
			query = text.strip()
			link = query.split("://", 1)[-1]
			for prefix in ("www.", "t.me/", "telegram.me/", "telegram.dog/"):
				if link.lower().startswith(prefix):
					link = link[len(prefix) :]
			inviteHash = ""
			if link.startswith("+") and not link[1:].isdigit():
				inviteHash = link[1:]
			elif link.lower().startswith("joinchat/"):
				inviteHash = link.split("/", 1)[1]
			if inviteHash:
				inviteHash = inviteHash.split("?")[0].strip("/")
				invite = await self._client(functions.messages.CheckChatInviteRequest(hash=inviteHash))
				if isinstance(invite, (types.ChatInviteAlready, types.ChatInvitePeek)):
					return await self._chatFromEntity(invite.chat)
				return {
					"invite": inviteHash,
					"title": invite.title,
					"members": invite.participants_count,
					"kind": "channel" if invite.broadcast else "group",
					"needsApproval": bool(invite.request_needed),
				}
			digits = "".join(c for c in query if c.isdigit())
			if query.startswith("+") or (digits and len(digits) >= 7 and digits == query.replace(" ", "")):
				result = await self._client(functions.contacts.ResolvePhoneRequest(phone=digits))
				return await self._chatFromEntity(result.users[0])
			username = link.lstrip("@").split("/")[0].split("?")[0]
			# Asked of Telegram directly: Telethon's get_entity turns "no such username" into a ValueError.
			found = await self._client(functions.contacts.ResolveUsernameRequest(username=username))
			for entity in [*found.users, *found.chats]:
				if utils.get_peer_id(entity) == utils.get_peer_id(found.peer):
					return await self._chatFromEntity(entity)
			raise errors.UsernameNotOccupiedError(request=None)

		self._run(run(), onDone, onError)

	def joinInvite(self, inviteHash: str, onDone: OnDone, onError: OnError) -> None:
		async def run() -> dict:
			updates = await self._client(functions.messages.ImportChatInviteRequest(hash=inviteHash))
			return await self._chatFromEntity(updates.chats[0])

		self._run(run(), onDone, onError)

	def join(self, chatId: int, onDone: OnDone, onError: OnError) -> None:
		"""Join a public group or channel, such as one opened from its link."""

		async def run() -> dict:
			entity = self._entity(chatId)
			await self._client(functions.channels.JoinChannelRequest(entity))
			return await self._chatFromEntity(await self._client.get_entity(entity))

		self._run(run(), onDone, onError)

	async def _chatFromEntity(self, entity: Any) -> dict:
		peerId = utils.get_peer_id(entity)
		self._entities[peerId] = entity
		chat = {
			"id": peerId,
			"title": _displayName(entity),
			"username": getattr(entity, "username", None) or "",
			"kind": _chatKind(entity),
			"unread": 0,
			"canSend": _canSend(entity),
			"members": getattr(entity, "participants_count", None),
			"forum": bool(getattr(entity, "forum", False)),
			"joined": not getattr(entity, "left", False),
			"admin": _isAdmin(entity),
			"last": None,
		}
		chat.update(self._presence(entity))
		return chat

	# Messages ---------------------------------------------------------------------------------------------

	def loadMessages(
		self,
		chatId: int,
		beforeId: int,
		thread: dict | None,
		onDone: OnDone,
		onError: OnError,
		aroundId: int = 0,
	) -> None:
		"""Up to MESSAGES_TO_LOAD messages before beforeId (0: the newest), oldest first.

		With aroundId, a found message with some before it and every newer one up to AROUND_NEWER, to go to it.

		:param thread: None for the whole chat; {"kind": "topic", "id": topic} for one topic of a group with
			topics; {"kind": "comments", "id": post} for the comments on a channel's post; {"kind": "savedFrom",
			"id": chat} for the Saved Messages that came from one chat.
		"""

		async def run() -> list[dict]:
			entity = self._entity(chatId)
			replyTo = thread["id"] if thread and thread["id"] != GENERAL_TOPIC else None
			if thread and thread["kind"] == "savedFrom":
				found = await self._savedHistory(thread["id"], beforeId)
			elif aroundId:
				# Ids only grow, so "before aroundId + 1" takes the found message and those before it.
				older = await self._client.get_messages(
					entity, limit=AROUND_OLDER, offset_id=aroundId + 1, reply_to=replyTo
				)
				newer = await self._client.get_messages(
					entity, limit=AROUND_NEWER, min_id=aroundId, reverse=True, reply_to=replyTo
				)
				found = list(reversed(list(newer))) + list(older)
			elif thread is None:
				found = await self._client.get_messages(entity, limit=MESSAGES_TO_LOAD, offset_id=beforeId)
			elif thread["kind"] == "topic" and thread["id"] == GENERAL_TOPIC:
				# The General topic has no thread of its own: its messages are those of no other topic.
				found = []
				async for message in self._client.iter_messages(entity, limit=400, offset_id=beforeId):
					if _topicOf(message) == GENERAL_TOPIC:
						found.append(message)
						if len(found) >= MESSAGES_TO_LOAD:
							break
			else:
				found = await self._client.get_messages(
					entity, limit=MESSAGES_TO_LOAD, offset_id=beforeId, reply_to=thread["id"]
				)
			found = [m for m in found if m is not None]
			found.reverse()
			byId = {m.id: m for m in found}
			missing = sorted({q for m in found if (q := _quotedId(m)) and q not in byId})
			if missing and found:
				try:
					source = found[0].chat or entity
					for replied in await self._client.get_messages(source, ids=missing):
						if replied is not None:
							byId[replied.id] = replied
				except Exception:  # noqa: BLE001 - the messages show without what they answer
					_debug("the messages show without what they answer")
			return [await self._messageDict(m, chatId, byId=byId) for m in found]

		self._run(run(), onDone, onError)

	def loadTopics(self, chatId: int, onDone: OnDone, onError: OnError) -> None:
		"""The topics of a group with topics, as Telegram lists them: pinned first, then the newest."""

		async def run() -> list[dict]:
			peer = await self._client.get_input_entity(self._entity(chatId))
			result = await self._client(
				functions.messages.GetForumTopicsRequest(
					peer=peer, offset_date=None, offset_id=0, offset_topic=0, limit=100
				)
			)
			lastMessages = {m.id: m for m in result.messages}
			topics = []
			for topic in result.topics:
				if not isinstance(topic, types.ForumTopic):
					continue
				last = lastMessages.get(topic.top_message)
				topics.append(
					{
						"id": topic.id,
						"title": topic.title,
						"unread": topic.unread_count,
						"mentions": topic.unread_mentions_count,
						"pinned": bool(topic.pinned),
						"closed": bool(topic.closed),
						"muted": _isMuted(topic.notify_settings),
						"last": await self._messageDict(last, chatId, withReply=False) if last else None,
					}
				)
			return topics

		self._run(run(), onDone, onError)

	async def _messageDict(
		self,
		message: Any,
		chatId: int,
		withReply: bool = True,
		byId: dict[int, Any] | None = None,
	) -> dict:
		# Comments on a channel's post are in the channel's discussion group, a chat of their own.
		chatId = message.chat_id or chatId
		if message.chat is not None:
			self._entities.setdefault(chatId, message.chat)
		self._messages[(chatId, message.id)] = message
		sender = message.sender
		if sender is None and message.sender_id is not None:
			try:
				sender = await message.get_sender()
			except Exception:  # noqa: BLE001 - shown as Unknown
				sender = None
		result = {
			"id": message.id,
			"chatId": chatId,
			"out": bool(message.out),
			"sender": _displayName(sender) if sender is not None else _displayName(message.chat),
			"senderId": message.sender_id,
			"post": bool(message.post),
			"text": message.message or "",
			"markedText": markedText(message.message or "", message.entities),
			"date": _timestamp(message.date),
			"edited": bool(message.edit_date) and not getattr(message, "edit_hide", False),
			"views": message.views if message.post else None,
			"kind": "text",
			"read": message.out and message.id <= self._readOutbox.get(chatId, 0),
			"pinned": bool(getattr(message, "pinned", False)),
			"topicId": _topicOf(message),
		}
		replies = getattr(message, "replies", None)
		if replies is not None and replies.comments:
			result["comments"] = replies.replies
		if isinstance(message, types.MessageService):
			self._describeAction(message, result)
		else:
			self._describeMedia(message, result)
		if message.fwd_from:
			result["forwarded"] = True
			result["forwardFrom"] = await self._forwardName(message)
		markup = message.reply_markup
		if isinstance(markup, types.ReplyInlineMarkup):
			result["buttons"] = [[button.text for button in row.buttons] for row in markup.rows]
		reactions = getattr(message, "reactions", None)
		if reactions and reactions.results:
			result["reactions"] = [
				(getattr(r.reaction, "emoticon", "?"), r.count, r.chosen_order is not None)
				for r in reactions.results
			]
		quotedId = _quotedId(message)
		if withReply and quotedId:
			replied = (byId or {}).get(quotedId) or self._messages.get((chatId, quotedId))
			if replied is None and byId is None:
				try:
					replied = await message.get_reply_message()
				except Exception:  # noqa: BLE001 - shown without what it answers
					replied = None
			if replied is not None:
				result["replyTo"] = await self._messageDict(replied, chatId, withReply=False)
		return result

	async def _forwardName(self, message: Any) -> str:
		forward = message.forward
		if forward is None:
			return ""
		if getattr(forward, "from_name", None):
			return forward.from_name
		for entity in (forward.sender, forward.chat):
			if entity is not None:
				return _displayName(entity)
		return ""

	def _describeAction(self, message: Any, result: dict) -> None:
		action = message.action
		result["kind"] = "service"
		result["action"] = _ACTIONS.get(type(action), "other")
		userIds = list(getattr(action, "users", None) or [])
		if getattr(action, "user_id", None):
			userIds.append(action.user_id)
		# The people a notice names come with the message.
		entities = message.action_entities or []
		if result["action"] in ("add", "remove") and userIds == [message.sender_id]:
			result["action"] = "join" if result["action"] == "add" else "leave"
		result["users"] = [name for name in (_displayName(e) for e in entities) if name]
		result["title"] = getattr(action, "title", "") or ""
		if isinstance(action, types.MessageActionPhoneCall):
			result["duration"] = action.duration or 0
			result["missed"] = isinstance(action.reason, types.PhoneCallDiscardReasonMissed)

	@staticmethod
	def _describeMedia(message: Any, result: dict) -> None:
		media = message.media
		if media is None or isinstance(media, types.MessageMediaWebPage):
			return
		file = message.file
		if message.photo:
			result["kind"] = "photo"
		elif message.sticker:
			result["kind"] = "sticker"
			result["emoji"] = (file.emoji if file else "") or ""
		elif message.gif:
			result["kind"] = "gif"
		elif message.video_note:
			result["kind"] = "videoNote"
		elif message.voice:
			result["kind"] = "voice"
		elif message.video:
			result["kind"] = "video"
		elif message.audio:
			result["kind"] = "audio"
		elif message.document:
			result["kind"] = "document"
		elif isinstance(media, types.MessageMediaPoll):
			result["kind"] = "poll"
			poll = media.poll
			result["pollQuestion"] = _pollText(poll.question)
			result["pollMultiple"] = bool(poll.multiple_choice)
			result["pollQuiz"] = bool(poll.quiz)
			result["pollClosed"] = bool(poll.closed)
			counts = {}
			if media.results and media.results.results:
				counts = {r.option: r for r in media.results.results}
			result["pollTotal"] = (media.results.total_voters if media.results else 0) or 0
			result["pollOptions"] = [
				{
					"text": _pollText(answer.text),
					"votes": getattr(counts.get(answer.option), "voters", None),
					"chosen": bool(getattr(counts.get(answer.option), "chosen", False)),
					"correct": bool(getattr(counts.get(answer.option), "correct", False)),
				}
				for answer in poll.answers
			]
		elif isinstance(media, (types.MessageMediaGeo, types.MessageMediaGeoLive, types.MessageMediaVenue)):
			result["kind"] = "location"
		elif isinstance(media, types.MessageMediaContact):
			result["kind"] = "contact"
			result["contactName"] = " ".join(filter(None, (media.first_name, media.last_name)))
		else:
			result["kind"] = "unsupported"
		if file is not None and result["kind"] not in ("photo", "poll", "location", "contact"):
			result["fileName"] = file.name or ""
			result["duration"] = file.duration or 0
			if result["kind"] == "audio" and not result["fileName"]:
				result["fileName"] = " - ".join(filter(None, (file.performer, file.title)))
		result["hasFile"] = result["kind"] not in ("poll", "location", "contact", "unsupported")

	async def _savedHistory(self, peerId: int, beforeId: int) -> list:
		"""Saved Messages that came from one chat, newest first, as get_messages gives them."""
		peer = await self._client.get_input_entity(self._entity(peerId))
		result = await self._client(
			functions.messages.GetSavedHistoryRequest(
				peer=peer,
				offset_id=beforeId,
				offset_date=None,
				add_offset=0,
				limit=MESSAGES_TO_LOAD,
				max_id=0,
				min_id=0,
				hash=0,
			)
		)
		entities = {utils.get_peer_id(e): e for e in [*result.users, *result.chats]}
		found = []
		for message in result.messages:
			if isinstance(message, types.Message | types.MessageService):
				# What Telethon's get_messages does, so sender and chat work as for any message.
				message._finish_init(self._client, entities, None)
				found.append(message)
		return found

	def savedDialogs(self, onDone: OnDone, onError: OnError) -> None:
		"""The chats the user saved messages from, newest first: [{"id", "title", "kind"}]."""

		async def run() -> list[dict]:
			result = await self._client(
				functions.messages.GetSavedDialogsRequest(
					offset_date=None, offset_id=0, offset_peer=types.InputPeerEmpty(), limit=100, hash=0
				)
			)
			entities = {utils.get_peer_id(e): e for e in [*result.users, *result.chats]}
			chats = []
			for dialog in getattr(result, "dialogs", []):
				peerId = utils.get_peer_id(dialog.peer)
				entity = entities.get(peerId)
				if entity is None:
					continue
				self._entities.setdefault(peerId, entity)
				chats.append({"id": peerId, "title": _displayName(entity), "kind": _chatKind(entity)})
			return chats

		self._run(run(), onDone, onError)

	@staticmethod
	def _target(thread: dict | None, replyTo: int | None) -> dict:
		"""Where a message goes: an answer to a message, a topic, or a comment on a channel's post."""
		if thread is None:
			return {"reply_to": replyTo}
		if thread["kind"] == "comments" and not replyTo:
			return {"comment_to": thread["id"]}
		if thread["kind"] == "topic" and not replyTo and thread["id"] != GENERAL_TOPIC:
			return {"reply_to": thread["id"]}
		return {"reply_to": replyTo}

	def sendText(
		self,
		chatId: int,
		text: str,
		replyTo: int | None,
		thread: dict | None,
		onDone: OnDone,
		onError: OnError,
		mentioned: list[tuple[str, int]] = (),
		silent: bool = False,
		schedule: float = 0,
	) -> None:
		"""Send text, with Telegram Desktop's marks for formatting (see formatText).

		In comments, chatId is the channel; an answer to a comment goes to the comment's chat.

		:param mentioned: (name, user id) of people put in by name; for people with a username, "@username" in
			the text is enough.
		"""

		async def run() -> dict:
			clean, entities = formatText(text)
			for offset, length, userId in suggestions.mentionEntities(clean, list(mentioned)):
				user = await self._client.get_input_entity(self._people.get(userId, userId))
				entities.append(types.InputMessageEntityMentionName(offset, length, user_id=user))
			sent = await self._client.send_message(
				self._entity(chatId),
				clean,
				formatting_entities=entities or None,
				silent=silent or None,
				schedule=datetime.datetime.fromtimestamp(schedule, datetime.UTC) if schedule else None,
				**self._target(thread, replyTo),
			)
			return await self._messageDict(sent, chatId)

		self._run(run(), onDone, onError)

	def sendFile(
		self,
		chatId: int,
		path: str,
		caption: str,
		replyTo: int | None,
		thread: dict | None,
		onDone: OnDone,
		onError: OnError,
		onProgress: OnProgress | None = None,
	) -> None:
		async def run() -> dict:
			target = self._target(thread, replyTo)
			entity = self._entity(chatId)
			if "comment_to" in target:
				# send_file has no comment_to: the comment goes to the post's thread in the discussion group.
				discussion = await self._client(
					functions.messages.GetDiscussionMessageRequest(
						peer=await self._client.get_input_entity(entity), msg_id=target["comment_to"]
					)
				)
				root = discussion.messages[0]
				entity, target = root.peer_id, {"reply_to": root.id}
			sent = await self._client.send_file(
				entity, path, caption=caption, progress_callback=onProgress, **target
			)
			return await self._messageDict(sent, chatId)

		self._run(run(), onDone, onError)

	def sendVoice(
		self,
		chatId: int,
		path: str,
		duration: float,
		waveform: list[int],
		replyTo: int | None,
		thread: dict | None,
		onDone: OnDone,
		onError: OnError,
	) -> None:
		"""Send an Ogg Opus file as a voice message, with its length and the waveform Telegram shows."""

		async def run() -> dict:
			target = self._target(thread, replyTo)
			entity = self._entity(chatId)
			if "comment_to" in target:
				discussion = await self._client(
					functions.messages.GetDiscussionMessageRequest(
						peer=await self._client.get_input_entity(entity), msg_id=target["comment_to"]
					)
				)
				root = discussion.messages[0]
				entity, target = root.peer_id, {"reply_to": root.id}
			attribute = types.DocumentAttributeAudio(
				duration=max(1, round(duration)), voice=True, waveform=utils.encode_waveform(bytes(waveform))
			)
			sent = await self._client.send_file(
				entity, path, voice_note=True, attributes=[attribute], mime_type="audio/ogg", **target
			)
			return await self._messageDict(sent, chatId)

		self._run(run(), onDone, onError)

	def editText(self, chatId: int, messageId: int, text: str, onDone: OnDone, onError: OnError) -> None:
		async def run() -> dict:
			clean, entities = formatText(text)
			edited = await self._client.edit_message(
				self._entity(chatId), messageId, clean, formatting_entities=entities or None
			)
			return await self._messageDict(edited, chatId)

		self._run(run(), onDone, onError)

	def deleteMessages(
		self, chatId: int, ids: list[int], forEveryone: bool, onDone: OnDone, onError: OnError
	) -> None:
		async def run() -> list[int]:
			await self._client.delete_messages(self._entity(chatId), ids, revoke=forEveryone)
			for messageId in ids:
				self._messages.pop((chatId, messageId), None)
			return ids

		self._run(run(), onDone, onError)

	def forward(
		self, fromChatId: int, ids: list[int], toChatId: int, onDone: OnDone, onError: OnError
	) -> None:
		async def run() -> int:
			await self._client.forward_messages(self._entity(toChatId), ids, self._entity(fromChatId))
			return toChatId

		self._run(run(), onDone, onError)

	def saveToSaved(self, chatId: int, messageId: int, onDone: OnDone, onError: OnError) -> None:
		"""Forward a message to the user's Saved Messages."""

		async def run() -> bool:
			await self._client.forward_messages("me", [messageId], self._entity(chatId))
			return True

		self._run(run(), onDone, onError)

	def messageLink(self, chatId: int, messageId: int, onDone: OnDone, onError: OnError) -> None:
		"""A t.me link to a message in a channel or supergroup; others have none (code noLink)."""

		async def run() -> str:
			entity = self._entity(chatId)
			if not isinstance(entity, types.Channel):
				raise TelegramError("noLink")
			result = await self._client(
				functions.channels.ExportMessageLinkRequest(channel=entity, id=messageId)
			)
			return result.link

		self._run(run(), onDone, onError)

	def searchEverywhere(self, query: str, onDone: OnDone, onError: OnError) -> None:
		"""Messages with these words in all the user's chats, newest first; each has chatTitle and chatKind."""

		async def run() -> list[dict]:
			found = await self._client.get_messages(None, search=query, limit=SEARCH_RESULTS)
			results = []
			for message in found:
				if message is None:
					continue
				chatId = utils.get_peer_id(message.peer_id)
				chat = message.chat
				if chat is not None:
					self._entities.setdefault(chatId, chat)
				item = await self._messageDict(message, chatId, withReply=False)
				item["chatTitle"] = _displayName(chat) if chat is not None else str(chatId)
				results.append(item)
			return results

		self._run(run(), onDone, onError)

	def download(
		self,
		chatId: int,
		messageId: int,
		folder: str,
		onDone: OnDone,
		onError: OnError,
		onProgress: OnProgress | None = None,
	) -> None:
		"""Download a message's file into the folder; onDone gets the file's path."""

		async def run() -> str:
			message = self._messages.get((chatId, messageId))
			if message is None:
				message = await self._client.get_messages(self._entity(chatId), ids=messageId)
			if message is None or message.media is None:
				raise TelegramError("notFound")
			os.makedirs(folder, exist_ok=True)
			path = await self._client.download_media(message, file=folder, progress_callback=onProgress)
			if not path:
				raise TelegramError("notFound")
			return path

		self._run(run(), onDone, onError)

	def pressButton(
		self, chatId: int, messageId: int, row: int, column: int, onDone: OnDone, onError: OnError
	) -> None:
		"""Press one of a bot's buttons under a message; onDone gets the bot's answer, if it showed one."""

		async def run() -> str:
			message = self._messages.get((chatId, messageId))
			if message is None:
				raise TelegramError("notFound")
			answer = await message.click(row, column)
			return getattr(answer, "message", "") or ""

		self._run(run(), onDone, onError)

	def react(self, chatId: int, messageId: int, emoji: str, onDone: OnDone, onError: OnError) -> None:
		"""React to a message with an emoji, or take the reaction back with ""."""

		async def run() -> bool:
			peer = await self._client.get_input_entity(self._entity(chatId))
			reaction = [types.ReactionEmoji(emoticon=emoji)] if emoji else []
			await self._client(
				functions.messages.SendReactionRequest(peer=peer, msg_id=messageId, reaction=reaction)
			)
			return True

		self._run(run(), onDone, onError)

	def vote(self, chatId: int, messageId: int, choices: list[int], onDone: OnDone, onError: OnError) -> None:
		"""Vote in a poll for the options at these positions; none takes the vote back."""

		async def run() -> dict:
			message = self._messages.get((chatId, messageId))
			if message is None or not isinstance(message.media, types.MessageMediaPoll):
				raise TelegramError("notFound")
			answers = message.media.poll.answers
			peer = await self._client.get_input_entity(self._entity(chatId))
			await self._client(
				functions.messages.SendVoteRequest(
					peer=peer, msg_id=messageId, options=[answers[i].option for i in choices]
				)
			)
			updated = await self._client.get_messages(self._entity(chatId), ids=messageId)
			return await self._messageDict(updated or message, chatId)

		self._run(run(), onDone, onError)

	def setMessagePinned(
		self, chatId: int, messageId: int, pinned: bool, onDone: OnDone, onError: OnError
	) -> None:
		async def run() -> bool:
			if pinned:
				await self._client.pin_message(self._entity(chatId), messageId, notify=False)
			else:
				await self._client.unpin_message(self._entity(chatId), messageId)
			return pinned

		self._run(run(), onDone, onError)

	def sendTyping(self, chatId: int) -> None:
		"""Show "typing…" to the others in the chat for a few seconds."""

		async def run() -> None:
			peer = await self._client.get_input_entity(self._entity(chatId))
			await self._client(
				functions.messages.SetTypingRequest(peer=peer, action=types.SendMessageTypingAction())
			)

		self._run(run(), None, None)

	def chatInfo(self, chatId: int, onDone: OnDone, onError: OnError) -> None:
		"""Lines about a person or group: username, phone, bio or description, members."""

		async def run() -> list[str]:
			entity = self._entity(chatId)
			lines: list[str] = []
			if isinstance(entity, types.User):
				full = await self._client(functions.users.GetFullUserRequest(entity))
				if entity.username:
					lines.append(f"@{entity.username}")
				if entity.phone:
					lines.append(f"+{entity.phone}")
				if full.full_user.about:
					lines.append(full.full_user.about)
			elif isinstance(entity, types.Channel):
				full = await self._client(functions.channels.GetFullChannelRequest(entity))
				if entity.username:
					lines.append(f"t.me/{entity.username}")
				if full.full_chat.about:
					lines.append(full.full_chat.about)
				if full.full_chat.participants_count:
					lines.append(str(full.full_chat.participants_count))
			elif isinstance(entity, types.Chat):
				full = await self._client(functions.messages.GetFullChatRequest(entity.id))
				if full.full_chat.about:
					lines.append(full.full_chat.about)
			return lines

		self._run(run(), onDone, onError)

	def sharedCounts(self, chatId: int, onDone: OnDone, onError: OnError) -> None:
		"""How many photos and videos, files, links, music, voice messages and GIFs a chat has, by kind."""

		async def run() -> dict[str, int]:
			kinds = list(SHARED_FILTERS)
			counters = await self._client(
				functions.messages.GetSearchCountersRequest(
					peer=await self._client.get_input_entity(self._entity(chatId)),
					filters=[SHARED_FILTERS[kind]() for kind in kinds],
				)
			)
			byFilter = {type(counter.filter): counter.count for counter in counters}
			return {kind: byFilter.get(SHARED_FILTERS[kind], 0) for kind in kinds}

		self._run(run(), onDone, onError)

	def sharedMedia(self, chatId: int, kind: str, offsetId: int, onDone: OnDone, onError: OnError) -> None:
		"""A chat's messages of one kind (see SHARED_FILTERS), newest first, SHARED_PAGE at a time, older than
		offsetId when it is not 0."""

		async def run() -> list[dict]:
			found = await self._client.get_messages(
				self._entity(chatId), limit=SHARED_PAGE, offset_id=offsetId, filter=SHARED_FILTERS[kind]
			)
			return [await self._messageDict(m, chatId, withReply=False) for m in found if m is not None]

		self._run(run(), onDone, onError)

	def commonChats(self, userId: int, onDone: OnDone, onError: OnError) -> None:
		"""The groups and channels the user shares with someone, as chat dicts."""

		async def run() -> list[dict]:
			user = utils.get_input_user(await self._client.get_input_entity(self._entity(userId)))
			found = await self._client(
				functions.messages.GetCommonChatsRequest(user_id=user, max_id=0, limit=100)
			)
			return [await self._chatFromEntity(chat) for chat in found.chats]

		self._run(run(), onDone, onError)

	def searchMessages(
		self, chatId: int, query: str, thread: dict | None, onDone: OnDone, onError: OnError
	) -> None:
		"""Messages in a chat, topic or comments containing the words, newest first."""

		async def run() -> list[dict]:
			entity = self._entity(chatId)
			replyTo = thread["id"] if thread and thread["id"] != GENERAL_TOPIC else None
			found = await self._client.get_messages(
				entity, search=query, limit=SEARCH_RESULTS, reply_to=replyTo
			)
			return [await self._messageDict(m, chatId, withReply=False) for m in found if m is not None]

		self._run(run(), onDone, onError)

	def loadFolders(self, onDone: OnDone, onError: OnError) -> None:
		"""The user's chat folders, as Telegram's apps show them above the chats; see messageText.inFolder."""

		async def run() -> list[dict]:
			result = await self._client(functions.messages.GetDialogFiltersRequest())
			folders = []
			for item in getattr(result, "filters", result):
				if not isinstance(item, types.DialogFilter | types.DialogFilterChatlist):
					continue
				title = getattr(item.title, "text", item.title)

				def ids(peers: list) -> list[int]:
					return [utils.get_peer_id(p) for p in peers if not isinstance(p, types.InputPeerEmpty)]

				folders.append(
					{
						"id": item.id,
						"title": title,
						"pinned": ids(item.pinned_peers),
						"include": ids(item.include_peers),
						"exclude": ids(getattr(item, "exclude_peers", [])),
						"contacts": bool(getattr(item, "contacts", False)),
						"nonContacts": bool(getattr(item, "non_contacts", False)),
						"groups": bool(getattr(item, "groups", False)),
						"channels": bool(getattr(item, "broadcasts", False)),
						"bots": bool(getattr(item, "bots", False)),
						"excludeMuted": bool(getattr(item, "exclude_muted", False)),
						"excludeRead": bool(getattr(item, "exclude_read", False)),
						"excludeArchived": bool(getattr(item, "exclude_archived", False)),
					}
				)
			return folders

		self._run(run(), onDone, onError)

	def botCommands(self, chatId: int, onDone: OnDone, onError: OnError) -> None:
		"""The commands of a bot, or of the bots in a group: [{"command", "description"}].

		In a group with more than one bot, each command carries its bot's username, as Telegram's apps send it.
		"""

		async def run() -> list[dict]:
			entity = self._entity(chatId)
			if isinstance(entity, types.User):
				if not entity.bot:
					return []
				full = await self._client(functions.users.GetFullUserRequest(entity))
				infos, users = [full.full_user.bot_info], {entity.id: entity}
			elif isinstance(entity, types.Channel):
				full = await self._client(functions.channels.GetFullChannelRequest(entity))
				infos, users = full.full_chat.bot_info, {u.id: u for u in full.users}
			elif isinstance(entity, types.Chat):
				full = await self._client(functions.messages.GetFullChatRequest(entity.id))
				infos, users = full.full_chat.bot_info, {u.id: u for u in full.users}
			else:
				return []
			infos = [info for info in infos if info and info.commands]
			commands = []
			for info in infos:
				username = getattr(users.get(info.user_id), "username", None)
				suffix = f"@{username}" if len(infos) > 1 and username else ""
				commands.extend(
					{"command": c.command + suffix, "description": c.description} for c in info.commands
				)
			return commands

		self._run(run(), onDone, onError)

	def members(self, chatId: int, query: str, onDone: OnDone, onError: OnError) -> None:
		"""People in a group to mention, found by name or username: [{"id", "name", "username"}]."""

		async def run() -> list[dict]:
			entity = self._entity(chatId)
			if not isinstance(entity, types.Channel | types.Chat):
				return []
			people = await self._client.get_participants(entity, search=query, limit=50)
			found = []
			for person in people:
				if person.is_self or person.deleted:
					continue
				self._people[person.id] = person
				found.append(
					{"id": person.id, "name": _displayName(person), "username": person.username or ""}
				)
			return found

		self._run(run(), onDone, onError)

	def searchPeople(self, query: str, onDone: OnDone, onError: OnError) -> None:
		"""People, groups, channels and bots by name or @username, for starting a chat."""

		async def run() -> list[dict]:
			found = await self._client(functions.contacts.SearchRequest(q=query, limit=30))
			results = []
			for entity in list(found.users) + list(found.chats):
				peerId = utils.get_peer_id(entity)
				self._entities.setdefault(peerId, entity)
				results.append(
					{
						"id": peerId,
						"title": _displayName(entity),
						"username": getattr(entity, "username", None) or "",
						"kind": _chatKind(entity),
					}
				)
			return results

		self._run(run(), onDone, onError)

	# Calls ------------------------------------------------------------------------------------------------

	def startCall(
		self, userId: int, name: str, devices: tuple[str, str], onDone: OnDone, onError: OnError
	) -> None:
		"""Call someone; how it goes comes as "call" events. devices: the microphone's name and speaker's id."""
		self._run(self.calls.start(userId, name, *devices), onDone, onError)

	def acceptCall(self, devices: tuple[str, str], onDone: OnDone, onError: OnError) -> None:
		self._run(self.calls.accept(*devices), onDone, onError)

	def hangUpCall(self, onDone: OnDone, onError: OnError) -> None:
		self._run(self.calls.hangUp(), onDone, onError)

	def muteCall(self, muted: bool, onDone: OnDone, onError: OnError) -> None:
		"""onDone gets whether the microphone is now off."""
		self._run(self.calls.setMuted(muted), onDone, onError)

	def callDevices(self, devices: tuple[str, str], onDone: OnDone, onError: OnError) -> None:
		self._run(self.calls.changeDevices(*devices), onDone, onError)

	def callHistory(self, onDone: OnDone, onError: OnError) -> None:
		"""The last calls, newest first: userId, name, outgoing, missed, duration (seconds) and date."""

		async def run() -> list[dict]:
			found = await self._client(
				functions.messages.SearchRequest(
					peer=types.InputPeerEmpty(),
					q="",
					filter=types.InputMessagesFilterPhoneCalls(),
					min_date=None,
					max_date=None,
					offset_id=0,
					add_offset=0,
					limit=100,
					max_id=0,
					min_id=0,
					hash=0,
				)
			)
			users = {user.id: user for user in found.users}
			calls = []
			for message in found.messages:
				action = getattr(message, "action", None)
				if not isinstance(action, types.MessageActionPhoneCall):
					continue
				userId = utils.get_peer_id(message.peer_id)
				user = users.get(userId)
				if user is not None:
					self._entities.setdefault(userId, user)
				calls.append(
					{
						"userId": userId,
						"name": _displayName(user) if user is not None else str(userId),
						"outgoing": bool(message.out),
						"missed": isinstance(
							action.reason,
							(types.PhoneCallDiscardReasonMissed, types.PhoneCallDiscardReasonBusy),
						)
						and not action.duration,
						"duration": action.duration or 0,
						"video": bool(action.video),
						"date": message.date.timestamp() if message.date else 0,
					}
				)
			return calls

		self._run(run(), onDone, onError)

	# Reading faster: pinned messages, unread mentions and reactions, who read and reacted --------------

	def _topMessage(self, thread: dict | None) -> int | None:
		return (
			thread["id"] if thread and thread["kind"] == "topic" and thread["id"] != GENERAL_TOPIC else None
		)

	def pinnedMessages(self, chatId: int, thread: dict | None, onDone: OnDone, onError: OnError) -> None:
		"""The messages pinned in a chat or topic, newest first."""

		async def run() -> list[dict]:
			found = await self._client.get_messages(
				self._entity(chatId),
				limit=100,
				filter=types.InputMessagesFilterPinned(),
				reply_to=self._topMessage(thread),
			)
			return [await self._messageDict(m, chatId, withReply=False) for m in found if m is not None]

		self._run(run(), onDone, onError)

	def inlineQuery(self, chatId: int, bot: str, query: str, onDone: OnDone, onError: OnError) -> None:
		"""Ask an inline bot (@gif, @wiki and so on): [{"key", "title", "description", "type"}]. A result is
		sent with sendInline and its key; keys are kept until the next query."""

		async def run() -> list[dict]:
			found = await self._client.inline_query(bot, query, entity=self._entity(chatId))
			self._inlineResults = {}
			results = []
			for index, result in enumerate(found[: suggestions.LIMIT]):
				key = f"{index}:{result.result.id}"
				self._inlineResults[key] = result
				results.append(
					{
						"key": key,
						"title": result.title or "",
						"description": result.description or "",
						"type": result.type or "",
					}
				)
			return results

		self._run(run(), onDone, onError)

	def sendInline(
		self, chatId: int, key: str, thread: dict | None, onDone: OnDone, onError: OnError
	) -> None:
		"""Send one of the last inline bot's results in the chat, or the topic."""

		async def run() -> bool:
			result = self._inlineResults.get(key)
			if result is None:
				raise TelegramError("notFound")
			await result.click(self._entity(chatId), reply_to=self._topMessage(thread))
			return True

		self._run(run(), onDone, onError)

	def exportChat(
		self,
		chatId: int,
		path: str,
		header: str,
		line: Callable[[dict], str],
		onProgress: Callable[[int], None],
		onDone: OnDone,
		onError: OnError,
	) -> None:
		"""Write the whole chat to a UTF-8 text file, oldest first, one message per line as line() says.
		onProgress gets how many are written every EXPORT_PROGRESS messages; onDone how many in all."""

		async def run() -> int:
			entity = self._entity(chatId)
			lines = [header, ""]
			async for message in self._client.iter_messages(entity, reverse=True):
				if isinstance(message, types.MessageService) and not getattr(message, "action", None):
					continue
				lines.append(line(await self._messageDict(message, chatId, withReply=False)))
				count = len(lines) - 2
				if count % EXPORT_PROGRESS == 0:
					self._dispatch(onProgress, count)
			await asyncio.to_thread(_writeText, path, lines)
			count = len(lines) - 2
			return count

		self._run(run(), onDone, onError)

	def transcribe(self, chatId: int, messageId: int, onDone: OnDone, onError: OnError) -> None:
		"""A voice message or round video as text, by Telegram: {"text", "triesLeft"}. Premium has it without
		limit; others get a few tries a week (triesLeft, None with Premium). Telegram may need a while: the text
		then comes in an update."""

		async def run() -> dict:
			peer = await self._client.get_input_entity(self._entity(chatId))
			result = await self._client(
				functions.messages.TranscribeAudioRequest(peer=peer, msg_id=messageId)
			)
			text = result.text
			if result.pending:
				text = self._transcribed.pop(result.transcription_id, None)
				if text is None:
					waiting = asyncio.get_running_loop().create_future()
					self._transcriptions[result.transcription_id] = waiting
					try:
						text = await asyncio.wait_for(waiting, TRANSCRIBE_SECONDS)
					except TimeoutError:
						raise TelegramError("transcribeFailed") from None
					finally:
						self._transcriptions.pop(result.transcription_id, None)
			return {"text": text or "", "triesLeft": result.trial_remains_num}

		self._run(run(), onDone, onError)

	def unreadMentions(
		self, chatId: int, thread: dict | None, reactions: bool, onDone: OnDone, onError: OnError
	) -> None:
		"""The ids of messages that mention the user, or of the user's messages with new reactions, not read
		yet, oldest first."""

		async def run() -> list[int]:
			peer = await self._client.get_input_entity(self._entity(chatId))
			request = (
				functions.messages.GetUnreadReactionsRequest
				if reactions
				else functions.messages.GetUnreadMentionsRequest
			)
			result = await self._client(
				request(
					peer=peer,
					offset_id=0,
					add_offset=0,
					limit=100,
					max_id=0,
					min_id=0,
					top_msg_id=self._topMessage(thread),
				)
			)
			return sorted(m.id for m in result.messages)

		self._run(run(), onDone, onError)

	def readers(self, chatId: int, messageId: int, onDone: OnDone, onError: OnError) -> None:
		"""Who read one of the user's messages in a small group, and when: [{"name", "date"}]."""

		async def run() -> list[dict]:
			entity = self._entity(chatId)
			peer = await self._client.get_input_entity(entity)
			result = await self._client(
				functions.messages.GetMessageReadParticipantsRequest(peer=peer, msg_id=messageId)
			)
			if not result:
				return []
			people = await self._client.get_entity([r.user_id for r in result])
			names = {p.id: _displayName(p) for p in people}
			return [
				{"name": names.get(r.user_id, str(r.user_id)), "date": _timestamp(r.date)} for r in result
			]

		self._run(run(), onDone, onError)

	def reactionList(self, chatId: int, messageId: int, onDone: OnDone, onError: OnError) -> None:
		"""Who reacted to a message, with what: [{"name", "reaction"}]."""

		async def run() -> list[dict]:
			peer = await self._client.get_input_entity(self._entity(chatId))
			result = await self._client(
				functions.messages.GetMessageReactionsListRequest(peer=peer, id=messageId, limit=100)
			)
			names = {utils.get_peer_id(e): _displayName(e) for e in [*result.users, *result.chats]}
			found = []
			for item in result.reactions:
				reaction = getattr(item.reaction, "emoticon", None) or "★"
				found.append({"name": names.get(utils.get_peer_id(item.peer_id), ""), "reaction": reaction})
			return found

		self._run(run(), onDone, onError)

	# Drafts and scheduled messages ------------------------------------------------------------------------

	def saveDraft(self, chatId: int, text: str) -> None:
		"""Keep what the user had written in a chat, so Telegram's other apps show it too."""

		async def run() -> bool:
			peer = await self._client.get_input_entity(self._entity(chatId))
			await self._client(functions.messages.SaveDraftRequest(peer=peer, message=text))
			return True

		self._run(run(), None, lambda error: _debug(f"saving a draft: {error.detail}"))

	def scheduledMessages(self, chatId: int, onDone: OnDone, onError: OnError) -> None:
		"""Messages waiting to be sent at a set time, soonest first; their date is when they go."""

		async def run() -> list[dict]:
			peer = await self._client.get_input_entity(self._entity(chatId))
			result = await self._client(functions.messages.GetScheduledHistoryRequest(peer=peer, hash=0))
			messages = [m for m in getattr(result, "messages", []) if isinstance(m, types.Message)]
			messages.sort(key=lambda m: m.date)
			return [await self._messageDict(m, chatId, withReply=False) for m in messages]

		self._run(run(), onDone, onError)

	def scheduledAction(
		self, chatId: int, ids: list[int], sendNow: bool, onDone: OnDone, onError: OnError
	) -> None:
		"""Send scheduled messages now, or delete them."""

		async def run() -> bool:
			peer = await self._client.get_input_entity(self._entity(chatId))
			request = (
				functions.messages.SendScheduledMessagesRequest
				if sendNow
				else functions.messages.DeleteScheduledMessagesRequest
			)
			await self._client(request(peer=peer, id=ids))
			return True

		self._run(run(), onDone, onError)

	# Groups and channels ----------------------------------------------------------------------------------

	def createChat(
		self, kind: str, title: str, about: str, userIds: list[int], onDone: OnDone, onError: OnError
	) -> None:
		"""Make a group or channel and add people to it; onDone gets its chat dict."""

		async def run() -> dict:
			result = await self._client(
				functions.channels.CreateChannelRequest(
					title=title, about=about, megagroup=kind == "group", broadcast=kind == "channel"
				)
			)
			channel = result.chats[0]
			if userIds:
				users = [await self._client.get_input_entity(self._people.get(i, i)) for i in userIds]
				await self._client(functions.channels.InviteToChannelRequest(channel=channel, users=users))
			return await self._chatFromEntity(channel)

		self._run(run(), onDone, onError)

	def memberList(self, chatId: int, onDone: OnDone, onError: OnError) -> None:
		"""A group's or channel's people: [{"id", "name", "username", "role"}], role creator, admin or member."""

		async def run() -> list[dict]:
			entity = self._entity(chatId)
			people = await self._client.get_participants(entity, limit=500)
			found = []
			for person in people:
				self._people[person.id] = person
				participant = getattr(person, "participant", None)
				if isinstance(participant, types.ChannelParticipantCreator | types.ChatParticipantCreator):
					role = "creator"
				elif isinstance(participant, types.ChannelParticipantAdmin | types.ChatParticipantAdmin):
					role = "admin"
				else:
					role = "member"
				found.append(
					{
						"id": person.id,
						"name": _displayName(person),
						"username": person.username or "",
						"role": role,
						"self": bool(person.is_self),
					}
				)
			order = {"creator": 0, "admin": 1, "member": 2}
			found.sort(key=lambda p: order[p["role"]])
			return found

		self._run(run(), onDone, onError)

	def addMembers(self, chatId: int, userIds: list[int], onDone: OnDone, onError: OnError) -> None:
		async def run() -> bool:
			entity = self._entity(chatId)
			users = [await self._client.get_input_entity(self._people.get(i, i)) for i in userIds]
			if isinstance(entity, types.Chat):
				for user in users:
					await self._client(
						functions.messages.AddChatUserRequest(chat_id=entity.id, user_id=user, fwd_limit=50)
					)
			else:
				await self._client(functions.channels.InviteToChannelRequest(channel=entity, users=users))
			return True

		self._run(run(), onDone, onError)

	def removeMember(self, chatId: int, userId: int, onDone: OnDone, onError: OnError) -> None:
		async def run() -> bool:
			await self._client.kick_participant(self._entity(chatId), self._people.get(userId, userId))
			return True

		self._run(run(), onDone, onError)

	def setAdmin(self, chatId: int, userId: int, admin: bool, onDone: OnDone, onError: OnError) -> None:
		"""Make someone an admin with every right but adding admins, or take it away."""

		async def run() -> bool:
			await self._client.edit_admin(
				self._entity(chatId),
				self._people.get(userId, userId),
				is_admin=admin,
				add_admins=False,
				anonymous=False,
				manage_call=admin,
			)
			return admin

		self._run(run(), onDone, onError)

	def inviteLink(self, chatId: int, revoke: bool, onDone: OnDone, onError: OnError) -> None:
		"""The chat's invite link; with revoke, a new one, and the old stops working."""

		async def run() -> str:
			peer = await self._client.get_input_entity(self._entity(chatId))
			result = await self._client(
				functions.messages.ExportChatInviteRequest(peer=peer, legacy_revoke_permanent=revoke or None)
			)
			return result.link

		self._run(run(), onDone, onError)

	def chatAbout(self, chatId: int, onDone: OnDone, onError: OnError) -> None:
		"""A group's or channel's description."""

		async def run() -> str:
			entity = self._entity(chatId)
			if isinstance(entity, types.Channel):
				full = await self._client(functions.channels.GetFullChannelRequest(entity))
			else:
				full = await self._client(functions.messages.GetFullChatRequest(entity.id))
			return full.full_chat.about or ""

		self._run(run(), onDone, onError)

	def editChatInfo(
		self, chatId: int, title: str, about: str, before: tuple[str, str], onDone: OnDone, onError: OnError
	) -> None:
		"""Change a group's or channel's name and description, those that changed."""

		async def run() -> bool:
			entity = self._entity(chatId)
			if title != before[0]:
				if isinstance(entity, types.Channel):
					await self._client(functions.channels.EditTitleRequest(channel=entity, title=title))
				else:
					await self._client(
						functions.messages.EditChatTitleRequest(chat_id=entity.id, title=title)
					)
			if about != before[1]:
				peer = await self._client.get_input_entity(entity)
				await self._client(functions.messages.EditChatAboutRequest(peer=peer, about=about))
			return True

		self._run(run(), onDone, onError)

	# Contacts, polls, stickers and GIFs -------------------------------------------------------------------

	def contacts(self, onDone: OnDone, onError: OnError) -> None:
		"""The user's contacts by name: [{"id", "name", "phone", "username", "online", "lastSeen"}]."""

		async def run() -> list[dict]:
			result = await self._client(functions.contacts.GetContactsRequest(hash=0))
			found = []
			for user in result.users:
				self._people[user.id] = user
				self._entities.setdefault(user.id, user)
				found.append(
					{
						"id": user.id,
						"name": _displayName(user),
						"phone": user.phone or "",
						"username": user.username or "",
						**self._presence(user),
					}
				)
			found.sort(key=lambda c: c["name"].casefold())
			return found

		self._run(run(), onDone, onError)

	def addContact(self, firstName: str, lastName: str, phone: str, onDone: OnDone, onError: OnError) -> None:
		"""Save a phone number as a contact; onDone gets the person's chat dict, or an error when the number is
		not on Telegram."""

		async def run() -> dict:
			contact = types.InputPhoneContact(
				client_id=random.getrandbits(62), phone=phone, first_name=firstName, last_name=lastName
			)
			result = await self._client(functions.contacts.ImportContactsRequest(contacts=[contact]))
			if not result.users:
				raise TelegramError("notOnTelegram")
			return await self._chatFromEntity(result.users[0])

		self._run(run(), onDone, onError)

	def deleteContact(self, userId: int, onDone: OnDone, onError: OnError) -> None:
		async def run() -> bool:
			user = await self._client.get_input_entity(self._people.get(userId, userId))
			await self._client(functions.contacts.DeleteContactsRequest(id=[user]))
			return True

		self._run(run(), onDone, onError)

	async def _sendMedia(self, chatId: int, media: Any, replyTo: int | None, thread: dict | None) -> dict:
		target = self._target(thread, replyTo)
		sent = await self._client.send_file(self._entity(chatId), media, **target)
		return await self._messageDict(sent, chatId)

	def sendContact(
		self,
		chatId: int,
		contact: dict,
		replyTo: int | None,
		thread: dict | None,
		onDone: OnDone,
		onError: OnError,
	) -> None:
		async def run() -> dict:
			first, _space, last = contact["name"].partition(" ")
			media = types.InputMediaContact(
				phone_number=contact["phone"], first_name=first, last_name=last, vcard=""
			)
			return await self._sendMedia(chatId, media, replyTo, thread)

		self._run(run(), onDone, onError)

	def sendPoll(
		self,
		chatId: int,
		poll: dict,
		replyTo: int | None,
		thread: dict | None,
		onDone: OnDone,
		onError: OnError,
	) -> None:
		"""Send a poll: {"question", "options", "anonymous", "multiple", "correct": index or None for a quiz}."""

		async def run() -> dict:
			answers = [
				types.PollAnswer(text=types.TextWithEntities(text, []), option=bytes([index]))
				for index, text in enumerate(poll["options"])
			]
			quiz = poll.get("correct") is not None
			media = types.InputMediaPoll(
				poll=types.Poll(
					id=random.getrandbits(62),
					question=types.TextWithEntities(poll["question"], []),
					answers=answers,
					hash=0,
					public_voters=not poll["anonymous"],
					multiple_choice=poll["multiple"] and not quiz,
					quiz=quiz,
				),
				correct_answers=[poll["correct"]] if quiz else None,
			)
			return await self._sendMedia(chatId, media, replyTo, thread)

		self._run(run(), onDone, onError)

	def stickers(self, gifs: bool, onDone: OnDone, onError: OnError) -> None:
		"""The user's favourite and recent stickers, or saved GIFs: [{"id", "label"}], to send by id."""

		async def run() -> list[dict]:
			if gifs:
				documents = list((await self._client(functions.messages.GetSavedGifsRequest(hash=0))).gifs)
			else:
				faved = await self._client(functions.messages.GetFavedStickersRequest(hash=0))
				recent = await self._client(functions.messages.GetRecentStickersRequest(hash=0))
				documents = list(getattr(faved, "stickers", [])) + list(getattr(recent, "stickers", []))
			found, seen = [], set()
			for document in documents:
				if document.id in seen:
					continue
				seen.add(document.id)
				self._documents[document.id] = document
				label = ""
				for attribute in document.attributes:
					if isinstance(attribute, types.DocumentAttributeSticker):
						label = attribute.alt
					elif isinstance(attribute, types.DocumentAttributeVideo) and gifs:
						label = f"{round(attribute.duration)}s"
				found.append({"id": document.id, "label": label})
			return found

		self._run(run(), onDone, onError)

	def sendDocument(
		self,
		chatId: int,
		documentId: int,
		replyTo: int | None,
		thread: dict | None,
		onDone: OnDone,
		onError: OnError,
	) -> None:
		"""Send a sticker or GIF found by stickers."""

		async def run() -> dict:
			return await self._sendMedia(chatId, self._documents[documentId], replyTo, thread)

		self._run(run(), onDone, onError)

	def downloadPhoto(self, chatId: int, messageId: int, onDone: OnDone, onError: OnError) -> None:
		"""A message's photo as JPEG bytes, to read its text."""

		async def run() -> bytes:
			message = self._messages.get((chatId, messageId))
			if message is None:
				message = await self._client.get_messages(self._entity(chatId), ids=messageId)
			if message is None or message.photo is None:
				raise TelegramError("notFound")
			return await self._client.download_media(message, file=bytes)

		self._run(run(), onDone, onError)

	# Stories ----------------------------------------------------------------------------------------------

	def stories(self, onDone: OnDone, onError: OnError) -> None:
		"""Active stories of the user's contacts and channels, unseen first:
		[{"peerId", "name", "unseen", "stories": [{"id", "caption", "date", "kind", "duration", "seen"}]}]."""

		async def run() -> list[dict]:
			result = await self._client(functions.stories.GetAllStoriesRequest())
			names = {utils.get_peer_id(e): e for e in [*result.users, *result.chats]}
			found = []
			for peerStories in getattr(result, "peer_stories", []):
				peerId = utils.get_peer_id(peerStories.peer)
				entity = names.get(peerId)
				if entity is not None:
					self._entities.setdefault(peerId, entity)
				maxRead = peerStories.max_read_id or 0
				items = []
				for story in peerStories.stories:
					item = {
						"id": story.id,
						"caption": "",
						"date": 0.0,
						"kind": "story",
						"duration": 0,
						"seen": story.id <= maxRead,
					}
					if isinstance(story, types.StoryItem):
						item["caption"] = story.caption or ""
						item["date"] = _timestamp(story.date)
						media = story.media
						if isinstance(media, types.MessageMediaPhoto):
							item["kind"] = "photo"
						elif isinstance(media, types.MessageMediaDocument) and media.document:
							item["kind"] = "video"
							for attribute in media.document.attributes:
								if isinstance(attribute, types.DocumentAttributeVideo):
									item["duration"] = attribute.duration
					items.append(item)
				found.append(
					{
						"peerId": peerId,
						"name": _displayName(entity) if entity is not None else str(peerId),
						"unseen": sum(1 for s in items if not s["seen"]),
						"stories": items,
					}
				)
			found.sort(key=lambda p: p["unseen"] == 0)
			return found

		self._run(run(), onDone, onError)

	def downloadStory(
		self,
		peerId: int,
		storyId: int,
		folder: str,
		onDone: OnDone,
		onError: OnError,
		onProgress: OnProgress | None = None,
	) -> None:
		"""Download a story's photo or video and mark it seen; onDone gets the file's path."""

		async def run() -> str:
			peer = await self._client.get_input_entity(self._entity(peerId))
			result = await self._client(functions.stories.GetStoriesByIDRequest(peer=peer, id=[storyId]))
			story = next((s for s in result.stories if isinstance(s, types.StoryItem)), None)
			if story is None or story.media is None:
				raise TelegramError("notFound")
			os.makedirs(folder, exist_ok=True)
			path = await self._client.download_media(story.media, file=folder, progress_callback=onProgress)
			await self._client(functions.stories.ReadStoriesRequest(peer=peer, max_id=storyId))
			if not path:
				raise TelegramError("notFound")
			return path

		self._run(run(), onDone, onError)

	def postStory(self, path: str, caption: str, audience: str, onDone: OnDone, onError: OnError) -> None:
		"""Post a photo as a story for 24 hours, seen by everybody, contacts or close friends."""

		async def run() -> bool:
			uploaded = await self._client.upload_file(path)
			rules = {
				"everybody": [types.InputPrivacyValueAllowAll()],
				"contacts": [types.InputPrivacyValueAllowContacts()],
				"closeFriends": [types.InputPrivacyValueAllowCloseFriends()],
			}[audience]
			await self._client(
				functions.stories.SendStoryRequest(
					peer=types.InputPeerSelf(),
					media=types.InputMediaUploadedPhoto(file=uploaded),
					privacy_rules=rules,
					caption=caption or None,
					random_id=random.getrandbits(62),
				)
			)
			return True

		self._run(run(), onDone, onError)

	def openChat(self, chatId: int, onDone: OnDone, onError: OnError) -> None:
		"""A chat's dict for a person or group found by searchPeople, before it is in the chat list."""

		async def run() -> dict:
			entity = self._entity(chatId)
			if isinstance(entity, int):
				entity = await self._client.get_entity(entity)
				self._entities[chatId] = entity
			chat = {
				"id": chatId,
				"title": _displayName(entity),
				"username": getattr(entity, "username", None) or "",
				"kind": _chatKind(entity),
				"unread": 0,
				"canSend": _canSend(entity),
				"members": getattr(entity, "participants_count", None),
				"forum": bool(getattr(entity, "forum", False)),
				"last": None,
			}
			chat.update(self._presence(entity))
			return chat

		self._run(run(), onDone, onError)

	# Updates ----------------------------------------------------------------------------------------------

	def _emit(self, kind: str, data: dict) -> None:
		self._dispatch(self._onEvent, kind, data)

	def _addHandlers(self, client: TelegramClient) -> None:
		async def newMessage(event: Any) -> None:
			chatId = event.chat_id
			if chatId not in self._entities:
				try:
					self._entities[chatId] = await event.get_chat()
				except Exception:  # noqa: BLE001 - the id still works for most requests
					_debug("the id still works for most requests")
			self._emit("message", await self._messageDict(event.message, chatId))

		async def edited(event: Any) -> None:
			self._emit("edited", await self._messageDict(event.message, event.chat_id))

		async def deleted(event: Any) -> None:
			# For personal chats and small groups Telegram does not say which chat; the window looks in all.
			self._emit("deleted", {"chatId": event.chat_id, "ids": list(event.deleted_ids)})

		async def read(event: Any) -> None:
			if event.outbox:
				self._readOutbox[event.chat_id] = max(self._readOutbox.get(event.chat_id, 0), event.max_id)
				self._emit("readOutbox", {"chatId": event.chat_id, "maxId": event.max_id})
			else:
				self._emit("readInbox", {"chatId": event.chat_id, "maxId": event.max_id})

		async def userUpdate(event: Any) -> None:
			if event.typing or event.cancel:
				name = ""
				try:
					name = _displayName(await event.get_user())
				except Exception:  # noqa: BLE001 - said without a name
					_debug("said without a name")
				self._emit("typing", {"chatId": event.chat_id, "name": name, "typing": bool(event.typing)})
			elif event.status is not None:
				self._emit("status", {"chatId": event.chat_id, **self._presence(event)})

		client.add_event_handler(self._guard(newMessage), events.NewMessage())
		client.add_event_handler(self._guard(edited), events.MessageEdited())
		client.add_event_handler(self._guard(deleted), events.MessageDeleted())
		client.add_event_handler(self._guard(read), events.MessageRead(inbox=True))
		client.add_event_handler(self._guard(read), events.MessageRead(inbox=False))
		client.add_event_handler(self._guard(userUpdate), events.UserUpdate())

		async def phoneCall(update: Any) -> None:
			await self.calls.onUpdate(update)

		client.add_event_handler(
			self._guard(phoneCall),
			events.Raw(types=[types.UpdatePhoneCall, types.UpdatePhoneCallSignalingData]),
		)

		async def transcribed(update: Any) -> None:
			if update.pending:
				return
			waiting = self._transcriptions.pop(update.transcription_id, None)
			if waiting is not None and not waiting.done():
				waiting.set_result(update.text)
			else:
				self._transcribed[update.transcription_id] = update.text

		client.add_event_handler(self._guard(transcribed), events.Raw(types=[types.UpdateTranscribedAudio]))

	@staticmethod
	def _guard(handler: Callable) -> Callable:
		"""An update that fails is logged, never passed on: one odd message must not stop the others."""

		async def guarded(event: Any) -> None:
			try:
				await handler(event)
			except Exception:  # noqa: BLE001
				try:
					from logHandler import log

					log.exception("Telegram Access: handling an update")
				except ImportError:
					pass

		return guarded
