import { hasQuery } from './common.mjs';
// 출입처 일정 달력(12-04 기자 '전부 다 바로 시작해 너가 추천한대로'): beat_calendar.py가 만든 공개 결과(digests/beat_calendar_latest.json)와
// 노동위 회의(기자 전용 kr-labor)를 합쳐 radar_today 맨 위 '앞으로 14일 · 출입처 일정' 칸으로 보인다.
// 고정 일정(창업주 기일·창립 n주년 — 출처 확인한 것만, 엇갈리면 뺌)·공시 기한(자본시장법 계산)·DART 공시에 적힌 IR·실적 발표 예고·주총 날짜.
// 일정은 바뀔 수 있다 — 원문(공시·출처)을 열어 본다. 달력을 못 읽으면 0건이 아니라 미확인.

export const CAL_DAYS = 14;
export const CAL_PATH = 'digests/beat_calendar_latest.json';
const KST = 9 * 3600000;
const WEEK = ['일', '월', '화', '수', '목', '금', '토'];

const kstDay = (ms) => new Date(ms + KST).toISOString().slice(0, 10);
const addDays = (day, n) => new Date(Date.parse(`${day}T00:00:00Z`) + n * 86400000).toISOString().slice(0, 10);
export const dayLabel = (day) => `${String(day).slice(5)}(${WEEK[new Date(`${day}T00:00:00Z`).getUTCDay()] ?? '?'})`;
// 12-19: 짧은 영문 회사 낱말(LS·SK·GS)은 낱말 경계로(common hasQuery) — 그냥 포함이면 company=LS에 'steels'·'Suspension' 같은 영문 제목 일정이 붙는다
const has = (q, ...f) => !q || f.some((x) => hasQuery(x, q));

// 달력 줄 고르기: 오늘부터 CAL_DAYS일(오늘 포함) 안. 노동위 회의는 kr-labor notices(day·time·회사·사건)에서 같은 범위를 더한다.
// 12-06: 미국 현지 공공기관 회의(us-state-env) — 출입처 안건이 실린 회의 날짜. 항만청(posl) 'meeting'은 문서 게시일(파일 이름 날짜)이라 뺀다.
const US_MEETING = { lasbc: '루이지애나 채권위원회', laci: '루이지애나 상공위원회', ascidb: '어센션 패리시 산업개발위원회', tnsfb: '테네시 주 기금위원회' };

