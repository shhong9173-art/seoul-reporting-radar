// 다른 AI 교차 확인(2027-01-03, 기자 "ChatGPT·제미나이를 Claude와 연결하고 싶다 — Claude가 팀장" → 같은 날 "무료로 할 수 있는 방법").
// Claude가 기사 초안이나 확인할 사실을 넘기면 다른 AI에게 '오류 후보'와 '선행 보도 후보'를 받아 온다.
// 다른 AI의 답은 판정이 아니라 후보다 — Claude가 원자료로 다시 확인한 것만 기자에게 알린다(후보를 그대로 전하지 않는다).
//
// 어디로 보내나
// - 무료(기본): 레이더 워커에 이미 붙어 있는 Cloudflare Workers AI(바인딩 AI)의 공개 모델 둘 — OpenAI가 공개한 gpt-oss-120b와
//   구글이 공개한 Gemma 4. 키·결제·새 계정이 필요 없고, Workers AI 무료 하루 한도(10,000뉴런, 외신 번역과 나눠 씀) 안에서 돈다.
//   Cloudflare는 Workers AI에 보낸 글로 모델을 학습시키지 않고 응답 뒤 남기지 않는다고 밝힌다. 웹 검색이 없고 ChatGPT·제미나이 본체보다 약하다.
// - 키를 넣으면(선택): ChatGPT(OpenAI API, 웹 검색·유료)·제미나이(Gemini API). 제미나이 무료 등급 키는 보낸 글을 구글이 제품 개선에 쓴다(약관) —
//   도구는 등급을 알 수 없으니 출고 전 기사를 보낼지는 기자가 정한다.
// - 보도 대조(coverage)는 OpenAI 웹 검색(유료 키)만. 무료로는 news_check(네이버·빙·[단독] 색인)를 쓴다.
//   제미나이 구글 검색 근거(Grounding)는 쓰지 않는다: 추가 약관이 근거 결과를 검색 추천과 함께 원형 그대로 입력한 사용자에게만 보이게 하고,
//   분석·캐시·링크로 긁을 페이지 찾기를 막으며, 보낸 글을 30일 보관한다 — Claude가 결과를 읽고 기사 주소를 여는 이 도구의 쓰임과 맞지 않는다.
//
// 원칙
// - 키는 워커 비밀값 OPENAI_API_KEY·GEMINI_API_KEY(기자가 Cloudflare에 직접 등록). 키 글자는 결과·기록·오류 글 어디에도 싣지 않는다.
// - 키·바인딩 없음=미설정, HTTP 오류·시간 초과·상한·무료 한도 소진·형식 어긋남=미확인. 어느 것도 '문제 0건'으로 적지 않는다.
// - 보낸 글은 저장하지 않는다(해시 앞 12자·글자 수만). 적중률(맞음·헛짚음·이미 잡음)을 세려고 후보의 짧은 인용·설명만 남긴다.
// - OpenAI는 store=false(응답 저장 끔 — 기본값은 저장, 30일 이상).
// - 하루(한국 날짜) 모델 호출 상한 CROSS_CHECK_DAILY_MAX(기본 30). 무료 모델은 오늘(00:00 UTC=09:00 KST부터) cross_check 몫
//   CROSS_CHECK_NEURONS_MAX(기본 3,000뉴런)와, 레이더 전체 사용이 10,000뉴런에서 번역 몫 CROSS_CHECK_NEURONS_RESERVE(기본 3,000)를 뺀 선을
//   넘을 것 같으면 보내지 않는다(12-17·18 외신 번역이 무료 한도를 바닥낸 적 있음). 쓴 양은 외신 번역과 같은 눈금(ai_use, 종류 cross_check)에 더한다.
import { clampInt, kstDate, kstStamp, sha256Hex, textResult } from './common.mjs';
import { storeOp } from './store.mjs';
import { NEURONS_PER_M, NO_ACCESS, QUOTA_OUT, approxTokens, llmText, sumUses } from './translate.mjs';

export const CC_BLOB = 'cross-check-log';
export const CC_MODES = ['status', 'review', 'coverage', 'verdict'];
export const CC_VERDICTS = ['맞음', '헛짚음', '이미 잡음'];
export const CC_PROVIDERS = ['auto', 'free', 'both', 'openai', 'gemini'];
export const CC_DEFAULT_MODELS = { openai: 'gpt-6.2-sol', openaiCoverage: 'gpt-6.1-terra', gemini: 'gemini-3.8-flash' };
// 무료 모델(Workers AI) — 줄의 첫 모델을 쓰고, 이 계정에서 못 쓰는 모델(5018·5035)이면 다음 모델로 한 번 넘어간다
// (12-18 gemma-3-12b-it가 이 계정에서 글마다 5018 — Gemma 4도 막히면 외신 번역이 쓰는 Llama 4 Scout로)
export const CC_FREE = {
  oss: { models: ['@cf/openai/gpt-oss-120b', '@cf/openai/gpt-oss-20b'], env: 'WORKERS_OSS_MODEL', maxTokens: 5000, outGuess: 2500 },
  gemma: { models: ['@cf/google/gemma-4-26b-a4b-it', '@cf/meta/llama-4-scout-17b-16e-instruct'], env: 'WORKERS_GEMMA_MODEL', maxTokens: 4000, outGuess: 1500 },
};
// 100만 토큰당 달러(입력, 출력) — 2027-01-02 공식 가격표(OpenAI 표준 단가, 제미나이 2027-01-01 유료 단가). 추정 비용 표시에만 쓴다.
export const CC_PRICES = { 'gpt-6.2-sol': [2, 10], 'gpt-6.1-terra': [1, 5], 'gpt-6-luna': [0.1, 0.5], 'gemini-3.8-flash': [1.5, 7.5] };
const SEARCH_USD = 0.01;   // OpenAI 웹 검색 1번($10/1천 번). 검색 본문 토큰은 입력 토큰(usage)에 들어 있다
export const CC_DAILY_MAX = 30;
export const CC_NEURONS_MAX = 3000;
export const CC_NEURONS_RESERVE = 3000;
const FREE_DAILY_NEURONS = 10000;   // Workers AI 무료 하루 한도(00:00 UTC에 다시 참)
export const CC_TEXT_MAX = 20000;
const CONTEXT_MAX = 3000;
const LOG_MAX = 300;
const USAGE_KEEP_DAYS = 35;
const TIMEOUT_MS = { openai: 90000, gemini: 60000, free: 70000 };
const MODEL_RE = /^[A-Za-z0-9][A-Za-z0-9._-]{1,63}$/;
const CF_MODEL_RE = /^@cf\/[a-z0-9._-]+\/[A-Za-z0-9._-]{2,80}$/;
const PAID = ['openai', 'gemini'];
const FREE = ['oss', 'gemma'];
const LABEL = { openai: 'ChatGPT', gemini: '제미나이', oss: 'gpt-oss', gemma: 'Gemma' };
const KEY_NAME = { openai: 'OPENAI_API_KEY', gemini: 'GEMINI_API_KEY' };
const PREFIX = { openai: 'O', gemini: 'G', oss: 'OS', gemma: 'GM' };
const KINDS = ['숫자', '날짜', '이름', '최신사실', '모순', '단정', '출처'];
const CONFIDENCE = ['높음', '중간', '낮음'];
const SAME = ['같음', '관련', '다름'];

