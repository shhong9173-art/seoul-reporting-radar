// 다른 AI 교차 확인(cross_check, 2027-01-03) 오프라인 시험 — OpenAI·제미나이·Workers AI 응답은 가짜다(실제로 부르지 않는다).
import test from 'node:test';
import assert from 'node:assert/strict';
import { DatabaseSync } from 'node:sqlite';
import { handleMcp } from '../cloudflare/mcp.mjs';
import { RadarStore } from '../cloudflare/store.mjs';
import { CC_BLOB, ccModels, costUsd, freeModels, neuronsOf, parseJsonLoose, readGemini, readOpenAI, readWorkers, scrub, urlKey } from '../cloudflare/cross_check.mjs';

const ORIGIN = 'https://seoul-reporting-radar.shhong9173.workers.dev';
const TOKEN = 'test-token-0123456789abcdef';
const NOW = new Date('2027-01-02T18:10:00Z'); // 2027-01-03 03:10 KST — Workers AI 무료 한도 날짜는 2027-01-02(UTC)
const OPENAI_KEY = 'sk-test-openai-key-1234567890';
const GEMINI_KEY = 'AIzaTestGeminiKey1234567890abcdef';
const ARTICLE = '희토류 1월 시한 앞 금속 영구자석 수입 최대. 비밀문장-출고전-기사본문-표식. 추가 연장 여부는 아직 발표되지 않았다. 11월 수입은 1075t으로 전년 동월 대비 68.3% 늘었다.';
const OSS = '@cf/openai/gpt-oss-120b';
const GEMMA = '@cf/google/gemma-4-26b-a4b-it';
const SCOUT = '@cf/meta/llama-4-scout-17b-16e-instruct';

function sqliteStorage() {
  const db = new DatabaseSync(':memory:');
  return { sql: { exec(query, ...params) {
    const stmt = db.prepare(query);
    if (/^\s*(SELECT|WITH)/i.test(query)) { const rows = stmt.all(...params); return { toArray: () => rows }; }
    if (/^\s*CREATE/i.test(query)) { db.exec(query); return { toArray: () => [] }; }
    stmt.run(...params); return { toArray: () => [] };
  } } };
}
function storeBinding() {
  const store = new RadarStore({ storage: sqliteStorage() }, {});
  const op = async (action, args) => {
    const r = await store.fetch(new Request('https://store.internal/op', { method: 'POST', body: JSON.stringify({ action, args, now: NOW.toISOString() }) }));
    return r.json();
  };
  const binding = { idFromName: (n) => n, get: () => ({ fetch: (url, init) => store.fetch(new Request(url, init)) }) };
  binding.blob = async (name) => (await op('blobs.get', { name })).row?.body ?? null;
  binding.aiUse = async (since = '2027-01-02T00') => (await op('aiuse.stats', { since })).rows;
  binding.addUse = (hour, rows) => op('aiuse.add', { hour, rows });
  return binding;
}

