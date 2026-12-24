// Read-only tools over the published tool views (tools/*.json).
import {
  TEAM_ORDER, clampInt, fetchJson, kstDate, kstStamp, matchesQuery, teamsFromParam, textResult,
} from './common.mjs';
import { alertHealth, taskHealth } from './alert_health.mjs';
import { browserHealth, lastBrowserSlot } from './local_browser.mjs';
import { runFailNote, runsHealth } from './gh_runs.mjs';
import { storeOp } from './store.mjs';
import { RATING_PATH, ratingLines } from './ratings.mjs';

const COVERAGE_ORDER = { none_in_index: 0, not_compared: 1, index_unavailable: 1, similar_headlines: 2 };
const SHORT_COVERAGE = {
  none_in_index: '색인 0건(미보도 증거 아님)',
  not_compared: '대조 안 함',
  index_unavailable: '대조 불가',
};
// 공식 단서 분류(official_event_triage)의 원천 부호는 화면에서 한국어로 — 12-12 radar_clues에 'FOREIGN_NOTICE'·'DART_METRIC'이 그대로 떴다.
// 뷰(tools/clues.json)의 source는 그대로 둔다(digest·처리 장부가 그 부호로 고른다).
// 12-20: radar_clues 줄에 'CUSTOMS_FIVE'·'CUSTOMS'·'OVERSEAS'·'NHTSA' 같은 수집기 이름이 그대로 떴고, 같은 미국 관보가
// '미 연방관보'와 'US Federal Register' 두 이름으로 갈렸다 — 읽는 이름으로 바꾸고 q= 낱말 찾기도 이 이름으로 한다
const SOURCE_LABEL = { FOREIGN_NOTICE: '해외 관보·공고', DART_METRIC: 'DART 사업보고서 수치', DART_DELTA: 'DART 사업보고서 비교',
  CUSTOMS_FIVE: '관세청 수출입 집계', CUSTOMS: '관세청 수출입 통계', OVERSEAS: '해외 원자료', NHTSA: '미국 NHTSA',
  'US Federal Register': '미 연방관보' };

function viewAge(view, now) {
  const at = Date.parse(view?.generatedAt ?? '');
  return Number.isFinite(at) ? `${Math.round((now - at) / 3600000 * 10) / 10}시간 전` : '생성 시각 불명';
}

// 12-12: 지분공시·실적 비교표 머리줄이 '수집 2026-12-11T20:47 · 상태 complete'처럼 몇 시간 전인지 없이 영어 상태로 떴다 — 읽는 말로
const RUN_STATUS = { complete: '완료', ok: '정상', partial: '일부 실패', failed: '실패', error: '실패' };
const collectedLine = (v, now) => `수집 ${String(v.generatedAt ?? '').slice(0, 16)}(${viewAge(v, now)}) · 상태 ${RUN_STATUS[v.status] ?? v.status ?? '?'}`;

export async function bigPicture(ctx) {
  const v = await fetchJson(ctx, 'tools/big_picture.json');
  const lines = [`큰 그림 · ${kstStamp(ctx.now)} (뷰 생성 ${viewAge(v, ctx.now)})`];
  lines.push('\n■ 최근 7일 원자료 단서(팀별)');
  for (const t of v.cluesLast7DaysByTeam ?? []) {
    lines.push(`- ${t.team}: ${t.count}건 (취재 단서 ${t.lead} · 색인 0건 ${t.indexZero} · 절차 공시 ${t.routine ?? 0})`);
  }
  if (!(v.cluesLast7DaysByTeam ?? []).length) lines.push('- 최근 7일 게시일 기준 단서 없음(수집 실패와 구분: 아래 원천 상태 확인)');
  lines.push('\n■ 강한 통계 신호(정기 통계 한 줄 + 출입처 사례형 기획의 출발점)');
  for (const s of v.topStats ?? []) {
    lines.push(`- ${(s.tags ?? []).join('')} ${s.label} ${s.changePercent ?? ''}% (${s.period}) — ${s.caveat}`);
  }
  lines.push('\n■ 최근 7일 [단독] 흐름(기업별) — 남이 쓴 걸 새것처럼 내지 않으려고 본다');
  lines.push((v.dandokLast7DaysByCompany ?? []).map((d) => `${d.company} ${d.count}`).join(' · ') || '- 없음');
  for (const d of v.latestDandok ?? []) lines.push(`  ${d.published} | ${d.source} | ${d.title}`);
  lines.push('\n■ 문제 원천(여기서 나온 0건은 미확인)');
  for (const h of v.healthProblems ?? []) {
    lines.push(`- ${h.source}: ${h.status}${h.ageHours != null ? ` · ${h.ageHours}시간 전` : ''}${h.note ? ` · ${h.note}` : ''}`);
  }
  // 12-12: 공개 원천 파일만 보면 '없음'인데 같은 시각 radar_health는 감시 6곳 일부 실패(한전 입찰 40회 연속 등) — 기자 전용 연결에선 감시 수집 상태도 센다
  let watchWarn = [];
  if (ctx.private) {
    const wh = await import('./digest.mjs').then((m) => m.watchHealthLines(ctx)).catch(() => null);
    watchWarn = wh ? wh.lines.filter((x) => !x.startsWith('· ')) : ['- 감시 수집 상태: 읽기 실패 — 미확인'];
    if (watchWarn.length) {
      lines.push(`- [기자 전용] 감시 확인할 곳 ${watchWarn.length}곳(실패·오래됨 등 — 그 부분 0건은 미확인): `
        + `${watchWarn.slice(0, 8).map((x) => x.replace(/^- /, '').split(':')[0]).join(' · ')}${watchWarn.length > 8 ? ` 외 ${watchWarn.length - 8}곳` : ''} — 자세히 radar_health`);
    }
  }
  if (!(v.healthProblems ?? []).length && !watchWarn.length) lines.push('- 없음');
  lines.push('\n다음: radar_clues(days=3) → radar_stats() → dandok_monitor(days=7)');
  return textResult(lines.join('\n'));
}

