// 처리 장부(11-13 기자: "단독 달라고 했는데 같은 것만 반복해 가져온다").
// 기자가 킬·보류(답변 대기·예약·후배 토스)·작성 중으로 남긴 취재 패키지와 판정을 레이더 항목에 잇는다.
// 그날 단독 요청에 나온 6건(영국 후판 AD0071, 영국 PVC, 한화 ITC 1494, 기아 조지아 OSHA, HPLS 루이지애나, 현대차 안성 공장)이
// 모두 이미 처리한 건이었다 — 패키지는 이름이 따로라 레이더 항목 id와 이어지지 않았고, 11-12에 접은 포스코 한정어업 회의록도
// A·'미보도 후보'로 계속 떴다.
//
// 잇는 길 세 가지(위에서부터 확실한 순):
//  ① 패키지에 적힌 레이더 항목 id(package_save의 item_ids → 본문 끝 '연결한 레이더 항목:' 줄, 본문 속 'id …')
//  ② 패키지 본문에 적힌 원문 주소가 항목 원문 주소와 같음
//  ③ 낱말: 같은 출입처 + (사건 번호·문서 번호 같은 부호 1개, 또는 주제 낱말 2개 이상이고 그중 하나는 흔하지 않은 낱말)
// ③은 그 패키지를 남긴 때(+하루)보다 먼저 잡힌 항목에만 쓴다 — 그 뒤 새로 잡힌 항목은 새 사실일 수 있어 숨기지 않고
// '비슷한 건 처리 이력'으로만 알린다(예: 답변 대기 중인 OSHA 점검에 위반 통지가 새로 붙는 경우).
import { BEAT_TEAMS, REGISTRY_NAMES } from './common.mjs';
import { packageLinks, storeOp } from './store.mjs';

export const LOG_NAME = /^(?:morning|afternoon|alert)-\d{8}$/;
// 단독 추천에서 빼는 상태. '앞서 추천'(미발제·확인 필요 패키지)은 빼지 않고 따로 보여 준다.
export const EXCLUDING = new Set(['접음', '보류', '발제함', '킬', '씀', '봤음']);
const STATE_OF = { 접음: '접음', 보류: '보류', 발제함: '발제함', '미발제·확인 필요': '앞서 추천' };
const DAY = 86400000;

// 출입처 이름과 흔한 다른 표기(공시 법인명·영문·그룹 약칭). 제목에서 회사를 찾는 데만 쓴다.
const EXTRA = { 현대차: ['현대자동차', 'Hyundai', 'HMGMA', '제네시스'], 기아: ['KIA', 'Kia'], 포스코: ['POSCO'], 한화솔루션: ['한화큐셀', '한화', 'Hanwha', 'Qcells'],
  한국타이어: ['Hankook'], 금호타이어: ['Kumho Tire'], 현대제철: ['Hyundai Steel'], 고려아연: ['Korea Zinc'], LG화학: ['LG Chem'], 롯데케미칼: ['Lotte Chemical'],
  두산에너빌리티: ['Doosan'], 한국GM: ['GM Korea', '한국지엠'], HL만도: ['만도'], 현대모비스: ['Mobis', '모비스'], 태광: ['태광산업'], OCI: ['OCI홀딩스'],
  LS전선: ['LS Cable'], LS일렉트릭: ['LS Electric'], HD현대일렉트릭: ['HD Hyundai Electric'], 세아제강: ['SeAH'], KG스틸: ['KG Steel'],
  솔루스첨단소재: ['Solus Advanced Materials', 'Volta Energy Solutions'] };
const ALIASES = (() => {
  const out = [];
  for (const b of Object.values(BEAT_TEAMS).flat()) out.push([b, b]);
  for (const [raw, b] of Object.entries(REGISTRY_NAMES)) if (raw.length >= 3) out.push([raw, b]);
  for (const [b, list] of Object.entries(EXTRA)) for (const a of list) out.push([a, b]);
  return out.sort((a, b) => b[0].length - a[0].length);
})();
// 회사 찾기는 정규식 두 번으로 끝낸다. 11-13 운영: 항목 하나를 장부 줄마다 다시, 별칭 100여 개를 하나씩 찾다가(영문 별칭은 그때마다 정규식을 새로 만들었다)
// Worker CPU 한도를 넘겨 scoop_desk·radar_today·us_litigation이 오류 1102(HTTP 503)로 끊겼다.
const escRe = (w) => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
const LATIN_ALIAS = /^[A-Za-z .&-]+$/;
// 느린 기준 구현(별칭마다 따로) — 아래 빠른 구현의 준비와 테스트 대조에만 쓴다
export function companiesInSlow(text) {
  const t = String(text ?? '');
  const low = t.toLowerCase();
  const out = new Set();
  for (const [alias, beat] of ALIASES) {
    if (LATIN_ALIAS.test(alias) ? new RegExp(`(?<![A-Za-z])${escRe(alias.toLowerCase())}(?![A-Za-z])`).test(low) : t.includes(alias)) out.add(beat);
  }
  return out;
}
// 긴 별칭이 먼저 맞으면 그 안에 든 짧은 별칭(Hyundai Steel 속 Hyundai, 포스코홀딩스 속 포스코)은 따로 안 잡히므로, 별칭마다 '그 글자에서 찾아지는 출입처 전부'를 미리 적어 둔다
const FINDER = (() => {
  const latin = new Map();
  const other = new Map();
  for (const [alias] of ALIASES) (LATIN_ALIAS.test(alias) ? latin : other).set(LATIN_ALIAS.test(alias) ? alias.toLowerCase() : alias, [...companiesInSlow(alias)]);
  const alt = (m) => [...m.keys()].sort((x, y) => y.length - x.length).map(escRe).join('|');
  return { latin, other, latinRe: new RegExp(`(?<![a-z])(?:${alt(latin)})(?![a-z])`, 'g'), otherRe: new RegExp(alt(other), 'g') };
})();
export function companiesIn(text) {
  const t = String(text ?? '');
  const out = new Set();
  if (!t) return out;
  for (const m of t.matchAll(FINDER.otherRe)) for (const b of FINDER.other.get(m[0]) ?? []) out.add(b);
  for (const m of t.toLowerCase().matchAll(FINDER.latinRe)) for (const b of FINDER.latin.get(m[0]) ?? []) out.add(b);
  return out;
}

