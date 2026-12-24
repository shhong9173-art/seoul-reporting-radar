import { CP949_TABLE_B64 } from './cp949_table.mjs';
// Shared helpers for the radar MCP connector. No secrets are ever echoed.
export const KST_OFFSET_MS = 9 * 3600 * 1000;
export const MAX_TEXT = 20000;
export const DEFAULT_DATA_BASE =
  'https://raw.githubusercontent.com/shhong9173-art/seoul-reporting-radar/main/';

// Reporter-confirmed direct beats (2026-10-26, 41 companies; 2026-11-01 석유화학 3·정유 3 추가 → 47).
export const BEAT_TEAMS = {
  '자동차': ['현대차', '기아', '현대모비스', '현대위아', 'HL만도', '한국GM', 'KG모빌리티', '르노코리아',
    '메르세데스벤츠코리아', 'BMW코리아', '폭스바겐코리아', '아우디코리아', '혼다코리아', '한국타이어',
    '넥센타이어', '금호타이어'],
  '철강·비철': ['포스코홀딩스', '포스코', '현대제철', 'KG스틸', '세아홀딩스', '세아제강', '동국제강', '동국씨엠',
    '고려아연', '영풍'],
  '전력·에너지': ['HD현대일렉트릭', 'LS일렉트릭', '대한전선', 'LS전선', 'LS MnM', 'LS지주', '두산에너빌리티',
    'GS', 'GS칼텍스', 'S-OIL', 'SK이노베이션', 'HD현대오일뱅크'],
  '화학·소재': ['한화솔루션', 'OCI', 'OCI홀딩스', '태광', '동성케미칼', 'DL케미칼', 'LG화학', '롯데케미칼', '금호석유화학',
    // 12-20 기자 명시: 솔루스첨단소재(옛 두산솔루스 — 전지박·OLED 소재) 출입처
    '솔루스첨단소재'],
};
export const DIRECT_BEATS = new Set(Object.values(BEAT_TEAMS).flat());
export const TEAM_ORDER = ['자동차', '철강·비철', '전력·에너지', '화학·소재', '해외', '조달', '특허', '그 외'];
const TEAM_ALIASES = {
  auto: '자동차', car: '자동차', '자동차': '자동차', '완성차': '자동차', '부품': '자동차', '타이어': '자동차',
  steel: '철강·비철', '철강': '철강·비철', '비철': '철강·비철', '철강·비철': '철강·비철',
  power: '전력·에너지', energy: '전력·에너지', '전력': '전력·에너지', '전선': '전력·에너지', '에너지': '전력·에너지',
  '전력·에너지': '전력·에너지', chem: '화학·소재', '화학': '화학·소재', '소재': '화학·소재', '화학·소재': '화학·소재',
  overseas: '해외', '해외': '해외', g2b: '조달', '조달': '조달', '나라장터': '조달', patent: '특허', '특허': '특허',
  other: '그 외', '그외': '그 외', '그 외': '그 외',
};
// Exact registry spellings (DART legal names, English) → beat name.
export const REGISTRY_NAMES = {
  '현대자동차': '현대차', '기아자동차': '기아', '한국타이어앤테크놀로지': '한국타이어', '엘에스일렉트릭': 'LS일렉트릭',
  'LS ELECTRIC': 'LS일렉트릭', '엘에스전선': 'LS전선', '엘에스엠앤엠': 'LS MnM', 'LS M&M': 'LS MnM',
  '케이지스틸': 'KG스틸', '케이지모빌리티': 'KG모빌리티', '한국지엠': '한국GM', '오씨아이': 'OCI',
  '에이치디현대일렉트릭': 'HD현대일렉트릭', '디엘케미칼': 'DL케미칼', 'LS': 'LS지주', '엘에스': 'LS지주',
  '에이치엘만도': 'HL만도', '만도': 'HL만도', '메르세데스-벤츠 코리아': '메르세데스벤츠코리아',
  '엘지화학': 'LG화학', 'S-Oil': 'S-OIL', '에쓰오일': 'S-OIL', '에쓰-오일': 'S-OIL', '에스케이이노베이션': 'SK이노베이션',
  '에이치디현대오일뱅크': 'HD현대오일뱅크', '현대오일뱅크': 'HD현대오일뱅크',
  // DART 회사명(11-23: POSCO홀딩스 풍문해명이 출입처 포스코홀딩스로 안 읽혔다)
  'POSCO홀딩스': '포스코홀딩스',
};

