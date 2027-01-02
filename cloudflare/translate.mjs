// 외신 제목 번역·본문 요약(POST /ingest/translate, Bearer MCP 토큰, kind 'title'|'summary') — Cloudflare Workers AI(무료 일일 한도 안).
// 11-01 운영: 외신 수집기(global_collector.py)의 주 번역기(구글 비공식 주소)가 Actions에서 막혀 거의 전부 보조 번역기(MyMemory)로
// 넘어갔고 품질이 낮았다('jailbreaking FSD' → '탈옥 금감원'). 언어 모델로 신문 제목체 한국어로 옮기고, 안 되면 번역 전용 모델(m2m100).
// 모델 이름은 Workers AI 목록에 따라 없을 수 있어 차례로 시도하고, 처음 성공한 모델을 이 실행 환경에서 기억한다.
import { safeEqual } from './common.mjs';
import { storeOp } from './store.mjs';

// 12-18: gemma-3-12b-it는 이 계정에서 글마다 5018('This account is not allowed to access') — 목록에서 뺐다(새 작업자마다 한 번씩 헛부름)
export const LLM_MODELS = ['@cf/meta/llama-4-scout-17b-16e-instruct', '@cf/meta/llama-3.3-70b-instruct-fp8-fast', '@cf/meta/llama-3.1-8b-instruct'];
export const MT_MODEL = '@cf/meta/m2m100-1.2b';
const MAX_TEXTS = 20;
const MAX_CHARS = 1200;
let goodModel = null;

const SYSTEM = '너는 한국 경제신문의 외신 담당 번역 기자다. 영어 기사 제목을 한국 신문 제목체의 자연스러운 한국어 한 줄로 옮긴다. '
  + '회사·제품 이름은 한국 언론이 쓰는 표기로(Hyundai Motor→현대차, Kia→기아, Hyundai Mobis→현대모비스, POSCO→포스코, Hyundai Steel→현대제철, '
  + 'Korea Zinc→고려아연, LS Electric→LS일렉트릭, HD Hyundai Electric→HD현대일렉트릭, Hyosung Heavy Industries→효성중공업, LS Cable→LS전선, '
  + 'Hanwha Qcells→한화큐셀, Hankook Tire→한국타이어, LG Chem→LG화학, Lotte Chemical→롯데케미칼, Kumho Petrochemical→금호석유화학, Solus Advanced Materials→솔루스첨단소재, '
  + 'S-Oil→에쓰오일, SK Innovation→SK이노베이션, HD Hyundai Oilbank→HD현대오일뱅크, Tesla→테슬라, BYD→BYD, '
  // 12-06 운영: WBRZ·Steel Market Update 「…megadock for Hyundai-Posco steel plant」가 '현대차-포스코 제철소'로 옮겨졌다 — 루이지애나 합작 제철소는 현대제철
  + 'Hyundai-POSCO·Hyundai-Posco Louisiana Steel→현대제철·포스코 루이지애나 합작 제철소, Hyundai steel mill→현대제철 제철소, '
  + 'Hyundai Metaplant·HMGMA→현대차 메타플랜트, Crucible Metals→크루서블 메탈스(고려아연 미국 법인)), 숫자·단위·고유명사는 그대로 둔다. 뜻을 더하거나 빼지 않는다. '
  + '금액은 원문 통화 그대로 옮긴다($3 billion→30억달러, $450 million→4억5천만달러, €2 billion→20억유로) — 원화로 환산하지 않는다. '
  + '끝에 붙은 매체 이름(" - Reuters" 등)은 옮기지 않는다. 제목에 없는 사실(상표 출원·확정·계약 체결 등)을 지어내지 않는다 — '
  + "hints at·plans·considers·may·reportedly 같은 불확실한 표현은 '시사'·'검토'·'계획'·'~할 듯'·'~한 것으로 알려져'처럼 그대로 살린다. "
  // 12-01 운영: InsideEVs 「Hyundai Revealed A Battery-Swapping EV, But You Can't Have It」(미국 독자 기준 — 중국 전용)이
  // '현대차, 배터리 교체형 전기차 공개했지만 국내 출시 계획 없어'로 옮겨졌다 — 한국 신문의 '국내'는 한국이다
  + "'you·we·here·domestic·home market'처럼 외신 독자 기준의 말을 '국내'로 옮기지 않는다('국내'는 한국을 뜻한다) — 제목에 나라가 없으면 나라를 붙이지 않는다. "
  + '번역문 한 줄만 출력한다(설명·따옴표·접두어 없이).';

