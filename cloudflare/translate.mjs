// 외신 제목 번역·본문 요약(POST /ingest/translate, Bearer MCP 토큰, kind 'title'|'summary') — Cloudflare Workers AI(무료 일일 한도 안).
// 11-01 운영: 외신 수집기(global_collector.py)의 주 번역기(구글 비공식 주소)가 Actions에서 막혀 거의 전부 보조 번역기(MyMemory)로
// 넘어갔고 품질이 낮았다('jailbreaking FSD' → '탈옥 금감원'). 언어 모델로 신문 제목체 한국어로 옮기고, 안 되면 번역 전용 모델(m2m100).
// 모델 이름은 Workers AI 목록에 따라 없을 수 있어 차례로 시도하고, 처음 성공한 모델을 이 실행 환경에서 기억한다.
import { safeEqual } from './common.mjs';
import { storeOp } from './store.mjs';

export const LLM_MODELS = ['@cf/meta/llama-4-scout-17b-16e-instruct', '@cf/google/gemma-3-12b-it', '@cf/meta/llama-3.3-70b-instruct-fp8-fast', '@cf/meta/llama-3.1-8b-instruct'];
export const MT_MODEL = '@cf/meta/m2m100-1.2b';
const MAX_TEXTS = 20;
const MAX_CHARS = 1200;
let goodModel = null;

const SYSTEM = '너는 한국 경제신문의 외신 담당 번역 기자다. 영어 기사 제목을 한국 신문 제목체의 자연스러운 한국어 한 줄로 옮긴다. '
  + '회사·제품 이름은 한국 언론이 쓰는 표기로(Hyundai Motor→현대차, Kia→기아, Hyundai Mobis→현대모비스, POSCO→포스코, Hyundai Steel→현대제철, '
  + 'Korea Zinc→고려아연, LS Electric→LS일렉트릭, HD Hyundai Electric→HD현대일렉트릭, Hyosung Heavy Industries→효성중공업, LS Cable→LS전선, '
  + 'Hanwha Qcells→한화큐셀, Hankook Tire→한국타이어, LG Chem→LG화학, Lotte Chemical→롯데케미칼, Kumho Petrochemical→금호석유화학, '
  + 'S-Oil→에쓰오일, SK Innovation→SK이노베이션, HD Hyundai Oilbank→HD현대오일뱅크, Tesla→테슬라, BYD→BYD, '
  // 12-06 운영: WBRZ·Steel Market Update 「…megadock for Hyundai-Posco steel plant」가 '현대차-포스코 제철소'로 옮겨졌다 — 루이지애나 합작 제철소는 현대제철
  + 'Hyundai-POSCO·Hyundai-Posco Louisiana Steel→현대제철·포스코 루이지애나 합작 제철소, Hyundai steel mill→현대제철 제철소, '
  + 'Hyundai Metaplant·HMGMA→현대차 메타플랜트, Crucible Metals→크루서블 메탈스(고려아연 미국 법인)), 숫자·단위·고유명사는 그대로 둔다. 뜻을 더하거나 빼지 않는다. '
  + '금액은 원문 통화 그대로 옮긴다($3 billion→30억달러, $450 million→4억5천만달러, €2 billion→20억유로) — 원화로 환산하지 않는다. '
  + '끝에 붙은 매체 이름(" - Reuters" 등)은 옮기지 않는다. 제목에 없는 사실(상표 출원·확정·계약 체결 등)을 지어내지 않는다 — '
  + "hints at·plans·considers·may·reportedly 같은 불확실한 표현은 '시사'·'검토'·'계획'·'~할 듯'·'~한 것으로 알려져'처럼 그대로 살린다. "
  // 12-01 운영: InsideEVs 「Hyundai Revealed A Battery-Swapping EV, But You Can't Have It」(미국 독자 기준 — 중국 전용)이
  // '현대차, 배터리 교체형 전기차 공개했지만 국내 출시 계획 없어'로 옮겨졌다 — 한국 신문의 '국내'는 한국이다
  + "'you·we·here·domestic·home market'처럼 외신 독자 기준의 말을 '국내'로 옮기지 않는다('국내'는 한국을 뜻한다) — 제목에 나라가 없으면 나라를 붙이지 않는다. "
  + '번역문 한 줄만 출력한다(설명·따옴표·접두어 없이).';

