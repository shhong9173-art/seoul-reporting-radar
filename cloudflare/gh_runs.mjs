// GitHub 실행 실패 감시(11-08): 보도 대조(radar-press-check.yml)가 11-05 18:50부터 7번 연달아 실패했는데, radar_today에는
// 36시간 뒤에야 '⚠ 60시간 전 결과'로 드러났다(감시 결과 문서의 나이만 보기 때문). Cloudflare 예약(10분마다) 중 KST 매시 00·30분 칸에
// main 가지의 끝난 실행 100개를 읽어 워크플로마다 최근 결과를 비공개 저장소에 이어 쌓고, radar_today가 두 번 이상 연달아 실패한
// 워크플로를 맨 위에 알린다. 저장소가 공개라 실행 목록 자체도 공개 정보다(로그·결과 내용은 읽지 않는다).
import { storeOp } from './store.mjs';

const REPO = 'shhong9173-art/seoul-reporting-radar';
const KST_MS = 9 * 3600000;
const BLOB = 'gh_runs';
const KEEP = 8;                          // 워크플로마다 남기는 최근 실행 수
const DROP_DAYS = 30;                    // 30일 넘게 안 돈 워크플로(지운 것 등)는 잊는다
export const FAIL = new Set(['failure', 'timed_out', 'startup_failure']);
const IGNORE = new Set(['cancelled', 'skipped', 'neutral', 'action_required', 'stale', 'dry']);  // 세지 않음(성공도 실패도 아님)
// 11-30: push 실행은 시험만 하고 결과를 저장하지 않는 워크플로(PUBLISH가 예약·수동 실행일 때만) — 그 성공은 수집 성공이 아니다.
// USTR 의견서: 07:20 예약 실패(regulations.gov HTTP 500) 뒤 09:12 머지 push 성공이 '연속 실패'를 끊었다. 이런 성공은 'dry'로 적고 세지 않는다
export const DRY_ON_PUSH = new Set(['us-ustr.yml', 'kr-exec.yml', 'kr-exec-market.yml', 'kr-exec-check.yml', 'kr-report-notes.yml', 'earnings-compare.yml']);
export const STREAK_ALERT = 2;
// 한 번만 실패해도 알리는 워크플로: 배포 뒤 운영 점검(worker-smoke.yml)은 실패 = 운영 도구가 끊겼을 수 있다는 뜻이다(11-13 오류 1102).
const ALERT_AT = { 'worker-smoke.yml': 1 };
const STALE_MS = 2 * 3600000;            // 확인이 두 시간 넘게 없으면 이 감시 자체가 미확인

const kst = (ms) => new Date(ms + KST_MS).toISOString().slice(5, 16).replace('T', ' ');

// 12-18: 국내 공공 누리집이 GitHub 실행기에 잠깐 연결 시간 초과를 주는 일이 잦다 — 한 주에 회생·파산·국회 법안·국회·지방의회 회의록·
// 공장등록·에너지·사업장 인력·통합환경허가 실행이 통째로 실패(12-17 회생·파산 17:20 34곳 중 33곳 ConnectTimeout, 국회 법안 17:40 목록
// ConnectTimeout). 다음 칸은 9~15시간 뒤다. 이 워크플로들만, 예약·요청 실행이 처음 실패하면(연속 실패 1회) 끝난 지 20분~3시간 사이에 한 번만
// 다시 요청한다(dispatch.mjs rerunFailed — 같은 실패 실행에는 한 번, 다시 요청한 실행도 실패하면 연속 실패 2회라 더 안 한다).
// 호출 제한(429)을 받는 해외 원천·20분마다 도는 뉴스·늘 같은 이유로 실패하는 원천(fueleconomy 503)은 넣지 않는다.
// 12-18 더함: 굴뚝 자동측정(kr-stacks, 3시간 칸)이 하루에 세 번 통째로 실패(CleanSYS 다섯 곳 모두 ConnectTimeout — 12-17 00:20·12-18 09:20·15:20 KST,
// 사이 실행은 정상)해 가동 신호가 3시간씩 비었다. 다음 칸까지 3시간이라 한 번 다시 요청할 만하다(예약 칸 가까우면 slotNear가 그 칸에 맡김).
// 12-23 더함: 나라장터 부정당제재(평일 11:20 한 번)가 12-23 11:20 실행에서 공공데이터포털에 50곳 모두 못 닿아(ConnectTimeout 19·시간 상한 31)
// 실패로 끝났다 — 실패 실행은 저장하지 않아 수집 상태에는 어제 저장본의 '50곳 중 4곳 못 읽음'이 그대로 보였고, 다음 칸은 다음 날 11:20이다
// (GitHub 예약 12:30 칸은 보통 8~12시간 늦게 온다).
export const RERUN_ON_FAIL = new Set(['kr-insolvency.yml', 'assembly-bills.yml', 'assembly-minutes.yml', 'council-minutes.yml', 'kr-official.yml',
  'kr-energy.yml', 'kr-workforce.yml', 'ieps-permits.yml', 'kr-local.yml', 'kr-stacks.yml', 'g2b-sanctions.yml']);
