/* "تلگرام / Telegram": videos sent (or forwarded) to your own Telegram bot play here, streamed straight from Telegram's
   cloud through the bridge service (tg-bridge/, Docker on a home server or VPS). Nothing is stored on the TV and the phone
   can be off. Setup on the TV: the bridge address once (Settings field on this screen, or N.config.tgServer), then a QR
   code: scanning it opens the bot in Telegram, Start pairs this TV. Positions are kept on the TV per video. ES5 only. */
(function () {
  var S = N.screens = N.screens || {}, el = N.el, ui = N.ui;

  N.addStrings({
    en: {
      tg: 'Telegram', tgTitle: 'Videos from Telegram', tgSub: 'Send or forward a video to your 30nama bot in Telegram – it shows up here and plays straight from Telegram. Nothing is stored on the TV.',
      tgServer: 'Bridge address', tgServerHint: 'Address of the tg-bridge service, e.g. http://192.168.1.10:8090', tgSave: 'Save', tgEdit: 'Bridge address',
      tgNoServer: 'The Telegram bridge is not reachable.', tgPairT: 'Connect this TV', tgPair1: 'Scan the QR code with the phone camera.',
      tgPair2: 'Telegram opens your bot – tap “Start”.', tgPair3: 'Done: from then on just send or forward videos to the bot.',
      tgNone: 'No videos yet. Send or forward a video to @{b} in Telegram.', tgDel: 'Remove from list', tgPlay: 'Play', tgNew: 'New from Telegram: {n}',
      tgMin: '{m} min', tgUnpair: 'Disconnect TV', tgAdd: 'Add a person'
    },
    fa: {
      tg: 'تلگرام', tgTitle: 'ویدیو از تلگرام', tgSub: 'ویدیو را در تلگرام برای ربات سی‌نما بفرستید یا فوروارد کنید – اینجا ظاهر می‌شود و مستقیم از تلگرام پخش می‌شود. چیزی روی تلویزیون ذخیره نمی‌شود.',
      tgServer: 'آدرس سرور', tgServerHint: 'آدرس سرویس tg-bridge، مثلاً http://192.168.1.10:8090', tgSave: 'ذخیره', tgEdit: 'آدرس سرور',
      tgNoServer: 'سرور تلگرام در دسترس نیست.', tgPairT: 'وصل کردن این تلویزیون', tgPair1: 'کد QR را با دوربین گوشی اسکن کنید.',
      tgPair2: 'ربات در تلگرام باز می‌شود – «Start» را بزنید.', tgPair3: 'تمام: از این به بعد فقط ویدیو را برای ربات بفرستید یا فوروارد کنید.',
      tgNone: 'هنوز ویدیویی نیست. در تلگرام ویدیو را برای ‎@{b} بفرستید یا فوروارد کنید.', tgDel: 'حذف از فهرست', tgPlay: 'پخش', tgNew: 'ویدیوی جدید از تلگرام: {n}',
      tgMin: '{m} دقیقه', tgUnpair: 'قطع اتصال تلویزیون', tgAdd: 'افزودن نفر'
    }
  });

  /* ---------------- link to the bridge ---------------- */
  var TG = N.tg = { list: null, ok: false, seen: null };
  TG.server = function () { return String(N.store.get('tg.server', '') || N.config.tgServer || '').replace(/\/+$/, ''); };
  TG.key = function () { return N.store.get('tg.key', ''); };
  function xhr(method, path, cb, ms) {
    var x = new XMLHttpRequest(), done = false;
    function fin(st, j) { if (done) return; done = true; clearTimeout(t); cb(st, j); }
    var t = setTimeout(function () { try { x.abort(); } catch (e) {} fin(0, null); }, ms || 8000);
    try { x.open(method, TG.server() + path, true); } catch (e) { fin(0, null); return; }
    x.onload = function () { var j = null; try { j = JSON.parse(x.responseText); } catch (e) {} fin(x.status, j); };
    x.onerror = function () { fin(0, null); };
    try { x.send(null); } catch (e) { fin(0, null); }
  }
  function q(path) { return path + (path.indexOf('?') < 0 ? '?' : '&') + 'key=' + encodeURIComponent(TG.key()); }
  TG.load = function (cb) {
    if (!TG.server() || !TG.key()) { cb && cb(TG.server() ? 'nokey' : 'noserver'); return; }
    xhr('GET', q('/api/list'), function (st, j) {
      if (st === 403) { N.store.set('tg.key', ''); cb && cb('nokey'); return; }
      if (st !== 200 || !j) { TG.ok = false; cb && cb('down'); return; }
      TG.ok = true; TG.list = j.videos || []; TG.bot = j.bot || '';
      // something new since the last look while elsewhere in the app: say so
      if (TG.seen) {
        var fresh = TG.list.filter(function (v) { return !TG.seen[v.id]; });
        if (fresh.length && !TG.onScreen) N.toast(N.tf('tgNew', { n: nameOf(fresh[0]) }), 5000);
      }
      TG.seen = {}; TG.list.forEach(function (v) { TG.seen[v.id] = 1; });
      cb && cb(null, TG.list);
    });
  };
  TG.url = function (v) {
    var m = /\.([a-z0-9]{2,4})$/i.exec(v.name || ''), ext = m && /^(mp4|m4v|mov|mkv|webm|ts|3gp)$/i.test(m[1]) ? m[1].toLowerCase() : 'mp4';
    return TG.server() + q('/stream/' + v.id + '.' + ext);
  };
  TG.thumb = function (v) { return v.thumb ? TG.server() + q('/thumb/' + v.id) : ''; };
  function nameOf(v) { return String(v.name || 'Video').replace(/\.[a-z0-9]{2,4}$/i, '').replace(/_+/g, ' '); }
  TG.play = function (v) {
    var P = N.player;
    if (P.open) P.close();
    var pos = N.store.get('tg.pos', {}), saved = pos[v.id], start = 0;
    if (saved && saved.t > 15 && !(saved.d && saved.t > saved.d - 20)) start = saved.t;
    var rots = N.store.get('tg.rot', {}), key = 'tg:' + v.id;
    var post = { id: key, local: true, title: { english: nameOf(v) }, info: {}, image: null, rot: rots[v.id] || 0,
      onRot: function (r) { var all = N.store.get('tg.rot', {}); all[v.id] = r; N.store.set('tg.rot', all); },
      onSave: function (t, d) {
        if (!(t > 0)) return;
        var all = N.store.get('tg.pos', {}); all[v.id] = { t: Math.floor(t), d: Math.floor(d || 0), at: Date.now() };
        var ks = Object.keys(all).sort(function (a, b) { return all[b].at - all[a].at; });
        ks.slice(40).forEach(function (k) { delete all[k]; });
        N.store.set('tg.pos', all);
      } };
    P.start(post, [{ info: { file_id: key }, file: { m3u8: TG.url(v) } }], 0, start ? { file_id: key, time: start } : false);
  };
  // look for new videos now and then (cheap list call), so a forwarded video is announced anywhere in the app
  setInterval(function () { if (TG.key() && !document.hidden && !N.player.open) TG.load(); }, 30000);
  setTimeout(function () { if (TG.key()) TG.load(); }, 5000);

  /* ---------------- screen ---------------- */
  S.tg = function (root) {
    var dead = false, tiles = [], pairT = 0, listT = 0, lastSig = null;
    root.classList.add('phone', 'tgs'); N.stage.neutral(true); N.splashReady();
    TG.onScreen = true;
    var box = el('div', 'ph'); root.appendChild(box);
    box.appendChild(el('div', 'ph-h', N.t('tgTitle')));
    var body = el('div', 'tg-body'); box.appendChild(body);

    function clear() { clearTimeout(pairT); clearTimeout(listT); body.innerHTML = ''; tiles = []; lastSig = null; }
    function focusFirst(e) { if (e && !N.rail.open && !document.querySelector('.modal') && !N.player.open) N.nav.focus(e, true); }
    function startSide(e) { e.onnav = function (dir) { if (ui.step(dir) < 0 && (dir === 'left' || dir === 'right')) { N.rail.enter(); return true; } return false; }; return e; }

    /* address of the bridge: a button that opens the TV keyboard on a real input */
    function serverForm(msg) {
      clear();
      var info = el('div', 'ph-info'); body.appendChild(info);
      if (msg) info.appendChild(el('div', 'tg-err', msg));
      info.appendChild(el('div', 'ph-sub', N.t('tgServerHint')));
      var inp = el('input', 'tg-inp'); inp.type = 'url'; inp.setAttribute('autocomplete', 'off'); inp.dir = 'ltr';
      inp.value = TG.server() || 'http://';
      inp.style.cssText = 'position:absolute;left:-3000px;top:0;width:10px;height:10px';
      body.appendChild(inp);
      var b = startSide(ui.btn(N.t('tgServer') + ': ' + (TG.server() || '—'), function () { N.nav.focus(inp); }, '', 'settings'));
      b.classList.add('tg-addr'); info.appendChild(b);
      inp.oninput = function () { b.lastChild.textContent = N.t('tgServer') + ': ' + inp.value; };
      inp.onenter = function () {
        var v = String(inp.value || '').trim().replace(/\/+$/, '');
        if (v && !/^https?:\/\//i.test(v)) v = 'http://' + v;
        N.store.set('tg.server', v); N.store.set('tg.key', '');
        N.nav.focus(b, true); show();
      };
      focusFirst(b);
    }

    /* pairing: QR with t.me/<bot>?start=tv<code>; poll until the bot confirmed */
    function pairView() {
      clear();
      xhr('POST', '/api/pair/start', function (st, p) {
        if (dead) return;
        if (st !== 200 || !p || !p.code) { serverForm(N.t('tgNoServer')); return; }
        var info = el('div', 'ph-info'), steps = el('ol', 'ph-steps');
        info.appendChild(el('div', 'ph-sub', N.t('tgSub')));
        ['tgPair1', 'tgPair2', 'tgPair3'].forEach(function (k, i) { var li = el('li'); li.appendChild(el('b', '', N.fmt.num(i + 1))); li.appendChild(el('span', '', N.t(k))); steps.appendChild(li); });
        info.appendChild(steps); body.appendChild(info);
        var side = el('div', 'ph-qr'), qb = el('div', 'qr'), u = el('div', 'url'); side.appendChild(qb); side.appendChild(u);
        var qr = qrcode(0, 'M'); qr.addData(p.link); qr.make();
        qb.innerHTML = qr.createSvgTag({ cellSize: 6, margin: 0, scalable: true });
        u.textContent = '@' + p.bot; u.dir = 'ltr';
        var eb = startSide(ui.btn(N.t('tgEdit'), function () { serverForm(); }, '', 'settings'));
        side.appendChild(eb); body.appendChild(side);
        focusFirst(eb);
        (function poll() {
          pairT = setTimeout(function () {
            xhr('GET', '/api/pair/status?code=' + p.code + '&secret=' + encodeURIComponent(p.secret), function (s2, r) {
              if (dead) return;
              if (s2 === 200 && r && r.paired && r.key) { N.store.set('tg.key', r.key); show(); return; }
              poll();
            });
          }, 3000);
        })();
      });
    }

    function tileFor(v) {
      var t = el('button', 'ph-tile f'), art = el('div', 'art'), cap = el('div', 'cap');
      var th = TG.thumb(v);
      if (th) { art.style.backgroundImage = 'url("' + th + '")'; art.classList.add('img'); }
      art.appendChild(ui.icon('play'));
      t.appendChild(art); t.appendChild(cap);
      var nm = el('div', 'nm'); ui.txt(nm, nameOf(v)); cap.appendChild(nm);
      var parts = [];
      if (v.duration) parts.push(N.tf('tgMin', { m: N.fmt.num(Math.max(1, Math.round(v.duration / 60))) }));
      if (v.from) parts.push(v.from);
      cap.appendChild(el('div', 'meta', parts.join(' · ')));
      t._v = v;
      t.onclick = function () { TG.play(v); };
      t.onred = t._lp = function () {
        N.menu({ title: nameOf(v), items: [
          { label: N.t('tgPlay'), icon: 'play', fn: function () { TG.play(v); } },
          { label: N.t('tgDel'), icon: 'x', fn: function () { xhr('POST', q('/api/del/' + v.id), function () { lastSig = null; refresh(); }); } }
        ] });
      };
      return t;
    }
    var row, info2, editB;
    function listView() {
      clear();
      info2 = el('div', 'ph-info'); info2.appendChild(el('div', 'ph-sub', N.t('tgSub'))); body.appendChild(info2);
      // "add a person": the same pairing QR; whoever scans it may send videos too (this TV just gets a fresh key)
      var bar = el('div', 'tg-bar'); body.appendChild(bar);
      editB = ui.btn(N.t('tgAdd'), function () { pairView(); }, '', 'plus'); bar.appendChild(editB);
      var unB = ui.btn(N.t('tgUnpair'), function () { N.store.set('tg.key', ''); show(); }, '', 'x'); bar.appendChild(unB);
      row = el('div', 'ph-row tg-row'); body.appendChild(row);
      row.onnav = function (dir, cur) {
        var i = tiles.indexOf(cur); if (i < 0) return false;
        if (dir === 'left' || dir === 'right') {
          var jx = i + ui.step(dir); if (tiles[jx]) { reveal(tiles[jx]); return tiles[jx]; }
          if (ui.step(dir) < 0) { N.rail.enter(); return true; }
          ui.bump(cur, dir); return true;
        }
        if (dir === 'up') return editB;
        return true;
      };
      editB.onnav = function (dir) { if (dir === 'down') return tiles[0] || true; if (dir === 'up') return true; if (ui.step(dir) > 0) return unB; N.rail.enter(); return true; };
      unB.onnav = function (dir) { if (dir === 'down') return tiles[0] || true; if (dir === 'up') return true; if (ui.step(dir) < 0) return editB; return true; };
      refresh();
    }
    function reveal(t) {
      var x = t.offsetLeft, w = row.offsetWidth, sw = row.scrollWidth, off = 0;
      if (sw > w) off = Math.max(0, Math.min(sw - w, (N.isRtl() ? sw - x - t.offsetWidth : x) - 120));
      row.style.transform = 'translateX(' + (N.isRtl() ? off : -off) + 'px)';
    }
    function render(list) {
      var sig = list.map(function (v) { return v.id; }).join(',');
      if (sig === lastSig) return;
      var focusId = N.nav.cur && N.nav.cur._v ? N.nav.cur._v.id : null, had = N.nav.cur && root.contains(N.nav.cur);
      lastSig = sig; row.innerHTML = ''; tiles = [];
      if (!list.length) row.appendChild(el('div', 'none', N.tf('tgNone', { b: TG.bot || 'bot' })));
      list.forEach(function (v) { var t = tileFor(v); row.appendChild(t); tiles.push(t); });
      var want = null;
      tiles.forEach(function (t) { if (t._v.id === focusId) want = t; });
      if (!want && (had || !N.nav.cur || !document.body.contains(N.nav.cur))) want = tiles[0] || editB;
      if (want) { focusFirst(want); if (want._v) reveal(want); }
    }
    function refresh() {
      clearTimeout(listT);
      TG.load(function (err, list) {
        if (dead) return;
        if (err === 'nokey') return pairView();
        if (err) return serverForm(N.t('tgNoServer'));
        render(list);
        listT = setTimeout(refresh, 8000);
      });
    }
    function show() {
      if (!TG.server()) return serverForm();
      if (!TG.key()) return pairView();
      listView();
    }
    show();
    return { destroy: function () { dead = true; TG.onScreen = false; clearTimeout(pairT); clearTimeout(listT); }, focusState: function () { return null; } };
  };
})();