export function calendarRows(cal, labor, nowMs, q = '', union = null, stateEnv = null, ahead = []) {
  const today = kstDay(nowMs);
  const last = addDays(today, CAL_DAYS - 1);
  const missing = !cal || cal.broken || !Array.isArray(cal.events);
  const ageH = missing ? null : (nowMs - Date.parse(cal.generatedAt)) / 3600000;
  const rows = [];
  if (!missing) {
    for (const e of cal.events) {
      if (e.date < today || e.date > last || !has(q, e.company, e.title, e.kind)) continue;
      rows.push({ ...e, from: 'calendar' });
    }
  }
  for (const n of (labor && !labor.broken ? labor.notices ?? [] : [])) {
    if (!n.day || n.day < today || n.day > last || !has(q, n.company, n.caseName, n.commissionName)) continue;
    rows.push({ id: `labor:${n.caseNo}:${n.day}`, date: n.day, time: n.time ?? '', kind: '노동위', company: n.company,
      title: `${n.commissionName} ${n.meeting ?? ''} · 사건 ${n.caseNo} 「${n.caseName}」`.replace(/\s+/g, ' '), tier: n.tier,
      detail: '', url: n.url ?? '', source: '노동위원회 공개 회의 일정', from: 'labor' });
  }
  // 12-05: 노조 취재요청·기자회견·결의대회 글의 '일시·장소'(union_watch.py event_of) — 노조 발표 일정, 바뀔 수 있음
  for (const y of (union && !union.broken ? union.posts ?? [] : []).filter((x) => x.inTitle !== false)) {   // 이름이 본문에만 있는 글은 빼고
    const ev = y.event;
    if (!ev?.date || ev.date < today || ev.date > last || !has(q, y.company, y.title, ...(y.companies ?? []))) continue;
    rows.push({ id: `union:${y.id}`, date: ev.date, time: ev.time ?? '', kind: '노조 일정', company: (y.companies ?? [y.company]).join('·'),
      title: `${y.board} 「${y.title}」${ev.place ? ` · 장소 ${ev.place}` : ''}`, detail: '', url: y.url ?? '', source: '노조 발표 — 바뀔 수 있음', from: 'union' });
  }
  for (const x of (stateEnv && !stateEnv.broken ? stateEnv.notices ?? [] : [])) {
    const body = US_MEETING[x.source];
    if (!body || !x.meeting || x.meeting < today || x.meeting > last || !has(q, x.company, x.facility, x.reason)) continue;
    rows.push({ id: `usmeet:${x.id}`, date: x.meeting, time: '', kind: '미국 공공기관 회의', company: x.company,
      title: `${body} ${x.agenda ?? '안건'}${x.amount ? ` · 금액 ${x.amount}` : ''}`, detail: '', url: x.url ?? '',
      source: '공개 안건 — 심의 대상(승인·발행 확정 아님)', from: 'usmeet' });
  }
  // 12-08: 해외 무역구제 시한(출입 업종 품목 — trade_remedies section=ahead와 같은 계산). 규정상 시한·누리집 표기·추정이지 발표 예정일이 아니다
  for (const a of ahead ?? []) {
    if (!a?.date || a.date < today || a.date > last || !has(q, a.title, a.what, a.country, ...(a.who ?? []))) continue;
    // 12-18: 미국 대법원 회의(추적 사건 — ahead.mjs src 'scotus')는 무역구제 시한이 아니라 법원 일정
    const court = a.src === 'scotus';
    rows.push({ id: `ahead:${a.src}:${a.date}:${String(a.title).slice(0, 40)}`, date: a.date, time: '', kind: court ? '미국 법원 일정' : '해외 무역구제 시한', company: (a.who ?? []).length ? a.who.join('·') : a.country,
      // 12-13: 출입처 이름이 없으면 회사 칸에 나라가 들어가 '· 대만 · 대만 재정부·경제부'처럼 나라를 두 번 적던 것 — 그때는 기관만
      title: `${(a.who ?? []).length ? `${a.country} ` : ''}${a.agency} · ${a.what} · ${a.title}${a.whoNote && !(a.who ?? []).length ? ` · ${a.whoNote}` : ''}`, detail: '', url: a.url ?? '',
      source: court ? '사건 기록의 회의 배정 — 결과는 회의 뒤 명령 목록(미뤄질 수 있음)' : a.approx ? '추정 — 발표 예정일 아님' : '규정상 시한·누리집 표기 — 발표 예정일 아님', from: 'ahead' });
  }
  rows.sort((a, b) => `${a.date} ${a.time || '99:99'}`.localeCompare(`${b.date} ${b.time || '99:99'}`) || String(a.kind).localeCompare(String(b.kind)));
  // 다가오는 5·10단위 주년(달력 범위 밖, 1년 안) — 기획 기사 준비용. 12-06: DART 설립일의 '법인 설립 n주년'(5·10단위만)이 더해져 6개까지
  const yearEnd = addDays(today, 365);
  const bigAll = missing ? [] : cal.events.filter((e) => e.round && e.date > last && e.date <= yearEnd && has(q, e.company, e.title))
    .sort((a, b) => String(a.date).localeCompare(String(b.date)));   // 날짜순(앞의 6개만 보이므로)
  const big = bigAll.slice(0, 6);
  // 12-04: '원문 아직 안 읽음'(실행당 원문 예산)은 날짜를 못 읽은 것과 따로 센다
  const waiting = (f) => String(f.note ?? '').startsWith('원문 아직 안 읽음');
  const undated = missing ? [] : (cal.filingEvents ?? []).filter((f) => !f.date && !waiting(f) && has(q, f.company, f.report));
  const pending = missing ? 0 : (cal.filingEvents ?? []).filter((f) => !f.date && waiting(f) && has(q, f.company, f.report)).length;
  return { rows, big, bigMore: bigAll.length - big.length, undated, pending, missing, ageH, today, last, checks: missing ? [] : cal.checks ?? [] };
}

