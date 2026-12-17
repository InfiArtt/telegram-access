"""Voice messages played faster keep their length right: at 2x a second of sound takes half a second."""

import math
import struct

import pytest
from telegramAccess import sonic

pytestmark = pytest.mark.skipif(
    not sonic.available(), reason="Sonic is not built: python tools/build_sonic.py"
)


def tone(seconds, rate=48000, channels=2):
    frames = int(seconds * rate)
    samples = []
    for i in range(frames):
        value = int(8000 * math.sin(2 * math.pi * 220 * i / rate))
        samples.extend([value] * channels)
    return struct.pack(f"<{len(samples)}h", *samples)


def test_faster_is_shorter_and_one_is_the_same():
    pcm = tone(1.0)
    assert sonic.changeSpeed(pcm, 1, 48000, 2) is pcm
    for speed in (1.5, 2, 2.5, 3):
        out = sonic.changeSpeed(pcm, speed, 48000, 2)
        assert len(out) % 4 == 0
        assert abs(len(out) / len(pcm) - 1 / speed) < 0.05
