// 다른 AI 교차 확인(cross_check, 2027-01-03) 오프라인 시험 — OpenAI·제미나이 응답은 가짜다(실제 API를 부르지 않는다).
import test from 'node:test';
import assert from 'node:assert/strict';
import { DatabaseSync } from 'node:sqlite';
import { handleMcp } from '../cloudflare/mcp.mjs';
import { RadarStore } from '../cloudflare/store.mjs';
import { CC_BLOB, ccModels, costUsd, parseJsonLoose, readGemini, readOpenAI, scrub, urlKey } from '../cloudflare/cross_check.mjs';

const ORIGIN = 'https://seoul-reporting-radar.shhong9173.workers.dev';
const TOKEN = 'test-token-0123456789abcdef';
const NOW = new Date('2027-01-02T18:10:00Z'); // 2027-01-03 03:10 KST
const OPENAI_KEY = 'sk-test-openai-key-1234567890';
const GEMINI_KEY = 'AIzaTestGeminiKey1234567890abcdef';
const ARTICLE = '희토류 1월 시한 앞 금속 영구자석 수입 최대. 비밀문장-출고전-기사본문-표식. 추가 연장 여부는 아직 발표되지 않았다. 11월 수입은 1075t으로 전년 동월 대비 68.3% 늘었다.';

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
  const binding = { idFromName: (n) => n, get: () => ({ fetch: (url, init) => store.fetch(new Request(url, init)) }) };
  binding.blob = async (name) => {
    const r = await store.fetch(new Request('https://store.internal/op', { method: 'POST', body: JSON.stringify({ action: 'blobs.get', args: { name } }) }));
    return (await r.json()).row?.body ?? null;
  };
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

test('status: 키가 없으면 미설정, 밖으로 아무것도 보내지 않는다', async () => {
  const fetch = aiFetch();
  const { text, isError } = await call({}, { env: { STORE: storeBinding() }, fetch });
  assert.equal(isError, false);
  assert.match(text, /ChatGPT\(OPENAI_API_KEY\) 미설정 · 제미나이\(GEMINI_API_KEY\) 미설정/);
  assert.match(text, /오늘 호출: 0\/30회/);
  assert.match(text, /기사 검토 gpt-6\.2-sol\(웹 검색\)·gemini-3\.8-flash\(검색 없음\) \/ 보도 대조 gpt-6\.1-terra/);
  assert.equal(fetch.calls.length, 0);
});

test('review: 키가 하나도 없으면 보내지 않고 미설정(오류 0건 아님)', async () => {
  const fetch = aiFetch();
  const { text, isError } = await call({ mode: 'review', text: ARTICLE }, { env: { STORE: storeBinding() }, fetch });
  assert.equal(isError, true);
  assert.match(text, /미설정: ChatGPT 키\(OPENAI_API_KEY\) 없음 · 제미나이 키\(GEMINI_API_KEY\) 없음/);
  assert.match(text, /오류 0건 아님/);
  assert.equal(fetch.calls.length, 0);
});

