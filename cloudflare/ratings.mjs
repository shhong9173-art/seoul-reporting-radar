import { hasQuery } from './common.mjs';
// 출입처 신용등급(12-04 기자 '전부 다 바로 시작해 너가 추천한대로'): bond_ratings.py가 만든 공개 결과(digests/bond_ratings_latest.json).
// 회사채 증권신고서(채무증권) 제1부 '평가의 결과' 표의 평가사별 등급을 발행마다 모아 같은 회사 앞 신고서(무보증)와 비교한다.
// 은행 지급보증 사채(롯데케미칼 63·64회 AAA 등)는 회사 자체 등급이 아니라 비교하지 않는다. 회사채를 안 낸 사이의 정기·수시 평가는 안 잡힌다.
// radar_today에는 최근 14일 안에 낸 신고서 중 등급·전망이 바뀐 것만, earnings_compare에는 전체(회사별 최신 등급)를 보인다.

export const RATING_PATH = 'digests/bond_ratings_latest.json';
export const RATING_DAYS = 14;
const KST = 9 * 3600000;
const MOVED = new Set(['down', 'up', 'mixed', 'outlook']);
const LABEL = { down: '하향', up: '상향', mixed: '평가사별 엇갈림', outlook: '전망 변경', first: '첫 기록', same: '앞 신고서와 같음', guaranteed: '지급보증 사채(회사 자체 등급 아님)' };
// 12-19: 짧은 영문 회사 낱말은 낱말 경계로(common hasQuery)
const has = (q, ...f) => !q || f.some((x) => hasQuery(x, q));
const grades = (r) => Object.entries(r ?? {}).map(([ag, x]) => `${ag} ${x.grade}${x.outlook ? `(${x.outlook})` : ''}`).join(' · ');
const series = (f) => (f.series ? ` 제${f.series}회` : '');
// 12-12 화면: 미확인 줄에 수집 상태가 영어 그대로('원문(신용평가에 관한 사항) partial 태광산업') — 기자가 읽는 말로(실패 없이 대기만 남은 것은 '대기 n곳'만)
const STATUS_KO = { partial: '일부 실패', error: '실패', failed: '실패', waiting: '대기', pending: '대기', skipped: '건너뜀', no_data: '자료 없음' };
const statusKo = (s) => STATUS_KO[s] ?? s;

// 최근 RATING_DAYS일(한국 날짜, 오늘 포함) 안에 접수된 신고서 중 등급·전망이 바뀐 것
export function ratingRecent(v, nowMs, q = '') {
  if (!v || v.broken || !Array.isArray(v.filings)) return { missing: true, rows: [], fresh: [] };
  const from = new Date(nowMs + KST - (RATING_DAYS - 1) * 86400000).toISOString().slice(0, 10);
  const rows = v.filings.filter((f) => MOVED.has(f.change) && String(f.filed ?? '') >= from && has(q, f.company, f.changeText))
    .sort((a, b) => String(b.rcept).localeCompare(String(a.rcept)));
  // 12-05: 새 반기·사업보고서 '신용평가에 관한 사항'에 처음 적힌 등급·전망 변동(rating_history.py newChanges) — 처음 본 지 RATING_DAYS일 안, 회사채·기업신용만
  const sinceMs = nowMs - RATING_DAYS * 86400000;
  const fresh = [];
  for (const [c, x] of Object.entries(v.history?.companies ?? {})) {
    if (!has(q, c)) continue;
    for (const ch of x.newChanges ?? []) {
      if (['회사채', '기업·해외'].includes(ch.cat) && Date.parse(ch.detectedAt ?? '') >= sinceMs) fresh.push({ company: c, ch, x });
    }
  }
  fresh.sort((a, b) => String(b.ch.date).localeCompare(String(a.ch.date)));
  return { missing: false, rows, fresh, generatedAt: v.generatedAt };
}

