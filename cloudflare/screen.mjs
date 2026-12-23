// Scoop screening results: written by GitHub Actions through a bearer-token ingest,
// read only through the private connector path. Never in the public repo or Pages.
import { storeOp, storeParsed, storeRaw, storeRawPut } from './store.mjs';
import { clampInt, hasQuery, kstStamp, safeEqual, textResult } from './common.mjs';

const MAX_BODY = 2_000_000;
const VERDICTS = ['미보도 후보', '관련 보도 있음', '미확인', '같은 수치 선행'];

// Private feeds written by GitHub Actions (bearer = MCP_ACCESS_TOKEN). GET returns the last stored
// document so a collector can diff against its own previous private state.
export const FEEDS = {
  'scoop-screen': { blob: 'scoop_screen', schema: 'scoop_screen/v1', list: 'candidates' },
  'us-comments': { blob: 'us_comments', schema: 'us_comments/v1', list: 'items' },
  // USTR 의견서 속 한국·출입 업종(ustr_comments_watch.py, 11-15): 다른 단체·기업이 USTR에 낸 의견서 첨부 본문의 한국 대목
  'ustr-comments': { blob: 'ustr_comments', schema: 'ustr_comments/v1', list: 'items' },
  // 영국 정부 무역구제 고시(uk_trade_notices_watch.py, 11-19): gov.uk 모음의 한국산 고시 — 국무장관 결정·업체별 세율
  'uk-trade-notices': { blob: 'uk_trade_notices', schema: 'uk_trade_notices/v1', list: 'notices' },
  'th-trade-remedy': { blob: 'th_trade_remedy', schema: 'th_trade_remedy/v1', list: 'cases' },
  // 노르웨이 국부펀드(NBIM) 의결권(nbim_votes_watch.py, 12-01): 출입처 주총 안건별 회사 권고와 다른 표·반대 사유
  'nbim-votes': { blob: 'nbim_votes', schema: 'nbim_votes/v1', list: 'meetings' },
  // 일본 무역구제 공고(jp_trade_remedy_watch.py, 11-21): 재무성 반덤핑·상계관세·긴급관세 결정 목록의 한국산 공고
  'jp-trade-remedy': { blob: 'jp_trade_remedy', schema: 'jp_trade_remedy/v1', list: 'entries' },
  'cn-trade-remedy': { blob: 'cn_trade_remedy', schema: 'cn_trade_remedy/v1', list: 'entries' },
  'us-lobbying': { blob: 'us_lobbying', schema: 'us_lobbying/v1', list: 'items' },
  // 통합환경허가 정보공개(ieps_permit_watch.py, 11-21): 국립환경과학원 게시판의 출입처 사업장 통합허가·변경허가 공개
  'ieps-permits': { blob: 'ieps_permits', schema: 'ieps_permits/v1', list: 'items' },
  // 유럽 공장 환경영향평가(eu_site_permit_watch.py, 12-07): 슬로바키아 질리나 지방청 EIA 게시 목록의 출입처 신청(기아·현대모비스 슬로바키아 공장)
  'eu-site-permits': { blob: 'eu_site_permits', schema: 'eu_site_permits/v1', list: 'notices' },
  // 해외 기업결합 심사 공개 목록(overseas_merger_watch.py, 12-08): 중국 지방 시장감독국(베이징·산시) 간이 사건 공시의 출입처 사건
  'overseas-mergers': { blob: 'overseas_mergers', schema: 'overseas_mergers/v1', list: 'notices' },
  // 해외 법인 경영진 페이지(leadership_watch.py, 12-10): 출입처 해외 법인·자회사 공식 경영진·이사회 페이지의 이름·직함(페이지마다 현재 명단)과 변화
  'leadership-watch': { blob: 'leadership_watch', schema: 'leadership_watch/v1', list: 'pages' },
  // 나라장터 부정당제재(g2b_sanction_watch.py, 11-29): 출입처 사업자번호로 조회한 '지금 유효한' 입찰참가자격 제한 줄(받은 칸 그대로)
  'procurement-sanctions': { blob: 'procurement_sanctions', schema: 'procurement_sanctions/v1', list: 'companies' },
  // EU 관보 무역구제(eu_trade_defence_watch.py, 11-19): 한국산 규정·공고와 출입처 해외 법인이 수출자로 나온 확정·잠정 관세 규정
  'eu-trade-defence': { blob: 'eu_trade_defence', schema: 'eu_trade_defence/v1', list: 'records' },
  'page-watch': { blob: 'page_watch', schema: 'page_watch/v1', list: 'pages' },
  'partner-filings': { blob: 'partner_filings', schema: 'partner_filings/v1', list: 'items' },
  'trade-remedy': { blob: 'trade_remedy', schema: 'trade_remedy/v1', list: 'quotas' },
  'us-litigation': { blob: 'us_litigation', schema: 'us_litigation/v1', list: 'cases' },
  'kr-official': { blob: 'kr_official', schema: 'kr_official/v1', list: 'factories' },
  'kr-signals': { blob: 'kr_signals', schema: 'kr_signals/v1', list: 'prices' },
  'kr-stats': { blob: 'kr_stats', schema: 'kr_stats/v1', list: 'series' },
  trademarks: { blob: 'trademarks', schema: 'trademarks/v1', list: 'filings' },
  'assembly-bills': { blob: 'assembly_bills', schema: 'assembly_bills/v1', list: 'bills' },
  'radar-check': { blob: 'radar_check', schema: 'radar_check/v1', list: 'items' },
  // 구글 뉴스 GitHub 경유 조회(11-12): Worker가 맡긴 낱말(기자 전용, GitHub 로그·입력값엔 안 남김)과 GitHub가 받아 온 결과
  'google-relay-pending': { blob: 'google_relay_pending', schema: 'google_relay_pending/v1', list: 'pending' },
  'google-relay': { blob: 'google_relay', schema: 'google_relay/v1', list: 'results' },
  'us-recalls': { blob: 'us_recalls', schema: 'us_recalls/v1', list: 'recalls' },
  'reverse-check': { blob: 'reverse_check', schema: 'reverse_check/v1', list: 'articles' },
  'us-epa': { blob: 'us_epa', schema: 'us_epa/v1', list: 'vehicles' },
  'us-osha': { blob: 'us_osha', schema: 'us_osha/v1', list: 'inspections' },
  'us-state-env': { blob: 'us_state_env', schema: 'us_state_env/v1', list: 'notices' },
  'kr-labor': { blob: 'kr_labor', schema: 'kr_labor/v1', list: 'notices' },
  'india-filings': { blob: 'india_filings', schema: 'india_filings/v1', list: 'filings' },
  'dart-counterparty': { blob: 'dart_counterparty', schema: 'dart_counterparty/v1', list: 'items' },
  'union-notices': { blob: 'union_notices', schema: 'union_notices/v1', list: 'posts' },
  'council-minutes': { blob: 'council_minutes', schema: 'council_minutes/v1', list: 'items' },
  'assembly-minutes': { blob: 'assembly_minutes', schema: 'assembly_minutes/v1', list: 'items' },
  'my-articles': { blob: 'my_articles', schema: 'my_articles/v1', list: 'articles' },
  'governance': { blob: 'governance', schema: 'governance/v1', list: 'items' },
  'kr-fuel': { blob: 'kr_fuel', schema: 'kr_fuel/v1', list: 'vehicles' },
  'overseas-awards': { blob: 'overseas_awards', schema: 'overseas_awards/v1', list: 'items' },
  'kr-local': { blob: 'kr_local', schema: 'kr_local/v1', list: 'items' },
  'kr-insolvency': { blob: 'kr_insolvency', schema: 'kr_insolvency/v1', list: 'events' },
  'kr-energy': { blob: 'kr_energy', schema: 'kr_energy/v1', list: 'items' },
  'kr-building': { blob: 'kr_building', schema: 'kr_building/v1', list: 'permits' },
  'overseas-registry': { blob: 'overseas_registry', schema: 'overseas_registry/v1', list: 'companies' },
  'kr-workforce': { blob: 'kr_workforce', schema: 'kr_workforce/v1', list: 'sites' },
  'kr-stacks': { blob: 'kr_stacks', schema: 'kr_stacks/v1', list: 'sites' },
  // 기자 컴퓨터 브라우저로 읽은 새올 목록(local_notice_submit이 쓰고, kr-local 감시가 GET으로 읽는다).
  'kr-local-browser': { blob: 'kr_local_browser', schema: 'kr_local_browser/v1', list: 'cities' },
  // 기자 컴퓨터 브라우저로 읽은 무역구제 공고 목록(호주 TRN 등; local_notice_submit pages → trade-remedy 감시가 GET).
  'trade-remedy-browser': { blob: 'trade_remedy_browser', schema: 'trade_remedy_browser/v1', list: 'pages' },
  // 기자 컴퓨터 브라우저로 읽은 노동위 회의일정 달력(local_notice_submit labor → kr-labor 감시가 GET).
  'kr-labor-browser': { blob: 'kr_labor_browser', schema: 'kr_labor_browser/v1', list: 'commissions' },
  // 출입처 정기보고서 '임원 현황' 비교(kr_exec_watch.py, 11-05) — 새로 보인·빠진 임원과 경력·관계 칸 표시
  'kr-exec': { blob: 'kr_exec', schema: 'kr_exec/v1', list: 'events' },
  // 정기보고서 숨은 대목(kr_report_notes.py, 11-15): 분기·반기·사업보고서의 보고기간 후 사건·매각예정·제재·소송·연결 범위에서 새로 적힌 줄
  'kr-report-notes': { blob: 'kr_report_notes', schema: 'kr_report_notes/v1', list: 'events' },
  // 수시 임원 공시(독립이사 신고·대표이사 변경·출입처 소집공고)와 상장사 등기임원 명단 속 출입처 출신(kr_exec_market.py, 11-05)
  'kr-exec-market': { blob: 'kr_exec_market', schema: 'kr_exec_market/v1', list: 'events' },
  // 문제 임원 점검(kr_exec_check.py, 11-05): 출입처 임원 한 사람씩 법정 결격·한도와 과거 논란 기사
  'kr-exec-check': { blob: 'kr_exec_check', schema: 'kr_exec_check/v1', list: 'people' },
  'global-beat': { blob: 'global_beat', schema: 'global_beat/v1', list: 'items' },
  // 출입처 유럽(EP)·국제(WO) 특허 공개(epo_ops_watch.py, 11-10) — EPO OPS 약관 3.2: 자료 그 자체 공개 금지라 이 기자 전용 저장소에만
  'epo-patents': { blob: 'epo_patents', schema: 'epo_patents/v1', list: 'filings' },
};