export async function clues(ctx, args) {
  const v = await fetchJson(ctx, 'tools/clues.json');
  const days = clampInt(args.days, 1, 45, 3);
  const limit = clampInt(args.limit, 1, 200, 40);
  const sinceHours = clampInt(args.since_hours, 0, 24 * 14, 0);
  const teams = teamsFromParam(args.team);
  const includeRoutine = args.include_routine === true || args.include_routine === 'true' || args.include_routine === 1;
  const fromDate = kstDate(ctx.now, days);
  const sinceMs = sinceHours ? ctx.now.getTime() - sinceHours * 3600000 : 0;
  let routineHidden = 0;
  const rows = (v.items ?? []).filter((r) => {
    if (teams.size && !teams.has(r.team)) return false;
    if (!matchesQuery(args.q, r.title, r.source, SOURCE_LABEL[r.source], r.companies, r.note, r.signal)) return false;
    if (sinceMs && !(Date.parse(r.firstSeen) >= sinceMs)) return false;
    if (!sinceMs) {
      const inWindow = r.published ? r.published >= fromDate : Date.parse(r.firstSeen) >= ctx.now.getTime() - days * 86400000;
      if (!inWindow) return false;
    }
    if (r.routine && !includeRoutine && !args.q) { routineHidden++; return false; }
    return true;
  });
  const head = [`단서 · ${sinceHours ? `최근 ${sinceHours}시간 새로 잡힌 것` : `게시일 최근 ${days}일`}` +
    ` · ${kstStamp(ctx.now)} (뷰 생성 ${viewAge(v, ctx.now)}) · ${rows.length}건` +
    (routineHidden ? ` (절차 공시 ${routineHidden}건 숨김: include_routine=true)` : ''),
  '규칙: 색인 0건은 미보도 증거가 아님 · 게시일≠수집일 · 단계는 출처 표기 그대로(올리지 않음)'];
  const out = [head.join('\n')];
  for (const team of TEAM_ORDER) {
    const group = rows.filter((r) => r.team === team)
      .sort((a, b) => (COVERAGE_ORDER[a.coverage?.status] ?? 1) - (COVERAGE_ORDER[b.coverage?.status] ?? 1) ||
        String(b.published ?? '').localeCompare(String(a.published ?? '')));
    if (!group.length) continue;
    const shown = group.slice(0, limit);
    out.push(`\n■ ${team} (${group.length}건${group.length > shown.length ? `, 앞 ${shown.length}건` : ''})`);
    for (const r of shown) {
      const cov = SHORT_COVERAGE[r.coverage?.status] ?? r.coverage?.label ?? '';
      out.push(`${r.published ?? '게시일 미표기'} | ${SOURCE_LABEL[r.source] ?? r.source} | ${r.title} | ${cov} | ${r.tier} [id:${r.id}]`);
      if (r.url) out.push(`   ${r.url}`);
      if (r.note) out.push(`   메모: ${r.note}`);
      for (const m of (r.coverage?.matches ?? []).slice(0, 2)) {
        out.push(`   유사 제목: ${m.published ?? ''} ${m.source ?? ''} ${m.title}`);
      }
    }
    if (group.length > shown.length) out.push(`   … 남은 ${group.length - shown.length}건: q= 또는 limit=으로 다시 조회`);
  }
  if (rows.length === 0) out.push('\n조건에 맞는 단서 없음. 원천 실패 여부는 radar_health로 확인(실패≠0건).');
  return textResult(out.join('\n'));
}

// 12-12 화면: 통계 줄 숫자가 '14018013 → 32653498 달러'처럼 쉼표 없이 나와 크기를 읽기 어려웠다. 원 숫자는 그대로(쉼표만) 두고,
// 단위를 아는 경우(달러·천 달러·백만원·원) 뒤에 '약 1,402만 → 3,265만 달러'를 붙인다. 숫자가 아니면 손대지 않는다
const STAT_UNIT = { 달러: [1, '달러'], '천 달러': [1e3, '달러'], 천달러: [1e3, '달러'], '백만 달러': [1e6, '달러'], 백만달러: [1e6, '달러'],
  원: [1, '원'], 천원: [1e3, '원'], '천 원': [1e3, '원'], 백만원: [1e6, '원'], '백만 원': [1e6, '원'], 억원: [1e8, '원'], '억 원': [1e8, '원'] };
const asNum = (x) => (x == null || String(x).trim() === '' || !Number.isFinite(Number(String(x).replace(/,/g, ''))) ? null : Number(String(x).replace(/,/g, '')));
const commas = (x) => { const n = asNum(x); return n == null ? String(x ?? '?') : n.toLocaleString('en-US', { maximumFractionDigits: 2 }); };
export function koAmount(n) {
  const a = Math.abs(n);
  const one = (v, unit) => `${(v >= 100 ? Math.round(v) : Math.round(v * 10) / 10).toLocaleString('en-US')}${unit}`;
  if (a >= 1e12) return one(n / 1e12, '조');
  if (a >= 1e8) return one(n / 1e8, '억');
  if (a >= 1e4) return `${Math.round(n / 1e4).toLocaleString('en-US')}만`;
  return n.toLocaleString('en-US', { maximumFractionDigits: 2 });
}
export function statAmounts(s) {
  const unit = String(s.unit ?? '').trim();
  const base = `${commas(s.prior)} → ${commas(s.current)}${unit ? ` ${unit}` : ''}`;
  const u = STAT_UNIT[unit];
  const p = asNum(s.prior);
  const c = asNum(s.current);
  if (!u || p == null || c == null || Math.max(Math.abs(p), Math.abs(c)) * u[0] < 1e4) return base;
  return `${base}(약 ${koAmount(p * u[0])} → ${koAmount(c * u[0])} ${u[1]})`;
}