function rowLine(r) {
  const n = r.nLabel ? ` ${r.nLabel}${r.round ? '〔5·10단위〕' : ''}` : '';
  const src = r.from === 'labor' ? `노동위 ${r.tier ?? ''}`.trim()
    : r.kind === '공시 기한' ? r.detail
    : String(r.source ?? '').replace(/\s+」/g, '」').replace(/\s{2,}/g, ' ');   // 12-04: DART 보고서명 뒤 빈칸(이미 저장된 달력도)
  const detail = r.from === 'labor' || r.kind === '공시 기한' ? '' : r.detail ? ` — ${r.detail}` : '';
  return `- ${dayLabel(r.date)}${r.time ? ` ${r.time}` : ''} · ${r.kind} · ${r.company} · ${r.title}${n}${detail}${src ? ` · ${src}` : ''}${r.url ? ` · ${r.url}` : ''}`;
}

export function calendarLines(c, { limit = 12 } = {}) {
  // 12-08: 달력 자료가 없어도 노동위·노조·미국 공공기관 회의·해외 무역구제 시한은 따로 모은 것이라 그대로 보인다
  if (c.missing && !c.rows.length) return [`\n[앞으로 ${CAL_DAYS}일 · 출입처 일정] 달력 자료 없음(첫 수집 전이거나 읽기 실패) — 일정이 없다는 뜻이 아니라 미확인`];
  if (c.missing) {
    const out = [`\n[앞으로 ${CAL_DAYS}일 · 출입처 일정 · ${dayLabel(c.today)}~${dayLabel(c.last)}] ${c.rows.length}건 — 달력 자료 없음(첫 수집 전이거나 읽기 실패) — 일정이 없다는 뜻이 아니라 미확인(기일·창립·공시 일정) · 노동위·노조·미국 공공기관 회의·해외 무역구제 시한만(바뀌거나 미뤄질 수 있음)`];
    for (const r of c.rows.slice(0, limit)) out.push(rowLine(r));
    if (c.rows.length > limit) out.push(`… 남은 ${c.rows.length - limit}건(company로 좁히기)`);
    return out;
  }
  const stale = Number.isFinite(c.ageH) && c.ageH > 36 ? ` · ⚠ 달력 수집 ${Math.round(c.ageH)}시간 전 — 그 뒤 낸 공시 일정은 빠졌을 수 있음` : '';
  const bad = c.checks.filter((x) => x.status !== 'ok');
  const out = [`\n[앞으로 ${CAL_DAYS}일 · 출입처 일정 · ${dayLabel(c.today)}~${dayLabel(c.last)}] ${c.rows.length}건 — 기일·창립·법인 설립 n주년·공시 기한·공시에 적힌 IR·실적 발표·주총·노동위 회의·노조 기자회견·미국 공공기관 회의·해외 무역구제 시한(바뀌거나 미뤄질 수 있음)${stale}`];
  if (bad.length) out.push(`   미확인(0건 아님): ${bad.map((x) => `${x.source} ${x.status}${(x.failed ?? []).length && Array.isArray(x.failed) ? `(${x.failed.slice(0, 4).join(', ')})` : ''}${x.error ? `(${x.error})` : ''}`).join(' · ')}`);
  if (!c.rows.length) out.push('없음');
  for (const r of c.rows.slice(0, limit)) out.push(rowLine(r));
  if (c.rows.length > limit) out.push(`… 남은 ${c.rows.length - limit}건(company로 좁히기)`);
  // 12-06: 회사 정기보고서 '설립일자'와 DART 기업개황이 다른 곳(현대모비스 06-25 ↔ 07-01)은 이 줄에서도 표시 — 14일 칸에 들어오기 전에 기획을 잡으니까
  const odd = (e) => (/두 날짜가 다름/.test(String(e.detail ?? '')) ? '(설립일 자료끼리 엇갈림 — 회사 확인)' : '');
  if (c.big.length) out.push(`   다가오는 5·10단위: ${c.big.map((e) => `${e.date} ${e.title} ${e.nLabel}${odd(e)}`).join(' · ')}${c.bigMore ? ` 외 ${c.bigMore}건(company로 좁히기)` : ''}`);
  if (c.pending) out.push(`   원문 아직 안 읽은 일정 공시 ${c.pending}건 — 다음 실행에 읽는다(그 일정은 아직 이 칸에 없을 수 있음)`);
  if (c.undated.length) out.push(`   날짜를 못 읽은 일정 공시 ${c.undated.length}건(원문 확인): ${c.undated.slice(0, 3).map((f) => `${f.company} 「${f.report}」(${f.filed}) ${f.url}`).join(' · ')}`);
  return out;
}
