// 단독 데스크(scoop_desk, 11-13 기자: "단독 달라고 했는데 너무 약했어 — 제대로 단독거리 뽑을 수 있게").
// 그날 A 16건은 포항시의회 회의록 발언 7, 다른 회사 임원 명단 속 출입처 출신 3, 제목뿐인 해외 파트너 공시 3, 이미 보도된 노조 성명 2,
// 10월에 이미 보도된 금호타이어 이사 교체 1 — 단독감이 없었고, 단독 요청에 나온 6건은 모두 기자가 이미 처리한 건이었다.
//
// 이 화면은 등급(A·B·C)을 바꾸지 않는다. radar_today와 같은 항목에서
//  ① 기자가 이미 처리한 것(처리 장부)과 판정한 것, ② 자동 보도 대조가 '관련 보도 있음'인 것, ③ 기자가 여러 번 킬한 유형을 걷어내고
//  ④ 기자가 실제로 단독을 쓴 유형부터 보여 준다.
// 유형 표(DESK_TYPES)의 근거는 기자의 판정 기록이다 — 바꾸는 건 기자가 정한다.
import { MAX_TEXT, clampInt, hasQuery, matchesQuery, textResult } from './common.mjs';
import { clipAt, isPatentItem, kstStamp, ktcHint, ledgerMark, motirTradeHint, noteAlertable, pressLines, radarTodayData, rivalPaceLine } from './digest.mjs';
import { EXCLUDING, companiesIn, entryLabel } from './handled.mjs';
import { AHEAD_NOTE, aheadLine, foreignAhead } from './ahead.mjs';
import { naverNews } from './live_tools.mjs';

// 알림 직전 네이버 대조: 사건 낱말에서 뺄 흔한 말(radar_press_check.GENERIC과 같게)
const QUICK_GENERIC = new Set(['미국', '공장', '계약']);
// 12-24: 대조 힌트는 있는데 사건 낱말(흔한 말·지명을 뺀 낱말)이 없으면 자동 대조(radar_press_check.event_words)가 보지 않는다 — 국회 법안은 예외
// (12-24 운영: 인도 법인 'Additional details' 공시(B, 12-22 21:09)는 힌트가 '인도'뿐이라 세 번 실행이 지나도 '아직 대조 전(다음 자동 대조 …)'으로 떴다)
export const noEventWords = (x) => {
  const c = x?.check;
  if (!c || typeof c !== 'object' || x.watch === W.bills) return false;
  const places = new Set((c.places ?? []).map(String));
  return !(c.terms ?? []).map(String).some((t) => t.trim() && !QUICK_GENERIC.has(t) && !places.has(t));
};
// 알림 직전 네이버 대조에 쓰는 이름 — 기사 제목에 실제로 쓰는 이름(첫째가 질의). 보도 대조(scoop_screen ALIASES·PRESS_NAME)와 같게
const PRESS_NAMES = { '메르세데스-벤츠 코리아': ['벤츠', '메르세데스-벤츠', '메르세데스벤츠', '벤츠코리아'], 메르세데스벤츠코리아: ['벤츠', '메르세데스-벤츠', '메르세데스벤츠', '벤츠코리아'],
  BMW코리아: ['BMW'], 폭스바겐코리아: ['폭스바겐'], 아우디코리아: ['아우디'], 혼다코리아: ['혼다'], 현대차: ['현대차', '현대자동차'], HL만도: ['HL만도', '만도'],
  KG모빌리티: ['KG모빌리티', 'KGM'], 'S-OIL': ['S-OIL', '에쓰오일'], HD현대일렉트릭: ['HD현대일렉트릭', 'HD현대일렉'], SK이노베이션: ['SK이노베이션', 'SK이노'],
  한화솔루션: ['한화솔루션', '한화큐셀'], 금호석유화학: ['금호석유화학', '금호석화'] };

const W = { screen: '단독 후보 심사', official: '공장등록·관보', signals: '공정위·한전·원자재', stats: '월간 통계(물가·생산·수입차·완성차 판매)', remedy: '무역구제',
  court: '미국 소송·ITC', partner: '해외 파트너 공시', comments: '미 연방 의견서', page: '해외 공식 페이지', tm: '상표 출원', epo: '해외 특허 공개(EP·WO·US)',
  bills: '국회 법안', recalls: '미국 리콜(NHTSA 전체)', epa: '미국 EPA 인증', osha: '미국 OSHA 점검·위반', env: '미국 주 환경 허가·공고', fuel: '국내 연비 신고',
  awards: '해외 발주처 낙찰', insolv: '협력사 회생·파산', energy: '전기위·원안위', building: '공장 부지 건축허가', ukreg: '해외 법인 등기(영국)', local: '지자체 고시·공고',
  workforce: '사업장 인력(국민연금)', stacks: '굴뚝 측정(공장 가동 신호)', labor: '노동위 회의(조정·심판)', union: '노조 성명·보도자료', council: '지방의회 회의록',
  india: '인도 법인 공시(현대차 인도)', counter: '타사 공시 속 출입처(거래상대)', gov: '지분·자사주 변동', exec: '임원 명단 변화(정기보고서)',
  execm: '수시 임원 공시·타사 임원 명단', execc: '문제 임원 점검', global: '출입처 외신', uknotice: '영국 무역구제 고시', euoj: 'EU 관보 무역구제',
  notes: '정기보고서 숨은 대목(보고기간 후 사건·제재·소송)',
  thtr: '태국 무역구제 공고', jptr: '일본 무역구제 공고', cntr: '중국 무역구제 공고' };

const foreignDoc = (x) => (x.watch === W.remedy && x.tier !== 'C' && /^(?:미국 ITC|해외 조사|대한 수입규제|영국 TRA)/.test(x.kind ?? '')) || (x.watch === W.comments && x.tier !== 'C')
  || ([W.uknotice, W.euoj, W.thtr, W.jptr, W.cntr].includes(x.watch) && x.tier !== 'C');   // 11-19 영국 정부 무역구제 고시·EU 관보 규정(최종 결정·업체별 세율)
const GOV = /한국 정부|대한민국 정부|산업통상부|Government of (?:the Republic of )?Korea|Korean [Gg]overnment|MOTIE/;
// 줄 끝에 붙는 사업보고서 단서('품목 낱말이 나온 출입처 …', listing_producers.py)는 문서에 출입처 이름이 나온 것이 아니다 — 떼고 본다
// 사건 페이지 줄('DGTR 사건 페이지: …', dgtr_cases.py)의 이해관계자 명단 이름도 같다 — 목록 줄의 유형을 바꾸지 않는다
const ownText = (x) => String(x.fact ?? '').split(/ · (?:DGTR 사건 페이지: |품목 (?:이름|낱말)이 나온 출입처 )/)[0];
const namesBeatOrGov = (x) => companiesIn(`${x.company ?? ''} ${ownText(x)}`).size > 0 || GOV.test(ownText(x)) || /조사기관의 판단·쟁점 문서/.test(ownText(x));