export async function stats(ctx, args) {
  const v = await fetchJson(ctx, 'tools/stats.json');
  const limit = clampInt(args.limit, 1, 80, 25);
  const teams = teamsFromParam(args.team);
  const rows = (v.items ?? []).filter((s) => (!teams.size || teams.has(s.team)) &&
    matchesQuery(args.q, s.label, s.company, s.source));
  const out = [`통계 신호 · 세기순 · ${kstStamp(ctx.now)} (뷰 생성 ${viewAge(v, ctx.now)}) · ${rows.length}건`,
    ...(v.rules ?? []).map((r) => `규칙: ${r}`)];
  for (const s of rows.slice(0, limit)) {
    out.push(`\n${(s.tags ?? []).join('')} ${s.label}`);
    out.push(`   ${statAmounts(s)} (${s.changePercent ?? '?'}%) · ${s.period} · ${s.source}`);
    if (s.caveat) out.push(`   주의: ${s.caveat}`);
    for (const u of (s.sourceUrls ?? []).slice(0, 2)) out.push(`   ${u}`);
  }
  if (rows.length > limit) out.push(`\n… 남은 ${rows.length - limit}건`);
  return textResult(out.join('\n'));
}

// 12-12: 「[단독] '26조 유가 담합 혐의' 구속된 현대오일뱅크 팀장 보석으로 풀려나」가 biz.chosun.com과 Chosunbiz(같은 매체의 두 이름)로
// 두 줄 떴다. 같은 날·같은 출입처에 제목 낱말이 거의 같은(80% 이상 겹침) 줄은 한 줄로 접고 다른 출처를 '같은 기사'로 붙인다.
// 제목이 다른 전재(파이낸셜뉴스·부산파이낸셜뉴스처럼 고쳐 쓴 제목)는 접지 않는다.
const headlineWords = (title) => new Set(String(title ?? '').replace(/\[단독\]/g, ' ').split(/[^0-9A-Za-z가-힣]+/).filter((w) => w.length >= 2));
function sameHeadline(a, b) {
  if (a.published !== b.published || (a.companies ?? []).join('·') !== (b.companies ?? []).join('·')) return false;
  const x = headlineWords(a.title);
  const y = headlineWords(b.title);
  if (x.size < 3 || y.size < 3) return false;
  const both = [...x].filter((w) => y.has(w)).length;
  return both / (x.size + y.size - both) >= 0.8;
}
export function foldSameHeadline(rows) {
  const out = [];
  for (const r of rows) {
    const first = out.find((o) => sameHeadline(o, r));
    if (first) {
      if (r.source && r.source !== first.source && !first.also.includes(r.source)) first.also.push(r.source);
      continue;
    }
    out.push({ ...r, also: [] });
  }
  return out;
}

export async function dandok(ctx, args) {
  const v = await fetchJson(ctx, 'tools/dandok.json');
  const days = clampInt(args.days, 1, 120, 7);
  const limit = clampInt(args.limit, 1, 200, 40);
  const from = kstDate(ctx.now, days);
  const teams = teamsFromParam(args.team);
  const rows = (v.items ?? []).filter((r) => r.published >= from && (!teams.size || teams.has(r.team)) &&
    matchesQuery(args.q, r.title, r.source, r.companies));
  const lines = foldSameHeadline(rows);
  const folded = rows.length - lines.length;
  const out = [`[단독] 흐름 · 최근 ${days}일 · ${rows.length}건${folded ? `(같은 기사 ${folded}건은 한 줄로)` : ''} (색인 갱신 ${viewAge({ generatedAt: v.sourceGeneratedAt }, ctx.now)})`,
    `주의: ${v.note}`];
  for (const r of lines.slice(0, limit)) {
    const also = r.also?.length ? ` · 같은 기사 ${r.also.join(', ')}` : '';
    out.push(`${r.published} | ${r.source} | ${r.title}${r.companies?.length ? ` (${r.companies.join('·')})` : ''}${also}`);
  }
  if (lines.length > limit) out.push(`… 남은 ${lines.length - limit}줄: q=로 좁혀 다시 조회`);
  return textResult(out.join('\n'));
}