// Official trade-remedy listing pages that do not answer GitHub runners (ReadTimeout). Collectors fetch them through
// this bearer-only relay: fixed hosts, GET, https, size-capped. Not a general proxy.
// 11-30 브라질 경제부(MDIC) 무역구제 조사 목록: GitHub에서 ConnectionError(탐침) — 같은 중계로
// 12-06 조지아 대기 허가 발급 목록(air.gaepd.org, 조지아 환경보호국): GitHub에서 여섯 번 중 세 번 ConnectTimeout — 직접 실패 때만 중계
// 12-07 중국 상무부 무역구제조사국(trb.mofcom.gov.cn): GitHub에서 robots.txt가 ConnectionError(11-30 탐침·12-07 첫 실행), 첫 화면은 열림 — 직접 연결 실패 때만
// 12-08 튀르키예 코자엘리 환경도시부 지방청(kocaeli.csb.gov.tr, ÇED 공고)·충칭 시장감독국(scjgj.cq.gov.cn, 기업결합 간이 사건 공시): GitHub에서 연결 실패 — 탐침(relay_probe.py)
// 12-10: 코자엘리·충칭은 뺌 — 12-08 relay_probe에서 중계도 닿지 않았다(원 사이트 HTTP 522·중계 504), 쓰는 감시 없음
export const RELAY_HOSTS = new Set(['www.industry.gov.au', 'www.dgtr.gov.in', 'www.gov.br', 'air.gaepd.org', 'trb.mofcom.gov.cn', 'traderemedies.miti.gov.my']);
const RELAY_MAX = 3_000_000;
const RELAY_HEADERS = {
  'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36',
  Accept: 'text/html,application/xhtml+xml;q=0.9,*/*;q=0.8', 'Accept-Language': 'en-AU,en;q=0.9',
};