const OPENAI_REVIEW = {
  id: 'resp_1', object: 'response', status: 'completed', error: null, incomplete_details: null,
  output: [
    { type: 'web_search_call', id: 'ws_1', status: 'completed', action: { type: 'search', query: '중국 상무부 12월 17일 휴전 연장',
      sources: [{ type: 'url', url: 'https://www.mofcom.gov.cn/a.html' }, { type: 'url', url: 'https://example.com/b' }] } },
    { type: 'message', role: 'assistant', content: [{ type: 'output_text',
      text: '```json\n' + JSON.stringify({ flags: [
        { quote: '추가 연장 여부는 아직 발표되지 않았다', kind: '최신사실', problem: '중국 상무부가 17일 휴전 추가 연장 방침을 밝혔다', evidence: 'https://www.mofcom.gov.cn/a.html', confidence: '높음' },
        { quote: '1075t', kind: '무게', problem: '단위 표기 확인', evidence: '', confidence: '아주 낮음' },
      ], summary: '최신 사실 1건' }) + '\n```',
      annotations: [{ type: 'url_citation', url: 'https://www.mofcom.gov.cn/a.html?utm_source=openai', title: '商务部新闻发言人答记者问', start_index: 0, end_index: 10 }] }] },
  ],
  usage: { input_tokens: 12000, output_tokens: 1500, total_tokens: 13500 },
};
const OPENAI_COVERAGE = {
  id: 'resp_2', object: 'response', status: 'completed', error: null,
  output: [
    { type: 'web_search_call', action: { type: 'search', query: '현대차 수소버스 무상수리', sources: [{ url: 'https://www.hankyung.com/article/1' }] } },
    { type: 'web_search_call', action: { type: 'search', query: '일렉시티 수소 2642대' } },
    { type: 'message', content: [{ type: 'output_text', text: JSON.stringify({ found: [
      { outlet: '한국경제', title: '현대차, 수소버스 무상수리', date: '2026-12-20', url: 'https://www.hankyung.com/article/1/', same_event: '같음', why: '같은 대수' },
      { outlet: '어느매체', title: '수소버스 점검', date: '2026-11-02', url: 'https://made-up.example/x', same_event: '관련', why: '다른 시점' },
    ], queries: ['현대차 수소버스 무상수리'], not_checked: '유료 기사', summary: '선행 1건' }),
      annotations: [{ type: 'url_citation', url: 'https://www.hankyung.com/article/1?utm_source=openai', title: '현대차, 수소버스 무상수리' }] }] },
  ],
  usage: { input_tokens: 20000, output_tokens: 800 },
};
const GEMINI_REVIEW = {
  candidates: [{ content: { role: 'model', parts: [{ text: '속으로 생각한 글', thought: true }, { text: JSON.stringify({ flags: [
    { quote: '전년 동월 대비 68.3%', kind: '숫자', problem: '증감률을 원자료로 다시 계산해야 한다(최신 확인 필요)', evidence: '', confidence: '중간' },
  ], summary: '숫자 1건' }) }] }, finishReason: 'STOP' }],
  usageMetadata: { promptTokenCount: 4000, candidatesTokenCount: 500, thoughtsTokenCount: 800, totalTokenCount: 5300 },
};
// Workers AI 무료 모델 응답(OpenAI 꼴 choices) — gpt-oss는 생각 글을 본문에 섞어 보낼 수 있다('…assistantfinal')
const OSS_REVIEW = { choices: [{ message: { role: 'assistant', content: 'analysis 숫자를 본다 {"임시":1} assistantfinal' + JSON.stringify({ flags: [
  { quote: '전년 동월 대비 68.3%', kind: '숫자', problem: '1075t이 68.3% 늘었다면 전년은 약 639t — 원자료와 맞는지 확인', evidence: '', confidence: '중간' },
  { quote: '아직 발표되지 않았다', kind: '최신사실', problem: '기준일 현재 발표 여부 확인 필요(최신 확인 필요)', evidence: '', confidence: '낮음' },
], summary: '계산 1·최신 1' }) }, finish_reason: 'stop' }], usage: { prompt_tokens: 3000, completion_tokens: 2000, total_tokens: 5000 } };
const GEMMA_REVIEW = { choices: [{ message: { content: '```json\n' + JSON.stringify({ flags: [
  { quote: '수입 최대', kind: '단정', problem: '어느 기간 기준 최대인지 근거가 기사에 없다', evidence: '', confidence: '중간' },
], summary: '단정 1' }) + '\n```' }, finish_reason: 'stop' }], usage: { prompt_tokens: 3000, completion_tokens: 900 } };

function aiFetch({ openai = OPENAI_REVIEW, gemini = GEMINI_REVIEW } = {}) {
  const calls = [];
  const fn = async (url, init = {}) => {
    const u = String(url);
    const body = init.body ? JSON.parse(init.body) : null;
    calls.push({ url: u, headers: init.headers ?? {}, body });
    const pick = async (h) => {
      const v = typeof h === 'function' ? await h(body, calls) : h;
      return v instanceof Response ? v : Response.json(v);
    };
    if (u === 'https://api.openai.com/v1/responses') return pick(openai);
    if (u.startsWith('https://generativelanguage.googleapis.com/')) return pick(gemini);
    return new Response('blocked', { status: 599 });
  };
  fn.calls = calls;
  return fn;
}
function fakeAi(handlers = {}) {
  const calls = [];
  const all = { [OSS]: OSS_REVIEW, [GEMMA]: GEMMA_REVIEW, [SCOUT]: { response: '{"flags":[],"summary":"없음"}', usage: { prompt_tokens: 100, completion_tokens: 10 } }, ...handlers };
  return { calls, run: async (model, input) => {
    calls.push({ model, input });
    const h = all[model];
    const v = typeof h === 'function' ? await h(input) : h;
    if (v instanceof Error) throw v;
    if (v === undefined) throw new Error(`5007: No such model ${model}`);
    return v;
  } };
}

async function call(args, { env = {}, fetch = aiFetch(), now = NOW } = {}) {
  const request = new Request(`${ORIGIN}/mcp/${TOKEN}`, { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ jsonrpc: '2.0', id: 1, method: 'tools/call', params: { name: 'cross_check', arguments: args } }) });
  const response = await handleMcp(request, { MCP_ACCESS_TOKEN: TOKEN, ...env }, { fetch, now });
  const body = await response.json();
  return { text: body.result.content[0].text, isError: !!body.result.isError };
}
const KEYS = { OPENAI_API_KEY: OPENAI_KEY, GEMINI_API_KEY: GEMINI_KEY };

test('cross_check는 기자 전용 — 공개 연결 목록에 없다', async () => {
  const list = async (path) => {
    const r = await handleMcp(new Request(ORIGIN + path, { method: 'POST', body: JSON.stringify({ jsonrpc: '2.0', id: 1, method: 'tools/list' }) }),
      { MCP_ACCESS_TOKEN: TOKEN }, { fetch: aiFetch(), now: NOW });
    return (await r.json()).result.tools.map((t) => t.name);
  };
  assert.ok((await list(`/mcp/${TOKEN}`)).includes('cross_check'));
  assert.ok(!(await list('/mcp')).includes('cross_check'));
});

