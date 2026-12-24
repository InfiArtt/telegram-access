# Telegram Access add-on
# Copyright (C) 2026 InfiArtt
# This file is covered by the GNU General Public License.

"""How chats and messages are said: one line each, in the same order as WhatsApp Access says them.

Chats and messages are plain dicts made by telegram.py. This module imports nothing from NVDA, so it can be
tested on its own.
"""

import re
import time
import unicodedata

from .localization import gettext as _

# How much of a message the chat list and quotes show; the whole message is in the chat.
PREVIEW_CHARS = 120
QUOTE_CHARS = 60
# A message read out as it arrives is cut here: someone could otherwise keep NVDA talking for minutes.
ANNOUNCE_CHARS = 1000
# The chat list's filters; Alt+Shift+1 to Alt+Shift+6 choose them.
FILTERS = ("all", "unread", "personal", "groups", "channels", "bots")
_LINK = re.compile(r"(?:https?://|www\.|t\.me/)[^\s<>\"']+", re.IGNORECASE)


def filterNames() -> list[str]:
	return [
		# Translators: A filter of the chat list: every chat.
		_("All"),
		# Translators: A filter of the chat list: chats with unread messages.
		_("Unread"),
		# Translators: A filter of the chat list: chats with one person.
		_("Personal"),
		# Translators: A filter of the chat list: groups.
		_("Groups"),
		# Translators: A filter of the chat list: channels.
		_("Channels"),
		# Translators: A filter of the chat list: bots.
		_("Bots"),
	]


def matchesFilter(chat: dict, kind: str) -> bool:
	if kind == "unread":
		return isUnread(chat)
	if kind == "personal":
		return chat.get("kind") in ("user", "saved")
	if kind == "groups":
		return chat.get("kind") == "group"
	if kind == "channels":
		return chat.get("kind") == "channel"
	if kind == "bots":
		return chat.get("kind") == "bot"
	return True


def inFolder(chat: dict, folder: dict) -> bool:
	"""Whether a chat belongs in one of the user's Telegram folders, by Telegram's own rules."""
	if chat["id"] in folder["exclude"]:
		return False
	if chat["id"] in folder["pinned"] or chat["id"] in folder["include"]:
		return True
	if folder["excludeMuted"] and chat.get("muted") and not chat.get("mentions"):
		return False
	if folder["excludeRead"] and not isUnread(chat):
		return False
	if folder["excludeArchived"] and chat.get("archived"):
		return False
	kind = chat.get("kind")
	if kind in ("user", "saved"):
		return folder["contacts"] if chat.get("contact") or kind == "saved" else folder["nonContacts"]
	return {"group": folder["groups"], "channel": folder["channels"], "bot": folder["bots"]}.get(kind, False)


def folderOrder(chats: list[dict], folder: dict) -> list[dict]:
	"""A folder's chats: those pinned in the folder first, in its order, then the others as they came."""
	pinned = {chatId: index for index, chatId in enumerate(folder["pinned"])}
	return sorted(chats, key=lambda chat: pinned.get(chat["id"], len(pinned)))


def formatName(kind: str) -> str:
	"""The name of a kind of formatting in the message box, said when it is put in."""
	return {
		# Translators: Said when the user makes text bold in the message box (Ctrl+B).
		"bold": _("bold"),
		# Translators: Said when the user makes text italic in the message box (Ctrl+I).
		"italic": _("italic"),
		# Translators: Said when the user strikes text through in the message box (Ctrl+Shift+X).
		"strikethrough": _("strikethrough"),
		# Translators: Said when the user makes text monospace, as code, in the message box (Ctrl+Shift+M).
		"monospace": _("monospace"),
		# Translators: Said when the user hides text as a spoiler in the message box (Ctrl+Shift+P).
		"spoiler": _("spoiler"),
	}[kind]


def isUnread(chat: dict) -> bool:
	return bool(chat.get("unread") or chat.get("markedUnread"))


def searchKey(text: str) -> str:
	"""Text to compare names by: no case or accents (including dotted and dotless Turkish I), single spaces."""
	decomposed = unicodedata.normalize("NFKD", text.casefold().replace("ı", "i"))
	folded = "".join(c for c in decomposed if not unicodedata.combining(c))
	return " ".join(folded.split())


