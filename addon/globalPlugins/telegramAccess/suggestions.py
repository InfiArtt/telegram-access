# Telegram Access add-on
# Copyright (C) 2026 InfiArtt
# This file is covered by the GNU General Public License.

"""What the message box offers while typing: a bot's commands after "/", people after "@", emoji after ":".

The matching is plain Python with no NVDA in it, so it can be tested. The emoji and their names come from NVDA's
own CLDR files, in English and in NVDA's language, so ":senyum" works as well as ":smile".
"""

import os
import re
import unicodedata

# "/" at the very start of the message, as Telegram's apps offer commands only there.
COMMAND_PATTERN = re.compile(r"^/([A-Za-z0-9_]*)$")
# "@" at the start or after a space, then what was typed of the name.
MENTION_PATTERN = re.compile(r"(?:^|\s)@([^\s@]*)$")
# ":" and at least two letters of an emoji's name, at the start or after a space, as in WhatsApp Access; so
# times such as 10:30 and links do not offer emoji.
EMOJI_PATTERN = re.compile(r"(?:^|\s):([^\W\d][\w+\-]+)$")
# "@bot something" at the very start of the message: ask an inline bot such as @gif or @wiki, as Telegram's apps do.
INLINE_PATTERN = re.compile(r"^@([A-Za-z][A-Za-z0-9_]{2,31}) (.*)$", re.DOTALL)
LIMIT = 20


def inlineQuery(text: str, position: int) -> tuple[str, str] | None:
	"""The bot's username and what is asked of it, when the message box starts with "@bot " before the cursor."""
	match = INLINE_PATTERN.match(text[:position])
	return (match.group(1), match.group(2)) if match else None


def searchKey(text: str) -> str:
	"""Fold case and accents away, so "cafe" finds "café" and "isik" finds "Işık"."""
	decomposed = unicodedata.normalize("NFKD", text.casefold().replace("ı", "i"))
	return "".join(c for c in decomposed if not unicodedata.combining(c))


def typedAt(pattern: re.Pattern, text: str, position: int) -> str | None:
	"""What was typed after the mark just before the cursor, or None when the cursor is not after one."""
	match = pattern.search(text[:position])
	return match.group(1) if match else None


def replaceTyped(pattern: re.Pattern, text: str, position: int, replacement: str) -> tuple[str, int]:
	"""Put the replacement in place of the mark and what was typed after it; the new text and cursor."""
	match = pattern.search(text[:position])
	if not match:
		return text, position
	start = match.start(1) - 1
	return text[:start] + replacement + text[position:], start + len(replacement)


def matchCommands(commands: list[dict], typed: str) -> list[dict]:
	"""Commands ({"command", "description"}) starting with what was typed after "/"."""
	key = typed.casefold()
	return [c for c in commands if c["command"].casefold().startswith(key)][:LIMIT]


def matchPeople(people: list[dict], typed: str) -> list[dict]:
	"""People ({"name", "username"}) whose username or a word of whose name starts with what was typed."""
	key = searchKey(typed)
	if not key:
		return people[:LIMIT]
	found = []
	for person in people:
		words = searchKey(person["name"]).split()
		if searchKey(person.get("username") or "").startswith(key) or any(w.startswith(key) for w in words):
			found.append(person)
	return found[:LIMIT]


def isEmoji(symbol: str) -> bool:
	"""Whether a CLDR entry is an emoji, not a letter or punctuation mark it also names."""
	first = ord(symbol[0])
	return first >= 0x1F000 or "️" in symbol or "‍" in symbol or 0x2600 <= first <= 0x27BF


def readCldr(path: str) -> list[tuple[str, str]]:
	"""The (emoji, name) pairs in one of NVDA's cldr.dic files, in its order."""
	pairs = []
	try:
		with open(path, encoding="utf-8-sig") as stream:
			for line in stream:
				parts = line.rstrip("\n").split("\t")
				if len(parts) >= 2 and parts[0] and parts[1] and isEmoji(parts[0]):
					pairs.append((parts[0], parts[1]))
	except OSError:
		pass
	return pairs


def emojiNames(localeFolder: str, language: str) -> list[tuple[str, list[str]]]:
	"""Each emoji with its names: English, then NVDA's language when it has its own file."""
	names: dict[str, list[str]] = {}
	files = [os.path.join(localeFolder, "en", "cldr.dic")]
	for code in (language, language.split("_")[0]):
		path = os.path.join(localeFolder, code, "cldr.dic")
		if code != "en" and os.path.isfile(path):
			files.append(path)
			break
	for path in files:
		for emoji, name in readCldr(path):
			# Skin tones would fill the list with the same emoji five more times.
			if not any(0x1F3FB <= ord(c) <= 0x1F3FF for c in emoji):
				names.setdefault(emoji, []).append(searchKey(name))
	return list(names.items())


def matchEmoji(emoji: list[tuple[str, list[str]]], typed: str) -> list[str]:
	"""Emoji with a name starting with what was typed first, then those with a later word starting so."""
	key = searchKey(typed.replace("_", " ").replace("-", " "))
	first, then = [], []
	for symbol, names in emoji:
		if any(name.startswith(key) for name in names):
			first.append(symbol)
		elif any(f" {key}" in name for name in names):
			then.append(symbol)
	return (first + then)[:LIMIT]


def utf16Length(text: str) -> int:
	"""How many UTF-16 units Telegram counts in the text: emoji outside the first plane count as two."""
	return len(text.encode("utf-16-le")) // 2


def mentionEntities(text: str, mentioned: list[tuple[str, int]]) -> list[tuple[int, int, int]]:
	"""(offset, length, user id) of each name put in by a mention that is still in the text, in text order."""
	spans: list[tuple[int, int, int]] = []
	for name, userId in mentioned:
		start = text.find(name)
		while start >= 0 and any(start < end and begin < start + len(name) for begin, end, _id in spans):
			start = text.find(name, start + 1)
		if start >= 0:
			spans.append((start, start + len(name), userId))
	return [
		(utf16Length(text[:begin]), utf16Length(text[begin:end]), userId)
		for begin, end, userId in sorted(spans)
	]
