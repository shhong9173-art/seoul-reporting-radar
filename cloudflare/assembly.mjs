// 국회 법안(열린국회정보 국회의원 발의법률안, 평일 08:40·17:40 수집). 저장된 결과만 읽는다.
import { ageNote, readFeed } from './screen.mjs';
import { clampInt, hasQuery, textResult } from './common.mjs';
import { runFailNote } from './gh_runs.mjs';

const KST_MS = 9 * 3600000;
const has = (q, ...fields) => !q || fields.some((f) => hasQuery(f, q));

// Same law, same day, same kind → one line (several lawmakers often file amendments to one law together).
// 12-01: 소관위가 같은 법 개정안 여럿을 위원장 대안으로 합친 날('소관위 처리(대안반영폐기)')도 한 줄 — radar_today B에 관세법 개정안
// 대안반영폐기가 문진석·최기상 두 줄로 떴다(같은 대안). 한 건뿐이면 예전 id(bills:종류|의안ID)를 그대로 쓴다(처리 장부와 이어지게).
const ALT_MERGED = /대안반영폐기/;
export function groupBillEvents(doc, { since = '', all = false } = {}) {
  const bills = new Map((doc?.bills ?? []).map((b) => [b.id, b]));
  const groups = new Map();
  for (const e of doc?.events ?? []) {
    if (!all && String(e.detectedAt ?? '') < since) continue;
    const b = bills.get(e.billId) ?? {};
    const byLaw = e.kind === '발의' || ALT_MERGED.test(String(e.kind ?? ''));
    const key = byLaw ? `${e.kind}|${e.law}|${e.date}` : `${e.kind}|${e.billId}`;
    const g = groups.get(key) ?? { id: `bills:${key}`, single: `bills:${e.kind}|${e.billId}`, kind: e.kind, law: e.law, date: e.date, core: e.core ?? null, detectedAt: e.detectedAt,
      leads: [], names: new Set(), urls: [], committee: b.committee ?? null, from: e.from ?? null, count: 0 };
    g.count += 1;
    if (g.count > 1 && (e.from ?? null) !== g.from) g.from = null;   // 직전 단계가 법안마다 다르면 적지 않는다
    if (e.lead && !g.leads.includes(e.lead)) g.leads.push(e.lead);
    if (b.name) g.names.add(b.name);
    if (b.url) g.urls.push(b.url);
    if (String(e.detectedAt) > String(g.detectedAt)) g.detectedAt = e.detectedAt;
    groups.set(key, g);
  }
  return [...groups.values()].map(({ single, ...g }) => ({ ...g, id: g.kind !== '발의' && g.count === 1 ? single : g.id, names: [...g.names] }));
}

// 행정 명칭·체제 정비만 하는 법안(11-27 B: 「전남광주통합특별시 설치에 따른 지방행정체제 개편 반영을 위한 원자력안전위원회 소관
// 2개 법률의 일부개정에 관한 법률안」 — 법 이름 바꾸기). 내용 개정이 아니라 참고(C). 보도 대조도 긴 정식 이름으로만 찾아 쓸모가 없었다.
const ADMIN_CLEANUP = /소관\s*\d+개\s*법률의\s*일부개정|지방행정체제\s*개편\s*반영|(?:특별시|특별자치도|특별자치시|광역시)\s*설치에\s*따른|명칭\s*변경(?:에\s*따른|을\s*반영)|용어\s*정비를\s*위한/;
export function adminCleanupBill(g) {
  return [g?.law, ...(g?.names ?? [])].some((x) => ADMIN_CLEANUP.test(String(x ?? '')));
}

export function billLine(g) {
  const who = g.leads.length ? ` — ${g.leads.slice(0, 4).join('·')}${g.leads.length > 4 ? ` 외 ${g.leads.length - 4}` : ''} 대표발의` : '';
  if (g.kind === '발의') return `법안 발의: ${g.names[0] ?? g.law}${g.count > 1 ? ` 등 ${g.count}건` : ''}${who}`;
  // 12-12: 소관위 단계에선 대안이 법사위로 가지만, 본회의 칸(PROC_DT)이 찬 '본회의 대안반영폐기'는 대안이 본회의에서 처리된 날 함께 정리된 것이다
  // (radar 12-02 관세법 2건 — '대안이 법사위로'는 이미 지난 단계라 틀린 안내였다).
  const merged = !ALT_MERGED.test(String(g.kind ?? '')) ? ''
    : /^본회의/.test(String(g.kind)) ? ' · 위원장 대안에 합쳐짐(대안이 본회의에서 처리된 날 함께 정리 — 대안 의결 결과·내용은 대안 원문)'
      : ' · 위원장 대안에 합쳐짐(대안이 법사위로 — 내용은 대안 원문)';
  return `법안 ${g.kind}: ${g.names[0] ?? g.law}${g.count > 1 ? ` 등 ${g.count}건` : ''}${g.from ? ` (직전 ${g.from})` : ''}${who}${merged}`;
}