def looksLikeUsername(text: str) -> bool:
	"""Whether typed text could be someone's Telegram username, with or without "@"."""
	return bool(re.fullmatch(r"@?[A-Za-z][A-Za-z0-9_]{3,31}", text.strip()))


def matchesSearch(chat: dict, query: str) -> bool:
	query = searchKey(query)
	return (
		not query or query in searchKey(chat.get("title", "")) or query in searchKey(chat.get("username", ""))
	)


def _shorten(text: str, limit: int) -> str:
	text = " ".join(text.split())
	return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def duration(seconds: float) -> str:
	"""A length such as "0:42" or "1:02:05"."""
	seconds = int(seconds or 0)
	hours, rest = divmod(seconds, 3600)
	minutes, seconds = divmod(rest, 60)
	if hours:
		return f"{hours}:{minutes:02d}:{seconds:02d}"
	return f"{minutes}:{seconds:02d}"


def timeText(timestamp: float, now: float | None = None) -> str:
	if not timestamp:
		return ""
	now = time.time() if now is None else now
	try:
		when = time.localtime(timestamp)
	except (OverflowError, OSError, ValueError, TypeError):
		return ""
	today = time.localtime(now)
	clock = time.strftime("%H:%M", when)
	if when[:3] == today[:3]:
		return clock
	yesterday = time.localtime(now - 86400)
	if when[:3] == yesterday[:3]:
		# Translators: When a message was sent yesterday, such as "yesterday 21:30".
		return _("yesterday {time}").format(time=clock)
	return time.strftime("%d/%m/%Y %H:%M", when)


def sender(message: dict) -> str:
	if message.get("out"):
		# Translators: Who sent a message, when it was the user.
		return _("You")
	# Translators: Who sent a message, when Telegram does not give a name.
	return message.get("sender") or _("Unknown")


def _names(names: list[str]) -> str:
	return ", ".join(n for n in names if n)


def serviceText(message: dict) -> str:
	"""A notice in a chat, such as someone joining a group, in words."""
	action = message.get("action", "")
	actor = sender(message)
	names = _names(message.get("users") or [])
	if action == "join":
		# Translators: A notice in a group: someone joined. {name} is who.
		return _("{name} joined").format(name=names or actor)
	if action == "joinedByLink":
		# Translators: A notice in a group: someone joined with an invite link.
		return _("{name} joined with an invite link").format(name=actor)
	if action == "add":
		# Translators: A notice in a group: someone added people. {actor} added them, {names} are who.
		return _("{actor} added {names}").format(actor=actor, names=names)
	if action == "leave":
		# Translators: A notice in a group: someone left.
		return _("{name} left").format(name=names or actor)
	if action == "remove":
		# Translators: A notice in a group: someone removed a person. {actor} removed {name}.
		return _("{actor} removed {name}").format(actor=actor, name=names)
	if action == "create":
		# Translators: A notice: someone created the group. {title} is its name.
		return _('{actor} created the group "{title}"').format(actor=actor, title=message.get("title", ""))
	if action == "title":
		# Translators: A notice: someone renamed the group or channel.
		return _('{actor} changed the name to "{title}"').format(actor=actor, title=message.get("title", ""))
	if action == "photo":
		# Translators: A notice: someone changed the group's or channel's photo.
		return _("{actor} changed the photo").format(actor=actor)
	if action == "pin":
		# Translators: A notice: someone pinned a message.
		return _("{actor} pinned a message").format(actor=actor)
	if action == "call":
		if message.get("missed"):
			# Translators: A notice in a chat: a call nobody answered.
			return _("Missed call")
		# Translators: A notice in a chat: a call, and how long it was, such as "Call, 2:05".
		return _("Call, {duration}").format(duration=duration(message.get("duration", 0)))
	if action == "screenshot":
		# Translators: A notice in a chat: someone took a screenshot.
		return _("{actor} took a screenshot").format(actor=actor)
	# Translators: A notice in a chat that the add-on cannot describe yet.
	return _("Notice")


