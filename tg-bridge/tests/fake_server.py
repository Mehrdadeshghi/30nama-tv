"""The bridge's real HTTP app with a fake Telegram side, for the TV app's end-to-end test (tools/e2e.js).
Extra test-only routes: POST /test/confirm (the bot got /start tv<latest code>), POST /test/add (a video arrived)."""
import asyncio
import os
import sys
import tempfile

from aiohttp import web

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import app as bridge  # noqa: E402
from test_app import DATA, FakeSource  # noqa: E402


async def main(port):
    store = bridge.Store(os.path.join(tempfile.mkdtemp(), 'store.json'))
    app = bridge.make_app(store, FakeSource())

    async def confirm(req):
        code = sorted(store.d['pairs'].items(), key=lambda kv: kv[1]['t'])[-1][0]
        return web.json_response({'ok': store.pair_confirm(code, 1, 'Sara')})

    async def add(req):
        v = store.add_video({'chat': 1, 'msg': len(store.d['videos']) + 1, 'name': req.query.get('name', 'video.mp4'),
                             'size': len(DATA), 'mime': 'video/mp4', 'duration': 125, 'w': 1280, 'h': 720, 'date': 1,
                             'from': 'Sara', 'thumb': False})
        return web.json_response(v)

    app.router.add_post('/test/confirm', confirm)
    app.router.add_post('/test/add', add)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, '127.0.0.1', port).start()
    print('ready', flush=True)
    await asyncio.Event().wait()


if __name__ == '__main__':
    asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 8095))
