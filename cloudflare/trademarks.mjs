// 출입처 상표 출원(KIPRIS Plus 상표 출원 속보, 주 1회 수집). 저장된 결과만 읽는다 — 여기서 KIPRIS를 부르지 않는다.
import { ageNote, readFeed } from './screen.mjs';
import { runFailNote } from './gh_runs.mjs';
import { clampInt, hasQuery, textResult } from './common.mjs';

const KST_MS = 9 * 3600000;
const matches = (q, ...fields) => !q || fields.some((f) => hasQuery(f, q));
const CLASS = {
  '01': '화학품', '03': '화장품·세제', '04': '연료·윤활유', '06': '금속재', '07': '기계·엔진', '09': '전기·전자·SW', '11': '조명·냉난방·태양광',
  12: '차량·부품', 14: '귀금속', 16: '인쇄물', 17: '고무·절연재', 18: '가죽·가방', 19: '비금속 건축재', 21: '생활용품', 24: '직물·침구', 25: '의류', 27: '카펫·매트',
  28: '완구·스포츠', 35: '광고·사업관리', 36: '금융·부동산', 37: '건설·수리', 38: '통신', 39: '운송·물류', 40: '재료 가공',
  41: '교육·오락', 42: '과학기술·SW 서비스', 43: '음식·숙박',
};
export const classLabel = (c) => `${c}류${CLASS[c] ?? CLASS[Number(c)] ? `(${CLASS[c] ?? CLASS[Number(c)]})` : ''}`;
const REASON = { provider_22_cooldown: '제공기관 응답 22 뒤 72시간 대기', monthly_trademark_limit: '이번 달 상표 호출 몫(150회) 소진', run_cap: '실행당 호출 한도',
  trademark_limit_reached: '이번 달 상표 호출 몫 소진', monthly_limit_reached: 'KIPRIS 월 900회 소진', ledger_invalid_manual_review: '호출 장부 손상 — 수동 확인' };
export const waitReason = (r) => REASON[r] ?? r ?? '대기';

// 글자 없는 도형 상표는 수집기가 출원번호마다 따로 둔다(다른 도형일 수 있어서). 같은 회사·같은 날·같은 등급이고 출원번호가 붙어 있으면
// (사이 간격 3 이하) 한 줄로 접는다 — 11-22 화면: 현대자동차 10-30 도형 상표 상품류 8개(4020260230657~666)가 8줄로 새 출원 19건 중 8줄을 채웠다.
export const FIGURE = '(문자 없는 도형 상표)';
export function foldFigurative(rows) {
  const out = [];
  const groups = new Map();
  for (const f of rows) {
    if (f.title !== FIGURE || (f.applicationNumbers ?? []).length !== 1) { out.push(f); continue; }
    const k = `${f.company}|${f.applicationDate}|${f.tier ?? ''}`;
    if (!groups.has(k)) { groups.set(k, []); out.push(k); }
    groups.get(k).push(f);
  }
  return out.flatMap((x) => {
    if (typeof x !== 'string') return [x];
    const fs = groups.get(x).sort((a, b) => String(a.applicationNumbers[0]).localeCompare(String(b.applicationNumbers[0])));
    const runs = [];
    for (const f of fs) {
      const last = runs.at(-1);
      const gap = last ? Number(f.applicationNumbers[0]) - Number(last.at(-1).applicationNumbers[0]) : Infinity;
      if (last && gap >= 0 && gap <= 3) last.push(f); else runs.push([f]);
    }
    return runs.map((r) => (r.length === 1 ? r[0] : { ...r[0], title: `${FIGURE} · 같은 날 이어진 출원번호 ${r.length}건 — 같은 도형일 수 있음(견본 이미지 확인)`,
      applicationNumbers: r.flatMap((f) => f.applicationNumbers), classes: [...new Set(r.flatMap((f) => f.classes ?? []))].sort(),
      coreClasses: [...new Set(r.flatMap((f) => f.coreClasses ?? []))].sort(), statuses: [...new Set(r.flatMap((f) => f.statuses ?? []))] }));
  });
}