// 주격 조사 이/가 — 마지막 글자가 한글이면 받침으로, 아니면 '이(가)'(dart_counterparty_watch.subject_josa와 같은 규칙)
export function subjectJosa(word) {
  const w = String(word ?? '');
  const c = w.charCodeAt(w.length - 1);
  if (!(c >= 0xac00 && c <= 0xd7a3)) return `${w}이(가)`;
  return `${w}${(c - 0xac00) % 28 ? '이' : '가'}`;
}

export function beatName(raw) {
  const name = String(raw ?? '').trim();
  const mapped = REGISTRY_NAMES[name] ?? name;
  return DIRECT_BEATS.has(mapped) ? mapped : null;
}

export function teamsFromParam(value) {
  const out = new Set();
  for (const part of String(value ?? '').split(',')) {
    const key = part.trim().toLowerCase();
    if (!key) continue;
    const team = TEAM_ALIASES[key] ?? TEAM_ALIASES[part.trim()];
    if (team) out.add(team);
  }
  return out;
}

// 원보고서(Part 573) 공급사 이름 칸은 40자에서 잘린다(11-29 GV80 26V766000 'Samjin Jeonggong (Upper Arm & Knuckle ti') —
// 화면 이름에서는 닫히지 않은 괄호 조각을 뺀다(원보고서 원문 줄·검색은 그대로)
export function partyLabel(name) {
  const s = String(name ?? '').trim();
  if ((s.match(/\(/g) ?? []).length <= (s.match(/\)/g) ?? []).length) return s;
  return s.slice(0, s.lastIndexOf('(')).trim() || s;
}
// 원보고서 공급사 칸을 읽을 때 다음 칸 머리('Tier of Supplier: Tier 1 Supplier Type: O…')가 나라 칸에 딸려 왔다(11-29 GV80 26V766000
// 'Korea, Republic Of Tier of Supplier: Tier 1 Supplier Type: O') — 수집 쪽 군더더기라 화면에서는 뺀다(이름·나라는 그대로)
export function supplierBoxText(box) {
  return String(box ?? '').replace(/\s+Tier of Supplier:[^()]*?(?=\)|$)/g, '')
    // 나라 칸이 빈 보고서는 다음 칸 머리가 나라 자리에 들어갔다(12-12 26V791 'Mercedes-Benz AG (Involved Components Component Name 1: …)',
    // 26V765 'Takata (no longer exists) (Part 573 Safety Recall Report 26V765)') — 이미 저장된 칸도 화면에서 뺀다
    .replace(/\s*\((?:Involved Components|Part 573 Safety Recall Report|U\.S\. Department|The information contained)[^()]*\)/g, '')
    // 12-22 화면(26V821 MINI): 비어 있는 앞 공급사 칸의 머리가 이름 앞에 붙었다('Address: Country: Tier of Supplier: Supplier Type: Name: Visteon …')
    .split(' / ').map((b) => b.replace(/^(?:(?:Address|Country|Tier of Supplier|Supplier Type|Name):\s*)+/, '')).filter(Boolean).join(' / ');
}
export function kstNow(now = new Date()) {
  return new Date(now.getTime() + KST_OFFSET_MS);
}
// 한국 날짜(YYYY-MM-DD) — '+09:00'이든 'Z'든 같은 한국 날짜. 못 읽으면 빈 글자(12-02: 국민연금 '처음 본 날'이 UTC 앞 10자라 09시 전 것이 하루 앞으로 찍혔다)
export const kstSeenDay = (iso) => { const t = Date.parse(String(iso ?? '')); return Number.isFinite(t) ? new Date(t + 9 * 3600000).toISOString().slice(0, 10) : ''; };
export function kstDate(now = new Date(), minusDays = 0) {
  return new Date(kstNow(now).getTime() - minusDays * 86400000).toISOString().slice(0, 10);
}
export function kstStamp(now = new Date()) {
  return kstNow(now).toISOString().slice(0, 16).replace('T', ' ') + ' KST';
}
export function ymd(date) {
  return String(date).replaceAll('-', '');
}