export async function health(ctx) {
  const v = await fetchJson(ctx, 'tools/health.json');
  const rows = [...(v.items ?? [])].sort((a, b) => Number(b.problem) - Number(a.problem));
  const out = [`원천 상태 · ${kstStamp(ctx.now)} · 문제 ${v.problemCount ?? 0}곳`, `규칙: ${v.rule}`];
  for (const r of rows) {
    out.push(`${r.problem ? '⚠' : '·'} ${r.source}: ${r.status}${r.ageHours != null ? ` · ${r.ageHours}시간 전` : ''}` +
      `${r.problem && r.expectedMaxAgeHours ? ` (기대 ${r.expectedMaxAgeHours}시간 이내)` : ''}${r.note ? ` · ${r.note}` : ''}`);
  }
  // 기자 전용 연결에서만(11-17 기자 결정 '추천대로'): 기자 컴퓨터 수집과 단독 알림 예약 실행 — 공개 health.json에는 없는 상태다.
  // 11-17 예약 확인이 이 도구만 보고 '기자 컴퓨터 수집' 시각을 못 찾았다. 읽기 실패는 줄을 숨기지 않고 미확인으로 적는다.
  if (ctx.private) {
    const [bh, ah, th, gh] = await Promise.all([
      browserHealth(ctx).catch((e) => `기자 컴퓨터 수집: 상태 읽기 실패(${String(e?.message ?? e).slice(0, 60)}) — 미확인`),
      alertHealth(ctx).catch((e) => `단독 후보 즉시 알림: 기록 읽기 실패(${String(e?.message ?? e).slice(0, 60)}) — 미확인`),
      taskHealth(ctx).catch((e) => [`오후 체크 예약 작업: 저장본 읽기 실패(${String(e?.message ?? e).slice(0, 60)}) — 미확인`]),
      runsHealth(ctx).catch((e) => [`GitHub 실행 상태: 읽기 실패(${String(e?.message ?? e).slice(0, 60)}) — 미확인`])]);
    // 11-24: Auto Desk가 04:50부터 19회 연속 실패하는 동안 이 도구는 '문제 0곳'이었다(결과 파일 나이 기준 30시간 안).
    // radar_today 맨 위의 GitHub 연속 실패 줄을 여기에도 싣고, 첫 줄 문제 수에 따로 센다.
    const streaks = gh.filter((x) => /^⚠ (GitHub 실행 \d|배포 뒤)/.test(x)).length
      + gh.reduce((n, x) => n + Number((x.match(/^⚠ GitHub 실행 연속 실패 (\d+)개 더/) ?? [0, 0])[1]), 0);
    const unknown = gh.some((x) => !x.startsWith('⚠'));
    if (gh.length) out[0] += ` · [기자 전용] GitHub 연속 실패 ${streaks}개${unknown ? '(실행 상태 미확인)' : ''}`;
    for (const x of gh) out.push(`[기자 전용] ${x.startsWith('⚠') ? x : `⚠ ${x}`}`);
    // 감시 수집 상태(radar_today 맨 위와 같은 줄) — 실패·오래됨·안내. 읽기 실패는 미확인으로 적는다
    const wh = await import('./digest.mjs').then((m) => m.watchHealthLines(ctx))
      .catch((e) => ({ lines: [`- 감시 수집 상태: 읽기 실패(${String(e?.message ?? e).slice(0, 60)}) — 미확인`], total: null }));
    // 12-01: '· '로 시작하는 줄은 고장이 아닌 안내(읽기 대기만) — 확인할 곳으로 세지 않는다
    const warn = wh.lines.filter((x) => !x.startsWith('· '));
    const note = wh.lines.filter((x) => x.startsWith('· '));
    // 12-12: 첫 줄이 '문제 0곳 · GitHub 연속 실패 2개'인데 바로 아래 감시 확인할 곳은 8곳이었다 — 첫 줄 문제 수는 공개 원천만 센다.
    // 첫 줄만 읽어도 기자 전용 감시 실패가 보이게 따로 센다(합치지 않음 — 공개 연결의 '문제 N곳'과 뜻을 같게)
    if (warn.length) out[0] += ` · [기자 전용] 감시 확인할 곳 ${warn.length}곳`;
    out.splice(2, 0, `[기자 전용] 감시${wh.total ? ` ${wh.total}곳` : ''} 수집 상태: ${warn.length ? `확인할 곳 ${warn.length}곳(radar_today 맨 위와 같음 — 실패·오래됨은 0건이 아니라 미확인)` : '이상 없음'}`,
      ...warn.map((x) => `[기자 전용] ⚠ ${x.replace(/^- /, '')}`), ...note.map((x) => `[기자 전용] ${x}`));
    const slot = lastBrowserSlot(ctx.now.getTime());
    out.push(`[기자 전용] ${bh ? `⚠ ${bh}` : `· 기자 컴퓨터 수집: 가장 최근 예정 수집${slot != null ? `(${kstStamp(new Date(slot)).slice(5, 16)})` : ''} 올라옴`}`);
    if (ah) out.push(`[기자 전용] ⚠ ${ah}`);
    for (const x of th) out.push(`[기자 전용] ⚠ ${x}`);
    // 11-30: 배포 뒤 운영 점검의 Cloudflare 1102(자원 한도) 가끔 실패 — 어느 저장분이 큰지(도구마다 통째로 읽는다). 크기만, 본문 없음
    const sz = await storeOp(ctx, 'blobs.sizes', { limit: 4 }).catch(() => null);
    if (sz?.rows?.length) out.push(`[기자 전용] · 저장 크기 상위(워커 자원 한도 점검용): ${sz.rows.map((r) => `${r.name} ${(Number(r.n) / 1e6).toFixed(1)}M자`).join(' · ')}`
      + (sz.total ? ` · 전체 ${sz.total.count}개 ${(Number(sz.total.n) / 1e6).toFixed(1)}M자` : ''));
    // 12-18: 읽기용 축약본(screen.mjs LITE) — 감시를 한꺼번에 읽는 도구가 원본 대신 읽는 사본의 크기. 없으면 다음 수집 때 생기고 그동안 원본을 읽는다
    const { FEEDS, LITE, LITE_SUFFIX } = await import('./screen.mjs');
    const blobs = Object.keys(LITE).map((f) => FEEDS[f]?.blob).filter(Boolean);
    const lz = await storeOp(ctx, 'blobs.sizeOf', { names: blobs.flatMap((b) => [b, b + LITE_SUFFIX]) }).catch(() => null);
    if (lz?.rows) {
      const n = new Map(lz.rows.map((r) => [r.name, Number(r.n)]));
      const m = (v) => `${(v / 1e6).toFixed(v < 1e5 ? 2 : 1)}M자`;
      out.push(`[기자 전용] · 읽기용 축약본(오늘의 레이더·수집 상태가 원본 대신 읽음): ${blobs.map((b) => (n.has(b + LITE_SUFFIX)
        ? `${b} ${n.has(b) ? `${m(n.get(b))} → ` : ''}${m(n.get(b + LITE_SUFFIX))}` : `${b} 축약본 없음(다음 수집 때 생김 — 그동안 원본)`)).join(' · ')}`);
    }
    // 12-18: 외신 번역 저장(translate.mjs tr_cache) — Workers AI 무료 일일 한도(10,000 neurons)를 아끼려고. '오늘'은 문서상 재충전 시각인 00:00 UTC부터 센다
    // 같은 글은 다시 번역하지 않는다. 오늘 새로 번역해 저장한 수가 한도를 하루에 얼마나 쓰는지의 눈금이다(번역문은 안 보임)
    const tc = await storeOp(ctx, 'trcache.stats', { since: new Date(Math.floor(ctx.now.getTime() / 86400000) * 86400000).toISOString() }).catch(() => null);
    if (tc) out.push(`[기자 전용] · 외신 번역 저장(Workers AI 무료 한도 아끼기): 오늘(09:00 KST부터) 새 AI 번역 ${tc.today}건 · 저장 ${tc.total}줄(같은 글은 다시 번역 안 함)`);
    // 12-18: Workers AI 사용량 눈금(translate.mjs ai_use) — 오늘 뉴런 어림·종류별·시간별, 최근 36시간 한도 소진 → 다시 성공한 시각
    const au = await storeOp(ctx, 'aiuse.stats', { since: new Date(ctx.now.getTime() - 36 * 3600000).toISOString() }).catch(() => null);
    if (au?.rows?.length) {
      const { aiUseLine } = await import('./translate.mjs');
      out.push(aiUseLine(au.rows, ctx.now));
    }
  }
  return textResult(out.join('\n'));
}