// 요약(kind:'summary'): 매체 RSS 본문 발췌로 한국어 2~3문장. 발췌에 없는 사실은 쓰지 않는다.
const SUMMARY_SYSTEM = '너는 한국 경제신문의 외신 담당 기자다. 아래 영어 기사(제목과 본문 발췌)를 한국어 2~3문장으로 요약한다. '
  + '발췌에 있는 사실만 쓰고 추측·평가·배경 지식·전망을 더하지 않는다. 숫자·단위·날짜는 정확히, 회사·제품 이름은 한국 언론 표기로'
  + '(Hyundai Motor→현대차, Kia→기아, LG Energy Solution→LG에너지솔루션, Samsung SDI→삼성SDI, SK On→SK온, POSCO→포스코, Korea Zinc→고려아연, '
  + 'Hanwha Qcells→한화큐셀, LS Electric→LS일렉트릭, HD Hyundai Electric→HD현대일렉트릭, LG Chem→LG화학, Lotte Chemical→롯데케미칼, '
  + 'Kumho Petrochemical→금호석유화학, Solus Advanced Materials→솔루스첨단소재, S-Oil→에쓰오일, SK Innovation→SK이노베이션, HD Hyundai Oilbank→HD현대오일뱅크, Tesla→테슬라, '
  + 'Hyundai-POSCO·Hyundai-Posco Louisiana Steel→현대제철·포스코 루이지애나 합작 제철소, Hyundai steel mill→현대제철 제철소, '
  + 'Hyundai Metaplant·HMGMA→현대차 메타플랜트, Crucible Metals→크루서블 메탈스(고려아연 미국 법인)). '
  + '금액은 원문 통화 그대로 쓴다($3 billion→30억달러, €2 billion→20억유로) — 원화로 환산하지 않는다(11-10 운영: $3 billion이 3조원으로 바뀌었다). '
  + "'may·plans·reportedly·could' 같은 불확실한 표현은 '~할 수 있다·계획·~한 것으로 알려졌다'로 살린다. 요약문만 출력한다(제목·머리말·목록 기호 없이).";
const SUMMARY_MAX_CHARS = 2600;

// 금액 미리 바꾸기(11-21): 모델이 단위를 틀린다 — 11-20 Tyrepress 'Kumho Tire seeks KRW 10 billion subsidy'가 '1조원 보조금'(실제 100억원),
// 11-10 '$3 billion'이 '3조원'. 모델에 보내기 전에 통화가 붙은 금액을 코드가 한국어 단위(조·억·만 + 원·달러·유로…)로 바꿔 넣어
// 모델은 옮겨 적기만 하게 한다. 통화 표시가 없는 숫자('10 billion parameters')는 건드리지 않는다. 원화 환산은 하지 않는다.
// 12-18 저녁: 출입처 해외 공장·합작 나라 통화도 — global.json 'numbersNotInSource'에 폴란드 합작 기사 '4.5 billion zloty'가 '4.5조 즐로티'
// (실제 45억 즐로티)로 옮겨져 걸렸다. 즐로티·루피·페소·캐나다·호주달러·포린트·코루나·헤알·리라·루피아·링깃·바트 등
const CUR_PRE = { 'US$': '달러', 'C$': '캐나다달러', 'A$': '호주달러', 'R$': '헤알', 'HK$': '홍콩달러', $: '달러', '€': '유로', '£': '파운드', '¥': '엔', KRW: '원', '₩': '원',
  '₹': '루피', EUR: '유로', USD: '달러', GBP: '파운드', JPY: '엔', RMB: '위안', CNY: '위안', PLN: '즐로티', INR: '루피', MXN: '멕시코페소', CAD: '캐나다달러',
  AUD: '호주달러', HUF: '포린트', CZK: '코루나', BRL: '헤알', TRY: '리라', VND: '동', IDR: '루피아', MYR: '링깃', THB: '바트', SGD: '싱가포르달러',
  CHF: '스위스프랑', SEK: '스웨덴크로나', NOK: '노르웨이크로네', DKK: '덴마크크로네', ZAR: '랜드', SAR: '리얄', AED: '디르함', TWD: '대만달러', HKD: '홍콩달러' };
const CUR_POST = { won: '원', dollar: '달러', dollars: '달러', euro: '유로', euros: '유로', yen: '엔', pound: '파운드', pounds: '파운드', yuan: '위안',
  zloty: '즐로티', zlotys: '즐로티', zlotych: '즐로티', rupee: '루피', rupees: '루피', peso: '페소', pesos: '페소', forint: '포린트', forints: '포린트',
  koruna: '코루나', korunas: '코루나', lira: '리라', rupiah: '루피아', ringgit: '링깃', baht: '바트', rand: '랜드', riyal: '리얄', riyals: '리얄',
  dirham: '디르함', dirhams: '디르함' };
const MULT = { trillion: 1e12, trn: 1e12, tn: 1e12, billion: 1e9, bn: 1e9, b: 1e9, million: 1e6, mn: 1e6, mln: 1e6, m: 1e6 };
const CUR_CODES = 'KRW|EUR|USD|GBP|JPY|RMB|CNY|PLN|INR|MXN|CAD|AUD|HUF|CZK|BRL|TRY|VND|IDR|MYR|THB|SGD|CHF|SEK|NOK|DKK|ZAR|SAR|AED|TWD|HKD';
const CUR_WORDS = 'won|dollars?|euros?|yen|pounds?|yuan|zloty(?:s|ch)?|rupees?|pesos?|forints?|korunas?|lira|rupiah|ringgit|baht|rand|riyals?|dirhams?';
const MONEY = new RegExp(`(US\\$|C\\$|A\\$|R\\$|HK\\$|\\$|€|£|¥|₩|₹|\\b(?:${CUR_CODES}))\\s?(\\d[\\d,]*(?:\\.\\d+)?)\\s?(trillion|billion|million|trn|tn|bn|mln|mn|b|m)\\b`
  + `(?:\\s(${CUR_WORDS})\\b)?|(\\d[\\d,]*(?:\\.\\d+)?)\\s?(trillion|billion|million|trn|tn|bn|mln|mn)\\s(${CUR_WORDS})\\b`, 'gi');

