// Judgments and the weekly quality review. A judgment is stored with what the item was when judged
// (watch, kind such as 'DART 채무보증', tier, '일상' flag) so the review can show which watches and filing types
// the reporter actually uses or kills. It only shows counts — weights and tier rules never change automatically.
import { storeOp, candidateFeedback, packageLinks } from './store.mjs';
import { itemIndex, WATCHES } from './digest.mjs';
import { clampInt, kstStamp, textResult } from './common.mjs';
import { readFeed, ageNote } from './screen.mjs';
import { beatOnly, leadSpan, reverseClip, reverseLeadText, reverseNumbersNote, reverseTallyLines } from './overseas.mjs';

const VERDICTS = ['씀', '킬', '보류', '봤음'];
const MIN_SAMPLE = 5;   // groups smaller than this get counts only, no "점검 후보" note
const KILL_SHARE = 0.6; // kill share at or above this (with enough items) is worth a look
const ALERT_MIN = 3;    // 즉시 알림 성적: 이 감시로 보낸 알림이 이만큼 넘어야 제안을 붙인다
// 기자가 이미 바꾼 알림·발제 기준(11-04~). 이 시각 앞 판정은 바뀐 기준의 성적이 아니라 따로 센다.
export const DECIDED = [
  { watch: '굴뚝 측정(공장 가동 신호)', since: '2026-11-04T05:13:00Z',
    rule: '즉시 알림·아침 발제는 〔즉시 알림 대상〕(다른 감시와 겹친 신호·배출구 절반 넘게 72시간 넘는 가동중지 신고)만' },
  // 11-08 기자: '굴뚝 측정 쓸데없는게 너무 많이 와' — 실시간 신호는 A 없음, 배출구 하나하나의 신호는 C, 즉시 알림 겹침은 공장 이름까지 맞을 때만
  { watch: '굴뚝 측정(공장 가동 신호)', since: '2026-11-08T07:00:00Z',
    rule: '실시간 신호는 A 없음·배출구 하나하나의 초과/멈춤/전환/빠짐은 C, 즉시 알림 겹침은 공장 이름까지 맞을 때만' },
];
// 같은 감시에 기준을 여러 번 바꿨으면 가장 최근 것
const decidedFor = (watch) => DECIDED.filter((x) => x.watch === watch).sort((a, b) => b.since.localeCompare(a.since))[0];
const topReasons = (rs, n = 2) => {
  const c = {};
  for (const r of rs.filter((x) => x.verdict === '킬')) c[r.reason || '사유 없음'] = (c[r.reason || '사유 없음'] ?? 0) + 1;
  return Object.entries(c).sort((a, b) => b[1] - a[1]).slice(0, n).map(([k, v]) => `'${String(k).slice(0, 40)}'(${v})`).join(', ');
};
// 킬이 몰린 묶음의 점검 문구: 이미 바꾼 기준이면 바뀐 뒤 판정만 보고, 아니면 사유와 함께 바꿀 안을 붙인다(바꾸는 건 기자).
function killNote(label, rs, killed, watch) {
  const d = decidedFor(watch);
  if (d) {
    const after = rs.filter((r) => String(r.created_at) >= d.since);
    const ak = after.filter((r) => r.verdict === '킬').length;
    if (after.length < MIN_SAMPLE) return `${label}: ${rs.length}개 중 킬 ${killed} — ${d.since.slice(5, 10)}에 기준을 이미 바꿈(${d.rule}) · 바뀐 뒤 판정 ${after.length}건(킬 ${ak})이라 아직 판단 안 함`;
    if (ak / after.length < KILL_SHARE) return `${label}: 바뀐 기준(${d.since.slice(5, 10)}) 뒤 판정 ${after.length}건 중 킬 ${ak} — 기준 변경 뒤 나아짐`;
    return `${label}: 바뀐 기준(${d.since.slice(5, 10)}) 뒤에도 ${after.length}건 중 킬 ${ak} — 더 좁힐지 점검 · 킬 사유 ${topReasons(after)}`;
  }
  // 11-21: 패키지 판정을 감시에 잇자 '무역구제 5개 중 킬 3'에 등급 내림 제안이 붙었다 — 그 묶음에 기자가 쓴 단독(씀)이 있다. 씀이 있는 묶음은 내림을 제안하지 않는다
  const wrote = rs.filter((r) => r.verdict === '씀').length;
  if (wrote) return `${label}: ${rs.length}개 중 킬 ${killed} · 씀 ${wrote} — 이 묶음에서 단독이 나왔다. 등급 내림은 제안하지 않음(킬 사유 ${topReasons(rs)}만 참고)`;
  return `${label}: ${rs.length}개 중 킬 ${killed} — 등급·문턱 점검 후보 · 킬 사유 ${topReasons(rs)} · 제안: 즉시 알림·아침 발제는 다른 감시와 겹칠 때만(굴뚝 11-04 방식) 또는 등급 한 단계 내림 — 바꿀지는 기자가 정함`;
}