// 제목 앞머리 표시([킬]·[답변 대기] …)와 ' — ' 뒤 사유를 뗀 주제 부분
export const subjectOf = (title) => String(title ?? '').replace(/^(?:\s*\[[^\]]*\]\s*)+/, '').split(/\s+[—–]\s+/)[0].trim();

// 낱말 대조에서 빼는 것: 기록 자체의 말(판단·접음…), 어느 건에나 붙는 말, 기관 이름
const STOP = new Set(['기자', '판단', '접음', '보류', '답변', '대기', '재추천', '금지', '관련', '확인', '회사', '단독', '작성', '기사', '보강', '메모', '예약', '후배', '토스',
  '문의', '가능성', '검증용', '공식', '서면', '미상', '약함', '약한', '단서', '용도', '이미', '보도', '무응답', '이유', '의미', '없음', '기준', '미보도', '현지', '출입처',
  '한국산', '중국산', '국내', '해외', '사업장', '주식회사', '앞서', '추천', '가치', '각도', '이후', '진행', '예정', '결과', '여부', '필요', '종합']);
// 흔한 업무 낱말: 맞아도 '흔하지 않은 낱말'로는 안 센다(같은 회사의 다른 건과 겹치기 쉽다)
const COMMON = new Set(['반덤핑', '상계관세', '세이프가드', '공장등록', '건축허가', '가동중지', '서비스', '캠페인', '보증연장', '공급계약', '계약해지', '구제신청',
  '부당노동행위', '부당해고', '행정소송', '손해배상', '최종판정', '예비판정', '잠정관세', '덤핑방지관세', '유상증자', '자기주식', '임원명단', '사외이사', '대표이사',
  '무상수리', '리콜', '결함조사', '회생절차', '가처분', '임단협', '쟁의행위', '조정신청', '수출', '수입', '생산', '판매', '증설', '신축', '증축', '투자', '특허', '상표',
  '소송', '제소', '판결', '조사', '신청', '개시', '계약', '해지', '점검', '통지', '공시', '정정', '인사', '선임', '사임', '파업', '교섭', '조정', '심판', '공장', '목록',
  // 직함·인사 낱말(11-22 운영: '롯데정밀화학 장사범 사외이사 · 고려아연 출신 · 경력 고려아연 부사장' 줄이 '부사장'·'출신'만으로
  // '고려아연 최병권 부사장(국회 수석전문위원 출신) 등 3분기 신규 임원' 접음 패키지의 〔이미 처리〕로 찍혔다)
  '부회장', '부사장', '사장', '회장', '전무', '상무', '임원', '출신', '신규', '영입', '승진', '퇴임']);
// 기관 약칭: 맞아도 흔한 낱말로 센다(같은 회사의 다른 건에도 늘 붙는다)
const AGENCY = new Set(['CIT', 'ITC', 'EPA', 'OSHA', 'NHTSA', 'DART', 'TRA', 'FERC', 'USITC', 'EDIS', 'KTC', 'CBSA', 'DGTR', 'CAFC', 'DOC', 'SEC', 'FTA', 'WTO', 'PMS']);
const INSTITUTION = /(?:의회|위원회|노동위|지노위|중노위|무역위|법원|지법|고법|공단|공사|세관|시청|군청|구청|도청)$/;
const MODEL = /^(?:EV\d+|GV\d+|G\d{2}|K\d|Q\d|X\d|iX\d?|ID\d|EX\d+|PV\d|N\d|i\d{2})$/i;