export function koAmount(v) {
  const jo = Math.floor(v / 1e12);
  const eok = Math.floor((v % 1e12) / 1e8);
  const man = Math.round((v % 1e8) / 1e4);
  const parts = [jo ? `${jo}조` : '', eok ? `${eok}억` : '', man ? `${man}만` : ''].filter(Boolean);
  return parts.length ? parts.join('') : String(Math.round(v));
}

export function prescaleMoney(text) {
  return String(text ?? '').replace(MONEY, (all, pre, n1, m1, post1, n2, m2, post2) => {
    const num = Number(String(n1 ?? n2).replace(/,/g, ''));
    const mult = MULT[String(m1 ?? m2).toLowerCase()];
    const unit = pre ? CUR_PRE[pre.toUpperCase()] ?? CUR_PRE[pre] : CUR_POST[String(post2).toLowerCase()];
    if (!Number.isFinite(num) || !mult || !unit) return all;
    return `${koAmount(num * mult)}${unit}`;
  });
}

export function cleanSummary(text) {
  const lines = String(text ?? '').split('\n').map((l) => l.replace(/^\s*(?:[-•*·]|\d+[.)])\s*/, '').replace(/^(요약|한국어 요약)\s*[:：]\s*/, '').trim()).filter(Boolean);
  const t = lines.join(' ').replace(/\s+/g, ' ').trim();
  return /[가-힣]/.test(t) && t.length >= 20 && t.length <= 700 ? t : '';
}