// 즉시 알림 성적(11-04): 단독 후보 즉시 알림이 저장한 alert-YYYYMMDD 패키지의 '보낸 id:' 줄과 기자 판정을 맞춘다.
// id 안의 쉼표(배출구 '83,82')는 띄어쓰기가 없어 ', '로만 나눈다.
async function alertLines(ctx, days, judgedById, index) {
  let rows = [];
  try { ({ rows } = await storeOp(ctx, 'packages.list', {})); } catch { return []; }
  const from = new Date(ctx.now.getTime() + 9 * 3600000 - days * 86400000).toISOString().slice(0, 10).replaceAll('-', '');
  const names = (rows ?? []).filter((r) => /^alert-\d{8}$/.test(r.name) && r.name.slice(6) >= from).map((r) => r.name);
  if (!names.length) return [`\n[즉시 알림 성적 · 최근 ${days}일] 저장된 알림 없음(alert-YYYYMMDD 패키지)`];
  const sent = [];
  for (const name of names) {
    const { row } = await storeOp(ctx, 'packages.get', { name });
    const line = [...String(row?.body ?? '').matchAll(/보낸 id:\s*(.+)$/gm)].pop();
    for (const id of line ? line[1].split(/,\s+/).map((x) => x.trim()).filter(Boolean) : []) if (!sent.some((x) => x.id === id)) sent.push({ id, day: name.slice(6) });
  }
  const real = (w) => (w && !String(w).startsWith('감시 미상') ? w : null);
  const watchOf = (id) => real(judgedById.get(id)?.watch) || real(index.get(id)?.watch) || watchByPrefix(id) || '감시 미상';
  const rowsOut = sent.map((x) => ({ ...x, watch: watchOf(x.id), verdict: judgedById.get(x.id)?.verdict ?? '판정 없음', r: judgedById.get(x.id) }));
  const count = (rs) => ['씀', '킬', '보류', '봤음', '판정 없음'].map((v) => [v, rs.filter((x) => x.verdict === v).length]).filter(([, n]) => n).map(([v, n]) => `${v} ${n}`).join(' · ');
  const out = [`\n[즉시 알림 성적 · 최근 ${days}일] 알림 ${names.length}일치 · 보낸 항목 ${rowsOut.length}건 — ${count(rowsOut)}`];
  for (const [watch, rs] of groupBy(rowsOut, (x) => x.watch)) {
    const killed = rs.filter((x) => x.verdict === '킬').length;
    const d = decidedFor(watch);
    const afterRs = d ? rs.filter((x) => `${x.day.slice(0, 4)}-${x.day.slice(4, 6)}-${x.day.slice(6)}T23:59:59Z` >= d.since && (!x.r || String(x.r.created_at) >= d.since)) : rs;
    let note = '';
    if (d) note = ` · ${d.since.slice(5, 10)} 기준 변경 뒤 보낸 것 ${afterRs.length}건${afterRs.length ? `(${count(afterRs)})` : ''}`;
    else if (rs.length >= ALERT_MIN && killed / rs.length >= KILL_SHARE) note = ` · 제안: 이 감시 즉시 알림 기준 좁히기(다른 감시와 겹칠 때만·A만 등) — 킬 사유 ${topReasons(rs.map((x) => x.r).filter(Boolean))} · 바꿀지는 기자가 정함`;
    out.push(`- ${watch} ${rs.length} — ${count(rs)}${note}`);
  }
  out.push('   읽는 법: 알림이 보낸 항목만 센다(화면에만 있던 항목 제외). 판정 없음은 기자가 아직 안 본 것일 수 있다 — 킬로 세지 않는다.');
  return out;
}

async function safeIndex(ctx) {
  try { return await itemIndex(ctx); } catch { return new Map(); }  // labels are best-effort; the judgment still saves
}

export async function judgeItems(ctx, args) {
  return candidateFeedback(ctx, args, await safeIndex(ctx));
}

const counts = (rows) => VERDICTS.map((v) => [v, rows.filter((r) => r.verdict === v).length]).filter(([, n]) => n);
const fmt = (rows) => counts(rows).map(([v, n]) => `${v} ${n}`).join(' · ') || '없음';

function groupBy(rows, key) {
  const m = new Map();
  for (const r of rows) { const k = key(r); if (!m.has(k)) m.set(k, []); m.get(k).push(r); }
  return [...m.entries()].sort((a, b) => b[1].length - a[1].length || a[0].localeCompare(b[0]));
}