export const REVIEW_RULES = [
  '너는 한국 경제지 산업부 기사의 사실 검증 보조다. 기사를 고쳐 쓰지 말고, 틀렸을 수 있는 곳만 찾는다.',
  '볼 것: ① 숫자(금액·물량·비율·증감률 계산, 단위, 환산) ② 날짜·기간(앞뒤 날짜 모순, 요일, 시점 표현) ③ 회사·기관·사람 이름과 직함 ④ 최신 사실과 다른 것(이미 발표·시행·변경됐는데 기사가 아니라고 쓴 것, 제도·규정 내용) ⑤ 앞뒤 문장 모순·같은 내용 반복 ⑥ 최대·처음·유일·사상 같은 단정의 근거 ⑦ 출처가 불분명한 단정.',
  '지적하지 말 것: 문체·맞춤법·제목 취향·기사 구성(사실 오류만 본다). 기사에 없는 내용을 지어내지 않는다. 확실하지 않으면 confidence를 낮음으로 적는다. 찾은 게 없으면 flags를 빈 배열로 둔다.',
  '답은 JSON 하나만(다른 글 없이): {"flags":[{"quote":"기사 속 문장 일부를 그대로(40자 안팎)","kind":"숫자|날짜|이름|최신사실|모순|단정|출처","problem":"무엇이 왜 틀렸을 수 있는지","evidence":"확인한 근거 문서·주소(없으면 빈칸)","confidence":"높음|중간|낮음"}],"summary":"한 줄"}',
].join('\n');
const REVIEW_SEARCH = '웹 검색으로 최신 사실을 확인할 수 있다. 근거로 쓴 주소는 evidence에 적는다.';
const REVIEW_NO_SEARCH = '너는 지금 검색할 수 없고, 네 지식은 기준일보다 오래됐을 수 있다. 최신 사실은 단정하지 말고 kind를 최신사실, confidence를 낮음으로 적고 problem 끝에 "(최신 확인 필요)"를 붙인다. 계산·날짜·앞뒤 모순처럼 기사 안에서 확인할 수 있는 것을 먼저 본다.';
export const COVERAGE_RULES = [
  '너는 한국 언론 보도 대조 보조다. 주어진 사실이 이미 보도됐는지 웹 검색으로 찾는다. 한국어 기사를 먼저, 외신도 함께 본다.',
  '기사마다 매체·제목·게시일·주소를 적고, 주어진 사실과 같은 사건인지 판단한다 — 같음(같은 사건·같은 핵심 수치), 관련(같은 회사·주제지만 다른 사건이나 수치), 다름.',
  '찾지 못했으면 found를 빈 배열로 두고 지어내지 않는다. 주소는 실제로 연 기사 주소만 적는다. 검색하지 못한 범위(유료 기사·막힌 사이트 등)는 not_checked에 적는다.',
  '답은 JSON 하나만(다른 글 없이): {"found":[{"outlet":"매체","title":"제목","date":"YYYY-MM-DD","url":"주소","same_event":"같음|관련|다름","why":"한 줄"}],"queries":["실제로 쓴 검색어"],"not_checked":"","summary":"한 줄"}',
].join('\n');

const clip = (v, n) => {
  const s = String(v ?? '').replace(/\s+/g, ' ').trim();
  return s.length > n ? `${s.slice(0, n - 1)}…` : s;
};
const comma = (n) => Number(n || 0).toLocaleString('en-US');
const shortModel = (m) => String(m ?? '').split('/').pop();
const hasKey = (env, p) => typeof env?.[KEY_NAME[p]] === 'string' && env[KEY_NAME[p]].trim().length > 0;
const hasAi = (env) => typeof env?.AI?.run === 'function';
const available = (env, p) => (FREE.includes(p) ? hasAi(env) : hasKey(env, p));
const unsetWhy = (p) => (FREE.includes(p) ? '워커 AI 바인딩 없음' : `워커 비밀값 ${KEY_NAME[p]} 없음`);

export function ccModels(env = {}) {
  const pick = (v, d) => (typeof v === 'string' && MODEL_RE.test(v.trim()) ? v.trim() : d);
  return {
    openai: pick(env.OPENAI_MODEL, CC_DEFAULT_MODELS.openai),
    openaiCoverage: pick(env.OPENAI_COVERAGE_MODEL, CC_DEFAULT_MODELS.openaiCoverage),
    gemini: pick(env.GEMINI_MODEL, CC_DEFAULT_MODELS.gemini),
  };
}
// 무료 모델 줄: 워커 변수로 첫 모델을 바꿀 수 있다(@cf/… 꼴만)
export function freeModels(env = {}, slot) {
  const spec = CC_FREE[slot];
  const v = typeof env?.[spec.env] === 'string' ? env[spec.env].trim() : '';
  return CF_MODEL_RE.test(v) ? [v, ...spec.models.filter((m) => m !== v)] : [...spec.models];
}
export const ccDailyMax = (env = {}) => clampInt(env.CROSS_CHECK_DAILY_MAX, 0, 500, CC_DAILY_MAX);
const neuronsMax = (env = {}) => clampInt(env.CROSS_CHECK_NEURONS_MAX, 0, FREE_DAILY_NEURONS, CC_NEURONS_MAX);
const neuronsReserve = (env = {}) => clampInt(env.CROSS_CHECK_NEURONS_RESERVE, 0, FREE_DAILY_NEURONS, CC_NEURONS_RESERVE);

// 오류 글에 키가 섞여 나오지 않게(OpenAI는 틀린 키를 가려서 돌려주지만 가린 모양도 지운다)
export function scrub(text, env = {}) {
  let t = String(text ?? '');
  for (const k of [env.OPENAI_API_KEY, env.GEMINI_API_KEY]) {
    if (typeof k === 'string' && k.trim().length >= 8) t = t.split(k.trim()).join('[키]');
  }
  return t.replace(/sk-[A-Za-z0-9_*-]{6,}/g, '[키]').replace(/AIza[0-9A-Za-z_-]{10,}/g, '[키]');
}