// 위에서부터 처음 맞는 유형. strength: strong(기자가 단독을 썼거나 기사로 이어진 유형) · normal · weak(기자가 여러 번 킬·접음)
// why는 그 근거(기자 판정·기사 기록). 새 판정이 쌓이면 이 표를 고친다 — 고치는 건 기자가 정한다.
export const DESK_TYPES = [
  { key: 'ktc', strength: 'strong', label: '국내 무역위(출입처 신청·판정 예고)', why: '11-06 [단독] LG화학 2-EHA 반덤핑 신청 — 무역위 새 조사에 회사 확인 한 통',
    test: (x) => x.watch === W.remedy && /^무역위 (?:새 반덤핑 조사|새 조사|회의 예고)/.test(x.kind ?? '') },
  { key: 'uscourt', strength: 'strong', label: '미국 법원·ITC(출입처가 당사자)', why: '11-09 [단독] 포스코 美 열연 상계관세 CIT 제소',
    test: (x) => x.watch === W.court && x.tier === 'A' },
  // 미국 관보 판정(11-15 기자 결정: 출입처 이름이 든 관보 판정은 B여도 바로 알림). 개시 공고처럼 이름만 나온 고시(C)는 아니다.
  { key: 'usfr', strength: 'strong', label: '미국 관보 판정·ITC 피해 판정(출입처 이름)', why: '11-15 기자 결정 — 10-28~11-05 경쟁지 단독 4건(열연 상계관세·도금강판·변압기·강관)이 이 문서들에서 나왔다(자동 대조)',
    test: (x) => x.watch === W.remedy && x.tier !== 'C' && /^미국 (?:관보|ITC 피해 판정)/.test(x.kind ?? '') && companiesIn(x.company ?? '').size > 0 },
  // 英 S-PVC 단독은 '출입처·한국 정부 이름이 적힌 문서'였다 — 이름 없이 목록에 한국산 줄이 생긴 것(인도 DGTR 목록 등)은 실적 있는 유형으로 올리지 않는다.
  // 11-13 운영: 그날 맨 위 8건이 모두 인도 DGTR 목록 줄(같은 조사가 세 줄씩)이었다.
  { key: 'foreigndoc', strength: 'strong', label: '해외 무역구제·규제 문서(출입처·한국 정부 이름)', why: "11-10 [단독] 英 S-PVC 반덤핑 '한국 특별시장상황' 의견서",
    // 캐나다 CBSA 사건 문서·수출자 표(기자 11-14 22:36)와 호주 ATRC 사건 공개기록(기자 11-15 02:21): 직접 출입처 이름이 든 것만 이 유형.
    // 이름이 없으면 '그 밖'(목록 새 줄 유형으로 보내지 않는다 — 목록 줄이 아니라 문서다)
    test: (x) => (foreignDoc(x) && namesBeatOrGov(x)) || (x.watch === W.remedy && x.tier !== 'C' && /^(?:캐나다 CBSA|호주 ATRC)/.test(x.kind ?? '') && companiesIn(x.company ?? '').size > 0) },
  // 12-07: 해외 무역구제 목록의 '조사 개시' 새 줄(한국산 출입 업종 품목, 줄 날짜 14일 안 — digest foreignInitiation). 12-07 대만 한국·중국산 냉연 반덤핑 개시
  { key: 'foreigninit', strength: 'normal', label: '해외 무역구제 조사 개시(한국산 출입 업종 품목)', why: '12-07 대만 관무서 한국·중국산 냉연 반덤핑 조사 개시(중국강철 신청)를 목록 새 줄(B)로만 올렸다',
    test: (x) => x.watch === W.remedy && x.tier === 'A' && x.initiation === true },
  // 12-07: 해외 무역구제 목록의 확정 조치 새 줄(한국산 출입 업종 품목에 관세 부과·부과 안 함, 줄 날짜 14일 안 — digest foreignMeasure)
  { key: 'foreignmeasure', strength: 'normal', label: '해외 무역구제 확정 조치(한국산 출입 업종 품목 관세 부과·부과 안 함)', why: '12-07 대만 무방향성 전기강판(한국·중국산) 부과 고시 대기 — 확정 조치 줄이 목록 새 줄(B)로만 오르던 것',
    test: (x) => x.watch === W.remedy && x.tier === 'A' && x.measure === true },
  { key: 'foreignlist', strength: 'normal', label: '해외 무역구제 목록 새 줄(한국산)', why: '',
    // 11-14 확인: 인도 DGTR '페놀' 줄(11-14 01:51 감지)은 3-19에 개시한 조사였다 — 사건 페이지에 11-13 '이메일 주소 변경' 공지가 붙어 목록에 다시 떴다
    note: "목록에 줄이 새로 보였다는 것뿐 — 새 조사가 아닐 수 있다(진행 중인 조사에 절차 공지만 붙어도 목록에 다시 뜬다). 원문 사건 페이지에서 개시 고시 날짜와 가장 최근 문서부터 확인. 그다음 그 품목을 만드는 출입처(〔출입처 단서〕가 있으면 그 회사에 먼저). 같은 조사가 여러 줄로 잡히면 한 줄만 보인다",
    // 영국 정부 고시·EU 관보 규정은 목록 줄이 아니라 문서. 미국 ITC 관보 판정·EDIS 문서도 문서다(11-27 운영: 「Welded Line Pipe From South Korea
    // and Turkey; Determinations」 일몰 재심 판정이 출입처 이름이 없어 이 유형으로 와 '목록에 줄이 새로 보였다는 것뿐' 안내가 붙었다) — 그 밖으로
    test: (x) => foreignDoc(x) && ![W.uknotice, W.euoj, W.thtr, W.jptr, W.cntr].includes(x.watch) && !/^미국 ITC/.test(x.kind ?? '') },
  { key: 'filing', strength: 'strong', label: '공시(정정 중 큰 변경·소송·계약 — 미보도 후보)', why: '11-11 기사(금호석유화학 합병 종료) 12시간 앞 · 11-09 경쟁지 단독(고려아연 소송 정정) 18시간 앞 — 둘 다 자동 대조',
    // 공시(DART)에서 나온 단서만 — 조달청 입찰공고 같은 다른 공개 단서는 '그 밖'(11-15 운영: LS일렉트릭 워크스테이션 구매 입찰공고가 이 유형 맨 위에 떴다)
    // 사업보고서 수치 단서(x.metric — 정기보고서 표 숫자 비교)는 사건 공시가 아니다(11-22 SK이노 '해외판매'가 이 유형 맨 위에 6일)
    test: (x) => x.watch === W.screen && x.tier === 'A' && !x.metric && /dart\.fss\.or\.kr/.test(x.url ?? '') },
  // 12-02 기자 결정('숨은대목 다시 올려줘'): 문서 알림이 걸리는 숨은 대목 새 줄(매각예정·중단영업·보고기간 후 사건·작성기준일 이후 주요사항의 매각·철수 줄)
  { key: 'reportnote', strength: 'strong', label: '정기보고서 매각·철수 새 줄(보고기간 후 사건·매각예정·중단영업)·출자 법인 장부가 감액',
    why: '12-02 경쟁지 단독(조선비즈 한화솔루션 수소탱크 사업 철수)을 11-15 3분기 보고서 새 줄로 396시간 앞서 잡음 — 12-02 기자 결정 · '
      + '12-02·12-04 경쟁지 단독(블로터 고려아연 타이드스퀘어·현대모비스 엔비직스 장부가)이 타법인 출자 표 — 12-07',
    test: (x) => x.watch === W.notes && noteAlertable(x) },
  { key: 'building', strength: 'strong', label: '공장 부지 건축허가(신축 1,000㎡ 이상)', why: '10-30 기사(LS전선 구미 희토류 영구자석 공장) 18시간 앞 — 자동 대조',
    test: (x) => x.watch === W.building && x.tier === 'A' },
  // --- 약한 유형: 기자가 여러 번 킬·접음 ---
  { key: 'stacks', strength: 'weak', label: '굴뚝 측정', why: '킬 16건(11-04~11-07: 실시간 신호만 있고 뒷받침 없음·정기보수)', test: (x) => x.watch === W.stacks },
  { key: 'tsb', strength: 'weak', label: '미국 제조사 통신(서비스 캠페인·보증 연장)', why: "킬 3건(11-09: '국내 적용 여부를 묻는 유형은 단독감 약함')",
    test: (x) => x.watch === W.recalls && /^미국 제조사 통신/.test(x.kind ?? '') },
  { key: 'complaints', strength: 'weak', label: '미국 결함 신고 급증', why: '킬 1건(11-07: 리콜 부품 지연 — 기사 가치 낮음)', test: (x) => x.watch === W.recalls && x.kind === '미국 결함 신고 급증' },
  { key: 'workforce', strength: 'weak', label: '사업장 인력·공사 현장명(국민연금)', why: '접음 2건(11-09 LG화학 대산 현장명 — 회사 사실무근, 현대제철 — 알려진 사업)', test: (x) => x.watch === W.workforce },
  { key: 'council', strength: 'weak', label: '지방의회 회의록 발언', why: '접음 1건(11-12 포스코 한정어업) · 11-13 A 16건 중 7건이 포항시의회 발언', test: (x) => x.watch === W.council },
  { key: 'hearing', strength: 'weak', label: '노동위 심판·차별시정(개별 구제신청)', why: '접음 3건(11-12 현대차 남양 차별시정·LG화학 부당전보·LS전선 재심)',
    test: (x) => x.watch === W.labor && !/조정|중재|교섭/.test(`${x.kind ?? ''} ${x.fact ?? ''}`.slice(0, 160)) },
  { key: 'execmarket', strength: 'weak', label: '다른 회사 임원 명단 속 출입처 출신', why: '출입처 회사의 변화가 아님(11-13 A 3건: 애경산업·씨케이솔루션·에이팩트)',
    test: (x) => x.watch === W.execm && /타사|명단에 새로 보임|출신/.test(`${x.kind ?? ''} ${x.fact ?? ''}`.slice(0, 200)) },
  { key: 'partner', strength: 'weak', label: '해외 파트너 공시(제목뿐)', why: '출입처 이름이 나온 본문 대목 없이 서류 이름만 뜸(11-13 A 3건)', test: (x) => x.watch === W.partner && !/본문 대목 「/.test(x.fact ?? '') },
  { key: 'factorychange', strength: 'weak', label: '공장등록 고용·목록 변동', why: '킬 2건(11-04 KG스틸 고용 — 담당자 등록 실수, 11-13 현대차 안성 목록 빠짐)',
    test: (x) => x.watch === W.official && /^공장 (?:목록에서 빠짐|등록 내용 변경|고용)/.test(x.kind ?? '') },
  { key: 'smallinsolv', strength: 'weak', label: '거래 관계 모르는 소규모 회생·파산', why: '출입처 협력사 명단에 없고 종업원 수 명~십수 명', test: (x) => x.watch === W.insolv && x.tier !== 'A' },
  { key: 'consumer', strength: 'weak', label: '미국 소비자·개인 소송', why: '출입처 미국 법인을 상대로 한 일상 소송', test: (x) => x.watch === W.court && x.tier === 'C' },
  // 12-18: 화제성 특허 공개(로봇·화재·원전·차세대 태양전지·소리 등 — radar_tool_views.patent_buzz·epo_ops_watch.buzz_of)는 참고 자료에서 따로.
  // 경쟁지 특허 [단독]을 레이더는 공개를 본 뒤 앞서 봤다(자동 역추적: 기아 로봇 타스크 12-14 → 12-16 비즈월드, 현대모비스 가상 엔진음 12-16 → 12-17
  // 헤럴드경제, 현대차·기아 이동형 충전기 11-30 09:00 → 09:47 EBN). 줄마다 〔경쟁 속도〕(최근 30일 건수·시간)가 붙는다
  { key: 'patentbuzz', strength: 'normal', label: '화제성 특허 공개(로봇·화재·원전·차세대 태양전지·소리 등)',
    why: '경쟁지 특허 단독이 공개 뒤 1~3일 안에 나옴 — 12-14~12-17 기아 로봇 타스크·현대모비스 가상 엔진음을 레이더가 31.9~49.7시간 앞서 봄(자동 역추적)',
    note: '특허 공개만으로는 단독이 아님 — 같은 기술 기존 보도·제품 적용·사업화 계획을 회사에 확인',
    test: (x) => x.tier !== 'A' && ((x.watch === W.screen && x.kind === '특허' && /화제성/.test(x.fact ?? '')) || (x.watch === W.epo && /화제성/.test(x.kind ?? ''))) },
  { key: 'reference', strength: 'weak', label: '참고 자료(상표·특허 공개·통계·외신·EPA·연비)', why: '그 자체로 사건이 아님 — 다른 단서와 겹칠 때만',
    // 단독 후보 심사(scoop_screen)가 넘긴 국내 공개특허도 같은 유형 — 11-23 단독 데스크 '그 밖' 후보에 현대제철 수소취성 평가 방법 특허(B)가
    // 떴다(같은 화면 해외 특허 공개(EP·WO)는 이 유형으로 걷어냄). 레이더 줄에도 '특허 공개만으로는 단독이 아님'이 적혀 있다
    test: (x) => ([W.tm, W.epo, W.stats, W.global, W.epa, W.fuel, W.page].includes(x.watch) || (x.watch === W.screen && x.kind === '특허')) && x.tier !== 'A' },
  // 레이더 규칙에 이미 '단독 근거로 쓰지 않는다'고 적힌 공개 공고. 11-13 운영: 7일 후보 37건 중 17건이 이 감시(공장등록·관보)였다
  { key: 'gazette', strength: 'weak', label: '관보 입법예고·법제처 확정 발령', why: '공개 공고 — 보도자료와 같은 날 나오는 경우가 많아 단독 근거로 쓰지 않는다(레이더 규칙). 일반 발제 자료',
    test: (x) => x.watch === W.official && /^(?:관보 입법예고|법제처 )/.test(x.kind ?? '') },
  { key: 'quota', strength: 'weak', label: 'EU 쿼터 소진', why: '기자: 일반 통상 통계 발제는 패스(여러 번)', test: (x) => x.watch === W.remedy && /^EU 쿼터/.test(x.kind ?? '') },
];
// 취재 단서(11-18 기자 결정 '추천대로'): 정기보고서 숨은 대목·임원 명단·굴뚝·노조 성명·노동위·지방의회·국회 회의록·국민연금(digest.mjs LEAD_FEEDS) —
// 감시 등급과 상관없이 단독 추천 유형으로 올리지 않는다. 최근 30일 판정 85건 중 킬 80, 그중 59건이 정기보고서 숨은 대목·굴뚝·임원 명단이었다.
// 이미 약한 유형(굴뚝·지방의회·국민연금 등)에 맞으면 그 유형 이름과 킬 근거를 그대로 쓰고, 아니면 '취재 단서' 한 유형으로 묶는다(강한·보통 유형으로는 안 감)
// 12-02 기자 결정: 숨은 대목 중 사업 매각·철수 줄(noteAlertable)은 수집 단계에서 취재 단서 표시를 떼므로 위 'reportnote' 강한 유형으로 간다
// 단계가 나뉘어 나오는 사건(무역위·미국 법원·관보 판정·해외 무역구제): 항목 날짜 전 기사는 '늦게 나온 옛 사건'이 아니라 같은 사건의 앞선 단계일 때가 많다
// (11-22 운영: 일본 특수관세부회 도금강판 부과 '적당'(11-20)에 10-13 「포스코, 일본 반덤핑 관세에 반박 의견서」가 붙어 '옛 사건일 수 있음(임원 명단·정기보고서류)' 경고).
// 경고 문구를 단계에 맞추고, 같은 유형 안에서 뒤로 미루지 않는다.
const STAGED = new Set(['ktc', 'uscourt', 'usfr', 'foreigndoc', 'foreignlist']);
// 리콜(11-29): 항목 날짜 전 기사는 같은 브랜드의 다른 리콜일 때가 많다(GV80 26V766000 볼조인트 188대 ↔ 11-15 「현대차·제네시스 美 리콜 18만187대…'계기판 꺼짐'」) —
// '늦게 나온 옛 사건(임원 명단·정기보고서류)' 경고를 붙이지 않고 뒤로 미루지도 않는다
// 12-22: 출입처 이름이 문서 제목에 없는 호주 ATRC 공개기록 문서(사건 698 Final Report, 유형 '그 밖')도 진행 중인 무역구제 사건의 한 단계인데
// '옛 사건일 수 있음(임원 명단·정기보고서류)' 경고가 붙고 뒤로 밀렸다 — 무역구제 감시 줄은 유형과 상관없이 단계 사건으로 본다
const staged = (r) => STAGED.has(r.type.key) || r.x.watch === W.remedy;
// 12-24 운영: 미국 NHTSA 결함 조사(odi:DP26017 기아 셀토스 IVT 결함 청원 검토)에 12-08 「기아, 美 고객 만족도 … JD파워」 기사가 날짜 전 기사로 붙어
// '옛 사건일 수 있음(임원 명단·정기보고서류)' 경고가 나오고 같은 유형 안에서 뒤로 밀렸다. 결함 조사는 단계가 있는 사건(청원 검토 DP → 예비 평가 PE →
// 공학 분석 EA → 리콜)이고, 앞선 기사는 같은 브랜드의 다른 리콜·조사이거나 같은 결함의 앞 단계일 때가 많다 — 리콜과 같이 다룬다
export const odiCase = (x) => /^odi:[A-Z]{2}\d{5}$/.test(String(x?.id ?? ''));
// 12-24: 거래소 수시 공시(인도 NSE)는 이사회·안건 결과를 바로 낸다 — '임원 명단·정기보고서류 옛 사건' 문구가 안 맞는다
// (12-24 운영: Hyundai Motor India CFO 사임(이사회 12-23) 줄에 12-18 「현대차, 포르쉐 출신 잉고 알버스 유럽 R&D 수장 영입」이 앞선 기사로 붙어 옛 사건 경고가 떴다)
export const exchangeCase = (x) => /^nse:/.test(String(x?.id ?? ''));
const oldCase = (r) => Boolean(r.before) && !staged(r) && !sameRecallKey(r.x) && !odiCase(r.x);
export const LEAD_TYPE = { key: 'lead', strength: 'weak', label: '취재 단서(단독 추천 안 함)', why: '11-18 기자 결정 — 최근 30일 판정 85건 중 씀 1·킬 80(킬 59건이 정기보고서 숨은 대목·굴뚝·임원 명단)' };

