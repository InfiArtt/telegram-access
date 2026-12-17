# Telegram Access add-on
# Copyright (C) 2026 InfiArtt
# This file is covered by the GNU General Public License.

"""Voice calls between two people: Telegram's signaling through Telethon, the sound through ntgcalls.

ntgcalls (LGPL-3, in lib/calls) is Telegram's call library over WebRTC. It records the microphone and plays the
other person on the speaker itself; this module only tells it what Telegram said, in the order Telegram's own
apps do (as py-tgcalls does):

- calling: the Diffie-Hellman settings, a key part sent as a hash with phone.requestCall, the other side's
  part when they answer (phoneCallAccepted), the key, phone.confirmCall, then connecting;
- answering: the caller's hash from phoneCallRequested, our part with phone.acceptCall, the caller's part with
  the key's fingerprint (phoneCall), the key, then connecting.

Everything here runs in Telethon's thread. What changes goes to the main thread as a "call" event with a dict:
id, userId, name, incoming, ringing, connected, ended, muted, reason (busy, declined, missed, hangup, noAnswer,
failed, error, elsewhere), emojis (the key's four emoji, the same on both sides) and duration (seconds, once ended).
"""

import asyncio
import json
import os
import random
import struct
import sys
import time
from typing import Any

from telethon import utils
from telethon.tl import functions, types

CALLS_LIB = os.path.join(os.path.dirname(__file__), "lib", "calls")
# How long a call rings before it counts as not answered, as Telegram's apps wait.
RING_SECONDS = 60
# How long answering may take before the call connects.
CONNECT_SECONDS = 30
SAMPLE_RATE = 48000
CHANNELS = 2

_module: Any = None


def _debug(what: str) -> None:
	"""Note in NVDA's log something that failed but lets the call go on, for finding out why a call fails."""
	try:
		from logHandler import log

		log.debugWarning(f"Telegram Access call: {what}", exc_info=True)
	except ImportError:
		pass


def available() -> bool:
	"""Whether this NVDA can make calls: ntgcalls is only built for 64-bit Python 3.13, NVDA 2026.1 and later."""
	if struct.calcsize("P") != 8 or sys.version_info[:2] != (3, 13):
		return False
	try:
		return any(name.endswith(".pyd") for name in os.listdir(CALLS_LIB))
	except OSError:
		return False


def ntgcalls() -> Any:
	"""The ntgcalls module, loaded the first time a call needs it: it is large and most sessions make none."""
	global _module
	if _module is None:
		if CALLS_LIB not in sys.path:
			sys.path.append(CALLS_LIB)
		import ntgcalls as module

		_module = module
	return _module


def pickDevice(devices: list, wanted: str, byId: bool) -> Any:
	"""The device the settings chose, by its Windows id (speakers) or the start of its name (microphones, whose
	names the waveIn list cuts at 31 letters); else the first, which ntgcalls lists as Windows' default."""
	if wanted:
		for device in devices:
			if byId:
				try:
					if json.loads(device.metadata).get("uid") == wanted:
						return device
				except (ValueError, AttributeError):
					continue
			elif device.name.startswith(wanted) or wanted in device.name:
				return device
	return devices[0] if devices else None


class CallEnded(Exception):
	"""The call ended while waiting for the other side: they declined, were busy, or hung up."""


