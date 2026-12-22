# Telegram Access add-on
# Copyright (C) 2026 InfiArtt
# This file is covered by the GNU General Public License.

"""The keyboard shortcuts, the same keys as WhatsApp Access wherever both have the feature."""

from .localization import gettext as _


def sections() -> list[tuple[str, list[tuple[str, str]]]]:
	"""Each section's title and its shortcuts, as (keys, what they do)."""
	return [
		(
			# Translators: A section of the keyboard shortcuts list: keys that work in any program.
			_("From any program"),
			[
				# Translators: In the keyboard shortcuts list.
				("NVDA+Control+Shift+T", _("Open Telegram")),
			],
		),
		(
			# Translators: A section of the keyboard shortcuts list: keys anywhere in the Telegram window.
			_("General"),
			[
				(
					# Translators: In the keyboard shortcuts list: the keys that open the window's sections.
					_("Ctrl+1 to Ctrl+4"),
					# Translators: In the keyboard shortcuts list: the sections Ctrl+1 to Ctrl+4 open, in order.
					_("Chats, Stories, Archived, Settings"),
				),
				# Translators: In the keyboard shortcuts list.
				("Ctrl+N", _("New chat: find a person, group, channel or bot")),
				# Translators: In the keyboard shortcuts list.
				("Ctrl+Shift+N", _("New group or channel")),
				# Translators: In the keyboard shortcuts list.
				("Ctrl+Shift+A", _("Accounts: switch to another, or add one")),
				# Translators: In the keyboard shortcuts list.
				("F6", _("Choose a volume: sound effects, notifications, voice messages, in call")),
				# Translators: In the keyboard shortcuts list.
				("F7, F8", _("Volume down, volume up")),
				# Translators: In the keyboard shortcuts list.
				("NVDA+Ctrl+Tab", _("To WhatsApp Access's window, and back")),
				# Translators: In the keyboard shortcuts list: calls the person of the chat.
				("Ctrl+Shift+C", _("Voice call")),
				# Translators: In the keyboard shortcuts list: works from any program.
				("NVDA+Alt+A", _("Answer a call, or show the call's window")),
				# Translators: In the keyboard shortcuts list: works from any program.
				("NVDA+Alt+H", _("Decline or end a call")),
				# Translators: In the keyboard shortcuts list: works from any program.
				("NVDA+Alt+M", _("Microphone off or on during a call")),
				# Translators: In the keyboard shortcuts list.
				("Ctrl+Tab", _("Next section; in a chat, next chat")),
				# Translators: In the keyboard shortcuts list.
				("Ctrl+Shift+Tab", _("Previous section; in a chat, previous chat")),
				# Translators: In the keyboard shortcuts list.
				("Ctrl+J", _("How far downloads and uploads are")),
				# Translators: In the keyboard shortcuts list.
				("Ctrl+/", _("Keyboard shortcuts")),
				# Translators: In the keyboard shortcuts list.
				("Escape", _("Close chat, or close the window; Telegram stays connected")),
				# Translators: In the keyboard shortcuts list.
				("Ctrl+W", _("Close the open chat; the chat list stays")),
			],
		),
		(
			# Translators: A section of the keyboard shortcuts list.
			_("Chat list"),
			[
				# Translators: In the keyboard shortcuts list.
				("Alt+S", _("Search chats")),
				# Translators: In the keyboard shortcuts list: Alt+Shift+1 to Alt+Shift+6 and the chat filters
				# they choose.
				(_("Alt+Shift+1 to Alt+Shift+6"), _("All, Unread, Personal, Groups, Channels, Bots")),
				(
					# Translators: In the keyboard shortcuts list: the keys for the user's own Telegram folders.
					_("Alt+Shift+7 to Alt+Shift+9"),
					# Translators: In the keyboard shortcuts list: the user's own Telegram folders.
					_("Your first three Telegram folders; the rest are in Filter"),
				),
				# Translators: In the keyboard shortcuts list.
				("Alt+U", _("Next unread chat")),
				# Translators: In the keyboard shortcuts list.
				("Enter", _("Open chat")),
				# Translators: In the keyboard shortcuts list.
				(_("Applications"), _("Archive, mute, pin, mark as unread, delete")),
				# Translators: In the keyboard shortcuts list.
				("Delete", _("Delete chat or leave the group")),
			],
		),
		(
			# Translators: A section of the keyboard shortcuts list: keys in an open chat.
			_("Chat"),
			[
				# Translators: In the keyboard shortcuts list.
				("Alt+1", _("Messages")),
				# Translators: In the keyboard shortcuts list: Alt+2 goes to the open chat's first unread message.
				("Alt+2", _("First unread message")),
				# Translators: In the keyboard shortcuts list: Alt+3 goes back to the chat list, the chat stays open.
				("Alt+3", _("Chat list")),
				# Translators: In the keyboard shortcuts list.
				("Alt+E", _("Type a message")),
				# Translators: In the keyboard shortcuts list.
				("Alt+T", _("Online or last seen")),
				# Translators: In the keyboard shortcuts list.
				("Alt+A", _("Attach: files, contact, poll, sticker, GIF")),
				# Translators: In the keyboard shortcuts list.
				("Ctrl+F", _("Search messages in this chat")),
				# Translators: In the keyboard shortcuts list.
				("Ctrl+Shift+F", _("Search messages in all chats")),
				# Translators: In the keyboard shortcuts list.
				("Alt+4", _("Pinned messages")),
				# Translators: In the keyboard shortcuts list.
				("Ctrl+Shift+M", _("Next unread mention")),
				# Translators: In the keyboard shortcuts list: reactions to the user's own messages.
				("Ctrl+Shift+Y", _("Next new reaction to your messages")),
				(
					"Ctrl+T",
					# Translators: In the keyboard shortcuts list: Ctrl+T on a message or in the message box.
					_("Translate a message into your language; twice, show it. In the box, your text"),
				),
			],
		),
		(
			# Translators: A section of the keyboard shortcuts list: keys in the message box.
			_("Typing a message"),
			[
				# Translators: In the keyboard shortcuts list.
				("Enter", _("Send")),
				# Translators: In the keyboard shortcuts list.
				("Shift+Enter", _("New line")),
				# Translators: In the keyboard shortcuts list: sends without a notification sound for the others.
				("Ctrl+Shift+Enter", _("Send silently")),
				# Translators: In the keyboard shortcuts list.
				("Ctrl+Alt+Enter", _("Schedule the message")),
				# Translators: In the keyboard shortcuts list: Up Arrow in the empty message box.
				(_("Up Arrow, in the empty box"), _("Edit last message")),
				# Translators: In the keyboard shortcuts list.
				("Escape", _("Cancel reply or edit")),
				# Translators: In the keyboard shortcuts list: formatting in the message box.
				(_("Ctrl+B, Ctrl+I, Ctrl+Shift+X"), _("Bold, italic, strikethrough")),
				# Translators: In the keyboard shortcuts list: formatting in the message box.
				(_("Ctrl+Shift+M, Ctrl+Shift+P"), _("Monospace, spoiler")),
				# Translators: In the keyboard shortcuts list: "/" at the start of a message.
				(_("/ at the start"), _("A bot's commands, Up and Down Arrow to choose")),
				# Translators: In the keyboard shortcuts list: "@" in a group.
				(_("@ in a group"), _("Mention someone, Up and Down Arrow to choose")),
				# Translators: In the keyboard shortcuts list: ":" and part of an emoji's name.
				(_(":name, such as :smile"), _("Emoji, Left and Right Arrow to choose")),
			],
		),
		(
			# Translators: A section of the keyboard shortcuts list: keys on a message in the messages list.
			_("Messages"),
			[
				# Translators: In the keyboard shortcuts list.
				("Enter", _("Play or pause a voice message; open a photo, video or file")),
				# Translators: In the keyboard shortcuts list: on the voice message playing.
				(_("Left Arrow, Right Arrow"), _("Back or on 5 seconds in the voice message playing")),
				# Translators: In the keyboard shortcuts list.
				("Ctrl+S", _("Voice message speed: 1, 1.5, 2, 2.5 or 3 times")),
				# Translators: In the keyboard shortcuts list: selecting messages to forward or delete together.
				("Space", _("Select or unselect a message; Alt+F and Delete then act on all selected")),
				# Translators: In the keyboard shortcuts list.
				("Alt+R", _("Reply")),
				# Translators: In the keyboard shortcuts list.
				("Alt+Y", _("React")),
				# Translators: In the keyboard shortcuts list.
				("Alt+F", _("Forward")),
				# Translators: In the keyboard shortcuts list.
				("Alt+C", _("Open the message's text, to read it by character, word or line")),
				# Translators: In the keyboard shortcuts list.
				("Ctrl+C", _("Copy")),
				# Translators: In the keyboard shortcuts list.
				("Alt+D", _("Download to the Downloads folder")),
				# Translators: In the keyboard shortcuts list.
				("Alt+L", _("Open link")),
				# Translators: In the keyboard shortcuts list.
				("Alt+Q", _("Go to the message it answers")),
				# Translators: In the keyboard shortcuts list.
				("Alt+P", _("Read the text in a photo")),
				# Translators: In the keyboard shortcuts list.
				("Alt+V", _("Turn a voice message into text")),
				# Translators: In the keyboard shortcuts list.
				("Alt+M", _("Save the message to Saved Messages")),
				# Translators: In the keyboard shortcuts list: in channels and supergroups.
				("Alt+K", _("Copy the message's link")),
				# Translators: In the keyboard shortcuts list: a bot's buttons under its message.
				("Alt+B", _("Bot buttons")),
				# Translators: In the keyboard shortcuts list.
				("Delete", _("Delete message")),
				# Translators: In the keyboard shortcuts list.
				(_("Applications"), _("Edit, reply, forward and more")),
				# Translators: In the keyboard shortcuts list: Up Arrow on the first message of a chat.
				(_("Up Arrow, on the first message"), _("Load older messages")),
			],
		),
		(
			# Translators: A section of the keyboard shortcuts list: recording voice messages.
			_("Voice messages"),
			[
				# Translators: In the keyboard shortcuts list.
				("Ctrl+R", _("Record; while recording, stop and listen")),
				# Translators: In the keyboard shortcuts list.
				("Ctrl+Shift+R", _("Send voice message")),
				# Translators: In the keyboard shortcuts list.
				("Ctrl+Shift+D", _("Pause or resume recording")),
				# Translators: In the keyboard shortcuts list.
				(_("Ctrl+D or Escape"), _("Delete voice message")),
			],
		),
	]


def shortcutsText() -> str:
	"""The list as text to read line by line: each section's title, then one shortcut per line."""
	blocks = []
	for title, items in sections():
		blocks.append("\n".join([title, *(f"{keys}: {action}" for keys, action in items)]))
	return "\n\n".join(blocks)