export async function trademarks(ctx, args) {
  const doc = await readFeed(ctx, 'trademarks');
  if (!doc) return textResult('상표 출원 감시 결과가 아직 없음 — 첫 정기 실행(월 07:10)과 GitHub Secrets(MCP_ACCESS_TOKEN·KIPRIS_SERVICE_KEY)를 확인. 0건이 아니라 미확인.', true);
  if (doc.broken) return textResult('저장된 상표 출원 결과 형식 오류 — 미확인.', true);
  const q = String(args.company ?? '').trim();
  const name = String(args.name ?? '').trim();
  const cls = String(args.class ?? '').trim().padStart(2, '0');
  const days = clampInt(args.days, 1, 120, 30);
  const limit = clampInt(args.limit, 1, 80, 25);
  const all = args.show_all === true || args.show_all === 'true';
  const from = new Date(ctx.now.getTime() + KST_MS - days * 86400000).toISOString().slice(0, 10);
  const checks = doc.checks ?? [];
  const ok = checks.filter((c) => c.status === 'ok');
  const waiting = checks.filter((c) => c.status === 'waiting');
  const bad = checks.filter((c) => !['ok', 'waiting'].includes(c.status));
  const kip = doc.kipris ?? {};
  // 12-12: 주 1회(월) 감시 — 저장된 결과 뒤 GitHub 실행이 실패했으면 머리에(국회 법안·해외 특허와 같이)
  const runNote = await runFailNote(ctx, 'trademark-watch.yml', doc.generatedAt);
  const out = [`상표 출원(출입처 ${checks.length}곳 · 출원일 ${doc.window?.from ?? '?'}~${doc.window?.to ?? '?'}) · 확인 ${String(doc.generatedAt).slice(0, 16)}${ageNote(ctx, doc.generatedAt, 192, true)}`,
    runNote,
    `조회 정상 ${ok.length}/${checks.length}${waiting.length ? ` · 대기 ${waiting.length}곳(${[...new Set(waiting.map((c) => waitReason(c.reason)))].join(', ')}${waiting[0]?.until ? `, ${String(waiting[0].until).slice(0, 16)}부터 재시도` : ''})` : ''}`
      + `${bad.length ? ` · 미확인(0건 아님): ${bad.slice(0, 6).map((c) => `${c.source.replace('상표 ', '')}(${c.error ?? c.status})`).join(', ')}` : ''}`,
    doc.retry ? `평일 재시도 ${String(doc.retry.at).slice(5, 16)}: ${(doc.retry.companies ?? []).join(', ')} — 월요일에 실패·대기한 회사만 다시 조회(나머지는 월요일 결과)` : '',
    // 12-13: 상표 화면은 12-07 실행의 장부(전체 269/900)를, radar_health는 최신 장부(402/900)를 보여 줘 숫자가 달랐다 — 어느 실행 때 수인지 밝힌다
    kip.month ? `KIPRIS 호출 장부(${kip.month}${doc.generatedAt ? ` · ${String(doc.generatedAt).slice(5, 16).replace('T', ' ')} 상표 실행 때` : ''}): 상표 ${kip.groupUsed?.trademark ?? '?'}/${kip.groupLimits?.trademark ?? '?'} · 전체 ${kip.counted ?? '?'}/${kip.monthlyLimit ?? '?'} — 이 저장소가 센 수, 계정 실제 사용량 아님` : '',
    ...(doc.rules ?? []).map((r) => `규칙: ${r}`)].filter(Boolean);
  if (!doc.baselineSince) out.push('\n아직 기준선 없음(첫 성공 실행 전) — 새 출원 판단은 첫 성공 다음 주부터.');
  const unverified = checks.filter((c) => c.nameVerified === false && c.status === 'ok' && !c.rawTotal);
  if (unverified.length) out.push(`⚠ 출원인 이름 미확인 + 0건: ${unverified.map((c) => c.source.replace('상표 ', '')).join(', ')} — 이름 불일치일 수 있음(0건 아님)`);
  // KIPRIS 출원인 검색은 이름 일부만 같아도 돌려준다 — 다른 회사만 나온 곳은 그 회사 0건(11-02 영풍 → 영풍제약)
  const others = checks.filter((c) => c.status === 'ok' && !c.kept && c.otherApplicants && c.note);
  if (others.length) out.push(`이름 일부만 같은 다른 출원인만 나온 곳(이 회사 0건): ${others.map((c) => `${c.source.replace('상표 ', '')}(${String(c.note).replace(/^응답 \d+건은 이름 일부만 같은 다른 출원인\(|\) — 이 회사 출원 없음$/g, '')})`).join(', ')}`);

  const rows = foldFigurative((doc.filings ?? [])
    .filter((f) => all || f.isNew)
    .filter((f) => String(f.addedClassesAt ?? f.firstSeen ?? '').slice(0, 10) >= from || (all && String(f.applicationDate ?? '') >= from))
    .filter((f) => matches(q, f.company) && matches(name, f.title) && (!args.class || (f.classes ?? []).includes(cls))))
    .sort((a, b) => (a.tier ?? 'Z').localeCompare(b.tier ?? 'Z') || String(b.applicationDate).localeCompare(String(a.applicationDate)));
  out.push(`\n[${all ? '저장된 출원' : '새로 본 출원'} · 최근 ${days}일${q ? ` · ${q}` : ''}${name ? ` · 이름 "${name}"` : ''}${args.class ? ` · ${classLabel(cls)}` : ''}] ${rows.length}건(같은 날 같은 이름은 한 건)`);
  const cross = crossOfficeIndex(doc);
  for (const f of rows.slice(0, limit)) {
    const tag = f.isNew ? `[${f.tier ?? 'C'}${f.titleNew ? ' · 처음 보는 이름' : ''}${f.addedClassesAt ? ' · 상품류 추가' : ''}] ` : '';
    out.push(`- ${tag}${f.company}${f.related ? '(관련 기업)' : ''} · 「${f.title}」 · 출원 ${f.applicationDate}`);
    out.push(`   상품류: ${(f.classes ?? []).map(classLabel).join(', ') || '미기재'}${(f.coreClasses ?? []).length ? ` · 업종 핵심 ${f.coreClasses.join('·')}류` : ''} · 상태 ${(f.statuses ?? []).join('·') || '?'}`);
    out.push(`   출원번호 ${(f.applicationNumbers ?? []).slice(0, 6).join(', ')}${(f.applicationNumbers ?? []).length > 6 ? ` 외 ${f.applicationNumbers.length - 6}건` : ''} · 처음 본 날 ${String(f.firstSeen ?? '').slice(0, 10)}${f.applicants && !f.applicants.includes('|') ? '' : ` · 공동 출원인 ${f.applicants}`}${crossOfficeNote(f, 'KR', cross)}`);
  }
  if (rows.length > limit) out.push(`… 남은 ${rows.length - limit}건(company·name·class로 좁히기)`);
  if (!rows.length) out.push(waiting.length || bad.length ? '없음 — 다만 대기·실패한 회사는 미확인' : '없음');
  out.push(...euSection(doc.eu, { q, name, cls: args.class ? cls : '', all, from, limit, nowMs: ctx.now.getTime(), cross }));
  out.push(...euSection(doc.us, { q, name, cls: args.class ? cls : '', all, from, limit, office: 'US', nowMs: ctx.now.getTime(), cross }));
  out.push('\n검증 상태: KIPRIS 공개 출원 정보(자동 수집). 원문은 KIPRIS(kipris.or.kr)에서 출원번호로 조회 — 견본 이미지·지정상품 확인.');
  out.push('다음: 같은 이름 과거 출원(KIPRIS 상표명 검색) → news_check(상표명·회사명) → 회사에 "출원 사실과 용도(차명·서비스명·방어 출원)" 확인. 상표 출원만으로 출시·진출을 쓰지 않는다.');
  return textResult(out.join('\n'));
}