// 12-18: 쓰기 묶음(concurrency newsroom-radar-writers)을 Auto Desk와 나눠 쓰는 단독 레이더 — 한 묶음에 기다리는 실행은 하나뿐이라, 기다리는 동안
// Auto Desk 실행이 새로 들어오면 GitHub가 단독 레이더를 취소한다(12-18 08:00 KST 칸 요청이 그렇게 취소돼 11:05 예약 실행까지 안 돌았다).
// 요청·예약 실행이 취소되면 20분~3시간 사이에 한 번만 다시 요청한다. 다시 요청한 실행도 취소되면(취소 두 번 잇따름) 더 안 한다
export const RERUN_ON_CANCEL = new Set(['scoop-radar.yml']);
const RERUN_MIN_MS = 20 * 60000;
const RERUN_MAX_MS = 3 * 3600000;
// 12-18: 실행은 성공했지만 원천 대부분에 접속하지 못한 저장본 — 감시가 저장본에 networkOutage(러너 쪽 접속 장애)를 적으면
// 끝난 지 20분~3시간 사이에 한 번 다시 요청한다(dispatch.mjs rerunFailed). 12-18 아침: 지자체 고시·공고 06:30 실행은 40곳 중 27곳
// ConnectTimeout(1분 뒤 다시 읽기도 0곳), 단독 심사 07:10 실행은 DART 원문 9건 모두 URLError(20분 뒤 Auto Desk에선 DART 정상) —
// 다음 칸이 16:20·15:10이라 아침 내내 '일부 실패'·'원문 요점 없음'이었다. 워크플로 → 저장 문서 이름(screen.mjs FEEDS).
// 12-18 넓힘: 원천이 여럿인 국내 공공 감시는 private_store.put이 원천 상태(checks)에서 연결 오류 비율로 표시를 붙인다
// (4곳 이상 중 3곳 이상·4분의 1 넘게). 하루 한두 번 도는 감시만 — 다음 칸이 멀어서다.
export const RERUN_ON_OUTAGE = { 'kr-local.yml': 'kr-local', 'scoop-screen.yml': 'scoop-screen', 'kr-labor.yml': 'kr-labor',
  'kr-official.yml': 'kr-official', 'kr-energy.yml': 'kr-energy', 'ieps-permits.yml': 'ieps-permits', 'council-minutes.yml': 'council-minutes',
  'assembly-minutes.yml': 'assembly-minutes', 'kr-workforce.yml': 'kr-workforce' };
// 워크플로마다 최근 성공한 예약·요청 실행 두 개까지(최신부터) — GitHub 예약이 늦게 와서 건너뛰고 '성공'으로 끝나면(late_scheduled_duplicate)
// 저장본은 바로 앞 실행 것이라 그 실행을 본다(어느 실행의 저장본인지는 outageDoc이 시각으로 가린다)
export function outageCandidates(workflows, nowMs) {
  const out = [];
  for (const [file, feed] of Object.entries(RERUN_ON_OUTAGE)) {
    const runs = (workflows?.[file]?.runs ?? []).filter((r) => r?.c === 'success' && ['schedule', 'workflow_dispatch'].includes(r.e));
    for (const last of runs.slice(0, 2)) {
      const age = nowMs - Date.parse(last.at ?? '');
      if (!(age >= RERUN_MIN_MS && age <= RERUN_MAX_MS)) continue;
      out.push({ workflow: file, runId: last.id, at: last.at, feed });
    }
  }
  return out;
}
// 그 실행이 쓴 저장본인지(시작 1분 전~2시간 뒤에 만들어짐)와 접속 장애 표시를 함께 본다 — 늦게 온 예약 실행이 건너뛰고 성공으로 끝난
// 경우(저장본은 앞 실행 것)는 다시 요청하지 않는다.
export function outageDoc(doc, runAt) {
  const o = doc?.networkOutage;
  const made = Date.parse(doc?.generatedAt ?? '');
  const start = Date.parse(runAt ?? '');
  if (!o || typeof o !== 'object' || !(Number(o.down) > 0) || !Number.isFinite(made) || !Number.isFinite(start)) return false;
  return made >= start - 60000 && made <= start + 2 * 3600000;
}
export function rerunCandidates(workflows, nowMs) {
  const out = [];
  for (const [file, w] of Object.entries(workflows ?? {})) {
    const last = w?.runs?.[0];
    if (!last || !['schedule', 'workflow_dispatch'].includes(last.e)) continue;
    const failed = RERUN_ON_FAIL.has(file) && FAIL.has(last.c) && failStreak(w) === 1;
    const cancelled = RERUN_ON_CANCEL.has(file) && last.c === 'cancelled' && w.runs[1]?.c !== 'cancelled';
    if (!failed && !cancelled) continue;
    const age = nowMs - Date.parse(last.at ?? '');
    if (!(age >= RERUN_MIN_MS && age <= RERUN_MAX_MS)) continue;
    out.push({ workflow: file, runId: last.id, at: last.at, ...(cancelled ? { why: 'cancelled' } : {}) });
  }
  return out;
}