export function deskType(x) {
  if (x.lead) return DESK_TYPES.find((t) => t.strength === 'weak' && t.test(x)) ?? LEAD_TYPE;
  return DESK_TYPES.find((t) => t.test(x)) ?? { key: 'other', strength: 'normal', label: x.watch, why: '' };
}

const RANK = { strong: 0, normal: 1, weak: 2 };
const PATENT_BUZZ_SHOWN = 3;
const dayOf = (x) => String(x.date ?? '').slice(0, 10);
// 같은 공시 내용 열쇠: 같은 날 + 줄의 '주요내용' 뒤 글(띄어쓰기 빼고 30자 넘게) — 회사 이름은 넣지 않는다(자회사·지주가 같은 내용을 따로 공시)
export function sameFilingKey(x) {
  const m = /주요내용\s*(.+)$/.exec(String(x?.fact ?? ''));
  const body = m ? m[1].replace(/[\s…]+/g, '').slice(0, 80) : '';
  return body.length > 30 ? `${dayOf(x)}|${body}` : null;
}

// 같은 미국 리콜 열쇠: NHTSA 캠페인 번호(26V766 — id 'nhtsa:26V766000'·주소 'nhtsaId=26V766'·'campaignNumber=26V766000').
// 11-29 운영: 같은 GV80 리콜이 단독 후보 심사 줄(clue:…)과 미국 리콜 줄(nhtsa:26V766000)로 단독 데스크에 두 줄 떴다
export function sameRecallKey(x) {
  const m = /(?:^nhtsa:|nhtsaId=|campaignNumber=|미국 리콜 )(\d{2}[VETC]\d{3})/.exec(`${x?.id ?? ''} ${x?.url ?? ''} ${x?.fact ?? ''}`);
  return m ? `recall|${m[1]}` : null;
}