// 유럽 상표 출원(EUIPO Trademark Search) — trademark_watch.py가 같은 실행에서 'eu' 칸에 저장. 운영 검색이 막혀 있으면(403) 승인 대기로 보인다.
// 12-08: EUIPO가 운영 구독을 거절(메일) — 수집기는 EUIPO를 부르지 않고 Signa로만 읽는다(eu.blocked에 '운영 구독 거절').
// 11-09: 미국(USPTO)도 같은 모양(Signa 경유)으로 'us' 칸에 — office: 'US'
const OFFICE_TEXT = {
  EM: { title: '유럽 상표 출원(EUIPO)', short: '유럽', direct: 'EUIPO 직접 조회', check: 'EUIPO eSearch 원문(출원번호)',
    verify: 'EUIPO 공개 출원 정보', how: '원문은 EUIPO eSearch plus에서 출원번호로 조회 — 출원인(유럽 법인일 수 있음)·지정상품 확인. 마드리드 지정의 출원일은 유럽 지정일이다.' },
  US: { title: '미국 상표 출원(USPTO · Signa 경유)', short: '미국', direct: 'USPTO 직접 API(ID.me 인증 실패)', check: 'USPTO TSDR 원문(일련번호)',
    verify: 'USPTO 공개 출원 정보', how: '원문은 USPTO TSDR에서 일련번호로 조회 — 출원인(미국 법인일 수 있음)·지정상품·출원 근거(사용·사용 의사) 확인. 마드리드 지정(79로 시작)의 출원일은 미국 지정일이다.' },
};
// 미국 출원 근거(Signa filing_bases, 출원 때 적은 것 — 1(b)가 나중에 사용 진술서를 내도 '사용 의사'로 남는다). EUIPO는 근거를 공개하지 않는다
// 12-20 화면: 글자 없는 도형 상표(현대차)와 금호타이어 'MARSHAL …'에도 '아직 안 쓰는 이름'이 붙었다 — 1B는 미국에서 쓰기 전에 낸 출원일 뿐
const BASIS_KO = { intent_to_use: '사용 의사(1B) — 미국에서 이 상표를 쓰기 전 출원', use_in_commerce: '사용 중(1A)', foreign_application: '외국 출원 우선권(44D)', foreign_registration: '외국 등록 기초(44E)', madrid_extension: '마드리드 지정(66A)' };
// 마드리드 지정 줄(Signa, 탐침 230): '출원일' 칸은 이 관청을 지정한 날이다. 국제등록일이 1년 넘게 앞이면 예전 국제등록에 이 관청을 나중에 지정한 것 —
// 새 이름이 아닐 수 있다(탐침에서 출원인 이름에 'POSCO'가 든 유럽 지정 2026-07-22 줄의 국제등록일이 2019-06-24였다).
// 12-08 Signa 답장: 미국 줄의 registration_date는 국제등록일이 아니라 USPTO 등록일 — 수집기가 usRegistered로 따로 두고, 미국 줄의 국제등록일은
// 같은 국제등록 번호의 유럽 지정 줄에서 채운다(ir.registeredFrom 'EM').
export const irNote = (f) => {
  const ir = f.ir;
  const us = f.usRegistered ? ` · 미국 등록 ${f.usRegistered}` : '';
  if (!ir) return us;
  const gap = ir.registered && f.applicationDate ? (Date.parse(f.applicationDate) - Date.parse(ir.registered)) / 86400000 : null;
  const where = [ir.number ? `IR ${ir.number}` : '', ir.registered && ir.registeredFrom === 'EM' ? '유럽 지정 줄 기준' : ''].filter(Boolean).join(', ');
  return ` · 국제등록${ir.registered ? ` ${ir.registered}` : '일 미확인'}${where ? `(${where})` : ''}${gap !== null && gap > 365 ? ' — 예전 국제등록에 이 관청을 나중에 지정한 것(새 이름이 아닐 수 있음)' : ''}${us}`;
};
export const basisNote = (f) => ((f.basis ?? []).length ? ` · 출원 근거 ${f.basis.map((b) => BASIS_KO[b] ?? b).join('·')}` : '');
// 11-17 기자 결정('전부 추천대로'): 지정상품 첫 줄(Signa 목록 줄의 goods_services_text — 업종 핵심 상품류 먼저). 원문은 상표청에서 확인
export const goodsNote = (f) => {
  const goods = (f.goods ?? []).filter((g) => g && g.text);
  if (!goods.length) return '';
  const core = new Set((f.coreClasses ?? []).map(Number));
  const g = goods.find((x) => core.has(Number(x.class))) ?? goods[0];
  const text = String(g.text).replace(/\s+/g, ' ').trim();
  return ` · 지정상품(${String(g.class).padStart(2, '0')}류) ${text.length > 140 ? `${text.slice(0, 139)}…` : text}`;
};
const kstShort = (t) => (Number.isFinite(Date.parse(t)) ? `${new Date(Date.parse(t) + 9 * 3600000).toISOString().slice(5, 16).replace('T', ' ')} KST` : String(t));
// 유럽·미국 줄도 같은 회사·같은 이름(대소문자 무시)·같은 출원일은 한 줄로(11-22 화면: 'GENESIS MAGMA' 상품류 9개가 9줄, 'Hyundai Essential Parts'가 4줄 —
// 새로 본 유럽·미국 출원 각 18건 중 대부분). 등급은 가장 높은 줄, 상품류는 합치고 출원번호는 '외 N건'. 지정상품 발췌는 맨 앞 줄(가장 높은 등급) 것
const TIER_RANK = { A: 0, B: 1, C: 2 };
export function groupSameName(rows) {
  const groups = new Map();
  for (const f of rows) {
    const k = `${f.company}|${String(f.title ?? '').trim().toLowerCase()}|${f.applicationDate ?? ''}`;
    if (!groups.has(k)) groups.set(k, []);
    groups.get(k).push(f);
  }
  return [...groups.values()].map((fs) => {
    if (fs.length === 1) return fs[0];
    const best = [...fs].sort((a, b) => (TIER_RANK[a.tier] ?? 3) - (TIER_RANK[b.tier] ?? 3))[0];
    // 12-12: 수집기는 같은 이름을 상품류마다 한 줄씩 받아 '처음 보는 이름'을 첫 줄에만 붙이고 등급(B=처음 보는 이름+핵심 상품류)도 줄마다 매긴다.
    // 그래서 첫 줄이 비핵심 상품류(35류)면 묶음 전체가 C로 떴다(12-11 화면: 유럽 「Hyundai Essential Parts」 04·12·35·37류 '[C · 처음 보는 이름]',
    // 같은 출원 미국은 B). 묶음에서 처음 보는 이름과 핵심 상품류가 함께 있으면 B로 본다
    const tier = TIER_RANK[best.tier] <= 1 || !fs.some((f) => f.titleNew) || !fs.some((f) => (f.coreClasses ?? []).length) ? best.tier : 'B';
    return { ...best, tier, classes: [...new Set(fs.flatMap((f) => f.classes ?? []))].sort(), titleNew: fs.some((f) => f.titleNew), isNew: fs.some((f) => f.isNew),
      moreNumbers: fs.filter((f) => f !== best).map((f) => f.applicationNumber) };
  });
}