async function relay(request, deps) {
  if (request.method !== 'GET') return new Response('Method not allowed', { status: 405, headers: { Allow: 'GET' } });
  let target;
  try { target = new URL(new URL(request.url).searchParams.get('url') ?? ''); } catch { return Response.json({ error: 'bad url' }, { status: 400 }); }
  if (target.protocol !== 'https:' || !RELAY_HOSTS.has(target.hostname)) return Response.json({ error: 'host not allowed' }, { status: 403 });
  const doFetch = deps.fetch ?? fetch;
  let r;
  try {
    r = await doFetch(target.toString(), { headers: RELAY_HEADERS, redirect: 'follow', signal: AbortSignal.timeout(25000) });
  } catch (e) {
    return Response.json({ error: `upstream ${e?.name ?? 'error'}` }, { status: 504 });
  }
  const text = await r.text();
  if (text.length > RELAY_MAX) return Response.json({ error: 'too large' }, { status: 413 });
  return new Response(text, { status: 200, headers: { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store',
    'X-Relay-Status': String(r.status), 'X-Relay-Url': r.url || target.toString() } });
}

export async function handleIngest(request, env, deps = {}) {
  const { pathname } = new URL(request.url);
  const notFound = new Response('Not found', { status: 404 });
  const name = (/^\/ingest\/([a-z-]+)$/.exec(pathname) ?? [])[1];
  const feed = FEEDS[name];
  if (!feed && name !== 'relay') return notFound;
  const m = /^Bearer\s+([A-Za-z0-9_-]{16,128})$/.exec(request.headers.get('Authorization') ?? '');
  if (!m || !(await safeEqual(m[1], env?.MCP_ACCESS_TOKEN))) return notFound;
  if (name === 'relay') return relay(request, deps);
  const ctx = { env, now: deps.now ?? new Date() };
  if (request.method === 'GET') {
    const row = await storeRaw(ctx, feed.blob);   // 11-30: 본문 그대로(사본 없이)
    if (!row) return new Response(null, { status: 204 });
    return new Response(row.body, { status: 200, headers: { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' } });
  }
  if (request.method !== 'POST') return new Response('Method not allowed', { status: 405, headers: { Allow: 'GET, POST' } });
  const text = await request.text();
  if (text.length > MAX_BODY) return Response.json({ error: 'too large' }, { status: 413 });
  let doc;
  try { doc = JSON.parse(text); } catch { return Response.json({ error: 'bad json' }, { status: 400 }); }
  if (doc?.schema !== feed.schema || !Array.isArray(doc[feed.list])) {
    return Response.json({ error: 'schema' }, { status: 400 });
  }
  // 조용한 0건 감시(11-08): 원천별 '받아 온 줄 수(returned)' 이력을 이 문서 끝에 붙여 둔다(원래 글자는 그대로 두고 덧붙임 —
  // 파이썬 감시가 이전 문서를 다시 읽을 때 숫자 모양(1.0 → 1 등)이 바뀌지 않게)
  const prevRw = await storeRaw(ctx, feed.blob).then((row) => lastReturnedWatch(row?.body)).catch(() => null);
  const rw = returnedWatch(prevRw, doc, ctx.now.toISOString());
  // 실패한 실행에서 이전 문서를 통째로 이어 쓰는 감시(council·dart 거래상대·인도: {**prev, …})는 옛 이력 키를 그대로 들고 온다.
  // 그래도 다시 직렬화하지 않고 끝에 새 키를 덧붙인다 — 같은 키가 두 번이면 자바스크립트·파이썬 JSON 모두 마지막 것을 쓴다.
  const body = !rw ? text : text.replace(/\}\s*$/, () => `,"${RW_KEY}":${JSON.stringify(rw)}}`);  // 함수로 — 글자 속 $ 기호가 치환 문법으로 읽히지 않게
  // 읽기용 축약본(12-18, LITE): 옛 축약본을 먼저 지우고 원본을 쓴 뒤 새 축약본을 쓴다 — 중간에 실패해도 원본보다 오래된 축약본이 남지 않는다
  // (축약본이 없으면 읽는 쪽이 원본을 읽는다)
  const slimOf = LITE[name];
  if (slimOf) await storeOp(ctx, 'blobs.delete', { name: feed.blob + LITE_SUFFIX }).catch(() => null);
  await storeRawPut(ctx, feed.blob, body);
  let liteChars = 0;
  if (slimOf) {
    try {
      const slim = JSON.stringify(stampLite(name, rw ? { ...slimOf(doc), [RW_KEY]: rw } : slimOf(doc)));
      await storeRawPut(ctx, feed.blob + LITE_SUFFIX, slim);
      liteChars = slim.length;
    } catch { liteChars = 0; }
  }
  return Response.json({ saved: true, items: doc[feed.list].length, ...(liteChars ? { chars: body.length, liteChars } : {}) });
}

// 읽기용 축약본(12-18): 오늘의 레이더·radar-items·수집 상태·항목 찾기는 감시 50곳 문서를 한꺼번에 푼다(전체 1,210만 자 — 배포 뒤 점검의
// Cloudflare 1102 자원 한도). 가장 큰 세 문서의 대부분은 그 도구들이 안 읽는 칸이다 — 굴뚝 1.2M자는 배출구마다 쌓은 측정 이력, 문제 임원 점검
// 1.1M자는 임원 명단·후보·제재 표, 공장 부지 건축허가 1.1M자는 공장 필지 표·남은 번지. 받을 때 그 칸을 뺀 사본을 함께 두고, 감시를 한꺼번에
// 읽는 도구만 사본을 읽는다(readFeeds lite). 하나씩 자세히 보는 도구(kr_official·kr_signals·patents_abroad)는 원본 그대로.
export const LITE_SUFFIX = ':lite';
const omit = (d, keys) => Object.fromEntries(Object.entries(d ?? {}).filter(([k]) => !keys.includes(k)));
// 굴뚝 사업장: 배경 줄(지금 멈춘 배출구)과 즉시 알림 판단(stackAlert — '가동중지' 신고·멈춘 배출구의 멈춘 뒤 측정값)이 읽는 배출구만 남긴다.
// 멈춘 배출구의 측정 이력은 멈춘 때(stoppedSince)부터만(zeroOnlyLongStop이 그 앞은 안 본다). 사업장의 다른 칸(이름·평소 움직이던 수 등)은 그대로
export function liteStackSite(s) {
  if (!s || typeof s !== 'object' || !s.stacks || typeof s.stacks !== 'object') return s;
  const stopped = new Set((s.stopped ?? []).map(String));
  const stacks = {};
  for (const [c, st] of Object.entries(s.stacks)) {
    const halted = Array.isArray(st?.status) && st.status[0] === '가동중지';
    if (!stopped.has(String(c)) && !halted) continue;
    const since = String(st?.stoppedSince ?? '');
    stacks[c] = since && Array.isArray(st?.obs) ? { ...st, obs: st.obs.filter((o) => Array.isArray(o) && String(o[0] ?? '') >= since) } : st;
  }
  return { ...s, stacks };
}
// 건축인허가(12-22): 축약본이 1.1M자 → 0.9M자로 거의 안 줄어(허가 2,000줄을 다 남김) 배포 뒤 점검의 단독 데스크가 1102(CPU 한도)를 두 번 냈다.
// 레이더가 읽는 허가는 최근 것뿐이다 — 오늘의 레이더·단독 데스크 창(최대 14일), 겹친 신호 배경(허가일 120일). 감시는 주 1회라 축약본이 8일까지
// 묵을 수 있어 문서 시각에서 200일 안에 허가·처음 봄·바뀜·사용승인 날짜가 하나라도 있는 허가만 남긴다. 같은 허가 묶음(dedupePermits 열쇠)은
// 하나라도 남으면 모두 남긴다(묶음의 첫 줄이 바뀌지 않게). 첫 실행 기준 시각(baselineOf)은 전체 허가로 미리 재 둔다(permitsBase)
export const BUILDING_LITE_DAYS = 200;
const permitKey = (x) => [x.factoryId, x.plot, x.bldNm, x.archGbCdNm, x.permitted, x.totArea].map((v) => String(v ?? '')).join('|');
export function liteBuilding(d) {
  const rest = omit(d, ['parcels', 'archLeft', 'archFailed', 'unresolved']);
  const permits = Array.isArray(d?.permits) ? d.permits : [];
  const ref = Date.parse(d?.generatedAt);
  if (!Number.isFinite(ref)) return rest;
  const floor = new Date(ref - BUILDING_LITE_DAYS * 86400000).toISOString().slice(0, 10);
  const seen = permits.map((x) => Date.parse(x?.firstSeen)).filter(Number.isFinite);
  const base = seen.length ? Math.min(...seen) : null;
  // 12-23: '처음 봄'은 첫 실행(기준 시각 2분 안)·감시 도중 더한 원천의 첫 읽기(baseline: true) 허가에는 세지 않는다 — 감시가 200일보다 젊어
  // 첫 실행에 잡힌 옛 허가 2,000줄의 처음 봄이 모두 200일 안이라 거의 다 남았다(배포 뒤 수집 상태 kr_building:lite 0.9M자 그대로).
  // 오늘의 레이더도 그런 허가는 자기 날짜(허가일)로만 새 항목으로 센다(digest.mjs isFresh)
  const firstRun = (x) => x?.baseline === true || (base !== null && Math.abs(Date.parse(x?.firstSeen) - base) < 120000);
  const recent = (x) => ['permitted', 'changedAt', 'useApproved', ...(firstRun(x) ? [] : ['firstSeen'])].some((k) => String(x?.[k] ?? '').slice(0, 10) >= floor);
  const keep = new Set(permits.filter(recent).map(permitKey));
  return { ...rest, permits: permits.filter((x) => keep.has(permitKey(x))), permitsBase: base, permitsLiteFrom: floor };
}
// 축약 규칙을 바꾸면 판을 올린다(12-23). 판이 낮은 옛 축약본은 읽을 때 원본에서 한 번 다시 만든다 — 공장 부지 건축허가는 주 1회(일요일)만 새로
// 받아, 200일 규칙(#2411, 12-22)이 들어간 뒤에도 12-21에 만든 0.9M자 축약본이 12-28까지 그대로 읽혔다(12-23 수집 상태 kr_building:lite 0.9M자).
// 판이 없는 축약본은 1판으로 본다(지금 규칙 그대로인 곳은 다시 만들지 않게)
export const LITE_VERSION = { 'kr-building': 3 };   // 3판(12-23): 첫 실행 허가의 '처음 봄'은 세지 않음
const LITE_V_KEY = '_liteV';
const stampLite = (name, slim) => (LITE_VERSION[name] ? { ...slim, [LITE_V_KEY]: LITE_VERSION[name] } : slim);
export const LITE = {
  'kr-stacks': (d) => ({ ...d, sites: (d.sites ?? []).map(liteStackSite) }),
  'kr-exec-check': (d) => omit(d, ['people', 'candidates', 'sanctions']),
  'kr-building': liteBuilding,
  // 해외 특허 공개 0.9M자: 레이더는 새로 본 공개(isNew)와 이력 시작일(ipcHistorySince)만 읽는다 — 본 번호 목록(seen, 최대 8천 개)·회사별 기술 분야 이력·
  // 지난 공개는 patents_abroad가 원본에서 읽는다
  'epo-patents': (d) => ({ ...omit(d, ['seen', 'ipcHistory']), filings: (d.filings ?? []).filter((f) => f?.isNew) }),
};

// 조용한 0건(형식 변경 의심, 11-08): 감시가 '정상'으로 끝났는데 원천이 아무것도 안 돌려주면 실패 감시(#736)로도 안 잡힌다.
// 원천(checks[].source)마다 정상 실행의 받아 온 줄 수(returned, 없으면 listed)를 최근 6번까지 쌓고,
// 이전 4번이 모두 3줄 이상이던 원천이 두 번 연달아 0줄이거나 1/10 아래로 줄면(이전 중앙값 20줄 이상일 때) 의심으로 적는다.
// 감시가 이유를 적은 줄(note: '새 달 없음' 등)은 세지 않는다. 의심은 줄 수가 돌아올 때까지 이어 간다.
const RW_KEY = '_returnedWatch';
const RW_KEEP = 6;
const RW_FLOOR = 3;
export function lastReturnedWatch(body) {
  if (typeof body !== 'string') return null;
  const tag = `,"${RW_KEY}":`;
  const i = body.lastIndexOf(tag);
  if (i < 0) return null;
  try { return JSON.parse(body.slice(i + tag.length, body.replace(/\s+$/, '').length - 1)); } catch { return null; }
}
const median = (xs) => { const v = [...xs].sort((a, b) => a - b); return v.length % 2 ? v[(v.length - 1) / 2] : (v[v.length / 2 - 1] + v[v.length / 2]) / 2; };
// 연속 실패(11-27): 한전 전자입찰이 11-23 15:20부터 나흘 넘게(실행 12번) 실패했는데 화면엔 날마다 '일부 실패 1건(한전 전자입찰)'만 —
// 한 번 실패인지 며칠째인지 안 보였다. 원천마다 연달아 실패한 횟수와 처음 실패한 시각을 이 이력에 같이 둔다. 정상이 되면(또는 그 원천이
// 이번 실행 checks에 없으면) 지운다. 쉬는 날 실행은 세지 않고 그대로 둔다.
export const FAIL_TRACK_START = '2026-11-27T11:00:00Z';
const FAIL_KEEP = 60;
// 'off'(12-18): 기자 결정으로 끈 원천(robots.txt가 막는 곳) — 실패가 아니다
const NOT_FAILED = ['ok', 'unset', 'waiting', 'checked', 'no_data', 'off'];
export function failedCheck(c) {
  return Boolean(c?.status) && !NOT_FAILED.includes(c.status) && !(c.status === 'partial' && !c.error && c.pending);
}
// 12-22: 러너 쪽 접속 장애(networkOutage — 감시가 적거나 private_store가 붙임) 실행의 연결 오류는 그 원천 사정을 말해 주지 않는다.
// 지자체 고시·공고 20:07·23:26 실행이 35곳 모두 ConnectTimeout이었는데, 사이 23:02 실행에서만 ReadTimeout·SSLError였던 여수시·서산시가
// '3회 연속 실패, 20:07부터'로 장애 묶음 밖에 따로 떴다(수집기 자체 이력은 장애 실행을 빼서 1번). 장애 실행의 연결 오류는 쉬는 날처럼
// 세지 않고 지난 기록을 그대로 둔다(연결 오류가 아닌 실패는 그대로 센다)
export const NET_ERROR_RX = /ConnectTimeout|ConnectionError|URLError|RemoteDisconnected|ConnectionReset|Connection reset|Max retries exceeded|NameResolution|timed out|연결 끊김|접속 불가|접속 시간 초과/;
// 12-23: 해외 파트너 공시는 EDGAR 질의 문구 27개가 모두 원천 'EDGAR'라 연속 실패를 원천 이름으로만 세면 문구가 날마다 달라도
// (07:00 4곳 → 13:50 Taihan·GS Caltex) 'EDGAR Taihan — 2회 연속 실패'로 보였다. 같은 원천 이름이 한 실행에 여럿이면 대상(target)까지 열쇠로 쓴다
export function sourceCounts(checks) {
  const n = {};
  for (const c of checks ?? []) if (c?.source) n[c.source] = (n[c.source] ?? 0) + 1;
  return n;
}
export function failKey(c, counts) {
  const base = String(c?.source ?? c?.company ?? c?.target ?? '').slice(0, 80);
  return c?.source && c?.target && counts?.[c.source] > 1 && String(c.target) !== String(c.source)
    ? `${c.source} ${String(c.target)}`.slice(0, 80) : base;
}
function failStreaks(prev, checks, nowIso, outage = false) {
  const out = {};
  const counts = sourceCounts(checks);
  for (const c of checks) {
    const source = failKey(c, counts);
    if (!source || Object.hasOwn(out, source)) continue;
    const old = prev && typeof prev === 'object' && prev[source] && typeof prev[source] === 'object' ? prev[source] : null;
    if (c.restDay || (outage && failedCheck(c) && NET_ERROR_RX.test(String(c.error ?? '')))) { if (old) out[source] = old; continue; }
    if (failedCheck(c)) out[source] = { since: typeof old?.since === 'string' ? old.since : nowIso, n: (Number.isFinite(old?.n) ? old.n : 0) + 1 };
  }
  const rows = Object.entries(out).sort((a, b) => b[1].n - a[1].n).slice(0, FAIL_KEEP);
  return rows.length ? Object.fromEntries(rows) : null;
}
export function returnedWatch(prev, doc, nowIso) {
  const checks = Array.isArray(doc?.checks) ? doc.checks : [];
  // 실패 시각은 그 실행의 생성 시각(generatedAt)으로 — 저장 시각보다 '언제 실행에서'가 맞다
  const ranAt = Date.parse(doc?.generatedAt);
  const outage = Boolean(doc?.networkOutage) && Number(doc.networkOutage.down) > 0;
  const fail = failStreaks(prev?.fail, checks, Number.isFinite(ranAt) ? new Date(ranAt).toISOString() : nowIso, outage);
  const hist0 = prev && typeof prev.hist === 'object' ? prev.hist : {};
  const was = new Map((Array.isArray(prev?.silent) ? prev.silent : []).map((x) => [x.source, x]));
  const hist = {};
  const silent = [];
  for (const c of checks) {
    const source = String(c?.source ?? c?.company ?? c?.target ?? '').slice(0, 80);
    if (!source || Object.hasOwn(hist, source)) continue;
    const n = typeof c.returned === 'number' ? c.returned : typeof c.listed === 'number' ? c.listed : null;
    const before = (Array.isArray(hist0[source]) ? hist0[source] : []).filter(Number.isFinite);
    // 쉬는 날(토·일·공휴일) 실행(11-21 노동위 토요일 push 실행: 첫 화면 '오늘 회의' 0줄이 '형식 변경 의심 6곳'): 이력에 안 넣는다.
    // 토·일(KST)에 잡힌 의심은 쉬는 날 0줄로 생긴 것이라 내리고, 평일에 잡힌 의심은 그대로 이어 간다
    if (c.restDay) {
      if (before.length) hist[source] = before.slice(0, RW_KEEP);
      const old = was.get(source);
      const dow = old ? new Date(Date.parse(old.since) + 9 * 3600000).getUTCDay() : null;
      if (old && !(dow === 0 || dow === 6)) silent.push(old);
      continue;
    }
    // 12-22: 일부 번지만 다시 묻는 평일 재시도(kr-building 13:30 — retriedAt과 retried: 다시 물은 번지 수)는 줄 수가 원천 크기가 아니다.
    // (굴뚝·연비의 retried는 전체 실행 안에서 다시 부른 횟수, 상표의 retriedAt은 회사 하나를 통째로 다시 물은 것이라 둘 다 있는 것만)
    // radar_today '건축인허가: 2줄로 급감, 이전 279·279·277·277줄' 형식 변경 의심이 재시도 실행의 2곳에서 나왔다 — 이력에 안 넣고,
    // 의심의 줄 수가 재시도 크기 이하면(재시도 실행에서 생긴 의심) 내린다. 전체 실행에서 잡힌 의심은 이어 간다
    if (c.retriedAt && Number.isFinite(c.retried)) {
      if (before.length) hist[source] = before.slice(0, RW_KEEP);
      const old = was.get(source);
      if (old && !(Number.isFinite(old.now) && old.now <= c.retried)) silent.push(old);
      continue;
    }
    // 12-02: 감시가 다른 원천으로 0줄이 맞다고 확인한 실행(quietOk — 노동위 첫 화면 0줄인데 달력에도 그날 회의 없음)은 이력에 안 넣고 의심도 내린다
    if (c.quietOk && n === 0) {
      if (before.length) hist[source] = before.slice(0, RW_KEEP);
      continue;
    }
    if (n === null || c.status !== 'ok' || c.note) {          // 실패·일부·사유 있는 0은 이력에 넣지 않고 지난 이력만 이어 간다
      if (before.length) hist[source] = before.slice(0, RW_KEEP);
      if (was.has(source)) silent.push(was.get(source));
      continue;
    }
    hist[source] = [n, ...before].slice(0, RW_KEEP);
    // 기간 안 줄 수(returned)만 0이고 원천 목록 자체(total)는 비지 않았으면 형식 변경이 아니라 그 기간 새 글이 없는 것일 수 있다(11-21 운영:
    // 인천지방법원 법인파산 '정상 응답인데 0줄, 이전 5·5·5·5줄', 대법원 목록 total은 응답). 다만 공고가 다른 법원 번호로 옮겨 갔어도
    // 옛 목록 total은 남는다 — 지우지 않고 '새 글 없음(quiet)'으로 낮춰 적는다(⚠ 형식 변경 의심 아님)
    if (typeof c.total === 'number' && c.total > 0) {
      const prevQ = was.get(source);
      if (n === 0 && (prevQ || (before[0] === 0 && before.slice(1, 5).length >= 4 && before.slice(1, 5).every((x) => x >= RW_FLOOR)))) {
        silent.push({ source, kind: 'quiet', now: 0, before: prevQ?.before ?? before.slice(1, 5), limit: 0, total: c.total, since: prevQ?.since ?? nowIso });
      }
      continue;
    }
    const old = was.get(source);
    if (old && n <= (old.limit ?? 0)) { silent.push({ ...old, now: n }); continue; }
    const ref = before.slice(1, 5);
    if (ref.length < 4 || !ref.every((x) => x >= RW_FLOOR)) continue;
    const med = median(ref);
    const limit = n === 0 && before[0] === 0 ? 0 : med >= 20 ? Math.floor(med / 10) : -1;
    if (limit >= 0 && n <= limit && before[0] <= limit) silent.push({ source, kind: n === 0 ? 'zero' : 'drop', now: n, before: ref, limit, since: nowIso });
  }
  return Object.keys(hist).length || silent.length || fail
    ? { hist, ...(silent.length ? { silent: silent.slice(0, 20) } : {}), ...(fail ? { fail } : {}) } : null;
}

// 감시 여러 곳을 한 번에 읽을 때 동시에 8곳까지만(11-30): 44곳을 한꺼번에 부르면 저장소·워커에 본문 글자가 한꺼번에 쌓인다
export async function readFeeds(ctx, names, limit = 8, { lite = false } = {}) {
  const out = new Array(names.length);
  let next = 0;
  const read = lite ? readFeedLite : readFeed;
  const worker = async () => { while (next < names.length) { const i = next++; out[i] = [names[i], await read(ctx, names[i])]; } };
  await Promise.all(Array.from({ length: Math.min(limit, names.length) }, worker));
  return Object.fromEntries(out);
}

export async function readFeed(ctx, name) {
  // 11-30: 본문을 그대로 받아 한 번만 풀고(저장소 1102 자원 한도), 같은 작업자 안 겹친 요청은 푼 문서를 20초 함께 쓴다(store.mjs storeParsed)
  return storeParsed(ctx, FEEDS[name].blob);
}

// 읽기용 축약본이 있으면 그것을, 없으면(축약 대상이 아니거나 배포 뒤 첫 수집 전) 원본을 읽는다
export async function readFeedLite(ctx, name) {
  if (!LITE[name]) return readFeed(ctx, name);
  const slim = await storeParsed(ctx, FEEDS[name].blob + LITE_SUFFIX);
  if (!slim) return readFeed(ctx, name);
  if ((slim[LITE_V_KEY] ?? 1) >= (LITE_VERSION[name] ?? 1)) return slim;
  // 옛 판: 원본으로 새로 만들어 두고(실패해도 이번 답은 새 판으로) 읽는다. 원본의 조용한 0건 이력(RW_KEY)은 축약 규칙이 남긴다
  const full = await readFeed(ctx, name);
  if (!full) return slim;
  const fresh = stampLite(name, LITE[name](full));
  await storeRawPut(ctx, FEEDS[name].blob + LITE_SUFFIX, JSON.stringify(fresh)).catch(() => null);
  return fresh;
}

// 평일에만 도는 감시의 '오래됨'은 토·일(KST)을 빼고 잰다. 금요일 오후 결과가 일요일에 '37시간 전 — 실행 실패 가능'으로 뜨면
// 진짜 실패가 묻힌다(운영 11-01 02:50: 미국 소송·ITC 37시간 전 경고 — 평일 07:50 감시라 토·일엔 원래 안 돈다). 공휴일은 세지 않는다.
export function weekdayHours(fromMs, toMs) {
  if (!Number.isFinite(fromMs) || !Number.isFinite(toMs)) return NaN;
  const KST = 9 * 3600000;
  let h = 0;
  for (let t = fromMs; t < toMs;) {
    const next = Math.min(toMs, (Math.floor((t + KST) / 86400000) + 1) * 86400000 - KST);  // 다음 KST 자정
    const dow = new Date(t + KST).getUTCDay();
    if (dow !== 0 && dow !== 6) h += (next - t) / 3600000;
    t = next;
  }
  return h;
}

// daily=true: 매일 도는 감시(주말도 센다). 기본은 평일 감시라 토·일을 뺀다.
export function ageNote(ctx, generatedAt, hours = 36, daily = false) {
  const from = Date.parse(generatedAt);
  const ageH = (ctx.now.getTime() - from) / 3600000;
  const counted = daily ? ageH : weekdayHours(from, ctx.now.getTime());
  return Number.isFinite(counted) && counted > hours ? ` (⚠ ${Math.round(ageH)}시간 전 — 최근 실행 실패 가능)` : '';
}

// 판정에서 뺀 약한 근거(weak) 중 문서 날짜 뒤 기사 수 — '앞선 기사만 있음' 문구가 ↳ 줄과 어긋나지 않게
export function laterWeak(evidence, anchor) {
  return (evidence ?? []).filter((e) => e?.weak && String(e.date ?? '').slice(0, 10) > String(anchor ?? '')).length;
}

function channelLine(chs = {}) {
  const label = { naver: '네이버', bing: '빙', google: '구글' };
  // 12-18: 끈 채널(구글 — robots.txt)은 '실패'가 아니라 '끔'
  return Object.entries(chs).map(([k, v]) => (v.status === 'off' ? `${label[k] ?? k} 끔`
    : `${label[k] ?? k}${v.via ? `(${v.via})` : ''} ${v.status}${v.status === 'ok' ? ` ${v.returned}건` : v.error ? `(${v.error})` : ''}`)).join(' · ');
}

export async function scoopScreen(ctx, args) {
  const doc = await readFeed(ctx, 'scoop-screen');
  if (!doc) {
    return textResult('단독 후보 심사 결과가 아직 없음 — GitHub Secrets의 MCP_ACCESS_TOKEN 설정과 다음 정기 실행(평일 07:10·15:10)을 확인. 0건이 아니라 미확인.', true);
  }
  if (doc.broken) return textResult('저장된 심사 결과를 읽지 못함(형식 오류) — 미확인.', true);
  const { rows: fb } = await storeOp(ctx, 'feedback.latest', {});
  const verdictOf = new Map(fb.map((r) => [r.item_id, r]));
  const want = VERDICTS.includes(args.verdict) ? [args.verdict] : VERDICTS;
  const includeKilled = args.include_killed === true || args.include_killed === 'true';
  const limit = clampInt(args.limit, 1, 60, 25);
  const q = String(args.company ?? '').trim();
  const team = String(args.team ?? '').trim();
  const c = doc.counts ?? {};
  const out = [`단독 후보 심사 · ${String(doc.generatedAt).slice(0, 16)}${ageNote(ctx, doc.generatedAt)}`
    + ` · 후보 ${doc.candidates.length} · ${VERDICTS.map((v) => `${v} ${c[v] ?? 0}${v === '관련 보도 있음' && doc.earlierOnly ? `(그중 문서 날짜보다 앞선 기사만 ${doc.earlierOnly})` : ''}${v === '미보도 후보' && doc.promotedEarlier ? `(그중 앞선 기사만 있던 공식 문서 ${doc.promotedEarlier})` : ''}`).join(' · ')}`,
    ...(doc.rules ?? []).map((r) => `규칙: ${r}`)];
  let shown = 0; let hidden = 0; const cut = [];
  for (const v of want) {
    const group = doc.candidates.filter((x) => x.verdict === v && (!q || hasQuery(x.company, q) || hasQuery(x.title, q))
      && (!team || x.team === team));
    const visible = group.filter((x) => includeKilled || verdictOf.get(x.id)?.verdict !== '킬');
    hidden += group.length - visible.length;
    if (!visible.length) continue;
    // 12-13: limit이 찬 뒤의 갈래는 줄 없는 머리만 뜨던 것 — 머리를 빼고 맨 아래에 남은 수로
    const take = Math.min(visible.length, limit - shown);
    if (take < visible.length) cut.push(`${v} ${visible.length - take}`);
    if (!take) continue;
    out.push(`\n■ ${v} (${visible.length}${take < visible.length ? `, 앞 ${take}건` : ''})`);
    for (const x of visible) {
      if (shown >= limit) break;
      shown++;
      const mark = verdictOf.get(x.id);
      out.push(`${shown}. [${x.team ?? '?'}] ${x.company ?? ''}${mark ? `  〔기자 판정: ${mark.verdict} — ${mark.reason}〕` : ''}`);
      out.push(`   잡힌 사실: ${x.filing?.correction ? String(x.title ?? '').replace(/\s*—\s*변경 항목 대조 필요$/, '') : x.title} (${x.kind} · ${x.source ?? ''}${x.published ? ` · ${x.published}` : ''})`);
      out.push(`   원문: ${x.url ?? '링크 없음'}${x.filedOn ? ` · 접수 ${x.filedOn}` : ''}`);
      const fl = x.filing;
      if (fl?.error) out.push(`   원문 요점: ${fl.error}`);
      else if (fl) {
        if ((fl.facts ?? []).length) out.push(`   원문 요점(${fl.type}): ${fl.facts.map(([k, v]) => `${k} ${v}`).join(' · ')}`);
        if (fl.correctionLine) out.push(`   정정 내용(원문 정정 표): ${fl.correctionLine}`);
        if (fl.related) out.push(`   회사가 적은 관련공시: ${fl.related}`);
        for (const line of (fl.compare ?? []).slice(0, 3)) out.push(`   직전 비교: ${line}`);
        if (fl.routine) out.push(`   일상 공시로 보임: ${fl.routine} — 오늘의 레이더에서는 B`);
      }
      out.push(`   보도 대조: 질의 ${(x.queries ?? []).map((s) => `"${s}"`).join(', ')} · ${channelLine(x.channels)}`);
      if (x.firstQueries) out.push(`   재대조: 처음 질의 ${x.firstQueries.map((s) => `"${s}"`).join(', ')}(→ ${x.firstVerdict}) 대신 원문 사건명·결과로 다시 찾음`);
      for (const e of (x.evidence ?? []).slice(0, 3)) out.push(`     ↳ ${e.date ?? '날짜?'} [${e.channel}] ${e.title} — ${e.why} ${e.url ?? ''}`);
      // 12-06: 겹친 기사가 모두 이 문서보다 한참 앞선 것 — 같은 회사·같은 유형의 앞선 기사이지 이번 문서 보도가 아닐 수 있다(판정은 그대로)
      // 12-20 운영: LS일렉트릭 부산(11-16 공시)은 ↳에 12-02·12-03 기사가 있는데 '위 기사는 모두 앞선 것'이라고 적었다 — 뒤 기사는 약한 근거라 판정에서 뺀 것이다
      const lateWeak = x.earlierOnly ? laterWeak(x.evidence, x.earlierOnly.anchor) : 0;
      // 12-20 운영: 심사는 근거를 5건까지 두는데 ↳는 3건만 보인다 — LS일렉트릭 부산은 '뒤 기사 4건'인데 ↳엔 2건이라 몇 건이 안 보이는지 적는다
      const lateShown = x.earlierOnly ? laterWeak((x.evidence ?? []).slice(0, 3), x.earlierOnly.anchor) : 0;
      const lateN = lateShown < lateWeak ? `${lateWeak}건(위 ↳엔 ${lateShown}건)` : `${lateWeak}건`;
      if (x.earlierOnly?.promoted && lateWeak) out.push(`   앞선 기사만 있음: 판정에 센 기사는 모두 이 문서 날짜(${x.earlierOnly.anchor})보다 앞선 것(가장 늦은 ${x.earlierOnly.latest}) — 판정에 안 셈(12-06 기자 결정). 문서 날짜 뒤 기사 ${lateN}은 같은 변화 기사일 가능성이 낮아 안 셈. 같은 사안을 이미 다룬 기사인지 열어 볼 것`);
      else if (x.earlierOnly?.promoted) out.push(`   앞선 기사만 있음: 위 기사는 모두 이 문서 날짜(${x.earlierOnly.anchor})보다 앞선 것(가장 늦은 ${x.earlierOnly.latest}) — 판정에 안 셈(12-06 기자 결정). 같은 사안을 이미 다룬 기사인지 열어 볼 것`);
      else if (x.earlierOnly && lateWeak) out.push(`   주의: 판정에 센 기사는 모두 이 문서 날짜(${x.earlierOnly.anchor})보다 앞선 기사(가장 늦은 ${x.earlierOnly.latest}) — 문서 날짜 뒤 기사 ${lateN}은 같은 변화 기사일 가능성이 낮아 안 셈. 같은 회사·같은 유형의 지난 기사일 수 있어 열어 볼 것`);
      else if (x.earlierOnly) out.push(`   주의: 겹친 기사는 모두 이 문서 날짜(${x.earlierOnly.anchor})보다 앞선 기사(가장 늦은 ${x.earlierOnly.latest}) — 이번 문서를 다룬 기사는 검색에서 못 찾음. 같은 회사·같은 유형의 지난 기사일 수 있어 열어 볼 것`);
      const cc = x.correctionCheck;
      if (cc) {
        out.push(`   정정 내용 보도 대조(정정 중 큰 변경 → '${cc.word}' 낱말): ${cc.verdict} — 질의 ${(cc.queries ?? []).map((q) => `"${q}"`).join(', ')} · ${cc.since} 이후 · 제목에 회사·'${cc.word}', 제목·요약에 ${(cc.subject ?? []).join('·')}`);
        for (const e of (cc.evidence ?? []).slice(0, 2)) out.push(`     ↳ ${e.date ?? '날짜?'} [${e.channel}] ${e.title} — ${e.why} ${e.url ?? ''}`);
      }
      out.push(`   검증 상태: 자동 심사(원문 본문·회사 확인 전)${x.staleDays ? ` · 오래된 자료(접수 ${x.staleDays}일 전 — 새 시점 고리 필요)` : ''}`);
      if (x.note) out.push(`   주의: ${x.note}`);
      out.push(`   id ${x.id}`);
    }
  }
  if (cut.length) out.push(`\n… limit ${limit}에서 잘려 안 보인 후보: ${cut.join(' · ')}건 — limit=(최대 60)이나 verdict=로 다시 조회`);
  if (hidden) out.push(`\n(기자가 '킬'로 판정한 ${hidden}건 숨김: include_killed=true)`);
  if (!shown) out.push('\n조건에 맞는 후보 없음.');
  out.push('\n다음: 미보도 후보는 source_document·dart_find_text로 원문 → news_check로 낱말 바꿔 재검색 → candidate_check. 보고는 잡힌 사실/기사 가치/확인 질문/원문/판단 순. 판정은 candidate_feedback(item_id=id).');
  return textResult(out.join('\n'));
}