def kindText(message: dict) -> str:
	"""What a message holds besides text, such as "Voice message, 0:12", or "" for text alone."""
	kind = message.get("kind", "text")
	length = duration(message.get("duration", 0)) if message.get("duration") else ""
	if kind == "photo":
		# Translators: What a message holds: a photo.
		return _("Photo")
	if kind == "video":
		# Translators: What a message holds: a video, and how long it is.
		return _("Video, {duration}").format(duration=length) if length else _("Video")
	if kind == "videoNote":
		# Translators: What a message holds: a round video message, and how long it is.
		return _("Video message, {duration}").format(duration=length) if length else _("Video message")
	if kind == "voice":
		# Translators: What a message holds: a voice message, and how long it is.
		return _("Voice message, {duration}").format(duration=length) if length else _("Voice message")
	if kind == "audio":
		# Translators: What a message holds: a sound file, with its name.
		return _("Audio: {name}").format(name=message.get("fileName") or "-")
	if kind == "document":
		# Translators: What a message holds: a file, with its name.
		return _("File: {name}").format(name=message.get("fileName") or "-")
	if kind == "sticker":
		# Translators: What a message holds: a sticker, with the emoji it stands for.
		return _("Sticker {emoji}").format(emoji=message.get("emoji", "")).strip()
	if kind == "gif":
		# Translators: What a message holds: an animation (GIF).
		return _("GIF")
	if kind == "poll":
		# Translators: What a message holds: a poll, with its question.
		return _("Poll: {question}").format(question=message.get("pollQuestion", ""))
	if kind == "location":
		# Translators: What a message holds: a location on a map.
		return _("Location")
	if kind == "contact":
		# Translators: What a message holds: a contact card, with the contact's name.
		return _("Contact: {name}").format(name=message.get("contactName", ""))
	if kind == "service":
		return serviceText(message)
	if kind == "unsupported":
		# Translators: What a message holds when the add-on cannot show it yet.
		return _("Message this add-on cannot show yet")
	return ""


def content(message: dict) -> str:
	"""The message itself: what it holds, then its text."""
	parts = [kindText(message), message.get("text", "")]
	return ": ".join(p for p in parts if p) if message.get("kind") != "service" else parts[0]


def statusText(message: dict) -> str:
	"""The state of a message the user sent: read once the other side opened it, else sent."""
	if not message.get("out"):
		return ""
	if message.get("pending"):
		# Translators: The state of a message the user sent that has not reached Telegram yet.
		return _("sending")
	if message.get("read"):
		# Translators: The state of a message the user sent: the other person opened it.
		return _("read")
	# Translators: The state of a message the user sent: it reached Telegram, not yet opened.
	return _("sent")


def reactionsText(reactions: list | None) -> str:
	"""The reactions on a message, such as "reactions: 👍 2, ❤️ 1"."""
	if not reactions:
		return ""
	listed = ", ".join(f"{emoji} {count}" for emoji, count, _chosen in reactions)
	# Translators: Said after a message with reactions, such as "reactions: 👍 2, ❤️ 1".
	return _("reactions: {list}").format(list=listed)


def messageLine(message: dict, now: float | None = None) -> str:
	"""One message in a conversation: who sent it, content, what it answers, time and state."""
	if message.get("kind") == "service":
		return ", ".join(filter(None, (serviceText(message), timeText(message.get("date", 0), now))))
	who = message.get("sender") if message.get("post") else sender(message)
	parts = [f"{who}: {content(message)}" if who else content(message)]
	quoted = message.get("replyTo")
	if quoted:
		quotedText = _shorten(content(quoted) or "…", QUOTE_CHARS)
		# Translators: After a message that answers an earlier one: who wrote the earlier one, and its start
		# in quotation marks, such as: quoting Anas: "Ada yang tahu cara pasang add-on?"
		parts.append(_('quoting {sender}: "{text}"').format(sender=sender(quoted), text=quotedText))
	if message.get("forwardFrom"):
		# Translators: Said after a forwarded message, with where it came from.
		parts.append(_("forwarded from {name}").format(name=message["forwardFrom"]))
	elif message.get("forwarded"):
		# Translators: Said after a message that was forwarded from another chat.
		parts.append(_("forwarded"))
	if message.get("edited"):
		# Translators: Said after a message its sender changed after sending it.
		parts.append(_("edited"))
	if message.get("buttons"):
		# Translators: Said after a bot's message with buttons, which Alt+B lists.
		parts.append(_("has buttons"))
	if message.get("comments") is not None:
		# Translators: How many comments a channel's post has; Alt+O opens them.
		parts.append(_("{count} comments").format(count=message["comments"]))
	if message.get("pinned"):
		# Translators: Said after a message pinned in its chat.
		parts.append(_("pinned"))
	reactions = reactionsText(message.get("reactions"))
	if reactions:
		parts.append(reactions)
	if message.get("views"):
		# Translators: How many people saw a channel post.
		parts.append(_("{count} views").format(count=message["views"]))
	parts.append(timeText(message.get("date", 0), now))
	parts.append(statusText(message))
	return ", ".join(p for p in parts if p)


