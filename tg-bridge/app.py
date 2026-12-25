"""30nama Telegram bridge: videos sent (or forwarded) to your own Telegram bot play on the TV, streamed straight from
Telegram's cloud. Nothing is stored on the TV, the phone can be switched off, and this server keeps only a small list
(names, sizes, message ids) - never the videos themselves.

    Telegram  --MTProto-->  this server (Telethon bot)  --HTTP Range-->  30nama on the TV (AVPlay / <video>)

Pairing a TV: the TV asks for a code (POST /api/pair/start) and shows a QR code with https://t.me/<bot>?start=tv<code>.
Scanning it opens the bot in Telegram; pressing Start pairs that TV (it gets its own key) and allows that Telegram user to
send videos. More family members: scan the QR again on any paired TV, or send /start <ADMIN_CODE> to the bot.

HTTP (CORS open; everything but /api/info and pairing needs ?key=<tv key>):
    GET  /api/info                      bot username, version
    POST /api/pair/start                -> {code, secret, link, bot}
    GET  /api/pair/status?code=&secret= -> {paired, key}
    GET  /api/list                      videos, newest first
    GET  /stream/<id>                   the video, with Range (seeking), streamed from Telegram
    GET  /thumb/<id>                    small preview picture (jpeg) if Telegram has one
    POST /api/del/<id>                  remove from the list (the message in Telegram stays)

Environment: API_ID, API_HASH (https://my.telegram.org), BOT_TOKEN (@BotFather), ADMIN_CODE (optional),
PORT (8090), DATA_DIR (/data).
"""
import asyncio
import json
import logging
import os
import re
import secrets
import time

from aiohttp import web

VERSION = '1.0.0'
CHUNK = 512 * 1024                     # Telegram reads in 512 KB pieces (aligned, never across a 1 MB boundary)
PAIR_TTL = 15 * 60
VIDEO_EXT = re.compile(r'\.(mp4|m4v|mov|mkv|webm|avi|3gp|ts)$', re.I)
log = logging.getLogger('tg-bridge')


class Store:
    """Small JSON file: allowed Telegram users, paired TVs, pending pair codes, the video list."""

    def __init__(self, path):
        self.path = path
        self.d = {'allowed': [], 'tvs': {}, 'pairs': {}, 'videos': [], 'next': 1}
        try:
            with open(path, encoding='utf-8') as f:
                self.d.update(json.load(f))
        except FileNotFoundError:
            pass
        except Exception as e:                                   # a broken file must not stop the service
            log.warning('store unreadable (%s), starting empty', e)

    def save(self):
        tmp = self.path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(self.d, f, ensure_ascii=False)
        os.replace(tmp, self.path)

    # --- users / TVs ---
    def allow(self, uid):
        if uid not in self.d['allowed']:
            self.d['allowed'].append(uid)
            self.save()

    def allowed(self, uid):
        return uid in self.d['allowed']

    def key_ok(self, key):
        return bool(key) and key in self.d['tvs']

    def pair_start(self):
        now = time.time()
        self.d['pairs'] = {c: p for c, p in self.d['pairs'].items() if now - p['t'] < PAIR_TTL}
        code = ''.join(secrets.choice('23456789abcdefghjkmnpqrstuvwxyz') for _ in range(8))
        self.d['pairs'][code] = {'t': now, 'secret': secrets.token_urlsafe(16), 'key': None}
        self.save()
        return code, self.d['pairs'][code]['secret']

    def pair_confirm(self, code, uid, who):
        p = self.d['pairs'].get(code)
        if not p or time.time() - p['t'] > PAIR_TTL:
            return False
        if not p['key']:
            key = secrets.token_urlsafe(24)
            p['key'] = key
            self.d['tvs'][key] = {'by': uid, 'who': who, 't': time.time()}
        self.allow(uid)
        self.save()
        return True

    def pair_status(self, code, secret):
        p = self.d['pairs'].get(code)
        if not p or not secrets.compare_digest(p['secret'], secret or ''):
            return None
        return p['key']

    # --- videos ---
    def add_video(self, v):
        for old in self.d['videos']:                             # the same message forwarded twice: keep one
            if old['chat'] == v['chat'] and old['msg'] == v['msg']:
                return old
        v['id'] = str(self.d['next'])
        self.d['next'] += 1
        self.d['videos'].insert(0, v)
        del self.d['videos'][300:]
        self.save()
        return v

    def video(self, vid):
        for v in self.d['videos']:
            if v['id'] == vid:
                return v
        return None

    def remove(self, vid):
        n = len(self.d['videos'])
        self.d['videos'] = [v for v in self.d['videos'] if v['id'] != vid]
        if len(self.d['videos']) != n:
            self.save()
            return True
        return False


def public(v):
    return {k: v.get(k) for k in ('id', 'name', 'size', 'mime', 'duration', 'w', 'h', 'date', 'from', 'thumb')}