// 부호: 영문+숫자 섞인 4자 이상(AD0071·LA41·WTY050·26V539000), 사건번호(2026부노46), 연도·금액이 아닌 4자리 이상 숫자(337-1494의 1494)
export function codesOf(text) {
  const t = String(text ?? '');
  const out = new Set();
  for (const m of t.matchAll(/(?<![A-Za-z0-9])(?=[A-Za-z0-9]*[A-Za-z])(?=[A-Za-z0-9]*\d)[A-Za-z0-9]{4,}(?![A-Za-z0-9])/g)) if (!MODEL.test(m[0])) out.add(m[0].toUpperCase());
  for (const m of t.matchAll(/\d{4}[가-힣]{1,3}\d{1,6}/g)) out.add(m[0]);
  // 쉼표·마침표는 숫자가 이어질 때만 수량으로 본다(1,121대·3.68%) — '신청(30376, RTO …)'의 30376은 부호다
  for (const m of t.matchAll(/(?<![A-Za-z0-9])(?<!\d[.,])\d{4,}(?![A-Za-z0-9]|[.,]\d|\s*(?:원|달러|명|대|톤|건|억|만|조|%|년|㎡|주|kg|MW|GWh))/g)) {
    const n = Number(m[0]);
    if (m[0].length === 4 && n >= 1990 && n <= 2039) continue;
    if (m[0].length === 4 && /^(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])$/.test(m[0])) continue;   // 패키지 이름 끝의 날짜(1104·0901)
    if (/^20\d{6}$/.test(m[0])) continue;   // 20261113 같은 날짜
    out.add(m[0]);
  }
  return out;
}
// 주제 낱말: 큰 낱말(한글 3자 이상·영문 3자 이상)과 작은 낱말(한글 2자 — 열연·후판·안성처럼 품목·지역을 가르는 말)
export function wordsOf(subject, companies = new Set()) {
  const names = new Set([...companies, ...ALIASES.filter(([, b]) => companies.has(b)).map(([a]) => a)]);
  const major = new Set();
  const minor = new Set();
  for (const tok of String(subject ?? '').split(/[^0-9A-Za-z가-힣]+/)) {
    if (!tok || /\d/.test(tok) || STOP.has(tok) || names.has(tok) || INSTITUTION.test(tok)) continue;
    if (tok.length >= 3) major.add(tok);
    else if (tok.length === 2 && /^[가-힣]+$/.test(tok) && !COMMON.has(tok)) minor.add(tok);
  }
  return { major, minor };
}
// 한글 지명 ↔ 원문 영문 표기(미국 주 정부·OSHA 자료는 영문뿐이다)
const PLACE_EN = { 조지아: 'georgia', 앨라배마: 'alabama', 테네시: 'tennessee', 루이지애나: 'louisiana', 텍사스: 'texas', 인디애나: 'indiana', 미시간: 'michigan',
  오하이오: 'ohio', 켄터키: 'kentucky', 영국: 'united kingdom', 호주: 'australia', 캐나다: 'canada', 인도네시아: 'indonesia', 베트남: 'vietnam' };
// 차종·동력 이름: 맞아도 흔한 낱말로 센다 — 같은 차종의 다른 결함이 많다(11-22 운영: 4886 싼타페 도어 웨더스트립 무상수리가
// '싼타페'·'하이브리드' 두 낱말로 '투싼·싼타페 하이브리드 美 EGR 결빙 캠페인' 접음 패키지의 비슷한 건 처리 이력으로 찍혔다). 같은 결함은 부품 낱말이 맞춘다.
const VEHICLE = new Set(['아반떼', '쏘나타', '그랜저', '싼타페', '팰리세이드', '캐스퍼', '스타리아', '아이오닉', '엑시언트', '쏠라티', '파비스', '제네시스',
  '쏘렌토', '스포티지', '카니발', '셀토스', '타스만', '토레스', '액티언', '티볼리', '렉스턴', '코란도', '콜레오스', '아르카나', '그랑콜레오스', '트랙스',
  '트레일블레이저', '하이브리드', '전기차', '플러그인', '디젤', '가솔린', 'HEV', 'PHEV', 'BEV', 'EREV', 'MHEV']);
const rare = (w) => !COMMON.has(w) && !AGENCY.has(w.toUpperCase()) && !VEHICLE.has(w) && !VEHICLE.has(w.toUpperCase());
// 영문 낱말은 낱말 경계로만 맞춘다 — 붙여 쓴 글에서 찾으면 'Cat'이 'Application'에 걸린다(11-13 운영: 기아 조지아 OSHA 건이 대기 허가 기준선 줄에 붙음)
const latinRe = (w) => new RegExp(`(?<![a-z])${escRe(w.toLowerCase()).replace(/\s+/g, '\\s+')}(?![a-z])`);
// 장부 줄마다 정규식을 한 번만 만든다(항목마다 다시 만들지 않는다)
function compile(e) {
  // 숫자뿐인 부호(337-1494의 1494)는 codesOf와 같은 조건으로만 맞춘다 — '종업원 1494명'·'1,494대' 같은 수량에 걸려 다른 항목을 숨기지 않게
  e.codeM = [...e.codes].map((c) => [c, /^\d+$/.test(c)
    ? new RegExp(`(?<![A-Z0-9])(?<!\\d[.,])${c}(?![A-Z0-9]|[.,]\\d|\\s*(?:원|달러|명|대|톤|건|억|만|조|%|년|㎡|주|KG|MW|GWH))`)
    : new RegExp(`(?<![A-Z0-9])${escRe(c.toUpperCase())}(?![A-Z0-9])`)]);
  e.majorM = [...e.words.major].map((w) => ({ w, rare: rare(w), re: /^[A-Za-z]+$/.test(w) ? latinRe(w) : null, s: w.toLowerCase(), place: PLACE_EN[w] ? latinRe(PLACE_EN[w]) : null }));
  e.minorL = [...e.words.minor];
  e.urlL = [...e.urls];
  e.idL = [...e.ids].map((id) => `id ${id}`);
  e.figL = [...(e.figures ?? [])].map((f) => { const [v, n, u] = String(f).split('|'); return { v, d: (v.split('.')[1] ?? '').length, n: Number(n), u }; })
    .filter((f) => f.v && Number.isFinite(Number(f.v)) && Number.isFinite(f.n));
  return e;
}