// 같은 ITC 판정 열쇠(11-29): 위원회가 판정 날 EDIS에 올린 'Notice: Determinations'와 며칠 뒤 관보 'Determinations' 고시가 단독 데스크에 두 줄 떴다
// (701-525 용접 강관: edis:901574 11-24 · fr:2026-24047 11-27). 품목·나라 이름(대소문자·띄어쓰기·기호 무시)으로 맞추고, 날짜가 10일 안일 때만 접는다
export function sameItcKey(x) {
  const id = String(x?.id ?? ''), f = String(x?.fact ?? '');
  // EDIS 판정 공고에 한국산 결과가 붙으면(11-29) 관보 줄과 같은 꼴('판정: <품목>; Determinations')로 적힌다
  const m = (id.startsWith('fr:') || id.startsWith('edis:')) && /판정: (.+?); Determinations?\b/i.exec(f)
    || (id.startsWith('edis:') && /Notice: Determinations?\b/i.test(f) ? /사건 「(.+?);/.exec(f) : null);
  const key = m ? m[1].toLowerCase().replace(/[^a-z]/g, '') : '';
  return key.length > 8 ? `itc|${key}` : null;
}
// 같은 무역위 사건 열쇠(11-29): 무역위 회의 안내(안건)·무역위 보도자료·산업부 보도자료가 같은 품목 묶음을 다룬다 —
// 「무역위, 중국산 폴리염화비닐 서스펜션 수지, 석도강판 덤핑조사 예비판정」은 무역위 보도자료 줄이 '관련 보도 있음'인데
// 같은 내용의 산업부 보도자료 줄·제479차 회의 안내 줄이 단독 데스크 후보에 남았다. 품목 첫 낱말 묶음이 같을 때만 같은 사건
export function sameKtcKey(x) {
  const id = String(x?.id ?? ''), f = String(x?.fact ?? '');
  const h = id.startsWith('motir:') ? motirTradeHint(f.replace(/^산업통상부 [^:]+: /, '').split(' (엠바고')[0])
    : id.startsWith('ktc:news:') ? motirTradeHint(f.replace(/^무역위 보도자료: /, '').split(' (등록')[0])
      : id.startsWith('ktc:meeting:') ? ktcHint({ ktcKind: 'meeting', text: f }) : null;
  return h?.names?.length ? `ktc|${[...h.names].sort().join('|')}` : null;
}
// 같은 호주 사건의 같은 날 문서 열쇠(12-22): 사건 698(도금강판 종료재심)의 TRN 2026/158 장관 결정 공고·TRN 2026/183 결정 기간 연장 공고·
// 공개기록(EPR) 19번 Final Report가 같은 날 세 줄로 따로 떴다. TRN 줄은 공개기록이 지켜보는 사건일 때만 사건 번호가 적힌다(auTrnCaseNote).
// 같은 사건이라도 날이 다르면 다른 단계일 수 있어(SEF → 최종 보고서) 날짜까지 같을 때만 한 줄로 접는다
export function sameAuKey(x) {
  const id = String(x?.id ?? ''), f = String(x?.fact ?? '');
  const m = id.startsWith('au-epr:') ? /^au-epr:(\d{3,4}):/.exec(id) : id.startsWith('au-trn:') ? /진행 중인 사건 (\d{3,4})\(/.exec(f) : null;
  return m && dayOf(x) ? `au|${m[1]}|${dayOf(x)}` : null;
}
// 접은 호주 문서 이름: TRN은 공고 종류(장관 결정 공고·기간 연장 공고), 공개기록은 문서 번호와 제목
const auDocName = (x) => { const f = String(x?.fact ?? ''); return (/사건 \d{3,4}\([^)]*\)의 ([^—]+?) — /.exec(f) ?? /새 문서 (EPR \d+번[^·]*?)\s*·/.exec(f))?.[1] ?? null; };
const sameEventKey = (x) => sameFilingKey(x) ?? sameRecallKey(x) ?? sameItcKey(x) ?? sameKtcKey(x) ?? sameAuKey(x);
const SAME_LABEL = { recall: '같은 리콜을 다른 감시가 잡은 줄', itc: '같은 판정을 먼저 잡은 ITC 문서(EDIS) 줄', ktc: '같은 무역위 사건(같은 품목)의 다른 줄',
  au: '같은 날 나온 같은 호주 사건의 다른 문서' };
// 접을 때 남길 줄: 리콜은 원천(미국 리콜 감시 — 대상 대수·부품·공급사) 줄, ITC 판정은 관보 줄(판정 풀이·보도 대조가 붙는다)
const keepsOver = (bk, prim, r) => (bk.startsWith('recall|') && String(prim.x.id).startsWith('clue:') && !String(r.x.id).startsWith('clue:'))
  || (bk.startsWith('itc|') && !String(prim.x.id).startsWith('fr:') && String(r.x.id).startsWith('fr:'));
const nearDays = (a, b, days) => Math.abs(Date.parse(dayOf(a)) - Date.parse(dayOf(b))) <= days * 86400000;

// 출입처가 신청인인 무역위 사건 가운데 진행일정에 앞으로 21일 안 날짜가 적힌 것(예고 — 회의 안건이 올라오기 전에도 준비할 수 있게)
// 즉시 알림을 보낸 시각(처리 장부 값 'MM-DD' 또는 'MM-DD HH:MM', KST) → 지난 시간(ms). 시각이 없으면 그날 끝(덜 지난 쪽)으로 본다
export function alertAge(val, nowMs) {
  const [day, hm] = String(val ?? '').split(' ');
  if (!/^\d{2}-\d{2}$/.test(day ?? '')) return null;
  const y = new Date(nowMs + 9 * 3600000).getUTCFullYear();
  const at = (yy) => Date.parse(`${yy}-${day}T${/^\d{2}:\d{2}$/.test(hm ?? '') ? hm : '23:59'}:00+09:00`);
  let t = at(y);
  if (t > nowMs + 86400000) t = at(y - 1);   // 1월에 본 12월 알림
  return Number.isFinite(t) ? nowMs - t : null;
}
const SENT_STALE_MS = 24 * 3600000;

export function ktcAhead(docs, nowMs) {
  const today = new Date(nowMs + 9 * 3600000).toISOString().slice(0, 10);
  const until = new Date(nowMs + 9 * 3600000 + 21 * 86400000).toISOString().slice(0, 10);
  const out = [];
  for (const c of docs?.['trade-remedy']?.ktc?.cases ?? []) {
    if (!(c.applicant?.beat ?? []).length) continue;
    for (const [step, date] of c.timeline ?? []) {
      if (date && date >= today && date <= until) out.push({ date, step, title: c.title, no: c.no, beat: c.applicant.beat, url: c.url, review: c.review === '재심' || /재심/.test(c.title ?? '') });
    }
  }
  return out.sort((a, b) => a.date.localeCompare(b.date));
}