export function costUsd(model, inTok, outTok, searches = 0) {
  const p = CC_PRICES[model];
  if (!p) return null;
  return ((Number(inTok) || 0) * p[0] + (Number(outTok) || 0) * p[1]) / 1e6 + (Number(searches) || 0) * SEARCH_USD;
}
export function neuronsOf(model, inTok, outTok) {
  const rate = NEURONS_PER_M[shortModel(model)];
  return rate ? ((Number(inTok) || 0) * rate[0] + (Number(outTok) || 0) * rate[1]) / 1e6 : null;
}
const usdText = (v) => (v === null || v === undefined ? '비용 추정 안 함(가격표에 없는 모델)' : `약 $${v < 0.01 ? v.toFixed(4) : v.toFixed(3)}`);
const neuronText = (v) => (v === null || v === undefined ? '무료(뉴런 요율 모름)' : `무료 · 약 ${comma(Math.round(v))}뉴런`);

// 모델이 코드 울타리(```json)나 앞뒤 말을 붙여도 JSON 한 덩어리를 찾는다. 못 찾으면 null(형식 어긋남)
// gpt-oss가 생각 글을 본문에 섞어 보내면(<think>…</think>·'…assistantfinal') 마지막 답만 본다
export function parseJsonLoose(text) {
  let t = String(text ?? '').replace(/^\uFEFF/, '').replace(/<think>[\s\S]*?<\/think>/gi, '');
  const fin = t.lastIndexOf('assistantfinal');
  if (fin >= 0) t = t.slice(fin + 'assistantfinal'.length);
  t = t.trim().replace(/^```(?:json)?\s*/i, '').replace(/\s*```$/, '');
  const i = t.indexOf('{');
  const j = t.lastIndexOf('}');
  for (const cand of [t, i >= 0 && j > i ? t.slice(i, j + 1) : '']) {
    if (!cand.startsWith('{')) continue;
    try {
      const v = JSON.parse(cand);
      if (v && typeof v === 'object' && !Array.isArray(v)) return v;
    } catch { /* 다음 후보 */ }
  }
  return null;
}

// 같은 주소 판단: utm_ 꼬리(OpenAI 인용 주소는 utm_source=openai를 붙인다)·# 뒤·끝의 / ·www.를 뺀다
export function urlKey(u) {
  try {
    const x = new URL(String(u ?? ''));
    if (!/^https?:$/.test(x.protocol)) return '';
    for (const k of [...x.searchParams.keys()]) if (/^utm_/i.test(k)) x.searchParams.delete(k);
    return `${x.host.toLowerCase().replace(/^www\./, '')}${x.pathname.replace(/\/+$/, '')}${x.search}`;
  } catch {
    return '';
  }
}
const safeUrl = (u) => (urlKey(u) ? String(u).trim().slice(0, 500) : '');

export function readOpenAI(j) {
  const texts = [];
  const cites = [];
  const queries = [];
  const sources = [];
  let searches = 0;
  for (const item of Array.isArray(j?.output) ? j.output : []) {
    if (item?.type === 'message') {
      for (const c of Array.isArray(item.content) ? item.content : []) {
        if (c?.type !== 'output_text' || typeof c.text !== 'string') continue;
        texts.push(c.text);
        for (const a of Array.isArray(c.annotations) ? c.annotations : []) {
          if (a?.type === 'url_citation' && safeUrl(a.url)) cites.push({ url: safeUrl(a.url), title: clip(a.title, 120) });
        }
      }
    } else if (item?.type === 'web_search_call') {
      const act = item.action ?? {};
      const qs = [act.query, ...(Array.isArray(act.queries) ? act.queries : [])].filter((q) => typeof q === 'string' && q.trim());
      if (act.type === 'search' || (!act.type && qs.length)) searches += 1;
      queries.push(...qs.map((q) => clip(q, 80)));
      for (const s of Array.isArray(act.sources) ? act.sources : []) if (safeUrl(s?.url)) sources.push(safeUrl(s.url));
    }
  }
  const seen = new Set();
  const u = j?.usage ?? {};
  return {
    text: texts.join('\n'),
    cites: cites.filter((c) => { const k = urlKey(c.url); if (seen.has(k)) return false; seen.add(k); return true; }),
    queries: [...new Set(queries)],
    sources: [...new Set(sources)],
    searches,
    inTok: Number(u.input_tokens) || 0,
    outTok: Number(u.output_tokens) || 0,
    incomplete: j?.status === 'incomplete' ? String(j?.incomplete_details?.reason ?? 'incomplete') : '',
  };
}

export function readGemini(j) {
  const cand = Array.isArray(j?.candidates) ? j.candidates[0] : null;
  const parts = Array.isArray(cand?.content?.parts) ? cand.content.parts : [];
  const u = j?.usageMetadata ?? {};
  return {
    text: parts.filter((p) => p && !p.thought && typeof p.text === 'string').map((p) => p.text).join(''),
    finish: String(cand?.finishReason ?? ''),
    blocked: String(j?.promptFeedback?.blockReason ?? ''),
    inTok: (Number(u.promptTokenCount) || 0) + (Number(u.toolUsePromptTokenCount) || 0),
    outTok: (Number(u.candidatesTokenCount) || 0) + (Number(u.thoughtsTokenCount) || 0),
  };
}

// Workers AI 응답 꼴: 예전 { response }, OpenAI 꼴 { choices[0].message.content }(글 또는 조각 배열), 응답 API 꼴 { output[] }
export function readWorkers(r, input = '') {
  let text = llmText(r);
  const c = r?.choices?.[0]?.message?.content;
  if (!text && Array.isArray(c)) text = c.map((p) => (typeof p === 'string' ? p : p?.text ?? '')).join('');
  if (!text && typeof r?.output_text === 'string') text = r.output_text;
  if (!text && Array.isArray(r?.output)) text = readOpenAI(r).text;
  const u = r?.usage ?? r?.result?.usage ?? {};
  const tin = Number(u.prompt_tokens ?? u.input_tokens);
  const tout = Number(u.completion_tokens ?? u.output_tokens);
  const real = Number.isFinite(tin) && Number.isFinite(tout);
  return { text: String(text ?? ''), inTok: real ? tin : approxTokens(input), outTok: real ? tout : approxTokens(text), est: !real,
    finish: String(r?.choices?.[0]?.finish_reason ?? '') };
}

async function timedFetch(ctx, url, init, ms) {
  try {
    return { r: await ctx.fetch(url, { ...init, signal: AbortSignal.timeout(ms) }) };
  } catch (e) {
    const name = String(e?.name ?? '');
    return { error: /Timeout|Abort/.test(name) ? `시간 초과(${Math.round(ms / 1000)}초)` : `연결 실패(${name || 'Error'})` };
  }
}

function httpFail(status, raw, env) {
  let msg = '';
  try {
    const j = JSON.parse(raw);
    msg = String(j?.error?.message ?? j?.error?.status ?? '');
  } catch { msg = ''; }
  const hint = status === 401 || status === 403 ? ' — 키가 틀렸거나 권한 없음'
    : status === 402 ? ' — 선불 잔액 없음'
      : status === 429 ? ' — 호출 한도 또는 잔액 부족'
        : status === 404 ? ' — 모델 이름 확인' : '';
  return `실패(HTTP ${status}${hint}${msg ? `: ${clip(scrub(msg, env), 160)}` : ''})`;
}