test('status: 무료 모델·키·무료 한도를 보이고, 밖으로 아무것도 보내지 않는다', async () => {
  const fetch = aiFetch();
  const AI = fakeAi();
  const STORE = storeBinding();
  await STORE.addUse('2027-01-02T10', [{ model: 'llama-4-scout-17b-16e-instruct', kind: 'title', calls: 5, ok: 5, quota: 0, tin: 20000, tout: 2000, est: 0 }]);
  await STORE.addUse('2027-01-01T23', [{ model: 'llama-4-scout-17b-16e-instruct', kind: 'title', calls: 1, ok: 1, quota: 0, tin: 900000, tout: 0, est: 0 }]);
  const { text, isError } = await call({}, { env: { STORE, AI }, fetch });
  assert.equal(isError, false);
  assert.match(text, /무료 모델\(Workers AI\): 쓸 수 있음 — gpt-oss gpt-oss-120b · Gemma gemma-4-26b-a4b-it\(막히면 llama-4-scout-17b-16e-instruct\) · 웹 검색 없음/);
  assert.match(text, /유료·선택 키: ChatGPT\(OPENAI_API_KEY\) 미설정 · 제미나이\(GEMINI_API_KEY\) 미설정/);
  // 오늘(UTC 날짜) 것만: 20000×24545/1e6 + 2000×77273/1e6 ≈ 645 — 어제(UTC) 23시 것은 빼고
  assert.match(text, /무료 한도\(오늘 09:00 KST부터\): cross_check 약 0\/3,000뉴런 · 레이더 전체 약 645\/10,000뉴런\(번역 몫 3,000 남김\)/);
  assert.match(text, /오늘 호출: 0\/30회/);
  assert.equal(fetch.calls.length, 0);
  assert.equal(AI.calls.length, 0);
  const bare = await call({}, { env: { STORE: storeBinding() }, fetch });
  assert.match(bare.text, /무료 모델\(Workers AI\): 미설정\(워커 AI 바인딩 없음\)/);
});

