// 출입처 유럽(EP)·국제(WO)·미국(US, 12-18) 특허 공개(EPO OPS 3.2, epo_ops_watch.py 주 1회 토 06:40). 저장된 결과만 읽는다 — 여기서 EPO를 부르지 않는다.
// EPO OPS 약관 3.2: 자료 그 자체를 공개하지 않는다 — 기자 전용 연결(private)에서만 보인다.
import { ageNote, readFeed } from './screen.mjs';
import { runFailNote } from './gh_runs.mjs';
import { clampInt, hasQuery, textResult } from './common.mjs';

const KST_MS = 9 * 3600000;
const has = (q, ...fields) => !q || fields.some((f) => hasQuery(f, q));
const KIND = { EP: '유럽특허(EP) 공개', WO: '국제특허(PCT·WO) 공개', US: '미국특허(US) 공개' };
// 12-13 화면: 'EPO 서버 신호(마지막 응답): overloaded · 검색 green' — EPO 응답 머리(X-Throttling-Control)의 영어 그대로였다.
// 서버 상태 idle·busy·overloaded, 서비스 신호 green(여유)·yellow·red(제한)·black(차단) — 기자가 읽는 말로(모르는 값은 그대로)
const EPO_STATE = { idle: '한가', busy: '바쁨', overloaded: '과부하' };
const EPO_LIGHT = { green: '여유', yellow: '느려짐', red: '제한', black: '차단' };
const epoKo = (t) => String(t).replace(/\b(idle|busy|overloaded|green|yellow|red|black)\b/g, (w) => EPO_STATE[w] ?? EPO_LIGHT[w]);
// IPC 앞 네 자리만 — 기자가 '무슨 기술인지' 가늠하는 정도. 정확한 분류명은 원문에서.
const IPC = {
  B60L: '전기차 동력·충전', B60K: '차량 동력 배치', B60W: '차량 통합 제어', B62D: '차체·조향', B60R: '차량 전기·안전 장치', B60H: '차량 공조',
  B60C: '타이어', B60T: '제동', F16H: '변속기·기어', H01M: '전지', H01G: '축전기', H01B: '케이블·도체', H01F: '변압기·코일',
  H01H: '개폐기', H02J: '전력 계통·충전', H02M: '전력 변환', H02K: '전동기', H02B: '배전반', C21D: '강 열처리', C22C: '합금', C22B: '금속 제련',
  C21C: '제강', B21B: '압연', C08L: '고분자 조성물', C08F: '고분자 중합', C08K: '고분자 첨가제', C08J: '고분자 가공', C10G: '석유 정제',
  C07C: '유기 화합물', B01J: '촉매', C01B: '비금속 화합물', C01G: '금속 화합물(전구체)', G06N: 'AI·학습', G06Q: '사업 방법', G05D: '자율 제어',
  G01R: '전기 측정', B25J: '로봇', F01D: '터빈', G21C: '원자로', F02C: '가스터빈', C25B: '전기분해(수소)', H01L: '반도체',
  // 12-12 실제 공개에 자주 나오는데 풀이가 없던 분류(IPC 소분류 이름 기준)
  A62C: '소화·방화', A62D: '소화 약제·유해물 방호', G01S: '레이더·라이다 측위', H04N: '영상 통신·부호화', H04L: '디지털 통신',
  H04W: '무선 통신망', H05K: '회로기판·전자기기 외함', C09D: '도료·코팅제', C09K: '기능성 소재(액정·발광 등)', G02F: '광 제어 소자(액정 등)',
  B64C: '항공기', F17C: '고압가스 용기·충전', H10K: '유기 전자 소자', H10F: '태양전지·광 반도체', H02S: '태양광 발전',
  C07D: '헤테로고리 화합물', C07F: '유기금속 등 화합물', C01D: '알칼리금속 화합물(리튬 등)', C23C: '코팅·증착', G06T: '영상 처리',
  G06F: '데이터 처리', G01N: '재료 분석', B60Q: '차량 조명·신호', H01Q: '안테나', F16K: '밸브', B32B: '적층체', C08G: '고분자(축합 중합)',
  F28D: '열교환기', F28F: '열교환기',
};
const ipcLabel = (code) => {
  const k = String(code ?? '').slice(0, 4);
  return IPC[k] ? `${code}(${IPC[k]})` : code;
};