test('review: 두 AI에 나란히 보내고 후보를 O·G 번호로, 키·글은 결과와 기록에 없다', async () => {
  const STORE = storeBinding();
  const fetch = aiFetch();
  const { text, isError } = await call({ mode: 'review', text: ARTICLE, context: '관세청 HS 850511 11월 1,075,230kg' }, { env: { STORE, ...KEYS }, fetch });
  assert.equal(isError, false);
  const o = fetch.calls.find((c) => c.url.includes('openai'));
  const g = fetch.calls.find((c) => c.url.includes('generativelanguage'));
  assert.equal(o.body.store, false);
  assert.equal(o.body.model, 'gpt-6.2-sol');
  assert.deepEqual(o.body.tools, [{ type: 'web_search', search_context_size: 'low' }]);
  assert.deepEqual(o.body.include, ['web_search_call.action.sources']);
  assert.equal(o.headers.authorization, `Bearer ${OPENAI_KEY}`);
  assert.match(o.body.input, /비밀문장-출고전-기사본문-표식/);
  assert.match(o.body.input, /기준일\(오늘, 한국 시각\): 2027-01-03/);
  assert.match(o.body.instructions, /웹 검색으로 최신 사실을 확인할 수 있다/);
  assert.match(g.url, /\/v1beta\/models\/gemini-3\.8-flash:generateContent$/);
  assert.equal(g.headers['x-goog-api-key'], GEMINI_KEY);
  assert.equal(g.body.tools, undefined, '제미나이 구글 검색 근거는 붙이지 않는다');
  assert.equal(g.body.generationConfig.responseMimeType, 'application/json');
  assert.match(g.body.systemInstruction.parts[0].text, /너는 지금 검색할 수 없다/);

  assert.match(text, /확인 번호 cc-20270103-0310-[0-9a-f]{4}/);
  assert.match(text, /O1 \(최신사실·높음\) "추가 연장 여부는 아직 발표되지 않았다"/);
  assert.match(text, /O2 \(무게·미표시\) "1075t"/);
  assert.match(text, /G1 \(숫자·중간\) "전년 동월 대비 68\.3%"/);
  assert.match(text, /\[ChatGPT · gpt-6\.2-sol · 웹 검색\] 정상 — 후보 2건 · 0초 · 입력 12,000\/출력 1,500 토큰 · 검색 1번 · 약 \$0\.049/);
  assert.match(text, /\[제미나이 · gemini-3\.8-flash · 검색 없음\] 정상 — 후보 1건 · 0초 · 입력 4,000\/출력 1,300 토큰 · 약 \$0\.016/);
  assert.match(text, /商务部新闻发言人答记者问 — https:\/\/www\.mofcom\.gov\.cn\/a\.html\?utm_source=openai/);
  assert.match(text, /검색 결과 주소 2개/);
  assert.match(text, /오늘 호출 2\/30회/);
  assert.doesNotMatch(text, /속으로 생각한 글/);
  assert.ok(!text.includes(OPENAI_KEY) && !text.includes(GEMINI_KEY));

  const blob = await STORE.blob(CC_BLOB);
  assert.ok(blob.includes('"n":"O1"') && blob.includes('"n":"G1"'));
  assert.ok(!blob.includes('비밀문장-출고전-기사본문-표식'), '보낸 글은 기록에 남기지 않는다');
  assert.ok(!blob.includes('관세청 HS 850511'), '배경 글도 남기지 않는다');
  assert.ok(!blob.includes(OPENAI_KEY) && !blob.includes(GEMINI_KEY));
  assert.equal(JSON.parse(blob).usage['2027-01-03'], 2);
});

test('review: 키가 한쪽만 있으면 그쪽만 보내고 다른 쪽은 미설정으로 밝힌다', async () => {
  const fetch = aiFetch();
  const { text, isError } = await call({ mode: 'review', text: ARTICLE }, { env: { STORE: storeBinding(), GEMINI_API_KEY: GEMINI_KEY }, fetch });
  assert.equal(isError, false);
  assert.equal(fetch.calls.length, 1);
  assert.ok(fetch.calls[0].url.includes('generativelanguage'));
  assert.match(text, /안 보냄: ChatGPT 키 미설정/);
  assert.match(text, /\[ChatGPT · gpt-6\.2-sol\] 미설정 — 워커 비밀값 OPENAI_API_KEY 없음/);
  assert.match(text, /오늘 호출 1\/30회/);
});

test('review search=false: ChatGPT도 검색 없이(웹 검색 도구 없음)', async () => {
  const fetch = aiFetch();
  await call({ mode: 'review', text: ARTICLE, provider: 'openai', search: false }, { env: { STORE: storeBinding(), ...KEYS }, fetch });
  assert.equal(fetch.calls.length, 1);
  assert.equal(fetch.calls[0].body.tools, undefined);
  assert.match(fetch.calls[0].body.instructions, /너는 지금 검색할 수 없다/);
});