export function clampInt(value, lo, hi, fallback) {
  const n = Number.parseInt(value, 10);
  if (!Number.isFinite(n)) return fallback;
  return Math.min(hi, Math.max(lo, n));
}

// 잘림 안내의 좁히기 인자는 기본값이다 — mcp.mjs(argHints)가 도구마다 실제 인자 이름으로 바꾼다(12-12: kr_official엔 q·team이 없다).
export const TRUNC_NARROW = 'q=·limit=·team=으로 좁혀 다시 조회';
export function textResult(text, isError = false) {
  const body = text.length > MAX_TEXT
    ? text.slice(0, MAX_TEXT) + `\n…(응답 예산 2만 자 초과로 잘림. ${TRUNC_NARROW})`
    : text;
  return { content: [{ type: 'text', text: body }], ...(isError ? { isError: true } : {}) };
}

// 낱말이 나온 곳과 앞뒤 160자 대목. 200자 안에 다시 나오면 한 대목으로 묶는다(곳 수는 그대로 센다).
// dart_find_text 나눠 읽기(live_tools.mjs)와 저장소의 장별 본문 검색(store.mjs)이 같은 규칙을 쓴다.
export function wordHits(text, word, max = 20) {
  const t = String(text ?? '');
  const at = [];
  let total = 0;
  let i = word ? t.indexOf(word) : -1;
  while (i >= 0) { total += 1; if (!at.length || i - at[at.length - 1] > 200) at.push(i); i = t.indexOf(word, i + word.length); }
  return { total, excerpts: at.slice(0, max).map((x) => t.slice(Math.max(0, x - 160), x + word.length + 160)) };
}

export async function sha256Hex(text) {
  const data = typeof text === 'string' ? new TextEncoder().encode(text) : text;
  const digest = await crypto.subtle.digest('SHA-256', data);
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, '0')).join('');
}

export async function safeEqual(a, b) {
  if (typeof a !== 'string' || typeof b !== 'string' || !a || !b) return false;
  const [x, y] = await Promise.all([sha256Hex(a), sha256Hex(b)]);
  let diff = 0;
  for (let i = 0; i < x.length; i++) diff |= x.charCodeAt(i) ^ y.charCodeAt(i);
  return diff === 0;
}

const ENTITIES = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", nbsp: ' ', middot: '·', hellip: '…',
  lsquo: '‘', rsquo: '’', ldquo: '“', rdquo: '”', ndash: '–', mdash: '—',
  // 12-12 운영: 산업부 수출입동향 원문의 순위·가격 추이가 '1,216 &rarr; 1,213'으로 남았다 — 보도자료에 흔한 화살표·기호
  rarr: '→', larr: '←', uarr: '↑', darr: '↓', harr: '↔', times: '×', divide: '÷', plusmn: '±', deg: '°', bull: '•',
  laquo: '«', raquo: '»', permil: '‰', sup2: '²', sup3: '³', le: '≤', ge: '≥', sim: '∼', trade: '™', reg: '®', copy: '©',
  ensp: ' ', emsp: ' ', thinsp: ' ' };
export function decodeEntities(text) {
  return String(text ?? '').replace(/&(#x[0-9a-f]+|#\d+|[a-z]+);/gi, (m, code) => {
    if (code[0] === '#') {
      const n = code[1].toLowerCase() === 'x' ? Number.parseInt(code.slice(2), 16) : Number.parseInt(code.slice(1), 10);
      return Number.isFinite(n) && n > 0 && n < 0x110000 ? String.fromCodePoint(n) : m;
    }
    return ENTITIES[code.toLowerCase()] ?? m;
  });
}