def topicLine(topic: dict, now: float | None = None) -> str:
	"""One topic of a group with topics: name, unread count, then its last message."""
	parts = [topic.get("title", "")]
	if topic.get("unread"):
		# Translators: How many messages in a chat the user has not read.
		parts.append(_("{count} unread").format(count=topic["unread"]))
	if topic.get("mentions"):
		# Translators: How many messages in a group mention the user and are unread.
		parts.append(_("{count} mentions").format(count=topic["mentions"]))
	if topic.get("pinned"):
		# Translators: Said for a chat the user pinned to the top of the list.
		parts.append(_("pinned"))
	if topic.get("closed"):
		# Translators: Said for a topic of a group that its admins closed: nobody can write in it.
		parts.append(_("closed"))
	if topic.get("muted"):
		# Translators: Said for a chat whose notifications the user turned off.
		parts.append(_("muted"))
	last = topic.get("last")
	if last:
		preview = content(last)
		if last.get("kind") != "service":
			preview = f"{sender(last)}: {preview}"
		parts.append(_shorten(preview, PREVIEW_CHARS))
		parts.append(timeText(last.get("date", 0), now))
	return ", ".join(p for p in parts if p)


def pollOptionLine(option: dict, total: int, showResults: bool) -> str:
	"""One answer of a poll, with its votes once the results can be seen."""
	parts = [option.get("text", "")]
	if showResults and option.get("votes") is not None:
		percent = round(100 * option["votes"] / total) if total else 0
		# Translators: How many voted for one answer of a poll, such as "3 votes, 60%".
		parts.append(_("{count} votes, {percent}%").format(count=option["votes"], percent=percent))
	if option.get("chosen"):
		# Translators: Said after the answer of a poll the user voted for.
		parts.append(_("your vote"))
	if option.get("correct"):
		# Translators: Said after the right answer of a quiz.
		parts.append(_("correct answer"))
	return ", ".join(p for p in parts if p)


def pollSummary(message: dict) -> str:
	"""Above a poll's answers: what kind of poll it is, and how many voted."""
	parts = []
	if message.get("pollQuiz"):
		# Translators: Said for a poll that is a quiz, with one right answer.
		parts.append(_("Quiz"))
	elif message.get("pollMultiple"):
		# Translators: Said for a poll where several answers can be chosen.
		parts.append(_("Several answers can be chosen"))
	if message.get("pollClosed"):
		# Translators: Said for a poll that no longer takes votes.
		parts.append(_("Closed"))
	# Translators: How many people voted in a poll.
	parts.append(_("{count} votes in all").format(count=message.get("pollTotal", 0)))
	return ", ".join(parts)


def privacyNames() -> dict[str, str]:
	"""The privacy settings the add-on shows, in the order it shows them."""
	return {
		# Translators: A privacy setting: who sees when the user was last online.
		"lastSeen": _("Last seen and online"),
		# Translators: A privacy setting: who sees the user's phone number.
		"phone": _("Phone number"),
		# Translators: A privacy setting: who sees the user's profile photo.
		"photo": _("Profile photo"),
		# Translators: A privacy setting: who sees the user's bio.
		"bio": _("Bio"),
		# Translators: A privacy setting: whose forwards of the user's messages link to the user's account.
		"forwards": _("Forwarded messages link to your account"),
		# Translators: A privacy setting: who can call the user.
		"calls": _("Calls"),
		# Translators: A privacy setting: who can add the user to groups and channels.
		"groups": _("Adding you to groups and channels"),
		# Translators: A privacy setting: who sees the user's date of birth.
		"birthday": _("Date of birth"),
	}