// 기자 기사 자동 대조(my_articles_check.py): 기자가 쓴 출입처 기사마다 레이더가 먼저 잡은 항목이 있었는지. 판정과 별개인 자동 기록 —
// 쓴 기사는 자동으로 찾지만, 안 쓴 항목은 이유를 모르므로 킬로 세지 않는다.
// 경쟁지 단독 역추적 종류·매체별 한 묶음(scoop_reverse 전문)
async function rivalLines(ctx, days) {
  const doc = await readFeed(ctx, 'reverse-check');
  if (!doc || doc.broken) return [];
  const from = Date.parse(doc.generatedAt) - Math.min(days, 30) * 86400000;
  const every = (doc.articles ?? []).filter((x) => Date.parse(x.published) >= from);
  const rows = beatOnly(every);   // 12-19: 출입처 밖 [단독](배터리 3사 등)은 뺀다
  const lines = reverseTallyLines(rows, 6);
  const skipped = every.length - rows.length;
  return lines.length ? [`\n[경쟁지 단독 · 최근 ${Math.min(days, 30)}일 ${rows.length}건${skipped ? `(출입처 밖 ${skipped}건 뺌)` : ''} · 레이더 대조(자동)]`, ...lines, '자세히: scoop_reverse'] : [];
}

export async function myArticlesLines(ctx, days) {
  const doc = await readFeed(ctx, 'my-articles');
  if (!doc) return ['\n[자동 대조: 기자 기사 ↔ 레이더] 아직 수집 전 — 미확인(매일 13:00·19:40)'];
  if (doc.broken) return ['\n[자동 대조: 기자 기사 ↔ 레이더] 저장 형식 오류 — 미확인'];
  const c = (doc.checks ?? [])[0] ?? {};
  const from = new Date(ctx.now.getTime() - days * 86400000).toISOString();
  const rows = (doc.articles ?? []).filter((a) => String(a.published) >= from);
  const n = (v) => rows.filter((a) => a.verdict === v).length;
  const unverified = rows.filter((a) => a.verified === false).length;
  const out = [`\n[자동 대조: 기자 기사 ↔ 레이더 · 아이뉴스24 ${doc.author ?? ''} 기사 · 확인 ${String(doc.generatedAt).slice(0, 16)}${ageNote(ctx, doc.generatedAt)} · 최근 ${days}일]`,
    `기사 ${rows.length}건${unverified ? `(그중 ${unverified}건은 첫 실행 구글 색인이라 작성자 미확인)` : ''} — 레이더가 먼저 잡은 후보 ${n('먼저 잡은 후보')} · 같은 회사 항목만 ${n('같은 회사 항목만')} · 없음 ${n('없음')}${n('회사 미상') ? ` · 회사 미상 ${n('회사 미상')}(제목에 출입처 이름 없음 — 업계·당직 기사)` : ''}`,
    `원천: ${c.source ?? '?'} ${c.status ?? '?'}(사이트맵 ${c.returned ?? 0}, 출입처 제목 새 기사 ${c.candidates ?? 0}, 작성자 확인 ${c.opened ?? 0}${c.error ? `, ${c.error}` : ''})`];
  const by = {};
  for (const a of rows.filter((x) => x.verdict === '먼저 잡은 후보' && x.best)) (by[a.best.label] ??= []).push(a);
  const groups = Object.entries(by).sort((a, b) => b[1].length - a[1].length);
  if (groups.length) out.push('감시별(먼저 잡은 후보): ' + groups.map(([k, v]) => `${k} ${v.length}`).join(' · '));
  for (const a of rows.filter((x) => x.verdict === '먼저 잡은 후보' && x.best).slice(0, 8)) {
    out.push(`- 기사 ${String(a.published).slice(5, 16).replace('T', ' ')} 「${String(a.title).slice(0, 60)}」${a.verified === false ? '(작성자 미확인)' : ''}`);
    out.push(`   레이더: ${String(a.best.seen).slice(5, 16).replace('T', ' ')} ${a.best.label} — ${reverseClip(reverseLeadText(a.best.text), 90)} (${leadSpan(a.best.leadHours)} 앞${(a.best.why ?? []).length ? `, 겹친 낱말 ${a.best.why.join('·')}` : ''})${reverseNumbersNote(a.best)} · id ${a.best.id}`);
  }
  // 레이더가 놓친 기사(11-04 기자 요청 뒤): 어떤 원천을 더할지 보려고 종류별로 묶고 '없음' 제목을 보여 준다(기자 전용 화면).
  const byKind = (rs) => Object.entries(rs.reduce((m, a) => ({ ...m, [a.kind ?? '기타']: (m[a.kind ?? '기타'] ?? 0) + 1 }), {}))
    .sort((a, b) => b[1] - a[1]).map(([k, v]) => `${k} ${v}`).join(' · ');
  // 보도자료·공시 기사 가리기(11-04 기자: "내 기사 대부분이 보도자료") — 레이더는 자체·선행 기사로만 본다
  const pc = (k) => rows.filter((a) => (a.press ?? '미확인') === k).length;
  const own = rows.filter((a) => a.press === '자체' || a.press === '선행');
  if (rows.some((a) => a.press)) {
    const on = (v) => own.filter((a) => a.verdict === v).length;
    out.push(`보도자료·공시 추정 ${pc('보도자료·공시')} · 자체 ${pc('자체')} · 선행 ${pc('선행')}${pc('미확인') ? ` · 미확인 ${pc('미확인')}` : ''} — 자체·선행 ${own.length}건 중 레이더가 먼저 잡은 후보 ${on('먼저 잡은 후보')} · 같은 회사 항목만 ${on('같은 회사 항목만')} · 없음 ${on('없음')}${on('회사 미상') ? ` · 회사 미상 ${on('회사 미상')}` : ''}`);
    const lead = rows.filter((a) => a.press === '선행');
    if (lead.length) {
      out.push(`기자 기사가 먼저 나오고 다른 매체가 따라온 기사(선행) ${lead.length}건`);
      for (const a of lead.slice(0, 8)) out.push(`  · ${String(a.published).slice(5, 10)} 「${String(a.title).slice(0, 60)}」 — 뒤따른 비슷한 기사 ${a.pressN ?? '?'}건`);
    }
  }
  const pool = rows.some((a) => a.press) ? own.concat(rows.filter((a) => !a.press)) : rows;   // 보도자료로 정해진 기사는 '놓친 기사'에서 뺀다
  const miss = pool.filter((a) => a.verdict === '없음');
  const sameOnly = pool.filter((a) => a.verdict === '같은 회사 항목만');
  if (miss.length) {
    out.push(`레이더에 같은 회사 항목도 없던 기사 ${miss.length}건${rows.some((a) => a.press) ? '(보도자료·공시 추정 뺌)' : ''} — ${byKind(miss)}`);
    for (const a of miss.slice(0, 15)) out.push(`  · ${String(a.published).slice(5, 10)} [${a.kind ?? '기타'}${a.press ? `·${a.press}` : ''}] 「${String(a.title).slice(0, 60)}」${a.verified === false ? '(작성자 미확인)' : ''}`);
    if (miss.length > 15) out.push(`  … ${miss.length - 15}건 더`);
  }
  if (sameOnly.length) {
    out.push(`같은 회사 항목만 있던 기사 ${sameOnly.length}건(사건은 달랐음) — ${byKind(sameOnly)}`);
    // 11-11 주간 점검: 자체 기사가 모두 '같은 회사 항목만'이었는데 제목이 안 보여 어떤 원천이 있었으면 먼저 잡았을지 거꾸로 따라갈 수 없었다
    for (const a of sameOnly.slice(0, 12)) out.push(`  · ${String(a.published).slice(5, 10)} [${a.kind ?? '기타'}${a.press ? `·${a.press}` : ''}] 「${String(a.title).slice(0, 60)}」`
      + ` — 같은 회사 레이더 항목 ${a.sameCompanyItems ?? '?'}개(사건 낱말 안 겹침)${a.verified === false ? ' · 작성자 미확인' : ''}`);
    if (sameOnly.length > 12) out.push(`  … ${sameOnly.length - 12}건 더`);
  }
  out.push('읽는 법: 자동 대조다(같은 사건인지는 열어 봐야 함). 쓴 기사만 찾는다 — 안 쓴 항목은 킬이 아니다(이유 모름). 출입처 이름이 제목에 없는 업계 기사·당직 기사는 빠진다. 실적·인사·제품 기사는 보도자료·공시로 나와 공개 원천이 앞서기 어렵다.');
  return out;
}