export async function scoopDesk(ctx, args) {
  const days = clampInt(args.days, 1, 14, 7);
  const alertsOnly = args.alerts === true || args.alerts === 'true';
  const limit = clampInt(args.limit, 1, 40, alertsOnly ? 8 : 12);
  const showWeak = args.include_weak === true || args.include_weak === 'true';
  const hours = alertsOnly ? clampInt(args.hours, 1, 96, 14) : days * 24;
  const d = await radarTodayData(ctx, { hours, company: args.company, limit: 60, include_minor: true });
  const nowMs = d.now.getTime();
  const rows = [...d.tiers.A, ...d.tiers.B, ...d.tiers.C].map((x) => {
    const rec = d.checked.get(String(x.id));
    return { x, type: deskType(x), press: d.pressOf(x), rec, before: (rec?.evidence ?? []).find((e) => e.before) ?? null };
  });
  // 기자가 이미 쓴 기사와 자동 대조로 이어진 항목(my-articles)은 후보가 아니다 — 11-13 운영: 14일 화면 '실적 있는 유형'에 기자가 11-06 단독으로 쓴
  // 2-EHA 무역위 조사가 그대로 떴다(패키지를 남기지 않은 기사라 처리 장부에는 없었다). 자동 대조라 숨기지 않고 4구역에 기사 제목과 함께 적는다.
  const wroteOf = (x) => d.wrote?.get(String(x.id)) ?? null;
  const written = rows.filter((r) => wroteOf(r.x));
  const pressCovered = (r) => !wroteOf(r.x) && (r.press === '관련 보도 있음' || r.press === '같은 수치 선행');
  // 같은 사건(같은 리콜·같은 ITC 판정·같은 무역위 사건)의 다른 줄이 '관련 보도 있음'이면 이 줄도 이미 보도로 본다(대조 기록이 없거나 범위를 지난 줄)
  const coveredKeys = new Set(rows.filter(pressCovered).map((r) => sameEventKey(r.x)).filter(Boolean));
  const sameCovered = (r) => !wroteOf(r.x) && !pressCovered(r) && r.press !== '미보도 후보' && coveredKeys.has(sameEventKey(r.x));
  const isCovered = (r) => pressCovered(r) || sameCovered(r);
  const covered = rows.filter(isCovered);
  const open = rows.filter((r) => !isCovered(r) && !wroteOf(r.x));
  const weak = open.filter((r) => r.type.strength === 'weak');
  const prior = open.filter((r) => r.type.strength !== 'weak' && r.x.prior);
  // 즉시 알림으로 보낸 지 하루가 지났고 판정이 없는 것은 3구역에 한 줄씩 — 11-23 운영: 7일 화면 '그 밖' 맨 위 석 줄이 11-18·11-19에 이미 알림으로 보낸 A
  // (태동테크 회생 개시·비에이치아이 공급계약 상대 두산에너빌리티·기아 텔루라이드 'Coming Soon')라 새 후보가 아래로 밀렸다. 보낸 지 하루 안이면 그대로 둔다
  const sentOld = (r) => Boolean(r.x.alerted) && (alertAge(r.x.alerted, nowMs) ?? 0) > SENT_STALE_MS;
  const sent = open.filter((r) => r.type.strength !== 'weak' && !r.x.prior && sentOld(r));
  // 참고 등급(C)은 강한 유형이 아니면 후보로 올리지 않는다(등급은 그대로 — 여기서만 접는다)
  const isMinor = (r) => r.type.strength === 'normal' && r.x.tier === 'C' && !r.x.prior && !sentOld(r);
  const minor = open.filter(isMinor);
  // 12-12: 즉시 알림 검토가 '이미 기사 있음'으로 뺀 항목(x.alertSkip)은 자동 대조가 '미보도 후보'여도 같은 유형 안에서 맨 뒤로 — 12-12 운영: 14일 화면
  // '실적 있는 유형' 맨 위가 한화솔루션 영업양수·DL케미칼 채무보증(줄 끝 〔알림 검토 12-12: 이미 기사 있어 안 보냄〕)이라 진짜 미보도 후보가 아래로 밀렸다.
  // 숨기지 않는다(알림 검토도 자동이라 틀릴 수 있음) — 줄 끝 표시는 그대로
  const skipLater = (r) => Number(Boolean(r.x.alertSkip));
  const main = open.filter((r) => r.type.strength !== 'weak' && !r.x.prior && !isMinor(r) && !sentOld(r))
    .sort((a, b) => RANK[a.type.strength] - RANK[b.type.strength] || skipLater(a) - skipLater(b) || Number(oldCase(a)) - Number(oldCase(b))
      || (a.x.tier < b.x.tier ? -1 : a.x.tier > b.x.tier ? 1 : 0) || String(b.x.date ?? '').localeCompare(String(a.x.date ?? '')));
  // 같은 날 같은 감시·회사·종류는 두 줄까지만(같은 회의록·같은 사업장 반복)
  const seen = new Map();
  const shown = [];
  let folded = 0;
  let foldedSame = 0;   // 같은 사건(같은 날 같은 공시·같은 리콜·같은 ITC 판정·같은 무역위 품목)으로 접은 줄
  // 11-27: 같은 계약 변경을 자회사(OCI)와 지주(OCI홀딩스 '자회사의 주요경영사항')가 같은 날 따로 공시해 1구역 맨 위에 두 줄로 떴다 —
  // 같은 날 '주요내용' 글이 같은 공시는 한 줄로 접고 다른 회사 공시는 그 줄 아래에 적는다
  const byBody = new Map();
  for (const r of main) {
    const bk = sameEventKey(r.x);
    const found = bk && byBody.get(bk);
    const prim = found && (!bk.startsWith('itc|') || nearDays(found.x, r.x, 10)) ? found : null;
    // 같은 리콜이면 원천 줄을 남기고 단독 후보 심사 줄(clue:)을 접는다(#1201 첫 화면은 clue 줄이 남았다) — ITC 판정은 관보 줄을 남긴다
    if (prim && keepsOver(bk, prim, r)) {
      const at = shown.indexOf(prim);
      r.same = [...(prim.same ?? []), prim];
      r.sameKey = bk;
      delete prim.same;
      if (at >= 0) shown[at] = r;
      byBody.set(bk, r);
      folded += 1;
      foldedSame += 1;
      continue;
    }
    if (prim) { (prim.same ??= []).push(r); prim.sameKey = bk; folded += 1; foldedSame += 1; continue; }
    if (bk) byBody.set(bk, r);
    // 해외 목록 줄은 같은 조사가 제목 줄·상태 줄·나라 줄로 따로 잡힌다 — 같은 원문 주소는 한 줄만
    const listRow = r.type.key === 'foreignlist' && r.x.url;
    const k = listRow ? `${r.x.kind}|${r.x.url}` : `${r.x.watch}|${r.x.company}|${r.x.kind}|${dayOf(r.x)}`;
    seen.set(k, (seen.get(k) ?? 0) + 1);
    if (seen.get(k) > (listRow ? 1 : 2)) { folded += 1; continue; }
    // 12-18: 화제성 특허는 날마다 최대 셋(KIPRIS)·주 1회 해외 공개가 쌓인다 — 최근 셋만 후보에(나머지는 radar_today·patents_abroad)
    if (r.type.key === 'patentbuzz' && shown.filter((y) => y.type.key === 'patentbuzz').length >= PATENT_BUZZ_SHOWN) { folded += 1; continue; }
    shown.push(r);
  }

  // 후보 한 건을 적는 줄들(1구역과 즉시 알림 화면이 같이 쓴다)
  const candLines = (r) => {
    const { x, type } = r;
    const out = [];
    out.push(`- ${x.tier} · ${x.date ? `${String(x.date).length > 10 ? kstStamp(x.date) : x.date} · ` : ''}${type.key === 'other' ? x.watch : type.label}${x.company ? ` · ${x.company}` : ''}`);
    // 줄 끝의 사업보고서 단서(listing_producers.py·ktc_producers.py)는 긴 줄에 묻혀 잘리지 않게 따로 적는다
    const rest = String(x.fact ?? '').slice(ownText(x).length).replace(/^ · /, '');
    const [caseAll, lead] = rest.startsWith('DGTR 사건 페이지: ') ? rest.split(/ · (?=품목 (?:이름|낱말)이 나온 출입처 )/) : ['', rest];
    const [casePart, docPart] = caseAll.split(/ · DGTR 문서: /);
    out.push(`   ${clipAt(rest ? ownText(x) : x.fact, 420)}`);
    if (casePart) out.push(`   〔사건 페이지〕 ${clipAt(casePart.replace(/^DGTR 사건 페이지: /, ''), 620)}`);
    if (docPart) out.push(`   〔판정문·개시 고시〕 ${clipAt(docPart, 900)}`);
    if (lead) out.push(`   〔출입처 단서〕 ${clipAt(lead, 520)}`);
    if (type.why) out.push(`   〔이 유형 실적〕 ${type.why}`);
    if (type.note) out.push(`   〔볼 것〕 ${type.note}`);
    if (x.point) out.push(`   〔기사 포인트〕 ${x.point}`);
    const pace = /^fr:/.test(String(x.id)) ? rivalPaceLine(d.rev, nowMs) : isPatentItem(x) ? rivalPaceLine(d.rev, nowMs, 'patent') : '';
    if (pace) out.push(`   ${pace}`);
    if (x.ask) out.push(`   물을 것: ${x.ask}`);
    const press = pressLines(r.rec, kstStamp(d.press?.generatedAt), d.press?.generatedAt, x.fact, x.date, x.check);
    // 11-22: 자동 대조 기록이 없는 까닭이 셋이다 — 단독 후보 심사가 따로 대조한 것(줄에 그 판정이 있다), 대조 낱말을 정할 수 없는 종류
    // (해외 페이지 '+ Coming Soon' 같은 판매 상태 문구 — 기아 텔루라이드 11-18 A가 나흘째 '아직 대조 전'), 낱말은 있는데 다음 실행 전인 것.
    // 셋 다 '아직 대조 전'으로 적어 곧 자동 대조가 될 것처럼 읽혔다.
    if (press.length) out.push(...press);
    else if (x.watch === W.screen && x.verdict) out.push(`   보도 대조: 단독 후보 심사(scoop_screen)가 따로 대조한 결과 '${x.verdict}'(위 줄) — 질의·채널은 scoop_screen에서. 레이더 자동 대조는 이 항목을 따로 안 본다`);
    else if (!x.check) out.push('   보도 대조(자동): 안 함 — 이 종류는 검색 낱말을 정할 수 없어 자동 대조 대상이 아님. news_check로 직접(낱말 바꿔 2~3번)');
    else if (noEventWords(x)) out.push('   보도 대조(자동): 안 함 — 대조 낱말이 회사·지명·흔한 말뿐이라 기사 제목을 가를 수 없어 자동 대조하지 않음. 원문에서 사건 낱말을 골라 news_check로 직접(낱말 바꿔 2~3번)');
    // 항목 날짜가 72시간(자동 대조 범위)보다 오래됐는데 기록이 없으면 다음 실행도 안 본다(B는 범위를 지나면 새로 안 봄 — A만 한 번 늦게 본다).
    // 11-22 운영: 11-12 'Sears v. Hyundai Motor America'(B)가 열흘째 '아직 대조 전(다음 자동 대조 …)'으로 떴다.
    else if (nowMs - Date.parse(x.date ?? '') > 72 * 3600000 && x.tier !== 'A') out.push('   보도 대조(자동): 기록 없음 — 72시간 대조 범위를 지났거나 실행 상한(40건)에 밀렸다. B는 범위를 지나면 다시 보지 않는다 — news_check로 직접(낱말 바꿔 2~3번)');
    else out.push('   보도 대조(자동): 아직 대조 전(다음 자동 대조 평일 08:50·12:50·18:50·주말 21:00) — 급하면 news_check로 직접(낱말 바꿔 2~3번)');
    if (r.before && staged(r)) out.push(`   ⚠ 항목 날짜 전 기사가 있다(${r.before.date ?? '?'} 「${clipAt(r.before.title ?? '', 50)}」) — 진행 중인 무역구제·소송은 앞선 단계(신청·개시·예비·의견서) 기사일 수 있음. 이번 단계(판정·부과 결정·항소 등)가 그 기사에 이미 있는지 열어 볼 것`);
    else if (r.before && sameRecallKey(x)) out.push(`   ⚠ 항목 날짜 전 리콜 기사가 있다(${r.before.date ?? '?'} 「${clipAt(r.before.title ?? '', 50)}」) — 같은 브랜드의 다른 리콜일 때가 많다. 차종·대상 대수·부품이 이 리콜과 같은지 열어 볼 것`);
    else if (r.before && odiCase(x)) out.push(`   ⚠ 항목 날짜 전 기사가 있다(${r.before.date ?? '?'} 「${clipAt(r.before.title ?? '', 50)}」) — 같은 브랜드의 다른 리콜·조사이거나 같은 결함의 앞 단계(소비자 신고·청원·리콜) 기사일 수 있음. 차종·연식·부품이 이 조사와 같은지 열어 볼 것`);
    else if (r.before && exchangeCase(x)) out.push(`   ⚠ 항목 날짜 전 기사가 있다(${r.before.date ?? '?'} 「${clipAt(r.before.title ?? '', 50)}」) — 같은 회사의 다른 인사·안건 기사이거나, 앞서 알린 일의 후속 공시일 수 있음. 그 기사가 이 공시의 사람·안건과 같은지 열어 볼 것`);
    else if (r.before) out.push('   ⚠ 항목 날짜 전 기사가 있다 — 문서가 늦게 나온 옛 사건일 수 있음(임원 명단·정기보고서류). 그 기사부터 열어 볼 것');
    out.push(`   ${x.url ? `원문: ${x.url} · ` : ''}자세히: ${x.tool} · id ${x.id}${ledgerMark(x)}${x.alert ? ` 〔즉시 알림 대상: ${x.alert}〕` : ''}`);
    if (r.same?.length) {
      const kind = String(r.sameKey ?? '').split('|')[0];
      out.push(`   ${SAME_LABEL[kind] ?? '같은 날 같은 내용 공시'} ${r.same.length}건 더(접음): ${r.same.map((o) => `${(kind === 'au' && auDocName(o.x)) || (o.x.company ?? '?')}${kind === 'itc' && o.x.date ? ` ${kstStamp(o.x.date)}` : ''}${o.x.url ? ` ${o.x.url}` : ''} · id ${o.x.id}`).join(' / ')}`);
    }
    return out;
  };
  // 즉시 알림 화면(alerts=true, 11-15): 예약 작업 '단독 후보 즉시 알림'이 이것만 읽는다 — 보낼 것을 코드가 고른다.
  //   ① A 가운데 약한 유형(기자가 여러 번 킬한 것)이 아니고 자동 보도 대조가 '관련 보도 있음'이 아닌 것
  //   ② 등급과 상관없이 〔즉시 알림 대상〕 표시가 붙은 것(문서 알림 — docAlert, 굴뚝 겹친 신호·장기 가동중지 — stackAlert)
  // 이미 알림으로 보낸 것·앞서 추천한 것·기자가 쓴 것은 뺀다(처리·판정한 것은 radarTodayData가 이미 걷어냈다).
  if (alertsOnly) {
    const pick = rows.filter((r) => !wroteOf(r.x) && !r.x.alerted && !r.x.alertSkip && !r.x.prior
      && (r.x.alert || (r.x.tier === 'A' && r.type.strength !== 'weak' && !isCovered(r))))
      .sort((a, b) => RANK[a.type.strength] - RANK[b.type.strength] || (a.x.tier < b.x.tier ? -1 : a.x.tier > b.x.tier ? 1 : 0)
        || String(b.x.date ?? '').localeCompare(String(a.x.date ?? '')));
    // 두 묶음: ① 실적 있는 갈래(기자가 단독을 쓴 유형)와 표시 붙은 것 — 원문·보도 대조를 거쳐 보낸다 ② 그 밖 A — 한 줄씩만(실적이 없다:
    // 11-03~11-12 알림 32건 중 씀 0건). 묶음 ②가 알림을 덮지 않게 3건까지만 보여 준다.
    // 12-07 운영: 미국 로비 공개(LDA) 새 등록(11-25 게시)이 12:43 즉시 알림으로 나갔다 — 12:50 자동 보도 대조 전이라 '대조 안 함'이었고,
    // 대조해 보니 토요경제 12-03 [단독]이 있었다. 자동 대조를 아직 안 한 항목은 알림 직전 네이버로 한 번 본다(최대 4건, 대조 힌트의
    // 회사 + 첫 낱말, 항목 날짜 3일 전부터). 제목에 회사와 그 낱말(같은 뜻 낱말)이 든 기사가 있으면 걷어내지 않고 줄에 적고 묶음 맨 뒤로
    const quick = new Map();
    for (const r of pick.filter((p) => !p.press && p.x.check?.who && (p.x.check?.terms ?? []).length).slice(0, 4)) {
      const { terms, alts } = r.x.check;
      // 12-07: 수입차 법인은 기사 제목에 브랜드로 쓴다 — '메르세데스-벤츠 코리아 E'로 찾고 제목에 법인 이름이 없어 '기사 없음'이 됐다
      const names = [...(PRESS_NAMES[r.x.check.who] ?? [r.x.check.who]), ...(r.x.check.aka ?? [])];
      const who = names[0];
      // 12-07 운영: '벤츠 E클래스'로 찾아 「타이어뱅크 '쏨데이' 5번째 1등 당첨자에 벤츠 E클래스」(경품 기사)를 이미 보도됐을 수 있다고 적었다 —
      // 자동 보도 대조(radar_press_check)처럼 사건 낱말은 흔한 말·지명(차명 등 places)을 뺀 것, 필수 낱말(must)은 제목에 모두 있어야 한다
      const places = new Set(r.x.check.places ?? []);
      const ev = terms.filter((t) => t && !QUICK_GENERIC.has(t) && !places.has(t));
      if (!ev.length) continue;
      const must = (r.x.check.must ?? []).filter(Boolean);
      const word = ev[0];
      const itemT = Date.parse(String(r.x.date ?? '').length === 10 ? `${r.x.date}T00:00:00+09:00` : r.x.date ?? '');
      const days = Number.isFinite(itemT) ? Math.min(45, Math.max(14, Math.ceil((nowMs - itemT) / 86400000) + 3)) : 14;
      const res = await naverNews(ctx, `${who} ${word}`, days).catch((e) => ({ status: 'failed', error: e.name, items: [] }));
      if (res.status === 'not_configured' || res.status === 'not_available') continue;
      if (res.status === 'failed') { quick.set(r.x.id, { failed: res.error ?? 'failed' }); continue; }
      const has = (title, w0) => (alts?.[w0] ?? [w0]).some((w) => title.includes(w));
      const hits = (res.items ?? []).filter((a) => {
        const t = String(a.title);
        return names.some((n) => t.includes(n)) && ev.some((w) => has(t, w)) && must.every((m) => has(t, m));
      });
      quick.set(r.x.id, { hits, q: `${who} ${word}`, days });
    }
    const quickHit = (r) => (quick.get(r.x.id)?.hits ?? []).length > 0;
    const quickLine = (r) => {
      const qv = quick.get(r.x.id);
      if (!qv) return '';
      if (qv.failed) return `⚠ 자동 보도 대조 전 — 알림 직전 네이버 대조 실패(${qv.failed}) — 미확인`;
      if (!qv.hits.length) return `알림 직전 네이버 대조(자동 대조 전, "${qv.q}" 최근 ${qv.days}일): 제목에 회사·낱말이 든 기사 없음 — 검색 범위 결과일 뿐`;
      const h = qv.hits[0];
      return `⚠ 알림 직전 네이버 대조(자동 대조 전, "${qv.q}" 최근 ${qv.days}일): 제목에 회사·낱말이 든 기사 ${qv.hits.length}건 — 「${String(h.title).slice(0, 70)}」(${h.date}${h.source ? ` ${h.source}` : ''}) — 이미 보도됐을 수 있음, 열어 보고 보낼 것`;
    };
    const first = pick.filter((r) => r.x.alert || r.type.strength === 'strong').sort((a, b) => Number(quickHit(a)) - Number(quickHit(b)));
    const rest = pick.filter((r) => !first.includes(r)).sort((a, b) => Number(quickHit(a)) - Number(quickHit(b)));
    const o = [`즉시 알림 대상 · ${kstStamp(d.now.toISOString())} KST · 최근 ${hours}시간 · ${pick.length}건(실적 있는 갈래·문서 알림 ${first.length} · 그 밖 A ${rest.length})`];
    o.push("고른 기준: A(기자가 여러 번 킬한 약한 유형과 '관련 보도 있음' 제외) + 〔즉시 알림 대상〕 표시(문서 알림·굴뚝 겹친 신호). 이미 알림으로 보낸 것·처리한 것·기자가 쓴 것은 빠져 있다. 0건이면 보낼 것이 없다 — 채우지 않는다.");
    if (d.health.length) o.push(`[수집 상태 — 실패·오래됨은 0건이 아니라 미확인]\n${d.health.slice(0, 4).join('\n')}${d.health.length > 4 ? `\n… 그 밖 ${d.health.length - 4}줄(radar_today)` : ''}`);
    o.push(`\n〈1. 실적 있는 갈래·문서 알림 — 원문·보도 대조 뒤 보낼 것〉 ${first.length}건`);
    for (const r of first.slice(0, limit)) { o.push(...candLines(r)); if (quickLine(r)) o.push(`   ${quickLine(r)}`); }
    if (first.length > limit) o.push(`… 남은 ${first.length - limit}건(다음 알림에서)`);
    o.push(`\n〈2. 그 밖 A — 한 줄씩만〉 ${rest.length}건`);
    for (const r of rest.slice(0, 3)) o.push(`- ${r.x.watch}${r.x.company ? ` · ${r.x.company}` : ''} · ${clipAt(r.x.fact, 170)}${r.before ? (staged(r) || odiCase(r.x) ? ' ⚠ 항목 날짜 전 기사 있음(같은 사건 앞선 단계일 수 있음)' : ' ⚠ 항목 날짜 전 기사 있음(옛 일일 수 있음)') : ''} · 자세히: ${r.x.tool} · id ${r.x.id}${quickLine(r) ? `\n   ${quickLine(r)}` : ''}`);
    if (rest.length > 3) o.push(`… 남은 ${rest.length - 3}건(radar_today·scoop_desk에서)`);
    if (!d.ledger) o.push('⚠ 처리 장부를 읽지 못했다 — 이미 처리한 건·이미 보낸 알림이 섞였을 수 있다(scoop_packages로 직접 확인).');
    o.push("규칙: 여기 뜬 것도 단독 확정이 아니다 — '미보도 후보'는 검색 범위 결과일 뿐이고 수집 실패는 미보도의 증거가 아니다. 관계자 발언을 만들지 않는다.");
    return textResult(o.join('\n'));
  }

  const out = [`단독 데스크 · ${kstStamp(d.now.toISOString())} KST · 최근 ${days}일 · 레이더 항목 ${rows.length + (d.ledgerHidden ?? []).length}건 → 걷어낸 뒤 후보 ${shown.length}건`];
  out.push('읽는 법: 등급(A·B·C)은 그대로 두고, 이미 처리한 것·이미 보도된 것·기자가 여러 번 킬한 유형을 걷어낸 화면이다. 맨 위 유형은 기자가 실제로 단독을 쓴 유형. 후보가 적은 날은 적은 대로 둔다 — 약한 것으로 채우지 않는다.');
  if (d.health.length) out.push(`\n[수집 상태 — 실패·오래됨은 0건이 아니라 미확인]\n${d.health.slice(0, 6).join('\n')}${d.health.length > 6 ? `\n… 그 밖 ${d.health.length - 6}줄(radar_today)` : ''}`);

  // 접은 까닭을 나눠 적는다(11-29: 같은 리콜·같은 ITC 판정 접기도 '같은 날 같은 종류·같은 원문'으로 적혔다)
  const foldNote = [foldedSame ? `같은 사건의 다른 줄 ${foldedSame}건` : '', folded - foldedSame ? `같은 날 같은 종류·같은 원문 ${folded - foldedSame}건` : ''].filter(Boolean).join(' · ');
  out.push(`\n[1. 새 후보 — 실적 있는 유형부터] ${shown.length}건${folded ? ` (${foldNote} 접음)` : ''}`);
  // 후보는 있는데 실적 있는 유형이 하나도 없는 날: 그렇다고 먼저 말한다(약한 날을 강한 날처럼 보이게 하지 않는다)
  if (shown.length && shown[0].type.strength !== 'strong') out.push('〈실적 있는 유형〉 없음 — 기자가 단독을 쓴 유형(무역위 신청·미국 법원 제소·출입처 이름이 적힌 해외 문서·큰 공시·신축 허가)에서 새로 잡힌 것이 없다.');
  // 후보 줄은 맨 끝에 채운다(11-23): 7일 화면이 응답 상한(2만 자)에 거의 닿았다 — 넘치면 맨 끝 '5. 기자가 이미 처리한 건'(다시 추천하지 않을 목록)과
  // 규칙이 먼저 잘린다. 뒤 구역을 다 적은 뒤 남은 자리에 후보를 싣고, 모자라면 뒤쪽 후보부터 한 줄(등급·날짜·유형·회사·글 앞부분·id)로 줄인다
  const candAt = out.length;
  const candidateLines = () => {
    const lines = [];
    const fixed = out.reduce((a, l) => a + l.length + 1, 0);
    const budget = MAX_TEXT - fixed - 400;
    const COMPACT = 190;
    let used = 0;
    let left = Math.min(shown.length, limit);
    let squeezed = 0;
    let cut = 0;
    let lastStrength = null;
    const put = (l) => { lines.push(l); used += l.length + 1; };
    for (const r of shown.slice(0, limit)) {
      const { type, x } = r;
      if (type.strength !== lastStrength) { put(type.strength === 'strong' ? '〈실적 있는 유형〉' : '〈그 밖 — 원문·회사 확인으로 가를 것〉'); lastStrength = type.strength; }
      const block = candLines(r);
      left -= 1;
      const size = block.reduce((a, l) => a + l.length + 1, 0);
      // 한 번 줄이기 시작하면 그 뒤는 모두 한 줄(11-23 02:29 화면: 긴 후보만 한 줄이 되고 다음 짧은 후보는 다시 온전한 꼴로 섞였다)
      if (!squeezed && !cut && used + size + left * COMPACT <= budget) { for (const l of block) put(l); continue; }
      const when = x.date ? `${String(x.date).length > 10 ? kstStamp(x.date) : x.date} · ` : '';
      const line = `- ${x.tier} · ${when}${type.key === 'other' ? x.watch : type.label}${x.company ? ` · ${x.company}` : ''} · ${clipAt(x.fact, 80, x.company)} · id ${x.id}${ledgerMark(x)}`;
      if (used + line.length + 1 > budget) { cut += 1; continue; }
      put(line);
      squeezed += 1;
    }
    if (cut) put(`… 글자 예산으로 ${cut}건 더 못 실음(company·days·limit로 좁혀 다시 보기)`);
    if (shown.length > limit) put(`… 남은 ${shown.length - limit}건(limit 또는 company로 좁히기)`);
    if (!shown.length) put('없음 — 오늘은 걷어내고 남는 후보가 없다. 약한 유형에서 억지로 올리지 않는다(include_weak=true로 볼 수는 있다).');
    if (squeezed) put(`(글자 예산 때문에 후보 ${squeezed}건은 한 줄로 줄임 — 줄 끝 id로 각 감시 도구를 열거나 company로 좁혀 다시 보면 전체 글)`);
    return lines;
  };

  // company로 좁혀 물었으면 일정도 그 낱말이 든 사건만(11-13 운영: company=포스코에 한화솔루션 신청 사건 일정이 붙었다)
  // 12-19: 짧은 영문 낱말(LS·SK)은 낱말 경계로(common matchesQuery) — 'steels' 속 ls에 걸리지 않게
  const ahead = ktcAhead(d.docs, nowMs).filter((a) => matchesQuery(args.company, a.title, a.no, a.beat));
  if (ahead.length) {
    out.push(`\n[2. 다가오는 일정 — 출입처가 신청인인 무역위 사건, 앞으로 21일] ${ahead.length}건`);
    for (const a of ahead) out.push(`- ${a.date} ${a.step} · ${a.no ?? ''} ${clipAt(a.title, 60)} · 신청인 출입처 ${a.beat.join('·')}${a.review ? '(재심 건 — 그 보도자료 때 신청인)' : ''} · 원문: ${a.url}`);
    out.push('   진행일정의 날짜는 누리집 표기다 — 판정일인지 시한인지는 무역위·회사 확인. 결과는 회의 뒤 보도자료 전에는 미확인.');
  }
  // 11-19('단독을 위해서 더 노력해봐'): 해외 판정도 나오기 전에 — 한국산·출입처 사건의 결론 예정일·규정상 시한(EU는 출입 업종 품목만)
  const abroad = foreignAhead(d.docs, nowMs, { days: 45 }).filter((a) => a.beat)
    .filter((a) => matchesQuery(args.company, a.title, a.what, a.who ?? [], a.country));
  if (abroad.length) {
    out.push(`\n[2-2. 다가오는 해외 판정 — 한국산·출입처 사건, 앞으로 45일(호주는 기한 지난 장관 결정 대기 포함)] ${abroad.length}건`);
    for (const a of abroad.slice(0, 10)) out.push(...aheadLine(a));
    if (abroad.length > 10) out.push(`… 남은 ${abroad.length - 10}건(trade_remedies section=ahead)`);
    out.push(AHEAD_NOTE);
  }

  if (prior.length || sent.length) {
    out.push(`\n[3. 앞서 추천했고 판정이 없는 것] ${prior.length + sent.length}건 — 새 사실이 붙었을 때만 다시 낸다`
      + (sent.length ? ` (즉시 알림으로 보낸 지 하루 지난 ${sent.length}건 포함 — 정리는 candidate_feedback)` : ''));
    for (const r of prior.slice(0, 8)) out.push(`- ${r.x.prior.subject || r.x.prior.key}(패키지 ${r.x.prior.key}) ← ${r.x.watch} · id ${r.x.id}`);
    const bySent = [...sent].sort((a, b) => String(b.x.date ?? '').localeCompare(String(a.x.date ?? '')));
    for (const r of bySent.slice(0, 8)) out.push(`- 즉시 알림 보냄 ${r.x.alerted} · ${r.x.tier} · ${r.x.watch}${r.x.company ? ` · ${r.x.company}` : ''} · ${clipAt(r.x.fact, 110)} · id ${r.x.id}`);
    if (sent.length > 8) out.push(`… 알림 보낸 것 ${sent.length - 8}건 더`);
  }

  out.push('\n[4. 걷어낸 것]');
  const hidden = d.ledgerHidden ?? [];
  const judgedN = Object.values(d.hiddenBy).reduce((a, b) => a + b, 0);
  out.push(`- 이미 처리(다시 내지 않음): 처리 장부 ${hidden.length}건 · 판정 ${judgedN}건${judgedN ? `(${Object.entries(d.hiddenBy).map(([v, n]) => `${v} ${n}`).join(' · ')})` : ''}`);
  const byEntry = new Map();
  for (const x of hidden) byEntry.set(x.handled.entry.key, [...(byEntry.get(x.handled.entry.key) ?? []), x]);
  for (const [, xs] of [...byEntry].slice(0, 10)) out.push(`   ${entryLabel(xs[0].handled.entry)} ← ${xs.length}건(${xs[0].watch})`);
  if (written.length) {
    out.push(`- 기자가 이미 쓴 기사(아이뉴스24 자동 대조): ${written.length}건`);
    for (const r of written.slice(0, 8)) { const w = wroteOf(r.x); out.push(`   ${String(w.published ?? '').slice(5, 10)} 「${clipAt(w.title, 50)}」 ← ${r.x.watch}${r.x.company ? ` · ${r.x.company}` : ''} · id ${r.x.id}`); }
  }
  const viaSame = covered.filter(sameCovered).length;
  out.push(`- 이미 보도(자동 대조 '관련 보도 있음'): ${covered.length}건${viaSame ? `(그중 ${viaSame}건은 같은 사건의 다른 줄이 '관련 보도 있음' — 같은 리콜·같은 판정·같은 무역위 품목)` : ''}`);
  const byType = new Map();
  for (const r of weak) byType.set(r.type.key, [...(byType.get(r.type.key) ?? []), r]);
  out.push(`- 약한 유형: ${weak.length}건${weak.length ? ` — ${[...byType].map(([, rs]) => `${rs[0].type.label} ${rs.length}`).join(' · ')}${showWeak ? '' : ' (include_weak=true로 펼침)'}` : ''}`);
  if (showWeak) {
    for (const [, rs] of byType) {
      out.push(`   〈${rs[0].type.label}〉 ${rs[0].type.why}`);
      for (const r of rs.slice(0, 6)) out.push(`   · ${r.x.tier} · ${dayOf(r.x)} · ${r.x.company ?? ''} · ${clipAt(r.x.fact, 140)} · id ${r.x.id}`);
      if (rs.length > 6) out.push(`   · … ${rs.length - 6}건 더`);
    }
  }
  if (minor.length) out.push(`- 참고 등급(C)이라 접음: ${minor.length}건 (radar_today include_minor=true)`);

  // 장부 전체(최근 30일): 레이더 항목과 안 이어진 건도 다시 내지 않게 — 구역 도구·웹에서 찾은 후보를 낼 때 이 목록과 먼저 맞춰 본다
  const recent = (d.ledger?.entries ?? []).filter((e) => EXCLUDING.has(e.state) && e.at >= nowMs - 30 * 86400000).sort((a, b) => b.at - a.at);
  // 11-22: company로 좁힌 화면에도 41건을 다 적어 응답이 길었다(기아로 좁혀 후보 1건에 처리 목록 41줄). 좁힌 회사(별칭 포함)나 낱말이 적힌 건만 —
  // 후보도 그 회사 것만 나오므로 같은 사건 처리 기록은 그 이름을 담고 있다. 나머지는 건수만.
  const q = String(args.company ?? '').trim();
  const want = q ? companiesIn(q) : new Set();
  const related = (e) => {
    const text = `${entryLabel(e)} ${e.reason ?? ''}`;
    if (hasQuery(text, q)) return true;   // 12-19: 짧은 영문 낱말(LS·SK)은 낱말 경계로, 대소문자 무시
    const got = companiesIn(text);
    return [...want].some((b) => got.has(b));
  };
  const listed = q ? recent.filter(related) : recent;
  out.push(`\n[5. 기자가 이미 처리한 건 — 최근 30일 ${recent.length}건${q ? ` 중 '${q}' 관련 ${listed.length}건(나머지 ${recent.length - listed.length}건은 company 없이 보기)` : ''}] 여기 있는 건과 같은 사건은 어디서 찾았든 다시 내지 않는다(새 사실이 붙었을 때만, 무엇이 새로운지 밝히고)`);
  for (const e of listed.slice(0, 40)) out.push(`- ${entryLabel(e)} · ${new Date(e.at + 9 * 3600000).toISOString().slice(5, 10)}${e.reason ? ` — ${clipAt(e.reason, 70)}` : ''}`);
  if (!d.ledger) out.push('⚠ 처리 장부를 읽지 못했다 — 이미 처리한 건이 섞였을 수 있다(scoop_packages로 직접 확인).');

  out.push('\n처리 기록 남기는 법: 레이더 항목은 candidate_feedback(item_ids=[id…], verdict=킬/보류/씀, reason). 레이더 밖에서 찾은 건·답변 대기·후배 토스·예약은 package_save(state=보류/접음/발제함, item_ids=[관련 레이더 id나 원문 주소…]) — 다음부터 이 화면과 구역 도구에서 빠지거나 표시가 붙는다.');
  out.push("규칙: 여기 뜬 것도 단독 확정이 아니다 — 원문 확인 → news_check(낱말 바꿔 2~3번) → 회사 확인. '미보도 후보'는 검색 범위 결과일 뿐이고, 수집 실패는 미보도의 증거가 아니다. 관계자 발언을 만들지 않는다.");
  out.splice(candAt, 0, ...candidateLines());
  return textResult(out.join('\n'));
}