export async function askOpenAI(ctx, { model, instructions, input, search, maxOut = 6000 }) {
  const env = ctx.env ?? {};
  if (!hasKey(env, 'openai')) return { ok: false, status: '미설정' };
  const body = { model, instructions, input, store: false, max_output_tokens: maxOut, reasoning: { effort: 'low' } };
  if (search) {
    body.tools = [{ type: 'web_search', search_context_size: 'low' }];
    body.include = ['web_search_call.action.sources'];
  }
  const init = () => ({ method: 'POST', headers: { 'content-type': 'application/json', authorization: `Bearer ${env.OPENAI_API_KEY.trim()}` }, body: JSON.stringify(body) });
  let { r, error } = await timedFetch(ctx, 'https://api.openai.com/v1/responses', init(), TIMEOUT_MS.openai);
  let raw = r ? await r.text().catch(() => '') : '';
  // 추론 세기(effort)를 받지 않는 모델이면 빼고 한 번만 다시 보낸다(400은 과금 없음)
  if (r && r.status === 400 && /reasoning|effort/i.test(raw)) {
    delete body.reasoning;
    ({ r, error } = await timedFetch(ctx, 'https://api.openai.com/v1/responses', init(), TIMEOUT_MS.openai));
    raw = r ? await r.text().catch(() => '') : '';
  }
  if (!r) return { ok: false, status: error };
  if (!r.ok) return { ok: false, status: httpFail(r.status, raw, env) };
  let j;
  try { j = JSON.parse(raw); } catch { return { ok: false, status: '실패(응답이 JSON 아님)' }; }
  const got = readOpenAI(j);
  if (j?.error) return { ...got, ok: false, status: `실패(${clip(scrub(j.error.message ?? j.error.code ?? 'error', env), 160)})` };
  return { ...got, ok: true, status: '정상' };
}

export async function askGemini(ctx, { model, system, user, maxOut = 8192 }) {
  const env = ctx.env ?? {};
  if (!hasKey(env, 'gemini')) return { ok: false, status: '미설정' };
  const url = `https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(model)}:generateContent`;
  const body = {
    systemInstruction: { parts: [{ text: system }] },
    contents: [{ role: 'user', parts: [{ text: user }] }],
    generationConfig: { maxOutputTokens: maxOut, responseMimeType: 'application/json' },
  };
  const { r, error } = await timedFetch(ctx, url, { method: 'POST',
    headers: { 'content-type': 'application/json', 'x-goog-api-key': env.GEMINI_API_KEY.trim() }, body: JSON.stringify(body) }, TIMEOUT_MS.gemini);
  if (!r) return { ok: false, status: error };
  const raw = await r.text().catch(() => '');
  if (!r.ok) return { ok: false, status: httpFail(r.status, raw, env) };
  let j;
  try { j = JSON.parse(raw); } catch { return { ok: false, status: '실패(응답이 JSON 아님)' }; }
  const got = readGemini(j);
  if (got.blocked) return { ...got, ok: false, status: `차단(${clip(got.blocked, 40)})` };
  if (/SAFETY|RECITATION|BLOCKLIST|PROHIBITED/.test(got.finish)) return { ...got, ok: false, status: `차단(${got.finish})` };
  return { ...got, ok: true, status: '정상', incomplete: got.finish === 'MAX_TOKENS' ? 'max_tokens' : '' };
}

function withTimeout(promise, ms) {
  let timer;
  const out = new Promise((_, reject) => { timer = setTimeout(() => reject(Object.assign(new Error(`시간 초과(${Math.round(ms / 1000)}초)`), { name: 'TimeoutError' })), ms); });
  return Promise.race([promise, out]).finally(() => clearTimeout(timer));
}

// 무료 모델(Workers AI) 한 번 — uses에 외신 번역과 같은 눈금 줄(종류 cross_check)을 남긴다
export async function askWorkers(ctx, slot, { system, user }, uses = []) {
  const env = ctx.env ?? {};
  if (!hasAi(env)) return { ok: false, status: '미설정' };
  const spec = CC_FREE[slot];
  const models = freeModels(env, slot);
  let blocked = null;
  for (const model of models) {
    const input = { messages: [{ role: 'system', content: system }, { role: 'user', content: user }] };
    if (/gemma-4/.test(model)) input.max_completion_tokens = spec.maxTokens;
    else input.max_tokens = spec.maxTokens;
    let r = null;
    let err = null;
    try { r = await withTimeout(env.AI.run(model, input), TIMEOUT_MS.free); } catch (e) { err = e; }
    const msg = err ? String(err?.message ?? err) : '';
    const got = r ? readWorkers(r, `${system}\n${user}`) : { text: '', inTok: 0, outTok: 0, est: false, finish: '' };
    uses.push({ model: shortModel(model), kind: 'cross_check', ok: !err && Boolean(got.text), quota: Boolean(err) && QUOTA_OUT.test(msg),
      tin: err ? 0 : got.inTok, tout: err ? 0 : got.outTok, est: !err && got.est });
    if (err) {
      if (QUOTA_OUT.test(msg)) return { ok: false, status: 'Workers AI 무료 한도 소진(4006)', model };
      if (NO_ACCESS.test(msg)) { blocked = `이 계정에서 못 쓰는 모델(${shortModel(model)})`; continue; }
      return { ok: false, status: err.name === 'TimeoutError' ? msg : `실패(${clip(msg, 120)})`, model };
    }
    return { ok: true, status: '정상', model, text: got.text, inTok: got.inTok, outTok: got.outTok, est: got.est,
      incomplete: got.finish === 'length' ? 'max_tokens' : '', fellBack: model !== models[0] ? `${shortModel(models[0])} 막힘` : '' };
  }
  return { ok: false, status: blocked ?? '실패(모델 없음)', model: models[models.length - 1] };
}

export function normFlags(obj, prefix) {
  const list = (Array.isArray(obj?.flags) ? obj.flags : []).filter((f) => f && (f.quote || f.problem)).slice(0, 15);
  return list.map((f, i) => ({
    n: `${prefix}${i + 1}`,
    quote: clip(f.quote, 120),
    kind: KINDS.includes(f.kind) ? f.kind : (clip(f.kind, 12) || '기타'),
    problem: clip(f.problem, 400),
    evidence: clip(f.evidence, 300),
    confidence: CONFIDENCE.includes(f.confidence) ? f.confidence : '미표시',
  }));
}

export function normFound(obj, cites = [], sources = []) {
  const seen = new Set([...cites.map((c) => urlKey(c.url)), ...sources.map(urlKey)].filter(Boolean));
  const list = (Array.isArray(obj?.found) ? obj.found : []).filter((x) => x && (x.url || x.title)).slice(0, 12);
  return list.map((x, i) => {
    const url = safeUrl(x.url);
    return {
      n: `C${i + 1}`,
      outlet: clip(x.outlet, 40),
      title: clip(x.title, 160),
      date: clip(x.date, 20),
      url,
      same: SAME.includes(x.same_event) ? x.same_event : '미표시',
      why: clip(x.why, 200),
      inResults: !!url && seen.has(urlKey(url)),
    };
  });
}