// 12-26: 한국 디자인 출원번호(30-YYYY-NNNNNNN) — 스크립트 epo_ops_watch.kr_application이 DOCDB KR…F를 30…으로 바꾼다
export const isKrDesign = (app) => /^30\d{11}$/.test(String(app ?? ''));

// 12-12: EPO 서지는 우선권 주장이 없는 출원도 제 출원(같은 관청·같은 출원일)을 우선권 칸에 적는다 — 그때는 '외국 출원 우선권'이 아니라
// 그 관청에 처음 낸 출원이다(12-12 화면: 현대차·기아·GRZ TECH 「AUTOMATIC REGENERATION SETUP…」 EP 출원 2025-06-02, 우선권 EP…(2025-06-02))
// 12-20: 재시도가 출입처 전부를 다시 물었을 때도 '나머지 회사는 직전 결과'라고 적혀(25곳 전부 나열), 남은 회사가 있는 것처럼 읽혔다
// (화면: '조회 정상 1/25 · 대기 24곳' 아래 재시도 줄에 25곳). 전부면 그렇게 적는다
export function retryLine(retry, checks) {
  if (!retry) return '';
  const cos = retry.companies ?? [];
  const every = (checks ?? []).length > 0 && (checks ?? []).every((c) => cos.includes(c.company));
  return `재시도 ${String(retry.at).slice(5, 16)}: ${every ? `출입처 ${cos.length}곳 전부 다시 조회` : `${cos.join(', ')} — 나머지 회사는 직전 결과`}`;
}

// 12-20: EPO가 연속 두 번 거절하면(403·검색 black) 그 주말 남은 재시도는 쉰다(epo_ops_watch.py ROBOT_PAUSE). 일요일 06:40이 마지막 재시도 칸이라
// 그 뒤 결과에 '같은 주말 재시도 칸에 다시'라고 쓰면 아직 남은 조회가 있는 것처럼 읽힌다(12-20 화면). 다음 EPO 조회를 결과에 맞게 적는다.
// 'robot' 기록 전 결과는 멈춘 까닭이 403·검색 black이면 1번으로 친다(파이썬과 같은 규칙).
export function robotStreak(doc) {
  const r = doc?.robot;
  if (r && typeof r === 'object') return Number(r.streak) || 0;
  return /RobotDetected|HTTP 403|검색 black/.test(String(doc?.throttle?.stopped ?? '')) ? 1 : 0;
}

export function nextEpoNote(doc) {
  const n = robotStreak(doc);
  if (n >= 2) {
    const since = String(doc?.robot?.since ?? doc?.generatedAt ?? '?').slice(5, 16).replace('T', ' ');
    return `EPO 거절 연속 ${n}번(${since} 실행부터) — 같은 주말 남은 재시도는 쉬고 다음 정기 칸(토 06:40)에 전체 한 번`;
  }
  const ms = Date.parse(String(doc?.generatedAt ?? ''));
  if (Number.isFinite(ms) && new Date(ms + KST_MS).getUTCDay() === 0) return '이번 주말 재시도 칸은 끝 — 다음 정기 칸(토 06:40)에 전체 다시';
  return '같은 주말 재시도 칸(토 14:40·일 06:40)에 그 회사만 다시';
}

export function ownFilingOnly(f) {
  const prios = f?.priorities ?? (f?.priority ? [f.priority] : []);
  return prios.length > 0 && prios.every((p) => (p.country ?? String(p.number ?? '').slice(0, 2)) === f.country && p.date && p.date === f.applicationDate);
}
const OFFICE_KO = { EP: '유럽특허청(EP)', WO: '국제출원(PCT)', US: '미국 특허청(US)' };
export const ownFilingNote = (f) => `우선권 주장 없이 ${OFFICE_KO[f.country] ?? f.country}에 처음 낸 출원(우선권 칸은 제 출원)`;