// 요약(kind:'summary'): 매체 RSS 본문 발췌로 한국어 2~3문장. 발췌에 없는 사실은 쓰지 않는다.
const SUMMARY_SYSTEM = '너는 한국 경제신문의 외신 담당 기자다. 아래 영어 기사(제목과 본문 발췌)를 한국어 2~3문장으로 요약한다. '
  + '발췌에 있는 사실만 쓰고 추측·평가·배경 지식·전망을 더하지 않는다. 숫자·단위·날짜는 정확히, 회사·제품 이름은 한국 언론 표기로'
  + '(Hyundai Motor→현대차, Kia→기아, LG Energy Solution→LG에너지솔루션, Samsung SDI→삼성SDI, SK On→SK온, POSCO→포스코, Korea Zinc→고려아연, '
  + 'Hanwha Qcells→한화큐셀, LS Electric→LS일렉트릭, HD Hyundai Electric→HD현대일렉트릭, LG Chem→LG화학, Lotte Chemical→롯데케미칼, '
  + 'Kumho Petrochemical→금호석유화학, S-Oil→에쓰오일, SK Innovation→SK이노베이션, HD Hyundai Oilbank→HD현대오일뱅크, Tesla→테슬라, '
  + 'Hyundai-POSCO·Hyundai-Posco Louisiana Steel→현대제철·포스코 루이지애나 합작 제철소, Hyundai steel mill→현대제철 제철소, '
  + 'Hyundai Metaplant·HMGMA→현대차 메타플랜트, Crucible Metals→크루서블 메탈스(고려아연 미국 법인)). '
  + '금액은 원문 통화 그대로 쓴다($3 billion→30억달러, €2 billion→20억유로) — 원화로 환산하지 않는다(11-10 운영: $3 billion이 3조원으로 바뀌었다). '
  + "'may·plans·reportedly·could' 같은 불확실한 표현은 '~할 수 있다·계획·~한 것으로 알려졌다'로 살린다. 요약문만 출력한다(제목·머리말·목록 기호 없이).";
const SUMMARY_MAX_CHARS = 2600;

// 금액 미리 바꾸기(11-21): 모델이 단위를 틀린다 — 11-20 Tyrepress 'Kumho Tire seeks KRW 10 billion subsidy'가 '1조원 보조금'(실제 100억원),
// 11-10 '$3 billion'이 '3조원'. 모델에 보내기 전에 통화가 붙은 금액을 코드가 한국어 단위(조·억·만 + 원·달러·유로…)로 바꿔 넣어
// 모델은 옮겨 적기만 하게 한다. 통화 표시가 없는 숫자('10 billion parameters')는 건드리지 않는다. 원화 환산은 하지 않는다.
const CUR_PRE = { 'US$': '달러', $: '달러', '€': '유로', '£': '파운드', '¥': '엔', KRW: '원', '₩': '원', EUR: '유로', USD: '달러', GBP: '파운드', JPY: '엔', RMB: '위안', CNY: '위안' };
const CUR_POST = { won: '원', dollar: '달러', dollars: '달러', euro: '유로', euros: '유로', yen: '엔', pound: '파운드', pounds: '파운드', yuan: '위안' };
const MULT = { trillion: 1e12, trn: 1e12, tn: 1e12, billion: 1e9, bn: 1e9, b: 1e9, million: 1e6, mn: 1e6, mln: 1e6, m: 1e6 };
const MONEY = /(US\$|\$|€|£|¥|₩|\b(?:KRW|EUR|USD|GBP|JPY|RMB|CNY))\s?(\d[\d,]*(?:\.\d+)?)\s?(trillion|billion|million|trn|tn|bn|mln|mn|b|m)\b(?:\s(won|dollars?|euros?|yen|pounds?|yuan)\b)?|(\d[\d,]*(?:\.\d+)?)\s?(trillion|billion|million|trn|tn|bn|mln|mn)\s(won|dollars?|euros?|yen|pounds?|yuan)\b/gi;

export function koAmount(v) {
  const jo = Math.floor(v / 1e12);
  const eok = Math.floor((v % 1e12) / 1e8);
  const man = Math.round((v % 1e8) / 1e4);
  const parts = [jo ? `${jo}조` : '', eok ? `${eok}억` : '', man ? `${man}만` : ''].filter(Boolean);
  return parts.length ? parts.join('') : String(Math.round(v));
}