class CallEngine:
	def __init__(self, session: Any) -> None:
		self.session = session
		self._binding: Any = None
		self.call: dict | None = None
		self._input: types.InputPhoneCall | None = None
		self._gaHash = b""
		self._wait: asyncio.Future | None = None
		self._connected: asyncio.Future | None = None
		self._connectedAt = 0.0
		self._accepting = False
		self.makeOutput: Any = None
		"""Given by the plugin: makes a callAudio.CallOutput for a speaker's id, so the add-on plays the other
		person at its own volume. Without it, or if it fails, ntgcalls plays them on the speaker itself."""
		self._output: Any = None

	@property
	def _client(self) -> Any:
		return self.session._client

	@property
	def busy(self) -> bool:
		return bool(self.call and not self.call.get("ended"))

	# ntgcalls -------------------------------------------------------------------------------------------

	def _ntg(self) -> Any:
		if self._binding is None:
			module = ntgcalls()
			binding = module.NTgCalls()
			loop = asyncio.get_running_loop()
			# ntgcalls calls these from its own threads.
			binding.on_signaling_data(
				lambda userId, data: loop.call_soon_threadsafe(self._sendSignaling, userId, bytes(data))
			)
			binding.on_connection_change(
				lambda userId, info: loop.call_soon_threadsafe(self._connectionChanged, userId, info.state)
			)
			binding.on_frames(lambda userId, mode, device, frames: self._frames(mode, frames))
			self._binding = binding
		return self._binding

	def _protocol(self) -> types.PhoneCallProtocol:
		protocol = ntgcalls().NTgCalls.get_protocol()
		return types.PhoneCallProtocol(
			min_layer=protocol.min_layer,
			max_layer=protocol.max_layer,
			udp_p2p=protocol.udp_p2p,
			udp_reflector=protocol.udp_reflector,
			library_versions=list(protocol.library_versions),
		)

	async def _setDevices(self, userId: int, microphone: str, speaker: str) -> None:
		"""Record from the chosen microphone and play the other person on the chosen speaker."""
		module = ntgcalls()
		devices = module.NTgCalls.get_media_devices()
		mic = pickDevice(list(devices.microphone), microphone, byId=False)
		out = pickDevice(list(devices.speaker), speaker, byId=True)

		def audio(device: Any) -> Any:
			if device is None:
				return None
			return module.AudioDescription(
				module.MediaSource.DEVICE, SAMPLE_RATE, CHANNELS, device.metadata, False
			)

		binding = self._ntg()
		await binding.set_stream_sources(
			userId, module.StreamMode.CAPTURE, module.MediaDescription(audio(mic), None, None, None)
		)
		playback = self._ownPlayback(module, out)
		# For PLAYBACK ntgcalls reads the device from the first ("microphone") slot too, as py-tgcalls' RecordStream
		# fills it: in the second slot the other person was never played.
		await binding.set_stream_sources(
			userId,
			module.StreamMode.PLAYBACK,
			module.MediaDescription(playback or audio(out), None, None, None),
		)

	def _ownPlayback(self, module: Any, speaker: Any) -> Any:
		"""Sound handed over to the add-on (see makeOutput), or None to let ntgcalls play it."""
		self._closeOutput()
		if self.makeOutput is None:
			return None
		deviceId = ""
		if speaker is not None:
			try:
				deviceId = json.loads(speaker.metadata).get("uid", "")
			except (ValueError, AttributeError):
				deviceId = ""
		try:
			self._output = self.makeOutput(deviceId)
		except Exception:  # noqa: BLE001 - ntgcalls then plays it itself
			_debug("could not open the add-on's own call output")
			return None
		return module.AudioDescription(module.MediaSource.EXTERNAL, SAMPLE_RATE, CHANNELS, "", False)

	def _frames(self, mode: Any, frames: list) -> None:
		"""From ntgcalls' thread: the other person's sound, for the add-on's own output."""
		output = self._output
		if output is None or mode != ntgcalls().StreamMode.PLAYBACK:
			return
		for frame in frames:
			output.write(bytes(frame.data))

	def _closeOutput(self) -> None:
		output, self._output = self._output, None
		if output is not None:
			output.close()

	async def _dhConfig(self) -> Any:
		config = await self._client(functions.messages.GetDhConfigRequest(version=0, random_length=256))
		return ntgcalls().DhConfig(config.g, config.p, config.random)

	@staticmethod
	def _servers(connections: list) -> list:
		module = ntgcalls()
		servers = []
		for server in connections:
			if isinstance(server, types.PhoneConnectionWebrtc):
				servers.append(
					module.RTCServer(
						server.id,
						server.ip,
						server.ipv6,
						server.port,
						server.username,
						server.password,
						bool(server.turn),
						bool(server.stun),
						False,
						None,
					)
				)
			else:
				servers.append(
					module.RTCServer(
						server.id,
						server.ip,
						server.ipv6,
						server.port,
						None,
						None,
						True,
						False,
						bool(server.tcp),
						server.peer_tag,
					)
				)
		return servers

	# Telling the main thread ----------------------------------------------------------------------------

	def _emit(self) -> None:
		if self.call is not None:
			self.session._emit("call", dict(self.call))

	def _new(self, userId: int, name: str, incoming: bool) -> None:
		self.call = {
			"id": 0,
			"userId": userId,
			"name": name,
			"incoming": incoming,
			"ringing": incoming,
			"connected": False,
			"ended": False,
			"muted": False,
			"reason": "",
			"emojis": "",
			"duration": 0,
		}
		self._input = None
		self._gaHash = b""
		self._wait = None
		self._connected = None
		self._connectedAt = 0.0
		self._accepting = False

	async def _end(self, reason: str) -> None:
		"""The call is over: stop the sound, say why, and forget it."""
		call = self.call
		if call is None or call.get("ended"):
			return
		call["ended"] = True
		call["ringing"] = False
		call["reason"] = reason
		call["duration"] = int(time.monotonic() - self._connectedAt) if self._connectedAt else 0
		for future in (self._wait, self._connected):
			if future is not None and not future.done():
				future.set_exception(CallEnded())
				# Nobody may be waiting any more; this keeps asyncio from logging it.
				future.exception()
		if self._binding is not None:
			try:
				await self._binding.stop(call["userId"])
			except Exception:  # noqa: BLE001 - not started yet, or already stopped
				_debug("not started yet, or already stopped")
		self._closeOutput()
		self._emit()
		self.call = None
		self._input = None

	async def _discard(self, reason: types.TypePhoneCallDiscardReason) -> None:
		if self._input is None:
			return
		duration = int(time.monotonic() - self._connectedAt) if self._connectedAt else 0
		try:
			await self._client(
				functions.phone.DiscardCallRequest(
					peer=self._input, duration=duration, reason=reason, connection_id=0, video=False
				)
			)
		except Exception:  # noqa: BLE001 - the call may already be gone on Telegram's side
			_debug("the call may already be gone on Telegram's side")

	# What the user does ---------------------------------------------------------------------------------

	async def start(self, userId: int, name: str, microphone: str, speaker: str) -> None:
		"""Call someone: ring them, wait for them to answer, then connect."""
		if self.busy:
			from .telegram import TelegramError

			raise TelegramError("inCall")
		self._new(userId, name, incoming=False)
		self._emit()
		try:
			binding = self._ntg()
			dh = await self._dhConfig()
			await binding.create_p2p_call(userId)
			await self._setDevices(userId, microphone, speaker)
			gaHash = await binding.init_exchange(userId, dh, None)
			user = utils.get_input_user(await self._client.get_input_entity(userId))
			self._wait = asyncio.get_running_loop().create_future()
			result = await self._client(
				functions.phone.RequestCallRequest(
					user_id=user,
					g_a_hash=bytes(gaHash),
					protocol=self._protocol(),
					video=False,
					random_id=random.randint(0, 0x7FFFFFFF),
				)
			)
			phoneCall = result.phone_call
			self._input = types.InputPhoneCall(id=phoneCall.id, access_hash=phoneCall.access_hash)
			if self.call is not None:
				self.call["id"] = phoneCall.id
			try:
				accepted = await asyncio.wait_for(self._wait, RING_SECONDS)
			except TimeoutError:
				await self._discard(types.PhoneCallDiscardReasonMissed())
				await self._end("noAnswer")
				return
			auth = await binding.exchange_keys(userId, accepted.g_b, 0)
			confirmed = await self._client(
				functions.phone.ConfirmCallRequest(
					peer=self._input,
					g_a=bytes(auth.g_a_or_b),
					key_fingerprint=auth.key_fingerprint,
					protocol=self._protocol(),
				)
			)
			await self._connect(userId, confirmed.phone_call)
		except CallEnded:
			return
		except (TimeoutError, ConnectionError):
			# The two sides could not reach each other: said as the call failing.
			await self._discard(types.PhoneCallDiscardReasonDisconnect())
			await self._end("failed")
		except Exception:
			# Telegram refused, such as the person's privacy: the error says why, the end says nothing more.
			await self._discard(types.PhoneCallDiscardReasonDisconnect())
			await self._end("error")
			raise

	async def accept(self, microphone: str, speaker: str) -> None:
		"""Answer the call that is ringing."""
		call = self.call
		if call is None or not call.get("incoming") or not call.get("ringing") or self._accepting:
			return
		self._accepting = True
		call["ringing"] = False
		self._emit()
		userId = call["userId"]
		try:
			binding = self._ntg()
			dh = await self._dhConfig()
			await binding.create_p2p_call(userId)
			await self._setDevices(userId, microphone, speaker)
			gb = await binding.init_exchange(userId, dh, self._gaHash)
			self._wait = asyncio.get_running_loop().create_future()
			await self._client(
				functions.phone.AcceptCallRequest(peer=self._input, g_b=bytes(gb), protocol=self._protocol())
			)
			confirmed = await asyncio.wait_for(self._wait, CONNECT_SECONDS)
			await binding.exchange_keys(userId, confirmed.g_a_or_b, confirmed.key_fingerprint)
			await self._connect(userId, confirmed)
		except CallEnded:
			return
		except (TimeoutError, ConnectionError):
			# The two sides could not reach each other: said as the call failing.
			await self._discard(types.PhoneCallDiscardReasonDisconnect())
			await self._end("failed")
		except Exception:
			# Telegram refused, such as the person's privacy: the error says why, the end says nothing more.
			await self._discard(types.PhoneCallDiscardReasonDisconnect())
			await self._end("error")
			raise

	async def _connect(self, userId: int, phoneCall: types.PhoneCall) -> None:
		binding = self._ntg()
		self._connected = asyncio.get_running_loop().create_future()
		custom = phoneCall.custom_parameters.data if phoneCall.custom_parameters else None
		await binding.connect_p2p(
			userId,
			self._servers(phoneCall.connections),
			list(phoneCall.protocol.library_versions),
			bool(phoneCall.p2p_allowed),
			custom,
		)
		try:
			emojis = await binding.get_emojis_fingerprint(userId)
			if self.call is not None and emojis:
				self.call["emojis"] = emojis if isinstance(emojis, str) else " ".join(emojis)
		except Exception:  # noqa: BLE001 - the call works without them
			_debug("the call works without them")
		await asyncio.wait_for(self._connected, CONNECT_SECONDS)
		self._connectedAt = time.monotonic()
		if self.call is not None:
			self.call["connected"] = True
			self._emit()

	async def hangUp(self) -> None:
		"""Decline the call that rings, or end the call."""
		call = self.call
		if call is None or call.get("ended"):
			return
		if call.get("incoming") and call.get("ringing"):
			# Telegram's apps decline with "busy", which the caller hears as the line being busy.
			await self._discard(types.PhoneCallDiscardReasonBusy())
			await self._end("declined")
			return
		if not call.get("connected") and not call.get("incoming"):
			await self._discard(types.PhoneCallDiscardReasonMissed())
		else:
			await self._discard(types.PhoneCallDiscardReasonHangup())
		await self._end("hangup")

	async def setMuted(self, muted: bool) -> bool:
		call = self.call
		if call is None or not call.get("connected"):
			return False
		binding = self._ntg()
		if muted:
			await binding.mute(call["userId"])
		else:
			await binding.unmute(call["userId"])
		call["muted"] = muted
		self._emit()
		return muted

	async def changeDevices(self, microphone: str, speaker: str) -> None:
		"""Another microphone or speaker, during the call too."""
		call = self.call
		if call is not None and self._binding is not None and (call.get("connected") or self._accepting):
			await self._setDevices(call["userId"], microphone, speaker)

	# What Telegram and ntgcalls say ---------------------------------------------------------------------

	def _sendSignaling(self, userId: int, data: bytes) -> None:
		if self._input is None or self.call is None or self.call["userId"] != userId:
			return

		async def send() -> None:
			try:
				await self._client(functions.phone.SendSignalingDataRequest(peer=self._input, data=data))
			except Exception:  # noqa: BLE001 - a lost packet; WebRTC sends again
				_debug("a lost packet; WebRTC sends again")

		asyncio.ensure_future(send())

	def _connectionChanged(self, userId: int, state: Any) -> None:
		call = self.call
		if call is None or call["userId"] != userId or call.get("ended"):
			return
		states = ntgcalls().ConnectionState
		if state == states.CONNECTED:
			if self._connected is not None and not self._connected.done():
				self._connected.set_result(True)
		elif state in (states.FAILED, states.TIMEOUT, states.CLOSED):
			if self._connected is not None and not self._connected.done():
				self._connected.set_exception(ConnectionError("the call could not connect"))
				return

			async def lost() -> None:
				await self._discard(types.PhoneCallDiscardReasonDisconnect())
				await self._end("failed")

			asyncio.ensure_future(lost())

	def _isCurrent(self, phoneCall: Any) -> bool:
		return bool(self.call and self.call.get("id") == phoneCall.id)

	async def onUpdate(self, update: Any) -> None:
		if isinstance(update, types.UpdatePhoneCallSignalingData):
			call = self.call
			if call is not None and self._input is not None and update.phone_call_id == self._input.id:
				try:
					await self._ntg().send_signaling_data(call["userId"], bytes(update.data))
				except Exception:  # noqa: BLE001 - before ntgcalls is ready for it
					_debug("before ntgcalls is ready for it")
			return
		if not isinstance(update, types.UpdatePhoneCall):
			return
		phoneCall = update.phone_call
		if isinstance(phoneCall, types.PhoneCallRequested):
			await self._requested(phoneCall)
		elif isinstance(phoneCall, types.PhoneCallWaiting):
			# On the caller's side: receive_date is when the other person's phone started ringing.
			call = self.call
			if (
				self._isCurrent(phoneCall)
				and not call["incoming"]
				and phoneCall.receive_date
				and not call["ringing"]
			):
				call["ringing"] = True
				self._emit()
		elif isinstance(phoneCall, types.PhoneCallAccepted):
			call = self.call
			if not self._isCurrent(phoneCall):
				return
			if call["incoming"] and not self._accepting:
				# Answered on another of the user's devices.
				await self._end("elsewhere")
			elif self._wait is not None and not self._wait.done():
				self._wait.set_result(phoneCall)
		elif isinstance(phoneCall, types.PhoneCall):
			call = self.call
			if not self._isCurrent(phoneCall):
				return
			if call["incoming"] and not self._accepting:
				await self._end("elsewhere")
			elif call["incoming"] and self._wait is not None and not self._wait.done():
				self._wait.set_result(phoneCall)
		elif isinstance(phoneCall, types.PhoneCallDiscarded):
			if not self._isCurrent(phoneCall):
				return
			call = self.call
			reason = phoneCall.reason
			if isinstance(reason, types.PhoneCallDiscardReasonBusy):
				name = "busy" if not call["incoming"] else "hangup"
			elif isinstance(reason, types.PhoneCallDiscardReasonMissed):
				name = "missed"
			elif isinstance(reason, types.PhoneCallDiscardReasonDisconnect):
				name = "failed"
			elif not call["connected"] and not call["incoming"]:
				name = "declined"
			else:
				name = "hangup"
			await self._end(name)

	async def _requested(self, phoneCall: types.PhoneCallRequested) -> None:
		peer = types.InputPhoneCall(id=phoneCall.id, access_hash=phoneCall.access_hash)
		if self.busy:
			# Already in a call: the new caller hears the line busy, as in Telegram's apps.
			try:
				await self._client(
					functions.phone.DiscardCallRequest(
						peer=peer, duration=0, reason=types.PhoneCallDiscardReasonBusy(), connection_id=0
					)
				)
			except Exception:  # noqa: BLE001 - it ends anyway
				_debug("it ends anyway")
			return
		userId = phoneCall.admin_id
		name = str(userId)
		try:
			from .telegram import _displayName

			name = _displayName(await self._client.get_entity(userId))
		except Exception:  # noqa: BLE001 - said by number then
			_debug("said by number then")
		self._new(userId, name, incoming=True)
		self.call["id"] = phoneCall.id
		self._input = peer
		self._gaHash = bytes(phoneCall.g_a_hash)
		self._emit()
		try:
			# Tells the caller it rings here.
			await self._client(functions.phone.ReceivedCallRequest(peer=peer))
		except Exception:  # noqa: BLE001 - it still rings
			_debug("it still rings")