def parse_range(header, size):
    """'bytes=a-b' / 'bytes=a-' / 'bytes=-n' -> (start, end) inclusive, or None for the whole file; ValueError if bad."""
    if not header:
        return None
    m = re.match(r'^bytes=(\d*)-(\d*)$', header.strip())
    if not m or (m.group(1) == '' and m.group(2) == ''):
        raise ValueError('range')
    if m.group(1) == '':
        n = int(m.group(2))
        start, end = max(0, size - n), size - 1
    else:
        start = int(m.group(1))
        end = min(int(m.group(2)), size - 1) if m.group(2) else size - 1
    if start >= size or start > end:
        raise ValueError('range')
    return start, end


class TelegramSource:
    """The Telethon side: receives videos sent to the bot, reads byte ranges of them, fetches preview pictures."""

    def __init__(self, store, api_id, api_hash, token, data_dir, admin_code=''):
        from telethon import TelegramClient, events  # imported here so the HTTP part can be tested without Telegram
        self.store, self.token, self.admin_code = store, token, admin_code
        self.client = TelegramClient(os.path.join(data_dir, 'bot'), int(api_id), api_hash)
        self.events = events
        self.username = ''
        self._msgs = {}          # id -> (message, time): file references expire, so refetch after a while
        self._thumbs = {}

    async def start(self):
        await self.client.start(bot_token=self.token)
        me = await self.client.get_me()
        self.username = me.username or ''
        self.client.add_event_handler(self.on_message, self.events.NewMessage(incoming=True))
        log.info('bot @%s ready', self.username)

    @staticmethod
    def video_info(msg):
        f = msg.file
        if not f or not getattr(msg, 'media', None):
            return None
        mime = (f.mime_type or '').lower()
        name = f.name or ''
        if not (mime.startswith('video/') or VIDEO_EXT.search(name)):
            return None
        title = name or (msg.message or '').strip().split('\n')[0][:80] or ('Telegram ' + msg.date.strftime('%Y-%m-%d %H:%M'))
        return {'name': title, 'size': f.size or 0, 'mime': mime or 'video/mp4', 'duration': int(f.duration or 0),
                'w': int(f.width or 0), 'h': int(f.height or 0), 'date': int(msg.date.timestamp()),
                'thumb': bool(getattr(getattr(msg, 'document', None), 'thumbs', None) or getattr(msg, 'video', None))}

    async def on_message(self, ev):
        if not ev.is_private:
            return
        uid = ev.sender_id
        sender = await ev.get_sender()
        who = (getattr(sender, 'first_name', '') or getattr(sender, 'username', '') or str(uid))
        text = (ev.raw_text or '').strip()
        m = re.match(r'^/start(?:\s+(\S+))?$', text)
        if m:
            arg = m.group(1) or ''
            if arg.startswith('tv') and self.store.pair_confirm(arg[2:], uid, who):
                await ev.reply('✅ تلویزیون وصل شد.\nاز این به بعد هر ویدیویی که اینجا بفرستید یا فوروارد کنید، در سی‌نما ← «تلگرام» روی تلویزیون پخش می‌شود.')
            elif self.admin_code and arg == self.admin_code:
                self.store.allow(uid)
                await ev.reply('✅ دسترسی داده شد. ویدیوها را اینجا بفرستید یا فوروارد کنید.')
            elif self.store.allowed(uid):
                await ev.reply('ویدیو را اینجا بفرستید یا فوروارد کنید تا روی تلویزیون بیاید.')
            else:
                await ev.reply('برای استفاده، کد QR را در سی‌نما ← «تلگرام» روی تلویزیون اسکن کنید.')
            return
        info = self.video_info(ev.message)
        if not info:
            if self.store.allowed(uid) and not text.startswith('/'):
                await ev.reply('فقط ویدیو را بفرستید یا فوروارد کنید 🙂')
            return
        if not self.store.allowed(uid):
            await ev.reply('اول کد QR را در سی‌نما ← «تلگرام» روی تلویزیون اسکن کنید.')
            return
        info.update({'chat': ev.chat_id, 'msg': ev.message.id, 'from': who})
        v = self.store.add_video(info)
        self._msgs[v['id']] = (ev.message, time.time())
        await ev.reply('✅ روی تلویزیون: ' + v['name'])

    async def _message(self, v, fresh=False):
        hit = self._msgs.get(v['id'])
        if hit and not fresh and time.time() - hit[1] < 1800:
            return hit[0]
        msg = await self.client.get_messages(v['chat'], ids=v['msg'])
        if not msg or not msg.media:
            raise FileNotFoundError('message gone')
        self._msgs[v['id']] = (msg, time.time())
        return msg

    async def read(self, v, start, end):
        """Yield the bytes start..end (inclusive) of the video, straight from Telegram."""
        from telethon import errors
        for attempt in (0, 1):
            try:
                msg = await self._message(v, fresh=attempt == 1)
                base = start - start % CHUNK
                skip, left = start - base, end - start + 1
                async for chunk in self.client.iter_download(msg.media, offset=base, request_size=CHUNK,
                                                             chunk_size=CHUNK, file_size=v['size']):
                    if skip:
                        chunk, skip = chunk[skip:], 0
                    if len(chunk) > left:
                        chunk = chunk[:left]
                    yield chunk
                    left -= len(chunk)
                    start += len(chunk)
                    if left <= 0:
                        return
                return
            except errors.FileReferenceExpiredError:
                if attempt:
                    raise
                log.info('file reference expired, refetching message %s', v['id'])

    async def thumb(self, v):
        if v['id'] in self._thumbs:
            return self._thumbs[v['id']]
        try:
            msg = await self._message(v)
            data = await self.client.download_media(msg, file=bytes, thumb=-1)
        except Exception as e:
            log.info('no thumb for %s: %s', v['id'], e)
            data = None
        self._thumbs[v['id']] = data
        if len(self._thumbs) > 200:
            self._thumbs.pop(next(iter(self._thumbs)))
        return data