export async function governance(ctx, args) {
  let v;
  try { v = await fetchJson(ctx, 'digests/governance_latest.json'); } catch {
    return textResult('지분공시 수집 결과가 아직 없음(수집 전 또는 실패) — 0건이 아니라 미확인.', true);
  }
  const days = clampInt(args.days, 1, 30, 14);
  const limit = clampInt(args.limit, 1, 100, 30);
  const from = kstDate(ctx.now, days);
  const teams = teamsFromParam(args.team);
  const includeRoutine = args.include_routine === true || args.include_routine === 'true';
  let hidden = 0;
  // 12-24 운영: 숨긴 5건 중 2건이 자사주 처분 결정(한화솔루션 RSU 115.6억·현대모비스 임단협 124.5억 — 보유분 절반 미만이라 일상)인데
  // 머리가 '기관 단순·약식, 소액 임원 보고'만 적어 회사 자사주 처분이 숨은 줄 몰랐다 — 갈래를 나눠 적는다
  let hiddenBuyback = 0;
  const rows = (v.items ?? []).filter((x) => {
    if (x.date < from || (teams.size && !teams.has(x.team))) return false;
    if (!matchesQuery(args.company ?? args.q, x.company, x.reporter, x.role, x.reason)) return false;
    if (x.routine && !includeRoutine) { hidden++; if (x.kind === '자사주 처분 결정') hiddenBuyback++; return false; }
    return true;
  });
  const failed = (v.checks ?? []).filter((c) => c.status === 'failed');
  const out = [`지분·지배구조 공시 · 최근 ${days}일 · ${rows.length}건${hidden ? ` (단순 보고 ${hidden}건 숨김 — ${[hidden - hiddenBuyback ? `기관 단순·약식·소액 임원 보고 ${hidden - hiddenBuyback}건` : '', hiddenBuyback ? `보유 자사주 절반 미만 임직원 보상 자사주 처분 결정 ${hiddenBuyback}건` : ''].filter(Boolean).join(' · ')}: include_routine=true)` : ''}`,
    collectedLine(v, ctx.now) +
      (failed.length ? ` · 조회 실패 ${[...new Set(failed.map((c) => c.company))].join('·')}(0건 아님)` : '') +
      ((v.unresolvedCompanies ?? []).length ? ` · 고유번호 미해결 ${v.unresolvedCompanies.join('·')}` : '') +
      (Object.keys(v.dartSpellings ?? {}).length ? ` · DART 표기 ${Object.entries(v.dartSpellings).map(([a, b]) => `${a}→${b}`).join('·')}` : ''),
    '규칙: 공개 공시이며 지분 변동 자체는 단독이 아님. 보고자 관계·개인별 지분은 원문 표에서 확인.'];
  // 12-12: 기자 전용 — 저장된 결과 뒤 GitHub 실행이 실패했으면 머리 아래에(다른 도구와 같은 줄, 공개 연결엔 GitHub 안 보임)
  const runNote = ctx.private ? await runFailNote(ctx, 'governance-watch.yml', v.generatedAt) : '';
  if (runNote) out.splice(1, 0, `[기자 전용] ${runNote}`);
  for (const x of rows.slice(0, limit)) {
    // 첫 보고(11-22): 증감 칸이 보유 전체와 같다 — '+10%p'처럼 쓰면 10%p를 산 것으로 읽힌다
    const delta = x.firstReport ? ' 첫 보고(직전 보고 없음 — 증감 칸은 보유 전체)'
      // 12-12 운영: LS 구자열 5% 보고(사유 '특별관계자 보유주식에 관한 계약 변경')가 '0%p → 33.11%'로 떠 비율이 0에서 올라간 것처럼 읽혔다 — 0이면 '그대로'
      : x.ratioChange === 0 ? ' 비율 그대로(증감 0%p — 보고 사유 확인)'
      : typeof x.ratioChange === 'number' ? ` ${x.ratioChange > 0 ? '+' : ''}${x.ratioChange}%p`
      : (x.groupKey && typeof x.sharesChange === 'number' ? ` 순증감 ${x.sharesChange > 0 ? '+' : ''}${x.sharesChange.toLocaleString('en-US')}주` : '');
    // 5% reports state the holder group's combined ratio (보고자+특별관계자); insider reports are per person.
    const arrow = !x.firstReport && x.ratioChange === 0 ? ' ·' : ' →';
    const ratio = typeof x.ratio !== 'number' ? '' : x.kind === '대량보유(5%)' ? `${arrow} 보고서 기재 보유비율 ${x.ratio}%(특별관계자 포함 가능)` : `${arrow} ${x.ratio}%`;
    out.push(`${x.date} | ${x.company} | ${x.kind} | ${x.reporter}${x.role ? `(${x.role})` : ''}${delta}${ratio} ${(x.tags ?? []).join('')}`);
    if (x.reason) out.push(`   사유: ${x.reason}`);
    if (x.url) out.push(`   ${x.url}`);
  }
  if (rows.length > limit) out.push(`… 남은 ${rows.length - limit}건`);
  if (!rows.length) out.push('조건에 맞는 보고 없음(위 조회 실패·미해결 회사는 미확인).');
  return textResult(out.join('\n'));
}