export function cleanOutput(text) {
  let t = String(text ?? '').trim().split('\n').find((l) => l.trim()) ?? '';
  t = t.replace(/^(번역|한국어|제목)\s*[:：]\s*/, '').replace(/^["'“”‘’「」]+|["'“”‘’「」]+$/g, '').trim();
  t = t.replace(/\s+-\s*$/, '').trim();   // 끝에 남은 ' -'(매체 이름을 빼다 남은 것)
  return /[가-힣]/.test(t) && t.length <= 400 ? t : '';
}

// 12-18: 12-17 밤부터 외신 제목 번역이 모두 보조 번역기로 넘어갔는데(워커 번역 0건) 이유를 알 수 없었다 — 모델마다 실패 이유(오류 글 앞부분·
// 응답 꼴)를 모아 실패 결과에 'reason'으로 돌려준다(키·토큰 없음). 응답 꼴은 예전 { response }와 OpenAI 꼴 { choices[0].message.content } 둘 다 읽는다
const modelName = (m) => String(m).split('/').pop();
const errText = (e) => String(e?.message ?? e ?? '').replace(/\s+/g, ' ').slice(0, 90);
export const llmText = (r) => (typeof r?.response === 'string' ? r.response
  : typeof r?.result?.response === 'string' ? r.result.response
    : typeof r?.choices?.[0]?.message?.content === 'string' ? r.choices[0].message.content : '');

// 12-18: 이 계정에서 쓸 수 없는 모델(5018 'This account is not allowed to access' · 5035 유료 요금제 전용)은 이 작업자(isolate)가 살아 있는 동안
// 다시 부르지 않는다(gemma-3-12b-it가 글마다 5018). 한도 소진(4006)은 모델 탓이 아니라 여기 넣지 않는다
export const NO_ACCESS = /\b50(18|35)\b|not allowed to access|requires? (the )?workers paid/i;
const noAccess = new Set();

// 12-18: Workers AI 사용량 눈금 — 무료 하루 한도(10,000 neurons)가 언제·어디에 쓰이는지 몰랐다(12-17 밤 소진, 12-18 13:25 잠깐 풀린 뒤 14:11 다시 소진).
// 부를 때마다 모델·종류(제목 하나·제목 묶음·요약·번역 전용 모델)·성공·한도 소진·토큰을 모아 요청 끝에 저장소(ai_use, 시간별)에 더한다.
// 토큰은 응답의 usage(prompt_tokens·completion_tokens)를 쓰고, 없으면 글자 수로 어림한다(est). 글자·번역문은 저장하지 않는다
export const NEURONS_PER_M = {   // [입력, 출력] neurons per M tokens — developers.cloudflare.com/workers-ai/platform/pricing (12-18 확인)
  'llama-4-scout-17b-16e-instruct': [24545, 77273],
  'llama-3.3-70b-instruct-fp8-fast': [26668, 204805],
  'llama-3.1-8b-instruct': [25608, 75147],
  'm2m100-1.2b': [31050, 31050],
  // 01-03: 다른 AI 교차 확인(cross_check.mjs)의 무료 모델 — 같은 가격표(2027-01-02 확인)
  'gpt-oss-120b': [31818, 68182],
  'gpt-oss-20b': [18182, 27273],
  'gemma-4-26b-a4b-it': [9091, 27273],
};
export const approxTokens = (s) => {
  const t = String(s ?? '');
  const ascii = (t.match(/[\x00-\x7f]/g) ?? []).length;
  return Math.ceil(ascii / 4 + (t.length - ascii) / 1.5);
};
function meter(uses, model, kind, { r, err, input = '', output = '', why = '' } = {}) {
  if (!Array.isArray(uses)) return;
  const u = r?.usage ?? r?.result?.usage;
  const real = Number.isFinite(u?.prompt_tokens) && Number.isFinite(u?.completion_tokens);
  // 12-18: 한도 소진 밖의 오류는 Workers AI 오류 번호를 종류 뒤에 붙여 둔다('batch:5007') — '그 밖의 실패'가 llama-3.1-8b 12번인데 까닭을 몰랐다
  // 12-19: 오류가 아닌 실패(묶음 번호 겹침 dup·범위 밖 range)도 까닭을 붙인다 — 오류 번호가 없어 '쓸 한국어 없음'과 구분이 안 됐다
  const code = err && !QUOTA_OUT.test(errText(err)) ? ((/\b(\d{4})\b/.exec(errText(err)) ?? [])[1] ?? 'err') : (!err && why ? why : '');
  uses.push({ model: modelName(model), kind: code ? `${kind}:${code}` : kind, ok: !err && Boolean(output), quota: Boolean(err) && QUOTA_OUT.test(errText(err)),
    tin: err ? 0 : real ? u.prompt_tokens : approxTokens(input), tout: err ? 0 : real ? u.completion_tokens : approxTokens(output), est: !err && !real });
}
// radar_health 한 줄: 오늘(00:00 UTC = 09:00 KST부터) 사용량을 문서 요율로 뉴런 어림, 종류별·시간별(KST), 최근 한도 소진 → 다시 성공한 시각
const KIND_KO = { summary: '요약', batch: '제목 묶음', title: '제목 하나씩', retry: '묶음에서 빠져 하나씩', mt: '번역 전용 모델' };
export function aiUseLine(rows, now) {
  if (!Array.isArray(rows) || !rows.length) return '';
  const day0 = new Date(Math.floor(now.getTime() / 86400000) * 86400000).toISOString().slice(0, 13);
  const kst = (hour) => {
    const d = new Date(Date.parse(`${hour}:00:00Z`) + 9 * 3600000);
    return { md: `${String(d.getUTCMonth() + 1).padStart(2, '0')}-${String(d.getUTCDate()).padStart(2, '0')}`, h: `${String(d.getUTCHours()).padStart(2, '0')}시` };
  };
  const nr = (r) => { const rate = NEURONS_PER_M[r.model]; return rate ? (Number(r.tin) * rate[0] + Number(r.tout) * rate[1]) / 1e6 : null; };
  const sum = (xs, k) => xs.reduce((a, r) => a + Number(r[k] || 0), 0);
  const tok = (v) => (v >= 1e4 ? `${(v / 1e4).toFixed(1)}만` : String(v));
  const today = rows.filter((r) => r.hour >= day0);
  const parts = [];
  if (today.length) {
    const neurons = today.reduce((a, r) => a + (nr(r) ?? 0), 0);
    const noRate = today.filter((r) => nr(r) === null && (Number(r.tin) || Number(r.tout))).reduce((a, r) => a + Number(r.calls), 0);
    const kindOf = (r) => String(r.kind).split(':')[0];
    const kinds = Object.entries(today.reduce((a, r) => ({ ...a, [kindOf(r)]: (a[kindOf(r)] ?? 0) + (nr(r) ?? 0) }), {}))
      .filter(([, v]) => v >= 1).sort((a, b) => b[1] - a[1]).map(([k, v]) => `${KIND_KO[k] ?? k} ${Math.round(v).toLocaleString('en-US')}`);
    const hours = new Map();
    for (const r of today) {
      const h = hours.get(r.hour) ?? { ok: 0, quota: 0, calls: 0 };
      h.ok += Number(r.ok); h.quota += Number(r.quota); h.calls += Number(r.calls);
      hours.set(r.hour, h);
    }
    // 시간마다 성공/호출(한도 소진 응답) — 한도가 하루 한 번(00:00 UTC) 차는지, 낮에 조금씩 풀리는지 보려고(12-18: 13:25·16:30께 잠깐 풀림)
    const timeline = [...hours].map(([hour, h]) => `${kst(hour).h} ${h.ok}/${h.calls}${h.quota ? `(소진 ${h.quota})` : ''}`);
    const est = sum(today, 'est');
    const calls = sum(today, 'calls');
    const ok = sum(today, 'ok');
    const quota = sum(today, 'quota');
    const other = calls - ok - quota;
    // 12-18: '그 밖의 실패'가 어느 모델·종류에서 나는지(한도 소진 시간대 18시 호출 21 중 7 — 쓸 수 없는 모델인지 한국어 없는 답인지 몰랐다)
    const otherBy = new Map();
    for (const r of today) {
      const n = Number(r.calls) - Number(r.ok) - Number(r.quota);
      const [base, code] = String(r.kind).split(':');
      const key = `${r.model} ${KIND_KO[base] ?? base}${code ? `(오류 ${code})` : ''}`;
      if (n > 0) otherBy.set(key, (otherBy.get(key) ?? 0) + n);
    }
    const otherNote = [...otherBy].sort((a, b) => b[1] - a[1]).slice(0, 4).map(([k, n]) => `${k} ${n}`).join(', ');
    parts.push(`약 ${Math.round(neurons).toLocaleString('en-US')}뉴런 / 무료 10,000${noRate ? ` (요율 모르는 모델 ${noRate}번 뺌)` : ''}`,
      `호출 ${calls}(성공 ${ok} · 한도 소진 응답 ${quota}${other ? ` · 그 밖의 실패 ${other}(쓸 한국어 없음·모델 못 씀 등${otherNote ? ` — ${otherNote}` : ''})` : ''})`,
      `토큰 입력 ${tok(sum(today, 'tin'))} · 출력 ${tok(sum(today, 'tout'))}${est ? `(글자 수 어림 ${est}번)` : ''}`);
    if (kinds.length) parts.push(`종류별 ${kinds.join(' · ')}`);
    if (timeline.length) parts.push(`시간별(KST) 성공/호출 ${timeline.join(' · ')}`);
  } else parts.push('오늘 호출 없음');
  // 최근 기록에서 처음 한도 소진 응답이 나온 시각과 그 뒤 처음 다시 성공한 시각(무료 한도가 언제 다시 차는지 보려고)
  const all = [...rows].sort((a, b) => (a.hour < b.hour ? -1 : 1));
  const out = all.find((r) => Number(r.quota));
  const back = out && all.find((r) => r.hour > out.hour && Number(r.ok));
  if (out) parts.push(`최근 기록: 한도 소진 처음 ${kst(out.hour).md} ${kst(out.hour).h}${back ? ` → 다시 성공 ${kst(back.hour).md} ${kst(back.hour).h}` : ' → 그 뒤 성공 없음'}`);
  return `[기자 전용] · Workers AI 사용(오늘 09:00 KST부터 · 문서 요율로 어림): ${parts.join(' · ')}`;
}

export function sumUses(uses) {
  const by = new Map();
  for (const x of uses ?? []) {
    const k = `${x.model}|${x.kind}`;
    const a = by.get(k) ?? { model: x.model, kind: x.kind, calls: 0, ok: 0, quota: 0, tin: 0, tout: 0, est: 0 };
    a.calls += 1; a.ok += x.ok ? 1 : 0; a.quota += x.quota ? 1 : 0; a.tin += x.tin; a.tout += x.tout; a.est += x.est ? 1 : 0;
    by.set(k, a);
  }
  return [...by.values()];
}

async function viaLlm(env, text, kind = 'title', errs = [], uses = null, tag = '') {
  const order = (goodModel ? [goodModel, ...LLM_MODELS.filter((m) => m !== goodModel)] : LLM_MODELS).filter((m) => !noAccess.has(m));
  const summary = kind === 'summary';
  // 12-19: 묶음에서 빠져(번호 어긋남·숫자·로마자 검사) 하나씩 다시 옮긴 제목은 눈금 종류를 'retry'로 — 12-18 '제목 하나씩' 3,385뉴런 가운데
  // 묶음에서 빠진 것과 처음부터 하나씩 온 것이 얼마인지 몰랐다
  const mk = summary ? 'summary' : tag || 'title';
  for (const model of order) {
    const system = summary ? SUMMARY_SYSTEM : SYSTEM;
    try {
      const r = await env.AI.run(model, { messages: [{ role: 'system', content: system }, { role: 'user', content: text }],
        max_tokens: summary ? 360 : 160, temperature: 0.1 });
      const raw = llmText(r);
      const ko = summary ? cleanSummary(raw) : cleanOutput(raw);
      meter(uses, model, mk, { r, input: system + text, output: ko ? raw : '' });
      if (ko) { goodModel = model; return { ko, status: summary ? 'summarized_ai' : 'translated_ai', model }; }
      errs.push(`${modelName(model)}: ${raw ? '쓸 한국어 없음' : `응답 꼴 ${Object.keys(r ?? {}).slice(0, 5).join(',') || '빈 값'}`}`);
    } catch (e) {   // 없는 모델·일시 용량 초과 — 다음 모델
      errs.push(`${modelName(model)}: ${errText(e)}`);
      meter(uses, model, mk, { err: e });
      if (NO_ACCESS.test(errText(e))) noAccess.add(model);
      if (QUOTA_OUT.test(errText(e))) break;   // 무료 한도(4006)는 계정 전체 — 다른 모델도 같은 답이라 더 안 부른다
    }
  }
  return null;
}

// 12-18: 제목 묶음 번역 — Workers AI 무료 일일 한도(10,000 neurons)가 12-17 밤·12-18 낮에 거듭 바닥났다. 제목 하나마다 긴 지시문(SYSTEM)을
// 다시 보내 한도를 썼다 — 제목 여럿(최대 BATCH_MAX)을 번호를 붙여 한 번에 옮긴다(지시문 한 번). 번호가 겹치거나 범위 밖이면 묶음 전체를
// 믿지 않고, 원문의 두 자리 넘는 숫자가 번역에 없는 줄은 받지 않는다(번호가 밀려 다른 제목 번역이 붙는 것 막기) — 못 받은 줄은 하나씩 다시
export const BATCH_MAX = 8;
const BATCH_NOTE = ' 여러 제목이 번호와 함께 주어진다. 제목마다 같은 번호를 붙여 한 줄에 하나씩, 입력과 같은 수만큼 옮긴다(예: "1. 번역"). '
  + '번호와 번역 말고 다른 말은 쓰지 않는다.';

// 12-19: 같은 번호가 두 번 나와도 그중 한국어 줄이 꼭 하나면 그 줄을 쓴다 — 작은 모델이 원문을 번호째 되풀이하고 번역을 붙이는 꼴
// ('1. Hyundai …' / '1. 현대차 …')이 묶음 전체를 버리게 했다고 본다(12-18 하루 묶음 11번 실패 → 그 제목들이 하나씩 다시 번역돼
// '제목 하나씩'이 무료 한도의 대부분 3,385뉴런). 한국어 줄이 둘 이상이거나 없으면 예전처럼 어긋남(null)
export function batchProblem(raw, n) {
  const cands = Array.from({ length: n }, () => []);
  for (const line of String(raw ?? '').split(/\r?\n/)) {
    const m = /^\s*(\d{1,2})\s*[.)\]:：]\s*(.+?)\s*$/.exec(line);
    if (!m) continue;
    const i = Number(m[1]) - 1;
    if (i < 0 || i >= n) return { why: 'range' };
    cands[i].push(m[2]);
  }
  const out = [];
  for (const c of cands) {
    if (c.length <= 1) { out.push(c[0] ?? ''); continue; }
    const ko = c.filter((x) => /[가-힣]/.test(x));
    if (ko.length !== 1) return { why: 'dup' };
    out.push(ko[0]);
  }
  return { lines: out };
}
export const parseBatch = (raw, n) => batchProblem(raw, n).lines ?? null;