// radar_today 칸: 바뀐 것이 있을 때만(없으면 조용히 — 전체·실패는 earnings_compare에서 본다)
export function ratingTodayLines(r) {
  if (!r || r.missing || (!r.rows.length && !(r.fresh ?? []).length)) return [];
  const out = [];
  if (r.rows.length) {
    out.push(`\n[신용등급 변동 · 출입처 회사채 증권신고서 · 최근 ${RATING_DAYS}일 접수] ${r.rows.length}건 — 신고서에 적힌 등급(평가일 기준)을 같은 회사 앞 무보증 신고서와 비교, 이유는 평가사 보고서·회사 확인`);
    for (const f of r.rows.slice(0, 6)) {
      out.push(`- ${String(f.filed).slice(5)} ${f.company}${series(f)} — ${f.changeText}(${LABEL[f.change] ?? f.change}) · 이번 ${grades(f.ratings)}`);
      out.push(`   ${f.url}`);
    }
  }
  if ((r.fresh ?? []).length) {
    out.push(`\n[신용등급 변동 · 새 반기·사업보고서 '신용평가에 관한 사항'에 처음 적힌 평가] ${r.fresh.length}건 — 평가일은 보고서보다 앞이라 이미 보도됐을 수 있음, 이유는 평가사 보고서·회사 확인`);
    for (const { company, ch, x } of r.fresh.slice(0, 6)) out.push(`- ${ch.date} ${company} ${ch.agency} ${ch.from}→${ch.to}(${DIR[ch.dir] ?? ch.dir}, ${ch.kind}) · ${x.report} ${x.url}`);
  }
  return out;
}

// earnings_compare 칸: 바뀐 것 먼저, 그다음 회사별 최신 무보증 등급
export function ratingLines(v, { q = '', limit = 40 } = {}) {
  if (!v || v.broken || !Array.isArray(v.filings)) return ['\n[신용등급 · 회사채 증권신고서] 결과 없음(첫 수집 전 또는 실패) — 0이 아니라 미확인'];
  const fs = v.filings.filter((f) => has(q, f.company));
  const read = fs.filter((f) => Object.keys(f.ratings ?? {}).length);
  const bad = (v.checks ?? []).filter((c) => c.status !== 'ok');
  const out = [`\n[신용등급 · 출입처 회사채 증권신고서(정정 빼고) 최근 400일 · 수집 ${String(v.generatedAt ?? '').slice(0, 16)}] 신고서 ${fs.length}건 · 등급 읽음 ${read.length} · 지급보증 사채 ${read.filter((f) => f.guaranteed).length} · 못 읽음·대기 ${fs.length - read.length}`
    + `${bad.length ? ` · 미확인(0건 아님): ${bad.map((c) => `${c.source} ${statusKo(c.status)}${(c.failed ?? []).length ? ` ${c.failed.slice(0, 4).join(', ')}` : ''}`).join(' / ')}` : ''}`];
  const moved = read.filter((f) => MOVED.has(f.change));
  if (moved.length) {
    out.push(`- 앞 신고서와 등급·전망이 다른 것 ${moved.length}건`);
    for (const f of moved.slice(0, 10)) out.push(`  · ${f.filed} ${f.company}${series(f)} ${f.changeText}(${LABEL[f.change]}) — ${f.url}`);
  }
  let shown = 0;
  for (const [company, r] of Object.entries(v.latest ?? {})) {
    if (!has(q, company) || shown >= limit) continue;
    shown++;
    const f = read.find((x) => x.company === company && !x.guaranteed);
    // 12-13: 금호타이어 한신평 A+ · NICE A — 신고서 칸에도 아래 신용평가 내역처럼 국내 평가사끼리 다른 등급 표시
    const split = new Set(Object.entries(r ?? {}).filter(([ag]) => DOMESTIC.has(ag)).map(([, x]) => x.grade)).size > 1;
    out.push(`${company} — ${grades(r)}${split ? ' 〔국내 평가사마다 등급 다름〕' : ''}${f ? ` · ${f.filed}${series(f)} 신고서${f.change && f.change !== 'first' ? `(${LABEL[f.change] ?? f.change})` : ''}` : ''}`);
  }
  // 12-13 운영: limit(8)곳만 보이고 나머지 회사는 말없이 빠졌다
  const latestAll = Object.keys(v.latest ?? {}).filter((c) => has(q, c)).length;
  if (latestAll > shown) out.push(`… 남은 ${latestAll - shown}곳(company로 좁히거나 limit을 늘려 보기)`);
  const g = read.filter((f) => f.guaranteed);
  if (g.length) out.push(`지급보증 사채(비교 안 함): ${g.slice(0, 6).map((f) => `${f.company}${series(f)} ${grades(f.ratings)}`).join(' / ')}`);
  const left = fs.filter((f) => !Object.keys(f.ratings ?? {}).length);
  if (left.length) out.push(`등급 못 읽음·대기 ${left.length}건: ${left.slice(0, 5).map((f) => `${f.company} ${f.filed} ${f.note ?? ''}`.trim()).join(' / ')}`);
  if (!fs.length) out.push('조건에 맞는 신고서 없음(최근 400일 회사채 증권신고서 없음 또는 목록 미확인).');
  out.push(...historyLines(v.history, { q, limit }));
  out.push(...(v.rules ?? []).map((r) => `규칙: ${r}`));
  return out;
}