function reviewInput(o) {
  return `기준일(오늘, 한국 시각): ${o.today}\n${o.context ? `기자가 준 배경(원자료·사실관계): ${o.context}\n` : ''}\n[기사]\n${o.text}`;
}
function coverageInput(o) {
  return `확인할 사실: ${o.text}\n기간: 최근 ${o.days}일(오늘 ${o.today}, 한국 시각)\n${o.context ? `참고: ${o.context}\n` : ''}`;
}
const noSearchSystem = () => `${REVIEW_RULES}\n${REVIEW_NO_SEARCH}`;

async function runOne(ctx, p, mode, o, uses) {
  const started = Date.now();
  let r;
  if (p === 'openai') {
    const coverage = mode === 'coverage';
    const model = coverage ? o.models.openaiCoverage : o.models.openai;
    const search = coverage ? true : o.search;
    r = await askOpenAI(ctx, { model, search,
      instructions: coverage ? COVERAGE_RULES : `${REVIEW_RULES}\n${search ? REVIEW_SEARCH : REVIEW_NO_SEARCH}`,
      input: coverage ? coverageInput(o) : reviewInput(o) });
    r.model = model;
    r.search = search;
  } else if (p === 'gemini') {
    const model = o.models.gemini;
    r = await askGemini(ctx, { model, system: noSearchSystem(), user: reviewInput(o) });
    r.model = model;
    r.search = false;
  } else {
    r = await askWorkers(ctx, p, { system: noSearchSystem(), user: reviewInput(o) }, uses);
    r.model = r.model ?? freeModels(ctx.env ?? {}, p)[0];
    r.search = false;
    r.free = true;
  }
  r.ms = Date.now() - started;
  if (r.ok) {
    const parsed = parseJsonLoose(r.text);
    if (!parsed) {
      r.ok = false;
      r.status = r.incomplete ? `형식 어긋남(응답이 잘림: ${r.incomplete})` : '형식 어긋남(JSON 아님)';
      r.raw = clip(scrub(r.text, ctx.env ?? {}), 1200);
    } else if (mode === 'coverage') {
      r.found = normFound(parsed, r.cites ?? [], r.sources ?? []);
      r.notChecked = clip(parsed.not_checked, 300);
      r.summary = clip(parsed.summary, 300);
    } else {
      r.flags = normFlags(parsed, PREFIX[p]);
      r.summary = clip(parsed.summary, 300);
    }
  }
  if (r.free) {
    r.neurons = r.inTok || r.outTok ? neuronsOf(r.model, r.inTok, r.outTok) : 0;
    r.usd = 0;
  } else {
    r.usd = r.inTok || r.outTok || r.searches ? costUsd(r.model, r.inTok, r.outTok, r.searches) : 0;
  }
  return r;
}

export const emptyLog = () => ({ version: 1, usage: {}, checks: [] });
async function loadLog(ctx) {
  const { row } = await storeOp(ctx, 'blobs.get', { name: CC_BLOB });
  if (!row?.body) return emptyLog();
  try {
    const j = JSON.parse(row.body);
    return { version: 1, usage: j?.usage && typeof j.usage === 'object' ? j.usage : {}, checks: Array.isArray(j?.checks) ? j.checks : [] };
  } catch {
    return emptyLog();
  }
}
async function saveLog(ctx, log) {
  await storeOp(ctx, 'blobs.put', { name: CC_BLOB, body: JSON.stringify(log) });
}

// 오늘(00:00 UTC = 09:00 KST부터) Workers AI 뉴런 어림 — 외신 번역과 같은 눈금(ai_use)을 같은 요율로
export async function neuronsToday(ctx) {
  const since = `${ctx.now.toISOString().slice(0, 10)}T00`;
  const { rows } = await storeOp(ctx, 'aiuse.stats', { since });
  let all = 0;
  let mine = 0;
  for (const r of Array.isArray(rows) ? rows : []) {
    if (String(r.hour ?? '') < since) continue;
    const n = neuronsOf(r.model, r.tin, r.tout) ?? 0;
    all += n;
    if (r.kind === 'cross_check') mine += n;
  }
  return { all, mine };
}

// 기록에는 글을 싣지 않는다 — 후보의 짧은 인용·설명, 찾은 기사 주소, 토큰·비용·상태만
function compactRun(r) {
  const out = { status: r.status, model: r.model, search: !!r.search, inTok: r.inTok || 0, outTok: r.outTok || 0,
    searches: r.searches || 0, usd: r.usd ?? null, ms: r.ms || 0 };
  if (r.free) { out.free = true; out.neurons = r.neurons ?? null; }
  if (r.flags) out.flags = r.flags.map((f) => ({ n: f.n, kind: f.kind, confidence: f.confidence, quote: clip(f.quote, 80), problem: clip(f.problem, 160) }));
  if (r.found) out.found = r.found.map((f) => ({ n: f.n, outlet: f.outlet, title: clip(f.title, 80), date: f.date, url: f.url, same: f.same, inResults: f.inResults }));
  return out;
}
const itemsOf = (rec) => Object.values(rec?.runs ?? {}).flatMap((r) => [...(r.flags ?? []), ...(r.found ?? [])]);

function runHead(p, r, mode) {
  const tool = r.free ? '무료·검색 없음' : r.search ? '웹 검색' : '검색 없음';
  const head = `[${LABEL[p]} · ${shortModel(r.model)}${r.status === '미설정' ? '' : ` · ${tool}`}]`;
  if (r.status === '미설정') return `${head} 미설정 — ${unsetWhy(p)}(보내지 않음, 이 AI의 확인은 미확인)`;
  if (r.status.startsWith('보내지 않음')) return `${head} ${r.status} — 이 AI의 검토는 미확인`;
  const cost = r.free ? neuronText(r.neurons) : usdText(r.usd);
  const spend = `${Math.round((r.ms || 0) / 1000)}초 · 입력 ${comma(r.inTok)}/출력 ${comma(r.outTok)} 토큰${r.est ? '(글자 수 어림)' : ''}${r.searches ? ` · 검색 ${r.searches}번` : ''} · ${cost}`;
  if (!r.ok) return `${head} ${r.status} — 이 AI의 ${mode === 'coverage' ? '보도 대조' : '검토'}는 미확인${r.inTok || r.outTok ? ` · ${spend}` : ''}`;
  const count = mode === 'coverage' ? `찾은 기사 ${r.found.length}건` : `후보 ${r.flags.length}건`;
  const zero = (mode === 'coverage' ? r.found.length : r.flags.length) ? ''
    : mode === 'coverage' ? ' (못 찾음 — 미보도 증거 아님)' : ' (이 AI가 못 찾았다는 뜻 — 오류 없음 판정 아님)';
  return `${head} 정상 — ${count}${zero} · ${spend}${r.fellBack ? ` · ${r.fellBack} → 대신 씀` : ''}${r.incomplete ? ` · 응답이 잘렸을 수 있음(${r.incomplete})` : ''}`;
}