// 12-18 저녁: 숫자는 값으로 견준다 — 지시문 예시대로 옮긴 '4억5천만달러'(원문 미리 바꾸기는 '4억5000만달러')와 '65,432대'를 옮긴
// '6만5432대'가 글자로는 달라 맞는 묶음 줄을 버리고 하나씩 다시 불렀다(12-18 19시: 하나씩 616뉴런 · 묶음 29뉴런).
// 숫자 묶음(숫자와 조·억·만·천·백)을 한 값으로 읽는다: 4억5천만 = 4.5e8, 6만5432 = 65432, 1조2000억 = 1.2e12
export function numberValues(text) {
  const out = [];
  const big = { 만: 1e4, 억: 1e8, 조: 1e12 };
  const small = { 천: 1000, 백: 100 };
  // 큰 단위(조·억·만) 뒤에는 띄어 쓴 수가 이어질 수 있고('4억 5000만'), 천·백 뒤의 수는 붙여 쓴 것만('5천3백') — '5천 3.55%'는 두 수
  for (const m of String(text ?? '').matchAll(/\d[\d,]*(?:\.\d+)?(?:\s*(?:조|억|만)(?:\s*\d[\d,]*(?:\.\d+)?)?|(?:천|백)(?:\d[\d,]*(?:\.\d+)?)?)*/g)) {
    let total = 0;
    let group = 0;
    let cur = null;
    let lastBig = Infinity;
    for (const t of m[0].matchAll(/(\d[\d,]*(?:\.\d+)?)|(조|억|만|천|백)/g)) {
      if (t[1] !== undefined) {
        cur = Number.parseFloat(t[1].replace(/,/g, ''));
      } else if (small[t[2]]) {
        group += (cur ?? 1) * small[t[2]];
        cur = null;
      } else {
        // 같은 크기나 더 큰 단위가 다시 오면 새 금액('4억 5천만 4억 …')
        if (big[t[2]] >= lastBig) { out.push(total); total = 0; }
        total += (group + (cur ?? 0)) * big[t[2]];
        group = 0;
        cur = null;
        lastBig = big[t[2]];
      }
    }
    const v = total + group + (cur ?? 0);
    if (Number.isFinite(v)) out.push(v);
  }
  return out;
}