CORS = {'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Methods': 'GET,POST,HEAD,OPTIONS',
        'Access-Control-Allow-Headers': 'Range,Content-Type', 'Access-Control-Expose-Headers': 'Content-Range,Content-Length'}


def make_app(store, source):
    routes = web.RouteTableDef()

    def j(data, status=200):
        return web.json_response(data, status=status, headers=dict(CORS, **{'Cache-Control': 'no-store'}))

    def need_key(req):
        return store.key_ok(req.query.get('key') or req.headers.get('X-Key', ''))

    @routes.route('OPTIONS', '/{tail:.*}')
    async def options(req):
        return web.Response(status=204, headers=CORS)

    @routes.get('/api/info')
    async def info(req):
        return j({'v': VERSION, 'bot': source.username})

    @routes.post('/api/pair/start')
    async def pair_start(req):
        code, secret = store.pair_start()
        return j({'code': code, 'secret': secret, 'bot': source.username,
                  'link': 'https://t.me/%s?start=tv%s' % (source.username, code)})

    @routes.get('/api/pair/status')
    async def pair_status(req):
        key = store.pair_status(req.query.get('code', ''), req.query.get('secret', ''))
        return j({'paired': bool(key), 'key': key or ''})

    @routes.get('/api/list')
    async def list_(req):
        if not need_key(req):
            return j({'err': 'key'}, 403)
        return j({'videos': [public(v) for v in store.d['videos']], 'bot': source.username, 'now': int(time.time())})

    @routes.post('/api/del/{id}')
    async def delete(req):
        if not need_key(req):
            return j({'err': 'key'}, 403)
        return j({'ok': store.remove(req.match_info['id'])})

    @routes.get('/thumb/{id}')
    async def thumb(req):
        if not need_key(req):
            return web.Response(status=403, headers=CORS)
        v = store.video(req.match_info['id'])
        data = v and await source.thumb(v)
        if not data:
            return web.Response(status=404, headers=CORS)
        return web.Response(body=data, content_type='image/jpeg', headers=dict(CORS, **{'Cache-Control': 'max-age=86400'}))

    @routes.get('/stream/{id}')            # aiohttp answers HEAD on GET routes too
    async def stream(req):
        if not need_key(req):
            return web.Response(status=403, headers=CORS)
        v = store.video(req.match_info['id'].split('.')[0])
        if not v or not v.get('size'):
            return web.Response(status=404, headers=CORS)
        size = v['size']
        try:
            rng = parse_range(req.headers.get('Range'), size)
        except ValueError:
            return web.Response(status=416, headers=dict(CORS, **{'Content-Range': 'bytes */%d' % size}))
        start, end = rng or (0, size - 1)
        headers = dict(CORS, **{'Content-Type': v.get('mime') or 'video/mp4', 'Accept-Ranges': 'bytes',
                                'Content-Length': str(end - start + 1)})
        if rng:
            headers['Content-Range'] = 'bytes %d-%d/%d' % (start, end, size)
        resp = web.StreamResponse(status=206 if rng else 200, headers=headers)
        await resp.prepare(req)
        if req.method == 'HEAD':
            return resp
        try:
            async for chunk in source.read(v, start, end):
                await resp.write(chunk)
        except (ConnectionResetError, asyncio.CancelledError):
            raise
        except FileNotFoundError:
            log.info('video %s no longer in Telegram', v['id'])
        except Exception as e:                                 # headers are out: all we can do is end the response
            log.warning('stream %s failed at some point: %r', v['id'], e)
        return resp

    app = web.Application()
    app.add_routes(routes)
    return app


async def main():
    logging.basicConfig(level=os.environ.get('LOG_LEVEL', 'INFO'), format='%(asctime)s %(levelname)s %(message)s')
    data = os.environ.get('DATA_DIR', '/data')
    os.makedirs(data, exist_ok=True)
    store = Store(os.path.join(data, 'store.json'))
    source = TelegramSource(store, os.environ['API_ID'], os.environ['API_HASH'], os.environ['BOT_TOKEN'], data,
                            os.environ.get('ADMIN_CODE', ''))
    await source.start()
    runner = web.AppRunner(make_app(store, source))
    await runner.setup()
    port = int(os.environ.get('PORT', '8090'))
    await web.TCPSite(runner, '0.0.0.0', port).start()
    log.info('listening on %d', port)
    await source.client.run_until_disconnected()


if __name__ == '__main__':
    asyncio.run(main())