function citeLines(r) {
  const lines = [];
  if (r.cites?.length) {
    lines.push('인용 출처(ChatGPT가 연 검색 결과 — 기자에게 보일 때 링크를 그대로 단다):');
    for (const c of r.cites.slice(0, 10)) lines.push(`- ${c.title || '(제목 없음)'} — ${c.url}`);
    if (r.cites.length > 10) lines.push(`- …그 밖 ${r.cites.length - 10}개`);
  }
  if (r.sources?.length) lines.push(`검색 결과 주소 ${r.sources.length}개(인용 출처보다 넓음)`);
  return lines;
}

function reviewText(ctx, rec, results, shown, o, usage, skippedPaid) {
  const sent = shown.filter((p) => !['미설정'].includes(results[p].status) && !results[p].status.startsWith('보내지 않음'));
  const who = sent.map((p) => `${LABEL[p]} ${shortModel(results[p].model)}(${results[p].free ? '무료' : results[p].search ? '웹 검색' : '검색 없음'})`).join(' · ') || '없음';
  const notes = [];
  if (skippedPaid.length) notes.push(`${skippedPaid.map((p) => LABEL[p]).join('·')} 키 없음(유료·선택)`);
  const lines = [
    `교차 확인 — 기사 검토(review) · 확인 번호 ${rec.id} · ${kstStamp(ctx.now)}`,
    `보낸 글 ${comma(o.text.length)}자${o.context ? `(+배경 ${comma(o.context.length)}자)` : ''} → ${who}${notes.length ? ` (안 보냄: ${notes.join(' · ')})` : ''}. 글은 저장하지 않음(해시 ${rec.hash}).`,
    "※ 다른 AI가 낸 '오류 후보'다 — 판정이 아니다. Claude가 원자료로 하나씩 다시 확인해 확인된 것만 기자에게 알리고, 끝나면 mode=verdict로 후보마다 맞음·헛짚음·이미 잡음을 남긴다.",
  ];
  if (sent.some((p) => results[p].free)) lines.push('※ 무료 모델(gpt-oss·Gemma 등)은 웹 검색이 없고 지식이 오래됐다 — 최신 사실 지적은 특히 원자료로 확인한다.');
  if (sent.includes('gemini')) lines.push('※ 제미나이 키가 무료 등급이면 보낸 글을 구글이 제품 개선에 쓴다(도구는 등급을 모른다).');
  for (const p of shown) {
    const r = results[p];
    lines.push('', runHead(p, r, 'review'));
    if (r.ok) {
      for (const f of r.flags) {
        lines.push(`${f.n} (${f.kind}·${f.confidence}) "${f.quote}"`, `   → ${f.problem}`);
        if (f.evidence) lines.push(`   근거: ${f.evidence}`);
      }
      if (r.summary) lines.push(`한 줄 평: ${r.summary}`);
      lines.push(...citeLines(r));
    } else if (r.raw) {
      lines.push(`받은 글(형식 어긋남, 앞부분): ${r.raw}`);
    }
  }
  lines.push('', usage);
  return lines.join('\n');
}

function coverageText(ctx, rec, r, o, usage) {
  const lines = [
    `교차 확인 — 보도 대조(coverage) · 확인 번호 ${rec.id} · ${kstStamp(ctx.now)}`,
    `확인할 사실: "${clip(o.text, 160)}" · 최근 ${o.days}일 → ChatGPT ${r.model}(웹 검색)${o.provider === 'gemini' || o.provider === 'free' ? ` (provider=${o.provider}는 보도 대조에 안 씀 — 웹 검색이 있는 ChatGPT만)` : ''}`,
    '※ ChatGPT가 찾은 기사 후보다. 같은 사건인지는 Claude가 기사를 열어 확인하기 전까지 미확인이다. 못 찾음(0건)은 미보도 증거가 아니다 — news_check(네이버·빙·[단독] 색인)와 함께 본다. 끝나면 mode=verdict로 C번호마다 맞음(실제 선행 기사)·헛짚음(다른 사건·없는 기사)·이미 잡음을 남긴다.',
    '',
    runHead('openai', r, 'coverage'),
  ];
  if (r.ok) {
    for (const f of r.found) {
      lines.push(`${f.n} [${f.same}] ${f.outlet || '(매체 없음)'} · ${f.date || '(날짜 없음)'} · ${f.title || '(제목 없음)'} — ${f.url || '(주소 없음)'} ${f.url ? (f.inResults ? '〔검색 결과에 있음〕' : '〔검색 결과에 없음 — 주소를 지어냈을 수 있음〕') : ''}`.trimEnd());
      if (f.why) lines.push(`   이유: ${f.why}`);
    }
    if (r.queries?.length) lines.push(`검색어: ${r.queries.slice(0, 8).join(' · ')}`);
    if (r.notChecked) lines.push(`검색하지 못한 범위: ${r.notChecked}`);
    if (r.summary) lines.push(`한 줄 평: ${r.summary}`);
    lines.push(...citeLines(r));
  } else if (r.raw) {
    lines.push(`받은 글(형식 어긋남, 앞부분): ${r.raw}`);
  }
  lines.push('', usage);
  return lines.join('\n');
}

async function verdictResult(ctx, args) {
  const id = String(args.check_id ?? '').trim();
  const list = Array.isArray(args.verdicts) ? args.verdicts.slice(0, 40) : [];
  if (!id || !list.length) return textResult('판정 기록: check_id(확인 번호)와 verdicts(후보 번호·판정)가 필요하다 — 저장하지 않음', true);
  const log = await loadLog(ctx);
  const rec = log.checks.find((c) => c.id === id);
  if (!rec) return textResult(`판정 기록: 확인 번호 ${clip(id, 40)}를 최근 기록 ${log.checks.length}건에서 못 찾음 — 저장하지 않음`, true);
  rec.verdicts = rec.verdicts && typeof rec.verdicts === 'object' ? rec.verdicts : {};
  const known = itemsOf(rec).map((x) => x.n);
  const saved = [];
  const skipped = [];
  for (const v of list) {
    const item = String(v?.item ?? '').trim().toUpperCase();
    if (!known.includes(item) || !CC_VERDICTS.includes(v?.verdict)) { skipped.push(item || '(빈 번호)'); continue; }
    rec.verdicts[item] = { v: v.verdict, note: clip(v.note, 200), at: ctx.now.toISOString() };
    saved.push(`${item} ${v.verdict}`);
  }
  if (!saved.length) return textResult(`판정 기록: 저장한 것 없음 — 모르는 번호·판정 ${skipped.join('·')} (이 확인의 후보: ${known.join('·') || '없음'})`, true);
  await saveLog(ctx, log);
  const left = known.filter((n) => !rec.verdicts[n]);
  return textResult(`판정 기록 ${rec.id}: ${saved.join(' · ')}${skipped.length ? ` · 건너뜀 ${skipped.join('·')}` : ''}\n이 확인의 남은 미판정: ${left.join('·') || '없음'}`);
}

