# Telegram Access add-on
# Copyright (C) 2026 InfiArtt
# This file is covered by the GNU General Public License.

"""The add-on's identity at Telegram: its API ID and API hash.

Every program that uses Telegram as a person needs them, but they belong to the program, not to the person:
anyone can log in through them. Releases carry InfiArtt's, put in by build_addon.py as builtInApi.py, which is
never in the repository; so users log in with their phone number alone, as in Telegram's own apps. Someone who
prefers their own, from my.telegram.org, can enter them in the add-on's settings, and those win.
It imports nothing from NVDA, so it can be tested on its own.
"""


def builtIn() -> tuple[int, str]:
	"""The API ID and hash this copy of the add-on was built with, or (0, "") for a build without them."""
	try:
		from . import builtInApi
	except ImportError:
		return 0, ""
	return int(getattr(builtInApi, "API_ID", 0) or 0), str(getattr(builtInApi, "API_HASH", "") or "")


def isValid(apiId: int | str, apiHash: str) -> bool:
	"""Whether these look like an API ID and hash: a number, and 32 hexadecimal digits."""
	return (
		str(apiId).isdigit()
		and int(apiId) > 0
		and len(apiHash) == 32
		and all(c in "0123456789abcdefABCDEF" for c in apiHash)
	)


def credentials(ownId: int, ownHash: str) -> tuple[int, str]:
	"""What to log in with: the user's own when they entered both, else the built-in ones."""
	if ownId and ownHash:
		return ownId, ownHash
	return builtIn()


def available(ownId: int, ownHash: str) -> bool:
	"""Whether there is anything to log in with, so the login can skip asking for an API ID."""
	apiId, apiHash = credentials(ownId, ownHash)
	return bool(apiId and apiHash)