export function numbersKept(src, ko) {
  const key = (v) => String(Math.round(v * 1e6) / 1e6);
  const have = new Set(numberValues(ko).map(key));
  // 두 자리 넘는 수만(예전과 같음: 한 자리 수는 '3분기'·'2위'처럼 옮기며 바뀌기 쉽다)
  return numberValues(src).filter((v) => Math.abs(v) >= 10).every((v) => have.has(key(v)));
}

// 번역에 남은 로마자 이름(BYD·CATL·LS 등)은 그 원문에도 있어야 한다 — 번호가 밀려 다른 제목의 번역이 붙으면 대개 여기서 걸린다.
// 12-18 저녁: 흔한 약어(EV·SUV·AI·CEO 등)는 모델이 풀어 쓴 원문을 줄여 옮기기도 한다('electric vehicle' → 'EV') — 이것만으로 버리지 않는다
const LATIN_OK = new Set(['ev', 'evs', 'suv', 'suvs', 'ai', 'ceo', 'cfo', 'cto', 'coo', 'ess', 'bev', 'phev', 'hev', 'ipo', 'r&d', 'q1', 'q2', 'q3', 'q4']);
export function latinKept(src, ko) {
  const s = String(src ?? '').toLowerCase();
  return (String(ko ?? '').match(/[A-Za-z][A-Za-z0-9&-]+/g) ?? []).every((w) => LATIN_OK.has(w.toLowerCase()) || s.includes(w.toLowerCase()));
}