async function statusText(ctx, args) {
  const env = ctx.env ?? {};
  const models = ccModels(env);
  const days = clampInt(args.days, 1, 90, 14);
  const day = kstDate(ctx.now);
  const lines = [
    `교차 확인 상태 — ${kstStamp(ctx.now)} (이 화면은 밖으로 아무것도 보내지 않는다)`,
    `무료 모델(Workers AI): ${hasAi(env) ? '쓸 수 있음' : '미설정(워커 AI 바인딩 없음)'} — gpt-oss ${shortModel(freeModels(env, 'oss')[0])} · Gemma ${shortModel(freeModels(env, 'gemma')[0])}(막히면 ${shortModel(freeModels(env, 'gemma')[1])}) · 웹 검색 없음`,
    `유료·선택 키: ChatGPT(${KEY_NAME.openai}) ${hasKey(env, 'openai') ? '설정됨' : '미설정'} · 제미나이(${KEY_NAME.gemini}) ${hasKey(env, 'gemini') ? '설정됨' : '미설정'} — 기사 검토 ${models.openai}(웹 검색)·${models.gemini}(검색 없음) / 보도 대조 ${models.openaiCoverage}(웹 검색)`,
  ];
  if (hasAi(env)) {
    try {
      const nt = await neuronsToday(ctx);
      lines.push(`무료 한도(오늘 09:00 KST부터): cross_check 약 ${comma(Math.round(nt.mine))}/${comma(neuronsMax(env))}뉴런 · 레이더 전체 약 ${comma(Math.round(nt.all))}/${comma(FREE_DAILY_NEURONS)}뉴런(번역 몫 ${comma(neuronsReserve(env))} 남김)`);
    } catch (e) {
      lines.push(`무료 한도 사용량 읽기 실패(${clip(e?.message ?? e, 60)}) — 미확인`);
    }
  }
  let log;
  try {
    log = await loadLog(ctx);
  } catch (e) {
    lines.push(`기록 읽기 실패(${clip(e?.message ?? e, 80)}) — 사용량·적중률 미확인`);
    return lines.join('\n');
  }
  lines.push(`오늘 호출: ${log.usage[day] ?? 0}/${ccDailyMax(env)}회(한국 날짜 기준, 모델 호출 1번=1)`);
  const since = kstDate(ctx.now, days - 1);
  const inWindow = log.checks.filter((c) => String(c.day ?? '') >= since);
  const recent = inWindow.filter((c) => !c.probe);
  const probes = inWindow.length - recent.length;
  const blank = () => ({ review: 0, coverage: 0, ok: 0, fail: 0, items: 0, judged: 0, 맞음: 0, 헛짚음: 0, '이미 잡음': 0, usd: 0, neurons: 0 });
  const st = Object.fromEntries([...PAID, ...FREE].map((p) => [p, blank()]));
  for (const c of recent) {
    for (const [p, r] of Object.entries(c.runs ?? {})) {
      const s = st[p];
      if (!s || r.status === '미설정' || String(r.status ?? '').startsWith('보내지 않음')) continue;
      s[c.mode === 'coverage' ? 'coverage' : 'review'] += 1;
      s[r.status === '정상' ? 'ok' : 'fail'] += 1;
      s.usd += Number(r.usd) || 0;
      s.neurons += Number(r.neurons) || 0;
      for (const it of [...(r.flags ?? []), ...(r.found ?? [])]) {
        s.items += 1;
        const v = c.verdicts?.[it.n]?.v;
        if (v && v in s) { s.judged += 1; s[v] += 1; }
      }
    }
  }
  lines.push(`최근 ${days}일(${since}~): 확인 ${recent.length}번${probes ? `(배포 뒤 점검 ${probes}번은 뺌)` : ''}`);
  for (const p of [...FREE, ...PAID]) {
    const s = st[p];
    if (!s.review && !s.coverage) { lines.push(`- ${LABEL[p]}: 기록 없음`); continue; }
    const rate = s.judged ? ` → 새로 잡은 비율(맞음/판정) ${s.맞음}/${s.judged}` : '';
    const cost = FREE.includes(p) ? neuronText(s.neurons) : usdText(s.usd);
    lines.push(`- ${LABEL[p]}: 검토 ${s.review}번·보도 대조 ${s.coverage}번(정상 ${s.ok}·실패 ${s.fail}) · 후보·찾은 기사 ${s.items}건 중 판정 ${s.judged}건 — 맞음 ${s.맞음}·헛짚음 ${s.헛짚음}·이미 잡음 ${s['이미 잡음']}${rate} · ${cost}`);
  }
  const pending = recent.map((c) => ({ id: c.id, left: itemsOf(c).map((x) => x.n).filter((n) => !c.verdicts?.[n]) })).filter((x) => x.left.length);
  if (pending.length) {
    lines.push('판정 안 한 후보(mode=verdict로 남긴다):');
    for (const x of pending.slice(0, 5)) lines.push(`- ${x.id}: ${x.left.join('·')}`);
  }
  if (recent.length) {
    lines.push('최근 기록:');
    for (const c of recent.slice(0, 10)) {
      const runs = Object.entries(c.runs ?? {}).map(([p, r]) => `${LABEL[p] ?? p} ${r.status}${r.flags ? ` 후보 ${r.flags.length}` : ''}${r.found ? ` 기사 ${r.found.length}` : ''}`).join(' · ');
      lines.push(`- ${c.id} · ${c.mode === 'coverage' ? '보도 대조' : '검토'} · 글 ${comma(c.chars)}자 · ${runs} · 판정 ${Object.keys(c.verdicts ?? {}).length}건`);
    }
  }
  return lines.join('\n');
}

// review에서 부를 곳: auto(기본)=무료 모델 둘 + 키 있는 유료 AI, free=무료 모델만, both=ChatGPT·제미나이, openai·gemini=하나
function reviewPlan(provider) {
  if (provider === 'free') return FREE;
  if (provider === 'both') return PAID;
  if (provider === 'openai' || provider === 'gemini') return [provider];
  return [...FREE, ...PAID];
}