// 패키지 본문 근거 수치(packageFigures)와 항목 글의 수치가 짝으로 맞는가 — 값(패키지 쪽 소수 자리로 반올림해 같음) + 'N일(개월) 만'(±1, 같은 단위).
// 기자는 하루 뒤 다시 읽은 값을 적기도 한다(11-23: 은 레이더 줄 47.73·376일 만 ↔ 패키지 '은 47.7, 377일 만'). 값 하나만·기간 하나만으로는 잇지 않는다
const figuresOfText = (text) => {
  const t = String(text ?? '');
  return { nums: [...t.matchAll(/(?<![\d.,])\d{1,3}(?:,\d{3})+(?:\.\d+)?|(?<![\d.,])\d+(?:\.\d+)?/g)].map((m) => Number(m[0].replace(/,/g, ''))).filter(Number.isFinite),
    runs: [...t.matchAll(/(\d{1,4})(일|개월) 만/g)].map((m) => ({ n: Number(m[1]), u: m[2] })) };
};
function figureHit(fig, e) {
  for (const f of e.figL ?? []) {
    if (!fig.runs.some((r) => r.u === f.u && Math.abs(r.n - f.n) <= 1)) continue;
    if (fig.nums.some((x) => x.toFixed(f.d) === Number(f.v).toFixed(f.d))) return `${f.v}·${f.n}${f.u} 만`;
  }
  return null;
}

// 패키지·판정 → 장부 줄
export function ledgerEntries(packages = [], feedback = []) {
  const byName = new Map();
  const fbOf = new Map(feedback.map((r) => [String(r.item_id), r]));
  const alerted = new Map();   // 레이더 id → 알림 보낸 날(MM-DD)
  const skipped = new Map();   // 레이더 id → 알림이 '이미 기사 있음'으로 뺀 날(MM-DD)
  for (const p of packages) {
    // 저장소가 본문에서 뽑아 준 연결(ids·urls·sent)을 쓴다. 본문째 온 것(테스트·옛 응답)은 여기서 뽑는다.
    const links = Array.isArray(p.ids) ? p : packageLinks(p.name, p.body);
    const m = /^alert-(\d{4})(\d{2})(\d{2})$/.exec(p.name);
    if (m) {
      for (const id of links.sent ?? []) alerted.set(id, `${m[2]}-${m[3]}${links.sentAt?.[id] ? ` ${links.sentAt[id]}` : ''}`);
      for (const id of links.excluded ?? []) if (!alerted.has(id)) skipped.set(id, `${m[2]}-${m[3]}`);
      continue;
    }
    if (LOG_NAME.test(p.name)) continue;
    const fb = fbOf.get(p.name);
    const subject = subjectOf(p.title);
    const companies = companiesIn(`${subject} ${p.name}`);
    const state = fb && EXCLUDING.has(fb.verdict) && p.state === '미발제·확인 필요' ? fb.verdict : STATE_OF[p.state] ?? '앞서 추천';
    const tag = (/^\s*\[([^\]]+)\]/.exec(p.title) ?? [])[1] ?? '';
    byName.set(p.name, compile({ key: p.name, source: '패키지', state, tag, title: String(p.title ?? ''), subject, reason: fb?.reason ?? '',
      at: Date.parse(p.updated_at) || 0, companies, codes: codesOf(`${subject} ${p.name.replace(/-/g, ' ')}`), words: wordsOf(subject, companies),
      ids: new Set(links.ids ?? []), urls: new Set(links.urls ?? []), figures: new Set(links.figures ?? []) }));
  }
  return { entries: [...byName.values()], alerted, skipped };
}

const itemTime = (x) => { const t = Date.parse(String(x.date ?? '').length === 10 ? `${x.date}T00:00:00+09:00` : x.date ?? ''); return Number.isFinite(t) ? t : 0; };
const squash = (s) => String(s ?? '').replace(/\s+/g, '').toLowerCase();

