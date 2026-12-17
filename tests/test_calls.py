"""Calls' signaling, with a stand-in for ntgcalls and for Telegram: who is told what, in which order."""

import asyncio
import json
import types as pytypes

from telegramAccess import callEngine
from telethon.tl import functions, types


class FakeBinding:
    """Records what the engine asks of ntgcalls; connecting reports CONNECTED as the real one does."""

    def __init__(self, module):
        self.module = module
        self.done = []
        self.sources = {}
        self._connection = None

    def on_signaling_data(self, callback):
        self._signaling = callback

    def on_connection_change(self, callback):
        self._connection = callback

    async def create_p2p_call(self, userId):
        self.done.append("create")

    async def set_stream_sources(self, userId, mode, media):
        self.done.append(f"sources {mode}")
        self.sources[mode] = media

    async def init_exchange(self, userId, dh, gaHash):
        self.done.append(f"exchange {gaHash!r}")
        return b"our-part"

    async def exchange_keys(self, userId, gaOrB, fingerprint):
        self.done.append(f"keys {gaOrB!r} {fingerprint}")
        return pytypes.SimpleNamespace(g_a_or_b=b"our-key-part", key_fingerprint=99)

    async def connect_p2p(self, userId, servers, versions, p2pAllowed, custom):
        self.done.append(f"connect {len(servers)}")
        self._connection(userId, pytypes.SimpleNamespace(state="CONNECTED"))

    async def get_emojis_fingerprint(self, userId):
        return ["🐱", "🚀", "🍉", "🎈"]

    async def mute(self, userId):
        self.done.append("mute")

    async def unmute(self, userId):
        self.done.append("unmute")

    async def stop(self, userId):
        self.done.append("stop")


def fakeModule():
    module = pytypes.SimpleNamespace()
    device = pytypes.SimpleNamespace
    module.NTgCalls = pytypes.SimpleNamespace(
        get_protocol=lambda: pytypes.SimpleNamespace(
            min_layer=92, max_layer=92, udp_p2p=True, udp_reflector=True, library_versions=["9.0.0"]
        ),
        get_media_devices=lambda: pytypes.SimpleNamespace(
            microphone=[device(name="Default - Mic", metadata="{}")],
            speaker=[device(name="Default - Speakers", metadata="{}")],
        ),
    )
    module.binding = FakeBinding(module)
    module.DhConfig = lambda g, p, random: ("dh", g)
    module.AudioDescription = lambda *args: args
    module.MediaDescription = lambda *args: args
    module.MediaSource = pytypes.SimpleNamespace(DEVICE="DEVICE", EXTERNAL="EXTERNAL")
    module.StreamMode = pytypes.SimpleNamespace(CAPTURE="CAPTURE", PLAYBACK="PLAYBACK")
    module.ConnectionState = pytypes.SimpleNamespace(
        CONNECTED="CONNECTED", FAILED="FAILED", TIMEOUT="TIMEOUT", CLOSED="CLOSED"
    )
    module.RTCServer = lambda *args: args
    return module


class FakeClient:
    """Answers the requests the engine makes, and keeps them to check."""

    def __init__(self):
        self.requests = []

    async def __call__(self, request):
        self.requests.append(request)
        if isinstance(request, functions.messages.GetDhConfigRequest):
            return pytypes.SimpleNamespace(g=3, p=b"p", random=b"r")
        if isinstance(request, functions.phone.RequestCallRequest):
            return pytypes.SimpleNamespace(phone_call=waiting())
        if isinstance(request, functions.phone.ConfirmCallRequest):
            return pytypes.SimpleNamespace(phone_call=confirmed())
        return True

    async def get_input_entity(self, userId):
        return types.InputPeerUser(userId, 5)

    async def get_entity(self, userId):
        return types.User(userId, first_name="Budi")

    def names(self):
        return [type(r).__name__ for r in self.requests]


PROTOCOL = types.PhoneCallProtocol(min_layer=92, max_layer=92, library_versions=["9.0.0"])
SERVER = types.PhoneConnectionWebrtc(1, "1.2.3.4", "", 443, "u", "p", turn=True, stun=True)


def waiting(receive_date=None):
    return types.PhoneCallWaiting(7, 8, None, 1, 2, PROTOCOL, receive_date=receive_date)


def confirmed():
    return types.PhoneCall(
        7, 8, None, 2, 1, b"their-key-part", 55, PROTOCOL, [SERVER], None, p2p_allowed=True
    )


def engine():
    module = fakeModule()
    callEngine._module = module
    session = pytypes.SimpleNamespace(events=[])
    session._client = FakeClient()
    session._emit = lambda kind, data: session.events.append(data)
    calls = callEngine.CallEngine(session)
    calls._binding = None

    def ntg():
        # As the real one: ntgcalls' callbacks reach the engine through the loop.
        if calls._binding is None:
            binding = module.binding
            loop = asyncio.get_running_loop()
            binding.on_signaling_data(lambda u, d: loop.call_soon(calls._sendSignaling, u, d))
            binding.on_connection_change(
                lambda u, info: loop.call_soon(calls._connectionChanged, u, info.state)
            )
            calls._binding = binding
        return calls._binding

    calls._ntg = ntg
    return calls, session, module.binding


def run(coroutine):
    return asyncio.run(coroutine)