const pct = (v) => (typeof v === 'number' ? `${v.toFixed(1)}%` : '—');
const pp = (v) => (typeof v === 'number' ? `${v > 0 ? '+' : ''}${v.toFixed(1)}%p` : '전년 미확인');

function ratioLine(block) {
  if (!block) return '';
  const r = block.ratios ?? {}; const d = block.deltaPp ?? {};
  const parts = [['costRatio', '원가율'], ['sgaRatio', '판관비율'], ['opMargin', '영업이익률']]
    .filter(([k]) => typeof r[k] === 'number').map(([k, label]) => `${label} ${pct(r[k])}(${pp(d[k])})`);
  return parts.join(' · ');
}

// 업종 비교 후보 줄(earnings_compare 도구·radar_today가 같이 쓴다). 숫자는 공시 값, 원인은 회사 확인.
const GROUP_TEAM = { 완성차: '자동차', '자동차 부품': '자동차', 타이어: '자동차', 철강: '철강·비철', 비철: '철강·비철', '전력기기·전선': '전력·에너지', 정유: '전력·에너지', 석유화학: '화학·소재' };
export function peerLines(v, { teams = new Set(), q = '', limit = 10, since = null } = {}) {
  const peers = v?.peers;
  if (!peers) return [];
  const leads = (peers.leads ?? []).filter((x) => (!teams.size || teams.has(GROUP_TEAM[x.group])) && matchesQuery(q, x.company, x.group)
    && (!since || String(x.firstSeen ?? '') >= since));
  const filedGroups = (peers.groups ?? []).filter((g) => (g.filed ?? []).length);
  if (!leads.length && !filedGroups.length) return [];
  const out = [`\n[업종 비교 · 데이터 기사 후보 — ${v.period?.label ?? ''} 공시 수치] ${leads.length}건 · 제출: ${filedGroups.map((g) => `${g.group} ${g.filed.length}/${g.members.length}`).join(', ') || '없음'}`];
  for (const x of leads.slice(0, limit)) {
    out.push(`- ${x.text}${x.filedOn ? ` · ${x.filedOn} 제출` : ''}`);
    out.push(`   질문: ${x.question}${x.url ? ` · 원문 ${x.url}` : ''}`);
  }
  if (leads.length > limit) out.push(`… 남은 ${leads.length - limit}건`);
  out.push('   읽는 법: 같은 업종 3곳 넘게 제출했을 때만 후보. 혼자 반대 방향 = 나머지가 모두 같은 방향. 연결 범위가 회사마다 달라 참고용 — 원인은 회사 확인 전 미확인.');
  return out;
}