// 12-12: 같은 회사가 같은 이름을 다른 관청(국내·유럽·미국)에도 낸 줄 — 한 나라 출원보다 브랜드 준비 신호가 세다(12-12 화면: 'Hyundai Essential Parts'·
// 'Essential by Hyundai'가 유럽·미국에 같은 날 11-30, 현대차 도형 상표가 국내 11-24·유럽 12-03에 같은 상품류 10개로). 글자 없는 도형은 이름이 없어
// 같은 상품류 묶음(3개 이상)이 똑같을 때만 잇고 '같은 도형인지 견본 확인'을 붙인다. 출원 사실만 — 같은 상표인지는 원문 견본·지정상품으로
const OFFICE_KO = { KR: '국내', EM: '유럽', US: '미국' };
const isFigure = (t) => String(t ?? '').startsWith(FIGURE) || /^\(?\s*figurative\s*\)?$/i.test(String(t ?? '').trim());
// 12-20 화면: 유럽·미국 도형 상표가 '「(FIGURATIVE)」'로 떠 이름처럼 읽혔다(국내는 '(문자 없는 도형 상표)'). 글자 없는 도형은 같은 말로 적고,
// 같은 날 여러 건으로 묶였으면 다른 도형일 수 있다고 붙인다(묶음은 이름이 같아서가 아니라 이름이 없어서 생긴 것)
export const markName = (f) => (isFigure(f.title) && !String(f.title ?? '').startsWith(FIGURE)
  ? `${FIGURE}${(f.moreNumbers ?? []).length ? ' — 같은 날 여러 건, 같은 도형인지 견본 확인' : ''}` : f.title);
