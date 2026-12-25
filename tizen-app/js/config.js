/* Global namespace and constants. */
var N = window.N = window.N || {};
N.config = {
  discoveryUrls: [
    'https://pub-ac69cf865ce145f8b4c1ed87dc2a9fb7.r2.dev/sdk-endpoint.json',
    'https://30update.s3.ir-thr-at1.arvanstorage.ir/sdk-endpoint.json'
  ],
  fallbackHosts: [
    { location: 'WORLD', host: 'https://world.hana-api.com/api/v2' },
    { location: 'IR', host: 'https://ir.kazem-api.com/api/v2' }
  ],
  // WEBTV key verified live (platform "WebTV"); ANDROIDTV key kept as fallback.
  // If both stop being recognised, api.js reads the current WEBTV key from keySources and caches it.
  keySources: [
    'https://cdn.jsdelivr.net/npm/30nama-sdk/dist/api/request.js', // official SDK, ~5 KB
    'https://30nama.tv/bundle.js' // official web TV app, ~1.5 MB
  ],
  apiKeys: ['83hRzBabjDnuv9SmV2GFaftpxjhZSHXYe7UnBuX5DdANdpzPvXu46jvKZHPb97As', 'VdapnkLG9EHsSmF8yeKcb4253RAuN6YX'],
  // Sent to the API as c-version-number. Matches the official WEBTV client (30nama.tv), whose key we use. Not the app's own version.
  apiVersion: '1.2.0',
  // App version (Settings). Set from the git tag by the release workflow via tools/set-version.js, with config.xml and package.json.
  appVersion: '1.3.1',
  // TMDB v4 "API Read Access Token" (Bearer). Keep empty here; js/tmdb-token.js or localStorage 'tmdbToken' overrides. Empty = TMDB features off.
  tmdbToken: '',
  // Live TV: address of the Telewebion helper (tools/telewebion-worker), e.g. 'https://iribtv.NAME.workers.dev'. Empty = IRIB channels via hls.js only.
  liveProxy: 'https://iribtv.m-eshghabadi74.workers.dev',
  // "Telegram" screen: address of the tg-bridge service (tg-bridge/, Docker), e.g. 'http://192.168.1.10:8090'. Empty = asked on the TV.
  tgServer: '',
  qrBase: 'https://30nama.com/auth/',
  qrPollMs: 5000,
  qrTimeoutMs: 60000,
  heartbeatMs: 30000,
  // Dev only: on localhost every outgoing request goes through tools/devserver.js.
  // Not under TizenBrew, which serves the app from http://127.0.0.1:8081/module/... on the TV itself.
  useProxy: (location.hostname === 'localhost' || location.hostname === '127.0.0.1') && location.pathname.indexOf('/module/') !== 0 && location.port !== '8081'
};
// Safe-area window for shelves (mirrors --start/--end in css/base.css).
N.layout = { start: 90, end: 1830 };
// Persian/Arabic block; used to decide text direction and Persian titles.
N.FA = /[\u0600-\u06FF]/;
N.keys = {
  ENTER: 13, BACK: 10009, LEFT: 37, UP: 38, RIGHT: 39, DOWN: 40, ESC: 27, BACKSPACE: 8,
  RED: 403, GREEN: 404, PLAYPAUSE: 10252, PLAY: 415, PAUSE: 19, STOP: 413, FF: 417, RW: 412, IME_DONE: 65376, IME_CANCEL: 65385
};
N.store = {
  get: function (k, d) { try { var v = localStorage.getItem('n30.' + k); return v === null ? d : JSON.parse(v); } catch (e) { return d; } },
  // returns false when it could not be saved. Storage full (TMDB cache): make room once and retry, so
  // continue-watching positions are never lost silently.
  set: function (k, v) {
    var s; try { s = JSON.stringify(v); } catch (e0) { return false; }
    try { localStorage.setItem('n30.' + k, s); return true; } catch (e) {}
    try { if (N.storePrune) N.storePrune(); localStorage.setItem('n30.' + k, s); return true; } catch (e2) {}
    try { if (window.console) console.warn('storage full: ' + k); } catch (e3) {}
    return false;
  },
  del: function (k) { try { localStorage.removeItem('n30.' + k); } catch (e) {} }
};
N.proxied = function (u) {
  if (N.config.useProxy && /^https?:/i.test(u)) return '/proxy?url=' + encodeURIComponent(u);
  return u;
};
N.$ = function (id) { return document.getElementById(id); };
N.el = function (tag, cls, text) {
  var e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined && text !== null) e.textContent = text;
  return e;
};
N.toast = function (msg, ms) {
  var t = N.$('toast'); t.textContent = msg; t.classList.add('show');
  clearTimeout(N._tt); N._tt = setTimeout(function () { t.classList.remove('show'); }, ms || 3000);
};
N.fmtTime = function (s) {
  s = Math.max(0, Math.floor(s || 0)); var h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), x = s % 60;
  function p(n) { return n < 10 ? '0' + n : '' + n; }
  return (h ? h + ':' + p(m) : m) + ':' + p(x);
};