// 판정·지금 목록에 없는 id는 앞말로 감시를 짐작한다(11-03 알림의 회생 공고 'ins:'가 '감시 미상'으로 떴다).
// 11-21: 30일 판정 87건 중 11건이 '감시 미상(지금 목록에 없음)'이었다(기자가 쓴 단독 1건 포함) — 보관 기간이 지나 목록에서 빠진 항목은
// 판정 기록에 감시 이름이 없으면 묶이지 않는다. 수집기들이 쓰는 id 앞말을 모두 적는다(수집기 파일에서 확인).
const PREFIX = { stk: 'kr-stacks', stkmaint: 'kr-stacks', stkgone: 'kr-stacks', stkclot: 'kr-stacks', stkxlot: 'kr-stacks', stkrep: 'kr-stacks', stlot: 'kr-stats', bdlot: 'kr-building', labor: 'kr-labor', ins: 'kr-insolvency', un: 'union-notices', clik: 'council-minutes', nam: 'assembly-minutes', napdoc: 'assembly-minutes',
  nardoc: 'assembly-minutes', fac: 'kr-official', wf: 'kr-workforce', local: 'kr-local', bld: 'kr-building', edgar: 'partner-filings', asx: 'partner-filings',
  hkex: 'partner-filings', nse: 'india-filings', clue: 'scoop-screen', stat: 'scoop-screen', gl: 'global-beat', gov: 'governance', 'insider-group': 'governance',
  cp: 'dart-counterparty', exec: 'kr-exec', rptnote: 'kr-report-notes', rptword: 'kr-report-notes', ustr: 'ustr-comments', execm: 'kr-exec-market', execc: 'kr-exec-check',
  epo: 'epo-patents', ukn: 'uk-trade-notices', euoj: 'eu-trade-defence', eumerger: 'eu-trade-defence', euproc: 'eu-trade-defence', eucbam: 'eu-trade-defence', eunews: 'eu-trade-defence', thtr: 'th-trade-remedy',
  jptr: 'jp-trade-remedy', jpcouncil: 'jp-trade-remedy', cntr: 'cn-trade-remedy', lda: 'us-lobbying', ch: 'overseas-registry', chinv: 'overseas-registry', ieps: 'ieps-permits', skza: 'eu-site-permits', czeia: 'eu-site-permits', huk: 'eu-site-permits', mx: 'eu-site-permits', cnm: 'overseas-mergers', ldr: 'leadership-watch', nbim: 'nbim-votes', unpt: 'procurement-sanctions', unptchg: 'procurement-sanctions', unptgone: 'procurement-sanctions',
  fr: 'trade-remedy', taric: 'trade-remedy', ktc: 'trade-remedy', trafile: 'trade-remedy', kita: 'trade-remedy', edis: 'trade-remedy', 'uk-tra': 'trade-remedy',
  cl: 'us-litigation', clbk: 'us-litigation', clinv: 'us-litigation', op: 'us-litigation', cit: 'us-litigation', nhtsa: 'us-recalls', tsb: 'us-recalls', cmpl: 'us-recalls', epa: 'us-epa', osha: 'us-osha',
  ga: 'us-state-env', gap: 'us-state-env', adem: 'us-state-env', ldeq: 'us-state-env', laci: 'us-state-env', lasbc: 'us-state-env', posl: 'us-state-env', bcboc: 'us-state-env', ascidb: 'us-state-env', tnsfb: 'us-state-env', tdec: 'us-state-env', ledn: 'us-state-env', alcom: 'us-state-env', gagov: 'us-state-env', tnecd: 'us-state-env', lacup: 'us-state-env', mvn: 'us-state-env', vamrc: 'us-state-env', vaedp: 'us-state-env', tnmc: 'us-state-env', echo: 'us-state-env', usasp: 'us-state-env', alwarn: 'us-state-env', tnwarn: 'us-state-env', cawarn: 'us-state-env', gawarn: 'us-state-env', vawarn: 'us-state-env', kf: 'kr-fuel',
  ted: 'overseas-awards', fts: 'overseas-awards', wb: 'overseas-awards', bh: 'overseas-awards', bhopen: 'overseas-awards', pcc: 'overseas-awards', tm: 'trademarks',
  bill: 'assembly-bills', korec: 'kr-energy', ledger: 'kr-energy', nssc: 'kr-energy', briefing: 'kr-signals', ftcpress: 'kr-signals', ftc: 'kr-signals',
  motir: 'kr-signals', nps: 'kr-signals', ftcagenda: 'kr-signals', province: 'kr-signals', px: 'kr-signals', kepco: 'kr-signals', g2baward: 'kr-signals', sales: 'kr-stats', site: 'page-watch',
  // 11-23: 즉시 알림 성적의 '감시 미상 2'(타사 공시 속 출입처 'dcp:' 등) — 수집기 id 앞말을 맞춰 더함
  dcp: 'dart-counterparty', st: 'kr-stats', cs: 'kr-stats', kaida: 'kr-stats', eia: 'kr-official', admrul: 'kr-official', ma: 'kr-insolvency', nap: 'assembly-minutes',
  nar: 'assembly-minutes', odi: 'us-recalls', uspto: 'trademarks', euipo: 'trademarks', bills: 'assembly-bills', fss: 'kr-exec-check', pipc: 'kr-exec-check', pipcd: 'kr-exec-check',
  tra: 'trade-remedy', 'au-trn': 'trade-remedy', 'au-epr': 'trade-remedy', cbsa: 'trade-remedy', citt: 'trade-remedy', 'in-dgtr': 'trade-remedy', 'in-dgtr-cvd': 'trade-remedy',
  'vn-trav': 'trade-remedy', 'id-kadi': 'trade-remedy', 'tr-rg': 'trade-remedy', 'my-miti': 'trade-remedy', 'sa-gaft': 'trade-remedy',
  'tw-ad-cases': 'trade-remedy', 'tw-ad-now': 'trade-remedy', 'mx-dof': 'trade-remedy', 'br-decom': 'trade-remedy', 'ca-gazette': 'trade-remedy', 'us-232': 'trade-remedy' };