export async function assemblyBills(ctx, args) {
  const doc = await readFeed(ctx, 'assembly-bills');
  if (!doc) return textResult('국회 법안 감시 결과가 아직 없음 — GitHub Secrets의 ASSEMBLY_API_KEY·MCP_ACCESS_TOKEN과 다음 정기 실행(평일 08:40·17:40)을 확인. 0건이 아니라 미확인.', true);
  if (doc.broken) return textResult('저장된 국회 법안 결과 형식 오류 — 미확인.', true);
  const q = String(args.law ?? '').trim();
  const days = clampInt(args.days, 1, 120, 14);
  const limit = clampInt(args.limit, 1, 80, 25);
  const coreOnly = !(args.include_related === true || args.include_related === 'true');
  const since = new Date(ctx.now.getTime() - days * 86400000).toISOString();
  const sinceDay = new Date(ctx.now.getTime() + KST_MS - days * 86400000).toISOString().slice(0, 10);
  const checks = doc.checks ?? [];
  const bad = checks.filter((c) => !['ok', 'unset'].includes(c.status));
  // 12-12: 토 08:40 실행이 열린국회정보 ConnectTimeout으로 실패(이전 결과 유지)했는데 머리는 금 17:40 결과의 'ok'만 — 다음 실행은 월요일
  const runNote = await runFailNote(ctx, 'assembly-bills.yml', doc.generatedAt);
  const out = [`국회 법안(국회의원 발의법률안 · 출입 업종) · 확인 ${String(doc.generatedAt).slice(0, 16)}${ageNote(ctx, doc.generatedAt)}`,
    ...(runNote ? [runNote] : []),
    checks.map((c) => `${c.source} ${c.status}${c.listed !== undefined ? ` ${c.listed}건 중 업종 ${c.kept}건` : ''}${c.checked !== undefined ? ` ${c.checked}/${c.tracked}건 재확인` : ''}${c.error ? `(${c.error})` : ''}`).join(' · '),
    ...(bad.length ? [`미확인(0건 아님): ${bad.map((c) => c.source).join(', ')}`] : []),
    ...(doc.rules ?? []).map((r) => `규칙: ${r}`)];
  if (!doc.baselineSince) out.push('\n아직 기준선 없음 — 첫 성공 실행 뒤부터 새 발의·단계 변화를 센다.');

  // 행정 명칭·체제 정비만 하는 법안(adminCleanupBill)은 출입처 직결 법 묶음에서 빼고 '관련까지 보기'에만(11-27)
  const ev = groupBillEvents(doc, { since }).filter((g) => (!coreOnly || (g.core && !adminCleanupBill(g))) && has(q, g.law, ...g.names, ...g.leads));
  const newOnes = ev.filter((g) => g.kind === '발의').sort((a, b) => String(b.date).localeCompare(String(a.date)));
  const moved = ev.filter((g) => g.kind !== '발의').sort((a, b) => String(b.date).localeCompare(String(a.date)));
  // 12-12 운영: 26묶음이라 적고 25줄만 보였다(limit 기본 25) — 보이는 수를 함께 적는다
  out.push(`\n[새 발의 · 최근 ${days}일${coreOnly ? ' · 출입처 직결 법(core)' : ''}] ${newOnes.length}묶음${newOnes.length > limit ? `(최근 ${limit}묶음만 보임 — limit=로 늘리기)` : ''}`);
  for (const g of newOnes.slice(0, limit)) {
    out.push(`- ${g.date} · ${g.core ? `[${g.core}] ` : ''}${billLine(g)}`);
    if (g.urls[0]) out.push(`   의안: ${g.urls[0]}${g.urls.length > 1 ? ` 외 ${g.urls.length - 1}` : ''}`);
  }
  if (!newOnes.length) out.push('없음');
  // 12-12 운영: 단계 변화 23건 중 20건이 위 새 발의를 그대로 되풀이한 '소관위 회부(직전 발의)'였다 — 회부는 발의 며칠 뒤 모든 법안이
  // 거치는 절차라(radar_today도 C) 한 줄로 접고, 상정·처리·법사위·본회의만 줄마다 보인다
  // 12-22 운영: 「소관위 회부 3건(… 의안 주소는 위 새 발의 줄): 관세법(임미애), 관세법(김남국), 자동차관리법(안태준)」인데 자동차관리법(안태준)은
  // 위 새 발의 줄에 없었다(발의를 기간 전에 잡음) — 위에 의안 주소가 보이는 회부만 접고, 나머지는 줄마다 의안 주소와 함께 보인다
  const shownUrls = new Set(newOnes.slice(0, limit).flatMap((g) => g.urls));
  const isReferral = (g) => g.kind === '소관위 회부';
  const referred = moved.filter((g) => isReferral(g) && g.urls.length && g.urls.every((u) => shownUrls.has(u)));
  const stepped = moved.filter((g) => !referred.includes(g));
  out.push(`\n[단계 변화 · 최근 ${days}일] ${moved.length}건${referred.length ? `(소관위 회부 ${referred.length}건은 맨 아래 한 줄)` : ''}`);
  for (const g of stepped.slice(0, limit)) {
    out.push(`- ${g.date} · ${g.core ? `[${g.core}] ` : ''}${billLine(g)}${g.committee ? ` · ${g.committee}` : ''}`);
    if (g.urls[0]) out.push(`   의안: ${g.urls[0]}`);
  }
  if (referred.length) {
    const names = referred.map((g) => `${g.law}(${g.leads[0] ?? '?'})`);
    out.push(`- 소관위 회부 ${referred.length}건(발의 며칠 뒤 모든 법안이 거치는 절차 — 의안 주소는 위 새 발의 줄): ${names.slice(0, 6).join(', ')}${names.length > 6 ? ` 외 ${names.length - 6}` : ''}`);
  }
  if (!moved.length) out.push('없음');

  const open = (doc.bills ?? []).filter((b) => (!coreOnly || b.core) && b.stageIndex > 0 && b.stageIndex < 7 && has(q, b.law, b.name, b.lead));
  if (open.length) {
    out.push(`\n[진행 중(소관위 회부 이후) · 단계별] ${open.length}건`);
    const byStage = {};
    for (const b of open) (byStage[b.stage] ??= []).push(b);
    for (const [stage, rows] of Object.entries(byStage)) {
      // 12-12 운영: '소관위 회부 66건: …, 석유 및 석유대체연료 사업법(전은수), …, 석유 및 석유대체연료 사업법(전은수)' — 같은 의원이 같은 법을 두 번
      // 고친 법안이 한 줄에 같은 이름으로 두 번 보였다. 같은 법·같은 대표발의자는 한 이름에 'N건'으로 묶는다
      const names = new Map();
      for (const b of rows) { const k = `${b.law}(${b.lead || '?'})`; names.set(k, (names.get(k) ?? 0) + 1); }
      const shown = [...names].map(([k, n]) => (n > 1 ? `${k} ${n}건` : k));
      out.push(`- ${stage} ${rows.length}건: ${shown.slice(0, 5).join(', ')}${shown.length > 5 ? ' …' : ''}`);
    }
  }
  const recent = (doc.bills ?? []).filter((b) => b.proposedOn >= sinceDay).length;
  // 12-12: 위 '새 발의' 묶음은 레이더가 잡은 날 기준(12-04 발의가 '최근 7일'에 15묶음으로) — 여기 수는 발의일 기준이라 수가 다르다는 걸 밝힌다
  out.push(`\n(저장된 업종 법안 ${doc.bills?.length ?? 0}건 · 발의일 기준 최근 ${days}일 ${recent}건(관련 낱말 포함 — 위 '새 발의'는 레이더가 잡은 날 기준이라 그 전 발의도 섞임)${coreOnly ? ' · 관련 낱말(C)까지 보려면 include_related=true' : ''})`);
  out.push('검증 상태: 열린국회정보 공개 의정 정보(자동 수집, 법안 이름으로 분류). 내용·출입처 영향은 의안 원문의 제안이유로 확인.');
  out.push('다음: 의안 링크에서 제안이유·주요내용 확인 → 대표발의 의원실·소관 부처 입장 → news_check(법안명·핵심 낱말) → 출입처에 영향 질의.');
  return textResult(out.join('\n'));
}