// 12-18 저녁: 외신 설명(최대 900자)도 묶음으로 온다 — 제목 기준 줄마다 60토큰이면 긴 설명 번역이 잘린다. 줄마다 원문 길이에 맞춘 상한
// (요금은 실제 출력 토큰만큼이라 상한을 넉넉히 둬도 더 나가지 않는다)
export const batchMaxTokens = (texts) => texts.reduce((a, t) => a + Math.max(60, Math.min(400, approxTokens(t) * 2 + 20)), 0) + 40;

async function viaLlmBatch(env, texts, errs = [], uses = null) {
  const order = (goodModel ? [goodModel, ...LLM_MODELS.filter((m) => m !== goodModel)] : LLM_MODELS).filter((m) => !noAccess.has(m));
  for (const model of order) {
    const user = texts.map((t, i) => `${i + 1}. ${t}`).join('\n');
    try {
      const r = await env.AI.run(model, { messages: [{ role: 'system', content: SYSTEM + BATCH_NOTE },
        { role: 'user', content: user }], max_tokens: batchMaxTokens(texts), temperature: 0.1 });
      const parsed = batchProblem(llmText(r), texts.length);
      const lines = parsed.lines ?? null;
      meter(uses, model, 'batch', { r, input: SYSTEM + BATCH_NOTE + user, output: lines ? llmText(r) : '', why: parsed.why });
      if (!lines) { errs.push(`${modelName(model)}: 묶음 번호 꼴 어긋남(${parsed.why})`); continue; }
      goodModel = model;
      return lines.map((line, i) => {
        const ko = cleanOutput(line);
        return ko && numbersKept(texts[i], ko) && latinKept(texts[i], ko) ? { ko, status: 'translated_ai', model, batch: true } : null;
      });
    } catch (e) {
      errs.push(`${modelName(model)}: ${errText(e)}`);
      meter(uses, model, 'batch', { err: e });
      if (NO_ACCESS.test(errText(e))) noAccess.add(model);
      if (QUOTA_OUT.test(errText(e))) break;   // 무료 한도(4006)는 계정 전체(번역 전용 모델도 같은 한도)
    }
  }
  return null;
}

async function viaMt(env, text, errs = [], uses = null) {
  try {
    const r = await env.AI.run(MT_MODEL, { text, source_lang: 'english', target_lang: 'korean' });
    const ko = cleanOutput(r?.translated_text ?? r?.result?.translated_text);
    meter(uses, MT_MODEL, 'mt', { r, input: text, output: ko ? String(r?.translated_text ?? r?.result?.translated_text ?? '') : '' });
    if (ko) return { ko, status: 'translated_ai_mt', model: MT_MODEL };
    errs.push(`${modelName(MT_MODEL)}: 쓸 한국어 없음`);
  } catch (e) { errs.push(`${modelName(MT_MODEL)}: ${errText(e)}`); meter(uses, MT_MODEL, 'mt', { err: e }); }
  return null;
}