def test_answering_a_call():
    calls, session, binding = engine()

    async def scenario():
        await calls.onUpdate(
            types.UpdatePhoneCall(types.PhoneCallRequested(7, 8, None, 2, 1, b"their-hash", PROTOCOL))
        )
        assert session.events[-1]["incoming"] and session.events[-1]["ringing"]
        assert session.events[-1]["name"] == "Budi"
        accepting = asyncio.ensure_future(calls.accept("", ""))
        await asyncio.sleep(0)
        while "AcceptCallRequest" not in session._client.names():
            await asyncio.sleep(0)
        await calls.onUpdate(types.UpdatePhoneCall(confirmed()))
        await accepting

    run(scenario())
    assert "ReceivedCallRequest" in session._client.names()
    assert "exchange b'their-hash'" in binding.done
    assert "keys b'their-key-part' 55" in binding.done
    assert "connect 1" in binding.done
    last = session.events[-1]
    assert last["connected"] and not last["ended"]
    assert last["emojis"] == "🐱 🚀 🍉 🎈"


def test_calling_someone_who_answers_then_hanging_up():
    calls, session, binding = engine()

    async def scenario():
        calling = asyncio.ensure_future(calls.start(2, "Budi", "", ""))
        while "RequestCallRequest" not in session._client.names():
            await asyncio.sleep(0)
        await asyncio.sleep(0)
        await calls.onUpdate(types.UpdatePhoneCall(waiting(receive_date=1)))
        assert session.events[-1]["ringing"]
        await calls.onUpdate(
            types.UpdatePhoneCall(types.PhoneCallAccepted(7, 8, None, 1, 2, b"their-part", PROTOCOL))
        )
        await calling
        assert session.events[-1]["connected"]
        await calls.hangUp()

    run(scenario())
    assert "exchange None" in binding.done
    assert "keys b'their-part' 0" in binding.done
    confirm = next(r for r in session._client.requests if isinstance(r, functions.phone.ConfirmCallRequest))
    assert (confirm.g_a, confirm.key_fingerprint) == (b"our-key-part", 99)
    discard = session._client.requests[-1]
    assert isinstance(discard.reason, types.PhoneCallDiscardReasonHangup)
    assert session.events[-1]["ended"] and session.events[-1]["reason"] == "hangup"
    assert calls.call is None


def test_the_person_called_is_busy():
    calls, session, binding = engine()

    async def scenario():
        calling = asyncio.ensure_future(calls.start(2, "Budi", "", ""))
        while "RequestCallRequest" not in session._client.names():
            await asyncio.sleep(0)
        await asyncio.sleep(0)
        discarded = types.PhoneCallDiscarded(7, reason=types.PhoneCallDiscardReasonBusy())
        await calls.onUpdate(types.UpdatePhoneCall(discarded))
        await calling

    run(scenario())
    assert session.events[-1]["reason"] == "busy"
    assert "stop" in binding.done


def test_declining_and_a_second_caller_hears_busy():
    calls, session, _binding = engine()

    async def scenario():
        await calls.onUpdate(
            types.UpdatePhoneCall(types.PhoneCallRequested(7, 8, None, 2, 1, b"h", PROTOCOL))
        )
        await calls.onUpdate(
            types.UpdatePhoneCall(types.PhoneCallRequested(9, 8, None, 3, 1, b"h", PROTOCOL))
        )
        assert isinstance(session._client.requests[-1].reason, types.PhoneCallDiscardReasonBusy)
        assert session._client.requests[-1].peer.id == 9
        await calls.hangUp()

    run(scenario())
    assert session.events[-1]["reason"] == "declined"
    assert isinstance(session._client.requests[-1].reason, types.PhoneCallDiscardReasonBusy)


def test_the_chosen_devices_are_found_by_name_or_windows_id():
    device = pytypes.SimpleNamespace
    speakers = [
        device(name="Default - Speakers", metadata=json.dumps({"uid": "default"})),
        device(name="Headset", metadata=json.dumps({"uid": "{0.0.0}.{abc}"})),
    ]
    assert callEngine.pickDevice(speakers, "{0.0.0}.{abc}", byId=True).name == "Headset"
    assert callEngine.pickDevice(speakers, "", byId=True).name == "Default - Speakers"
    mics = [
        device(name="Default - Mic", metadata="{}"),
        device(name="Microphone (2- dbE GM210)", metadata="{}"),
    ]
    assert callEngine.pickDevice(mics, "Microphone (2- dbE GM210)", byId=False) is mics[1]
    assert callEngine.pickDevice([], "x", byId=False) is None


def test_the_other_person_is_played_from_the_first_slot():
    """ntgcalls plays the received audio only from MediaDescription's first slot, as for recording."""
    calls, _session, binding = engine()
    run(calls._setDevices(2, "", ""))
    capture, playback = binding.sources["CAPTURE"], binding.sources["PLAYBACK"]
    assert capture[0] is not None and capture[1:] == (None, None, None)
    assert playback[0] is not None and playback[1:] == (None, None, None)


def test_the_add_on_plays_the_other_person_itself_when_it_can():
    calls, _session, binding = engine()
    written = []

    class Output:
        def __init__(self, deviceId):
            self.deviceId = deviceId

        def write(self, pcm):
            written.append(pcm)

        def close(self):
            written.append("closed")

    calls.makeOutput = Output
    run(calls._setDevices(2, "", ""))
    playback = binding.sources["PLAYBACK"]
    assert playback[0][0] == "EXTERNAL"
    frame = pytypes.SimpleNamespace(data=b"\x01\x02")
    calls._frames("PLAYBACK", [frame])
    calls._frames("CAPTURE", [frame])
    assert written == [b"\x01\x02"]
    calls._closeOutput()
    assert written[-1] == "closed"