// 12-05: 정기보고서 '신용평가에 관한 사항' 표(rating_history.py) — 회사별 최근 회사채 등급(평가사별)과 1년 안 등급·전망 변동
const DOMESTIC = new Set(['한기평', '한신평', 'NICE']);
const DIR = { down: '하향', up: '상향', outlook: '전망 변경', other: '변경' };
export function historyLines(h, { q = '', limit = 40, nowMs = Date.now() } = {}) {
  if (!h || !h.companies) return ['\n[신용평가 내역 · 정기보고서] 결과 없음(첫 수집 전 또는 실패) — 0이 아니라 미확인'];
  const yearAgo = new Date(nowMs + KST - 365 * 86400000).toISOString().slice(0, 10);
  const cs = Object.entries(h.companies).filter(([c]) => has(q, c));
  const withRows = cs.filter(([, x]) => (x.rows ?? []).length);
  // 12-05: 회사로 거르면 그 회사의 실패·대기만(고려아연만 봤는데 '태광산업 파일 없음'이 함께 보였다)
  const mine = (list) => (list ?? []).filter((f) => has(q, String(f).replace(/\(.*$/, '')));
  const bad = (h.checks ?? []).filter((c) => c.status !== 'ok').map((c) => ({ ...c, failed: mine(c.failed), pending: mine(c.pending) }))
    .filter((c) => !q || c.failed.length || c.pending.length);
  const out = [`\n[신용평가 내역 · 출입처 반기·사업보고서 '신용평가에 관한 사항'(최근 3년)] 표 읽음 ${withRows.length}곳 · 표 못 읽음·없음 ${cs.length - withRows.length}곳`
    + `${bad.length ? ` · 미확인(0건 아님): ${bad.map((c) => `${c.source}${c.status === 'partial' && !c.failed.length && c.pending.length ? '' : ` ${statusKo(c.status)}`}${c.failed.length ? ` ${c.failed.slice(0, 4).join(', ')}` : ''}${c.pending.length ? ` 대기 ${c.pending.length}곳` : ''}`).join(' / ')}` : ''}`];
  const moved = [];
  for (const [c, x] of withRows) for (const ch of x.changes ?? []) if (ch.date >= yearAgo && ch.cat === '회사채') moved.push({ c, ch, x });
  moved.sort((a, b) => String(b.ch.date).localeCompare(String(a.ch.date)));
  if (moved.length) {
    out.push(`- 최근 1년 회사채 등급·전망 변동 ${moved.length}건(보고서에 적힌 평가 — 이유는 평가사 보고서·회사 확인)`);
    // 12-13 화면: 10건 중 HD현대일렉트릭 A+→AA- 상향이 평가사 셋으로 세 줄, 두산에너빌리티·S-OIL·금호타이어도 두 줄씩이었다 —
    // 같은 회사의 같은 등급·전망 변동은 평가사를 한 줄에 모으고 평가일은 평가사마다 적는다
    const groups = new Map();
    for (const m of moved) {
      const k = `${m.c}|${m.ch.from}|${m.ch.to}|${m.ch.dir}`;
      if (!groups.has(k)) groups.set(k, []);
      groups.get(k).push(m);
    }
    for (const g of [...groups.values()].slice(0, 12)) {
      const [{ c, ch, x }] = g;
      if (g.length === 1) { out.push(`  · ${ch.date} ${c} ${ch.agency} ${ch.from}→${ch.to}(${DIR[ch.dir] ?? ch.dir}, ${ch.kind}) — ${x.report} ${x.url}`); continue; }
      const kinds = [...new Set(g.map((m) => m.ch.kind).filter(Boolean))].join('·');
      out.push(`  · ${ch.date} ${c} ${g.map((m) => m.ch.agency).join('·')} ${ch.from}→${ch.to}(${DIR[ch.dir] ?? ch.dir}, ${kinds}) — 평가일 ${g.map((m) => `${m.ch.agency} ${m.ch.date}`).join(' · ')} — ${x.report} ${x.url}`);
    }
  }
  let shown = 0;
  let more = 0;
  for (const [c, x] of withRows) {
    // 12-12: 표 읽음 30곳 중 limit(12)곳만 보이고 나머지는 말없이 빠졌다 — 남은 곳 수를 적는다
    if (shown >= limit) { if (['회사채', '기업·해외', '단기'].some((k) => x.latest?.[k])) more++; continue; }
    // 회사채 등급이 없으면 기업신용등급, 그것도 없으면 단기(기업어음·전단채) 등급(12-05: LS·세아홀딩스는 기업어음만)
    const catName = ['회사채', '기업·해외', '단기'].find((k) => x.latest?.[k]);
    if (!catName) continue;
    const bond = x.latest[catName];
    shown++;
    // 12-05: 고려아연 한기평 AA+는 2024-09-30 본평가가 마지막(그 뒤 한신평·NICE는 AA) — 1년 넘게 새 평가가 없는 평가사 등급은 날짜를 붙이고
    // '평가사마다 다름' 판정에서 뺀다(오래된 등급과 새 등급을 견주면 엇갈림이 아니라 시차다)
    const newest = Object.values(bond).map((r) => String(r.date ?? '')).sort().pop() ?? '';
    const cut = newest ? new Date(Date.parse(newest.length === 7 ? `${newest}-01` : newest) - 365 * 86400000).toISOString().slice(0, 10) : '';
    const stale = (r) => Boolean(cut && r.date && String(r.date) < cut);
    const dom = Object.entries(bond).filter(([ag, r]) => DOMESTIC.has(ag) && !stale(r));
    const split = new Set(dom.map(([, r]) => r.grade)).size > 1;
    out.push(`${c} — ${catName === '기업·해외' ? '기업신용' : catName} ${Object.entries(bond).map(([ag, r]) => `${ag} ${r.grade}${r.outlook ? `(${r.outlook})` : ''}${stale(r) ? `(${String(r.date).slice(0, 7)} 뒤 평가 없음)` : ''}`).join(' · ')}`
      + `${split ? ' 〔국내 평가사마다 등급 다름〕' : ''}${(x.guaranteedGrades ?? []).length ? ` · 보증 사채로 보이는 ${x.guaranteedGrades.join('·')} 줄은 뺌` : ''} · ${x.report} 기준`);
  }
  if (more) out.push(`… 등급 줄 ${more}곳 더(company로 좁히거나 limit을 늘려 보기)`);
  const stated = cs.filter(([, x]) => x.noneStated).map(([c]) => c);
  if (stated.length) out.push(`신용평가 받은 내역 없음(보고서 원문에 명시): ${stated.join('·')}`);
  const unread = cs.filter(([, x]) => !(x.rows ?? []).length && x.unparsed !== undefined).map(([c, x]) => `${c} ${x.url ?? ''}`.trim());
  if (unread.length) out.push(`표는 있는데 줄을 못 읽음(0건 아님 — 원문 확인): ${unread.slice(0, 8).join(' · ')}`);
  // 12-13 화면: 태광산업이 머리줄 '미확인 … 태광산업(DART 014 파일 없음)'과 '표 없음 — 등급이 없는 회사일 수 있음'에 함께 떴다.
  // 원문을 못 받은 회사는 표가 없다고 말할 수 없다 — 미확인(머리줄)에만 둔다
  const unfetched = new Set(bad.flatMap((c) => c.failed).map((f) => String(f).replace(/\(.*$/, '').trim()));
  const none = cs.filter(([c, x]) => !(x.rows ?? []).length && x.unparsed === undefined && !x.noneStated && !unfetched.has(c)).map(([c]) => c);
  if (none.length) out.push(`표 없음(최근 반기·사업보고서 — 등급이 없는 회사일 수 있음): ${none.slice(0, 12).join('·')}`);
  return out;
}