export async function earnings(ctx, args) {
  // 12-05: 표가 길어져(실적 비교 + 임원 보수 + 신용등급·신용평가 내역) 칸 하나만 볼 수 있게 — section=earnings|pay|ratings, 없으면 전부
  const section = ['earnings', 'pay', 'ratings'].includes(args.section) ? args.section : '';
  if (section === 'pay' || section === 'ratings') {
    const limit = clampInt(args.limit, 1, 60, 40);
    const q = args.company ?? args.q;
    if (section === 'pay') return textResult(['공시 시즌 비교표 · 임원 보수 칸만(section=pay)', ...(await payLines(ctx, { teams: teamsFromParam(args.team), q, limit }))].join('\n'));
    let rv = null;
    try { rv = await fetchJson(ctx, RATING_PATH); } catch { rv = null; }
    return textResult(['공시 시즌 비교표 · 신용등급·신용평가 내역 칸만(section=ratings)', ...ratingLines(rv, { q: q ?? '', limit })].join('\n'));
  }
  let v;
  try { v = await fetchJson(ctx, 'digests/earnings_compare_latest.json'); } catch {
    return textResult('공시 시즌 비교표가 아직 없음(첫 수집 전 또는 실패) — 0이 아니라 미확인.', true);
  }
  const teams = teamsFromParam(args.team);
  const flaggedOnly = args.flagged_only === true || args.flagged_only === 'true';
  const limit = clampInt(args.limit, 1, 60, 40);
  const c = v.counts ?? {};
  const out = [`공시 시즌 비교표 · ${v.period?.label ?? ''} (제출 마감 ${v.period?.deadline ?? '?'}) · 제출 ${c.filed ?? 0} · 미제출 ${c.not_filed ?? 0} · 조회 실패 ${c.failed ?? 0}` +
      ((v.unresolvedCompanies ?? []).length ? ` · 고유번호 미해결 ${v.unresolvedCompanies.join('·')}` : ''),
    collectedLine(v, ctx.now),
    '규칙: 같은 보고기간의 전년 동기와만 비교. 회사마다 연결/별도 기준이 다를 수 있음. 비율 변화는 취재 질문이지 원인·단독이 아님. 미제출·실패는 0이 아님.'];
  const runNote = ctx.private ? await runFailNote(ctx, 'earnings-compare.yml', v.generatedAt) : '';   // 12-12: 기자 전용
  if (runNote) out.splice(1, 0, `[기자 전용] ${runNote}`);
  // 업종 비교(11-04): 같은 업종 3곳 넘게 제출하면 혼자 반대 방향·업종과 차이 큰 회사를 데이터 기사 후보로(누가 웃나·왜 혼자)
  out.push(...peerLines(v, { teams, q: args.company ?? args.q }));
  const rows = (v.companies ?? []).filter((x) => (!teams.size || teams.has(x.team))
    && matchesQuery(args.company ?? args.q, x.company) && (!flaggedOnly || (x.tags ?? []).length));
  let team = null; let shown = 0;
  for (const x of rows) {
    if (shown >= limit) break;
    if (x.team !== team) { team = x.team; out.push(`\n■ ${team}`); }
    shown++;
    if (x.status === 'not_filed') { out.push(`${x.company} — ${v.period?.label ?? ''} 보고서 미제출(아직 없음)`); continue; }
    if (x.status === 'failed') { out.push(`${x.company} — 조회 실패(0 아님): ${x.error ?? ''}`); continue; }
    if (x.status !== 'filed') { out.push(`${x.company} — 비교 가능한 계정 없음(${x.status})`); continue; }
    out.push(`${x.company}(${x.basis}, ${x.filedOn ?? '?'} 제출) ${(x.tags ?? []).join('')}`.trimEnd());
    // 12-12 운영: 꼬리표는 '[평균급여 -27.0%]'인데 본문은 '-27%'로 달리 보였다 — 본문 증감률도 소수 한 자리로
    const pctTxt = (n) => `${n > 0 ? '+' : ''}${n.toFixed(1)}%`;
    if (x.quarter) out.push(`   3개월: ${ratioLine(x.quarter) || '비율 미확인'}`);
    if (x.cumulative) out.push(`   누적: ${ratioLine(x.cumulative) || '비율 미확인'}`);
    if (x.annual) out.push(`   연간: ${ratioLine(x.annual) || '비율 미확인'}`);
    const e = x.employees ?? {};
    if (typeof e.count === 'number') {
      out.push(`   직원 ${e.count.toLocaleString('en-US')}명${typeof e.changePct === 'number' ? `(전년 같은 보고서 대비 ${pctTxt(e.changePct)})` : '(전년 미확인)'}${e.asOf ? ` · 기준 ${e.asOf}` : ''}${e.note ? ` · ${e.note}` : ''}`);
    } else if (e.note || e.error) out.push(`   직원 수 미확인: ${e.note ?? e.error}`);
    if (typeof e.avgSalary === 'number') out.push(`   1인 평균 급여(누적) ${Math.round(e.avgSalary / 10000).toLocaleString('en-US')}만원${typeof e.salaryPct === 'number' ? `(전년 같은 보고서 대비 ${pctTxt(e.salaryPct)})` : ''}`);
    const cx = x.capex ?? {};
    if (typeof cx.current === 'number') out.push(`   설비투자(유형자산 취득, 누적) ${Math.round(cx.current / 1e8).toLocaleString('en-US')}억원${typeof cx.changePct === 'number' ? `(전년 같은 기간 ${Math.round(cx.prior / 1e8).toLocaleString('en-US')}억원 대비 ${pctTxt(cx.changePct)})` : cx.note ? ` · ${cx.note}` : ''}`);
    if (x.warning) out.push(`   주의: ${x.warning}`);
    if (x.derived?.sga) out.push(`   판관비 = ${x.derived.sga}`);
    // 12-12: 업종 비교가 자료 이상으로 뺀 값(HD현대일렉트릭 직원 그대로인데 평균 급여 -49.3%)도 회사 줄엔 꼬리표·증감률만 보였다 — 뺀 까닭을 붙인다
    for (const why of new Set((v.peers?.groups ?? []).flatMap((g) => g.skipped ?? []).filter((s) => s?.[0] === x.company).map((s) => s[2]))) out.push(`   업종 비교에서 뺀 값: ${why}`);
    if (x.unmatched) out.push(`   계정 못 찾음(비율 미산출): ${(x.unmatched.metrics ?? []).map((m) => ({ cost: '매출원가', sga: '판관비', operating: '영업이익' }[m] ?? m)).join('·')}`);
    if (x.url) out.push(`   ${x.url}`);
  }
  if (rows.length > shown) out.push(`… 남은 ${rows.length - shown}곳`);
  if (!rows.length) out.push('조건에 맞는 회사 없음.');
  if (section === 'earnings') return textResult(out.join('\n'));
  out.push(...(await payLines(ctx, { teams, q: args.company ?? args.q, limit })));
  // 12-04: 회사채 증권신고서 신용등급(bond_ratings.py 공개 결과) — ratings.mjs
  let rv = null;
  try { rv = await fetchJson(ctx, RATING_PATH); } catch { rv = null; }
  out.push(...ratingLines(rv, { q: args.company ?? args.q ?? '', limit }));
  return textResult(out.join('\n'));
}