test('coverage: ChatGPT 웹 검색만 — 찾은 기사마다 검색 결과에 있던 주소인지 표시, 제미나이는 안 부른다', async () => {
  const fetch = aiFetch({ openai: OPENAI_COVERAGE });
  const { text, isError } = await call({ mode: 'coverage', text: '현대차 수소버스 2642대 무상수리', provider: 'gemini', days: 90 },
    { env: { STORE: storeBinding(), ...KEYS }, fetch });
  assert.equal(isError, false);
  assert.equal(fetch.calls.length, 1);
  const o = fetch.calls[0];
  assert.equal(o.body.model, 'gpt-6.1-terra');
  assert.equal(o.body.tools[0].type, 'web_search');
  assert.match(o.body.instructions, /보도 대조 보조/);
  assert.match(o.body.input, /기간: 최근 90일\(오늘 2027-01-03/);
  assert.match(text, /provider=gemini는 보도 대조에 안 씀/);
  assert.match(text, /C1 \[같음\] 한국경제 · 2026-12-20 · 현대차, 수소버스 무상수리 — https:\/\/www\.hankyung\.com\/article\/1\/ 〔검색 결과에 있음〕/);
  assert.match(text, /C2 \[관련\] 어느매체 .* 〔검색 결과에 없음 — 주소를 지어냈을 수 있음〕/);
  assert.match(text, /검색어: 현대차 수소버스 무상수리 · 일렉시티 수소 2642대/);
  assert.match(text, /검색하지 못한 범위: 유료 기사/);
  assert.match(text, /검색 2번/);
  assert.match(text, /못 찾음\(0건\)은 미보도 증거가 아니다/);
});

test('coverage: 0건은 "못 찾음 — 미보도 증거 아님"', async () => {
  const empty = { output: [{ type: 'message', content: [{ type: 'output_text', text: '{"found":[],"queries":["a"],"summary":"없음"}' }] }], usage: { input_tokens: 10, output_tokens: 5 } };
  const { text } = await call({ mode: 'coverage', text: '어떤 사실' }, { env: { STORE: storeBinding(), OPENAI_API_KEY: OPENAI_KEY }, fetch: aiFetch({ openai: empty }) });
  assert.match(text, /찾은 기사 0건 \(못 찾음 — 미보도 증거 아님\)/);
});

test('실패: HTTP 401(키 가림)·시간 초과 — 둘 다 실패면 isError, 미확인', async () => {
  const fetch = aiFetch({
    openai: new Response(JSON.stringify({ error: { message: 'Incorrect API key provided: sk-test-op***7890. You can find your API key at https://platform.openai.com/account/api-keys.', code: 'invalid_api_key' } }), { status: 401 }),
    gemini: () => { throw new DOMException('The operation was aborted due to timeout', 'TimeoutError'); },
  });
  const { text, isError } = await call({ mode: 'review', text: ARTICLE }, { env: { STORE: storeBinding(), ...KEYS }, fetch });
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

test('하루 상한: 넘으면 보내지 않는다(미확인)', async () => {
  const STORE = storeBinding();
  const fetch = aiFetch();
  const env = { STORE, ...KEYS, CROSS_CHECK_DAILY_MAX: '3' };
  assert.equal((await call({ mode: 'review', text: ARTICLE }, { env, fetch })).isError, false);
  const over = await call({ mode: 'review', text: ARTICLE }, { env, fetch });
  assert.equal(over.isError, true);
  assert.match(over.text, /하루 상한: 오늘 2\/3회 — 이번 2회를 보내지 않음\(미확인\)/);
  assert.equal(fetch.calls.length, 2);
  // 한국 날짜가 바뀌면 다시 센다
  const next = await call({ mode: 'review', text: ARTICLE }, { env, fetch, now: new Date('2027-01-03T15:30:00Z') });
  assert.equal(next.isError, false);
  assert.match(next.text, /오늘 호출 2\/3회/);
});

test('글이 2만 자를 넘거나 비면 보내지 않는다', async () => {
  const fetch = aiFetch();
  const long = await call({ mode: 'review', text: '가'.repeat(20001) }, { env: { STORE: storeBinding(), ...KEYS }, fetch });
  assert.equal(long.isError, true);
  assert.match(long.text, /20,001자 — 한 번에 20,000자까지/);
  const empty = await call({ mode: 'coverage', text: '  ' }, { env: { STORE: storeBinding(), ...KEYS }, fetch });
  assert.match(empty.text, /text가 비었다/);
  assert.equal(fetch.calls.length, 0);
});

test('verdict: 후보마다 판정을 남기고 status가 적중률을 센다', async () => {
  const STORE = storeBinding();
  const env = { STORE, ...KEYS };
  const first = await call({ mode: 'review', text: ARTICLE }, { env, fetch: aiFetch() });
  const id = /확인 번호 (cc-[0-9-]+-[0-9a-f]{4})/.exec(first.text)[1];
  const v = await call({ mode: 'verdict', check_id: id, verdicts: [
    { item: 'o1', verdict: '맞음', note: '17일 상무부 발언 놓침' }, { item: 'G1', verdict: '헛짚음' }, { item: 'X9', verdict: '맞음' }] }, { env });
  assert.equal(v.isError, false);
  assert.match(v.text, new RegExp(`판정 기록 ${id}: O1 맞음 · G1 헛짚음 · 건너뜀 X9`));
  assert.match(v.text, /남은 미판정: O2/);
  const none = await call({ mode: 'verdict', check_id: 'cc-없음', verdicts: [{ item: 'O1', verdict: '맞음' }] }, { env });
  assert.equal(none.isError, true);
  const s = await call({ mode: 'status' }, { env });
  assert.match(s.text, /키: ChatGPT\(OPENAI_API_KEY\) 설정됨 · 제미나이\(GEMINI_API_KEY\) 설정됨/);
  assert.match(s.text, /오늘 호출: 2\/30회/);
  assert.match(s.text, /- ChatGPT: 검토 1번·보도 대조 0번\(정상 1·실패 0\) · 후보·찾은 기사 2건 중 판정 1건 — 맞음 1·헛짚음 0·이미 잡음 0 → 새로 잡은 비율\(맞음\/판정\) 1\/1/);
  assert.match(s.text, /- 제미나이: 검토 1번·보도 대조 0번\(정상 1·실패 0\) · 후보·찾은 기사 1건 중 판정 1건 — 맞음 0·헛짚음 1·이미 잡음 0 → 새로 잡은 비율\(맞음\/판정\) 0\/1/);
  assert.match(s.text, new RegExp(`판정 안 한 후보\\(mode=verdict로 남긴다\\):\\n- ${id}: O2`));
});

test('모델 이름은 워커 변수로 바꿀 수 있고, 이상한 값은 기본값', () => {
  assert.deepEqual(ccModels({}), { openai: 'gpt-6.2-sol', openaiCoverage: 'gpt-6.1-terra', gemini: 'gemini-3.8-flash' });
  assert.equal(ccModels({ OPENAI_MODEL: ' gpt-6-luna ' }).openai, 'gpt-6-luna');
  assert.equal(ccModels({ GEMINI_MODEL: 'bad model!' }).gemini, 'gemini-3.8-flash');
  assert.equal(costUsd('unknown-model', 100, 100), null);
  assert.ok(Math.abs(costUsd('gpt-6.1-terra', 1e6, 1e6, 2) - 6.02) < 1e-9);
});

test('도움 함수: 느슨한 JSON·주소 같음·키 지우기·응답 읽기', () => {
  assert.deepEqual(parseJsonLoose('```json\n{"a":1}\n```'), { a: 1 });
  assert.deepEqual(parseJsonLoose('결과입니다: {"a":[1,2]} 끝'), { a: [1, 2] });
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
});