export function pollDue(when) {
  const m = new Date(when.getTime() + KST_MS).getUTCMinutes();
  return Math.floor(m / 10) === 0 || Math.floor(m / 10) === 3;  // 매시 00·30분 칸
}

// 이전 상태 + 새로 읽은 실행 → 워크플로별 최근 실행(같은 id는 새 값으로 덮음: 다시 실행하면 결과가 바뀐다)
export function mergeRuns(prev, runs, nowMs) {
  const out = {};
  for (const [k, w] of Object.entries(prev ?? {})) out[k] = { ...w, runs: [...(w.runs ?? [])] };
  for (const r of runs ?? []) {
    if (r?.status !== 'completed' || !r.path || !r.id) continue;
    const key = String(r.path).replace(/^\.github\/workflows\//, '').replace(/@.*$/, '');
    const w = out[key] ?? { name: r.name, runs: [] };
    w.name = String(r.name ?? key).slice(0, 80);
    const dry = DRY_ON_PUSH.has(key) && r.event === 'push' && r.conclusion === 'success';
    const run = { id: r.id, at: r.run_started_at ?? r.created_at, c: dry ? 'dry' : r.conclusion ?? null, e: r.event ?? null };
    w.runs = [run, ...w.runs.filter((x) => x.id !== r.id)].sort((a, b) => String(b.at).localeCompare(String(a.at))).slice(0, KEEP);
    if (run.c === 'success' && !(Date.parse(w.lastSuccessAt ?? '') >= Date.parse(run.at))) w.lastSuccessAt = run.at;
    out[key] = w;
  }
  // 12-01: #1240(시험 실행 성공은 세지 않음) 전에 기록된 USTR push 시험 실행(11-30 09:12)이 '마지막 성공'으로 남아, 결과는 63시간 전 것인데
  // radar_today가 '마지막 성공 11-30 09:12 KST — 결과는 그 성공 때 것'이라고 적었다. 기억한 마지막 성공이 지금 보면 성공이 아닌 실행이면
  // 남은 실행 중 가장 늦은 성공으로 고친다(없으면 비움 — 화면은 '기록 없음(최근 n번 안)')
  for (const w of Object.values(out)) {
    const at = Date.parse(w.lastSuccessAt ?? '');
    if (!Number.isFinite(at) || !w.runs.some((x) => Date.parse(x.at) === at && x.c !== 'success')) continue;
    const ok = w.runs.find((x) => x.c === 'success');
    if (ok) w.lastSuccessAt = ok.at; else delete w.lastSuccessAt;
  }
  for (const [k, w] of Object.entries(out)) if (!(Date.parse(w.runs[0]?.at ?? '') > nowMs - DROP_DAYS * 86400000)) delete out[k];
  return out;
}

// 가장 최근부터 연달아 실패한 수(취소·건너뜀은 세지 않고 지나감, 성공을 만나면 멈춤)
export function failStreak(w) {
  let n = 0;
  for (const r of w?.runs ?? []) {
    if (IGNORE.has(r.c)) continue;
    if (FAIL.has(r.c)) { n += 1; continue; }
    break;
  }
  return n;
}

async function readState(ctx) {
  const { row } = await storeOp(ctx, 'blobs.get', { name: BLOB });
  if (!row) return null;
  try { return JSON.parse(row.body); } catch { return { broken: true }; }
}

export async function pollRuns(env, when, doFetch = fetch) {
  const ctx = { env, now: when };
  const prev = await readState(ctx);
  const base = prev && !prev.broken ? prev : {};
  let status = 'ok';
  let runs = [];
  if (!env?.GITHUB_DISPATCH_TOKEN) status = 'no-token';
  else {
    try {
      const r = await doFetch(`https://api.github.com/repos/${REPO}/actions/runs?branch=main&status=completed&per_page=100&exclude_pull_requests=true`, {
        headers: { Authorization: `Bearer ${env.GITHUB_DISPATCH_TOKEN}`, Accept: 'application/vnd.github+json',
          'X-GitHub-Api-Version': '2022-11-28', 'User-Agent': 'seoul-reporting-radar-cron' } });
      if (r.status !== 200) status = `HTTP ${r.status}`;
      else {
        const body = await r.json();
        if (!Array.isArray(body?.workflow_runs)) status = '형식 오류';
        else runs = body.workflow_runs;
      }
    } catch (e) {
      status = e?.name ?? 'error';
    }
  }
  const workflows = mergeRuns(base.workflows, runs, when.getTime());
  if (status === 'ok') await addReasons(env, workflows, doFetch);
  const doc = { checkedAt: when.toISOString(), status, ...(status === 'ok' ? { okAt: when.toISOString() } : { okAt: base.okAt ?? null }), workflows };
  await storeOp(ctx, 'blobs.put', { name: BLOB, body: JSON.stringify(doc) });
  return { status, runs: runs.length, workflows };
}

// 11-30: '2회 연속 실패'만으로는 까닭을 몰랐다(미 의견서 — 로그에는 '실패 이유 HTTP 500 ×30'). 연달아 실패한 워크플로의 마지막 실패
// 실행마다 한 번, 그 실행의 주석(::notice·::error — 공개 로그, 감시들은 개수·상태만 찍는다)과 실패한 단계 이름을 읽어 둔다.
// 한 번 확인에 최대 3곳, 같은 실행은 다시 읽지 않는다.
const REASON_MAX = 3;
const GENERIC = /Node\.js \d+ is deprecated|Process completed with exit code|The job was not acquired|^\s*$/i;
export function pickReason(notes) {
  const useful = (Array.isArray(notes) ? notes : []).filter((a) => a?.message && !GENERIC.test(a.message));
  const pick = useful.find((a) => a.annotation_level === 'failure')
    ?? useful.find((a) => /실패|오류|error|fail|timed? ?out|HTTP \d{3}|미설정|없음/i.test(a.message)) ?? useful.at(-1);
  return pick ? `${pick.title ? `${pick.title}: ` : ''}${pick.message}`.replace(/\s+/g, ' ').trim().slice(0, 240) : null;
}

async function addReasons(env, workflows, doFetch) {
  const headers = { Authorization: `Bearer ${env.GITHUB_DISPATCH_TOKEN}`, Accept: 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28',
    'User-Agent': 'seoul-reporting-radar-cron' };
  let n = 0;
  for (const [file, w] of Object.entries(workflows)) {
    const last = w.runs?.[0];
    if (n >= REASON_MAX || !last || !FAIL.has(last.c) || failStreak(w) < (ALERT_AT[file] ?? STREAK_ALERT) || w.whyRunId === last.id) continue;
    n += 1;
    try {
      const jr = await doFetch(`https://api.github.com/repos/${REPO}/actions/runs/${last.id}/jobs?per_page=20`, { headers });
      if (jr.status !== 200) continue;
      const jobs = (await jr.json())?.jobs ?? [];
      const job = jobs.find((j) => FAIL.has(j?.conclusion)) ?? jobs[0];
      if (!job?.id) continue;
      const step = (job.steps ?? []).find((x) => FAIL.has(x?.conclusion))?.name;
      const ar = await doFetch(`https://api.github.com/repos/${REPO}/check-runs/${job.id}/annotations?per_page=50`, { headers });
      const why = ar.status === 200 ? pickReason(await ar.json()) : null;
      Object.assign(w, { whyRunId: last.id, why: why ?? null, whyStep: step ? String(step).slice(0, 80) : null });
    } catch { /* 다음 확인에서 다시 */ }
  }
}

// 구역 도구 머리 한 줄(11-30): 저장된 결과 뒤로 그 워크플로가 실패했으면 알린다. us_comments 머리에 11-27 결과의 '질의 30/30 정상'이
// 그대로 보였는데 그 뒤 세 번 실패(regulations.gov HTTP 500)였다 — 문턱(평일 36시간) 안이라 '오래됨' 표시도 없었다.
// 실패가 한 번이라도 결과 뒤에 있으면 쓴다(연속 실패 알림 문턱과 따로). 확인 기록이 없으면 빈 글.
export async function runFailNote(ctx, file, sinceIso) {
  const doc = await readState(ctx).catch(() => null);
  const w = doc && !doc.broken ? doc.workflows?.[file] : null;
  if (!w) return '';
  const n = failStreak(w);
  const last = (w.runs ?? []).find((r) => FAIL.has(r.c));
  const since = Date.parse(sinceIso ?? '');
  if (!n || !last || !(Date.parse(last.at) > since)) return '';
  const why = w.whyRunId === last.id && w.why ? ` · 로그: ${w.why}` : '';
  return `⚠ 이 결과 뒤 GitHub 실행 ${n}회 연속 실패(마지막 ${kst(Date.parse(last.at))} KST${why}) — 아래는 ${kst(since)} 결과, 그 뒤 새 항목은 미확인(0건 아님)`;
}

// radar_today 맨 위 줄들(없으면 빈 배열)
export async function runsHealth(ctx) {
  const doc = await readState(ctx);
  const label = 'GitHub 실행 상태(30분마다 확인)';
  if (!doc) return [`${label}: 확인 기록 없음 — 감시 프로그램 실패 여부 미확인`];
  if (doc.broken) return [`${label}: 저장 형식 오류 — 미확인`];
  const nowMs = ctx.now.getTime();
  const lines = [];
  const okAt = Date.parse(doc.okAt ?? '');
  if (doc.status !== 'ok' || !(okAt > nowMs - STALE_MS)) {
    const why = doc.status === 'no-token' ? '워커에 GITHUB_DISPATCH_TOKEN 없음' : doc.status !== 'ok' ? `읽기 실패(${doc.status})` : '확인이 멈춤';
    lines.push(`${label}: ${why} · 마지막 정상 확인 ${Number.isFinite(okAt) ? `${kst(okAt)} KST` : '없음'} — 그 뒤 실패는 미확인`);
  }
  const bad = Object.entries(doc.workflows ?? {}).map(([file, w]) => ({ file, w, n: failStreak(w) })).filter((x) => x.n >= (ALERT_AT[x.file] ?? STREAK_ALERT))
    .sort((a, b) => b.n - a.n || String(b.w.runs[0]?.at).localeCompare(String(a.w.runs[0]?.at)));
  for (const { file, w, n } of bad.slice(0, 6)) {
    const last = Date.parse(w.runs[0]?.at ?? '');
    const ok = Date.parse(w.lastSuccessAt ?? '');
    if (file === 'worker-smoke.yml') {
      lines.push(`⚠ 배포 뒤 운영 점검 실패(${n}회 연속): 기자 전용 도구 일부가 운영에서 끊겼을 수 있다(오류 1102 등) · 마지막 실패 ${Number.isFinite(last) ? `${kst(last)} KST` : '?'}`
        + ` · 마지막 성공 ${Number.isFinite(ok) ? `${kst(ok)} KST` : '기록 없음'} — 실패한 도구의 0건·오류는 미확인`);
      continue;
    }
    // 11-24: 워크플로마다 최근 8번만 남겨 Auto Desk 19회 연속 실패가 '8회'로 보였다 — 남긴 실행이 전부 실패면 '8회 이상'
    const more = n >= KEEP && n === w.runs.length ? ' 이상' : '';
    lines.push(`⚠ GitHub 실행 ${n}회${more} 연속 실패: ${w.name}(${file}) · 마지막 실패 ${Number.isFinite(last) ? `${kst(last)} KST` : '?'}`
      + ` · 마지막 성공 ${Number.isFinite(ok) ? `${kst(ok)} KST` : `기록 없음(최근 ${w.runs.length}번 안)`} — 이 프로그램이 만드는 결과는 그 성공 때 것, 그 뒤 0건은 미확인`
      + (w.whyRunId === w.runs[0]?.id && (w.why || w.whyStep) ? ` · 마지막 실패${w.whyStep ? ` 단계 「${w.whyStep}」` : ''}${w.why ? ` 로그: ${w.why}` : ''}` : ''));
  }
  if (bad.length > 6) lines.push(`⚠ GitHub 실행 연속 실패 ${bad.length - 6}개 더: ${bad.slice(6).map((x) => x.file).join(', ')}`);
  return lines;
}