// 감시 목록(WATCHES) 밖 이름으로 화면에 뜨는 갈래 — 자동차리콜센터 무상점검·수리는 kr_fuel 문서 안의 따로 이름(digest FREE_REPAIR)
const PREFIX_LABEL = { grts: '국내 무상점검·수리' };
export function watchByPrefix(id) {
  const s = String(id ?? '');
  const head = s.split(/[:|]/)[0];
  if (PREFIX_LABEL[head]) return PREFIX_LABEL[head];
  // 해외 페이지 id는 '페이지 이름:감지 시각'(genesis-us-home:2026-11-20T…·kia-us-ev9:…)
  const feed = PREFIX[head] ?? (/^[a-z]+-us-[a-z0-9-]+$/.test(head) ? 'page-watch' : undefined);
  return WATCHES.find((w) => w.feed === feed)?.label;
}

// 처리 기록 패키지(package_save) 이름으로 남은 판정(11-21: 'uk-tra-pvc-korea-pms-1113'(씀) 등 미상 11건 전부) — 패키지 본문의 레이더 id·원문 주소로 감시를 짐작한다
const URL_WATCH = [[/trade-remedies\.service\.gov\.uk|edis\.usitc\.gov|federalregister\.gov|kotc\.go\.kr|ktc\.go\.kr|trade\.gov\/|mof\.go\.jp\/policy\/customs_tariff|eur-lex\.europa\.eu/, 'trade-remedy'],
  [/osha\.gov/, 'us-osha'], [/opportunitylouisiana\.gov|deq\.louisiana\.gov|epd\.georgia\.gov|gaepd\.org|adem\.alabama\.gov/, 'us-state-env'],
  [/courtlistener\.com|cit\.uscourts\.gov/, 'us-litigation'], [/nhtsa\.gov/, 'us-recalls'], [/factoryon\.go\.kr/, 'kr-official'], [/dart\.fss\.or\.kr/, 'scoop-screen'],
  [/ieps\.nier\.go\.kr/, 'ieps-permits'], [/minv\.sk|portal\.cenia\.cz|kormanyhivatalok\.hu|sinat\.semarnat\.gob\.mx/, 'eu-site-permits'], [/kraton\.com\/about\/(?:leadership|board)|qenergy\.eu\/about-q-energy\/our-(?:executive|management)|hmgma\.com\/our-facility\/leadership|hyundai\.com\/in\/en\/investor-relations\/corporate-governance|doosanskodapower\.com\/en\/investment\/governance|(?:arkenergy|sunmetals)\.com\.au\/about\/our-people|ocienergy\.com\/about|superioressex\.com\/(?:about\/)?leadership|hyundai-motor\.cz\/en\/about-company\/management|kia\.sk\/en\/about-us\/company-management|or\.justice\.cz\/ias\/ui\/rejstrik|orsr\.sk\/hladaj_ico/, 'leadership-watch'], [/scjgj\.beijing\.gov\.cn|snamr\.shaanxi\.gov\.cn|www\.samr\.gov\.cn\/fldes|cci\.gov\.in\/combination\/press-release/, 'overseas-mergers'], [/nlrc\.go\.kr/, 'kr-labor'], [/kmwu\.kr|kctfu\.org/, 'union-notices'], [/clik\.nanet\.go\.kr/, 'council-minutes']];
