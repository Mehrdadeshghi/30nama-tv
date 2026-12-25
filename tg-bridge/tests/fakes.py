"""Fake Telegram side shared by the tests and fake_server.py (no pytest needed here)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import app as bridge  # noqa: E402

DATA = bytes((i * 7 + (i >> 11)) & 255 for i in range(3 * 1024 * 1024 + 777))


class FakeSource:
    username = 'NamaTvBot'

    def __init__(self):
        self.reads = []

    async def read(self, v, start, end):
        # like Telegram: aligned 512 KB pieces, the bridge cuts them to the asked range
        self.reads.append((start, end))
        base = start - start % bridge.CHUNK
        skip, left = start - base, end - start + 1
        pos = base
        while left > 0:
            chunk = DATA[pos:pos + bridge.CHUNK]
            pos += bridge.CHUNK
            if skip:
                chunk, skip = chunk[skip:], 0
            chunk = chunk[:left]
            left -= len(chunk)
            yield chunk

    async def thumb(self, v):
        return b'\xff\xd8jpeg' if v['id'] == '1' else None