// 항목 글을 한 번만 손본다(대문자·붙여 쓴 글·소문자·회사) — 장부 줄마다 다시 하지 않는다
// anyCode: 장부의 부호(사건·문서 번호)가 이 글에 하나라도 있는가 — 없으면 줄마다 부호를 다시 찾지 않는다
function prepare(text, companyText, anyCodeRe = null) {
  const t = String(text ?? '');
  const up = t.toUpperCase();
  return { cos: companiesIn(companyText), up, flat: squash(t), low: t.toLowerCase(), anyCode: anyCodeRe ? anyCodeRe.test(up) : null };
}
const anyCodeOf = (entries) => {
  const all = [...new Set(entries.flatMap((e) => [...e.codes].map((c) => c.toUpperCase())))];
  return all.length ? new RegExp(`(?<![A-Z0-9])(?:${all.sort((a, b) => b.length - a.length).map(escRe).join('|')})(?![A-Z0-9])`) : /(?!)/;
};
// 낱말 대조(③) — { codes, words } 또는 null
function matchEntry(p, e) {
  if (!e.codeM) compile(e);
  const known = e.companies.size > 0 && p.cos.size > 0;
  if (known) {
    let same = false;
    for (const c of e.companies) if (p.cos.has(c)) { same = true; break; }
    if (!same) return null;
  }
  const codes = p.anyCode === false ? [] : e.codeM.filter(([, re]) => re.test(p.up)).map(([c]) => c);
  if (codes.length) return { codes, words: [] };
  let R = 0;
  const major = [];
  for (const m of e.majorM) {
    if ((m.re ? m.re.test(p.low) : p.flat.includes(m.s)) || (m.place && m.place.test(p.low))) { major.push(m.w); if (m.rare) R += 1; }
  }
  const minor = e.minorL.filter((w) => p.flat.includes(w));
  // 마지막 조건: 흔한 큰 낱말 하나 + 품목·지역 낱말 둘(같은 회사) — 'KG스틸 인천·당진 굴뚝 … 가동중지'처럼 흔한 말뿐인 제목
  const ok = known ? (R >= 2 || (R >= 1 && (major.length >= 2 || minor.length >= 1)) || (major.length >= 2 && minor.length >= 1) || (major.length >= 1 && minor.length >= 2))
    : (R >= 2 && major.length + minor.length >= 3);   // 회사를 못 맞춘 쪽은 더 엄격하게
  return ok ? { codes, words: [...major, ...minor] } : null;
}
// companyText: 회사를 찾을 글(항목의 회사 칸, 글 덩어리면 전체)
export function wordMatch(text, companyText, e) {
  return matchEntry(prepare(text, companyText), e);
}
// 사업보고서 단서(listing_producers.py·ktc_producers.py가 덧붙이는 '품목 낱말이 나온 출입처 …')는 감시가 붙인 참고 줄이다 — 그 안의 회사·품목
// 낱말로 다른 사건의 처리 장부에 맞추지 않는다(11-16 운영: 인도 TDI 재심 줄이 단서 속 '한화솔루션 … PE, PVC, CA, TDI' 때문에
// '중국산 S-PVC 반덤핑(한화솔루션 신청)' 발제 패키지의 〔이미 처리〕로 찍혔다).
// 정기보고서(분기·반기·사업보고서) 한 편에는 여러 건이 들어 있다. 패키지가 그 보고서 주소를 근거로 적었다고(가동률 수치 등) 같은 보고서의
// 다른 대목(보고기간 후 사건·제재·소송·임원 명단 변화)까지 처리한 것은 아니다 — 이런 항목은 주소가 아니라 id나 낱말로만 맞춘다.
// 11-16 운영: '[답변 대기] 석화 3분기 가동률 발제' 패키지가 LG화학·롯데케미칼·금호석유화학 3분기보고서 주소를 적자, 그 보고서에서 읽은
// 숨은 대목 항목 전부(LG에너지솔루션 지분 매각·자회사 흡수합병·제재·소송)에 〔이미 처리〕가 붙어 단독 추천·알림에서 빠졌다.
// 11-22: 보고서 전체 새 낱말(rptword:)·문제 임원 점검(execc:)·타사 임원 명단(execm:)도 정기보고서에서 읽은 줄이다 — LG화학 'Hai Phong 법인 청산' 새 낱말 줄이
// 같은 3분기보고서 주소를 적은 '석화 3분기 가동률' 패키지의 〔이미 처리〕로 찍혔다
const MULTI_TOPIC_ID = /^(?:rptnote|rptword|exec|execc|execm):/;
// 구역 도구 글 덩어리에 id가 안 적힌 정기보고서 줄(kr_signals section=exec 임원 명단 변화·문제 임원 점검 — '2026년 3분기(9-30 기준)')도 같다.
// 11-22 운영: 고려아연 백순흠 사장 승진·LG화학 권봉석·GS 허연수/허태수 줄이 같은 3분기보고서 주소를 적은 '금속값'·'석화 가동률'·'GS E&R 매각예정' 패키지의 〔이미 처리〕로 찍혔다(다른 건)
// 11-22: 단독 후보 심사의 사업보고서 수치 단서('단서 · DART_METRIC')도 정기보고서 한 칸이다 — SK이노베이션 '해외판매'·금호석유화학 '하역/서비스'
// 줄이 같은 3분기보고서 주소를 적은 'SK이노 中 BESK 지분 매각'·'석화 3분기 가동률' 패키지의 〔이미 처리〕로 찍혔다
const MULTI_TOPIC_BLOCK = /(?:^|\s)id (?:rptnote|rptword|exec|execc|execm):|\d{4}년 (?:1분기|반기|3분기|사업보고서)\(\d{1,2}-\d{1,2} 기준\)|DART_METRIC|DART 사업보고서 수치/;
const HINT_TAIL = / · 품목 (?:이름|낱말)이 나온 출입처 [\s\S]*$/;
// 12-12 운영: 통계·가격 계열(kr_stats·kr_signals section=price)의 '관련 출입처:' 줄도 감시 설정이 붙인 참고 목록이다 — 그 회사가 한 일이 아니다.
// KOSIS 프로필렌 생산량 계열이 '관련 출입처: LG화학·롯데케미칼·S-OIL' 줄의 S-OIL과 계열 이름의 '프로필렌' 때문에 '태광산업, S-OIL 프로필렌
// 공급배관 공사' 접음 패키지의 〔이미 처리〕로 찍혔다(다른 건). 패키지에 적힌 수치·주소·id 맞춤은 그대로 덩어리 전체로 한다.
const HINT_LINE = /^\s+(?:〔출입처 단서〕|출입처 단서:|관련 출입처:)/;
// 공고 원문 인용 줄(EU 기업결합 사전 신고의 당사자·거래·사업 내용 — 영어 원문)과 검증 상태 안내 줄은 낱말 맞춤에서 뺀다.
// 11-21 운영(#958 뒤): M.12449 포스코·JSW 인도 합작 줄이 원문 인용의 'steel'·안내 줄의 '지분' 때문에 '포스코홀딩스→포스코 中 합작사(BX STEEL
// POSCO 냉연 등) 지분 이관' 접음 패키지의 〔이미 처리〕로 찍혔다(다른 건). 주소·id 맞춤은 그대로 덩어리 전체로 한다.
// 12-12 운영: 단독 후보 심사의 '보도 대조' 줄(질의)과 '↳' 줄(검색된 다른 기사 제목)도 뺀다 — 美 후판 반덤핑 최종(포스코) 덩어리가
// 검색된 기사 「대만, 韓·中 냉연강판 반덤핑 조사…」의 '냉연'·'中' 때문에 '포스코홀딩스→포스코 中 합작사(… 냉연 등) 지분 이관' 접음 패키지의
// 〔이미 처리〕로 찍혔다. 남이 쓴 기사 제목은 그 항목의 사실이 아니다.
const QUOTE_LINE = /^\s+(?:(?:당사자\(공고 원문\)|거래\(원문\)|사업 내용\(원문\)|검증 상태|보도 대조(?:\([^)]*\))?):|↳)/;
const QUOTE_TAIL = / · (?:당사자: [^·]*|거래\(원문\): 「[^」]*」|사업 내용\(원문\): 「[^」]*」)/g;
const ownFact = (x) => String(x.fact ?? '').replace(HINT_TAIL, '').replace(QUOTE_TAIL, '');
const itemText = (x) => `${x.watch ?? ''} ${x.kind ?? ''} ${ownFact(x)} ${x.id ?? ''} ${x.url ?? ''}`;