export function prescaleMoney(text) {
  return String(text ?? '').replace(MONEY, (all, pre, n1, m1, post1, n2, m2, post2) => {
    const num = Number(String(n1 ?? n2).replace(/,/g, ''));
    const mult = MULT[String(m1 ?? m2).toLowerCase()];
    const unit = pre ? CUR_PRE[pre.toUpperCase()] ?? CUR_PRE[pre] : CUR_POST[String(post2).toLowerCase()];
    if (!Number.isFinite(num) || !mult || !unit) return all;
    return `${koAmount(num * mult)}${unit}`;
  });
}

export function cleanSummary(text) {
  const lines = String(text ?? '').split('\n').map((l) => l.replace(/^\s*(?:[-•*·]|\d+[.)])\s*/, '').replace(/^(요약|한국어 요약)\s*[:：]\s*/, '').trim()).filter(Boolean);
  const t = lines.join(' ').replace(/\s+/g, ' ').trim();
  return /[가-힣]/.test(t) && t.length >= 20 && t.length <= 700 ? t : '';
}

export function cleanOutput(text) {
  let t = String(text ?? '').trim().split('\n').find((l) => l.trim()) ?? '';
  t = t.replace(/^(번역|한국어|제목)\s*[:：]\s*/, '').replace(/^["'“”‘’「」]+|["'“”‘’「」]+$/g, '').trim();
  t = t.replace(/\s+-\s*$/, '').trim();   // 끝에 남은 ' -'(매체 이름을 빼다 남은 것)
  return /[가-힣]/.test(t) && t.length <= 400 ? t : '';
}

// 12-18: 12-17 밤부터 외신 제목 번역이 모두 보조 번역기로 넘어갔는데(워커 번역 0건) 이유를 알 수 없었다 — 모델마다 실패 이유(오류 글 앞부분·
// 응답 꼴)를 모아 실패 결과에 'reason'으로 돌려준다(키·토큰 없음). 응답 꼴은 예전 { response }와 OpenAI 꼴 { choices[0].message.content } 둘 다 읽는다
const modelName = (m) => String(m).split('/').pop();
const errText = (e) => String(e?.message ?? e ?? '').replace(/\s+/g, ' ').slice(0, 90);
export const llmText = (r) => (typeof r?.response === 'string' ? r.response
  : typeof r?.result?.response === 'string' ? r.result.response
    : typeof r?.choices?.[0]?.message?.content === 'string' ? r.choices[0].message.content : '');

// 12-18: 이 계정에서 쓸 수 없는 모델(5018 'This account is not allowed to access' · 5035 유료 요금제 전용)은 이 작업자(isolate)가 살아 있는 동안
// 다시 부르지 않는다(gemma-3-12b-it가 글마다 5018). 한도 소진(4006)은 모델 탓이 아니라 여기 넣지 않는다
const NO_ACCESS = /\b50(18|35)\b|not allowed to access|requires? (the )?workers paid/i;
const noAccess = new Set();

async function viaLlm(env, text, kind = 'title', errs = []) {
  const order = (goodModel ? [goodModel, ...LLM_MODELS.filter((m) => m !== goodModel)] : LLM_MODELS).filter((m) => !noAccess.has(m));
  const summary = kind === 'summary';
  for (const model of order) {
    try {
      const r = await env.AI.run(model, { messages: [{ role: 'system', content: summary ? SUMMARY_SYSTEM : SYSTEM }, { role: 'user', content: text }],
        max_tokens: summary ? 360 : 160, temperature: 0.1 });
      const raw = llmText(r);
      const ko = summary ? cleanSummary(raw) : cleanOutput(raw);
      if (ko) { goodModel = model; return { ko, status: summary ? 'summarized_ai' : 'translated_ai', model }; }
      errs.push(`${modelName(model)}: ${raw ? '쓸 한국어 없음' : `응답 꼴 ${Object.keys(r ?? {}).slice(0, 5).join(',') || '빈 값'}`}`);
    } catch (e) {   // 없는 모델·한도 초과 — 다음 모델
      errs.push(`${modelName(model)}: ${errText(e)}`);
      if (NO_ACCESS.test(errText(e))) noAccess.add(model);
    }
  }
  return null;
}

// 12-18: 제목 묶음 번역 — Workers AI 무료 일일 한도(10,000 neurons)가 12-17 밤·12-18 낮에 거듭 바닥났다. 제목 하나마다 긴 지시문(SYSTEM)을
// 다시 보내 한도를 썼다 — 제목 여럿(최대 BATCH_MAX)을 번호를 붙여 한 번에 옮긴다(지시문 한 번). 번호가 겹치거나 범위 밖이면 묶음 전체를
// 믿지 않고, 원문의 두 자리 넘는 숫자가 번역에 없는 줄은 받지 않는다(번호가 밀려 다른 제목 번역이 붙는 것 막기) — 못 받은 줄은 하나씩 다시
export const BATCH_MAX = 8;
const BATCH_NOTE = ' 여러 제목이 번호와 함께 주어진다. 제목마다 같은 번호를 붙여 한 줄에 하나씩, 입력과 같은 수만큼 옮긴다(예: "1. 번역"). '
  + '번호와 번역 말고 다른 말은 쓰지 않는다.';

export function parseBatch(raw, n) {
  const out = new Array(n).fill('');
  const seen = new Set();
  for (const line of String(raw ?? '').split(/\r?\n/)) {
    const m = /^\s*(\d{1,2})\s*[.)\]:：]\s*(.+?)\s*$/.exec(line);
    if (!m) continue;
    const i = Number(m[1]) - 1;
    if (i < 0 || i >= n || seen.has(i)) return null;
    seen.add(i);
    out[i] = m[2];
  }
  return out;
}