// 임원 보수(12-04 기자 '전부 다 바로 시작해', exec_pay.py 공개 결과): 사업·반기보고서 5억 이상 개인별 보수·미등기임원 평균·직원 평균 —
// 같은 보고서 종류의 전년과 비교(반기는 1~6월 누적). 새로 5억 넘은 사람·크게 바뀐 사람을 먼저.
const eok = (v) => (typeof v === 'number' ? `${(v / 1e8).toFixed(1)}억원` : '?');
// 12-12 운영: DART 표 칸 안 줄바꿈('무뇨스 바르셀로\n호세 안토니오')이 이름에 남아 줄이 끊겼다 — 한 칸으로
const one = (s) => String(s ?? '').replace(/\s+/g, ' ').trim();
export async function payLines(ctx, { teams = new Set(), q = '', limit = 40 } = {}) {
  let v;
  try { v = await fetchJson(ctx, 'digests/exec_pay_latest.json'); } catch {
    return ['\n[임원 보수 · 5억 이상·미등기임원·직원 평균] 결과 없음(첫 수집 전 또는 실패) — 0이 아니라 미확인'];
  }
  const p = v.period ?? {};
  const c = v.counts ?? {};
  const half = p.report === '11012';
  const keep = (name, team) => (!teams.size || teams.has(team)) && matchesQuery(q, name);
  const out = [`\n[임원 보수 · ${p.label ?? ''}${half ? '(1~6월 누적)' : '(연간)'} — ${p.compareTo ?? '전년 같은 보고서'}와 비교 · 수집 ${String(v.generatedAt ?? '').slice(0, 16)}] 제출 ${c.filed ?? 0} · 미제출 ${c.not_filed ?? 0} · 조회 실패 ${c.failed ?? 0}`];
  const teamOf = new Map((v.companies ?? []).map((x) => [x.company, x.team]));
  const leads = (v.leads ?? []).filter((x) => keep(x.company, teamOf.get(x.company)));
  if (leads.length) {
    out.push(`- 새로 5억 넘은 사람·보수 크게 바뀐 사람 ${leads.length}명(공시 값 — 퇴직금·성과급 포함 여부는 원문 산정기준)`);
    for (const x of leads.slice(0, 10)) {
      out.push(`  · ${x.company} ${one(x.name)}(${one(x.position) || '직위 미기재'}) ${eok(x.amount)} — ${x.kind}${x.prior ? `(전년 ${eok(x.prior)}, ${x.pct > 0 ? '+' : ''}${x.pct}%)` : ''}`);
    }
    // 12-12 운영: '51명'이라 해 놓고 10명만 보여 나머지가 없는 줄 알기 쉬웠다
    if (leads.length > 10) out.push(`  … 외 ${leads.length - 10}명(company=회사이름으로 좁혀 보기)`);
  }
  let shown = 0;
  for (const x of (v.companies ?? []).filter((r) => keep(r.company, r.team))) {
    if (shown >= limit) break;
    shown++;
    if (x.status === 'not_filed') { out.push(`${x.company} — ${p.label ?? ''} 보수 자료 없음(미제출·미공시)`); continue; }
    if (x.status === 'failed') { out.push(`${x.company} — 조회 실패(0 아님): ${(x.current?.errors ?? []).join(' / ')}`); continue; }
    const cur = x.current ?? {};
    const ppl = cur.people ?? [];
    // 12-12 운영: 기아 '5억 이상 5명'에 4명만 보였다 — 잘린 사람 수를 적는다
    const top = ppl.slice(0, 4).map((r) => `${one(r.name)}(${one(r.position) || '?'}) ${eok(r.amount)}`).join(' · ')
      + (ppl.length > 4 ? ` 외 ${ppl.length - 4}명` : '');
    const u = cur.unregistered ?? {};
    const e = cur.employees ?? {};
    const d = x.diff ?? {};
    const gap = typeof d.gap === 'number' ? ` → 미등기임원 평균이 직원 평균의 ${d.gap}배${typeof d.gapPrior === 'number' ? `(전년 ${d.gapPrior}배)` : ''}` : '';
    // 12-04 운영: 2026년 반기는 보수 API가 35곳 모두 비어 '5억 이상 0명(보수 표 미확인)'으로 보였다 — 표를 못 읽었으면 명수를 쓰지 않는다
    if (cur.noneStated) out.push(`${x.company} — 5억 이상 받은 이사 없음(보고서 원문에 명시)${(d.gone ?? []).length ? ` · 전년 명단 ${d.gone.map((r) => one(r.name)).join('·')}은 이번엔 5억 미만이거나 퇴임(원문 확인)` : ''}`);
    else if (cur.emptyTable) out.push(`${x.company} — 개인별 보수 표에 이름 없이 '-'만(빈 표 — 5억 이상 받은 사람이 없는 것으로 보임, '없다'는 문장은 없음 — 원문 확인)`);
    else if (!(cur.tablesRead ?? []).length) out.push(`${x.company} — 개인별 보수 표 못 읽음(API 자료 없음·원문 표도 못 읽음) — 0명이 아니라 미확인${(cur.errors ?? []).length ? `: ${cur.errors.join(' / ')}` : ''}`);
    else out.push(`${x.company} — 5억 이상 ${ppl.length}명${top ? `: ${top}` : ''}${(cur.tablesRead ?? []).includes('원문 표(당기)') ? ' 〔보고서 원문 표 — API 미제공〕' : ''}`
      + `${(d.gone ?? []).length ? ` · 전년 명단에서 빠짐 ${d.gone.map((r) => one(r.name)).join('·')}` : ''}`);
    if (u.avg || e.avg) out.push(`   미등기임원 ${typeof u.count === 'number' ? `${u.count}명 ` : ''}평균 ${eok(u.avg)} · 직원 ${typeof e.count === 'number' ? `${e.count.toLocaleString('en-US')}명 ` : ''}평균 ${eok(e.avg)}${gap}`);
    if (x.url) out.push(`   ${x.url}`);
  }
  out.push(...(v.rules ?? []).map((r) => `규칙: ${r}`));
  return out;
}
