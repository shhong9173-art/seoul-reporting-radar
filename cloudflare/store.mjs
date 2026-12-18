// Private reporter state: scoop packages, submitted candidates, keep/kill
// feedback. Lives in a SQLite-backed Durable Object behind the access token,
// never in the public repository or GitHub Pages.
import { POLICY, checkVerifiedCandidate, formatCheck } from './scoring.mjs';
import { kstDate, textResult, wordHits } from './common.mjs';

export const PACKAGE_STATES = ['미발제·확인 필요', '발제함', '보류', '접음'];
export const FEEDBACK_VERDICTS = ['씀', '킬', '보류', '봤음'];
// 패키지 본문 끝에 붙는 '연결한 레이더 항목: id, id' 줄의 머리(처리 장부가 읽는다)
export const LINK_LINE = '연결한 레이더 항목:';
// 패키지 본문에서 처리 장부(handled.mjs)가 쓰는 연결만 뽑는다: 적어 둔 레이더 id, 원문 주소, 알림 기록의 '보낸 id' 줄.
// 저장소 안에서 뽑아 보내 Worker가 도구를 부를 때마다 본문 수백 KB를 다시 훑지 않게 한다(11-13 CPU 한도 오류 1102).
export function packageLinks(name, body) {
  const text = String(body ?? '');
  if (/^alert-\d{8}$/.test(String(name ?? ''))) {
    const line = text.split('\n').reverse().find((l) => /^보낸 id\s*:/.test(l.trim()));
    // '제외 id:'(11-15): 알림이 원문·보도 대조까지 하고 "이미 기사 있음"으로 뺀 항목 — 다음 알림이 같은 것을 다시 검토하지 않게 한다
    const skip = text.split('\n').reverse().find((l) => /^제외 id\s*:/.test(l.trim()));
    const list = (l) => (l ?? '').replace(/^.*?:/, '').split(',').map((x) => x.trim()).filter(Boolean);
    // 알림 시각(11-21): 'id …'가 처음 나온 '[단독 후보 알림 HH:MM]' 묶음의 시각 — 경쟁지 단독과 앞뒤를 시각으로 견준다(같은 날 비교 불가 해소).
    // 끝의 '보낸 id:'·'제외 id:' 줄은 누적 목록이라 시각을 매기지 않는다
    const sentAt = {};
    let cur = null;
    for (const raw of text.split('\n')) {
      const l = raw.trim();
      const h = /^\[단독 후보 알림 (\d{1,2}):(\d{2})\]/.exec(l);
      if (h) { cur = `${h[1].padStart(2, '0')}:${h[2]}`; continue; }
      if (!cur || /^(?:보낸|제외) id\s*:/.test(l)) continue;
      for (const m of l.matchAll(/(?:^|[\s·(])id[ :]+([A-Za-z][A-Za-z0-9_-]*:[^\s,)〕]+|[0-9a-f]{16})/g)) if (!(m[1] in sentAt)) sentAt[m[1]] = cur;
    }
    return { ids: [], urls: [], sent: list(line), excluded: list(skip), sentAt };
  }
  const ids = new Set();
  const line = text.split('\n').reverse().find((l) => l.startsWith(LINK_LINE));
  for (const id of (line ?? '').slice(LINK_LINE.length).split(',')) if (id.trim()) ids.add(id.trim());
  // 본문에 옮겨 적힌 'id xxx' (radar_today·scoop_desk 줄 끝 표기)
  for (const m of text.matchAll(/(?:^|[\s·(])id[ :]+([A-Za-z][A-Za-z0-9_-]*:[^\s,)〕]+|[0-9a-f]{16})/g)) ids.add(m[1]);
  const urls = new Set([...text.matchAll(/https?:\/\/[^\s)\]〕"'<>]+/g)].map((m) => m[0].replace(/[.,;]+$/, '')).filter((u) => u.length >= 25));
  return { ids: [...ids], urls: [...urls], sent: [], figures: packageFigures(text) };
}

// 패키지 본문에 근거로 적은 '값 + N일(개월) 만' 짝(11-23: '금·은 약세·아연 강세 엇갈린 금속값' 발제함 패키지가 본문에
// 'KOMIS 11/17(은 47.7, 377일 만 최저 / 금 3,858.1, 413일 만 …)'만 적고 레이더 id(px:gold·px:silver)를 잇지 않아, 같은 금·은 최저 줄이
// scoop_desk 새 후보로 계속 떴다). 값은 소수점이나 천 단위 쉼표가 있는 것만(3자리 이상) — '값|기간 수|단위' 글자로 보낸다
export function packageFigures(body) {
  const out = new Set();
  for (const m of String(body ?? '').matchAll(/(?<![\d.,])(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+\.\d+)(?![\d])[^0-9\n]{0,6}?(\d{1,4})(일|개월) 만/g)) {
    const v = m[1].replace(/,/g, '');
    if (v.replace('.', '').length >= 3) out.add(`${v}|${m[2]}|${m[3]}`);
  }
  return [...out].slice(0, 40);
}

const SCHEMA = [
  `CREATE TABLE IF NOT EXISTS evidence (id TEXT PRIMARY KEY, body TEXT NOT NULL, created_at TEXT NOT NULL)`,
  `CREATE TABLE IF NOT EXISTS packages (name TEXT PRIMARY KEY, title TEXT NOT NULL, state TEXT NOT NULL,
     body TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)`,
  `CREATE TABLE IF NOT EXISTS candidates (id INTEGER PRIMARY KEY AUTOINCREMENT, day TEXT NOT NULL, title TEXT NOT NULL,
     status TEXT NOT NULL, score INTEGER NOT NULL, payload TEXT NOT NULL, created_at TEXT NOT NULL)`,
  `CREATE TABLE IF NOT EXISTS feedback (id INTEGER PRIMARY KEY AUTOINCREMENT, item_id TEXT NOT NULL, verdict TEXT NOT NULL,
     reason TEXT NOT NULL, created_at TEXT NOT NULL)`,
  `CREATE TABLE IF NOT EXISTS blobs (name TEXT PRIMARY KEY, body TEXT NOT NULL, updated_at TEXT NOT NULL)`,
  // DART 보고서 장별 본문(dart_find_text 나눠 읽기, 11-17): 같은 보고서를 낱말만 바꿔 다시 찾을 때 DART에 다시 묻지 않게 하루만.
  // idx -1은 목차(장 목록 JSON). 공개 공시 글이지만 기자가 무엇을 찾았는지는 남기지 않는다(낱말은 저장하지 않음).
  `CREATE TABLE IF NOT EXISTS dart_cache (rcp TEXT NOT NULL, idx INTEGER NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL,
     hash TEXT NOT NULL, created_at TEXT NOT NULL, PRIMARY KEY (rcp, idx))`,
  // 출입처 정기보고서 원문 글자(11-17 '추천대로'): 정기보고서 감시(GitHub Actions)가 OpenDART 원문(ZIP)을 받아 글자로 바꿔 넣는다.
  // dart_find_text가 이것부터 찾는다 — 작업자에서는 큰 보고서 ZIP이 15초 안에 안 오고, 나눠 읽기는 요청 50개 한도에 걸렸다. 100일·보고서 120건까지(이번·앞 기간).
  `CREATE TABLE IF NOT EXISTS dart_text (rcp TEXT NOT NULL, idx INTEGER NOT NULL, name TEXT NOT NULL, body TEXT NOT NULL,
     hash TEXT NOT NULL, created_at TEXT NOT NULL, PRIMARY KEY (rcp, idx))`,
  // 홈페이지 로그인 실패 기록(아이피별·전체 1시간 잠금 계산용, 하루 지나면 지움)
  `CREATE TABLE IF NOT EXISTS login_fail (ip TEXT NOT NULL, at TEXT NOT NULL)`,
  // what a judged item was when it was judged (watch, kind, tier) — feeds roll over, the weekly review still needs it
  `CREATE TABLE IF NOT EXISTS feedback_meta (item_id TEXT PRIMARY KEY, watch TEXT NOT NULL, kind TEXT NOT NULL,
     tier TEXT NOT NULL, flag TEXT NOT NULL, title TEXT NOT NULL, updated_at TEXT NOT NULL)`,
  // 외신 번역·요약 저장(12-18): 같은 글(같은 지시문)은 Workers AI를 다시 부르지 않는다 — 무료 일일 한도(10,000 neurons)가 12-17 밤과
  // 12-18 아침에 바닥났다(4006). 열쇠는 (종류·지시문·원문) SHA-256 앞 32자. 30일·4,000줄까지. 번역문(공개 외신 제목·요약의 한국어)만 둔다
  `CREATE TABLE IF NOT EXISTS tr_cache (key TEXT PRIMARY KEY, ko TEXT NOT NULL, status TEXT NOT NULL, model TEXT NOT NULL, created_at TEXT NOT NULL)`,
  // Workers AI 사용량 눈금(12-18): 시간(UTC 'YYYY-MM-DDTHH')·모델·종류별 호출·성공·한도 소진·토큰(입력·출력)·어림 토큰 호출 수. 8일까지. 글자는 없다
  `CREATE TABLE IF NOT EXISTS ai_use (hour TEXT NOT NULL, model TEXT NOT NULL, kind TEXT NOT NULL, calls INTEGER NOT NULL, ok INTEGER NOT NULL,
     quota INTEGER NOT NULL, tin INTEGER NOT NULL, tout INTEGER NOT NULL, est INTEGER NOT NULL, PRIMARY KEY (hour, model, kind))`,
];

const TR_CACHE_MS = 30 * 86400000;
const TR_CACHE_KEEP = 4000;
const TR_CACHE_BATCH = 40;
const AI_USE_MS = 8 * 86400000;
const AI_USE_HOUR = /^\d{4}-\d{2}-\d{2}T\d{2}$/;
const DART_CACHE_MS = 24 * 3600000;
const DART_CACHE_ROW_MAX = 1_900_000;
const DART_TEXT_MS = 100 * 86400000;
// 줄 비교 열쇠: 숫자·기호·띄어쓰기를 빼고, 기간 낱말(당분기·당반기 → 당기 등)을 맞춘 글자 — 금액·날짜만 바뀐 줄은 같은 줄로 본다
const LINE_KEY_MIN = 12;
// 문장 나누기: '…다.' 끝과 표 칸(' | ')에서
export const sentences = (l) => String(l ?? '').split(/(?<=다\.)\s*|\s*\|\s*/).map((x) => x.trim()).filter(Boolean);
export const lineKey = (l) => String(l ?? '').replace(/당분기|당반기/g, '당기').replace(/전분기|전반기/g, '전기').replace(/분기|반기/g, '기간')
  .replace(/[^가-힣A-Za-z]/g, '');

// Durable Object (fetch-style so it runs without the cloudflare:workers import).
export class RadarStore {
  constructor(state, env) {
    this.sql = state.storage.sql;
    this.env = env;
    for (const q of SCHEMA) this.sql.exec(q);
  }

  all(query, ...params) { return this.sql.exec(query, ...params).toArray(); }

  async fetch(request) {
    // 큰 저장분 쓰기(11-30): 본문을 JSON 안에 감싸지 않고 그대로 받는다(이름은 머리말) — 읽기 blobs.raw와 같은 까닭
    const rawName = request.headers.get('x-blob-put');
    if (rawName) {
      const body = await request.text();
      this.sql.exec(`INSERT INTO blobs (name, body, updated_at) VALUES (?, ?, ?)
        ON CONFLICT(name) DO UPDATE SET body = excluded.body, updated_at = excluded.updated_at`, rawName, body, request.headers.get('x-now') || new Date().toISOString());
      return Response.json({ saved: true });
    }
    let op;
    try { op = await request.json(); } catch { return Response.json({ error: 'bad request' }, { status: 400 }); }
    // 큰 저장분 읽기(11-30): 본문을 JSON 안의 문자열로 감싸 보내면 저장소 쪽에서 본문을 한 번 더(이스케이프해) 만들고, 워커 쪽에서도
    // 겉 JSON을 풀며 본문을 한 번 더 만든다 — radar_today가 감시 44곳(전체 1,020만 자)을 한꺼번에 읽을 때 사본이 겹친다.
    // 배포 뒤 운영 점검의 Cloudflare 1102(자원 한도, 11-22·24·26·30)를 줄이려고 본문을 그대로 돌려준다(없으면 404)
    if (op?.action === 'blobs.raw') {
      const row = this.all('SELECT body, updated_at FROM blobs WHERE name = ?', op.args?.name)[0];
      return row ? new Response(row.body, { headers: { 'content-type': 'application/json; charset=utf-8', 'x-updated-at': String(row.updated_at) } })
        : new Response(null, { status: 404 });
    }
    try {
      return Response.json(await this.run(op));
    } catch (e) {
      return Response.json({ error: String(e.message ?? e) }, { status: 400 });
    }
  }

  run({ action, args = {}, now }) {
    const at = now ?? new Date().toISOString();
    switch (action) {
      case 'evidence.put':
        // Bounded private excerpts, 24-hour retention. No public ingest route.
        this.sql.exec('DELETE FROM evidence WHERE created_at < ?', new Date(Date.parse(at) - 86400000).toISOString());
        this.sql.exec('INSERT INTO evidence (id, body, created_at) VALUES (?, ?, ?)', args.id, args.body, at);
        this.sql.exec('DELETE FROM evidence WHERE id NOT IN (SELECT id FROM evidence ORDER BY created_at DESC LIMIT 1000)');
        return { saved: true };
      case 'evidence.get':
        return { row: this.all('SELECT body, created_at FROM evidence WHERE id = ?', args.id)[0] ?? null };
      case 'packages.list':
        // 12-12: 하루 2~3건씩 쌓이는 자동 기록(alert·afternoon·morning-날짜) 때문에 200건 한도면 기자가 처리한 옛 패키지가 목록에서 밀려난다
        return { rows: this.all('SELECT name, title, state, updated_at FROM packages ORDER BY updated_at DESC LIMIT 2000') };
      case 'packages.get':
        return { row: this.all('SELECT * FROM packages WHERE name = ?', args.name)[0] ?? null };
      // 처리 장부(handled.mjs)용: 자동 기록(아침·오후 체크)은 빼고 제목·상태와 본문 앞부분만. 알림 기록(alert-날짜)은 끝의 '보낸 id:' 줄을 읽으려고 뒷부분.
      case 'packages.digest':
        return { rows: this.all(`SELECT name, title, state, created_at, updated_at,
            CASE WHEN name GLOB 'alert-[0-9]*' THEN substr(body, -8000) ELSE substr(body, 1, 6000) END AS body
          FROM packages WHERE name NOT GLOB 'morning-[0-9]*' AND name NOT GLOB 'afternoon-[0-9]*' ORDER BY updated_at DESC LIMIT 300`)
          .map(({ body, ...r }) => ({ ...r, ...packageLinks(r.name, body) })) };
      case 'packages.save': {
        const existing = this.all('SELECT created_at FROM packages WHERE name = ?', args.name)[0];
        this.sql.exec(`INSERT INTO packages (name, title, state, body, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)
          ON CONFLICT(name) DO UPDATE SET title = excluded.title, state = excluded.state, body = excluded.body,
          updated_at = excluded.updated_at`, args.name, args.title, args.state, args.body, existing?.created_at ?? at, at);
        return { saved: true, created: !existing };
      }
      case 'candidates.today':
        return { rows: this.all('SELECT id, title, status, score FROM candidates WHERE day = ? ORDER BY id', args.day) };
      case 'candidates.add': {
        this.sql.exec('INSERT INTO candidates (day, title, status, score, payload, created_at) VALUES (?, ?, ?, ?, ?, ?)',
          args.day, args.title, args.status, args.score, args.payload, at);
        return { id: this.all('SELECT last_insert_rowid() AS id')[0].id };
      }
      case 'feedback.add': {
        this.sql.exec('INSERT INTO feedback (item_id, verdict, reason, created_at) VALUES (?, ?, ?, ?)',
          args.item_id, args.verdict, args.reason, at);
        const m = args.meta;
        if (m?.watch) {
          this.sql.exec(`INSERT INTO feedback_meta (item_id, watch, kind, tier, flag, title, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(item_id) DO UPDATE SET watch = excluded.watch, kind = excluded.kind, tier = excluded.tier,
            flag = excluded.flag, title = excluded.title, updated_at = excluded.updated_at`,
          args.item_id, String(m.watch), String(m.kind ?? ''), String(m.tier ?? ''), String(m.flag ?? ''), String(m.title ?? '').slice(0, 160), at);
        }
        return { saved: true };
      }
      case 'blobs.put':
        this.sql.exec(`INSERT INTO blobs (name, body, updated_at) VALUES (?, ?, ?)
          ON CONFLICT(name) DO UPDATE SET body = excluded.body, updated_at = excluded.updated_at`, args.name, args.body, at);
        return { saved: true };
      // 장별 본문 검색: 저장된 장 가운데 from 이후에서 낱말을 찾아 대목만 돌려준다(본문째 보내지 않는다)
      case 'dartcache.get': {
        this.sql.exec('DELETE FROM dart_cache WHERE created_at < ?', new Date(Date.parse(at) - DART_CACHE_MS).toISOString());
        const toc = this.all('SELECT body FROM dart_cache WHERE rcp = ? AND idx = -1', String(args.rcp))[0];
        if (!toc) return { toc: null, cached: [], hits: [] };
        const rows = this.all('SELECT idx, title, body, hash FROM dart_cache WHERE rcp = ? AND idx >= ? ORDER BY idx', String(args.rcp), Number(args.from ?? 0));
        const word = String(args.word ?? '');
        const hits = [];
        for (const r of rows) {
          const h = wordHits(r.body, word, Number(args.max ?? 20));
          if (h.total) hits.push({ idx: r.idx, title: r.title, chars: r.body.length, hash: r.hash, ...h });
        }
        let parsed = null;
        try { parsed = JSON.parse(toc.body); } catch { parsed = null; }
        return { toc: parsed, cached: rows.map((r) => r.idx), hits };
      }
      case 'dartcache.put': {
        const rcp = String(args.rcp);
        if (args.toc) this.sql.exec(`INSERT INTO dart_cache (rcp, idx, title, body, hash, created_at) VALUES (?, -1, '목차', ?, '', ?)
          ON CONFLICT(rcp, idx) DO UPDATE SET body = excluded.body, created_at = excluded.created_at`, rcp, JSON.stringify(args.toc), at);
        let saved = 0;
        for (const x of args.sections ?? []) {
          if (typeof x?.text !== 'string' || !Number.isInteger(x.idx) || x.idx < 0) continue;
          if (new TextEncoder().encode(x.text).length > DART_CACHE_ROW_MAX) continue;   // 한 줄 2MB 한도(SQLite) — 큰 장은 저장하지 않는다
          this.sql.exec(`INSERT INTO dart_cache (rcp, idx, title, body, hash, created_at) VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(rcp, idx) DO UPDATE SET title = excluded.title, body = excluded.body, hash = excluded.hash, created_at = excluded.created_at`,
          rcp, x.idx, String(x.title ?? '').slice(0, 200), x.text, String(x.hash ?? ''), at);
          saved += 1;
        }
        // 보고서는 최근 것 8건까지만 둔다
        const keep = this.all('SELECT rcp FROM dart_cache GROUP BY rcp ORDER BY MAX(created_at) DESC LIMIT 8').map((r) => r.rcp);
        if (keep.length) this.sql.exec(`DELETE FROM dart_cache WHERE rcp NOT IN (${keep.map(() => '?').join(',')})`, ...keep);
        return { saved };
      }
      case 'darttext.have': {
        const rows = this.all('SELECT COUNT(*) AS n, MIN(created_at) AS at FROM dart_text WHERE rcp = ?', String(args.rcp));
        return { have: rows[0].n > 0, chunks: rows[0].n, at: rows[0].at };
      }
      case 'darttext.put': {
        const rcp = String(args.rcp);
        this.sql.exec('DELETE FROM dart_text WHERE rcp = ?', rcp);
        let saved = 0;
        for (const [i, x] of (args.chunks ?? []).entries()) {
          if (typeof x?.text !== 'string' || new TextEncoder().encode(x.text).length > DART_CACHE_ROW_MAX) continue;
          this.sql.exec('INSERT INTO dart_text (rcp, idx, name, body, hash, created_at) VALUES (?, ?, ?, ?, ?, ?)',
            rcp, i, String(x.name ?? '').slice(0, 120), x.text, String(x.hash ?? ''), at);
          saved += 1;
        }
        this.sql.exec('DELETE FROM dart_text WHERE created_at < ?', new Date(Date.parse(at) - DART_TEXT_MS).toISOString());
        const keep = this.all('SELECT rcp FROM dart_text GROUP BY rcp ORDER BY MAX(created_at) DESC LIMIT 120').map((r) => r.rcp);
        if (keep.length) this.sql.exec(`DELETE FROM dart_text WHERE rcp NOT IN (${keep.map(() => '?').join(',')})`, ...keep);
        return { saved };
      }
      // 보고서 전체 새 낱말(11-17 기자 '그렇게해'): 이번 보고서 줄 가운데 앞 보고서에 없던 줄(숫자·기호·띄어쓰기를 뺀 글자 기준)에서
      // 감시 낱말이 든 것. 정해진 대목만 읽는 정기보고서 감시 밖(사업의 내용·주석 아무 데나)에 새로 적힌 줄을 잡는다. 대목만 돌려준다.
      case 'darttext.newlines': {
        const cur = this.all('SELECT body FROM dart_text WHERE rcp = ? ORDER BY idx', String(args.rcp));
        const base = this.all('SELECT body FROM dart_text WHERE rcp = ? ORDER BY idx', String(args.base));
        if (!cur.length || !base.length) return { status: 'missing', cur: cur.length > 0, base: base.length > 0 };
        const words = (Array.isArray(args.words) ? args.words : []).map(String).filter((w) => w && w.length <= 20).slice(0, 40);
        const max = Math.min(Number(args.max ?? 60) || 60, 200);
        // 문장 단위(11-17 첫 실행: 줄 단위로는 긴 문단의 다른 문장 하나만 바뀌어도 문단 전체가 새 줄로 보였다 — 페루 광구 중재 문단 등)
        const have = new Set();
        for (const r of base) for (const l of r.body.split('\n')) for (const s of sentences(l)) { const k = lineKey(s); if (k.length >= LINE_KEY_MIN) have.add(k); }
        const seen = new Set();
        const lines = [];
        let scanned = 0;
        outer: for (const r of cur) {
          for (const l of r.body.split('\n')) {
            if (!words.some((x) => l.includes(x))) continue;
            for (const s of sentences(l)) {
              scanned += 1;
              const w = words.find((x) => s.includes(x));
              if (!w) continue;
              const k = lineKey(s);
              if (k.length < LINE_KEY_MIN || have.has(k) || seen.has(k)) continue;
              seen.add(k);
              const at = s.indexOf(w);
              lines.push({ word: w, line: s.length <= 600 ? s : `${at > 250 ? '…' : ''}${s.slice(Math.max(0, at - 250), at + 350)}${at + 350 < s.length ? '…' : ''}` });
              if (lines.length >= max) break outer;
            }
          }
        }
        return { status: 'ok', lines, scanned, baseLines: have.size };
      }
      // 낱말 앞뒤 대목(12-10): 출자 영국 법인 감시(scripts/uk_investees.py)가 종속·관계기업 표에서 소재지가 영국인 법인 칸을 찾는다 —
      // 낱말이 나온 곳의 앞 before자·뒤 after자만(겹치면 합쳐) 돌려준다. 본문째 보내지 않는다.
      case 'darttext.windows': {
        const rows = this.all('SELECT body FROM dart_text WHERE rcp = ? ORDER BY idx', String(args.rcp));
        if (!rows.length) return { status: 'missing' };
        const words = [...new Set((Array.isArray(args.words) ? args.words : []).map(String).filter((w) => w && w.length <= 30))].slice(0, 20);
        const clamp = (v, lo, hi, d) => Math.min(Math.max(Math.trunc(Number(v)) || d, lo), hi);
        const before = clamp(args.before, 0, 1500, 300);
        const after = clamp(args.after, 0, 1500, 150);
        const max = clamp(args.max, 1, 400, 100);
        const segments = [];
        let hits = 0;
        let truncated = false;
        for (const { body } of rows) {
          const spans = [];
          for (const w of words) for (let i = body.indexOf(w); i >= 0; i = body.indexOf(w, i + w.length)) spans.push([Math.max(0, i - before), Math.min(body.length, i + w.length + after)]);
          hits += spans.length;
          spans.sort((a, b) => a[0] - b[0]);
          const merged = [];
          for (const [a, b] of spans) {
            const last = merged[merged.length - 1];
            if (last && a <= last[1]) last[1] = Math.max(last[1], b); else merged.push([a, b]);
          }
          for (const [a, b] of merged) {
            if (segments.length >= max) { truncated = true; break; }
            segments.push(body.slice(a, b));
          }
        }
        return { status: 'ok', segments, hits, truncated };
      }
      // 미리 받아 둔 원문 글자에서 낱말 찾기 — 대목만 돌려준다(본문째 보내지 않는다)
      case 'darttext.search': {
        const rows = this.all('SELECT idx, name, body, hash, created_at FROM dart_text WHERE rcp = ? ORDER BY idx', String(args.rcp));
        if (!rows.length) return { have: false };
        const word = String(args.word ?? '');
        const hits = [];
        for (const r of rows) {
          const h = wordHits(r.body, word, Number(args.max ?? 20));
          if (h.total) hits.push({ idx: r.idx, name: r.name, chars: r.body.length, hash: r.hash, ...h });
        }
        return { have: true, chunks: rows.length, at: rows[0].created_at, chars: rows.reduce((n, r) => n + r.body.length, 0), hits };
      }
      case 'blobs.get':
        return { row: this.all('SELECT name, body, updated_at FROM blobs WHERE name = ?', args.name)[0] ?? null };
      // 저장 크기 상위(11-30): 배포 뒤 운영 점검이 Cloudflare 1102(자원 한도)로 가끔 실패한다(11-22·24·26·30) — 도구마다 통째로 읽는 큰 저장분을 본다. 본문은 안 돌려준다
      case 'blobs.sizes':
        return { rows: this.all('SELECT name, length(body) AS n, updated_at FROM blobs ORDER BY n DESC LIMIT ?', Math.min(10, Math.max(1, Number(args.limit) || 5))),
          total: this.all('SELECT COUNT(*) AS count, COALESCE(SUM(length(body)), 0) AS n FROM blobs')[0] ?? null };
      // 이름을 준 저장분의 글자 수만(12-18, 읽기용 축약본 원본·사본 비교) — 본문은 안 돌려준다
      case 'blobs.sizeOf': {
        const names = (Array.isArray(args.names) ? args.names : []).slice(0, 20).map(String);
        if (!names.length) return { rows: [] };
        return { rows: this.all(`SELECT name, length(body) AS n FROM blobs WHERE name IN (${names.map(() => '?').join(', ')})`, ...names) };
      }
      case 'blobs.delete':   // 기자 컴퓨터가 올린 파일 조각 비우기(local_browser.mjs) — 이름을 정확히 준 한 줄만
        this.sql.exec('DELETE FROM blobs WHERE name = ?', args.name);
        return { deleted: true };
      case 'trcache.get': {
        const keys = (Array.isArray(args.keys) ? args.keys : []).slice(0, TR_CACHE_BATCH).map(String).filter((k) => /^[0-9a-f]{32}$/.test(k));
        if (!keys.length) return { rows: [] };
        return { rows: this.all(`SELECT key, ko, status, model FROM tr_cache WHERE key IN (${keys.map(() => '?').join(', ')})`, ...keys) };
      }
      case 'trcache.put': {
        let saved = 0;
        for (const x of (Array.isArray(args.rows) ? args.rows : []).slice(0, TR_CACHE_BATCH)) {
          if (typeof x?.key !== 'string' || !/^[0-9a-f]{32}$/.test(x.key) || typeof x.ko !== 'string' || !x.ko.trim() || x.ko.length > 4000) continue;
          this.sql.exec(`INSERT INTO tr_cache (key, ko, status, model, created_at) VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET ko = excluded.ko, status = excluded.status, model = excluded.model, created_at = excluded.created_at`,
          x.key, x.ko, String(x.status ?? '').slice(0, 40), String(x.model ?? '').slice(0, 80), at);
          saved += 1;
        }
        this.sql.exec('DELETE FROM tr_cache WHERE created_at < ?', new Date(Date.parse(at) - TR_CACHE_MS).toISOString());
        this.sql.exec(`DELETE FROM tr_cache WHERE key NOT IN (SELECT key FROM tr_cache ORDER BY created_at DESC LIMIT ${TR_CACHE_KEEP})`);
        return { saved };
      }
      // 오늘(00:00 UTC부터) 새로 저장한 번역 수·전체 줄 수(12-18) — Workers AI 무료 한도를 하루에 얼마나 쓰는지 보려고. 번역문은 안 돌려준다
      case 'trcache.stats': {
        const r = this.all('SELECT COUNT(*) AS total, COALESCE(SUM(CASE WHEN created_at >= ? THEN 1 ELSE 0 END), 0) AS today FROM tr_cache', String(args.since ?? ''))[0] ?? {};
        return { total: Number(r.total ?? 0), today: Number(r.today ?? 0) };
      }
      // Workers AI 사용량 더하기·읽기(12-18, translate.mjs) — 무료 하루 한도를 언제·무엇에 쓰는지
      case 'aiuse.add': {
        const hour = String(args.hour ?? '');
        if (!AI_USE_HOUR.test(hour)) return { saved: 0 };
        const n = (v) => Math.max(0, Math.min(1e9, Math.round(Number(v) || 0)));
        let saved = 0;
        for (const x of (Array.isArray(args.rows) ? args.rows : []).slice(0, 20)) {
          const model = String(x?.model ?? '').slice(0, 80);
          const kind = String(x?.kind ?? '').slice(0, 20);
          if (!model || !kind) continue;
          this.sql.exec(`INSERT INTO ai_use (hour, model, kind, calls, ok, quota, tin, tout, est) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(hour, model, kind) DO UPDATE SET calls = calls + excluded.calls, ok = ok + excluded.ok, quota = quota + excluded.quota,
            tin = tin + excluded.tin, tout = tout + excluded.tout, est = est + excluded.est`,
          hour, model, kind, n(x.calls), n(x.ok), n(x.quota), n(x.tin), n(x.tout), n(x.est));
          saved += 1;
        }
        this.sql.exec('DELETE FROM ai_use WHERE hour < ?', new Date(Date.parse(at) - AI_USE_MS).toISOString().slice(0, 13));
        return { saved };
      }
      case 'aiuse.stats':
        return { rows: this.all('SELECT hour, model, kind, calls, ok, quota, tin, tout, est FROM ai_use WHERE hour >= ? ORDER BY hour, model, kind',
          String(args.since ?? '').slice(0, 13)) };
      case 'login.count': {
        this.sql.exec('DELETE FROM login_fail WHERE at < ?', args.purgeBefore);
        const ip = this.all('SELECT COUNT(*) AS n FROM login_fail WHERE ip = ? AND at >= ?', args.ip, args.since)[0]?.n ?? 0;
        const all = this.all('SELECT COUNT(*) AS n FROM login_fail WHERE at >= ?', args.since)[0]?.n ?? 0;
        return { ip, all };
      }
      case 'login.fail':
        this.sql.exec('INSERT INTO login_fail (ip, at) VALUES (?, ?)', String(args.ip ?? '?').slice(0, 64), at);
        return { saved: true };
      case 'feedback.latest':
        return { rows: this.all(`SELECT f.item_id, f.verdict, f.reason, f.created_at FROM feedback f
          JOIN (SELECT item_id, MAX(id) AS id FROM feedback GROUP BY item_id) m ON f.id = m.id`) };
      case 'feedback.since':
        return { rows: this.all(`SELECT f.item_id, f.verdict, f.reason, f.created_at, m.watch, m.kind, m.tier, m.flag, m.title
            FROM feedback f LEFT JOIN feedback_meta m ON m.item_id = f.item_id WHERE f.created_at >= ? ORDER BY f.id DESC`, args.since),
          candidates: this.all('SELECT id, day, title, status, score FROM candidates WHERE created_at >= ? ORDER BY id DESC', args.since) };
      default:
        throw new Error('unknown action');
    }
  }
}

export async function storeOp(ctx, action, args) {
  return call(ctx, action, args);
}

// 저장분 본문을 그대로 쓴다(11-30) — blobs.put과 같은 결과를 사본 없이
export async function storeRawPut(ctx, name, body) {
  if (!ctx.env?.STORE) throw new Error('저장소(Durable Object) 바인딩 없음');
  forget(ctx, name);
  const stub = ctx.env.STORE.get(ctx.env.STORE.idFromName('reporter'));
  const r = await stub.fetch('https://store.internal/op', { method: 'POST', headers: { 'x-blob-put': name, 'x-now': ctx.now.toISOString() }, body });
  if (!r.ok) throw new Error(`store HTTP ${r.status}`);
  return { saved: true };
}

// 저장분 본문을 그대로(글자) 받는다 — { body, updated_at } 또는 null. blobs.get과 같은 결과를 사본 없이(11-30)
export async function storeRaw(ctx, name) {
  if (!ctx.env?.STORE) throw new Error('저장소(Durable Object) 바인딩 없음');
  const stub = ctx.env.STORE.get(ctx.env.STORE.idFromName('reporter'));
  const r = await stub.fetch('https://store.internal/op', { method: 'POST', body: JSON.stringify({ action: 'blobs.raw', args: { name }, now: ctx.now.toISOString() }) });
  if (r.status === 404) return null;
  if (!r.ok) throw new Error(`store HTTP ${r.status}`);
  return { body: await r.text(), updated_at: r.headers.get('x-updated-at') };
}

// 같은 작업자(isolate) 안에서 20초 동안 같은 저장분을 한 번만 풀어 함께 쓴다(11-30). 운영 점검의 1102(자원 한도)가 radar_today·scoop_desk 같은
// 무거운 도구만이 아니라 us_litigation·partner_filings 같은 가벼운 도구에서도 났다 — 같은 작업자에서 무거운 요청이 겹치면 감시 44곳 문서를
// 요청마다 따로 풀어 메모리가 두 배가 된다. 이 작업자가 쓰면(blobs.put·blobs.delete·storeRawPut) 바로 지운다. 다른 작업자가 쓴 것은 최대 20초 늦게 보인다.
const SHARE_MS = 20000;
const shared = new WeakMap();   // 저장소 바인딩마다(시험에서 저장소가 다르면 섞이지 않게)
function shareBox(ctx) {
  const s = ctx?.env?.STORE;
  if (!s || typeof s !== 'object') return null;
  let m = shared.get(s);
  if (!m) { m = new Map(); shared.set(s, m); }
  return m;
}
const forget = (ctx, name) => { if (name) shareBox(ctx)?.delete(String(name)); };

export function storeParsed(ctx, name) {
  const box = shareBox(ctx);
  const now = Date.now();
  if (box) {
    for (const [k, v] of box) if (now - v.at > SHARE_MS || now < v.at) box.delete(k);
    const hit = box.get(name);
    if (hit) return hit.p;
  }
  const p = storeRaw(ctx, name).then((row) => {
    if (!row) return null;
    try { return JSON.parse(row.body); } catch { return { broken: true }; }
  });
  if (box) {
    box.set(name, { at: now, p });
    p.catch(() => { if (box.get(name)?.p === p) box.delete(name); });
  }
  return p;
}

async function call(ctx, action, args) {
  if (!ctx.env?.STORE) throw new Error('저장소(Durable Object) 바인딩 없음');
  if (action === 'blobs.put' || action === 'blobs.delete') forget(ctx, args?.name);
  const stub = ctx.env.STORE.get(ctx.env.STORE.idFromName('reporter'));
  const r = await stub.fetch('https://store.internal/op', { method: 'POST',
    body: JSON.stringify({ action, args, now: ctx.now.toISOString() }) });
  const body = await r.json();
  if (!r.ok) throw new Error(body.error ?? `store HTTP ${r.status}`);
  return body;
}

const AUTO_PACKAGE = /^(?:alert|afternoon|morning)-\d{8}$/;   // 예약 작업이 날마다 남기는 기록
const AUTO_SHOWN = 6;
const slug = (s) => String(s ?? '').trim().toLowerCase().replace(/[^a-z0-9가-힣-]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 60);

export async function scoopPackages(ctx, args) {
  const name = slug(args.name);
  if (!name) {
    const { rows } = await call(ctx, 'packages.list', {});
    // 12-12 운영: 151건 중 약 100건이 날마다 쌓이는 자동 기록(단독 후보 알림·오후 체크·아침 발제, '누적 0건'도)이라
    // 기자가 처리한 패키지가 그 사이에 흩어졌다 — 기자 패키지를 먼저 다 보이고, 자동 기록은 최근 것만 보이고 나머지는 수만 센다
    const auto = rows.filter((r) => AUTO_PACKAGE.test(r.name));
    const own = rows.filter((r) => !AUTO_PACKAGE.test(r.name));
    const line = (r) => `[${r.state}] ${r.name} — ${r.title} (수정 ${String(r.updated_at).slice(0, 16)})`;
    const out = [`취재 패키지 ${rows.length}건(기자 패키지 ${own.length} · 자동 기록 ${auto.length}) · 상태: ${PACKAGE_STATES.join(' / ')}`,
      '규칙: 발제함=후속만 · 접음=내지 않음 · 보류=새 사실 붙을 때만 · 미발제·확인 필요=디벨롭 대상'];
    for (const r of own) out.push(line(r));
    if (auto.length) {
      const shown = auto.slice(0, AUTO_SHOWN);
      out.push(`\n[자동 기록(단독 후보 알림·오후 출입처 체크·아침 발제) ${auto.length}건${auto.length > shown.length ? ` — 최근 ${shown.length}건만, 나머지는 name으로 열기` : ''}]`);
      for (const r of shown) out.push(line(r));
    }
    if (!rows.length) out.push('아직 저장된 패키지 없음. package_save로 만든다.');
    return textResult(out.join('\n'));
  }
  const { row } = await call(ctx, 'packages.get', { name });
  if (!row) return textResult(`패키지 '${name}' 없음`, true);
  return textResult(`[${row.state}] ${row.name} — ${row.title}\n생성 ${row.created_at} · 수정 ${row.updated_at}\n---\n${row.body}`);
}

export async function packageSave(ctx, args) {
  const name = slug(args.name);
  const title = String(args.title ?? '').trim().slice(0, 200);
  const state = PACKAGE_STATES.includes(args.state) ? args.state : null;
  const body = String(args.body ?? '').trim();
  if (!name || !title || !state || !body) {
    return textResult(`name·title·body와 state(${PACKAGE_STATES.join('/')})가 모두 필요하다.`, true);
  }
  if (body.length > 60000) return textResult('본문이 6만 자를 넘는다. 원문은 링크로 남긴다.', true);
  // 처리 장부(11-13): 이 패키지가 가리키는 레이더 항목 id를 본문 끝 한 줄로 남긴다 — 접음·보류·발제함이면 그 항목이 단독 추천에서 빠진다
  const ids = [...new Set((Array.isArray(args.item_ids) ? args.item_ids : []).map((x) => String(x ?? '').trim().slice(0, 160)).filter(Boolean))].slice(0, 30);
  const linked = ids.length ? `${body.replace(new RegExp(`\\n${LINK_LINE}[^\\n]*$`), '')}\n${LINK_LINE} ${ids.join(', ')}` : body;
  const r = await call(ctx, 'packages.save', { name, title, state, body: linked });
  return textResult(`${r.created ? '새로 저장' : '갱신'}: [${state}] ${name} — ${title}${ids.length ? ` · 연결한 레이더 항목 ${ids.length}건` : ''}`);
}

export async function candidateSubmit(ctx, args) {
  const list = Array.isArray(args.candidates) ? args.candidates.slice(0, 10) : [];
  if (!list.length) return textResult('candidates 배열이 비어 있다.', true);
  const day = kstDate(ctx.now);
  const { rows } = await call(ctx, 'candidates.today', { day });
  let used = rows.filter((r) => r.status === '추천').length;
  const out = [`후보 제출 · ${day} · 오늘 추천 저장 ${used}/${POLICY.dailyLimit}`];
  for (const c of list) {
    const result = await checkVerifiedCandidate(ctx, c);
    if (rows.some((r) => r.title === result.title)) { out.push(`\n- 중복(오늘 이미 제출): ${result.title}`); continue; }
    let status = result.status;
    if (status === '추천' && used >= POLICY.dailyLimit) status = '조사대기(하루 한도 초과)';
    if (status === '추천') used++;
    const saved = await call(ctx, 'candidates.add', { day, title: result.title, status, score: result.score,
      payload: JSON.stringify(c).slice(0, 60000) });
    out.push(`\n- [${status}] #${saved.id} ${result.title} (점수 ${result.score})`);
    if (status !== '추천') out.push('  ' + formatCheck(result).split('\n').slice(2).join('\n  '));
  }
  out.push('\n※ 저장·점수는 정리용. 단독 판정과 발제 여부는 기자가 정한다.');
  return textResult(out.join('\n'));
}

// index: id → { watch, kind, tier, flag, title } from radar_today's view (review.mjs), so the weekly review can group.
export async function candidateFeedback(ctx, args, index = null) {
  const verdict = FEEDBACK_VERDICTS.includes(args.verdict) ? args.verdict : null;
  // one id, or several at once (e.g. marking today's radar_today items as 봤음)
  const ids = [...new Set([args.item_id, ...(Array.isArray(args.item_ids) ? args.item_ids : [])]
    .map((x) => String(x ?? '').trim().slice(0, 160)).filter(Boolean))].slice(0, 60);
  const reason = String(args.reason ?? '').trim().slice(0, 1000) || (verdict === '봤음' ? '확인함(판단 전)' : '');
  if (!verdict || !ids.length || !reason) return textResult(`item_id(또는 item_ids)·reason과 verdict(${FEEDBACK_VERDICTS.join('/')})가 필요하다. 봤음은 reason 생략 가능.`, true);
  for (const item of ids) await call(ctx, 'feedback.add', { item_id: item, verdict, reason, meta: index?.get(item) ?? null });
  const label = (id) => { const m = index?.get(id); return m ? ` (${m.watch}${m.kind ? ` · ${m.kind}` : ''} · ${m.tier})` : ''; };
  return textResult(ids.length === 1 ? `기록: [${verdict}] ${ids[0]}${label(ids[0])} — ${reason}`
    : `기록: [${verdict}] ${ids.length}건 — ${reason}\n${ids.map((id) => id + label(id)).join('\n')}`);
}