export function numbersKept(src, ko) {
  const nums = (s) => String(s ?? '').replace(/(\d),(?=\d{3}\b)/g, '$1').match(/\d{2,}/g) ?? [];
  const have = new Set(nums(ko));
  return nums(src).every((d) => have.has(d));
}

// 번역에 남은 로마자 이름(BYD·CATL·LS 등)은 그 원문에도 있어야 한다 — 번호가 밀려 다른 제목의 번역이 붙으면 대개 여기서 걸린다
export function latinKept(src, ko) {
  const s = String(src ?? '').toLowerCase();
  return (String(ko ?? '').match(/[A-Za-z][A-Za-z0-9&-]+/g) ?? []).every((w) => s.includes(w.toLowerCase()));
}

async function viaLlmBatch(env, texts, errs = []) {
  const order = (goodModel ? [goodModel, ...LLM_MODELS.filter((m) => m !== goodModel)] : LLM_MODELS).filter((m) => !noAccess.has(m));
  for (const model of order) {
    try {
      const r = await env.AI.run(model, { messages: [{ role: 'system', content: SYSTEM + BATCH_NOTE },
        { role: 'user', content: texts.map((t, i) => `${i + 1}. ${t}`).join('\n') }], max_tokens: 60 * texts.length + 40, temperature: 0.1 });
      const lines = parseBatch(llmText(r), texts.length);
      if (!lines) { errs.push(`${modelName(model)}: 묶음 번호 꼴 어긋남`); continue; }
      goodModel = model;
      return lines.map((line, i) => {
        const ko = cleanOutput(line);
        return ko && numbersKept(texts[i], ko) && latinKept(texts[i], ko) ? { ko, status: 'translated_ai', model, batch: true } : null;
      });
    } catch (e) {
      errs.push(`${modelName(model)}: ${errText(e)}`);
      if (NO_ACCESS.test(errText(e))) noAccess.add(model);
    }
  }
  return null;
}

async function viaMt(env, text, errs = []) {
  try {
    const r = await env.AI.run(MT_MODEL, { text, source_lang: 'english', target_lang: 'korean' });
    const ko = cleanOutput(r?.translated_text ?? r?.result?.translated_text);
    if (ko) return { ko, status: 'translated_ai_mt', model: MT_MODEL };
    errs.push(`${modelName(MT_MODEL)}: 쓸 한국어 없음`);
  } catch (e) { errs.push(`${modelName(MT_MODEL)}: ${errText(e)}`); }
  return null;
}