export const crossKey = (f) => {
  if (isFigure(f.title)) {
    const cls = [...new Set((f.classes ?? []).map((c) => String(c).padStart(2, '0')))].sort();
    return cls.length >= 3 ? `${f.company}|도형|${cls.join(',')}` : '';
  }
  const t = String(f.title ?? '').toLowerCase().replace(/[^0-9a-z가-힣]+/g, '');
  return t.length >= 3 ? `${f.company}|${t}` : '';
};
export function crossOfficeIndex(doc) {
  const idx = new Map();
  const add = (office, rows) => {
    for (const f of rows) {
      const k = crossKey(f);
      if (!k) continue;
      if (!idx.has(k)) idx.set(k, []);
      idx.get(k).push({ office, date: String(f.applicationDate ?? '') });
    }
  };
  add('KR', foldFigurative(doc?.filings ?? []));
  add('EM', groupSameName(doc?.eu?.filings ?? []));
  add('US', groupSameName(doc?.us?.filings ?? []));
  return idx;
}
export function crossOfficeNote(f, office, idx) {
  const k = crossKey(f);
  const others = k ? (idx?.get(k) ?? []).filter((x) => x.office !== office) : [];
  if (!others.length) return '';
  const seen = [...new Map(others.map((x) => [`${x.office}|${x.date}`, x])).values()]
    .sort((a, b) => a.date.localeCompare(b.date)).map((x) => `${OFFICE_KO[x.office]} ${x.date || '출원일 ?'}`);
  return isFigure(f.title) ? ` · 같은 상품류 도형 상표를 다른 관청에도: ${seen.join('·')}(같은 도형인지 견본 확인)`
    : ` · 같은 이름을 다른 관청에도: ${seen.join('·')}`;
}