export function watchFromPackage(row, index = new Map()) {
  if (!row) return undefined;
  const links = packageLinks(row.name, row.body);
  for (const id of links.ids ?? []) {
    const w = index.get(id)?.watch || watchByPrefix(id);
    if (w) return w;
  }
  for (const u of links.urls ?? []) {
    const hit = URL_WATCH.find(([rx]) => rx.test(u));
    const label = hit && WATCHES.find((w) => w.feed === hit[1])?.label;
    if (label) return label;
  }
  // 본문에 id·주소가 없으면 패키지 이름·제목 낱말로(11-21: 'uk-tra-pvc-korea-pms-1113' 본문은 TRA 문서 번호 CD-01887 등만 있었다)
  const head = `${row.name ?? ''} ${row.title ?? ''}`;
  const hit = TITLE_WATCH.find(([rx]) => rx.test(head));
  return hit ? WATCHES.find((w) => w.feed === hit[1])?.label : undefined;
}
const TITLE_WATCH = [[/\buk-tra\b|\bAD\d{4}\b|반덤핑|상계관세|무역구제|세이프가드|\bTRA\b|\bITC\b|\bitc-|\b337\b|EDIS|\bcvd\b|무역위/i, 'trade-remedy'],
  [/osha/i, 'us-osha'], [/louisiana|루이지애나|georgia-epd|ldeq|quality-jobs|ITEP/i, 'us-state-env'], [/factory-|공장등록|공장 목록/i, 'kr-official'],
  [/굴뚝|stack/i, 'kr-stacks'], [/nlrc|노동위/i, 'kr-labor'], [/리콜|recall|nhtsa|무상수리|서비스 캠페인|美[^,]{0,30}캠페인|특별 보증|보증 연장|\d+년\s?보증|만\s?마일/i, 'us-recalls'], [/건축허가/i, 'kr-building'],
  [/회생|파산/i, 'kr-insolvency'], [/통합환경허가|ieps/i, 'ieps-permits'], [/부정당|입찰참가자격|g2b-sanction/i, 'procurement-sanctions']];

