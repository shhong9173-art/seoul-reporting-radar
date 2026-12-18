// Candidate policy for the industry desk, adapted from the senior's
// scoring.json (식품팀) to 자동차·철강·전력·화학 beats. This only scores what
// server-side source/search receipts verify; novelty still needs the reporter.
import { verifyEvidence } from './evidence.mjs';
import { DIRECT_BEATS, beatName } from './common.mjs';

export const POLICY = {
  version: '2026-10-28',
  gains: [
    { key: 'new_fact', points: 30, label: '실제 원문 인용 확인(신규성 별도 검토)' },
    { key: 'unreported_after_channels', points: 20, label: '실제 보도 조회 범위 내 미발견·단독 미확정' },
    { key: 'impact', points: 15, label: '향후 영향(실적·공급망·가격·고용·규제)' },
    { key: 'direct_beat', points: 10, label: '직접 출입처 기업' },
    { key: 'comparison', points: 10, label: '이전 발표·경쟁사와의 같은 기준 비교' },
    { key: 'original_numbers', points: 10, label: '원문 수치(그래픽 가능)' },
    { key: 'timing', points: 5, label: '시점 고리(실적·판정·시행일)' },
  ],
  penalties: [
    { key: 'repeat_without_new_fact', points: -60, label: '새 사실 없는 반복' },
    { key: 'original_unverified', points: -40, label: '원문 미확인' },
    { key: 'press_release', points: -30, label: '보도자료·행사·MOU·수상' },
    { key: 'patent_only', points: -30, label: '특허만으로 사업 전망' },
    { key: 'macro_general', points: -25, label: '거시 일반론' },
    { key: 'obvious', points: -20, label: '자명한 내용' },
    { key: 'non_beat', points: -20, label: '직접 출입처 밖 주체' },
  ],
  recommendAt: 60,
  alertAt: 70,
  dailyLimit: 5,
  derivedMethods: ['증감률', '차이', '비중', '합계', '단위환산'],
  verdicts: ['검색 범위 내 미발견·단독 미확정', '선행 있음', '이미 남', '미확인'],
  // web = 빙(12-18부터 구글 뉴스는 끔 — robots.txt. 예전 기록의 구글 'ok'도 그대로 읽는다)
  channels: ['web', 'naver', 'dandok'],
  sizeKeys: ['novelty', 'numbers', 'scale', 'beat', 'timing', 'expansion', 'exclusivity'],
  sizeLabels: { novelty: '새로움', numbers: '숫자', scale: '판', beat: '출입처', timing: '시점', expansion: '확장', exclusivity: '독점' },
};

const NUMBER_RE = /\d[\d,.]*\s*(?:조원|억원|만원|조|억|만|원|달러|%|%p|배|건|대|톤|명|GW|MW|GWh|kV|개|곳)/g;
const norm = (s) => String(s ?? '').replace(/[\s,]/g, '');
// 12-13: 제목 '2천852억'·'1조5천억'·'2,852억'과 원문 '2,852억원'·'1조5,000억원'을 다른 숫자로 봐 '제목 숫자 근거 없음'으로 잡았다.
// 천·백은 숫자로, 조+억은 한 값(억)으로 읽고, 원화 금액은 '원'이 붙든 말든 같은 값이면 같다고 본다. 다른 단위는 그대로 엄격하다.
const koreanAmounts = (s) => String(s ?? '')
  .replace(/(\d+)\s*천\s*(?:(\d)\s*백\s*)?(\d{1,3})?(?=\s*(?:조|억|만))/g, (_, a, b, c) => String(Number(a) * 1000 + Number(b ?? 0) * 100 + Number(c ?? 0)))
  .replace(/(\d[\d,]*)\s*조\s*(\d[\d,]*)\s*억/g, (_, a, b) => `${Number(a.replace(/,/g, '')) * 10000 + Number(b.replace(/,/g, ''))}억`);
const WON = { 조원: 1e12, 조: 1e12, 억원: 1e8, 억: 1e8, 만원: 1e4, 원: 1 };
const numberKey = (s) => {
  const m = /^([\d.]+)(.*)$/.exec(norm(s));
  if (!m) return norm(s);
  return WON[m[2]] ? `${Math.round(Number(m[1]) * WON[m[2]])}원` : norm(s);
};

function list(value) {
  return Array.isArray(value) ? value.map((v) => String(v ?? '').trim()).filter(Boolean) : [];
}

export async function checkVerifiedCandidate(ctx, input) {
  const c = input && typeof input === 'object' ? input : {};
  return checkCandidate(c, await verifyEvidence(ctx, c));
}

