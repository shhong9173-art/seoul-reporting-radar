// Private watches: overseas sources (regulations.gov comments, page changes, partner filings, trade remedies, US litigation)
// and domestic official sources (factory registry, gazette legislative notices).
// Data arrives through the bearer ingest; tools read it only on the private connector path.
import { ageNote, readFeed, weekdayHours } from './screen.mjs';
import { auDecision, dmyIso } from './ahead.mjs';
import { runFailNote } from './gh_runs.mjs';

// 12-12: 저장본을 받아 줄을 돌려주는 구역은 부른 쪽에서 결과 뒤 GitHub 실행 실패 줄을 머리 바로 아래에 넣는다
async function feedSection(ctx, feed, file, build) {
  const doc = await readFeed(ctx, feed);
  const lines = build(doc);
  if (!doc || doc.broken || !lines.length) return lines;
  const note = await runFailNote(ctx, file, doc.generatedAt);
  if (note) lines.splice(1, 0, note);
  return lines;
}
import { storeOp } from './store.mjs';
import { kstMD, maintenanceMemo } from './stack_memo.mjs';
import { MAX_TEXT, clampInt, g2bAheadNote, hasQuery, kstDate, kstSeenDay, partyLabel, supplierBoxText, textResult, uniqueList } from './common.mjs';
import { lastBrowserSlot } from './local_browser.mjs';
import { AHEAD_NOTE, aheadLine, euMergerPhase1, euProceedingLines, foreignAhead } from './ahead.mjs';
import { foreignGloss, lineText } from './gloss.mjs';
import { alertBeforeArticle, companiesIn, loadLedger } from './handled.mjs';

// 국민연금 '새 공사 현장' 줄 중 첫 현장 적용이 1년 넘었고(이번에 처음 잡힘) 가입자가 0명인 현장(12-24)
export const OLD_EMPTY_SITE = /1년 넘은 현장, 이번에 처음 잡힘 · 가입자 0명(?![\d,])/;
// 12-24 운영: 수집기가 1년 넘은 현장을 B로 내리기 전(12-23 실행)에 A로 저장된 '새 공사 현장'(현대차 남양연구소 C지구 2023-10·11, 가입자 0명)이
// kr_official에 A로 남았다. 저장된 등급 대신 지금 기준으로 보인다 — 1년 넘은 현장은 B, 그중 가입자 0명은 참고(C). radar_today도 같은 기준.
// 12-24 운영: 상세를 못 읽은 공사 현장이 '적용일 미확인, 가입자 ?명'으로 저장돼 있다(한국타이어 금산물류창고·현대제철 EGL 포충기, 12-23 실행).
// 수집기는 #2489부터 '상세 못 읽음'으로 쓰지만 그 전에 저장된 줄은 그대로라, 보일 때 같은 말로 바꾼다 — '?명'은 숫자처럼 읽힌다
// 12-24 운영: 수집기가 '1년 넘은 현장, 이번에 처음 잡힘'을 붙이기 전(12-12)에 저장된 줄은 표시가 없다(현대차 11-24 묶음
// 「현대자동차 양재사옥 로비 리노베이션 AV 및 무대장치공사」 첫 현장 적용 2024-09-27, 2026-10 자료). 수집기 old_site와 같은 기준
// (자료 달이 첫 현장 적용 달보다 12개월 넘게 뒤)으로 보일 때 붙이고, 묶음 머리의 '그중 N건'도 채운다.
const OLD_SITE_MONTHS = 12;
function markOldSites(text) {
  const ym = text.match(/(\d{4})-(\d{2}) 자료/);
  if (!ym || text.includes('1년 넘은 현장')) return text;
  const month = Number(ym[1]) * 12 + Number(ym[2]);
  let n = 0;
  const out = text.replace(/첫 현장 적용 (\d{4})-(\d{2})-(\d{2})(?=, | · )/g, (m, y, mo) => {
    if (month - (Number(y) * 12 + Number(mo)) <= OLD_SITE_MONTHS) return m;
    n += 1;
    return `${m}·1년 넘은 현장, 이번에 처음 잡힘`;
  });
  return n ? out.replace(/(이름이 든 새 공사 \d+건\(\d{4}-\d{2} 자료)\)/, `$1, 그중 ${n}건은 첫 현장 적용이 1년 넘은 현장)`) : out;
}
// 12-24 운영: 국민연금 사업장 이름의 전각 괄호가 그대로 보였다('엘에스전선（주）(경기도 안양시 동안구)') — 보이는 글에서만 반각으로.
// 저장한 이름은 그대로 둔다(국민연금 API를 그 이름으로 다시 찾는다)
export const halfParens = (v) => String(v ?? '').replace(/（/g, '(').replace(/）/g, ')');
export function workforceEventText(e) {
  const text = halfParens(e.text)
    .replace(/적용일 미확인(, | · )가입자 \?명/g, '상세 못 읽음$1적용일·가입자 수 미확인')
    .replace(/가입자 \?명/g, '가입자 수 미확인');
  return /^새 공사 현장/.test(String(e.kind ?? '')) ? markOldSites(text) : text;
}
// 12-24 운영: '새 공사 현장 묶음' 줄에 든 공사가 모두 1년 넘은·가입자 0명 현장이면(현대차 「HEC: 울산 현대자동차 카파엔진공장 개축공사」
// 첫 현장 적용 2025-07-01·가입자 0명 1건뿐) 묶음이 B '미보도 후보'로 떴다 — 하나씩 뜰 때처럼 참고(C). 6건 넘어 '외 N곳'이 있으면 그대로
export function oldEmptyBundle(e) {
  if (e.kind !== '새 공사 현장 묶음') return false;
  const text = workforceEventText(e);
  const n = Number(text.match(/이름이 든 새 공사 (\d+)건/)?.[1] ?? 0);
  const old = (text.match(/1년 넘은 현장, 이번에 처음 잡힘, 가입자 0명(?:, 현장 \d+곳)?\)/g) ?? []).length;
  return n > 0 && n <= 6 && old === n;
}
export function workforceEventTier(e) {
  const text = workforceEventText(e);
  if (oldEmptyBundle(e)) return 'C';
  if (e.kind !== '새 공사 현장' || !text.includes('1년 넘은 현장, 이번에 처음 잡힘')) return e.tier ?? 'B';
  return OLD_EMPTY_SITE.test(text) ? 'C' : e.tier === 'A' ? 'B' : e.tier ?? 'B';
}

const missing = (what, when) => textResult(`${what} 결과가 아직 없음 — GitHub Secrets의 MCP_ACCESS_TOKEN 설정과 다음 정기 실행(${when})을 확인. 0건이 아니라 미확인.`, true);
const matches = (q, ...fields) => !q || fields.some((f) => hasQuery(f, q));
// 12-12: USTR 의견서 대목은 수집기가 한국 낱말 앞 380자·뒤 520자를 잘라 둔다 — 화면은 앞 360자(radar_today 300자)만 보여 줘
// 정작 한국 낱말이 잘려 나갔다(C2T2·Silverado·송유관 협회 대목에 Korea가 안 보임). 한국 낱말 120자 앞부터 보여 준다.
const KOREA_WORD = /(?<![Nn]orth )\bKorea(?:n|ns|'s|’s)?\b|\bKORUS\b|\bROK\b/;
export function koreaLead(excerpt, before = 120) {
  const t = String(excerpt ?? '');
  const i = t.search(KOREA_WORD);
  if (i <= before) return t;
  const cut = t.indexOf(' ', i - before);
  return `…${t.slice(cut >= 0 && cut < i ? cut + 1 : i - before)}`;
}

// 12-20 운영: 기본 조회(구역마다 20줄)가 2만 자를 넘어 로비 공개 구역의 연간 금액 표 중간에서 잘렸다(기아 줄에서 끊김).
// limit을 주지 않았으면 넘칠 때 구역마다 10·5·3·2·1줄로 줄여 다시 싣는다.
export async function usComments(ctx, args) {
  const hasLimit = args.limit !== undefined && args.limit !== null && args.limit !== '';
  let r = await usCommentsBody(ctx, args);
  for (const lim of hasLimit ? [] : [10, 5, 3, 2, 1]) {
    if (r.text.length <= MAX_TEXT - 500) break;
    r = await usCommentsBody(ctx, { ...args, limit: lim }, lim);
  }
  return textResult(r.text, r.partial);
}

async function usCommentsBody(ctx, args, squeezed = 0) {
  const note = squeezed ? [`〔응답 예산(2만 자)을 넘어 구역마다 ${squeezed}건씩만 실음 — 한 구역 전부는 limit=을 주거나 company로 좁혀 보기〕`] : [];
  const doc = await readFeed(ctx, 'us-comments');
  const q = String(args.company ?? '').trim();
  const onlyNew = args.only_new === true || args.only_new === 'true';
  const limit = clampInt(args.limit, 1, 60, 20);
  // 출입처 명의 의견서 저장본이 없거나 깨져도 USTR 구역(따로 저장)은 보여 준다
  if (!doc || doc.broken) {
    const head = doc ? '저장된 의견서 결과 형식 오류 — 미확인.' : missing('미 연방 의견서', '평일 08:20').content[0].text;
    const hasUstr = Boolean(await readFeed(ctx, 'ustr-comments'));
    return { text: [head, ...note, ...await ustrSection(ctx, q, onlyNew, limit), ...ldaSection(await readFeed(ctx, 'us-lobbying'), q, onlyNew, limit, ctx)].join('\n'), partial: Boolean(doc?.broken) || !hasUstr };
  }
  const failed = (doc.checks ?? []).filter((c) => c.status !== 'ok');
  const rows = (doc.items ?? []).filter((x) => matches(q, x.company, x.submitter, x.docketTitle) && (!onlyNew || x.isNew));
  const runNote = await runFailNote(ctx, 'us-comments.yml', doc.generatedAt);
  const out = [`미 연방 규제 의견서(regulations.gov) · 최근 ${doc.lookbackDays}일 · 출입처 명의 ${rows.length}건 · 수집 ${String(doc.generatedAt).slice(0, 16)}${ageNote(ctx, doc.generatedAt)}`,
    ...(runNote ? [runNote] : []),
    `질의 ${(doc.checks ?? []).length - failed.length}/${(doc.checks ?? []).length} 정상${failed.length ? ` · 미확인(0건 아님): ${failed.map((c) => `${c.company}(${c.error ?? c.status})`).join(', ')}` : ''} · 키 ${doc.keyType}`,
    ...(doc.rules ?? []).map((r) => `규칙: ${r}`),
    ...note];
  for (const x of rows.slice(0, limit)) {
    out.push(`\n${x.isNew ? '[신규] ' : ''}${x.postedDate} · ${x.company} · ${x.submitter} → ${x.agency}`);
    out.push(`   잡힌 사실: ${x.docketTitle ? `도켓 「${x.docketTitle}」(${x.docketId})에 의견서 제출` : `도켓 ${x.docketId}에 의견서 제출(도켓 제목 미조회)`}`);
    if (x.excerpt) out.push(`   본문 첫머리: ${x.excerpt.slice(0, 200)}`);
    out.push(`   원문: ${x.url}${(x.attachments ?? []).length ? ` · 첨부 ${x.attachments.join(' ')}` : ' · 첨부 미조회'}`);
    out.push('   검증 상태: 목록·제목 확인. 첨부 본문의 요청 내용·수치는 원문 열어 확인 필요');
  }
  if (rows.length > limit) out.push(`… 남은 ${rows.length - limit}건`);
  if (!rows.length) out.push('\n조건에 맞는 의견서 없음(위 미확인 질의는 0건 아님).');
  out.push('\n다음: 첨부 PDF는 source_document(downloads.regulations.gov)로 연다 → 같은 도켓의 규정안·마감일 확인 → news_check로 보도 대조.');
  out.push(...await ustrSection(ctx, q, onlyNew, limit));
  out.push(...ldaSection(await readFeed(ctx, 'us-lobbying'), q, onlyNew, limit, ctx));
  return { text: out.join('\n'), partial: false };
}

// 연간 로비 금액(12-07): 분기 보고 합계(수집기가 이중 계산·정정 중복을 뺐다). 가장 최근 해와 지난해 같은 분기 합을 견준다
const usd = (n) => `$${Math.round(n).toLocaleString('en-US')}`;
export function ldaTotals(doc, q = '') {
  const t = doc?.totals;
  if (!t) return [];
  const years = Object.keys(t).filter((y) => Object.keys(t[y] ?? {}).length).sort().reverse();
  if (!years.length) return [];
  const y = years[0];
  const prev = t[String(Number(y) - 1)] ?? {};
  const rows = Object.entries(t[y]).filter(([co, v]) => matches(q, co, ...(v.clients ?? []))).sort((a, b) => b[1].total - a[1].total);
  const out = [`[연간 로비 금액 · ${y}년 분기 보고 합계 · 집계 ${String(doc.totalsAt ?? '').slice(0, 10)}] ${rows.length}곳 — 고객이 직접 낸 분기는 자체 지출만(외부 회사 몫 포함이라 이중 계산 뺌), 정정 보고는 마지막 게시본`];
  for (const [co, v] of rows.slice(0, 8)) {
    const qs = Object.keys(v.quarters ?? {}).sort();
    const before = prev[co] ? qs.reduce((s, k) => s + (prev[co].quarters?.[k] ?? 0), 0) : null;
    const diff = before ? ` · ${Number(y) - 1}년 같은 분기 ${usd(before)}(${v.total >= before ? '+' : ''}${(((v.total - before) / before) * 100).toFixed(0)}%)` : before === 0 ? ` · ${Number(y) - 1}년 같은 분기 신고 금액 0` : ` · ${Number(y) - 1}년 같은 분기 신고 없음(또는 미집계)`;
    // 5천 달러 미만 신고(금액 칸 비움)만 있는 분기는 '$0'이 아니라 '$5,000 미만'(12-07 HD현대일렉트릭 Q2·Q3)
    const qv = (k) => (v.quarters[k] === 0 && v.under?.[k] ? '$5,000 미만' : `${usd(v.quarters[k])}${v.under?.[k] ? ` + 5천 달러 미만 ${v.under[k]}건` : ''}`);
    // 12-12: 다른 회사와 한 고객 칸으로 맡긴 신고(율촌 → LG에너지솔루션·한화솔루션) — 나눌 수 없어 합계에 넣고 몫을 밝힌다
    const joint = Object.values(v.joint ?? {}).reduce((s, n) => s + n, 0);
    const jointNote = joint ? ` · 이 중 ${usd(joint)}는 다른 회사와 함께 맡긴 신고(회사별로 못 나눔)` : '';
    out.push(`- ${co} ${y}년 ${qs.join('·')} ${usd(v.total)}(${qs.map((k) => `${k} ${qv(k)}`).join(' · ')})${jointNote}${diff} · 신고 ${v.filings}건 · 고객 ${(v.clients ?? []).slice(0, 3).join(', ')}`);
  }
  out.push('   읽는 법: 신고 금액은 구간값(1만 달러 단위 반올림 등)이고 4분기 보고는 다음 해 1월 20일 마감 — 연간 비교는 그 뒤. 계열사(현대로템 등)는 뺐다');
  // 12-13 운영: 머리줄 10곳인데 8곳만 나오고 나머지 2곳은 말없이 빠졌다
  if (rows.length > 8) out.push(`   … 남은 ${rows.length - 8}곳(company 낱말로 좁히기)`);
  return out;
}

// 미국 로비 공개(us-lobbying feed, 12-07): 연방 로비공개법(LDA.gov) 등록·분기 보고 중 출입처(미국 법인 포함)가 고객·등록자인 것.
// 12-03 경쟁지 단독 「현대차, 美 워싱턴 로비 등록 주체 추가」의 원천
export function ldaSection(doc, q = '', onlyNew = false, limit = 10, ctx = null) {
  const name = '미국 로비 공개(LDA) · 출입처가 고객·등록자인 신고';
  if (!doc) return [`\n[${name}] 아직 수집 전 — 미확인(매일 05:40·평일 19:50)`];
  if (doc.broken) return [`\n[${name}] 저장 결과 형식 오류 — 미확인`];
  const checks = doc.checks ?? [];
  const bad = checks.filter((c) => c.status !== 'ok');
  const rows = (doc.items ?? []).filter((x) => matches(q, x.company, x.client, x.registrant, ...(x.issues ?? []), ...(x.descriptions ?? [])) && (!onlyNew || !x.baseline))
    .sort((a, b) => Number(Boolean(a.baseline)) - Number(Boolean(b.baseline)) || String(b.posted).localeCompare(String(a.posted)));
  const out = [`\n[${name} · 최근 ${doc.windowDays ?? 60}일 게시분 · 확인 ${String(doc.generatedAt).slice(0, 16)}${ctx ? ageNote(ctx, doc.generatedAt, 30, true) : ''}] ${rows.length}건`
    + `(감시 시작 뒤 새로 ${rows.filter((x) => !x.baseline).length}건) · 질의 ${checks.length - bad.length}/${checks.length} 정상`
    + `${bad.length ? ` · 미확인(0건 아님): ${bad.slice(0, 4).map((c) => `${String(c.source).replace('LDA client_name=', '')}(${c.error ?? c.status})`).join(', ')}` : ''}${doc.stale ? ' · ⚠ 이번 조회 실패, 직전 상태' : ''}`];
  for (const x of rows.slice(0, limit)) {
    out.push(`- ${x.baseline ? '' : '[신규] '}${x.tier} · 게시 ${x.posted} · ${x.company} · ${x.kind}`);
    out.push(`   ${String(x.text ?? '').replace(/ \(연방 로비공개법 신고[^)]*\)$/, '')}`);
    out.push(`   원문: ${x.url} · id ${x.id}`);
  }
  if (rows.length > limit) out.push(`… 남은 ${rows.length - limit}건(company로 좁히기)`);
  if (!rows.length) out.push(`조건에 맞는 신고 없음${bad.length ? ' — 위 미확인은 0건이 아니다' : ''}.`);
  out.push(...ldaTotals(doc, q));
  out.push('   검증 상태: LDA.gov 공개 API(자동). 금액은 신고 구간값(로비 회사 수입 또는 자체 지출), 쟁점 설명은 신고자 기재 — 실제 로비 내용·목적은 회사 확인. 계열사(현대로템·한화에어로스페이스·SK온 등)는 뺐다');
  return out;
}

// 12-12: 같은 날 301조 결정 고시 7건이 「…Investigation of Acts, Policies, an」까지 똑같이 잘려 어느 나라 건인지 안 보이던 것 —
// 다른 고시와 앞부분이 길게 같으면 그 같은 부분을 줄이고 다른 뒷부분을 보인다.
export function noticeTitle(title, titles = [], max = 130) {
  const t = String(title ?? '').replace(/\s+/g, ' ').trim();
  let common = 0;
  for (const o of titles) {
    const u = String(o ?? '').replace(/\s+/g, ' ').trim();
    if (u === t) continue;
    let i = 0;
    while (i < t.length && t[i] === u[i]) i += 1;
    common = Math.max(common, i);
  }
  if (t.length <= max || common < 60) return t.length > max ? `${t.slice(0, max)}…` : t;
  // keep the opening words and the words just before the split (e.g. 'Section 301 Investigation … Practices of'), drop the middle
  const cut = t.lastIndexOf(' ', common) > 40 ? t.lastIndexOf(' ', common) + 1 : common;
  const head = t.slice(0, t.indexOf(' ', 25) > 0 ? t.indexOf(' ', 25) : 25);
  const lead = t.indexOf(' ', Math.max(head.length, cut - 70));
  const bridge = lead > 0 && lead < cut ? t.slice(lead + 1, cut) : '';
  const rest = t.slice(cut);
  const room = max + 40 - head.length - bridge.length;
  return `${head} … ${bridge}${rest.length > room ? `${rest.slice(0, room)}…` : rest}`;
}

// USTR 의견서 속 한국·출입 업종(ustr-comments feed, 11-15 기자 "선배가 USTR에서도 단독 나온다는데"): 다른 단체·기업이 USTR에 낸 의견서의
// 첨부 본문에서 한국 + 출입 업종(자동차·철강·화학·전력기기) 대목. 위 목록(출입처가 직접 낸 의견서)이 일부러 빼던 쪽이다.
async function ustrSection(ctx, q, onlyNew, limit) {
  const doc = await readFeed(ctx, 'ustr-comments');
  const name = 'USTR 의견서 속 한국·출입 업종';
  if (!doc) return [`\n[${name}] 아직 수집 전 — 미확인(평일 07:20·23:20, 토 09:20)`];
  if (doc.broken) return [`\n[${name}] 저장 결과 형식 오류 — 미확인`];
  const s = doc.summary ?? {};
  const rows = (doc.items ?? []).filter((x) => matches(q, x.submitter, x.docketTitle, x.docketId, ...(x.companies ?? []), ...(x.sectors ?? []), ...(x.excerpts ?? [])) && (!onlyNew || !x.baseline))
    .sort((a, b) => Number(Boolean(a.baseline)) - Number(Boolean(b.baseline)) || String(b.postedDate).localeCompare(String(a.postedDate))
      || (b.companies ?? []).length - (a.companies ?? []).length || (b.passages ?? 0) - (a.passages ?? 0))
    .map((x) => ({ ...x, excerpts: (x.excerpts ?? []).map((e) => koreaLead(e)) }));
  const fresh = rows.filter((x) => !x.baseline).length;
  const bad = (doc.checks ?? []).filter((c) => c.status === 'failed');
  const gaps = [s.waiting ? `본문 대기 ${s.waiting}건(다음 실행)` : '', s.scan ? `스캔본이라 글자를 못 뽑은 것 ${s.scan}건` : '', s.failed ? `읽기 실패 ${s.failed}건` : '',
    ...bad.map((c) => `${c.source} 실패(${c.error ?? ''})`)].filter(Boolean);
  const runNote = await runFailNote(ctx, 'us-ustr.yml', doc.generatedAt);
  const out = [`\n[${name} · 최근 ${doc.lookbackDays ?? 45}일 게시분 · 확인 ${kstAt(doc.generatedAt)}${ageNote(ctx, doc.generatedAt)}] ${rows.length}건(감시 시작 뒤 새로 게시 ${fresh}건)`,
    ...(runNote ? [runNote] : []),
    `원천: regulations.gov의 USTR 의견서 ${s.known ?? '?'}건 첨부 본문 · 한국 언급 ${s.korea ?? '?'}건 · 그중 출입 업종 대목 ${s.items ?? '?'}건${gaps.length ? ` · 미확인(0건 아님): ${gaps.join(', ')}` : ''}`,
    ...(doc.rules ?? []).map((r) => `규칙: ${r}`)];
  for (const x of rows.slice(0, limit)) {
    out.push(`- ${x.baseline ? '' : '[신규] '}B · 게시 ${x.postedDate} · ${x.submitter} · ${(x.sectors ?? []).join('·') || '업종 낱말 없음'}${(x.companies ?? []).length ? ` · 본문에 ${x.companies.join('·')}` : ''}${x.baseline ? ' · 감시 시작 전 게시' : ''}`);
    out.push(`   도켓: ${x.docketTitle ? `「${clipText(x.docketTitle, 120)}」` : '제목 미조회'}(${x.docketId ?? '?'}) · 한국 ${x.korea ?? '?'}곳 · 출입 업종 대목 ${x.passages ?? '?'}곳 · ${x.pages ?? '?'}쪽`);
    for (const e of (x.excerpts ?? []).slice(0, q ? 3 : 1)) out.push(`   대목: «${String(e).replace(/[\ufb00-\ufb06]/g, (l) => l.normalize('NFKC')).slice(0, q ? 620 : 360)}»`);   // 앞서 저장된 대목의 합자(ﬁ·ﬂ)도 글자로
    out.push(`   원문: ${x.url} · id ${x.id}`);
  }
  if (rows.length > limit) out.push(`… 남은 ${rows.length - limit}건(company에 제출자·업종·회사 낱말로 좁히기)`);
  if (!rows.length) out.push(`조건에 맞는 의견서 없음${gaps.length ? ' — 위 미확인은 0건이 아니다' : ''}.`);
  const today = kstAt(ctx.now.toISOString()).slice(0, 5);
  const notices = (doc.notices ?? []).filter((n) => matches(q, n.title, n.docket));
  if (notices.length) {
    out.push(`[USTR 관보 고시 · 최근 ${doc.lookbackDays ?? 45}일] ${notices.length}건 — 의견 마감이 지나면 의견서가 한꺼번에 공개된다`);
    const shown = notices.slice(0, q ? 20 : 8);
    for (const n of shown) {
      out.push(`- ${n.date} · ${noticeTitle(n.title, shown.map((o) => o.title))}${n.docket ? ` · ${n.docket}` : ''}${n.closes ? ` · 의견 마감 ${n.closes}` : ''}${n.korea ? ' · 한국 언급' : ''}${(n.sectors ?? []).length ? ` · ${n.sectors.join('·')}` : ''}\n   ${n.url ?? ''}`);
    }
    // 12-13: 22건 중 8건만 보이고 나머지가 있다는 말이 없었다
    if (notices.length > (q ? 20 : 8)) out.push(`… 남은 고시 ${notices.length - (q ? 20 : 8)}건(company에 도켓 번호·제목 낱말로 좁히기)`);
  }
  out.push('   검증 상태: 공개 의견서 첨부 본문(자동 발췌). 낸 쪽의 주장이고 수치는 그쪽 계산이다 — 원문 PDF의 쪽·문단, 한국 통계(customs_trade), 정부·회사 입장을 확인. news_check로 보도 대조');
  return out;
}

const CAT_KO = { timing: '출시 시점', limited: '한정 물량', price: '가격', status: '판매 상태', models: '연식·차명' };

// 출입처 해외 법인 공식 경영진·이사회 페이지(leadership-watch, 12-10 — 선배 매체 단독 'CJ슈완스 대표 대행' 꼴): 이름·직함 변화(인사).
// page_changes 아래 구역(section=leadership이면 이 구역만). 등급은 수집기(대표급 A, 그 밖·웹 아카이브 비교 B).
const LDR_KIND = { added: '새 이름', removed: '빠진 이름', changed: '직함 바뀜', recent: '최근 선임(페이지에 적힌 날짜)', release: '본사 보도자료(한국 언급·인사)',
  entry: '등기 새 기록(일일 변경 목록 — 내용 미확인)' };
// 12-11: 회사 화면 ↔ 상업 등기 짝(수집기 annotate_pairs) — 짝 쪽 지금 상태. 한쪽만 바뀐 변화(missing·still)는 머리줄에 '한쪽만 바뀜'
// 12-12 page_changes: 열리지 않은 등기·페이지의 까닭이 파이썬 예외 이름 그대로 나왔다('슬로바키아 법인 등기(RPO) ReadTimeout') — 기자가 읽는 말로
// 12-22 운영: 호주 TRN·EPR(기자 컴퓨터 브라우저 수집)이 '브라우저 수집 실패(Page 59B123EE6A588ECA974CB77E45F1A88C no)'처럼 브라우저 확장의
// 영문 글과 탭 번호를 잘린 채 보였다 — 'Page <탭 번호> no longer works'는 수집하던 탭이 닫히거나 끊긴 것
const FETCH_ERR_KO = [[/\b(?:ReadTimeout|ConnectTimeout|TimeoutError|Timeout)\b/g, '응답 시간 초과'], [/\bConnectionError\b/g, '연결 실패'], [/\bSSLError\b/g, '보안 연결 오류'],
  [/\bPage [0-9A-Fa-f]{16,}(?: no\b[^)]*)?/g, '수집하던 브라우저 탭이 닫히거나 끊김']];
// 12-19 운영: 문제 임원 점검 '미확인' 줄이 'ConnectTimeout: HTTPSConnectionPool(host='www.pipc.go.kr', port=443): Max re'처럼 파이썬 연결 풀 글을
// 잘린 채 그대로 보였다 — 연결 풀 글은 주소(host)만 남긴다
const POOL_ERR = /:?\s*HTTPS?ConnectionPool\(host='?([^',)\s]+)'?[\s\S]*$/;
export const fetchErrKo = (s) => FETCH_ERR_KO.reduce((t, [re, ko]) => t.replace(re, ko), String(s ?? '').replace(POOL_ERR, (_, host) => ` — ${host}`)).trim();
const PAIR_SHORT = { has: '짝에도 있음', missing: '짝엔 없음', still: '짝엔 남아 있음', gone: '짝에서도 빠짐', unknown: '짝 미확인' };
function pairLine(e) {
  const p = e.pair ?? {};
  const where = p.label ?? p.id ?? '짝 페이지';
  const own = e.registry ? '등기만 바뀜(회사 발표·화면 수정 전일 수 있음)' : '회사 화면만 바뀜(등기는 보통 늦게 반영)';
  const text = { has: `${where}에도 있음`, gone: `${where}에서도 빠짐`, unknown: `${where} 미확인(열리지 않음·명단 없음)`,
    missing: `${where}엔 아직 없음 — ${own}`, still: `${where}엔 아직 남아 있음 — ${own}` }[p.state] ?? `${where} 상태 ${p.state}`;
  const first = p.first && p.first !== p.state ? ` (처음 잡혔을 땐 '${PAIR_SHORT[p.first] ?? p.first}')` : '';
  return `   짝 비교(회사 화면↔등기): ${text}${first}${p.basis ? ` · ${p.basis} 기준` : ''}`;
}
async function leadershipSection(ctx, q, days, limit, showCurrent) {
  const doc = await readFeed(ctx, 'leadership-watch');
  if (!doc) return ['\n[해외 법인 경영진(인사)] 결과 없음 — 미확인(매일 06:20·평일 16:40 실행 확인)'];
  if (doc.broken) return ['\n[해외 법인 경영진(인사)] 저장 형식 오류 — 미확인'];
  const from = new Date(ctx.now.getTime() - days * 86400000).toISOString();
  const pages = (doc.pages ?? []).filter((p) => matches(q, p.company, p.label, p.url, ...(p.press ?? []), ...Object.keys(p.people ?? {})));
  const events = (doc.events ?? []).filter((e) => !(new Date(e.detectedAt).toISOString() < from) && matches(q, e.company, e.label, e.name, e.title, ...(e.press ?? [])));
  // 12-24 운영: page_changes(company='EV4')가 경영진 구역에 '페이지 0/0 읽힘 · 변화 없음'을 적었다 — 낱말에 맞는 감시 페이지가 없다는 것이지 확인한 결과가 아니다
  if (q && !pages.length && !events.length) return [`\n[해외 법인 경영진(인사)] '${q}'에 맞는 감시 페이지 없음(감시 ${(doc.pages ?? []).length}곳 — 이 낱말로 보는 페이지가 없어 변화 여부를 말할 수 없음)`];
  const ok = pages.filter((p) => p.status === 'ok');
  // 12-12: 저장된 결과 뒤 GitHub 실행 실패를 구역 머리에(radar_today에만 실패 줄이 있었다)
  const runNote = await runFailNote(ctx, 'leadership-watch.yml', doc.generatedAt);
  const out = [`\n[해외 법인 경영진(인사) · 출입처 해외 법인 공식 경영진·이사회 페이지·상업 등기(체코·슬로바키아·폴란드) · 확인 ${kstAt(doc.generatedAt)}${ageNote(ctx, doc.generatedAt)} · 최근 ${days}일] 변화 ${events.length}건 · 페이지 ${ok.length}/${pages.length} 읽힘`];
  if (runNote) out.push(runNote);
  const bad = pages.filter((p) => p.status !== 'ok');
  // 12-17: 등기가 호출 제한(429)을 준 뒤 3시간은 부르지 않는다(status waiting · reason) — 실패가 아니라 대기, 그 사이 변화는 미확인
  if (bad.length) out.push(`미확인(변화 없음 아님): ${bad.map((p) => `${p.label}(${p.status === 'waiting' ? `대기 — ${p.reason ?? '호출 제한'}` : fetchErrKo(p.error ?? p.note ?? p.status)}${p.finalUrl ? ` → ${p.finalUrl}` : ''})`).join(', ')}`);
  // 12-17: 직전 정상 조회가 3시간 안인 등기는 다시 부르지 않고 그 결과를 둔다(reused · 조회 시각은 그때 것)
  const reused = pages.filter((p) => p.reused && p.status === 'ok');
  if (reused.length) out.push(`등기 ${reused.length}곳은 직전 조회 결과 그대로(${reused.map((p) => `${p.label} ${kstAt(p.checkedAt)}`).join(', ')}) — 3시간 안에는 다시 부르지 않음`);
  out.push(...(doc.rules ?? []).map((r) => `규칙: ${r}`));
  const pairRows = (doc.pairs ?? []).filter((r) => matches(q, r.company, r.siteLabel, r.registryLabel, ...(r.registryOnly ?? []), ...(r.siteTopOnly ?? [])));
  if (pairRows.length) {
    out.push(`짝 비교(회사 화면↔등기 명단): ${pairRows.map((r) => (r.registryCount == null ? `${r.siteLabel} — ${r.status}`
      : `${r.siteLabel}: 등기 ${r.registryCount}명 중 화면에 ${r.onSite}명${(r.registryOnly ?? []).length ? ` — 등기에만 ${r.registryOnly.join(', ')}` : ''}`
        + `${(r.siteTopOnly ?? []).length ? ` — 화면 대표급인데 등기에 없음 ${r.siteTopOnly.join(', ')}` : ''}${r.status !== 'ok' ? ` (${r.status})` : ''}`)).join(' · ')}`);
  }
  const rank = { A: 0, B: 1, C: 2 };   // 12-11: C(참고 — 옛 기록 정리 등)는 B 뒤로(전에는 A 밖이 모두 같은 자리라 B·C 순서가 흔들렸다)
  const order = [...events].sort((a, b) => (rank[a.tier] ?? 3) - (rank[b.tier] ?? 3) || String(b.detectedAt).localeCompare(String(a.detectedAt)));
  for (const e of order.slice(0, limit)) {
    const oneSide = ['missing', 'still'].includes(e.pair?.state) ? ' · 한쪽만 바뀜' : '';
    // 12-19: 같은 대표급 자리에 빠진 이름 하나·새 이름 하나(수집기 pair_swaps) — 새 이름 줄이 교체 한 줄, 빠진 이름 줄은 참고(C)로 그 줄을 가리킨다
    // 12-19 운영: 현대차 유럽 법인 뉴스룸(자사 해외 법인 — 한국 언급 조건 없음)의 「HMETC 법인장 선임」이 '본사 보도자료(한국 언급·인사)'·
    // '인사 낱말 둘레의 한국 언급'으로 나왔다 — 본사도 아니고 한국 언급으로 잡은 것도 아니다. 수집기 글('자사 법인 뉴스룸')로 가린다
    const own = e.kind === 'release' && /자사 법인 뉴스룸/.test(e.text ?? '');
    out.push(`- ${kstAt(e.detectedAt)} · ${e.tier} · ${e.company} · ${e.registry && e.kind === 'recent' ? '최근 선임(등기에 적힌 날짜)' : own ? '자사 해외 법인 보도자료(인사)' : e.replaces ? '교체로 보임(같은 자리 새 이름·빠진 이름)' : e.replacedBy ? '빠진 이름(교체 줄에 묶음)' : LDR_KIND[e.kind] ?? e.kind}${e.top ? ' · 대표급' : ''}${oneSide}${e.stale ? ' · 옛 기록 정리' : ''}`);
    out.push(`   ${e.text}`);
    if (e.pair) out.push(pairLine(e));
    out.push(`   원문: ${e.url}`);
    out.push(own ? '   검증 상태: 출입처 자사 해외 법인 공식 보도자료(자동 — 제목·첫머리의 인사 낱말). 직책·발령일·전임은 원문·회사 확인, 국내 보도 대조는 radar_today'
      : e.kind === 'release' ? '   검증 상태: 본사 공식 보도자료(자동 — 인사 낱말 둘레의 한국 언급). 한국 법인 인사인지·발령일·후임은 원문·회사 확인, 국내 보도 대조는 radar_today'
      // 12-17: 폴란드 등기 일일 변경 목록(Biuletyn) — 법인 번호가 목록에 오른 것만 안다
      : e.kind === 'entry' ? '   검증 상태: 폴란드 법원 등기 일일 변경 목록(KRS Biuletyn 공개 API)에 법인 번호가 오른 것만 확인(자동) — 무엇이 바뀌었는지는 모름. KRS 검색 화면(wyszukiwarka-krs.ms.gov.pl)의 무료 현재 발췌로 확인, 공개 API 발췌가 따라잡으면 사람 변화가 있었는지 이 줄에 붙음'
      : e.registry === 'pl-krs' ? '   검증 상태: 폴란드 법원 등기(KRS 공개 API) 법정 기관 구성원 비교(자동) — 이름은 API가 가림(첫 글자만), 날짜는 등기 기록일(선임일 아님). 실명은 KRS 검색 화면(wyszukiwarka-krs.ms.gov.pl)의 무료 발췌, 법인장 여부·후임은 회사 확인, 국내 보도 대조는 radar_today'
      : e.registry ? '   검증 상태: 공식 상업 등기의 법정 기관 구성원 비교(자동) — 등기에 적힌 이름·선임일. 법인장 여부·직책·후임은 회사 확인, 국내 보도 대조는 radar_today'
      : '   검증 상태: 공식 페이지의 이름·직함 비교(자동) — 인사 발표 아님. 발령일·사유·후임은 회사 확인, 국내 보도 대조는 radar_today');
  }
  if (order.length > limit) out.push(`(${order.length - limit}건 더: limit)`);
  if (!events.length) out.push('이 기간 잡힌 이름·직함 변화 없음(읽히지 않은 페이지는 미확인).');
  if (showCurrent) {
    out.push('\n현재 경영진(페이지에 적힌 그대로):');
    for (const p of pages.filter((x) => !x.feed)) {      // 본사 보도자료 RSS는 명단이 없다
      const people = Object.entries(p.people ?? {});
      const note = p.status !== 'ok' ? ` (이번 확인 ${p.status} — 직전 정상 상태)` : '';
      out.push(`- ${p.label}${note}: ${people.length ? people.map(([n, t]) => `${n} — ${t}${p.dated?.[n] ? ` (${p.dated[n].date})` : ''}`).join(' / ') : '없음'}`);
    }
  }
  return out;
}

// 12-24: 다른 주소로 넘어간 지 얼마인지(page_watch.py redirectedSince) — 오래 넘어가 있으면 그 페이지 감시는 사실상 멈춘 것
export function movedSince(ctx, p) {
  const at = Date.parse(p?.redirectedSince ?? '');
  if (!Number.isFinite(at)) return '';
  const days = Math.floor((ctx.now.getTime() - at) / 86400000);
  const kst = new Date(at + 9 * 3600000).toISOString();
  const from = `${kst.slice(5, 10)}${p.redirectedSinceKnown === false ? ' 확인' : ''}부터`;
  return ` (${from}${days >= 1 ? ` · ${days + 1}일째` : ''}${p.redirectedSinceKnown === false ? ' — 그 전부터였을 수 있음' : ''})`;
}

export async function pageChanges(ctx, args) {
  const days = clampInt(args.days, 1, 90, 14);
  const q = String(args.company ?? '').trim();
  const lead = await leadershipSection(ctx, q, days, clampInt(args.limit, 1, 40, 15), args.show_current === true || args.show_current === 'true');
  if (args.section === 'leadership') return textResult(lead.join('\n').trim());
  const doc = await readFeed(ctx, 'page-watch');
  if (!doc) return textResult([missing('해외 공식 페이지 변경', '평일 06:30·18:30').content[0].text, ...lead].join('\n'));
  if (doc.broken) return textResult(['저장된 페이지 감시 결과 형식 오류 — 미확인.', ...lead].join('\n'));
  const from = new Date(ctx.now.getTime() - days * 86400000).toISOString();
  const events = (doc.events ?? []).filter((e) => new Date(e.detectedAt).toISOString() >= from && matches(q, e.company, e.label, e.url));
  const pages = (doc.pages ?? []).filter((p) => matches(q, p.company, p.label, p.url));
  // 12-24: 낱말에 맞는 감시 페이지가 없으면 '페이지 0/0 열림 · 변화 없음' 대신 그렇게 적는다(경영진 구역과 같은 까닭)
  if (q && !pages.length && !events.length) {
    return textResult([`해외 공식 페이지 변경 · '${q}'에 맞는 감시 페이지 없음(감시 ${(doc.pages ?? []).length}곳 — 이 낱말로 보는 페이지가 없어 변화 여부를 말할 수 없음) · 확인 ${String(doc.generatedAt).slice(0, 16)}`, ...lead].join('\n'));
  }
  const failed = pages.filter((p) => p.status === 'failed');
  const moved = pages.filter((p) => p.status === 'redirected');
  const out = [`해외 공식 페이지 변경 · 최근 ${days}일 ${events.length}건 · 페이지 ${pages.length - failed.length}/${pages.length} 열림 · 확인 ${String(doc.generatedAt).slice(0, 16)}${ageNote(ctx, doc.generatedAt)}`];
  const runNote = await runFailNote(ctx, 'page-watch.yml', doc.generatedAt);
  if (runNote) out.push(runNote);
  if (failed.length) out.push(`미확인(변화 없음 아님): ${failed.map((p) => `${p.label}(${p.error})`).join(', ')}`);
  if (moved.length) out.push(`다른 주소로 넘어가는 페이지(문구 비교 안 함 — 제 페이지로 열리면 '페이지 열림'): ${moved.map((p) => `${p.label} → ${p.finalUrl}${movedSince(ctx, p)}`).join(', ')}`);
  out.push(...(doc.rules ?? []).map((r) => `규칙: ${r}`));
  for (const e of events.slice(0, clampInt(args.limit, 1, 40, 15))) {
    out.push(`\n${String(e.detectedAt).slice(0, 16)} · ${e.label}${e.scope === 'site' ? ' [사이트 공통]' : ''}`);
    if (!e.scope) out.push('   주의: 사이트 공통 메뉴 문구를 걸러내기 전 기록 — 메뉴·배너 문구 변화일 수 있음');
    out.push(`   비교 기준: ${e.baselineSource}${e.baselineDate ? ` ${e.baselineDate}` : ''} → ${String(e.detectedAt).slice(0, 10)}`);
    if (e.kind === 'moved') out.push(`   페이지 넘어감: 이 주소가 ${e.movedTo}(으)로 넘어간다 — 차종 페이지 내림·판매 중단·개편 가능성(회사 확인)`);
    if (e.kind === 'opened') out.push(`   페이지 열림: 전에는 ${e.openedFrom}(으)로 넘어가던 주소가 제 페이지로 열렸다 — 출시 준비 신호일 수 있음(회사 확인)`);
    if (e.redirectNote) out.push(`   주의: ${e.redirectNote}`);
    // 가격 줄은 페이지에서 그 앞에 있던 차명을 붙인다(배치로 추정 — '근처 차명')
    const near = (cat, x) => (cat === 'price' && e.priceModels?.[String(x).toLowerCase()] ? `${x}(근처 차명 ${e.priceModels[String(x).toLowerCase()]})` : x);
    // 6개만 보이면 남은 수를 적는다(12-12: 싼타페 '가격 줄 9개 모두 +$100'인데 줄은 6개만 보여 셈이 안 맞아 보였음)
    const shown = (cat, list) => `${list.slice(0, 6).map((x) => near(cat, x)).join(' / ')}${list.length > 6 ? ` 외 ${list.length - 6}개` : ''}`;
    for (const [cat, list] of Object.entries(e.removed ?? {})) out.push(`   − ${CAT_KO[cat] ?? cat}: ${shown(cat, list)}`);
    for (const [cat, list] of Object.entries(e.added ?? {})) out.push(`   + ${CAT_KO[cat] ?? cat}: ${shown(cat, list)}`);
    const uni = uniformPriceNote(e);
    const priceNote = uni || mostlyUniformPriceNote(e);
    if (priceNote) out.push(`   ${priceNote.replace(/^ · /, '')}`);
    out.push(`   원문: ${e.url}`);
    out.push('   검증 상태: 페이지 문구 비교(자동). 공식 발표·변경 사유는 미확인 — 회사 확인과 과거 발표(보도자료·모터쇼) 대조 필요');
  }
  if (!events.length) out.push('\n이 기간 잡힌 문구 변화 없음(열리지 않은 페이지는 미확인).');
  if (args.show_current === true || args.show_current === 'true') {
    out.push('\n현재 문구:');
    for (const [dom, site] of Object.entries(doc.sites ?? {})) {
      const sig = site.signals ?? {};
      const line = ['timing', 'limited', 'price', 'status'].map((k) => (sig[k] ?? []).slice(0, 3).join(' / ')).filter(Boolean).join(' · ');
      if (line && matches(q, site.company, dom)) out.push(`- [${dom} 공통 메뉴·배너] ${line}`);
    }
    for (const p of pages.filter((x) => x.status === 'ok')) {  // 넘어가는 페이지는 문구가 없다
      const sig = p.signals ?? {};
      out.push(`- ${p.label}: ${['timing', 'limited', 'price', 'status'].map((k) => (sig[k] ?? []).slice(0, 3).join(' / ')).filter(Boolean).join(' · ') || '신호 문구 없음'}`);
    }
  }
  out.push(...lead);
  return textResult(out.join('\n'));
}

const AWARD_DAYS = 120;

// Overseas public-buyer award notices (overseas-awards feed), shown under partner_filings so no new connector tool is needed.
async function awardSection(ctx, q, onlyNew, limit) {
  const doc = await readFeed(ctx, 'overseas-awards');
  if (!doc) return ['\n[해외 발주처 낙찰] 결과 없음 — 미확인(평일 06:50·17:30 실행 확인)'];
  if (doc.broken) return ['\n[해외 발주처 낙찰] 저장 형식 오류 — 미확인'];
  const by = {};
  for (const c of doc.checks ?? []) {
    const b = (by[c.source] ??= { ok: 0, all: 0, failed: [] });
    b.all += 1;
    if (c.status === 'failed') b.failed.push(`${c.query}(${c.error ?? '실패'})`); else b.ok += 1;
    if (c.note && /미확인/.test(c.note)) b.failed.push(`${c.query}(${c.note})`);
    else if (c.note && c.source === '바레인 입찰위원회 개찰') b.scope = c.note;  // 읽은 개찰 범위(0건이 어디까지인지)
  }
  const from = new Date(ctx.now.getTime() - AWARD_DAYS * 86400000).toISOString().slice(0, 10);
  const all = (doc.items ?? []).filter((x) => String(x.published ?? x.firstSeen).slice(0, 10) >= from && (!onlyNew || x.isNew)
    && matches(q, x.company, ...(x.companies ?? []), (x.winners ?? []).join(' '), x.bidder, x.buyer, x.title, x.buyerCountry))
    // 12-13: 공동 낙찰(LS전선·대한전선 컨소시엄)은 첫 출입처만 적고 company=대한전선으로 찾으면 빠지던 것 — 출입처를 모두 적고 모두로 찾는다
    .map((x) => ((x.companies ?? []).length > 1 ? { ...x, company: x.companies.join('·') } : x));
  const rank = { A: 0, B: 1, C: 2 };
  const rows = all.filter((x) => q || x.tier !== 'C').sort((a, b) => (rank[a.tier] ?? 3) - (rank[b.tier] ?? 3)
    || String(b.published ?? '').localeCompare(String(a.published ?? '')));
  const others = all.length - rows.length;
  const runNote = await runFailNote(ctx, 'overseas-awards.yml', doc.generatedAt);
  const out = [`\n[해외 발주처 낙찰 · ${doc.coverage ?? 'EU TED·영국 FTS·세계은행·바레인'} · 공고 최근 ${AWARD_DAYS}일] 출입처 ${rows.length}건${others ? ` · 출입처 밖 한국 기업 ${others}건(company 낱말로 보기)` : ''} · 확인 ${String(doc.generatedAt).slice(0, 16)}${ageNote(ctx, doc.generatedAt)}`,
    ...(runNote ? [runNote] : []),
    `원천: ${Object.entries(by).map(([k, b]) => `${k} ${b.ok}/${b.all} 정상${b.failed.length ? `(미확인: ${b.failed.slice(0, 3).join(', ')})` : ''}`).join(' · ')}`,
    ...Object.entries(by).filter(([, b]) => b.scope).map(([k, b]) => `범위: ${k} — ${b.scope}`),
    ...(doc.rules ?? []).map((r) => `규칙: ${r}`)];
  for (const x of rows.slice(0, limit)) {
    const value = x.value ? `${x.currency ?? ''} ${Number(x.value).toLocaleString('en-US', { maximumFractionDigits: 0 })}${x.valueOcr ? '(글자 인식 값 — PDF 확인)' : ''}` : '금액 미기재';
    const ids = (x.winnerIds ?? []).length ? `, 식별번호 ${x.winnerIds.join('·')}` : '';
    out.push(`\n${x.isNew ? '[신규] ' : ''}${x.published ?? (x.reportMonth ? `${x.reportMonth} 월간 낙찰 보고서` : '공고일 미기재')} · ${x.source} ${x.kind} · ${x.company ?? '출입처 밖 한국 기업'} · 발주 ${x.buyer}${x.buyerCountry ? `(${x.buyerCountry})` : ''}`);
    if (x.bidder) {  // 바레인 개찰: 응찰 회사·응찰가 공개(낙찰 아님)
      const money = (v) => `${x.currency ?? ''} ${Number(v).toLocaleString('en-US', { maximumFractionDigits: 3 })}`;
      const rank = x.rank ? `응찰가 ${x.rank}위/${x.priced}곳${x.lowest ? '(최저가)' : ''}` : '응찰가 순위 없음(가격 미공개 단계이거나 탈락)';
      const others = (x.others ?? []).map((o) => `${o.name} ${money(o.value)}`).join(' / ');
      out.push(`   잡힌 사실: 응찰 ${x.bidder} ${x.value ? money(x.value) : '응찰가 미공개'}${x.options > 1 ? `(옵션 ${x.options}개 중 낮은 값)` : ''} · 상태 ${x.bidStatus || '미기재'} · ${rank} · 응찰 ${x.bidCount ?? '?'}곳${others ? ` · 다른 응찰 ${others}` : ''} · ${x.title}`);
      out.push(`   원문: ${x.url ?? '링크 없음'}`);
      out.push('   검증 상태: 입찰위원회 개찰 결과(응찰가 공개) — 낙찰 아님. 최저가도 기술 평가·협상으로 바뀔 수 있다. 낙찰 여부는 입찰위원회 결정·월간 낙찰 보고서·회사로, 보도 여부는 news_check로 확인');
      continue;
    }
    const more = (x.winnerCount ?? (x.winners ?? []).length) - Math.min(2, (x.winners ?? []).length);
    const who = (x.winners ?? []).slice(0, 2).join(' / ') + (more > 0 ? ` 외 ${more}곳` : '');
    // 바레인 월간 보고서 줄은 낙찰자 칸이 따로 없다 — 이름이 맞은 출입처를 보고서 줄 표시와 함께(digest와 같은 꼴)
    const whoText = who || (x.company ? `${x.company}(보고서 줄${x.ocr ? ', 글자 인식' : ''})` : '보고서 줄 참조');
    out.push(`   잡힌 사실: 낙찰자 ${whoText}${(x.winnerCountry ?? []).length ? `(${more > 0 ? '낙찰자 전체 국가 ' : ''}${x.winnerCountry.join('·')}${ids})` : ''} · ${x.title} · ${value}${x.priceKind ? `(${x.priceKind})` : ''}${x.concluded ? ` · 계약 ${x.concluded}` : ''}${x.report ? ` · ${x.report}` : ''}`);
    out.push(`   원문: ${x.url ?? '링크 없음'}${x.official ? ` · 정부전자조달망 ${x.official}` : ''}`);
    out.push(`   검증 상태: 공고의 낙찰자 칸${x.source === '바레인 입찰위원회' ? (x.ocr ? '(월간 보고서 스캔 이미지를 글자 인식(OCR)으로 읽은 줄 — 이름·금액 오독 가능, 발주처·금액·낙찰자는 PDF 원문 확인)' : '(월간 보고서 줄 — 발주처·금액은 PDF 원문 확인)') : x.official ? '(대만 PCC 공고의 得標廠商 — g0v 공개 미러로 찾음, 금액 NT$)' : ''}. 계약 범위·금액·출입처 공시·보도 여부는 원문과 news_check로 확인`);
  }
  if (rows.length > limit) out.push(`… 남은 ${rows.length - limit}건`);
  if (!rows.length) out.push('조건에 맞는 출입처 낙찰 없음(위 미확인 원천은 0건 아님).');
  return out;
}

// UK Companies House new incorporations (overseas-registry feed), shown under partner_filings.
async function registrySection(ctx, q, onlyNew, limit) {
  const doc = await readFeed(ctx, 'overseas-registry');
  if (!doc) return ['\n[해외 법인 등기(영국)] 결과 없음 — 미확인(평일 06:00 실행 확인)'];
  if (doc.broken) return ['\n[해외 법인 등기(영국)] 저장 형식 오류 — 미확인'];
  const checks = doc.checks ?? [];
  const bad = checks.filter((c) => c.status !== 'ok');
  const all = (doc.companies ?? []).filter((x) => (!onlyNew || x.isNew) && matches(q, x.company, x.name, (x.psc ?? []).join(' '), x.address));
  const rows = all.filter((x) => q || x.tier !== 'C');
  const nA = all.filter((x) => x.tier === 'A').length;
  const nB = all.filter((x) => x.tier === 'B').length;
  const nC = all.length - nA - nB;
  const runNote = await runFailNote(ctx, 'overseas-registry.yml', doc.generatedAt);
  const out = [`\n[해외 법인 등기 · 영국 Companies House · 보관 ${(doc.companies ?? []).length}곳(첫 실행은 1년 전 설립부터, 이번 조회는 설립 ${doc.windowStart ?? '?'} 이후)] 출입처 지배 주주 ${nA}건 · 지배 주주 미기재·본사 이름 ${nB}건 · 이름만 같은 법인 ${nC}건${q ? ` · 낱말 '${q}'로 ${rows.length}건 표시` : nC ? '(company 낱말로 보기)' : ''} · 확인 ${String(doc.generatedAt).slice(0, 16)}${ageNote(ctx, doc.generatedAt)}`,
    ...(runNote ? [runNote] : []),
    `원천: 질의 ${checks.length - bad.length}/${checks.length} 정상${bad.length ? `(미확인: ${bad.slice(0, 3).map((c) => `${c.source}(${c.error ?? c.status})`).join(', ')})` : ''}`,
    ...(doc.rules ?? []).map((r) => `규칙: ${r}`)];
  for (const x of rows.slice(0, limit)) {
    out.push(`- ${x.isNew ? '[신규] ' : ''}${x.created ?? '?'} 설립 · ${x.company} · ${x.name} (${x.number}, ${x.status ?? '상태 미상'})${x.note ? ` — ${x.note}` : ''}`);
    out.push(`   잡힌 사실: 지배 주주 ${(x.psc ?? []).join(', ') || '미기재'} · SIC ${(x.sic ?? []).join(',') || '미기재'} · 등기 주소 ${x.address || '미기재'}`);
    out.push(`   원문: ${x.url}`);
  }
  if (rows.length > limit) out.push(`… 남은 ${rows.length - limit}건`);
  if (!rows.length) out.push('출입처가 지배 주주인 새 법인 없음(위 미설정·실패는 0건 아님).');
  else if (!nA) out.push('(지배 주주가 출입처 본사로 확인된 법인은 없음 — 위 줄은 이름만 같거나 지배 주주 미기재)');
  out.push(...investeeSection(ctx, doc, q, onlyNew, limit));
  return out;
}

// 12-07: 출입처 출자 영국 법인 상태(DART 타법인 출자 현황 → Companies House 회사 상태·법정관리·청산·해산 서류) — 경쟁지 「현대모비스,
// 6년 베팅한 英 '엔비직스' 법정관리」를 못 본 뒤. 사건은 수집기가 만든 글(text) 그대로, 지금 정상 아닌 출자 법인(감시 전부터)은 맨 아래 한 줄.
const INVESTEE_STATUS_KO = { active: '정상', administration: '법정관리', liquidation: '청산', receivership: '관리인 관리', 'voluntary-arrangement': '채무조정(CVA)',
  'insolvency-proceedings': '도산 절차', dissolved: '해산', 'converted-closed': '전환·폐쇄', closed: '폐쇄', removed: '삭제' };
export function investeeSection(ctx, doc, q, onlyNew, limit) {
  const inv = doc?.investees ?? [];
  const checks = doc?.investeeChecks ?? [];
  if (!inv.length && !checks.length) return [];
  const c = doc.investeeCounts ?? {};
  const bad = checks.filter((x) => x.status !== 'ok');
  const ev = (doc.investeeEvents ?? []).filter((e) => (!onlyNew || e.isNew) && matches(q, (e.companies ?? []).join(' '), e.name, e.text));
  const out = [`\n[출입처 출자 영국 법인 상태 · DART 출자 현황 → Companies House · 출자 목록 ${String(doc.investeeRefreshed ?? '').slice(0, 10) || '미확인'} 기준] 찾는 이름 ${c.listed ?? inv.length}곳${c.base ? `(영국식 ${(c.listed ?? inv.length) - c.base} · 다른 나라 출자 법인의 본이름 ${c.base} — 같은 이름 영국 법인)` : ''} · 이름 일치 ${c.matched ?? 0}곳 지켜봄 · 못 찾음 ${c.none ?? 0} · 동명 여럿 ${c.ambiguous ?? 0}${c.namesake ? ` · 동명 남의 회사(지배 주주가 다른 계열) ${c.namesake}` : ''} · 찾기 대기 ${c.pending ?? 0}${c.tableNames ? ` · 정기보고서 종속·관계기업 표(소재지 영국)에서 더한 이름 ${c.tableNames}${c.aliasNames ? `(출자 현황 약칭 풀이 ${c.aliasNames})` : ''}` : ''} · 최근 120일 사건 ${ev.length}건`,
    `원천: ${checks.length - bad.length}/${checks.length} 정상${bad.length ? `(미확인 — 0건 아님: ${bad.slice(0, 3).map((x) => `${x.source}(${x.error ?? x.status})`).join(', ')})` : ''}`,
    '규칙: 이름 일치로 찾은 영국 법인 — 같은 법인인지 등기 원문(주소·임원·설립일)으로 확인. 본이름 일치(예: 출자 법인 ENVISICS, INC. ↔ 영국 ENVISICS LTD)는 자회사·관계사인지 주주·임원으로 확인. 지분율·장부가액은 정기보고서 표 값(단위는 보고서 표 머리). 처음 본 법인의 지난 상태·서류는 기준선(14일 안은 새 항목).'];
  for (const e of ev.slice(0, limit)) {
    out.push(`- ${e.isNew ? '[신규] ' : ''}${e.date} · ${e.tier} · ${e.text}`);
    out.push(`   원문: ${e.url}`);
  }
  if (ev.length > limit) out.push(`… 남은 ${ev.length - limit}건`);
  if (!ev.length) out.push('최근 120일 법정관리·청산·해산·이사 선임·사임 서류·상태 변화 없음(위 미확인 원천은 0건 아님).');
  // 12-07 3판 운영: 이름 일치 8곳이 어디인지 화면에서 알 수 없었다(엔비직스를 지켜보는지 확인하려면 저장소를 열어야 했다) — 지켜보는 법인을 적고,
  // 낱말로 좁히면 지켜보지 않는 이름의 찾기 결과(못 찾음·동명 여럿·동명 남의 회사·찾기 대기)도 적는다
  const holderOf = (r) => [...new Set((r.holders ?? []).map((h) => h.company))].join('·');
  const watched = inv.filter((r) => r.match === 'exact' && r.number && matches(q, holderOf(r), r.title, r.name, r.renamedFrom));
  if (watched.length) {
    out.push(`지켜보는 법인 ${watched.length}곳${q ? `('${q}')` : ''}: ${watched.slice(0, 12).map((r) => `${r.title ?? r.name}(${r.number}${r.renamedFrom ? `, 옛 이름 ${r.renamedFrom}` : ''}) ${INVESTEE_STATUS_KO[r.status] ?? r.status ?? '상태 미확인'}`
      + ` · 출자 ${holderOf(r) || '?'}${r.mode === 'base' ? ` · 본이름 일치(출자 법인 ${r.name})` : ''}${r.pscUnchecked ? ' · 지배 주주 미확인' : ''}`
      + `${(r.holders ?? []).some((h) => h.alias) ? ` · 출자 현황 약칭 ${[...new Set(r.holders.filter((h) => h.alias).map((h) => h.alias))].join('·')}` : ''}`
      + `${(r.holders ?? []).every((h) => h.via) && (r.holders ?? []).length ? ' · 종속·관계기업 표' : ''}`).join(' / ')}${watched.length > 12 ? ` … 남은 ${watched.length - 12}곳` : ''}`);
  }
  if (q) {
    const KO = { none: '못 찾음', ambiguous: '동명 여럿', namesake: '동명 남의 회사(지배 주주가 다른 계열)' };
    const rest = inv.filter((r) => !(r.match === 'exact' && r.number) && r.match !== 'dup' && matches(q, holderOf(r), r.title, r.name));   // dup: 같은 법인을 다른 이름 줄로 찾은 것(한 줄로 지켜봄)
    if (rest.length) {
      out.push(`'${q}' 출자 법인 중 지켜보지 않는 이름 ${rest.length}곳: ${rest.slice(0, 12).map((r) => `${r.name}${r.mode === 'base' ? '(본이름)' : ''} — ${r.match ? KO[r.match] ?? r.match : '찾기 대기'}`
        + `${r.match === 'namesake' && r.title ? ` ${r.title}(${r.number})` : ''}${r.match === 'ambiguous' && r.candidates ? ` ${r.candidates}곳` : ''}`).join(' / ')}${rest.length > 12 ? ` … 남은 ${rest.length - 12}곳` : ''}`);
    }
  }
  const odd = inv.filter((r) => r.match === 'exact' && r.status && !['active', 'open'].includes(r.status)
    && matches(q, (r.holders ?? []).map((h) => h.company).join(' '), r.title, r.name, r.renamedFrom));
  if (odd.length) {
    out.push(`(지금 정상 아닌 출자 법인 ${odd.length}곳 — 감시 시작 전부터의 상태 포함: ${odd.slice(0, 6).map((r) => `${r.title ?? r.name}(${r.number}${r.renamedFrom ? `, 옛 이름 ${r.renamedFrom}` : ''}) ${INVESTEE_STATUS_KO[r.status] ?? r.status}${r.case ? ` · ${String(r.case).slice(0, 90)}` : ''} · 출자 ${[...new Set((r.holders ?? []).map((h) => h.company))].join('·')}`).join(' / ')})`);
  }
  return out;
}

// 12-12 운영: 인도 법인 11-24 공시·헝가리 한국타이어 11-26 점검 보고가 12-12에도 [신규]로 떴다 — 이벤트는 120일 보관이라
// 이벤트 id만으로 [신규]를 붙이면 넉 달 내내 새것으로 보인다. [신규]·새 항목만 보기는 수집 기준 14일 안에 처음 잡힌 것만(영국 등기 '14일 안은 새 항목'과 같은 창)
export const NEW_EVENT_DAYS = 14;
export function freshEventIds(doc, key = (e) => e.id, days = NEW_EVENT_DAYS) {
  const ref = Date.parse(doc?.generatedAt ?? '');
  return new Set((doc?.events ?? []).filter((e) => {
    const t = Date.parse(e?.detectedAt ?? '');
    return !Number.isFinite(ref) || !Number.isFinite(t) || ref - t <= days * 86400000;
  }).map(key));
}

// 유럽 공장 환경영향평가(eu_site_permit_watch.py, 12-07): 슬로바키아 질리나 지방청 EIA 게시 목록의 출입처 신청(기아·현대모비스 슬로바키아 공장).
// 제목에 회사 이름이 없는 공고가 많아 수집기가 새 PDF 표의 신청인(Navrhovateľ)·사업 이름을 읽는다. 본문 언급(이웃 공장 등, C)은 include_routine으로.
const HU_SEARCH = 'https://kormanyhivatalok.hu/dokumentumtar?combine=Hankook';   // 수집기(scripts/eu_site_permit_watch.py HU_LIST)가 읽는 검색 목록

// 12-24: 멕시코 결정 줄의 날짜 칸(「… KIA SOLAR PANEL MIA PARTICULAR 25/OCT/24 02/DIC/26 25 AÑOS」)이 대목 안에 스페인어 약어로만 있어
// 게재일 미기재 줄에서 언제 낸 사업인지·언제 결정됐는지 바로 안 보였다 — 줄의 날짜를 서기로 풀어 따로 적는다(칸 이름은 원문 표 머리)
const MX_MONTHS = { ENE: 1, FEB: 2, MAR: 3, ABR: 4, MAY: 5, JUN: 6, JUL: 7, AGO: 8, SEP: 9, SEPT: 9, OCT: 10, NOV: 11, DIC: 12 };
export function mxRowDates(snippet) {
  const out = [];
  for (const m of String(snippet ?? '').matchAll(/(?<![\d/])(\d{1,2})[/-](ENE|FEB|MAR|ABR|MAY|JUN|JUL|AGO|SEPT?|OCT|NOV|DIC)[/-](\d{2}|\d{4})(?![\d/])/gi)) {
    const y = m[3].length === 2 ? 2000 + Number(m[3]) : Number(m[3]);
    const d = Number(m[1]);
    if (d < 1 || d > 31) continue;
    out.push(`${y}-${String(MX_MONTHS[m[2].toUpperCase()]).padStart(2, '0')}-${String(d).padStart(2, '0')}`);
  }
  return out;
}

export function euSiteSection(doc, q = '', limit = 20, onlyNew = false, ctx = null, all = false) {
  // 12-07 2판: 체코 환경영향평가 정보시스템(CENIA IS EIA) 최근 변경 목록도 — 현대차 체코(노쇼비체)·현대모비스·넥센타이어(자테츠)·현대제철 체코·두산스코다파워
  // 12-07 3판: 헝가리 정부 기관 문서고의 한국타이어 공고(라찰마시 공장 — 환경·소방·용수·건축 허가)
  // 12-08 4판: 멕시코 환경부(SEMARNAT) 환경영향평가 주간 관보 — 사업 열쇠 뒤 신청인 칸이 출입처 멕시코 법인(포스코·기아·현대모비스·현대제철 등). 유럽 밖이라 이름을 '해외 공장 환경영향평가'로
  const head = '[해외 공장 환경영향평가 · 슬로바키아 질리나 지방청 게시 목록(기아·현대모비스 공장 부지) · 체코 환경영향평가 정보시스템(현대차·현대모비스·넥센타이어 등) · 헝가리 정부 기관 문서고(한국타이어 라찰마시) · 멕시코 환경부 환경영향평가 주간 관보(포스코·기아·현대모비스·현대제철 등 멕시코 법인)]';
  if (!doc) return [`\n${head} 아직 수집 전 — 미확인(화~토 07:00)`];
  if (doc.broken) return [`\n${head} 저장 결과 형식 오류 — 미확인`];
  const newIds = freshEventIds(doc, (e) => e.notice ?? e.id);
  const base = (doc.notices ?? []).filter((x) => (!onlyNew || newIds.has(x.id))
    && matches(q, x.company, x.name, x.title, x.proposer, x.place, x.subject, x.developer, x.code, (x.places ?? []).join(' '), x.country, x.summary, x.promovente));
  const rows = base.filter((x) => all || x.tier !== 'C');
  const out = [`\n${head.slice(0, -1)} · 확인 ${String(doc.generatedAt).slice(0, 16)}${ctx ? ageNote(ctx, doc.generatedAt, 80, true) : ''}] 출입처 공고 ${rows.length}건`];
  for (const c of doc.checks ?? []) {
    const err = c.error ? `(${c.error} — 미확인, 0건 아님)` : '';
    if (String(c.source ?? '').startsWith('멕시코')) {
      out.push(`   멕시코: 원천 ${c.status ?? '?'}${err} · 마지막 관보 ${c.last ?? '?'}호 · 이번에 읽은 호 ${c.read ?? 0}${c.rows !== undefined ? `(사업 열쇠 ${c.rows}줄)` : ''} · 새 출입처 줄 ${c.new ?? 0}${c.unread ? ` · PDF 못 읽음 ${c.unread}` : ''}`);
    } else if (String(c.source ?? '').startsWith('헝가리')) {
      out.push(`   헝가리: 원천 ${c.status ?? '?'}${err} · 결과 ${c.listed ?? '?'}건(${c.pages ?? '?'}쪽) · 새 공고 ${c.new ?? 0}`);
    } else if (String(c.source ?? '').startsWith('체코')) {
      out.push(`   체코: 원천 ${c.status ?? '?'}${err} · 최근 변경 ${c.listed ?? '?'}건(${c.pages ?? '?'}쪽) · 새 변경 ${c.new ?? 0} · 상세 읽음 ${c.read ?? 0}`
        + `${c.deferred ? ` · 다음 실행으로 넘김 ${c.deferred}` : ''}${c.errors ? ` · 상세 실패 ${c.errors}` : ''}${c.pending ? ` · 아직 못 읽은 변경 ${c.pending}건(다음 실행에)` : ''}${c.catchUp ? ' · 앞 실행이 넘긴 변경 되찾기(끝 쪽까지 읽음)' : ''}`);
    } else {
      out.push(`   슬로바키아: 원천 ${c.status ?? '?'}${err} · 목록 ${c.listed ?? '?'}줄 · 이번 새 공고 ${c.new ?? 0} · PDF 읽음 ${c.read ?? 0}`
        + `${c.read && c.table !== undefined ? `(표 칸 ${c.table} · 신청인 칸 ${c.proposer ?? 0}${c.textless ? ` · 글자 없음 ${c.textless}` : ''})` : ''}`
        + `${c.deferred ? ` · 다음 실행으로 넘김 ${c.deferred}` : ''}${c.unread ? ` · PDF 못 읽음 ${c.unread}` : ''}`);
    }
  }
  // 12-07: 실제 PDF로 칸 읽기 시험(2026-02-03 주민 알림 — 표 신청인 칸 MOBIS Slovakia, 문단엔 앞 공고 이름) 결과
  const pb = q ? null : doc.probe;   // 낱말로 좁혀 볼 때는 빼고
  if (pb?.status === 'ok') {
    out.push(`   칸 읽기 시험(2026-02-03 EPP 주민 알림 PDF, ${String(pb.at ?? '').slice(0, 10)}): ${pb.pass ? '통과' : '불통 — 표 칸을 못 읽었을 수 있음(출입처 공고를 놓칠 수 있다, 미확인)'}`
      + ` · 글자 ${pb.chars ?? 0}자 · 표 칸 ${pb.table ? '읽음' : '못 읽음'}${pb.name ? ` · 사업 이름 「${pb.name}」` : ''}${pb.proposer ? ` · 신청인 ${pb.proposer}` : ''}`
      + ` → ${pb.company ? `${pb.company}(${pb.matchedBy})` : '출입처 못 찾음'}`);
  } else if (pb) out.push(`   칸 읽기 시험: ${pb.status}(시도 ${pb.tries ?? '?'}/3) — PDF 칸 읽기는 미확인`);
  for (const x of rows.slice(0, limit)) {
    const tag = newIds.has(x.id) ? '[신규] ' : x.baseline ? '[기준선] ' : '';
    const how = x.matchedBy && x.matchedBy !== '신청인' ? `(${x.matchedBy})` : '';
    if (x.country === '헝가리') {
      // 12-13: 감시 대상은 라찰마시 공장인데 같은 법인의 두너우이바로시 사업장(노동자 숙소, Neumann János u. 3.) 대기 허가도 같은 등급으로 섞였다 — 주소에 라찰마시가 없으면 사업장 도시를 붙인다
      const huText = `${x.title ?? ''} ${x.summary ?? ''}`;
      const huTown = /rácalmás/i.test(huText) ? null : huText.match(/(?:\b\d{4}\s+)?([A-ZÁÉÍÓÖŐÚÜŰ][a-záéíóöőúüű]+),\s+[^,]{2,40}?\s(?:u\.|utca|tér|út)(?=[\s,.]|$)/)?.[1];
      out.push(`- ${tag}${x.posted ?? '게시일 미기재'} · ${x.tier} · ${x.company} · 헝가리 · ${x.kindKo ?? '공고'}${huTown ? ` · 사업장 ${huTown}(라찰마시 공장 밖 — 주소 원문 확인)` : ''} · 「${clipText(x.title ?? '', 300)}」`);
      const facts = [x.summary && x.summary !== x.title && `안내 「${clipText(x.summary, 300)}」`, x.category && `분류 ${x.category}`, x.source && `기관 ${x.source}`].filter(Boolean);
      if (facts.length) out.push(`   ${facts.join(' · ')}`);
      if (x.gloss) out.push(`   낱말 풀이(번역 아님): ${x.gloss}`);
      if (x.stale) out.push('   게시 14일 넘어 처음 보인 공고 — 목록에만(레이더에 안 올림)');
      // 12-13: 문서 목록에 결정문(határozat)·절차 종료 결정(végzés … eljárás megszüntetése)이 붙어 있어도 줄은 '절차 시작'만 말했다 — 문서로 본 진행을 따로 적는다(올린 달은 문서 주소의 폴더)
      const huMonth = (d) => String(d.url ?? '').match(/\/(20\d\d-\d\d)\//)?.[1];
      const huStop = (x.docs ?? []).find((d) => /megsz[uü]ntet/i.test(`${d.label} ${d.url}`));
      const huDecided = (x.docs ?? []).find((d) => /^hat[aá]rozat$/i.test(String(d.label ?? '').trim()) || /_hatarozat_/i.test(String(d.url ?? '')));
      const huProgress = huStop ? ` · 문서로 본 진행: 절차 종료 결정(eljárás megszüntetése${huMonth(huStop) ? `, ${huMonth(huStop)} 게시` : ''}) — 취하·각하 사유는 원문 확인`
        : huDecided ? ` · 문서로 본 진행: 결정문(határozat) 게시${huMonth(huDecided) ? `(${huMonth(huDecided)})` : ''} — 허가·조건은 원문 확인` : '';
      // 12-19: 첨부 문서가 없는 공고(예: 11-26 현장 점검 보고)는 '문서: 없음 · 문서고 번호'만 나와 기자가 열 곳이 없었다 — 수집기가 읽는 문서고 검색 목록을 붙인다(번호로 찾기)
      const huDocs = (x.docs ?? []).map((d) => `${d.label}(${d.size}) ${d.url}`).join(' · ');
      out.push(`   문서: ${huDocs || `없음(첨부 없는 공고 — 문서고 검색 ${HU_SEARCH} 에서${x.media ? ' 번호로' : ' 제목으로'} 찾기)`}${x.media ? ` · 문서고 번호 ${x.media}` : ''}${huProgress}`);
      continue;
    }
    if (x.country === '멕시코') {
      out.push(`- ${tag}${x.posted ?? (x.spanEnd ? `게재일 미기재(절에 적힌 기간 끝 ${x.spanEnd})` : '게재일 미기재')} · ${x.tier} · ${x.company}${how} · 멕시코 · ${x.kindKo ?? '관보 줄'} · 사업 열쇠 ${x.code} · 관보 ${x.gaceta ?? '?'}호`);
      const facts = [x.promovente && `${x.matchedBy === '신청인' ? '신청인 칸' : '열쇠 뒤 칸(출입처는 신청인이 아님)'} 「${x.promovente}」`, x.section && `절 「${clipText(x.section, 120)}」`].filter(Boolean);
      if (facts.length) out.push(`   ${facts.join(' · ')}`);
      if (x.snippet) out.push(`   대목 「${clipText(x.snippet, 300)}」`);
      const mxDates = mxRowDates(x.snippet);
      if (/결정/.test(x.kindKo ?? '') && mxDates.length === 2) out.push(`   줄에 적힌 날짜 ${mxDates.join(' · ')} — 결정 표 칸 순서로 보면 접수일·결정일(표 머리는 원문 PDF로 확인)`);
      if (x.stale) out.push('   게재 14일 넘어 처음 보인 줄 — 목록에만(레이더에 안 올림)');
      out.push(`   원문: ${x.url}`);
      continue;
    }
    if (x.country === '체코') {
      out.push(`- ${tag}${x.posted ?? '날짜 미기재'} · ${x.tier} · ${x.company}${how} · 체코 · ${x.kindKo ?? x.state ?? '단계'} · 「${x.name}」(${x.code})`);
      const facts = [x.developer && `신청인(Developer) ${x.developer}${x.cin ? `(사업자 번호 ${x.cin})` : ''}`, (x.places ?? []).length && `장소 ${x.places.slice(0, 4).join(', ')}`,
        x.office && `관할 ${x.office}`, x.categorization && `분류 ${x.categorization}`].filter(Boolean);
      if (facts.length) out.push(`   ${facts.join(' · ')}`);
      if ((x.docs ?? []).length) out.push(`   문서(새것부터): ${x.docs.slice(0, 3).map((d) => `${d.label} ${d.file}(${String(d.at).replace('T', ' ')})`).join(' · ')}`);
      if (x.stale) out.push('   변경 14일 넘게 지나 처음 보인 단계 — 목록에만(레이더에 안 올림)');
      out.push(`   갱신 ${String(x.lastChange ?? '').replace('T', ' ')} · 원문: ${x.url}`);
      continue;
    }
    out.push(`- ${tag}${x.posted ?? '게시일 미기재'} · ${x.tier} · ${x.company}${how} · 슬로바키아 · ${x.kindKo ?? '공고'} · 「${x.name ?? x.title}」`);
    const facts = [x.proposer && `신청인 ${x.proposer}`, x.place && `장소 ${String(x.place).slice(0, 160)}`, x.subject && `사업 종류 ${String(x.subject).slice(0, 240)}`].filter(Boolean);
    if (facts.length) out.push(`   ${facts.join(' · ')}`);
    const steps = [x.started && `선별 절차 시작 ${x.started}`, x.result && `결론 ${x.result}`, x.authority && `허가 기관 ${x.authority}`].filter(Boolean);
    if (steps.length) out.push(`   ${steps.join(' · ')}`);
    if (x.gloss) out.push(`   낱말 풀이(번역 아님): ${x.gloss}`);
    if (x.quote) out.push(`   본문 대목(출입처는 신청인이 아님): 「${clipText(x.quote, 300)}」`);
    if (x.unreadPdf) out.push(`   PDF 못 읽음(${x.unreadPdf}) — 제목으로만 잡음`);
    if (x.stale) out.push('   게시 45일 넘어 새로 보인 공고 — 목록에만(레이더에 안 올림)');
    out.push(`   원문: ${x.url} · 게시 목록 ${doc.list ?? 'https://www.minv.sk/?EIA_za_oszp'}`);
  }
  if (rows.length > limit) out.push(`… 남은 ${rows.length - limit}건`);
  if (!rows.length) out.push('조건에 맞는 출입처 공고 없음(첫 실행은 기준선 — 슬로바키아 옛 공고는 제목에 회사 이름이 있는 것만, 체코는 최근 변경부터; 조회 실패면 미확인).');
  if (!all && base.length > rows.length) out.push(`(참고(C) 공고 ${base.length - rows.length}건 숨김 — 슬로바키아 본문 언급(이웃 공장 등)·헝가리 일반 소방 설비·주민 안내·멕시코 사업 설명에만 이름: include_routine=true)`);
  out.push('   검증 상태: 슬로바키아 정부 공개 공고(자동, PDF 표 칸)·체코 환경영향평가 정보시스템 기록(자동, 상세 화면 칸)·헝가리 정부 기관 문서고 공고(자동, 목록 제목·안내 칸 — 점검 보고·절차 시작 공고는 허가·처분 확정 아님, 결과는 결정문(határozat) 원문으로)·멕시코 환경부 관보(자동, PDF 글자 — 사업 열쇠 뒤 신청인 칸; 신청 접수는 연방 환경영향평가 절차의 시작, 결정은 원문 PDF로 승인·조건부·기각 확인). 선별 절차는 전면 환경영향평가가 필요한지 정하는 단계 — 허가·착공·투자 확정 아님. 사업 규모·일정은 원문(PDF·첨부 문서)과 회사로 확인. 현지어 낱말 풀이는 대응어일 뿐 번역이 아니다. 계열사(현대글로비스·현대트랜시스 등)는 출입처가 아니라 뺀다');
  return out;
}

// 해외 기업결합 심사(overseas_merger_watch.py, 12-08): 중국 지방 시장감독국(베이징·산시 — 총국 위임 간이 사건) 공시 목록에서 사건 이름에
// 출입처(중국어·영문 표기)가 나온 사건. 심사 전 10일 공고(의견 마감 = 공시일+10일) — 승인·거래 완료가 아니다.
export function mergerSection(doc, q = '', limit = 20, onlyNew = false, ctx = null, all = false) {
  const head = '[해외 기업결합 심사 · 중국 지방 시장감독국 간이 사건 공시(베이징·산시 — 심사 전 10일 공고) · 중국 시장감독관리총국 무조건 승인 주간 목록 · 인도 경쟁위원회(CCI) 승인 보도자료 · 미국 FTC HSR 조기 종결(연방관보 월간)]';
  if (!doc) return [`\n${head} 아직 수집 전 — 미확인(평일 12:30·19:30·23:10)`];
  if (doc.broken) return [`\n${head} 저장 결과 형식 오류 — 미확인`];
  const newIds = freshEventIds(doc);
  const base = (doc.notices ?? []).filter((x) => (!onlyNew || newIds.has(x.id)) && matches(q, x.company, x.title, x.authority, x.overview, x.country));
  const rows = base.filter((x) => all || x.tier !== 'C');
  const out = [`\n${head.slice(0, -1)} · 확인 ${String(doc.generatedAt).slice(0, 16)}${ctx ? ageNote(ctx, doc.generatedAt, 80, true) : ''}] 출입처 사건 ${rows.length}건`];
  for (const c of doc.checks ?? []) {
    const err = c.error ? `(${c.error} — 미확인, 0건 아님)` : '';
    // 12-08 총국 무조건 승인 주간 목록: 첫 화면의 주간 글 수·이번에 새로 읽은 글 수
    if (c.key === 'samr') out.push(`   중국 시장감독관리총국 무조건 승인 주간 목록: 원천 ${c.status ?? '?'}${err} · 첫 화면 주간 글 ${c.listed ?? '?'}개 · 이번에 새로 읽은 글 ${c.read ?? 0} · 출입처 사건 ${c.beat ?? 0}`);
    // 12-08 인도 CCI 보도자료: 상세 화면을 번호 순으로 — 마지막으로 읽은 번호·날짜(3주 넘게 그대로면 번호가 4개 넘게 빠졌을 수 있다)
    else if (c.key === 'cci') {
      const old = c.lastDate && ctx ? (ctx.now.getTime() - Date.parse(`${c.lastDate}T00:00:00+05:30`)) / 86400000 > 21 : false;
      out.push(`   인도 경쟁위원회(CCI) 승인 보도자료: 원천 ${c.status ?? '?'}${err} · 이번에 읽은 보도자료 ${c.read ?? 0}건 · 마지막 번호 ${c.last ?? '?'}(${c.lastDate ?? '?'}) · 출입처 사건 ${c.beat ?? 0}`
        + `${old ? ' · ⚠ 3주 넘게 새 보도자료 없음 — 번호가 4개 넘게 빠졌을 수 있음(미확인)' : ''}`);
    } else if (c.key === 'ftc') {
      // 12-08 미국 FTC HSR 조기 종결 월간 고시(연방관보 — 다음 달 20일 무렵 게재): 마지막으로 읽은 고시·게재일·조기 종결 기간
      out.push(`   미국 FTC HSR 조기 종결(연방관보 월간 고시): 원천 ${c.status ?? '?'}${err} · 최근 고시 ${c.listed ?? '?'}개 · 이번에 새로 읽은 고시 ${c.read ?? 0}`
        + `${c.lastDoc ? ` · 마지막 고시 ${c.lastDoc}(${c.lastPub ?? '?'} 게재${c.lastPi ? ' 예정 — 사전 공개본' : ''}${c.span ? `, ${c.span} 조기 종결분 ${c.rows ?? '?'}건` : ''})` : ''} · 출입처 사건 ${c.beat ?? 0}`
        + `${c.pi ? ` · 사전 공개본 ${c.pi}건` : ''}${c.piError ? ` · 사전 공개본 못 읽음(${c.piError})` : ''}`
        // 12-13: 게재일을 붙인다 — '그 달'만으로는 어느 달 조기 종결분이 빠졌는지 몰랐다
        + `${(c.graphic ?? []).length ? ` · 표가 그림이라 못 읽은 고시 ${c.graphic.map((n) => (c.graphicPub?.[n] ? `${n}(${c.graphicPub[n]} 게재)` : n)).join('·')}(그 고시의 조기 종결분은 미확인 — 원문 PDF로만)` : ''}`);
    } else out.push(`   ${String(c.source ?? '').replace(/\(총국[^)]*\)$/, '')}: 원천 ${c.status ?? '?'}${err} · 목록 ${c.listed ?? '?'}줄(첫 쪽) · 새 줄 ${c.new ?? 0} · 출입처 사건 ${c.beat ?? 0} · 사건 화면 읽음 ${c.read ?? 0}`);
  }
  for (const x of rows.slice(0, limit)) {
    const tag = newIds.has(x.id) ? '[신규] ' : x.baseline ? '[기준선] ' : '';
    if (x.kind === 'approval') {
      out.push(`- ${tag}${x.decided || '승인일 미기재'} · ${x.tier} · ${x.company} · ${x.country ?? '중국'} · ${x.label ?? '시장감독관리총국 무조건 승인'} · 「${x.title}」`);
      out.push(`   ${x.parties && x.parties !== x.title ? `참여 기업 「${clipText(x.parties, 200)}」 · ` : ''}${x.week ? `주간 목록 「${x.week}」 · ` : ''}`
        + `${x.published ? `연방관보 게재${x.pi ? ' 예정' : ''} ${x.published}(${x.notice ?? '?'}${x.span ? `, ${x.span} 조기 종결분` : ''}${x.pi ? ' — 사전 공개본' : ''}) · ` : ''}이름 찾은 곳 ${x.matchedBy ?? '사건 이름'}`);
      if (x.stale) out.push('   승인 14일 넘어 처음 보인 사건 — 목록에만(레이더에 안 올림)');
      out.push(`   원문: ${x.url}`);
      continue;
    }
    out.push(`- ${tag}${x.posted ?? '공시일 미기재'} · ${x.tier} · ${x.company} · ${x.country ?? '중국'} · ${String(x.authority ?? '').replace(/\(총국[^)]*\)$/, '')} 간이 사건 공시 · 「${x.title}」`);
    out.push(`   의견 마감 ${x.commentUntil ?? '?'}(공시일+10일) · 이름 찾은 곳 ${x.matchedBy ?? '사건 이름'}`);
    if (x.overview) out.push(`   거래 개요(공시표 원문): 「${clipText(x.overview, 300)}」`);
    if (x.detailError) out.push(`   사건 화면·공시표 못 읽음(${x.detailError}) — 이름으로만 잡음`);
    if (x.stale) out.push('   공시 14일 넘어 처음 보인 사건 — 목록에만(레이더에 안 올림)');
    out.push(`   원문: ${x.url}${x.attachment ? ` · 공시표 ${x.attachment}` : ''}`);
  }
  if (rows.length > limit) out.push(`… 남은 ${rows.length - limit}건`);
  if (!rows.length) out.push('조건에 맞는 출입처 사건 없음(목록 첫 쪽만 — 조회 실패는 미확인, 첫 실행은 기준선).');
  if (!all && base.length > rows.length) out.push(`(관련 기업(C) 사건 ${base.length - rows.length}건 숨김: include_routine=true)`);
  out.push('   검증 상태: 중국 지방 시장감독국 공개 공시(자동, 목록 사건 이름·공시표 .docx 거래 개요). 간이 사건 공시는 심사 전 공고 — 승인·거래 완료 아님. 총국 무조건 승인 주간 목록·인도 CCI 보도자료는 심사가 끝난 사건(승인 — 거래 완료 아님). 미국 FTC 조기 종결은 HSR 신고 대기 기간을 일찍 끝낸 것(승인·거래 완료 아님 — 조기 종결을 청하지 않은 거래는 안 나옴). 지분·금액·거래 구조는 공시표 원문과 회사로 확인. 계열사(포스코인터내셔널·포스코퓨처엠 등)는 출입처가 아니라 뺀다');
  return out;
}

export async function partnerFilings(ctx, args) {
  const q = String(args.company ?? '').trim();
  const onlyNewArg = args.only_new === true || args.only_new === 'true';
  const limitArg = clampInt(args.limit, 1, 60, 20);
  const src = ['ASX', 'HKEX', 'EDGAR', 'NSE', 'EIA', 'MERGER'].includes(args.source) ? args.source : null;
  const routineArg = args.include_routine === true || args.include_routine === 'true';
  if (src === 'NSE') return textResult((await feedSection(ctx, 'india-filings', 'india-filings.yml', (d) => indiaSection(d, q, onlyNewArg, limitArg, routineArg, ctx))).join('\n').trim());
  if (src === 'EIA') return textResult((await feedSection(ctx, 'eu-site-permits', 'eu-site-permits.yml', (d) => euSiteSection(d, q, limitArg, onlyNewArg, ctx, routineArg))).join('\n').trim());
  if (src === 'MERGER') return textResult((await feedSection(ctx, 'overseas-mergers', 'overseas-mergers.yml', (d) => mergerSection(d, q, limitArg, onlyNewArg, ctx, routineArg))).join('\n').trim());
  // 12-20: 기본 화면(source 없음)은 파트너 공시·인도 공시·해외 낙찰·영국 법인·환경영향평가·기업결합 여섯 구역을 구역마다 limit건씩 붙인다 —
  // limit 5로도 2만 자 응답 예산을 넘어 맨 끝 해외 기업결합 구역(출입처 사건 1건)이 '응답 예산 초과로 잘림' 뒤로 사라졌다.
  // 넘치면 구역마다 싣는 건수를 줄여 다시 만든다(각 구역의 '… 남은 N건'이 나머지를 알린다)
  const sections = async (lim) => (src ? [] : [...await feedSection(ctx, 'india-filings', 'india-filings.yml', (d) => indiaSection(d, q, onlyNewArg, lim, routineArg, ctx)),
    ...await awardSection(ctx, q, onlyNewArg, lim), ...await registrySection(ctx, q, onlyNewArg, lim),
    ...await feedSection(ctx, 'eu-site-permits', 'eu-site-permits.yml', (d) => euSiteSection(d, q, lim, onlyNewArg, ctx, routineArg)),
    ...await feedSection(ctx, 'overseas-mergers', 'overseas-mergers.yml', (d) => mergerSection(d, q, lim, onlyNewArg, ctx, routineArg))]);
  const awards = await sections(limitArg);
  const doc = await readFeed(ctx, 'partner-filings');
  if (!doc) return awards.length ? textResult([missing('해외 파트너 공시', '평일 07:00').content[0].text, ...awards].join('\n')) : missing('해외 파트너 공시', '평일 07:00');
  if (doc.broken) return textResult(['저장된 파트너 공시 결과 형식 오류 — 미확인.', ...awards].join('\n'), true);
  const runNote = await runFailNote(ctx, 'partner-filings.yml', doc.generatedAt);
  const render = (limit, awards, squeezed) => {
    const onlyNew = onlyNewArg;
    // Routine ASX notices (AGM, director interests) are hidden unless asked for.
    const onlyFlagged = !(args.include_routine === true || args.include_routine === 'true');
    const failed = (doc.checks ?? []).filter((c) => c.status !== 'ok');
    const base = (doc.items ?? []).filter((x) => (!src || x.source === src) && (!onlyNew || x.isNew)
      && matches(q, x.filer, x.title, (x.beat ?? []).join(' '), x.snippet));
    const rows = base.filter((x) => !onlyFlagged || (!x.routine && (x.source === 'ASX' || x.source === 'HKEX' ? (x.flags ?? []).length : true)));
    const hiddenRoutine = base.length - rows.length;
    const out = [`해외 파트너 공시 · 최근 ${doc.windowDays}일 수집(보관 120일) · ${rows.length}건 · 확인 ${String(doc.generatedAt).slice(0, 16)}${ageNote(ctx, doc.generatedAt)}`,
      ...(runNote ? [runNote] : []),
      `질의 ${(doc.checks ?? []).length - failed.length}/${(doc.checks ?? []).length} 정상${failed.length ? ` · 미확인(0건 아님): ${failed.slice(0, 6).map((c) => `${c.target}(${c.error})`).join(', ')}` : ''}`,
      ...(doc.rules ?? []).map((r) => `규칙: ${r}`)];
    if (squeezed) out.push(`〔응답 예산(2만 자)을 넘어 구역마다 ${squeezed}건씩만 실음 — 한 구역 전부는 source=(ASX·HKEX·EDGAR·NSE·EIA·MERGER)나 company로 좁혀 보기〕`);
    for (const x of rows.slice(0, limit)) {
      out.push(`\n${x.isNew ? '[신규] ' : ''}${x.date}${x.time ? ` ${x.time}(홍콩시각)` : ''} · ${x.source} · ${x.filer} · 관련 출입처 ${(x.beat ?? []).join('·')}`);
      out.push(`   잡힌 사실: ${x.title}${x.priceSensitive ? ' (주가 민감 공시)' : ''}${(x.flags ?? []).length ? ` · 낱말 ${x.flags.join(',')}` : ''}`);
      if (x.relation) out.push(`   관계: ${x.relation} (근거 ${x.relationEvidence})`);
      if (x.routine || x.finNote || x.hearsay || x.boilerplate || x.signer) out.push(`   분류: ${x.routine ?? x.hearsay ?? x.boilerplate ?? x.signer ?? x.finNote}`);
      if (x.snippet) out.push(`   본문 발췌: …${x.snippet.slice(0, 400)}…`);
      else if (x.snippetError) out.push(`   본문 발췌 실패: ${x.snippetError}`);
      out.push(`   원문: ${x.url ?? '링크 없음'}`);
      out.push('   검증 상태: 파트너 측 공시 제목·발췌. 출입처와의 계약 변경 여부는 원문 전체와 출입처 확인 필요');
    }
    if (rows.length > limit) out.push(`… 남은 ${rows.length - limit}건`);
    if (!rows.length) out.push('\n조건에 맞는 공시 없음(위 미확인 질의는 0건 아님).');
    // source=EDGAR 등으로 좁혔으면 숨김·다음 안내도 그 거래소 것만 — 다른 거래소 설명이 섞이면 무엇을 숨겼는지 헷갈린다
    const hiddenKinds = { ASX: 'ASX 주총·임원 지분', HKEX: 'HKEX 월간 증권 변동·이사회 일정·정기보고서', EDGAR: 'EDGAR 투자 보유 표·반복 문구' };
    if (hiddenRoutine) out.push(`(일상 공시 ${hiddenRoutine}건 숨김 — ${(src ? [src] : Object.keys(hiddenKinds)).map((k) => hiddenKinds[k]).join(', ')}: include_routine=true)`);
    out.push(...awards);
    const openHow = src === 'EDGAR' ? 'EDGAR 원문은 source_document(sec.gov)로 연다' : src ? `${src} 공시 PDF는 브라우저로 연다` : 'EDGAR 원문은 source_document(sec.gov)로, ASX·HKEX 공시 PDF는 브라우저로 연다';
    out.push(`\n다음: ${openHow} → 출입처 이름·지분·물량·가격·조건 문구 확인 → news_check.`
      + (awards.length ? ' 해외 낙찰은 공고 원문(TED·FTS·세계은행)에서 낙찰자·금액·계약일 확인 → 출입처 DART 단일판매·공급계약 공시 여부(dart_find_text) → news_check.' : ''));
    return out.join('\n');
  };
  let text = render(limitArg, awards, 0);
  for (const lim of [10, 5, 3, 2, 1]) {
    if (text.length <= MAX_TEXT - 500) break;   // 처리 장부 표시(〔이미 처리: …〕)가 뒤에 붙을 몫을 조금 남긴다
    if (lim >= limitArg) continue;
    text = render(lim, await sections(lim), lim);
  }
  return textResult(text);
}

// 인도 상장 법인 공시(india-filings feed): NSE 공시 RSS의 현대차 인도법인 공시. partner_filings 아래(source 비우거나 NSE).

// 원 → '약 654억원'·'약 1조2,345억원' — 수집기(dart_counterparty_watch.eok)와 같이 억 아래는 버린다(1억원 미만은 '약 0.4억원')
export function wonEok(won) {
  const e = Number(won) / 1e8;
  if (!Number.isFinite(e) || e <= 0) return '금액 미상';
  if (e < 1) return `약 ${e.toFixed(1)}억원`;
  const n = Math.floor(e);
  if (n < 10000) return `약 ${n.toLocaleString('en-US')}억원`;
  const jo = Math.floor(n / 10000), rest = n % 10000;
  return `약 ${jo}조${rest ? `${rest.toLocaleString('en-US')}억` : ''}원`;
}

export function indiaSection(doc, q = '', onlyNew = false, limit = 20, routine = false, ctx = null) {
  if (!doc) return ['\n[인도 법인 공시 · 현대차 인도법인(NSE)] 아직 수집 전 — 미확인(평일 13:10·16:10·19:10·22:10)'];
  if (doc.broken) return ['\n[인도 법인 공시 · 현대차 인도법인(NSE)] 저장 결과 형식 오류 — 미확인'];
  const newIds = freshEventIds(doc);
  const base = (doc.filings ?? []).filter((x) => (!onlyNew || newIds.has(x.id)) && matches(q, x.company, x.issuer, x.subject, x.desc, x.excerpt));
  const rows = base.filter((x) => routine || x.tier !== 'C');
  const c = (doc.checks ?? [])[0] ?? {};
  const out = [`\n[인도 법인 공시 · 현대차 인도법인(NSE) · 확인 ${String(doc.generatedAt).slice(0, 16)}${ctx ? ageNote(ctx, doc.generatedAt) : ''}] ${rows.length}건`
    + ` · 원천 NSE 공시 RSS ${c.status ?? '?'}${c.error ? `(${c.error})` : ''}${c.note ? ` · ${c.note}` : ''}${c.reset ? ` · ${c.reset}` : ''}`];
  for (const x of rows.slice(0, limit)) {
    out.push(`- ${newIds.has(x.id) ? '[신규] ' : x.baseline ? '[기준선] ' : ''}${x.tier} · ${String(x.published ?? '').slice(0, 16).replace('T', ' ')} KST · ${x.issuer} · ${x.subject || '종류 미기재'}`);
    if (x.desc) out.push(`   설명: 「${clipText(x.desc, 240)}」`);
    if (x.excerpt) {
      const body = stripLetterhead(x.excerpt);
      // 12-20: 예전 규칙으로 저장돼 면책 문구 끝 문장까지 안 닿은 첫머리는 그 문구를 보이지 않는다(수집기가 PDF를 한 번 다시 받아 고친다)
      if (/^[\s\S]{0,300}?\bDisclaimer\s*:/i.test(body)) out.push('   첨부 첫머리: 그룹 머리글·면책 문구뿐(저장된 첫머리가 본문까지 안 닿음) — 본문은 원문 PDF');
      else out.push(body ? `   첨부 첫머리: 「${clipText(body, 400)}」` : '   첨부 첫머리: 회사 머리글·받는 곳(거래소 주소)뿐 — 본문은 원문 PDF');
    } else if (x.excerptError) out.push(`   첨부: ${x.excerptError}`);
    out.push(`   원문: ${x.url}`);
  }
  if (rows.length > limit) out.push(`… 남은 ${rows.length - limit}건`);
  if (base.length > rows.length) out.push(`(녹취록·거래 제한 기간·신문 공고·애널리스트 미팅 안내 등 C ${base.length - rows.length}건 숨김 — include_routine=true)`);
  if (!rows.length) out.push('조건에 맞는 공시 없음(첫 실행은 기준선, 조회 실패면 미확인).');
  out.push('   검증 상태: 인도 거래소 공시 목록(자동). 현대차 자회사(별도 상장사) 공시 — 기사에는 인도법인으로 구분. 내용은 첨부 PDF 원문, 낱말 분류는 참고');
  return out;
}

const fmtT = (v) => (v == null ? '?' : `${Number(v).toLocaleString('en-US', { maximumFractionDigits: 1 })}t`);

function quotaLine(q) {
  if (q.status !== 'ok') return `${q.order} · 조회 실패(${q.error ?? '미확인'}) — 0이 아니라 미확인`;
  const last = q.lastQuarter ? ` · 직전 분기 ${q.lastQuarter.exhaustedOn ? `소진 ${q.lastQuarter.exhaustedOn}(${q.lastQuarter.daysToExhaust + 1}일째)` : `사용 ${q.lastQuarter.usedPct}%`}` : '';
  return `${q.order} ${q.product ?? '품목 미분류'} · ${q.scope ?? '범위 미확인'} · 초기 ${fmtT(q.initialT)} · 잔량 ${fmtT(q.balanceT)} · 사용 ${q.usedPct}%${(q.tags ?? []).length ? ` ${q.tags.join(' ')}` : ''}${last}${q.stale ? ' · ⚠ 이번 조회 실패, 직전 값' : ''}`;
}

// 국내 무역위원회(ktc_watch.py): 회의 약 1주 전에 올라오는 개요 PDF의 안건, 2019년 이후 개시한 진행 사건과 마지막 진행일정,
// 진행 목록에서 빠진 사건. 진행 목록에는 2000년대 옛 불공정무역행위 사건도 '조사실행'으로 남아 있어(10-30 44건 중 20건) 숨긴다.
// 미국 관보 판정의 출입처 세율(관보 원문 표)과 같은 사건 직전 판정 세율(trade_remedy_watch.rate_table·prior_rates).
// 11-01 역추적: 10-08 도금강판 반덤핑 예비 KG스틸 23.40%·동국씨엠 19.43%(직전 최종 0.00%)를 레이더가 79.5시간 먼저 잡았지만 세율이 없었다.
const pct = (v) => `${Number(v).toFixed(2)}%`;
// 12-18: 세율 줄이 출입처 자회사 이름뿐이면(trade_remedy_watch.affiliate_of — 'Hyundai Steel Pipe Co., Ltd.') '현대제철 자회사 현대스틸파이프'로 적는다
const rateWho = (c, v) => (v?.affiliate ? `${c} 자회사 ${v.affiliate}` : c);
// 12-19: 새 조사(덤핑·보조금 조사 판정)의 표 밖 세율은 '그 밖의 모든 업체'(all-others) 세율이다 — 연례재심의 '비선정 업체' 세율과 다르다.
// 운영: PTMEG 한국산 반덤핑 조사 예비(11-10 관보) 줄이 '세율 표에 출입처 줄 없음(비선정 업체 25.32%)'로 적혔다(trade_remedy_watch.INVESTIGATION과 같은 낱말)
const INVESTIGATION = /Less-Than-Fair-Value|Less Than Fair Value|Countervailing Duty Investigation|Antidumping Duty Investigation|Affirmative (?:Preliminary|Final) Determination/i;
const othersLabel = (x) => (INVESTIGATION.test(String(x.title ?? '')) ? '그 밖의 모든 업체' : '비선정 업체');
// 12-19: 우회(circumvention) 판정 고시는 '예비 판정'만으로는 무엇을 정하는지 안 보였다 — 도금강판 한국산 반덤핑·상계관세 명령 우회 예비(12-18 관보:
// 태국에서 가공한 제품, 본문에 포스코 태국 법인·KG스틸 태국 법인)가 '예비 판정 · …'으로만 떴다. 단계 앞에 '우회'를 붙이고 무엇을 정하는지 적는다.
const CIRCUMVENTION = /\bCircumvention\b/i;
// 12-19: 미국 관보 줄의 기사 가치 갈래 — 0 세율이 크게 바뀐 판정, 1 그 밖의 판정·고시, 2 절차 고시(개시·일정 공고 — 세율·ITC 결론 없음)
const FR_PROCEDURE = new Set(['개시', '일정 공고']);
export function frWeight(x) {
  if ((x.rateChange ?? []).length) return 0;
  if (FR_PROCEDURE.has(String(x.stage ?? '')) && !x.rateTable && !x.itcOutcome?.korea) return 2;
  return 1;
}

// 같은 갈래(출입처 이름 → 출입 품목 → 나머지) 안에서는 세율이 크게 바뀐 판정 → 그 밖의 판정 → 절차 고시 순, 그다음 최신순.
// 날짜순만 쓰면 '19.49%→1.22%' 판정(12-08)이 직전과 같은 0.00% 판정·재심 개시 목록 아래 9번째로 밀렸다(12-19 화면)
export function frOrder(list) {
  const rank = (x) => ((x.named ?? []).length ? 0 : x.beatProduct ? 1 : 2);
  return [...list].sort((a, b) => rank(a) - rank(b) || frWeight(a) - frWeight(b) || String(b.date).localeCompare(String(a.date)));
}

export function frStage(x) {
  const st = String(x.stage ?? '');
  if (!CIRCUMVENTION.test(String(x.title ?? ''))) return st;
  return st === '개시' ? '우회 조사 개시' : /판정$/.test(st) ? `우회 ${st}` : st ? `우회 조사 · ${st}` : '우회 조사';
}
export const CIRCUMVENTION_NOTE = '우회 판정: 다른 나라에서 가공·조립해 미국에 판 제품에도 기존 관세 명령을 적용할지 정함 — 새 세율 판정 아님, 대상 나라·업체·적용 시점은 원문';

export function rateText(x) {
  const t = x.rateTable;
  if (!t) return '';
  const fin = x.prior?.final;
  const pre = x.prior?.prelim && (!fin || String(x.prior.prelim.date) > String(fin.date)) ? x.prior.prelim : null;
  const before = (p, c, v) => p?.rates?.[c] ?? (v.via === '비선정' ? p?.othersRate : undefined);
  const entries = Object.entries(t.rates ?? {});
  if (!entries.length) {
    return t.rows ? ` · 세율 표에 출입처 줄 없음${t.othersRate != null ? `(${othersLabel(x)} ${pct(t.othersRate)})` : ''}` : ' · 세율 표 못 읽음(원문 표 확인)';
  }
  const parts = entries.map(([c, v]) => {
    const prior = [fin && before(fin, c, v) != null ? `직전 최종 ${pct(before(fin, c, v))}` : fin ? '직전 최종에 없음' : '',
      pre && before(pre, c, v) != null ? `예비 ${pct(before(pre, c, v))}` : ''].filter(Boolean).join('·');
    return `${rateWho(c, v)} ${pct(v.rate)}${v.via === '비선정' ? '(비선정 업체 세율)' : ''}${prior ? `(${prior})` : ''}`;
  });
  // 12-07: 직전 최종 뒤에 난 정정 고시를 입힌 값이면 그 날짜를 적는다(trade_remedy_watch.prior_rates — 유정용 강관 비선정 19.87→19.49%, 11-16 정정)
  const when = fin ? ` [직전 최종 ${fin.date}${fin.corrected ? `(정정 ${fin.corrected} 반영)` : ''}${pre ? `·예비 ${pre.date}` : ''}]` : pre ? ` [직전 예비 ${pre.date}]`
    : x.prior?.none && (x.prior.complete || !x.priorError) ? ' [같은 사건 직전 판정 세율 못 찾음]'
      // 12-08: 실행당 읽기 한도에 걸린 것은 실패가 아니다 — 다음 실행에 붙는다(trade_remedy_watch.PRIOR_LATER)
      : x.priorError ? (/읽기 한도/.test(x.priorError) ? ' [직전 판정 아직 안 읽음(실행당 읽기 한도) — 다음 실행에 붙음]' : ` [직전 판정 조회 실패(${x.priorError}) — 미확인]`)
      // 12-08: 사건 번호가 있는데 직전 판정을 아직 안 찾아본 줄(실행당 한도·관보 확인 화면으로 밀림) — 비교가 빠진 이유를 적는다
        : (x.dockets ?? []).length ? ' [직전 판정 아직 안 읽음 — 다음 실행에 붙음]' : '';
  return ` · ${t.kind} 세율(관보 표): ${parts.join(' · ')}${t.othersRate != null && !entries.some(([, v]) => v.via === '비선정') ? ` · ${othersLabel(x)} ${pct(t.othersRate)}` : ''}${when}`;
}

// 미국 ITC 피해 판정(trade_remedy_watch.itc_outcome): 한국산에 대한 결과를 한국어로.
const ITC_LABEL = {
  '일몰 재심': { 긍정: '관세 유지(철폐하면 피해 재발 — 5년 더)', 부정: '관세 철폐(피해 재발 가능성 없음)' },
  예비: { 긍정: '피해 가능성 있음 — 조사 계속(상무부 판정으로)', 부정: '피해 가능성 없음 — 한국산 조사 종결' },
  최종: { 긍정: '피해 있음 — 관세 부과 확정', 부정: '피해 없음 — 관세 부과 안 함' },
};
// ITC 판정 원문 인용(11-29): 첫 판정 문장은 결론 절('would be likely to lead to continuation or recurrence of material injury')이 200자 뒤에 온다
// (701-525 용접 강관 관보 인용이 'antidumping duty orders o'에서 잘렸다) — 길면 '판정 주체 determines … that 결론 절'로 줄인다
const ITC_OUTCOME = /would (?:not )?be likely to lead to (?:the )?continuation or recurrence of (?:material )?injury|(?:is|are) (?:not )?(?:materially injured|threatened with material injury)|(?:no )?reasonable indication|(?:is|are) negligible/i;
export function itcQuote(q, n) {
  const s = String(q ?? '');
  if (s.length <= n) return s;
  const m = ITC_OUTCOME.exec(s);
  if (!m || m.index + m[0].length <= n) return s.slice(0, n);
  const at = s.lastIndexOf(' that ', m.index);
  const from = at >= 0 && m.index - at <= 300 ? at + 1 : Math.max(0, m.index - 200);
  const d = /\b(?:determines?|determined|finds?|found)\b/i.exec(s.slice(0, from));
  const upto = d ? s.slice(0, d.index + d[0].length) : '';
  const head = !d ? '…' : upto.length > 80 ? `… ${upto.slice(-80).replace(/^\S*\s/, '')} …` : `${upto} …`;
  return `${head} ${s.slice(from, m.index + m[0].length)} …`;
}
export function itcText(o) {
  if (!o?.korea) return '';
  const label = o.korea === '섞임' ? '한국 관련 결과가 둘 이상(긍정·부정) — 원문 확인' : ITC_LABEL[o.phase]?.[o.korea] ?? o.korea;
  return `한국산 ${label}${(o.dissent ?? []).length ? ` · 반대 의견: "${clipText(o.dissent[0], 120)}"` : ''}`;
}
export const productOf = (title) => String(title ?? '').split(/\s+From\s+/i)[0].replace(/^Certain\s+/i, '').trim().toLowerCase();

// 무역구제 기사 포인트(11-08): 경쟁지 단독 30일 120건 중 레이더 문서에서 나온 4~6건이 모두 미국 관보·판결이었다(직장어린이집 10-23,
// 탄소배출권 10-28, 도금강판 70% 10-30, 강관 4.20% 11-05). 영어 부록 쟁점·품목을 한국어로 풀어 '기사 포인트' 한 줄로 붙이고,
// 보도 대조는 품목 낱말까지 맞춘다(11-05 강관 최종이 '현대제철 관세' 일반 기사로 '관련 보도 있음'이 됐다).
export const MEMO_GLOSS = [
  [/Workplace Nursery|nursery|child ?care|day ?care/i, '직장어린이집 운영 지원을 보조금으로 볼지'],
  [/\bKAUs?\b|Korean? Allowance|emission (?:permit|allowance)|K-?ETS|carbon/i, '탄소배출권(K-ETS 할당)을 보조금으로 볼지'],
  [/Particular Market Situation|\bPMS\b/i, '특별시장상황(PMS) 적용 여부'],
  [/electricity|KEPCO|power (?:supply|rate)/i, '전기요금(한전 전력 공급)이 보조금인지'],
  [/hydrogen|renewable|green/i, '친환경·수소 지원'],
  [/KEXIM|Export-Import Bank/i, '수출입은행 금융'],
  [/\bKDB\b|Korea Development Bank/i, '산업은행 금융'],
  [/K-?SURE|Trade Insurance/i, '무역보험공사 보험'],
  [/RSTA|Restriction of Special Tax|\btax/i, '조세특례(세액공제·감면)'],
  [/\bport\b|harbor/i, '항만시설 사용료 감면'],
  [/\bland\b|industrial complex/i, '산업단지 토지 공급'],
  [/R&D|research and development/i, '연구개발 지원'],
  [/facts available|\bAFA\b/i, '불리한 가용정보(AFA) 적용'],
  [/differential pricing|Cohen/i, '차등가격(DP) 분석(마진 계산 방식)'],
  [/U\.S\. sales|Margin Calculation|Inadvertently Excluded|clerical|ministerial/i, '마진 계산 오류 주장(계산 쟁점)'],
  [/cost of production|\bCOP\b|constructed value|major input/i, '생산원가 산정'],
  [/affiliat|cross-own/i, '계열사 간 보조금 귀속'],
  [/\bscope\b/i, '조사 대상 품목 범위'],
];
export const memoGloss = (t) => (MEMO_GLOSS.find(([rx]) => rx.test(String(t ?? ''))) ?? [])[1] ?? null;

export const PRODUCT_KO = [
  // 11-19: EU 세이프가드(원산지 구분 없음) — 하이브리드차 조사 개시(2026-10-30)·합금철 재심(11-13)
  [/hybrid (?:electric |passenger )?vehicles?/i, '하이브리드차', ['하이브리드']],
  // 12-08: EU 방향성 전기강판 세이프가드 'grain-oriented flat-rolled products of silicon-electrical steel'이 아래 /silicon/에 걸려 '실리콘'으로 대조됐다
  [/grain[\s-]oriented|electrical steel/i, '전기강판', ['전기강판']],
  [/ferro-?alloy/i, '합금철', ['합금철']],
  [/oil country tubular|\bOCTG\b/i, '유정용 강관', ['유정용', '강관']],
  // 11-29: 송유관용 강관(line pipe) 판정 기사는 「…반덤핑 명령은 5년 더…美 송유관…」처럼 '송유관'으로 쓴다(the-today 11-27)
  [/line pipe/i, '강관', ['강관', '송유관', '라인파이프']],
  [/line pipe|pipe|tubular|tube/i, '강관', ['강관']],
  [/tin mill|tinplate/i, '석도강판', ['석도강판', '석도']],
  [/corrosion-resistant|galvaniz|coated/i, '도금강판', ['도금강판', '도금']],
  // 11-19: 영국 'hot-rolled steel plate'(AD0071)를 기자는 '후판', 글로벌이코노믹은 '열연강판'으로 썼다 — 두 이름 모두로 대조
  [/hot[\s-]rolled[\w\s,-]{0,20}\bplates?\b|heavy plate|\bquarto\b/i, '열연강판(후판)', ['열연', '후판']],
  [/hot[\s-]rolled/i, '열연강판', ['열연']],
  [/cold-rolled/i, '냉연강판', ['냉연']],
  [/stainless/i, '스테인리스강', ['스테인리스']],
  [/cut-to-length|\bplate\b/i, '후판', ['후판']],
  [/reinforcing bar|rebar/i, '철근', ['철근']],
  [/polyvinyl chloride|\bS-?PVC\b|\bPVC\b/i, 'PVC', ['PVC']],
  [/wire rod/i, '선재', ['선재']],
  [/structural steel|steel beam|H-beam/i, '형강', ['형강']],
  [/transformer/i, '변압기', ['변압기']],
  [/wire|cable/i, '전선', ['전선', '케이블']],
  [/polyethylene terephthalate|\bPET\b/i, 'PET 수지', ['PET']],
  [/epoxy/i, '에폭시 수지', ['에폭시']],
  [/silicon/i, '실리콘', ['실리콘']],
  [/alumin/i, '알루미늄', ['알루미늄']],
  [/tire|tyre/i, '타이어', ['타이어']],   // 12-08: EU·영국 문서는 'tyres'
];
// 역추적 레이더 글 자르기: 낱말 중간에서 자르지 않는다(11-09: 관보 글 끝의 세율 '1.21%'가 '1.2'로 잘려 다른 세율처럼 보였다)
// 12-19: 역추적 기억 글(reverse_prior_capture.mem)은 맞대기용 영문 짝 낱말을 머리에 달아 둔다('특허 공개 patent 국내 KIPRIS …',
// 'recall 리콜 …', 'NHTSA 결함조사 defect investigation …') — 화면 '레이더:' 줄에는 그 짝이 그대로 나와 '특허 공개 patent 국내 KIPRIS 로봇 타스크
// 제어 방법 및 장치  (49.7시간 앞'처럼 읽혔다. 보여 줄 때만 짝 낱말을 덜고 빈칸을 정리한다(맞대기 글은 그대로)
export function reverseLeadText(text) {
  return String(text ?? '')
    .replace(/^특허 공개 patent (?:국내 KIPRIS |미국 美 US |유럽 EP |국제 PCT WO )?/, (m) => {
      const where = { '국내 KIPRIS ': '국내 ', '미국 美 US ': '미국 ', '유럽 EP ': '유럽 ', '국제 PCT WO ': '국제(PCT) ' };
      const k = Object.keys(where).find((w) => m.endsWith(w));
      return k ? where[k] : '';
    })
    .replace(/^recall 리콜 /, '리콜 ')
    .replace(/^NHTSA 결함조사 defect investigation /, 'NHTSA 결함조사 ')
    .replace(/\s+/g, ' ').trim();
}
// 12-20 화면: 역추적 '(754.5시간 앞'(현대차 EUIPO 상표 — 기사보다 한 달 앞)은 며칠인지 바로 안 읽혔다. 사흘(72시간)을 넘으면 '약 N일'로 쓴다
export function leadSpan(hours) {
  const h = Number(hours);
  return Number.isFinite(h) && h > 72 ? `약 ${Math.round(h / 24)}일` : `${hours}시간`;
}
export function reverseClip(text, n) {
  const t = String(text ?? '');
  return t.length <= n ? t : `${t.slice(0, n).replace(/\s+\S*$/, '')}…`;
}
// 역추적 '먼저 잡은 후보'의 기사 제목 숫자(세율·금액·규모)가 레이더 원문에도 있는지(11-09, reverse_prior_capture.same_numbers)
export function reverseNumbersNote(best) {
  const n = best?.numbers;
  if (!n?.article?.length) return '';
  if (n.found?.length) return ` · 기사 숫자 ${n.found.join('·')} 레이더 원문에도 있음`;
  // 레이더 글에 같은 단위 숫자가 없으면 '다름'이 아니라 비교 못 함(11-09: 세율 없는 단서 글 ↔ 강관 4.20%)
  if (n.comparable === false) return ` · 기사 숫자 ${n.article.join('·')} — 레이더 글에 비교할 숫자 없음(원문에서 확인)`;
  return ` · 기사 숫자 ${n.article.join('·')} 레이더 원문 숫자와 다름 — 같은 분야 다른 사실일 수 있음`;
}
export function productKo(title) {
  const p = productOf(title);
  const hit = PRODUCT_KO.find(([rx]) => rx.test(p));
  return hit ? { ko: hit[1], words: hit[2] } : null;
}
const pp = (v) => `${Number(v).toFixed(2)}%`;
const diffPp = (a, b) => { const d = Math.round((Number(a) - Number(b)) * 100) / 100; return d === 0 ? '같음' : `${d > 0 ? '+' : '−'}${Math.abs(d).toFixed(2)}%p`; };
// 기사 포인트 한 줄: 품목·세율(직전 판정과 견줌)·결정문 쟁점(한국어 풀이). 쓸 것이 없으면 ''.
export function tradePoint(x) {
  const pk = productKo(x.title);
  const kind = x.rateTable?.kind ?? (/Countervailing/i.test(x.title ?? '') ? '상계관세' : /Antidumping/i.test(x.title ?? '') ? '반덤핑' : '관세');
  const fin = x.prior?.final;
  const rates = Object.entries(x.rateTable?.rates ?? {}).slice(0, 4).map(([c, v]) => {
    const b = fin?.rates?.[c] ?? (v.via === '비선정' ? fin?.othersRate : undefined);
    return `${rateWho(c, v)} ${pp(v.rate)}${v.via === '비선정' ? '(비선정 업체 세율)' : ''}${b != null ? `(직전 최종 ${pp(b)}, ${diffPp(v.rate, b)})` : ''}`;
  });
  const topics = [...new Set((x.memoUnusual ?? []).map((t) => {
    const g = memoGloss(t);
    const n = /^(Comment \d+[A-Za-z]?)/.exec(String(t))?.[1];
    return g && !/계산 쟁점/.test(g) ? `${g}${n ? `(결정문 ${n})` : ''}` : null;
  }).filter(Boolean))].slice(0, 2);
  if (!rates.length && !topics.length) return '';
  return `미국 ${pk?.ko ?? productOf(x.title)} ${kind} ${String(x.stage ?? '').replace(/ 판정$/, '')}${rates.length ? ` — ${rates.join(' · ')}` : ''}`
    + `${topics.length ? ` · 쟁점: ${topics.join(' / ')}` : ''}`;
}

export function rateChangeText(x) {
  const ch = x.rateChange ?? [];
  if (!ch.length) return '';
  return ch.slice(0, 5).map((c) => (c.before == null ? `${rateWho(c.company, c)} 새 조사에서 ${pct(c.rate)}` : `${rateWho(c.company, c)} ${pct(c.before)}→${pct(c.rate)}`)).join(', ');
}

// 보도자료 첨부(PDF, 없으면 한글 파일)에서 읽은 신청인을 사건·안건에 붙인 것(11-12 판정 예고, ktc_watch.applicant_for — 품목 이름 맞추기라 원문 확인)
// 재심(종료·중간재심사) 사건·안건에 붙은 이름은 대개 원심 보도자료의 신청인이다(11-12 운영: 'PET 중간재심사'에 2024-10 원심 판정 보도자료의
// 티케이케미칼) — 재심을 요청한 쪽은 다를 수 있어 그렇게 적는다.
const applicantNote = (a, review = false) => (a?.names?.length
  ? ` · 신청인(보도자료 「${clipText(a.title ?? '', 30)}」${a.posted ? ` ${a.posted}` : ''} 첨부) ${a.names.join('·')}${a.beat?.length ? `(출입처 ${a.beat.join('·')})` : ''}`
    + (review ? ' — 재심 건: 그 보도자료 때 신청인(재심 요청인은 다를 수 있음)' : '')
  : '');
// 신청인 이름으로도 찾게(11-12: company=LG화학·포스코로 그 회사가 신청한 사건·안건·보도자료)
const applicantWords = (a) => [...(a?.names ?? []), ...(a?.beat ?? [])].join(' ');

export function ktcSection(k, q = '', limit = 15) {
  if (!k) return ['\n[국내 무역위원회] 아직 수집 전 — 미확인'];
  const out = [];
  // 12-13: 진행일정 표에 날짜가 미리 찬 앞날 단계(석도강판 공청회 2027-01-21)는 '최근'이 아니라 '예정' — 기준은 수집 시각
  const asOf = String(k.checkedAt ?? '').slice(0, 10);
  const isAhead = (st) => Boolean(asOf) && String(st?.[1] ?? '') > asOf;
  const lastStep = (c) => (c.timeline ?? []).filter((st) => !isAhead(st)).at(-1) ?? null;
  const live = (k.cases ?? []).filter((c) => !c.stale);
  const cases = (k.cases ?? []).filter((c) => matches(q, c.title, c.product, c.no, c.country, c.kind, applicantWords(c.applicant)));
  const active = cases.filter((c) => String(c.opened ?? '') >= '2019-01-01');
  out.push(`\n[국내 무역위원회 · 확인 ${String(k.checkedAt).slice(0, 16)}${k.stale ? ' · ⚠ 이번 조회 실패, 직전 목록' : ''}] 진행 목록 ${live.length}건`
    + ` · 2019년 이후 개시 ${active.length}건(출입 업종 품목 ${active.filter((c) => c.beat).length})${k.listComplete === false ? ' · 목록 일부만 읽음' : ''}`);
  for (const m of (k.meetings ?? []).filter((m) => !q || matches(q, m.title, (m.agenda ?? []).map((a) => `${a.text} ${applicantWords(a.applicant)}`).join(' '))).slice(0, Math.min(2, limit))) {
    // 12-13: 개최일이 지났는데 그 뒤 보도자료가 없으면 결과가 아직 안 나온 것 — '개최 안내'만 남아 결과를 놓친 줄 모르던 것(480차 12-04, 12-12 확인)
    const past = m.meetingOn && m.meetingOn < String(k.checkedAt ?? '').slice(0, 10) && !(k.news ?? []).some((n) => String(n.posted ?? '') >= m.meetingOn);
    out.push(`- 회의: ${m.title}${m.meetingOn ? ` · 개최 ${m.meetingOn}` : ''}${m.posted ? ` · 게시 ${m.posted}` : ''}${m.summary ? ` · 안건 ${m.summary}` : ''}${past ? ' · 개최 지남 — 그 뒤 보도자료 없음(결과 미확인, 의결서·관보로 확인)' : ''}`);
    if (m.agenda) for (const a of m.agenda.slice(0, 8)) out.push(`   ${a.kind}${a.beat ? '(출입 업종 품목)' : ''}: ${a.text}${applicantNote(a.applicant, /재심/.test(a.text ?? ''))}`);
    else out.push(`   안건 미확인(${m.agendaError ?? '읽지 않음'}) — 0건 아님`);
    out.push(`   원문: ${m.url}`);
  }
  const key = (c) => String(lastStep(c)?.[1] ?? c.opened ?? '');
  const sorted = [...active].sort((a, b) => Number(Boolean(b.beat)) - Number(Boolean(a.beat)) || key(b).localeCompare(key(a)));
  for (const c of sorted.slice(0, limit)) {
    const ls = lastStep(c);
    // 11-20: 상세 페이지 관리정보 칸이 원문부터 빈 사건(23-2026-10호)은 목록 제목의 '○○산'에서 나라를 채운다(수집기 countryFromTitle)
    const country = c.country || (c.countryFromTitle ? `${c.countryFromTitle}(목록 제목에서 — 상세 칸 비어 있음)` : '대상국 미기재');
    out.push(`- ${c.no} · ${c.title} · ${country} · ${c.kind ?? (c.checkedAt ? '유형 칸 비어 있음(원문)' : '유형 미상')}${c.review ? `/${c.review}` : ''} · 개시 ${c.opened ?? '?'}`
      + `${ls ? ` · 최근 ${ls[0]} ${ls[1]}` : ''}${(c.timeline ?? []).filter(isAhead).map((st) => ` · 예정 ${st[0]} ${st[1]}`).join('')}${(c.pending ?? []).length ? ` · 남은 단계 ${c.pending.join('·')}` : ''}${c.beat ? ' · 출입 업종 품목' : ''}`
      + `${c.detailError ? ` · ${c.detailError}` : ''}${c.stale ? ' · 이번 목록에서 확인 못 함' : ''}${applicantNote(c.applicant, c.review === '재심' || /재심/.test(c.title ?? ''))}`);
    out.push(`   원문: ${c.url}`);
  }
  if (sorted.length > limit) out.push(`… 남은 ${sorted.length - limit}건`);
  const old = cases.length - active.length;
  if (old) out.push(`(2019년 전 개시 ${old}건은 목록에 '조사실행'으로 남은 옛 사건 — 숨김)`);
  for (const x of (k.left ?? []).filter((x) => matches(q, x.title, x.product)).slice(0, Math.min(5, limit))) {
    out.push(`- 진행 목록에서 빠짐 ${String(x.leftAt).slice(0, 10)}: ${x.no} ${x.title}${x.result ? ` · 판정결과 ${x.result}` : ''}`);
  }
  const news = (k.news ?? []).filter((n) => matches(q, n.title, (n.applicants ?? []).map(applicantWords).join(' '))).slice(0, Math.min(5, limit));
  // 판정 보도자료 첨부의 신청인(11-11, 11-12부터 PDF 없으면 한글 파일) — 출입처로 바뀐 이름은 괄호로
  const who = (n) => (n.applicants ?? []).map((a) => `${a.product ? `${a.product}: ` : ''}${(a.names ?? []).join('·')}${a.beat?.length ? `(출입처 ${a.beat.join('·')})` : ''}`).join('; ');
  if (news.length) out.push(`- 최근 보도자료: ${news.map((n) => `${n.title}${n.posted ? `(${n.posted})` : ''}${who(n) ? ` [신청인(첨부 ${/^hwp/.test(n.applicantsFrom ?? '') ? '한글 파일' : 'PDF'}) ${who(n)}]` : ''}`).join(' / ')}`);
  out.push('   검증 상태: 무역위 누리집 목록·상세·회의 개요 PDF(자동). 신청인(국내 생산자)·피신청인 이름은 누리집에 대개 없어 회사 확인 필요. '
    + '회의 안건은 결과가 아니다 — 판정·세율은 회의 뒤 보도자료·의결서로 확인');
  return out;
}

// 무역협회 대한 수입규제DB(kita_watch.py): 세계 각국의 한국산 조치를 한 곳에 — 새 사건·진행 단계(업체 마진)를 감지 이벤트로, 최근 갱신 사건을 목록으로.
const KITA_BEAT_CATS = new Set(['철강/금속', '화학', '플라스틱/고무', '전기전자', '기계']);   // kita_watch.py BEAT_CATS와 같게
// 분류 칸은 상세를 읽은 사건에만 있다(#1052 운영: 50건 모두 분류 없음 → 0/0) — 분류가 없으면 품목 이름 낱말로 가른다
const KITA_BEAT_ITEM = /강판|강관|강재|철강|철근|선재|형강|스테인|알루미늄|아연|구리|동선|니켈|합금|금속|화학|수지|폴리|PVC|PET|아크릴|에틸렌|프로필렌|스티렌|페놀|고무|타이어|플라스틱|변압기|전선|케이블|전기|배터리|축전지|모터|베어링|파이프|자동차|steel|alumin|polymer|resin|rubber|tyre|tire|cable|transformer|chemical/i;
const kitaBeatCase = (c) => KITA_BEAT_CATS.has(c.category) || (!c.category && KITA_BEAT_ITEM.test(String(c.item ?? '')));
export function kitaSection(ki, events, q = '', limit = 15, fromIso = '') {
  if (!ki) return ['\n[대한 수입규제 · 무역협회 수입규제DB] 아직 수집 전 — 미확인'];
  const out = [];
  const ev = (events ?? []).filter((e) => e.pageId === 'kita' && String(e.detectedAt) >= fromIso && matches(q, e.label, e.text, e.country, (e.companies ?? []).join(' ')));
  const rank = { A: 0, B: 1, C: 2 };
  out.push(`\n[대한 수입규제 · 무역협회 수입규제DB · 확인 ${String(ki.checkedAt).slice(0, 16)}${ki.stale ? ' · ⚠ 이번 조회 실패, 직전 목록' : ''}] 아는 사건 ${Object.keys(ki.cases ?? {}).length}건 · 감지 ${ev.length}건(기준선 ${String(ki.baselineSince ?? '').slice(0, 10)} 이후)`);
  const seen = new Set();
  for (const e of [...ev].sort((a, b) => (rank[a.tier] ?? 3) - (rank[b.tier] ?? 3) || String(b.detectedAt).localeCompare(String(a.detectedAt))).slice(0, limit)) {
    seen.add(String(e.id ?? '').split(':')[1]);
    out.push(`- ${e.tier} · ${String(e.detectedAt).slice(0, 10)} · ${e.kitaKind} · ${e.text}`);
    out.push(`   원문: ${e.url}`);
  }
  if (ev.length > limit) out.push(`… 남은 ${ev.length - limit}건(limit을 늘리거나 company로 좁히기)`);
  const found = (ki.recent ?? []).map((id) => ({ id, ...(ki.cases ?? {})[id] })).filter((c) => matches(q, c.country, c.item, c.type, c.category));
  // 11-22: 갱신순 목록 맨 위가 짐바브웨 섬유판·문, 마다가스카르 쌀, 미국 양고기였다 — 낱말로 좁히지 않으면 출입 업종 분류(kita_watch.BEAT_CATS)만 보이고 나머지는 수만 적는다
  const recent = q ? found : found.filter(kitaBeatCase);
  const rest = found.length - recent.length;
  // 12-13: 위 감지 줄에 이미 나온 사건은 갱신 목록에서 뺀다(EU 망간 합금·복합재 수지·PET가 두 번씩 나오던 것)
  const unseen = recent.filter((c) => !seen.has(String(c.id)));
  out.push(`- 최근 갱신 사건(갱신순${q ? '' : ' · 출입 업종 분류 철강/금속·화학·플라스틱/고무·전기전자·기계'}) ${Math.min(unseen.length, limit)}/${recent.length}${recent.length > unseen.length ? ` · 위 감지 줄과 같은 사건 ${recent.length - unseen.length}건 뺌` : ''}${rest ? ` · 그 밖 업종 ${rest}건(company 낱말로 보기)` : ''}:`);
  for (const c of unseen.slice(0, limit)) {
    out.push(`  ${c.updated ?? '?'} · ${c.country} ${c.type} · ${c.item} · ${c.status}${c.category ? ` · ${c.category}` : ''}${c.latestStage ? ` · 최신 ${String(c.latestStage).replace('|', ' ')}` : ''}`);
  }
  // 11-21: 이 DB의 갱신 날짜는 몰려 있다(운영: 9-27~29, 10-26~29 — 10-29 뒤 3주 갱신 없음). 오래 갱신이 없으면 '감지 0건'을 새 사건 없음으로 읽지 않게 적는다
  const last = Object.values(ki.cases ?? {}).map((c) => String(c.updated ?? '')).filter((d) => /^\d{4}-\d{2}-\d{2}$/.test(d)).sort().pop();
  const gap = last && ki.checkedAt ? Math.floor((Date.parse(String(ki.checkedAt).slice(0, 10)) - Date.parse(last)) / 86400000) : null;
  if (gap !== null && gap >= 14) out.push(`   주의: 이 DB의 가장 최근 갱신이 ${last}(확인일 기준 ${gap}일 전) — 그 뒤 고친 사건이 없다. 갱신이 며칠에 몰려 나오는 편이라 그 사이 '감지 0건'은 새 사건이 없다는 뜻이 아니다. 각국 원천 감시(일본·태국·EU·영국·인도·캐나다·호주·베트남 등)를 본다`);
  out.push('   검증 상태: 무역협회가 각국 조치를 정리한 2차 자료(자동). 마진·판정·대상 업체는 단계마다 붙은 원문(관보·WTO 통보 등)으로 확인. 미국 사건은 관보 감시가 먼저 잡는다');
  return out;
}

// 미국 ITC 문서 시스템 EDIS(edis_watch.py): 한국산 제소·출입처가 당사자인 서면·출입처 이름이 표지에 든 337 제소장·지켜보는 337 조사의 결정.
// 운영 근거: 337-TA-1494 종결 예비 결정에 한화솔루션·한화큐셀 등이 재검토를 청원(10-07·10-21) — 10-Q·국내 보도엔 없던 사실.
export function edisSection(ed, q = '', limit = 15, showAll = false, fromIso = '') {
  if (!ed) return ['\n[미국 ITC 문서(EDIS)] 아직 수집 전 — 미확인'];
  const rank = { A: 0, B: 1, C: 2 };
  const all = (ed.docs ?? []).filter((x) => String(x.firstSeen ?? '') >= fromIso || !fromIso)
    .filter((x) => matches(q, x.investigationNumber, x.investigationTitle, x.documentTitle, x.onBehalfOf, (x.companies ?? []).join(' ')));
  const shown = showAll ? all : all.filter((x) => x.tier !== 'C');
  const sorted = [...shown].sort((a, b) => (rank[a.tier] ?? 3) - (rank[b.tier] ?? 3) || String(b.officialReceivedDate).localeCompare(String(a.officialReceivedDate)));
  const watched = Object.keys(ed.watched ?? {});
  const out = [`\n[미국 ITC 문서(EDIS) · 확인 ${String(ed.checkedAt).slice(0, 16)}${ed.stale ? ' · ⚠ 이번 조회 실패, 직전 상태' : ''} · 기준선 ${String(ed.baselineSince ?? '').slice(0, 10)}] `
    + `A·B ${all.filter((x) => x.tier !== 'C').length}건${showAll ? '' : ` · 일상 C ${all.length - shown.length}건 숨김(show_all=true)`} · 지켜보는 337 조사 ${watched.join(', ') || '없음'}`];
  // 기자 11-15: 토큰은 필요할 때만 갱신한다 — 없거나 만료된 것은 고장이 아니라 본문 읽기가 꺼진 상태(목록·제목·당사자는 토큰 없이 읽힌다)
  if (ed.tokenNote) out.push(`첨부 본문 읽기 꺼짐: ${ed.tokenNote}`);
  else if (ed.tokenExpires) out.push(`첨부 본문 읽기 켜짐(토큰 만료 ${String(ed.tokenExpires).slice(0, 10)} — 만료돼도 목록·제목·당사자는 계속 읽고, 본문이 필요할 때만 새로 받으면 된다)`);
  // 사건 제목의 품목이 출입 업종 낱말과 겹치는 것부터(기자 11-15 02:54) — 낱말이 겹친다는 것뿐, 출입처가 피제소인이라는 뜻이 아니다
  const pend = (ed.pendingComplaints ?? []).filter((x) => matches(q, x.investigationNumber, x.investigationTitle, x.documentTitle, x.firmOrganization, x.filedBy, (x.products ?? []).join(' ')))
    .sort((a, b) => ((b.products ?? []).length ? 1 : 0) - ((a.products ?? []).length ? 1 : 0) || String(b.officialReceivedDate).localeCompare(String(a.officialReceivedDate)));
  if (pend.length) {
    out.push(`표지를 못 읽은 새 337 제소장 ${pend.length}건(피제소인에 출입처가 있는지 미확인 — 토큰을 새로 받으면 다음 실행에서 읽는다, 급하면 EDIS 누리집에서 문서 번호로):`);
    const pendN = showAll ? 40 : Math.min(8, limit);  // 12-20: 줄여 싣는 합친 화면(limit 1~3)에서 8줄이 그대로 남아 뒤 구역이 잘렸다
    for (const x of pend.slice(0, pendN)) {
      out.push(`- ${(x.products ?? []).length ? `★ 품목이 출입 업종 낱말과 겹침(${x.products.join(', ')}) · ` : ''}접수 ${String(x.officialReceivedDate).slice(0, 16)} · ${x.investigationNumber} · ${x.investigationTitle || x.documentTitle} · 제출 ${x.firmOrganization || x.filedBy || '?'} · EDIS 문서 번호 ${x.id}`);
    }
    if (pend.length > pendN) out.push(`… 남은 ${pend.length - pendN}건(show_all=true)`);
  }
  for (const x of sorted.slice(0, limit)) {
    // 공동 피제소인 20여 곳을 한 줄에 적은 서면은 출입처가 뒤에서 잘린다(운영 10-31) — 출입처로 잡힌 법인 이름을 따로
    const long = String(x.onBehalfOf ?? '').length > 200;
    const party = !x.onBehalfOf || String(x.firmOrganization).toUpperCase() === 'USITC' ? ''
      : (x.partyHits ?? []).length && long ? ` (공동 당사자 ${String(x.onBehalfOf).length}자 중 출입처: ${x.partyHits.join('; ')})` : ` (당사자 ${String(x.onBehalfOf).slice(0, 240)})`;
    out.push(`- ${x.tier}${x.isNew ? ' [신규]' : ''} · 접수 ${String(x.officialReceivedDate).slice(0, 16)} · ${x.investigationNumber} ${x.documentType}${String(x.documentTitle ?? '').trim() ? ` · ${x.documentTitle}` : ''}`);
    out.push(`   제출 ${x.firmOrganization || x.filedBy}${party} · ${x.why}${(x.companies ?? []).length ? ` · 출입처 ${x.companies.join('·')}` : ''}`);
    out.push(`   사건: ${x.investigationTitle} (${x.investigationPhase}·${x.investigationStatus})`);
    if ((x.snippets ?? []).length) out.push(`   본문(${x.pages}쪽, 공개본 첫 첨부) 발췌: ${x.snippets.map((t) => `"${t}"`).join(' / ')}`);
    if ((x.schedule ?? []).length) out.push(`   본문 속 기한: ${x.schedule.map((s) => `${s.date}("${clipText(s.quote ?? '', 140)}")`).join(' / ')}`);
    else if (x.bodyError) out.push(`   본문 미확인(${x.bodyError})`);
    else if (String(x.securityLevel).toLowerCase() !== 'public') out.push('   비공개 문서 — 본문 없음(공개본은 뒤에 따로 올라온다)');
    out.push(`   원문: ${x.url} (EDIS 문서 번호 ${x.id})`);
  }
  if (sorted.length > limit) out.push(`… 남은 ${sorted.length - limit}건`);
  if (!sorted.length) out.push('이 기간 새로 본 관련 문서 없음(조회 실패는 위 원천 상태 — 미확인).');
  out.push('   검증 상태: EDIS 문서 목록(자동)·공개본 첫 첨부 발췌(자동, API 토큰). 제소장·청원·서면은 당사자 주장 — 결론은 위원회·판사 문서로. '
    + '출입처 이름이 나와도 피제소인·제3자·고객 중 무엇인지 원문 확인. 로펌 하나가 여러 피제소인을 대리하면 회사별 입장은 원문에서');
  return out;
}

// 영국 무역구제청(TRA) 공개기록(tra_file_watch.py, 11-13): 한국산 조사에 당사자들이 낸 문서. 기자의 英 S-PVC 단독(11-10)이 나온 곳.
// 사건마다 출입처·한국 정부가 당사자인지, 새 문서(A·B)는 낸 곳·제목·파일 이름·본문 대목.
// 영국 정부 무역구제 고시(uk-trade-notices feed, 11-19): TRA 공개기록은 조사기관 문서(권고까지)다 — 최종 조치·세율은 국무장관이 gov.uk 고시로 정한다.
// 11-18 22:00 한국산 열연 후판 확정 고시(현대제철 7.04%·포스코 12.19%, 권고와 다르게)를 레이더가 못 보고 글로벌이코노믹이 11-19 06:58에 썼다.
export function ukNoticeSection(doc, q = '', limit = 6, ctx = null) {
  if (!doc) return ['\n[영국 정부 무역구제 고시(gov.uk)] 아직 수집 전 — 미확인'];
  const c = (doc.checks ?? [])[0] ?? {};
  const all = (doc.notices ?? []).filter((n) => matches(q, n.title, n.pubTitle, n.product, (n.companies ?? []).join(' '), n.number ?? ''));
  const out = [`\n[영국 정부 무역구제 고시(gov.uk) · 한국산 · 확인 ${String(doc.generatedAt).slice(0, 16)}${ctx ? ageNote(ctx, doc.generatedAt) : ''}] 고시 ${all.length}건 · 원천 ${c.source ?? 'gov.uk'} ${c.status ?? '?'}(${c.returned ?? 0}건 중 한국 게시물 ${c.korea ?? 0}${c.error ? `, ${c.error}` : ''})${doc.stale ? ' · ⚠ 이번 조회 실패, 직전 상태' : ''}`];
  for (const n of all.slice(0, limit)) {
    out.push(`- ${n.tier}${n.isNew ? ' [신규]' : n.baseline ? ' [기준선]' : ''} · 게시 ${n.published || '날짜 없음'} · ${n.kind}${n.number ? ` · 고시 ${n.number}` : ''} · 「${n.title}」`);
    if ((n.rates ?? []).length) out.push(`   업체별 세율(본문 표): ${n.rates.map((r) => `${r.name} ${Number(r.rate).toFixed(2)}%${r.code ? `(${r.code})` : ''}`).join(' · ')}`);
    if ((n.companies ?? []).length) out.push(`   출입처: ${n.companies.join('·')}`);
    const rng = (r) => (r ? (r[0] === r[1] ? `${Number(r[0]).toFixed(2)}%` : `${Number(r[0]).toFixed(2)}~${Number(r[1]).toFixed(2)}%`) : '세율 숫자 없음');
    // 12-13: 잠정 조치 권고 거부 고시(2026/17)처럼 본문에 세율이 없으면 'TRA 권고 ? → 국무장관 확정 ?'이 아니라 결정만 적는다
    if (!n.recRange && !n.finalRange && n.verdict) out.push(`   국무장관 결정: ${n.verdict} — 이 고시 본문에 권고·확정 세율 숫자 없음(아래 대목)`);
    else if (n.recRange || n.verdict) out.push(`   TRA 권고 ${rng(n.recRange)} → 국무장관 확정 ${rng(n.finalRange)}${n.verdict ? `(${n.verdict})` : ''}`);
    if ((n.recommendation ?? []).length) out.push(`   권고 대목: "${n.recommendation[0]}"`);
    if ((n.decision ?? []).length) out.push(`   결정 대목: "${n.decision[0]}"`);
    if ((n.term ?? []).length) out.push(`   기간 대목: ${n.term.map((t) => `"${t}"`).join(' / ')}`);
    if (n.note) out.push(`   ${n.note}`);
    out.push(`   원문: ${n.url}`);
  }
  if (all.length > limit) out.push(`… 남은 ${all.length - limit}건`);
  if (!all.length) out.push('한국산 고시 없음(조회 실패는 위 원천 상태 — 미확인).');
  out.push('   검증 상태: gov.uk 고시 본문(자동). 국무장관이 TRA 권고를 받아 정한 조치다 — 세율은 본문 표에서 자동으로 읽은 값이라 기사 전 원문 표 대조. 권고와 다른지는 TRA 권고 문서(아래 공개기록)와 견준다');
  return out;
}

// 태국 무역구제 공고(th-trade-remedy feed, 11-19): 무역구제과 누리집의 한국산 사건(태국이 거는 조치)·출입 업종 세이프가드.
// 공고 PDF는 태국어라 출입처 영문 이름만 자동으로 찾는다 — 세율·대상 업체는 원문.
export function thSection(doc, q = '', limit = 6, ctx = null, fromIso = '') {
  if (!doc) return ['\n[태국 무역구제 공고(thaitr.dft.go.th)] 아직 수집 전 — 미확인'];
  const c = (doc.checks ?? [])[0] ?? {};
  const cases = (doc.cases ?? []).filter((x) => matches(q, x.code, x.product, x.productKo ?? '', x.latest ?? '', x.countries ?? ''));
  const out = [`\n[태국 무역구제 공고 · 한국산(태국이 거는 조치)·출입 업종 세이프가드 · 확인 ${String(doc.generatedAt).slice(0, 16)}${ctx ? ageNote(ctx, doc.generatedAt) : ''}] 사건 ${cases.length}건`
    + ` · 원천 ${c.source ?? '태국 무역구제과'} ${c.status ?? '?'}(목록 ${c.returned ?? 0}건 중 한국·세이프가드 ${c.korea ?? 0}${c.pending ? ` · 사건 쪽 못 읽은 ${c.pending}건` : ''}${c.error ? `, ${c.error}` : ''})${doc.stale ? ' · ⚠ 이번 조회 실패, 직전 상태' : ''}`];
  for (const x of cases.slice(0, limit)) {
    out.push(`- ${x.code} · ${x.productKo ?? '출입 업종 밖'} 「${clipText(x.product ?? '', 70)}」 · 상태 「${x.status ?? '?'}」 · 목록 날짜 ${x.date || '?'}${x.read ? '' : ' · 사건 쪽 아직 못 읽음'}`);
    const duty = [x.koreaRate && `한국 세율 ${x.koreaRate}%(CIF 기준)`, (x.dutyFrom ?? []).length && `징수·담보 ${x.dutyFrom.join(', ')}~${x.dutyTo || '?'}`].filter(Boolean);
    if (duty.length) out.push(`   ${duty.join(' · ')}`);
    if (x.latest) out.push(`   가장 최근 공고(태국어): 「${clipText(x.latest, 160)}」`);
    // 12-13: 단계 날짜 칸에 같은 날짜가 두 번 적힌 공고가 있다(AD1005 16.1.1 '2026-06-08·2026-06-08') — 한 번만
    if ((x.steps ?? []).length) out.push(`   최근 단계: ${x.steps.slice(-2).map((s) => `${s.no} ${[...new Set(s.dates ?? [])].join('·')} 「${clipText(s.label, 70)}」`).join(' / ')}`);
    // 11-21: 상태·공고·단계 이름이 태국어 그대로 — 아는 절차 낱말만 짚는다(번역 아님)
    const g = foreignGloss('th-trade', [x.status, x.latest, ...(x.steps ?? []).slice(-2).map((s) => s.label)].filter(Boolean).join(' '));
    if (g) out.push(`   ${g}`);
    out.push(`   원문: ${x.url ?? `https://thaitr.dft.go.th/th/search/${x.code}`}`);
  }
  if (cases.length > limit) out.push(`… 남은 ${cases.length - limit}건`);
  const ev = (doc.events ?? []).filter((e) => String(e.detectedAt) >= String(fromIso) && matches(q, e.text, e.code, e.product));
  out.push(`새 공고(감지일 기준): ${ev.length}건`);
  for (const e of ev.slice(-limit).reverse()) {
    out.push(`- ${e.tier} · ${String(e.detectedAt).slice(0, 16)} · ${e.text}`);
    out.push(`   원문: ${e.url}`);
  }
  out.push('   검증 상태: 태국 무역구제과 누리집 목록·사건 쪽(자동). 공고 PDF는 태국어라 출입처 영문 이름만 찾았다 — 공고 종류는 제목 낱말로 가른 것. 세율은 사건 쪽 나라별 범위(CIF), 업체별 세율·내용은 원문 공고. 회사 입장은 회사 확인');
  return out;
}

// 일본 무역구제 공고(jp-trade-remedy feed, 11-21): 재무성 관세제도 누리집의 반덤핑·상계관세(제목에 한국)·세이프가드(출입 업종 품목) 결정 목록.
// 사건(원산지+품목)마다 가장 최근 공고와 보도자료 본문의 세율 범위·기간. 업체별 세율은 관보 정령·조사 보고서 원문.
export function jpCouncilItem(it) {
  const p = it?.pdf ?? {};
  const named = (p.companies ?? []).filter((n) => !(p.excluded ?? []).includes(n));
  return [`${it?.productKo ?? '업종 밖 품목'} ${it?.kind ?? ''}`.trim(), p.read && p.recommends ? "자료에 '適当'(부과가 적당)" : '', p.read && p.years ? `기간 ${p.years}년` : '',
    p.read && named.length ? `본문 출입처 ${named.join('·')}` : '', p.read && (p.excluded ?? []).length ? `부과 대상에서 제외 ${p.excluded.join('·')}(자료 '…を除く')` : '',
    !p.read && p.error ? `PDF 못 읽음(${p.error})` : ''].filter(Boolean).join(' · ');
}

export function jpSection(doc, q = '', limit = 6, ctx = null, fromIso = '') {
  if (!doc) return ['\n[일본 무역구제 공고(재무성)] 아직 수집 전 — 미확인'];
  const checks = doc.checks ?? [];
  const entries = (doc.entries ?? []).filter((x) => matches(q, x.title, x.productKo ?? '', x.kind ?? '', (x.detail?.companies ?? []).join(' ')));
  const cases = new Map();
  for (const x of [...entries].sort((a, b) => String(b.date).localeCompare(String(a.date)))) {
    if (!cases.has(x.case)) cases.set(x.case, []);
    cases.get(x.case).push(x);
  }
  const out = [`\n[일본 무역구제 공고 · 재무성 반덤핑·상계관세(한국산)·세이프가드(출입 업종 품목) · 확인 ${String(doc.generatedAt).slice(0, 16)}${ctx ? ageNote(ctx, doc.generatedAt) : ''}] 사건 ${cases.size}건`
    + ` · 원천 ${checks.map((c) => `${String(c.source).replace('일본 재무성 ', '')} ${c.status}(${c.returned ?? 0}건 중 ${c.korea ?? 0}${c.error ? `, ${c.error}` : ''})`).join(' · ')}`
    + `${doc.detailPending ? ` · 상세 쪽 못 읽은 공고 ${doc.detailPending}건` : ''}${doc.stale ? ' · ⚠ 이번 조회 실패, 직전 상태' : ''}`];
  for (const list of [...cases.values()].slice(0, limit)) {
    const x = list[0];
    out.push(`- ${x.productKo ?? '출입 업종 밖'}${x.index === 'SG' ? ' 세이프가드' : x.index === 'CVD' ? ' 상계관세' : ' 반덤핑'} · 가장 최근 ${x.date} ${x.kind}`
      + `${list.length > 1 ? ` · 지난 공고 ${list.slice(1, 4).map((e) => `${e.date} ${e.kind}`).join(' / ')}` : ''}`);
    out.push(`   「${cut(x.title, 150)}」`);
    const det = list.map((e) => e.detail ?? {});
    // 12-12: 확정 관세 결정·조사 종료 공고가 조사 기간 공고보다 뒤면 조사는 끝났다 — 지난 조사 끝 날짜(비스페놀A 2027-02-19)를 그대로 두면 아직 조사 중으로 읽힌다
    const untilAt = list.find((e) => e.detail?.until);
    const closed = untilAt && list.find((e) => ['확정 관세 결정', '조사 종료(관세 안 매김)'].includes(e.kind) && String(e.date) >= String(untilAt.date));
    const facts = [det.find((d) => d.rates)?.rates && `세율 ${det.find((d) => d.rates).rates}(보도자료 본문)`, det.find((d) => d.dutyTo)?.dutyTo && `관세 부과 ${det.find((d) => d.dutyTo).dutyTo}까지`,
      untilAt && !closed && `조사 기간 ${untilAt.detail.until}까지`, det.find((d) => d.applicants)?.applicants && `신청 ${det.find((d) => d.applicants).applicants}`,
      ...jpNamed(det)].filter(Boolean);
    if (facts.length) out.push(`   ${facts.join(' · ')}`);
    if (!x.detail?.read) out.push(`   상세 쪽 아직 못 읽음${x.detail?.error ? `(${x.detail.error})` : ''}`);
    out.push(`   원문: ${x.url}`);
  }
  if (cases.size > limit) out.push(`… 남은 ${cases.size - limit}건`);
  const meets = (doc.council?.meetings ?? []).filter((m) => (m.items ?? []).length && matches(q, ...(m.items ?? []).map((i) => `${i.title} ${i.productKo ?? ''}`)));
  const cc = (doc.checks ?? []).find((c) => /특수관세부회/.test(c.source ?? ''));
  out.push(`[특수관세부회 배포자료 — 확정·잠정 관세·과세 기간 연장 전에 부회가 '적당' 답신] 한국산 안건이 있는 회의 ${meets.length}건`
    + `${cc ? ` · 목록 ${cc.status}(${cc.returned ?? 0}회${cc.error ? `, ${cc.error}` : ''})` : ' · 목록 아직 안 읽음'}`);
  for (const m of meets.slice(0, 3)) {
    out.push(`- ${m.date} 개최 · 한국산 안건 ${m.items.length}건 — ${m.items.map((i, k) => `${'①②③④⑤⑥⑦⑧'[k] ?? '-'} ${jpCouncilItem(i)}`).join(' / ')}`);
    out.push(`   원문: ${m.url}`);
  }
  const ev = (doc.events ?? []).filter((e) => String(e.detectedAt) >= String(fromIso) && matches(q, e.text, e.product));
  // 12-13: 위 사건 목록·부회 회의에 이미 나온 공고면 제목·세율을 다시 적지 않는다(11-27 확정 관세 3건·11-20 부회가 두 번씩 나오던 것)
  const shown = new Set([...[...cases.values()].slice(0, limit).map((l) => l[0].url), ...meets.slice(0, 3).map((m) => m.url)].filter(Boolean));
  out.push(`새 공고(감지일 기준): ${ev.length}건`);
  for (const e of ev.slice(-limit).reverse()) {
    if (e.url && shown.has(e.url)) {
      const held = String(e.text).match(/부회[^(]*\((\d{4}-\d{2}-\d{2}) 개최\)/);
      out.push(`- ${e.tier} · ${String(e.detectedAt).slice(0, 16)} 감지 · ${held ? `위 부회 회의와 같음(${held[1]} 개최)` : `위 공고와 같음(${e.product || '같은 원문'})`}`);
      continue;
    }
    out.push(`- ${e.tier} · ${String(e.detectedAt).slice(0, 16)} · ${e.text}`);
    out.push(`   원문: ${e.url}`);
  }
  out.push("   검증 상태: 일본 재무성 누리집 목록·보도자료 본문(자동, 일본어). 공고 종류는 제목 낱말로 가른 것. 세율은 보도자료의 범위 — 업체별 세율은 관보 정령·조사 보고서·부회 자료 원문 표. 부회 자료는 PDF에서 '適当'·기간·이름·'…を除く'만 자동으로 봤다. 회사 입장은 회사 확인");
  return out;
}

// 12-12: 본문 표 끝줄 '其他韩国公司'(그 밖의 한국 업체 일괄 세율)은 회사 이름이 아니다 — 우리말로 적는다(수집기 rate_label과 같은 규칙)
export function cnRateLabel(r) {
  if (r?.en) return r.en;
  return /^其他(?:韩国)?(?:公司|企业)$/.test(String(r?.name ?? '')) ? '그 밖의 한국 업체' : String(r?.name ?? '');
}

// 중국 무역구제 공고(cn-trade-remedy feed, 12-07): 상무부 무역구제조사국 첫 화면 '贸易救济调查' 칸 — 한국이 제목·본문에 든 공고만.
// 한국 업체 세율은 공고 본문 표(자동), 중국어 업체 이름은 번역하지 않고 괄호 영문 이름을 쓴다
export function cnSection(doc, q = '', limit = 6, ctx = null, fromIso = '') {
  if (!doc) return ['\n[중국 무역구제 공고(상무부)] 아직 수집 전 — 미확인'];
  const c = (doc.checks ?? [])[0] ?? {};
  const entries = (doc.entries ?? []).filter((x) => matches(q, x.title, x.productKo ?? '', x.productCn ?? '', x.kind ?? '', (x.detail?.companies ?? []).join(' ')));
  const out = [`\n[중국 무역구제 공고 · 상무부 무역구제조사국(한국이 든 반덤핑·반보조금·보장조치) · 확인 ${String(doc.generatedAt).slice(0, 16)}${ctx ? ageNote(ctx, doc.generatedAt) : ''}] 공고 ${entries.length}건`
    + ` · 원천 ${c.status ?? '?'}(첫 화면 ${c.returned ?? 0}줄${c.error ? `, ${c.error}` : ''})${c.detailPending ? ` · 못 읽은 공고 ${c.detailPending}건(다음 실행에 읽음${(c.detailErrors ?? []).length ? ` — 오류 ${c.detailErrors.join(', ')}` : ''})` : ''}`
    + `${c.relayed ? ` · 중계로 읽은 요청 ${c.relayed}건(GitHub에서 연결 안 됨)` : ''}${doc.stale ? ' · ⚠ 이번 조회 실패, 직전 상태' : ''}`];
  for (const x of [...entries].sort((a, b) => String(b.detail?.issued || b.date).localeCompare(String(a.detail?.issued || a.date))).slice(0, limit)) {
    const det = { ...(x.detail ?? {}), rates: (x.detail?.rates ?? []).map((r) => ({ ...r, en: cnRateLabel(r) })) };
    out.push(`- ${x.tier} · ${det.issued || x.date} · ${x.productKo ?? x.productCn ?? '품목 미분류'} ${x.duty ?? ''} · ${x.kind}${det.docNo ? ` · ${det.docNo}` : ''}${x.korea ? '' : ' · 제목엔 한국 없음(본문에)'}`);
    out.push(`   「${cut(x.title, 150)}」`);
    const facts = [(det.rates ?? []).length && `한국 업체 세율 ${det.rates.slice(0, 6).map((r) => `${r.en || r.name} ${r.rate}`).join(' · ')}`,
      (det.companies ?? []).length && `본문에 출입처 ${det.companies.join('·')}`].filter(Boolean);
    if (facts.length) out.push(`   ${facts.join(' · ')}`);
    out.push(`   원문: ${x.url}`);
  }
  if (entries.length > limit) out.push(`… 남은 ${entries.length - limit}건`);
  const ev = (doc.events ?? []).filter((e) => String(e.detectedAt) >= String(fromIso) && matches(q, e.text, e.product));
  const shown = new Set([...entries].sort((a, b) => String(b.detail?.issued || b.date).localeCompare(String(a.detail?.issued || a.date))).slice(0, limit).map((x) => x.url).filter(Boolean));
  out.push(`새 공고(감지일 기준): ${ev.length}건`);
  for (const e of ev.slice(-limit).reverse()) {
    // 12-13: 위 공고 목록에 이미 나온 공고면 제목·세율을 다시 적지 않는다(PPS 일몰 재심이 두 번 나오던 것)
    if (e.url && shown.has(e.url)) { out.push(`- ${e.tier} · ${String(e.detectedAt).slice(0, 16)} 감지 · 위 공고와 같음(${e.product || '같은 원문'})`); continue; }
    out.push(`- ${e.tier} · ${String(e.detectedAt).slice(0, 16)} · ${e.text}`);
    out.push(`   원문: ${e.url}`);
  }
  out.push('   검증 상태: 중국 상무부 무역구제조사국 공고(자동, 중국어). 단계는 제목 낱말로 가른 것, 한국 업체 세율은 본문 표를 자동으로 읽은 것 — 원문 확인. 중국어 업체 이름은 번역하지 않음. 회사 입장은 회사 확인');
  return out;
}

// 평일 시간(screen.mjs weekdayHours — 토·일 KST 뺌)으로 잰다 — 관보는 평일에만 나와 주말 동안 적재가 없는 건 멈춘 게 아니다
export const MAX_ACT_STALL_H = 30;

// EU 관보 무역구제(eu-trade-defence feed, 11-19): 집행위원회 시행규정·공고. 출입처 해외 법인이 수출자로 나온 규정은 그 나라산 조치다.
export function euOjSection(doc, q = '', limit = 5, ctx = null) {
  if (!doc) return ['\n[EU 관보 무역구제] 아직 수집 전 — 미확인'];
  const c = (doc.checks ?? [])[0] ?? {};
  // 12-07 빠른 목록(출판청 Cellar 적재 알림 → 새 법령 CELEX → 서지 제목): SPARQL 목록에 아직 없는 무역구제 규정을 적재 즉시 더한다.
  // 실패는 감시 실패가 아니다(SPARQL 목록만). 첫 시도 EUR-Lex RSS는 GitHub 러너에 확인 화면(HTTP 202)이라 뺐다
  const f = c.fast;
  const fastOk = f?.status === 'ok';
  // 12-07 진단: 출판청(Cellar) 적재 알림에 12-04 01:31(UTC) 뒤 2026/2705보다 큰 관보 법령 번호가 사흘 넘게 안 들어왔다 — 로이터가 보도한
  // 12-04 관보 타이어 상계관세도 출판청에 없어 빠른 목록·출판청 목록 둘 다 못 봤다. 적재된 가장 큰 번호와 그 시각을 보이고, 평일 시간으로
  // MAX_ACT_STALL_H 넘게 더 큰 번호가 없으면 '그 뒤 관보 법령은 이 감시가 못 본다(0건 아님)'를 붙인다(관보는 평일만 나온다).
  const ma = f?.maxAct;
  const stallH = ma?.at ? (weekdayHours(Date.parse(ma.at), (ctx?.now ?? new Date()).getTime()) || 0) : 0;
  const stalled = fastOk && stallH > MAX_ACT_STALL_H;
  const maNote = ma?.num ? ` · 출판청에 적재된 올해 관보 법령 번호 최대 ${String(ma.celex ?? '').slice(1, 5)}/${ma.num}${ma.at ? `(적재 알림 ${kstAt(ma.at)})` : ''}`
    + (stalled ? ` ⚠ 평일 ${Math.round(stallH)}시간 넘게 더 큰 번호 없음 — 그 뒤 관보 법령은 출판청에 아직 안 들어와 이 감시가 못 본다(0건 아님, 원문은 EUR-Lex 관보)`
      + ('dgNews' in doc ? ' — 그동안 나온 확정·잠정 관세·세이프가드는 아래 집행위 무역총국 소식 칸이 먼저 알림' : '') : '') : '';
  const fastNote = !f ? '' : fastOk
    ? ` · 빠른 목록(출판청 적재 알림) ok — 새 법령·공고 ${f.celex ?? 0}건 중 제목 읽음 ${f.titles ?? 0}·무역구제 제목 ${f.td ?? 0}, 출판청 목록에 아직 없던 무역구제 문서 ${f.added ?? 0}건 더함${f.titleLater ? `(제목 아직 ${f.titleLater}건 — 다음 실행)` : ''}${f.bodyLater ? `(본문 아직 ${f.bodyLater}건 — 다음 실행)` : ''}${maNote}`
    : ` · 빠른 목록(출판청 적재 알림) 실패${f.error ? `(${f.error})` : ''} — 출판청 목록만`;
  const all = (doc.records ?? []).filter((r) => matches(q, r.title, r.product, r.number, (r.companies ?? []).join(' '), (r.expiryRows ?? []).map((x) => x.product).join(' ')));
  const out = [`\n[EU 관보 무역구제 · 한국산 출입 업종 품목·출입처가 수출자로 나온 규정 · 확인 ${String(doc.generatedAt).slice(0, 16)}${ctx ? ageNote(ctx, doc.generatedAt) : ''}] ${all.length}건 · 원천 ${c.source ?? 'EU 관보'} ${c.status ?? '?'}(최근 21일 무역구제 문서 ${c.returned ?? 0}건${c.error ? `, ${c.error}` : ''})${c.newest ? ` · 목록의 가장 새 문서 ${String(c.newest).slice(5, 10)}${fastOk && !stalled ? '(출판청 목록은 관보 게재보다 며칠 늦다 — 그 뒤는 빠른 목록으로 봄)' : '(출판청 목록은 관보 게재보다 며칠 늦다 — 그 뒤 관보는 아직 못 봄, 0건 아님)'}` : ''}${fastNote}${doc.stale ? ' · ⚠ 이번 조회 실패, 직전 상태' : ''}`];
  for (const r of all.slice(0, limit)) {
    out.push(`- ${r.tier}${r.isNew ? ' [신규]' : r.baseline ? ' [기준선]' : ''} · ${r.date} · ${r.kind} · ${r.number}${r.korea ? ' · 한국산' : ''} · 「${cut(r.title, 220)}」`);
    if ((r.companies ?? []).length) out.push(`   본문에 출입처: ${r.companies.join('·')}${r.korea ? '' : ' — 제목에 한국 없음(출입처 해외 법인이 수출자일 수 있다)'}`);
    if ((r.rates ?? []).length) out.push(`   제1조 세율: ${r.rates.map((x) => `${x.exporter} ${x.rate}${x.code ? `(${x.code})` : ''}`).join(' · ')}`);
    for (const t of (r.snippets ?? []).slice(0, 2)) out.push(`   본문 대목: "${t}"`);
    // 11-22: 만료 예정 공고 표의 한국 줄(수집기 expiry_rows) — radar_today 줄에는 있었는데 이 구역엔 제목만 떴다
    for (const x of (r.expiryRows ?? []).slice(0, 4)) {
      out.push(`   표의 한국 줄: ${x.product} · 원산지 ${x.countries} · ${x.measure} · 만료 ${x.expiry}${x.consigned ? " · 참조 규정에 'consigned from … Korea'(다른 나라산 조치를 한국 경유 수출에 확대 적용 — 한국산 원산지 조치 아님)" : ''}`);
    }
    if ((r.expiryRows ?? []).length) out.push('   종료재심 요청은 만료 3개월 전까지(EU 생산자 측, 공고 본문). 요청이 없으면 만료');
    if (r.note) out.push(`   ${r.note}`);
    out.push(`   원문: ${r.url}`);
  }
  if (all.length > limit) out.push(`… 남은 ${all.length - limit}건`);
  if (!all.length) out.push('해당 규정·공고 없음(조회 실패는 위 원천 상태 — 미확인).');
  out.push('   검증 상태: EU 관보 본문(자동). 세율은 제1조 표에서 출입처 이름 뒤 첫 값을 읽은 것 — 기사 전 원문 표 대조. 해외 법인(포스코 베트남 등) 이름은 그 나라산 조치라는 뜻');
  // EU 기업결합(11-21): 경쟁지 11-14 [단독] '포스코·JSW 인도 합작제철소, EU 기업결합 승인'이 이 공고였다(사전 신고 10-30·승인 11-12)
  const mergers = (doc.mergers ?? []).filter((m) => matches(q, m.case, m.parties, (m.companies ?? []).join(' '), '기업결합 EU merger'));
  const ST = ['notified', 'phase2', 'withdrawn', 'prohibited', 'cleared'];
  out.push(`\n[EU 기업결합 · 당사자에 출입처 영문 이름이 든 관보 공고(사전 신고·승인·철회·2단계·불허), 최근 30일 목록] ${mergers.length}건${'mergers' in doc ? '' : ' · 아직 수집 전 — 미확인'}`);
  for (const m of mergers.slice(0, limit)) {
    const st = ST.filter((k) => m.stages?.[k]).map((k) => `${m.stages[k].date} ${m.stages[k].kind}`).join(' → ');
    out.push(`- ${m.case} 「${m.parties}」 · 출입처 ${(m.companies ?? []).join('·')} · ${st}${m.stages?.notified?.simplified ? ' · 간이 절차 대상' : ''}`);
    // 사전 신고 본문(11-21): 신고 접수일·의견 마감·당사자(나라)·거래 문장·사업 내용 — 영어 원문 그대로(번역 아님)
    const f = m.facts;
    if (f) {
      // 12-07: 1단계 심사 기한(신고 다음 날부터 25근무일 — 공휴일 미반영 대략값). 승인·2단계·철회가 나오기 전만
      const p1 = f.notifiedOn && m.latest === 'notified' ? euMergerPhase1(f.notifiedOn) : null;
      out.push(`   신고 접수 ${f.notifiedOn ?? '?'}${f.deadline ? ` · 제3자 의견 마감 ${f.deadline}` : ''}${p1 ? ` · 1단계 심사 기한 ~${p1}(25근무일, 공휴일 미반영 · 시정 제안 땐 35근무일 — 결정은 집행위 일일 소식·사건 등록부에 관보보다 먼저)` : ''}${f.korea ? '' : ' · ⚠ 본문에 한국(Korea) 없음 — 이름만 같은 다른 회사일 수 있음'}`);
      if ((f.undertakings ?? []).length) out.push(`   당사자(공고 원문): ${f.undertakings.slice(0, 5).join(' / ')}`);
      if (f.transaction) out.push(`   거래(원문): 「${clipText(f.transaction, 400)}」`);
      if (f.activities) out.push(`   사업 내용(원문): 「${clipText(f.activities, 500)}」`);
      const g = foreignGloss('eu-merger', [f.transaction, f.activities, (f.undertakings ?? []).join(' '), m.stages?.notified?.simplified ? 'simplified procedure' : ''].join(' '));
      if (g) out.push(`   ${g}`);
    } else if (m.factsError) out.push(`   사전 신고 본문 못 읽음(${m.factsError.error}, ${m.factsError.tries}번) — 원문에서 확인`);
    if (m.stages?.notified?.url && m.latest !== 'notified') out.push(`   사전 신고 원문: ${m.stages.notified.url}`);
    out.push(`   원문: ${m.stages?.[m.latest]?.url ?? ''}`);
  }
  if (mergers.length > limit) out.push(`… 남은 ${mergers.length - limit}건(limit을 늘리거나 company로 좁히기)`);
  if (mergers.length) out.push('   검증 상태: EU 관보 공고 제목(자동). 사전 신고는 심사 시작일 뿐 승인 아님 · 승인은 \'이의 없음\' 결정. 계열사(POSCO FLOW·POSCO International 등)는 뺐다. 거래 구조·지분·금액은 회사 확인');
  // 12-07 EU CBAM(탄소국경조정) 법령·공고 — 철강·알루미늄 수출에 걸리는 규칙(기자가 11-25 2026/2498 K-ETS 공제 인정을 다뤘다)
  const cbam = (doc.cbam ?? []).filter((r) => matches(q, r.title, r.kind, (r.topics ?? []).join(' '), 'CBAM 탄소국경조정 carbon border'));
  if (!('cbam' in doc) && !q) out.push('\n[EU 관보 CBAM(탄소국경조정)] 아직 수집 전 — 미확인');
  if ('cbam' in doc && (!q || cbam.length)) {
    // 12-07: 날짜는 채택일(관보 게재일 아님) — 2026/2498은 11-05 채택·11-16 게재. 수집 창은 채택일 최근 cbamDays일(60)
    out.push(`\n[EU 관보 CBAM(탄소국경조정) · 제목에 CBAM 규정(2023/956)이 든 법령·공고 · 채택일 최근 ${doc.cbamDays ?? 30}일 창으로 모은 목록(날짜는 채택일, 관보 게재는 며칠~몇 주 뒤)] ${cbam.length}건`);
    for (const r of cbam.slice(0, limit)) {
      out.push(`- ${r.baseline ? '[기준선] ' : ''}${r.date} · ${r.kind} · ${r.number ?? r.celex} · 「${cut(r.title, 260)}」${(r.topics ?? []).length ? ` · 제목 낱말 풀이: ${r.topics.join(' · ')}` : ''}`);
      out.push(`   원문: ${r.url}`);
    }
    if (cbam.length > limit) out.push(`… 남은 ${cbam.length - limit}건(limit을 늘리거나 company로 좁히기)`);
    if (cbam.length) out.push('   검증 상태: EU 관보 제목(자동, 번역 아님). 적용 시점·대상 품목·한국 탄소 가격(K-ETS) 공제 여부는 본문 확인. 출판청 목록은 관보 게재보다 며칠 늦다');
  }
  // 12-08 EU 집행위 무역총국 소식(policy.trade.ec.europa.eu/news_en 첫 화면) — 출판청 적재가 12-04부터 멈춰 그날 관보 규정을 못 봤다.
  // 소식은 확정·잠정 관세·세이프가드를 그날 요약으로 알린다. 무역구제 낱말 든 것만 모으고, 출입 업종 품목·한국이 든 새 소식은 radar_today B
  const dgn = (doc.dgNews ?? []).filter((x) => matches(q, x.title, x.summary, x.product, '집행위 무역총국 소식 EU news'));
  if ('dgNews' in doc && (!q || dgn.length)) {
    out.push(`\n[EU 집행위 무역총국 소식 · 무역구제 낱말(반덤핑·상계관세·세이프가드·수입 쿼터)이 든 소식 · 최근 60일 · 관보 규정보다 먼저 나오는 요약] ${dgn.length}건`
      + `${doc.dgNewsError ? ` · ⚠ 이번 조회 실패(${doc.dgNewsError}) — 직전 목록` : ''}`);
    for (const x of dgn.slice(0, limit)) {
      const tags = [x.korea ? '한국 언급' : '', x.beat ? '출입 업종 품목' : '', x.safeguard ? '세이프가드(모든 나라산)' : ''].filter(Boolean);
      out.push(`- ${x.baseline ? '[기준선] ' : ''}${x.date} · ${x.type || '소식'}${tags.length ? ` · ${tags.join(' · ')}` : ''} · 「${cut(x.title, 220)}」`
        + `${x.summary ? ` — ${reverseClip(x.summary, 220)}` : ''}`);
      out.push(`   원문: ${x.url}`);
    }
    if (dgn.length > limit) out.push(`… 남은 ${dgn.length - limit}건(limit을 늘리거나 company로 좁히기)`);
    if (dgn.length) out.push('   검증 상태: 집행위 무역총국 누리집 소식(자동, 영어 원문 요약 — 번역 아님). 대상 원산지·업체별 세율·시행일은 관보 규정 본문으로 확인');
  }
  return out;
}

export function traSection(tra, q = '', limit = 15, showAll = false, fromIso = '') {
  if (!tra) return ['\n[영국 TRA 공개기록] 아직 수집 전 — 미확인'];
  const rank = { A: 0, B: 1, C: 2 };
  // 12-07: 다른 나라산 조사 중 당사자에 출입처 해외 법인이 있는 곳도 본다(tra_file_watch.py THIRD_*) — 한국산 조치가 아니라고 줄마다 적는다
  const nThird = (tra.cases ?? []).filter((c) => c.third).length;
  const out = [`\n[영국 TRA 공개기록 · 한국산 진행 조사 ${(tra.cases ?? []).length - nThird}건${nThird ? ` · 다른 나라산(출입처 해외 법인 당사자) ${nThird}건` : ''} · 확인 ${String(tra.checkedAt).slice(0, 16)}${tra.stale ? ' · ⚠ 이번 조회 실패, 직전 상태' : ''} · 기준선 ${String(tra.baselineAt ?? '').slice(0, 10)}]`];
  for (const c of tra.cases ?? []) {
    if (!matches(q, c.id, c.title, c.commodity, (c.beatParties ?? []).join(' ')) && q && !(tra.docs ?? []).some((d) => d.case === c.id && matches(q, d.party, d.title, (d.companies ?? []).join(' ')))) continue;
    out.push(`- ${c.id} ${c.title} · ${c.type} · 개시 ${c.initiated || '?'} · 목록 갱신 ${c.updated || '?'} · 공개기록 ${c.rows ?? '?'}줄(낸 곳 ${c.parties ?? '?'}곳)`
      + `${(c.beatParties ?? []).length ? ` · 출입처 당사자 ${c.beatParties.join('·')}${c.third ? '(해외 법인)' : ''}` : ''}${c.govParty ? ' · 한국 정부 참여' : ''}`
      + `${c.third ? ` · 다른 나라산(${c.country || '?'}) — 한국산 조치 아님` : ''}${c.stale ? ' · ⚠ 이번에 못 읽음(직전 상태)' : ''}`);
    out.push(`   원문: ${c.url}`);
  }
  const all = (tra.docs ?? []).filter((d) => !fromIso || String(d.published || d.firstSeen || '') >= fromIso.slice(0, 10))
    .filter((d) => matches(q, d.case, d.title, d.party, (d.companies ?? []).join(' '), (d.fileList ?? []).map((f) => f.name).join(' ')));
  const shown = showAll ? all : all.filter((d) => d.tier !== 'C');
  const sorted = [...shown].sort((a, b) => Number(Boolean(b.isNew)) - Number(Boolean(a.isNew)) || String(b.published).localeCompare(String(a.published)) || (rank[a.tier] ?? 3) - (rank[b.tier] ?? 3));
  out.push(`문서(게시일 기준): A·B ${all.filter((d) => d.tier !== 'C').length}건${showAll ? '' : ` · 그 밖 C ${all.length - shown.length}건 숨김(show_all=true)`}`);
  for (const d of sorted.slice(0, limit)) {
    out.push(`- ${d.tier}${d.isNew ? ' [신규]' : ''} · 게시 ${d.published || '날짜 없음'} · ${d.case} · ${d.party}${d.ptype && d.ptype !== d.party ? `(${d.ptype})` : ''} · 「${d.title}」`);
    out.push(`   ${d.why}${(d.companies ?? []).length ? ` · 출입처 ${d.companies.join('·')}` : ''}${(d.mentions ?? []).length ? `(본문에 나온 이름 ${d.mentions.join('·')})` : ''}${d.govMention ? ' · 본문에 한국 정부' : ''}`);
    if ((d.fileList ?? []).length) out.push(`   파일 ${d.fileList.length}개: ${d.fileList.slice(0, 5).map((f) => f.name).join(', ')}${d.fileList.length > 5 ? ' 외' : ''}`);
    // 12-13: 40쪽 이하 PDF는 다 읽었으니 '20쪽 중 앞 40쪽'이 아니라 '20쪽'(tra_file_watch.PDF_PAGES = 40, pdfPages는 전체 쪽 수)
    const readPages = Number(d.pdfPages) > 40 ? `${d.pdfPages}쪽 중 앞 40쪽` : Number(d.pdfPages) > 0 ? `${d.pdfPages}쪽 전부` : '앞 40쪽까지';
    if ((d.snippets ?? []).length) out.push(`   본문 대목(${d.pdfFile ?? '첫 PDF'}, ${readPages}): ${d.snippets.map((t) => `"${t}"`).join(' / ')}`);
    else if (d.pdfError) out.push(`   본문 못 읽음(${d.pdfError})`);
    else if (d.detail === 'pending') out.push('   파일 목록은 다음 실행에서 읽음(이번 실행 한도)');
    out.push(`   원문: ${d.url}`);
  }
  if (sorted.length > limit) out.push(`… 남은 ${sorted.length - limit}건`);
  if (!sorted.length) out.push('이 기간 A·B 문서 없음(조회 실패는 위 원천 상태 — 미확인).');
  out.push('   검증 상태: 공개기록 목록·첫 PDF 대목(자동). 문서는 당사자 주장이고 조사기관 판단이 아니다 — 판정·세율은 TRA 문서(필수사실 고지·판정)로. 인용 전 원문 PDF를 연다. 회사 입장은 회사 확인');
  return out;
}

// 캐나다 CBSA 사건 문서·시행 중 조치(cbsa_cases.py, 11-14). 레이더는 '조사 목록'의 사건 머리 줄만 봤고 종료재심·행정재심 목록은 안 봤다 —
// 11-14 탐침: 소형 변압기 종료재심(2026-10-02 개시), 라인파이프 행정재심(2026-12-14 결론 예정), 대형 변압기 조치 쪽의 일진전기(2026-08 협조 시작)가 화면에 없었다.
// 처음 읽은 것은 기준선이라 이벤트가 없다 — 그래서 이 구역은 이벤트가 아니라 저장된 사건·문서·수출자 표를 그대로 보여 준다.
const CBSA_KIND = { 'i-e': '조사', 'er-rre': '종료재심', 'ar-ra': '행정재심' };
const CBSA_STATE = { Concludes: '결론 예정', Concluded: '종결', Terminated: '종료', 'Undertaking accepted': '가격약속 수락', Suspended: '중지' };
export function cbsaSection(cbsa, events, q = '', limit = 12, showAll = false, fromIso = '') {
  if (!cbsa) return ['\n[캐나다 CBSA 사건 문서·시행 중 조치] 아직 수집 전 — 미확인'];
  const lists = cbsa.lists ?? {};
  const failed = Object.entries(lists).filter(([, v]) => v.status !== 'ok').map(([k, v]) => `${CBSA_KIND[k] ?? k}(${v.error ?? v.status})`);
  const cases = Object.entries(lists).flatMap(([k, v]) => Object.entries(v.cases ?? {}).map(([key, c]) => ({ ...c, key, list: k })))
    .filter((c) => matches(q, c.title, (c.companies ?? []).join(' '), CBSA_KIND[c.list] ?? '', (c.docs ?? []).map((d) => d.title).join(' ')));
  const from = String(fromIso).slice(0, 10);
  const out = [`\n[캐나다 CBSA · 한국 관련 사건 ${cases.length}건(조사·종료재심·행정재심) · 확인 ${String(cbsa.checkedAt).slice(0, 16)} · 기준선 ${String(cbsa.baselineAt ?? '').slice(0, 10)}]`];
  if (failed.length) out.push(`미확인(0건 아님): ${failed.join(' · ')} — 아래는 직전에 읽은 것`);
  const shownSor = new Set();
  // 12-13: 덤핑 표와 덤핑·보조금 표에 같은 수출자가 같은 마진으로 두 번 나오면 한 줄로 합친다('Sam Hwan Steel 덤핑 마진 0% · Sam Hwan Steel 덤핑 마진 0%·보조금 N/A')
  const mergeSor = (rows) => {
    const out = [];
    for (const r of rows ?? []) {
      const key = String(r.exporter ?? '').toLowerCase().replace(/[\s.,]+/g, ' ').trim();
      const prev = out.find((x) => x.key === key && Object.entries(r.vals ?? {}).every(([k, v]) => !(k in x.vals) || x.vals[k] === v));
      if (prev) Object.assign(prev.vals, r.vals ?? {});
      else out.push({ key, exporter: r.exporter, vals: { ...(r.vals ?? {}) } });
    }
    return out;
  };
  const sorRows = (raw) => { const rows = mergeSor(raw); const n = showAll ? 12 : 6; return `${rows.slice(0, n).map((r) => `${r.exporter} ${Object.entries(r.vals ?? {}).map(([k, v]) => `${k} ${v}`).join('·')}`).join(' · ')}${rows.length > n ? ' 외' : ''}`; };
  const line = (c) => {
    const docs = [...(c.docs ?? [])].filter((d) => !/^(?:Exhibit list|Listing of counsel)/i.test(d.title)).sort((a, b) => String(b.date).localeCompare(String(a.date)));
    const last = docs.slice(0, showAll ? 8 : 3).map((d) => `${d.date || '날짜 없음'} 「${d.title}」`).join(' · ');
    out.push(`- ${CBSA_KIND[c.list] ?? c.list} · ${c.title}${(c.companies ?? []).length ? ` · 출입처 이름 ${c.companies.join('·')}` : ''}`);
    out.push(`   ${c.state ? `${CBSA_STATE[c.state] ?? c.state} ${c.stateDate || '날짜 미정'}` : '상태 표시 없음'} · 문서 ${c.n ?? '?'}건${last ? ` · 최근: ${last}` : c.latest ? ` · 가장 최근 문서 ${c.latest}` : ''}`);
    // 판정 이유서(Statement of reasons)에서 읽은 한국 수출자별 덤핑 마진·보조금(11-15, cbsa_cases.parse_sor) — 가장 최근 이유서부터 2건까지
    for (const d of docs.filter((x) => (cbsa.sor?.[x.url]?.rows ?? []).length).slice(0, 2)) {
      shownSor.add(d.url);
      out.push(`   판정 이유서의 한국 수출자(${d.date || '날짜 없음'} 「${d.title}」): ${sorRows(cbsa.sor[d.url].rows)} — ${d.url}`);
    }
    const d0 = docs[0];
    if (d0?.url) out.push(`   원문(가장 최근 문서): ${d0.url}`);
  };
  const open = cases.filter((c) => c.state === 'Concludes').sort((a, b) => String(a.stateDate || '9999').localeCompare(String(b.stateDate || '9999')));
  out.push(`진행 중(결론 예정) ${open.length}건 — 결론 예정일이 가까운 순:`);
  for (const c of open.slice(0, limit)) line(c);
  if (open.length > limit) out.push(`… 남은 ${open.length - limit}건`);
  if (!open.length) out.push('없음(목록을 못 읽었으면 미확인)');
  const recent = cases.filter((c) => c.state !== 'Concludes' && String(c.latest || '') >= from).sort((a, b) => String(b.latest).localeCompare(String(a.latest)));
  out.push(`끝난 사건 중 최근 문서(문서일 ${from} 이후) ${recent.length}건:`);
  for (const c of recent.slice(0, showAll ? limit : Math.min(limit, 5))) line(c);
  if (!recent.length) out.push('없음');
  // 위 사건 줄에 안 나온 판정 이유서(끝난 지 오래된 사건 등)에서 읽은 한국 수출자 — 읽어 둔 것이 화면에 안 보이는 일이 없게(11-15)
  const restSor = Object.entries(cbsa.sor ?? {}).filter(([u, v]) => (v?.rows ?? []).length && !shownSor.has(u)
    && matches(q, v.case, v.title, (v.companies ?? []).join(' '), v.rows.map((r) => r.exporter).join(' '))).sort((a, b) => String(b[1].date).localeCompare(String(a[1].date)));
  if (restSor.length) {
    const n = showAll ? limit : Math.min(3, limit);
    out.push(`그 밖에 읽어 둔 판정 이유서 ${restSor.length}건(위 사건 줄에 없는 것 · 판정일 최근 순):`);
    for (const [u, v] of restSor.slice(0, n)) {
      out.push(`- ${v.date || '날짜 없음'} ${String(v.case ?? '').split('—')[0].trim()} 「${v.title}」${(v.companies ?? []).length ? ` · 출입처 이름 ${v.companies.join('·')}` : ''}`);
      out.push(`   한국 수출자: ${sorRows(v.rows)} — ${u}`);
    }
    if (restSor.length > n) out.push(`… 남은 ${restSor.length - n}건(show_all=true)`);
  }
  // 시행 중 조치의 한국 수출자 표
  const ms = Object.entries(cbsa.measures ?? {}).map(([url, m]) => ({ ...m, url })).filter((m) => matches(q, m.code, m.product, (m.companies ?? []).join(' '), (m.exporters ?? []).map((x) => x.name).join(' ')));
  const named = ms.filter((m) => (m.companies ?? []).length || showAll).sort((a, b) => String(b.exporters?.map((x) => x.revised).sort().pop() ?? '').localeCompare(String(a.exporters?.map((x) => x.revised).sort().pop() ?? '')));
  out.push(`시행 중 조치 ${ms.length}건 중 ${showAll ? '전부' : `정상가격을 받은 한국 수출자에 출입처 이름이 있는 ${named.length}건`}(마지막 개정이 최근인 순):`);
  for (const m of named.slice(0, limit)) {
    const ex = [...(m.exporters ?? [])].sort((a, b) => String(b.revised).localeCompare(String(a.revised)));
    const act = [...(m.actions ?? [])].sort((a, b) => String(b.date).localeCompare(String(a.date)))[0];
    out.push(`- ${m.code} ${m.product}(${m.type})${m.stale ? ' · ⚠ 이번에 못 읽음(직전 상태)' : ''}${(m.companies ?? []).length ? ` · 출입처 이름 ${m.companies.join('·')}` : ''}`);
    out.push(`   한국 수출자 ${ex.length}곳: ${ex.slice(0, showAll ? 12 : 6).map((x) => `${x.name}(협조 ${x.since || '?'}~ · 개정 ${x.revised || '?'})`).join(' / ')}${ex.length > (showAll ? 12 : 6) ? ' 외' : ''}`);
    if (act) out.push(`   가장 최근 절차 줄: ${act.date || '날짜 없음'} 「${act.title}」`);
    out.push(`   원문: ${m.url}`);
  }
  // 12-13: 머리줄은 '출입처 이름이 있는 5건'인데 limit 2건만 보이고 끝나면 나머지가 없는 줄로 읽힌다
  if (named.length > limit) out.push(`… 남은 ${named.length - limit}건(limit을 늘리거나 company로 좁히기)`);
  if (!named.length) out.push('없음');
  // 12-01: 같은 사건·같은 실행에 문서 줄이 있으면 '사건 머리 바뀜' 줄은 따로 세지 않는다(radar_today와 같음)
  const caseRun = (e) => `${String(e.id ?? '').split(':').slice(0, 2).join(':')}|${e.detectedAt}`;
  const docRuns = new Set((events ?? []).filter((e) => e.pageId === 'cbsa' && !e.retracted && !String(e.id ?? '').includes(':state:')).map(caseRun));
  const live = (events ?? []).filter((e) => e.pageId === 'cbsa' && !e.retracted && !(String(e.id ?? '').includes(':state:') && docRuns.has(caseRun(e))));
  const pulled = (events ?? []).filter((e) => e.pageId === 'cbsa' && e.retracted).length;
  const ev = live.filter((e) => String(e.detectedAt) >= String(fromIso) && (showAll || e.tier !== 'C') && matches(q, e.label, e.text, (e.companies ?? []).join(' ')));
  out.push(`기준선 뒤 새로 잡힌 것(감지일 기준): ${ev.length}건${showAll ? '' : '(절차 문서 C는 show_all=true)'}${pulled ? ` · 수집기가 잘못 낸 것으로 표시해 뺀 ${pulled}건(오래전 일을 새 일처럼 알린 것)` : ''}`);
  for (const e of ev.slice(0, limit)) {
    out.push(`- ${e.tier} · ${String(e.detectedAt).slice(0, 16)} · ${e.label} · ${e.text}${(e.companies ?? []).length ? ` · 출입처 ${e.companies.join('·')}` : ''}`);
    out.push(`   원문: ${e.url}`);
  }
  if (ev.length > limit) out.push(`… 남은 ${ev.length - limit}건(limit을 늘리거나 company로 좁히기)`);
  out.push('   검증 상태: CBSA 누리집 목록·조치 쪽(자동). 문서 제목과 날짜만 읽었다 — 판정 내용·세율·정상가격은 원문 문서(Statement of reasons 등)에서 확인. 수출자 표의 이름은 정상가격을 받은 곳이라는 뜻이고 덤핑 판정 대상이라는 뜻이 아니다. 회사 입장은 회사 확인');
  return out;
}

// 호주 ATRC 진행 사건 공개기록(au_epr_cases.py, 11-14 기자 승인). 레이더는 호주에서 공지(TRN) 목록만 봤다 — 당사자 의견서·검증 보고서·면담 기록·
// 종결 보고서는 사건 페이지의 공개기록 표에만 있다(11-14: 698에 KG Dongbu Steel 의견서, 706에 POSCO·Dongkuk Coated Metal 문서).
// 기자 컴퓨터 수집(평일 09:00·16:00)이 올린 줄을 읽는다. 처음 읽은 것은 기준선이라 이 구역은 저장된 사건·일정·문서를 그대로 보여 준다.
const AU_KIND = { investigation: '조사', continuation: '종료재심', review: '재심', 'accelerated review': '신속 재심', 'anti-circumvention': '우회 조사',
  exemption: '면제 조사', 'duty assessment': '관세 정산' };
// 일정 이름은 사건마다 별표 수가 다르다('SEF* no later than'·'SEF** no later than', 운영 11-15 688) — 별표를 떼고 맞춘다
const AU_DATES = [['Initiation Date', '개시'], ['PAD earliest date', '예비 판정(PAD) 가능일'], ['SEF no later than', '필수사실 보고서(SEF) 기한'],
  ['Final recommendation due no later than', '최종 권고 기한']];
const auDate = (dates, key) => Object.entries(dates ?? {}).find(([k]) => k.replace(/\*+/g, '').trim() === key)?.[1];
export function auEprSection(epr, events, q = '', limit = 8, showAll = false, fromIso = '', nowMs = null) {
  if (!epr) return ['\n[호주 ATRC 사건 공개기록(EPR)] 아직 수집 전 — 미확인(기자 컴퓨터 수집이 사건 페이지를 올린 뒤부터)'];
  const all = Object.entries(epr.cases ?? {}).map(([no, c]) => ({ ...c, no }));
  const pdf = epr.pdf ?? {};
  const read = (c, d) => pdf[`${c.no}-${d.no}`];
  const hit = (c) => matches(q, c.no, c.title, c.commodity, c.countries, AU_KIND[String(c.kind ?? '').toLowerCase()] ?? '', (c.companies ?? []).join(' '), (c.docs ?? []).map((d) => d.title).join(' '),
    (c.docs ?? []).flatMap((d) => read(c, d)?.excerpts ?? []).join(' '));
  const byDate = (a, b) => String(b.updated ?? '').localeCompare(String(a.updated ?? ''));
  const live = all.filter((c) => !c.missing && !c.archived && hit(c)).sort(byDate);
  const archived = all.filter((c) => c.archived && hit(c)).sort(byDate);
  const texts = Object.values(pdf).filter((x) => (x.excerpts ?? []).length).length;
  const out = [`\n[호주 ATRC 사건 공개기록(EPR) · 한국 관련 진행 사건 ${live.length}건(진행 목록 ${epr.listTotal ?? '?'}건 중)${archived.length ? ` · 종결·보관 ${archived.length}건` : ''} · 수집 ${Number.isNaN(Date.parse(epr.fetchedAt)) ? '?' : new Date(Date.parse(epr.fetchedAt) + 9 * 3600000).toISOString().slice(5, 16).replace('T', ' ')}(한국시간) · 기준선 ${String(epr.baselineAt ?? '').slice(0, 10)}]`];
  if (epr.status !== 'ok') out.push(`미확인(0건 아님): ${epr.error ?? epr.status} — 아래는 직전에 읽은 것`);
  // 11-17('추천대로'): 이 화면의 수집이 가장 최근 예정 수집(평일 09:00·16:00, 여유 45분) 전 것이면 한 줄 — 수집 시각만 보고 최신인지 알 수 없었다
  const slot = Number.isFinite(nowMs) ? lastBrowserSlot(nowMs) : null;
  const got = Date.parse(epr.fetchedAt ?? '');
  if (slot != null && Number.isFinite(got) && got < slot - 10 * 60000) {
    out.push(`⚠ 이 수집은 ${new Date(slot + 9 * 3600000).toISOString().slice(5, 16).replace('T', ' ')} 예정 수집 전 것 — 그 뒤 기자 컴퓨터 수집이 안 올라왔거나 아직 반영 전`
      + '(올라오면 하루 한 번 바로, 아니면 평일 07:40·21:30 감시 때 반영). 그 사이 새 문서는 미확인 — 수집 상태는 radar_health');
  }
  if (texts || (epr.want ?? []).length) out.push(`본문: 출입처 이름이 든 문서 ${texts}건의 PDF에서 한국·출입처 대목을 읽음${(epr.want ?? []).length ? ` · 다음 수집(평일 09:00·16:00)에 받을 문서 ${epr.want.length}건(${epr.want.map((w) => `EPR ${w.key}`).join(', ')})` : ''}`);
  const docLine = (d) => `${d.date || '날짜 없음'} EPR ${d.no}번 ${d.type} 「${d.title}」${(d.companies ?? []).length ? `(${d.companies.join('·')})` : ''}`;
  const caseLines = (c) => {
    const docs = c.docs ?? [];
    const shown = docs.slice(0, showAll ? 12 : 4);
    const named = docs.filter((d) => (d.companies ?? []).length && !shown.includes(d)).slice(0, showAll ? 12 : 6);
    out.push(`- 사건 ${c.no} · ${c.title ?? c.commodity ?? ''} · ${c.archived ? '종결·보관' : AU_KIND[String(c.kind ?? '').toLowerCase()] ?? c.kind ?? '사건'}${(c.companies ?? []).length ? ` · 문서 제목에 나온 출입처 이름 ${c.companies.join('·')}` : ''}`
      + `${c.error ? ` · ⚠ 이번에 사건 페이지를 못 읽음(${c.error}) — 직전 문서 줄` : ''}`);
    const dates = AU_DATES.map(([k, ko]) => { const v = auDate(c.dates, k); return v && !/^N\/?A$/i.test(v) ? `${ko} ${v}` : null; }).filter(Boolean);
    out.push(c.archived ? `   가장 최근 공지 ${c.subject ? `「${c.subject}」` : '?'}(${c.updated || '?'}) · 문서 ${c.n ?? docs.length}건${dates.length ? ` · ${dates.join(' · ')}` : ''}`
      : `   다음 단계 ${c.milestone || '?'} · 목록 마지막 갱신 ${c.updated || '?'} · 문서 ${c.n ?? docs.length}건${dates.length ? ` · ${dates.join(' · ')}` : ''}`);
    // 12-13: 698(KG스틸)은 최종 권고 기한 11-16이 지났는데 '다음 단계 Final Report'만 보였다 — 지난 기한과 장관 결정 대기를 적는다(시한 추정은 section=ahead와 같은 규칙)
    const fr = !c.archived && Number.isFinite(nowMs) ? dmyIso(auDate(c.dates, 'Final recommendation due no later than')) : '';
    const today = Number.isFinite(nowMs) ? new Date(nowMs + 9 * 3600000).toISOString().slice(0, 10) : '';
    const dec = auDecision(c);
    if (fr && fr < today && dec.decided) out.push(`   장관 결정 공고 올라옴: ${dec.decided} — 결정 내용(연장·종료·세율)은 공고 원문 PDF`);
    else if (fr && fr < today) out.push(`   ⚠ 최종 권고 기한 ${fr} 지남 · 진행 목록에 남아 있음 — 장관 결정 공고(ADN) 전, 결정 시한 추정 ${new Date(Date.parse(`${fr}T00:00:00Z`) + 30 * 86400000).toISOString().slice(0, 10)}(최종 권고 기한+30일, section=ahead)${dec.extended ? ` · 결정 기간 연장 공고 ${dec.extended}` : ''}`);
    const who = c.info?.Applicant ?? c.info?.Applicants;
    if (who || c.info?.['Inquiry Period']) out.push(`   ${who ? `신청인 ${who}` : ''}${who && c.info?.['Inquiry Period'] ? ' · ' : ''}${c.info?.['Inquiry Period'] ? `조사 대상 기간 ${c.info['Inquiry Period']}` : ''}`);
    if (shown.length) out.push(`   최근 문서: ${shown.map(docLine).join(' · ')}`);
    if (named.length) out.push(`   그 밖에 출입처 이름이 든 문서: ${named.map(docLine).join(' · ')}`);
    // 기자 컴퓨터가 올린 PDF에서 읽은 한국·출입처 대목(au_epr_docs.py) — 의견서는 낸 쪽의 주장이다. 최근 문서부터 3건(show_all이면 전부)
    for (const d of docs.filter((x) => read(c, x)).slice(0, showAll ? 20 : Math.min(3, limit))) {  // 12-20: 줄여 싣는 합친 화면에서도 3건씩 남아 호주 구역에서 잘렸다
      const t = read(c, d);
      const n = showAll ? 6 : 2;
      if ((t.excerpts ?? []).length) {
        out.push(`   본문 대목(EPR ${d.no}번 ${d.type} · ${t.pages ?? '?'}쪽 · 한국·출입처 이름이 든 문장 ${t.hits ?? '?'}개 중 ${Math.min(n, t.excerpts.length)}개): ${t.excerpts.slice(0, n).map((x) => `"${x}"`).join(' / ')}`
          + `${(t.margins ?? []).length ? ` · 마진·보조금 표현: ${t.margins.slice(0, 3).map((x) => `"${x}"`).join(', ')}` : ''}`);
      } else if (showAll || t.scan || t.error) {
        out.push(`   본문 미확인(EPR ${d.no}번): ${t.scan ? '글자가 없는 스캔본' : t.error ? `${t.error} — 다시 받는 중(${t.tries ?? 1}/3)` : '한국·출입처 이름이 든 문장 없음'}`);
      }
    }
    out.push(`   원문: ${c.url}`);
  };
  for (const c of live.slice(0, limit)) caseLines(c);
  if (live.length > limit) out.push(`… 남은 ${live.length - limit}건`);
  if (!live.length) out.push('없음(수집을 못 읽었으면 미확인)');
  if (archived.length) {
    out.push(`종결·보관 사건(TRN 목록의 최근 공지가 150일 안) ${archived.length}건:`);
    for (const c of archived.slice(0, showAll ? limit : Math.min(limit, 4))) caseLines(c);
  }
  // 11-17: 따라가기 끝낸 보관 사건과 그 이유(150일 지남 / TRN 목록 최근 줄에서 밀림) — 소리 없이 사라지지 않게
  const retired = (epr.retired ?? []).filter((r) => r && matches(q, r.no, r.title));
  if (retired.length) {
    out.push(`따라가기 끝낸 보관 사건: ${retired.map((r) => `${String(r.title ?? '').startsWith(String(r.no)) ? r.title : `${r.no} ${r.title ?? ''}`}(가장 최근 공지 ${r.updated ?? '?'} — `
      + `${r.reason === 'aged' ? '150일이 지나 수집 범위 밖' : 'TRN 목록 최근 줄에서 밀려 수집 범위 밖, 새 공지가 붙으면 다시 따라감'} · ${String(r.at ?? '').slice(5, 10)} 감지)`).join(' / ')}`);
  }
  const gone = all.filter((c) => c.gone && !c.archived && hit(c));
  if (gone.length) out.push(`진행 목록에서 빠진 사건: ${gone.map((c) => `${c.no} ${c.commodity ?? ''}(${String(c.gone).slice(0, 10)} 감지)`).join(' · ')} — 종결·보관으로 옮겨졌을 수 있음`);
  const ev = (events ?? []).filter((e) => e.pageId === 'au-epr' && !e.retracted && String(e.detectedAt) >= String(fromIso) && (showAll || e.tier !== 'C')
    && matches(q, e.label, e.text, (e.companies ?? []).join(' ')));
  ev.sort((a, b) => String(a.tier).localeCompare(String(b.tier)) || String(b.detectedAt).localeCompare(String(a.detectedAt)));
  out.push(`기준선 뒤 새로 잡힌 것(감지일 기준): ${ev.length}건${showAll ? '' : '(출입처 이름 없는 의견서·질문서·공지·일정 C는 show_all=true)'}`);
  for (const e of ev.slice(0, limit)) {
    out.push(`- ${e.tier} · ${String(e.detectedAt).slice(0, 16)} · ${e.label} · ${e.text}${(e.companies ?? []).length ? ` · 출입처 ${e.companies.join('·')}` : ''}`);
    out.push(`   원문: ${e.url}`);
  }
  if (ev.length > limit) out.push(`… 남은 ${ev.length - limit}건(limit을 늘리거나 company로 좁히기)`);
  out.push('   검증 상태: 호주 ATRC 누리집 사건 페이지를 기자 컴퓨터 브라우저로 읽은 것(자동). 문서 제목·종류·날짜와, 출입처 이름이 든 문서는 PDF에서 한국·출입처 이름이 든 문장을 그대로 옮겼다(자동 고르기 — 앞뒤 맥락·표·수치는 원문 PDF에서 확인). 의견서는 낸 쪽의 주장이고 조사기관 판단이 아니다. 제목에 회사 이름이 있다는 것만으로 그 회사가 낸 문서라고 단정하지 않는다(다른 당사자가 그 회사를 다룬 문서일 수 있다). 회사 입장은 회사 확인');
  return out;
}

// 캐나다 CITT 진행 사건 일정(citt_cases.py, 11-15 기자 승인). 캐나다는 덤핑·보조금 판정을 CBSA가, 피해 판정과 조치 연장 여부(종료재심)를 CITT가 한다.
// CITT '진행 중인 덤핑·보조금 사건' 쪽의 사건별 일정 표에서 표 제목에 Korea가 든 사건만. 처음 읽은 것은 기준선.
const CITT_GROUP = { 'preliminary injury inquiries': '예비 피해 조사', 'final injury inquiries': '최종 피해 조사', 'expiry reviews': '종료재심', 'interim reviews': '중간재심',
  'public interest inquiries': '공익 조사', 'requests for ruling': '판단 요청' };
export function cittSection(citt, events, q = '', limit = 8, showAll = false, fromIso = '') {
  if (!citt) return ['\n[캐나다 CITT 진행 사건 일정] 아직 수집 전 — 미확인'];
  const group = (g) => CITT_GROUP[String(g ?? '').toLowerCase()] ?? g ?? '사건';
  const sched = (rows) => (rows ?? []).map((r) => `${r.doc} ${/week/i.test(r.when ?? '') || !r.date ? r.when : r.date}${r.url ? '(나옴)' : ''}`).join(' · ');
  const cases = Object.entries(citt.cases ?? {}).map(([no, c]) => ({ ...c, no })).filter((c) => matches(q, c.no, c.title, group(c.group)));
  const out = [`\n[캐나다 CITT 진행 사건 일정 · 한국산 ${cases.length}건(진행 ${citt.total ?? '?'}건 중) · 확인 ${String(citt.checkedAt).slice(0, 16)} · 쪽 갱신일 ${citt.updated || '?'} · 기준선 ${String(citt.baselineAt ?? '').slice(0, 10)}]`];
  if (citt.status !== 'ok') out.push(`미확인(0건 아님): ${citt.error ?? citt.status} — 아래는 직전에 읽은 것`);
  for (const c of cases.slice(0, limit)) {
    out.push(`- ${c.no} · ${group(c.group)} · ${c.title}`);
    out.push(`   일정: ${sched(c.rows)}`);
    const issued = (c.rows ?? []).filter((r) => r.url).pop();
    out.push(`   원문: ${issued?.url ?? citt.url}`);
  }
  if (cases.length > limit) out.push(`… 남은 ${cases.length - limit}건(limit을 늘리거나 company로 좁히기)`);
  if (!cases.length) out.push('없음(쪽을 못 읽었으면 미확인)');
  const gone = (citt.gone ?? []).filter((g) => matches(q, g.no, g.title));
  if (gone.length) out.push(`진행 목록에서 빠진 사건: ${gone.map((g) => `${g.no} ${g.title}(${String(g.goneAt).slice(0, 10)} 감지)`).join(' · ')} — 결정이 나왔을 수 있음(CITT 결정 사이트에서 확인)`);
  const ev = (events ?? []).filter((e) => e.pageId === 'citt' && !e.retracted && String(e.detectedAt) >= String(fromIso) && (showAll || e.tier !== 'C') && matches(q, e.label, e.text));
  out.push(`기준선 뒤 새로 잡힌 것(감지일 기준): ${ev.length}건${showAll ? '' : '(질문서·공청회 날짜 바뀜 C는 show_all=true)'}`);
  for (const e of ev.slice(0, limit)) {
    out.push(`- ${e.tier} · ${String(e.detectedAt).slice(0, 16)} · ${e.label} · ${e.text}`);
    out.push(`   원문: ${e.url}`);
  }
  if (ev.length > limit) out.push(`… 남은 ${ev.length - limit}건(limit을 늘리거나 company로 좁히기)`);
  out.push('   검증 상태: CITT 누리집 진행 사건 쪽(자동). 문서 이름과 날짜만 읽었다 — 결정 내용(피해 인정·조치 연장 여부)은 결정문에서 확인. 일정은 CITT가 바꿀 수 있다. 표에 회사 이름이 없다 — 어느 회사가 대상인지는 CBSA 조치 쪽의 한국 수출자 표와 회사 확인');
  return out;
}

// 12-12: 미국 관보 줄의 날짜는 게재일이다 — 사전 공개본(게재 전 영업일 08:45 미 동부)은 게재일이 오늘 뒤라 trade_remedies에 '2026-12-14 · 예비 판정'처럼
// 앞날 날짜만 보였다(radar_today는 '게재 예정'을 붙인다). 오늘(한국) 뒤 날짜면 게재 전이라고 밝힌다 — 공개는 이미 됐고 기사 시점은 지금이다.
export function frAheadNote(x, nowMs) {
  const todayK = new Date(nowMs + 9 * 3600000).toISOString().slice(0, 10);
  return String(x?.date ?? '') > todayK ? ` (게재 예정 — ${x.pi ? '사전 공개본으로 이미 공개' : '게재 전 공개'})` : '';
}

const TRADE_REMEDY_SECTIONS = ['quota', 'us', 'eu', 'notices', 'ktc', 'kita', 'edis', 'tra', 'cbsa', 'au', 'th', 'jp', 'cn', 'ahead'];
// 12-20 화면: 기본 조회(구역·limit 없이)가 2만 자를 넘어 EU 기업결합 구역 중간에서 잘렸다 — 국내 무역위·무역협회·EDIS·영국·태국·일본·중국·캐나다·호주
// 구역이 기본 화면에 한 줄도 안 보였다. kr_official·kr_signals처럼 구역마다 건수를 줄여 다 싣는다
export async function tradeRemedies(ctx, args) {
  const section = TRADE_REMEDY_SECTIONS.includes(args.section) ? args.section : null;
  const hasLimit = args.limit !== undefined && args.limit !== null && args.limit !== '';
  if (section || hasLimit) return tradeRemediesBody(ctx, args);
  let text = await tradeRemediesBody(ctx, args, 0, true);
  if (typeof text !== 'string') return text;
  for (const lim of [10, 5, 3, 2, 1]) {
    if (text.length <= MAX_TEXT - 500) break;
    const t = await tradeRemediesBody(ctx, { ...args, limit: lim }, lim, true);
    if (typeof t !== 'string') return t;
    text = t;
  }
  if (text.length > MAX_TEXT - 500) text = compactSqueezed(text);
  return textResult(text);
}

// 12-20 운영: 구역마다 1건으로 줄여도 2만 자를 넘어 호주 구역·감지된 변화·다음 줄이 잘렸다(무역구제 12-20 12:44).
// 마지막 단계로 구역마다 붙는 '검증 상태' 줄을 빼고, 원천·규칙·주소가 든 줄 말고 300자 넘는 줄은 앞 280자만 싣는다.
// 구역을 고르면(section=) 검증 상태와 줄 전문이 그대로 나온다.
export function compactSqueezed(text) {
  const out = [];
  for (const l of String(text).split('\n')) {
    if (/^\s+검증 상태: /.test(l)) continue;
    // 12-20 운영: 위를 다 해도 2만 자에 200자 모자라 다음: 줄이 잘렸다 — 원천 줄(약 1,900자)은 정상 원천을 수로만 적고 실패한 원천만 이름째 남긴다
    if (/^원천: /.test(l) && l.length > 300) {
      const parts = l.slice(4).split(' · ');
      const ok = parts.filter((p) => / ok\(\d+\)$/.test(p));
      const bad = parts.filter((p) => !ok.includes(p)).map((p) => (p.length > 120 ? `${p.slice(0, 110)}…)` : p));
      if (ok.length) { out.push(`원천: 정상 ${ok.length}곳${bad.length ? ` · 실패·이상 ${bad.length}곳: ${bad.join(' · ')}` : ''}(원천 이름 전부는 section=로)`); continue; }
    }
    if (l.length > 300 && !/^(원천|규칙): /.test(l) && !/https?:\/\//.test(l)) { out.push(`${l.slice(0, 280)}…(줄임)`); continue; }
    out.push(l);
    if (l.startsWith('〔응답 예산(2만 자)을 넘어')) out.push('〔그래도 넘어 구역마다 붙는 검증 상태 줄을 빼고 300자 넘는 줄은 줄였다 — 검증 상태와 줄 전문은 section=로 고르면 나온다〕');
  }
  return out.join('\n');
}

async function tradeRemediesBody(ctx, args, squeezed = 0, raw = false) {
  const doc = await readFeed(ctx, 'trade-remedy');
  if (!doc) return missing('무역구제 감시(해외·국내 무역위원회)', '평일 07:40');
  if (doc.broken) return textResult('저장된 무역구제 결과 형식 오류 — 미확인.', true);
  const section = ['quota', 'us', 'eu', 'notices', 'ktc', 'kita', 'edis', 'tra', 'cbsa', 'au', 'th', 'jp', 'cn', 'ahead'].includes(args.section) ? args.section : null;
  const q = String(args.company ?? '').trim();
  const days = clampInt(args.days, 1, 120, 30);
  const limit = clampInt(args.limit, 1, 60, 15);
  const onlyNew = args.only_new === true || args.only_new === 'true';
  const showAll = args.show_all === true || args.show_all === 'true';
  const checks = doc.checks ?? [];
  // 11-19: 다가오는 해외 판정 일정만(기본 90일, days로 1~400일) — 단독 데스크 2-2구역의 전체판(출입 업종 밖 EU 사건도)
  if (section === 'ahead') {
    const eu = await readFeed(ctx, 'eu-trade-defence');
    const span = clampInt(args.days, 1, 400, 90);
    const items = foreignAhead({ 'trade-remedy': doc, 'eu-trade-defence': eu, 'th-trade-remedy': await readFeed(ctx, 'th-trade-remedy'),
      'jp-trade-remedy': await readFeed(ctx, 'jp-trade-remedy') }, ctx.now.getTime(), { days: span })
      .filter((a) => matches(q, a.title, a.what, (a.who ?? []).join(' '), a.country));
    const out = [`다가오는 해외 판정 일정 — 앞으로 ${span}일 · 무역구제 확인 ${String(doc.generatedAt).slice(0, 16)}${ageNote(ctx, doc.generatedAt)}`
      + ` · EU 관보 ${eu ? `${String(eu.generatedAt ?? '').slice(0, 16)}` : '수집 전'}`, `원천: 캐나다 CBSA·CITT, 호주 ATRC 사건 페이지, EU 개시 공고(규정상 시한), 태국 사건 쪽 징수·담보 끝 날짜·단계 표, 일본 재무성 공고(잠정 관세 기간·조사 연장 날짜, 없으면 개시+1년), 미국 관보(상무부·ITC 고시에 적힌 날짜, 행정재심 예비 결과는 법정 시한, 원심 ITC 최종 판정은 상무부 최종+45일 법정 최대치)·EDIS 새 청원 접수일+법정 시한, 영국 TRA 사건 예정표(구속력 없음), 인도 DGTR 개시일+규칙(Rule 17·23), 대만 관무서 사건 표의 개시일+규정(경제부 40일·재정부 70일 — 추정). 우회 조사는 계산 안 함.`];
    out.push(`\n[날짜순] ${items.length}건`);
    // 12-12: limit을 줘도 30줄 아래로는 안 줄었다(Math.max) — 안 주면 30줄, 주면 그만큼. 잘리면 남은 건수를 적는다
    const shownN = args.limit == null ? 30 : limit;
    for (const a of items.slice(0, shownN)) out.push(...aheadLine(a).map((l, i) => (i === 0 && !a.beat ? `${l} (출입 업종 품목 아님)` : l)));
    if (items.length > shownN) out.push(`… 남은 ${items.length - shownN}건(limit로 늘리기, 최대 60)`);
    if (!items.length) out.push('없음(수집을 못 읽었으면 미확인)');
    out.push(AHEAD_NOTE);
    out.push(...euProceedingLines(eu, new Date(ctx.now.getTime() + 9 * 3600000).toISOString().slice(0, 10), q, matches));
    return textResult(out.join('\n'));
  }
  const runNote = await runFailNote(ctx, 'trade-remedy.yml', doc.generatedAt);
  const out = [`무역구제 감시(해외·국내 무역위원회) · 확인 ${String(doc.generatedAt).slice(0, 16)}${ageNote(ctx, doc.generatedAt)}`,
    ...(runNote ? [runNote] : []),
    `원천: ${checks.map((c) => `${c.source} ${c.status}(${c.returned ?? 0}${c.error ? `, ${c.error}` : ''})`).join(' · ')}`,
    ...(doc.rules ?? []).map((r) => `규칙: ${r}`),
    ...(squeezed ? [`〔응답 예산(2만 자)을 넘어 구역마다 ${squeezed}건씩만 실음 — 한 구역 전부는 section=(us·eu·ktc·kita·edis·tra·cbsa·au·th·jp·cn 등)이나 company로 좁혀 보기〕`] : [])];

  if (!section || section === 'quota') {
    const all = (doc.quotas ?? []).filter((x) => matches(q, x.order, x.product, x.scope, (x.cn ?? []).join(' ')));
    const rank = (x) => (x.status !== 'ok' ? 2 : (x.tags ?? []).length ? 0 : 1);
    const sorted = [...all].sort((a, b) => rank(a) - rank(b) || (a.scope === '한국 전용' ? -1 : 0) - (b.scope === '한국 전용' ? -1 : 0)
      || String(a.exhaustedOn ?? '9').localeCompare(String(b.exhaustedOn ?? '9')));
    const shown = showAll ? sorted : sorted.filter((x) => rank(x) !== 1);
    const kr = all.filter((x) => x.scope === '한국 전용').length;
    // 12-19: 조회 실패한 쿼터는 범위(scope)를 모른다 — 30개가 모두 실패한 날 '한국 전용 0 · 공동 30'으로 보였다(TARIC 누리집 점검)
    const unknown = all.filter((x) => !x.scope).length;
    // 12-19 15:18: 점검 중 이력에서 되살린 직전 값(#2206)도 범위가 없어 '범위 미확인 30(조회 실패)'로 셌다 — 값이 있는 줄인지 실패 줄인지 나눠 센다
    const noValue = all.filter((x) => !x.scope && x.status !== 'ok').length;
    const why = [noValue && `조회 실패 ${noValue}`, unknown - noValue && `이번 조회 실패·직전 값 ${unknown - noValue}`].filter(Boolean).join(' · ');
    out.push(`\n[EU 철강 쿼터 · ${doc.quarter} 분기] ${all.length}개(한국 전용 ${kr} · 공동 ${all.length - kr - unknown}${unknown ? ` · 범위 미확인 ${unknown}(${why})` : ''}) · 소진·임박·실패 ${shown.length}개${showAll ? '' : ' 표시'}`);
    for (const x of shown.slice(0, showAll ? 60 : limit)) {
      out.push(`- ${quotaLine(x)}`);
      if (x.url) out.push(`   원문: ${x.url}`);
    }
    if (!showAll && all.length > shown.length) out.push(`(여유 있는 쿼터 ${all.length - shown.length}개 숨김 — show_all=true)`);
    out.push('   검증 상태: EU 집계 수치(자동). 공동 쿼터는 한국 몫이 따로 없음. 업체별 물량·영향은 회사·철강협회 확인 필요');
  }

  if (!section || section === 'us') {
    // 12-20 화면: days=7로 불러도 '최근 45일'(수집기가 모은 전부)이 나와 11-05 고시가 7일 화면 셋째 줄에 섰다 —
    // 다른 구역처럼 days를 준 때만 관보 게재일로 거른다(안 주면 수집 범위 45일 그대로)
    const frDays = args.days ? Math.min(days, 45) : 45;
    const frFrom = kstDate(ctx.now, frDays);
    const fr = (doc.federalRegister ?? []).filter((x) => (!onlyNew || x.isNew)
      && (!args.days || !x.date || String(x.date).slice(0, 10) >= frFrom)
      && matches(q, x.title, (x.named ?? []).map((n) => n.company).join(' ')));
    const sorted = frOrder(fr);
    const t3 = doc.frThird;
    out.push(`\n[미국 상무부·ITC 고시 · 최근 ${frDays}일] ${fr.length}건 · 본문에 출입처 이름 ${fr.filter((x) => (x.named ?? []).length).length}건`
      + `${fr.some((x) => x.thirdCountry) ? ` · 그중 다른 나라산 사건(본문에 출입처 이름) ${fr.filter((x) => x.thirdCountry).length}건` : ''}`
      + `${t3 ? ` · 출입처 이름 질의 ${t3.error ? `실패(${t3.error})` : `${t3.returned ?? 0}건 중 새 후보 ${t3.candidates ?? 0}`}` : ''}`);
    for (const x of sorted.slice(0, limit)) {
      out.push(`- ${x.isNew ? '[신규] ' : x.baseline ? '[기준선] ' : ''}${x.date}${frAheadNote(x, ctx.now.getTime())} · ${frStage(x)}${x.section337 ? ' · 337조' : ''}${x.thirdCountry ? ' · 다른 나라산(본문에 출입처 이름 — 해외 법인인지 본사인지, 수출자·청원인·소재 공급사 등 역할은 원문 확인, 한국산 조치 아님)' : ''} · ${x.title}`);
      if (CIRCUMVENTION.test(String(x.title ?? ''))) out.push(`   ${CIRCUMVENTION_NOTE}`);
      if (x.itcOutcome?.korea) out.push(`   ITC ${x.itcOutcome.phase} 판정: ${itcText(x.itcOutcome)} — 원문 "${itcQuote(x.itcOutcome.quote, 220)}"`);
      if (x.rateChange?.length) out.push(`   세율 크게 바뀜: ${rateChangeText(x)}`);
      if (x.rateTable) out.push(`   세율${rateText(x).replace(/^ · /, ' — ')}`);
      // 12-12: 정정 고시는 본문에 회사 이름이 없다 — '본문의 현대제철(0곳): "정정 대상 판정…의 세율 표"'가 본문 인용처럼 보였다. 이름 출처를 밝히고 정정 문장(원문)을 붙인다
      for (const n of (x.named ?? []).slice(0, 5)) out.push(x.namedVia && !n.mentions ? `   ${n.company}: 본문에 이름 없음 — ${x.namedVia}에서 온 이름` : `   본문의 ${n.company}(${n.mentions}곳): ${n.lines.map((l) => `"${l}"`).join(' / ')}`);
      if (x.correction?.quote) out.push(`   정정 문장(원문): "${clipText(x.correction.quote, 260)}"`);
      for (const t of (x.memoUnusual ?? []).slice(0, 3)) out.push(`   결정문 목차 — 흔치 않은 항목(관보 부록 원문): "${t}"`);
      for (const t of (x.memoNamed ?? []).slice(0, 3)) out.push(`   결정문 목차 — 출입처 이름(관보 부록 원문): "${t}"`);
      if (x.bodyError) out.push(`   본문 조회 실패(${x.bodyError}) — 업체명 미확인`);
      out.push(`   원문: ${x.url}`);
    }
    if (sorted.length > limit) out.push(`… 남은 ${sorted.length - limit}건`);
    out.push('   검증 상태: 관보 제목·본문 줄(자동). 세율은 관보 원문 표에서 자동으로 읽은 값(예비 판정은 확정 아님 — 최종에서 바뀔 수 있음, 기사 전 원문 표 대조). \'비선정 업체 세율\'은 개별 조사를 받지 않은 업체에 매긴 세율. 직전 판정은 같은 사건 번호(docket)의 최근 최종(·예비) 판정. 회사명 일치≠해당 회사 사건 — 조사 대상 목록 확인. 결정문 목차는 쟁점 제목일 뿐 결론이 아니다(\'흔치 않은\'은 자주 나오는 보조금 낱말이 없다는 뜻)');
  }

  if (!section || section === 'eu') out.push(...euOjSection(await readFeed(ctx, 'eu-trade-defence'), q, section === 'eu' ? limit : Math.min(limit, 5), ctx));
  if (!section || section === 'ktc') out.push(...ktcSection(doc.ktc, q, limit));
  if (!section || section === 'kita') out.push(...kitaSection(doc.kita, doc.events, q, limit, new Date(ctx.now.getTime() - days * 86400000).toISOString()));
  if (!section || section === 'edis') out.push(...edisSection(doc.edis, q, limit, showAll, new Date(ctx.now.getTime() - days * 86400000).toISOString()));
  if (!section || section === 'tra') out.push(...ukNoticeSection(await readFeed(ctx, 'uk-trade-notices'), q, section === 'tra' ? limit : Math.min(limit, 4), ctx));
  if (!section || section === 'tra') out.push(...traSection(doc.tra, q, section === 'tra' ? limit : Math.min(limit, 6), showAll, new Date(ctx.now.getTime() - days * 86400000).toISOString()));
  if (!section || section === 'th') out.push(...thSection(await readFeed(ctx, 'th-trade-remedy'), q, section === 'th' ? limit : Math.min(limit, 4), ctx,
    new Date(ctx.now.getTime() - (section === 'th' && !args.days ? 60 : days) * 86400000).toISOString()));
  if (!section || section === 'jp') out.push(...jpSection(await readFeed(ctx, 'jp-trade-remedy'), q, section === 'jp' ? limit : Math.min(limit, 4), ctx,
    new Date(ctx.now.getTime() - (section === 'jp' && !args.days ? 90 : days) * 86400000).toISOString()));
  if (!section || section === 'cn') out.push(...cnSection(await readFeed(ctx, 'cn-trade-remedy'), q, section === 'cn' ? limit : Math.min(limit, 4), ctx,
    new Date(ctx.now.getTime() - (section === 'cn' && !args.days ? 90 : days) * 86400000).toISOString()));
  if (!section || section === 'cbsa') out.push(...cbsaSection(doc.cbsa, doc.events, q, section === 'cbsa' ? limit : Math.min(limit, 5), showAll, new Date(ctx.now.getTime() - (section === 'cbsa' && !args.days ? 180 : days) * 86400000).toISOString()));

  if (!section || section === 'cbsa') out.push(...cittSection(doc.citt, doc.events, q, section === 'cbsa' ? limit : Math.min(limit, 3), showAll, new Date(ctx.now.getTime() - (section === 'cbsa' && !args.days ? 180 : days) * 86400000).toISOString()));
  if (!section || section === 'au') out.push(...auEprSection(doc.auEpr, doc.events, q, section === 'au' ? limit : Math.min(limit, 4), showAll, new Date(ctx.now.getTime() - (section === 'au' && !args.days ? 60 : days) * 86400000).toISOString(), ctx.now.getTime()));

  if (!section || section === 'notices') {
    const from = new Date(ctx.now.getTime() - days * 86400000).toISOString();
    // EDIS 문서는 위 [미국 ITC 문서] 구역에 본문 발췌와 함께 나온다
    // 12-24 운영: 인도 DGTR 태양광 봉지재(한국·태국·베트남) 조사 하나가 같은 실행 23:01에 제목 줄·상태 줄·나라 줄 세 건으로 나와
    // limit 칸 셋을 차지했다 — radar_today처럼 같은 조사의 겹친 줄은 한 줄로 합친다(mergeListingLines)
    const listing = mergeListingLines(doc.events ?? []);
    const ev = (doc.events ?? []).filter((e) => !e.renumbered && !listing.drop.has(e.id) && e.pageId !== 'edis' && e.pageId !== 'trafile' && e.pageId !== 'cbsa' && e.pageId !== 'citt' && e.pageId !== 'au-epr' && new Date(e.detectedAt).toISOString() >= from && matches(q, e.label, e.text, e.country))
      .map((e) => listing.merged.get(e.id) ?? e);
    const renumbered = (doc.events ?? []).filter((e) => e.renumbered && new Date(e.detectedAt).toISOString() >= from).length;
    const off = (doc.pages ?? []).filter((p) => p.status === 'disabled');
    const pages = (doc.pages ?? []).filter((p) => p.status !== 'disabled');
    const failed = pages.filter((p) => p.status !== 'ok');
    out.push(`\n[감지된 변화 · 감지일 기준 최근 ${days}일] ${ev.length}건 · 공고 목록 ${pages.length - failed.length}/${pages.length} 열림`);
    out.push(`(기준선 ${String(doc.baselineSince ?? doc.generatedAt).slice(0, 10)} 이후 새로 생긴 공고 줄·새 소진만 센다. 기준선 전에 이미 소진된 쿼터는 위 쿼터 표에 있다.)`);
    if (failed.length) out.push(`미확인(변화 없음 아님): ${failed.map((p) => `${p.label}(${p.error})`).join(', ')}`);
    if (off.length) out.push(`감시 안 함: ${off.map((p) => `${p.label}(${p.error})`).join(', ')}`);
    for (const e of ev.slice(0, limit)) {
      out.push(`- ${String(e.detectedAt).slice(0, 16)} · ${e.country} · ${e.label}`);
      out.push(`   잡힌 사실: ${lineText(e)}`);
      if (foreignGloss(e.pageId, e.text)) out.push(`   ${foreignGloss(e.pageId, e.text)}`);
      if (doc.dgtrCases?.[e.url]) out.push(`   사건 페이지: ${dgtrCaseNote(doc.dgtrCases[e.url], true).replace(/^DGTR 사건 페이지: /, '')}`);
      const docNote = dgtrDocNote(doc.dgtrCases?.[e.url], true);
      if (docNote) out.push(`   판정문·개시 고시(PDF에서 뽑은 원문 대목): ${docNote.replace(/^DGTR 문서: /, '')}`);
      if (doc.listingProducers?.[e.id]?.line) out.push(`   출입처 단서: ${doc.listingProducers[e.id].line}`);
      if (e.repeats) out.push(`   주의: 목록 일련번호만 바뀌어 ${e.repeats}번 다시 잡힌 줄 — 이 감지도 번호 이동일 수 있음. 원문의 개시일·공고일로 새 사건인지 확인`);
      const stale = staleNoticeLine(e);
      if (stale) out.push(`   주의: ${staleNoticeNote(stale)}`);
      if (koreaOwnMeasure(e)) out.push(`   주의: ${KOREA_OWN_NOTE}`);
      if (koreaWtoRelay(e)) out.push(`   주의: ${KOREA_WTO_NOTE}`);
      const auCase = auTrnCase(e, doc.auEpr);
      if (auCase) out.push(`   사건: ${auTrnCaseNote(auCase)}`);
      out.push(`   원문: ${e.url}`);
    }
    if (ev.length > limit) out.push(`… 남은 ${ev.length - limit}건(limit을 늘리거나 company로 좁히기)`);
    if (renumbered) out.push(`(목록 일련번호만 바뀐 재감지 ${renumbered}건은 뺐다 — 같은 줄의 첫 감지에 표시)`);
    if (!ev.length) out.push('이 기간 감지된 새 공고 줄·새 소진 없음(열리지 않은 목록은 미확인).');
  }
  out.push('\n다음: 원문은 source_document로 연다(미국 관보·EU·무역위 상세; EDIS 첨부 PDF는 토큰이 필요해 EDIS 누리집에서 문서 번호로) → 대상 품목·업체·세율·소진일·회의 안건 확인 → news_check로 보도 대조 → 회사·협회 확인.');
  // 12-13: section=jp(일본 재무성)에도 EU 쿼터·미국 고시·무역위·무역협회 규칙 8줄이 붙었다 — 구역을 고르면 그 구역 규칙과 공통 규칙만
  const ruleWords = { quota: /쿼터|한국 전용/, us: /미국 고시/, ktc: /무역위원회|무역위 회의/, kita: /무역협회/ };
  const docRules = new Set((doc.rules ?? []).map((r) => `규칙: ${r}`));
  const keep = (l) => !section || !docRules.has(l) || ruleWords[section]?.test(l) || !Object.values(ruleWords).some((w) => w.test(l));
  const text = out.filter(keep).join('\n');
  return raw ? text : textResult(text);
}

// (12-24: digest.mjs에서 옮김 — trade_remedies 공고 구역도 같이 쓴다) 해외 조사 목록(인도 DGTR 등)은 조사 하나가 한 실행에 세 줄로 잡힌다(11-13 운영: 제목 줄 · 'Ongoing Investigation …' 상태 줄 · 'Country: … Type of Proceeding: …' 나라 줄).
// 같은 실행·같은 목록에서 ① 원문 주소가 같은 줄은 가장 긴 줄 하나만 남기고 ② 나라 줄('Country:'로 시작, 목록 주소)은 그 실행에 조사가 하나뿐일 때 그 줄에 붙인다.
// 조사가 여럿이면 어느 조사 것인지 알 수 없어 나라 줄은 그대로 둔다. 국내 무역위·수입규제DB·EDIS·영국 공개기록·EU 쿼터는 손대지 않는다.
const LISTING_SKIP = new Set(['ktc', 'kita', 'edis', 'trafile', 'taric', 'cbsa', 'citt', 'au-epr']);
// 12-07: 대만 관무서 사건 표는 줄마다 다른 사건·다른 날짜 단계인데 원문 주소가 목록 하나뿐이라, 한 실행에 새 줄이 둘 이상이면 가장 긴 줄만 남았다 — 합치지 않는다
const LISTING_EACH = new Set(['tw-ad-cases', 'tw-ad-now']);
export function mergeListingLines(events) {
  const drop = new Set();
  const merged = new Map();
  const groups = new Map();
  for (const e of events ?? []) {
    if (!e || e.renumbered || LISTING_SKIP.has(e.pageId) || LISTING_EACH.has(e.pageId)) continue;
    const k = `${e.pageId}|${e.detectedAt}`;
    groups.set(k, [...(groups.get(k) ?? []), e]);
  }
  for (const [, list] of groups) {
    if (list.length < 2) continue;
    const attr = list.filter((e) => /^Country\s*:/i.test(String(e.text ?? '')));
    const byUrl = new Map();
    for (const e of list) if (!attr.includes(e)) byUrl.set(e.url ?? e.id, [...(byUrl.get(e.url ?? e.id) ?? []), e]);
    const kept = [];
    for (const [, same] of byUrl) {
      const keep = [...same].sort((a, b) => String(b.text ?? '').length - String(a.text ?? '').length)[0];
      for (const e of same) if (e !== keep) drop.add(e.id);
      kept.push({ keep, n: same.length });
    }
    if (kept.length === 1 && attr.length) {
      for (const a of attr) drop.add(a.id);
      merged.set(kept[0].keep.id, { ...kept[0].keep, text: `${kept[0].keep.text} · ${attr.map((a) => String(a.text).trim()).join(' · ')}` });
    }
  }
  return { drop, merged };
}

// Change events carry only the changed fields; name·address come from the stored factory row (운영 10-28: 'KG스틸 고용
// 856→690명'만 떠서 어느 공장인지 몰랐다). Text that already names the plant is left as it is.
export function factoryEventText(doc, e) {
  const f = (doc?.factories ?? []).find((x) => x.id === e.factoryId);
  const name = f?.cmpnyNm ?? e.name;
  if (!name || String(e.text ?? '').includes(name)) return e.text;
  return `${name}${f?.rnAdres ? ` · ${f.rnAdres}` : ''} — ${e.text}`;
}

// 공장등록 변화 한 줄의 등급 — 오늘의 레이더(digest)와 kr_official 화면이 같은 규칙을 쓴다.
// 12-20 화면: kr_official은 수집기가 적은 등급만 붙여 '목록에서 빠짐'(한화솔루션 COPV 세종·LG화학 여수 연구소)에 등급이 없었다 —
// 레이더에서는 B로 올라가는 줄이다.
// 11-27 운영: 현대자동차(주)HMG Energy Park Anseong 주소 '-'→'경기도 안성시 서운면 서운로 488, …'이 '등록 내용 변경' B —
// 빈 칸이 채워진 것은 이전·변경이 아니라 등록 정보가 보태진 것(참고 C). 다른 변경이 함께 적힌 줄은 그대로
export function factoryEventTier(e) {
  const filledOnly = e.kind === '등록 내용 변경' && /^주소 '-'→'[^']+'$/.test(String(e.text ?? ''));
  return filledOnly ? 'C' : e.tier ?? (e.kind === '목록에서 빠짐' ? 'B' : 'A');
}

export async function usRecalls(ctx, args) {
  const doc = await readFeed(ctx, 'us-recalls');
  if (!doc) return missing('미국 리콜(NHTSA 전체)', '매일 17:10');
  if (doc.broken) return textResult('저장된 미국 리콜 결과 형식 오류 — 미확인.', true);
  const q = String(args.company ?? '').trim();
  const onlyNew = args.only_new === true || args.only_new === 'true';
  const limit = clampInt(args.limit, 1, 60, 20);
  const checks = doc.checks ?? [];
  const failed = checks.filter((c) => c.status !== 'ok');
  const recallHit = (x) => matches(q, (x.why ?? []).map((w) => `${w.name} ${w.beat ?? ''}`).join(' '), x.makes?.join(' '), x.models, x.component, x.defect, x.supplierBox);
  const rows = (doc.recalls ?? []).filter((x) => (!onlyNew || x.isNew) && recallHit(x));
  // 12-19 밤: only_new면 머리가 '출입처 관련 0건'·'0건'으로만 떠 리콜·조사·통신이 아예 없는 것처럼 읽혔다(실제 리콜 20·조사 7·통신 158) —
  // 신규만 본 수와 전체 수를 함께 적는다
  // 전체 수가 신규 수와 같으면(예: 신고 급증 0건) 괄호는 군더더기라 뺀다
  const countText = (n, total) => (!onlyNew ? `${n}건` : total > n ? `신규 ${n}건(신규 아닌 것까지 ${total}건 — only_new 끄면 보임)` : `신규 ${n}건`);
  const runNote = await runFailNote(ctx, 'us-recalls.yml', doc.generatedAt);
  const out = [`미국 리콜(NHTSA 전체 리콜 파일) · 접수 최근 ${doc.windowDays ?? 21}일 수집(보관 120일) · 출입처 관련 ${countText(rows.length, (doc.recalls ?? []).filter(recallHit).length)} · 확인 ${String(doc.generatedAt).slice(0, 16)}${ageNote(ctx, doc.generatedAt)}`,
    ...(runNote ? [runNote] : []),
    `점검 ${checks.length - failed.length}/${checks.length} 정상${failed.length ? ` · 미확인(0건 아님): ${failed.map((c) => `${c.source}(${c.error ?? `${c.errors}건 실패`})`).join(', ')}` : ''}`,
    ...(doc.rules ?? []).map((r) => `규칙: ${r}`)];
  const recallBlocks = rows.slice(0, limit).map((x) => {
    const o = [];
    o.push(`\n${x.isNew ? '[신규] ' : ''}${x.received} · ${x.campaign} · ${(x.why ?? []).map((w) => `${partyLabel(w.name)}(${w.role})`).join(' · ')}`);
    // 12-19: 제조사가 둘 이상이면 제조사별 차종 줄(modelsByMake) — 'ACURA·HONDA ACCORD 2013'처럼 제조사를 앞에 몰아 적지 않는다
    o.push(`   잡힌 사실: ${x.modelsByMake ?? `${(x.makes ?? []).join('·')} ${x.models}`} · ${x.component} · 대상 ${Number(x.affected ?? 0).toLocaleString('en-US')}대${x.doNotDrive ? ' · 운행 중지 권고' : ''}${x.parkOutside ? ' · 실외 주차 권고' : ''}`);
    // 12-12 운영: 300자에서 자른 원문이 'high abso'·'fail to compl'처럼 끝 표시 없이 끊겼다 — 자르면 …
    o.push(`   결함(원문): ${cut(x.defect, 300)}`);
    if (x.supplierBox) o.push(`   원보고서 공급사 칸(원문): ${supplierBoxText(x.supplierBox)}`);
    else if (x.reportError) o.push(`   원보고서: ${x.reportError}`);
    o.push(`   원문: ${x.url}${x.report ? ` · Part 573 ${x.report}` : ''}`);
    o.push('   검증 상태: NHTSA 공개 자료(자동). 국내 판매 차량 해당 여부·국내 리콜 계획은 회사·국토부 확인 필요');
    const who = (x.why ?? []).map((w) => partyLabel(w.name)).join('·');
    return { full: o, compact: `${x.isNew ? '[신규] ' : ''}${x.received} · ${x.campaign} · ${who} · ${cut(x.modelsByMake ?? `${(x.makes ?? []).join('·')} ${x.models}`, 80)} · ${cut(x.component, 50)} · 대상 ${Number(x.affected ?? 0).toLocaleString('en-US')}대 · ${x.url}` };
  });
  const recallAt = out.length;
  if (rows.length > limit) out.push(`… 남은 ${rows.length - limit}건`);
  if (!rows.length) out.push(onlyNew ? '\n새로 잡힌 리콜 없음(점검 실패면 미확인).' : '\n조건에 맞는 리콜 없음(점검 실패면 미확인).');
  const invHit = (x) => matches(q, (x.why ?? []).map((w) => `${w.name} ${w.beat ?? ''}`).join(' '), x.models, x.component, x.subject, x.summary, x.action);
  const invs = (doc.investigations ?? []).filter((x) => (!onlyNew || x.isNew) && invHit(x));
  const invCheck = checks.find((c) => c.source === 'NHTSA 결함조사(ODI)');
  out.push(`\n[결함조사(ODI) · 최근 ${doc.invLookbackDays ?? 120}일 개시·종결] 출입처 관련 ${countText(invs.length, (doc.investigations ?? []).filter(invHit).length)}${invCheck && invCheck.status !== 'ok' ? ' — 조회 실패, 미확인(0건 아님)' : ''}${doc.investigations ? '' : ' — 아직 수집 전'}`);
  const invBlocks = invs.slice(0, limit).map((x) => {
    const o = [];
    o.push(`${x.isNew ? '[신규] ' : ''}${x.closed ?? x.opened} · ${x.action} ${x.type} ${x.kind} · ${(x.why ?? []).map((w) => `${w.name}(${w.role})`).join(' · ')}`);
    o.push(`   잡힌 사실: ${x.models} · ${x.component} · 「${x.subject}」 · 개시 ${x.opened}${x.closed ? ` · 종결 ${x.closed}` : ''}${(x.recallCampaigns ?? []).length ? ` · 연결 리콜 ${x.recallCampaigns.join(',')}` : ''}`);
    if (x.summary) o.push(`   요약(원문): ${cut(x.summary, 300)}`);
    if (x.minorShare) o.push(`   현대·기아·한국GM 차종은 조사 대상 ${x.minorShare.split('/')[1]}줄 중 ${x.minorShare.split('/')[0]}줄 — 다른 제조사 조사에 함께 적힌 것이라 직접 조사로 보지 않음(B)`);
    o.push(`   원문: ${x.url}`);
    o.push('   검증 상태: NHTSA 공개 자료(자동). 조사 개시는 결함 확정이 아니고 종결은 결함 없음 판정이 아님. 국내 판매 차량 해당 여부는 회사·국토부 확인');
    return { full: o, compact: `${x.isNew ? '[신규] ' : ''}${x.closed ?? x.opened} · ${x.action} ${x.type} ${x.kind} · ${(x.why ?? []).map((w) => w.name).join('·')} · ${cut(x.models, 80)} · 「${cut(x.subject, 60)}」 · ${x.url}` };
  });
  const invAt = out.length;
  // 12-13: 머리 '출입처 관련 7건'인데 limit 2건만 보이고 끝나던 것 — 리콜·제조사 통신 칸처럼 남은 수를 적는다
  if (invs.length > limit) out.push(`… 남은 ${invs.length - limit}건`);
  const cm = doc.complaints;
  const cmCheck = checks.find((c) => c.source === 'NHTSA 소비자 결함 신고');
  const spikeHit = (x) => x.active && matches(q, x.brand, x.beat, x.model, (x.parts ?? []).map((p) => p.component).join(' '));
  const spikes = (cm?.spikes ?? []).filter((x) => (!onlyNew || x.isNew) && spikeHit(x));
  out.push(`\n[소비자 결함 신고 급증 · 최근 ${cm?.windowDays ?? 28}일${cm?.window ? `(${cm.window.join('~')})` : ''}, 앞 24주와 비교] ${countText(spikes.length, (cm?.spikes ?? []).filter(spikeHit).length)}${cmCheck && cmCheck.status !== 'ok' ? ' — 조회 실패, 미확인(0건 아님)' : ''}${cm ? '' : ' — 아직 수집 전'}`);
  for (const r of cm?.rules ?? []) out.push(`규칙: ${r}`);
  for (const x of spikes.slice(0, limit)) {
    const harm = [x.fire && `화재 ${x.fire}`, x.crash && `충돌 ${x.crash}`, x.injured && `부상 ${x.injured}`, x.deaths && `사망 ${x.deaths}`].filter(Boolean).join('·');
    out.push(`${x.isNew ? '[신규] ' : ''}${complaintTier(x)} · ${x.brand} ${x.model} · 연식 ${x.years} · 신고 ${x.complaints}건${x.duplicates ? `(같은 글 거듭 낸 ${x.duplicates}건은 한 건으로)` : ''}${harm ? ` · ${harm}` : ''} · 처음 본 날 ${String(x.firstSeen).slice(0, 10)}`);
    out.push(`   부품별: ${(x.parts ?? []).map((p) => `${p.component} ${p.recent}건(평소 28일 ${p.baselinePer28})`).join(', ')}`
      + (complaintCatchallOnly(x) && x.tier !== 'C' ? " — '모름·기타' 칸만 튐(서로 다른 불만이 섞이는 칸이라 참고 C)" : ''));
    if ((x.recentRecalls ?? []).length) {
      out.push(`   최근 60일 같은 차종 리콜: ${x.recentRecalls.map((r) => `${r.campaign}(${r.received}, ${r.component})`).join(' · ')}${(x.sameComponentRecall ?? []).length ? ' — 같은 부품이라 리콜 공지 뒤 신고일 수 있음' : ''}`);
    }
    for (const smp of x.samples ?? []) out.push(`   신고 ${smp.odino}(${smp.year}년형, 접수 ${smp.received}): "${smp.text}"`);
    out.push(`   원문: ${x.url}`);
    out.push('   검증 상태: 소비자가 낸 신고(자동 집계) — 결함 확정 아님. 같은 원인인지·국내 판매 차종 해당 여부는 회사·국토부 확인');
  }
  if (spikes.length > limit) out.push(`… 남은 ${spikes.length - limit}건`);
  const tsbCheck = checks.find((c) => c.source === 'NHTSA 제조사 통신(TSB)');
  const showAll = args.show_all === true || args.show_all === 'true';
  const tail = (summaryCut) => [...tsbSection(doc.tsbs, tsbCheck, q, limit, onlyNew, showAll, summaryCut),
    '\n다음: NHTSA 리콜 페이지(source_document)로 대상 차대·부품 확인 — 원보고서(Part 573)·제조사 통신 PDF는 source_document가 못 읽어 링크를 직접 연다 → 국내 판매 여부·자동차리콜센터 → news_check.'];
  // 12-20: 기본 조회(limit 20)가 리콜 20건·조사 7건을 온전한 꼴로 싣다 2만 자 응답 예산을 넘어 제조사 통신 머리 규칙에서 잘렸다 —
  // B 13건(엔진오일 소모 TSB 등)이 통째로 안 보였다. 뒤 구역(신고 급증·제조사 통신·다음 줄) 몫을 먼저 남기고, 넘치는 리콜·조사는 한 줄로(digest.mjs radar_today와 같은 방식)
  const fit = (tl) => fitRecallBlocks([recallBlocks, invBlocks], MAX_TEXT - [...out, ...tl].reduce((n, l) => n + l.length + 1, 0) - 600);
  let tl = tail(400);
  let fitted = fit(tl);
  // 12-20 저녁: 제조사 통신 B 13건의 요약(400자)이 자리를 먼저 차지해 결함조사(ODI) 1건이 '글자 예산으로 1건 더 못 실음'으로 아예 빠졌다 —
  // 리콜·조사가 빠질 때는 통신 요약을 앞 120자로 줄여 다시 맞춘다(리콜·조사 줄이 통신 요약 뒷부분보다 먼저)
  if (fitted.some((lines) => lines.some((l) => l.startsWith('… 글자 예산으로')))) { tl = tail(120); fitted = fit(tl); }
  out.push(...tl);
  out.splice(invAt, 0, ...fitted[1]);
  out.splice(recallAt, 0, ...fitted[0]);
  return textResult(out.join('\n'));
}

// 리콜·조사 블록을 예산 안에 싣는다: 남은 블록이 모두 한 줄로라도 들어갈 자리를 남기며 온전한 꼴로, 한 번 줄이기 시작하면 그 뒤는 모두 한 줄,
// 한 줄로도 넘치면 남은 수만 적는다
export function fitRecallBlocks(lists, budget) {
  const flat = lists.flatMap((l, i) => l.map((b) => ({ ...b, list: i })));
  const res = lists.map(() => []);
  let used = 0;
  let squeezed = false;
  const dropped = lists.map(() => 0);
  const size = (lines) => lines.reduce((n, l) => n + l.length + 1, 0);
  flat.forEach((b, i) => {
    const rest = flat.slice(i + 1).reduce((n, r) => n + r.compact.length + 1, 0);
    const full = size(b.full);
    if (!squeezed && used + full + rest <= budget) { res[b.list].push(...b.full); used += full; return; }
    squeezed = true;
    const line = `- ${b.compact}`;
    if (used + line.length + 1 > budget) { dropped[b.list] += 1; return; }
    if (!res[b.list].some((l) => l.startsWith('〔글자 예산'))) {
      const note = '〔글자 예산(2만 자)으로 여기부터 한 줄씩 — 결함 원문·공급사 칸은 limit·company로 좁혀 보기〕';
      res[b.list].push(b.list === 0 && !res[0].length ? `\n${note}` : note);
      used += note.length + 2;
    }
    res[b.list].push(line);
    used += line.length + 1;
  });
  dropped.forEach((n, i) => { if (n) res[i].push(`… 글자 예산으로 ${n}건 더 못 실음(limit·company로 좁혀 보기)`); });
  return res;
}

// 소비자 결함 신고 급증의 등급: 부품 칸 'UNKNOWN OR OTHER'(모름·기타)만 튄 차종은 참고(C) — 서로 다른 불만이 한 칸에 섞인다
// (11-27 운영: 기아 SPORTAGE 'UNKNOWN OR OTHER 8건(평소 3.2)' B — 발췌 3건이 엔진룸 소음·앞유리 금·저속 떨림으로 제각각)
export const CATCHALL_COMPONENT = 'UNKNOWN OR OTHER';
export const complaintCatchallOnly = (x) => (x.parts ?? []).length > 0 && (x.parts ?? []).every((p) => p.component === CATCHALL_COMPONENT);
export const complaintTier = (x) => (complaintCatchallOnly(x) ? 'C' : x.tier ?? 'B');

// NHTSA 제조사 통신(서비스 캠페인·보증 프로그램·안전 관련 서비스 공지) — 수집기 scripts/nhtsa_tsbs.py. 참고(C)는 show_all일 때만 줄로 보인다.
export function tsbSection(ts, check, q, limit, onlyNew, showAll, summaryCut = 400) {
  const out = [];
  const hit = (x) => matches(q, (x.companies ?? []).join(' '), (x.brands ?? []).join(' '), (x.models ?? []).map((m) => m.model).join(' '), x.summary, (x.components ?? []).join(' '), x.campaign, x.doc, x.kindName);
  const all = (ts?.items ?? []).filter((x) => (!onlyNew || x.isNew) && hit(x));
  const total = onlyNew ? (ts?.items ?? []).filter(hit).length : all.length;
  const order = { A: 0, B: 1, C: 2 };
  const shown = all.filter((x) => showAll || x.tier !== 'C')
    .sort((a, b) => (Number(b.isNew) - Number(a.isNew)) || (order[a.tier] - order[b.tier]) || String(b.lastAdded ?? b.added).localeCompare(String(a.lastAdded ?? a.added)));
  const n = (t) => all.filter((x) => x.tier === t).length;
  out.push(`\n[제조사 통신(서비스 캠페인·보증 연장·서비스 공지, 캠페인 단위) · 파일 추가일 최근 ${ts?.windowDays ?? 120}일] ${onlyNew ? '신규 ' : ''}${all.length}건(A ${n('A')}·B ${n('B')}·참고 C ${n('C')}${showAll ? '' : ' — C는 show_all=true'})${onlyNew && total > all.length ? ` · 신규 아닌 것까지 ${total}건(only_new 끄면 보임)` : ''}`
    + `${check && check.status !== 'ok' ? ' — 조회 실패, 미확인(0건 아님)' : ''}${ts ? '' : ' — 아직 수집 전'}${ts?.fileModified ? ` · 파일 갱신 ${ts.fileModified}` : ''}`);
  for (const r of ts?.rules ?? []) out.push(`규칙: ${r}`);
  if (summaryCut < 400 && shown.length) out.push(`〔글자 예산(2만 자)으로 요약은 앞 ${summaryCut}자만 — 전문은 company로 좁혀 보거나 원문 PDF〕`);
  for (const x of shown.slice(0, limit)) {
    const models = (x.models ?? []).map((m) => `${m.model}${(m.years ?? []).length ? `(${m.years.length > 3 ? `${m.years[0]}~${m.years[m.years.length - 1]}` : m.years.join('·')})` : ''}`);
    out.push(`${x.isNew ? '[신규] ' : ''}${x.tier} · ${x.added} · ${x.kindName ?? x.type} · ${(x.brands ?? []).join('·')} ${models.slice(0, 6).join(', ')}${x.modelCount > 6 ? ` 외 ${x.modelCount - 6}개 차종` : ''}`);
    out.push(`   ${x.campaign ? `캠페인 ${x.campaign} · ` : ''}문서 ${x.docCount > 1 ? `${x.docCount}건(${(x.docs ?? []).map((d) => d.doc).slice(0, 6).join(', ')}${x.docCount > 6 ? ' …' : ''})` : (x.doc || '?')}`
      + `${x.mfrDate ? ` · 제조사 통신일 ${x.mfrDate}` : ''}${x.lastAdded && x.lastAdded !== x.added ? ` · 마지막 문서 ${x.lastAdded}` : ''}${(x.components ?? []).length ? ` · 부품 ${x.components.slice(0, 4).join(', ')}` : ''}`
      + `${x.otherRows ? ` · GM 다른 차종 함께(${x.otherRows}줄)` : ''}${x.renotice ? ' · 재통지' : ''}`);
    out.push(`   요약(원문): ${cut(x.summary, summaryCut)}`);
    out.push(`   원문: ${x.url}`);
  }
  if (shown.length > limit) out.push(`… 남은 ${shown.length - limit}건`);
  if (all.length) out.push('   검증 상태: NHTSA 공개 파일(자동). 딜러용 통신이라 결함 인정·리콜 아님. 국내 판매 차량·국내 무상수리 해당 여부는 회사 확인');
  return out;
}

const kmd = (v) => { const t = Date.parse(v); return Number.isFinite(t) ? new Date(t + 9 * 3600000).toISOString().slice(5, 16).replace('T', ' ') : String(v ?? '').slice(5, 16); };

// 12-19: 기사에 나온 회사가 모두 기자 직접 출입처가 아닌 [단독](배터리 3사·효성중공업·BYD 등) — 레이더가 회사 단위로 보지 않아 판정에서 뺀다
// (reverse_prior_capture.py OUT_OF_BEAT. 12-18 '없음' 9건이 모두 배터리 회사였다)
export const OUT_OF_BEAT = '출입처 밖';
export const beatOnly = (rows) => (rows ?? []).filter((x) => x.verdict !== OUT_OF_BEAT);
const outBeatNote = (rows) => {
  const out = (rows ?? []).filter((x) => x.verdict === OUT_OF_BEAT);
  if (!out.length) return '';
  const by = new Map();
  for (const x of out) for (const c of x.companies ?? []) by.set(c, (by.get(c) ?? 0) + 1);
  return `출입처 밖 ${out.length}건 뺌(${[...by].sort((a, b) => b[1] - a[1]).slice(0, 5).map(([c, k]) => `${c} ${k}`).join('·')} — 기사에 나온 회사가 모두 직접 출입처가 아님, 레이더가 회사 단위로 보지 않음)`;
};

// 11-04: 경쟁지 단독을 기사 종류(기자 기사 대조와 같은 제목 낱말 규칙)·매체별로 — 어디서 지는지, 레이더로 따라잡을 종류가 무엇인지
export function reverseTallyLines(rows0, top = 8) {
  const rows = beatOnly(rows0);
  const tally = (key) => {
    const m = new Map();
    for (const x of rows) {
      const k = x[key] || '기타';
      const t = m.get(k) ?? { total: 0, first: 0, same: 0, none: 0 };
      t.total += 1;
      if (x.verdict === '먼저 잡은 후보') t.first += 1; else if (x.verdict === '같은 회사 항목만') t.same += 1; else if (x.verdict === '없음') t.none += 1;
      m.set(k, t);
    }
    return [...m.entries()].sort((a, b) => b[1].total - a[1].total);
  };
  const fmt = ([k, t]) => `${k} ${t.total}(먼저 ${t.first}·같은 회사 ${t.same}·없음 ${t.none})`;
  if (!rows.length || !rows.some((x) => x.type)) return [];
  return [`종류별: ${tally('type').slice(0, top).map(fmt).join(' · ')}`, `매체별: ${tally('source').slice(0, top).map(fmt).join(' · ')}`];
}

// Competitor exclusives checked against what the radar had seen before them (reverse_prior_capture.py). Automatic candidates only.
export async function scoopReverse(ctx, args) {
  const doc = await readFeed(ctx, 'reverse-check');
  if (!doc) return missing('경쟁지 단독 자동 역추적', '매일 19:20');
  if (doc.broken) return textResult('저장된 역추적 결과 형식 오류 — 미확인.', true);
  const q = String(args.company ?? '').trim();
  const want = ['먼저 잡은 후보', '같은 회사 항목만', '없음', '회사 미상', OUT_OF_BEAT].includes(args.verdict) ? args.verdict : null;
  const days = clampInt(args.days, 1, 30, 14);
  const limit = clampInt(args.limit, 1, 60, 15);
  const from = Date.parse(doc.generatedAt) - days * 86400000;
  const every = (doc.articles ?? []).filter((x) => Date.parse(x.published) >= from && matches(q, x.title, (x.companies ?? []).join(' ')));
  const rows = beatOnly(every);
  const n = (v) => rows.filter((x) => x.verdict === v).length;
  // 즉시 알림 기록(11-21): 알림을 보낸 항목을 경쟁지가 그 뒤 단독으로 쓴 것 — 장부를 못 읽으면 표시만 빠진다
  const alerted = (await loadLedger(ctx).catch(() => null))?.alerted;
  const numTally = (rs) => {
    const w = rs.filter((x) => x.verdict === '먼저 잡은 후보' && x.best?.numbers?.article?.length);
    const same = w.filter((x) => x.best.numbers.found?.length).length;
    const blind = w.filter((x) => !x.best.numbers.found?.length && x.best.numbers.comparable === false).length;
    return w.length ? `(기사 숫자가 레이더 원문에도 있음 ${same} · 다름 ${w.length - same - blind}${blind ? ` · 비교 못 함 ${blind}` : ''})` : '';
  };
  const by = {};
  for (const x of rows) if (x.verdict === '먼저 잡은 후보') (by[x.best.label] ??= []).push(x.best.leadHours);
  const med = (a) => { const s = [...a].sort((p, q2) => p - q2); return s.length % 2 ? s[(s.length - 1) / 2] : (s[s.length / 2 - 1] + s[s.length / 2]) / 2; };
  const loaded = Object.values(doc.feedsLoaded ?? {}).filter(Boolean).length;
  const outBeat = outBeatNote(every);
  const out = [`경쟁지 [단독] 자동 역추적 · 최근 ${days}일 ${rows.length}건${outBeat ? `(그 밖 ${outBeat.split('(')[0]})` : ''} · 확인 ${String(doc.generatedAt).slice(0, 16)}${ageNote(ctx, doc.generatedAt, 48)}`,
    `먼저 잡은 후보 ${n('먼저 잡은 후보')}${numTally(rows)} · 같은 회사 항목만 ${n('같은 회사 항목만')} · 없음 ${n('없음')} · 회사 미상 ${n('회사 미상')} (레이더 기억 ${doc.memoryItems}건, 감시 ${loaded}/${Object.keys(doc.feedsLoaded ?? {}).length} 읽음${(doc.feedsFailed ?? []).length ? `, 실패 ${doc.feedsFailed.join('·')} — 미확인` : ''}${(doc.feedsEmpty ?? []).length ? `, 저장 결과 없음 ${doc.feedsEmpty.join('·')} — 그 감시 항목은 대조 못 함` : ''})`,
    `원천별 먼저 잡은 후보: ${Object.entries(by).sort((a, b) => b[1].length - a[1].length).map(([k, v]) => `${k} ${v.length}건(중간 ${leadSpan(Math.round(med(v)))} 앞)`).join(' · ') || '없음'}`,
    ...(outBeat ? [outBeat] : []),
    ...reverseTallyLines(rows),
    ...(doc.rules ?? []).map((r) => `규칙: ${r}`)];
  for (const v of want ? [want] : ['먼저 잡은 후보', '같은 회사 항목만', '없음']) {
    const g = (v === OUT_OF_BEAT ? every : rows).filter((x) => x.verdict === v);
    if (!g.length) continue;
    out.push(`\n[${v}] ${g.length}건`);
    for (const x of g.slice(0, v === '없음' && !want ? Math.min(limit, 8) : limit)) {
      out.push(`- ${kmd(x.published)} · ${x.source ?? ''} 「${x.title}」(${(x.companies ?? []).join('·')})`);
      if (x.best) out.push(`   레이더: ${kmd(x.best.seen)} ${x.best.label} — ${reverseClip(reverseLeadText(x.best.text), 140)} (${leadSpan(x.best.leadHours)} 앞${x.best.why?.length ? `, 겹친 낱말 ${x.best.why.join('·')}` : ''})${reverseNumbersNote(x.best)} · id ${x.best.id}${x.verdict === '먼저 잡은 후보' ? alertBeforeArticle(alerted, x.best.id, x.published, x.best.aka) : ''}`);
    }
    if (g.length > limit) out.push(`… 남은 ${g.length - limit}건`);
  }
  out.push('\n다음: 먼저 잡은 후보는 기사 전문과 레이더 원문을 열어 같은 사건인지 확인한다(사람 판정 Y/P/N은 역추적 기록에 따로). 없음이 많은 종류(인사·일정·내부 계획)는 공개 원천으로 앞서기 어렵다.');
  return textResult(out.join('\n'));
}

// EPA compare note: range change vs the year before, or a powertrain the model never had in the file before.
export function epaCompare(c) {
  if (c?.newType) return `${c.since ?? '?'}년형부터 이 파일에 ${(c.previousTypes ?? []).join('·') || '?'}만 있다가 ${c.newType} 처음`;
  return `직전 ${c?.previousYear ?? '?'}년형 주행거리 ${(c?.previousRanges ?? []).join('/')}마일`;
}

export const TESTCAR_KINDS = ['시험 새 모델', '시험 새 파워트레인', '시험 새 구성'];

export async function usEpa(ctx, args) {
  const doc = await readFeed(ctx, 'us-epa');
  if (!doc) return missing('미국 EPA 인증', '매일 06:20');
  if (doc.broken) return textResult('저장된 EPA 결과 형식 오류 — 미확인.', true);
  const q = String(args.company ?? '').trim();
  const kind = ['새 모델', '주행거리 변화', '새 파워트레인', '연식 변경', ...TESTCAR_KINDS].includes(args.kind) ? args.kind : null;
  const limit = clampInt(args.limit, 1, 60, 20);
  const failed = (doc.checks ?? []).filter((c) => c.status !== 'ok');
  const rows = TESTCAR_KINDS.includes(kind) ? [] : (doc.vehicles ?? []).filter((v) => (!kind || v.kind === kind) && matches(q, v.company, v.make, v.model, v.baseModel));
  const tcs = kind && !TESTCAR_KINDS.includes(kind) ? [] : (doc.testCars ?? []).filter((v) => (!kind || v.kind === kind) && matches(q, v.company, v.make, v.model, v.baseModel));
  // 12-12: us-epa.yml이 12-11 19:56 성공 뒤 2회 연속 실패인데 이 머리는 그때 결과의 '파일 정상'만 보였다(radar_today에만 실패 줄)
  const runNote = await runFailNote(ctx, 'us-epa.yml', doc.generatedAt);
  const out = [`미국 EPA 인증(fueleconomy.gov) · 현대차·기아·제네시스 새 등록 ${rows.length}건 · 확인 ${String(doc.generatedAt).slice(0, 16)}${ageNote(ctx, doc.generatedAt, 60, true)}`,
    ...(runNote ? [runNote] : []),
    failed.length ? `미확인(0건 아님): ${failed.map((c) => `${c.source}(${c.error})`).join(', ')}` : `파일 정상 · 갱신 ${(doc.checks ?? [])[0]?.fileModified ?? '?'}`,
    ...(doc.rules ?? []).map((r) => `규칙: ${r}`)];
  for (const v of rows.slice(0, limit)) {
    out.push(`\n${v.isNew ? '[신규] ' : ''}${v.created ?? '?'} · ${v.kind} · ${v.year} ${v.make} ${v.model}`);
    out.push(`   잡힌 사실: ${v.vclass ?? ''} · ${v.drive ?? ''} · ${v.trany ?? ''}${v.atvType ? ` · ${v.atvType}` : ''}${v.evMotor ? ` · 모터 ${v.evMotor}` : ''}${v.range ? ` · 주행거리 ${v.range}마일` : ''}${v.comb ? ` · 복합 ${v.comb}${/^(EV|FCV)$/.test(v.atvType ?? '') ? 'MPGe' : 'mpg'}` : ''}`);
    if (v.compare) out.push(`   비교: ${epaCompare(v.compare)}`);
    out.push(`   원문: ${v.url}`);
  }
  if (rows.length > limit) out.push(`… 남은 ${rows.length - limit}건`);
  if (!rows.length) out.push('\n새 등록 없음(첫 실행은 기준선, 조회 실패면 미확인).');
  // 12-17: EPA 시험 차량 목록(Test Car List) — 제조사가 인증을 위해 시험한 구성. 등록(fueleconomy.gov)보다 먼저 보인다
  const tcc = (doc.checks ?? []).find((c) => c.source && /Test Car List/.test(c.source));
  if (tcc || tcs.length) {
    const files = tcc?.files ? Object.entries(tcc.files).map(([y, d]) => `${y}년형 ${d}`).join(' · ') : '?';
    out.push(`\n[EPA 시험 차량 목록(Test Car List) · 새 시험 구성] ${tcs.length}건 · 파일 ${files}${tcc && tcc.status !== 'ok' ? ` · 미확인(0건 아님): ${tcc.error ?? tcc.status}` : ''}`);
    for (const v of tcs.slice(0, limit)) {
      out.push(`- ${v.isNew ? '[신규] ' : ''}${v.fileDate ?? '?'} · ${v.kind} · ${v.year} ${v.make} ${v.model}`);
      out.push(`   잡힌 사실: ${v.atvType ?? ''} · ${v.drive ?? ''} · ${v.trany ?? ''}${v.disp && v.disp !== '0' ? ` · 배기량 ${v.disp}L` : ''}${v.hp ? ` · ${v.hp}마력` : ''} · 시험 ${v.tests ?? '?'}건${(v.fe ?? []).length ? ` (${v.fe.join(', ')})` : ''}`);
      out.push(`   원문: ${v.url}`);
    }
    if (tcs.length > limit) out.push(`… 남은 ${tcs.length - limit}건`);
    if (!tcs.length) out.push('새 시험 구성 없음(첫 실행은 기준선, 파일이 그대로면 새 것 없음, 조회 실패면 미확인).');
  }
  const vins = (doc.vpicModels ?? []).filter((v) => matches(q, v.company, v.make, v.model));
  if (vins.length) {
    out.push(`\n[NHTSA vPIC 새 모델명(VIN 등록)] ${vins.length}건`);
    for (const v of vins.slice(0, limit)) out.push(`- ${v.isNew ? '[신규] ' : ''}${String(v.firstSeen).slice(0, 10)} · ${v.make} '${v.model}' · ${(v.years ?? []).join('·')}년형 · ${v.url}`);
    if (vins.length > limit) out.push(`… 남은 ${vins.length - limit}건(limit을 늘리거나 company로 좁히기)`);
  }
  out.push('\n다음: 미국 사양이다 — 국내 출시·인증 여부와 사양은 회사 확인. 새 모델·주행거리 변화·새 파워트레인·새 모델명·시험 새 모델은 news_check로 보도 대조. 시험 차량 목록은 인증 시험 자료라 출시·판매 확정이 아니다.');
  return textResult(out.join('\n'));
}

// 12-22 화면: 에너지공단 연비 API는 빈 칸을 글자 'NULL'로 주고(1회 충전 NULLkm·NULLcc·CO2 NULLg/km), 등급 칸은 이미 '4등급'·'경형'이라
// 뒤에 '등급'을 또 붙이면 '4등급등급'·'경형등급'이 됐다. 업체명이 모델명 앞에 또 있으면('BMW' + 'BMW iX3') 한 번만 쓴다
// 12-22: 원천 모델명에 빈칸이 겹친 줄('케이지모빌리티 무쏘  디젤 2.2 6AT 2WD  EU6e')은 한 칸으로
export const fuelVal = (x) => { const s = String(x ?? '').replace(/\s+/g, ' ').trim(); return s && !/^null$/i.test(s) ? s : ''; };
export const fuelGrade = (g) => { const s = fuelVal(g); return /^\d$/.test(s) ? `${s}등급` : s; };
// 12-22: 표시연비 단위 — 전기차는 km/kWh, 수소차는 km/kg, 나머지(플러그인 하이브리드 포함)는 km/L
export const fuelUnit = (fuel) => { const s = fuelVal(fuel); return /수소/.test(s) ? 'km/kg' : /전기/.test(s) && !/휘발유|경유|가솔린|디젤|LPG/i.test(s) ? 'km/kWh' : 'km/L'; };
// 12-22 화면: 변속기 칸 값만 쓰면 전기차 줄이 '승용차 전기 · 전기 · 없음'으로 무엇이 없는지 안 보였다 — krFuel은 '변속기 …'로 적는다
// 12-22 운영: 벤츠 모델명이 「Mercedes-AMG CLE 53 …」「Mercedes-Benz E300 e …」처럼 영문 브랜드로 시작해 '벤츠 Mercedes-Benz …'로 겹쳤다
const FUEL_BRAND_EN = { 벤츠: /^Mercedes(?:-(?:Benz|AMG|Maybach))?\b/i, 폭스바겐: /^Volkswagen\b/i, 아우디: /^Audi\b/i, 혼다: /^Honda\b/i, 미니: /^MINI\b/i };
export const fuelName = (maker, model) => {
  const mk = fuelVal(maker), md = fuelVal(model);
  if (mk && (md.toUpperCase().startsWith(`${mk.toUpperCase()} `) || FUEL_BRAND_EN[mk]?.test(md))) return md;
  return [mk, md].filter(Boolean).join(' ');
};

export async function krFuel(ctx, args) {
  const doc = await readFeed(ctx, 'kr-fuel');
  if (!doc) return missing('국내 연비 신고', '매일 06:10');
  if (doc.broken) return textResult('저장된 연비 신고 결과 형식 오류 — 미확인.', true);
  const q = String(args.company ?? '').trim();
  const kind = ['새 모델명', '주행거리 변화', '사양·연식 추가'].includes(args.kind) ? args.kind : null;
  const limit = clampInt(args.limit, 1, 60, 20);
  const c = (doc.checks ?? [])[0] ?? {};
  const rows = (doc.vehicles ?? []).filter((v) => (!kind || v.kind === kind) && matches(q, v.company, v.maker, v.model));
  // 12-12: '새 신고 0건'이 출입처가 안 낸 건지 원천 목록이 멈춘 건지 — 목록 전체에서 가장 늦은 등록일을 밝힌다
  // 12-19 운영: 가장 늦은 등록일이 2024-11-29(2년 전)인데 '목록 정상 · 새 신고 없음'으로만 보였다 — 90일 넘게 새 행이 없으면
  // 원천 목록이 갱신을 멈췄을 수 있다고 밝히고 '새 신고 없음'을 미확인으로 적는다(출입처가 신고를 안 냈다는 근거가 아님)
  const regLag = c.latestRegistered && doc.generatedAt ? Math.floor((Date.parse(String(doc.generatedAt).slice(0, 10)) - Date.parse(c.latestRegistered)) / 86400000) : null;
  const staleSrc = Number.isFinite(regLag) && regLag >= 90;
  const runNote = await runFailNote(ctx, 'kr-fuel.yml', doc.generatedAt);
  // 12-20 화면: 첫 줄이 '새 신고 0건'이라 원천이 751일째 멈춘 걸 아래까지 읽어야 알았다 — 멈춘 원천의 0건은 첫 줄부터 미확인으로
  const out = [`국내 자동차 표시연비 신고(에너지공단, 공공데이터포털) · 출입처 브랜드 새 신고 ${rows.length}건${!rows.length && staleSrc ? `(미확인 — 원천 목록 ${regLag}일째 새 등록 없음)` : ''} · 확인 ${String(doc.generatedAt).slice(0, 16)}${ageNote(ctx, doc.generatedAt, 60, true)}`,
    ...(runNote ? [runNote] : []),
    c.status === 'ok' ? `목록 정상 · 전체 ${c.rows}행 · 출입처 ${c.beatRows}행${c.note ? ` · ${c.note}` : ''}` : `미확인(0건 아님): ${c.error ?? c.status}${c.status === 'unset' ? ` — ${doc.dataset ?? ''}` : ''}`,
    ...(doc.rules ?? []).map((r) => `규칙: ${r}`)];
  for (const v of rows.slice(0, limit)) {
    out.push(`\n${v.isNew ? '[신규] ' : ''}${v.registered ?? '?'} · ${v.kind}${v.bulk ? '(일괄 갱신)' : ''} · ${v.company} · ${fuelName(v.maker, v.model)}`);
    const f = (k) => fuelVal(v[k]);
    out.push(`   잡힌 사실: ${f('year') || '?'}년 · ${[f('carKind'), f('carType')].filter(Boolean).join(' ')} · ${f('fuel')}${f('displacement') ? ` ${f('displacement')}cc` : ''}${f('gear') ? ` · 변속기 ${f('gear')}` : ''} · 표시연비 ${f('eff') ? `${f('eff')}${fuelUnit(v.fuel)}` : '?'}(도심 ${f('urban') || '?'}·고속 ${f('highway') || '?'})${f('co2') ? ` · CO2 ${f('co2')}g/km` : ''}${fuelGrade(v.grade) ? ` · ${fuelGrade(v.grade)}` : ''}${f('range') ? ` · 1회 충전 ${f('range')}km` : ''}`);
    if (v.compare) out.push(`   비교: 같은 모델명 이전 행 1회 충전 ${v.compare.previousRanges.join('/')}km`);
  }
  if (rows.length > limit) out.push(`… 남은 ${rows.length - limit}건`);
  if (c.status === 'ok' && c.latestRegistered) out.push(`\n${rows.length ? '' : staleSrc ? '새 신고 없음(미확인) · ' : '새 신고 없음 · '}원천 목록 전체에서 가장 늦은 등록일 ${c.latestRegistered}${staleSrc ? ` — ${regLag}일째 새 등록 없음: 원천 목록이 갱신을 멈췄을 수 있어 이 원천으로는 새 연비 신고를 못 잡는다(출입처가 신고를 안 냈다는 뜻 아님)` : ''}`);
  else if (!rows.length) out.push('\n새 신고 없음(첫 실행은 기준선, 조회 실패·활용신청 전이면 미확인).');
  out.push('\n다음: 연비 신고는 출시 확정이 아니다 — 출시 시점·가격·사양은 회사 확인. 새 모델명은 news_check로 보도 대조.');
  if (!kind) out.push(...freeRepairSection(doc, q, limit, args.show_all === true || args.show_all === 'true', ctx));
  if (!kind) out.push(...radioCertSection(doc, q, limit, args.show_all === true || args.show_all === 'true'));
  return textResult(out.join('\n'));
}

// 인도 DGTR 사건 페이지 일정표(dgtr_cases.py, 11-14): 목록의 '새 줄'이 새 조사인지, 진행 중인 조사에 절차 공지가 붙어 다시 뜬 것인지.
// 11-14 확인: 페놀·아세톤 줄은 2026-03-19 개시 조사에 11-13 'Updation of E-mail ID'가 붙은 것이었다. 등급은 바꾸지 않고 무엇인지 적기만 한다.
// 탐침 232: 사건 페이지 하나에 원조사·일몰재심·우회조사가 쌓인다 — initiated는 가장 최근 개시 고시(이번 절차), firstInitiated는 첫 조사.
// 명단은 표 칸을 번호로 다시 묶은 줄(shape=table)이고, 나라 칸이 없어 'Korea'·한국 기업 이름 낱말·출입처 영문 이름으로 고른 것이다.
const DGTR_KIND = { new: '새로 개시된 조사·재심(개시 30일 안)', procedural: '진행 중인 조사·재심의 절차 공지(새 개시 아님)', progress: '진행 중인 조사·재심에 새 문서' };
// 호주 TRN 목록 줄 끝의 공지 날짜(dd/mm/yyyy, 호주식). 11-23 운영: 11-17 '새 줄'로 잡힌 「2026/053 [PDF 169.98 KB] Hollow structural sections
// Expiry of measures … 04/05/2026」은 5월 공지였다(파일 이름 '_1.pdf' — 파일을 다시 올려 줄 글자(용량)가 바뀐 것으로 보임). 공지 날짜가
// 감지보다 30일 넘게 앞이면 옛 공지가 다시 잡힌 것일 수 있어 C로 내리고 그 날짜를 적는다. 사건 목록(캐나다·인도·영국)은 줄의 날짜가 개시일이라 쓰지 않는다.
const STALE_NOTICE_DAYS = 30;
export function staleNoticeLine(e) {
  if (e?.pageId !== 'au-trn') return null;
  const m = String(e.text ?? '').match(/(\d{1,2})\/(\d{1,2})\/(20\d{2})\s*$/);
  if (!m) return null;
  const [d, mo, y] = [Number(m[1]), Number(m[2]), Number(m[3])];
  if (mo < 1 || mo > 12 || d < 1 || d > 31) return null;
  const day = `${y}-${String(mo).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
  const gap = Math.floor((Date.parse(e.detectedAt) - Date.parse(`${day}T00:00:00+10:00`)) / 86400000);
  return Number.isFinite(gap) && gap > STALE_NOTICE_DAYS ? { day, gap } : null;
}
// 12-22: 해외 기관 소식 목록(베트남 TRAV 등)에는 한국이 다른 나라 상품에 건 조치를 전한 글도 섞인다 — 12-22 TRAV
// 「Hàn Quốc áp thuế chống bán phá giá lên tới 33% đối với thép nhập khẩu từ Nhật Bản và Trung Quốc」(한국이 일본·중국산 철강에 반덤핑)가
// '목록에 새로 보인 줄'로 B에 올랐다. 한국 정부 발표(무역위원회·재정경제부)로 이미 공개된 조치라 참고(C). 한국산이 대상인 글(từ Hàn Quốc 등)은 그대로
const KR_ACTOR_VI = /^\s*Hàn Quốc\s+(?:áp(?:\s+dụng)?|khởi xướng|điều tra|gia hạn|kết luận|ban hành|quyết định|tiếp tục|chấm dứt|công bố|đánh thuế|xem xét)\b/iu;
const KR_ACTOR_EN = /^\s*(?:South\s+)?Korea\s+(?:imposes|initiates|launches|extends|slaps|probes|investigates|levies|finalizes|announces)\b/i;
const KR_ORIGIN = /(?:từ|của|xuất xứ)\s+Hàn Quốc|(?:from|of)\s+(?:South\s+|the\s+Republic\s+of\s+)?Korea|Korean[-\s]origin/iu;
export function koreaOwnMeasure(e) {
  const t = String(e?.text ?? '');
  return (KR_ACTOR_VI.test(t) || KR_ACTOR_EN.test(t)) && !KR_ORIGIN.test(t);
}
export const KOREA_OWN_NOTE = '한국이 다른 나라 상품에 건 조치를 이 기관이 전한 글(한국산 대상 아님)이라 참고 — 한국 정부 발표로 이미 공개';
// 12-22 원문 확인: 같은 날 B에 남겨 둔 TRAV 「Trung Quốc và Hàn Quốc giải quyết tranh chấp thép cán nóng trong khuôn khổ WTO」는 중국 상무부가
// 2026-02-24 발표한 한중 합의(한국의 중국산 열연 반덤핑을 가격 약속으로 대신) — 베트남 조치도, 한국산 대상 조치도 아니고 10달 전 당사국 발표를 전한 글이었다.
// 한국이 당사자인 WTO 분쟁 소식은 당사국 정부·WTO가 먼저 발표하니, 베트남 기관(무역구제청·산업무역부)이 주어가 아니고 한국산 대상 표시도 없으면 참고(C)
const VN_ACTOR = /Việt Nam|Cục Phòng vệ thương mại|Bộ (?:trưởng Bộ )?Công Thương|\bAD\d+\b/iu;
export function koreaWtoRelay(e) {
  const t = String(e?.text ?? '');
  return e?.pageId === 'vn-trav' && /\bWTO\b|tranh chấp/iu.test(t) && /Hàn Quốc/iu.test(t) && !KR_ORIGIN.test(t) && !VN_ACTOR.test(t);
}
export const KOREA_WTO_NOTE = '한국이 당사자인 WTO 분쟁 소식을 이 기관이 전한 글(베트남 조치·한국산 대상 조치 아님)이라 참고 — 당사국 정부·WTO 발표로 이미 공개(사건 날짜는 원문)';

// 12-22: 호주 TRN 줄 「2026/158 [PDF 1.22 MB] 698 Aluminium zinc coated steel (≥600mm) Findings of Continuation …」이 '목록에 새로 보인 줄(새 조사인지는
// 원문의 개시일 확인)'로만 B에 떴다 — 698은 공개기록(EPR)이 이미 지켜보는 종료재심이고, 그 공개기록 문서 제목에 KG스틸이 나온다. 줄의 사건 번호가
// 공개기록 사건에 있으면 진행 중인 사건의 공지라고 적고 출입처 이름을 붙인다(등급은 그대로)
export function auTrnCase(e, auEpr) {
  if (e?.pageId !== 'au-trn') return null;
  const m = String(e.text ?? '').replace(/\s*\[[^\]]*\]/g, ' ').match(/^\s*20\d{2}\/\d+\s+(\d{3,4})\s/);
  const c = m ? auEpr?.cases?.[m[1]] : null;
  if (!c) return null;
  // 12-22: TRN 2026/158 「Findings of Continuation 698」은 장관 결정 공고인데 B 줄이 '공지'라고만 적어 결정이 나온 줄 모르고 지나칠 수 있었다
  const t = String(e.text ?? '');
  const what = /\bFindings of\b/i.test(t) ? '장관 결정 공고' : /longer period of time for the declaration/i.test(t) ? '장관 결정 기간 연장 공고' : '공지';
  return { no: m[1], kind: AU_KIND[String(c.kind ?? '').toLowerCase()] ?? c.kind ?? '사건', companies: c.companies ?? [], what };
}
export const auTrnCaseNote = (c) => `진행 중인 사건 ${c.no}(${c.kind})의 ${c.what ?? '공지'} — 새 조사 아님${c.what === '장관 결정 공고' ? ' · 결정 내용(연장·종료·세율)은 공고 원문 PDF' : ''}${c.companies.length ? ` · 사건 공개기록 문서 제목에 나온 출입처 ${c.companies.join('·')}` : ''}`;

export const staleNoticeNote = (st) => `줄에 적힌 공지 날짜 ${st.day}(감지 ${st.gap}일 전) — 새 공지가 아니라 옛 공지의 파일·글자만 바뀌어 다시 잡혔을 수 있음(원문 날짜 확인)`;

export function dgtrCaseNote(c, all = false) {
  if (!c) return '';
  if (!c.latest) return `DGTR 사건 페이지: 못 읽음(${c.error ?? '실패'}) — 새 조사인지 미확인`;
  const p = c.parties;
  const lines = p?.koreaLines ?? [];
  const shown = all ? lines : lines.slice(0, 3);
  const total = p?.koreaTotal ?? lines.length;
  const size = p?.lastNo > p?.entries ? `${p.lastNo}번까지(${p.lastNo - p.entries}줄은 앞 줄에 붙어 못 가름)` : `${p?.entries}곳`;
  const how = p?.shape === 'table' ? `명단 ${size} 가운데 이름 낱말로 고른 한국 관련 줄` : "'Korea'가 든 줄(표로 못 묶음)";
  const party = !p ? '' : p.status !== 'ok' ? ` · 이해관계자 명단(${p.date ?? '?'}) 못 읽음 — 미확인`
    : ` · 이해관계자 명단(${p.date ?? '?'}): ${(p.beat ?? []).length ? `출입처 영문 이름 ${p.beat.join('·')}` : '출입처 영문 이름은 못 찾음'}`
      + (lines.length ? ` · ${how} 「${shown.join('」 「')}」${total > shown.length ? ` 외 ${total - shown.length}줄` : ''}${all && p.shape === 'table' ? ' — 나라 칸이 없어 빠진 한국 업체가 있을 수 있음(원문 확인)' : ''}`
        : ` · 한국 관련 줄 못 찾음(${p.shape === 'table' ? `명단 ${size}` : 'PDF 글 추출 한계일 수 있음'})`);
  const init = c.initiated
    ? `${c.firstInitiated ? '이번 절차 개시 고시' : '개시 고시'} ${c.initiated}${c.firstInitiated && c.initTitle ? ` 「${c.initTitle}」` : ''}${c.firstInitiated ? `(첫 조사 개시 ${c.firstInitiated})` : ''}`
    : '개시 고시 날짜 못 찾음';
  return `DGTR 사건 페이지: ${init} · 가장 최근 문서 ${c.latest.date} 「${c.latest.title}」(문서 ${c.steps ?? '?'}건) — ${DGTR_KIND[c.kind] ?? c.kind}`
    + `${party}${c.status !== 'ok' ? ' · 이번 실행은 못 읽어 직전 값' : ''}`;
}

// 인도 DGTR 판정문·개시 고시 PDF에서 뽑은 대목(dgtr_docs.py, 11-14). 원문 문장을 그대로 보여 줄 뿐 판정 결과를 풀어 적지 않는다.
// 11-06 흄드실리카 판정문: 목록 줄은 'China PR & Korea RP'인데 이번 일몰재심은 중국만 대상이고 한국은 재심을 개시하지 않았다(7항) — 열어 봐야 알 수 있던 것.
// 개시 고시는 스캔본이라 글자 인식으로 읽는다(숫자·날짜가 틀리게 읽힐 수 있어 그렇게 적는다). 한국 수출자 이름은 개시 고시에 없다.
const cut = (v, n) => { const s = String(v ?? '').replace(/\s+/g, ' ').trim(); return s.length > n ? `${s.slice(0, n).trimEnd()}…` : s; };
// 짧은 화면(radar_today·단독 데스크)에서 한국 문장을 줄일 때, 결정 낱말이 잘리는 자리 뒤에 있으면 그 둘레를 남긴다.
// 11-14 운영: 흄드실리카 7항을 앞에서 260자로 자르니 정작 'the present review was not initiated in respect of imports from Korea RP'가 잘렸다.
const KEY_PHRASE = /not initiated|terminat|de ?minimis|negligible|exclu|revok|withdraw|not (?:recommend|impos|required)|no (?:dumping|injury)/gi;
export function focusCut(v, n) {
  const s = String(v ?? '').replace(/\s+/g, ' ').trim();
  if (s.length <= n) return s;
  const hits = [...s.matchAll(KEY_PHRASE)];
  const last = hits.length ? hits[hits.length - 1].index : -1;
  if (last < 0 || last + 40 <= n) return `${s.slice(0, n).trimEnd()}…`;   // 결정 낱말이 없거나 앞쪽에 있으면 앞에서 자른다
  const end = Math.min(s.length, last + Math.floor(n / 3));
  const start = Math.max(0, end - n);
  const head = (s.match(/^\(\d+항\) /) ?? [''])[0];                        // 문단 번호는 남긴다
  if (start <= head.length) return `${s.slice(0, end).trim()}${end < s.length ? '…' : ''}`;
  return `${head}…${s.slice(start, end).trim()}${end < s.length ? '…' : ''}`;
}
export function dgtrDocNote(c, all = false) {
  if (!c) return '';
  const out = [];
  const f = c.findings;
  if (f && f.status !== 'ok') out.push(`판정문(${f.date ?? '?'} 「${f.title ?? ''}」) 못 읽음(${f.error ?? '실패'}) — 미확인`);
  else if (f) {
    const k = f.korea ?? [];
    const shown = all ? k : k.slice(0, 1).map((x) => focusCut(x, 280));
    const total = f.koreaTotal ?? k.length;
    const d = f.duty ?? {};
    const rows = d.korea ?? [];
    const duty = !d.rows ? '세율 표 못 찾음(없거나 표 꼴이 다름)'
      : rows.length ? `세율 표 ${d.rows}줄 중 Korea 든 줄 「${(all ? rows : rows.slice(0, 2)).join('」 「')}」${!all && rows.length > 2 ? ` 외 ${rows.length - 2}줄` : ''}`
        : `세율 표 ${d.rows}줄에 Korea 든 줄 없음${all && (d.sample ?? []).length ? `(앞 줄 「${d.sample.slice(0, 2).join('」 「')}」)` : ''}`;
    out.push(`판정문(${f.date ?? '?'} 「${f.title ?? ''}」 ${f.pages ?? '?'}쪽${f.ocr ? ', 글자 인식 — 숫자는 원문 확인' : ''}${f.caseNo ? `, ${f.caseNo}` : ''}): ${f.subject ? `「${cut(f.subject, all ? 420 : 200)}」` : '사건 설명 줄 못 찾음'}`
      + (k.length ? ` · 한국 문장 「${shown.join('」 「')}」${total > shown.length ? ` 외 ${total - shown.length}곳` : ''}` : ' · 본문에 Korea 문장 없음')
      + (f.recommendation ? ` · 권고 「${cut(f.recommendation, all ? 900 : 220)}」` : '')
      + ` · ${duty}`
      + ((f.beat ?? []).length ? ` · 출입처 영문 이름 ${f.beat.join('·')}${(f.beatLines ?? []).length ? ` 「${(all ? f.beatLines : f.beatLines.slice(0, 1).map((x) => cut(x, 200))).join('」 「')}」` : ''}` : ''));
  }
  const i = c.initiation;
  if (i && i.status !== 'ok') out.push(`개시 고시(${i.date ?? '?'}) 못 읽음(${i.error ?? '실패'}) — 미확인`);
  else if (i) {
    const parts = [i.applicant && `신청인 「${cut(i.applicant, all ? 460 : 200)}」`, i.poi && `조사 대상 기간 「${cut(i.poi, all ? 360 : 170)}」`,
      all && i.industry && `국내 산업 「${i.industry}」`, all && i.timeLimit && `기한 「${i.timeLimit}」`,
      (i.beat ?? []).length && `출입처 영문 이름 ${i.beat.join('·')}`].filter(Boolean);
    // 11-14 운영: 페놀 개시 고시는 글자층이 있는 스캔본이라 글자 인식 표시는 없는데 'I "t January'·'refened'처럼 틀리게 읽힌 글자가 있었다 — 개시 고시는 늘 원문 확인이라고 적는다
    out.push(`개시 고시(${i.date ?? '?'}${i.title && all ? ` 「${i.title}」` : ''}${i.ocr ? ', 글자 인식' : ''} — 스캔본이 많아 숫자·날짜는 원문 확인): ${parts.length ? parts.join(' · ') : '신청인·조사 대상 기간 줄을 못 찾음'}`);
  }
  return out.length ? `DGTR 문서: ${out.join(' · ')}` : '';
}

// 인도 공시 PDF 첫머리의 회사 머리글(등록 주소·CIN·전화·누리집)은 떼고 본문부터(11-27: 가격 인상 안내 첫머리 400자가 머리글뿐) — india_filings_watch.LETTERHEAD와 같은 규칙
const LETTERHEAD = /^[\s\S]{0,120}?\b(?:Regd\.?|Registered)\s*Office\s*:[\s\S]{0,600}?\bwww\.[A-Za-z0-9.-]+(?:\/[\w./-]*)?\s*/i;
// 머리글 다음의 받는 곳(거래소 주소)도 떼고 제목(Sub:)부터 — 600자 안에 제목이 있을 때만
const SUBJECT_START = /\b(?:Sub(?:ject)?\s*[:.\-–]|Dear\s+Sir)/i;
// 12-12: 보도자료를 붙여 보내는 공문('Please find enclosed … Encl: As above')도 떼고, 거래소 받는 곳 주소뿐이면 본문 없음 — india_filings_watch와 같은 규칙
const COVER_LETTER = /^[\s\S]{0,200}?\bPlease find (?:enclosed|attached)\b[\s\S]{0,500}?\bEncl(?:osures?)?\s*[:.]?\s*(?:As above|a\/a)\b\s*/i;
const GROUP_DISCLAIMER = /^[\s\S]{0,300}?\bDisclaimer\s*:[\s\S]{0,500}?\b(?:liable|liability)\b[^.]{0,300}\.\s*/i;
const ADDRESS_ONLY = /^(?:Date\s*:[\s\S]{0,40}?)?\s*To,?\s[\s\S]{0,400}(?:Stock Exchange|Dalal Street|Exchange Plaza)/i;
export const stripLetterhead = (t) => {
  let s = String(t ?? '').replace(LETTERHEAD, '').trim();
  const m = SUBJECT_START.exec(s.slice(0, 600));
  if (m && /Stock Exchange|BSE Limited|Dalal Street/i.test(s.slice(0, m.index))) s = s.slice(m.index);
  else if (!SUBJECT_START.test(s) && ADDRESS_ONLY.test(s)) return '';
  const rest = s.replace(COVER_LETTER, '').trim();
  s = rest.length >= 40 ? rest : s;
  // 12-20: 현대차그룹 보도자료의 그룹 머리글·면책 문구('Disclaimer: … not liable for the accuracy …')도 끝 문장까지 뗀다 — india_filings_watch.GROUP_DISCLAIMER와 같은 규칙
  const d = s.replace(GROUP_DISCLAIMER, '').trim();
  return d !== s && d.length >= 40 ? d : s;
};

// 일본 공고 본문 출입처: 부과 대상에서 뺀 생산자('(注2)LG CHEM, LTD.により生産されたものを除く', 11-27 BPA 확정)는 '본문에 출입처'와 나눠 적는다
function jpNamed(det) {
  const d = det.find((x) => (x.companies ?? []).length || (x.excluded ?? []).length);
  if (!d) return [];
  const ex = d.excluded ?? [];
  const named = (d.companies ?? []).filter((n) => !ex.includes(n));
  return [named.length && `본문에 출입처 ${named.join('·')}`, ex.length && `부과 대상에서 제외 ${ex.join('·')}(보도자료 '…を除く')`];
}

// 자동차리콜센터 '무상점검·수리' 게시판(kr_free_repair.py, 11-14): 연비 신고와 같은 저장소(kr-fuel)의 freeRepair 구역.
// 무상수리는 리콜(시정조치)이 아니고 보도자료가 따로 없는 경우가 많다. 출입처 브랜드 글만 보이고 다른 브랜드는 show_all에서만.
export const FREE_REPAIR_SOURCE = '자동차리콜센터 무상점검·수리 게시판';
// 12-12: 주 공고 대목을 글자 수로만 자르면 'by and among the Po」'처럼 낱말 가운데서 끝났다 — 마지막 빈칸(40자 안)에서 끊고 '…'
export const clipWords = (v, n) => { const t = String(v ?? '').trim(); if (t.length <= n) return t; const cut = t.lastIndexOf(' ', n); return `${t.slice(0, cut > n - 40 ? cut : n).trimEnd()} …`; };
// 12-22: 단어 중간에서 끊겨 「… Wholly Owned Subsid…」·「… Corporation Limit」로 보였다 — 넘치면 끝 30자 안의 마지막 띄어쓰기에서 자른다
const clipText = (v, n) => {
  const t = String(v ?? '').replace(/\s+/g, ' ').trim();
  if (t.length <= n) return t;
  const cut = t.slice(0, n);
  const sp = cut.lastIndexOf(' ');
  return `${(sp >= n - 30 && /\S/.test(t[n]) && /\S/.test(t[n - 1]) ? cut.slice(0, sp) : cut).replace(/[\s,;:(\-–—]+$/, '')}…`;
};
// 국내 무상수리 공지 ↔ 미국 NHTSA 리콜 자동 대조(free_repair_us.py, 11-22): 같은 차종(미국 판매 이름)·생산기간 연식을 조회해 부품 낱말이 맞은 리콜.
// 같은 결함이라는 확인이 아니다. 미국 판매 이름을 모르는 차종은 조회하지 않았다(없음이 아님).
// 12-19: 미국 리콜 접수가 국내 대상 생산 시작보다 앞이면 그 리콜은 국내 대상과 다른 생산분일 수 있다 — 4907 투싼 ESC 무상수리(생산
// 2026-08-25~11-19)에 미국 26V316000(2026-05-19 접수, 2025-2026년형)이 '국내 공지보다 198일 앞'으로 붙었다. 접수일이 생산 시작 전이면 그 날을 돌려준다
export function beforeBuild(received, produced) {
  const m = /(\d{4})[.-](\d{1,2})[.-](\d{1,2})/.exec(String(produced ?? ''));
  if (!m || !/^\d{4}-\d{2}-\d{2}/.test(String(received ?? ''))) return null;
  const start = `${m[1]}-${m[2].padStart(2, '0')}-${m[3].padStart(2, '0')}`;
  return String(received).slice(0, 10) < start ? start : null;
}
const buildNote = (received, produced) => {
  const s = beforeBuild(received, produced);
  return s ? ` · 국내 대상 생산 시작(${s}) 전 접수 — 다른 생산분 리콜일 수 있음` : '';
};

export function usLinkLine(us, produced) {
  if (!us) return '';
  const span = `${(us.models ?? []).join('·')} ${(us.years ?? []).join('·')}년형`;
  // 12-24 화면: BMW iX3 50 xDrive(국내 4923)·R 1300 GS(4924)는 미국에서도 같은 이름인데 '차명이 다른 수입차'로 적혔다. 조회 안 한 까닭은
  // 레이더 차종 목록(free_repair_us.US_MODELS)에 없어서다 — 차명이 다르다고 단정하지 않는다.
  if (us.status === 'no-model') return '미국 리콜 대조: 레이더 차종 목록에 미국 판매 이름이 없는 차종(국내 전용 차종·목록에 없는 수입차·이륜차) — 조회 안 함, 미국 리콜이 없다는 뜻 아님';
  if (us.status === 'no-years') return '미국 리콜 대조: 생산기간이 없어 연식을 못 정함 — 조회 안 함';
  if (us.status === 'failed') return `미국 리콜 대조 실패(${us.error ?? '조회 오류'}) — 미확인, 다음 실행에서 다시`;
  // 12-19: 지난 연식은 그때 미국 차명으로 조회했다(K5 2019→OPTIMA) — free_repair_us.py US_OLD_NAMES
  // 12-20: 국내 차대 코드로 미국 같은 세대 첫 연식을 정했으면 적는다(K5(DL3) → 미국 2021년형부터 — free_repair_us.py US_GEN_FROM)
  const gen = /^(\S+) (\d{4})$/.exec(String(us.gen ?? ''));
  const genNote = gen ? `(국내 ${gen[1]}는 미국 ${gen[2]}년형부터 같은 세대 — 그 앞 연식·옛 차명은 다른 세대라 안 봄)` : '';
  const head = `미국 리콜 대조(자동 · NHTSA ${span}${genNote}${(us.asked ?? []).length ? `(그 연식 미국 차명으로 조회: ${us.asked.join(', ')})` : ''} · 국내 부품 낱말 ${(us.parts ?? []).join('·') || '없음'})`;
  // NHTSA에 없는 차명·연식(HTTP 400 — 아직 등록 전 연식, 11-22 첫 운영)은 실패가 아니다
  // 12-19: 지난 연식도 400이 난다 — 기아 K5 1.6T(생산 2019-07~) 공지에 'K5 2019(아직 등록 전 연식일 수 있음)'으로 떴는데, 미국은 2020년형까지
  // 같은 차를 옵티마로 팔았다. 조회한 해보다 앞선 연식은 '그 연식엔 미국 차명이 달랐거나 안 팔렸을 수 있음'(조회 안 된 것 — 없음이 아님)
  const atYear = Number(String(us.at ?? '').slice(0, 4));
  const yearOf = (u) => Number(/(\d{4})$/.exec(String(u))?.[1]);
  const unk = us.unknown ?? [];
  const past = Number.isFinite(atYear) && atYear > 2000 ? unk.filter((u) => yearOf(u) < atYear) : [];
  const ahead = unk.filter((u) => !past.includes(u));
  // 12-19: 생산 해가 넷 이상이면 호출 수 때문에 처음·가운데·끝 연식만 조회한다(free_repair_us.model_years) — K5 1.6T(2019~2022)는 2020년형을 안 봤다.
  // '같은 부품 낱말 리콜 없음'이 건너뛴 연식까지 없다는 뜻으로 읽히지 않게 적는다
  const ys = (us.years ?? []).map(Number).filter(Number.isFinite);
  const skipped = ys.length > 1 ? Array.from({ length: Math.max(...ys) - Math.min(...ys) + 1 }, (_, i) => Math.min(...ys) + i).filter((y) => !ys.includes(y)) : [];
  const part = (us.status === 'partial' ? ` · 일부 조회 실패(${us.error ?? '?'})` : '')
    + (skipped.length ? ` · 호출 수 때문에 처음·가운데·끝 연식만 조회 — ${skipped.join('·')}년형 리콜은 조회 안 함(없음이 아님 · 통신 대조는 모든 연식)` : '')
    + (ahead.length ? ` · NHTSA에 없는 차명·연식 ${ahead.join(', ')}(아직 등록 전 연식일 수 있음)` : '')
    + (past.length ? ` · NHTSA에 없는 차명·연식 ${past.join(', ')}(그 연식엔 미국 차명이 달랐거나 미국에 안 팔렸을 수 있음 — 그 연식 리콜은 조회 안 됨)` : '');
  if (!(us.parts ?? []).length) return `${head}: 공지에서 부품 낱말을 못 찾아 맞춰 보지 않음(리콜 ${us.campaigns ?? 0}건 조회)${part}`;
  if (!(us.matches ?? []).length) return `${head}: 같은 부품 낱말 리콜 없음(조회한 리콜 ${us.campaigns ?? 0}건${(us.ids ?? []).length ? `: ${us.ids.join('·')}${us.campaigns > us.ids.length ? ' 등' : ''}` : ''} · 서비스 캠페인·보증 연장은 us_recalls 제조사 통신)${part}`;
  const rows = us.matches.map((m) => `${m.campaign} 접수 ${m.received ?? '?'}${Number.isFinite(m.leadDays) ? (m.leadDays > 0 ? `(국내 공지보다 ${m.leadDays}일 앞)` : m.leadDays < 0 ? `(국내 공지보다 ${-m.leadDays}일 뒤)` : '(같은 날)') : ''}`
    + `${buildNote(m.received, produced)} · ${(m.models ?? []).join('·')} ${(m.years ?? []).join('·')} · 맞은 낱말 ${(m.parts ?? []).join('·')} · 「${clipText(m.summary ?? '', 160)}」 ${m.url}`);
  return `${head} — 같은 결함인지 미확인(리콜 원문·회사 확인)${part}\n     ${rows.join('\n     ')}`;
}

// 같은 차종·연식·부품 낱말의 미국 제조사 통신(서비스 캠페인·보증 연장·서비스 공지 — us_recalls 저장소 120일, 11-22). 딜러용 통신이라 리콜·결함 인정 아님.
const tsbDays = (d) => (Number.isFinite(d) ? (d > 0 ? `(국내 공지보다 ${d}일 앞)` : d < 0 ? `(국내 공지보다 ${-d}일 뒤)` : '(같은 날)') : '');
export function usTsbLine(list) {
  if (!(list ?? []).length) return '';
  return `미국 제조사 통신 대조(자동 · 같은 차종·연식·부품 낱말 — 딜러용 통신이라 리콜·결함 인정 아님, 같은 결함인지 미확인)\n     `
    + list.map((m) => `${m.campaign ? `캠페인 ${m.campaign} · ` : ''}${m.kind} · 문서 ${m.doc} ${m.date}${tsbDays(m.leadDays)} · ${(m.models ?? []).join('·')} ${(m.years ?? []).join('·')} · 맞은 낱말 ${(m.parts ?? []).join('·')} · 「${clipText(m.summary ?? '', 160)}」 ${m.url}`).join('\n     ');
}

// 12-12: 무상수리 공지 4913(쏘렌토)의 기간이 '2026-12-10 ~ 2026-06-09'로 끝이 시작보다 앞이었다 — 그대로 두되 날짜를 믿기 전에 원문을 보라고 적는다
export function backwardsRange(v) {
  const m = /^\s*(\d{4}-\d{2}-\d{2})\s*~\s*(\d{4}-\d{2}-\d{2})/.exec(String(v ?? ''));
  return Boolean(m && m[2] < m[1]);
}
const BACKWARDS = '(끝나는 날이 시작보다 앞 — 공지 오기 또는 읽기 오류일 수 있음, 첨부 고객통지문·회사 확인)';
// 국립전파연구원 전파인증(kr-fuel 저장소의 radioCerts 구역, kr_radio_cert.py, 12-18): 출입처 상호의 새 인증과 인증 처분.
// 12-16 경쟁지 단독 「현대차, 로봇 두뇌 모델 'RION' 첫 전파인증」이 이 공개 기록에서 나왔다(레이더에 없던 원천).
const RADIO_SOURCE = '국립전파연구원 적합성평가(전파인증) 새 목록·처분 목록';
export function radioCertSection(doc, q, limit, showAll) {
  const rc = doc?.radioCerts;
  const c = (doc?.checks ?? []).find((x) => x.source === RADIO_SOURCE);
  if (!rc && !c) return [];
  const out = [];
  if (!rc) {
    out.push(`\n[국내 전파인증(국립전파연구원 적합성평가)] ${c.status !== 'ok' ? `미확인(0건 아님): ${c.error ?? c.status}` : '출입처 인증 없음'}`);
    return out;
  }
  const rows = (rc.items ?? []).filter((x) => x.company && !x.nameCheck && (showAll || !x.baseline)
    && matches(q, x.company, x.firm ?? '', x.firmFull ?? '', x.device ?? '', x.deviceFull ?? '', x.model ?? '', x.modelFull ?? ''));
  const disp = rows.filter((x) => x.disposition).length;
  out.push(`\n[국내 전파인증(국립전파연구원 적합성평가)] 출입처 새 인증 ${rows.length - disp}건 · 처분 ${disp}건 · 확인 ${String(rc.generatedAt ?? '').slice(0, 16)}${rc.stale ? ' · ⚠ 이번 실행 못 읽음 — 아래는 직전에 읽은 것' : ''}`);
  if (c && c.status !== 'ok') out.push(`미확인(0건 아님): ${c.error ?? c.status}`);
  else if (c) out.push(`목록 정상 · 이번 실행 새 목록 ${c.pages ?? '?'}쪽 ${c.rows ?? '?'}건(처음 본 ${c.newRows ?? 0}, 출입처 ${c.newBeat ?? 0}) · 처분 목록 ${c.dispRows ?? 0}건(처음 본 ${c.newDisp ?? 0}, 출입처 ${c.newBeatDisp ?? 0})${c.stop ? ` · 멈춘 곳: ${c.stop}` : ''}`);
  for (const r of rc.rules ?? []) out.push(`규칙: ${r}`);
  for (const x of rows.slice(0, limit)) {
    const mark = x.isNew ? '[신규] ' : x.baseline ? '[기준선] ' : '';
    if (x.disposition) {
      out.push(`- ${mark}${x.date || '?'} · ${x.tier} · ${x.company} · 처분 ${x.result || '?'} · ${x.firmFull || x.firm} · 인증번호 ${x.certNo || '?'} · 모델 ${x.model || '?'}`);
      if (x.reason) out.push(`   처분 사유: ${x.reason}`);
    } else {
      out.push(`- ${mark}${x.date || '?'} · ${x.tier} · ${x.company}${x.tier === 'A' ? ` · ${x.why}` : ''} · ${x.kind || '?'} · ${x.firmFull || x.firm}`);
      out.push(`   잡힌 사실: ${x.deviceFull || x.device || '기자재명칭 ?'} · 모델 ${x.modelFull || x.model || '?'}${x.certNo ? ` · 인증번호 ${x.certNo}` : ''}${x.maker ? ` · 제조자 ${x.maker}` : ''} · 제조국 ${x.nation || '?'}${x.detail === 'ok' ? '' : ' · 상세 창 미확인(다음 실행)'}`);
    }
    out.push(`   원문: ${x.url}`);
  }
  if (rows.length > limit) out.push(`… 남은 ${rows.length - limit}건`);
  if (!rows.length) out.push('출입처 새 인증·처분 없음(조회 실패·첫 실행 기준선이면 미확인).');
  out.push('다음: 전파인증은 출시·양산 확정이 아니다 — 무엇에 쓰는 기기인지·출시 계획은 회사 확인. 모델명으로 news_check(보도 대조).');
  return out;
}

export function freeRepairSection(doc, q, limit, showAll, ctx) {
  const fr = doc?.freeRepair;
  const c = (doc?.checks ?? []).find((x) => x.source === FREE_REPAIR_SOURCE);
  const out = [];
  if (!fr) {
    out.push(`\n[국내 무상점검·수리 공지(자동차리콜센터)] ${c && c.status !== 'ok' ? `미확인(0건 아님): ${c.error ?? c.status}` : '아직 수집 전 — 다음 실행(매일 06:10, 평일 11:30·14:30·16:30) 뒤'}`);
    return out;
  }
  const all = (fr.items ?? []).filter((x) => matches(q, x.company ?? '', x.title, x.maker ?? '', x.model ?? '', x.reason ?? ''));
  const beat = all.filter((x) => x.company);
  const rows = showAll ? all : beat;
  out.push(`\n[국내 무상점검·수리 공지(자동차리콜센터 게시판)] 출입처 브랜드 ${beat.length}건${showAll ? ` · 다른 브랜드 ${all.length - beat.length}건` : ''} · 확인 ${String(fr.checkedAt).slice(0, 16)}${ageNote(ctx, fr.checkedAt, 60, true)}`);
  const waiting = c?.status === 'partial' && !c.error && c.pending;   // 상세 읽기 대기뿐 — 목록은 정상으로 읽었다
  if (c && c.status !== 'ok' && !waiting) out.push(`미확인(0건 아님): ${c.error ?? c.status}${fr.stale ? ' — 아래는 직전에 읽은 것' : ''}`);
  else if (c) out.push(`목록 정상 · 이번 실행 ${c.pages ?? '?'}쪽 ${c.returned ?? '?'}건(게시판 전체 ${c.total ?? '?'}건) · 새 글 ${c.newPosts ?? 0}건(출입처 ${c.newBeat ?? 0})${c.pending ? ` · 상세 읽기 대기 ${c.pending}건(다음 실행)` : ''}${c.note ? ` · ${c.note}` : ''}`);
  for (const r of fr.rules ?? []) out.push(`규칙: ${r}`);
  for (const x of rows.slice(0, limit)) {
    // 12-19: 레이더(digest.mjs)는 대상 100대 미만을 한 단계 내리는데 이 화면은 수집기 등급을 그대로 적었다 — BMW 520d 추진축 1대가 'A'로 보였다
    const few = Number.isFinite(x.units) && x.units < 100 && (x.tier === 'A' || x.tier === 'B');
    const tier = few ? (x.tier === 'A' ? 'B' : 'C') : x.tier;
    out.push(`- ${x.isNew ? '[신규] ' : x.baseline ? '[기준선] ' : ''}${x.date || '?'} · ${x.company ? `${tier} · ${x.company}` : '다른 브랜드'} · ${x.title} · 글 번호 ${x.no}`);
    if (x.detail === 'ok') {
      out.push(`   잡힌 사실: ${x.maker || '제작사 ?'} · ${x.model || '차명 ?'} · 대상 ${Number.isFinite(x.units) ? `${x.units.toLocaleString('en-US')}대` : '대수 미기재'}${x.produced ? ` · 생산기간 ${x.produced}${backwardsRange(x.produced) ? BACKWARDS : ''}` : ''}${x.period ? ` · 무상수리 기간 ${x.period}${backwardsRange(x.period) ? BACKWARDS : ''}` : ''}`);
      if (x.brandConflict) out.push(`   ⚠ 게시판 머리말·제작사 칸은 ${x.brandConflict.board} — ${x.brandConflict.by}은(는) ${x.brandConflict.found}(공지 오기일 수 있음, 원문·회사 확인)`);
      // swapped: 공지가 '무상점검내용'에 조치를, '조치사항'에 원인 문장을 적었다(11-22 4884) — 수집기가 바꿔 읽었으니 칸 이름을 밝힌다
      if (x.reason) out.push(`   ${x.swapped ? '원인(공지의 조치 칸 원문 — 공지가 두 칸을 바꿔 적어 바꿔 읽음)' : '내용(공지 원문)'}: 「${clipText(x.reason, 320)}」`);
      if (x.action) out.push(`   ${x.swapped ? '조치(공지의 내용 칸)' : '조치'}: 「${clipText(x.action, 160)}」${(x.attach ?? []).length ? ` · 첨부 ${x.attach.join(', ')}` : ''}`);
      if (x.company) out.push(`   등급 이유: ${x.why}${few ? ` · 대상 100대 미만이라 한 단계 내림(수집기 ${x.tier})` : ''}`);
      const us = usLinkLine(x.us, x.produced);
      if (x.company && us) out.push(`   ${us}`);
      const tsb = usTsbLine(x.usTsb);
      if (x.company && tsb) out.push(`   ${tsb}`);
      const inv = usInvLine(x.usInv);
      if (x.company && inv) out.push(`   ${inv}`);
    } else if (x.company) out.push(`   상세 ${x.detail === 'failed' ? `못 읽음(${x.detailError ?? '실패'}) — 대수·내용 미확인` : x.detail === 'pending' ? '읽기 대기(다음 실행)' : '안 읽음'}`);
    out.push(`   원문: ${x.url} (상세 주소가 따로 없다 — 게시판에서 글 번호·제목으로 찾는다)`);
  }
  if (rows.length > limit) out.push(`… 남은 ${rows.length - limit}건`);
  if (!rows.length) out.push('해당 글 없음(조회 실패면 미확인).');
  out.push('다음: 무상수리는 리콜이 아니다 — 같은 결함의 해외 조치(us_recalls의 제조사 통신·리콜)와 시점·대상 차이, 원인·국내 조치 경위는 회사 확인. news_check는 차종+무상수리로.');
  return out;
}

// 12-12: 같은 차종·연식·부품 낱말의 미국 결함조사(NHTSA ODI — us_recalls 저장소 120일). 조사 개시는 결함 확정이 아니고 종결은 결함 없음 판정이 아니다.
export function usInvLine(list) {
  if (!(list ?? []).length) return '';
  return `미국 결함조사 대조(자동 · 같은 차종·연식·부품 낱말 — 조사는 결함 확정 아님, 같은 결함인지 미확인)\n     `
    + list.map((m) => `${m.key} ${m.type} ${m.kind} · 개시 ${m.opened || '?'}${tsbDays(m.leadDays)}${m.closed ? ` · 종결 ${m.closed}` : ''} · ${(m.models ?? []).join('·')} · 맞은 낱말 ${(m.parts ?? []).join('·')} · 「${clipText(m.subject ?? '', 120)}」 ${m.url}`).join('\n     ');
}

// 12-12: 팰리세이드(12-04)는 가격 줄 5개 중 4개가 +$100, 하나만 +$200($50,070→$50,270)이라 '일괄 조정'이 안 붙고 아무 말도 없었다 —
// 대부분이 같은 폭이면 그 폭과 다른 줄(옛값→새값)을 밝혀, 기자가 다른 트림 한 줄을 바로 본다. 짝은 낮은 값부터(트림 대응은 원문 확인)
export function mostlyUniformPriceNote(e) {
  const nums = (list) => (list ?? []).map((x) => Number(((/\$\s?([\d,]+)/.exec(String(x)) ?? [])[1] ?? '').replace(/,/g, ''))).filter((v) => v > 0).sort((a, b) => a - b);
  const a = nums(e?.added?.price);
  const r = nums(e?.removed?.price);
  if (a.length < 3 || a.length !== r.length) return '';
  const d = a.map((v, i) => v - r[i]);
  const count = new Map();
  for (const x of d) count.set(x, (count.get(x) ?? 0) + 1);
  const [mode, n] = [...count].sort((x, y) => y[1] - x[1])[0];
  const odd = d.map((x, i) => i).filter((i) => d[i] !== mode);
  if (!mode || !odd.length || n * 2 <= a.length || odd.length > 2) return '';
  const money = (v) => `${v > 0 ? '+' : '−'}$${Math.abs(v).toLocaleString('en-US')}`;
  const usd = (v) => `$${v.toLocaleString('en-US')}`;
  const rest = odd.map((i) => `${money(d[i])}(${usd(r[i])}→${usd(a[i])})`).join(', ');
  return ` · 가격 줄 ${a.length}개 중 ${n}개 ${money(mode)}, 나머지 ${odd.length}개 ${rest} — 대부분 같은 폭, 다른 줄은 트림별 변경일 수 있음(낮은 값부터 짝지음 — 트림 대응은 원문·회사 확인)`;
}

// 12-07: 현대차 미국 차종 목록·아이오닉5·팰리세이드·싼타페 페이지 가격 줄이 12-04에 모두 +$100씩 바뀌었다 — 페이지 안 가격 줄이 둘 이상이고
// 빠진 줄·새 줄이 같은 수이며 낮은 값부터 짝지은 차이가 모두 같으면 '일괄 조정'으로 밝힌다(차종별 인상과 구분 — 공통 요금·표기 기준 변경일 수도)
export function uniformPriceNote(e) {
  const nums = (list) => (list ?? []).map((x) => Number(((/\$\s?([\d,]+)/.exec(String(x)) ?? [])[1] ?? '').replace(/,/g, ''))).filter((v) => v > 0).sort((a, b) => a - b);
  const a = nums(e?.added?.price);
  const r = nums(e?.removed?.price);
  const money = (v) => `${v > 0 ? '+' : '−'}$${Math.abs(v).toLocaleString('en-US')}`;
  if (a.length >= 2 && a.length === r.length) {
    const d = a.map((v, i) => v - r[i]);
    if (d[0] && d.every((x) => x === d[0])) return ` · 가격 줄 ${a.length}개 모두 ${money(d[0])} — 일괄 조정(트림별 인상과 다름 — 공통 요금·표기 기준 변경일 수도, 회사 확인)`;
  }
  return byModelShift(e, money);
}
// 12-12: 차종 목록 페이지(현대차 미국 vehicles 12-04)는 모든 차종 시작가가 +$100인데 노트가 없었다 — 한 차종의 새 가격이 다른 차종의 옛 가격과
// 같으면(싼타페 $35,300 → 다른 줄이 새로 $35,300) 그 값은 빠진 줄·새 줄 어디에도 안 남아 줄 수가 어긋난다. 가격 줄에 붙은 '근처 차명'이 빠진 줄·새 줄에
// 한 번씩만 있는 차종끼리 짝지어, 셋 이상이 모두 같은 폭이면 그렇게 밝힌다(짝 못 지은 줄은 센다)
function byModelShift(e, money) {
  const models = e?.priceModels ?? {};
  const named = (list) => {
    const out = new Map(), seen = new Map();
    for (const x of list ?? []) {
      const name = models[String(x).toLowerCase()];
      const v = Number(((/\$\s?([\d,]+)/.exec(String(x)) ?? [])[1] ?? '').replace(/,/g, ''));
      if (!name || !(v > 0)) continue;
      seen.set(name, (seen.get(name) ?? 0) + 1);
      out.set(name, v);
    }
    for (const [n, c] of seen) if (c > 1) out.delete(n);   // 한 차종에 가격 줄이 여럿이면 짝을 모른다
    return out;
  };
  const a = named(e?.added?.price), r = named(e?.removed?.price);
  const pairs = [...a.keys()].filter((n) => r.has(n));
  if (pairs.length < 3) return '';
  const d = pairs.map((n) => a.get(n) - r.get(n));
  if (!d[0] || d.some((x) => x !== d[0])) return '';
  const left = (e?.added?.price ?? []).length + (e?.removed?.price ?? []).length - 2 * pairs.length;
  return ` · 같은 차명끼리 짝지은 시작가 ${pairs.length}개 모두 ${money(d[0])}${left > 0 ? `(짝 못 지은 가격 줄 ${left}개)` : ''} — 일괄 조정으로 보임(공통 요금·표기 기준 변경일 수도, 회사 확인)`;
}

const CIT_PIPE_RX = /\b(?:pipes?|tubes?|tubular|octg)\b/i;   // digest.mjs CIT_PIPE와 같은 규칙
// 12-07: 국제무역법원 접수는 다툰 판정을 소장에서 확인해야 한다 — 제소(summons)는 판정 관보 게재 30일 안(19 U.S.C. 1516a(a)(2)).
// 접수일 앞 31일 안에 게재된 상무부(ITA) 최종 판정 가운데 같은 출입처가 본문에 나온 것을 '후보(가설)'로 붙인다. 사건 이름에 강관 회사
// 표기가 있으면 강관 판정만(12-03 Hyundai Steel Pipe 접수 ↔ 11-05 Circular Welded Non-Alloy Steel Pipe 연례재심 최종). 법원 판결에 따른
// 수정 고시(Court Decision Not in Harmony)는 뺀다.
export function citSuspects(c, fr, max = 3) {
  if (c?.courtId !== 'cit' || !c?.dateFiled) return [];
  const filed = Date.parse(`${c.dateFiled}T00:00:00Z`);
  const beat = new Set(c.beat ?? []);
  const pipe = CIT_PIPE_RX.test(c.caseName ?? '');
  return (fr ?? []).filter((x) => !/International Trade Commission/i.test(x.agency ?? '') && /\bFinal\b/i.test(x.title ?? '')
      && !/Court Decision|Not in Harmony/i.test(x.title ?? '') && (x.named ?? []).some((n) => beat.has(n.company))
      && (!pipe || CIT_PIPE_RX.test(x.title ?? '')))
    .map((x) => ({ date: x.date, title: x.title, url: x.url, days: Math.round((filed - Date.parse(`${x.date}T00:00:00Z`)) / 86400000),
      ...(/;\s*Correction\b|\bCorrection\s*$/i.test(x.title ?? '') ? { correction: true } : {}) }))
    .filter((x) => x.days >= 0 && x.days <= 31)
    // 12-07 운영: 11-16 OCTG 연례재심 최종 '정정' 고시가 맨 앞에 왔다 — 정정은 새 판정이 아니라 제소 기한은 원 판정 게재일 기준. 뒤로 보내고 밝힌다
    .sort((a, b) => Number(Boolean(a.correction)) - Number(Boolean(b.correction)) || a.days - b.days).slice(0, max);
}
// 12-07: 같은 출입처가 앞서 낸 국제무역법원 사건(저장 120일 안) — 새 접수가 다른 판정을 다투는 별건인지, 같은 판정의 추가 소송인지 가리는 실마리.
// 운영: 12-03 「Hyundai Steel Pipe Co., Ltd. v. United States」(1:26-cv-05634) 보도 대조에 11-24 경쟁지 「현대제철·현대스틸파이프, 美 반덤핑
// 세율 불복 소송 제기」가 걸렸는데, 같은 원고가 10-23에 낸 1:26-cv-04742(유정관 소송 무렵)가 따로 있었다 — 앞선 접수를 밝혀야 기존 기사가
// 어느 사건을 다뤘는지 가린다. 120일보다 오래된 사건은 저장에 없다(없음 ≠ 앞선 소송 없음).
const citPlaintiff = (name) => String(name ?? '').split(/\s+v\.?\s+/i)[0].toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
export function citPriorCases(c, cases, max = 3) {
  if (c?.courtId !== 'cit' || !c?.dateFiled) return [];
  const beat = new Set(c.beat ?? []);
  const own = citPlaintiff(c.caseName);
  return (cases ?? []).filter((o) => o && o !== c && (o.id == null || o.id !== c.id) && o.courtId === 'cit' && o.dateFiled && o.dateFiled < c.dateFiled
      && o.docketNumber !== c.docketNumber && (o.beat ?? []).some((b) => beat.has(b)))
    .sort((a, b) => String(b.dateFiled).localeCompare(String(a.dateFiled)))
    .slice(0, max)
    .map((o) => ({ date: o.dateFiled, docket: o.docketNumber, caseName: o.caseName, same: Boolean(own) && citPlaintiff(o.caseName) === own, url: o.url }));
}
export const citPriorText = (list) => (list.length
  ? `같은 출입처의 앞선 국제무역법원 접수(저장 120일 안): ${list.map((x) => `${String(x.date).slice(5)} ${x.docket ?? '?'} 「${clipText(x.caseName ?? '', 80)}」${x.same ? '(같은 원고)' : ''}`).join(' · ')} — 다른 판정을 다투는 별건인지 소장으로 가린다(기존 기사가 앞선 사건을 다뤘을 수 있음)`
  : '');
// 레이더 항목 글(단독 데스크는 글을 420자에서 자른다)용 짧은 꼴 — 다툰 판정 후보(긴 관보 제목) 앞에 둔다(12-07 운영: 데스크 화면에서 잘려 안 보였다)
export const citPriorShort = (list) => (list.length
  ? `앞선 국제무역법원 접수(같은 출입처, 저장 120일 안): ${list.map((x) => `${String(x.date).slice(5)} ${x.docket ?? '?'}${x.same ? '(같은 원고)' : ''}`).join(' · ')} — 기존 기사가 앞선 사건을 다뤘을 수 있음`
  : '');
export const citSuspectText = (list) => (list.length
  ? `다툰 판정 후보(가설 — 소장 확인 전, 제소 기한은 관보 게재 30일): ${list.map((x) => `${String(x.date).slice(5)} 게재 「${clipText(x.title, 140)}」(접수 ${x.days}일 앞${x.correction ? ' · 정정 고시 — 기한은 원 판정 게재일 기준' : ''})`).join(' · ')}`
  : '');

// 12-18 진행 중인 주요 소송 추적(tracked_cases.py): 사건마다 최근 기록(합의·승인·판결·대법원 회의 배정) — 설정은 data/tracked_cases.json
export function trackedSection(doc, q, onlyNew) {
  const cases = (doc?.tracked?.cases ?? []).filter((c) => matches(q, c.label, (c.beat ?? []).join(' '), ...(c.entries ?? []).map((e) => e.text)));
  if (!cases.length) return [];
  const out = [`\n[주요 사건 추적 · 진행 중인 사건의 새 기록] ${cases.length}건 — 새 사건 찾기와 별도(합의·승인·판결·대법원 회의 배정 A)`];
  for (const c of cases) {
    const rows = (c.entries ?? []).filter((e) => !onlyNew || (e.isNew && !e.baseline));
    out.push(`- ${c.label} · ${(c.beat ?? []).join('·')} · ${c.status === 'ok' ? `확인 ${String(c.checkedAt ?? '').slice(0, 16)}` : `미확인(0건 아님): ${c.error ?? c.status}${c.checkedAt ? ` — 마지막 정상 ${String(c.checkedAt).slice(0, 16)}` : ''}`}`
      + `${c.conference ? ` · 대법원 회의 ${c.conference}` : ''}`);
    if (c.why) out.push(`   왜 보나: ${c.why}`);
    for (const e of rows.slice(0, 6)) out.push(`   ${e.isNew && !e.baseline ? '[신규] ' : ''}${e.date}${e.number ? ` · 기록 ${e.number}번` : ''} · ${e.tier} · 「${cut(e.text, 200)}」`);
    if (!rows.length) out.push('   새 기록 없음');
    out.push(`   원문: ${c.url}`);
  }
  return out;
}

// 12-20: 기본 조회(limit 20)가 2만 자를 넘어 OSHA 표 중간에서 잘리고 주 환경청 허가·다음: 줄이 빠졌다 — 넘으면 구역마다 줄여 다시 싣는다
export async function usLitigation(ctx, args) {
  const hasLimit = args.limit !== undefined && args.limit !== null && args.limit !== '';
  let r = await usLitigationBody(ctx, args);
  for (const lim of hasLimit ? [] : [10, 5, 3, 2, 1]) {
    if (r.text.length <= MAX_TEXT - 500) break;
    r = await usLitigationBody(ctx, { ...args, limit: lim }, lim);
  }
  return textResult(r.text, r.partial);
}

async function usLitigationBody(ctx, args, squeezed = 0) {
  const note = squeezed ? [`〔응답 예산(2만 자)을 넘어 구역마다 ${squeezed}건씩만 실음 — 한 구역 전부는 limit=을 주거나 company로 좁혀 보기〕`] : [];
  const doc = await readFeed(ctx, 'us-litigation');
  const q = String(args.company ?? '').trim();
  const onlyNew = args.only_new === true || args.only_new === 'true';
  const routine = args.include_routine === true || args.include_routine === 'true';
  const limit = clampInt(args.limit, 1, 60, 20);
  // 소송 결과가 없거나 깨져도 OSHA 구역은 따로 보여 준다(다른 저장소)
  if (!doc || doc.broken) {
    const head = doc ? '저장된 소송 결과 형식 오류 — 미확인.' : missing('미국 소송·ITC', '평일 07:50').content[0].text;
    return { text: [head, ...note, ...await feedSection(ctx, 'us-osha', 'us-osha.yml', (d) => oshaSection(d, q, limit, onlyNew, routine, ctx)), ...await feedSection(ctx, 'us-state-env', 'us-state-env.yml', (d) => stateEnvSection(d, q, limit, onlyNew, ctx))].join('\n'), partial: true };
  }
  const checks = doc.checks ?? [];
  const failed = checks.filter((c) => c.status !== 'ok');
  const base = (doc.cases ?? []).filter((x) => (!onlyNew || x.isNew) && matches(q, (x.beat ?? []).join(' '), x.caseName, x.category, x.court));
  const rows = base.filter((x) => routine || x.priority < 3);
  // 12-12: 미 EPA·지방의회(#1762)처럼 저장된 결과 뒤 실행 실패를 머리에 — 실패는 radar_today 맨 위에만 있었다
  const runNote = await runFailNote(ctx, 'us-litigation.yml', doc.generatedAt);
  const out = [`미국 소송·ITC 337조 · 최근 ${doc.windowDays}일 수집(보관 120일) · 출입처 당사자 사건 ${rows.length}건 · 확인 ${String(doc.generatedAt).slice(0, 16)}${ageNote(ctx, doc.generatedAt)}`,
    ...(runNote ? [runNote] : []),
    `질의 ${checks.length - failed.length}/${checks.length} 정상${failed.length ? ` · 미확인(0건 아님): ${failed.slice(0, 6).map((c) => `${c.source}(${c.error})`).join(', ')}` : ''}`,
    ...(doc.rules ?? []).map((r) => `규칙: ${r}`), ...note];
  const ops = (doc.opinions ?? []).filter((x) => (!onlyNew || x.isNew) && matches(q, (x.beat ?? []).join(' '), x.caseName, x.holding));
  out.push(`\n[판결 · 국제무역법원·연방순회항소법원, 출입처가 당사자로 적힌 것 최근 21일 조회·120일 보관] ${ops.length}건`);
  for (const x of ops.slice(0, limit)) {
    out.push(`- ${x.isNew ? '[신규] ' : ''}${x.dateFiled} · ${x.courtId === 'cit' ? '국제무역법원' : '연방순회항소법원'} · ${(x.beat ?? []).join('·')}(${x.role})`);
    out.push(`   잡힌 사실: 「${x.caseName}」 사건 ${x.docketNumber ?? '?'}${x.slipOp ? ` · Slip Op. ${x.slipOp}` : ''} 판결 등록`);
    out.push(x.holding ? `   요지(판결문 원문): "${x.holding}"${x.holdingKo ? ` → 낱말 풀이: ${x.holdingKo}` : ''}` : `   요지: 미추출${x.holdingError ? `(${x.holdingError})` : ''} — 판결문에서 확인`);
    if (x.reading) out.push(`   읽기(가설): ${x.reading}`);
    out.push(`   원문: ${x.url}${x.pdf ? ` · PDF ${x.pdf}` : ''}`);
  }
  if (ops.length > limit) out.push(`… 남은 ${ops.length - limit}건(limit을 늘리거나 company로 좁히기)`);
  if (!ops.length) out.push(doc.opinions ? '최근 판결 없음(판결 질의 실패면 미확인).' : '판결 감시 결과 없음 — 다음 수집(평일 07:50) 이후.');
  out.push(`\n[사건 접수 · 출입처 당사자] ${rows.length}건`);
  // 12-07: 국제무역법원 접수에는 다툰 판정 후보(접수 앞 31일 안 상무부 최종 판정 관보, 같은 출입처) — 가설
  const fr = rows.some((x) => x.courtId === 'cit') ? ((await readFeed(ctx, 'trade-remedy'))?.federalRegister ?? []) : [];
  for (const x of rows.slice(0, limit)) {
    out.push(`\n${x.isNew ? '[신규] ' : ''}${x.dateFiled} · ${x.category} · ${(x.beat ?? []).join('·')}(${x.role})`);
    if (x.summary) out.push(`   한 줄: ${x.summary}`);
    out.push(`   잡힌 사실: ${x.court ?? x.courtId} ${x.docketNumber ?? ''} 「${x.caseName}」 접수${x.dateTerminated ? ` · 종결 ${x.dateTerminated}` : ''}${x.appealFrom ? ` · 원심 ${x.appealFrom}` : ''}${x.caseType ? ` · 유형 ${x.caseType}` : ''}`);
    // 12-12: 항소 사건 당사자 칸 'In re:  LS ELECTRIC CO., LTD.' — 머리말·겹친 칸은 떼고 같은 이름은 한 번(역할 칸이 이미 '(In re)')
    const parties = [...new Set((x.matchedParties ?? []).map((p) => String(p).replace(/^\s*In\s+re\s*:\s*/i, '').replace(/\s+/g, ' ').trim()).filter(Boolean))];
    out.push(`   당사자 중 출입처: ${parties.join(', ')}${x.suitNature ? ` · 사건 유형 ${x.suitNature}` : ''}${x.cause ? ` · 근거 ${x.cause}` : ''}`);
    const sus = citSuspects(x, fr);
    if (sus.length) out.push(`   ${citSuspectText(sus)}${sus[0].url ? ` · 관보 ${sus[0].url}` : ''}`);
    const prior = citPriorText(citPriorCases(x, doc.cases));
    if (prior) out.push(`   ${prior}`);
    // 12-07 파산 사건: 출입처 이름이 나온 문서 대목(원문 그대로)
    for (const d of (x.bkDocs ?? []).slice(0, 2)) out.push(`   문서 ${bkDocLabel(d)}${(d.quotes ?? [])[0] ? ` — 대목(원문) "${d.quotes[0].text}"` : ''}`);
    out.push(`   원문: ${x.url}`);
    out.push(/파산/.test(x.category ?? '') ? '   검증 상태: 법원 사건 목록(자동). 채무 금액·거래 관계는 문서 원문(PDF)과 회사 확인 필요'
      : '   검증 상태: 법원 사건 목록(자동). 청구 내용·금액은 소장 원문 확인, 회사 입장 확인 필요');
  }
  if (rows.length > limit) out.push(`… 남은 ${rows.length - limit}건`);
  if (!rows.length) out.push('\n조건에 맞는 사건 없음(미확인 질의는 0건 아님, CourtListener 미수록 사건 가능).');
  if (!routine && base.length > rows.length) out.push(`(일상 사건 ${base.length - rows.length}건 숨김 — 소비자·제조물책임, 개인 고용, 위조품 단속, 딜러 파산: include_routine=true)`);
  out.push(...trackedSection(doc, q, onlyNew));
  out.push(...bankruptcySection(doc, q, limit, onlyNew, routine));
  out.push(...investeeBankruptcySection(doc, q, limit, onlyNew));
  const itc = (doc.itc ?? []).filter((x) => (!onlyNew || x.isNew) && matches(q, x.title, (x.named ?? []).map((n) => n.company).join(' ')));
  out.push(`\n[ITC 337조 · 출입처 이름이 나온 고시] ${itc.length}건`);
  for (const x of itc.slice(0, limit)) {
    out.push(`- ${x.isNew ? '[신규] ' : ''}${x.date} · ${x.stage} · ${x.title}`);
    for (const n of (x.named ?? []).slice(0, 5)) out.push(`   본문의 ${n.company}(${n.mentions}곳): ${n.lines.map((l) => `"${l}"`).join(' / ')}`);
    out.push(`   원문: ${x.url}`);
  }
  out.push(...await feedSection(ctx, 'us-osha', 'us-osha.yml', (d) => oshaSection(d, q, limit, onlyNew, routine, ctx)));
  out.push(...await feedSection(ctx, 'us-state-env', 'us-state-env.yml', (d) => stateEnvSection(d, q, limit, onlyNew, ctx)));
  out.push('\n다음: 판결은 PDF(원문)에서 결론·세율·당사자 주장 확인 → news_check로 보도 대조. 사건은 소장(Complaint) 열람 → 청구 원인·금액·상대방 확인 → 회사 확인. ITC 고시는 source_document(federalregister.gov)로 연다. OSHA는 원문(osha.gov 점검 상세)에서 위반 기준·벌금·이의 제기 여부 확인 → 현지 보도·회사 확인.');
  return { text: out.join('\n'), partial: false };
}

// 12-07 미국 파산 사건 문서 속 출입처(us_litigation_watch.py bankruptcy): 당사자가 아닌 회사 채무자 파산 사건에서 문서 검색 대목에
// 출입처 미국 법인 이름이 나온 것 — 대형 무담보 채권자 명단·신청서 A, 채권자·재산 목록·계약·매각·채권 신고 B, 그 밖 C(include_routine).
export const bkDocLabel = (d) => `${d.entry != null ? `#${d.entry} ` : ''}「${clipText(d.desc ?? '?', 90)}」${d.date ? `(${d.date})` : ''} · ${d.kind ?? '문서'}`;
export function bankruptcySection(doc, q = '', limit = 20, onlyNew = false, routine = false) {
  if (!doc?.bankruptcy) return ['\n[미국 파산 사건 · 출입처 이름이 나온 문서(당사자 아님)] 아직 수집 전 — 다음 수집(평일 07:50) 이후'];
  const all = doc.bankruptcy.filter((x) => (!onlyNew || x.isNew) && matches(q, (x.beat ?? []).join(' '), x.debtor, x.kind, x.court));
  const rows = all.filter((x) => routine || x.tier !== 'C');
  const drop = Object.entries(doc.bankruptcyDropped ?? {}).map(([k, v]) => `${k} ${v}`).join('·');
  const out = [`\n[미국 파산 사건 · 출입처 이름이 나온 문서(채권자 명단·계약 목록 등 — 당사자 아님)] ${rows.length}건${drop ? ` · 같은 질의의 파산 법원 결과 중 뺀 것: ${drop}(개인 파산·소송·이름 대목 없음)` : ''}`];
  for (const x of rows.slice(0, limit)) {
    out.push(`- ${x.isNew ? '[신규] ' : ''}${x.tier} · ${x.dateFiled ?? '?'} 접수${x.chapter ? ` · ${x.chapter}장` : ''} · ${(x.beat ?? []).join('·')} — 채무자 「${x.debtor}」`);
    out.push(`   잡힌 사실: ${x.court ?? x.courtId} ${x.docketNumber ?? ''} 파산 사건 문서에 ${(x.beat ?? []).join('·')} 미국 법인 이름${x.moreDocs ? ' · 이름 나온 문서 더 있음' : ''}`);
    for (const d of (x.docs ?? []).slice(0, 3)) {
      out.push(`   문서 ${bkDocLabel(d)}`);
      for (const y of (d.quotes ?? []).slice(0, 2)) out.push(`      대목(원문): "${y.text}"`);
      if (d.url) out.push(`      문서: ${d.url}`);
    }
    out.push(`   원문(사건): ${x.url}`);
    out.push('   검증 상태: CourtListener에 올라온 문서의 검색 대목(자동). 채권 금액·분쟁 여부·회수 전망은 문서 원문(PDF), 거래 관계·영향은 회사 확인');
  }
  if (rows.length > limit) out.push(`… 남은 ${rows.length - limit}건`);
  if (!rows.length) out.push('조건에 맞는 문서 없음(CourtListener에 안 올라온 문서는 못 봄 — 0건은 채권 없음이 아님).');
  if (!routine && all.length > rows.length) out.push(`(참고(C) ${all.length - rows.length}건 숨김 — 송달 요청·기타 문서: include_routine=true)`);
  return out;
}

// 12-07 출자 법인 미국 파산(us_litigation_watch.py investeeBankruptcy): 출입처 정기보고서 '타법인 출자 현황'의 출자 법인 본이름 =
// 파산 법원 채무자 본이름(CourtListener 사건명, 본이름 묶음을 실행마다 차례로). 같은 법인인지는 신청서로 확인 전 — A.
export function investeeBankruptcySection(doc, q = '', limit = 20, onlyNew = false) {
  if (!doc?.investeeBankruptcy) return ['\n[출자 법인 미국 파산 신청] 아직 수집 전 — 다음 수집(평일 07:50) 이후'];
  const chk = (doc.checks ?? []).find((c) => String(c.source ?? '').startsWith('출자 법인 미국 파산'));
  const rows = doc.investeeBankruptcy.filter((x) => (!onlyNew || x.isNew) && matches(q, x.investee, x.debtor, (x.holders ?? []).map((h) => `${h.company} ${h.raw ?? ''}`).join(' ')));
  const head = !chk ? '' : ['ok', 'partial'].includes(chk.status)
    ? ` · 본이름 ${chk.names}개를 ${chk.chunks}묶음으로 차례로 — 이번 ${chk.queried}묶음(접수 ${chk.since} 이후)${chk.error ? ` · 일부 실패(${chk.error})` : ''}`
    : ` · 미확인(${chk.error ?? chk.status})`;
  const out = [`\n[출자 법인 미국 파산 신청 · 출입처 정기보고서 출자 법인과 채무자 본이름 일치] ${rows.length}건${head}`];
  for (const x of rows.slice(0, limit)) {
    out.push(`- ${x.isNew ? '[신규] ' : x.baseline ? '[기준선] ' : ''}${x.dateFiled ?? '?'} 접수${x.chapter ? ` · ${x.chapter}장` : ''} · 채무자 「${x.debtor}」 · ${x.court ?? x.courtId} ${x.docketNumber ?? ''}`.trimEnd());
    for (const h of (x.holders ?? []).slice(0, 3)) {
      out.push(`   출자: ${h.company}${h.report ? `(${h.report})` : ''} — ${h.raw ?? x.investee}${h.stake ? ` · 지분 ${h.stake}%` : ''}${h.book ? ` · 장부가 ${h.book}(보고서 표 단위)` : ''}${h.purpose ? ` · ${h.purpose}` : ''}${h.since ? ` · 최초 취득 ${h.since}` : ''}`);
    }
    out.push(`   원문(사건): ${x.url}`);
    out.push('   검증 상태: 본이름 일치(자동) — 같은 법인인지는 신청서의 주소·대표자로, 지분 손상·회수 영향은 회사 확인');
  }
  if (rows.length > limit) out.push(`… 남은 ${rows.length - limit}건`);
  if (!rows.length) out.push(chk && !['ok', 'partial'].includes(chk.status) ? '조회 실패·미설정 — 0건 아님(미확인).'
    : '조건에 맞는 신청 없음(CourtListener에 안 올라온 사건·이름을 바꾼 법인은 못 봄 — 0건은 파산 없음이 아님).');
  return out;
}

// 위반 통지가 없는 점검의 설명. 12-12 운영: 종결된 점검(한화큐셀 달튼 08-04 종결·크레이튼 04-10 종결)에도 '아직 미발부일 수 있음 — 개시 뒤 최대 6개월'이
// 붙어 통지가 곧 나올 것처럼 읽혔다. 종결이면 통지 없이 닫힌 것, 진행 중인데 개시 뒤 6개월(통지 기한)이 지났으면 그렇다고 적는다.
function noCitationNote(x, asOf) {
  if (x.closed) return `(종결 ${x.closed} — 통지 없이 닫힌 점검, 원문에서 확인)`;
  const opened = Date.parse(x.opened);
  const now = Date.parse(asOf ?? '') || Date.now();
  if (Number.isFinite(opened)) {
    const limit = new Date(opened);
    limit.setUTCMonth(limit.getUTCMonth() + 6);
    if (now > limit.getTime()) return `(진행 중 · 개시 뒤 6개월(통지 기한 ${limit.toISOString().slice(0, 10)})이 지났는데 통지 기록 없음 — 원문에서 확인)`;
  }
  return '(아직 미발부일 수 있음 — 개시 뒤 최대 6개월)';
}

// 미국 OSHA 점검·위반(us_osha_watch.py): 출입처 미국 법인·공장. 사망·중대사고·사고·민원 점검과 위반 통지가 먼저, 정기·후속 점검은 include_routine.
export function oshaSection(doc, q = '', limit = 20, onlyNew = false, routine = false, ctx = null) {
  if (!doc) return ['\n[미국 OSHA 점검·위반] 아직 수집 전 — 미확인'];
  if (doc.broken) return ['\n[미국 OSHA 점검·위반] 저장 결과 형식 오류 — 미확인'];
  const c = (doc.checks ?? [])[0] ?? {};
  // 출입처 공장 주소의 하도급·협력사 점검(atSite)은 사망·중대사고·사고·사망 사고 요약만 보인다
  const weight = (x) => (['M', 'A'].includes(x.type) || (x.accidents ?? []).some((a) => a.fatality) ? 0 : x.atSite ? 3
    : (x.violations ?? []).some((v) => ['W', 'R'].includes(v.type)) || (x.penaltyInitial ?? 0) >= 100000 ? 1
      : ['B', 'C'].includes(x.type) || (x.violations ?? []).length ? 2 : 3);
  const all = (doc.inspections ?? []).filter((x) => (!onlyNew || x.isNew) && matches(q, x.company, x.estab, x.city, x.state));
  const shown = all.filter((x) => routine || weight(x) < 3).sort((a, b) => weight(a) - weight(b) || String(b.opened).localeCompare(String(a.opened)));
  // 같은 사업장·같은 날·같은 종류 점검이 업종 코드(NAICS)만 달리 여러 건이면 한 줄로(11-22 운영: DOOSAN TURBOMACHINERY SERVICES 08-11 민원 점검 2건)
  const twins = new Map();
  for (const x of shown) {
    const k = `${x.estab}|${x.city}|${x.opened}|${x.type}`;
    if (!twins.has(k)) twins.set(k, []);
    twins.get(k).push(x);
  }
  const rows = shown.filter((x) => twins.get(`${x.estab}|${x.city}|${x.opened}|${x.type}`)[0] === x);
  const out = [`\n[미국 OSHA 점검·위반 · 출입처 미국 법인·공장 · 개시 ${String(doc.since ?? '').slice(0, 10)} 이후 · 확인 ${String(doc.generatedAt).slice(0, 16)}${ctx ? ageNote(ctx, doc.generatedAt, 60, true) : ''}] `
    + `${rows.length}건${shown.length > rows.length ? `(점검 번호 ${shown.length}개)` : ''}${routine ? '' : ` · 정기·후속·모니터링 점검과 공장 주소 하도급의 일반 점검 ${all.length - shown.length}건 숨김(include_routine=true)`} · 원천 ${c.status ?? '?'}${c.error ? `(${c.error})` : ''}`
    + ` · 지켜보는 공장 주소 ${Object.keys(doc.sites ?? {}).length}곳`];
  for (const x0 of rows.slice(0, limit)) {
    const tw = twins.get(`${x0.estab}|${x0.city}|${x0.opened}|${x0.type}`);
    // 쌍둥이 점검은 위반·사고를 합쳐 보인다(어느 점검 번호에서 나왔든 같은 사업장·같은 날 일)
    const x = tw.length > 1 ? { ...x0, violations: tw.flatMap((y) => y.violations ?? []), accidents: tw.flatMap((y) => y.accidents ?? []),
      penaltyInitial: tw.reduce((n, y) => n + (y.penaltyInitial ?? 0), 0), penaltyCurrent: tw.reduce((n, y) => n + (y.penaltyCurrent ?? 0), 0),
      isNew: tw.some((y) => y.isNew), closed: tw.every((y) => y.closed) ? x0.closed : null,
      naics: [...new Set(tw.map((y) => y.naics).filter(Boolean))].join('·'), url: tw.map((y) => y.url).join(' · ') } : x0;
    const v = x.violations ?? [];
    const kinds = [...new Set(v.map((y) => y.typeName))].join('·');
    out.push(`- ${x.isNew ? '[신규] ' : ''}개시 ${x.opened} · ${x.company}${x.atSite ? '(공장 주소 하도급)' : ''} · ${x.typeName}(${x.type}) 점검${tw.length > 1 ? ` ${tw.length}건(같은 날 같은 사업장 — 업종 코드만 다름)` : ''}${x.closed ? ` · 종결 ${x.closed}` : ' · 진행 중'}${x.stale ? ' · ⚠ 이번 조회 실패, 직전 값' : ''}${x.notReturned ? ' · ⚠ 이번 조회에 안 나옴' : ''}`);
    out.push(x.atSite ? `   사업장: ${x.estab} — 출입처(${x.company}) 공장 주소 ${x.address ?? '?'} (${x.city ?? '?'}, ${x.state ?? '?'})의 하도급·협력사 점검(그 회사 점검, 출입처 책임 아님)${x.naics ? ` · NAICS ${x.naics}` : ''}`
      : `   사업장: ${x.estab} (${x.city ?? '?'}, ${x.state ?? '?'})${x.employees ? ` · 종업원 ${x.employees}명` : ''}${x.naics ? ` · NAICS ${x.naics}` : ''}`);
    out.push(v.length ? `   위반 통지 ${v.length}건(${kinds}) · 최초 벌금 합 $${(x.penaltyInitial ?? 0).toLocaleString('en-US')}${x.penaltyCurrent !== x.penaltyInitial ? ` → 현재 $${(x.penaltyCurrent ?? 0).toLocaleString('en-US')}` : ''} · 통지 ${[...new Set(v.map((y) => y.issued))].join(', ')}`
      : `   위반 통지 없음${noCitationNote(x, doc.generatedAt)}`);
    for (const a of (x.accidents ?? []).slice(0, 2)) out.push(`   사고 요약 ${a.date || '?'}${a.fatality ? ' · 사망' : ''}: ${String(a.desc ?? '').slice(0, 160)}${a.abstract ? ` — "${a.abstract.slice(0, 240)}"` : ''}`);
    out.push(`   원문: ${x.url}`);
  }
  if (rows.length > limit) out.push(`… 남은 ${rows.length - limit}건`);
  if (!rows.length) out.push('조건에 맞는 점검 없음(첫 실행은 기준선, 조회 실패면 미확인).');
  // 검색 낱말이 다른 낱말 속에 든 이름(ARMANDO ← MANDO, CAHOKIA ← KIA)은 빠진 출입처 점검에 쓸모가 없어 뒤로 접는다(11-22 화면: 12줄 중 9줄이 ARMANDO…)
  const OSHA_WORD = /\b(?:HYUNDAI|KIA|MOBIS|WIA|MANDO|KLEMOVE|HANKOOK|NEXEN|KUMHO|POSCO|SEAH|DONGKUK|KOREA ZINC|LS|GREENLINK|SUPERIOR ESSEX|TAIHAN|DOOSAN|HANWHA|Q ?CELLS|MISSION SOLAR|OCI|HYOSUNG|LG CHEM|LOTTE|HMGMA|HL-?GA)\b/i;
  const dropped = doc.dropped ?? [];
  const named = dropped.filter(([n]) => OSHA_WORD.test(String(n)));
  if (dropped.length) out.push(`(이름 검색에 걸렸지만 출입처 규칙 밖이라 뺀 사업장 ${dropped.length}곳 — 딜러·이름 겹침 등. 빠진 출입처가 있는지 확인: ${named.slice(0, routine ? 60 : 12).map(([n, k]) => `${n}(${k})`).join(', ') || '없음'}${!routine && named.length > 12 ? ' …' : ''}${dropped.length > named.length ? ` · 검색 낱말이 다른 낱말 속에 든 이름 ${dropped.length - named.length}곳 접음(ARMANDO 등)` : ''})`);
  out.push('   검증 상태: OSHA 노동부 API(자동). 점검≠위반 확정, 벌금은 최초 부과액(이의 제기·합의로 바뀜). 하도급 점검은 출입처 점검과 같은 주소로 열린 것만 — 주소 표기가 다르면 빠진다. 사망자·경위는 원문·현지 보도로');
  return out;
}

// 미국 주 환경청 허가·공고(us_state_env_watch.py): 조지아 EPD 주간 공고 PDF·앨라배마 ADEM·루이지애나 LDEQ에서 출입처 미국 공장 이름이 나온 것.
export function stateEnvSection(doc, q = '', limit = 20, onlyNew = false, ctx = null) {
  if (!doc) return ['\n[미국 주 환경 허가·공고] 아직 수집 전 — 미확인'];
  if (doc.broken) return ['\n[미국 주 환경 허가·공고] 저장 결과 형식 오류 — 미확인'];
  const checks = (doc.checks ?? []).map((c) => `${c.source} ${c.status}${c.error ? `(${c.error})` : ''}`).join(' · ');
  const newIds = freshEventIds(doc);
  const rows = (doc.notices ?? []).filter((x) => (!onlyNew || newIds.has(x.id)) && matches(q, x.company, x.facility, x.state, x.noticeType, x.reason));
  const out = [`\n[미국 주 환경 허가·공고 · 출입처 미국 공장 · 확인 ${String(doc.generatedAt).slice(0, 16)}${ctx ? ageNote(ctx, doc.generatedAt, 60, true) : ''}] ${rows.length}건 · 원천 ${checks}`];
  // 12-06: 막힌 원천(브라이언 카운티 — GitHub 실행기 403)은 원천 상태에 안 넣고 목록 첫 화면 응답만 남긴다
  const probe = doc.probes?.bcboc;
  if (probe && !(doc.checks ?? []).some((c) => String(c.source).startsWith('조지아 브라이언'))) out.push(`   조지아 브라이언 카운티 의회 안건·회의록: 이번 실행 수집 안 함 — 목록 첫 화면 ${probe.result}(GitHub 실행기 접속 차단으로 보고 우회 안 함, 열리는 날 자동 수집) · 미확인`);
  // 12-06: TDEC 화면도 실행기에 따라 403 — 막힌 화면은 원천 상태 경고 대신 여기 한 줄
  if (doc.probes?.tdec) out.push(`   테네시 환경보존부(TDEC) 공고: 이번 실행 수집 안 한 화면 — ${doc.probes.tdec.result}(실행기에 따라 막힘, 우회 안 함, 열리는 날 수집) · 그 화면은 미확인`);
  // 12-06: 그 밖의 막힌 원천(루이지애나 연안관리국·공병대 등)은 저장된 이름(label)으로 한 줄씩
  for (const [k, p] of Object.entries(doc.probes ?? {})) {
    if (k === 'bcboc' || k === 'tdec' || !p?.label) continue;
    // 12-07: 막힘(HTTP 403)과 표 모양을 못 읽은 것을 나눠 적는다(WARN 조지아·버지니아가 '접속 차단'으로 읽혔다)
    out.push(`   ${p.label}: 이번 실행 수집 안 함 — ${p.result}${/^HTTP 403/.test(p.result ?? '') ? '(GitHub 실행기 접속 차단으로 보고 우회 안 함, 열리는 날 자동 수집)' : '(접속은 됨 — 화면 모양을 아직 못 읽음, 고친 뒤 수집)'} · 미확인`);
  }
  // 12-08 EPA ECHO: 출입처 미국 시설 가운데 지금 위반 표시(SNC·대기 고위험 위반·위반 확인 상태)가 있는 곳 — 새 일이 아니어도 배경으로
  const ef = (doc.echoFacilities ?? []).filter((c) => matches(q, c.company, c.facility, c.state, c.city));
  if (ef.length) {
    const bad = (v) => /violation|noncomplian|significant|high priority/i.test(v ?? '') && !/no violation|no significant/i.test(v ?? '');
    const flags = (c) => [c.snc ? '중대 위반(SNC)' : '', bad(c.caa) ? `대기 「${c.caa}」` : '', bad(c.cwa) ? `수질 「${c.cwa}」` : '', bad(c.rcra) ? `폐기물 「${c.rcra}」` : '',
      !bad(c.caa) && !bad(c.cwa) && !bad(c.rcra) && bad(c.status) ? `「${c.status}」` : ''].filter(Boolean);
    const flagged = ef.filter((c) => flags(c).length);
    out.push(`   EPA ECHO 출입처 미국 시설 ${ef.length}곳 · 지금 위반 표시 ${flagged.length}곳 (배경 — ECHO 칸 그대로, 새로 바뀐 것은 아래 [신규] 줄)`);
    // 12-08: 시설마다 한 줄 — 법령별 요약(상세 보고서, 7일마다)과 상세 보고서 주소
    const cap = q ? 20 : 6;
    for (const c of flagged.slice(0, cap)) {
      out.push(`   · ${c.company} ${echoName(c.facility)}(${c.state}${c.city ? ` ${c.city}` : ''}) — ${flags(c).join('·')}`
        + `${c.lastPenalty ? ` · 최근 벌금일 ${c.lastPenalty}${c.penalties ? `(5년 합 $${Number(c.penalties).toLocaleString('en-US')})` : ''}` : ''}`
        + `${c.dfrLine ? ` · 법령별: ${String(c.dfrLine).slice(0, 300)}${c.dfrAt ? `(${String(c.dfrAt).slice(5, 10)} 읽음)` : ''}` : ''}${c.rid ? ` · 상세 https://echo.epa.gov/detailed-facility-report?fid=${c.rid}` : ''}`);
    }
    if (flagged.length > cap) out.push(`   · … 외 ${flagged.length - cap}곳(company로 좁히기)`);
  }
  // 12-12 운영: 2023년 조지아 대기 허가 같은 [기준선] 줄이 위에 서고 항만청 현대제철 [신규] 안건이 그 사이에 끼었다 —
  // 신규 → 그 밖 → 기준선 차례로(같은 무리 안은 저장 순서 그대로)
  const rank = (x) => (newIds.has(x.id) ? 0 : x.baseline ? 2 : 1);
  rows.sort((a, b) => rank(a) - rank(b));
  for (const x of rows.slice(0, limit)) {
    const where = [x.county ? `${x.county} County` : '', x.address ?? ''].filter(Boolean).join(' · ');
    out.push(`- ${newIds.has(x.id) ? '[신규] ' : x.baseline ? '[기준선] ' : ''}${x.state} · ${x.company} · ${x.facility}${where ? `(${where})` : ''} · ${x.noticeType ?? '공고'}`
      + `${x.appNo ? ` · ${x.source === 'lasbc' ? '안건' : '신청'} ${x.appNo}` : ''}${x.week ? ` · 공고 주 ${x.week}` : x.posted && !['echo', 'usasp', 'echocase'].includes(x.source) ? ` · 게시 ${x.posted}` : ''}${x.deadline ? ` · 의견 마감 ${x.deadline}` : ''}`
      + `${x.permit ? ` · 허가 ${x.permit}${x.fid ? `(시설 ${x.fid})` : ''}` : ''}${x.issued ? ` · 발급 ${x.issued}` : ''}${x.agenda ? ` · ${x.agenda}` : ''}${x.meeting ? ` · 회의 ${x.meeting}` : ''}${x.amount ? ` · ${['lasbc', 'posl', 'bcboc', 'ascidb', 'tnmc'].includes(x.source) ? '금액' : x.source === 'tnsfb' ? '보조금' : '금액 칸 첫 값'} ${x.amount}` : ''}`
      + `${x.workers ? ` · 대상 ${x.workers}명` : ''}${x.effective ? ` · 시행 예정 ${x.effective}` : ''}`);
    if (x.operation) out.push(`   작업: ${x.operation}`);
    if (x.title) out.push(`   ${x.source === 'mvn' ? '요약' : x.source === 'lacup' ? '사업' : '문서'}: 「${x.title}」`);
    if (x.parish) out.push(`   위치: ${x.parish}`);
    if (x.reason) out.push(`   ${x.source === 'ga' ? '신청 이유' : ['laci', 'lasbc'].includes(x.source) ? '안건 줄' : ['posl', 'bcboc', 'ascidb', 'vamrc', 'tnmc'].includes(x.source) ? '대목' : x.source === 'tnsfb' ? '사업 줄' : x.source === 'mvn' ? '공사 설명' : x.source === 'lacup' ? '공고 단락' : x.source === 'echo' ? '집행·준수 요약(ECHO 칸 그대로)' : x.source === 'echocase' ? '사건 종류·상태·요약(ICIS FE&C 칸 그대로)' : x.source === 'usasp' ? '지급 기관·번호·거래 설명' : '공고 본문 앞부분'}: 「${clipWords(x.reason, ['bcboc', 'ascidb', 'tnsfb', 'vamrc', 'tnmc'].includes(x.source) ? 420 : 300)}」`);
    out.push(`   원문: ${x.url}${x.code ? ` (${x.code})` : ''}`);
    if ((x.docs ?? []).length) out.push(`   문서: ${x.docs.map((d) => `${d.label} ${d.url}`).join(' · ')}`);
  }
  if (rows.length > limit) out.push(`… 남은 ${rows.length - limit}건`);
  if (!rows.length) out.push('조건에 맞는 공고 없음(첫 실행은 기준선, 조회 실패면 미확인).');
  out.push('   검증 상태: 주 정부 공개 공고·허가 발급 목록·상공위원회·채권위원회 안건·항만청 이사회 안건·공고·카운티 의회 안건·회의록·패리시 산업개발위원회·주 기금위원회 안건·주 연안관리국·미 공병대 허가 신청 공고·버지니아 해양자원위원회 허가 공고·안건·주 대량 해고 신고(WARN) 표(자동). WARN 인원·시행일은 회사 신고값(일시 휴직·계획 변경 가능). 미국 연방 지출(USAspending, 자동)은 기관 보고값 — 음수는 감액·취소지만 회수 확정은 아님. EPA ECHO 집행·준수 이력(자동, 12-17부터 주간 공식 내려받기 파일)은 EPA·주 환경청 입력이 몇 주~몇 달 늦고, 점검≠위반·위반 통지≠벌금 확정 — 금액·사유·처분 단계는 상세 보고서(원문 주소)와 회사 확인. EPA 연방 집행 사건(ICIS FE&C, 자동·주간 내려받기)은 사건 상태·결론(합의·명령)이 EPA 입력값 — 위반 내용·처분 단계는 사건 보고서(원문 주소)와 회사 확인. 허가 신청·허가안·발급은 착공·투자 확정이 아니고, 상공위·채권위·항만청·카운티 의회·산업개발위·기금위 안건은 심의 대상(승인·발행·계약 아님, 채권 금액은 상한, 보조금은 일자리·투자 조건부 — 카운티 의결은 회의록) — 규모·일정·금액 뜻은 원문(PDF·설명서)과 회사 확인. 계열사(현대트랜시스 등)는 출입처가 아니라 뺀다');
  return out;
}

// Same-name doubt for a court notice's company (kr_insolvency_watch.pick): factory outside the court's region, several owners.
// 12-19 운영: 「디에스아이」 파산(대전회생법원)이 '같은 이름 공장 대표자 12명'으로만 떠 왜 B로 내려갔는지 줄에서 안 보였다 — 수집이 같은 이름 공장 중
// 출입 업종 공장(아산 자동차 시트부품)을 골라 붙인 것이고, 대표자 3명부터 등급을 한 단계 내린다(kr_insolvency_watch.doubtful). 그 뜻을 적는다
const ownersNote = (ind) => (ind.anyRegion ? '(전국 사건을 받는 법원이라 주소로 못 가림 — 다른 회사일 수 있음)'
  : !ind.regionMismatch && ind.owners >= 3 ? '(그중 출입 업종 공장을 골라 붙임 — 다른 회사일 수 있음)' : '');
export const identityNote = (ind) => `${ind?.regionMismatch ? ' · ⚠ 공장 주소가 관할 법원 지역 밖(다른 회사일 수 있음)' : ''}${(ind?.owners ?? 0) >= 2 ? ` · 같은 이름 공장 대표자 ${ind.owners}명${ownersNote(ind)}` : ''}`;

// Building permits on the same parcel as a beat company's registered factory (kr-building feed), shown under kr_official.
// 건축허가의 공장이 지금 공장등록 목록에 없으면(이름 규칙을 좁혀 계열사·판매점 공장이 빠진 뒤) 건축허가 감시가 다음 실행에서 'orphan'을
// 붙이기 전에도 숨긴다 — 11-22: #990 뒤에도 '포스코 · 사용승인 · 포스코스틸리온(주)도금공장 부지'가 B와 '겹친 신호'에 남았다.
// 같은 번지·건물명·구분·허가일·연면적인 허가가 관리번호만 달리 두 줄로 오는 일(11-22: '현대자동차 옥천출고센터' 증축 3,450㎡
// 2026-10-15가 두 줄) — 앞 줄 하나만 남기고 겹친 수를 붙인다.
// 12-20: 건축HUB가 같은 허가를 관리번호 둘로 내줄 때가 있다 — 하나에만 착공·사용승인이 붙어 화면에 '사용승인(준공)'과 '새 허가'(착공 칸 없음)가
// 같은 건물·같은 허가일·같은 연면적으로 두 줄 떴다(현대차 옥천출고센터 2026-10-15 허가 3,450㎡). 종류는 묶는 열쇠에서 빼고 준공 줄을 남긴다
export function dedupePermits(list) {
  const seen = new Map();
  const out = [];
  for (const x of list ?? []) {
    const k = [x.factoryId, x.plot, x.bldNm, x.archGbCdNm, x.permitted, x.totArea].map((v) => String(v ?? '')).join('|');
    const first = seen.get(k);
    if (first) {
      first.dupes = (first.dupes ?? 1) + 1;
      if (x.kind === '사용승인(준공)' && first.kind !== '사용승인(준공)') {
        const dupes = first.dupes;
        for (const key of Object.keys(first)) delete first[key];
        Object.assign(first, x, { dupes });
      }
      continue;
    }
    const copy = { ...x };
    seen.set(k, copy);
    out.push(copy);
  }
  return out;
}

export function plantGone(docs) {
  const ids = new Set((docs['kr-official']?.factories ?? []).map((f) => f.id));
  return (x) => ids.size > 0 && Boolean(x.factoryId) && !ids.has(x.factoryId);
}

// 법인 표기 없는 회사 이름(업종 꼬리말로 끝나는 첫 낱말) — 출입처 이름(별칭 포함)이 들어 있으면 그 출입처 건물로 본다
const BARE_FIRM = /^([가-힣A-Za-z0-9&]{2,}?(?:제약|파이프|스틸|산업|화학|전자|정밀|테크|물산|건설|중공업|금속|철강|상사|물류|공업|기계|에너지|케미칼|소재|바이오|식품|제지|섬유|유리|시멘트|엔지니어링|하이텍|이엔지|오토텍|모터스))(?=\s|\(|$)/;
export function bareFirmName(bldNm, company) {
  const t = String(bldNm ?? '').trim();
  const m = BARE_FIRM.exec(t);
  if (!m) return null;
  const cos = companiesIn(t);
  if (cos.size && (!company || cos.has(company) || [...cos].some((c) => String(company).startsWith(c) || c.startsWith(String(company))))) return null;
  return m[1];
}

// 증축·대수선 허가의 건물명이 부속 시설이면(공사 이름) — 연면적은 건물 전체라 큰 증설처럼 보이지만 작은 공사다. 11-23: LS일렉트릭 청주1공장
// 사용승인(준공) '본관동 장비출입구', 증축 허가 '가공동 드라이어 보관룸'이 B '미보도 후보'로 떴다. 창고·동 이름은 크기를 모르니 넣지 않는다. 신축은 보지 않는다
const MINOR_FACILITY = /(?:장비)?출입구|출입문|보관룸|보관실|경비실|화장실|휴게실|흡연실|캐노피|차양|계단실|승강기|엘리베이터|자전거|쉼터|탈의실|샤워실|방풍실|연결통로|데크|가림막|방음벽|담장|울타리/;
export function minorFacility(x) {
  if (!x?.bldNm || x.archGbCdNm === '신축') return null;
  const m = MINOR_FACILITY.exec(String(x.bldNm));
  return m ? m[0] : null;
}
// 본번만 같은 다른 필지(sameLot false)라 한 등급 내린 허가인데 건물명에 그 출입처 이름이 있으면 내린 것을 되돌린다 — 이웃 회사 건물이라는 의심이
// 약해진다(11-23: LS일렉트릭 부산 화전동 552-3번지 대수선 44,855㎡ 건물명 '엘에스일렉트릭 부산공장'이 C로 접혀 있었다). 수집기 등급 규칙
// (kr_building_watch.tier_of)의 다른 C 까닭(300㎡ 미만·다른 회사 이름·가설·용도 미기재 1,000㎡ 미만·처음 볼 때 이미 옛 허가)이 있으면 그대로
export function ownNameNeighbor(x) {
  if (x?.sameLot !== false || !x.bldNm || x.otherName || x.staleAtFirstSeen || x.orphan) return null;
  if (!companiesIn(x.bldNm).has(x.company)) return null;
  const a = Number(x.totArea) || 0;
  const dongs = x.dongs ?? [];
  if (a < 300 || (dongs.length && dongs.every((d) => /가설건축물|임시/.test(d.purpose ?? ''))) || (!x.mainPurpsCdNm && !dongs.some((d) => d.purpose) && a < 1000)) return null;
  const base = x.archGbCdNm === '신축' && a >= 1000 ? 'A' : 'B';
  return base === x.tier ? null : base;
}
// 화면 쪽 등급 다시 매기기를 한 곳에서(radar_today 줄·겹친 신호 배경·kr_official) — 차례: 다른 회사 이름 → 부속 시설 → 이웃 필지 출입처 이름.
// 11-23: 두 화면이 차례를 따로 적어, 이웃 필지 '엘에스일렉트릭 … 경비실' 같은 허가가 radar_today엔 C·kr_official엔 B로 갈릴 수 있었다
export function retierPermit(x) {
  if (!x) return x;
  const ab = x.tier === 'A' || x.tier === 'B';
  const bare = !x.otherName && x.sameLot !== false && ab ? bareFirmName(x.bldNm, x.company) : null;
  if (bare) return { ...x, otherName: bare, tier: 'C', bareOther: true };
  const minor = minorFacility(x);
  if (minor) return ab ? { ...x, tier: 'C', minorFacility: minor } : x;
  const own = ownNameNeighbor(x);
  return own ? { ...x, tier: own, ownNameNeighbor: true } : x;
}
// 12-13: 대수선·용도변경·개축 허가의 연면적도 기존 건물 전체다(LG화학 청주 대수선 484,055㎡가 새로 짓는 규모처럼 읽혔다) — 증축과 함께 표시
export function buildingAreaNote(kind) {
  if (kind === '증축') return '(건물 전체일 수 있음, 증축분 아님)';
  if (['대수선', '용도변경', '개축', '재축'].includes(kind)) return `(기존 건물 전체 — ${kind} 규모 아님)`;
  return '';
}
export function buildingLine(x) {
  const area = x.totArea ? `연면적 ${Number(x.totArea).toLocaleString('en-US', { maximumFractionDigits: 0 })}㎡${buildingAreaNote(x.archGbCdNm)}` : '연면적 미기재';
  // 기본개요에 주용도가 없으면 동별개요(수집기가 채움)로: '가설건축물 2동' 등
  const counts = {};
  for (const d of x.dongs ?? []) counts[d.purpose ?? '용도 미기재'] = (counts[d.purpose ?? '용도 미기재'] ?? 0) + 1;
  const dongs = Object.entries(counts).sort((a, b) => b[1] - a[1]).map(([k, n]) => `${k} ${n}동`).join('·');
  const what = [x.archGbCdNm, x.mainPurpsCdNm ?? (dongs ? `동별 ${dongs}` : null)].filter(Boolean).join(' ') || '용도 미기재';
  const where = x.sameLot === false ? `${x.factory ?? x.company} 부지와 같은 본번의 다른 필지(${x.plot})` : `${x.factory ?? x.company} 부지(${x.plot})`;
  // 12-18: 준공 줄은 사용승인일을 맨 앞에 — radar_today 한 줄 요약(글자 예산)이 끝의 '사용승인 날짜'를 잘라, 앞의 항목 날짜(준공을 처음 본 날
  // 12-17)만 보여 그날 준공처럼 읽혔다(12-17 이어받기 실행에 9곳이 한꺼번에 '2026-12-17 · 사용승인(준공)')
  const approvedHead = x.kind === '사용승인(준공)' && x.useApproved;
  return `${x.kind === '새 허가' ? '건축허가' : approvedHead ? `사용승인(준공) ${x.useApproved}` : x.kind}: ${where} · ${what} · ${area} · 허가 ${x.permitted ?? '?'}`
    + `${x.startPlanned ? ` · 착공예정 ${x.startPlanned}` : ''}${x.started ? ` · 착공 ${x.started}` : ''}${x.useApproved && !approvedHead ? ` · 사용승인 ${x.useApproved}` : ''}`;
}

// 번지 확인 공장 수(11-23 화면: '출입처 공장 309곳 중 번지 확인 317곳'). 수집기의 parcelsResolved는 지난 공장 목록에 있던 공장의 번지까지 센다
// (parcels는 공장 id별로 쌓이고 빠진 공장도 남는다). unresolved는 지금 공장 목록 중 번지 못 찾은 공장 전부(80곳 상한) — 상한 아래면 그 차가 정확하다.
// 수집기를 고치면 건축HUB 전체 조회가 한 번 더 돌아 화면에서 센다.
export function resolvedPlants(doc) {
  const plants = Number(doc?.plants), un = Array.isArray(doc?.unresolved) ? doc.unresolved.length : null;
  if (Number.isFinite(plants) && un !== null && un < 80) return plants - un;
  const n = Number(doc?.parcelsResolved ?? 0);
  return Number.isFinite(plants) ? Math.min(n, plants) : n;
}
async function buildingSection(ctx, q, days, limit) {
  const doc = await readFeed(ctx, 'kr-building');
  if (!doc) return ['\n[공장 부지 건축허가] 결과 없음 — 미확인(월 07:50 실행 확인)'];
  if (doc.broken) return ['\n[공장 부지 건축허가] 저장 형식 오류 — 미확인'];
  const checks = doc.checks ?? [];
  const from = new Date(ctx.now.getTime() + 9 * 3600000 - days * 86400000).toISOString().slice(0, 10);
  const plants = await readFeed(ctx, 'kr-official');
  const gone = plantGone({ 'kr-official': plants && !plants.broken ? plants : null });
  // 법인 표기 없는 다른 회사 건물명(대효제약 등)은 radar_today와 같이 참고(C) — 검증 상태 줄은 다른 회사 이름 줄로
  const all = dedupePermits((doc.permits ?? []).filter((x) => !x.orphan && !gone(x))).map(retierPermit).filter((x) => (String(x.permitted ?? '') >= from || String(x.changedAt ?? '').slice(0, 10) >= from)
    && matches(q, x.company, x.factory, x.plot, x.mainPurpsCdNm, x.bldNm));
  const rank = { A: 0, B: 1, C: 2 };
  // 같은 등급 안에서는 이번에 새로 잡힌 것([신규])부터 — 월간 갱신으로 새 허가가 한꺼번에 들어오면(11-22: 317건) 지난주 본 것과 섞였다
  const rows = all.filter((x) => q || x.tier !== 'C').sort((a, b) => (rank[a.tier] ?? 3) - (rank[b.tier] ?? 3)
    || Number(!!b.isNew) - Number(!!a.isNew) || String(b.permitted ?? '').localeCompare(String(a.permitted ?? '')));
  const freshCount = rows.filter((x) => x.isNew).length;
  // 12-12: 저장된 결과 뒤 GitHub 실행 실패를 구역 머리에(radar_today에만 실패 줄이 있었다)
  const runNote = await runFailNote(ctx, 'kr-building.yml', doc.generatedAt);
  const out = [`\n[공장 부지 건축허가 · 출입처 공장 ${doc.plants ?? '?'}곳 중 번지 확인 ${resolvedPlants(doc)}곳 · 허가일 최근 ${days}일${rows.some((x) => String(x.permitted ?? '') < from) ? ' · 그 안에 준공을 처음 본 지난 허가 포함' : ''}] ${rows.length}건${freshCount ? `(이번에 새로 잡힘 ${freshCount})` : ''}${all.length - rows.length ? ` · 참고(C: 소규모·가설·이웃 건물) ${all.length - rows.length}건` : ''} · 확인 ${String(doc.generatedAt).slice(0, 16)}${ageNote(ctx, doc.generatedAt, 192, true)}`,
    ...(runNote ? [runNote] : []),
    `원천: ${checks.map((c) => `${c.source} ${c.status}${c.error ? `(${c.error})` : ''}${c.pending && c.pendingWhat ? `(${c.pendingWhat} 대기 ${c.pending}${c.pendingUnit ?? '건'} — ${c.pendingWhy ?? '다음 실행'})` : ''}`).join(' · ')}`,
    ...(doc.rules ?? []).map((r) => `규칙: ${r}`)];
  // Coverage gaps: plants whose lot is unknown and lots whose query failed have unknown permits, not none.
  const gap = (label, list, fmt) => {
    const hit = (list ?? []).filter((x) => matches(q, x.company, x.plant, x.road, x.parcel));
    if (hit.length) out.push(`${label} ${hit.length}곳(허가 미확인): ${hit.slice(0, q ? 20 : 5).map(fmt).join(' · ')}${hit.length > (q ? 20 : 5) ? ' …' : ''}`);
  };
  gap('번지 못 찾은 공장', doc.unresolved, (x) => `${x.company} ${x.plant ?? ''}(${x.road ?? '?'}, ${x.error ?? '?'})`);
  gap('조회 실패 번지', doc.archFailed, (x) => `${x.company} ${x.plant ?? ''}(${x.parcel ?? '?'}, ${x.error ?? '?'})`);
  // 12-17: 시간 한도로 이번에 묻지 못한 번지(평일 재시도가 이어 묻는다)
  gap('시간 한도로 못 물은 번지', doc.archLeft, (x) => `${x.company} ${x.plant ?? ''}(${x.parcel ?? '?'})`);
  for (const x of rows.slice(0, limit)) {
    // 12-13: 줄마다 등급 — 신축 1,000㎡ 이상(A)과 증축·대수선(B)이 한 목록에 섞여 머리 '11건'만으로는 어느 줄이 A인지 몰랐다
    // 12-19: 허가일이 창 밖인데 준공을 창 안에 처음 본 줄은 머리 날짜가 허가일(예: 2026-03-26)뿐이라 '허가일 최근 14일' 목록에서 어긋나 보였다 —
    // 무엇 때문에 이 목록에 들었는지(준공을 처음 본 날)를 머리에 붙인다
    const lateIn = String(x.permitted ?? '') < from && String(x.changedAt ?? '').slice(0, 10) >= from;
    out.push(`- ${x.isNew ? '[신규] ' : ''}${lateIn ? `허가 ${x.permitted ?? '?'} · 준공 처음 본 날 ${String(x.changedAt).slice(0, 10)}` : x.permitted ?? '?'} · ${x.tier ?? '?'} · ${x.company} · ${x.kind}${x.bldNm ? ` · ${x.bldNm}` : ''}${x.dupes ? ` (같은 허가 ${x.dupes}줄 — 관리번호만 다름)` : ''}`);
    out.push(`   잡힌 사실: ${buildingLine(x)}`);
    out.push(x.otherName
      ? `   검증 상태: 건물명에 다른 회사 이름('${x.otherName}') — 출입처 공장 번지에 붙은 이웃·계열사 건물로 보임(C). 건축주는 지자체(건축과) 확인`
      : x.minorFacility
      ? `   검증 상태: 건물명이 부속 시설('${x.minorFacility}') — 연면적은 건물 전체이고 공사는 작을 수 있어 참고(C). 규모·용도는 허가서·회사 확인`
      : x.ownNameNeighbor
      ? `   검증 상태: 공장과 본번만 같은 다른 필지지만 건물명에 출입처 이름('${x.bldNm}') — 출입처 건물로 보여 등급을 내리지 않음. 건축주는 지자체(건축과) 확인`
      : x.sameLot === false
      ? `   검증 상태: 건축주 미표기 — 공장과 본번만 같은 다른 필지라 이웃 회사 건물일 수 있음${x.bldNm ? `(건물명 '${x.bldNm}')` : ''}. 건축주는 지자체(건축과) 확인`
      : '   검증 상태: 건축주 미표기 — 같은 번지의 허가일 뿐. 건축주·용도·투자 규모는 회사·지자체(건축과) 확인');
  }
  if (rows.length > limit) out.push(`… 남은 ${rows.length - limit}건`);
  if (!rows.length) out.push('조건에 맞는 허가 없음(위 미설정·실패는 0건 아님).');
  return out;
}

// 12-24 운영: 서울회생법원이 같은 날 주식회사 디씨티 파산 선고를 사건번호 둘(2026하합 2189·2025회합 275 — 회생 사건 폐지 뒤 파산)로
// 따로 공고해 같은 회사·같은 단계 줄이 두 번 떴다 — 회사·법원·단계·게시일이 같으면 한 줄로 묶고 사건번호를 모두 적는다(id는 그대로)
export function foldInsolvency(rows) {
  const out = [];
  const at = new Map();
  for (const e of rows) {
    const k = [e.company, e.court, e.kind, e.posted].join('|');   // radar_today(digest.mjs insGroups)와 같은 열쇠 — 줄은 등급 순으로 들어와 첫 줄이 가장 높은 등급
    const i = at.get(k);
    if (i == null || !e.posted) { at.set(k, out.length); out.push({ ...e }); continue; }
    const first = out[i];
    first.caseNos = [...(first.caseNos ?? [first.caseNo].filter(Boolean)), e.caseNo].filter(Boolean);
    first.isNew = first.isNew || e.isNew;
  }
  return out;
}

// Court insolvency notices of beat-industry manufacturers (kr-insolvency feed), shown under kr_official (no new connector tool).
async function insolvencySection(ctx, q, days, limit) {
  const doc = await readFeed(ctx, 'kr-insolvency');
  if (!doc) return ['\n[협력사 회생·파산] 결과 없음 — 미확인(평일 07:20·17:20 실행 확인)'];
  if (doc.broken) return ['\n[협력사 회생·파산] 저장 형식 오류 — 미확인'];
  const checks = doc.checks ?? [];
  const courts = checks.filter((c) => !/^(회생회사|공장등록)/.test(String(c.source)));
  const bad = courts.filter((c) => c.status !== 'ok');
  const other = checks.filter((c) => /^(회생회사|공장등록)/.test(String(c.source)));
  const from = new Date(ctx.now.getTime() - days * 86400000).toISOString().slice(0, 10);
  const all = (doc.events ?? []).filter((e) => String(e.posted ?? e.firstSeen).slice(0, 10) >= from
    && matches(q, e.company, e.court, e.kind, e.industry?.label, e.industry?.product, e.industry?.industry, e.watch?.beat));
  const rank = { A: 0, B: 1, C: 2 };
  const rows = foldInsolvency(all.filter((e) => q || e.tier !== 'C').sort((a, b) => (rank[a.tier] ?? 3) - (rank[b.tier] ?? 3)
    || String(b.posted ?? '').localeCompare(String(a.posted ?? ''))));
  const minor = all.filter((e) => !(q || e.tier !== 'C')).length;
  const out = [`\n[협력사 회생·파산 · 대법원 회생·파산 공고(법원 ${courts.length}곳 목록)·회생회사 M&A 공고 · 공고 최근 ${days}일] 출입 업종 ${rows.length}건${minor ? ` · 이름 낱말만 ${minor}건(company 낱말로 보기)` : ''} · 확인 ${String(doc.generatedAt).slice(0, 16)}${ageNote(ctx, doc.generatedAt)}`,
    `원천: 법원 목록 ${courts.length - bad.length}/${courts.length} 정상${bad.length ? `(미확인: ${bad.slice(0, 4).map((c) => `${c.source}(${c.error ?? c.status})`).join(', ')})` : ''} · ${other.map((c) => `${c.source} ${c.status}${c.pending ? `(업종 조회 대기 ${c.pending}곳 — 다음 실행)` : ''}${c.error ? `(${c.error})` : ''}`).join(' · ')}${doc.watchlistSize ? ` · 협력사 명단 ${doc.watchlistSize}곳` : ' · 협력사 명단 비어 있음'}`,
    ...(doc.rules ?? []).map((r) => `규칙: ${r}`)];
  for (const e of rows.slice(0, limit)) {
    const ind = e.industry ?? {};
    out.push(`\n${e.tier ? `${e.tier} · ` : ''}${e.isNew ? '[신규] ' : ''}${e.posted ?? '게시일 미상'} · ${e.kind} · ${e.company} · ${e.court}${e.caseNos?.length > 1 ? ` ${e.caseNos.join('·')}(같은 날 공고 ${e.caseNos.length}건)` : e.caseNo ? ` ${e.caseNo}` : ''}${e.division ? `(${e.division})` : ''}`);
    out.push(`   잡힌 사실: 공고 「${e.title}」${ind.label ? ` · 공장등록 업종 ${ind.label}${ind.code ? `(${ind.code}${ind.industry ? ` ${ind.industry}` : ''})` : ''}` : ''}${ind.product ? ` · 주생산품 ${uniqueList(ind.product)}` : ''}${ind.employees != null ? ` · 종업원 ${ind.employees}명` : ''}${ind.address ? ` · ${ind.address}` : ''}${ind.factories > 1 ? ` · 같은 이름 등록 공장 ${ind.factories}곳` : ''}${identityNote(ind)}${e.watch ? ` · 협력사 명단: ${[e.watch.beat, e.watch.relation, e.watch.evidence].filter(Boolean).join(' · ')}` : ''}${!ind.label && !e.watch ? ' · 공장등록 없음(이름 낱말만)' : ''}`);
    out.push(`   원문: ${e.url ?? e.listUrl}${e.url && e.listUrl ? ` (안 열리면 ${e.listUrl} 에서 법원·사건번호로 검색)` : ''}`);
  }
  if (rows.length > limit) out.push(`… 남은 ${rows.length - limit}건`);
  if (!rows.length) out.push('조건에 맞는 출입 업종 회생·파산 공고 없음(위 미확인 법원·업종 조회 대기는 0건 아님).');
  // 12-13 kr_official: 모든 공고 줄에 같은 검증 문장이 붙어 8건이면 8번 되풀이됐다 — 목록 끝에 한 번
  else out.push('   검증 상태(모든 공고 공통): 법원 공고(절차 단계). 같은 이름의 다른 회사일 수 있음(주소·대표자 대조). 출입처와의 거래·납품 영향은 회사·출입처 확인 필요');
  return out;
}

// 12-12 운영: 울산 남구 새올 목록에는 공고번호 칸이 없어(10-30 형식) '잡힌 사실:  「…」'처럼 번호 자리가 비었다 — 상세 페이지 본문의
// '고시공고번호 : 울산광역시 남구 공고 제2026-2027호'에서 번호를 읽는다(제목 속 허가 번호 '[제2026-28-1호, …]'는 공고 번호가 아니다)
export function localNoticeNo(x) {
  const no = String(x?.no ?? '').trim();
  if (no) return no;
  const m = /고시\s*공고\s*번호\s*:\s*([^:]{0,40}?(?:공고|고시)\s*제?\s*\d{4}\s*-\s*\d+\s*호)/.exec(String(x?.detail?.body ?? ''));
  return m ? m[1].replace(/\s+/g, ' ').trim() : '';
}

// Notices of the cities and counties where beat plants are (kr-local feed, 새올 고시·공고), shown under kr_official.
async function localSection(ctx, q, days, limit) {
  const doc = await readFeed(ctx, 'kr-local');
  if (!doc) return ['\n[지자체 고시·공고] 결과 없음 — 미확인(평일 06:30·16:20 실행 확인)'];
  if (doc.broken) return ['\n[지자체 고시·공고] 저장 형식 오류 — 미확인'];
  const checks = doc.checks ?? [];
  const bad = checks.filter((c) => c.status !== 'ok');
  const from = new Date(ctx.now.getTime() - days * 86400000).toISOString();
  const all = (doc.items ?? []).filter((x) => !x.routine && String(x.firstSeen) >= from && matches(q, x.city, x.title, x.company, x.dept, x.plants));
  const rank = { A: 0, B: 1, C: 2 };
  const rows = all.filter((x) => q || x.tier !== 'C').sort((a, b) => (rank[a.tier] ?? 3) - (rank[b.tier] ?? 3)
    || String(b.date ?? '').localeCompare(String(a.date ?? '')));
  const out = [`\n[지자체 고시·공고 · 출입처 공장 시·군 ${checks.length}곳 새올 목록 · 처음 본 날 최근 ${days}일] 출입처 관련 ${rows.length}건${all.length - rows.length ? ` · 참고(제철소·산업단지 계획 등) ${all.length - rows.length}건(company 낱말로 보기)` : ''} · 확인 ${String(doc.generatedAt).slice(0, 16)}${ageNote(ctx, doc.generatedAt)}`,
    `원천: 시·군 ${checks.length - bad.length}/${checks.length} 정상${bad.length ? ` · 미확인(0건 아님): ${bad.slice(0, 8).map((c) => `${c.source}(${c.status === 'failed' ? `${c.error ?? '실패'}${c.fallback ? ` — 대신 수집도 못 씀: ${c.fallback}` : ''}` : c.error ? `일부 — ${String(c.error).slice(0, 70)}` : '일부'})`).join(', ')}${bad.length > 8 ? ` 외 ${bad.length - 8}곳` : ''}` : ''}`,
    // 12-23 kr_official: 12-22 23:26 실행이 러너 쪽 접속 장애(networkOutage — 직접 읽는 곳 27곳 ConnectTimeout, 1분 뒤 다시도 0곳)였는데
    // 이 구역은 '당진시(ConnectTimeout), 아산시(ConnectTimeout)…'만 적어 시·군마다 고장처럼 읽혔다(수집 상태는 #2419부터 한 덩어리로 묶음)
    ...(Number(doc.networkOutage?.down) > 0 ? [`이번 실행은 러너 쪽 접속 장애로 보임(직접 읽는 ${Number(doc.networkOutage.of) > 0 ? `${doc.networkOutage.of}곳 중 ` : ''}${doc.networkOutage.down}곳 연결 오류 · 1분 뒤 다시 읽어도 안 됨) — 시·군 고장으로 단정 못 함 · 그 시·군 0건은 미확인 · 다음 실행에 다시`] : []),
    ...(typeof doc.healthNote === 'string' && doc.healthNote ? [doc.healthNote.slice(0, 300)] : []),
    ...(checks.some((c) => c.via) ? [`기자 컴퓨터 브라우저로 읽은 곳(해외 IP 차단): ${checks.filter((c) => c.via).map((c) => `${c.source}(${String(c.via).match(/\d{4}-\d\d-\d\dT\d\d:\d\d/)?.[0]?.replace('T', ' ') ?? '?'}${/Aside/.test(c.via) ? ' Aside' : ''})`).join(', ')}`] : []),
    ...(doc.rules ?? []).map((r) => `규칙: ${r}`)];
  for (const x of rows.slice(0, limit)) {
    out.push(`- ${x.isNew ? '[신규] ' : x.baseline ? '[첫 조회 기준선] ' : ''}${x.date ?? '?'} · ${x.city} · ${x.company ?? '출입처 이름 없음'} · ${x.tier}`);
    const no = localNoticeNo(x);
    out.push(`   잡힌 사실: ${no ? `${no} ` : ''}「${x.detail?.title ?? x.title}」 · ${x.dept ?? '담당 부서 미기재'}${x.plants ? ` (이 시·군의 출입처 공장: ${x.plants})` : ''}`);
    if (x.detail?.body) out.push(`   본문 앞부분(상세 페이지${x.detailVia === 'browser' ? ', 기자 컴퓨터에서 읽음' : ''}): ${x.detail.body}`);
    const outline = attachmentOutline(x);
    if (outline) out.push(`   첨부 원문에서 뽑은 사업 개요(자동${x.detailVia === 'browser' ? '·기자 컴퓨터에서 읽음' : ''} — 첨부 원문 확인): ${outline}`);
    const unread = (x.attachments ?? []).filter((a) => a.error || a.note).map((a) => `${a.name}(${a.error ?? a.note})`);
    if (unread.length) out.push(`   못 읽은 첨부: ${unread.join(' · ')}`);
    const opened = new Set((x.attachments ?? []).map((a) => a.name));
    const rest = (x.detail?.files ?? []).filter((f) => !opened.has(f));
    if (rest.length) out.push(`   첨부 파일(열지 않음${x.detailVia === 'browser' && !(x.attachments ?? []).length ? ' — 해외 IP 차단 시·군이라 첨부는 기자가 직접' : ''}): ${rest.join(' · ')}`);
    // 12-24: 주유소 공사라 내린 B(울주 GS칼텍스 구영주유소 해체)를 '전체 제목으로 B'로 적었다 — 내린 까닭을 그대로 적는다
    if (x.retail) out.push(`   등급: 출입처 이름 + 사업 낱말로 A → 주유소 공사라 ${x.tier}(공장·설비 변화 아님)`);
    else if (x.listTier) out.push(`   등급: 목록 제목으로 ${x.listTier} → 전체 제목으로 ${x.tier}`);
    if (x.detailError) out.push(`   상세 페이지: 못 읽음(${x.detailError}) — 제목만 확인`);
    out.push(`   원문: ${x.url}`);
  }
  if (rows.length > limit) out.push(`… 남은 ${rows.length - limit}건`);
  if (!rows.length) out.push('조건에 맞는 고시·공고 없음(위 미확인 시·군은 0건 아님).');
  return out;
}

// Beat companies' workplaces in the national pension (국민연금 가입 사업장, kr-workforce feed): monthly member counts of own
// sites and construction sites that carry a beat company's name. Shown under kr_official.
const ymLabel = (ym) => (ym ? `${String(ym).slice(0, 4)}-${String(ym).slice(4, 6)}` : '?');
const monthBefore = (ym, n = 1) => { let y = Number(String(ym).slice(0, 4)); let m = Number(String(ym).slice(4, 6)) - n; while (m <= 0) { y -= 1; m += 12; } return `${y}${String(m).padStart(2, '0')}`; };
// 12-20: 현대차 본사 「가입자 65,820명 (지난달 -956) · 그달 취득 315·상실 438」 — 취득−상실(-123)이 가입자 증감과
// 크게 달라 기사에 두 숫자를 같이 쓰면 맞지 않는다. 국민연금 표의 두 칸이 어긋날 때 그 차이를 적는다(이유는 미확인).
const flowGap = (h, d) => {
  if (h?.acq == null || h?.loss == null || d == null) return '';
  const net = Number(h.acq) - Number(h.loss);
  // 12-23: 수집기(kr_workforce_watch.delta_event, #2465)와 같은 기준 — 차이가 10명 이상이면서 증감 폭의 절반 이상. 전에는 20명·30%여서
  // 한화솔루션 본사(-17명인데 취득 9·상실 8 = +1)는 변화 줄에만 적히고 사업장 목록에는 안 적혔다
  if (!Number.isFinite(net) || Math.abs(net - d) < Math.max(10, Math.abs(d) * 0.5)) return '';
  return ` — 취득−상실 ${net >= 0 ? '+' : ''}${net.toLocaleString('en-US')}명이 가입자 증감과 다름(국민연금 표의 두 칸 차이 · 이유 미확인)`;
};
export async function workforceSection(ctx, q, days, limit) {
  const doc = await readFeed(ctx, 'kr-workforce');
  if (!doc) return ['\n[사업장 인력(국민연금)] 결과 없음 — 미확인(평일 15:50 실행 확인)'];
  if (doc.broken) return ['\n[사업장 인력(국민연금)] 저장 형식 오류 — 미확인'];
  const m = doc.month;
  // 12-12: kr_official 구역 머리도 저장된 결과 뒤 GitHub 실행 실패를 알린다(radar_today에만 실패 줄이 있었다)
  const runNote = await runFailNote(ctx, 'kr-workforce.yml', doc.generatedAt);
  const out = [`\n[사업장 인력(국민연금 가입 사업장) · 자료 ${ymLabel(m)} · 확인 ${String(doc.generatedAt).slice(0, 16)}${ageNote(ctx, doc.generatedAt)}]`,
    ...(runNote ? [runNote] : []),
    `원천: ${(doc.checks ?? []).map((c) => `${c.source} ${c.status}(${c.returned ?? 0}${c.error ? `, ${c.error}` : ''}${c.note ? `, ${c.note}` : ''}${c.pending ? `, 남은 채우기 ${c.pending}곳` : ''})`).join(' · ')}`,
    ...(doc.rules ?? []).map((r) => `규칙: ${r}`)];
  const fmt = (n) => (n == null ? '?' : Number(n).toLocaleString('en-US'));
  const rows = (doc.sites ?? []).filter((s) => matches(q, s.company, s.name, s.addr, s.industry)).map((s) => {
    const h = s.history ?? {};
    const cur = h[m]?.members; const prev = h[monthBefore(m)]?.members; const year = h[monthBefore(m, 12)]?.members;
    return { s, cur, prev, year, d: cur != null && prev ? cur - prev : null, pct: cur != null && prev ? ((cur - prev) / prev) * 100 : null,
      ypct: cur != null && year ? ((cur - year) / year) * 100 : null };
  });
  // 줄어든 사람 수 순(11-22): 비율 순으로는 가입자 4명 사업장 -2명(-33.3%)·18명 -2명이 맨 위였다 — 감원 기사는 사람 수가 먼저다
  rows.sort((a, b) => (a.d ?? 0) - (b.d ?? 0) || (a.pct ?? 0) - (b.pct ?? 0) || (b.cur ?? 0) - (a.cur ?? 0));
  const months = (s) => Object.keys(s.history ?? {}).length;
  out.push(`- 자사 사업장 ${rows.length}곳(지난달 비교 가능 ${rows.filter((r) => r.d != null).length}곳 · 1년 전 비교 가능 ${rows.filter((r) => r.ypct != null).length}곳) — 지난달 대비 줄어든 사람 수 순`);
  for (const r of rows.slice(0, limit)) {
    const h = r.s.history?.[m] ?? {};
    out.push(`  ${r.s.company} · ${halfParens(r.s.name)}${r.s.status === '2' ? ' · 탈퇴' : ''} · 가입자 ${fmt(r.cur)}명`
      + `${r.d != null ? ` (지난달 ${r.d >= 0 ? '+' : ''}${fmt(r.d)}, ${r.pct >= 0 ? '+' : ''}${r.pct.toFixed(1)}%)` : ' (지난달 미수집)'}`
      + `${r.ypct != null ? ` · 1년 전 ${fmt(r.year)}명 대비 ${r.ypct >= 0 ? '+' : ''}${r.ypct.toFixed(1)}%` : ''}`
      + `${h.acq != null ? ` · 그달 취득 ${h.acq}·상실 ${h.loss}` : ''}${flowGap(h, r.d)} · ${months(r.s)}개월 보관`);
  }
  if (rows.length > limit) out.push(`  … 남은 ${rows.length - limit}곳(company 낱말로 좁히기)`);
  const from = new Date(ctx.now.getTime() - days * 86400000).toISOString();
  const ev = (doc.events ?? []).filter((e) => String(e.detectedAt) >= from && matches(q, e.company, e.text));
  out.push(`- 감지된 변화 · 최근 ${days}일 ${ev.length}건`);
  for (const e of ev.slice(0, limit)) out.push(`  ${workforceEventTier(e)} · ${String(e.detectedAt).slice(0, 10)} · ${e.kind} · ${e.company}: ${workforceEventText(e)}`);
  // 12-13: 변화가 limit보다 많을 때 잘린 줄 수를 알림(조용히 잘리던 것)
  if (ev.length > limit) out.push(`  … 남은 ${ev.length - limit}건(limit을 늘리거나 company로 좁히기)`);
  const pj = (doc.projects ?? []).filter((p) => !p.baseline && matches(q, p.company, p.title, (p.names ?? []).join(' ')));
  const base = (doc.projects ?? []).filter((p) => p.baseline && matches(q, p.company, p.title, (p.names ?? []).join(' ')));
  // 12-13: 위 감지 줄(새 공사 현장·묶음)에 「공사 이름」이 이미 나온 공사는 아래 공사 목록에서 뺀다 — 같은 공사가 두 번 나왔다
  // (운영: 기아 3건·르노코리아·넥센타이어·현대차 2건·포스코 앞 6건). 묶음 줄의 '외 N곳'에 가려진 공사는 그대로 아래에 남는다.
  const evText = ev.slice(0, limit).map((e) => String(e.text ?? '')).join('\n');
  const pjAll = pj.length;
  for (let i = pj.length - 1; i >= 0; i -= 1) if (pj[i].title && evText.includes(`「${pj[i].title}」`)) pj.splice(i, 1);
  // 12-20 화면: '새로 잡힌 31건(위 감지 줄과 같은 15건은 뺌)' 아래 8줄 뒤 '남은 공사 33건' — 목록에는 남은 새 공사 16건 뒤에
  // 기준선 투자 낱말(A) 25건이 이어 붙는데 머리에서 그게 안 보여 수가 안 맞아 보였다. 머리에 목록에 남은 수를, 끝에 새·기준선 나눔을 적는다.
  const baseA = base.filter((x) => x.tier === 'A');
  out.push(`- 출입처 이름이 든 공사(시공사 현장 사업장을 공사 이름으로 묶음): 새로 잡힌 ${pjAll}건${pjAll - pj.length ? `(위 감지 줄과 같은 ${pjAll - pj.length}건은 빼고 ${pj.length}건)` : ''} · 첫 조회 기준선 ${base.length}건(투자 낱말 ${baseA.length}${baseA.length ? '건은 새 공사 뒤에 [기준선]으로' : ''})`);
  const bySites = (a, b) => (b.sites ?? 1) - (a.sites ?? 1);
  // 12-23 화면: 새로 잡힌 공사 목록에 'A · 현대차 · 「현대자동차 남양연구소 C지구 인증내구2동 신축공사」 · 첫 현장 적용 2023-11-09 · 가입자 0명'처럼
  // 3년 전 현장이 새 투자 A로 섞였다(이번에 처음 잡혔을 뿐). 감시의 old_site(kr_workforce_watch.py)와 같이 첫 현장 적용이 자료 달보다
  // 12개월 넘게 앞선 새 공사는 B로 적고 표시를 붙여 뒤로 보낸다(기준선 줄은 [기준선]이 이미 말해 준다)
  const oldPj = (p) => {
    const a = String(p.adptDt ?? ''); const m = String(p.month ?? '');
    if (p.baseline || !/^\d{8}$/.test(a) || !/^\d{6}$/.test(m)) return false;
    return (Number(m.slice(0, 4)) - Number(a.slice(0, 4))) * 12 + Number(m.slice(4, 6)) - Number(a.slice(4, 6)) > 12;
  };
  const byNew = (a, b) => Number(oldPj(a)) - Number(oldPj(b)) || bySites(a, b);
  for (const p of [...pj.sort(byNew), ...baseA.sort(bySites)].slice(0, limit)) {
    const old = oldPj(p);
    out.push(`  ${p.baseline ? '[기준선] ' : ''}${old && p.tier === 'A' ? 'B' : p.tier} · ${p.company} · 「${p.title}」 · 현장 ${p.sites ?? 1}곳 · ${ymLabel(p.month)} 자료${p.adptDt ? ` · 첫 현장 적용 ${String(p.adptDt).replace(/^(\d{4})(\d{2})(\d{2})$/, '$1-$2-$3')}${old ? '·1년 넘은 현장, 이번에 처음 잡힘' : ''}` : ''}${p.members != null ? ` · 가입자 ${p.members}명` : ''}`);
  }
  const shown = pj.length + baseA.length;
  const leftNew = Math.max(0, pj.length - limit);
  const leftBase = shown - limit - leftNew;
  if (shown > limit) out.push(`  … 남은 공사 ${shown - limit}건(${leftNew && leftBase ? `새 ${leftNew}·기준선 ${leftBase} — ` : leftBase ? '모두 기준선 — ' : ''}limit을 늘리거나 company로 좁히기)`);
  out.push('   검증 상태: 국민연금 공개 자료(자동). 가입자 수≠전체 직원 수, 본사 일괄 신고는 공장별 수치 아님. 증감 이유·공사 규모는 회사 확인 전 미확인');
  return out;
}

// 회의 이름(CLIK MTGNM)은 의회마다 모양이 다르다 — 12-13: 전북도의회는 '제2026회경제산업건설위원회제3차(2026.11.12)'처럼 회기·차수·날짜를 붙여
// 다른 의회('제300회 본회의')와 달리 붙어 있어 읽기 어려웠다. 끝 날짜 괄호를 떼고(날짜는 줄 앞에 따로 있다) 회기·차수 앞뒤를 띄운다.
export function councilMeetingName(name) {
  const s = String(name ?? '').trim();
  if (!s) return '';
  const t = s.replace(/\s*\(\s*\d{4}\s*\.\s*\d{1,2}\s*\.\s*\d{1,2}\s*\.?\s*\)$/, '')
    .replace(/^(제\s*\d+\s*회)(?=[^\s\d(])/, '$1 ')
    .replace(/([^\s(])(제\s*\d+\s*차)$/, '$1 $2')
    .trim();
  return t || s;
}

// 12-20: 같은 회의록의 같은 대목에 출입처가 둘 이상 나오면 수집기는 회사마다 한 줄씩 저장한다 — 순천시의회 예결특위(11-26)
// '세아제강이라든지, 현대IFC, 현대제철' 한 대목이 현대제철·세아제강 두 줄로 같은 글을 되풀이했다. 같은 회의록·같은 등급에서
// 대목이 60자 넘게 겹치면 한 줄로 묶고 회사를 '·'로 잇는다(다른 대목은 그대로 덧붙임).
const sharesSpan = (a, b, n = 60) => {
  const s = String(a ?? ''), t = String(b ?? '');
  for (let i = 0; i + n <= s.length; i += 20) if (t.includes(s.slice(i, i + n))) return true;
  return false;
};
export function mergeSamePassage(rows) {
  const out = [];
  for (const r of rows) {
    const hit = r.docid ? out.find((o) => o.docid === r.docid && o.tier === r.tier
      && (r.snippets ?? []).some((a) => (o.snippets ?? []).some((b) => sharesSpan(a, b)))) : null;
    if (!hit) { out.push({ ...r, companies: [r.company] }); continue; }
    if (!hit.companies.includes(r.company)) hit.companies.push(r.company);
    for (const sn of r.snippets ?? []) if (!(hit.snippets ?? []).some((b) => sharesSpan(sn, b))) hit.snippets = [...(hit.snippets ?? []), sn];
  }
  return out.map(({ companies, ...o }) => ({ ...o, company: companies.join('·'), merged: companies.length > 1 ? companies.length : undefined }));
}

// 지방의회 회의록(council-minutes feed): 국회도서관 지방의정포털 회의록에서 출입처 이름 대목. kr_official section=council.
export async function councilSection(ctx, q, days, limit, includeMinor = false) {
  const doc = await readFeed(ctx, 'council-minutes');
  if (!doc) return ['\n[지방의회 회의록] 아직 수집 전 — 미확인(매일 09:10)'];
  if (doc.broken) return ['\n[지방의회 회의록] 저장 형식 오류 — 미확인'];
  const c = (doc.checks ?? [])[0] ?? {};
  if (c.status === 'unset') return [`\n[지방의회 회의록] 미설정 — ${c.error ?? 'CLIK_API_KEY 없음'} (0건 아님)`];
  const from = new Date(ctx.now.getTime() - days * 86400000).toISOString();
  const base = (doc.items ?? []).filter((x) => String(x.firstSeen) >= from && matches(q, x.company, x.council, x.meeting, x.agenda, ...(x.snippets ?? [])));
  const rows = mergeSamePassage(base.filter((x) => includeMinor || x.tier !== 'C'));
  const folded = base.filter((x) => includeMinor || x.tier !== 'C').length - rows.length;
  // 12-12: council-minutes.yml 2회 연속 실패(12-12 09:10)인데 이 구역 머리는 12-11 결과만 — 결과 뒤 실패를 머리에
  const runNote = await runFailNote(ctx, 'council-minutes.yml', doc.generatedAt);
  const out = [`\n[지방의회 회의록 · 국회도서관 지방의정포털 · 확인 ${String(doc.generatedAt).slice(0, 16)}${ageNote(ctx, doc.generatedAt)} · 처음 본 날 최근 ${days}일] ${rows.length}건${folded ? `(같은 대목에 나온 출입처 ${folded}곳은 한 줄로 묶음)` : ''}`,
    ...(runNote ? [runNote] : []),
    `원천: ${c.source ?? '?'} ${c.status ?? '?'}(새 회의록 ${c.returned ?? 0}, 상세 ${c.opened ?? 0}${c.pending ? `, 남은 ${c.pending}` : ''}${c.error ? `, ${c.error}` : ''}${c.note ? `, ${c.note}` : ''})`];
  for (const x of rows.slice(0, limit).map((r) => ({ ...r, meeting: councilMeetingName(r.meeting) }))) {
    const d = String(x.date ?? '');
    out.push(`- ${x.tier} · ${d.slice(0, 4)}-${d.slice(4, 6)}-${d.slice(6, 8)} · ${x.council} ${x.meeting ?? ''} · ${x.company}${x.old ? ' · 옛 회의(늦게 공개 — 사건 낱말 있지만 C)' : ''}${x.outside ? ' · 공장 없는 지역(사건 낱말 있지만 C)' : ''}${x.agenda ? ` · 안건 ${cut(x.agenda, 80)}` : ''}`);
    for (const sn of (x.snippets ?? []).slice(0, 2)) out.push(`   대목: 「${clipText(sn, 300)}」`);
    out.push(`   원문: ${x.url || `회의록 번호 ${x.docid}(국회도서관 지방의정포털 검색)`}`);
  }
  // 12-13: 머리줄은 'N건'인데 limit 건만 보이고 끝나면 나머지가 없는 줄로 읽힌다(지방의회·국회 회의록·노조 성명 같음)
  if (rows.length > limit) out.push(`… 남은 ${rows.length - limit}건(limit을 늘리거나 company로 좁히기)`);
  const minor = base.filter((x) => !includeMinor && x.tier === 'C').length;
  if (minor) out.push(`(사건 낱말 없는 언급 ${minor}건 접음 — show_all=true)`);
  if (!rows.length) out.push('조건에 맞는 회의록 없음(첫 실행은 기준선, 조회 실패면 미확인).');
  out.push('   검증 상태: 지방의회 회의록(자동). 의원 질의는 주장 — 집행부 답변·회사 확인. 회의록은 회의 뒤 몇 주 늦게 공개');
  return out;
}

// 국회 회의록(assembly-minutes feed): 열린국회정보 위원회·국정감사 회의록 PDF에서 출입처 이름 대목(발언자·쪽). kr_official section=assembly.
export async function assemblySection(ctx, q, days, limit, includeMinor = false) {
  const doc = await readFeed(ctx, 'assembly-minutes');
  if (!doc) return ['\n[국회 회의록] 아직 수집 전 — 미확인(매일 09:50)'];
  if (doc.broken) return ['\n[국회 회의록] 저장 형식 오류 — 미확인'];
  const c = (doc.checks ?? [])[0] ?? {};
  if (c.status === 'unset') return [`\n[국회 회의록] 미설정 — ${c.error ?? 'ASSEMBLY_API_KEY 없음'} (0건 아님)`];
  const from = new Date(ctx.now.getTime() - days * 86400000).toISOString();
  const base = (doc.items ?? []).filter((x) => String(x.firstSeen) >= from && matches(q, x.company, x.committee, x.kind, x.meeting, x.agenda, ...(x.snippets ?? [])));
  const rows = base.filter((x) => includeMinor || x.tier !== 'C');
  const comms = (c.committees ?? []).map((n) => String(n).replace(/위원회$/, '')).join('·');
  const runNote = await runFailNote(ctx, 'assembly-minutes.yml', doc.generatedAt);
  const out = [`\n[국회 회의록 · 열린국회정보 위원회·국정감사 회의록 · 확인 ${String(doc.generatedAt).slice(0, 16)}${ageNote(ctx, doc.generatedAt)} · 처음 본 날 최근 ${days}일] ${rows.length}건`,
    ...(runNote ? [runNote] : []),
    `원천: ${c.source ?? '?'} ${c.status ?? '?'}(지켜보는 회의록 ${c.meetings ?? 0}, 새 ${c.returned ?? 0}, 읽음 ${c.read ?? 0}/${c.opened ?? 0}${c.pending ? `, 남은 ${c.pending} — 다음 실행` : ''}${c.notPosted ? `, 파일 아직 안 올라옴 ${c.notPosted}(날마다 다시 — 0건 아님)` : ''}${c.error ? `, ${c.error}` : ''})${comms ? ` · 위원회 ${comms}(소위 포함)` : ''}`];
  const ax = c.appendix;
  if (ax) out.push(`국정감사 서면질의·답변서(회의록 부록): 지켜보는 국정감사 회의 ${ax.meetings ?? 0}곳 중 부록 올라옴 ${ax.posted ?? 0}${ax.read ? ` · 이번에 읽음 ${ax.read}` : ''}${ax.pending ? ` · 남은 ${ax.pending} — 다음 실행` : ''}${(ax.posted ?? 0) === 0 ? ' — 아직 안 올라옴(0건 아님)' : ''}`);
  const rp = c.reports;
  if (rp) out.push(`국정감사 결과·처리결과보고서: 지켜보는 위원회 목록 ${rp.listed ?? 0}건${rp.baseline ? ` · 이번에 기준선 ${rp.baseline}` : ''} · 새 ${rp.new ?? 0}${rp.read ? ` · 읽음 ${rp.read}` : ''}${rp.waiting ? ` · 파일 아직 안 열림 ${rp.waiting}(날마다 다시)` : ''}${rp.pending ? ` · 남은 ${rp.pending} — 다음 실행` : ''}`);
  // 위원회 이름이 이미 '…위원회'로 끝나면 종류의 '위원회'를 되풀이하지 않는다(12-13 '조세소위원회 위원회 회의록').
  for (const x of rows.slice(0, limit).map((r) => (/위원회$/.test(String(r.committee ?? '').trim()) && /^위원회\s/.test(String(r.kind ?? '')) ? { ...r, kind: String(r.kind).replace(/^위원회\s+/, '') } : r))) {
    const d = String(x.date ?? '');
    out.push(`- ${x.tier} · ${d.slice(0, 4)}-${d.slice(4, 6)}-${d.slice(6, 8)} · ${x.committee} ${x.kind ?? ''} · ${x.company}${x.old ? ' · 옛 회의(늦게 읽음 — 사건 낱말 있지만 C)' : ''}${x.agenda ? ` · 안건 ${cut(x.agenda, 80)}` : ''}`);
    for (const sn of (x.snippets ?? []).slice(0, includeMinor ? 3 : 2)) out.push(`   대목: 「${clipText(sn, 360)}」`);
    out.push(`   원문: ${x.url ?? `회의록 ${x.pid}`}`);
  }
  if (rows.length > limit) out.push(`… 남은 ${rows.length - limit}건(limit을 늘리거나 company로 좁히기)`);
  if (base.length > rows.length) {
    const by = {};
    for (const x of base) if (x.tier === 'C') by[x.company] = (by[x.company] ?? 0) + 1;
    const top = Object.entries(by).sort((a, b) => b[1] - a[1]).slice(0, 8).map(([k, n]) => `${k} ${n}`).join('·');
    out.push(`(사건 낱말 없거나 옛 회의인 언급 ${base.length - rows.length}건 접음${top ? ` — ${top}` : ''} · show_all=true, company로 회사 하나)`);
  }
  if (!rows.length) out.push('조건에 맞는 회의록 대목 없음(조회 실패면 미확인).');
  out.push('   검증 상태: 국회 회의록 PDF(자동 글자 뽑기 — 줄바꿈 자리 띄어쓰기가 틀릴 수 있음). 의원 질의는 주장 — 정부 답변·회사 확인. 회의록은 회의 며칠 뒤 공개. 서면질의·답변서는 의원 서면 질문(주장)과 피감기관 서면 답변(기관 설명) — 쪽 일부는 그림·흐린 글자 인식이라 이름을 놓칠 수 있다');
  return out;
}

// 노조 성명·보도자료(union-notices feed): 금속노조·화섬식품노조 공개 게시판 새 글에 출입처 이름. kr_official labor 구역 아래.
export async function unionSection(ctx, q, days, limit, includeMinor = false) {
  const doc = await readFeed(ctx, 'union-notices');
  if (!doc) return ['\n[노조 성명·보도자료] 아직 수집 전 — 미확인(매일 09:30·12:30·15:30·18:30·21:30)'];
  if (doc.broken) return ['\n[노조 성명·보도자료] 저장 형식 오류 — 미확인'];
  const from = new Date(ctx.now.getTime() - days * 86400000).toISOString();
  const base = (doc.posts ?? []).filter((x) => String(x.firstSeen) >= from && matches(q, x.company, x.title, x.board, x.excerpt, ...(x.companies ?? [])));
  const rows = base.filter((x) => includeMinor || x.tier !== 'C');
  const runNote = await runFailNote(ctx, 'union-notices.yml', doc.generatedAt);
  const out = [`\n[노조 성명·보도자료 · 금속노조·화섬식품노조 공개 게시판 · 확인 ${String(doc.generatedAt).slice(0, 16)}${ageNote(ctx, doc.generatedAt)} · 최근 ${days}일] ${rows.length}건`,
    ...(runNote ? [runNote] : []),
    `원천: ${(doc.checks ?? []).map((c) => `${c.source} ${c.status}${c.error ? `(${c.error})` : ''}${c.note ? `(${c.note})` : ''}`).join(' · ')}`];
  for (const x of rows.slice(0, limit)) {
    out.push(`- ${x.tier} · ${String(x.date ?? x.firstSeen ?? '').slice(0, 16).replace('T', ' ')} · ${x.board} · 「${x.title}」 · 출입처 ${(x.companies ?? [x.company]).join('·')}${x.inTitle ? '' : '(본문에만)'}`);
    if (x.excerpt) out.push(`   앞부분: 「${clipText(x.excerpt, 220)}」`);
    out.push(`   원문: ${x.url}`);
  }
  if (rows.length > limit) out.push(`… 남은 ${rows.length - limit}건(limit을 늘리거나 company로 좁히기)`);
  const follow = base.filter((x) => x.tier === 'C' && x.followOf).length;
  if (base.length > rows.length) out.push(`(${follow ? `같은 행사 뒤 글(취재요청 → 보도자료) ${follow}건 · ` : ''}이름이 본문에만 있고 사건 낱말 없는 글 ${base.length - rows.length - follow}건 접음)`);
  if (!rows.length) out.push('조건에 맞는 글 없음(첫 실행은 기준선, 조회 실패면 미확인).');
  out.push('   검증 상태: 노조 공개 발표(자동). 한쪽 주장 — 회사 입장·사실관계(사고 경위·교섭 일정·매각 조건) 확인');
  return out;
}

// 지난 노동쟁의 조정·중재 회의(A)인가(11-04 조정 결과 확인): radar_today가 회의 다음 날 09시 B로 다시 올리는 대상.
// radar_today(digest.mjs)와 kr_official 노동위 구역이 같은 기준을 쓴다.
export const mediationPast = (n, todayKst) => n?.tier === 'A' && /조정|중재/.test(`${n.caseNo ?? ''} ${n.meeting ?? ''}`) && String(n.day ?? '') < todayKst;

// 12-22: 현대위아 경남지노위 2026조정67 1차 조정회의(12-21) 결과 확인이 '결과는 공개 일정에 나오지 않음'만 적었는데, 같은 사건 2차 조정회의(12-30)가
// 이미 일정에 올라 있었다 — 조정이 끝나지 않고 이어진다는 공개 신호다. 같은 위원회·같은 사건 번호의 뒤 회의를 찾아 적는다(결과는 여전히 노사 확인)
export function laterMeeting(n, notices) {
  const same = (x) => x !== n && x?.caseNo === n?.caseNo && (x?.commission ?? x?.commissionName) === (n?.commission ?? n?.commissionName);
  return (notices ?? []).filter((x) => same(x) && `${x.day ?? ''} ${x.time ?? ''}` > `${n.day ?? ''} ${n.time ?? ''}`)
    .sort((a, b) => `${a.day} ${a.time}`.localeCompare(`${b.day} ${b.time}`))[0] ?? null;
}
export const laterMeetingNote = (m) => m ? ` · 같은 사건 다음 회의(${m.meeting ?? '회의'} ${m.day}${m.time ? ` ${m.time}` : ''})가 일정에 올라 있음 — 조정이 끝나지 않고 이어지는 것으로 보임(일정으로 본 추정, 결과는 노사 확인)` : '';

// 지난 조정 회의마다 결과 확인을 올렸는지(11-11 주간 점검: LG화학 11-04 조정회의의 결과 확인이 화면에 없었는데 이유가 안 보였다 —
// 원래 회의를 킬하면 결과 확인을 올리지 않는다). fb: item_id → 마지막 판정 행(null이면 판정 기록 조회 실패).
export function mediationFollowupLine(n, fb, notices = []) {
  const next = new Date(Date.parse(`${n.day}T00:00:00Z`) + 86400000).toISOString().slice(5, 10);
  const own = fb?.get(n.id);
  const res = fb?.get(`${n.id}:result`);
  // 12-19: 같은 사건 앞선 회의를 킬했으면 radar_today도 이 회의와 결과 확인을 안 올린다(digest.mjs laborPriorIds)
  const base = /^(labor:[^:]+:[^:]+):\d{4}-\d{2}-\d{2}$/.exec(String(n.id ?? ''))?.[1];
  const priorKill = base && fb ? (Array.isArray(n.prior) ? n.prior : []).map((d) => [d, fb.get(`${base}:${d}`)]).find(([, r]) => r?.verdict === '킬') : null;
  const said = (r) => `${r.verdict}${Number.isFinite(Date.parse(r.created_at ?? '')) ? ` ${kstMD(Date.parse(r.created_at))}` : ''}${r.reason ? ` '${String(r.reason).slice(0, 50)}'` : ''}`;
  const state = !fb ? '판정 기록 조회 실패 — 결과 확인을 올렸는지 미확인'
    : own?.verdict === '킬' ? `결과 확인 안 올림 — 원래 회의를 킬함(${said(own)})`
      : priorKill ? `결과 확인 안 올림 — 같은 사건 앞선 회의(${String(priorKill[0]).slice(5)})를 킬함(${said(priorKill[1])})`
      : `결과 확인 B를 ${next} 09:00 날짜로 올림(radar_today 창 안일 때 보임, 회의일 이후 보도만 대조)${res ? ` · 결과 확인 판정 ${said(res)}` : ''}`;
  return `  ${n.day} ${n.time ?? ''} · ${n.company} · ${n.commissionName ?? ''} ${n.meeting ?? ''} · 사건 ${n.caseNo} — ${state}${laterMeetingNote(laterMeeting(n, notices))}`;
}

// 노동위원회 회의(kr-labor feed): 중앙·지방 14곳 첫 화면 '오늘 회의'의 사건명 앞 당사자가 출입처인 것. Shown under kr_official.
// 통합환경허가 정보공개(ieps-permits feed, 11-21): 국립환경과학원 통합환경허가시스템 '정보공개 > 통합허가' 게시판의 출입처 사업장 글.
// 변경허가는 설비·공정 변경의 공식 기록(B) — 게시가 허가 뒤 늦을 수 있어 허가일·내용은 검토 결과서 원문으로 본다.
export async function iepsSection(ctx, q, days, limit) {
  const doc = await readFeed(ctx, 'ieps-permits');
  if (!doc) return ['\n[통합환경허가 정보공개] 아직 수집 전 — 미확인(평일 13:40)'];
  if (doc.broken) return ['\n[통합환경허가 정보공개] 저장 결과 형식 오류 — 미확인'];
  const c = (doc.checks ?? [])[0] ?? {};
  const from = new Date(ctx.now.getTime() - days * 86400000).toISOString().slice(0, 10);
  const rows = (doc.items ?? []).filter((x) => String(x.date ?? '') >= from && matches(q, x.company, x.site, x.industry, x.kind));
  const n = (k) => rows.filter((x) => String(x.kind).startsWith(k)).length;
  const runNote = await runFailNote(ctx, 'ieps-permits.yml', doc.generatedAt);
  const out = [`\n[통합환경허가 정보공개 · 국립환경과학원 게시판(통합허가) · 확인 ${String(doc.generatedAt).slice(0, 16)}${ageNote(ctx, doc.generatedAt)}] 게시 최근 ${days}일 출입처 글 ${rows.length}건(변경허가 ${n('변경')} · 통합허가 ${n('통합')})`,
    ...(runNote ? [runNote] : []),
    `원천: ${c.source ?? '통합환경허가 정보공개(게시판)'} ${c.status ?? '?'}(목록 ${c.returned ?? 0}줄·${c.pages ?? 0}쪽${c.error ? `, ${c.error}` : ''})`,
    ...(doc.rules ?? []).map((r) => `규칙: ${r}`)];
  // 지난 글 채우기(11-21): 회사 이름 검색 첫 쪽으로 출입처 사업장의 옛 허가 글을 기준선으로 넣는다 — 진행·멈춤을 보여 준다
  const bf = doc.backfill;
  if (bf && Number.isFinite(bf.total)) out.push(`지난 글 채우기(회사 이름 검색 첫 쪽, 기준선·알림 없음): ${bf.total}곳 중 ${(bf.doneNames ?? []).length}곳 검색 · 채운 글 ${bf.filled ?? 0}건`
    + `${bf.error ? ` · 멈춤: ${bf.error}` : ''}${bf.done ? ' · 다 채움' : ' · 평일 실행마다 10곳'}`);
  const older = (doc.items ?? []).filter((x) => String(x.date ?? '') < from && matches(q, x.company, x.site, x.industry, x.kind)).length;
  // 보관은 2년(게시판 2025-07 개설) — 최대 days에서도 옛 글이 남으면 그렇게 적는다(11-21: days=400 화면이 'days=400으로 보기'라고 했다)
  if (older) out.push(days < 730 ? `(게시 ${days}일보다 옛 출입처 글 ${older}건 더 — days=730으로 보기)` : `(게시 ${days}일보다 옛 출입처 글 ${older}건 — 보관 2년 밖)`);
  for (const x of rows.slice(0, limit)) {
    out.push(`- ${x.tier} · 게시 ${x.date} · ${x.kind}${x.industry ? `(${x.industry})` : ''} · ${x.company}${x.related ? '(관련 기업)' : ''} · ${x.site}${x.no ? ` · 허가번호 ${x.no}` : ''}${x.backfill ? ' [기준선·검색 채움]' : x.baseline ? ' [기준선]' : String(x.firstSeen ?? '') === String(doc.generatedAt) ? ' [신규]' : ''}`);
    if ((x.history ?? []).length) out.push(`   허가 이력(검토 결과서): ${x.history.slice(0, 6).map(([d, k]) => `${d} ${k}`).join(', ')}`);
    if ((x.changes ?? []).length) out.push(`   변경 항목(검토 결과서 앞쪽, 자동 추출): ${x.changes.slice(0, 5).join(' / ')}`);
    if (x.pdfError) out.push(`   검토 결과서 못 읽음(${x.pdfError}) — 원문에서 확인`);
    if ((x.files ?? []).length) out.push(`   첨부: ${x.files.slice(0, 3).join(' · ')}`);
    out.push(`   원문: ${x.url}`);
  }
  if (rows.length > limit) out.push(`… 남은 ${rows.length - limit}건(company 낱말로 좁히기)`);
  if (!rows.length) out.push('조건에 맞는 출입처 글 없음(조회 실패면 미확인).');
  out.push('   검증 상태: 국립환경과학원 공개 게시판(자동). 게시는 허가 뒤 늦을 수 있다 — 허가일·변경 내용·생산 규모는 검토 결과서 원문과 회사·지방환경청으로 확인');
  return out;
}

// 나라장터 부정당제재(procurement-sanctions feed, 11-29): 출입처 사업자번호로 조회한 '지금 유효한' 입찰참가자격 제한 줄. 응답 칸 이름을
// 문서로 확인하지 못해 받은 칸을 그대로 보여 준다. 0줄은 '지금 걸린 제재 없음'(과거 이력 아님).
// 12-22: 같은 곳이 실행마다 미확인으로 남으면(12-18부터 폭스바겐그룹코리아·현대위아 ConnectionError) 얼마나 오래 못 봤는지가
// 판단에 필요하다 — 연속 실패 횟수(2회 이상)와 마지막 정상 조회일을 붙인다. API를 부르지 않은 곳(사업자번호 없음 등)은 그대로
export function uncheckedSince(x) {
  const parts = [];
  if (Number(x.failStreak) >= 2) parts.push(`${x.failStreak}회 연속`);
  if (x.bizno && x.checkedAt) parts.push(`마지막 정상 조회 ${String(x.checkedAt).slice(0, 10)}`);
  else if (x.bizno) parts.push('정상 조회 기록 없음');
  return parts.length ? ` · ${parts.join(' · ')}` : '';
}

export async function sanctionSection(ctx, q, days, limit) {
  const doc = await readFeed(ctx, 'procurement-sanctions');
  if (!doc) return ['\n[나라장터 부정당제재] 아직 수집 전 — 미확인(평일 11:20)'];
  if (doc.broken) return ['\n[나라장터 부정당제재] 저장 결과 형식 오류 — 미확인'];
  const c = (doc.checks ?? [])[0] ?? {};
  const all = (doc.companies ?? []).filter((x) => matches(q, x.name, ...(x.names ?? [])));
  const unchecked = all.filter((x) => x.status !== 'ok');
  const live = all.filter((x) => (x.rows ?? []).length);
  const nRows = live.reduce((n, x) => n + x.rows.filter((r) => !r.missing).length, 0);
  const show = (row, bizno) => Object.entries(row ?? {}).filter(([, v]) => !(bizno && String(v).replace(/\D/g, '') === bizno))
    .map(([k, v]) => `${k}=${String(v).slice(0, 80)}`).join(' · ');
  const runNote = await runFailNote(ctx, 'g2b-sanctions.yml', doc.generatedAt);
  const out = [`\n[나라장터 부정당제재 · 출입처 사업자번호 조회(지금 유효한 입찰참가자격 제한만) · 확인 ${String(doc.generatedAt).slice(0, 16)}${ageNote(ctx, doc.generatedAt)}]`
    + ` 지금 제재 줄이 있는 곳 ${live.length}곳(${nRows}줄)${q ? ` — "${q}"` : ''}`,
    ...(runNote ? [runNote] : []),
    `원천: ${c.source ?? '나라장터 부정당제재업체'} ${c.status ?? '?'}(조회 ${c.ok ?? 0}/${c.of ?? 0}곳 정상${c.errors ? ` · 실패 ${Object.entries(c.errors).map(([k, n]) => `${k} ×${n}`).join(', ')}` : ''})`
      + `${(doc.fields ?? []).length ? ` · 받은 칸 ${doc.fields.join(', ')}` : ' · 받은 칸 없음(줄이 한 번도 안 왔다)'}`,
    ...(doc.checks ?? []).slice(1).map((x) => `원천: ${x.source} ${x.status}${x.error ? `(${x.error})` : ''} — 지난 값으로 조회`)];
  if (unchecked.length) out.push(`미확인(0건 아님) ${unchecked.length}곳: ${unchecked.slice(0, 12).map((x) => `${x.name}(${x.status}${uncheckedSince(x)})`).join(', ')}${unchecked.length > 12 ? ` 외 ${unchecked.length - 12}` : ''}`);
  out.push(...(doc.rules ?? []).map((r) => `규칙: ${r}`));
  for (const x of live.slice(0, limit)) {
    for (const r of x.rows) {
      out.push(`- ${x.related ? 'C' : 'A'} · ${x.name}${x.related ? '(관련 기업)' : ''} · 처음 본 날 ${String(r.firstSeen ?? '').slice(0, 10)}${r.baseline ? ' [감시 첫 조회 때 이미 있음]' : ''}`
        + `${r.changedAt ? ` · 바뀜 ${String(r.changedAt).slice(0, 10)}` : ''}${r.missing ? ' · 이번 조회에 없음(한 번 더 없으면 사라짐 알림)' : ''}`);
      out.push(`   ${show(r.row, x.bizno)}`);
    }
  }
  if (live.length > limit) out.push(`… 남은 ${live.length - limit}곳(company 낱말로 좁히기)`);
  const from = new Date(ctx.now.getTime() - days * 86400000).toISOString();
  const ev = (doc.events ?? []).filter((e) => Date.parse(e.detectedAt) >= Date.parse(from) && matches(q, e.company));
  out.push(`- 최근 ${days}일 변화 ${ev.length}건(새 줄·바뀜·사라짐)`);
  for (const e of ev.slice(-limit).reverse()) out.push(`  ${e.tier} · ${String(e.detectedAt).slice(0, 16)} · ${e.kind} · ${e.text}`);
  if (!live.length && !ev.length) out.push(unchecked.length ? '조회된 곳에는 지금 유효한 제재 없음 — 미확인 곳은 0건 아님.' : '조회한 출입처 모두 지금 유효한 제재 없음(과거 이력은 이 API로 못 본다).');
  out.push('   검증 상태: 조달청 공개 API(자동). 제재 기관·사유·기간·근거 법은 나라장터 \'부정당제재업체\' 화면과 제재 기관 처분 공고로 확인하고, 회사에 처분 시점·가처분 여부를 묻는다');
  return out;
}

export async function laborSection(ctx, q, days, limit) {
  const doc = await readFeed(ctx, 'kr-labor');
  if (!doc) return ['\n[노동위 회의(조정·심판)] 결과 없음 — 미확인(평일 08:20 실행 확인)'];
  if (doc.broken) return ['\n[노동위 회의(조정·심판)] 저장 형식 오류 — 미확인'];
  const checks = doc.checks ?? [];
  const failed = checks.filter((c) => c.status === 'failed');
  const partial = checks.filter((c) => c.status === 'partial');
  const capped = checks.filter((c) => c.note);
  const c = doc.counts ?? {};
  const short = (x) => x.source.replace(/지방노동위원회$/, '지노위').replace(/^중앙노동위원회$/, '중노위');
  // 12-17: 못 읽은 회의 상세가 어떻게 실패했는지(수집기 detailFails — HTTP 상태·예외 이름·칸 꼴 1/0)와 몇 번째인지 — 원천 오류인지 읽기 규칙 문제인지 가른다
  const fails = Object.values(doc.detailFails ?? {}).filter((f) => f && typeof f === 'object');
  const failWhy = (cname) => {
    const mine = fails.filter((f) => f.commission === cname);
    if (!mine.length) return '';
    const kinds = {};
    for (const f of mine) kinds[String(f.how ?? '?').slice(0, 40)] = Math.max(kinds[String(f.how ?? '?').slice(0, 40)] ?? 0, Number(f.n) || 0);
    return ` — ${Object.entries(kinds).map(([how, n]) => `${how} ${n}회째`).join(', ')}`;
  };
  const runNote = await runFailNote(ctx, 'kr-labor.yml', doc.generatedAt);
  const out = [`\n[노동위 회의(조정·심판) · 출입처가 사건 당사자 · 확인 ${String(doc.generatedAt).slice(0, 16)}${ageNote(ctx, doc.generatedAt)}]`,
    ...(runNote ? [runNote] : []),
    `원천: 노동위원회 ${checks.length - failed.length - partial.length}/${checks.length}곳 정상 · 이번 실행 첫 화면 회의 ${c.meetings ?? '?'}건 · 오늘 읽은 회의 상세 ${c.details ?? '?'}건(사건 ${c.cases ?? '?'}, 조정 ${c['조정 사건'] ?? '?'})`
      + `${failed.length ? ` · 미확인(0건 아님): ${failed.map((x) => x.source).join(', ')}` : ''}`
      + `${partial.length ? ` · 일부 미확인: ${partial.map((x) => `${short(x)}(${x.error ?? '상세 일부 실패'}${failWhy(x.source)})`).join(', ')}` : ''}`
      + `${capped.length ? ` · 첫 화면 5건 상한(뒤 회의 빠졌을 수 있음): ${capped.map(short).join(', ')}` : ''}`
      // 12-17: 여러 실행 연속으로 안 열리는 회의 상세(원천 쪽 오류로 따로 둔 것) — 그 회의 사건은 미확인
      + `${checks.some((x) => Number(x.stuck) > 0) ? ` · 원천에서 계속 안 열리는 회의 상세(그 회의 사건 미확인): ${checks.filter((x) => Number(x.stuck) > 0).map((x) => `${short(x)} ${x.stuck}건`).join(', ')}` : ''}`];
  const cal = doc.calendar;
  const sname = (x) => short({ source: x });
  out.push(!cal || cal.status === 'unset' ? '달력(기자 컴퓨터 브라우저 수집): 없음 — 첫 화면 칸(오늘 회의, 위원회마다 5건 상한)만 읽음'
    : `달력(기자 컴퓨터 브라우저 수집 ${Number.isFinite(Date.parse(cal.fetchedAt)) ? `${new Date(Date.parse(cal.fetchedAt) + 9 * 3600000).toISOString().slice(5, 16).replace('T', ' ')} KST` : '?'}): 오늘부터 ${cal.ahead}일 회의 ${cal.meetings}건 · 이번 실행 미리 읽은 회의 ${c.ahead ?? 0}건`
      + `${cal.left ? ` · 다음 실행에 남김 ${cal.left}건` : ''}`
      + `${(cal.missing ?? []).length ? ` · 달력 미확인: ${cal.missing.map(sname).join(', ')}` : ''}`
      + `${(cal.stale ?? []).length ? ` · 30시간 넘은 달력: ${cal.stale.map(sname).join(', ')}` : ''}`);
  out.push(...(doc.rules ?? []).map((r) => `규칙: ${r}`));
  const from = new Date(ctx.now.getTime() - days * 86400000).toISOString();
  const todayKst = new Date(ctx.now.getTime() + 9 * 3600000).toISOString().slice(0, 10);
  // 앞으로 열릴 출입처 회의(11-04, 달력 수집): 날짜 순 — 아침 발제 '이번 주 노동위 일정'에 옮긴다
  // 12-19: 「이행강제금 부과회의」(충북지노위 LG화학 부당해고 사건)가 여느 심판회의처럼 사건명만 나왔다 — 수집기 이벤트 글(kr_labor_watch FINE_NOTE)처럼
  // 앞서 구제명령이 났다는 뜻을 이 화면 줄에도 붙인다(근로기준법 제33조: 구제명령을 기한 안에 이행하지 않은 사용자에게 매김)
  const fine = (n) => (/이행강제금/.test(String(n.meeting ?? '')) ? ' · 이행강제금 회의 — 앞서 노동위 구제명령이 났고 사용자의 기한 안 이행 여부를 다루는 절차(근로기준법 제33조). 구제명령 내용·불이행 여부·부과 결정은 위원회·회사 확인' : '');
  const ahead = (doc.notices ?? []).filter((n) => String(n.day) >= todayKst && matches(q, n.company, n.caseName, n.commissionName))
    .sort((a, b) => `${a.day} ${a.time}`.localeCompare(`${b.day} ${b.time}`));
  if (ahead.length) {
    out.push(`- 앞으로 열릴 출입처 회의(오늘 포함, 달력·첫 화면) ${ahead.length}건 — 미뤄지거나 취소될 수 있음`);
    for (const n of ahead.slice(0, limit)) out.push(`  ${n.day} ${n.time} · ${n.tier} · ${n.company} · ${n.commissionName} ${n.meeting} · 사건 ${n.caseNo} 「${n.caseName}」${fine(n)}`);
    // 12-13: limit에서 잘린 앞날 회의가 말없이 빠지던 것 — 아래 '최근 N일' 목록처럼 남은 수를 적는다
    if (ahead.length > limit) out.push(`  … 남은 ${ahead.length - limit}건(company 낱말로 좁히기)`);
  }
  const rows = (doc.notices ?? []).filter((n) => String(n.firstSeen) >= from && matches(q, n.company, n.caseName, n.commissionName));
  // 12-20: 이 목록은 레이더가 처음 본 날로 거른다 — '최근 14일'이라고만 쓰면 12-29 예정 회의가 왜 '최근'에 있는지 읽히지 않았다(지방의회 구역처럼 기준을 적음)
  out.push(`- 출입처 사건 · 처음 본 날 최근 ${days}일 ${rows.length}건${rows.some((n) => String(n.day) > todayKst) ? '(앞으로 열릴 회의 포함 — 회의일 뒤 (예정))' : ''}`);
  for (const n of rows.slice(0, limit)) {
    out.push(`  ${n.tier} · ${n.day} ${n.time}${n.day > todayKst ? '(예정)' : ''} · ${n.company} · ${n.commissionName} ${n.meeting} · 사건 ${n.caseNo} 「${n.caseName}」`
      + `${(n.prior ?? []).length ? ` · 같은 사건 앞선 회의 ${n.prior.map((d) => String(d).slice(5)).join(', ')}` : ''}${fine(n)}`);
    out.push(`     원문: ${n.url}`);
  }
  if (rows.length > limit) out.push(`  … 남은 ${rows.length - limit}건(company 낱말로 좁히기)`);
  // 지난 조정·중재 회의의 결과 확인 상태(11-11): 회의일 기준 최근 N일
  const fromDay = new Date(ctx.now.getTime() + 9 * 3600000 - days * 86400000).toISOString().slice(0, 10);
  const past = (doc.notices ?? []).filter((n) => mediationPast(n, todayKst) && String(n.day) >= fromDay && matches(q, n.company, n.caseName, n.commissionName))
    .sort((a, b) => `${b.day} ${b.time}`.localeCompare(`${a.day} ${a.time}`));
  if (past.length) {
    const fb = await storeOp(ctx, 'feedback.latest', {}).then(({ rows: r }) => new Map((r ?? []).map((x) => [x.item_id, x]))).catch(() => null);
    out.push(`- 지난 조정·중재 회의 결과 확인 · 회의일 최근 ${days}일 ${past.length}건 — 조정 중지(쟁의권)·성립·연장은 공개 일정에 안 나와 다음 날 B로 다시 올림`);
    for (const n of past.slice(0, limit)) out.push(mediationFollowupLine(n, fb, doc.notices));
    if (past.length > limit) out.push(`  … 남은 ${past.length - limit}건`);
  }
  out.push('   검증 상태: 노동위원회 공개 회의 일정(자동). 사건명은 신청 주장 — 조정 중지·성립, 인정·기각 결정과 신청 내용은 위원회·노사 확인. 같은 사건이 여러 회의일에 다시 나올 수 있다');
  return out;
}

// 지자체 공고 첨부(hwpx·hwp·pdf)에서 뽑은 '항목: 값'(사업명·공사기간·위치·발주자/시공자·규모·공사비·착공일). 파일 여럿이면 앞의 값을 쓴다.
export function attachmentOutline(x, keys = ['사업명', '공사기간', '착공일', '위치', '발주자/시공자', '발주자', '시공자', '규모', '공사비', '설계자', '감리자']) {
  const facts = {};
  for (const a of x?.attachments ?? []) for (const [k, v] of Object.entries(a.facts ?? {})) if (!(k in facts)) facts[k] = v;
  return keys.filter((k) => facts[k]).map((k) => `${k} ${facts[k]}`).join(' · ');
}

// Stack monitoring of beat plants (kr-stacks feed, 굴뚝 자동측정 TMS): which plants have stacks that stopped, and recent events.
// 굴뚝 측정이 마지막으로 보인 실행(사업장 lastSeen 가운데 가장 늦은 것)과, 그보다 오래되면 '지금 상태'로 읽지 않는 시간(실행 3시간 × 2)
export const STACK_STALE_MS = 6 * 3600000;
// 측정기 쪽 상태 글자(수집기 kr_stack_watch.INSTRUMENT_STATUS와 같음) — 설비 멈춤 근거가 아니다
export const STACK_INSTRUMENT_STATUS = new Set(['보수중', '기기점검', '미수신', '측정자료확인중']);
export function stackLastGood(doc) {
  return (doc?.sites ?? []).map((s) => String(s.lastSeen ?? '')).filter(Boolean).sort().at(-1) ?? null;
}
export async function stacksSection(ctx, q, days, limit) {
  const doc = await readFeed(ctx, 'kr-stacks');
  if (!doc) return ['\n[굴뚝 측정(공장 가동 신호)] 결과 없음 — 미확인(3시간마다 실행 확인)'];
  if (doc.broken) return ['\n[굴뚝 측정(공장 가동 신호)] 저장 형식 오류 — 미확인'];
  const sites = (doc.sites ?? []).filter((s) => matches(q, s.company, s.name, s.area));
  const stacks = sites.reduce((n, s) => n + Object.keys(s.stacks ?? {}).length, 0);
  const obsOf = (s) => Math.max(0, ...Object.values(s.stacks ?? {}).map((st) => (st.obs ?? []).length));
  const runNote = await runFailNote(ctx, 'kr-stacks.yml', doc.generatedAt);
  const out = [`\n[굴뚝 측정(공장 가동 신호) · 출입처 사업장 ${sites.length}곳 · 배출구 ${stacks}개 · 확인 ${String(doc.generatedAt).slice(0, 16)}${ageNote(ctx, doc.generatedAt)}]`,
    ...(runNote ? [runNote] : []),
    `원천: ${(doc.checks ?? []).map((c) => `${c.source} ${c.status}(${c.returned ?? 0}${c.terms ? `, 검색 ${c.terms}` : ''}${c.error ? `, ${c.error}` : ''})`).join(' · ')} · 기준선 ${String(doc.baselineSince ?? '').slice(0, 10)}`,
    ...(doc.rules ?? []).map((r) => `규칙: ${r}`),
    // 화면 쪽 규칙(수집기 규칙 글에는 없다 — 수집기를 바꾸면 push 실행이 굴뚝 조회를 한 번 더 하고 '연달아 N번' 셈이 당겨진다)
    "규칙(레이더 화면, 11-23): 위 등급 상한에 더해, 같은 배출구·같은 물질이 최근 7일 따로 시작한 초과(시작 측정이 다른 것 — 처음·지속·장기 단계는 한 번으로) 4번 이상이면 radar_today에 B '배출허용기준 되풀이 초과' 한 줄로 올린다(한 번씩은 C 그대로). 같은 사업장 참고(C) 줄이 셋 이상이면 radar_today에서 사업장마다 한 줄로 묶는다(초과·멈춤 따로) — 하나씩은 이 화면."];
  // 정기보수 메모(기자 판정, 11-08): 이 기간 이 사업장의 멈춤·빠짐 신호는 radar_today에서 C로 접는다 — 여기에는 그대로 보인다
  const memo = await storeOp(ctx, 'feedback.latest', {}).then(({ rows }) => maintenanceMemo(rows)).catch(() => new Map());
  const nowMs = ctx.now.getTime();
  const live = [...memo.entries()].filter(([key, m]) => m.until >= nowMs && (!q || matches(q, key)));
  if (live.length) {
    out.push(`- 정기보수 메모(기자 판정 — 이 기간 멈춤·빠짐 신호는 레이더에서 접음) ${live.length}곳: `
      + live.map(([key, m]) => `${key.split(':').slice(1).join(':')} ${kstMD(m.at)} '${m.reason}' → ${kstMD(m.until)}까지`).join(' · '));
  }
  // 12-13: '지금 멈춤' 목록에 측정기 쪽 상태 글자('기기점검' 등) 배출구까지 멈춤으로 셌다(세아창원특수강 5·400번 모두 '기기점검') — 규칙상 판단 안 하는 상태라
  // 멈춤 수에서 빼고, 그런 배출구로만 값이 낮은 사업장은 따로 한 줄로 적는다
  const instr = (s, c) => STACK_INSTRUMENT_STATUS.has(s.stacks?.[c]?.status?.[0]);
  const realStops = (s) => (s.stopped ?? []).filter((c) => !instr(s, c));
  const instStops = (s) => (s.stopped ?? []).filter((c) => instr(s, c));
  const instNote = (s) => `측정기 쪽 상태라 멈춤에서 뺀 배출구 ${instStops(s).length}개(${instStops(s).slice(0, 6).map((c) => `${c}번 '${s.stacks[c].status[0]}'`).join(', ')})`;
  const down = sites.filter((s) => realStops(s).length)
    .map((s) => (instStops(s).length ? { ...s, stopped: realStops(s), note: [instNote(s), s.note].filter(Boolean).join(' · ') } : s))
    .sort((a, b) => (b.stopped.length / Math.max(1, b.meaningful ?? 1)) - (a.stopped.length / Math.max(1, a.meaningful ?? 1)));
  const instOnly = sites.filter((s) => (s.stopped ?? []).length && !realStops(s).length);
  // 11-29: 원천이 끊긴 실행(11-28부터 사업장 0곳)에도 '지금 멈춤'이 마지막 성공 측정 그대로 남아 '지금'처럼 읽혔다 — 그 사실을 머리에 적는다
  const lastGood = stackLastGood(doc);
  const staleNow = doc.status === 'failed' || (lastGood && nowMs - Date.parse(lastGood) > STACK_STALE_MS);
  out.push(`- 지금 멈춤으로 판단한 배출구가 있는 사업장 ${down.length}곳(관측 6번 전 사업장은 판단 안 함)`
    + (staleNow && down.length ? ` — ⚠ 이번 조회 실패·측정 줄 없음: 아래는 마지막으로 측정이 보인 실행(${lastGood && Number.isFinite(Date.parse(lastGood)) ? new Date(Date.parse(lastGood) + 9 * 3600000).toISOString().slice(5, 16).replace('T', ' ') : '시각 미상'}) 기준이라 지금 상태는 미확인` : ''));
  for (const s of down.slice(0, limit)) {
    // 12-20: 광양제철소가 '멈춤 10개'인데 자세한 줄 8개만 보이고 나머지 2개는 말없이 빠졌다 — 남은 번호를 붙인다
    out.push(`  ${s.company} · ${s.name}(${s.area ?? '지역 미상'}) · 평소 움직이던 배출구 ${s.meaningful ?? '?'}개 중 멈춤 ${s.stopped.length}개: ${s.stopped.slice(0, 8).map((c) => `${c}번(측정 ${s.stacks?.[c]?.lastDt ?? '?'}${s.stacks?.[c]?.stoppedSince ? `, 멈춤 ${s.stacks[c].stoppedSince}부터${s.stacks[c].longStopFor ? '·사흘 넘음' : ''}` : ''}${s.stacks?.[c]?.status ? `, 상태 '${s.stacks[c].status[0]}'` : ''}${s.stacks?.[c]?.stopLog?.length ? `, 앞선 멈춤 ${s.stacks[c].stopLog.length}번(마지막 ${String(s.stacks[c].stopLog.at(-1)[0]).slice(5, 16)}~${String(s.stacks[c].stopLog.at(-1)[1]).slice(5, 16)})` : ''})`).join(', ')}${s.stopped.length > 8 ? ` 외 ${s.stopped.length - 8}개(${s.stopped.slice(8).map((c) => `${c}번`).join(', ')})` : ''}${s.note ? ` · ⓘ ${s.note}` : ''}`
      // 12-13: 사업장이 통째로 목록에서 빠진 실행에도 멈춤 줄은 마지막 측정 그대로 남는다(LG화학 청주공장 측정 13:30, 다른 곳 22:30) — '지금'이 아님을 적는다
      + `${(s.missingRuns ?? 0) > 0 ? ` · ⚠ 사업장이 지금 목록에서 빠져 있음(연속 ${s.missingRuns}번) — 위 측정은 마지막으로 보인 실행 기준, 지금 상태는 미확인` : ''}`);
  }
  if (down.length > limit) out.push(`  … 남은 ${down.length - limit}곳(company 낱말로 좁히기)`);
  const young = sites.filter((s) => obsOf(s) < 6).length;
  if (young) out.push(`  (관측이 아직 6번이 안 된 사업장 ${young}곳 — 판단 전)`);
  if (instOnly.length) {
    out.push(`  (측정기 쪽 상태 글자로만 값이 낮은 사업장 ${instOnly.length}곳 — 멈춤 판단 안 함: ${instOnly.slice(0, limit).map((s) => `${s.company} ${s.name} ${instStops(s).slice(0, 6).map((c) => `${c}번 '${s.stacks[c].status[0]}'`).join(', ')}`).join(' · ')}${instOnly.length > limit ? ` 외 ${instOnly.length - limit}곳` : ''})`);
  }
  // 측정값 칸의 상태 글자(사업장이 보낸 것): 가동중지·보수중은 설비 멈춤, 기기점검·미수신·측정자료확인중은 측정 쪽 사정(11-03 탐침 113)
  const tally = {};
  const bySite = [];
  for (const s of sites) {
    const own = {};
    for (const st of Object.values(s.stacks ?? {})) {
      const k = st.status?.[0];
      if (!k) continue;
      tally[k] = (tally[k] ?? 0) + 1;
      own[k] = (own[k] ?? 0) + 1;
    }
    // 시설 멈춤 신고(가동중지)가 많은 순, 같으면 측정기 보수중 순(11-03: 보수중은 측정기 상태로 바로잡음)
    const halt = (own['가동중지'] ?? 0) * 1000 + (own['보수중'] ?? 0);
    if (halt) bySite.push([halt, s, own]);
  }
  if (Object.keys(tally).length) {
    out.push(`- 측정값 대신 상태 글자가 온 배출구: ${Object.entries(tally).sort((a, b) => b[1] - a[1]).map(([k, n]) => `${k} ${n}`).join(' · ')} (가동중지 = 사업장이 보낸 시설 멈춤 신고, 보수중·기기점검·미수신·측정자료확인중 = 측정기 쪽 상태)`);
    for (const [, s, own] of bySite.sort((a, b) => b[0] - a[0]).slice(0, 5)) {
      out.push(`  ${s.company} · ${s.name} · ${Object.entries(own).map(([k, n]) => `${k} ${n}`).join(' · ')}`);
    }
  }
  // 시설 멈춤 신고('가동중지') 배출구 번호와 이 감시가 처음 본 측정 — 평소 값이 없어 '멈춤 판단'에 안 잡히는 오래된 가동중지도 보이게
  // (11-03: SK이노베이션 한 사업장 배출구 4개 전부 가동중지 — 멈춤 목록에는 없었다)
  const halts = sites.map((s) => [s, Object.entries(s.stacks ?? {}).filter(([, st]) => st.status?.[0] === '가동중지')]).filter(([, l]) => l.length)
    .sort((a, b) => b[1].length - a[1].length);
  if (halts.length) {
    out.push(`- 시설 멈춤 신고('가동중지') 배출구가 있는 사업장 ${halts.length}곳(번호·이 감시가 처음 본 측정 — 그 전부터였을 수 있음)`);
    for (const [s, l] of halts.slice(0, limit)) {
      const total = Object.keys(s.stacks ?? {}).length;
      const codes = l.sort((a, b) => a[0].length - b[0].length || a[0].localeCompare(b[0])).slice(0, 10).map(([c, st]) => `${c}번(${String(st.status[1] ?? '').slice(5)})`);
      out.push(`  ${s.company} · ${s.name}(${s.area ?? '지역 미상'}) · 배출구 ${total}개 중 ${l.length}개: ${codes.join(', ')}${l.length > 10 ? ` 외 ${l.length - 10}` : ''}${s.note ? ` · ⓘ ${s.note}` : ''}`);
    }
    if (halts.length > limit) out.push(`  … 남은 ${halts.length - limit}곳(company 낱말로 좁히기)`);
  }
  // 지금 목록에서 빠져 있는 사업장(직전 실행에 안 보임): '빠짐' 이벤트가 풀렸는지 여기서 바로 본다
  const gone = sites.filter((s) => (s.missingRuns ?? 0) > 0).sort((a, b) => (b.missingRuns ?? 0) - (a.missingRuns ?? 0));
  out.push(`- 지금 목록에서 빠져 있는 사업장 ${gone.length}곳${gone.length ? '' : ' — 없음(주말·밤에 빠졌던 곳도 다시 측정됨)'}`);
  for (const s of gone.slice(0, limit)) {
    out.push(`  ${s.company} · ${s.name}(${s.area ?? '지역 미상'}) · 연속 ${s.missingRuns}번 빠짐(평일 일하는 시간 ${s.workMissing ?? 0}번) · 마지막으로 보인 실행 ${String(s.lastSeen ?? '?').slice(0, 16)}`);
  }
  if (gone.length > limit) out.push(`  … 남은 ${gone.length - limit}곳(company 낱말로 좁히기)`);
  const KO = { tsp: '먼지', sox: '황산화물', nox: '질소산화물', hcl: '염화수소', hf: '불화수소', nh3: '암모니아', co: '일산화탄소' };
  const over = sites.flatMap((s) => (s.exceedLog ?? []).map((x) => ({ ...x, site: s.name, company: s.company }))).sort((a, b) => String(b.at).localeCompare(String(a.at)));
  out.push(`- 배출허용기준 넘은 측정값(이 감시가 본 것, 사업장마다 최근 20건) ${over.length}건${over.length ? '' : ' — 없음'}`);
  for (const x of over.slice(0, limit)) out.push(`  ${x.at} · ${x.company} · ${x.site} 배출구 ${x.stack}번 ${KO[x.pollutant] ?? x.pollutant} ${x.value}(기준 ${x.limit})`);
  const from = new Date(ctx.now.getTime() - days * 86400000).toISOString();
  if (over.length > limit) out.push(`  … 남은 ${over.length - limit}건(company 낱말로 좁히기)`);
  const ev = (doc.events ?? []).filter((e) => String(e.detectedAt) >= from && matches(q, e.company, e.site, e.text));
  // 빠졌다가 다시 나타난 '목록에서 빠짐'(일시적 누락)은 사업장·날짜별 한 줄로 접는다 — 11-03: 최근 14일 98건 대부분이 이것이라
  // 남은 A·B가 묻혔다. 나머지는 등급(A→B→C)·최신 순.
  const resolved = (e) => /빠짐/.test(e.kind ?? '') && /다시 나타남/.test(e.text ?? '');
  const rank = { A: 0, B: 1, C: 2 };
  const open = ev.filter((e) => !resolved(e)).sort((a, b) => (rank[a.tier] ?? 3) - (rank[b.tier] ?? 3) || String(b.detectedAt).localeCompare(String(a.detectedAt)));
  const back = new Map();
  for (const e of ev.filter(resolved)) {
    const key = `${e.company}|${e.site}|${String(e.detectedAt).slice(0, 10)}`;
    const g = back.get(key) ?? { company: e.company, site: e.site, day: String(e.detectedAt).slice(0, 10), stacks: new Set(), whole: 0, n: 0 };
    const m = /배출구 (\S+?)번/.exec(e.text ?? '');
    if (m && /배출구/.test(e.kind ?? '')) g.stacks.add(m[1]); else g.whole += 1;
    g.n += 1;
    back.set(key, g);
  }
  // 12-13: 수집기는 이벤트를 새것부터 300건만 저장한다(kr_stack_watch.py) — 상한에 닿아 가장 옛 저장 이벤트가 조회 시작보다 새것이면
  // 그 앞 변화는 잘려 없다('최근 14일 300건'이 14일 전부가 아니었다). 0건 아님이 아니라 그 앞은 미확인.
  const stored = doc.events ?? [];
  const oldest = stored.length >= 300 ? stored.reduce((m, e) => (String(e.detectedAt) < m ? String(e.detectedAt) : m), String(stored[0]?.detectedAt ?? '')) : '';
  const capNote = oldest && oldest > from ? ` · 저장 상한 ${stored.length}건에 닿아 ${oldest.slice(5, 16).replace('T', ' ')} 앞 변화는 잘림(미확인)` : '';
  out.push(`- 감지된 변화 · 최근 ${days}일 ${ev.length}건(빠졌다 다시 나타난 것 ${ev.length - open.length}건은 아래에 사업장·날짜별로 접음)${capNote}`);
  for (const e of open.slice(0, limit)) out.push(`  ${e.tier} · ${String(e.detectedAt).slice(0, 16)} · ${e.kind} · ${e.company}: ${e.text}`);
  if (open.length > limit) out.push(`  … 남은 ${open.length - limit}건(company 낱말·days로 좁히기)`);
  if (back.size) {
    out.push(`- 목록에서 빠졌다가 다시 나타남(일시적 누락) · ${back.size}묶음`);
    for (const g of [...back.values()].sort((a, b) => b.day.localeCompare(a.day)).slice(0, limit)) {
      const st = [...g.stacks].sort((a, b) => a.length - b.length || a.localeCompare(b));
      out.push(`  ${g.day} · ${g.company} · ${g.site}: ${g.whole ? '사업장 통째' + (st.length ? ' · ' : '') : ''}${st.length ? `배출구 ${st.slice(0, 12).join('·')}번${st.length > 12 ? ` 외 ${st.length - 12}` : ''}` : ''} (이벤트 ${g.n}건)`);
    }
    if (back.size > limit) out.push(`  … 남은 ${back.size - limit}묶음(days를 줄여 보기)`);
  }
  out.push('   검증 상태: 한국환경공단 굴뚝 자동측정 실시간 값(자동)을 이 감시가 쌓은 이력. 배출구 이름·설비 종류 없음, 값 하락은 정지·정비·점검 중 무엇인지 모름 — 회사 확인 전 미확인. 기준 초과 값은 확정 전 실시간 값(측정기 점검·교정 가능) — 초과 판정·처분은 환경공단·지자체 확인');
  return out;
}

const KR_OFFICIAL_SECTIONS = ['factory', 'gazette', 'law', 'insolvency', 'building', 'local', 'workforce', 'stacks', 'labor', 'council', 'assembly', 'ieps', 'sanction'];
// 12-20: 기본 조회(구역 없이)는 공장등록·관보·법제처에 회생·건축·지자체·인력·굴뚝·노동위·노조·지방의회·국회·통합허가·부정당제재까지
// 열다섯 구역을 한 화면에 붙인다. 관보 원문 주소가 줄마다 수백 자라 법제처 구역 중간에서 2만 자 예산에 잘려,
// 그 뒤 굴뚝 측정·노동위·국회 회의록 등 열한 구역이 통째로 안 보였다. limit을 주지 않은 기본 조회가 넘치면
// 구역마다 싣는 건수를 10→5→3→2→1로 줄여 다시 만들고, 그렇게 했다고 머리에 적는다.
export async function krOfficial(ctx, args) {
  const section = KR_OFFICIAL_SECTIONS.includes(args.section) ? args.section : null;
  const hasLimit = args.limit !== undefined && args.limit !== null && args.limit !== '';
  if (section || hasLimit) return krOfficialBody(ctx, args);
  let text = await krOfficialBody(ctx, args, 0, true);
  if (typeof text !== 'string') return text;
  if (text.length > MAX_TEXT - 500) text = compactCombined(text);
  for (const lim of [10, 5, 3, 2, 1]) {
    if (text.length <= MAX_TEXT - 500) break;
    const t = await krOfficialBody(ctx, { ...args, limit: lim }, lim, true);
    if (typeof t !== 'string') return t;
    text = compactCombined(t);
  }
  return textResult(text);
}

// 12-20 저녁: 합친 기본 조회가 2만 자를 넘어 구역마다 1건씩밖에 못 실었다 — 관보 원문 주소(약 640자)·법원 공고 주소(약 520자)·
// 지자체 공고 본문·지방의회 대목(300자씩) 같은 긴 줄이 자리를 먹어서. 넘칠 때는 건수를 줄이기 전에 긴 줄부터 줄인다:
// 맨 위 규칙은 한 줄로 접고, 200자 넘는 원문 주소는 생략(section=으로 그 구역만 보면 나옴), 주소 없는 들여쓴 줄은 220자까지.
// '검증 상태' 줄은 그대로 둔다. section=·limit=을 준 조회는 이 함수를 거치지 않는다.
export function compactCombined(text, topHint = 'factory·gazette·law로') {
  const lines = String(text).split('\n');
  const firstSec = lines.findIndex((l) => l.startsWith('['));
  const head = firstSec < 0 ? lines.length : firstSec;
  const isRule = (l) => l.startsWith('규칙: ');
  const out = [];
  for (let i = 0; i < lines.length; i += 1) {
    const l = lines[i];
    // 2줄 넘게 이어진 '규칙:' 줄은 한 줄로 접는다(맨 위는 topHint, 구역 안은 그 구역 section=)
    if (isRule(l)) {
      let j = i;
      while (j < lines.length && isRule(lines[j])) j += 1;
      if (j - i >= 2) {
        out.push(`규칙 ${j - i}줄 접음 — ${i < head ? `section=${topHint}` : 'section=으로 그 구역만'} 보면 전문`);
        i = j - 1;
        continue;
      }
    }
    if (i === head - 1 && l === '') out.push('〔합친 화면이라 긴 줄은 220자까지, 긴 원문 주소는 생략 — section=으로 그 구역만 보면 전문〕');
    if (!/^\s{2,}/.test(l) || /^\s*검증 상태/.test(l)) { out.push(l); continue; }
    const m = l.match(/^(\s*.*?원문[^:]*:\s*)(https?:\/\/\S+)(.*)$/);
    if (m && m[2].length > 200) { out.push(`${m[1]}(주소가 길어 생략 — section=으로 그 구역만 보면 나옴)${m[3]}`); continue; }
    out.push(!/https?:\/\//.test(l) && l.length > 220 ? `${l.slice(0, 219)}…` : l);
  }
  return out.join('\n');
}

async function krOfficialBody(ctx, args, squeezed = 0, raw = false) {
  const section = ['factory', 'gazette', 'law', 'insolvency', 'building', 'local', 'workforce', 'stacks', 'labor', 'council', 'assembly', 'ieps', 'sanction'].includes(args.section) ? args.section : null;
  const q = String(args.company ?? '').trim();
  if (section === 'sanction') return textResult((await sanctionSection(ctx, q, clampInt(args.days, 1, 400, 60), clampInt(args.limit, 1, 80, 20))).join('\n').trim());
  if (section === 'ieps') return textResult((await iepsSection(ctx, q, clampInt(args.days, 1, 730, 180), clampInt(args.limit, 1, 80, 20))).join('\n').trim());
  if (section === 'local') return textResult((await localSection(ctx, q, clampInt(args.days, 1, 120, 30), clampInt(args.limit, 1, 80, 20))).join('\n').trim());
  if (section === 'workforce') return textResult((await workforceSection(ctx, q, clampInt(args.days, 1, 120, 45), clampInt(args.limit, 1, 80, 20))).join('\n').trim());
  if (section === 'stacks') return textResult((await stacksSection(ctx, q, clampInt(args.days, 1, 60, 14), clampInt(args.limit, 1, 80, 20))).join('\n').trim());
  if (section === 'council') return textResult((await councilSection(ctx, q, clampInt(args.days, 1, 180, 60), clampInt(args.limit, 1, 80, 20), args.show_all === true || args.show_all === 'true')).join('\n').trim());
  if (section === 'assembly') return textResult((await assemblySection(ctx, q, clampInt(args.days, 1, 180, 60), clampInt(args.limit, 1, 80, 20), args.show_all === true || args.show_all === 'true')).join('\n').trim());
  if (section === 'labor') return textResult([...await laborSection(ctx, q, clampInt(args.days, 1, 120, 30), clampInt(args.limit, 1, 80, 20)),
    ...await unionSection(ctx, q, clampInt(args.days, 1, 60, 14), clampInt(args.limit, 1, 80, 20), args.show_all === true || args.show_all === 'true')].join('\n').trim());
  const insolvency = !section || section === 'insolvency'
    ? await insolvencySection(ctx, q, clampInt(args.days, 1, 120, 30), clampInt(args.limit, 1, 80, 20)) : [];
  if (section === 'insolvency') return textResult(insolvency.join('\n').trim());
  const building = !section || section === 'building'
    ? await buildingSection(ctx, q, clampInt(args.days, 1, 400, 90), clampInt(args.limit, 1, 80, 20)) : [];
  if (section === 'building') return textResult(building.join('\n').trim());
  // 12-20: 합친 기본 조회에서는 하위 구역의 '규칙:' 줄을 구역마다 한 줄로 접는다 — 굴뚝 구역 규칙만 20줄(약 4천 자)이라
  // 2만 자 예산을 규칙이 먹어 구역마다 1건씩밖에 못 실었다. 규칙 전문은 section=으로 그 구역만 볼 때 그대로 나온다.
  const fold = (lines, sec) => {
    if (section) return lines;
    const isRule = (l) => /^규칙[:(]/.test(l);
    const n = lines.filter(isRule).length;
    if (n < 2) return lines;
    let done = false;
    return lines.flatMap((l) => (!isRule(l) ? [l] : done ? [] : (done = true, [`규칙 ${n}줄 접음 — section=${sec}로 보면 전문`])));
  };
  if (!section) insolvency.splice(0, insolvency.length, ...fold(insolvency, 'insolvency'));
  insolvency.push(...fold(building, 'building'));
  if (!section) insolvency.push(...fold(await localSection(ctx, q, clampInt(args.days, 1, 120, 30), clampInt(args.limit, 1, 80, 20)), 'local'));
  if (!section) insolvency.push(...fold(await workforceSection(ctx, q, clampInt(args.days, 1, 120, 45), clampInt(args.limit, 1, 80, 10)), 'workforce'));
  if (!section) insolvency.push(...fold(await stacksSection(ctx, q, clampInt(args.days, 1, 60, 14), clampInt(args.limit, 1, 80, 10)), 'stacks'));
  if (!section) insolvency.push(...fold(await laborSection(ctx, q, clampInt(args.days, 1, 120, 30), clampInt(args.limit, 1, 80, 10)), 'labor'));
  if (!section) insolvency.push(...fold(await unionSection(ctx, q, clampInt(args.days, 1, 60, 14), clampInt(args.limit, 1, 80, 10)), 'labor'));
  if (!section) insolvency.push(...fold(await councilSection(ctx, q, clampInt(args.days, 1, 180, 60), clampInt(args.limit, 1, 80, 10)), 'council'));
  if (!section) insolvency.push(...fold(await assemblySection(ctx, q, clampInt(args.days, 1, 180, 60), clampInt(args.limit, 1, 80, 10)), 'assembly'));
  if (!section) insolvency.push(...fold(await iepsSection(ctx, q, clampInt(args.days, 1, 730, 180), clampInt(args.limit, 1, 80, 10)), 'ieps'));
  if (!section) insolvency.push(...fold(await sanctionSection(ctx, q, clampInt(args.days, 1, 400, 60), clampInt(args.limit, 1, 80, 10)), 'sanction'));
  const doc = await readFeed(ctx, 'kr-official');
  if (!doc) return insolvency.length ? textResult([missing('공장등록·관보 입법예고', '평일 08:10').content[0].text, ...insolvency].join('\n'), true) : missing('공장등록·관보 입법예고', '평일 08:10');
  if (doc.broken) return textResult(['저장된 국내 공식 원천 결과 형식 오류 — 미확인.', ...insolvency].join('\n'), true);
  const days = clampInt(args.days, 1, 120, 30);
  const limit = clampInt(args.limit, 1, 80, 20);
  const checks = (doc.checks ?? []).filter((c) => !String(c.source).startsWith('공장등록 이름 규칙'));
  const failed = checks.filter((c) => c.status !== 'ok');
  // 12-12: 공장등록·관보 머리도 저장된 결과 뒤 GitHub 실행 실패를 알린다(radar_today에만 실패 줄이 있었다)
  const runNote = await runFailNote(ctx, 'kr-official.yml', doc.generatedAt);
  // 12-24 화면: section=law도 머리가 '국내 공식 원천(공장등록·관보 입법예고)'였다 — 고른 구역 이름을 적는다
  const headName = { factory: '공장등록', gazette: '관보 입법예고', law: '법제처 확정 발령' }[section] ?? '공장등록·관보 입법예고·법제처 확정 발령';
  const out = [`국내 공식 원천(${headName}) · 확인 ${String(doc.generatedAt).slice(0, 16)}${ageNote(ctx, doc.generatedAt)}`,
    ...(runNote ? [runNote] : []),
    `질의 ${checks.length - failed.length}/${checks.length} 정상${failed.length ? ` · 미확인(0건 아님): ${failed.slice(0, 6).map((c) => `${c.source}(${c.error})`).join(', ')}` : ''}`,
    ...(doc.rules ?? []).map((r) => `규칙: ${r}`),
    ...(squeezed ? [`〔응답 예산(2만 자)을 넘어 구역마다 ${squeezed}건씩만 실음 — 한 구역 전부는 section=(factory·gazette·law·stacks·labor·assembly 등)이나 company로 좁혀 보기〕`] : [])];
  if (!section || section === 'factory') {
    const from = new Date(ctx.now.getTime() - days * 86400000).toISOString();
    const ev = (doc.events ?? []).filter((e) => new Date(e.detectedAt).toISOString() >= from && matches(q, e.company, e.name, e.text));
    out.push(`\n[공장등록 변화 · 감지일 기준 최근 ${days}일] ${ev.length}건`);
    out.push(`(기준선 ${String(doc.baselineSince ?? doc.generatedAt).slice(0, 10)} 이후 감지된 새 공장·고용·주생산품·업종·주소 변화만 센다. 등록일로 본 새 공장은 아래 '최근 120일 등록 공장'.)`);
    for (const e of ev.slice(0, limit)) {
      out.push(`- ${String(e.detectedAt).slice(0, 10)} · ${e.company} · ${e.kind} · ${factoryEventTier(e)}`);
      out.push(`   잡힌 사실: ${factoryEventText(doc, e)}`);
    }
    if (ev.length > limit) out.push(`… 남은 ${ev.length - limit}건(limit을 늘리거나 company로 좁히기)`);
    if (!ev.length) out.push('이 기간 감지된 변화 없음(조회 실패 회사는 미확인).');
    const facs = (doc.factories ?? []).filter((f) => matches(q, f.company, f.cmpnyNm, f.rnAdres, f.mainProductCn));
    // 한 번 빠진 공장은 다음 날 실행에서도 없을 때만 '목록에서 빠짐'(11-22: 빠짐 8건 중 6건이 1~2일 뒤 다시 나옴)
    const pending = facs.filter((f) => f.missingSince);
    if (pending.length) out.push(`(조회 목록에서 한 번 빠진 공장 ${pending.length}곳 — 다음 날 실행에서도 없으면 '목록에서 빠짐': ${pending.slice(0, 5).map((f) => `${f.cmpnyNm} ${String(f.missingSince).slice(5, 10)}`).join(', ')}${pending.length > 5 ? ' 등' : ''})`);
    // 등록일 최신부터(12-12: 12-08 당진이 12-02 안성 앞이 아니라 회사 이름 순으로 섞여 limit에 새 공장이 잘릴 수 있었음)
    const recent = facs.filter((f) => (f.tags ?? []).some((t) => t.startsWith('[최근 등록')))
      .sort((a, b) => String(b.registeredOn ?? '').localeCompare(String(a.registeredOn ?? '')));
    out.push(`\n[최근 120일 등록 공장 · 등록일 기준] ${recent.length}곳 (출입처 공장 전체 ${facs.length}곳${q ? ', 낱말 거름' : ''})`);
    for (const f of recent.slice(0, limit)) {
      out.push(`- ${f.registeredOn} · ${f.company} · ${f.cmpnyNm} · ${f.rnAdres}`);
      out.push(`   주생산품 ${uniqueList(f.mainProductCn) || '미기재'} · 업종 ${f.indutyNm || '미기재'} · 고용 ${f.employees ?? '미기재'}명${f.irsttNm ? ` · ${f.irsttNm}` : ''}${f.nameCheck ? ` · ⚠ ${f.nameCheck}` : ''}`);
    }
    if (recent.length > limit) out.push(`… 남은 ${recent.length - limit}곳(limit을 늘리거나 company로 좁히기)`);
    if (args.show_all === true || args.show_all === 'true') {
      out.push('\n[출입처 공장 목록]');
      for (const f of facs.slice(0, 200)) out.push(`- ${f.company} · ${f.cmpnyNm} · ${f.rnAdres || `주소 미기재${f.cvplChrgOrgnztNm ? `(담당 기관 ${f.cvplChrgOrgnztNm})` : ''}`} · 고용 ${f.employees ?? '?'} · 등록 ${f.registeredOn ?? '?'}${f.stale ? ' · ⚠ 이번 조회 실패, 직전 값' : ''}${f.missingSince ? ` · ⚠ ${String(f.missingSince).slice(5, 10)} 조회 목록에 없음(다음 실행 확인)` : ''}${f.nameCheck ? ` · ⚠ ${f.nameCheck}` : ''}`);
    }
    out.push('   검증 상태: 지자체 공장등록 신고값(자동). 가동·투자 규모는 회사·지자체 확인 필요');
  }
  if (!section || section === 'gazette') {
    // 12-19: days=3을 줘도 12-11 공고까지 37건 전부가 나왔다 — days를 준 때만 관보 게재일 기준 그 기간 안으로 좁힌다
    const gzDays = args.days === undefined || args.days === null ? null : clampInt(args.days, 1, 120, 30);
    const gzSince = gzDays ? new Date(Date.now() + 9 * 3600000 - (gzDays - 1) * 86400000).toISOString().slice(0, 10) : null;
    const gz = (doc.gazette ?? []).filter((g) => (!gzSince || !g.date || String(g.date).slice(0, 10) >= gzSince)
      && matches(q, g.title, g.org, (g.teams ?? []).join(' '), g.summary));
    out.push(`\n[관보 입법예고 · 출입처 업종 관련${gzDays ? ` · 최근 ${gzDays}일 게재` : ''}] ${gz.length}건`);
    for (const g of gz.slice(0, limit)) {
      out.push(`- ${g.isNew ? '[신규] ' : ''}${g.date} · ${g.org} · ${(g.teams ?? []).join('·')}${g.corrected ? ' · 정정' : ''}`);
      out.push(`   잡힌 사실: ${g.title}`);
      if (g.summary) out.push(`   개정이유 첫머리: ${g.summary.slice(0, 200)}`);
      out.push(`   원문: ${g.url ?? '링크 없음'}`);
    }
    if (gz.length > limit) out.push(`… 남은 ${gz.length - limit}건(limit을 늘리거나 company로 좁히기)`);
    out.push('   검증 상태: 관보 게재 목록(자동). 같은 날 보도자료가 나왔는지 news_check로 확인');
  }
  // 12-19: section=law에 days=7을 줘도 90일 치(11-24 발령까지) 전부가 나왔다 — days를 준 때만 그 기간 안에 처음 본 것으로 좁힌다
  if (!section || section === 'law') out.push(...lawRulesSection(doc.lawRules, q, args.limit ? limit : 15, args.show_all === true || args.show_all === 'true',
    args.days === undefined || args.days === null ? null : clampInt(args.days, 1, 120, 30)));
  if (!section) {
    const eia = (doc.eia ?? []).filter((x) => matches(q, x.company, x.name, x.category));
    out.push(`\n[환경영향평가 · 사업명에 출입처 이름 · 새 단계] ${eia.length}건`);
    for (const x of eia.slice(0, limit)) out.push(`- ${x.isNew ? '[신규] ' : ''}${x.received} 접수 · ${x.company} · ${x.kind} ${x.stage}\n   ${x.name} · ${x.category}${x.completed ? ` · 완료 ${x.completed}` : ''} · 사업코드 ${x.code}`);
    if (eia.length > limit) out.push(`… 남은 ${eia.length - limit}건(limit을 늘리거나 company로 좁히기)`);
    if (!eia.length) out.push('새 단계 없음(첫 실행은 기준선, 조회 실패면 미확인).');
  }
  out.push(...insolvency);
  // 12-13: section=gazette·law·factory에도 다른 구역 규칙(공장등록·법제처·환경영향평가)과 다음 줄 전부가 붙었다 — 고른 구역 것과 공통만
  const nextBy = { factory: '새 공장·변경은 회사·지자체에 가동 시점·투자액·인력 확인 → news_check.', gazette: '입법예고는 원문(관보 PDF)에서 시행일·대상 확인.',
    law: '법제처 확정 발령은 law.go.kr 원문의 신구조문·개정이유로 무엇이 바뀌었는지 확인.', eia: '환경영향평가는 EIASS에서 사업코드로 평가서 원문(규모·일정) 확인.' };
  out.push(`\n다음: ${section ? nextBy[section] : Object.values(nextBy).join(' ')}`
    + (insolvency.length ? ' 회생·파산은 공고 원문(관리인·신청일)과 공장 주소 대조 → 출입처 DART 사업보고서 주요 매입처·협력사 확인(dart_find_text) → 회사·출입처에 거래 규모·대체 공급 확인 → news_check.' : ''));
  const ruleWords = { factory: /공장등록|회사명 검색|목록에서 빠짐/, gazette: /관보 입법예고/, law: /법제처/, eia: /환경영향평가/ };
  const docRules = new Set((doc.rules ?? []).map((r) => `규칙: ${r}`));
  const keep = (l) => !section || !docRules.has(l) || ruleWords[section].test(l) || !Object.values(ruleWords).some((w) => w.test(l));
  const text = out.filter(keep).join('\n');
  return raw ? text : textResult(text);
}

// 법제처 확정 발령(law_rules_watch.py): 출입 업종 행정규칙·법령의 새 일련번호와 법제처 법령해석례. 입법예고(관보)의 다음 단계.
export function lawRulesSection(lr, q = '', limit = 15, showAll = false, days = null) {
  if (!lr) return ['\n[법제처 확정 발령 · 행정규칙·법령·해석례] 아직 수집 전 — 미확인'];
  const rank = { B: 0, C: 1 };
  // days(처음 본 날 기준 최근 N일)를 주면 그 안에 처음 본 것만 — 안 주면 수집기가 남긴 최근 90일 전부
  const since = days ? new Date(Date.now() - days * 86400000).toISOString() : null;
  const inWindow = (x) => !since || !x.firstSeen || new Date(x.firstSeen).toISOString() >= since;
  // 같은 발령번호로 단지·품목마다 따로 올라온 고시는 첫 항목에 '같은 번호 N건'으로 묶는다(수집기 grouped·siblings)
  const all = (lr.items ?? []).filter((x) => !x.grouped && inWindow(x) && matches(q, x.title, x.org, x.type, (x.teams ?? []).join(' ')));
  // 12-12: 같은 날 같은 제목 법령해석례 셋(민원인 - 환경친화적 자동차의 전용주차구역…, 안건 26-0762·26-0763·26-0714)이 이 구역에선 세 줄 —
  // 오늘의 레이더(digest.mjs lawKey)처럼 첫 줄에 '외 같은 제목 n건'과 나머지 번호를 붙여 한 줄로
  const sameKey = (x) => `${x.kind}|${String(x.title ?? '').replace(/\s+/g, ' ').trim()}|${x.date}`;
  const same = new Map();
  for (const x of all) same.set(sameKey(x), [...(same.get(sameKey(x)) ?? []), x]);
  const firsts = all.filter((x) => same.get(sameKey(x))[0] === x);
  const shown = (showAll ? firsts : firsts.filter((x) => x.tier === 'B'))
    .sort((a, b) => Number(b.isNew) - Number(a.isNew) || String(b.date).localeCompare(String(a.date)) || (rank[a.tier] ?? 2) - (rank[b.tier] ?? 2));
  const out = [`\n[법제처 확정 발령 · 출입 업종 행정규칙(고시·훈령·예규)·법령·법령해석례 · 확인 ${String(lr.checkedAt).slice(0, 16)}${lr.stale ? ' · ⚠ 이번 조회 실패, 직전 목록' : ''} · 기준선 ${String(lr.baselineSince ?? '').slice(0, 10)}] `
    + `B ${firsts.filter((x) => x.tier === 'B').length}건${showAll ? '' : ` · C ${firsts.length - shown.length}건 숨김(show_all=true)`} · 최근 ${days ?? 90}일 안에 처음 본 것`];
  for (const x of shown.slice(0, limit)) {
    const when = x.kind === '법령해석례' ? `회신 ${x.date}` : `${x.kind === '법령' ? '공포' : '발령'} ${x.date}${x.effective && x.effective !== x.date ? ` · 시행 ${x.effective}` : ''}`;
    out.push(`- ${x.isNew ? '[신규] ' : ''}${x.tier} · ${when} · ${x.kind}${x.type ? `(${x.type})` : ''}${x.change ? ` ${x.change}` : ''} · ${x.org}${x.asker ? ` ← 질의 ${x.asker}` : ''} · ${(x.teams ?? []).join('·')}`);
    const more = same.get(sameKey(x)).slice(1);
    const numWord = x.kind === '법령해석례' ? '안건' : x.kind === '법령' ? '공포' : '발령';
    out.push(`   잡힌 사실: ${x.title}${x.no ? ` (${numWord}번호 ${x.no})` : ''}${x.siblings ? ` 외 같은 번호 ${x.siblings}건` : ''}`
      + (more.length ? ` 외 같은 제목 ${more.length}건${more.some((m) => m.no) ? `(${numWord}번호 ${more.map((m) => m.no || '?').join('·')})` : ''}` : ''));
    out.push(`   원문: ${x.url}`);
  }
  if (shown.length > limit) out.push(`… 남은 ${shown.length - limit}건`);
  if (!shown.length) out.push('이 기간 새로 본 출입 업종 확정 발령 없음(첫 실행은 기준선, 조회 실패면 미확인).');
  out.push('   검증 상태: 법제처 현행 목록의 제목·부처·발령일(자동). 무엇이 바뀌었는지는 원문 신구조문으로 확인. 발령일과 법제처 반영일은 며칠 다를 수 있다. 같은 날 보도자료 여부는 news_check');
  return out;
}

const eok = (v) => (Number.isFinite(v) && v > 0 ? `${v.toLocaleString('en-US')}원(약 ${(v / 1e8).toLocaleString('en-US', { maximumFractionDigits: v >= 1e10 ? 0 : 1 })}억원)` : '미기재');
const signed = (v) => (v === null || v === undefined ? '?' : `${v > 0 ? '+' : ''}${v}%`);
const ymd8 = (s) => (/^\d{8}/.test(String(s ?? '')) ? `${String(s).slice(0, 4)}-${String(s).slice(4, 6)}-${String(s).slice(6, 8)}` : String(s ?? ''));
// 한전 입찰 신청 마감(bidAttendReqCloseDatetime). 수집기가 앞 12자만 저장해 '2026-11-10 18:00:00' 꼴은 '2026-11-10 1'로 남았다(11-23 kr_signals 화면:
// '신청 마감 2026-11-10 1'). 시각이 온전할 때만 시각까지, 아니면 날짜만. 수집기 push는 한전·공정위·KOMIS 조회를 한 번 더 돌려 화면에서 고친다
// 신청 마감 날짜(YYYY-MM-DD)가 오늘(KST)보다 앞서면 true — 날짜를 못 읽으면 false
export function closedBefore(v, today) {
  const d = /^(\d{4}-\d{2}-\d{2})/.exec(closeAtText(v));
  return Boolean(d && today && d[1] < today);
}
export function closeAtText(v) {
  const s = String(v ?? '').trim();
  let m = /^(\d{4})(\d{2})(\d{2})(\d{2})(\d{2})/.exec(s);
  if (m) return `${m[1]}-${m[2]}-${m[3]} ${m[4]}:${m[5]}`;
  m = /^(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2})/.exec(s);
  if (m) return `${m[1]} ${m[2]}`;
  m = /^(\d{4}-\d{2}-\d{2})/.exec(s);
  if (m) return m[1];
  return ymd8(s);
}

// 국내 신호: 공정위 의결서(출입처 이름) · 한전 전자입찰(전력기기·전선) · 원자재 가격(KOMIS)
// 전기위원회 발전사업 허가·원안위 안건(kr-energy feed), shown under kr_signals (no new connector tool).
async function energySection(ctx, q, days, limit) {
  const doc = await readFeed(ctx, 'kr-energy');
  if (!doc) return ['\n[전기위원회·원안위] 결과 없음 — 미확인(평일 15:40·18:10 실행 확인)'];
  if (doc.broken) return ['\n[전기위원회·원안위] 저장 형식 오류 — 미확인'];
  const from = new Date(ctx.now.getTime() + 9 * 3600000 - days * 86400000).toISOString().slice(0, 10);
  const all = (doc.items ?? []).filter((x) => String(x.held ?? x.posted ?? x.firstSeen).slice(0, 10) >= from
    && matches(q, x.title, x.company, x.meeting, x.kind, x.source));
  const rank = { A: 0, B: 1, C: 2 };
  const rows = all.filter((x) => q || x.tier !== 'C').sort((a, b) => (rank[a.tier] ?? 3) - (rank[b.tier] ?? 3)
    || String(b.held ?? b.posted ?? '').localeCompare(String(a.held ?? a.posted ?? '')));
  const minor = all.length - rows.length;
  const checks = doc.checks ?? [];
  // 12-12: 저장된 결과 뒤 GitHub 실행 실패를 구역 머리에(radar_today에만 실패 줄이 있었다)
  const runNote = await runFailNote(ctx, 'kr-energy.yml', doc.generatedAt);
  const out = [`\n[전기위원회·원안위 · 최근 ${days}일] 출입처·주요 ${rows.length}건${minor ? ` · 기타 ${minor}건(company 낱말로 보기)` : ''} · 확인 ${String(doc.generatedAt).slice(0, 16)}${ageNote(ctx, doc.generatedAt)}`,
    ...(runNote ? [runNote] : []),
    `원천: ${checks.map((c) => `${c.source} ${c.status}${c.error ? `(${c.error})` : c.note ? `(${c.note})` : ''}`).join(' · ')}`,
    ...(doc.rules ?? []).map((r) => `규칙: ${r}`)];
  for (const x of rows.slice(0, limit)) {
    const nssc = x.source === '원자력안전위원회';
    // 12-13 화면: '원자력안전위원회 제2026-17회(10.27) 원자력안전위원회' — 회의 칸 끝에 붙은 기관 이름을 한 번만
    const mtg = String(x.meeting ?? '').trim().replace(new RegExp(`\\s*${x.source}$`), '');
    out.push(`- ${x.isNew ? '[신규] ' : ''}${x.held ?? x.posted ?? '날짜 미상'} · ${x.source}${mtg ? ` ${mtg}` : ''} · ${x.kind}${x.company ? ` · ${x.company}` : ''}`);
    out.push(`   잡힌 사실: ${x.title}${nssc ? (x.result ? ` → 결과 ${x.result}` : ' (상정 — 의결 결과 전)') : ''}${x.ledger ? ` · ${x.ledger}` : ''}`);
    out.push(`   원문: ${x.url ?? '링크 없음'}`);
  }
  if (rows.length > limit) out.push(`… 남은 ${rows.length - limit}건`);
  if (!rows.length) out.push('조건에 맞는 항목 없음(위 실패 원천은 0건 아님).');
  return out;
}

// 타사 공시 속 출입처(dart-counterparty feed): 출입처 아닌 회사의 공시에 출입처가 거래상대·계약상대로 적힌 것. kr_signals 아래.
async function counterpartySection(ctx, q, days, limit, includeMinor = false) {
  const doc = await readFeed(ctx, 'dart-counterparty');
  if (!doc) return ['\n[타사 공시 속 출입처(거래상대)] 아직 수집 전 — 미확인(평일 10:50·13:50·16:50·19:50)'];
  if (doc.broken) return ['\n[타사 공시 속 출입처(거래상대)] 저장 결과 형식 오류 — 미확인'];
  const newIds = new Set((doc.events ?? []).map((e) => e.id));
  const from = new Date(ctx.now.getTime() + 9 * 3600000 - days * 86400000).toISOString().slice(0, 10).replace(/-/g, '');
  const base = (doc.items ?? []).filter((x) => String(x.date ?? '') >= from && matches(q, x.company, x.filer, x.report, x.context, ...(x.others ?? [])));
  const rows = base.filter((x) => includeMinor || x.tier !== 'C');
  const c = doc.counts ?? {};
  // 12-12: 저장된 결과 뒤 GitHub 실행이 실패했으면 구역 머리 바로 아래에(다른 해외·국내 도구와 같은 runFailNote)
  const runNote = await runFailNote(ctx, 'dart-counterparty.yml', doc.generatedAt);
  const out = [`\n[타사 공시 속 출입처(거래상대) · DART 시장 전체 · 확인 ${String(doc.generatedAt).slice(0, 16)}${ageNote(ctx, doc.generatedAt)} · 접수 최근 ${days}일] ${rows.length}건`,
    `원천: ${(doc.checks ?? []).map((k) => `${k.source} ${k.status}(${k.returned ?? 0}${k.error ? `, ${k.error}` : ''}${k.pending ? `, 남은 ${k.pending}건${k.pendingWhy ? ` — ${k.pendingWhy}` : ''}` : ''})`).join(' · ')}`
      + (c.listed != null ? ` · 이번 실행 목록 ${c.listed} · 종류로 거른 후보 ${c.candidates} · 원문 ${c.opened}` : '')];
  if (runNote) out.splice(1, 0, runNote);
  for (const x of rows.slice(0, limit)) {
    const d = String(x.date ?? '');
    out.push(`- ${newIds.has(x.id) ? '[신규] ' : x.baseline ? '[기준선] ' : ''}${x.tier} · ${d.slice(0, 4)}-${d.slice(4, 6)}-${d.slice(6, 8)} · ${x.filer} 「${x.report}」 → ${x.company}${(x.others ?? []).length ? `(외 ${x.others.join('·')})` : ''} · ${x.role}${x.sameGroup ? ' · 같은 그룹 계열사 공시' : ''}`);
    // 11-22: radar_today 줄(수집기 글)엔 '(약 654억원)'이 붙는데 이 구역엔 원 단위 숫자만 떴다 — 같은 환산을 붙인다
    out.push(`   원문 발췌: 「${x.context}」${x.amount ? ` · 금액 ${Number(x.amount).toLocaleString('en-US')}원(${wonEok(Number(x.amount))})` : ''}`);
    // 12-01: 정정 공시는 정정 표의 바뀐 항목(전→후)과 큰 변경 여부 — 금액만으로는 원 계약 재탕인지 증액인지 안 보였다(SGC E&C·OCI 토쿠야마)
    if (x.correction) out.push(`   ${String(x.correction).slice(0, 300)}`);
    out.push(`   원문: ${x.url}`);
  }
  // 12-13: limit보다 많으면 잘린 공시 수
  if (rows.length > limit) out.push(`… 남은 ${rows.length - limit}건(limit을 늘리거나 company로 좁히기)`);
  if (base.length > rows.length) out.push(`(같은 그룹 계열사 공시 ${base.length - rows.length}건 접음 — include_mentions=true)`);
  if (!rows.length) out.push('조건에 맞는 공시 없음(첫 실행은 기준선, 조회 실패면 미확인).');
  // 11-27: 원문 API가 여러 실행 '파일 없음'(DART 014)인 공시는 수집기가 더 부르지 않고 제목만 남긴다 — 거래상대를 못 본 공시라 미확인으로 보인다
  const unread = (doc.unreadable ?? []).filter((u) => String(u.date ?? '') >= from && matches(q, u.filer, u.report));
  // 12-12 운영: 못 읽은 9건 중 5건이 SK시그넷·메디포스트 같은 [첨부정정](본문 파일 없는 정정)이라 진짜 못 읽은 공시를 밀어냈다 —
  // 회사로 좁히지 않았으면 첨부만 고친 정정은 맨 아래 한 줄로 접는다(본문은 원 공시 — 원 공시에 출입처가 있었으면 그때 잡혔다)
  const attach = q ? [] : unread.filter((u) => u.attachOnly);
  const listed = q ? unread : unread.filter((u) => !u.attachOnly);
  if (listed.length) {
    out.push(`원문을 못 읽은 공시 ${listed.length}건(DART 원문 API가 여러 실행 '파일 없음' — 거래상대를 못 봄, 미확인 · 제목만, 필요하면 원문 직접):`);
    for (const u of listed.slice(0, 5)) {
      const d = String(u.date ?? '');
      // 수집기가 이름을 적기 전(11-27 첫 실행) 기록은 이름이 없다 — 접수번호 링크만
      out.push(`   ${u.filer ?? '회사 이름 미기록'} 「${u.report ?? '제목 미기록'}」(${d.slice(0, 4)}-${d.slice(4, 6)}-${d.slice(6, 8)}${u.left ? ' · 창에서 빠질 때까지 파일 없음' : ''}${u.attachOnly ? ' · 첨부만 고친 정정 — 본문은 원 공시' : ''}) ${u.url}`);
    }
    if (listed.length > 5) out.push(`   … ${listed.length - 5}건 더(company로 좁히기)`);
  }
  if (attach.length) {
    const names = attach.slice(0, 4).map((u) => `${u.filer ?? '회사 이름 미기록'}(${String(u.date ?? '').slice(4, 6)}-${String(u.date ?? '').slice(6, 8)})`);
    out.push(`첨부만 고친 정정 ${attach.length}건은 본문 파일이 없어 제목만(본문은 원 공시 — 원 공시에 출입처가 있었으면 그때 잡힘): ${names.join(' · ')}${attach.length > 4 ? ` 외 ${attach.length - 4}건` : ''} — 주소는 company로 좁히기`);
  }
  out.push('   검증 상태: 상대 회사의 DART 공시(자동). 출입처 쪽 조건·시점·사유는 출입처 공시·회사 확인. 이름만 같은 다른 회사일 수 있어 원문 확인');
  return out;
}

const kstAt = (v) => { const t = Date.parse(v); return Number.isFinite(t) ? new Date(t + 9 * 3600000).toISOString().slice(5, 16).replace('T', ' ') : String(v ?? '').slice(0, 16); };

// 정기보고서 숨은 대목(kr-report-notes feed, 11-15): 출입처 분기·반기·사업보고서의 보고기간 후 사건·매각예정·중단영업 주석, 제재 현황·중요한 소송·연결 범위에서 앞 보고서에 없던 줄.
// kr_signals 아래(section=report). 회사가 보고서에 직접 적은 것 — 새 줄이라도 사건은 앞서 보도됐을 수 있다.
// 11-17: 작성기준일 이후 주요사항·이행보증·자금보충·이해관계자 거래(출자·처분)·수주 표 대목을 더함(3분기보고서 전수 비교에서 다섯 대목 밖에 있던 줄들)
const NOTE_SEC = { after: '보고기간 후 사건', dated: '작성기준일 이후 주요사항', held: '매각예정·중단영업', sanction: '제재', suit: '소송', consol: '연결 범위',
  guarantee: '이행보증·자금보충', deal: '이해관계자 거래(출자·처분)', order: '수주' };
const NOTE_RANK = { '보고기간 후 사건': 0, '작성기준일 이후 주요사항': 1, '매각예정·중단영업': 2, 제재: 3, 소송: 4, '이해관계자 거래(출자·처분)': 5, '이행보증·자금보충': 6, '연결 범위': 7, 수주: 8,
  // 12-07 타법인 출자 현황(OpenDART 표 — 경쟁지 단독 '고려아연 타이드스퀘어 3000억→30억'·'현대모비스 엔비직스 장부가 969억→0원 위기'의 원천)
  '출자 법인 장부가 감액(평가손실)': 2, '출자 전량 정리(매각·청산 등)': 5, '올해 새 출자': 6 };
// 12-13: 보고서 전체 새 낱말은 문장 단위라 같은 사건을 보고서의 여러 대목(합병·분할 사항, 연결 범위 각주 등)에서 되풀이한 줄이 따로 나온다
// (HL만도 3분기: '…30%의 지분을 GABRIEL INDIA LIMITED에 매각하였습니다' 3줄이 4줄 자리 중 3자리). 숫자·기호·〔표시〕를 뺀 글자의
// 끝 30자가 같은 줄은 처음 줄 하나만 두고 몇 번 더 적혔는지 붙인다. 표 줄(rptnote)은 끝 칸 이름이 늘 같아 묶지 않는다
function foldSameFact(lines) {
  const out = [];
  const at = new Map();
  for (const l of lines ?? []) {
    const k = String(l).startsWith('…') ? '' : String(l).replace(/〔[^〕]*〕/g, '').replace(/[^가-힣A-Za-z]/g, '').slice(-30);
    if (k.length >= 30 && at.has(k)) { out[at.get(k)].n += 1; continue; }
    if (k.length >= 30) at.set(k, out.length);
    out.push({ l, n: 0 });
  }
  return out;
}

async function reportNotesSection(ctx, q, days, limit) {
  const doc = await readFeed(ctx, 'kr-report-notes');
  const when = '평일 06:40·13:10·18:10·19:40·21:10, 토 09:40';
  if (!doc) return [`\n[정기보고서 숨은 대목(보고기간 후 사건·제재·소송)] 아직 수집 전 — 미확인(${when})`];
  if (doc.broken) return ['\n[정기보고서 숨은 대목(보고기간 후 사건·제재·소송)] 저장 결과 형식 오류 — 미확인'];
  const s = doc.summary ?? {};
  const period = `${doc.period?.year ?? ''}${doc.period?.report ?? ''}`;
  const since = ctx.now.getTime() - days * 86400000;
  const rows = (doc.events ?? []).filter((e) => !(Date.parse(e.detectedAt) < since) && matches(q, e.company, e.kind, e.text, ...(e.lines ?? [])))
    .sort((a, b) => String(b.detectedAt).localeCompare(String(a.detectedAt)) || (NOTE_RANK[a.kind] ?? 9) - (NOTE_RANK[b.kind] ?? 9) || String(a.company).localeCompare(String(b.company)));
  const checks = doc.checks ?? [];
  const notFiled = checks.filter((k) => /^이 기간 보고서 미제출/.test(k.note ?? '')).map((k) => k.source);
  const bad = checks.filter((k) => ['failed', 'partial'].includes(k.status));
  const waiting = checks.filter((k) => k.status === 'waiting').map((k) => k.source);
  const comps = Object.entries(doc.companies ?? {}).filter(([, v]) => v?.status === 'ok' && v.period === period);
  const secNames = (list) => (list ?? []).map((k) => NOTE_SEC[k] ?? k).join('·');
  const omitted = comps.filter(([, v]) => (v.omitted ?? []).length).map(([n, v]) => `${n}(${secNames(v.omitted)})`);
  const nobase = comps.filter(([, v]) => (v.nobase ?? []).length).map(([n, v]) => `${n}(${secNames(v.nobase)})`);
  const missing = comps.filter(([, v]) => (v.missing ?? []).length).map(([n, v]) => `${n}(${secNames(v.missing)})`);
  const runNote = await runFailNote(ctx, 'kr-report-notes.yml', doc.generatedAt);
  const out = [`\n[정기보고서 숨은 대목 · ${doc.period?.label ?? '?'} 보고서 ← 앞 보고서 · 확인 ${kstAt(doc.generatedAt)}${ageNote(ctx, doc.generatedAt)} · 최근 ${days}일] 새 줄이 있는 대목 ${rows.length}건`,
    ...(runNote ? [runNote] : []),
    `원천: OpenDART 정기보고서 원문 · 읽음 ${s.read ?? comps.length}/${s.companies ?? '?'}곳${notFiled.length ? ` · 미제출 ${notFiled.length}곳(${notFiled.slice(0, 12).join('·')}${notFiled.length > 12 ? ' …' : ''}) — 0건이 아니라 아직 안 냄` : ''}`
      + `${waiting.length ? ` · 원문 대기 ${waiting.length}곳(${waiting.slice(0, 8).join('·')}) — 다음 실행` : ''}`
      + `${bad.length ? ` · 실패 ${bad.length}곳(${bad.slice(0, 4).map((k) => `${k.source} ${k.error ?? ''}`.trim()).join(', ')}) — 미확인` : ''}`,
    ...(omitted.length ? [`범위: 이번 보고서가 대목을 생략한 곳('작성기준에 따라 분기보고서에는 기재 생략' — 0건이 아니라 비교 못 함, 반기·사업보고서에서 본다) ${omitted.length}곳: ${omitted.slice(0, 16).join(', ')}${omitted.length > 16 ? ' …' : ''}`] : []),
    ...(nobase.length ? [`범위: 앞 보고서에 대목이 없거나 생략돼 이번에는 비교 못 한 곳(이번 줄이 다음 비교의 기준) ${nobase.length}곳: ${nobase.slice(0, 16).join(', ')}${nobase.length > 16 ? ' …' : ''}`] : []),
    ...(missing.length ? [`범위: 대목을 못 찾은 곳(미확인): ${missing.slice(0, 14).join(', ')}${missing.length > 14 ? ' …' : ''}`] : []),
    // 11-17: 보고서 전체 새 낱말(kr_report_words.py) — 정해진 대목 밖에서 앞 보고서에 없던 줄 중 감시 낱말이 든 줄. 비교한 곳 수를 적는다(원문 미리 넣기 전은 다음 실행)
    ...((doc.investChecks ?? []).length ? [`범위: 타법인 출자 현황(장부가 감액·올해 새 출자·전량 정리 — 회사 출자 장부가 합의 0.5%·0.3% 넘는 것만) 이번 조회 ${(doc.investChecks ?? []).length}곳`
      + `${(doc.investChecks ?? []).some((c) => c.status !== 'ok') ? ` · 실패 ${(doc.investChecks ?? []).filter((c) => c.status !== 'ok').map((c) => c.source).join('·')} — 미확인` : ''}`
      + `${(doc.investChecks ?? []).some((c) => /출자 현황 없음/.test(c.note ?? '')) ? ` · 표 없음(분기보고서 생략) ${(doc.investChecks ?? []).filter((c) => /출자 현황 없음/.test(c.note ?? '')).length}곳` : ''}`] : []),
    `범위: 보고서 전체 새 낱말(회생·파산·영업정지·조업정지·가동중단·생산중단·압수수색·가압류·가처분·고발·과징금·철수·청산·매각·리콜) — 이번·앞 보고서 줄을 비교한 곳 `
      + `${comps.filter(([, v]) => v.wordScan?.rcept && v.wordScan.rcept === v.rcept).length}/${comps.length}곳(나머지는 원문 미리 넣기가 끝나면 다음 실행에 — 0건이 아니라 미확인)`,
    '읽는 법: 보고기간 후 사건(재무제표 주석)은 그 보고서 기준일 뒤의 일이라 적힌 줄 전부가 새 줄이다. 그 밖 대목은 표 한 줄·문단 하나가 한 줄이고, 숫자·기호를 뺀 글자가 앞 보고서에 없으면 새 줄(금액만 바뀐 줄은 안 잡는다). 〔처음 보는 건〕= 두 칸짜리 사건 표가 통째로 새로 생김, 〔앞 보고서에도 있던 건 · 바뀐 줄〕= 같은 당사자 사건의 진행 상황 등이 바뀜. 표 줄의 〔칸 이름〕값은 보고서 표 머리글(위 줄과 합친 칸은 줄마다 채움). 대목마다 이번 보고 기간 날짜가 적힌 줄이 먼저 나온다.'];
  for (const e of rows.slice(0, limit)) {
    const filed = String(e.filed ?? '').replace(/^(\d{4})(\d{2})(\d{2})$/, '$1-$2-$3');
    const inv = /^rptnote:[^:]+:[^:]+:inv/.test(String(e.id ?? ''));
    out.push(`- ${e.detectedAt === doc.generatedAt && !e.baseline ? '[신규] ' : e.baseline ? '[기준선] ' : ''}B · ${kstAt(e.detectedAt)} · ${e.company} · ${e.kind} · 접수 ${filed || '?'}`
      + `${e.late ? ' · 늦게 읽음(알림 안 검)' : ''}${e.baseline ? ' · 접수 14일 지나 처음 읽음(오늘의 레이더에 안 올림)' : ''}`);
    const ls = /^rptword:/.test(String(e.id ?? '')) ? foldSameFact(e.lines) : (e.lines ?? []).map((l) => ({ l, n: 0 }));
    for (const { l, n } of ls.slice(0, q ? 9 : 4)) out.push(`   ${String(l).startsWith('…') ? l : `${inv ? '표 줄' : '새 줄'}: ${String(l).slice(0, q ? 600 : 300)}${n ? ` (같은 사실을 보고서 다른 대목에서 ${n}번 더 적음)` : ''}`}`);
    // 12-20: 같은 법인을 다른 출입처가 같은 기간 새로 출자·전량 정리 — 그룹 안 지분 이동(밖으로 판 게 아닐 수 있음)
    if (inv) for (const p of (e.pairs ?? []).slice(0, 3)) out.push(`   짝: ${String(p).slice(0, 200)}`);
    if (inv) out.push('   읽는 법: 타법인 출자 현황 표 값 그대로(단위는 보고서 표 머리 — 백만원인 회사가 많음). 평가손익은 기초→기말 사이 장부가 평가 변동, 피출자 법인 순손익은 최근 사업연도');
    if (!q && ls.length > 4) out.push(`   … 나머지는 company=${e.company}로`);
    // id를 같이 적는다 — 처리 기록(package_save item_ids)을 보고서 주소가 아니라 이 대목 id로 남기게(보고서 한 편에 여러 건이 있다)
    out.push(`   원문: ${e.url ?? '링크 없음'}${e.id ? ` · id ${e.id}` : ''}`);
  }
  if (rows.length > limit) out.push(`… 남은 ${rows.length - limit}건(company 낱말로 좁히기)`);
  if (!rows.length) out.push(`조건에 맞는 새 줄 없음${notFiled.length ? ` — 미제출 ${notFiled.length}곳은 0건이 아니라 미확인` : ''}.`);
  out.push('   검증 상태: 공개 정기보고서 원문(자동 비교). 회사가 적은 내용이고, 서식이 바뀌면 옛 줄이 새 줄로 보일 수 있다. 새 줄이라도 사건은 앞서 보도됐을 수 있어 news_check로 대조. 시점·금액·사유·대응은 원문과 회사 확인');
  return out;
}

// 임원 명단 변화(kr-exec feed): 출입처 정기보고서 '임원 현황'을 바로 앞 보고서와 비교한 것. kr_signals 아래(section=exec).
async function execSection(ctx, q, days, limit, showAll = false, brief = false) {
  const doc = await readFeed(ctx, 'kr-exec');
  if (!doc) return ['\n[임원 명단 변화(정기보고서)] 아직 수집 전 — 미확인(평일 07:50·21:50)', ...(await execCheckSection(ctx, q, limit, brief)), ...(await execMarketSection(ctx, q, days, limit, showAll))];
  if (doc.broken) return ['\n[임원 명단 변화(정기보고서)] 저장 결과 형식 오류 — 미확인', ...(await execCheckSection(ctx, q, limit, brief)), ...(await execMarketSection(ctx, q, days, limit, showAll))];
  const p = doc.period ?? {};
  const c = doc.counts ?? {};
  const since = ctx.now.getTime() - days * 86400000;
  const all = (doc.events ?? []).filter((e) => !(Date.parse(e.detectedAt) < since)
    && matches(q, e.company, e.text, e.kind, e.person?.name, e.person?.career, ...(e.flags ?? []).map((f) => `${f.kind} ${f.text}`)));
  const rank = { A: 0, B: 1, C: 2 };
  const rows = all.filter((e) => showAll || q || e.tier !== 'C')
    .sort((a, b) => (rank[a.tier] ?? 3) - (rank[b.tier] ?? 3) || String(b.detectedAt).localeCompare(String(a.detectedAt)));
  const tally = ['A', 'B', 'C'].map((t) => `${t} ${all.filter((e) => e.tier === t).length}`).join(' · ');
  const checks = doc.checks ?? [];
  const notFiled = checks.filter((k) => k.status === 'no_data').map((k) => k.source);
  const failed = checks.filter((k) => k.status === 'failed');
  const waiting = checks.filter((k) => k.status === 'waiting').map((k) => k.source);
  const apiOnly = checks.filter((k) => /^API 줄만/.test(k.coverage ?? '') || /^API 줄만/.test(k.baseCoverage ?? '')).map((k) => k.source);
  const runNote = await runFailNote(ctx, 'kr-exec.yml', doc.generatedAt);
  const out = [`\n[임원 명단 변화 · ${p.label ?? '?'} ← ${p.base?.label ?? '?'} · 확인 ${kstAt(doc.generatedAt)}${ageNote(ctx, doc.generatedAt)} · 최근 ${days}일] ${tally}${!showAll && !q && all.some((e) => e.tier === 'C') ? '(C는 show_all=true 또는 company 낱말로)' : ''}`,
    ...(runNote ? [runNote] : []),
    `원천: OpenDART 정기보고서 임원 현황 · 제출 ${c.filed ?? '?'}/${c.companies ?? '?'}곳 · 마감 ${p.deadline ?? '?'}${notFiled.length ? ` · 미제출 ${notFiled.length}곳(${notFiled.slice(0, 10).join('·')}${notFiled.length > 10 ? ' …' : ''})` : ''}`
      + `${failed.length ? ` · 실패 ${failed.length}곳(${failed.slice(0, 4).map((k) => `${k.source} ${k.error ?? ''}`.trim()).join(', ')}) — 미확인` : ''}${waiting.length ? ` · 원문 대기 ${waiting.length}곳(다음 실행)` : ''}`,
    ...(apiOnly.length ? [`범위: ${apiOnly.join('·')}는 원문 표를 못 읽어 API 줄(등기임원)만 비교 — 미등기 임원 변화는 미확인`] : []),
    ...(doc.rules ?? []).map((r) => `규칙: ${r}`)];
  for (const e of rows.slice(0, limit)) {
    out.push(`- ${e.detectedAt === doc.generatedAt ? '[신규] ' : ''}${e.tier} · ${kstAt(e.detectedAt)} · ${e.company} · ${e.kind}`);
    out.push(`   잡힌 사실: ${e.text}`);
    if ((e.flags ?? []).length) out.push(`   표시: ${e.flags.map((f) => `${f.kind} — ${f.text}`).join(' / ')}`);
    out.push(`   원문: ${e.url ?? '링크 없음'}${e.baseUrl ? ` (앞 보고서 ${e.baseUrl})` : ''}`);
  }
  if (rows.length > limit) out.push(`… 남은 ${rows.length - limit}건(company 낱말로 좁히기)`);
  if (!rows.length) out.push(`조건에 맞는 변화 없음${notFiled.length ? ` — 미제출 ${notFiled.length}곳은 0건이 아니라 미확인` : ''}.`);
  out.push('   검증 상태: 공개 정기보고서 임원 현황(자동 비교). 명단에 새로 보인 것은 기준일 사이 변화 — 선임일·영입 경위·퇴임 사유는 회사 확인. 경력 낱말 표시는 같은 이름 다른 회사일 수 있어 원문 확인. 오너 일가는 관계 칸 글자 그대로(추정 아님)');
  return [...out, ...(await execCheckSection(ctx, q, limit, brief)), ...(await execMarketSection(ctx, q, days, limit, showAll))];
}

// 문제 임원 점검(kr-exec-check feed): 출입처 임원 한 사람씩 법정 결격 가능·과거 논란 기사. 지금 표시가 있는 사람 전부(새로 생긴 것은 [신규]).
const BODY_LABEL = {
  context_linked: '본문 연결(인물·소속·사건)', context_mentioned: '본문 언급(C — 같은 문장에 이름·회사·사건 낱말)', context_unconfirmed: '본문에 연결 문장 없음',
  outcome_requires_review: '무죄·불기소 등 처분 문맥 — 원문 확인', unsupported_source: '읽지 않는 주소', body_missing: '본문 구조 못 읽음(미확인)',
  http_error: 'HTTP 오류(미확인)', fetch_failed: '읽기 실패(미확인)', budget_exhausted: '실행 한도(다음 실행)', too_large: '문서 너무 큼(미확인)',
};
const DIRECTOR_LABEL = {
  confirmed: '명단 확인', absent: '최근 명단에 없음', namesake: '같은 이름 다른 출생연도(동명이인)', identity_incomplete: '출생년월 불완전 — 확인 필요',
  birth_mismatch: '같은 이름·같은 해 다른 달 — 확인 필요', unresolved: 'DART 고유번호 못 찾음(확인 불가)', no_report: '최근 정기보고서 없음(확인 불가)',
  failed: '조회 실패(미확인)', budget: '조회 한도(다음 실행)', filed: '명단 순환·출입처 명단에서 확인',
};

// brief: 줄여 싣는 합친 화면(kr_signals 기본 조회가 2만 자를 넘을 때) — 사람마다 표시 줄은 그대로, 기사·공식 제재는 건수 한 줄로
async function execCheckSection(ctx, q, limit, brief = false) {
  const doc = await readFeed(ctx, 'kr-exec-check');
  if (!doc) return ['\n[문제 임원 점검] 아직 수집 전 — 미확인(매일 05:50)'];
  if (doc.broken) return ['\n[문제 임원 점검] 저장 결과 형식 오류 — 미확인'];
  const c = doc.counts ?? {};
  // A·B(표시) → C(본문 언급: 같은 문장에 이름·회사·사건 낱말, 알림 없음) → 미확인(기사만) → 참고(겸직 대조만)
  const mentioned = (p) => (p.news ?? []).some((h) => h.bodyReview?.status === 'context_mentioned') || (p.sanctions ?? []).length > 0;
  const rank = (p) => (p.flags ?? []).some((f) => f.tier === 'A') ? 0 : (p.flags ?? []).length ? 1 : mentioned(p) ? 2 : (p.news ?? []).length ? 3 : 4;
  const LABEL = ['A', 'B', 'C', '미확인', '참고'];
  // 겸직 명단 대조 결과는 표시가 없어도 이름·회사로 물으면 보여 준다(왜 B가 사라졌는지 — 명단에 없음·동명이인)
  const boards = (p) => (p.directorChecks ?? []).filter((d) => d.status !== 'filed' || (p.directorChecks ?? []).length > 1);
  const flagged = (doc.people ?? []).map((p) => ({ ...p, flags: (p.flags ?? []).filter((f) => f.kind !== '과거 논란 기사' || f.evidenceVersion === 'executive_article/v1') })).filter((p) => ((p.flags ?? []).length || (p.news ?? []).length || (p.sanctions ?? []).length || (q && boards(p).length)) && matches(q, p.company, p.name, p.career, ...(p.flags ?? []).map((f) => `${f.kind} ${f.text}`)))
    .sort((a, b) => rank(a) - rank(b) || String(a.company).localeCompare(String(b.company)));
  // 12-19: 12-18 기자 결정으로 끈 원천(공정위 의결서 목록 — robots.txt)은 status 'off'로 온다 — '미확인: …(off)'로 섞지 않고 따로 적는다
  const bad = (doc.checks ?? []).filter((k) => !['ok', 'no_data', 'off'].includes(k.status));
  const offChecks = (doc.checks ?? []).filter((k) => k.status === 'off');
  const fresh = new Set((doc.events ?? []).filter((e) => e.detectedAt === doc.generatedAt).map((e) => `${e.company}|${e.person?.name}`));
  // 표시(A·B)와 C·미확인·참고는 따로 센다 — 겸직 대조만 있는 '참고'와 기사만 있는 사람은 표시가 아니다
  const n = [0, 1, 2, 3, 4].map((k) => flagged.filter((p) => rank(p) === k).length);
  const extra = [[2, 'C(본문 언급·공식 제재)'], [3, '기사 미확인'], [4, '참고']].filter(([k]) => n[k]).map(([k, t]) => ` · ${t} ${n[k]}명`).join('');
  const out = [`\n[문제 임원 점검 · 확인 ${kstAt(doc.generatedAt)}${ageNote(ctx, doc.generatedAt)}] 점검 ${c.people ?? '?'}명(사외·독립이사 ${c.outside ?? '?'}) · 표시 ${n[0] + n[1]}명${q ? '' : `(A ${n[0]})`}${extra}`,
    // 12-19: 한도 대기(#2190 — error 없이 pending·pendingWhy)는 '일부만 읽음'이 아니라 몇 명이 왜 남았는지 적는다
    ...(bad.length ? [`미확인: ${bad.map((k) => `${k.source}(${k.error ? fetchErrKo(k.error) : k.pending && k.pendingWhy ? `${k.pendingWhat ? `${k.pendingWhat} ` : ''}대기 ${k.pending}${k.pendingUnit ?? '건'} — ${k.pendingWhy}` : ({ partial: '일부만 읽음', failed: '실패' }[k.status] ?? k.status)})`).join(', ')}`] : []),
    ...(offChecks.length ? [`꺼 둔 원천: ${offChecks.map((k) => `${k.source} ${k.note ?? '끔'}`).join(', ')}`] : []),
    // 11-21: 같은 판에선 다시 안 여는 원천 글(그림 첨부·꼴 다른 표) — 실패 줄이 아니라 범위 밖 표시(그 글의 회사는 대조 안 됨)
    ...(doc.checks ?? []).filter((k) => k.note && ['ok', 'no_data'].includes(k.status)).map((k) => `읽지 않는 글: ${k.source} — ${k.note}`),
    ...(doc.rules ?? []).map((r) => `규칙: ${r}`)];
  for (const p of flagged.slice(0, limit)) {
    out.push(`- ${fresh.has(`${p.company}|${p.name}`) ? '[신규] ' : ''}${LABEL[rank(p)]} · ${p.company} · ${p.name}${p.birth ? ` ${p.birth}년생` : ''} ${p.ofcps}(${p.reg}) · ${p.report}`);
    if (!(p.flags ?? []).some((f) => /다른 회사|겸직/.test(f.kind)) && boards(p).length) {
      out.push(`   겸직 명단 대조(3호 해당 안 됨): ${boards(p).slice(0, 6).map((d) => `${d.org}${d.renamed ? `(지금 ${d.renamed})` : ''} ${DIRECTOR_LABEL[d.status] ?? d.status}${d.status === 'confirmed' && d.report ? `(${d.reg ?? d.ofcps ?? ''}·${d.report})` : ''}`).join(' / ')}`);
    }
    if (p.newsStatus && !['ok', 'cached'].includes(p.newsStatus)) out.push('   기사 검색 미완료 — 아래 과거 기사로 현재 논란을 확인한 것은 아님');
    for (const f of p.flags) out.push(`   ${f.kind}: ${f.text}`);
    // 12-20 저녁: 합친 화면이 넘칠 때 사람마다 공식 제재 3~5줄(각 200자 넘음)이 다른 구역 자리를 먹었다 — 건수·기관·가장 최근 날짜만
    if (brief && !q) {
      const sx = p.sanctions ?? [];
      const nx = sx.reduce((t, x) => t + (Number(x.count) || 1), 0);
      const agencies = [...sx.reduce((m, x) => m.set(x.agency, (m.get(x.agency) ?? 0) + (Number(x.count) || 1)), new Map())].map(([a, k]) => `${a} ${k}`).join('·');
      const last = sx.map((x) => x.date ?? x.last).filter(Boolean).sort().at(-1);
      const news = p.news ?? [];
      const seen = [...new Set(news.map((h) => BODY_LABEL[h.bodyReview?.status] ?? h.bodyReview?.status ?? '미검증'))].join('·');
      if (nx || news.length) out.push(`   ${[nx ? `공식 제재 ${nx}건(${agencies})${last ? ` · 가장 최근 ${last}` : ''}` : '', news.length ? `기사 ${news.length}건(본문 확인: ${seen})` : ''].filter(Boolean).join(' · ')}`);
      out.push(`   원문: ${p.url}`);
      continue;
    }
    for (const h of (p.news ?? []).slice(0, 2)) {
      out.push(`   기사: ${h.url}`);
      const b = h.bodyReview ?? {};
      out.push(`   본문 확인: ${BODY_LABEL[b.status] ?? b.status ?? '미검증'}${b.checkedAt ? ` · ${kstAt(b.checkedAt)}` : ''} — 동일 인물·비위 확정 아님`);
      if (b.excerpt) out.push(`   본문 ${b.status === 'context_mentioned' ? '언급' : '발췌'}: ${String(b.excerpt).slice(0, 120)}`);
    }
    // 공식 제재 기록(금감원·개인정보위) × 경력 칸 최고 경영 자리 — 공개 기록엔 개인 이름이 없다
    for (const x of (p.sanctions ?? []).slice(0, 4)) {
      const c = x.career ?? {};
      const act = [x.what, x.exec ? `임원 ${x.exec}` : x.inst, x.amount, x.title ? `「${x.title}」` : null,
        x.ceoSurname ? `의결서 피심인 대표이사 칸 '${x.ceoSurname}'(성·글자 수 같음)` : null].filter(Boolean).join(' — ');
      const career = c.source === '명단' ? `사업보고서 임원 명단 「${c.org ?? ''} ${c.role ?? ''} ${c.start}~${c.end}${c.since ? `, 재직 ${c.since}~` : ''}」${x.beforeTenure ? ' 취임 전 제재' : ''}` : `경력 「${c.org ?? ''} ${c.role ?? ''} ${c.start ?? '?'}~${c.end ?? '?'}」`;
      // 12-19: 맞대기는 재임 끝+2년 안 제재도 '겹침'으로 본다 — 끝난 해 뒤 제재는 그렇게 적는다(위반 기간을 읽은 금감원 건은 그 칸이 말한다)
      const afterEnd = Number.isFinite(Number(c.end)) && c.end && Number(String(x.date ?? '').slice(0, 4)) > Number(c.end) && !x.violation;
      const absent = (c.rosterAbsent ?? []).length ? ` · 그 회사 연말 등기임원 명단(${c.rosterAbsent.join('·')})에 없음 — 미등기였거나 다른 시기` : '';
      if (x.count) out.push(`   공식 제재(C): ${x.agency} ${x.org} 제재 ${x.count}건(${x.last && x.last !== x.first ? `${x.first}~${x.last}` : x.first}) · ${career} 재임 기간 미확인${absent} — 기간이 겹치는 것만 의미 있음${x.url ? ` · ${x.url}` : ''}`);
      else out.push(`   공식 제재${x.strong ? '' : '(C)'}: ${x.agency} ${x.date} ${x.org}${act ? ` — ${act}` : ''}${x.violation ? ` · 위반 기간 ${x.violation}${x.violationOutside ? '(재임 기간 밖)' : ''}` : ''}${x.detail ? ` · 공개안 못 읽음(${x.detail})` : ''} · ${career} ${x.timing !== 'overlap' ? '시점 미확인' : afterEnd ? `재임 끝(${c.end}) 뒤 제재 — 위반이 재임 중이었는지 원문 확인` : '기간 겹침'}${x.url ? ` · ${x.url}` : ''}`);
      if (!x.count && x.ceoText) out.push(`     제재대상사실 최고 경영자 언급(공개안엔 이름 없음 — 그 사람이라는 근거 아님): 「${clipText(x.ceoText, 160)}」`);
    }
    out.push(`   원문: ${p.url}`);
  }
  if (flagged.length > limit) out.push(`… 남은 ${flagged.length - limit}명(company 낱말로 좁히기)`);
  if (brief && !q && flagged.length) out.push('(합친 화면이라 기사·공식 제재는 건수만 — 내용은 section=exec나 company=사람 이름으로)');
  if (!flagged.length) out.push('표시 있는 사람 없음(조회 실패·검색 한도로 못 본 사람은 미확인).');
  // 주총 이사 후보(출입처 소집공고, 최근 120일) — 선임 전 같은 점검. 후보는 아직 이사가 아니다
  const cands = (doc.candidates ?? []).filter((p) => matches(q, p.company, p.name, p.career, ...(p.flags ?? []).map((f) => `${f.kind} ${f.text}`)));
  if ((doc.candidates ?? []).length) {
    const cf = cands.filter((p) => (p.flags ?? []).length || (p.sanctions ?? []).length);
    out.push(`[주총 이사 후보 점검] 후보 ${(doc.candidates ?? []).length}명 · 표시 ${cf.filter((p) => (p.flags ?? []).length).length}명`);
    for (const p of cf.slice(0, limit)) {
      out.push(`- ${(p.flags ?? []).some((f) => f.tier === 'A') ? 'A' : (p.flags ?? []).length ? 'B' : 'C'} · ${p.company} · ${p.name}${p.birth ? ` ${p.birth}년생` : ''} ${p.reg} 후보 · ${p.report}`);
      for (const f of p.flags ?? []) out.push(`   ${f.kind}: ${f.text}`);
      for (const x of (p.sanctions ?? []).filter((x) => !x.strong).slice(0, 2)) out.push(`   공식 제재(C): ${x.agency} ${x.count ? `${x.org} 제재 ${x.count}건(${x.last && x.last !== x.first ? `${x.first}~${x.last}` : x.first})` : `${x.date} ${x.org}`}`);
      if (p.url) out.push(`   원문: ${p.url}`);
    }
    if (cf.length > limit) out.push(`… 남은 후보 ${cf.length - limit}명(company 낱말로 좁히기)`);
  }
  out.push('   검증 상태: 공개 공시·기사(자동). 확인할 단서일 뿐 — 결격·비위를 단정하지 않는다. 같은 이름의 다른 사람·재직기간 계산 기준은 회사·당사자 확인');
  return out;
}

// 수시 임원 공시·타사 임원 명단(kr-exec-market feed): 독립이사 신고·대표이사 변경(시장 전체 중 출입처 출신·주의 회사 출신)·출입처 소집공고
// 이사 후보, 상장사 등기임원 명단 순환 조회. execSection 뒤에 붙인다.
async function execMarketSection(ctx, q, days, limit, showAll = false) {
  const doc = await readFeed(ctx, 'kr-exec-market');
  if (!doc) return ['\n[수시 임원 공시·타사 임원 명단] 아직 수집 전 — 미확인(매일 06:20·12:20·18:20)'];
  if (doc.broken) return ['\n[수시 임원 공시·타사 임원 명단] 저장 결과 형식 오류 — 미확인'];
  const since = ctx.now.getTime() - days * 86400000;
  const all = (doc.events ?? []).filter((e) => !(Date.parse(e.detectedAt) < since)
    && matches(q, e.company, e.beat, e.text, e.kind, e.source, e.person?.name, e.person?.career, ...(e.flags ?? []).map((f) => `${f.kind} ${f.text}`)));
  const rank = { A: 0, B: 1, C: 2 };
  const rows = all.filter((e) => showAll || q || e.tier !== 'C')
    .sort((a, b) => (rank[a.tier] ?? 3) - (rank[b.tier] ?? 3) || String(b.detectedAt).localeCompare(String(a.detectedAt)));
  const tally = ['A', 'B', 'C'].map((t) => `${t} ${all.filter((e) => e.tier === t).length}`).join(' · ');
  const c = doc.counts ?? {};
  const roster = (doc.checks ?? []).find((k) => k.source === '상장사 등기임원 명단 순환');
  const out = [`\n[수시 임원 공시·타사 임원 명단 · 확인 ${kstAt(doc.generatedAt)}${ageNote(ctx, doc.generatedAt)} · 최근 ${days}일] ${tally}${!showAll && !q && all.some((e) => e.tier === 'C') ? '(C는 show_all=true 또는 company 낱말로)' : ''}`,
    `원천: ${(doc.checks ?? []).map((k) => `${k.source} ${k.status}(${k.returned ?? 0}${k.error ? `, ${k.error}` : ''}${k.pending ? `, 원문 대기 ${k.pending}건` : ''})`).join(' · ')}`
      + ` · 이번 실행 수시 공시 목록 ${c.listed ?? '?'} · 고른 ${c.picked ?? '?'} · 원문 ${c.opened ?? '?'}`
      + (roster ? ` · 명단 순환 ${roster.covered ?? '?'}/${roster.universe ?? '?'}곳 본 적 있음(처음 본 회사는 기준선)` : ''),
    ...(doc.rules ?? []).map((r) => `규칙: ${r}`)];
  for (const e of rows.slice(0, limit)) {
    // 12-20: 사외이사·비상무이사 자리만 지낸 사람은 '출신'이 아니라 '사외이사 경력'(beatBoard — kr_exec_market.beat_word)
    // 12-12: 대표이사 변경은 원천·종류가 같은 말이라 '대표이사 변경 대표이사 변경'으로 두 번 찍혔다 — 같으면 한 번만
    out.push(`- ${e.baseline ? '[지난 공고·기준선] ' : e.detectedAt === doc.generatedAt ? '[신규] ' : ''}${e.tier} · ${kstAt(e.detectedAt)} · ${e.company} · ${e.source && e.source !== e.kind ? `${e.source} ` : ''}${e.kind}${e.beat ? ` · 출입처 ${e.beat} ${e.beatNow ? '현직' : e.beatBoard ? '사외이사 경력' : '출신'}` : ''}`);
    out.push(`   잡힌 사실: ${e.text}`);
    if ((e.flags ?? []).length) out.push(`   표시: ${e.flags.map((f) => `${f.kind} — ${f.text}`).join(' / ')}`);
    out.push(`   원문: ${e.url ?? '링크 없음'}`);
  }
  if (rows.length > limit) out.push(`… 남은 ${rows.length - limit}건(company 낱말로 좁히기)`);
  if (!rows.length) out.push('조건에 맞는 공시·명단 변화 없음(조회 실패·한도로 못 본 것은 0건이 아니라 미확인).');
  // 출입처 출신 타사 등기임원 현황(11-05 기자: "내 출입처 회사들") — 명단 순환에서 본 그대로(기준선 포함)
  const alumni = Object.values(doc.alumni ?? {}).flat();
  if (alumni.length) {
    const byBeat = new Map();
    for (const a of alumni) for (const b of a.beats ?? []) byBeat.set(b, (byBeat.get(b) ?? 0) + 1);
    const tops = [...byBeat.entries()].sort((a, b) => b[1] - a[1]);
    out.push(`\n[출입처 출신 타사 등기임원 현황 · 명단 순환 ${roster?.covered ?? '?'}/${roster?.universe ?? '?'}곳 기준] ${alumni.length}명 — ${tops.slice(0, 12).map(([b, n]) => `${b} ${n}`).join(' · ')}`);
    const hits = q ? alumni.filter((a) => matches(q, a.company, a.name, a.text, ...(a.beats ?? []))) : [];
    if (!q) out.push('(company 낱말 — 출입처·회사·사람 이름 — 으로 명단을 본다. 고위 = 대표·사장·부사장·전무·C레벨·사내이사 경력)');
    for (const a of hits.sort((x, y) => Number(y.senior) - Number(x.senior)).slice(0, limit)) {
      out.push(`- ${a.company} · ${a.name}${a.birth ? ` ${a.birth}년생` : ''} ${a.ofcps}(${a.reg}) · ${(a.beats ?? []).join('·')} ${a.now ? '현직' : a.board ? '사외이사 경력' : '출신'}${a.senior ? '(고위)' : ''} · 경력 「${a.text}」`);
    }
    if (q && hits.length > limit) out.push(`… 남은 ${hits.length - limit}명`);
    if (q && !hits.length) out.push('이 낱말에 맞는 사람 없음(명단 순환이 아직 못 본 회사는 미확인).');
  }
  out.push('   검증 상태: 공개 공시(자동). 경력 칸 낱말 일치 — 같은 이름의 다른 회사·직책일 수 있다. 부실기업·체납·결격 칸은 회사 기재 그대로, 선임 경위·사유는 회사 확인');
  return out;
}

// 12-01: 나라장터 낙찰·계약 업체가 이름만 같은 다른 법인인지 — 출입처 본사 사업자번호(나라장터 부정당제재 감시가 DART 회사 정보에서
// 받아 둔 것)와 견준다. 사업자번호 가운데 두 자리 81·86·87·88은 영리법인 본점(85는 지점 — 공장·지사 번호가 따로 있어 견주지 않는다).
// 운영: 「장흥읍 공영주차타워 … 건물철거 공사」 낙찰자 '주식회사 영풍'(408-81-…)은 고려아연 대주주 영풍(본사 번호 다름)이 아니었다.
export function beatBizMap(sanctions) {
  const m = new Map();
  for (const c of sanctions?.companies ?? []) {
    if (!c?.bizno) continue;
    for (const n of c.names ?? [c.name]) if (n) m.set(n, String(c.bizno).replace(/\D/g, ''));
  }
  return m;
}
// 가운데 두 자리 01~79·90~99는 개인사업자(과세·면세) — 출입처 법인이 아니다(12-01 운영: '한국타이어 파주 봉일천점' 321-04-… 정비 용역 낙찰은 대리점)
const PERSONAL = (b) => { const m = Number(b.slice(3, 5)); return (m >= 1 && m <= 79) || m >= 90; };
export function otherCorp(companies, bizno, beatBiz) {
  const nos = String(bizno ?? '').split(',').map((b) => b.replace(/\D/g, '')).filter((b) => b.length === 10);
  if (!nos.length || !(companies ?? []).length) return null;
  if (nos.every(PERSONAL)) return { company: companies[0], bizno: nos[0], personal: true };
  if (!beatBiz?.size) return null;
  for (const c of companies ?? []) {
    const hq = beatBiz.get(c);
    if (!hq) continue;
    if (nos.includes(hq)) return null;
    const head = nos.filter((b) => /^(?:81|86|87|88)$/.test(b.slice(3, 5)));
    if (head.length === nos.length) return { company: c, bizno: head[0] };
  }
  return null;
}
const bizFmt = (b) => `${b.slice(0, 3)}-${b.slice(3, 5)}-${b.slice(5)}`;
export function otherCorpNote(o) {
  if (!o) return '';
  return o.personal ? ` · ⚠ 사업자번호 ${bizFmt(o.bizno)}는 개인사업자 번호 — 출입처 ${o.company} 법인이 아니라 대리점·판매점일 가능성`
    : ` · ⚠ 사업자번호 ${bizFmt(o.bizno)}가 출입처 ${o.company} 본사 번호와 다름 — 이름만 같은 다른 법인일 가능성(본점 번호끼리 비교)`;
}

// 12-01: 노르웨이 국부펀드(NBIM) 의결권(nbim-votes, nbim_votes_watch.py) — 출입처 주총 안건별 회사 권고와 다른 표·반대 사유(영문 원문).
// NBIM은 주총 전에 투표 의사를 공개한다. kr_signals section=nps(국민연금 의결권) 아래에 붙인다
// 12-01: 같은 주총의 국민연금 표를 옆에 붙인다(블로터 11-23 [단독] 'NBIM 현대모비스 분할 반대', 뒤이은 기사들이 '국부펀드 반대·국민연금 기권'으로 묶었다)
// 국민연금 의결권 늦게 처음 본 옛 기록(12-02 운영): 목록 번호가 다시 매겨진 날 수집기가 15쪽까지 더 읽어 09-03~09-09 주총 기록 3건을
// '처음 본 날 12-02 · [신규]'로 올렸다 — 새 공개가 아니라 전에 안 읽은 쪽의 옛 기록이다. 처음 본 날이 주총일보다 NPS_LATE_DAYS일 넘게 뒤면
// 레이더 새 항목으로 올리지 않고(digest), 구역에서는 [신규] 대신 '늦게 처음 봄'으로 적는다
export const NPS_LATE_DAYS = 30;
export function npsLateDays(x) {
  const seen = kstSeenDay(x?.firstSeen), m = String(x?.meetingDate ?? '');
  if (!seen || !/^\d{4}-\d{2}-\d{2}$/.test(m)) return 0;
  const d = Math.round((Date.parse(`${seen}T00:00:00Z`) - Date.parse(`${m}T00:00:00Z`)) / 86400000);
  return d > NPS_LATE_DAYS ? d : 0;
}
export function npsBeside(m, nps) {
  if (!Array.isArray(nps) || !(m.against || m.soft)) return [];
  const x = nps.find((v) => String(v.meetingDate ?? '') === String(m.date ?? '') && (v.companies ?? []).includes(m.beat));
  if (!x) return [`   같은 주총 국민연금 공개 기록: 아직 없음(주총 뒤 게시가 많음 — 미확인, 0건 아님)`];
  const odd = (x.agenda ?? []).filter((a) => a.vote !== '찬성');
  const a = odd[0];
  return [`   같은 주총 국민연금(기금운용본부 공개): ${(x.votes ?? []).join('·') || '표 미확인'}${a ? ` — ${a.no} ${a.title}: ${a.vote}${a.reason ? ` 「${a.reason}」` : ''}` : ''}${odd.length > 1 ? ` 외 ${odd.length - 1}건` : ''}`];
}

export function nbimSection(doc, q = '', limit = 4, ctx = null, days = 120, nps = null) {
  if (!doc) return ['\n[노르웨이 국부펀드(NBIM) 의결권] 아직 수집 전 — 미확인(0건 아님)'];
  const c = (doc.checks ?? [])[0] ?? {};
  const span = Math.max(Math.min(days, 400), 120);
  const from = new Date((ctx?.now ?? new Date()).getTime() + 9 * 3600000 - span * 86400000).toISOString().slice(0, 10);
  const rank = (m) => (m.against ? 0 : m.soft ? 1 : 2);
  const rows = (doc.meetings ?? []).filter((m) => String(m.date ?? '') >= from && matches(q, m.beat, m.company, ...(m.contrary ?? []).map((x) => x.text)))
    .sort((a, b) => String(b.date ?? '').localeCompare(String(a.date ?? '')) || rank(a) - rank(b));
  const kind = (t) => ({ Annual: '정기주총', Special: '임시주총' }[t] ?? t ?? '주총');
  const out = [`\n[노르웨이 국부펀드(NBIM) 의결권 · 출입처 주총 · 최근 ${span}일 · 확인 ${String(doc.generatedAt ?? '').slice(0, 16)}${ctx ? ageNote(ctx, doc.generatedAt) : ''}] ${rows.length}건`
    + ` · 원천 ${c.source ?? 'NBIM'} ${c.status ?? '?'}(출입처 ${c.companies ?? '?'}곳 중 NBIM 기록 ${c.found ?? '?'}곳${c.error ? `, ${c.error}` : ''})`];
  const today = new Date((ctx?.now ?? new Date()).getTime() + 9 * 3600000).toISOString().slice(0, 10);
  for (const m of rows.slice(0, limit)) {
    // 12-01: 표결 기록이 아직 없는 주총(회의 목록에만 있음) — '다른 표 0건'으로 보이지 않게
    if (!m.items) {
      out.push(`- ${m.date} ${kind(m.type)} · ${m.beat}${m.related ? '(관련 기업)' : ''} (${m.company}) — NBIM 투표 기록 아직 없음(${String(m.date ?? '') >= today ? '회의일 전 — 실행마다 다시 보고, 올라오면 A·B로 올림' : '회의 뒤에도 없음 — 미공개·불행사일 수 있음, 미확인'})`);
      continue;
    }
    out.push(`- ${m.date} ${kind(m.type)}${m.ahead ? '(회의일 전 — 투표 의사)' : ''} · ${m.beat}${m.related ? '(관련 기업)' : ''} (${m.company}) · 안건 ${m.items}건 — 회사 권고와 다른 표 ${m.against + m.soft}건(반대 ${m.against}·기권 등 ${m.soft})`);
    // 12-12 운영: 고려아연 사외이사 3건이 같은 영문 사유 270자를 세 번 되풀이했고, 그 사유는 'implemented governance」'처럼
    // 문장 중간에서 끊겨 있었다(예전 저장분) — 같은 사유는 '위와 같음', 여러 문장 글이 마침표 없이 끝나면 ' …'
    let lastWhy = null;
    for (const x of (m.contrary ?? []).slice(0, 4)) {
      const w = String(x.why ?? '').trim();
      const cut = /\.\s/.test(w) && /[A-Za-z0-9,;]$/.test(w) ? ' …' : '';
      const why = !w ? '' : w === lastWhy ? ' — 사유 위와 같음' : ` — 사유 「${w}${cut}」`;
      if (w) lastWhy = w;
      out.push(`   ${x.no} ${x.text}: 회사 ${x.mgmt} → NBIM ${x.vote}${x.proponent && /^share/i.test(x.proponent) ? ' (주주 제안)' : ''}${why}`);
    }
    if ((m.contrary ?? []).length > 4) out.push(`   … 회사 권고와 다른 표 ${(m.contrary ?? []).length - 4}건 더`);
    out.push(...npsBeside(m, nps));
  }
  if (rows.length > limit) out.push(`… 남은 주총 ${rows.length - limit}건(limit을 늘리거나 company로 좁히기)`);
  if (!rows.length) out.push('없음');
  if ((c.notInNbim ?? []).length) out.push(`   NBIM 기록 없음(보유 안 함·상장 전 등 — 조회 실패 아님): ${c.notInNbim.join('·')}`);
  // 12-01: 투자 제외·관찰 목록(누리집 표) — 출입처가 올라 있으면 그 회사 의결권 기록이 끊긴 까닭
  const xc = (doc.checks ?? []).find((k) => k.source === 'NBIM 투자 제외 목록');
  if (xc) {
    const listed = (xc.beatListed ?? []).map((b) => `${b.beat} ${b.decision}(「${b.criterion}」, ${b.date})`).join(' · ');
    out.push(`   NBIM 투자 제외·관찰 목록(누리집${xc.updated ? `, 갱신 ${xc.updated}` : ''}): ${xc.status === 'ok' ? `${xc.rows}줄` : `미확인(${xc.error ?? '실패'}) — 0건 아님, 앞 실행 표 기준`} · 출입처 ${listed || '없음'}`);
    const xs = (doc.events ?? []).filter((e) => String(e.id ?? '').startsWith('nbimx:') && String(e.detectedAt ?? '').slice(0, 10) >= from).slice(-3).reverse();
    for (const e of xs) out.push(`   ${e.tier} ${e.kind} · ${e.text}`);
  }
  out.push('   검증 상태: NBIM 공개 의결권 기록(자동, 영문 원문 그대로). 회의일 전 기록은 투표 의사(표결 결과 아님). 지분율은 이 기록에 없다 — 회사·NBIM 확인, 같은 날 기사는 news_check');
  return out;
}

// 12-13: 머리말 부처는 수집기가 실제로 읽은 부처(briefingRead)에서 — 재정경제부·보건복지부를 더한 뒤에도 다섯 부처만 적혀 있었다.
const BRIEFING_ORDER = ['기후에너지환경부', '국토교통부', '관세청', '조달청', '고용노동부', '재정경제부', '보건복지부'];
const BRIEFING_SHORT = { 기후에너지환경부: '기후부', 국토교통부: '국토부', 고용노동부: '노동부', 재정경제부: '재경부', 보건복지부: '복지부' };
export function briefingMinistries(doc) {
  const read = (Array.isArray(doc?.briefingRead) ? doc.briefingRead : []).map(String).filter(Boolean);
  const names = read.length ? [...BRIEFING_ORDER.filter((n) => read.includes(n)), ...read.filter((n) => !BRIEFING_ORDER.includes(n))] : BRIEFING_ORDER;
  return names.map((n) => BRIEFING_SHORT[n] ?? n).join('·');
}

const KR_SIGNALS_SECTIONS = ['counterparty', 'exec', 'report', 'energy', 'ftc', 'ftc_press', 'kepco', 'g2b', 'motir', 'briefing', 'province', 'price', 'nps'];
// 12-20 화면: 기본 조회(구역·limit 없이)가 2만 자를 넘어 국민연금 구역 중간에서 잘렸다 — 원자재 가격과 맨 끝의
// 타사 공시 속 출입처·임원 명단 변화·정기보고서 숨은 대목·전기위·원안위가 기본 화면에 한 줄도 안 보였다. kr_official처럼 구역마다 건수를 줄여 다 싣는다
export async function krSignals(ctx, args) {
  const section = KR_SIGNALS_SECTIONS.includes(args.section) ? args.section : null;
  const hasLimit = args.limit !== undefined && args.limit !== null && args.limit !== '';
  if (section || hasLimit) return krSignalsBody(ctx, args);
  let text = await krSignalsBody(ctx, args, 0, true);
  if (typeof text !== 'string') return text;
  // 12-20 저녁: 국내 공식과 같게 — 넘치면 규칙 줄·긴 줄부터 줄이고, 그래도 넘칠 때 건수를 줄인다
  const compact = (t) => compactCombined(t, 'kepco·g2b·nps·price·exec 등으로');
  if (text.length > MAX_TEXT - 500) text = compact(text);
  for (const lim of [10, 5, 3, 2, 1]) {
    if (text.length <= MAX_TEXT - 500) break;
    const t = await krSignalsBody(ctx, { ...args, limit: lim }, lim, true);
    if (typeof t !== 'string') return t;
    text = compact(t);
  }
  return textResult(text);
}

async function krSignalsBody(ctx, args, squeezed = 0, raw = false) {
  const energyQ = String(args.company ?? '').trim();
  const counterparty = !args.section || args.section === 'counterparty'
    ? await counterpartySection(ctx, energyQ, clampInt(args.days, 1, 120, 30), clampInt(args.limit, 1, 60, 15), args.include_mentions === true || args.include_mentions === 'true') : [];
  if (args.section === 'counterparty') return textResult(counterparty.join('\n').trim());
  const exec = !args.section || args.section === 'exec'
    ? await execSection(ctx, energyQ, clampInt(args.days, 1, 120, args.section === 'exec' ? 60 : 14), clampInt(args.limit, 1, 80, args.section === 'exec' ? 25 : 8),
      args.show_all === true || args.show_all === 'true', Boolean(squeezed) && !args.section) : [];
  if (args.section === 'exec') return textResult(exec.join('\n').trim());
  const report = !args.section || args.section === 'report'
    ? await reportNotesSection(ctx, energyQ, clampInt(args.days, 1, 120, args.section === 'report' ? 45 : 14), clampInt(args.limit, 1, 80, args.section === 'report' ? 30 : 6)) : [];
  if (args.section === 'report') return textResult(report.join('\n').trim());
  const energy = [...counterparty, ...exec, ...report, ...(!args.section || args.section === 'energy'
    ? await energySection(ctx, energyQ, clampInt(args.days, 1, 365, 60), clampInt(args.limit, 1, 60, 15)) : [])];
  if (args.section === 'energy') return textResult(energy.join('\n').trim());
  const doc = await readFeed(ctx, 'kr-signals');
  if (!doc) return energy.length ? textResult([missing('공정위 의결서·한전 입찰·원자재 가격', '평일 08:30·15:20').content[0].text, ...energy].join('\n'), true) : missing('공정위 의결서·한전 입찰·원자재 가격', '평일 08:30·15:20');
  if (doc.broken) return textResult(['저장된 국내 신호 결과 형식 오류 — 미확인.', ...energy].join('\n'), true);
  const section = ['ftc', 'ftc_press', 'kepco', 'g2b', 'motir', 'briefing', 'province', 'price', 'nps'].includes(args.section) ? args.section : null;
  const q = String(args.company ?? '').trim();
  const days = clampInt(args.days, 1, 365, 60);
  const limit = clampInt(args.limit, 1, 60, 15);
  const checks = doc.checks ?? [];
  // 12-19: 12-18 기자 결정으로 끈 원천(공정위 의결서 — robots.txt)이 'off' 그대로 미확인 목록에 섞였다 — 끈 원천은 따로 적고 실패로 세지 않는다
  const off = checks.filter((c) => c.status === 'off');
  const bad = checks.filter((c) => c.status !== 'ok' && c.status !== 'off');
  const runNote = await runFailNote(ctx, 'kr-signals.yml', doc.generatedAt);
  const out = [`국내 신호(공정위 의결서·심의안건·보도자료·한전 전자입찰·나라장터 낙찰·계약·국민연금 의결권·부처 보도자료·원자재 가격) · 확인 ${String(doc.generatedAt).slice(0, 16)}${ageNote(ctx, doc.generatedAt)}`,
    ...(runNote ? [runNote] : []),
    `질의 ${checks.length - bad.length - off.length}/${checks.length - off.length} 정상${bad.length ? ` · 미확인(0건 아님): ${bad.slice(0, 6).map((c) => `${c.source}(${c.error ?? c.status}${c.pending ? `, 전문 대기 ${c.pending}건` : ''})`).join(', ')}` : ''}`
      + `${off.length ? ` · 꺼 둔 원천: ${off.map((c) => `${c.source} ${c.note ?? '끔'}`).join(', ')} — 새 항목은 안 들어옴` : ''}`,
    ...(doc.rules ?? []).map((r) => `규칙: ${r}`),
    ...(squeezed ? [`〔응답 예산(2만 자)을 넘어 구역마다 ${squeezed}건씩만 실음 — 한 구역 전부는 section=(kepco·g2b·nps·price·counterparty·exec 등)이나 company로 좁혀 보기〕`] : [])];
  if (!section || section === 'ftc') {
    const from = new Date(ctx.now.getTime() + 9 * 3600000 - days * 86400000).toISOString().slice(0, 10);
    const rows = (doc.decisions ?? []).filter((d) => String(d.decidedOn ?? '') >= from || String(d.fileDate ?? '') >= from)
      .filter((d) => matches(q, d.name, ...(d.mentions ?? []).map((m) => m.company)))
      .filter((d) => args.include_mentions === true || args.include_mentions === 'true' || (d.mentions ?? []).some((m) => m.role !== '본문 언급' && !m.related));
    const f = checks.find((c) => c.source === '공정위 의결서');
    out.push(`\n[공정위 의결서 · 의결일 또는 파일 등록 최근 ${days}일 · 출입처가 피심인·발주처·사건명에 있는 것] ${rows.length}건${f?.status === 'off' ? ` (수집 ${f.note ?? '끔'} · 아래는 끄기 전에 받은 것)` : f ? ` (목록 ${f.listed ?? '?'}건, 전문 읽음 ${f.read ?? 0}·대기 ${f.pending ?? 0})` : ''}`);
    out.push('(본문에만 이름이 나오는 의결서는 include_mentions=true로 본다 — 시장점유율 표·경쟁사 언급이 대부분)');
    for (const d of rows.slice(0, limit)) {
      const roles = (d.mentions ?? []).map((m) => `${m.company} ${m.role}${m.related ? '(관련 기업)' : ''}${(m.orderAmounts ?? []).length ? ` · 주문 금액 ${m.orderAmounts.join(', ')}` : ''}`).join(' / ');
      out.push(`- ${d.isNew ? '[신규] ' : ''}의결 ${d.decidedOn} · 파일 등록 ${d.fileDate ?? '?'} · ${d.action}${(d.flags ?? []).length ? ` · ${d.flags.join('·')}` : ''}`);
      out.push(`   사건명: ${d.name}`);
      out.push(`   출입처: ${roles}`);
      const resp = (d.mentions ?? []).find((m) => m.role === '피심인');
      if (resp?.snippet) out.push(`   원문 발췌: ${resp.snippet.slice(0, 220)}`);
      else if (d.orderExcerpt && (d.mentions ?? []).some((m) => m.role !== '본문 언급')) out.push(`   주문 첫머리: ${d.orderExcerpt.slice(0, 200)}`);
      if (d.note) out.push(`   ⚠ ${d.note}`);
      out.push(`   원문: ${d.url} · ${d.decisionNo} · 사건번호 ${(d.caseNos ?? []).join(', ')}`);
    }
    if (rows.length > limit) out.push(`… 남은 ${rows.length - limit}건(limit을 늘리거나 company로 좁히기)`);
    if (!rows.length) out.push('없음(전문 대기·목록 실패분은 미확인)');
    out.push('   검증 상태: 공정위 공개 의결서(자동 대조). 보도자료·선행 기사 여부는 news_check, 금액·감경은 원문에서 확인');
    // 12-01: 심의안건(전원회의·소회의 의안) — 의결서·보도자료보다 먼저 사건명이 공개된다
    const gc = checks.find((c) => c.source === '공정위 심의안건');
    if (!Array.isArray(doc.ftcAgenda)) out.push('\n[공정위 심의안건] 아직 수집 전 — 미확인(0건 아님)');
    else {
      const today = new Date(ctx.now.getTime() + 9 * 3600000).toISOString().slice(0, 10);
      const ag = doc.ftcAgenda.map((a) => ({ a, hit: (a.cases ?? []).filter((c) => (c.companies ?? []).length || (args.include_mentions === true && (c.related ?? []).length)) }))
        .filter(({ a, hit }) => (hit.length || q) && matches(q, a.title, ...(a.cases ?? []).flatMap((c) => [c.name, ...(c.companies ?? [])])));
      out.push(`\n[공정위 심의안건 · 전원회의·소회의 의안(심의 전 사건명) · 출입처 사건 있는 회의 · 최근 60일] ${ag.length}건${gc?.error ? ` · 미확인(0건 아님): ${gc.error}` : ''}`);
      for (const { a, hit } of ag.slice(0, limit)) {
        out.push(`- ${a.isNew ? '[신규] ' : ''}심의 ${a.date}${a.date >= today ? '(예정)' : ''} · ${a.kind} · ${a.title} · 게시 ${a.posted} · 사건 ${(a.cases ?? []).length}건`);
        for (const c of (hit.length ? hit : a.cases ?? []).slice(0, 5)) out.push(`   ${c.no} ${c.name}${(c.companies ?? []).length ? ` — 출입처 ${c.companies.join('·')}` : (c.related ?? []).length ? ` — 관련 기업 ${c.related.join('·')}` : ''}`);
        if (a.fileError) out.push(`   ⚠ 의안 파일 못 읽음(${a.fileError}) — 원문에서 확인`);
        out.push(`   원문: ${a.url}`);
      }
      if (!ag.length) out.push('없음(의안 파일을 못 읽은 회의는 미확인)');
      out.push('   검증 상태: 공정위 심의안건 게시판(의안 한글 파일 자동 판독). 심의 전이라 결과 미정. 공정위 기자단 규약상 엠바고가 있을 수 있음 — 기사화 전 대변인실 확인');
    }
  }
  if (!section || section === 'ftc_press') {
    const from = new Date(ctx.now.getTime() + 9 * 3600000 - Math.min(days, 60) * 86400000).toISOString().slice(0, 10);
    const rows = (doc.ftcPress ?? []).filter((x) => String(x.date ?? '') >= from && matches(q, x.title, x.dept, ...(x.companies ?? []), ...(x.related ?? [])));
    if (!Array.isArray(doc.ftcPress)) out.push('\n[공정위 보도·참고·설명자료] 아직 수집 전 — 미확인(0건 아님)');
    else {
      out.push(`\n[공정위 보도·참고·설명자료 · 제목에 출입처 이름·출입 업종 낱말 · 최근 ${Math.min(days, 60)}일] ${rows.length}건`);
      for (const x of rows.slice(0, limit)) {
        out.push(`- ${x.isNew ? '[신규] ' : ''}${x.date} · ${x.dept} · ${x.kind}`);
        out.push(`   제목: ${x.title}${(x.companies ?? []).length ? ` · 출입처 이름: ${x.companies.join('·')}` : ''}${(x.related ?? []).length ? ` · 관련 기업: ${x.related.join('·')}` : ''}`);
        out.push(`   원문: ${x.url}`);
      }
      if (rows.length > limit) out.push(`… 남은 ${rows.length - limit}건(limit을 늘리거나 company로 좁히기)`);
      if (!rows.length) out.push('없음');
      out.push('   검증 상태: 공정위 공개 발표(누리집 게시판 목록). 의결서는 몇 달 뒤 공개 — 금액·피심인 범위는 첨부 원문에서 확인, 같은 날 기사는 news_check');
    }
  }
  if (!section || section === 'kepco') {
    const k = checks.find((c) => c.source === '한전 전자입찰');
    if (k?.status === 'unset') out.push('\n[한전 전자입찰] 미설정 — GitHub Secrets에 KEPCO_API_KEY(전력데이터개방포털 40자리 키) 필요. 0건이 아니라 미확인.');
    else {
      // 12-12: 한전 조회가 11-28부터 실패해 11-02·11-10에 신청 마감한 공고가 '입찰진행'으로 계속 보였다 — 오늘(KST)보다 앞선 마감엔 '(지남)'을 붙인다
      const today = new Date(ctx.now.getTime() + 9 * 3600000).toISOString().slice(0, 10);
      // 12-19 15:5x: 534건 중 462건이 마감 지남인데 추정가격 순이라 맨 위 3줄이 모두 '(지남)'이었다 — 아직 마감 전인 공고를 먼저 보인다
      const shut = (x) => (closedBefore(x.closeAt, today) ? 1 : 0);
      const rows = (doc.kepco ?? []).filter((x) => matches(q, x.name, x.company, x.place))
        .sort((a, b) => shut(a) - shut(b) || (b.price ?? 0) - (a.price ?? 0) || String(b.noticeDate).localeCompare(String(a.noticeDate)));
      out.push(`\n[한전 전자입찰 · 전력기기·전선 자재구매(+HVDC·765kV급 공사) · ${rows.some(shut) ? '마감 전 먼저, ' : ''}추정가격 큰 순] ${rows.length}건`);
      // 11-29: 조회가 실패하면 수집기는 예전 목록을 그대로 둔다 — 진행 상태·신청 마감이 지금과 다를 수 있다고 적는다
      if (k && k.status !== 'ok') {
        const seen = (doc.kepco ?? []).map((x) => String(x.firstSeen ?? '')).sort().pop();
        out.push(`   ⚠ 이번 조회 실패(${k.error ?? k.status}) — 아래는 ${k.lastOk ? `마지막 성공 조회(${String(k.lastOk).slice(0, 16).replace('T', ' ')})` : `예전 조회(마지막 성공 시각 미기록 · 새 공고를 마지막으로 본 때 ${seen ? seen.slice(0, 16).replace('T', ' ') : '모름'})`} 목록 그대로 — 진행 상태·신청 마감은 지금과 다를 수 있음`);
        const gone = rows.filter((x) => closedBefore(x.closeAt, today)).length;
        if (gone) out.push(`   그중 신청 마감이 오늘(${today})보다 앞선 공고 ${gone}건 — '입찰진행'·'공고진행'은 예전 조회 때 상태(유찰·재공고·낙찰 여부 미확인)`);
      }
      for (const x of rows.slice(0, limit)) {
        out.push(`- ${x.isNew ? '[신규] ' : ''}공고 ${ymd8(x.noticeDate)} · ${x.company} · ${x.state}${x.big ? ' · 대형' : ''} · 추정가격 ${eok(x.price)}`);
        out.push(`   입찰건명: ${x.name}${x.closeAt ? ` · 신청 마감 ${closeAtText(x.closeAt)}${closedBefore(x.closeAt, today) ? '(지남)' : ''}` : ''}`);
        out.push(`   공고번호 ${x.no}${(x.files ?? []).length ? ` · 첨부 ${x.files.slice(0, 2).join(', ')}` : ''} (원문: 한전 전자조달 srm.kepco.net에서 공고번호로)`);
      }
      if (rows.length > limit) out.push(`… 남은 ${rows.length - limit}건(limit을 늘리거나 company로 좁히기)`);
      if (!rows.length) out.push('없음');
      out.push('   검증 상태: 발주 공고(추정가격). 낙찰사·계약금액이 아니다');
    }
  }
  if (!section || section === 'motir') {
    const from = new Date(ctx.now.getTime() + 9 * 3600000 - Math.min(days, 60) * 86400000).toISOString().slice(0, 10);
    const rows = (doc.motir ?? []).filter((x) => String(x.date ?? '') >= from && matches(q, x.title, x.dept, ...(x.companies ?? [])));
    out.push(`\n[산업통상부 보도·참고자료 · 출입처 업종 낱말·출입처 이름 · 최근 ${Math.min(days, 60)}일] ${rows.length}건`);
    for (const x of rows.slice(0, limit)) {
      out.push(`- ${x.isNew ? '[신규] ' : ''}${x.date} · ${x.dept} · ${x.kind}${x.embargo ? ` · 엠바고(${x.embargo})` : ''}`);
      out.push(`   제목: ${x.title}${(x.companies ?? []).length ? ` · 출입처 이름: ${x.companies.join('·')}` : ''}`);
      const t = x.trade;
      if (t?.items) {
        const parts = Object.entries(t.items).map(([k, v]) => `${k} ${v.value}억달러(${v.yoy}%)`);
        out.push(`   ${t.period} 수출${t.exports ? ` ${t.exports.value}억달러(${t.exports.yoy}%)` : ''} · 출입처 품목: ${parts.join(' · ') || '표 해석 실패 — 원문 확인'}${t.tableError ? ` (⚠ ${t.tableError})` : ''}`);
      } else if (t?.error) out.push(`   ⚠ 본문 조회 실패(${t.error}) — 원문 확인`);
      out.push(`   원문: ${x.url}`);
    }
    if (rows.length > limit) out.push(`… 남은 ${rows.length - limit}건(limit을 늘리거나 company로 좁히기)`);
    if (!rows.length) out.push('없음');
    out.push('   검증 상태: 정부 공개 발표. 단독 근거가 아니다 — 같은 날 기사 확인(news_check), 엠바고 준수');
  }
  if (!section || section === 'briefing') {
    const from = new Date(ctx.now.getTime() + 9 * 3600000 - Math.min(days, 60) * 86400000).toISOString().slice(0, 10);
    const rows = (doc.briefing ?? []).filter((x) => String(x.date ?? '') >= from && matches(q, x.title, x.ministry, ...(x.companies ?? [])));
    if (!Array.isArray(doc.briefing)) out.push(`\n[부처 보도자료(${briefingMinistries(doc)})] 아직 수집 전 — 미확인(0건 아님)`);
    else {
      out.push(`\n[부처 보도자료(정책브리핑 목록: ${briefingMinistries(doc)}) · 제목에 출입처 이름·업종 낱말 · 최근 ${Math.min(days, 60)}일] ${rows.length}건`);
      for (const x of rows.slice(0, limit)) {
        out.push(`- ${x.isNew ? '[신규] ' : ''}${x.date} · ${x.ministry}`);
        out.push(`   제목: ${x.title}${(x.companies ?? []).length ? ` · 출입처 이름: ${x.companies.join('·')}` : ''}`);
        out.push(`   원문: ${x.url}`);
      }
      if (rows.length > limit) out.push(`… 남은 ${rows.length - limit}건(limit을 늘리거나 company로 좁히기)`);
      if (!rows.length) out.push('없음');
      out.push('   검증 상태: 정부 공개 발표(제목만 저장). 내용·수치·엠바고는 원문에서 확인, 같은 날 기사는 news_check');
    }
  }
  if (!section || section === 'g2b') {
    const bizMap = beatBizMap(await readFeed(ctx, 'procurement-sanctions'));
    // 12-12: 사업자번호로 보아 이름만 같은 다른 법인·개인사업자인 줄은 금액과 상관없이 뒤로 — 12-12 운영: 함양군 공사를 딴 '주식회사 영풍'(611-81-…)
    // 3줄이 기아 렌탈·공용차 계약보다 위에 떴다(경고는 붙어 있었지만 줄 수 한도 안 자리를 먼저 차지했다)
    const otherLast = (x) => (otherCorp(x.companies, x.bizno, bizMap) ? 1 : 0);
    const ga = checks.find((c) => c.source === '나라장터 낙찰');
    if (!Array.isArray(doc.g2bAwards)) out.push('\n[나라장터 낙찰 · 출입처가 낙찰자] 아직 수집 전 — 미확인(0건 아님)');
    else if (ga?.status === 'unset') out.push('\n[나라장터 낙찰] 미설정 — G2B_API_KEY 또는 CUSTOMS_API_KEY 필요. 0건이 아니라 미확인.');
    else {
      const from = new Date(ctx.now.getTime() + 9 * 3600000 - Math.min(days, 60) * 86400000).toISOString().slice(0, 10);
      const rows = (doc.g2bAwards ?? []).filter((x) => String(x.date ?? '') >= from && matches(q, x.title, x.winner, x.buyer, ...(x.companies ?? []), ...(x.related ?? [])))
        .sort((a, b) => otherLast(a) - otherLast(b) || (b.amount ?? 0) - (a.amount ?? 0));
      out.push(`\n[나라장터 낙찰 · 출입처가 낙찰자 · 낙찰일 최근 ${Math.min(days, 60)}일 · 금액 큰 순 · 다른 법인 의심 줄은 맨 뒤] ${rows.length}건${ga?.error ? ` · 미확인(0건 아님): ${ga.error}` : ''}`);
      for (const x of rows.slice(0, limit)) {
        const oc = otherCorp(x.companies, x.bizno, bizMap);
        out.push(`- ${x.isNew ? '[신규] ' : ''}${x.date} · ${x.kind} · ${x.winner}${(x.related ?? []).length && !(x.companies ?? []).length ? '(관련 기업)' : ''}${x.big && !oc ? ' · 큰 낙찰' : ''} · ${eok(x.amount)}${x.rate ? ` · 낙찰률 ${x.rate}%` : ''}${otherCorpNote(oc)}`);
        out.push(`   공고: 「${x.title}」 · 수요기관 ${x.buyer} · 공고번호 ${x.noticeNo}${x.bidders ? ` · 참가 ${x.bidders}곳` : ''} · 사업자번호 ${x.bizno || '?'} (원문: 나라장터에서 공고번호로)`);
      }
      if (rows.length > limit) out.push(`… 남은 ${rows.length - limit}건(limit을 늘리거나 company로 좁히기)`);
      if (!rows.length) out.push('없음');
      out.push('   검증 상태: 조달청 낙찰정보(자동). 낙찰은 계약 체결이 아니다 — 계약·납품은 나라장터 계약정보·회사로 확인. 한전 자체 조달·수의계약은 없음');
    }
    // 12-01: 나라장터 계약(조달청 계약정보서비스) — 출입처가 계약 업체. 수의계약·단가계약 포함
    const gk = checks.find((c) => c.source === '나라장터 계약');
    if (!Array.isArray(doc.g2bContracts)) out.push('\n[나라장터 계약 · 출입처가 계약 업체] 아직 수집 전 — 미확인(0건 아님)');
    else if (gk?.status === 'unset') out.push('\n[나라장터 계약] 미설정 — G2B_API_KEY 필요. 0건이 아니라 미확인.');
    else {
      const cdays = Math.min(days, 90);
      const from = new Date(ctx.now.getTime() + 9 * 3600000 - cdays * 86400000).toISOString().slice(0, 10);
      // 12-24 운영: 계약일 칸이 앞날인 줄(두산에너빌리티 「동계 신촌지구 마을하수도 설치공사(4차)」 2027-12-10, 등록 12-14)이
      // '최근 2일' 목록 맨 위에 계속 떴다 — 앞날 계약일은 최근 필터를 늘 통과한다. 오늘(또는 수집일) 뒤 계약일은 세지 않고 처음 본 날로 본다
      const today = new Date(Math.max(ctx.now.getTime(), Date.parse(doc.generatedAt ?? '') || 0) + 9 * 3600000).toISOString().slice(0, 10);
      const inWindow = (d) => d >= from && d <= today;
      const rows = doc.g2bContracts.filter((x) => (inWindow(String(x.date ?? '').slice(0, 10)) || inWindow(String(x.firstSeen ?? '').slice(0, 10)))
        && matches(q, x.title, x.corp, x.buyer, x.agency, ...(x.companies ?? []), ...(x.related ?? [])))
        .sort((a, b) => otherLast(a) - otherLast(b) || Math.max(b.amount ?? 0, b.total ?? 0) - Math.max(a.amount ?? 0, a.total ?? 0));
      // 12-01: 같은 업체·계약명·금액·계약일인데 계약번호만 다른 줄(효성중공업 광주환경공단 DCS 공사 R26TE20390721·R26TE20431170)은 한 줄로 —
      // 재등록·정정일 수 있어 계약번호를 모두 적는다(같은 계약인지는 나라장터에서 확인)
      // 12-01 17:10 운영: 날짜까지 넣은 열쇠로는 실제 두 줄이 안 합쳐졌다(한쪽 계약일 칸이 비어 처음 본 날로 보였을 가능성) — 사업자번호 숫자·계약명(공백·전각 무시)·금액만
      const twinKey = (x) => [String(x.bizno ?? '').replace(/\D/g, '') || x.corp, String(x.title ?? '').normalize('NFKC').replace(/[\s\u200b-\u200d\ufeff]+/g, ''), Number(x.amount ?? x.total ?? 0)].join('|');
      const twins = new Map();
      for (const x of rows) twins.set(twinKey(x), [...(twins.get(twinKey(x)) ?? []), x]);
      // 12-12 운영: 도림천 빗물배수터널(3차) 금액 변경 줄(R26TE20840588, 624억→613억 · 앞 계약 R26TE20762235)과 그 앞 계약 줄(624억)이 두 줄로 —
      // 같은 업체·계약명의 줄이 '앞 계약'으로 가리킨 계약번호는 변경 줄에 합친다(변경 줄에 바뀌기 전 금액과 앞 계약 번호가 이미 있다)
      const sameCo = (a, b) => (String(a.bizno ?? '').replace(/\D/g, '') || a.corp) === (String(b.bizno ?? '').replace(/\D/g, '') || b.corp)
        && twinKey(a).split('|')[1] === twinKey(b).split('|')[1];
      const replacedBy = new Map();
      for (const x of rows) if (x.sameRef && x.prevAmount != null) for (const y of rows) if (y !== x && y.contractNo === x.sameRef && sameCo(x, y)) replacedBy.set(y, x);
      const shown = rows.filter((x) => twins.get(twinKey(x))[0] === x && !replacedBy.has(x));
      const lateDays = (x) => { const a = Date.parse(String(x.date ?? '')), b = Date.parse(String(x.registered ?? '').slice(0, 10)); return Number.isFinite(a) && Number.isFinite(b) ? Math.round((b - a) / 86400000) : 0; };
      out.push(`\n[나라장터 계약 · 출입처가 계약 업체 · 계약일·등록일 최근 ${cdays}일 · 금액 큰 순 · 다른 법인 의심 줄은 맨 뒤] ${shown.length}건${shown.length !== rows.length ? `(계약번호만 다른 같은 줄 ${rows.length - shown.length}건 합침)` : ''}${gk?.error ? ` · 일부 미확인: ${gk.error}` : ''}`);
      for (const x of shown.slice(0, limit)) {
        const tw0 = twins.get(twinKey(x)).slice(1);
        // 12-19 04:50 운영: 에쓰오일 항공유 R26TE20565660 줄이 '같은 계약참조번호 앞 계약 R26TE20437021의 변경·차수'라고 적고서
        // 바로 아래 같은 줄 안내에 R26TE20437021을 다시 놓고 '재등록·정정일 수 있음, 같은 계약인지 나라장터에서 확인'이라 했다(10줄 중 5줄).
        // 같은 줄이 바로 그 앞 계약이면 관계는 이미 계약참조번호로 알려져 있다 — 앞 계약 칸에 계약일과 '금액 그대로'를 적고 같은 줄 안내에서 뺀다
        const refTw = x.sameRef ? tw0.filter((t) => t.contractNo === x.sameRef) : [];
        const tw = tw0.filter((t) => !refTw.includes(t));
        // 12-12 운영: GS칼텍스 함정유류 R26TE20551304(12-04)가 [신규]로 떴는데 같은 업체·계약명·금액 줄 R26TE20423387(07-27)을 앞서 봤다 —
        // 앞서 본 같은 줄이 있으면 [신규]를 떼고 같은 줄 안내에 그 사정을 적는다
        const seenTwin = x.isNew && tw0.some((t) => !t.isNew);
        const refNote = [...replacedBy.values()].includes(x) ? '(앞 계약 줄은 이 줄에 합침)'
          : refTw.length ? `(앞 계약 ${refTw[0].date ? `계약일 ${refTw[0].date}` : '계약일 칸 비어 있음'} · 금액 그대로 — 앞 계약 줄은 이 줄에 합침${seenTwin && !tw.length ? ' · 앞서 본 줄이라 [신규] 표시 안 함' : ''})` : '';
        const amt = x.total && x.total !== x.amount ? `금회 ${eok(x.amount)}·총 ${eok(x.total)}` : eok(x.amount ?? x.total);
        const oc = otherCorp(x.companies, x.bizno, bizMap);
        out.push(`- ${x.isNew && !seenTwin ? '[신규] ' : ''}${x.date || String(x.firstSeen ?? '').slice(0, 10)} · ${x.kind} · ${x.corp}${(x.related ?? []).length && !(x.companies ?? []).length ? '(관련 기업)' : ''}`
          + `${x.partners > 1 ? `(공동계약 ${x.partners}곳)` : ''}${x.big && !oc ? ' · 큰 계약' : ''} · ${amt} · ${x.method || '계약방법 미기재'}`
          + `${x.prevAmount != null ? ` · 금액 바뀜 ${eok(x.prevAmount)}→${eok(x.amount)}` : ''}${x.sameRef ? ` · 같은 계약참조번호 앞 계약 ${x.sameRef}의 변경·차수${refNote}` : ''}${otherCorpNote(oc)}`
          + (/단가/.test(`${x.title ?? ''} ${x.method ?? ''}`) ? ' · 단가계약(금액은 한도·추정일 수 있음)' : ''));
        out.push(`   계약: 「${x.title}」 · 수요기관 ${x.buyer || '?'} · 계약기관 ${x.agency || '?'}${x.period ? ` · 기간 ${x.period}` : ''}${x.longTerm ? ` · ${x.longTerm}` : ''}`
          + ` · 계약번호 ${x.contractNo}${x.noticeNo ? ` · 공고 ${x.noticeNo}` : ''} · 사업자번호 ${x.bizno || '?'} (원문: 나라장터에서 계약번호로)`
          + (lateDays(x) > 7 ? ` · 등록 ${String(x.registered).slice(0, 10)}(계약일보다 ${lateDays(x)}일 늦게 — 계약 자체는 새 일이 아닐 수 있음)` : '') + g2bAheadNote(x));
        if (tw.length) out.push(`   같은 업체·계약명·금액 줄이 계약번호만 달리 ${tw.length + 1}건(${[x, ...tw].map((t) => `${t.contractNo}${t.date ? ` 계약일 ${t.date}` : ' 계약일 칸 비어 있음'}`).join(' · ')}) — 재등록·정정일 수 있음, 같은 계약인지 나라장터에서 확인${seenTwin ? ' · 앞서 본 같은 줄이 있어 [신규] 표시 안 함' : ''}`);
      }
      if (!rows.length) out.push('없음');
      out.push('   검증 상태: 조달청 계약정보(자동, 지난 실행 이후 등록분). 업체 칸 이름 규칙 일치 — 같은 이름 다른 회사는 사업자번호로 확인. 한전 자체 조달은 없음');
    }
  }
  // 12-01: 국민연금 의결권 행사내역(기금운용본부 공개 목록) — 출입처 주총 안건별 찬성·반대·기권과 반대 사유
  if (!section || section === 'nps') {
    const nc = checks.find((c) => c.source === '국민연금 의결권 행사');
    if (!Array.isArray(doc.npsVotes)) out.push('\n[국민연금 의결권 행사] 아직 수집 전 — 미확인(0건 아님)');
    else {
      const ndays = Math.min(days, 120);
      const from = new Date(ctx.now.getTime() + 9 * 3600000 - ndays * 86400000).toISOString().slice(0, 10);
      const rank = (x) => ((x.votes ?? []).includes('반대') ? 0 : (x.votes ?? []).some((v) => v !== '찬성') ? 1 : 2);
      const rows = doc.npsVotes.filter((x) => (String(x.firstSeen ?? '').slice(0, 10) >= from || String(x.meetingDate ?? '') >= from)
        && matches(q, x.name, ...(x.companies ?? []), ...(x.agenda ?? []).map((a) => a.title)))
        // 12-12 운영: 주총 몇 달 뒤 늦게 처음 본 옛 기록 8건(3·4·7·9월 주총, 12-02 처음 봄)이 맨 위를 차지해 11-24 현대모비스·11-27 현대위아
        // 기권이 맨 아래로 밀렸다 — 늦게 처음 본 기록은 반대·기권이어도 제때 본 기록 뒤로
        // 12-19 04:55 운영: section=nps에서는 rank를 안 써서, 머리글은 '반대·기권 먼저'인데 늦게 본 기록 중 태광산업 3월 정기주총(반대 5건)이
        // 찬성뿐인 고려아연·HD현대일렉트릭·금호타이어·기아·롯데케미칼 뒤 맨 아래에 놓였다 — 구역 보기도 머리글대로 반대·기권 먼저
        .sort((a, b) => (npsLateDays(a) > 0) - (npsLateDays(b) > 0) || rank(a) - rank(b)
          || String(b.firstSeen ?? '').localeCompare(String(a.firstSeen ?? '')) || (b.no ?? 0) - (a.no ?? 0));
      out.push(`\n[국민연금 의결권 행사 · 출입처 주총 · 기금운용본부 공개 목록 · 최근 ${ndays}일 · 반대·기권 먼저] ${rows.length}건${nc?.error ? ` · 미확인(0건 아님): ${nc.error}` : ''}`);
      for (const x of rows.slice(0, section ? limit : Math.min(limit, 5))) {
        const odd = (x.agenda ?? []).filter((a) => a.vote !== '찬성');
        // 12-01: 처음 본 날이 주총일보다 앞이면 '주총 전 공개'(사전공시) — NBIM처럼 주총 전에 표가 알려지는 경우가 단독이 난다(블로터 11-23)
        const seen = kstSeenDay(x.firstSeen);   // 12-02: 한국 날짜(UTC 앞 10자는 09시 전에 본 것을 하루 앞으로 찍었다)
        const pre = seen && seen < String(x.meetingDate ?? '');
        const late = npsLateDays(x);
        out.push(`- ${x.isNew ? (late ? `[늦게 처음 봄 — 주총 ${late}일 뒤, 새 공개 아닐 수 있음] ` : '[신규] ') : ''}${x.meetingDate} ${x.kind} · ${(x.companies ?? []).join('·')} (${x.name}) · 안건 ${(x.agenda ?? []).length}건 — ${(x.votes ?? []).join('·') || '표 미확인'} · 처음 본 날 ${seen}${pre ? '(주총 전 공개)' : ''}`);
        // 12-13 화면: 고려아연 안건 7건 중 4건만, 태광 반대·미행사 7건 중 4건만 보이고 나머지 수가 없었다(미행사 3건이 사라짐)
        const listed = odd.length ? odd : (x.agenda ?? []);
        for (const a of listed.slice(0, 4)) out.push(`   ${a.no} ${a.title}: ${a.vote}${a.reason ? ` — 사유 「${a.reason}」` : ''}${a.basis ? ` (${a.basis})` : ''}`);
        const unlisted = listed.slice(4);
        if (unlisted.length && !odd.length) out.push(`   그 밖 ${unlisted.length}건 찬성`);
        else if (unlisted.length) out.push(`   그 밖 찬성 아닌 안건 ${unlisted.length}건(${[...unlisted.reduce((m, a) => m.set(a.vote, (m.get(a.vote) ?? 0) + 1), new Map())].map(([v, n]) => `${v} ${n}`).join('·')}) — 원문에서 확인`);
        if (odd.length && (x.agenda ?? []).length > odd.length) out.push(`   그 밖 ${(x.agenda ?? []).length - odd.length}건 찬성`);
        if (x.detailError) out.push(`   ⚠ 상세 표 못 읽음(${x.detailError}) — 원문에서 확인`);
        out.push(`   원문: ${x.url}`);
      }
      const npsShown = section ? limit : Math.min(limit, 5);
      if (rows.length > npsShown) out.push(`… 남은 ${rows.length - npsShown}건(limit을 늘리거나 company로 좁히기)`);
      if (!rows.length) out.push('없음');
      out.push('   검증 상태: 국민연금 기금운용본부 공개 기록(자동). 주총 뒤 올라오는 것이 많다 — 사전 공개인지는 게시 시점·주총일로 본다. 반대 사유는 표 그대로, 같은 날 기사는 news_check');
    }
    const nbimDoc = await readFeed(ctx, 'nbim-votes');
    const nbim = nbimSection(nbimDoc, q, section ? limit : Math.min(limit, 4), ctx, days, doc.npsVotes);
    const nbimNote = nbimDoc && !nbimDoc.broken && nbim.length ? await runFailNote(ctx, 'nbim-votes.yml', nbimDoc.generatedAt) : '';
    if (nbimNote) nbim.splice(1, 0, nbimNote);
    out.push(...nbim);
  }
  if (!section || section === 'province') {
    const from = new Date(ctx.now.getTime() + 9 * 3600000 - Math.min(days, 60) * 86400000).toISOString().slice(0, 10);
    const rows = (doc.province ?? []).filter((x) => String(x.date ?? '') >= from && matches(q, x.title, x.site, x.dept, ...(x.companies ?? [])));
    const rc = checks.find((c) => c.source === '시·도 보도자료');
    if (!Array.isArray(doc.province)) out.push('\n[시·도 보도자료(울산·충남·전남광주)] 아직 수집 전 — 미확인(0건 아님)');
    else {
      out.push(`\n[시·도 보도자료(울산·충남·전남광주) · 제목에 출입처 이름, 또는 투자협약·증설·위기+업종 낱말 · 최근 ${Math.min(days, 60)}일] ${rows.length}건${rc?.error ? ` · 미확인(0건 아님): ${rc.error}` : ''}`);
      for (const x of rows.slice(0, limit)) {
        out.push(`- ${x.isNew ? '[신규] ' : ''}${x.date} · ${x.site}${x.dept ? ` · ${x.dept}` : ''}`);
        out.push(`   제목: ${x.title}${(x.companies ?? []).length ? ` · 출입처 이름: ${x.companies.join('·')}` : ''}`);
        out.push(`   원문: ${x.url}`);
      }
      if (rows.length > limit) out.push(`… 남은 ${rows.length - limit}건(limit을 늘리거나 company로 좁히기)`);
      if (!rows.length) out.push('없음');
      out.push('   검증 상태: 지자체 공개 발표(제목만 저장). 투자 규모·일정은 지자체 주장 — 회사 확인, 같은 날 기사는 news_check');
    }
  }
  if (!section || section === 'price') {
    const rows = (doc.prices ?? []).filter((p) => matches(q, p.name, p.id, ...(p.beats ?? [])));
    out.push(`\n[원자재 가격 · KOMIS 게시값 · 같은 기준·단위만 비교] ${rows.length}종`);
    // 12-13 화면: 금·은 기준이 KOMIS 원문 이름 그대로('은 London Silver Market Fixing Ltd- LBMA Fixing Price/USD(USD/troz)') — 같은 기준을 짧게(LBMA 고시가·오후 고시가)
    const basisKo = (b) => String(b ?? '').replace(/^London (?:Gold|Silver) Market Fixing Ltd-\s*LBMA (PM |AM )?Fixing Price\/USD$/i, (_m, pm) => `LBMA ${pm?.trim().toUpperCase() === 'PM' ? '오후 ' : pm ? '오전 ' : ''}고시가`);
    // 12-20 저녁: 합친 기본 조회가 넘쳐 다른 구역을 줄일 때도 10종 × 5줄(약 3천 자)이 그대로라, 그때는 한 종에 한 줄(값·한 달·연초·관련 출입처)로
    if (squeezed && !section) {
      for (const p of rows) {
        const s = p.summary ?? {};
        out.push(`- ${p.name} ${basisKo(p.basis)}(${p.unit}) · ${s.date ?? '?'} ${Number(s.price ?? 0).toLocaleString('en-US')}${p.stale ? ' · ⚠ 이번 조회 실패, 직전 값' : ''} · 한 달 ${signed(s.month)} · 연초 ${signed(s.ytd)} · ${(p.beats ?? []).join('·')}`);
        if ((p.signals ?? []).length) out.push(`   신호: ${p.signals.map((x) => x.text).join(' / ')}`);
      }
      if (rows.length) out.push('(합친 화면이라 한 달·연초 변동만 — 전일·1주·LME 재고·조회 범위 최고·최저는 section=price)');
    } else for (const p of rows) {
      const s = p.summary ?? {};
      out.push(`- ${p.name} ${basisKo(p.basis)}(${p.unit}) · ${s.date ?? '?'} ${Number(s.price ?? 0).toLocaleString('en-US')}${p.stale ? ' · ⚠ 이번 조회 실패, 직전 값' : ''}`);
      out.push(`   전일 ${signed(s.day)} · 1주 ${signed(s.week)} · 한 달(${s.monthFrom ?? '?'}~) ${signed(s.month)} · 연초(${s.ytdFrom ?? '?'}~) ${signed(s.ytd)}${s.stock ? ` · LME 재고 ${Number(s.stock).toLocaleString('en-US')}(한 달 ${signed(s.stockMonth)})` : ''}`);
      if (s.high && s.low) out.push(`   조회 범위(${(s.span ?? []).join('~')}) 최고 ${s.high.date} ${Number(s.high.price).toLocaleString('en-US')} · 최저 ${s.low.date} ${Number(s.low.price).toLocaleString('en-US')}${p.sinceNote ? ` · ${p.sinceNote}` : ''}`);
      if ((p.signals ?? []).length) out.push(`   신호: ${p.signals.map((x) => x.text).join(' / ')}`);
      out.push(`   관련 출입처: ${(p.beats ?? []).join('·')}`);
    }
    out.push('   검증 상태: KOMIS(한국광해광업공단) 게시 가격. 기사에 쓸 땐 같은 기준(LME CASH 등)·날짜를 그대로, "역대"는 쓰지 않는다');
  }
  out.push(...energy);
  // 12-13: 다음 줄도 고른 구역에 맞게(산업부·시·도 구역 끝에 공정위·가격 안내만 붙던 것)
  const nextFtc = '공정위는 원문(개방문서)에서 피심인·주문·과징금 확인 → news_check(사건명 낱말·회사명) → 회사 확인.';
  const nextPrice = '가격은 출입처 실적·판가 영향은 회사·IR로 확인.';
  out.push(`\n다음: ${!section ? `${nextFtc} ${nextPrice}` : section === 'ftc' || section === 'ftc_press' ? nextFtc : section === 'price' ? nextPrice
    : '원문에서 대상·금액·일정 확인 → news_check(회사명·제목 낱말)로 같은 날 기사 대조 → 회사 확인.'}`
    + (energy.length ? ' 전기위원회 허가는 개최결과 PDF·허가대장에서 사업자·용량 확인 → 사업자·지자체 확인. 원안위는 안건 원문(PDF)과 결과 확인.' : ''));
  // 12-13 kr_signals: section=province 하나만 물어도 공정위·한전·나라장터·국민연금·원자재 규칙 14줄이 다 붙어 3건짜리 구역을 덮었다 —
  // 구역을 고르면 수집기 규칙(doc.rules) 가운데 그 구역 규칙과 어느 구역에도 안 걸리는 공통 규칙('조회 실패는 …')만 남긴다
  const ruleWords = { ftc: /공정위 (?:의결서|심의안건)|발주처|주문 발췌/, ftc_press: /공정위 보도/, kepco: /한전 공고|추정가격/, g2b: /나라장터/,
    motir: /산업통상부/, briefing: /정책브리핑/, province: /시·도/, price: /원자재|KOMIS/, nps: /국민연금|노르웨이|NBIM/ };
  const docRules = new Set((doc.rules ?? []).map((r) => `규칙: ${r}`));
  const keep = (l) => !section || !docRules.has(l) || ruleWords[section].test(l) || !Object.values(ruleWords).some((w) => w.test(l));
  const text = out.filter(keep).join('\n');
  return raw ? text : textResult(text);
}

const pct2 = (v) => (v === null || v === undefined ? '?' : `${v > 0 ? '+' : ''}${Number(v).toFixed(1)}%`);
const fmtN = (v) => (v === null || v === undefined ? '?' : Number(v).toLocaleString('en-US', { maximumFractionDigits: 2 }));
// 12-12: 점유율은 KAIDA 발표처럼 소수 둘째 자리까지 고정 — '점유 1.7%'와 '1.94%'가 한 목록에 섞여 자릿수가 들쭉날쭉했다.
const fmtShare = (v) => (v === null || v === undefined || !Number.isFinite(Number(v)) ? '?' : Number(v).toFixed(2));

// 국내 월간 통계: ECOS 품목별 물가지수 · KOSIS(철강협회 생산·광공업동향) · KAIDA 수입 승용차 브랜드별 신규등록
export async function krStats(ctx, args) {
  const doc = await readFeed(ctx, 'kr-stats');
  if (!doc) return missing('국내 월간 통계(ECOS·KOSIS·KAIDA)', '평일 07:30');
  if (doc.broken) return textResult('저장된 국내 월간 통계 형식 오류 — 미확인.', true);
  const section = ['kaida', 'price', 'production', 'us_imports', 'customs', 'carsales', 'uk'].includes(args.section) ? args.section : null;
  const q = String(args.company ?? '').trim();
  const limit = clampInt(args.limit, 1, 60, 12);
  const onlySignals = !(args.show_all === true || args.show_all === 'true');
  const checks = doc.checks ?? [];
  const bad = checks.filter((c) => c.status !== 'ok');
  const runNote = await runFailNote(ctx, 'kr-stats.yml', doc.generatedAt);   // 12-12: 저장된 결과 뒤 실행 실패
  const out = [`국내 월간 통계(한국은행 ECOS 물가·KOSIS 생산·관세청 HS6 수출입·US Census·KAIDA 수입차·현대차·기아 판매) · 확인 ${String(doc.generatedAt).slice(0, 16)}${ageNote(ctx, doc.generatedAt, 60)}`,
    ...(runNote ? [runNote] : []),
    `질의 ${checks.length - bad.length}/${checks.length} 정상${bad.length ? ` · 미확인(0건 아님): ${bad.map((c) => `${c.source}(${c.error ?? c.status})`).join(', ')}` : ''}`,
    ...(doc.rules ?? []).map((r) => `규칙: ${r}`)];
  if (!section || section === 'kaida') {
    const k = doc.kaida ?? {};
    const rows = (k.brands ?? []).filter((b) => matches(q, b.brand, b.beat));
    out.push(`\n[수입 승용차 신규등록 · KAIDA ${k.period ?? '?'} · 전체 ${fmtN(k.total)}대 · 출입처와 주요 브랜드]`);
    for (const b of rows.slice(0, limit)) {
      out.push(`- ${b.rank}위 ${b.brand}${b.beat ? `(${b.beat})` : ''} ${fmtN(b.units)}대 · 점유 ${fmtShare(b.share)}% · 직전 달 ${b.prevRank ?? '?'}위 · 전년 같은 달 대비 ${pct2(b.yoy)}`);
    }
    const sig = (k.signals ?? []).filter((s) => matches(q, s.brand, s.text));
    // 12-13 화면: 신호 10개(벤츠·폭스바겐·혼다)가 ' / '로 한 줄에 이어져 어느 브랜드 얘기인지 찾기 어려웠다 — 브랜드가 둘 이상이면 브랜드마다 한 줄
    const byBrand = new Map();
    for (const s of sig) byBrand.set(s.brand ?? '', [...(byBrand.get(s.brand ?? '') ?? []), s.text]);
    if (byBrand.size > 1) {
      out.push(`   출입처 신호 ${sig.length}건(브랜드마다 한 줄):`);
      for (const texts of byBrand.values()) out.push(`   - ${texts.join(' / ')}`);
    } else if (sig.length) out.push(`   출입처 신호: ${sig.map((s) => s.text).join(' / ')}`);
    out.push('   검증 상태: KAIDA 회원사 신규등록(월 1회 공개). 같은 날 협회 보도자료가 나온다 — 순위·기록은 보도 대조 필수');
  }
  // 12-18: 영국 SMMT 신차 등록(브랜드별) — 출입처 브랜드 최근 달(최신부터 3달), 값은 SMMT가 적은 그대로
  if (!section || section === 'uk') {
    const sm = doc.smmtMonths ?? {};
    const ps = Object.keys(sm).sort().reverse();
    const BR = [['Hyundai', '현대'], ['Kia', '기아'], ['Genesis', '제네시스'], ['KGM', 'KGM'], ['SsangYong', 'KGM']];
    const find = (t, b) => Object.entries(t ?? {}).find(([k]) => k.trim().toLowerCase() === b.toLowerCase())?.[1];
    out.push(`\n[영국 신차 등록 · SMMT 브랜드별 월간] ${ps.length ? `최신 ${ps[0]} · 기록 ${ps.length}달` : '아직 수집 전'}`);
    for (const p of ps.slice(0, 3)) {
      const m = sm[p] ?? {};
      const parts = BR.map(([b, ko]) => [ko, find(m.brands, b)]).filter(([ko, v]) => v && matches(q, ko, '현대차', '기아'))
        .map(([ko, v]) => `${ko} ${fmtN(v.units)}대(${pct2(v.change)}, 점유 ${Number.isFinite(Number(v.share)) && v.share !== null ? Number(v.share).toFixed(1) : '?'}%, ${v.rank ?? '?'}위)`);
      const tot = m.total?.units ? ` · 시장 ${fmtN(m.total.units)}대(${pct2(m.total.change)})` : '';
      if (parts.length) out.push(`- ${p}: ${parts.join(' · ')}${tot}`);
      const mm = Number(p.slice(5));
      const lab = { month: `${mm}월`, ytd: `1~${mm}월`, bev: `전기차 ${mm}월` };
      const models = (m.models ?? []).filter((x) => matches(q, x.name, '현대차', '기아'));
      if (models.length) out.push(`   10위 안 모델: ${models.map((x) => `${lab[x.list] ?? x.list} ${x.name} ${x.rank}위(${fmtN(x.units)}대)`).join(' · ')}`);
    }
    if (ps.length) out.push('   검증 상태: SMMT 공개 화면 표(신차 등록 — 판매·출고와 다름, 증감률은 SMMT 값). 원문 https://www.smmt.co.uk/vehicle-data/car-registrations/');
  }
  // 11-22: 미국 수입액(백만달러)에 원화를 붙인다 — 기사는 원화를 같이 쓴다(출입처 외신 줄과 같은 한국은행 매매기준율, global-beat 저장분).
  // 환율을 못 읽으면 달러만 둔다(추정 환율을 쓰지 않는다).
  const usd = (!section || section === 'us_imports') ? (await readFeed(ctx, 'global-beat').catch(() => null))?.fx?.rates?.['달러'] : null;
  const eok = (v) => { const n = Math.round(v); if (n < 10000) return `약 ${n.toLocaleString('en-US')}억원`; const jo = Math.floor(n / 10000), rest = n % 10000; return `약 ${jo}조${rest ? `${rest}억` : ''}원`; };
  const won = (s, m) => (s.unit === '백만달러' && usd?.rate && Number.isFinite(Number(m.value))
    ? ` (${eok(Number(m.value) * Number(usd.rate) / 100)} · 원/달러 ${Number(usd.rate).toLocaleString('en-US')}(${usd.date ?? '?'}) 한국은행 매매기준율)` : '');
  const showSeries = (kind, title) => {
    const rows = (doc.series ?? []).filter((s) => s.kind === kind && matches(q, s.label, ...(s.beats ?? [])))
      .filter((s) => !onlySignals || (s.signals ?? []).length);
    out.push(`\n[${title}] ${rows.length}개 계열${onlySignals ? '(신호 있는 것만, show_all=true로 전부)' : ''}`);
    for (const s of rows.slice(0, limit)) {
      const m = s.summary ?? {};
      out.push(`- ${s.label} · ${m.period ?? '?'} ${fmtN(m.value)}(${s.unit})${won(s, m)} · 전월 ${pct2(m.mom)} · 전년 같은 달 ${pct2(m.yoy)}${s.stale ? ' · ⚠ 이번 조회 실패, 직전 값' : ''}`);
      if (m.high && m.low) out.push(`   조회 범위(${(m.span ?? []).join('~')}) 최고 ${m.high.p} ${fmtN(m.high.v)} · 최저 ${m.low.p} ${fmtN(m.low.v)}`);
      if ((s.signals ?? []).length) out.push(`   신호: ${s.signals.map((x) => x.text).join(' / ')}`);
      out.push(`   관련 출입처: ${(s.beats ?? []).join('·')} · 원표: ${s.source}${s.officialName ? ` 「${s.officialName}」` : ''}`);
    }
    // 12-13: 머리줄은 '14개 계열'인데 limit 개만 보이고 끝나면 나머지가 없는 줄로 읽힌다
    if (rows.length > limit) out.push(`… 남은 ${rows.length - limit}개 계열(limit을 늘리거나 company로 좁히기)`);
    if (!rows.length) out.push('없음');
  };
  if (!section || section === 'price') showSeries('price', '물가지수 · 한국은행 ECOS 품목별(생산자·수출·수입물가)');
  if (!section || section === 'production') showSeries('volume', '생산·재고 · KOSIS(철강협회·광공업동향)');
  if (!section || section === 'us_imports') showSeries('trade', '미국 수입(한국산) · US Census 품목별 월간 일반수입액');
  // 12-01: 관세청 HS6 월별(저장소 customs_hs6 — 수출 전체·미국향, 철강재·HDPE 수입 전체·중국산). 국가 전체 품목군 — 기업 귀속 미확인
  if (!section || section === 'customs') showSeries('customs', '관세청 HS6 월별 수출입 · 국가 전체·미국향 수출·중국산 수입(기업 귀속 미확인)');
  if (!section || section === 'carsales') {
    const cs = doc.carSales ?? {};
    const name = { 'hmc:model': '현대차 모델별(국내 판매·국내 공장 수출)', 'hmc:plant': '현대차 해외 공장별', 'kia:model': '기아 모델별(국내 판매·국내 공장 수출)', 'kia:plant': '기아 해외 공장별 출고' };
    const files = Object.values(cs.files ?? {});
    // 최신 달을 실은 파일(올해 파일)의 최종수정 — Last-Modified 문자열은 요일로 시작해 정렬로 고르면 안 된다
    const lm = (key) => files.find((f) => `${f.maker}:${f.kind}` === key && f.latest === (cs.latest ?? {})[key])?.lastModified;
    out.push(`\n[완성차 모델별·공장별 판매 · 현대차·기아 IR 엑셀] 최신 ${Object.entries(cs.latest ?? {}).map(([k, v]) => `${name[k] ?? k} ${v}`).join(' · ') || '없음(아직 수집 전)'}`);
    for (const r of cs.rules ?? []) out.push(`   규칙: ${r}`);
    // 12-12: 수집기는 파일(회사·구분)마다 A 먼저 정렬해 이어 붙인다 — 현대차 모델 B·C 뒤에 해외 공장 A가 오고(인도네시아 스타게이저 끊김 5번째),
    // limit에 잘리면 A가 안 보일 수 있다. 화면에서 등급순으로 다시 세운다(같은 등급 안은 저장 순서).
    const rank = { A: 0, B: 1, C: 2 };
    const sig = (cs.signals ?? []).filter((x) => matches(q, x.maker, x.label, x.scope, x.text))
      .map((x, i) => [x, i]).sort((a, b) => ((rank[a[0].tier] ?? 3) - (rank[b[0].tier] ?? 3)) || a[1] - b[1]).map(([x]) => x);
    if (sig.length) {
      out.push(`   최신 달 신호 ${sig.length}건(A 먼저):`);
      for (const x of sig.slice(0, limit)) out.push(`   - ${x.tier} · ${x.signal}: ${x.text}`);
      if (sig.length > limit) out.push(`   … 남은 ${sig.length - limit}건(company로 모델·공장 좁히기)`);
    } else out.push('   최신 달 신호 없음(급감·끊김·급증·첫 판매 조건에 든 계열 없음)');
    if (q || !onlySignals) {
      const rows = (cs.series ?? []).filter((x) => matches(q, x.label, x.scope, x.maker === 'hmc' ? '현대차' : '기아'));
      out.push(`   계열 ${rows.length}개${rows.length > limit ? `(앞 ${limit}개)` : ''} — 최근 6개월:`);
      for (const x of rows.slice(0, limit)) {
        const ms = Object.keys(x.months ?? {}).sort().slice(-6);
        out.push(`   - ${x.maker === 'hmc' ? '현대차' : '기아'} ${x.scope} · ${x.label}: ${ms.map((m) => `${m.slice(2)} ${fmtN(x.months[m])}`).join(' / ')}`);
      }
    }
    // 12-13 화면: 'Tue, 17 Nov 2026 01:32:42 GMT' 영어 원문 그대로였다 — 한국 시각으로(못 읽으면 원문 그대로)
    const kstLm = (v) => (Number.isFinite(Date.parse(v)) ? `${new Date(Date.parse(v) + 9 * 3600000).toISOString().slice(0, 16).replace('T', ' ')} KST` : v);
    const src = Object.keys(name).filter((k) => lm(k)).map((k) => `${name[k]} 엑셀 최종수정 ${kstLm(lm(k))}`);
    if (src.length) out.push(`   원천: ${src.join(' · ')} — 현대차 ${'https://www.hyundai.com/worldwide/ko/company/ir/ir-resources/sales-results'} · 기아 ${'https://worldwide.kia.com/ko/company/investor-relations/library/performance-and-plans'}`);
    out.push('   검증 상태: 회사 IR 공개 엑셀(잠정치). 이유는 엑셀에 없다 — 단종·생산 중단·물량 조정·재고 조정은 회사 확인. 국내 모델별 수치는 매달 1일 보도자료로 이미 났을 수 있다(news_check).');
  }
  out.push(section === 'carsales'
    ? '\n다음: 신호가 있으면 IR 엑셀 원본에서 같은 행·같은 달을 다시 본다 → news_check(회사+차명+감산·단종·생산 중단) → 회사에 생산·물량 계획 확인. 이유를 짐작해 쓰지 않는다.'
    : '\n다음: 신호가 있으면 원표(ECOS·KOSIS·Census)에서 같은 기준·기간으로 다시 뜬다 → news_check(품목·숫자) → 회사에 판가·가동·재고 대응 확인. 지수는 수준이 아니라 변화다.');
  // 12-13 kr_stats: section=customs(관세청 HS6)에도 KAIDA·미국 Census·수출입물가 규칙이 붙었다 — 구역을 고르면 그 구역 규칙과 공통 규칙만
  const ruleWords = { kaida: /KAIDA/, us_imports: /Census/, price: /수출입물가/ };
  const docRules = new Set((doc.rules ?? []).map((r) => `규칙: ${r}`));
  const keep = (l) => !section || !docRules.has(l) || ruleWords[section]?.test(l) || !Object.values(ruleWords).some((w) => w.test(l));
  return textResult(out.filter(keep).join('\n'));
}

// EPA ECHO 시설 이름 칸: 겹친 띄어쓰기와 깨진 줄표(' ? ')가 그대로 온다 — 12-12 화면 'MANDO AMERICA  CORPORATION ? G2'(원래 'MANDO AMERICA CORPORATION – G2'로 보임).
// 띄어쓰기를 하나로, 양옆이 띄어진 물음표 하나는 줄표로만 바꾼다(이름에 붙은 물음표·다른 글자는 그대로).
export function echoName(name) {
  return String(name ?? '').replace(/\s+/g, ' ').replace(/ \? /g, ' - ').trim();
}