export async function weeklyReview(ctx, args) {
  const days = clampInt(args.days, 1, 60, 7);
  const since = new Date(ctx.now.getTime() - days * 86400000).toISOString();
  const { rows, candidates } = await storeOp(ctx, 'feedback.since', { since });
  // one line per item: its latest judgment in the window (rows come newest first)
  const latest = new Map();
  for (const r of rows) if (!latest.has(r.item_id)) latest.set(r.item_id, r);
  let items = [...latest.values()];
  const index = items.some((r) => !r.watch) ? await safeIndex(ctx) : new Map();
  // 패키지 이름으로 남은 판정은 패키지 본문으로 감시를 짐작한다(앞말이 없는 '영문-낱말' 이름만, 20건까지)
  const pkgWatch = new Map();
  for (const r of items.filter((x) => !x.watch && !index.get(x.item_id) && !watchByPrefix(x.item_id) && /^[a-z0-9][a-z0-9-]{3,}$/.test(String(x.item_id))).slice(0, 20)) {
    try {
      const { row } = await storeOp(ctx, 'packages.get', { name: r.item_id });
      const w = watchFromPackage(row, index);
      if (w) pkgWatch.set(r.item_id, w);
    } catch { /* 패키지를 못 읽으면 미상으로 둔다 */ }
  }
  items = items.map((r) => {
    if (r.watch) return r;
    const m = index.get(r.item_id);
    if (m) return { ...r, ...m, labelled: 'now' };
    const guess = watchByPrefix(r.item_id) ?? pkgWatch.get(r.item_id);
    return { ...r, watch: String(r.item_id).startsWith('#') ? '제출 후보' : guess ?? '감시 미상(지금 목록에 없음)', kind: '', tier: '', flag: '', title: '',
      ...(guess ? { guessed: true } : {}) };
  });

  const out = [`최근 ${days}일 판정 · ${kstStamp(ctx.now)}`,
    `제출 후보 ${candidates.length}건(추천 ${candidates.filter((c) => c.status === '추천').length}) · 판정한 항목 ${items.length}개: ${fmt(items)}` +
      (rows.length > items.length ? ` (기록 ${rows.length}건, 같은 항목은 마지막 판정만 셈)` : '')];
  if (!items.length) {
    out.push('판정 기록이 없다. radar_today·scoop_screen 줄의 id로 candidate_feedback(씀·킬·보류·봤음)을 남기면 감시별·공시 종류별로 묶어 보여 준다.');
    out.push('가중치는 자동으로 바꾸지 않는다. 바꿀지는 기자가 정한다.');
    out.push(...await alertLines(ctx, days, new Map(), new Map()));
    out.push(...await myArticlesLines(ctx, days), ...await rivalLines(ctx, days));
    return textResult(out.join('\n'));
  }

  out.push('\n[감시별] 항목 수 — 판정 | 판정 때 등급');
  const notes = [];
  for (const [watch, rs] of groupBy(items, (r) => r.watch)) {
    const tiers = groupBy(rs.filter((r) => r.tier), (r) => r.tier).sort((a, b) => a[0].localeCompare(b[0]));
    out.push(`- ${watch} ${rs.length} — ${fmt(rs)}${tiers.length ? ` | ${tiers.map(([t, x]) => `${t} ${x.length}(${fmt(x)})`).join(' · ')}` : ''}`);
    // 11-21: 미상 묶음은 어떤 항목인지 보이지 않았다(기자가 쓴 단독 1건 포함) — id를 붙인다(씀·보류 먼저). 앞말로 짐작한 묶음은 그 수를 적는다
    if (watch.startsWith('감시 미상')) {
      const order = { 씀: 0, 보류: 1, 봤음: 2, 킬: 3 };
      const ids = [...rs].sort((a, b) => (order[a.verdict] ?? 9) - (order[b.verdict] ?? 9)).map((r) => `${r.item_id}(${r.verdict})`);
      out.push(`   id: ${ids.slice(0, 6).join(', ')}${ids.length > 6 ? ` … ${ids.length - 6}건 더` : ''}`);
    } else if (rs.some((r) => r.guessed)) out.push(`   (그중 ${rs.filter((r) => r.guessed).length}건은 판정 때 감시 이름이 없어 id 앞말·처리 기록 패키지의 원문으로 짐작)`);
    const killed = rs.filter((r) => r.verdict === '킬').length;
    if (rs.length >= MIN_SAMPLE && killed / rs.length >= KILL_SHARE) notes.push(killNote(watch, rs, killed, watch));
  }

  const kinds = groupBy(items.filter((r) => r.kind), (r) => `${r.watch} · ${r.kind}`);
  if (kinds.length) {
    out.push('\n[종류별] (DART는 공시 종류)');
    for (const [k, rs] of kinds.slice(0, 15)) {
      const routine = rs.filter((r) => r.flag === '일상');
      out.push(`- ${k} ${rs.length} — ${fmt(rs)}${routine.length ? ` | 일상(B) ${routine.length}: ${fmt(routine)}` : ''}`);
      const killed = rs.filter((r) => r.verdict === '킬').length;
      if (rs.length >= MIN_SAMPLE && killed / rs.length >= KILL_SHARE) notes.push(killNote(k, rs, killed, rs[0].watch));
    }
    if (kinds.length > 15) out.push(`… 종류 ${kinds.length - 15}개 더`);
  }

  // The routine rule moves filings to B; a used routine filing means the rule hid a story.
  const usedRoutine = items.filter((r) => r.flag === '일상' && r.verdict === '씀');
  for (const r of usedRoutine) notes.push(`일상(B)으로 내렸는데 씀: ${r.title || r.item_id} — 일상 판정 규칙 점검 후보`);
  const usedC = items.filter((r) => r.tier === 'C' && r.verdict === '씀');
  for (const r of usedC) notes.push(`C(참고)였는데 씀: ${r.title || r.item_id} — 등급 규칙 점검 후보`);
  out.push(notes.length ? `\n[점검 후보]\n${notes.map((n) => `- ${n}`).join('\n')}` : `\n[점검 후보] 없음(묶음 ${MIN_SAMPLE}개 이상·킬 ${Math.round(KILL_SHARE * 100)}% 이상, 일상·C로 내린 것 중 씀 기준)`);

  const reasons = {};
  for (const r of items.filter((x) => x.verdict === '킬')) reasons[r.reason] = (reasons[r.reason] ?? 0) + 1;
  const top = Object.entries(reasons).sort((a, b) => b[1] - a[1]).slice(0, 5);
  if (top.length) out.push('\n킬 사유 상위: ' + top.map(([k, v]) => `${k}(${v})`).join(' / '));

  out.push('\n[최근 판정]');
  for (const r of items.slice(0, 20)) {
    const label = [r.watch, r.kind, r.tier].filter(Boolean).join(' · ');
    out.push(`- ${String(r.created_at).slice(5, 10)} [${r.verdict}] ${label}${r.title ? ` · ${r.title.slice(0, 70)}` : ''} — ${r.reason} (id ${r.item_id})`);
  }
  if (items.some((r) => r.labelled === 'now')) out.push('※ 일부 항목은 판정 때 표시가 없어 지금 목록 기준으로 붙였다.');
  out.push(`읽는 법: ${MIN_SAMPLE}개 미만 묶음은 비율로 판단하지 않는다. 점검 후보는 기자가 볼 목록일 뿐 — 가중치·등급 규칙은 자동으로 바꾸지 않는다. 바꿀지는 기자가 정한다.`);
  const judgedById = new Map(items.map((r) => [r.item_id, r]));
  out.push(...await alertLines(ctx, days, judgedById, index));
  out.push(...await myArticlesLines(ctx, days), ...await rivalLines(ctx, days));
  return textResult(out.join('\n'));
}