function euSection(eu, { q, name, cls, all, from, limit, office = 'EM', nowMs = Date.now(), cross = null }) {
  if (!eu) return [];
  const T = OFFICE_TEXT[office] ?? OFFICE_TEXT.EM;
  const checks = eu.checks ?? [];
  const ok = checks.filter((c) => c.status === 'ok');
  const out = [`\n[${T.title} · 출원일 ${eu.window?.from ?? '?'}~${eu.window?.to ?? '?'} · 확인 ${String(eu.generatedAt ?? '').slice(0, 16)}] 조회 정상 ${ok.length}/${checks.length}`];
  // 11-09: EUIPO 운영 검색이 막힌 동안 Signa(2차 원천)로 대신 읽는다 — 원천을 밝히고 원문 확인을 붙인다
  const viaSigna = ok.filter((c) => c.via === 'signa' && !c.carried).length;
  const carried = ok.filter((c) => c.carried);
  // 12-08: EUIPO 운영 구독 거절 — 수집기가 blocked에 '운영 구독 거절(12-08 EUIPO 메일) — 다시 신청 안 함'을 남긴다
  const rejected = /거절/.test(eu.blocked ?? '');
  if (eu.provider === 'signa') {
    out.push(`원천: ${T.direct}${office === 'EM' ? `는 ${rejected ? String(eu.blocked).replace(/ — .*$/, '') : eu.blocked ? '구독 승인 대기' : '쓸 수 없음'}` : '는 막힘'} — ${eu.providerNote ?? 'Signa(2차 원천)'}로 ${office === 'EM' ? '대신 ' : ''}읽음 ${viaSigna}곳`
      + `${carried.length ? ` · 크레딧 아끼려 이번 주 안 물음 ${carried.length}곳(직전 결과)` : ''}`
      + `${eu.signaCreditsLeft != null ? ` · 남은 크레딧 ${eu.signaCreditsLeft}` : ''} — 2차 자료라 기사 전 ${T.check} 확인`);
    // 11-14(Signa 답장): 출원인 id 목록 한 번 조회로 전 회사를 본다(평일 매일). Signa가 이 관청 자료를 마지막으로 맞춘 때가 이틀 넘게 지났으면 새 출원 0건은 미확인
    const ids = Object.values(eu.ownerIds ?? {}).filter((m) => m && Object.keys(m).length).length;
    // 지연은 우리 확인 시각(generatedAt) 기준으로 잰다 — 지금 기준이면 주말·월요일 아침마다(마지막 확인 금요일) Signa가 늦은 것처럼 떴다
    // (11-23 06:31 화면: 'Signa가 EUIPO 자료를 마지막으로 맞춘 때 11-19 16:05 KST (⚠ 86시간 전…)' — 11-20 07:11 확인 때는 15시간 전 자료).
    // 확인 자체가 오래된 것은 머리줄 '확인' 시각과 원천 상태(radar_today)가 알린다
    const checkedMs = Date.parse(eu.generatedAt ?? '');
    const syncH = eu.providerSyncedAt ? ((Number.isFinite(checkedMs) ? checkedMs : nowMs) - Date.parse(eu.providerSyncedAt)) / 3600000 : null;
    if (ids || eu.providerSyncedAt) out.push(`조회 방식: 출원인 id를 모은 회사 ${ids}곳은 목록 한 번 조회(평일 매일)${eu.list ? ` — 이번 ${eu.list.combined ? '유럽·미국 한 요청 ' : ''}${eu.list.pages}쪽 ${eu.list.rows}줄${eu.list.updatedSince ? `(${eu.list.updatedSince} 이후 Signa가 넣거나 고친 줄만)` : '(출원일 창 전체)'}${eu.list.truncated ? ' · ⚠ 쪽 한도로 덜 읽음' : ''}${eu.list.error ? ` · ⚠ 목록 조회 실패(${eu.list.error}) — 미확인` : ''}` : ''}`
      + `${eu.providerSyncedAt ? ` · Signa가 ${office === 'EM' ? 'EUIPO' : 'USPTO'} 자료를 마지막으로 맞춘 때 ${kstShort(eu.providerSyncedAt)}${Number.isFinite(syncH) && syncH > 48 ? ` (⚠ 확인 시각에 이미 ${Math.round(syncH)}시간 지난 자료 — 그 뒤 출원은 미확인)` : ''}` : ''}`);
  } else if (rejected) out.push(`막힘: EUIPO ${eu.blocked} · Signa로도 못 읽음(0건이 아니라 미확인)`);
  else if (eu.blocked) out.push(`대기: ${eu.blocked} — EUIPO 개발자 포털에서 앱 구독 상태 확인(0건이 아니라 미확인)`);
  const waitingEu = checks.filter((c) => c.status === 'waiting');
  const bad = checks.filter((c) => !['ok', 'waiting'].includes(c.status));
  if (bad.length) out.push(`미확인(0건 아님): ${bad.slice(0, 6).map((c) => `${c.company}(${c.error ?? c.status})`).join(', ')}`);
  if (eu.provider === 'signa' && waitingEu.length) out.push(`미확인(0건 아님): ${waitingEu.slice(0, 6).map((c) => `${c.company}(${c.reason ?? '대기'})`).join(', ')}`);
  // 12-08: 평일 목록 조회(updated_at_gte)의 rawTotal은 '그날 이후 Signa가 넣거나 고친 줄 수'라 0이어도 창 안 출원이 있다
  // (12-08 화면: 미국 '출원일 창 안 0건: 현대자동차 …' 바로 아래 현대차 새 출원 B 2건). 저장된 출원 중 출원일이 창 안인 줄이 있는 회사는 뺀다
  const winFrom = String(eu.window?.from ?? '');
  const inWindow = new Set((eu.filings ?? []).filter((f) => winFrom && String(f.applicationDate ?? '') >= winFrom).map((f) => f.company));
  const zero = ok.filter((c) => !c.rawTotal && !inWindow.has(c.company));
  // 11-10: Signa는 이름을 넓게 맞춰 0건이면 이름 문제보다 '창 안 출원 없음'인 경우가 많다(11-09 탐침: 2년 출원이 잡힌 곳도 120일 안엔 0)
  if (zero.length) out.push(eu.provider === 'signa'
    ? `출원일 창 안 0건: ${zero.map((c) => c.company).join(', ')} — 이름은 11-09 탐침으로 확인(2년 안 출원이 있던 곳은 최근 출원이 없는 것, 0건 확정은 아님)`
    : `검색 0건(영문 출원인 이름 형식 확인): ${zero.map((c) => c.company).join(', ')}`);
  const rows = groupSameName((eu.filings ?? []).filter((f) => all || f.isNew)
    .filter((f) => String(f.firstSeen ?? '').slice(0, 10) >= from || (all && String(f.applicationDate ?? '') >= from))
    .filter((f) => matches(q, f.company) && matches(name, f.title) && (!cls || (f.classes ?? []).includes(cls))))
    .sort((a, b) => (a.tier ?? 'Z').localeCompare(b.tier ?? 'Z') || String(b.applicationDate).localeCompare(String(a.applicationDate)));
  out.push(`[${all ? `저장된 ${T.short} 출원` : `새로 본 ${T.short} 출원`}] ${rows.length}건`);
  for (const f of rows.slice(0, limit)) {
    out.push(`- ${f.isNew ? `[${f.tier ?? 'C'}${f.titleNew ? ' · 처음 보는 이름' : ''}] ` : ''}${f.company} · 「${markName(f)}」 · 출원 ${f.applicationDate || '?'} · ${(f.classes ?? []).map(classLabel).join(', ') || '상품류 미기재'}`
      + ` · 출원번호 ${f.applicationNumber}${(f.moreNumbers ?? []).length ? ` 외 ${f.moreNumbers.length}건(상품류마다 출원)` : ''}${f.route ? `(${f.route})` : ''} · 출원인 ${(f.applicants ?? []).join(' | ') || '?'} · 상태 ${f.status ?? '?'}${basisNote(f)}${irNote(f)}${crossOfficeNote(f, office, cross)}${goodsNote(f)}${f.via === 'signa' ? ' · Signa' : ''}`);
  }
  if (!rows.length) out.push((eu.blocked && eu.provider !== 'signa') || bad.length || waitingEu.length ? '없음 — 다만 대기·실패한 회사는 미확인' : '없음');
  // 12-13 화면: '[새로 본 유럽 출원] 6건' 아래 5줄만 나오고 남은 수가 없었다(미국도 같음) — 국내 칸처럼 남은 수를 밝힌다
  if (rows.length > limit) out.push(`… 남은 ${rows.length - limit}건(company·name·class로 좁히기)`);
  out.push(`검증 상태: ${T.verify}(자동 수집${eu.provider === 'signa' ? ', Signa 2차 자료 — 불완전·부정확할 수 있음' : ''}). ${T.how}`);
  return out;
}