export async function translateRoute(request, env) {
  const m = /^Bearer\s+([A-Za-z0-9_-]{16,128})$/.exec(request.headers.get('Authorization') ?? '');
  if (!m || !(await safeEqual(m[1], env?.MCP_ACCESS_TOKEN))) return new Response('Not found', { status: 404 });
  if (request.method !== 'POST') return new Response('Method not allowed', { status: 405, headers: { Allow: 'POST' } });
  if (!env.AI || typeof env.AI.run !== 'function') return Response.json({ error: 'Workers AI 바인딩 없음' }, { status: 503 });
  let body;
  try { body = await request.json(); } catch { return Response.json({ error: 'bad json' }, { status: 400 }); }
  const kind = body?.kind === 'summary' ? 'summary' : 'title';
  const texts = Array.isArray(body?.texts) ? body.texts.slice(0, MAX_TEXTS).map((t) => String(t ?? '').slice(0, kind === 'summary' ? SUMMARY_MAX_CHARS : MAX_CHARS)) : [];
  if (!texts.length) return Response.json({ error: 'texts 없음' }, { status: 400 });
  // 12-18: 같은 글(같은 지시문)은 저장한 번역을 돌려주고 Workers AI를 부르지 않는다. 저장소가 안 되면 그냥 번역한다
  const ctx = { env, now: new Date() };
  const pres = texts.map((t) => prescaleMoney(t));
  const keys = await Promise.all(pres.map((t) => (t.trim() ? trCacheKey(kind, t) : null)));
  let cached = new Map();
  if (env.STORE && keys.some(Boolean)) {
    try { cached = new Map((await storeOp(ctx, 'trcache.get', { keys: keys.filter(Boolean) })).rows.map((r) => [r.key, r])); } catch { cached = new Map(); }
  }
  const results = [];
  const save = [];
  const uses = [];
  let quotaOut = '';
  // 12-18: 제목 묶음(batch: true) — 저장에 없는 제목을 BATCH_MAX개씩 한 번에. 못 받은 줄은 아래에서 하나씩
  const batched = new Map();
  const tried = new Set();   // 묶음으로 보냈던 글(못 받으면 아래에서 하나씩 — 눈금 'retry')
  if (kind === 'title' && body?.batch === true) {
    const miss = texts.map((t, i) => i).filter((i) => texts[i].trim() && !cached.has(keys[i]));
    for (let k = 0; k < miss.length && !quotaOut; k += BATCH_MAX) {
      const part = miss.slice(k, k + BATCH_MAX);
      const errs = [];
      if (part.length > 1) part.forEach((i) => tried.add(i));
      const got = part.length > 1 ? await viaLlmBatch(env, part.map((i) => pres[i]), errs, uses) : null;
      if (!got && errs.some((e) => QUOTA_OUT.test(e))) quotaOut = `한도 소진 — ${errs.join(' | ')}`.slice(0, 300);
      (got ?? []).forEach((res, j) => { if (res) batched.set(part[j], res); });
    }
  }
  for (const [i, text] of texts.entries()) {
    if (!text.trim()) { results.push({ ko: '', status: 'empty' }); continue; }
    const hit = cached.get(keys[i]);
    if (hit) { results.push({ ko: hit.ko, status: hit.status, model: hit.model, cached: true }); continue; }
    const fromBatch = batched.get(i);
    if (fromBatch) { save.push({ key: keys[i], ko: fromBatch.ko, status: fromBatch.status, model: fromBatch.model }); results.push(fromBatch); continue; }
    // 한도 소진(4006)을 한 번 받으면 이 요청의 나머지 글은 부르지 않는다(모델 다섯을 글마다 두드리지 않게)
    if (quotaOut) { results.push({ ko: '', status: 'failed', reason: quotaOut }); continue; }
    // 요약은 언어 모델로만(번역 전용 모델로 긴 본문을 옮기면 요약이 아니라 번역이 된다)
    const errs = [];
    // 번역 전용 모델(m2m100)도 같은 무료 한도를 쓴다 — 언어 모델이 4006이면 부르지 않는다
    const res = (await viaLlm(env, pres[i], kind, errs, uses, tried.has(i) ? 'retry' : ''))
      ?? (kind === 'title' && !errs.some((e) => QUOTA_OUT.test(e)) ? await viaMt(env, pres[i], errs, uses) : null)
      ?? { ko: '', status: 'failed', reason: errs.join(' | ').slice(0, 300) };
    if (res.status === 'failed' && errs.some((e) => QUOTA_OUT.test(e))) quotaOut = `한도 소진 — ${res.reason}`.slice(0, 300);
    if (res.ko && res.status !== 'failed') save.push({ key: keys[i], ko: res.ko, status: res.status, model: res.model ?? '' });
    results.push(res);
  }
  if (save.length && env.STORE) {
    try { await storeOp(ctx, 'trcache.put', { rows: save }); } catch { /* 저장 실패 — 번역 결과는 그대로 돌려준다 */ }
  }
  if (uses.length && env.STORE) {   // 사용량 눈금(시간은 UTC 'YYYY-MM-DDTHH') — 실패해도 번역 결과는 그대로
    try { await storeOp(ctx, 'aiuse.add', { hour: ctx.now.toISOString().slice(0, 13), rows: sumUses(uses) }); } catch { /* 눈금 저장 실패 */ }
  }
  return Response.json({ results }, { headers: { 'Cache-Control': 'no-store' } });
}

// Workers AI 무료 일일 한도 소진(4006 'daily free allocation') — 문서상 00:00 UTC에 다시 차지만 12-18엔 13:25 KST께 풀렸다(시각을 단정하지 않음)
export const QUOTA_OUT = /\b4006\b|daily free allocation/i;

// 번역 저장 열쇠: (종류·지시문·원문)의 SHA-256 앞 32자 — 지시문을 고치면 열쇠가 바뀌어 다시 번역한다
export async function trCacheKey(kind, text) {
  const prompt = kind === 'summary' ? SUMMARY_SYSTEM : SYSTEM;
  const buf = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(`${kind}\n${prompt}\n${text}`));
  return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, '0')).join('').slice(0, 32);
}