// 항목 하나 → { entry, how } (다시 내지 않을 것) · { similar } (비슷한 건 처리 이력, 숨기지 않음) · null
// 같은 요청 안에서 같은 항목을 두 번 묻는다(새 항목 목록 + 14일 겹친 신호) — 장부에 답을 적어 두고 다시 쓴다.
export function matchHandled(item, ledger) {
  const entries = ledger?.entries ?? [];
  if (!entries.length) return null;
  const id = String(item.id ?? '');
  const memo = ledger.memo ?? (ledger.memo = new Map());
  const key = `${id}|${item.date ?? ''}|${item.company ?? ''}|${String(item.fact ?? '').length}|${item.url ?? ''}`;
  if (memo.has(key)) return memo.get(key);
  const url = item.url ? String(item.url).replace(/[.,;]+$/, '') : '';
  let prep = null;
  let fig = null;
  let similar = null;
  let out = null;
  for (const e of entries) {
    if (e.ids.has(id) || (item.parent && e.ids.has(String(item.parent))) || (item.aka ?? []).some((a) => e.ids.has(String(a)))) { out = { entry: e, how: 'id' }; break; }
    if (url && !MULTI_TOPIC_ID.test(id) && !item.multiTopic && e.urls.has(url)) { out = { entry: e, how: '원문 주소' }; break; }
    if (!e.codeM) compile(e);
    if (e.figL.length) {
      fig ??= figuresOfText(ownFact(item));
      const f = figureHit(fig, e);
      if (f) {
        const t = itemTime(item);
        if (!t || t <= e.at + DAY) { out = { entry: e, how: `수치(${f})` }; break; }
        if (!similar || (!EXCLUDING.has(similar.state) && EXCLUDING.has(e.state))) similar = e;
        continue;
      }
    }
    prep ??= prepare(itemText(item), `${item.company ?? ''} ${ownFact(item).slice(0, 200)}`, ledger.anyCodeRe ?? (ledger.anyCodeRe = anyCodeOf(entries)));
    const w = matchEntry(prep, e);
    if (!w) continue;
    const t = itemTime(item);
    if (!t || t <= e.at + DAY) { out = { entry: e, how: `낱말(${[...w.codes, ...w.words].slice(0, 4).join('·')})` }; break; }
    // 비슷한 건이 여럿이면 기자가 처리(접음·보류·발제함)한 쪽을 앞서 추천(판정 없음)보다 먼저 알린다
    if (!similar || (!EXCLUDING.has(similar.state) && EXCLUDING.has(e.state))) similar = e;
  }
  out ??= similar ? { similar } : null;
  memo.set(key, out);
  return out;
}

