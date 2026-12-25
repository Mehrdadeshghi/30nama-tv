"""HTTP side of the bridge with a fake Telegram source: pairing, key check, list, Range streaming, thumbs, delete."""
import os
import sys

import pytest
from aiohttp.test_utils import TestClient, TestServer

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


@pytest.fixture
async def env(tmp_path):
    store = bridge.Store(str(tmp_path / 'store.json'))
    src = FakeSource()
    client = TestClient(TestServer(bridge.make_app(store, src)))
    await client.start_server()
    yield store, src, client
    await client.close()


async def pair(store, client):
    r = await client.post('/api/pair/start')
    p = await r.json()
    assert p['link'] == 'https://t.me/NamaTvBot?start=tv' + p['code']
    st = await (await client.get('/api/pair/status', params={'code': p['code'], 'secret': p['secret']})).json()
    assert st == {'paired': False, 'key': ''}
    assert store.pair_confirm(p['code'], 42, 'Sara')               # the bot got /start tv<code>
    st = await (await client.get('/api/pair/status', params={'code': p['code'], 'secret': p['secret']})).json()
    assert st['paired'] and st['key']
    bad = await (await client.get('/api/pair/status', params={'code': p['code'], 'secret': 'guess'})).json()
    assert bad['paired'] is False                                    # the code alone does not give the key
    assert store.allowed(42)
    return st['key']


async def test_pair_list_stream(env):
    store, src, client = env
    assert (await client.get('/api/list')).status == 403
    key = await pair(store, client)
    v = store.add_video({'chat': 42, 'msg': 7, 'name': 'تولد.mp4', 'size': len(DATA), 'mime': 'video/mp4', 'duration': 60,
                         'w': 1280, 'h': 720, 'date': 1, 'from': 'Sara', 'thumb': True})
    again = store.add_video({'chat': 42, 'msg': 7, 'name': 'dup', 'size': 1})
    assert again['id'] == v['id']                                    # same message forwarded twice
    lst = await (await client.get('/api/list', params={'key': key})).json()
    assert [x['name'] for x in lst['videos']] == ['تولد.mp4'] and 'chat' not in lst['videos'][0]

    whole = await client.get('/stream/%s.mp4' % v['id'], params={'key': key})
    assert whole.status == 200 and await whole.read() == DATA
    r = await client.get('/stream/' + v['id'], params={'key': key}, headers={'Range': 'bytes=524000-1049999'})
    assert r.status == 206 and r.headers['Content-Range'] == 'bytes 524000-1049999/%d' % len(DATA)
    assert await r.read() == DATA[524000:1050000]
    r = await client.get('/stream/' + v['id'], params={'key': key}, headers={'Range': 'bytes=-1000'})
    assert await r.read() == DATA[-1000:]
    r = await client.get('/stream/' + v['id'], params={'key': key}, headers={'Range': 'bytes=999999999-'})
    assert r.status == 416
    assert (await client.get('/stream/' + v['id'], params={'key': 'nope'})).status == 403
    h = await client.head('/stream/' + v['id'], params={'key': key})
    assert h.status == 200 and h.headers['Content-Length'] == str(len(DATA))

    t = await client.get('/thumb/' + v['id'], params={'key': key})
    assert t.status == 200 and t.headers['Content-Type'] == 'image/jpeg'
    assert (await (await client.post('/api/del/' + v['id'], params={'key': key})).json())['ok']
    assert (await client.get('/stream/' + v['id'], params={'key': key})).status == 404


async def test_store_survives_restart(tmp_path):
    p = str(tmp_path / 's.json')
    s = bridge.Store(p)
    code, secret = s.pair_start()
    s.pair_confirm(code, 5, 'Ali')
    s.add_video({'chat': 5, 'msg': 1, 'name': 'a', 'size': 10})
    s2 = bridge.Store(p)
    assert s2.allowed(5) and s2.video('1')['name'] == 'a' and s2.pair_status(code, secret)


def test_video_info_filters():
    class F:  # minimal stand-in for Telethon's message.file
        def __init__(self, mime, name, size=100):
            self.mime_type, self.name, self.size, self.duration, self.width, self.height = mime, name, size, 12.4, 640, 360

    class M:
        def __init__(self, f):
            import datetime
            self.file, self.media, self.message = f, object(), 'caption line\nmore'
            self.date = datetime.datetime(2026, 12, 25, 20, 0)
            self.document, self.video = None, True

    assert bridge.TelegramSource.video_info(M(F('video/mp4', '')))['name'] == 'caption line'
    assert bridge.TelegramSource.video_info(M(F('application/octet-stream', 'film.MKV')))['duration'] == 12
    assert bridge.TelegramSource.video_info(M(F('image/jpeg', 'x.jpg'))) is None
