"""Voice messages: the Ogg pages around Opus packets, Telegram's waveform, and libopus itself when it is built."""

import math
import struct
import zlib
from array import array

import pytest
from telegramAccess import ogg, opus


def tone(seconds: float, channels: int, frequency: float = 440.0, loudness: float = 0.5) -> bytes:
    samples = array("h")
    for index in range(int(seconds * ogg.SAMPLE_RATE)):
        value = int(32767 * loudness * math.sin(2 * math.pi * frequency * index / ogg.SAMPLE_RATE))
        samples.extend([value] * channels)
    return samples.tobytes()


def test_ogg_pages_carry_the_packets_back_out():
    writer = ogg.OggWriter(channels=2, preSkip=312)
    packets = [bytes([index % 256]) * (index * 7 % 600 + 1) for index in range(130)]
    for packet in packets:
        writer.addPacket(packet)
    channels, preSkip, read = ogg.readOpus(writer.finish())
    assert (channels, preSkip) == (2, 312)
    assert read == packets


def test_the_last_page_ends_the_stream_and_counts_every_sample():
    writer = ogg.OggWriter(channels=1, preSkip=312)
    for _index in range(60):
        writer.addPacket(b"x")
    data = writer.finish()
    last = data.rindex(b"OggS")
    flags, granule = data[last + 5], struct.unpack_from("<q", data, last + 6)[0]
    assert flags & 0x04
    assert granule == 312 + 60 * ogg.FRAME_SAMPLES


def test_a_damaged_page_is_found():
    writer = ogg.OggWriter(channels=1, preSkip=0)
    writer.addPacket(b"sound")
    data = bytearray(writer.finish())
    data[-1] ^= 0xFF
    with pytest.raises(ValueError):
        ogg.readOpus(bytes(data))


def test_ogg_checksum_is_not_zlibs():
    # Ogg's CRC is not reflected, so it differs from zlib's CRC-32 on the same bytes.
    assert ogg.crc(b"OggS") != zlib.crc32(b"OggS")
    assert ogg.crc(b"") == 0


def test_the_waveform_has_100_bars_from_0_to_31():
    quietThenLoud = tone(1, 1, loudness=0.05) + tone(1, 1, loudness=0.9)
    bars = ogg.waveform(quietThenLoud, 1)
    assert len(bars) == ogg.WAVEFORM_BARS
    assert max(bars) == ogg.WAVEFORM_MAX
    assert max(bars[:50]) < 5 < min(bars[50:])
    assert ogg.waveform(b"", 2) == [0] * ogg.WAVEFORM_BARS


needsOpus = pytest.mark.skipif(not opus.available(), reason="libopus is not built (tools/build_opus.py)")


@needsOpus
@pytest.mark.parametrize("channels", [1, 2])
def test_a_recording_survives_opus(channels):
    sound = tone(1.2, channels)
    data, seconds = opus.encodeOgg(sound, channels, 128)
    assert round(seconds, 2) == 1.2
    decoded = opus.decodeOgg(data, channels=2)
    # Back as stereo, at least as long as the recording, and as loud.
    assert len(decoded) >= int(1.2 * ogg.SAMPLE_RATE) * 4
    samples = array("h")
    samples.frombytes(decoded[: int(1.2 * ogg.SAMPLE_RATE) * 4])
    assert 0.4 * 32767 < max(samples) < 0.6 * 32767


@needsOpus
def test_libopus_is_the_version_built():
    assert opus.version().startswith("libopus 1.")