const mmdd = (ms) => new Date(ms + 9 * 3600000).toISOString().slice(5, 10);
// 도구 글의 항목 덩어리(들여쓰지 않은 줄 + 뒤따르는 들여쓴 줄)마다 처리 이력을 붙인다 — 구역 도구(us_litigation·trade_remedies·kr_official …)는
// 오늘 새 항목이 아니라 '지금 상태'를 보여 줘서, 기자가 이미 처리한 건(답변 대기 중인 OSHA 점검 등)이 볼 때마다 다시 나온다.
// 패키지에 적힌 원문 주소가 줄에 있는가. 주소 뒤에 매개변수가 더 붙은 것은 같은 문서로 본다(무역위 사건 주소 등). 다만 '#글 번호'가
// 이어지거나(목록 주소 하나를 여러 글이 같이 쓰는 게시판 — 자동차리콜센터 무상점검·수리) 숫자가 이어지면(다른 번호) 같은 문서가 아니다.
function urlIn(block, u) {
  for (let i = block.indexOf(u); i >= 0; i = block.indexOf(u, i + 1)) {
    const next = block[i + u.length] ?? '';
    if (next !== '#' && !(/\d$/.test(u) && /\d/.test(next))) return true;
  }
  return false;
}

export function annotateHandled(text, ledger) {
  const entries = (ledger?.entries ?? []).filter((e) => EXCLUDING.has(e.state));
  if (!entries.length || !text) return { text, marked: 0, later: 0 };
  const lines = String(text).split('\n');
  const anyCodeRe = anyCodeOf(entries);
  const skip = /^(?:\s|\[|규칙|다음:|\(|…|정리:|판정은|읽는 법|$)/;
  const indent = (l) => /^\s*/.exec(l)[0].length;
  // 묶음 머리줄('- 출입처 사건 · 최근 30일 3건') 아래 들여쓴 항목 줄 — 표시는 머리줄이 아니라 그 항목 줄에 붙인다(머리줄에 붙이면 묶음 전체가 처리된 것으로 읽힌다)
  const SUB = /^\s+(?:[ABC] · |\[기준선\]|\[신규\]|20\d{2}-\d{2}-\d{2}(?:[ T]\d{2}:\d{2})?(?:\([^)]*\))? · )/;   // 'B · …' · '[기준선] …' · '2026-11-16 13:30 · B · …'(앞으로 열릴 회의)
  const TAIL = /^\s*(?:검증 상태|규칙|읽는 법)/;
  const SUMMARY_HEAD = /^- [^·]*\d[\d,]*\s*(?:곳|건)(?:\(|\s|$|:)/;
  let marked = 0;
  let laterN = 0;   // 12-24: 그중 〔처리 이력 있음〕(처리한 뒤 새로 잡힌 줄) — 꼬리말이 이것까지 〔이미 처리〕로 셌다
  const mark = (from, to) => {
    const block = lines.slice(from, to).join('\n');
    if (block.length < 12 || block.includes('〔이미 처리') || block.includes('〔처리 이력')) return;
    let hit = null;
    let linked = false;   // 패키지에 적힌 원문 주소·레이더 id로 맞음 = 같은 문서
    // 낱말 맞춤에는 사업보고서 단서 줄(따로 적힌 줄·줄 끝에 붙은 것)을 빼고 본다 — 주소·id 맞춤은 덩어리 전체로 한다
    const own = lines.slice(from, to).filter((l) => !HINT_LINE.test(l) && !QUOTE_LINE.test(l)).map((l) => l.replace(HINT_TAIL, '').replace(QUOTE_TAIL, '')).join('\n');
    const prep = prepare(own, own, anyCodeRe);
    const multi = MULTI_TOPIC_BLOCK.test(block);   // 정기보고서에서 읽은 항목 — 보고서 주소만으로는 같은 건이 아니다
    let fig = null;
    const d = /(?<!\d)(20\d{2})[-/.](\d{2})[-/.](\d{2})(?!\d)/.exec(lines[from]);   // 2026-11-24 · 2026/11/24(EDIS 접수일)
    const lineMs = d ? Date.parse(`${d[1]}-${d[2]}-${d[3]}T00:00:00+09:00`) : null;
    for (const e of entries) {
      if (!e.codeM) compile(e);
      if ((!multi && e.urlL.some((u) => urlIn(block, u))) || e.idL.some((needle) => block.includes(needle))) { hit = e; linked = true; break; }
      if (e.figL.length && figureHit(fig ??= figuresOfText(own), e)) { hit = e; break; }
      const w = matchEntry(prep, e);
      if (!w) continue;
      // 낱말만 맞은 오래된 줄(처리한 때보다 120일 넘게 앞선 날짜)은 그 건이 아니다 — 11-13 운영: '한화큐셀 조지아 대기허가 신청(30376)' 보류 건이
      // 2018~2024년에 발급된 조지아 대기 허가 기준선 10줄에 붙었다(조지아 + 대기허가). 부호·주소·id로 맞은 줄은 그대로 붙인다.
      if (!w.codes.length && lineMs && lineMs < e.at - 120 * DAY) continue;
      hit = e;
      break;
    }
    if (!hit) return;
    // 같은 문서(주소·id)는 줄에 적힌 날짜가 뒤여도(의견 마감일 등) 처리한 그 건이다
    const later = !linked && lineMs && lineMs > hit.at + DAY;
    lines[from] += later ? ` 〔처리 이력 있음: ${entryLabel(hit)} · ${mmdd(hit.at)} — 그 뒤 새 항목일 수 있음(새 사실인지 확인)〕`
      : ` 〔이미 처리: ${entryLabel(hit)} · ${mmdd(hit.at)} — 단독 추천에서 뺀다(새 사실이 붙었을 때만 다시)〕`;
    marked += 1;
    if (later) laterN += 1;
  };
  for (let i = 0; i < lines.length; i += 1) {
    if (skip.test(lines[i])) continue;
    let j = i + 1;
    while (j < lines.length && /^\s+\S/.test(lines[j])) j += 1;
    const subs = [];
    for (let k = i + 1; k < j; k += 1) if (SUB.test(lines[k])) subs.push(k);
    // 요약 머리줄('- 지금 멈춤으로 판단한 배출구가 있는 사업장 2곳', '- 자사 사업장 126곳') 아래 사업장별 줄은 줄마다 맞춘다 — 머리줄에 붙이면
    // 목록 전체가 처리된 것으로 읽힌다(11-22 운영: 굴뚝 화면 '사업장 2곳' 머리줄에 'KG스틸 인천·당진 굴뚝 동시 가동중지' 보류 표시)
    const kids = SUMMARY_HEAD.test(lines[i]) ? [...Array(j - i - 1).keys()].map((n) => i + 1 + n).filter((k) => /^ {2,}\S/.test(lines[k]) && !TAIL.test(lines[k])) : [];
    if (!subs.length && kids.length) kids.forEach((k) => mark(k, k + 1));
    else if (!subs.length) mark(i, j);
    else subs.forEach((k, n) => {
      let end = k + 1;
      const stop = subs[n + 1] ?? j;
      while (end < stop && indent(lines[end]) > indent(lines[k]) && !TAIL.test(lines[end])) end += 1;
      mark(k, end);
    });
    i = j - 1;
  }
  return { text: lines.join('\n'), marked, later: laterN };
}

// 지도(알림·판정)에서 항목 id를 찾고, 없으면 옛 id(aka)로 찾는다 — 12-17 12:46 현대제철 CIT 판결(Slip Op. 26-150) 즉시 알림은 'cit:26-150'으로
// 기록됐는데 radar_today A 줄은 CourtListener가 올린 뒤 'op:11441618'이라 〔즉시 알림 보냄〕이 안 붙었다
export function viaAka(map, id, aka = []) {
  if (!map?.get) return undefined;
  const own = map.get(String(id));
  if (own !== undefined) return own;
  for (const a of Array.isArray(aka) ? aka : []) {
    const v = map.get(String(a));
    if (v !== undefined) return v;
  }
  return undefined;
}

export function entryLabel(e) { return entryLabelOf(e); }
const entryLabelOf = (e) => `[${e.state}${e.tag && e.tag !== e.state && e.tag !== '킬' ? `·${e.tag}` : ''}] ${e.subject || e.key}`;

// 즉시 알림을 보낸 레이더 항목을 경쟁지가 그 뒤 [단독]으로 쓴 것(11-21: 냉연강판 상계관세 예비 — 11-20 알림, 11-21 07:35 토요경제 단독).
// alerted 값은 알림 보낸 날(MM-DD)뿐이라 기사 날(KST)과 같거나 앞설 때만 '알림 뒤'로 본다. 같은 날이면 앞뒤를 모른다고 적는다.
// aka(12-18): 같은 항목의 옛 id — 법원 목록에서 먼저 본 판결(cit:26-150)이 CourtListener 줄(op:11441618)로 바뀌면 알림 기록은 옛 id에 남는다
export function alertBeforeArticle(alerted, itemId, publishedIso, aka = []) {
  const val = viaAka(alerted, itemId, aka);
  const t = Date.parse(publishedIso ?? '');
  if (!val || !Number.isFinite(t)) return '';
  const [day, hm] = String(val).split(' ');
  const kst = new Date(t + 9 * 3600000);
  const art = `${String(kst.getUTCMonth() + 1).padStart(2, '0')}-${String(kst.getUTCDate()).padStart(2, '0')}`;
  // 12월 알림 ↔ 1월 기사처럼 해를 넘긴 경우: 월이 기사보다 크면 지난해로 본다
  const lastYear = Number(day.slice(0, 2)) - Number(art.slice(0, 2)) > 6;
  if (hm) {
    // 알림 시각이 있으면(묶음 '[단독 후보 알림 HH:MM]') 시각으로 앞뒤와 간격을 잰다
    const y = kst.getUTCFullYear() - (lastYear ? 1 : 0);
    const at = Date.parse(`${y}-${day}T${hm}:00+09:00`);
    if (!Number.isFinite(at) || at >= t) return '';
    const h = (t - at) / 3600000;
    return ` 〔즉시 알림 보냄 ${day} ${hm} — ${h < 1 ? `${Math.round(h * 60)}분` : `${Math.round(h * 10) / 10}시간`} 뒤 경쟁지 단독〕`;
  }
  if (!(day <= art || lastYear)) return '';
  return day === art ? ` 〔같은 날(${day}) 즉시 알림 보냄 — 알림·기사 앞뒤는 알림 기록 시각으로 확인〕` : ` 〔즉시 알림 보냄 ${day} — 그 뒤 경쟁지 단독〕`;
}

export async function loadLedger(ctx, feedback = null) {
  const [{ rows: packages }, fb] = await Promise.all([storeOp(ctx, 'packages.digest', {}),
    feedback ? Promise.resolve({ rows: feedback }) : storeOp(ctx, 'feedback.latest', {})]);
  return { ...ledgerEntries(packages ?? [], fb.rows ?? []), feedback: fb.rows ?? [] };
}