// 12-20 화면: 미국(US) 미확인이 25곳인데 앞 6곳만 이름이 나오고 나머지 19곳은 말없이 잘렸다 — 0건으로 읽힐 수 있다.
// 이유가 모두 같으면 이유를 한 번만, 6곳 넘으면 '외 N곳'을 붙인다.
export function unconfirmedNote(rows, reasonOf) {
  if (!rows.length) return '';
  const reasons = [...new Set(rows.map(reasonOf))];
  const names = (f) => `${rows.slice(0, 6).map(f).join(', ')}${rows.length > 6 ? ` 외 ${rows.length - 6}곳` : ''}`;
  return reasons.length === 1
    ? ` · 미확인(0건 아님) ${rows.length}곳 — ${reasons[0]}: ${names((c) => c.company)}`
    : ` · 미확인(0건 아님) ${rows.length}곳: ${names((c) => `${c.company}(${reasonOf(c)})`)}`;
}

export async function patentsAbroad(ctx, args) {
  const doc = await readFeed(ctx, 'epo-patents');
  if (!doc) return textResult('해외 특허 공개(EPO OPS) 감시 결과가 아직 없음 — 첫 정기 실행(토 06:40)과 GitHub Secrets(EPO_OPS_KEY·EPO_OPS_SECRET·MCP_ACCESS_TOKEN)를 확인. 0건이 아니라 미확인.', true);
  if (doc.broken) return textResult('저장된 해외 특허 공개 결과 형식 오류 — 미확인.', true);
  const q = String(args.company ?? '').trim();
  const word = String(args.query ?? '').trim();
  const office = String(args.office ?? '').trim().toUpperCase();
  const days = clampInt(args.days, 1, 200, 30);
  const limit = clampInt(args.limit, 1, 80, 25);
  const all = args.show_all === true || args.show_all === 'true';
  const link = String(args.link ?? '').trim();
  const from = new Date(ctx.now.getTime() + KST_MS - days * 86400000).toISOString().slice(0, 10);
  const checks = doc.checks ?? [];
  const ok = checks.filter((c) => c.status === 'ok');
  const waiting = checks.filter((c) => c.status === 'waiting');
  const bad = checks.filter((c) => !['ok', 'waiting'].includes(c.status));
  const th = doc.throttle ?? {};
  // 12-12: 주 1회 감시는 한 번 실패가 한 주 공백인데, 저장된 결과 머리만으로는 그 뒤 실패를 몰랐다
  const runNote = await runFailNote(ctx, 'epo-ops-watch.yml', doc.generatedAt);
  const out = [`해외 특허 공개(유럽 EP·국제 WO·미국 US · EPO OPS) · 출입처 ${checks.length}곳 · 확인 ${String(doc.generatedAt).slice(0, 16)}${ageNote(ctx, doc.generatedAt, 192, true)}`,
    runNote,
    `조회 정상 ${ok.length}/${checks.length}${waiting.length ? ` · 대기 ${waiting.length}곳(${[...new Set(waiting.map((c) => c.reason))].join(', ')}) — ${nextEpoNote(doc)}` : ''}`
      + unconfirmedNote(bad, (c) => c.error ?? c.status),
    th.state || th.search ? `EPO 서버 신호(마지막 응답): ${EPO_STATE[th.state] ?? th.state ?? '?'} · 검색 ${EPO_LIGHT[th.search] ?? th.search ?? '?'}${th.perMinute != null ? `(분당 ${th.perMinute})` : ''}${th.stopped ? ` · 멈춤: ${epoKo(th.stopped)}` : ''}` : '',
    retryLine(doc.retry, checks),
    `창: 공개일 기준 — 회사 첫 조회 ${doc.window?.firstDays ?? 120}일(기준선 — 공개일 지난 14일 안은 새 공개, 12-18부터), 이후 매주 최근 ${doc.window?.weeklyDays ?? 35}일을 겹쳐 읽음`,
    ...(doc.rules ?? []).map((r) => `규칙: ${r}`)].filter(Boolean);
  if (!doc.baselineSince) out.push('\n아직 기준선 없음(첫 성공 실행 전) — 새 공개 판단은 회사별 첫 성공 다음 실행부터.');
  const noted = ok.filter((c) => (c.otherApplicants ?? []).length);
  if (noted.length) out.push(`이름 낱말만 같은 다른 출원인(걸러 냄): ${noted.slice(0, 8).map((c) => `${c.company}(${c.otherApplicants.slice(0, 2).join(' / ')})`).join(', ')}`);
  // 12-18: 미국 공개(US)는 회사마다 따로 묻는다(21일 창·35일 보관) — 경쟁지 '美 특허 공개' 단독을 놓쳐서
  const us = doc.usChecks ?? [];
  if (us.length) {
    const uok = us.filter((c) => c.status === 'ok');
    const ubad = us.filter((c) => c.status !== 'ok');
    const ucut = uok.filter((c) => c.truncated);
    out.push(`미국(US) 공개: 조회 정상 ${uok.length}/${us.length} · 최근 ${doc.window?.usDays ?? 21}일 창 · ${doc.window?.usKeepDays ?? 35}일 보관`
      + `${uok.some((c) => c.baseline) ? ` · 이번이 기준선(공개일 지난 14일 밖은 새 공개로 안 셈): ${uok.filter((c) => c.baseline).map((c) => c.company).join(', ')}` : ''}`
      + unconfirmedNote(ubad, (c) => c.error ?? c.reason ?? c.status)
      + `${ucut.length ? ` · ⚠ 400건 넘어 앞 400건만: ${ucut.map((c) => `${c.company}(${c.total})`).join(', ')}` : ''}`);
  } else out.push('미국(US) 공개: 아직 조회 전(다음 정기 실행부터)');
  const cut = ok.filter((c) => c.truncated);
  if (cut.length) out.push(`⚠ 300건 넘어 앞 300건만 읽은 회사: ${cut.map((c) => `${c.company}(${c.total})`).join(', ')} — 나머지는 미확인`);
  const zero = ok.filter((c) => !c.total);
  if (zero.length) out.push(`조회 창 안 공개 0건: ${zero.map((c) => c.company).join(', ')} (조회는 정상 — 0건 확정은 아님, 색인 지연 가능)`);
  const kl = doc.krLinks;
  if (kl) out.push(`국내 공개 연결(저장된 공개 전체, ${String(kl.at ?? '').slice(5, 16).replace('T', ' ')}): 레이더 특허 감시(KIPRIS)와 이어짐 ${kl.linked ?? 0} · 국내 우선권이지만 레이더 창 밖 ${kl.krOutside ?? 0}${kl.krPct != null ? ` · 한국 특허청 PCT ${kl.krPct} · 다른 수리관청 PCT ${kl.pct ?? 0}` : ''} · 외국 출원 우선권 ${kl.abroad ?? 0} · 우선권 없음 ${kl.none ?? 0} (KIPRIS 감시 문서 ${kl.kiprisDocs ?? 0}건 — 최근 약 35일 공개라 이어지지 않은 것이 국내 미출원은 아님)`);
  if (doc.newFieldFrom) {
    const today = new Date(ctx.now.getTime() + KST_MS).toISOString().slice(0, 10);
    out.push(today >= doc.newFieldFrom ? `기술 분야 이력: ${doc.ipcHistorySince}부터(EP·WO·국내 공개 IPC) — 이력에 없던 분야는 '처음 보는 기술 분야'로 표시`
      : `기술 분야 이력: ${doc.ipcHistorySince}부터 쌓는 중 — ${doc.newFieldFrom}부터 '처음 보는 기술 분야' 표시(짧은 이력의 헛신호 막기)`);
  }

  const rows = (doc.filings ?? [])
    .filter((f) => all || f.isNew)
    .filter((f) => String(all ? f.date ?? f.firstSeen : f.firstSeen ?? '').slice(0, 10) >= from)
    // 12-13: 우선권은 날짜 차례로 — EPO 서지가 PCT를 먼저 적어(EP4851324A1: WO2024IB63283(2024-12-30), KR20230182690(2023-12-15)) 넷 이상이면 제일 먼저 낸 출원이 잘렸다
    .map((f) => ((f.priorities ?? []).length > 1 ? { ...f, priorities: [...f.priorities].sort((a, b) => String(a.date || '9999').localeCompare(String(b.date || '9999'))) } : f))
    .filter((f) => has(q, ...(f.companies ?? [])) && has(word, f.title, f.kr?.title, ...(f.ipc ?? []), ...(f.applicants ?? [])) && (!office || f.country === office))
    .filter((f) => !link || (link === 'kr' ? f.kr : link === 'abroad' ? f.priorityAbroad : link === 'new_field' ? f.newField : true))
    .sort((a, b) => String(b.date).localeCompare(String(a.date)) || String(a.id).localeCompare(String(b.id)));
  const headAt = out.length;
  out.push(`\n[${all ? '저장된 공개' : '새로 본 공개'} · 최근 ${days}일${q ? ` · ${q}` : ''}${word ? ` · "${word}"` : ''}${office ? ` · ${office}` : ''}] ${rows.length}건`);
  // 같은 패밀리(EP와 WO 등)는 한 묶음으로 보인다
  const fam = new Map();
  for (const f of rows) {
    const k = f.family ? `fam:${f.family}` : f.id;
    if (!fam.has(k)) fam.set(k, []);
    fam.get(k).push(f);
  }
  // 12-13: 머리는 공개 건수, 꼬리 '남은 N묶음'은 패밀리 수라 같은 패밀리(EP·WO)가 묶이면 두 수가 맞지 않았다 — 묶음 수를 머리에 함께
  if (fam.size !== rows.length) out[headAt] += ` · 같은 패밀리를 묶어 ${fam.size}묶음`;
  let shown = 0;
  for (const [, group] of fam) {
    if (shown >= limit) break;
    shown += 1;
    const f = group[0];
    const kr = group.find((g) => g.kr)?.kr;
    const newField = group.find((g) => g.newField)?.newField;
    const ids = group.map((g) => `${g.id}(${KIND[g.country] ?? g.country} ${g.date ?? '?'})`).join(' · ');
    const en = `「${f.title ?? '제목 없음'}」${f.titleLang && f.titleLang !== 'en' ? `(${f.titleLang})` : ''}`;
    const bz = group.find((g) => g.buzz)?.buzz;
    out.push(`- ${f.isNew ? '[새 공개] ' : ''}${newField ? '[처음 보는 기술 분야] ' : ''}${bz ? `[화제성: ${bz.topic}] ` : ''}${(f.companies ?? []).join('·')} · ${kr?.title ? `「${kr.title}」(국내 공개 제목) · 영문 ${en}` : en}`);
    out.push(`   ${ids} · 출원인 ${(f.applicants ?? []).filter((n) => !/^[A-Z0-9 ,.&()'-]+$/.test(n) || !(f.applicants ?? []).some((m) => m !== n && m.toUpperCase() === n)).slice(0, 4).join(' / ') || '?'}`);
    const prios = f.priorities ?? (f.priority ? [f.priority] : []);
    out.push(`   IPC ${ipcLabels(f.ipc) || '미기재'} · 출원 ${f.applicationDate ?? '?'}${prios.length ? ` · 우선권 ${prios.slice(0, 3).map((p) => `${p.number}(${p.date ?? '?'})`).join(', ')}` : ''} · 처음 본 날 ${String(f.firstSeen ?? '').slice(0, 10)}`);
    const krp = group.find((g) => g.krPriority)?.krPriority;
    const abroad = group.find((g) => g.priorityAbroad)?.priorityAbroad;
    const krPct = group.find((g) => g.krPct)?.krPct;
    const pct = group.find((g) => g.pctPriority)?.pctPriority;
    if (kr) out.push(`   국내 공개: ${kr.publicationNumber ?? '?'}(${kr.publicationDate ?? '?'}, ${kr.status ?? '공개'}) · 출원 ${kr.applicationNumber} — 레이더 특허 감시(KIPRIS)에도 있음${kr.company ? `(${kr.company})` : ''}`);
    // 12-26: 우선권이 한국 디자인 출원(30…, DOCDB KR…F)이면 레이더 특허 감시(특허·실용신안)에는 원래 없다 — 디자인 검색으로 안내
    else if (krp && isKrDesign(krp)) out.push(`   국내 디자인 출원 우선권 ${krp} — 레이더 특허 감시(KIPRIS 특허·실용신안) 밖: KIPRIS 디자인에서 출원번호로 확인(디자인은 등록 전 공개되지 않을 수 있음)`);
    else if (krp) out.push(`   국내 우선권 출원 ${krp} — 레이더 KIPRIS 창(최근 약 35일 공개) 밖: 국내 미공개이거나 더 일찍 공개 — KIPRIS에서 출원번호로 확인`);
    else if (krPct) out.push(`   우선권 ${krPct} — 한국 특허청에 낸 국제출원(PCT)이 먼저(국내 출원 여부는 Espacenet 패밀리·KIPRIS에서)`);
    else if (pct) out.push(`   우선권 ${pct.join(', ')} — 국제사무국 등에 낸 국제출원(PCT)이 먼저 — 국내 출원 여부·먼저 낸 곳 미확인`);
    else if (abroad && ownFilingOnly(group.find((g) => g.priorityAbroad))) out.push(`   ⚑ ${ownFilingNote(group.find((g) => g.priorityAbroad))} — 국내 출원이 없을 수 있음(해외 연구소·현지 공동 출원 등) — 회사 확인`);
    else if (abroad) out.push(`   ⚑ 외국 출원 우선권(${abroad.join('·')}) — 국내 출원 없이 해외에서 먼저 냈을 수 있음(해외 연구소 등) — 회사 확인`);
    // 12-13: 현대차·기아 수소 저장 특허의 공동 출원인 GRZ TECH SA(외부 회사)가 출원인 칸 넷째 자리 뒤로 묻혔다
    const outside = group.find((g) => g.outsideApplicants?.length)?.outsideApplicants;
    if (outside) out.push(`   ⚑ 출입처 밖 공동 출원인: ${outside.join(' / ')} — 공동 연구·기술 협력 단서(관계·계약은 회사 확인)`);
    if (newField) out.push(`   ⚑ 처음 보는 기술 분야: ${Object.entries(newField).map(([c, v]) => `${c} ${v.map(ipcLabel).join(', ')}`).join(' · ')} — 이 회사 EP·WO·국내 공개 이력(${doc.ipcHistorySince}부터)에 없던 IPC. 새 사업 단서일 뿐 진출 확정 아님`);
    out.push(`   원문: ${f.url}`);
  }
  if (fam.size > limit) out.push(`… 남은 ${fam.size - limit}묶음(company·query·office로 좁히기)`);
  if (!rows.length) out.push(waiting.length || bad.length ? '없음 — 다만 대기·실패한 회사는 미확인' : '없음');
  out.push('\n검증 상태: EPO OPS 서지(자동 수집). 원문은 Espacenet 링크에서 청구항·도면·패밀리(국내 KR 출원) 확인.');
  out.push('다음: 국내 공개가 이어진 것은 KIPRIS 원문(청구항)부터, 아니면 우선권 KR 번호로 KIPRIS 확인 → news_check(회사+기술 낱말, 한글 제목 낱말) → 회사에 "출원 사실과 적용 계획(양산·제품 연결 여부)" 확인. 공개만으로 개발 완료·양산을 쓰지 않는다.');
  return textResult(out.join('\n'));
}

// 12-12: 'H01M 10/052(전지), H01M 10/056(전지), H01M 10/0562(전지), …'처럼 같은 분류 풀이가 줄마다 되풀이됐다 —
// 앞 네 자리(분류)가 같은 부호는 'H01M 10/052·10/056(전지)'로 한 번만 풀이한다. 부호는 하나도 빼지 않는다.
export function ipcLabels(codes) {
  const groups = new Map();
  for (const code of codes ?? []) {
    const s = String(code ?? '').trim();
    if (!s) continue;
    const k = s.slice(0, 4);
    if (!groups.has(k)) groups.set(k, []);
    const rest = s.slice(4).trim();
    if (rest) groups.get(k).push(rest);
  }
  return [...groups].map(([k, rests]) => {
    const body = rests.length ? `${k} ${rests.join('·')}` : k;
    return IPC[k] ? `${body}(${IPC[k]})` : body;
  }).join(', ');
}