test('review 기본(auto)·키 없음: 무료 모델 둘(gpt-oss·Gemma)에 나란히 — 0원, 뉴런 눈금에 남기고 글은 저장 안 함', async () => {
  const STORE = storeBinding();
  const AI = fakeAi();
  const fetch = aiFetch();
  const { text, isError } = await call({ mode: 'review', text: ARTICLE, context: '관세청 HS 850511 11월 1,075,230kg' }, { env: { STORE, AI }, fetch });
  assert.equal(isError, false);
  assert.equal(fetch.calls.length, 0, '유료 API는 부르지 않는다');
  assert.deepEqual(AI.calls.map((c) => c.model).sort(), [GEMMA, OSS].sort());
  const oss = AI.calls.find((c) => c.model === OSS).input;
  const gemma = AI.calls.find((c) => c.model === GEMMA).input;
  assert.equal(oss.max_tokens, 5000);
  assert.equal(gemma.max_completion_tokens, 4000);
  assert.equal(gemma.max_tokens, undefined);
  assert.equal(oss.messages[0].role, 'system');
  assert.match(oss.messages[0].content, /너는 지금 검색할 수 없고, 네 지식은 기준일보다 오래됐을 수 있다/);
  assert.match(oss.messages[1].content, /비밀문장-출고전-기사본문-표식/);
  assert.match(oss.messages[1].content, /관세청 HS 850511/);

  assert.match(text, /→ gpt-oss gpt-oss-120b\(무료\) · Gemma gemma-4-26b-a4b-it\(무료\) \(안 보냄: ChatGPT·제미나이 키 없음\(유료·선택\)\)/);
  assert.match(text, /무료 모델\(gpt-oss·Gemma 등\)은 웹 검색이 없고 지식이 오래됐다/);
  assert.match(text, /\[gpt-oss · gpt-oss-120b · 무료·검색 없음\] 정상 — 후보 2건 · 0초 · 입력 3,000\/출력 2,000 토큰 · 무료 · 약 232뉴런/);
  assert.match(text, /OS1 \(숫자·중간\) "전년 동월 대비 68\.3%"/);
  assert.match(text, /OS2 \(최신사실·낮음\) "아직 발표되지 않았다"/);
  assert.match(text, /\[Gemma · gemma-4-26b-a4b-it · 무료·검색 없음\] 정상 — 후보 1건 · 0초 · 입력 3,000\/출력 900 토큰 · 무료 · 약 52뉴런/);
  assert.match(text, /GM1 \(단정·중간\) "수입 최대"/);
  assert.match(text, /오늘 호출 2\/30회 · 이번 비용 0원 · 무료 모델 약 284뉴런/);
  assert.doesNotMatch(text, /\[ChatGPT/);
  assert.doesNotMatch(text, /임시/);

  const rows = await STORE.aiUse();
  const mine = rows.filter((r) => r.kind === 'cross_check');
  assert.deepEqual(mine.map((r) => [r.model, r.calls, r.ok, r.tin, r.tout]).sort(), [['gemma-4-26b-a4b-it', 1, 1, 3000, 900], ['gpt-oss-120b', 1, 1, 3000, 2000]]);
  assert.equal(rows[0].hour, '2027-01-02T18');
  const blob = await STORE.blob(CC_BLOB);
  assert.ok(blob.includes('"n":"OS1"') && blob.includes('"n":"GM1"'));
  assert.ok(!blob.includes('비밀문장-출고전-기사본문-표식') && !blob.includes('관세청 HS 850511'), '보낸 글·배경은 기록에 남기지 않는다');
  const s = await call({}, { env: { STORE, AI } });
  assert.match(s.text, /cross_check 약 284\/3,000뉴런 · 레이더 전체 약 284\/10,000뉴런/);
  assert.match(s.text, /- gpt-oss: 검토 1번·보도 대조 0번\(정상 1·실패 0\) · 후보·찾은 기사 2건 중 판정 0건 — 맞음 0·헛짚음 0·이미 잡음 0 · 무료 · 약 232뉴런/);
});

test('무료 모델이 이 계정에서 막히면(5018) 다음 모델로 한 번 넘어가고, 한도 소진(4006)은 미확인', async () => {
  const AI = fakeAi({ [GEMMA]: new Error('5018: This account is not allowed to access this model'), [OSS]: new Error('AiError: 4006: you have used up your daily free allocation of 10,000 neurons') });
  const { text, isError } = await call({ mode: 'review', text: ARTICLE }, { env: { STORE: storeBinding(), AI } });
  assert.equal(isError, false, 'Llama로 넘어간 쪽은 정상');
  assert.deepEqual(AI.calls.map((c) => c.model).sort(), [GEMMA, OSS, SCOUT].sort());
  assert.match(text, /\[gpt-oss · gpt-oss-120b · 무료·검색 없음\] Workers AI 무료 한도 소진\(4006\) — 이 AI의 검토는 미확인/);
  assert.match(text, /\[Gemma · llama-4-scout-17b-16e-instruct · 무료·검색 없음\] 정상 — 후보 0건 \(이 AI가 못 찾았다는 뜻 — 오류 없음 판정 아님\) .* · gemma-4-26b-a4b-it 막힘 → 대신 씀/);
  assert.equal(AI.calls.find((c) => c.model === SCOUT).input.max_tokens, 4000);
  const both = fakeAi({ [GEMMA]: new Error('4006 daily free allocation'), [OSS]: new Error('4006 daily free allocation') });
  const fail = await call({ mode: 'review', text: ARTICLE, provider: 'free' }, { env: { STORE: storeBinding(), AI: both } });
  assert.equal(fail.isError, true);
});

test('무료 한도 지키기: 외신 번역 몫(3,000뉴런)을 남기고, cross_check 몫을 넘으면 보내지 않는다', async () => {
  const STORE = storeBinding();
  await STORE.addUse('2027-01-02T12', [{ model: 'llama-4-scout-17b-16e-instruct', kind: 'title', calls: 40, ok: 40, quota: 0, tin: 250000, tout: 20000, est: 0 }]);
  const AI = fakeAi();
  const held = await call({ mode: 'review', text: ARTICLE }, { env: { STORE, AI } });
  assert.equal(held.isError, true);
  assert.match(held.text, /보내지 않음\(외신 번역 몫을 남기려고 — 오늘 레이더 전체 약 7,682\/10,000뉴런\) — 이번에는 아무 데도 보내지 않음\(미확인\)/);
  assert.equal(AI.calls.length, 0);
  // 유료 키가 있으면 무료 모델만 빠지고 유료는 간다
  const fetch = aiFetch();
  const mixed = await call({ mode: 'review', text: ARTICLE }, { env: { STORE, AI, ...KEYS }, fetch });
  assert.equal(mixed.isError, false);
  assert.equal(fetch.calls.length, 2);
  assert.match(mixed.text, /\[gpt-oss · gpt-oss-120b · 무료·검색 없음\] 보내지 않음\(외신 번역 몫을 남기려고/);
  assert.match(mixed.text, /오늘 호출 2\/30회/);
  const small = await call({ mode: 'review', text: ARTICLE }, { env: { STORE: storeBinding(), AI, CROSS_CHECK_NEURONS_MAX: '100' } });
  assert.match(small.text, /보내지 않음\(오늘 cross_check 무료 몫 약 0\/100뉴런 — 이번 어림 \d+\)/);
});

test('review 키가 한쪽(제미나이)만: 무료 둘 + 제미나이, ChatGPT는 "키 없음(선택)"으로만 — 무료 등급 경고', async () => {
  const fetch = aiFetch();
  const AI = fakeAi();
  const { text } = await call({ mode: 'review', text: ARTICLE }, { env: { STORE: storeBinding(), AI, GEMINI_API_KEY: GEMINI_KEY }, fetch });
  assert.equal(fetch.calls.length, 1);
  assert.ok(fetch.calls[0].url.includes('generativelanguage'));
  assert.equal(AI.calls.length, 2);
  assert.match(text, /\(안 보냄: ChatGPT 키 없음\(유료·선택\)\)/);
  assert.match(text, /제미나이 키가 무료 등급이면 보낸 글을 구글이 제품 개선에 쓴다/);
  assert.match(text, /오늘 호출 3\/30회/);
  assert.doesNotMatch(text, /\[ChatGPT/);
});

test('provider=free는 키가 있어도 무료 모델만, provider=both는 ChatGPT·제미나이만(없는 쪽은 미설정으로 밝힘)', async () => {
  const fetch = aiFetch();
  const AI = fakeAi();
  await call({ mode: 'review', text: ARTICLE, provider: 'free' }, { env: { STORE: storeBinding(), AI, ...KEYS }, fetch });
  assert.equal(fetch.calls.length, 0);
  assert.equal(AI.calls.length, 2);
  const both = await call({ mode: 'review', text: ARTICLE, provider: 'both' }, { env: { STORE: storeBinding(), AI, GEMINI_API_KEY: GEMINI_KEY }, fetch });
  assert.equal(AI.calls.length, 2, 'both는 무료 모델을 부르지 않는다');
  assert.match(both.text, /\[ChatGPT · gpt-6\.2-sol\] 미설정 — 워커 비밀값 OPENAI_API_KEY 없음\(보내지 않음, 이 AI의 확인은 미확인\)/);
});

test('review: 유료 키가 있으면 ChatGPT(웹 검색)·제미나이(검색 없음) 요청 모양 — store=false, 키는 결과·기록에 없음', async () => {
  const STORE = storeBinding();
  const fetch = aiFetch();
  const { text, isError } = await call({ mode: 'review', text: ARTICLE, provider: 'both', context: '관세청 HS 850511' }, { env: { STORE, ...KEYS }, fetch });
  assert.equal(isError, false);
  const o = fetch.calls.find((c) => c.url.includes('openai'));
  const g = fetch.calls.find((c) => c.url.includes('generativelanguage'));
  assert.equal(o.body.store, false);
  assert.equal(o.body.model, 'gpt-6.2-sol');
  assert.deepEqual(o.body.tools, [{ type: 'web_search', search_context_size: 'low' }]);
  assert.deepEqual(o.body.include, ['web_search_call.action.sources']);
  assert.equal(o.headers.authorization, `Bearer ${OPENAI_KEY}`);
  assert.match(o.body.input, /기준일\(오늘, 한국 시각\): 2027-01-03/);
  assert.match(o.body.instructions, /웹 검색으로 최신 사실을 확인할 수 있다/);
  assert.match(g.url, /\/v1beta\/models\/gemini-3\.8-flash:generateContent$/);
  assert.equal(g.headers['x-goog-api-key'], GEMINI_KEY);
  assert.equal(g.body.tools, undefined, '제미나이 구글 검색 근거는 붙이지 않는다');
  assert.equal(g.body.generationConfig.responseMimeType, 'application/json');

  assert.match(text, /확인 번호 cc-20270103-0310-[0-9a-f]{4}/);
  assert.match(text, /O1 \(최신사실·높음\) "추가 연장 여부는 아직 발표되지 않았다"/);
  assert.match(text, /O2 \(무게·미표시\) "1075t"/);
  assert.match(text, /G1 \(숫자·중간\) "전년 동월 대비 68\.3%"/);
  assert.match(text, /\[ChatGPT · gpt-6\.2-sol · 웹 검색\] 정상 — 후보 2건 · 0초 · 입력 12,000\/출력 1,500 토큰 · 검색 1번 · 약 \$0\.049/);
  assert.match(text, /\[제미나이 · gemini-3\.8-flash · 검색 없음\] 정상 — 후보 1건 · 0초 · 입력 4,000\/출력 1,300 토큰 · 약 \$0\.016/);
  assert.match(text, /商务部新闻发言人答记者问 — https:\/\/www\.mofcom\.gov\.cn\/a\.html\?utm_source=openai/);
  assert.match(text, /검색 결과 주소 2개/);
  assert.match(text, /오늘 호출 2\/30회 · 이번 비용 약 \$0\.06/);
  assert.doesNotMatch(text, /속으로 생각한 글/);
  assert.ok(!text.includes(OPENAI_KEY) && !text.includes(GEMINI_KEY));
  const blob = await STORE.blob(CC_BLOB);
  assert.ok(!blob.includes('비밀문장-출고전-기사본문-표식') && !blob.includes('관세청 HS 850511'));
  assert.ok(!blob.includes(OPENAI_KEY) && !blob.includes(GEMINI_KEY));
  assert.equal(JSON.parse(blob).usage['2027-01-03'], 2);
});

test('review: 보낼 곳이 하나도 없으면 미설정(오류 0건 아님)', async () => {
  const fetch = aiFetch();
  const { text, isError } = await call({ mode: 'review', text: ARTICLE }, { env: { STORE: storeBinding() }, fetch });
  assert.equal(isError, true);
  assert.match(text, /미설정: gpt-oss 워커 AI 바인딩 없음 · Gemma 워커 AI 바인딩 없음 — 보내지 않음\(미확인, 오류 0건 아님\)/);
  assert.equal(fetch.calls.length, 0);
});

test('review search=false: ChatGPT도 검색 없이(웹 검색 도구 없음)', async () => {
  const fetch = aiFetch();
  await call({ mode: 'review', text: ARTICLE, provider: 'openai', search: false }, { env: { STORE: storeBinding(), ...KEYS }, fetch });
  assert.equal(fetch.calls.length, 1);
  assert.equal(fetch.calls[0].body.tools, undefined);
  assert.match(fetch.calls[0].body.instructions, /너는 지금 검색할 수 없고/);
});

test('coverage: ChatGPT 웹 검색만 — 찾은 기사마다 검색 결과에 있던 주소인지 표시, 제미나이·무료 모델은 안 부른다', async () => {
  const fetch = aiFetch({ openai: OPENAI_COVERAGE });
  const AI = fakeAi();
  const { text, isError } = await call({ mode: 'coverage', text: '현대차 수소버스 2642대 무상수리', provider: 'gemini', days: 90 },
    { env: { STORE: storeBinding(), AI, ...KEYS }, fetch });
  assert.equal(isError, false);
  assert.equal(fetch.calls.length, 1);
  assert.equal(AI.calls.length, 0);
  const o = fetch.calls[0];
  assert.equal(o.body.model, 'gpt-6.1-terra');
  assert.equal(o.body.tools[0].type, 'web_search');
  assert.match(o.body.instructions, /보도 대조 보조/);
  assert.match(o.body.input, /기간: 최근 90일\(오늘 2027-01-03/);
  assert.match(text, /provider=gemini는 보도 대조에 안 씀 — 웹 검색이 있는 ChatGPT만/);
  assert.match(text, /C1 \[같음\] 한국경제 · 2026-12-20 · 현대차, 수소버스 무상수리 — https:\/\/www\.hankyung\.com\/article\/1\/ 〔검색 결과에 있음〕/);
  assert.match(text, /C2 \[관련\] 어느매체 .* 〔검색 결과에 없음 — 주소를 지어냈을 수 있음〕/);
  assert.match(text, /검색어: 현대차 수소버스 무상수리 · 일렉시티 수소 2642대/);
  assert.match(text, /검색하지 못한 범위: 유료 기사/);
  assert.match(text, /검색 2번/);
  assert.match(text, /못 찾음\(0건\)은 미보도 증거가 아니다/);
});

test('coverage: ChatGPT 키가 없으면 무료로는 news_check를 쓰라고 안내(무료 모델로 보도 대조하지 않음)', async () => {
  const AI = fakeAi();
  const { text, isError } = await call({ mode: 'coverage', text: '어떤 사실' }, { env: { STORE: storeBinding(), AI, GEMINI_API_KEY: GEMINI_KEY } });
  assert.equal(isError, true);
  assert.match(text, /미설정: ChatGPT 워커 비밀값 OPENAI_API_KEY 없음 .* 무료로는 news_check\(네이버·빙·\[단독\] 색인\)를 쓴다/);
  assert.equal(AI.calls.length, 0);
});

test('coverage: 0건은 "못 찾음 — 미보도 증거 아님"', async () => {
  const empty = { output: [{ type: 'message', content: [{ type: 'output_text', text: '{"found":[],"queries":["a"],"summary":"없음"}' }] }], usage: { input_tokens: 10, output_tokens: 5 } };
  const { text } = await call({ mode: 'coverage', text: '어떤 사실' }, { env: { STORE: storeBinding(), OPENAI_API_KEY: OPENAI_KEY }, fetch: aiFetch({ openai: empty }) });
  assert.match(text, /찾은 기사 0건 \(못 찾음 — 미보도 증거 아님\)/);
});

test('실패: HTTP 401(키 가림)·시간 초과 — 모두 실패면 isError, 미확인', async () => {
  const fetch = aiFetch({
    openai: new Response(JSON.stringify({ error: { message: 'Incorrect API key provided: sk-test-op***7890. You can find your API key at https://platform.openai.com/account/api-keys.', code: 'invalid_api_key' } }), { status: 401 }),
    gemini: () => { throw new DOMException('The operation was aborted due to timeout', 'TimeoutError'); },
  });
  const { text, isError } = await call({ mode: 'review', text: ARTICLE, provider: 'both' }, { env: { STORE: storeBinding(), ...KEYS }, fetch });
  assert.equal(isError, true);
  assert.match(text, /\[ChatGPT · gpt-6\.2-sol · 웹 검색\] 실패\(HTTP 401 — 키가 틀렸거나 권한 없음: Incorrect API key provided: \[키\]/);
  assert.match(text, /\[제미나이 · gemini-3\.8-flash · 검색 없음\] 시간 초과\(60초\) — 이 AI의 검토는 미확인/);
  assert.doesNotMatch(text, /sk-test/);
});

test('형식 어긋남: JSON이 아니면 받은 글 앞부분만 보이고 후보로 세지 않는다', async () => {
  const bad = { candidates: [{ content: { parts: [{ text: '이 기사는 전반적으로 괜찮습니다.' }] }, finishReason: 'STOP' }], usageMetadata: { promptTokenCount: 100, candidatesTokenCount: 20 } };
  const { text, isError } = await call({ mode: 'review', text: ARTICLE, provider: 'gemini' }, { env: { STORE: storeBinding(), ...KEYS }, fetch: aiFetch({ gemini: bad }) });
  assert.equal(isError, true);
  assert.match(text, /형식 어긋남\(JSON 아님\) — 이 AI의 검토는 미확인/);
  assert.match(text, /받은 글\(형식 어긋남, 앞부분\): 이 기사는 전반적으로 괜찮습니다\./);
  const cut = { candidates: [{ content: { parts: [{ text: '{"flags":[{"quote":"잘린' }] }, finishReason: 'MAX_TOKENS' }], usageMetadata: {} };
  const second = await call({ mode: 'review', text: ARTICLE, provider: 'gemini' }, { env: { STORE: storeBinding(), ...KEYS }, fetch: aiFetch({ gemini: cut }) });
  assert.match(second.text, /형식 어긋남\(응답이 잘림: max_tokens\)/);
  const ossCut = fakeAi({ [OSS]: { choices: [{ message: { content: '{"flags":[{"quote":"잘' }, finish_reason: 'length' }] } });
  const third = await call({ mode: 'review', text: ARTICLE, provider: 'free' }, { env: { STORE: storeBinding(), AI: ossCut } });
  assert.match(third.text, /\[gpt-oss · gpt-oss-120b · 무료·검색 없음\] 형식 어긋남\(응답이 잘림: max_tokens\)/);
  assert.match(third.text, /입력 \d[\d,]*\/출력 \d+ 토큰\(글자 수 어림\)/);
});

test('OpenAI가 추론 세기(reasoning.effort)를 거절하면 빼고 한 번만 다시 보낸다', async () => {
  const fetch = aiFetch({ openai: (body) => (body.reasoning
    ? new Response(JSON.stringify({ error: { message: "Unsupported parameter: 'reasoning.effort' is not supported with this model." } }), { status: 400 })
    : OPENAI_REVIEW) });
  const { text } = await call({ mode: 'review', text: ARTICLE, provider: 'openai' }, { env: { STORE: storeBinding(), ...KEYS }, fetch });
  assert.equal(fetch.calls.length, 2);
  assert.ok(fetch.calls[0].body.reasoning && !fetch.calls[1].body.reasoning);
  assert.match(text, /정상 — 후보 2건/);
  assert.match(text, /오늘 호출 1\/30회/);
});

test('하루 상한: 넘으면 보내지 않는다(미확인), 한국 날짜가 바뀌면 다시 센다', async () => {
  const STORE = storeBinding();
  const AI = fakeAi();
  const env = { STORE, AI, CROSS_CHECK_DAILY_MAX: '3' };
  assert.equal((await call({ mode: 'review', text: ARTICLE }, { env })).isError, false);
  const over = await call({ mode: 'review', text: ARTICLE }, { env });
  assert.equal(over.isError, true);
  assert.match(over.text, /하루 상한: 오늘 2\/3회 — 이번 2회를 보내지 않음\(미확인\)/);
  assert.equal(AI.calls.length, 2);
  const next = await call({ mode: 'review', text: ARTICLE }, { env, now: new Date('2027-01-03T15:30:00Z') });
  assert.equal(next.isError, false);
  assert.match(next.text, /오늘 호출 2\/3회/);
});

test('글이 2만 자를 넘거나 비면 보내지 않는다', async () => {
  const AI = fakeAi();
  const long = await call({ mode: 'review', text: '가'.repeat(20001) }, { env: { STORE: storeBinding(), AI } });
  assert.equal(long.isError, true);
  assert.match(long.text, /20,001자 — 한 번에 20,000자까지/);
  const empty = await call({ mode: 'coverage', text: '  ' }, { env: { STORE: storeBinding(), AI } });
  assert.match(empty.text, /text가 비었다/);
  assert.equal(AI.calls.length, 0);
});

test('verdict: 후보마다 판정을 남기고 status가 적중률을 센다', async () => {
  const STORE = storeBinding();
  const AI = fakeAi();
  const env = { STORE, AI };
  const first = await call({ mode: 'review', text: ARTICLE }, { env });
  const id = /확인 번호 (cc-[0-9-]+-[0-9a-f]{4})/.exec(first.text)[1];
  const v = await call({ mode: 'verdict', check_id: id, verdicts: [
    { item: 'os1', verdict: '맞음', note: '계산 확인' }, { item: 'GM1', verdict: '헛짚음' }, { item: 'X9', verdict: '맞음' }] }, { env });
  assert.equal(v.isError, false);
  assert.match(v.text, new RegExp(`판정 기록 ${id}: OS1 맞음 · GM1 헛짚음 · 건너뜀 X9`));
  assert.match(v.text, /남은 미판정: OS2/);
  const none = await call({ mode: 'verdict', check_id: 'cc-없음', verdicts: [{ item: 'OS1', verdict: '맞음' }] }, { env });
  assert.equal(none.isError, true);
  const s = await call({ mode: 'status' }, { env });
  assert.match(s.text, /- gpt-oss: 검토 1번·보도 대조 0번\(정상 1·실패 0\) · 후보·찾은 기사 2건 중 판정 1건 — 맞음 1·헛짚음 0·이미 잡음 0 → 새로 잡은 비율\(맞음\/판정\) 1\/1/);
  assert.match(s.text, /- Gemma: 검토 1번·보도 대조 0번\(정상 1·실패 0\) · 후보·찾은 기사 1건 중 판정 1건 — 맞음 0·헛짚음 1·이미 잡음 0 → 새로 잡은 비율\(맞음\/판정\) 0\/1/);
  assert.match(s.text, /- ChatGPT: 기록 없음/);
  assert.match(s.text, new RegExp(`판정 안 한 후보\\(mode=verdict로 남긴다\\):\\n- ${id}: OS2`));
});

test('모델 이름은 워커 변수로 바꿀 수 있고, 이상한 값은 기본값', () => {
  assert.deepEqual(ccModels({}), { openai: 'gpt-6.2-sol', openaiCoverage: 'gpt-6.1-terra', gemini: 'gemini-3.8-flash' });
  assert.equal(ccModels({ OPENAI_MODEL: ' gpt-6-luna ' }).openai, 'gpt-6-luna');
  assert.equal(ccModels({ GEMINI_MODEL: 'bad model!' }).gemini, 'gemini-3.8-flash');
  assert.deepEqual(freeModels({}, 'gemma'), [GEMMA, SCOUT]);
  assert.deepEqual(freeModels({ WORKERS_GEMMA_MODEL: '@cf/mistralai/mistral-small-3.1-24b-instruct' }, 'gemma'), ['@cf/mistralai/mistral-small-3.1-24b-instruct', GEMMA, SCOUT]);
  assert.deepEqual(freeModels({ WORKERS_OSS_MODEL: 'gpt-oss-120b' }, 'oss'), [OSS, '@cf/openai/gpt-oss-20b'], '@cf/… 꼴만 받는다');
  assert.equal(costUsd('unknown-model', 100, 100), null);
  assert.ok(Math.abs(costUsd('gpt-6.1-terra', 1e6, 1e6, 2) - 6.02) < 1e-9);
  assert.ok(Math.abs(neuronsOf(OSS, 1e6, 1e6) - 100000) < 1e-6);
  assert.equal(neuronsOf('@cf/x/unknown', 1, 1), null);
});

test('도움 함수: 느슨한 JSON·주소 같음·키 지우기·응답 읽기', () => {
  assert.deepEqual(parseJsonLoose('```json\n{"a":1}\n```'), { a: 1 });
  assert.deepEqual(parseJsonLoose('결과입니다: {"a":[1,2]} 끝'), { a: [1, 2] });
  assert.deepEqual(parseJsonLoose('<think>{"x":0} 생각</think>{"a":2}'), { a: 2 });
  assert.deepEqual(parseJsonLoose('analysis {"x":0} assistantfinal{"a":3}'), { a: 3 });
  assert.equal(parseJsonLoose('[1,2]'), null);
  assert.equal(parseJsonLoose('그냥 글'), null);
  assert.equal(urlKey('https://www.hankyung.com/article/1/?utm_source=openai#x'), urlKey('https://hankyung.com/article/1'));
  assert.notEqual(urlKey('https://a.com/x?id=1'), urlKey('https://a.com/x?id=2'));
  assert.equal(urlKey('javascript:alert(1)'), '');
  assert.equal(scrub(`키 ${OPENAI_KEY} 와 ${GEMINI_KEY}`, KEYS), '키 [키] 와 [키]');
  assert.equal(scrub('provided: sk-abc***wxyz'), 'provided: [키]');
  const o = readOpenAI(OPENAI_REVIEW);
  assert.equal(o.searches, 1);
  assert.equal(o.cites.length, 1);
  assert.deepEqual(o.sources, ['https://www.mofcom.gov.cn/a.html', 'https://example.com/b']);
  const g = readGemini(GEMINI_REVIEW);
  assert.equal(g.inTok, 4000);
  assert.equal(g.outTok, 1300);
  assert.doesNotMatch(g.text, /속으로/);
  assert.equal(readWorkers({ response: '{"a":1}', usage: { prompt_tokens: 5, completion_tokens: 2 } }).text, '{"a":1}');
  assert.equal(readWorkers({ choices: [{ message: { content: [{ type: 'text', text: '{"b"' }, { type: 'text', text: ':1}' }] } }] }).text, '{"b":1}');
  assert.equal(readWorkers({ output: [{ type: 'message', content: [{ type: 'output_text', text: '{"c":1}' }] }], usage: { input_tokens: 3, output_tokens: 4 } }).outTok, 4);
  const est = readWorkers({ response: '가나다' }, '가나다라마바');
  assert.equal(est.est, true);
  assert.equal(est.inTok, 4);
});

test('probe=true(배포 뒤 점검) 기록은 사용량엔 들어가고 적중률·미판정 목록에선 빠진다', async () => {
  const STORE = storeBinding();
  const env = { STORE, AI: fakeAi() };
  const r = await call({ mode: 'review', text: '[가상 기사] 점검용', provider: 'free', probe: true }, { env });
  assert.equal(r.isError, false);
  const s = await call({ mode: 'status' }, { env });
  assert.match(s.text, /오늘 호출: 2\/30회/);
  assert.match(s.text, /확인 0번\(배포 뒤 점검 1번은 뺌\)/);
  assert.match(s.text, /- gpt-oss: 기록 없음/);
  assert.doesNotMatch(s.text, /판정 안 한 후보/);
});