export function checkCandidate(input, evidence = {}) {
  const c = input && typeof input === 'object' ? input : {};
  const flags = c.flags && typeof c.flags === 'object' ? c.flags : {};
  const coverage = c.coverage && typeof c.coverage === 'object' ? c.coverage : {};
  const facts = list(c.facts);
  const numbers = list(c.numbers);
  const questions = list(c.questions);
  const companies = list(c.companies).map((n) => beatName(n) ?? n);
  const beats = companies.filter((n) => DIRECT_BEATS.has(n));
  const title = String(c.title ?? '').trim();
  const verdict = c.coverage?.verdict === '이미 남' ? '이미 남' : (evidence.verdict ?? '미확인');
  const channelState = (ch) => (ch === 'web' ? (coverage.google === 'ok' || coverage.bing === 'ok' || coverage.web === 'ok' ? 'ok' : coverage.google ?? coverage.bing ?? coverage.web) : coverage[ch]);
  const channelsOk = evidence.channelsOk === true;

  const gains = [];
  const penalties = [];
  const hold = evidence.hold ? [...evidence.hold] : ['실제 원문·보도 조회 검증 기록 없음'];
  const reject = [];
  const add = (arr, key) => arr.push((POLICY.gains.find((g) => g.key === key) ?? POLICY.penalties.find((p) => p.key === key)));

  if (!title) hold.push('제목 없음');
  if (flags.original_unverified) hold.push('원문 미확인 표시 — 확인 전 추천하지 않음');
  if (evidence.sourceOk && facts.length && !flags.original_unverified) add(gains, 'new_fact');
  if (evidence.unreported && channelsOk) add(gains, 'unreported_after_channels');
  if (String(c.impact ?? '').trim()) add(gains, 'impact');
  if (beats.length) add(gains, 'direct_beat');
  if (String(c.comparison ?? '').trim()) add(gains, 'comparison');
  if (evidence.sourceOk && numbers.length) add(gains, 'original_numbers');
  if (Number(c.size_scores?.timing) >= 1) add(gains, 'timing');

  for (const p of POLICY.penalties) {
    if (p.key === 'non_beat') continue;
    if (flags[p.key]) add(penalties, p.key);
  }
  if (!beats.length) { add(penalties, 'non_beat'); hold.push('직접 출입처 확인 안 됨'); }
  if (!evidence.sourceOk && !flags.original_unverified) add(penalties, 'original_unverified');

  // 조사대기: the evidence package is incomplete.
  if (!c.source_url) hold.push('원문 URL 없음');
  if (!c.source_date) hold.push('원자료 게시일 없음');
  if (!c.content_hash) hold.push('원문 내용 해시 없음(source_document로 열면 받음)');
  for (const ch of POLICY.channels) {
    const state = channelState(ch);
    if (state !== 'ok') hold.push(`보도 채널 '${ch === 'web' ? '웹 색인(빙)' : ch}' 조회 ${state ?? '안 함'} — 0건이 아니라 미확인`);
  }
  if (verdict === '미확인') hold.push('이미 났나 판정이 미확인');
  if (questions.length < 2) hold.push('회사·기관에 물을 질문 2~3개 없음');
  if (!String(c.comparison ?? '').trim()) hold.push('이전 발표·경쟁사 비교 없음');
  if (c.company_disclosed === undefined || c.company_disclosed === null) hold.push('회사가 이미 밝혔는지 확인 안 함');

  // 탈락
  if (verdict === '이미 남') reject.push('이미 보도됨');
  if (flags.repeat_without_new_fact) reject.push('새 증거 없는 반복');
  if (c.company_disclosed === true && verdict !== '선행 있음') hold.push('회사가 이미 공개 — 단독 아님 또는 약함');

  // Title numbers must come from the original (or an allowed derivation).
  const allowed = new Set((evidence.quotes ?? []).flatMap((f) => koreanAmounts(f).match(NUMBER_RE) ?? []).map(numberKey));
  const unsupported = (koreanAmounts(title).match(NUMBER_RE) ?? []).filter((n) => !allowed.has(numberKey(n)));
  if (unsupported.length) hold.push(`제목 숫자 근거 없음: ${unsupported.join(', ')} (실제 조회 원문 인용 수치만)`);
  for (const d of Array.isArray(c.derived_numbers) ? c.derived_numbers : []) {
    if (d && !POLICY.derivedMethods.includes(d.method)) hold.push(`허용되지 않은 파생 계산: ${d.method}`);
  }

  const score = [...gains, ...penalties].reduce((s, g) => s + g.points, 0);
  const sizeScores = c.size_scores && typeof c.size_scores === 'object' ? c.size_scores : null;
  let size = null;
  if (sizeScores) {
    const total = POLICY.sizeKeys.reduce((s, k) => s + Math.max(0, Math.min(2, Number(sizeScores[k]) || 0)), 0);
    size = { total, grade: total >= 10 ? '톱' : total >= 6 ? '박스' : '단신' };
  }
  const status = reject.length ? '탈락' : hold.length ? '조사대기' : score >= POLICY.recommendAt ? '추천' : '보류(점수 미달)';
  return { title, status, score, alert: status === '추천' && score >= POLICY.alertAt, verdict, gains, penalties,
    hold, reject, size, beats };
}

export function formatCheck(r) {
  const lines = [`판정: ${r.status} · 점수 ${r.score} (추천 ${POLICY.recommendAt}↑) · 이미 났나: ${r.verdict}` +
    (r.size ? ` · 지면감 ${r.size.total}/14 → ${r.size.grade}` : ' · 지면감 점수 미입력')];
  if (r.title) lines.push(`제목: ${r.title}`);
  if (r.gains.length) lines.push('가점: ' + r.gains.map((g) => `${g.label} +${g.points}`).join(' / '));
  if (r.penalties.length) lines.push('감점: ' + r.penalties.map((g) => `${g.label} ${g.points}`).join(' / '));
  if (r.reject.length) lines.push('탈락 사유: ' + r.reject.join(' / '));
  if (r.hold.length) lines.push('채울 것: \n- ' + r.hold.join('\n- '));
  lines.push('※ 점수는 정리용이다. 단독 여부의 최종 판단은 기자가 한다.');
  return lines.join('\n');
}
