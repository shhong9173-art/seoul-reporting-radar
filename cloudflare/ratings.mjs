// 출입처 신용등급(12-04 기자 '전부 다 바로 시작해 너가 추천한대로'): bond_ratings.py가 만든 공개 결과(digests/bond_ratings_latest.json).
// 회사채 증권신고서(채무증권) 제1부 '평가의 결과' 표의 평가사별 등급을 발행마다 모아 같은 회사 앞 신고서(무보증)와 비교한다.
// 은행 지급보증 사채(롯데케미칼 63·64회 AAA 등)는 회사 자체 등급이 아니라 비교하지 않는다. 회사채를 안 낸 사이의 정기·수시 평가는 안 잡힌다.
// radar_today에는 최근 14일 안에 낸 신고서 중 등급·전망이 바뀐 것만, earnings_compare에는 전체(회사별 최신 등급)를 보인다.

export const RATING_PATH = 'digests/bond_ratings_latest.json';
export const RATING_DAYS = 14;
const KST = 9 * 3600000;
const MOVED = new Set(['down', 'up', 'mixed', 'outlook']);
const LABEL = { down: '하향', up: '상향', mixed: '평가사별 엇갈림', outlook: '전망 변경', first: '첫 기록', same: '앞 신고서와 같음', guaranteed: '지급보증 사채(회사 자체 등급 아님)' };
const has = (q, ...f) => !q || f.some((x) => String(x ?? '').toLowerCase().includes(String(q).toLowerCase()));
const grades = (r) => Object.entries(r ?? {}).map(([ag, x]) => `${ag} ${x.grade}${x.outlook ? `(${x.outlook})` : ''}`).join(' · ');
const series = (f) => (f.series ? ` 제${f.series}회` : '');

// 최근 RATING_DAYS일(한국 날짜, 오늘 포함) 안에 접수된 신고서 중 등급·전망이 바뀐 것
export function ratingRecent(v, nowMs, q = '') {
  if (!v || v.broken || !Array.isArray(v.filings)) return { missing: true, rows: [] };
  const from = new Date(nowMs + KST - (RATING_DAYS - 1) * 86400000).toISOString().slice(0, 10);
  const rows = v.filings.filter((f) => MOVED.has(f.change) && String(f.filed ?? '') >= from && has(q, f.company, f.changeText))
    .sort((a, b) => String(b.rcept).localeCompare(String(a.rcept)));
  return { missing: false, rows, generatedAt: v.generatedAt };
}

// radar_today 칸: 바뀐 것이 있을 때만(없으면 조용히 — 전체·실패는 earnings_compare에서 본다)
export function ratingTodayLines(r) {
  if (!r || r.missing || !r.rows.length) return [];
  const out = [`\n[신용등급 변동 · 출입처 회사채 증권신고서 · 최근 ${RATING_DAYS}일 접수] ${r.rows.length}건 — 신고서에 적힌 등급(평가일 기준)을 같은 회사 앞 무보증 신고서와 비교, 이유는 평가사 보고서·회사 확인`];
  for (const f of r.rows.slice(0, 6)) {
    out.push(`- ${String(f.filed).slice(5)} ${f.company}${series(f)} — ${f.changeText}(${LABEL[f.change] ?? f.change}) · 이번 ${grades(f.ratings)}`);
    out.push(`   ${f.url}`);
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
    + `${bad.length ? ` · 미확인(0건 아님): ${bad.map((c) => `${c.source} ${c.status}${(c.failed ?? []).length ? ` ${c.failed.slice(0, 4).join(', ')}` : ''}`).join(' / ')}` : ''}`];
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
    out.push(`${company} — ${grades(r)}${f ? ` · ${f.filed}${series(f)} 신고서${f.change && f.change !== 'first' ? `(${LABEL[f.change] ?? f.change})` : ''}` : ''}`);
  }
  const g = read.filter((f) => f.guaranteed);
  if (g.length) out.push(`지급보증 사채(비교 안 함): ${g.slice(0, 6).map((f) => `${f.company}${series(f)} ${grades(f.ratings)}`).join(' / ')}`);
  const left = fs.filter((f) => !Object.keys(f.ratings ?? {}).length);
  if (left.length) out.push(`등급 못 읽음·대기 ${left.length}건: ${left.slice(0, 5).map((f) => `${f.company} ${f.filed} ${f.note ?? ''}`.trim()).join(' / ')}`);
  if (!fs.length) out.push('조건에 맞는 신고서 없음(최근 400일 회사채 증권신고서 없음 또는 목록 미확인).');
  out.push(...(v.rules ?? []).map((r) => `규칙: ${r}`));
  return out;
}