def privacyValueNames() -> list[str]:
	"""everybody, contacts and nobody, in words, in that order."""
	return [
		# Translators: A choice of a privacy setting: everybody.
		_("Everybody"),
		# Translators: A choice of a privacy setting: only the user's contacts.
		_("My contacts"),
		# Translators: A choice of a privacy setting: nobody.
		_("Nobody"),
	]


def deviceLine(device: dict, now: float | None = None) -> str:
	"""One device the account is logged in on."""
	parts = [device.get("name", ""), device.get("app", ""), device.get("place", "")]
	if device.get("current"):
		# Translators: Said for the device the user is using now, in the list of logged-in devices.
		parts.append(_("this device"))
	elif device.get("active"):
		# Translators: When a logged-in device was last used, such as "active 21:30".
		parts.append(_("active {time}").format(time=timeText(device["active"], now)))
	return ", ".join(p for p in parts if p)


def chatKindText(chat: dict) -> str:
	kind = chat.get("kind")
	if kind == "group":
		# Translators: Said in the chat list for a group.
		return _("group")
	if kind == "channel":
		# Translators: Said in the chat list for a channel.
		return _("channel")
	if kind == "bot":
		# Translators: Said in the chat list for a bot.
		return _("bot")
	return ""


def chatLine(chat: dict, now: float | None = None) -> str:
	"""One chat in the list: name, kind, unread count, then the last message and its time."""
	parts = [chat.get("title", ""), chatKindText(chat)]
	unread = chat.get("unread", 0)
	if unread:
		# Translators: How many messages in a chat the user has not read.
		parts.append(_("{count} unread").format(count=unread))
	elif chat.get("markedUnread"):
		# Translators: Said for a chat the user marked as unread.
		parts.append(_("marked unread"))
	if chat.get("mentions"):
		# Translators: How many messages in a group mention the user and are unread.
		parts.append(_("{count} mentions").format(count=chat["mentions"]))
	if chat.get("pinned"):
		# Translators: Said for a chat the user pinned to the top of the list.
		parts.append(_("pinned"))
	if chat.get("muted"):
		# Translators: Said for a chat whose notifications the user turned off.
		parts.append(_("muted"))
	last = chat.get("last")
	if last:
		preview = content(last)
		if last.get("kind") != "service" and (last.get("out") or chat.get("kind") == "group"):
			preview = f"{sender(last)}: {preview}"
		parts.append(_shorten(preview, PREVIEW_CHARS))
		parts.append(timeText(last.get("date", 0), now))
	return ", ".join(p for p in parts if p)


def exportLine(message: dict) -> str:
	"""One message in a chat exported to a text file: "2026-12-17 14:05 Budi: Halo"."""
	when = time.strftime("%Y-%m-%d %H:%M", time.localtime(message.get("date") or 0))
	said = content(message).replace("\r\n", "\n").replace("\n", "\n    ")
	return f"{when} {sender(message)}: {said}"


def shortened(text: str) -> str:
	if len(text) <= ANNOUNCE_CHARS:
		return text
	# Translators: Said after the beginning of a long message read out as it arrives.
	return text[:ANNOUNCE_CHARS].rstrip() + " … " + _("the rest is in the chat")


def announcement(message: dict, chat: dict, inOpenChat: bool, style: str = "full") -> str:
	"""What to say when a message arrives.

	In the open chat it is just the message, as in the list. Elsewhere it says where it came from; by style
	(see configSpec.ANNOUNCE_STYLES) "sender" leaves out what it says.
	"""
	said = shortened(content(message))
	title = chat.get("title", "")
	if inOpenChat:
		who = title if message.get("post") else sender(message)
		return f"{who}: {said}"
	isGroup = chat.get("kind") == "group"
	if style == "sender":
		if isGroup:
			# Translators: Read out for a new group message when the user chose not to hear what it says.
			return _("New message in {chat} from {sender}").format(chat=title, sender=sender(message))
		# Translators: Read out for a new message when the user chose not to hear what it says.
		return _("New message from {sender}").format(sender=title)
	if isGroup:
		# Translators: Read out when a message arrives in a group that is not open in the add-on's window.
		return _("New message in {chat} from {sender}: {message}").format(
			chat=title, sender=sender(message), message=said
		)
	# Translators: Read out when a message arrives in a chat that is not open in the add-on's window.
	return _("New message from {sender}: {message}").format(sender=title, message=said)