export async function translateRoute(request, env) {
  const m = /^Bearer\s+([A-Za-z0-9_-]{16,128})$/.exec(request.headers.get('Authorization') ?? '');
  if (!m || !(await safeEqual(m[1], env?.MCP_ACCESS_TOKEN))) return new Response('Not found', { status: 404 });
  if (request.method !== 'POST') return new Response('Method not allowed', { status: 405, headers: { Allow: 'POST' } });
  if (!env.AI || typeof env.AI.run !== 'function') return Response.json({ error: 'Workers AI 바인딩 없음' }, { status: 503 });
  let body;
  try { body = await request.json(); } catch { return Response.json({ error: 'bad json' }, { status: 400 }); }
  const kind = body?.kind === 'summary' ? 'summary' : 'title';
  const texts = Array.isArray(body?.texts) ? body.texts.slice(0, MAX_TEXTS).map((t) => String(t ?? '').slice(0, kind === 'summary' ? SUMMARY_MAX_CHARS : MAX_CHARS)) : [];
  if (!texts.length) return Response.json({ error: 'texts 없음' }, { status: 400 });
  // 12-18: 같은 글(같은 지시문)은 저장한 번역을 돌려주고 Workers AI를 부르지 않는다. 저장소가 안 되면 그냥 번역한다
  const ctx = { env, now: new Date() };
  const pres = texts.map((t) => prescaleMoney(t));
  const keys = await Promise.all(pres.map((t) => (t.trim() ? trCacheKey(kind, t) : null)));
  let cached = new Map();
  if (env.STORE && keys.some(Boolean)) {
    try { cached = new Map((await storeOp(ctx, 'trcache.get', { keys: keys.filter(Boolean) })).rows.map((r) => [r.key, r])); } catch { cached = new Map(); }
  }
  const results = [];
  const save = [];
  let quotaOut = '';
  // 12-18: 제목 묶음(batch: true) — 저장에 없는 제목을 BATCH_MAX개씩 한 번에. 못 받은 줄은 아래에서 하나씩
  const batched = new Map();
  if (kind === 'title' && body?.batch === true) {
    const miss = texts.map((t, i) => i).filter((i) => texts[i].trim() && !cached.has(keys[i]));
    for (let k = 0; k < miss.length && !quotaOut; k += BATCH_MAX) {
      const part = miss.slice(k, k + BATCH_MAX);
      const errs = [];
      const got = part.length > 1 ? await viaLlmBatch(env, part.map((i) => pres[i]), errs) : null;
      if (!got && errs.some((e) => QUOTA_OUT.test(e))) quotaOut = `한도 소진 — ${errs.join(' | ')}`.slice(0, 300);
      (got ?? []).forEach((res, j) => { if (res) batched.set(part[j], res); });
    }
  }
  for (const [i, text] of texts.entries()) {
    if (!text.trim()) { results.push({ ko: '', status: 'empty' }); continue; }
    const hit = cached.get(keys[i]);
    if (hit) { results.push({ ko: hit.ko, status: hit.status, model: hit.model, cached: true }); continue; }
    const fromBatch = batched.get(i);
    if (fromBatch) { save.push({ key: keys[i], ko: fromBatch.ko, status: fromBatch.status, model: fromBatch.model }); results.push(fromBatch); continue; }
    // 한도 소진(4006)을 한 번 받으면 이 요청의 나머지 글은 부르지 않는다(모델 다섯을 글마다 두드리지 않게)
    if (quotaOut) { results.push({ ko: '', status: 'failed', reason: quotaOut }); continue; }
    // 요약은 언어 모델로만(번역 전용 모델로 긴 본문을 옮기면 요약이 아니라 번역이 된다)
    const errs = [];
    const res = (await viaLlm(env, pres[i], kind, errs)) ?? (kind === 'title' ? await viaMt(env, pres[i], errs) : null)
      ?? { ko: '', status: 'failed', reason: errs.join(' | ').slice(0, 300) };
    if (res.status === 'failed' && errs.some((e) => QUOTA_OUT.test(e))) quotaOut = `한도 소진 — ${res.reason}`.slice(0, 300);
    if (res.ko && res.status !== 'failed') save.push({ key: keys[i], ko: res.ko, status: res.status, model: res.model ?? '' });
    results.push(res);
  }
  if (save.length && env.STORE) {
    try { await storeOp(ctx, 'trcache.put', { rows: save }); } catch { /* 저장 실패 — 번역 결과는 그대로 돌려준다 */ }
  }
  return Response.json({ results }, { headers: { 'Cache-Control': 'no-store' } });
}

// Workers AI 무료 일일 한도 소진(4006 'daily free allocation') — 문서상 00:00 UTC에 다시 차지만 12-18엔 13:25 KST께 풀렸다(시각을 단정하지 않음)
export const QUOTA_OUT = /\b4006\b|daily free allocation/i;

// 번역 저장 열쇠: (종류·지시문·원문)의 SHA-256 앞 32자 — 지시문을 고치면 열쇠가 바뀌어 다시 번역한다
export async function trCacheKey(kind, text) {
  const prompt = kind === 'summary' ? SUMMARY_SYSTEM : SYSTEM;
  const buf = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(`${kind}\n${prompt}\n${text}`));
  return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, '0')).join('').slice(0, 32);
}