export function htmlToText(html) {
  return decodeEntities(String(html ?? '')
    .replace(/<!--[\s\S]*?-->/g, ' ')
    .replace(/<(script|style|noscript|svg)[\s\S]*?<\/\1>/gi, ' ')
    .replace(/<\s*(br|\/p|\/div|\/tr|\/li|\/h\d|\/table|\/title)\b[^>]*>/gi, '\n')
    .replace(/<\/t[dh]>/gi, ' | ')
    .replace(/<[^>]+>/g, ' '))
    .replace(/[ \t ]+/g, ' ')
    .replace(/ *\n[ \n]*/g, '\n')
    .trim();
}

let cp949Table = null;
function cp949() {
  if (!cp949Table) {
    const bin = atob(CP949_TABLE_B64);
    cp949Table = new Uint16Array(bin.length / 2);
    for (let i = 0; i < cp949Table.length; i++) cp949Table[i] = bin.charCodeAt(2 * i) | (bin.charCodeAt(2 * i + 1) << 8);
  }
  return cp949Table;
}

// Workers documents only a UTF-8 TextDecoder; DART and many go.kr pages are MS949.
export function decodeCp949(bytes) {
  const table = cp949();
  const out = [];
  let chunk = '';
  for (let i = 0; i < bytes.length; i++) {
    const b = bytes[i];
    if (b < 0x80) { chunk += String.fromCharCode(b); }
    else if (b >= 0x81 && b <= 0xfe && i + 1 < bytes.length && bytes[i + 1] >= 0x41 && bytes[i + 1] <= 0xfe) {
      chunk += String.fromCharCode(table[(b - 0x81) * 190 + (bytes[i + 1] - 0x41)]);
      i++;
    } else { chunk += '\ufffd'; }
    if (chunk.length > 8192) { out.push(chunk); chunk = ''; }
  }
  out.push(chunk);
  return out.join('');
}

const KOREAN_LEGACY = new Set(['euc-kr', 'cp949', 'ms949', 'windows-949', 'x-windows-949', 'ks_c_5601-1987', 'ksc5601', 'ks_c_5601', 'uhc']);

export function decodeBytes(bytes, contentType = '') {
  let charset = (/charset=([\w-]+)/i.exec(contentType) || [])[1];
  if (!charset) {
    const head = String.fromCharCode(...bytes.slice(0, 4096));
    charset = (/<meta[^>]+charset=["']?([\w-]+)/i.exec(head) || /encoding=["']([\w-]+)["']/i.exec(head) || [])[1];
  }
  const label = (charset || 'utf-8').toLowerCase();
  if (KOREAN_LEGACY.has(label)) {
    // 11-30: 'euc-kr'이라 적고 실제로는 UTF-8인 문서가 있다(OpenDART 거래소 공시 원문 — #1280). 한글 EUC-KR 바이트(B0~C8 + A1~FE)는
    // UTF-8로는 거의 늘 깨지므로, 0x80 넘는 바이트가 있고 UTF-8로 깨짐 없이 풀리면 UTF-8로 본다
    if (bytes.some((b) => b >= 0x80)) {
      try { return { text: new TextDecoder('utf-8', { fatal: true }).decode(bytes), charset: `utf-8 (${label}로 적혔으나 실제 UTF-8)` }; } catch { /* 진짜 EUC-KR */ }
    }
    return { text: decodeCp949(bytes), charset: `${label} (CP949 표)` };
  }
  try {
    return { text: new TextDecoder(label).decode(bytes), charset: label };
  } catch {
    return { text: new TextDecoder('utf-8').decode(bytes), charset: `utf-8 (요청 문자셋 ${label} 미지원)` };
  }
}

export async function readCapped(response, maxBytes) {
  const reader = response.body?.getReader();
  if (!reader) return new Uint8Array(await response.arrayBuffer()).slice(0, maxBytes);
  const chunks = [];
  let total = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    total += value.byteLength;
    if (total > maxBytes) {
      await reader.cancel();
      throw new Error(`응답이 ${Math.round(maxBytes / 1e6)}MB를 넘어 중단`);
    }
    chunks.push(value);
  }
  const out = new Uint8Array(total);
  let offset = 0;
  for (const c of chunks) { out.set(c, offset); offset += c.byteLength; }
  return out;
}