def shouldAnnounce(setting: str, chat: dict, inOpenChat: bool) -> bool:
	"""Whether a new message is read out, by the Announce setting: all, personal, openChat or off."""
	if setting == "off":
		return False
	if inOpenChat:
		return True
	if setting == "openChat" or chat.get("muted"):
		return False
	if setting == "personal":
		return chat.get("kind") in ("user", "bot")
	return True


def linksIn(text: str) -> list[str]:
	"""The web links in a message, in order, each once, ready to open."""
	links: list[str] = []
	for match in _LINK.finditer(text or ""):
		link = match.group(0).rstrip(".,;:!?)]}")
		if not link.lower().startswith("http"):
			link = "https://" + link
		if link not in links:
			links.append(link)
	return links


def copiedText(messages: list[dict]) -> str:
	"""What Ctrl+C copies: one message's text alone, or several with who sent each."""
	if len(messages) == 1:
		return messages[0].get("text") or content(messages[0])
	return "\n".join(f"{sender(m)}: {content(m)}" for m in messages)


def presenceText(chat: dict, typing: str = "", now: float | None = None) -> str:
	"""What the header says under a chat's name: typing, online, last seen, or members of a group."""
	if typing:
		return typing
	if chat.get("kind") in ("group", "channel"):
		count = chat.get("members")
		if count:
			# Translators: Under a group's or channel's name: how many people are in it.
			return _("{count} members").format(count=count)
		return ""
	if chat.get("online"):
		# Translators: Under a person's name: they are using Telegram now.
		return _("online")
	seen = chat.get("lastSeen")
	if seen:
		# Translators: Under a person's name: when they last used Telegram, such as "last seen 21:30".
		return _("last seen {time}").format(time=timeText(seen, now))
	return ""


def typingText(names: list[str]) -> str:
	if not names:
		return ""
	if len(names) == 1:
		# Translators: Said in a chat's header while someone writes, such as "Budi is typing…".
		return _("{name} is typing…").format(name=names[0])
	# Translators: Said in a chat's header while several people write.
	return _("{names} are typing…").format(names=", ".join(names))