export async function crossCheck(ctx, args = {}) {
  const mode = CC_MODES.includes(args.mode) ? args.mode : 'status';
  if (mode === 'status') return textResult(await statusText(ctx, args));
  if (mode === 'verdict') return verdictResult(ctx, args);
  const env = ctx.env ?? {};
  const text = String(args.text ?? '').trim();
  if (!text) return textResult(`교차 확인(${mode}): text가 비었다 — 보내지 않음`, true);
  if (text.length > CC_TEXT_MAX) return textResult(`교차 확인(${mode}): 글이 ${comma(text.length)}자 — 한 번에 ${comma(CC_TEXT_MAX)}자까지. 나눠서 보낸다(보내지 않음, 미확인)`, true);
  const context = String(args.context ?? '').trim().slice(0, CONTEXT_MAX);
  const models = ccModels(env);
  const provider = CC_PROVIDERS.includes(args.provider) ? args.provider : 'auto';
  const auto = mode === 'review' && provider === 'auto';
  const plan = mode === 'coverage' ? ['openai'] : reviewPlan(provider);
  // auto에서 키가 없는 유료 AI는 '선택 안 함'으로만 적는다(기자가 무료로 쓰기로 함 — 01-03)
  const skippedPaid = auto ? PAID.filter((p) => !hasKey(env, p)) : [];
  const shown = plan.filter((p) => !skippedPaid.includes(p));
  let runnable = shown.filter((p) => available(env, p));
  if (!runnable.length) {
    const why = shown.map((p) => `${LABEL[p]} ${unsetWhy(p)}`).join(' · ');
    const free = mode === 'coverage' ? ' 보도 대조는 웹 검색이 있는 ChatGPT(유료 키)만 된다 — 무료로는 news_check(네이버·빙·[단독] 색인)를 쓴다.' : '';
    return textResult(`교차 확인(${mode}) 미설정: ${why} — 보내지 않음(미확인, 오류 0건 아님).${free}`, true);
  }
  let log;
  try {
    log = await loadLog(ctx);
  } catch (e) {
    return textResult(`교차 확인(${mode}): 기록 저장소를 못 읽어 하루 상한을 확인하지 못함 — 보내지 않음(미확인): ${clip(e?.message ?? e, 80)}`, true);
  }
  const day = kstDate(ctx.now);
  const used = Number(log.usage[day]) || 0;
  const max = ccDailyMax(env);
  if (used + runnable.length > max) {
    return textResult(`교차 확인(${mode}) 하루 상한: 오늘 ${used}/${max}회 — 이번 ${runnable.length}회를 보내지 않음(미확인). 상한은 워커 변수 CROSS_CHECK_DAILY_MAX`, true);
  }
  const o = { text, context, models, provider, today: day, search: args.search !== false, days: clampInt(args.days, 1, 3650, 365) };
  const results = {};
  // 무료 모델: 오늘 쓴 뉴런 + 이번 어림이 cross_check 몫이나 번역 몫 남김 선을 넘으면 보내지 않는다
  const freeRun = runnable.filter((p) => FREE.includes(p));
  if (freeRun.length) {
    let hold = '';
    try {
      const nt = await neuronsToday(ctx);
      const tin = approxTokens(`${noSearchSystem()}\n${reviewInput(o)}`);
      const est = freeRun.reduce((n, p) => n + (neuronsOf(freeModels(env, p)[0], tin, CC_FREE[p].outGuess) ?? 0), 0);
      if (nt.mine + est > neuronsMax(env)) hold = `보내지 않음(오늘 cross_check 무료 몫 약 ${comma(Math.round(nt.mine))}/${comma(neuronsMax(env))}뉴런 — 이번 어림 ${comma(Math.round(est))})`;
      else if (nt.all + est > FREE_DAILY_NEURONS - neuronsReserve(env)) hold = `보내지 않음(외신 번역 몫을 남기려고 — 오늘 레이더 전체 약 ${comma(Math.round(nt.all))}/${comma(FREE_DAILY_NEURONS)}뉴런)`;
    } catch (e) {
      hold = `보내지 않음(무료 한도 사용량을 못 읽음: ${clip(e?.message ?? e, 60)})`;
    }
    if (hold) {
      for (const p of freeRun) results[p] = { ok: false, status: hold, model: freeModels(env, p)[0], free: true, search: false };
      runnable = runnable.filter((p) => !FREE.includes(p));
    }
  }
  if (!runnable.length) {
    return textResult(`교차 확인(${mode}): ${results[freeRun[0]].status} — 이번에는 아무 데도 보내지 않음(미확인). 무료 한도는 09:00 KST에 다시 찬다.`, true);
  }
  const hash = await sha256Hex(`${text}\n${context}`);
  const rec = { id: `cc-${day.replaceAll('-', '')}-${kstStamp(ctx.now).slice(11, 16).replace(':', '')}-${hash.slice(0, 4)}`,
    at: ctx.now.toISOString(), day, mode, hash: hash.slice(0, 12), chars: text.length, runs: {}, verdicts: {} };
  if (args.probe === true) rec.probe = true;   // 배포 뒤 점검(scripts/cross_check_probe.py) — 사용량엔 넣고 적중률·미판정 목록에선 뺀다
  const uses = [];
  const done = await Promise.all(runnable.map(async (p) => [p, await runOne(ctx, p, mode, o, uses)]));
  Object.assign(results, Object.fromEntries(done));
  for (const p of shown) {
    if (!results[p]) results[p] = { ok: false, status: '미설정', model: FREE.includes(p) ? freeModels(env, p)[0] : mode === 'coverage' ? models.openaiCoverage : models[p], search: false, free: FREE.includes(p) };
    rec.runs[p] = compactRun(results[p]);
  }
  if (uses.length) {
    try { await storeOp(ctx, 'aiuse.add', { hour: ctx.now.toISOString().slice(0, 13), rows: sumUses(uses) }); } catch { /* 눈금 저장 실패 — 결과는 그대로 */ }
  }
  log.usage[day] = used + runnable.length;
  const cutoff = kstDate(ctx.now, USAGE_KEEP_DAYS);
  for (const d of Object.keys(log.usage)) if (d < cutoff) delete log.usage[d];
  log.checks = [rec, ...log.checks.filter((c) => c.id !== rec.id)].slice(0, LOG_MAX);
  let saveNote = '';
  try {
    await saveLog(ctx, log);
  } catch (e) {
    saveNote = `\n(기록 저장 실패 — 사용량·판정 기록이 안 남았을 수 있음: ${clip(e?.message ?? e, 80)})`;
  }
  const spent = runnable.reduce((n, p) => n + (Number(results[p].usd) || 0), 0);
  const burned = runnable.reduce((n, p) => n + (Number(results[p].neurons) || 0), 0);
  const usage = `오늘 호출 ${log.usage[day]}/${max}회 · 이번 비용 ${spent ? usdText(spent) : '0원'}${burned ? ` · 무료 모델 약 ${comma(Math.round(burned))}뉴런` : ''}`;
  const body = mode === 'coverage' ? coverageText(ctx, rec, results.openai, o, usage) : reviewText(ctx, rec, results, shown, o, usage, skippedPaid);
  return textResult(body + saveNote, !runnable.some((p) => results[p].ok));
}