// 12-23 보안 점검: 누구나 부를 수 있는 길(/mcp 공개 연결·/auth/login)의 요청 본문을 상한까지만 읽는다 — 넘으면(또는 읽다 끊기면) null.
// Content-Length가 상한보다 크면 아예 읽지 않는다. request.json()·text()는 본문을 끝까지 메모리에 올린다(Workers 요청 본문 상한 100MB)
export async function readTextCapped(request, maxBytes) {
  const len = Number(request.headers.get('Content-Length') ?? NaN);
  if (Number.isFinite(len) && len > maxBytes) return null;
  try { return new TextDecoder().decode(await readCapped(request, maxBytes)); } catch { return null; }
}

export async function fetchJson(ctx, path) {
  const base = ctx.env?.RADAR_DATA_BASE || DEFAULT_DATA_BASE;
  const response = await ctx.fetch(base + path, { cf: { cacheTtl: 120, cacheEverything: true } });
  if (!response.ok) throw new Error(`${path} HTTP ${response.status}`);
  return response.json();
}

// 12-07 운영: radar_today company=LS에 외신 「Hyundai's Ulsan EV plant…」가 걸렸다('Ulsan' 속 ls). 영문·숫자만인 짧은 낱말(LS·GS·SK·KG·OCI)은
// 앞에 영문·숫자가, 뒤에 영문이 붙지 않을 때만 맞는다 — LS일렉트릭·LS ELECTRIC·(주)LS는 맞고 Ulsan·pulse·100kg은 아니다. 다른 낱말은 그대로 포함 여부
const SHORT_LATIN = /^[a-z0-9]{1,4}$/i;
export function hasQuery(text, q) {
  const t = String(text ?? '').toLowerCase();
  const w = String(q ?? '').toLowerCase();
  if (!SHORT_LATIN.test(w)) return t.includes(w);
  return new RegExp(`(?<![a-z0-9])${w}(?![a-z])`).test(t);
}

export function matchesQuery(q, ...fields) {
  const terms = String(q ?? '').toLowerCase().split(/\s+/).filter(Boolean);
  if (!terms.length) return true;
  const hay = fields.flat().map((f) => String(f ?? '').toLowerCase()).join(' ');
  return terms.every((t) => hasQuery(hay, t));
}

// 공장등록 주생산품처럼 같은 항목이 되풀이된 목록('액슬 등 구동부품, 액슬 등 구동부품, …')을 한 번씩만(순서·글자 유지).
export function uniqueList(text) {
  const seen = new Set();
  const out = [];
  for (const part of String(text ?? '').split(/\s*[,，、]\s*/)) {
    const key = part.replace(/\s+/g, '').replace(/등$/, '').toLowerCase();
    // 12-13: 공장등록 주생산품 첫 칸이 빈 자리 표시 '-'인 공장('-, 다이아후렘, 감압밸브.유량계')
    if (!part.trim() || /^[-–—·.]+$/.test(part.trim()) || seen.has(key)) continue;
    seen.add(key);
    out.push(part.trim());
  }
  return out.join(', ');
}

// 나라장터 계약(12-24): 계약일 칸이 등록일보다 뒤인 줄 — 12-24 운영: 두산에너빌리티 「동계 신촌지구 마을하수도 설치공사(4차)」 계약일 2027-12-10,
// 기아 「2027년 공무용차량 시민 공유서비스 임차 용역」 계약일 2027-01-01이 '계약일·등록일 최근 5일' 목록에 날짜 그대로 떴다(앞날이라 최근 필터를 늘 통과).
// 차수·임차 시작일을 적었거나 입력 오류일 수 있다 — 날짜를 바꾸지 않고 그 사정을 적는다. 날짜를 못 읽거나 하루 안이면 ''
export function g2bAheadNote(x) {
  const a = Date.parse(String(x?.date ?? '').slice(0, 10)), b = Date.parse(String(x?.registered ?? '').slice(0, 10));
  if (!Number.isFinite(a) || !Number.isFinite(b) || a - b <= 86400000) return '';
  return ` · 계약일 칸(${String(x.date).slice(0, 10)})이 등록일(${String(x.registered).slice(0, 10)})보다 뒤 — 차수·임차 시작일을 적었거나 입력 오류일 수 있음(나라장터 원문 확인)`;
}