def errorText(code: str, detail: str = "") -> str:
	"""What to tell the user when something failed, and what to do next. code is a TelegramError's."""
	if code == "noApi":
		# Translators: Reported when the add-on has no API ID and API hash yet.
		return _("Enter your API ID and API hash from my.telegram.org first.")
	if code == "apiInvalid":
		# Translators: Reported when Telegram does not accept the API ID and API hash.
		return _("Telegram did not accept the API ID or API hash. Copy them again from my.telegram.org.")
	if code == "phoneInvalid":
		# Translators: Reported when Telegram does not know the phone number.
		return _(
			"Telegram does not know this number. Type it with its country code, such as +62 812 3456 7890."
		)
	if code == "phoneBanned":
		# Translators: Reported when the phone number is banned from Telegram.
		return _("This number is banned from Telegram. Contact Telegram's support from the official app.")
	if code == "codeInvalid":
		# Translators: Reported when the login code is wrong.
		return _("The code is not right. Check it and type it again.")
	if code == "codeAlreadySent":
		return _(
			# Translators: Reported when the user asks for a login code again and Telegram cannot send another.
			"Telegram already sent a code and cannot send another one now. Type the code it sent before: look "
			"in the Telegram app on your other devices, or in your SMS. If you have none, try again in a few hours."
		)
	if code == "codeExpired":
		# Translators: Reported when the login code is too old.
		return _("The code has expired. Go back and ask for a new one.")
	if code == "passwordInvalid":
		# Translators: Reported when the two-step verification password is wrong.
		return _("The password is not right. Type it again.")
	if code == "flood":
		# Translators: Reported when Telegram asks to wait before trying again. {seconds} is how long.
		return _("Telegram asks you to wait {seconds} seconds before trying again.").format(seconds=detail)
	if code == "notLoggedIn":
		# Translators: Reported when the login ended, for example after logging out on another device.
		return _("You are logged out of Telegram here. Press NVDA+Control+Shift+T to log in again.")
	if code == "network":
		# Translators: Reported when Telegram cannot be reached.
		return _("Telegram cannot be reached. Check the internet connection; the add-on keeps trying.")
	if code == "cannotWrite":
		# Translators: Reported when the user may not send messages in a chat.
		return _("You cannot send messages in this chat.")
	if code == "notAdmin":
		# Translators: Said when the user tries something only a group's or channel's admins can do.
		return _("Only admins can do this.")
	if code == "noLink":
		# Translators: Said when the user asks for the link of a message in a personal chat or small group.
		return _("Only messages in channels and supergroups have links.")
	if code == "premiumNeeded":
		# Translators: Said when voice to text needs Telegram Premium, or the free tries are used up.
		return _(
			"Turning voice into text needs Telegram Premium, or the free tries for this week are used up."
		)
	if code == "transcribeFailed":
		# Translators: Said when Telegram could not turn a voice message into text.
		return _("Telegram could not turn this message into text.")
	if code == "cannotClear":
		# Translators: Said when the user tries to clear a channel's history.
		return _("A channel's history cannot be cleared. Leave the channel instead.")
	if code == "inCall":
		# Translators: Said when the user tries to call while already in a call.
		return _("You are already in a call. End it first.")
	if code == "callDevice":
		# Translators: Said when the microphone or speaker could not be opened for a call.
		return _(
			"The microphone or speaker could not be used for the call. Check them in the add-on's settings."
		)
	if code == "callUnsupported":
		# Translators: Said when the other person's Telegram app cannot take this call.
		return _("This person's Telegram app cannot take the call. They may need to update it.")
	if code == "paidMessages":
		if detail:
			return _(
				# Translators: Said when someone charges Telegram Stars for each message sent to them.
				"This person charges {stars} Telegram Stars for each message. Telegram Access does not pay "
				"for messages; write to them from Telegram's app if you want to pay."
			).format(stars=detail)
		# Translators: Said when someone charges Telegram Stars for messages, the price not known.
		return _("This person charges Telegram Stars for messages. Write to them from Telegram's app to pay.")
	if code == "privacy":
		# Translators: Said when someone's privacy settings do not let the user add them to a group.
		return _("This person's privacy settings do not allow it.")
	if code == "notOnTelegram":
		# Translators: Said when a phone number saved as a contact is not on Telegram.
		return _("This number is not on Telegram.")
	if code == "notModified":
		# Translators: Reported when an edit changed nothing.
		return _("Nothing was changed.")
	if code == "tooOld":
		# Translators: Reported when a message can no longer be edited or found.
		return _("This message can no longer be changed.")
	if code == "usernameTaken":
		# Translators: Reported when someone else already has the username the user chose.
		return _("This username is taken. Choose another.")
	if code == "usernameInvalid":
		# Translators: Reported when a username is not allowed, or nobody has it.
		return _(
			"No one has this username, or it is not allowed. Usernames have 5 to 32 letters, digits and underscores."
		)
	if code == "inviteInvalid":
		# Translators: Reported when an invite link no longer works.
		return _("This invite link no longer works. Ask for a new one.")
	if code == "inviteRequested":
		# Translators: Reported after asking to join a group whose admins approve new members.
		return _("Your request to join was sent. The admins will decide.")
	if code == "tooManyChats":
		# Translators: Reported when the user is in as many groups and channels as Telegram allows.
		return _("You are in too many groups and channels. Leave some first.")
	if code == "tooFresh":
		# Translators: Reported when Telegram does not let a device that just logged in log out others.
		return _("Telegram lets a device log out others only after it has been logged in for a day.")
	if code == "notFound":
		# Translators: Reported when a message or its file is no longer there.
		return _("This message or its file is no longer there.")
	# Translators: Reported when something unexpected failed. The details are in NVDA's log.
	return _("Something went wrong. Details are in NVDA's log.")


def cannotSendText(chat: dict) -> str:
	"""Why the message box is replaced, in a chat where the user cannot write."""
	if chat.get("kind") == "channel":
		# Translators: In place of the message box in a channel, where only its admins post.
		return _("Only the channel's admins can post here.")
	# Translators: In place of the message box in a chat where the user cannot write.
	return _("You cannot send messages in this chat.")
