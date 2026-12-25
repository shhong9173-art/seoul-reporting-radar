// radar_today: one private digest over the eleven private watches. It reads what the collectors already stored
// (no new fetching), keeps what is new since a cutoff, and ranks it. Failed or stale watches are listed first:
// their silence is "미확인", not "nothing new".
import { FAIL_TRACK_START, NET_ERROR_RX, failKey, laterWeak, readFeed, readFeeds, sourceCounts, weekdayHours } from './screen.mjs';
import { storeOp } from './store.mjs';
import { EXCLUDING, alertBeforeArticle, entryLabel, loadLedger, matchHandled, viaAka } from './handled.mjs';
import { dispatchHealth } from './dispatch.mjs';
import { lineText } from './gloss.mjs';
import { browserHealth } from './local_browser.mjs';
import { alertHealth, taskHealth } from './alert_health.mjs';
import { runsHealth } from './gh_runs.mjs';
import { MAINT_KINDS, MAINT_RE, kstMD, maintFolded, maintenanceMemo, stackSiteKey } from './stack_memo.mjs';
export { MAINT_KINDS, MAINT_RE, maintFolded, maintenanceMemo, stackSiteKey };
import { MAX_TEXT, beatName, clampInt, fetchJson, g2bAheadNote, hasQuery, kstSeenDay, partyLabel, safeEqual, subjectJosa, supplierBoxText, textResult, uniqueList } from './common.mjs';
import { peerLines } from './radar_tools.mjs';
import { isKrDesign, ownFilingNote, ownFilingOnly } from './patents_abroad.mjs';
import { CAL_PATH, calendarLines, calendarRows } from './calendar.mjs';
import { foreignAhead } from './ahead.mjs';
import { OLD_EMPTY_SITE, fetchErrKo, fuelName, fuelUnit, fuelVal, koreaLead, localNoticeNo, mergeListingLines, oldEmptyBundle, workforceEventText, workforceEventTier } from './overseas.mjs';
import { RATING_PATH, ratingRecent, ratingTodayLines } from './ratings.mjs';
import { basisNote, classLabel, FIGURE, foldFigurative, goodsNote, groupSameName, irNote, markName, waitReason } from './trademarks.mjs';
import { adminCleanupBill, billLine, groupBillEvents } from './assembly.mjs';
import { foreignGloss } from './gloss.mjs';
import { STACK_STALE_MS, attachmentOutline, beatBizMap, beforeBuild, buildingLine, citPriorCases, citPriorShort, citSuspectText, citSuspects, complaintCatchallOnly, uniformPriceNote, complaintTier, dedupePermits, dgtrCaseNote, dgtrDocNote, epaCompare, factoryEventText, factoryEventTier, identityNote, itcQuote, itcText, mediationPast, memoGloss, npsLateDays, otherCorp, otherCorpNote, plantGone, productKo, productOf, frStage, leadSpan, rateChangeText, rateText, retierPermit, koreaOwnMeasure, KOREA_OWN_NOTE, koreaWtoRelay, KOREA_WTO_NOTE, laterMeeting, laterMeetingNote, auTrnCase, auTrnCaseNote, reverseClip, reverseLeadText, reverseNumbersNote, staleNoticeLine, staleNoticeNote, tradePoint } from './overseas.mjs';

const KST_MS = 9 * 3600000;
const kstDate = (ms) => new Date(ms + KST_MS).toISOString().slice(0, 10);
export const kstStamp = (v) => { const t = Date.parse(v); return Number.isFinite(t) ? new Date(t + KST_MS).toISOString().slice(5, 16).replace('T', ' ') : String(v ?? '').slice(0, 16); };
// EDGAR hits count as direct changes only when the excerpt reads like a deal with the beat company.
const DEAL_WORDS = /\b(agreement|supply|offtake|off-take|joint venture|\bJV\b|memorandum|MOU|partnership|collaborat\w*|acquisition|acquire[sd]?|merger|purchase order|contract\w*|guarantee\w*|licen[cs]e|investment in|strategic|customer|order[s]? from)\b/i;
const ymd8 = (v) => (/^\d{8}/.test(String(v ?? '')) ? `${String(v).slice(0, 4)}-${String(v).slice(4, 6)}-${String(v).slice(6, 8)}` : String(v ?? '').slice(0, 10));
const has = (q, ...fields) => !q || fields.some((f) => hasQuery(f, q));
// company 낱말로 좁힐 때 항목 글에 붙인 레이더 주석(기자 판정 메모, 다른 줄을 가리키는 〔같은 사업장 …〕·〔같은 내용 외신 …〕)은 보지 않는다 —
// 11-23 radar_today company=당진에 현대제철 순천공장 굴뚝 C 3줄이 떴다. 기자 판정 메모 '현대제철 확인 결과 정기보수(순천·당진 배출구 가동중지)'의 '당진' 때문
export const queryFact = (fact) => String(fact ?? '').replace(/〔같은 (?:사업장|내용) [^〕]*〕\s*/g, '').replace(/ · ⓘ 기자 판정\([\s\S]*$/, '');

const KTC_KIND = { case: '무역위 새 조사', step: '무역위 진행일정', left: '무역위 진행 목록에서 빠짐', meeting: '무역위 회의 안건', agenda: '무역위 회의 안건', preview: '무역위 회의 예고(출입처 신청 품목)',
  news: '무역위 보도자료' };

export const WATCHES = [
  { feed: 'scoop-screen', label: '단독 후보 심사', tool: 'scoop_screen', schedule: '평일 07:10·09:40·15:10' },
  // 12-01: 아침 공장등록 0/53(팩토리온 응답 없음 06:30~08:30)이 13:10 재시도 칸으로 저절로 메워진다는 걸 수집 상태에 적는다
  { feed: 'kr-official', label: '공장등록·관보', tool: 'kr_official', schedule: '평일 08:10', retry: '평일 13:10 재시도에서 못 읽은 질의만 다시 조회(그것도 실패하면 다음 평일 08:10)' },
  { feed: 'kr-signals', label: '공정위·한전·원자재', tool: 'kr_signals', schedule: '평일 08:30·15:20' },
  { feed: 'kr-stats', label: '월간 통계(물가·생산·수입차·완성차 판매)', tool: 'kr_stats', schedule: '평일 07:30' },
  { feed: 'trade-remedy', label: '무역구제', tool: 'trade_remedies', schedule: '평일 07:40·23:00, 토 09:30' },
  // 영국 정부 무역구제 고시(uk_trade_notices_watch.py, 11-19 기자 "이거 고쳐"): gov.uk 'Trade remedies notices' 모음의 한국산 고시 — 국무장관의
  // 확정·잠정 조치·권고 거부 A, 수입 등록 B. 고시는 영국 오후(한국 20~01시)에 올라온다 — 밤 즉시 알림(21:43·23:43) 전에 잡도록 저녁·밤 여러 번
  { feed: 'uk-trade-notices', label: '영국 무역구제 고시', tool: 'trade_remedies', schedule: '매일 18:20·20:20·22:20·23:20·01:40·05:50', staleHours: 30 },
  // EU 관보 무역구제(eu_trade_defence_watch.py, 11-19 기자 "다음발전해"): 출판청 목록의 반덤핑·상계관세·세이프가드 규정·공고 — 한국산 출입 업종 품목과,
  // 제목에 한국이 없어도 본문에 출입처(해외 법인 포함)가 수출자로 나온 확정·잠정 관세(11-13 냉연 2026/2547의 포스코 베트남 16.0% — 파이낸셜뉴스 11-17)
  { feed: 'eu-trade-defence', label: 'EU 관보 무역구제', tool: 'trade_remedies', schedule: '매일 17:50·21:10·07:00', staleHours: 30 },
  // 태국 무역구제 공고(th_trade_remedy_watch.py, 11-19 기자 "단독을 위해서 더 노력해봐"): 11-15 다른 매체 단독 'TCC스틸·KG스틸, 태국 반덤핑 재심 대상'
  // (11-11 관보 — 석도강판 AD1212·크롬도금강판 AD1044 재심 중 담보 요구, 공고 PDF에 KG Steel)을 레이더가 못 봤다. 태국 오후(한국 12~19시) 공고
  { feed: 'th-trade-remedy', label: '태국 무역구제 공고', tool: 'trade_remedies', schedule: '평일 12:10·14:50·17:00·21:20' },
  // 일본 무역구제 공고(jp_trade_remedy_watch.py, 11-21 기자 "다음 업데이트 계속 진행해"): 재무성·경제산업성의 한국산 철강 조사가 잇달았다
  // (도금강판 잠정 관세 08-08~12-07·조사 12-12까지, 열연·냉연 06-01 개시). 무역협회 수입규제DB는 한 달에 한 번 몰아서 고친다
  { feed: 'jp-trade-remedy', label: '일본 무역구제 공고', tool: 'trade_remedies', schedule: '평일 11:50·14:20·16:40·19:20' },
  // 중국 무역구제 공고(cn_trade_remedy_watch.py, 12-07 기자 "새 원천은 언제든지 환영"): 상무부 무역구제조사국 첫 화면의 한국 공고 —
  // 11-30 PPS 반덤핑 일몰 재심 판정(한국 업체 26.4~46.8%, 5년 더)이 레이더에 없었다. 출입처 석화 품목(NBR·ABS·PVC·페놀 등)이 걸리면 기사
  { feed: 'cn-trade-remedy', label: '중국 무역구제 공고', tool: 'trade_remedies', schedule: '평일 12:20·16:50·21:20' },
  { feed: 'us-litigation', label: '미국 소송·ITC', tool: 'us_litigation', schedule: '평일 07:50' },
  { feed: 'partner-filings', label: '해외 파트너 공시', tool: 'partner_filings', schedule: '평일 07:00' },
  { feed: 'us-comments', label: '미 연방 의견서', tool: 'us_comments', schedule: '평일 08:20' },
  // USTR 의견서 속 한국·출입 업종(ustr_comments_watch.py, 11-15 기자 "선배가 USTR에서도 단독 나온다는데"): 미국 업계 단체·기업이 USTR에 낸
  // 의견서 첨부 본문에서 한국 + 자동차·철강·화학·전력기기 대목. 위 '미 연방 의견서'는 출입처가 직접 낸 것만 본다. 전부 B
  // 11-30: 문턱 80(평일 시간)이면 하루 두 번 도는 감시가 사흘 반 동안 끊겨도 안 보였다 — 월 07:20 목록 실패(regulations.gov HTTP 500) 뒤
  // 머지 시험 실행(저장 안 함) 성공이 GitHub 연속 실패 줄도 끊었다. 평일 시간 20(두 번 빠지면)으로
  { feed: 'ustr-comments', label: 'USTR 의견서 속 한국', tool: 'us_comments', schedule: '평일 07:20·23:20, 토 09:20', staleHours: 20 },
  // 미국 로비 공개(us_lobbying_watch.py, 12-07 기자 "새 원천은 언제든지 환영"): 12-03 경쟁지 단독 「현대차, 美 워싱턴 로비 등록 주체 추가」의
  // 원천(연방 로비공개법 등록 LD-1)이 레이더에 없었다. 분기 보고(LD-2)는 금액·쟁점·접촉 기관
  { feed: 'us-lobbying', label: '미국 로비 공개(LDA)', tool: 'us_comments', schedule: '매일 05:40·평일 19:50', staleHours: 30 },
  { feed: 'page-watch', label: '해외 공식 페이지', tool: 'page_changes', schedule: '평일 06:30·18:30' },
  // 해외 법인 경영진(leadership_watch.py, 12-10 — 선배 매체 단독 「CJ슈완스 대표 대행에 '비비고 총괄' 아레올라」 꼴): 출입처 해외 법인·자회사
  // 공식 경영진·이사회 페이지(Kraton·Q ENERGY·HMGMA·두산스코다파워·Ark Energy·Sun Metals·Superior Essex)의 이름·직함 변화 — 대표급 A, 그 밖 B
  { feed: 'leadership-watch', label: '해외 법인 경영진(인사)', tool: 'page_changes', schedule: '매일 06:20·평일 16:40', staleHours: 30 },
  { feed: 'trademarks', label: '상표 출원', tool: 'trademarks', schedule: '월 07:10', staleHours: 192, retry: '화~금 07:10 재시도에서 실패·대기한 회사만 다시 조회' },
  // 11-10: 출입처 유럽(EP)·국제(WO) 특허 공개(EPO OPS) — EP 수요일·WO 목요일 공개 뒤 토요일 아침 주 1회. 약관상 기자 전용 연결에서만.
  { feed: 'epo-patents', label: '해외 특허 공개(EP·WO·US)', tool: 'patents_abroad', schedule: '토 06:40', staleHours: 192 },
  { feed: 'assembly-bills', label: '국회 법안', tool: 'assembly_bills', schedule: '평일 08:40·17:40' },
  { feed: 'us-recalls', label: '미국 리콜(NHTSA 전체)', tool: 'us_recalls', schedule: '매일 17:10' },
  { feed: 'us-epa', label: '미국 EPA 인증', tool: 'us_epa', schedule: '매일 06:20', staleHours: 60 },
  { feed: 'us-osha', label: '미국 OSHA 점검·위반', tool: 'us_litigation', schedule: '매일 06:40', staleHours: 60, retry: '매일 12:40 재시도(아침 결과가 정상이면 건너뜀)' },
  // 미국 주 환경청 허가·공고(us_state_env_watch.py): 조지아 EPD 주간 공고 PDF·앨라배마 ADEM·루이지애나 LDEQ — 출입처 미국 공장의 대기 허가 신청·제재
  { feed: 'us-state-env', label: '미국 주 환경 허가·공고', tool: 'us_litigation', schedule: '매일 07:00', staleHours: 60 },
  { feed: 'kr-fuel', label: '국내 연비 신고', tool: 'kr_fuel', schedule: '매일 06:10', staleHours: 60 },
  { feed: 'overseas-awards', label: '해외 발주처 낙찰', tool: 'partner_filings', schedule: '평일 06:50·17:30' },
  { feed: 'kr-insolvency', label: '협력사 회생·파산', tool: 'kr_official', schedule: '평일 07:20·17:20' },
  { feed: 'kr-energy', label: '전기위·원안위', tool: 'kr_signals', schedule: '평일 15:40·18:10' },
  { feed: 'kr-building', label: '공장 부지 건축허가', tool: 'kr_official', schedule: '월 07:50', staleHours: 192, retry: '평일 13:30 재시도에서 조회 실패·시간 한도로 남은 번지만 다시 조회' },
  // 통합환경허가 정보공개(ieps_permit_watch.py, 11-21): 출입처 사업장의 변경허가(설비·공정 변경 공식 기록) B, 통합허가 C — 게시는 허가 뒤 늦을 수 있음
  { feed: 'ieps-permits', label: '통합환경허가 공개', tool: 'kr_official', schedule: '평일 13:40', staleHours: 80 },
  // 나라장터 부정당제재(g2b_sanction_watch.py, 11-29): 출입처 사업자번호로 '지금 유효한' 입찰참가자격 제한 — 새 줄 A(관련 기업 C), 바뀜·종료일 전 사라짐 B
  { feed: 'procurement-sanctions', label: '나라장터 부정당제재', tool: 'kr_official', schedule: '평일 11:20', staleHours: 80 },
  // 노르웨이 국부펀드(NBIM) 의결권(nbim_votes_watch.py, 12-01): 출입처 주총에서 회사 권고와 다른 반대 A(회의일 전이면 투표 의사), 기권·관련 기업 B, 모두 권고대로 C
  { feed: 'nbim-votes', label: '노르웨이 국부펀드 의결권', tool: 'kr_signals', schedule: '매일 18:20·21:20', staleHours: 30 },
  { feed: 'overseas-registry', label: '해외 법인 등기(영국)', tool: 'partner_filings', schedule: '평일 06:00' },
  // 유럽 공장 환경영향평가(eu_site_permit_watch.py, 12-07): 슬로바키아 질리나 지방청 EIA 게시 목록 — 기아·현대모비스 슬로바키아 공장의 주민 알림·변경 신고 A, 선별 절차 결론·이의 B, 본문 언급 C.
  // 2판(12-07): 체코 환경영향평가 정보시스템 최근 변경 — 현대차 체코·현대모비스·넥센타이어·현대제철 체코·두산스코다파워 신청 사업의 단계(신고서 공개 A, 결론·평가서·최종 의견 B)
  { feed: 'eu-site-permits', label: '해외 공장 환경영향평가', tool: 'partner_filings', schedule: '화~토 07:00', staleHours: 80 },
  // 해외 기업결합 심사(overseas_merger_watch.py, 12-08): 중국 지방 시장감독국(베이징·산시) 간이 사건 공시 — 심사 전 10일 공고, 사건 이름에 출입처
  { feed: 'overseas-mergers', label: '해외 기업결합 심사', tool: 'partner_filings', schedule: '평일 12:30·19:30·23:10', staleHours: 80 },
  { feed: 'kr-local', label: '지자체 고시·공고', tool: 'kr_official', schedule: '평일 06:30·16:20' },
  { feed: 'kr-workforce', label: '사업장 인력(국민연금)', tool: 'kr_official', schedule: '평일 15:50', staleHours: 80 },
  { feed: 'kr-stacks', label: '굴뚝 측정(공장 가동 신호)', tool: 'kr_official', schedule: '3시간마다', staleHours: 12 },
  // 노동위원회 회의(kr_labor_watch.py): 중앙·지방 14곳 첫 화면 '오늘 회의'의 사건명 앞 당사자가 출입처인 것 — 노동쟁의 조정·교섭·부당노동행위 A
  { feed: 'kr-labor', label: '노동위 회의(조정·심판)', tool: 'kr_official', schedule: '평일 08:20', staleHours: 80 },
  // 노조 성명·보도자료(union_watch.py): 금속노조·화섬식품노조 공개 게시판 새 글에 출입처 이름 — 사망·사고·파업·매각·분할·가처분 등 A
  { feed: 'union-notices', label: '노조 성명·보도자료', tool: 'kr_official', schedule: '매일 09:30·12:30·15:30·18:30·21:30', staleHours: 30 },
  // 지방의회 회의록(council_watch.py): 국회도서관 지방의정포털 회의록 API — 출입처 이름 대목에 인허가·불법·오염·감면·증설·이전 등이면 A
  { feed: 'council-minutes', label: '지방의회 회의록', tool: 'kr_official', schedule: '매일 09:10', staleHours: 60 },
  // 국회 회의록(assembly_minutes_watch.py): 열린국회정보 위원회·국정감사 회의록 PDF — 출입 업종 상임위 회의록의 출입처 이름 대목에 불법·과징금·사고·폐쇄·감산 등 + 14일 안이면 A
  { feed: 'assembly-minutes', label: '국회 회의록', tool: 'kr_official', schedule: '매일 09:50', staleHours: 60 },
  // 인도 상장 법인 공시(india_filings_watch.py): NSE 공시 RSS의 현대차 인도법인 공시 — 인수·설비·로열티 A, 이사회 결과·보도자료 B
  // 11-30: 평일 네 번 도는 감시(인도 법인 공시·타사 공시 속 출입처)의 문턱 80(평일 시간)은 나흘 가까이 끊겨도 조용했다 — 평일 하루 넘게(30) 끊기면 표시
  { feed: 'india-filings', label: '인도 법인 공시(현대차 인도)', tool: 'partner_filings', schedule: '평일 13:10·16:10·19:10·22:10', staleHours: 30 },
  // 타사 공시 속 출입처(dart_counterparty_watch.py): 출입처 아닌 회사의 양수도·공급계약·생산중단 공시에 출입처가 거래상대로 적힌 것
  { feed: 'dart-counterparty', label: '타사 공시 속 출입처(거래상대)', tool: 'kr_signals', schedule: '평일 10:50·13:50·16:50·19:50', staleHours: 30 },
  // 지분·자사주 변동(governance_watch.py, OpenDART 지분공시·자기주식 처분 결정): 임원 집단 보고·보유분 절반 넘는 임직원 보상 자사주 처분·매각 목적 처분 B
  { feed: 'governance', label: '지분·자사주 변동', tool: 'governance_changes', schedule: '평일 07:40' },
  // 임원 명단 변화(kr_exec_watch.py, 11-05 기자 요청 — 선배 매의눈이 보고서 속 한 회사 전 대표 이사 등재를 잡은 것처럼, 출입처 회사에):
  // 분기·반기·사업보고서 '임원 현황'을 바로 앞 보고서와 비교 — 오너 일가·주의 회사 출신·임기 중 빠짐·수시 인사 철 경쟁사 출신 영입 A
  { feed: 'kr-exec', label: '임원 명단 변화(정기보고서)', tool: 'kr_signals', schedule: '평일 07:50·21:50', staleHours: 60 },
  // 정기보고서 숨은 대목(kr_report_notes.py, 11-15 기자 "다른 언론사가 받아쓸 만한 큰 단독"): 출입처 분기·반기·사업보고서의 제재 현황·중요한 소송·
  // 연결 범위 변동을 앞 보고서와 비교해 새로 적힌 줄만. 전부 B(새 감시는 낮게 시작) — 제재·소송 줄이 적고 제때 읽은 것만 문서 알림 대상
  { feed: 'kr-report-notes', label: '정기보고서 숨은 대목(보고기간 후 사건·제재·소송)', tool: 'kr_signals', schedule: '평일 06:40·13:10·18:10·19:40·21:10, 토 09:40', staleHours: 80 },
  // 수시 임원 공시·타사 임원 명단(kr_exec_market.py, 11-05): 독립이사 선임·중도퇴임 신고·대표이사 변경(시장 전체, 출입처 회사 출신만 — 고위 출신 A)과
  // 출입처 소집공고 이사 후보(부실기업 경영진 여부 등), 상장사 등기임원 명단 순환 조회
  { feed: 'kr-exec-market', label: '수시 임원 공시·타사 임원 명단', tool: 'kr_signals', schedule: '매일 06:20·12:20·18:20', staleHours: 30 },
  // 문제 임원 점검(kr_exec_check.py, 11-05 기자: "임원에 대한 단독 — 문제 있는 임원"): 출입처 등기임원·미등기 사장급 한 사람씩
  // 독립이사 법정 결격 가능(상법 시행령 제34조⑤ 7호 6년·3호 겸직·1호 계열사 최근 근무)과 과거 논란 기사(이름+회사, 제목에 비위·사고·제재 낱말)
  { feed: 'kr-exec-check', label: '문제 임원 점검', tool: 'kr_signals', schedule: '매일 05:50', staleHours: 40 },
  // 해외 매체 기사 중 직접 출입처 이름이 나온 것(global_collector.py, 뉴스 수집 20분마다) — AI 번역·요약이라 원문 확인
  { feed: 'global-beat', label: '출입처 외신', tool: 'source_document', schedule: '20분마다', staleHours: 6 },
];

// Items first seen in a watch's very first run are a baseline, not news: they only count when their own date is recent.
function baselineOf(rows, key = 'firstSeen') {
  const times = rows.map((x) => Date.parse(x[key])).filter(Number.isFinite);
  return times.length ? Math.min(...times) : null;
}

// 12-07 무역구제 목록 줄: 출입처 업종 밖이 분명한 품목(영어·인도네시아어·베트남어 낱말)과, 그래도 출입처 품목이 함께 적힌 줄을 가르는 낱말
// 12-07 운영: 대만 관무서 近年調查案件에 「特定冷軋扁軋鋼品 — 韓國 中國大陸 115.12.7 自即日起進行調查 …」(중국강철 신청 한국·중국산 냉연
// 반덤핑 조사 개시 — 대만 중앙통신 12-07 13:07 보도)가 20:00 새 줄로 잡혔는데 B '목록 새 줄'에 보도 대조도 '검색 낱말을 정할 수 없어 안 함'이었다.
// 줄 낱말 풀이(gloss.mjs)에 '조사 개시'(영어 줄은 initiation)·한국·출입 업종 품목이 함께 있고, 줄에 민국 연도 날짜가 있으면 감지 14일 안일 때
// A로 올리고 나라+품목+반덤핑으로 대조한다. 일련번호만 바뀐 줄·옛 공지·업종 밖 품목·인도 DGTR 절차 공지는 위 규칙 그대로(C).
const INIT_PRODUCT_KO = /전기강판|냉연|열연|아연도금|도금강판|도금 강판|컬러강판|스테인리스|탄소강 강판|강연선|형강|후판|선재|강관|타이어|케이블|PVC|PET|카프로락탐|폴리아미드 필름|알루미늄박|철강/;
export const INIT_MAX_DAYS = 14;
export function foreignInitiation(e) {
  const text = String(e?.text ?? '');
  const gloss = foreignGloss(e?.pageId, text);
  const init = gloss ? /조사 개시/.test(gloss) && !/조사 안 함/.test(gloss) : /\binitiat(?:ion|ed|es)\b/i.test(text) && !/termination|terminated/i.test(text);
  if (!init || !(gloss ? /한국/.test(gloss) : /korea/i.test(text))) return null;
  const product = gloss ? (gloss.match(INIT_PRODUCT_KO) ?? [])[0] : (BEAT_PRODUCT.test(text) ? productKo(text)?.ko ?? null : null);
  if (!product) return null;
  // 줄에 적힌 날짜(민국 연도 115.12.7 · 2026-12-07 · 07/12/2026) 가운데 감지 INIT_MAX_DAYS일 전~하루 뒤 안의 것이 있어야 올린다 — 날짜가 없거나
  // 다 옛 날짜면 목록이 다시 그려진 옛 개시일 수 있어 B 그대로(보수적으로)
  const seen = Date.parse(e?.detectedAt ?? '');
  const day = lineDates(text).find((d) => Number.isFinite(seen) && seen - Date.parse(`${d}T00:00:00Z`) <= INIT_MAX_DAYS * 86400000
    && Date.parse(`${d}T00:00:00Z`) - seen <= 86400000);
  return day ? { product, day } : null;
}
// 12-07: 해외 무역구제 목록의 확정 조치 새 줄 — 대만 '自…至…課徵反傾銷稅'(관세 부과, 기간 명시)·'不課徵'(부과 안 함)이 한국산 출입 업종 품목에
// 붙고 줄에 감지 14일 안 날짜가 있으면 A. 대만 한국·중국산 무방향성 전기강판은 115.9.15 덤핑 최종 판정(가격 약속 거부) 뒤 부과 고시 대기 —
// 같은 표 앞선 5건은 최종 판정 뒤 62~98일에 부과 고시가 났다. 개시(foreignInitiation)처럼 B '목록 새 줄'에 묻히지 않게 한다.
export function foreignMeasure(e) {
  const text = String(e?.text ?? '');
  const gloss = foreignGloss(e?.pageId, text);
  if (!gloss || !/한국/.test(gloss)) return null;
  const kind = /관세 부과\(기간 명시\)/.test(gloss) ? '부과' : /부과 안 함/.test(gloss) ? '부과 안 함' : null;
  const product = kind ? (gloss.match(INIT_PRODUCT_KO) ?? [])[0] : null;
  if (!product) return null;
  const seen = Date.parse(e?.detectedAt ?? '');
  const day = lineDates(text).find((d) => Number.isFinite(seen) && seen - Date.parse(`${d}T00:00:00Z`) <= INIT_MAX_DAYS * 86400000
    && Date.parse(`${d}T00:00:00Z`) - seen <= 86400000);
  return day ? { product, day, kind, duty: /상계관세/.test(gloss) ? '상계관세' : '반덤핑 관세' } : null;
}
// 줄 글자 속 날짜들(YYYY-MM-DD) — 민국 연도(1xx.m.d), ISO, 일/월/연(월이 12를 넘으면 월/일로 본다)
export function lineDates(text) {
  const t = String(text ?? '');
  const out = [];
  const add = (y, m, d) => { if (m >= 1 && m <= 12 && d >= 1 && d <= 31) out.push(`${y}-${String(m).padStart(2, '0')}-${String(d).padStart(2, '0')}`); };
  for (const m of t.matchAll(/(?<![\d.])(1[01]\d)\.(\d{1,2})\.(\d{1,2})(?![\d.])/g)) add(Number(m[1]) + 1911, Number(m[2]), Number(m[3]));
  for (const m of t.matchAll(/(?<!\d)(20\d{2})-(\d{2})-(\d{2})(?!\d)/g)) add(Number(m[1]), Number(m[2]), Number(m[3]));
  for (const m of t.matchAll(/(?<!\d)(\d{1,2})[/.](\d{1,2})[/.](20\d{2})(?!\d)/g)) {
    const a = Number(m[1]), b = Number(m[2]);
    if (b > 12 && a <= 12) add(Number(m[3]), a, b); else add(Number(m[3]), b, a);
  }
  return out;
}
// 미국 관보 232조 줄 중 이미 열린 조사의 의견 마감 연장·재개 고시(12-24) — 절차 공지라 참고(C)
const US_COMMENT_EXTENSION = /\b(?:Extension|Reopening) of (?:the )?(?:Public )?Comment Period\b/i;
const US_EXT_NOTE = '이미 열린 232조 조사의 의견 마감 연장·재개 고시(새 조사 아님, 새 마감일은 원문) — 절차 공지라 참고';
export const usCommentExtension = (e) => e?.pageId === 'us-232' && US_COMMENT_EXTENSION.test(String(e?.text ?? ''));
// 12-12: 미국 관보 232조 줄의 드론(Unmanned Aircraft Systems) 온쇼어링 절차가 B로 떴다 — 항공기·드론·의약품·목재(lumber·timber)도 업종 밖
const NON_BEAT_PRODUCT = /\b(?:paper(?:board)?|kraft|tissue|kertas|karton|giấy|ceramic|keramik|porcelain|ubin|gạch|tiles?|plywood|kayu|wood(?:en)?|gỗ|sugar|gula|flour|tepung|bột mì|unmanned aircraft|drones?|aircraft|jet engines?|pharmaceuticals?|lumber|timber)\b/i;
const BEAT_PRODUCT = /\b(?:steel|baja|besi|thép|iron|alumin(?:i)?um|zinc|seng|copper|tembaga|đồng|nickel|cable|kabel|wire|tyres?|tires?|ban|polymer|poly\w+|resin|chemical|kimia|acid|asam|glycol|glikol|styrene|stirena|plastic|plastik|PVC|PET|transformer|turbine|solar)\b/i;

function isFresh(x, cut, cutDay, base, dateKey) {
  const seen = Date.parse(x.firstSeen);
  const own = String(x[dateKey] ?? '').slice(0, 10);
  if (own && own >= cutDay) return true;
  // 감시 도중 더한 출입처·원천의 첫 읽기(항목에 baseline: true)는 그 항목 날짜로만 센다
  // (11-01: 석유화학 6곳을 더한 첫 실행에 롯데케미칼 6월 의견서 3건이 오늘 B로 떴다).
  if (x.baseline === true) return false;
  return Number.isFinite(seen) && seen >= cut && !(base !== null && Math.abs(seen - base) < 120000);
}

// Press-check hints (radar_press_check.py): the subject a story would name and the words it would use. Only items whose
// subject is a beat company (or a bill's law name) get one; the checker screens nothing else. Hints are search words,
// not facts — the item's own line stays as collected.
// 타사 공시 속 출입처(dart-counterparty)의 양수도·합병·분할 기사 낱말(12-11) — 공시 회사 이름(must)과 함께 볼 때만 쓴다
const COUNTERPARTY_DEAL_ALT = {
  인수: ['인수', '매각', 'M&A', '양수', '양도', '넘겨', '넘긴', '넘기', '통합', '재편', '출자', '합병', '분할', '이관', '사업 이전', '구조조정'],
  합병: ['합병', '통합', '흡수', '재편', '구조조정'],
  분할: ['분할', '물적분할', '인적분할', '분사', '떼어', '재편', '구조조정'],
};
const ALT = {
  // 출입처 외신 사건 낱말(global_collector.py KO_EVENTS)
  원자로: ['원자로', '원전', 'SMR', '소형모듈원전', '소형원전', '원자로 용기'], 해상풍력: ['해상풍력', '풍력'], 해저케이블: ['해저케이블', '해저 케이블', 'HVDC', '케이블'], 변압기: ['변압기', '전력기기'], 모노파일: ['모노파일', '하부구조물'], 제련소: ['제련소', '제련'], 투자: ['투자', '증설', '건설'], MOU: ['MOU', '양해각서', '협약', '협력'], 입찰: ['입찰', '경쟁입찰'], 인수: ['인수', '매각', 'M&A'], 파업: ['파업', '노조', '쟁의'], 감산: ['감산', '생산 중단', '가동 중단'], ESS: ['ESS', '에너지저장'], 전고체: ['전고체', '고체 배터리', '고체배터리', '고체전지'], 태양광: ['태양광', '폴리실리콘', '모듈'], 철강: ['철강', '강판', '열연', '냉연'], 배터리: ['배터리', '이차전지'], 타이어: ['타이어'],
  한국: ['한국', '韓'],
  중국: ['중국', '中'],
  호주: ['호주', '濠', '오스트레일리아'],
  // 12-07 미국 로비 공개(LDA): 기사는 '로비스트'·'로비 회사'·'로비 자금'·'대관'으로도 쓴다
  로비: ['로비', '로비스트', '대관'], 등록: ['등록', '고용', '계약', '선임'],
  // 12-07 국제무역법원 강관 회사 사건(Hyundai Steel Pipe)의 필수 낱말 — 기사는 '유정관'·'송유관'·'파이프'로도 쓴다
  강관: ['강관', '파이프', '유정관', '송유관'],
  // 12-08 기사 제목은 '반덤핑'보다 '덤핑'('1.22% 덤핑' 예비판정·덤핑 마진·덤핑방지관세)으로 많이 쓴다
  반덤핑: ['반덤핑', '덤핑'],
  // 12-01 NBIM 의결권: 기사는 '노르웨이 국부펀드'·'노르웨이연기금'·'NBIM'으로 쓴다
  // 12-01 자동 대조가 찾은 11-23 [단독] 제목이 「현대모비스, 램프 매각에 '노르웨이 큰손' 반대 깃발」 — '큰손'도 같은 뜻으로
  국부펀드: ['국부펀드', '연기금', 'NBIM', '큰손'], 노르웨이: ['노르웨이', 'NBIM'],
  소송: ['소송', '제소', '판결', '항소', '불복'], 국제무역법원: ['국제무역법원', '무역법원', 'CIT'], 항소: ['항소', '불복', '소송', '항소법원'],
  특허: ['특허', '특허심판원', 'PTAB', '무효'], 판결: ['판결', '패소', '승소', '기각', '판정', '결정'], 상계관세: ['상계관세', '보조금'],
  반덤핑: ['반덤핑', '덤핑'], ITC: ['ITC', '무역위원회'], 유지: ['유지', '연장', '계속 부과', '5년 더'], 철폐: ['철폐', '종료', '폐지'], 특허침해: ['특허', '침해', '337조', '수입 금지', '제소'],
  공장: ['공장', '사업장', '생산기지'],
  // 12-01 무상수리 차명(게시판이 영문으로 적는 수입차) — 기사는 한글로 쓴다(4902 혼다 'ODYSSEY 등 2차종')
  ODYSSEY: ['ODYSSEY', '오딧세이', '오디세이'], PILOT: ['PILOT', '파일럿'], ACCORD: ['ACCORD', '어코드'], CIVIC: ['CIVIC', '시빅'],
  // 정정 공시 큰 변경(12-01)
  증액: ['증액', '늘려', '늘어', '확대', '불어'], 감액: ['감액', '줄여', '줄어', '축소', '삭감'], 연장: ['연장', '늦춰', '미뤄', '지연'], 폐쇄: ['폐쇄', '매각', '철수', '가동 중단', '문 닫', '공장 이전', '생산 중단'],
  착공: ['착공', '신축', '증축', '개축', '기공식', '공사 착수', '공사에 들어', '공사 현장', '건설 현장', '공사 시작'],
  신설: ['신설', '준공', '가동', '건설', '착공', '신축', '증설', '새 공장'], 부지: ['부지', '땅', '용지', '토지'], 연구소: ['연구소', 'R&D', '연구개발', '연구센터'], 인력: ['인력', '인원', '직원', '고용', '근로자', '임직원'],
  감축: ['감축', '감소', '구조조정', '희망퇴직', '감원', '줄여', '줄었'], 증원: ['증원', '늘려', '늘었', '확대', '증가'],
  // 인력 변화(국민연금·공장등록 고용): 한 낱말 묶음만 쓴다 — '고용·인력·감소·확대'처럼 흔한 말은 다른 기사도 잡는다
  // (10-31 운영: 기아 가입자 증가가 「'효율·고용' 절충…현대차·기아 공장 재편안」으로 '관련 보도 있음').
  채용: ['채용', '증원', '충원', '신입', '공채', '인력 확대', '인원 확대', '인력 증가', '인원 증가'],
  감원: ['감원', '감축', '구조조정', '희망퇴직', '인력 감소', '인원 감소', '인력 축소', '정리해고'],
  // 노동위 회의(kr-labor): 사건 종류 낱말 — 회사 이름과 함께 제목에 있어야 같은 사건 후보
  노동쟁의: ['쟁의', '파업', '조정 신청', '조정신청', '조정 중지', '조정중지', '노동위', '중노위', '지노위'],
  // 조정 회의 다음 날 결과 확인(11-04): 회의일 이후 기사만 센다(check.after) — 중지·성립·연장·파업권 낱말
  // 임원 명단 변화(kr-exec): 사람 이름과 함께 인사 낱말 — 기사엔 그 사람 이름이 있어야 같은 건(must)
  // 12-18: 외신 인사(사람 이름이 필수어)는 기사 제목이 '○○ 총괄 맡아'·'북미 CEO에 ○○'처럼 쓴다 — 임명·총괄·수장·직함도
  인사: ['인사', '영입', '선임', '승진', '퇴임', '사임', '물러', '교체', '발탁', '내정', '임원', '이사회', '임명', '총괄', '수장', 'CEO', '법인장', '본부장', '부문장'],
  사외이사: ['사외이사', '독립이사', '겸직', '결격', '임기', '연임'], 논란: ['논란', '의혹', '사퇴', '책임', '수사', '기소', '고발', '징계', '해킹', '유출', '횡령', '배임'],
  '조정 결과': ['조정 중지', '조정중지', '조정 성립', '조정안', '조정 연장', '조정 결렬', '쟁의권', '파업권', '쟁의행위', '파업 찬반', '파업', '타결', '잠정합의', '잠정 합의'],
  // 12-06 운영: 중노위 SK이노베이션 등 7개사 2차 조정(12-03) 다음 날 머니투데이 「[단독] SK이노, 연말 격려금 200% 쏜다…정유사 중 첫 임금교섭 타결」이
  // 났는데 "SK이노베이션 조정 결과"로만 찾아 '미보도 후보' — 결과 기사는 '조정'보다 교섭·타결로 쓴다
  '노사 교섭': ['노조', '노사', '임금교섭', '임단협', '단체교섭', '임금협상', '임협'],
  부당노동행위: ['부당노동행위', '노동위', '중노위', '지노위'], 교섭: ['교섭', '하청', '원청', '노란봉투'],
  부당해고: ['부당해고', '해고', '노동위', '중노위', '지노위'], 노동위: ['노동위', '중노위', '지노위', '노동위원회'],
  부당징계: ['부당징계', '징계', '감봉', '정직', '전보', '전직', '대기발령', '노동위', '중노위', '지노위'], 차별시정: ['차별시정', '차별', '노동위', '중노위', '지노위'],
  // 지분·자사주 변동(governance)
  자사주: ['자사주', '자기주식'], 임원: ['임원', '지분', '주식 보상'],
  // 노조 성명·보도자료(union-notices): 사고·고발 낱말 묶음
  불법파견: ['불법파견', '불법 파견', '직접고용', '직접 고용', '비정규직', '하청'],
  불법: ['불법', '위반', '야적', '행정처분'], 오염: ['오염', '유출', '악취', '배출'], 의회: ['의회', '시의회', '도의회', '군의회', '의원'],
  고발: ['고발', '고소', '가처분', '소송'],
  // 미국 주 상공위원회 안건(us-state-env): 세제 감면·인센티브
  감면: ['감면', '세제 혜택', '세금 혜택', '인센티브', '세액'],
  // 미국 주 채권위원회 안건(us-state-env, 11-18): 항만·공공기관이 출입처 공장 자금으로 내는 채권
  채권: ['채권', '채권 발행', '면세 채권', '수익채권', '자금 조달'],
  OSHA: ['OSHA', '산업안전보건청', '미국 노동부', '산업안전'], 벌금: ['벌금', '과징금', '제재', '위반'], 사고: ['사고', '사망', '부상', '숨져', '중상', '끼임', '추락', '화재', '폭발', '중대재해', '산재'],   // 노조 성명(11-03)도 같은 묶음
    공정위: ['공정위', '공정거래위원회'], 과징금: ['과징금', '제재', '시정명령', '고발', '경고'], 한전: ['한전', '한국전력'],
  수주: ['수주', '입찰', '낙찰', '공급', '계약'], 관세: ['관세', '반덤핑', '상계관세', '덤핑'], 판정: ['판정', '예비', '최종', '재심', '연례재심'],
  계약: ['계약', '협약', '합의', '공급', '합작', 'MOU'], 의견서: ['의견서', '의견', '제출', '요청'], 상표: ['상표', '출원', '명칭'],   // 11-22: '브랜드'는 뺌 — 「현대차, 美 US뉴스 선정 '2027 최고의 전기차 브랜드'」가 'ESSENTIAL BY HYUNDAI' 상표 출원의 '관련 보도'가 됐다
  개정안: ['개정안', '발의', '법안', '개정', '대표발의'], BAIC: ['BAIC', '베이징자동차', '베이징기차', '北汽'],
  // 12-06 운영: 전북도의회 회의록 '현대차 지원 … 1000억'(보조금)이 「현대차, 전북대병원과 새만금 의료지원 체계 구축」으로 '관련 보도 있음' — 맨 '지원'은
  // 거의 모든 기사에 있다. 넓은 묶음(직장어린이집·지원)은 미국 관보 결정문 목차의 보조금 쟁점(TRADE_SUBSIDY_ALT)에만 쓴다
  합작: ['합작', '지분', '매각', '정리', '철수', '계약', '합작사'], 보조금: ['보조금', '지원금', '인센티브', '세액공제'],
  // 12-06: 미국 차종 페이지 가격 오르내림 — '가격'(값·MSRP)은 판매 실적 기사 본문에도 흔해 「현대차, 11월 국내 판매 6.9% 감소」가 팰리세이드 가격 변화의 '관련 보도'로 붙었다
  // 맨 '인상'은 쓰지 않는다 — 12-06 운영: 「현대차 '더 뉴 싼타페' 첫 공개…'H-엣지 라이팅'으로 인상 바꿨다」(인상=모습)가 싼타페 +100달러의 '관련 보도'
  '가격 인상': ['가격 인상', '가격인상', '값 인상', '판매가 인상', '가격을 인상', '가격 올', '값 올', '판매가 올', '달러 인상', '% 인상', '달러 올'],
  '가격 인하': ['가격 인하', '가격인하', '값 인하', '판매가 인하', '가격을 인하', '가격 내', '값 내', '판매가 내', '달러 인하', '% 인하', '달러 내', '가격 하락', '값 하락'],
  리콜: ['리콜', '결함', '시정조치', '화재 위험'], 무상수리: ['무상수리', '무상 수리', '보증 연장', '보증기간', '서비스 캠페인', '무상 교체', '무상 점검'], 가격: ['가격', '판매가', '출고가', 'MSRP', '값'], 미국: ['미국', '美'], EU: ['EU', '유럽', '유럽연합', '歐'], 세이프가드: ['세이프가드', '긴급수입제한', '수입 제한', '수입제한'],
  EPA: ['EPA', '환경보호청', '인증', '주행거리', '연비'],
  // 미국 소비자 결함 신고 급증의 부품 낱말(NHTSA 부품 분류 → 기사 낱말, 11-23)
  와이퍼: ['와이퍼', '시야', '앞유리'], 시야: ['시야', '와이퍼', '앞유리', '김서림'], 앞유리: ['앞유리', '유리', '윈드실드', '깨짐', '파손'], 엔진오일: ['엔진오일', '엔진 오일', '오일 소모', '오일 감소', '오일 과다'], ICCU: ['ICCU', '통합충전제어장치', '충전제어'], 선루프: ['선루프', '썬루프', '파노라마', '유리'], 에어백: ['에어백'], 엔진: ['엔진'],
  // 12-22 운영: 기아 SORENTO HYBRID 'ELECTRICAL SYSTEM' 신고 급증이 「'전기차 하면 테슬라'…안방서도 혁신 이미지 밀리는 현대차·기아」로
  // '관련 보도 있음' — 맨 '전기'가 '전기차' 속에서 맞았다. 맨 '배터리'도 전기차 배터리 기사에 흔하다. 전기 결함을 뜻하는 말로만 맞춘다
  전기장치: ['전기장치', '전기 장치', '전기계통', '전기 계통', '전기 결함', '전기적', '전장', '배선', '퓨즈', '누전', '합선', '방전'],
  // 12-22: 흔한 말 속에서 맞는 다른 표기를 뺀다 — '동력'(성장 동력), '구동'(AI 구동), '속도'(전환 속도), '조명'(재조명), '라이트'(하이라이트),
  // '카메라'·'후방'(후방 산업), '차로'(전기차로 바꾼다), '차선'(차선책). 결함을 뜻하는 붙은 말로만 맞춘다(전기장치와 같은 이유)
  변속기: ['변속기', '동력 상실', '동력상실', '동력 손실', '동력 전달', '동력전달', '파워트레인', '구동계', '구동축'], 조향: ['조향', '스티어링', '핸들'], 브레이크: ['브레이크', '제동'], 연료: ['연료', '주유'], 안전벨트: ['안전벨트'],
  시트: ['시트', '좌석'], 서스펜션: ['서스펜션', '현가'], 도어: ['도어', '잠금', '문 열림'], 램프: ['램프', '전조등', '헤드라이트', '헤드램프', '후미등', '미등', '방향지시등'], 후방카메라: ['후방카메라', '후방 카메라', '후방 영상', '후방 감지', '후진'],
  전방충돌: ['전방충돌', '긴급제동', '충돌방지'], 차로: ['차로 유지', '차로유지', '차로 이탈', '차로이탈', '차선 유지', '차선유지', '차선 이탈', '차선이탈'], 크루즈: ['크루즈', '정속주행', '정속 주행', '급가속', '의도치 않은 가속', '속도 제어', '속도 조절'], 자세제어: ['자세제어', 'ESC'], 휠: ['휠'], 차체: ['차체'],
  회생: ['회생', '법정관리', '파산', '기업회생', '워크아웃'], 파산: ['파산', '청산', '회생', '법정관리'], 법정관리: ['법정관리', '파산', '회생', '청산', '기업회생'], 청산: ['청산', '파산', '해산', '법정관리'], 해산: ['해산', '청산', '폐업'], 매각: ['매각', '인수', 'M&A', '새 주인'],
  허가: ['허가', '인가', '승인', '전기위원회'], 법인: ['법인', '현지법인', '자회사', '설립'], 영국: ['영국', 'UK', '英'], 원안위: ['원안위', '원자력안전위원회', '의결', '심의'],
  발주: ['발주', '입찰', '낙찰', '구매'],
  산소공장: ['산소공장', '산소 공장', '산소플랜트', 'ASU', '공기분리'],
  환경영향평가: ['환경영향평가', '환경평가'], 산업단지: ['산업단지', '산단'], 이전: ['이전', '옮겨', '옮긴다'], 매립: ['매립', '매립장'],
};
const ASX_KO = { PLS: '필바라', ARU: '아라푸라', ASN: '앤슨', '01958': 'BAIC' };   // 12-18 앤슨 리소스(포스코홀딩스 유타 리튬 실증)
// 12-22: ASX 제목의 'contract'가 사업 공사·용역 낙찰(시공사·용역사에 준 계약)이면 출입처와의 계약 변화가 아니다 — 사업 진척 단서라 B.
// 12-22 화면: 아라푸라 「Award of Bulk Earthworks Contract」(12-20, 놀런스 사업 토목 공사)가 낱말 contract 하나로 A(현대차·기아)에 올랐다.
// 제목에 출입처·한국·공급(offtake) 낱말이 같이 있으면(flags) 그대로 A
const ASX_WORKS = /\b(?:earth ?works?|civil|construction|EPCM?|drilling|haulage|engineering|camp|accommodation|mining services|contractor|tender)\b/i;
const ASX_PARTY_FLAG = /^(?:offtake|supply|binding|hyundai|kia|posco|seah|korea|korean|mou|memorandum|strategic|investment|placement|financ|partner)$/;
export const asxWorksContract = (x) => x?.source === 'ASX' && ASX_WORKS.test(String(x.title ?? ''))
  && (x.flags ?? []).length > 0 && !(x.flags ?? []).some((f) => ASX_PARTY_FLAG.test(String(f)));
// 12-19 운영: 앤슨 'Second Tranche Payment from POSCO'(12-14)가 '포스코홀딩스 앤슨'으로만 찾아 미보도 후보였는데, 12-16 「[단독] 포스코,
// 美 유타 리튬 실증에 2차분 300만 호주달러 지급」이 나와 있었다 — 기사는 공시 회사 대신 사업(유타 리튬)으로, 회사는 '포스코'로 쓴다
const ASX_PROJECT = { ASN: ['유타 리튬', '유타주 리튬'] };
const PARTNER_AKA = { 포스코홀딩스: ['포스코'] };
// EDGAR 공시 회사의 한국 기사 표기(앞부분만 — '넥사 리소시스'·'클리블랜드-클리프스' 모두 맞게). 표기를 모르면 보도 대조를 하지 않는다:
// 영문 첫 낱말('FIRST' 등)로 찾으면 아무 기사도 못 찾아 '미보도 후보'가 된다(10-31 운영: 한화솔루션 FIRST SOLAR 10-Q).
const EDGAR_KO = { FSLR: '퍼스트솔라', NEXA: '넥사', CLF: '클리블랜드', KT: 'KT', PBK: '파워뱅크', ALB: '앨버말', TSLA: '테슬라', GM: 'GM', F: '포드',
  RIVN: '리비안', NUE: '뉴코어', STLD: '스틸다이내믹스', X: 'US스틸', FCX: '프리포트', SQM: 'SQM', LAC: '리튬아메리카스', ENPH: '엔페이즈', NEE: '넥스트에라' };
// 발췌가 소송·특허 서술이면 '계약' 대신 '특허'로 찾는다(10-31: 퍼스트솔라 10-Q의 한화큐셀 특허침해 USITC 청원 문단)
const LITIGATION = /\b(?:infring\w*|lawsuit|complaint|petition|USITC|litigation|patent\w*)\b/i;
// 발췌에 적힌 거래 날짜(11-04: Rhythm 10-Q 'On January 4, 2024, … entered into a license agreement … with LG Chem', Aptiv 10-Q
// 'On August 14, 2026, Hyundai … invested approximately $250 million in Motional'이 A — 이미 있던 거래를 다시 적은 것이다)
const MONTHS = { january: 1, february: 2, march: 3, april: 4, may: 5, june: 6, july: 7, august: 8, september: 9, october: 10, november: 11, december: 12 };
export function snippetDates(text) {
  const out = [];
  for (const m of String(text ?? '').matchAll(/\b(January|February|March|April|May|June|July|August|September|October|November|December)\s+(?:(\d{1,2}),\s*)?(20\d\d)\b/gi)) {
    out.push(`${m[3]}-${String(MONTHS[m[1].toLowerCase()]).padStart(2, '0')}-${String(m[2] ?? 1).padStart(2, '0')}`);
  }
  return out;
}
const PERIODIC = /^(?:10-Q|10-K|20-F|40-F|10-KT|10-QT)\b/i;   // 정기 보고서 — 날짜 없는 계약 서술은 기존 약정 반복일 때가 많다
const OLD_DEAL_DAYS = 45;
function oldDealOf(x) {
  if (x.source !== 'EDGAR') return null;
  const filed = Date.parse(String(x.date ?? '').slice(0, 10));
  const ds = snippetDates(x.snippet).filter((d) => Number.isFinite(Date.parse(d)));
  if (!ds.length || !Number.isFinite(filed)) return null;
  const recent = ds.some((d) => (filed - Date.parse(d)) / 86400000 <= OLD_DEAL_DAYS);
  return recent ? null : ds.sort().at(-1);
}
const COUNTRY_KO = {
  DNK: '덴마크', SWE: '스웨덴', FIN: '핀란드', NOR: '노르웨이', ESP: '스페인', PRT: '포르투갈', GBR: '영국', DEU: '독일', NLD: '네덜란드', BEL: '벨기에',
  FRA: '프랑스', ITA: '이탈리아', IRL: '아일랜드', AUT: '오스트리아', POL: '폴란드', CZE: '체코', SVK: '슬로바키아', HUN: '헝가리', ROU: '루마니아',
  BGR: '불가리아', GRC: '그리스', HRV: '크로아티아', SVN: '슬로베니아', EST: '에스토니아', LVA: '라트비아', LTU: '리투아니아', CHE: '스위스', BHR: '바레인', TWN: '대만',
  Iraq: '이라크', Jordan: '요르단', 'Egypt, Arab Republic of': '이집트', Morocco: '모로코', Tunisia: '튀니지', Lebanon: '레바논', Uzbekistan: '우즈베키스탄',
  Kazakhstan: '카자흐스탄', India: '인도', Bangladesh: '방글라데시', Pakistan: '파키스탄', 'Viet Nam': '베트남', Philippines: '필리핀', Indonesia: '인도네시아',
  Ukraine: '우크라이나', 'South Africa': '남아공', Kenya: '케냐', Nigeria: '나이지리아', Ethiopia: '에티오피아', Turkiye: '튀르키예', Mongolia: '몽골',
};
export const countryKo = (c) => COUNTRY_KO[String(c ?? '').trim()];
export const firmName = (n) => String(n ?? '').replace(/주식회사|\(주\)|㈜|\(\d{3}-\d{2}-\d{5}\)/g, '').trim();
export function insolvencyLine(e) {
  const ind = e.industry ?? {};
  const what = e.watch ? `출입처 협력사 명단(${[e.watch.beat, e.watch.relation].filter(Boolean).join(' · ')})`
    : ind.label ? `공장등록 업종 ${ind.label}${ind.product ? ` · 주생산품 ${uniqueList(ind.product).slice(0, 40)}` : ''}${ind.employees != null ? ` · 종업원 ${ind.employees}명` : ''}`
      : '공장등록 없음 — 이름 낱말만';
  const where = ind.address ? ` · ${String(ind.address).split(/\s+/).slice(0, 2).join(' ')}` : '';
  return `${e.company} (${e.court}${e.caseNo ? ` ${e.caseNo}` : ''}) · ${what}${where}${identityNote(ind)}`;
}
// places: search words that narrow the query (시·군, 나라) but cannot mark a story alone — a headline with the company and
// its city is often another story (10-31: 고려아연 울주 안전점검 공고가 '고려아연 온산제련소 지원 울주군 집수리' 기사로 '관련 보도 있음').
// must: an article has to name one of these (title or text) to count — for a site of a company with several (포스코 광양·포항).
// 회생·파산 공고의 보도 대조 낱말은 절차대로: 파산 선고를 '회생'으로 찾으면 '○○ 파산' 기사를 못 찾는다
// (10-31 운영: 케이아이씨·남양테크 파산 선고가 "케이아이씨 회생"으로 대조돼 '미보도 후보').
// 부처 보도자료 제목의 사건 낱말(12-06) — 기사 제목은 부처 이름보다 이 낱말을 쓴다
// 미국 관보 결정문 목차의 흔치 않은 보조금 쟁점(11-27 경쟁지 [단독] '애들 보육비가 철강 보조금?…포스코·현대제철 직장어린이집까지 겨눈 美')
const TRADE_SUBSIDY_ALT = ['보조금', '상계관세', '어린이집', '직장', '지원'];
// 상계관세만 다룬 미국 고시(제목에 Countervailing만)는 제목에 '덤핑'만 있고 미국·상계 표시가 없는 기사를 다른 건으로 본다(12-12 운영: 미국 열연
// 상계관세 2024년분 예비(포스코 1.10%·현대제철 0.66%)가 국내 무역위 열연 반덤핑 기사 「파는 포스코 사는 동국씨엠…열연강판 반덤핑 셈법 갈렸다」로
// '관련 보도 있음'이 됐다). 예외 낱말이 같이 있으면(「美, 포스코 열연 반덤핑·상계관세…」) 같은 건일 수 있어 그대로 센다
export const US_CVD_UNLIKE = { 덤핑: ['美', '미국', '상무부', '상계', '보조금'] };
const cvdOnly = (title) => /countervailing/i.test(String(title ?? '')) && !/anti-?dumping|less[- ]than[- ]fair/i.test(String(title ?? ''));
// 12-19: 미국 관보 판정은 제목에 다른 나라 이름이 있고 미국 표시가 없는 기사를 다른 건으로 본다(약한 근거로만 남김) — 12-16 미국 송유관 반덤핑
// 연례재심 최종(fr:2026-25716, 23:00 수집)이 그날 「캐나다, 휴스틸·현대스틸파이프 '반덤핑 칼날'…」(캐나다 반덤핑 기사)로 '관련 보도 있음'이 돼
// 23:43 즉시 알림에서 빠졌고, 경쟁지가 23:34 [단독] 「美, 한국산 송유관 반덤핑 관세 0%→…」을 냈다
const US_MARK = ['美', '미국', '상무부', 'ITC', '국제무역위'];
export const US_FOREIGN_UNLIKE = Object.fromEntries(['캐나다', '加', '호주', '濠', '인도', '印', 'EU', '유럽', '영국', '英', '중국', '中', '일본', '日', '베트남',
  '태국', '말레이시아', '인도네시아', '인니', '튀르키예', '터키', '멕시코', '브라질', '대만', '남아공', '사우디', '파키스탄', '필리핀'].map((k) => [k, US_MARK]));
const usOnly = (h) => (h ? { ...h, unlike: { ...US_FOREIGN_UNLIKE, ...(h.unlike ?? {}) } } : h);
const frCheck = (h, title = '') => {
  if (!h) return h;
  const out = usOnly(h.terms?.includes('보조금') ? { ...h, alts: { ...h.alts, 보조금: TRADE_SUBSIDY_ALT } } : h);
  return cvdOnly(title) ? { ...out, unlike: { ...(out.unlike ?? {}), ...US_CVD_UNLIKE } } : out;
};
// 미국 관보 232조·해외 무역구제 목록 줄의 보도 대조(12-06): 품목 낱말이 사업보고서에 가장 많이 나온 출입처 + 품목(필수어) + '관세'(반덤핑·상계관세 포함)
export const us232Check = (lp) => {
  const p = (lp?.products ?? []).map((x) => ({ label: x.label, top: (x.companies ?? []).filter((c) => c.status === 'found').sort((a, b) => b.hits - a.hits)[0] }))
    .find((x) => x.top);
  return p ? hint(p.top.company, ['관세'], [], [p.label]) : undefined;
};
// 12-22 운영: 호주 사건(TRN·EPR) 대조는 '호주'를 사건 낱말로 셌다 — 제목에 회사와 '반덤핑'만 있으면 다른 나라 기사도 같은 건이 됐다
// (사건 698 종료재심 장관 결정에 「[모닝 리포트] "KG스틸, 中 철강 반덤핑 수혜…"」(12-18)가 앞선 기사로 붙음). 나라 이름은 지명(places)으로 빼고
// 기사(제목·요약)에 호주 표기가 있어야 같은 건으로 센다(must)
export const auCheck = (who) => hint(who, ['호주', '반덤핑'], ['호주'], ['호주']);
const BRIEF_EVENTS = [['리콜', /리콜|시정조치/], ['무상수리', /무상\s?수리/], ['과징금', /과징금/], ['반덤핑', /반덤핑|덤핑방지/]];
export const insolvencyWord = (kind) => (/파산/.test(String(kind ?? '')) ? '파산' : /M&A|매각/.test(String(kind ?? '')) ? '매각' : '회생');

// 출입처 외신 대조 낱말: 나라·주 이름이 있으면 검색어 둘째 낱말로 넣고(places — 사건 낱말로는 안 셈) 기사 본문에 있어야 같은 건(must).
// 둘째에 넣어야 두 번째 질의('회사 사건 지명')가 좁혀진다 — 셋째면 질의에 안 들어간다(scoop_screen.queries는 앞 두 낱말만).
// since: 외신은 국내 기사보다 늦게 나오는 일이 많아 대조 시작을 게재일 GB_LEAD_DAYS일 전으로 당긴다(대조기의 3일 여유를 더해 10일).
export const GB_LEAD_DAYS = 7;
// 한국어 제목의 라틴 글자 고유어(HTWO·PV5·EV7·CATL 등) — 나라 이름이 없을 때 기사에 이 중 하나는 있어야 같은 건으로 센다(없으면 약한 근거).
// 11-10 운영: Just Auto 「현대차 HTWO 광저우와 에어리퀴드 차이나, 수소 모빌리티 MOU 체결」이 "현대차 MOU"로 대조돼 포스코퓨처엠·현대차
// 흑연 협력 기사로 '관련 보도 있음'. 회사 영문 이름·흔한 약어(MOU·EV·SUV·ESS·H2 등)는 고유어가 아니다.
const GB_LATIN_SKIP = new Set(['MOU', 'EV', 'EVS', 'SUV', 'SUVS', 'AI', 'ESS', 'CEO', 'CFO', 'CTO', 'COO', 'IPO', 'OE', 'OEM', 'US', 'USA', 'UK', 'EU', 'IRA',
  'HVDC', 'SMR', 'LNG', 'LPG', 'GW', 'MW', 'GWH', 'MWH', 'KWH', 'KW', 'CO2', 'ESG', 'IT', 'SW', 'SDV', 'HEV', 'PHEV', 'BEV', 'FCEV', 'ICE', 'NCC', 'KRW',
  'USD', 'EUR', 'JV', 'B2B', 'B2C', 'Q1', 'Q2', 'Q3', 'Q4', 'PE', 'PP', 'ABS', 'NEV', 'LFP', 'NCM', 'NCA', 'RE100', 'H2', 'R&D', 'M&A', 'TV', 'PR', 'VS',
  'HYUNDAI', 'KIA', 'POSCO', 'LG', 'SK', 'LS', 'HD', 'GS', 'OCI', 'KG', 'HL', 'DL', 'S-OIL', 'MOBIS', 'MANDO', 'HANKOOK', 'NEXEN', 'KUMHO', 'HANWHA',
  'DOOSAN', 'HYOSUNG', 'TAIHAN', 'LOTTE', 'GENESIS',
  // 12-06 운영: Electrek 「…전기차 가격 최대 하락 TOP 10…」의 'TOP'이 고유어로 잡혀 "현대차 TOP 보조금"으로 대조·필수어 — 기사에 TOP이 없어 미보도 후보
  'TOP', 'BEST', 'NEW', 'NO']);
export const gbNames = (koTitle) => [...new Set((String(koTitle ?? '').match(/[A-Za-z][A-Za-z0-9&-]*[A-Za-z0-9]/g) ?? [])
  .filter((w) => !GB_LATIN_SKIP.has(w.toUpperCase())))].slice(0, 3);
// 한국어 제목의 차명도 고유어처럼 필수어(하나만 있으면 됨)로 쓴다. 12-06 운영: Electrek 「세액공제 종료 이후 전기차 가격 최대 하락 TOP 10…
// 현대차 아이오닉 5, 7350달러 절약 1위」가 "현대차 보조금"으로 대조돼 「보조금 기다리나?…현대차·기아 11월 전기차 판매 '뚝'」(국내 보조금 소진)으로
// '관련 보도 있음'. 흔한 낱말과 겹치는 차명(레이·포터·골프·파일럿·앙코르, 로봇 이름 아틀라스)은 뺀다.
const GB_KO_MODELS = ['아이오닉', '코나', '팰리세이드', '싼타페', '싼타크루즈', '투싼', '쏘나타', '아반떼', '그랜저', '캐스퍼', '스타리아', '넥쏘', '베뉴',
  '쏘렌토', '스포티지', '카니발', '셀토스', '니로', '텔루라이드', '모하비', '쏘울', '토레스', '액티언', '렉스턴', '코란도', '티볼리', '무쏘', '콜레오스',
  '아르카나', '트랙스', '트레일블레이저'];
export const gbKoModels = (koTitle) => GB_KO_MODELS.filter((m) => String(koTitle ?? '').includes(m)).slice(0, 2);

// 회사 이름과 함께 쓰면 거의 모든 기사에 걸리는 낱말. 나라·고유어 없이 이 낱말뿐인 외신은 자동 대조하지 않는다(대조 안 함 — news_check로 직접).
// 11-22 운영: Nikkei 「현대차·혼다, 하이브리드차 출격…전기차 투자 확대세」가 "현대차 투자"로 대조돼 「312조 영남권 메가프로젝트…현대차 투자 점검」·
// 「완주군 '수소산업'…현대차 투자연계」로 '관련 보도 있음' — 단독 데스크에서 '이미 보도'로 걷혔다.
// 12-01 운영: InsideEVs 「현대차, 배터리 교체형 전기차 공개했지만 국내 출시 계획 없어」(현대 머큐리 콘셉트)가 "현대차 배터리"로 대조돼
// 「삼성·현대차, 배터리 협력에 이어…」·「현대차 배터리부터 AI까지 현지화」로 '관련 보도 있음' — 업종 낱말(배터리·철강·타이어·태양광)은
// 그 업종 회사 이름과 함께면 거의 모든 기사에 걸린다
// 12-18: '인사'도 — 「현대차, 글로벌 판매 부문장에 ○○ 승진 임명」을 '현대차 인사'로만 찾으면 12월 정기 인사 기사가 다 걸린다. 사람 이름(gbPeople)이 있을 때만 대조
const GB_BROAD = new Set(['투자', '관세', '배터리', '철강', '타이어', '태양광', '인사']);
// 외신 인사 제목의 사람 이름: 직함 뒤 '에·으로·로' 다음 낱말, 또는 승진·임명·선임·발탁·내정·영입 바로 앞 낱말(1~3개). 직함·동사 낱말은 뺀다.
// 기사가 성만 쓸 수 있어 여러 낱말 이름은 뒤 낱말도 넣는다(필수어는 하나만 있으면 된다)
const GB_ROLE = 'CEO|COO|CFO|CTO|사장|부사장|대표|회장|부회장|의장|법인장|본부장|부문장|총괄|수장|책임자|이사|전무|상무';
const GB_ROLE_IN = new RegExp(GB_ROLE);
const GB_PERSON_STOP = new Set(['승진', '임명', '선임', '발탁', '내정', '영입', '신임', '겸', '체제', '사임', '퇴임', '교체', '출신', '전격', '새']);
export function gbPeople(koTitle) {
  const t = String(koTitle ?? '');
  const out = [];
  const take = (s) => {
    // 직함·조사로 끝나는 낱말(부문장에·사장으로) 뒤의 낱말만 — 「판매 부문장에 홍길동」의 '판매'는 이름이 아니다
    const all = String(s ?? '').trim().split(/\s+/);
    const cut = all.reduce((at, w, i) => (GB_ROLE_IN.test(w) || /(?:에|으로|로|은|는|의|을|를|와|과)$/.test(w) && w.length > 2 ? i : at), -1);
    const words = all.slice(cut + 1).filter((w) => /^[가-힣]{2,6}$/.test(w) && !GB_PERSON_STOP.has(w));
    if (!words.length || words.length > 3) return;
    out.push(words.join(' '));
    if (words.length > 1) out.push(words[words.length - 1]);
  };
  for (const m of t.matchAll(new RegExp(`(?:${GB_ROLE})(?:에|으로|로)\\s+((?:[가-힣]{2,6}\\s?){1,3})`, 'g'))) take(m[1]);
  for (const m of t.matchAll(/((?:[가-힣]{2,6}\s){0,2}[가-힣]{2,6})\s+(?:승진|임명|선임|발탁|내정|영입)/g)) take(m[1]);
  return [...new Set(out)].slice(0, 4);
}
// 12-19 운영: EC&M 「LS일렉트릭, 1억6800만달러 투자해 Utah 변전설비 캠퍼스 확장」 — 번역기가 주 이름을 영어(Utah)로 남겨 나라·주 낱말(GB_COUNTRY)로
// 못 잡고 라틴 고유어로 잡혀 "LS일렉트릭 Utah 투자"로 대조·필수어 'Utah' — 국내 기사는 '유타'라 「LS일렉트릭, 美유타 증설」 같은 기사를 못 맞춰
// '미보도 후보'. 대조 낱말을 고를 때만 영어 지명을 국내 기사 표기로 바꾼다(화면의 번역 제목은 그대로).
const GB_EN_PLACES = [['South Carolina', '사우스캐롤라이나'], ['North Carolina', '노스캐롤라이나'], ['New Jersey', '뉴저지'], ['Nuevo Leon', '누에보레온'],
  ['Nuevo León', '누에보레온'], ['Alabama', '앨라배마'], ['Georgia', '조지아'], ['Texas', '텍사스'], ['Tennessee', '테네시'], ['Michigan', '미시간'],
  ['Ohio', '오하이오'], ['Kentucky', '켄터키'], ['Indiana', '인디애나'], ['Arizona', '애리조나'], ['Louisiana', '루이지애나'], ['California', '캘리포니아'],
  ['Illinois', '일리노이'], ['Pennsylvania', '펜실베이니아'], ['Virginia', '버지니아'], ['Nevada', '네바다'], ['Mississippi', '미시시피'],
  ['Oklahoma', '오클라호마'], ['Kansas', '캔자스'], ['Wisconsin', '위스콘신'], ['Minnesota', '미네소타'], ['Iowa', '아이오와'], ['Utah', '유타'],
  ['Colorado', '콜로라도'], ['Ontario', '온타리오'], ['Quebec', '퀘벡'], ['Mexico', '멕시코'], ['Canada', '캐나다'], ['Poland', '폴란드'],
  ['Czech', '체코'], ['Hungary', '헝가리'], ['Slovakia', '슬로바키아'], ['Vietnam', '베트남'], ['India', '인도'], ['Indonesia', '인도네시아']];
export const gbPlaceKo = (koTitle) => GB_EN_PLACES.reduce((t, [en, ko]) => t.replace(new RegExp(`(?<![A-Za-z])${en}(?![A-Za-z])`, 'g'), ko), String(koTitle ?? ''));
// 12-19 운영: 나라장터 소액 계약(기아 '치매안심센터 업무 차량 임차', 영풍 '광림초 바닥보수 전기공사')이 '약 0억원'으로 떴다 —
// 1억원 아래는 만원 단위로 적는다(기사 표기처럼 붙여 씀: 3,450만원)
export const eokWon = (v) => (!v ? null : v < 1e8 - 5e3 ? `약 ${Math.max(1, Math.round(v / 1e4)).toLocaleString('en-US')}만원`
  : `약 ${Math.round(v / 1e8).toLocaleString('en-US')}억원`);

export const gbHint = (who, terms, country, published, koTitle = '') => {
  const names = country ? [] : [...gbNames(koTitle), ...gbKoModels(koTitle), ...(terms.includes('인사') ? gbPeople(koTitle) : [])];
  if (!country && !names.length && terms.every((t) => GB_BROAD.has(t))) return undefined;
  const h = country ? hint(who, [terms[0], country, ...terms.slice(1)], [country], [country])
    : names.length ? hint(who, terms, [], names) : hint(who, terms);
  const t = Date.parse(published ?? '');
  return h && Number.isFinite(t) ? { ...h, since: kstDate(t - GB_LEAD_DAYS * 86400000) } : h;
};

const withSince = (h, day) => (h && /^\d{4}-\d{2}-\d{2}$/.test(String(day ?? '')) ? { ...h, since: day } : h);
const sinceMonth = (h, month) => (h && /^\d{4}-\d{2}$/.test(String(month ?? '')) ? { ...h, since: `${month}-01` } : h);

// 무역위 항목 보도 대조(11-08): 회사 이름이 누리집에 대개 없어 품목 이름으로 찾는다('석도강판 반덤핑'). 기사 제목은 짧은 품목 이름을 쓰고
// '인쇄제판용 평면모양 사진플레이트' 같은 긴 정식 품목명은 제목에 잘 안 나와 '미보도 후보'로 잘못 보일 수 있어, 띄어쓰기·쉼표 없는 10자 이하만.
// 덤핑·세이프가드 조사만(특허·원산지 같은 불공정무역행위는 사건 낱말이 제각각이라 뺌). 보도자료(news)는 이미 공개된 뉴스라 대조하지 않는다.
// 무역위 조사 유형(11-11): 누리집 사건 주소의 invstg_type_code — 10100001은 덤핑(사건번호 '구제 23-…', 운영 진행 목록의 이 코드 사건은
// 모두 반덤핑조사), 10100002는 불공정무역행위('구제 4-1-…'). 막 개시한 사건은 상세에 유형이 비어 있다
// (11-05 '중국, 미국, 말레이시아산 아크릴산 2-에틸헥실' — 유형 미상·제목에 '덤핑' 없음).
export function ktcType(e) {
  const code = /invstg_type_code=(\d+)/.exec(String(e?.url ?? ''))?.[1];
  return code === '10100001' ? '덤핑' : code === '10100002' ? '불공정무역행위' : null;
}

// 무역위 새 반덤핑 원심 조사(출입 업종 품목)는 A(11-11): 11-05 16:49 레이더가 B로 잡은 '아크릴산 2-에틸헥실' 새 조사가 다음 날
// 기자 [단독] 「LG화학, 수입산 점착제 원료 반덤핑 조사 신청」(11-06 14:42)이 됐다(Claude가 이 항목으로 11-06 발제 추천 → 기자 취재로
// 신청인 확인). 자동 등급은 B, 자동 보도 대조는 안 함(품목 띄어쓰기·유형 미상)이라 Claude가 따로 보지 않았으면 위로 안 올라왔다.
// 국내 생산자가 신청해야 열리는 조사라 출입처가 신청인일 수 있다(누리집엔 신청인 이름이 없다). 재심(종료·연장)·불공정무역행위는 그대로.
export function ktcNewDumping(e) {
  if (e?.ktcKind !== 'case' || !e?.beat) return false;
  const t = `${e?.label ?? ''} ${e?.text ?? ''}`;
  if (/재심|종료|연장|우회|불공정|원산지|특허|상표|디자인|영업비밀/.test(t)) return false;
  return ktcType(e) === '덤핑' || /덤핑/.test(t);
}

export function ktcHint(e) {
  const p = String(e?.product ?? '').trim();
  // 회의 안내(11-29): 안건마다 품목이 있다 — 의결 안건 가운데 덤핑·세이프가드 품목 이름(첫 낱말)으로 찾는다. 「제479차 11월 무역위원회 개최 안내」(PVC·석도강판
  // 예비판정 의결)가 단독 데스크 후보에 '검색 낱말을 정할 수 없어 대조 안 함'으로 떴다 — 회의 뒤 보도자료로 기사가 나온다
  if (!p && ['meeting', 'agenda'].includes(e?.ktcKind)) {
    const decide = (/의결: ([^;]+)/.exec(String(e?.text ?? '')) ?? [])[1] ?? '';
    const rows = decide.split(/\s*\/\s*/).filter((r) => /덤핑|세이프가드|긴급관세/.test(r));
    const items = [...new Set(rows.map((r) => tradeItem((/^(.+?)의\s*(?:덤핑|세이프가드|긴급관세|산업피해)/.exec(r) ?? [])[1] ?? '')).filter(Boolean))];
    const word = rows.some((r) => /덤핑/.test(r)) ? '반덤핑' : rows.length ? '세이프가드' : null;
    return word && items.length ? hint(items[0], [word, '무역위원회'], [], [], items) : undefined;
  }
  // 품목 이름은 두 낱말·14자까지(11-11: '아크릴산 2-에틸헥실'이 띄어쓰기 하나 때문에 대조에서 빠졌다). 긴 정식 품목명은 그대로 뺀다.
  if (e?.ktcKind === 'news' || !p || /[,·]/.test(p) || p.split(/\s+/).length > 2 || p.length > 14) return undefined;
  const t = `${e?.label ?? ''} ${e?.text ?? ''}`;
  const word = /세이프가드|긴급관세/.test(t) ? '세이프가드' : /덤핑/.test(t) || ktcType(e) === '덤핑' ? '반덤핑' : null;
  return word ? hint(p, [word, '무역위원회']) : undefined;
}

// 산업부 무역구제 보도자료(11-29): 「무역위, 중국산 폴리염화비닐 서스펜션 수지, 석도강판 덤핑조사 예비판정」이 단독 데스크 후보에
// '검색 낱말을 정할 수 없어 자동 대조 안 함'으로 떴다 — 엠바고 보도자료라 다음 날 기사가 나온다. 품목마다 첫 낱말을 이름으로 찾는다
const ORIGINS = '중국|일본|미국|베트남|인도|대만|러시아|인도네시아|태국|말레이시아|유럽|EU|튀르키예|터키|브라질|멕시코|캐나다|호주|영국|독일|이탈리아|스페인|프랑스|싱가포르|필리핀|우크라이나|카자흐스탄|남아공|사우디';
const ORIGIN_RE = new RegExp(`(?:(?:${ORIGINS})[ㆍ·])*(?:${ORIGINS})산\\s*`, 'g');
// 품목 한 줄 → 기사가 쓸 첫 낱말('중국산 폴리염화비닐 서스펜션 수지' → '폴리염화비닐'), 쓸 수 없으면 ''
const tradeItem = (p) => { const w = String(p ?? '').replace(ORIGIN_RE, ' ').trim().split(/\s+/)[0] ?? ''; return w.length >= 2 && !/^(?:등|외)$/.test(w) ? w : ''; };
// 무역협회 대한 수입규제DB(11-30): 출입처 업체 이름이 없는 새 사건(출입 업종 품목 B)은 '검색 낱말을 정할 수 없어 대조 안 함'이었다
// (EU 세이프가드 「망간 및 실리콘 합금 원소」 재심 개시). 품목 첫 낱말 + 조치 이름·규제국으로 찾는다 — 기사 제목에 규제국이 있어야 한다
const VAGUE_ITEM = /^(?:기타|특정|일부|모든|각종|일반)$/;
// 무역협회 DB 항목의 대조 시작일(11-30): 항목 날짜는 DB가 갱신을 올린 날(감지 시각)이라 실제 단계보다 늦다 — EU 망간·실리콘 합금 세이프가드는
// 재검토 개시가 11-13인데 감지는 11-27이라 '11-24 이후'만 찾았다. 단계 날짜(id 끝 |YYYY-MM-DD, 없으면 '조사개시' 날짜)부터 찾는다
// 회의록 문장의 회의 날짜 — 지방의회 '(20261123) 회의록', 국회 '(2026-11-20) · '
// 지방의회 이름 → 기사가 쓰는 지명(11-30): 필수 낱말이 '경상북도 포항시'·'강원특별자치도' 그대로라 '포항시의회'·'강원도' 기사와 안 맞았다.
// 가장 작은 단위(시·군·구)를 줄여 쓰고, 도·광역시는 기사 줄임(충남·경북·강원·울산)으로. 필수 낱말은 글자 포함으로 맞춘다
const PROVINCE_SHORT = { 충청남도: '충남', 충청북도: '충북', 전라남도: '전남', 전라북도: '전북', 전북특별자치도: '전북', 경상남도: '경남', 경상북도: '경북',
  강원도: '강원', 강원특별자치도: '강원', 제주특별자치도: '제주', 경기도: '경기', 세종특별자치시: '세종' };
export function councilPlace(name) {
  const parts = String(name ?? '').replace(/의회$/, '').trim().split(/\s+/).filter(Boolean);
  let last = parts[parts.length - 1] ?? '';
  if (!last) return '';
  if (/구$/.test(last) && parts.length > 1) last = parts[parts.length - 2];   // 울산광역시 북구 → 울산('북구'는 여러 도시에 있다)
  if (PROVINCE_SHORT[last]) return PROVINCE_SHORT[last];
  const m = /^(.+?)(?:광역시|특별시|통합특별시|특별자치시)$/.exec(last);
  if (m) return m[1];
  const g = /^(.{2,})(?:시|군)$/.exec(last);   // 포항시 → 포항, 울주군 → 울주(한 글자 이름은 그대로)
  return g ? g[1] : last;
}
// 국회 회의록 대목 → 보도 대조 낱말. 11-30: 국회 조세소위 S-OIL 대목('석화계 구조조정 중인데 … 울주군이 산업위기 특별대응지역이 아닙니다')이
// '구조조정'으로 '중단'이 돼 "S-OIL 중단"으로 찾았다 — 산업위기 지역·구조조정은 그 낱말로
export function assemblyWord(t) {
  const s = String(t ?? '');
  return /과징금|고발|수사|압수수색|담합|불법|위반/.test(s) ? '위반' : /사고|사망|산재|중대재해|화재|폭발/.test(s) ? '사고'
    : /폐쇄|철수|매각|감산|가동\s?중단|생산\s?중단|희망퇴직/.test(s) ? '중단' : /산업위기|위기\s?지역|특별대응지역|선제대응지역/.test(s) ? '산업위기'
      : /구조조정/.test(s) ? '구조조정' : /리콜|결함/.test(s) ? '결함' : /증설|신설|이전/.test(s) ? '증설' : '국회';
}
export function minutesDay(text) {
  const t = String(text ?? '');
  const m = /\((\d{4})(\d{2})(\d{2})\) 회의록/.exec(t) ?? /\((\d{4})-(\d{2})-(\d{2})\) · /.exec(t);
  return m ? `${m[1]}-${m[2]}-${m[3]}` : null;
}
export function kitaDay(e) {
  return (/\|(\d{4}-\d{2}-\d{2})$/.exec(String(e?.id ?? '')) ?? /조사개시\s+(\d{4}-\d{2}-\d{2})/.exec(String(e?.text ?? '')) ?? [])[1] ?? null;
}
// 공정위 심의안건 사건명 → 기사 제목 낱말(12-01). '공정위'만으로 대조하면 같은 회사의 다른 공정위 기사(다른 사건)로 '관련 보도 있음'이 되어
// 단독 데스크에서 걸러진다 — 사건 종류 낱말을 필수로 넣는다
export function agendaWord(name) {
  const t = String(name ?? '').replace(/\s+/g, '');
  return /공동행위|담합/.test(t) ? '담합' : /하도급/.test(t) ? '하도급' : /기업결합/.test(t) ? '기업결합' : /조사방해|조사를?거부/.test(t) ? '조사방해'
    : /표시광고|광고/.test(t) ? '광고' : /가맹/.test(t) ? '가맹' : /대리점/.test(t) ? '대리점' : /부당지원|부당내부거래|일감/.test(t) ? '부당지원'
      : /시장지배|지위남용|거래상지위|불공정거래/.test(t) ? '갑질' : /동의의결/.test(t) ? '동의의결' : '제재';
}
export function kitaHint(e) {
  const m = /^(\S+)\s+(\S+)\s+·\s+(.+?)\s+—\s+조사개시/.exec(String(e?.text ?? ''));
  if (!m) return undefined;
  const country = String(e?.country ?? m[1]).trim();
  const word = /세이프가드/.test(m[2]) ? '세이프가드' : /상계/.test(m[2]) ? '상계관세' : /덤핑/.test(m[2]) ? '반덤핑' : null;
  const item = tradeItem(m[3].replace(/\(.*$/, ''));
  // 한국어 이름이 없는 영문 품목(Alloy Steel)은 빼되, 화학 품목 약칭(PET·PVC·ABS·BPA — 11-30 EU 세이프가드 「PET 및 원재료」가 '대조 안 함')은
  // 기사도 그 약칭으로 쓴다 — 대문자 2~6자만(낱말 경계로 맞추니 'PET병'은 안 맞는다)
  if (!word || !country || !item || VAGUE_ITEM.test(item) || !(/[가-힣]/.test(item) || /^[A-Z][A-Z0-9]{1,5}$/.test(item))) return undefined;
  return withSince(hint(item, [word, country], [country]), kitaDay(e));
}
// 관세 규칙 입법예고의 출입 업종 품목 낱말(철강·비철·화학·전력기기·자동차 부품) — INIT_PRODUCT_KO보다 넓게
const KO_TARIFF_BEAT = new RegExp(`${INIT_PRODUCT_KO.source}|봉강|철근|강판|강재|빌릿|슬래브|합금철|아연|알루미늄|구리|니켈|흑연전극|폴리|에틸렌|프로필렌|`
  + '부타디엔|페놀|아세톤|벤젠|톨루엔|자일렌|스티렌|아크릴|에폭시|수지|고무|글리콜|메틸|이소시아네이트|나프타|가성소다|태양광|실리콘|변압기|전선|차단기|'
  + '배터리|양극재|음극재|전해액|자동차|부품');
// 관세 부과 규칙(11-30): 법제처 확정 발령 「중국산 에이치(H) 형강에 대한 덤핑방지관세의 부과에 관한 규칙」(재정경제부령 제정)이 B인데
// 자동 대조가 없었다 — 기사는 'H형강 반덤핑 관세 5년'으로 난다. '…에 대한 덤핑방지관세·상계관세·긴급관세' 규칙만, 품목 첫 낱말로
// 긴 정식 품목명 → 기사·보도자료가 쓰는 이름들(12-07). 「중국산 아연 및 아연합금 표면처리 냉간압연 제품」은 무역위 보도자료가 '아연도금냉연'으로
// 줄여 썼다(10-23 최종판정) — 첫 낱말 '아연'은 고려아연 기사에도 걸린다. 첫 이름이 검색 주어, 기사엔 그중 하나만 있으면 된다
// 「인쇄제판용 평면 모양 사진플레이트」(12-11 입법예고)의 첫 낱말 '인쇄제판용'보다 '사진플레이트'가 기사에서 갈라 찾기 쉽다 — 둘 다 받는다
const TRADE_ALIAS = [[/아연.{0,12}표면\s*처리.{0,6}냉간\s*압연|아연\s*도금\s*냉연/, ['아연도금냉연', '아연도금 냉연', '아연 표면처리', '아연도금강판']],
  [/사진\s*플레이트/, ['사진플레이트', '사진 플레이트', '인쇄제판용']]];
export function tariffRuleHint(title) {
  // 12-01: '중국산 봉강에 대한 잠정덤핑방지관세 부과'(재경부 고시)가 '잠정' 앞말 때문에 안 맞아 대조 안 함 — 11-30 기사(snmnews)가 있었다
  // 12-07: 관보 입법예고 제목은 '재정경제부공고제2026-290호(「…에 대한 덤핑방지관세 부과에 관한 규칙」 제정안 입법예고)' — 낫표 안을 본다
  // 12-12: 낫표 없는 입법예고 제목 '재정경제부공고제2026-293호(중국산 인쇄제판용 평면 모양 사진플레이트에 대한 덤핑방지관세 부과에 관한 규칙
  // 입법예고)'는 공고 번호까지 품목으로 읽혀 검색 주어가 '재정경제부공고제2026-293호('가 됐다 — 앞의 '…공고제N호(' 를 떼고 본다
  const quoted = (/「([^」]+)」/.exec(String(title ?? '')) ?? [])[1];
  const bare = String(title ?? '').replace(/^\S*?공고\s*제?\s*[\d-]+\s*호\s*\(/, '');
  const m = /^(.+?)에\s*대한\s*(잠정\s*)?(덤핑방지관세|상계관세|긴급관세)/.exec(String(quoted ?? bare));
  if (!m) return undefined;
  const word = m[3] === '덤핑방지관세' ? '반덤핑' : m[3] === '상계관세' ? '상계관세' : '세이프가드';
  // 12-07: 확정 관세 규칙(앞말 '잠정' 없음)인데 기사 제목이 '잠정 관세 연장'이면 같은 품목의 다른 단계 — 12-04 「재경부, 중국산 아연도금강판
  // 잠정덤핑관세 부과 3개월 연장」이 12-07 확정 관세 규칙 제정안 입법예고를 '관련 보도 있음'으로 만들었다. 제목에 확정·5년·최종이 함께 있으면 같은 건일 수 있다
  const stage = (h) => (h && !m[2] ? { ...h, unlike: { 잠정: ['확정', '5년', '최종', '본관세'] } } : h);
  const alias = TRADE_ALIAS.find(([rx]) => rx.test(m[1]));
  if (alias) return stage(hint(alias[1][0], [word, '관세'], [], [], alias[1]));
  const item = tradeItem(m[1].replace(/[가-힣]+\(([A-Za-z0-9]+)\)\s*/g, '$1'));   // '에이치(H) 형강' → 'H형강'
  return item && !VAGUE_ITEM.test(item) ? stage(hint(item, [word, '관세'])) : undefined;
}
export function motirTradeHint(title) {
  const t = String(title ?? '');
  if (!/무역위/.test(t)) return undefined;
  const word = /세이프가드|긴급관세/.test(t) ? '세이프가드' : /덤핑/.test(t) ? '반덤핑' : /상계/.test(t) ? '상계관세' : null;
  if (!word) return undefined;
  const body = t.replace(/^.*?무역위(?:원회)?\s*[,·]?\s*/, '').split(/\s*(?:반?덤핑|세이프가드|긴급관세|상계관세|산업피해)/)[0]
    .replace(ORIGIN_RE, ' ');   // '일본·중국산 ' 같은 원산지 앞말
  const items = body.split(/\s*[,·]\s*|\s+및\s+/).map(tradeItem).filter(Boolean);
  return items.length ? hint(items[0], [word, '무역위원회'], [], [], [...new Set(items)]) : undefined;
}
// either: 같은 품목의 다른 이름(11-19 '열연'·'후판') — 보도 대조가 이름마다 따로 찾는다(scoop_screen.queries). 기사 제목에는 must 중 하나만 있으면 된다
// 번역 제목에 '국내'가 있는데 원제에 한국·국내를 뜻하는 말이 없으면 true(12-01)
export function domesticSlip(ko, en) {
  return /국내/.test(String(ko ?? '')) && !/\b(?:korea|korean|seoul|domestic|home market|local market)\b/i.test(String(en ?? ''));
}
// 월간 통계 글 머리 '에틸렌 재고량(광공업동향) 2026-10 …' → { item: '에틸렌', measure: '재고' }. 못 읽으면 null(12-01)
export function statQty(text) {
  const m = /^([가-힣A-Za-z0-9·]{2,20}?)\s?(재고|생산|수출|출하|내수|수입|판매)량/.exec(String(text ?? '').trim());
  return m ? { item: m[1], measure: m[2] } : null;
}
export function hint(who, terms, places = [], must = [], names = [], either = [], aka = []) {
  const subject = String(who ?? '').split('·')[0].replace(/\(.*?\)/g, '').trim();
  const t = [...new Set(terms.filter(Boolean).map(String))];
  if (!subject || !t.length) return undefined;
  const p = [...new Set(places.filter(Boolean).map(String))].filter((w) => t.includes(w));
  const m = [...new Set(must.filter(Boolean).map(String))];
  const n = [...new Set(names.filter(Boolean).map(String))];
  const e = [...new Set(either.filter(Boolean).map(String))];
  const k = [...new Set(aka.filter(Boolean).map(String))].filter((x) => x !== subject);
  // 필수 낱말(must)도 다른 표기로 맞춘다(11-27: 일본 공고의 '한국' ↔ 기사 제목 '韓')
  return { who: subject, terms: t, alts: Object.fromEntries([...new Set([...t, ...m])].filter((w) => ALT[w]).map((w) => [w, ALT[w]])),
    ...(p.length ? { places: p } : {}), ...(m.length ? { must: m } : {}), ...(n.length ? { names: n } : {}), ...(e.length > 1 ? { either: e } : {}), ...(k.length ? { aka: k } : {}) };
}
// 법 이름 → 기사 제목이 쓰는 줄임말. 정식 이름으로만 찾으면 '산업기술보호법 개정안' 기사를 못 찾는다(10-31 운영: '산업기술의 유출방지 및
// 보호에 관한 법률 개정안 백혜련'으로 찾아 미보도 후보). 질의는 첫 줄임말, 기사 대조는 줄임말·정식 이름 어느 것이든.
const LAW_SHORT = {
  '산업기술의 유출방지 및 보호에 관한 법률': ['산업기술보호법'],
  '국가첨단전략산업 경쟁력 강화 및 보호에 관한 특별조치법': ['국가첨단전략산업법', '첨단전략산업법'],
  '분산에너지 활성화 특별법': ['분산에너지법', '분산에너지 특별법', '분산에너지특별법'],
  '노동조합 및 노동관계조정법': ['노조법', '노란봉투법'],
  '석유 및 석유대체연료 사업법': ['석유사업법'],
  '신에너지 및 재생에너지 개발ㆍ이용ㆍ보급 촉진법': ['신재생에너지법', '재생에너지법'],
  '국가기간 전력망 확충 특별법': ['전력망특별법', '전력망법', '전력망 특별법'],
  '중대재해 처벌 등에 관한 법률': ['중대재해처벌법', '중대재해법'],
  '기후위기 대응을 위한 탄소중립ㆍ녹색성장 기본법': ['탄소중립기본법', '탄소중립법'],
  '온실가스 배출권의 할당 및 거래에 관한 법률': ['배출권거래법'],
  '화학물질의 등록 및 평가 등에 관한 법률': ['화평법'],
  화학물질관리법: ['화학물질관리법', '화관법'],
  '환경친화적 자동차의 개발 및 보급 촉진에 관한 법률': ['친환경차법'],
  '수소경제 육성 및 수소 안전관리에 관한 법률': ['수소법', '수소경제법'],
  '자율주행자동차 상용화 촉진 및 지원에 관한 법률': ['자율주행차법', '자율주행법'],
  '불공정무역행위 조사 및 산업피해구제에 관한 법률': ['불공정무역행위법', '산업피해구제법'],
  '해상풍력 보급 촉진 및 산업 육성에 관한 특별법': ['해상풍력특별법', '해상풍력법'],
  '고준위 방사성폐기물 관리 특별법': ['고준위특별법', '고준위방폐물법', '고준위법'],
  '공급망 안정화 등 경제안보를 위한 기본법': ['공급망기본법', '공급망법'],
  '외국인투자 촉진법': ['외국인투자촉진법', '외투법'],
  '철강산업 경쟁력 강화 및 탄소중립 전환을 위한 특별법': ['K-스틸법', 'K스틸법', '철강특별법', '철강산업 특별법'],
};
const lawKey = (law) => String(law ?? '').replace(/\s+/g, '').replace(/[·・]/g, 'ㆍ');
const LAW_SHORT_BY_KEY = Object.fromEntries(Object.entries(LAW_SHORT).map(([k, v]) => [lawKey(k), v]));
export function billHint(g) {
  const short = LAW_SHORT_BY_KEY[lawKey(g.law)] ?? [];
  // 줄임말이 있으면 그것을 주어로(법 이름의 '·'에서 잘리지 않게), 기사 대조는 줄임말·정식 이름 모두
  return hint(short[0] ?? g.law, ['개정안', (g.leads ?? [])[0]], [], g.leads ?? [], short.length ? [...short, g.law] : []);
}
// 굴뚝 측정 사업장 이름의 지명(㈜포스코 광양제철소 → 광양, 현대자동차㈜ 울산공장 → 울산, ㈜영풍석포제련소 → 석포)
// 출입처 공장이 있는 시·군·읍 이름을 먼저 찾는다 — '공장' 앞 두 글자만 보면 '울산고무공장'은 '고무', '여수고무제1공장'은 '무제'가 됐다(11-03).
const SITE_CITIES = ['울산', '온산', '울주', '여수', '광양', '포항', '당진', '순천', '아산', '인천', '부평', '서산', '대산', '창원', '부산', '군산', '진천',
  '화성', '광주', '금산', '대전', '평택', '구미', '청주', '오창', '천안', '익산', '전주', '완주', '김천', '경주', '삼척', '동해', '보령', '태안', '나주',
  '목포', '영암', '안산', '시흥', '김해', '양산', '함안', '거제', '사천', '진주', '칠곡', '영천', '봉화', '석포', '달성', '대구', '세종', '충주', '음성',
  '파주', '이천', '안성', '오산', '용인', '수원', '함평', '장성', '영광', '고흥', '해남', '하동', '포천', '김포', '고양', '의왕', '광명', '부천', '서천', '논산', '공주', '홍성', '예산'];
// 외신 한국어 제목의 국내 공장 지명(11-23): Tyrepress 「금호타이어, 함평공장 100억원 보조금 신청」이 "금호타이어 공장" 한 질의로만 대조됐다.
// 지명이 공장·제철소 등 바로 앞에 붙은 것만 쓴다(제목 속 다른 지명은 공장 위치가 아닐 수 있다 — '기아, 광주에 새 전기차 공장'은 그대로)
// 12-06 운영: Automotive World 「현대차, 울산 전기차 공장 준공」은 지명과 '공장' 사이에 '전기차'가 끼어 지명을 못 잡아 "현대차 공장"으로만
// 대조됐고, 11-24 「현대차, 美에 첫 상용 트레일러 생산기지」(미국 공장)로도 '관련 보도 있음'. 지명과 공장 사이 낱말 하나(전기차·EV·수소 등,
// 조사 없이 붙은 것)까지 허용한다 — '광주에 새 전기차 공장'처럼 조사가 붙은 지명은 여전히 안 잡는다.
const GB_KR_PLANT = new RegExp(`(${SITE_CITIES.join('|')})\\s*\\d*\\s*(?:[가-힣A-Za-z0-9]{1,6}\\s*)?(?:공장|제철소|제련소|사업장|산단|산업단지|생산기지)`);
export const gbDomesticPlace = (koTitle) => (GB_KR_PLANT.exec(String(koTitle ?? '')) ?? [])[1];
// 굴뚝 줄 ↔ 기자 기사(my-articles): 최근 21일 기자 기사 제목에 같은 출입처·같은 시·군과 설비 공사 낱말이 있으면 줄 끝에 적는다
const OWN_WORK = /합리화|정비|보수|개보수|개수|준공|설비\s*(?:교체|개선|공사)|증설|교체|가동\s*중단|휴지/;
export function stackOwnArticleNotes(tiers, mine, nowMs) {
  const label = WATCHES.find((w) => w.feed === 'kr-stacks')?.label;
  const arts = (mine && !mine.broken ? mine.articles ?? [] : [])
    .filter((a) => Date.parse(a.published) >= nowMs - 21 * 86400000 && OWN_WORK.test(String(a.title ?? '')) && (a.companies ?? []).length);
  if (!arts.length) return 0;
  let n = 0;
  for (const t of ['A', 'B', 'C']) for (const x of tiers[t] ?? []) {
    if (x.watch !== label || !x.company || x.ownArticle) continue;
    const city = siteCity(x.site ?? '') ?? siteCity(x.fact ?? '');
    const a = city && arts.find((y) => (y.companies ?? []).some((c) => beatName(c) === beatName(x.company)) && String(y.title).includes(city));
    if (!a) continue;
    x.ownArticle = true;
    x.fact = `${x.fact} · 기자 기사 ${String(a.published).slice(5, 10)} 「${String(a.title).slice(0, 60)}」 — 같은 공장 설비 공사 기사라 이 멈춤과 이어질 수 있음(회사 확인)`;
    n += 1;
  }
  return n;
}
export function siteCity(site) {
  const s = String(site ?? '').replace(/㈜|\(주\)|주식회사/g, ' ');
  const hits = SITE_CITIES.map((c) => [s.indexOf(c), c]).filter(([i]) => i >= 0).sort((a, b) => a[0] - b[0] || b[1].length - a[1].length);
  if (hits.length) return hits[0][1];
  return (/([가-힣]{2})\s*\d*\s*(?:제철소|제련소|공장|사업장|사업소)/.exec(s) ?? [])[1];
}
// 지자체 고시·공고 제목의 사업 낱말 → 기사가 쓸 낱말(안전점검·건설공사 공고의 기사는 '증설·신설·착공'으로 난다)
export function localWord(title) {
  const t = String(title ?? '');
  // 산소공장(공기분리장치 ASU): 기사는 '산소공장 증설'로 쓴다(10-20 전자신문 「고려아연, 산소공장 증설 발주 87% 완료」)
  if (/(?<![A-Za-z])ASU\b|산소\s*(?:공장|플랜트)|공기\s*분리/.test(t)) return '산소공장';
  if (/환경영향평가/.test(t)) return '환경영향평가';
  if (/산업단지/.test(t)) return '산업단지';
  if (/매립/.test(t)) return '매립';
  if (/이전/.test(t)) return '이전';
  // 11-27: 「안전점검 수행기관 지정 공고[온산 고려아연(Ga 회수설비 De-As공정 Thickener Area 토건공사]」를 '고려아연 울주 신설'로만 찾아
  // 미보도 후보였다 — 기사는 '고려아연 갈륨'으로 난다. 공고 제목의 광물·소재 낱말(원소 기호 포함)을 쓴다.
  return localMaterial(t) ?? '신설';
}
// 원소 기호는 앞뒤에 다른 영문자가 없을 때만(Ga'·Ga 회수 O, Gas·Galaxy X). In·Co는 영어 낱말(In-line·Co.,Ltd)과 겹쳐 한글 이름만
const LOCAL_MATERIALS = [[/(?<![A-Za-z])Ga(?![A-Za-z])|갈륨/, '갈륨'], [/(?<![A-Za-z])Ge(?![A-Za-z])|게르마늄/, '게르마늄'],
  [/인듐/, '인듐'], [/(?<![A-Za-z])Sb(?![A-Za-z])|안티모니|안티몬/, '안티모니'], [/(?<![A-Za-z])Bi(?![A-Za-z])|비스무트/, '비스무트'],
  [/(?<![A-Za-z])Li(?![A-Za-z])|리튬/, '리튬'], [/(?<![A-Za-z])Ni(?![A-Za-z])|니켈/, '니켈'], [/코발트/, '코발트'], [/전구체/, '전구체'],
  [/동박/, '동박'], [/수소/, '수소']];
export function localMaterial(title) {
  const t = String(title ?? '');
  return (LOCAL_MATERIALS.find(([rx]) => rx.test(t)) ?? [])[1];
}
// 지자체 공고 보도 대조 낱말: 시·군 + 사업 낱말 + 공장. 광물·소재 낱말이면 맨 앞에 둔다 — 질의가 '고려아연 갈륨'이 되게
// (시·군을 앞에 두면 '고려아연 울주'·'고려아연 울주 갈륨'으로만 찾는다). 시·군은 그대로 검색을 좁히는 지명.
export function localHint(company, city, title) {
  const place = String(city ?? '').replace(/(시|군|구)$/, '');
  const word = localWord(title);
  return hint(company, localMaterial(title) === word ? [word, place, '공장'] : [place, word, '공장'], [place]);
}
// 한전 입찰: 기사는 '한전, 765kV 변압기 발주'처럼 한전과 품목으로 난다. 예전엔 발주처 이름(한국전력공사)을 회사로, '한전'을 낱말로 넣어
// "한국전력공사 한전"으로 찾았다(10-31 운영: 765kV 전력용변압기 신안성S/S 입찰).
export function kepcoHint(name) {
  const t = String(name ?? '');
  const volt = (/(\d{2,3})\s*k[vV]/.exec(t) ?? [])[1];
  const product = (/(변압기|차단기|개폐기|GIS|가스절연|리액터|전선|케이블|철탑|애자|변성기|계량기|조상설비|STATCOM|ESS)/.exec(t) ?? [])[1];
  return hint('한전', [volt ? `${volt}kV` : null, product, '발주'], volt ? [`${volt}kV`] : []);
}
// 굴뚝 측정: 사업장 지명을 검색에 넣고, 그 지명이 없는 기사는 같은 사건으로 치지 않는다(10-31: 포스코 광양 배출구 멈춤 ↔ 포항제철소 기사)
// 12-19: 사업장 이름에 지명이 없으면(동국제강㈜·현대제철㈜) 수집기가 줄 앞에 붙인 지역(「동국제강㈜(인천광역시): …」, #2180)에서 시를 찾는다 —
// 지명이 없으면 검색·판정에 지명 조건이 빠져, 12-18 동국제강㈜(인천) 멈춤 줄에 12-11 「동국제강, 포항공장 화재에 가동 중단」이 붙었다
export function stackArea(e) {
  const site = String(e?.site ?? '');
  const text = String(e?.text ?? '');
  return site && text.startsWith(`${site}(`) ? (/^\(([^()]+)\)/.exec(text.slice(site.length)) ?? [])[1] : undefined;
}
export function stackHint(e) {
  const city = siteCity(e.site ?? e.text) ?? siteCity(stackArea(e));
  // 사흘 넘게 멈춘 배출구는 개수(고로·설비 보수) 기사와도 맞춰 본다(11-02 경향 [단독] '포스코 광양 2고로 전면 개수')
  const all = /배출허용기준/.test(e.kind) ? ['배출허용기준', '초과'] : /재가동/.test(e.kind) ? ['재가동'] : /새/.test(e.kind) ? ['신설', '가동']
    : /해제/.test(e.kind) ? ['재가동', '정비'] : /오래 빠짐/.test(e.kind) ? ['폐쇄', '가동 중단'] : /오래 멈춤|보수·가동중지/.test(e.kind) ? ['가동 중단', '개수', '정비'] : ['가동 중단', '정비'];
  // 12-22: 시를 모르면(두산에너빌리티㈜(경상남도)) 지명 조건이 빠져 '정비' 하나로 아무 기사나 붙었다 — 12-22 18:50 가동 중단 줄에
  // 12-10 「두산에너빌리티, 국내 계약 확보 美 정비역량 전면」이 '관련 보도 있음'으로 붙음. 지명이 없으면 '정비'·'개수'(뜻이 넓은 말)는 뺀다
  const words = city ? all : all.filter((w) => !['정비', '개수'].includes(w));
  const h = hint(e.company, [city, ...words], [city], [city]);
  // 12-19: 사업장 가동 중단 신호는 감지 날짜 사흘 전부터만 기사를 찾아, 그보다 먼저 멈춘 배출구의 멈춤 기사를 못 봤다(12-19 00:21 OCI 군산공장:
  // 3번 12-15 11:00부터·17번 11-15 11:00부터 멈춤인데 대조는 12-16부터 → 미보도 후보). 새로 멈춘 배출구(앞서 알린 멈춤은 빼고)의
  // 가장 이른 멈춤 시작부터 찾는다 — 너무 옛 기사가 붙지 않게 감지 30일 전까지만
  return /가동 중단 신호|배출구 멈춤 신호/.test(e.kind ?? '') ? withSince(h, stackStopSince(e)) : h;
}
const STACK_STOP_AT = /(\S+?)번\(평소 [^()]*?멈춤 (\d\d)-(\d\d) \d\d:\d\d부터/g;
export function stackStopSince(e) {
  const t = Date.parse(e?.detectedAt ?? '');
  if (!Number.isFinite(t)) return null;
  const text = String(e.text ?? '');
  const told = new Set([...(/앞서 알린 멈춤 다시 적힘: ([^—]*?)(?: · 새로 멈춘 배출구|$)/.exec(text)?.[1] ?? '').matchAll(/([^\s·()]+)번/g)].map((m) => m[1]));
  const seen = kstDate(t);
  let first = null;
  for (const [, code, mm, dd] of text.matchAll(STACK_STOP_AT)) {
    if (told.has(code)) continue;
    const yr = Number(seen.slice(0, 4)) - (`${mm}-${dd}` > seen.slice(5) ? 1 : 0);
    const day = `${yr}-${mm}-${dd}`;
    if (!first || day < first) first = day;
  }
  const floor = kstDate(t - 30 * 86400000);
  return first && first < kstDate(t) ? (first < floor ? floor : first) : null;
}
// 국민연금 가입자 변화의 방향 → 기사 낱말(늘면 채용·증원, 줄면 인력 감축). 사업장 주소의 시·군을 넣고, 그 지명이 없는 기사는
// 같은 사건으로 치지 않는다(10-31 운영: 포스코 포항 가입자 +866명 ↔ '현대제철·포스코 美 제철소 1000명 채용' 기사로 '관련 보도 있음')
// 미국 리콜 보도 대조: 브랜드만으로 찾으면 같은 브랜드의 다른 리콜 기사가 근거로 붙는다(10-31 운영: 현대차 26V692000 아반떼·투싼
// 하이브리드 스트럿 체결 24대 ↔ 「현대차 '측면 에어백 센서' 리콜 남아공 확산…투싼 253대」). 차종(국문 이름·영문)과 대상 대수가
// 기사 제목·요약에 하나는 있어야 같은 리콜로 센다. 부품사 이름이 영문뿐이면(원보고서 공급사 칸: SAMJIN NUT·NIDEC MOBILITY KOREA)
// 그 이름으로는 국내 기사를 못 찾으니 브랜드로 찾는다(한글 이름 부품사 — SK온 등 — 은 그대로 부품사로).
const US_MODEL_KO = {
  elantra: ['아반떼', '엘란트라'], sonata: ['쏘나타'], tucson: ['투싼'], 'santa fe': ['싼타페'], 'santa cruz': ['싼타크루즈'],
  palisade: ['팰리세이드'], kona: ['코나'], venue: ['베뉴'], ioniq: ['아이오닉'], nexo: ['넥쏘'], sorento: ['쏘렌토'], sportage: ['스포티지'],
  telluride: ['텔루라이드'], carnival: ['카니발'], forte: ['포르테', 'K3'], soul: ['쏘울'], niro: ['니로'], seltos: ['셀토스'],
  trax: ['트랙스'], trailblazer: ['트레일블레이저'], envista: ['엔비스타'], encore: ['앙코르'],
  // 11-22: 혼다·폭스바겐 — 국내 기사는 한글 차명(어코드·티구안)을 쓴다(26V765000 혼다 ACCORD·CIVIC·CR-V 81만 대가 "혼다 ACCORD"로 대조됨)
  accord: ['어코드'], civic: ['시빅'], 'cr-v': ['CR-V'], 'hr-v': ['HR-V'], pilot: ['파일럿'], odyssey: ['오딧세이', '오디세이'],
  tiguan: ['티구안'], atlas: ['아틀라스'], jetta: ['제타'], passat: ['파사트'], golf: ['골프'], arteon: ['아테온'], touareg: ['투아렉'],
  // 12-22: 미니 — 국내 기사는 '미니 쿠퍼·컨트리맨·클럽맨'으로 쓴다(26V821000 CLUBMAN·COOPER·COUNTRYMAN 10만 대가 "미니 CLUBMAN 리콜"로 대조됨).
  // 나열 순서가 앞 낱말(대조 질의)을 정하므로 가장 흔한 쿠퍼를 먼저 둔다
  cooper: ['쿠퍼'], countryman: ['컨트리맨'], clubman: ['클럽맨'],
  // 12-22: 단종·수출명 현대차·기아 — 미국 리콜은 옛 연식이 많고 국내 기사는 국내명을 앞세운다(아제라→그랜저, 옵티마→K5, 카덴자→K7, 세도나→카니발)
  veloster: ['벨로스터'], accent: ['엑센트'], azera: ['그랜저', '아제라'],
  optima: ['K5', '옵티마'], cadenza: ['K7', '카덴자'], sedona: ['카니발', '세도나'], stinger: ['스팅어'],
};
const BRAND_WORDS = /^(HYUNDAI|KIA|GENESIS|AUDI|VOLKSWAGEN|VW|BMW|MINI|MERCEDES-BENZ|MERCEDES|HONDA|ACURA|CHEVROLET|BUICK|GMC)$/;
export function usRecallModels(models) {
  const s = ` ${String(models ?? '').toLowerCase()} `;
  const out = [];
  for (const [k, v] of Object.entries(US_MODEL_KO)) if (new RegExp(`[^a-z0-9]${k}[^a-z0-9]`).test(s)) out.push(...v);
  if (!out.length) {  // 수입차·영문 그대로 쓰는 차종(X3·Q4·GLC·CR-V·K5·EV6·G80): 브랜드 낱말·연식 뺀 첫 낱말
    const w = String(models ?? '').split(/[\s,·]+/).find((t) => /^[A-Z0-9][A-Z0-9.-]{1,9}$/i.test(t) && !BRAND_WORDS.test(t.toUpperCase()) && !/^\d{4}(~\d{4})?$/.test(t));
    if (w) out.push(w.toUpperCase());
  }
  return [...new Set(out)];
}
export function countForms(n) {
  if (!(n >= 1000)) return [];
  const man = Math.floor(n / 10000), rest = n % 10000;
  const out = [n.toLocaleString('en-US'), String(n)];
  if (man) {
    out.push(`${man}만${rest || ''}`, `${man}만${rest ? rest.toLocaleString('en-US') : ''}`, `${man}만 ${rest || ''}`.trim());
    if (rest && rest % 1000 === 0) out.push(`${man}만${rest / 1000}천`);
    // 10만 대가 넘으면 기사는 끝자리를 버리고 '81만 대'로 쓴다(11-22: 혼다 26V765000 810,592대) — 1만~9만은 '5만원'처럼 흔해 쓰지 않는다
    if (man >= 10) out.push(`${man}만`);
  }
  return [...new Set(out)];
}
// 12-23 운영: NHTSA 26V825000(GENESIS GV60 · HYUNDAI IONIQ 6 N·PALISADE)이 "제네시스 팰리세이드 리콜"로 대조됐다 — 첫 제조사(제네시스)와
// 전체 차종의 첫 차명(팰리세이드, 현대차)을 따로 골라 짝이 안 맞았다. 브랜드가 둘 이상이면 제조사별 차종 줄(modelsByMake, ' · ')에서 그 브랜드 차명을 고른다
const RECALL_BRAND_EN = { 현대차: 'HYUNDAI', 기아: 'KIA', 제네시스: 'GENESIS' };
function brandModels(models, name) {
  const en = RECALL_BRAND_EN[name];
  if (!en) return [];
  const segs = String(models ?? '').split(/\s+·\s+/).filter((g) => g.trim().toUpperCase().startsWith(`${en} `));
  return segs.length ? usRecallModels(segs.join(', ')) : [];
}
export function usRecallHint(x, why) {
  const supplier = why.find((w) => String(w.role).startsWith('부품'));
  const brands = why.filter((w) => String(w.role).startsWith('제조사'));
  let brand = brands[0];
  let models = usRecallModels(x.models);
  let extra = [];
  if (brands.length > 1 && x.modelsByMake) {
    const per = brands.map((b) => ({ b, m: brandModels(x.modelsByMake, b.name) }));
    // 12-23 23:01 운영: 26V825000(GENESIS GV60 · HYUNDAI IONIQ 6 N·PALISADE·PALISADE HYBRID, 14,801대)을 첫 브랜드로 골라 "제네시스 GV60 리콜"로만
    // 찾았다 — 국내 기사는 차종이 많은 쪽(현대차 팰리세이드)으로 쓴다. 차명이 가장 많은 브랜드를 고르고, 같으면 앞 브랜드(정렬은 안정)
    const pick = per.filter((p) => p.m.length).sort((a, b) => b.m.length - a.m.length)[0];
    if (pick) {
      brand = pick.b;
      extra = models;
      models = pick.m;
      for (const p of per) extra.push(...p.m);
    }
  }
  const ids = [...new Set([...models, ...extra]), ...countForms(Number(x.affected ?? 0))];
  if (supplier && /[가-힣]/.test(String(supplier.name)) && brand) return hint(supplier.name, ['리콜', brand.name], [], ids);
  const who = brand?.name ?? supplier?.name ?? why[0]?.name;
  return models.length ? hint(who, [models[0], '리콜'], [models[0]], ids) : hint(who, ['리콜', '미국'], [], ids);
}
// 정정사유를 큰 변경 옆에 붙인다 — 날짜가 크게 당겨진 이유가 '취득완료'인지 '계약 해지'인지 줄에서 바로 보이게
// (10-31 운영: 금호타이어 함평 부지 취득 정정 '취득예정일자 -36개월'은 사유가 '취득완료(취득가액 및 취득일자 확정)에 따른 정정')
// 한 줄 요약용: 낱말 중간에서 자르지 않고 ' · ' 구분에서 자른다(10-31 운영: '… · 취득물건구분 토지 및 건물 · 취 · id …')
// 12-24: 회의록 대목('… 고려아연 대목 「…위원 그러니까 … 」')은 이름이 대목 한가운데(앞 150자 뒤)라 한 줄로 자르면 이름이 빠졌다
// (겹친 신호 묶음: 울주군의회 고려아연 줄이 「…온산 쪽은 예전부터 그런 악취가 많았는데 …」에서 끝남) — name을 주면 대목을 이름 조금 앞에서 연다
export function clipAt(text, n, name) {
  let s = String(text ?? '');
  if (s.length <= n) return s;
  const open = s.indexOf('대목 「');
  const hit = name && open >= 0 ? s.indexOf(name, open) : -1;
  if (hit > 0 && hit + name.length > n - 10) {
    const lead = Math.max(0, Math.min(30, n - open - name.length - 12));   // 한 줄 안에 이름이 들게 — 짧은 줄은 이름 바로 앞에서
    const near = s.indexOf(' ', Math.max(open + 4, hit - lead));
    const from = near >= 0 && near < hit ? near : s.lastIndexOf(' ', hit - 1);
    if (from > open + 4 && from < hit) s = `${s.slice(0, open + 4)}…${s.slice(from + 1)}`;
  }
  if (s.length <= n) return s;
  const cut = s.slice(0, n);
  const at = cut.lastIndexOf(' · ');
  return `${(at > n * 0.5 ? cut.slice(0, at) : cut.replace(/\s+\S*$/, '')).trimEnd()} …`;
}

// 정정 내용 보도 대조(scoop_screen check_corrections): 원 공시 기사와 따로, 변경 낱말(연장·감액·해지 등)로 찾은 결과
export function correctionNote(cc) {
  const base = "원 공시 보도 대조 '관련 보도 있음'은 원 계약 기사일 수 있음";
  if (!cc || !cc.verdict) return `${base}(정정 내용 보도 여부는 따로 확인)`;
  const q = (cc.queries ?? []).map((x) => `"${x}"`).join(', ');
  const top = (cc.evidence ?? []).find((e) => !e.before && /동일 사건 미확정/.test(e.why ?? ''));
  if (cc.verdict === '관련 보도 있음' && top) return `정정 내용 보도 대조: 관련 보도 있음 — ${top.date ?? ''} 「${String(top.title ?? '').slice(0, 60)}」(같은 내용인지 열어 볼 것)`;
  if (cc.verdict === '미보도 후보') return `정정 내용 보도 대조: 미보도 후보 — ${q}로 ${cc.since} 이후 '${cc.word}' 기사 못 찾음(검색 범위 결과, 단독 판정 아님) · ${base}`;
  return `정정 내용 보도 대조: ${cc.verdict}(채널 실패 등) · ${base}`;
}
const fixReason = (r) => (r ? ` · 사유 '${String(r).length > 40 ? `${String(r).slice(0, 39)}…` : r}'` : '');
// 국민연금 공사 현장 줄(「현장 이름」 · 주소)에서 어느 현장인지 말해 주는 낱말 — 주소의 시·군, 현장 이름의 지명·공장 이름·연구소 앞 지명
export function siteMust(text) {
  const t = String(text ?? '');
  const out = [cityOf(t)];
  for (const [, name] of t.matchAll(/「([^」]+)」/g)) {
    out.push(siteCity(name));
    for (const p of plantTokens(name)) out.push(p.replace(/(?:공장|제철소|제련소|단지)$/, ''));
    for (const m of name.matchAll(/([가-힣]{2})\s*(?:기술)?연구소/g)) out.push(m[1]);
    // 12-24: 「고려아연 8공장 압연 양극판 Comp Room 토건공사 외」처럼 공장 이름이 번호뿐이면 plantTokens(한글 이름만)에서 낱말이 안 나온다
    // — 질의 "고려아연 착공"이 12-07 「고려아연 美제련소, 내년 착공 준비」를 맞춰 '관련 보도 있음'. 번호 공장은 '8공장' 통째로
    for (const m of name.matchAll(/(?:^|[^가-힣0-9])(\d{1,2})\s*공장/g)) out.push(`${m[1]}공장`);
  }
  return [...new Set(out.filter((w) => w && w.length >= 2))];
}
export { OLD_EMPTY_SITE };

export function workforceHint(e) {
  // 12-23 운영: 국민연금 공사 현장(남양연구소 인증시험동·카파엔진공장 개축)이 「현대차 새만금 투자 본격화… AI 데이터센터 10조 투자」로
  // '관련 보도 있음' — 낱말 '공사'·'착공'이 따로 두 낱말로 세져, 제목에 회사만 있고 본문에 두 낱말이 있는 아무 건설 기사나 맞았다.
  // 공사 낱말은 한 묶음(착공)으로 — 제목에 공사 낱말이 있어야 관련 보도. 맨 '공사'는 공사비·한국전력공사에도 걸려 묶음에서 뺀다
  // 12-23 22:00 대조(#2472 뒤): 질의 "현대차 착공"이 「현대차 새만금 10조 투자 본격화… AI데이터센터 내년 3월 착공」을 맞췄다 — 회사·착공이
  // 제목에 있어도 다른 현장이다. 현장 이름의 시·군·사업장(화성·남양·울산·카파엔진)을 필수 낱말로: 기사에 없으면 약한 근거
  // 12-24: 공장 앞 두 글자(siteCity)가 회사 이름 끝일 수 있다 — 「고려아연 8공장 …」에서 '아연'이 필수 낱말이 돼 회사 이름만 맞으면 통과했다
  if (/공사 현장/.test(e.kind)) return hint(e.company, ['착공'], [], siteMust(e.text).filter((w) => !String(e.company ?? '').includes(w)));
  if (/새 자사/.test(e.kind)) return hint(e.company, ['공장', '신설']);
  if (/탈퇴|빠짐/.test(e.kind)) return hint(e.company, ['공장', '폐쇄']);
  const m = /가입자 ([\d,]+)→([\d,]+)명/.exec(String(e.text ?? ''));
  const down = m ? Number(m[2].replace(/,/g, '')) < Number(m[1].replace(/,/g, '')) : /감소/.test(e.kind);
  const city = cityOf(e.text);
  return hint(e.company, [city, down ? '감원' : '채용'], [city], [city]);
}
// 12-23 운영: 포스코 포항 가입자 +750명(2026-11 자료, 12-23 감지)을 12-20부터 찾아 '미보도 후보' — 그 증가를 설명하는 12-18 「포스코, 직고용 발표
// 8개월 만에 3000여명 채용」은 '앞선 기사'로 빠졌다. 국민연금은 월 자료라 변화는 자료 달에 일어난 것이고 감지는 3주 뒤다 — 대조는 자료 달 1일부터
export function workforceCheck(e) {
  const h = workforceHint(e);
  const m = /^(\d{4})(\d{2})$/.exec(String(e?.month ?? ''));
  return m ? sinceMonth(h, `${m[1]}-${m[2]}`) : h;
}
// 11-22: 광역시 구 주소(울산광역시 북구·남구, 인천광역시 제물포구)와 전남광주통합특별시의 옛 광주 구(서구·광산구 등)는 시·군이 없어 지명이
// 비었다 — 현대모비스 울산 염포동·롯데케미칼 울산1공장 허가가 "현대모비스 공장"·"롯데케미칼 공장"으로 대조됐다. 그때는 광역시 이름을 쓴다.
// 서울특별시(본사 주소)는 쓰지 않는다 — 본사 인력 변화 기사에 '서울'이 없다(기아 서초구 본사 가입자)
const METRO = /(부산|대구|인천|광주|대전|울산)광역시/;
const cityOf = (text) => {
  const t = String(text ?? '');
  const m = /(?:특별시|광역시|특별자치시|특별자치도|도)\s+([가-힣]{1,4}?)[시군](?![가-힣])/.exec(t);
  if (m) return m[1];
  if (/전남광주통합특별시\s+(?:동구|서구|남구|북구|광산구)/.test(t)) return '광주';
  return (METRO.exec(t) ?? [])[1];
};
// 공장 주소의 읍 이름이 기사에서 공장 이름으로 쓰이는 곳 — 시·군 대신 그 이름으로 찾는다(11-27 운영: 롯데케미칼 '서산시 대산읍 독곶1로 82'
// 목록에서 빠짐을 '롯데케미칼 서산'으로 찾아 미보도 후보였다 — 기사는 「대산 떼어내도 적자」·「대산 합작사에 2.3조 자금보충」처럼 '대산')
const PLANT_TOWNS = ['대산', '온산', '오창'];
export const plantTown = (text) => PLANT_TOWNS.find((w) => new RegExp(`(?<![가-힣])${w}읍`).test(String(text ?? '')));
// 공장등록 목록에서 빠짐은 폐쇄만이 아니다(폐업·이전·이름 변경 — 물적분할·합작사 이관도) — 사업 재편 낱말도 같은 사건 낱말로 본다.
// 낱말이 넓어지는 만큼 기사에 공장 지명(대산·창원 등)이 있어야 같은 사업장으로 친다
const FACTORY_GONE_WORDS = [...ALT.폐쇄, '분할', '합병', '합작', '양도', '이관', '통합', '떼어'];
function itcHint(who, title, itc) {
  const word = itc.korea === '부정' ? (itc.phase === '일몰 재심' ? '철폐' : '종결') : itc.phase === '일몰 재심' ? '유지' : '판정';
  if (who) return hint(who, ['ITC', word]);
  const pk = productKo(title);
  return pk ? hint(pk.ko, ['ITC', word], [], ['한국'], [...new Set([pk.ko, ...(pk.words ?? [])])]) : undefined;
}
// 12-08: 상무부 일몰 재심 끝 공고(Continuation·Revocation of … Order) — 출입처 이름이 없으면 품목 한국어 이름을 주어로, 기사 제목의 '한국'을 필수로
function sunsetHint(who, title, revoke, duty) {
  const word = revoke ? '철폐' : '연장';
  if (who) return usOnly(hint(who, [duty, word]));
  const pk = productKo(title);
  return pk ? usOnly(hint(pk.ko, [duty, word], [], ['한국'], [...new Set([pk.ko, ...(pk.words ?? [])])])) : undefined;
}
function factoryHint(company, kind, text) {
  const city = plantTown(text) ?? cityOf(text);
  if (/빠짐/.test(kind)) {
    const h = hint(company, [city, '공장', '폐쇄'], [city], [city]);
    return h && { ...h, alts: { ...h.alts, 폐쇄: FACTORY_GONE_WORDS } };
  }
  if (/새 (공장|등록)/.test(kind)) return hint(company, [city, '공장', '신설'], [city]);
  const m = /고용 (\d+)→(\d+)/.exec(String(text ?? ''));
  if (m) return hint(company, [city, Number(m[2]) < Number(m[1]) ? '감원' : '채용'], [city], [city]);  // 사업장 지명 없는 기사는 다른 사업장일 수 있다
  return undefined;  // 업종·주생산품 문구 변경: 기사 낱말을 정할 수 없음
}
const CIT_PIPE = /\b(?:pipes?|tubes?|tubular|octg)\b/i;
// 국제무역법원 원고의 기사 속 이름 — 출입처 자회사·해외 법인이 원고면 기사는 그 이름으로 쓴다(12-07: 현대스틸파이프 ↔ 사건 출입처 현대제철)
const CIT_PLAINTIFF_KO = [[/Hyundai Steel Pipe/i, '현대스틸파이프'], [/SeAH Steel VINA/i, '세아스틸비나'], [/SeAH Steel USA/i, '세아스틸USA']];
export const citAka = (caseName) => CIT_PLAINTIFF_KO.filter(([rx]) => rx.test(caseName ?? '')).map(([, ko]) => ko);
// 항목마다 다른 낱말의 다른 표기(12-07 벤츠 'E클래스' ↔ 'E200')를 대조 낱말에 덧붙인다
function withAlts(h, extra) {
  return h && extra ? { ...h, alts: { ...(h.alts ?? {}), ...extra } } : h;
}
function caseHint(x) {
  const who = (x.beat ?? [])[0];
  if (x.courtId === 'cafc') return hint(who, ['항소', /Patent/i.test(`${x.appealFrom ?? ''} ${x.caseType ?? ''}`) ? '특허' : '소송']);
  // 12-06 21:00 보도 대조: 「Hyundai Steel Pipe Co., Ltd. v. United States」(CIT 접수)가 '소송' 낱말만으로 「현대제철·포스코 美제철소 항만시설…
  // 환경단체 추가소송」(루이지애나 부두 소송)과 '관련 보도 있음' — 국제무역법원 사건은 기사에 국제무역법원(무역법원·CIT)이 있어야 같은 건
  // 12-07 08:50 보도 대조: 「Hyundai Steel Pipe Co., Ltd. v. United States」(12-03 접수)가 「현대제철, 美 열연 덤핑마진 1.49→2.95%…」와
  // '관련 보도 있음' — 그 기사의 국제무역법원은 '최종판정 뒤 소송이 제기되면 정산을 미룬다'는 절차 설명 한 문장이었다. 사건 이름에 강관 회사
  // 표기(… Pipe·Tube·Tubular·OCTG)가 있으면 기사에 강관(파이프·유정관·송유관)이 있어야 같은 건
  if (x.courtId === 'cit') return hint(who, ['국제무역법원', '소송'], [], [CIT_PIPE.test(x.caseName ?? '') ? '강관' : '국제무역법원'], [], [], citAka(x.caseName));
  // 12-07 미국 파산 사건(출입처 채무자·채권자·파산 법원 소송): 기사 낱말은 '파산'·'챕터11'
  if (/파산/.test(x.category ?? '')) return hint(who, ['파산', '미국'], ['미국']);
  return hint(who, ['소송', /특허/.test(x.category ?? '') ? '특허' : null]);
}
function opinionHint(x) {
  const duty = /countervailing/i.test(x.holding ?? '') ? '상계관세' : /anti-?dumping/i.test(x.holding ?? '') ? '반덤핑' : null;
  return hint((x.beat ?? [])[0], [x.courtId === 'cit' ? '국제무역법원' : '항소', '판결', duty], [], x.courtId === 'cit' ? ['국제무역법원'] : [], [], [], citAka(x.caseName));
}
// 건물명이 번지뿐인가: '상개동 427-3'·'옥산면 남촌리 1114-1'·'용제동 601'(대지위치 끝과 같음) — 동 번호('48번동')·회사·시설 이름은 아님
// 허가 한참 뒤에 자료에 올라온 허가(11-22 운영: 건축HUB 월간 갱신으로 08-19 허가가 11-22에 처음 잡힘) — 처음 본 날을 밝힌다.
// 사용승인도 같다(11-22 운영: 10-06 사용승인이 11-22에 '사용승인(준공)'으로 처음 잡혀 오늘 준공처럼 보였다) — 준공을 처음 본 날(changedAt)과 사용승인일.
// 11-23: 30일 문턱이면 넥센타이어 창녕 10-26 허가(11-22에 처음 봄, 27일 뒤)가 '최근 72시간' 화면에 10-26 날짜로만 떴다 — 이레 넘게 늦으면 적는다
const LATE_SEEN_DAYS = 7;
export function permitLateNote(x) {
  const pT = Date.parse(`${x?.permitted ?? ''}T00:00:00+09:00`), fT = Date.parse(x?.firstSeen ?? '');
  const lateDays = !x?.changedAt && Number.isFinite(pT) && Number.isFinite(fT) && fT - pT > LATE_SEEN_DAYS * 86400000 ? Math.floor((fT - pT) / 86400000) : 0;
  if (lateDays) return ` · 레이더가 처음 본 날 ${kstDate(fT).slice(5)}(허가 ${lateDays}일 뒤 — 건축 인허가 자료에 늦게 올라옴)`;
  const uT = Date.parse(`${x?.useApproved ?? ''}T00:00:00+09:00`), cT = Date.parse(x?.changedAt ?? '');
  const useLate = x?.changedAt && Number.isFinite(uT) && Number.isFinite(cT) && cT - uT > LATE_SEEN_DAYS * 86400000 ? Math.floor((cT - uT) / 86400000) : 0;
  return useLate ? ` · 레이더가 준공을 처음 본 날 ${kstDate(cT).slice(5)}(사용승인 ${useLate}일 뒤 — 건축 인허가 자료에 늦게 올라옴)` : '';
}

export function lotOnlyName(bldNm, plot) {
  const n = String(bldNm ?? '').replace(/\s+/g, ' ').trim();
  if (!/^(?:[가-힣0-9]+(?:읍|면|동|리|가|로|길) )*[가-힣0-9]+(?:읍|면|동|리|가) ?\d+(?:-\d+)?(?:번지)?$/.test(n)) return false;
  const tail = n.replace(/번지$/, '').replace(/\s+/g, '');
  return String(plot ?? '').replace(/번지/g, '').replace(/\s+/g, '').endsWith(tail);
}

function pageHint(e, added) {
  // 연식·차명 줄(11-21): 제네시스 미국 홈 '+ 2028 G80 / 2028 GV80'이 즉시 알림(A)으로 나갔는데 보도 대조가 없어 신차 공개 뒤 바뀐 문구인지
  // 레이더가 말해 주지 못했다. 차명으로 찾는다(연식은 국내 기사 제목에 잘 안 쓴다). 제네시스 페이지는 '제네시스'로(제목에 현대차가 없다)
  const models = e.added?.models ?? [];
  if (!/\$\s?\d/.test(added) && models.length) {
    // 12-06 운영: '2027 IONIQ 5 N'이 '아이오닉' 하나로 대조돼 「현대차, 중국 전략 아이오닉 NEV 5종」으로 '관련 보도 있음' — 아이오닉은 번호(5·6·9·N)까지
    const ioniq = (m) => { const x = /IONIQ\s*(\d)(\s*N\b)?/i.exec(String(m)); return x ? `아이오닉${x[1]}${x[2] ? ' N' : ''}` : null; };
    const names = [...new Set(models.flatMap((m) => (ioniq(m) ? [ioniq(m)] : usRecallModels(String(m).replace(/\b20[2-3]\d\b/g, ' ')))))].slice(0, 3);
    const who = /제네시스|genesis/i.test(`${e.company ?? ''} ${e.label ?? ''} ${e.pageId ?? ''}`) ? '제네시스' : e.company;
    const h = names.length ? hint(who, names) : undefined;
    const forms = (n) => { const sp = n.replace(/([가-힣])(\d)/, '$1 $2'); return [...new Set([n, sp, n.replace(' N', 'N'), sp.replace(' N', 'N')])]; };   // 아이오닉5 N·아이오닉 5 N·아이오닉5N
    const spaced = Object.fromEntries(names.filter((n) => /[가-힣]\d/.test(n)).map((n) => [n, forms(n)]));
    return h && Object.keys(spaced).length ? { ...h, alts: { ...h.alts, ...spaced } } : h;
  }
  if (!/\$\s?\d/.test(added)) return undefined;  // price lines; other wording changes (출시 시점·판매 상태) have no reliable search words
  // 차종 목록 페이지는 가격 줄 근처 차명(국문으로)으로 찾는다 — 없으면 페이지 이름의 차명(EV9 같은 영문, '현대차 미국 팰리세이드'의 국문)
  // 12-06 운영: 아이오닉5·팰리세이드·싼타페 페이지 가격(+100달러)이 차명 없이 "현대차 가격 미국"으로 대조돼 「무뇨스 현대차 사장 "아반떼 가격 인하…"」로
  // '관련 보도 있음' — 미국 전 차종 가격 변화가 다른 기사에 묻혔다. 차명을 필수어로 하고, 차명을 못 정하면 대조하지 않는다
  const near = Object.values(e.priceModels ?? {})[0];
  const labelKo = /미국\s+(.+)$/.exec(String(e.label ?? ''))?.[1]?.trim().replace(/\s+N$/, '');
  const model = (near ? usRecallModels(near)[0] : undefined) ?? (/\b([A-Z]{1,4}\d{1,2}[A-Za-z]?)\b/.exec(String(e.label ?? '')) ?? [])[1]
    ?? (labelKo && /^[가-힣]+\d{0,2}$/.test(labelKo) ? labelKo : undefined);
  if (!model) return undefined;
  // 오르내림이 보이면(새 가격 줄 첫 금액 ↔ 빠진 가격 줄 첫 금액) '가격 인상'·'가격 인하'로 — 기사 제목·본문에 인상·인하가 있어야 같은 건에 가깝다
  const usd = (s) => Number((/\$\s?([\d,]+)/.exec(String(s ?? '')) ?? [])[1]?.replace(/,/g, ''));
  const up = usd((e.added?.price ?? [])[0]), was = usd((e.removed?.price ?? [])[0]);
  const move = Number.isFinite(up) && Number.isFinite(was) && up !== was ? (up > was ? '가격 인상' : '가격 인하') : '가격';
  // 12-06: 차명은 검색어·필수어일 뿐 사건 낱말이 아니다(places — 대조기 흔한 말) — 「현대차 팰리세이드, 11월 소비자 관심도 1위」·「팰리세이드 블랙 잉크 출시」가
  // 제목에 회사·차명이 있다고 '관련 보도 있음'이 됐다. 제목에 인상·인하(가격) 낱말이 있어야 같은 건으로 친다
  const h = hint(e.company, [model, move, '미국'], [model], [model]);
  const spaced = model.replace(/([가-힣])(\d)/, '$1 $2');   // 기사는 '아이오닉 5'로도 쓴다
  return spaced !== model ? { ...h, alts: { ...h.alts, [model]: [model, spaced] } } : h;
}

// DART report name as filed, without '[기재정정]' style prefixes — the review groups unsupported types by it.
const reportOf = (title) => String(title ?? '').split(' · ').pop().replace(/^\s*\[[^\]]*\]\s*/, '').trim().slice(0, 30);

function scoopKind(c) {
  if (c.filing?.type) return `DART ${c.filing.type}`;
  if (c.kind === '단서' && /dart\.fss\.or\.kr/.test(String(c.url ?? ''))) return `DART ${reportOf(c.title) || '기타'}`;
  if (c.kind === '단서') return `단서${c.source ? ` ${String(c.source).slice(0, 20)}` : ''}`;
  return c.kind ?? '기타';
}

// 12-19: 노동위 같은 사건의 앞선 회의 id(위원회·사건번호가 같고 회의일만 다름) — 기자가 앞선 회의를 킬했으면 뒤 회의도 같은 사건이라 안 올린다
// (12-19 kr_official labor: SK이노베이션 등 중노위 2026조정138 1차 회의(11-27)를 '별로'로 킬했는데 2차 회의(12-03)가 A, 다음 날 결과 확인 B로 다시 떴다)
export const laborPriorIds = (x) => {
  const m = /^(labor:[^:]+:[^:]+):\d{4}-\d{2}-\d{2}$/.exec(String(x?.id ?? ''));
  return m ? (Array.isArray(x?.prior) ? x.prior : []).map((d) => `${m[1]}:${d}`) : [];
};
// 원래 항목(parent)이나 같은 사건 앞선 회의(killOf)를 킬했는가
export const parentKilled = (judged, x) => (x.parent && judged.get(String(x.parent)) === '킬') || (x.killOf ?? []).some((id) => judged.get(String(id)) === '킬');

// all=true: every stored item regardless of date (used to label judgments), same tiers as the digest.
function collect(docs, cut, cutDay, { all = false, now = Date.now(), maint = null } = {}) {
  const items = [];
  const W = Object.fromEntries(WATCHES.map((w) => [w.feed, w]));
  // 취재 단서(11-18 기자 결정): 이 감시들의 A는 B로 내리고 lead 표시 — 단독 후보·즉시 알림·아침 발제 단독 칸에 안 나온다(화면에는 남는다)
  const LEAD = new Set(LEAD_FEEDS.map((f) => W[f]?.label).filter(Boolean));
  // 12-01: 항목 날짜가 앞날(다가오는 주총·회의일)이면 보도 대조 시작을 오늘로. 대조기는 '항목 날짜 3일 전'부터 세므로
  // 열흘 뒤 주총이면 오늘 기사를 못 보고 늘 '미보도 후보'가 된다(NBIM 투표 의사는 회의 며칠 전 공개 — 블로터 11-23 [단독]은 주총 전날).
  const today = kstDate(Number(now) || Date.now());
  const ahead = (x) => (x?.check && !x.check.since && !x.check.after && /^\d{4}-\d{2}-\d{2}/.test(String(x.date ?? '')) && String(x.date).slice(0, 10) > today
    ? { ...x, check: { ...x.check, since: today } } : x);
  const push = (tier, w, x0) => {
    const x = ahead(x0);
    return items.push(LEAD.has(w.label)
      ? { tier: tier === 'A' ? 'B' : tier, watch: w.label, tool: w.tool, lead: true, ...(tier === 'A' ? { leadFrom: 'A' } : {}), ...x }
      : { tier, watch: w.label, tool: w.tool, ...x });
  };
  const fresh = (x, base, key) => all || isFresh(x, cut, cutDay, base, key);
  const recent = (at) => all || !(Date.parse(at) < cut);  // same as before: an unreadable date is not dropped

  const scoop = docs['scoop-screen'];
  // 사업보고서 수치 단서(DART_METRIC)는 정기보고서 한 칸 — 처리 장부가 보고서 주소만으로 잇지 않게 표시(handled.mjs matchHandled)
  const metricIds = new Set((scoop?.candidates ?? []).filter((c) => c.source === 'DART_METRIC').map((c) => String(c.id)));
  for (const c of scoop?.candidates ?? []) {
    // 후보 목록은 판정 전까지 매 실행 다시 실린다 — 처음 심사한 때가 창 밖이면 새 항목이 아니다(scoop_screen에서는 계속 보임).
    if (c.firstSeen && !recent(c.firstSeen)) continue;
    const fl = c.filing;
    // one line per item: long cells (판결 주문, 당사자 목록) are clipped here; scoop_screen shows them in full
    const clip = (v) => { const t = String(v ?? '').replace(/\s+/g, ' ').trim(); return t.length > 60 ? `${t.slice(0, 60).trimEnd()}…` : t; };
    // 정정 표를 읽었으면 단서 제목의 '변경 항목 대조 필요'는 이미 답이 있다(정정: … 줄)
    const title = fl?.correction ? String(c.title ?? '').replace(/\s*—\s*변경 항목 대조 필요$/, '') : c.title;
    const brief = fl && !fl.error && (fl.facts ?? []).length ? ` · ${fl.facts.slice(0, 4).map(([k, v]) => `${k} ${clip(v)}`).join(' · ')}` : '';
    // 정정 공시는 무엇이 바뀌었는지가 먼저다(10-31 효성중공업 Statnett 정정: 계약금액 1,135.9억 → 1,130.4억, -0.5%)
    const fix = fl?.correctionShort ?? (fl?.correctionLine ? clip(fl.correctionLine) : '');
    const cmp = (fix ? ` · ${fix}` : '') + (fl && (fl.compare ?? []).length ? ` · ${fl.compare[0]}` : '');
    const kind = scoopKind(c);
    const flag = fl?.routine ? '일상' : '';
    const lagOf = (r) => { const d = String(r.published ?? r.filedOn ?? ''); return ((r.firstSeen ? Date.parse(r.firstSeen) : now) - Date.parse(/^\d{4}-\d{2}-\d{2}$/.test(d) ? `${d}T00:00:00+09:00` : d)) / 86400000; };
    // 12-06 기자 결정: 앞선 기사만 겹쳐 '미보도 후보'로 올린 공식 문서는 그렇다고 적는다(같은 사안 지난 기사일 수 있음)
    const lateWeak = c.earlierOnly?.promoted ? laterWeak(c.evidence, c.earlierOnly.anchor) : 0;
    const early = !c.earlierOnly?.promoted ? '' : lateWeak
      ? ` · 앞선 기사만 있음(판정에 센 가장 늦은 기사 ${c.earlierOnly.latest} — 문서 날짜 뒤 ${lateWeak}건은 같은 변화 기사 가능성 낮음)`
      : ` · 앞선 기사만 있음(가장 늦은 ${c.earlierOnly.latest} — 문서 날짜 뒤 기사 못 찾음)`;
    if (c.verdict === '미보도 후보' && fl?.routine) push('B', W['scoop-screen'], { kind, flag, verdict: c.verdict, id: c.id, date: c.published ?? c.filedOn, company: c.company, fact: `${title} — 일상 공시로 보임(${fl.routine})${brief}`, url: c.url });
    // 특허 공개는 거의 기사가 안 나므로 '미보도 후보'가 늘 나온다 — 그 자체로 단독이 아니고 사업화·생산·수주 연결을 확인할 B
    // (10-31 운영: 10-07·10-12 공개특허 두 건이 A에 남아 A 3건 중 2건)
    // 국내 리콜 공지(자동차리콜센터)는 공개 공지라 그 자체로 단독이 아니다 — 미보도 후보여도 B(대상 대수·생산기간·반복 결함 확인)
    else if (c.verdict === '미보도 후보' && c.kind === '리콜') push('B', W['scoop-screen'], { kind, verdict: c.verdict, id: c.id, date: c.published ?? c.filedOn, company: c.company, fact: `${title} — 보도 대조 '미보도 후보' · 리콜 공지만으로는 단독이 아님(대상 대수·생산기간·같은 결함 반복 확인)`, url: c.url });
    // 공개된 지 14일 넘은 특허를 레이더가 늦게 본 것은 새 신호가 아니다 — KIPRIS 조회가 막혔다 풀리면 밀린 공개가 한꺼번에 들어온다
    // (11-01 운영: 10-07·10-12 공개특허가 10-31에 처음 심사돼 월요일 B에 남음 — KIPRIS는 10-13 이후 응답 22로 멈춤)
    else if (c.verdict === '미보도 후보' && c.kind === '특허') {
      const lag = ((c.firstSeen ? Date.parse(c.firstSeen) : now) - Date.parse(c.published ?? c.filedOn ?? '')) / 86400000;
      const late = Number.isFinite(lag) && lag > 14;
      push(late ? 'C' : 'B', W['scoop-screen'], { kind, verdict: c.verdict, id: c.id, date: c.published ?? c.filedOn, company: c.company,
        fact: `${title} (특허) — 보도 대조 '미보도 후보' · 특허 공개만으로는 단독이 아님(사업화·생산·수주 연결 확인)${late ? ` · 공개 ${Math.floor(lag)}일 뒤에 레이더가 처음 봄(밀린 공개)` : ''}`, url: c.url });
    }
    // 반기·연간 보고서 표 숫자가 오래된 것(staleDays, scoop_screen.age_mark)은 새 시점 고리가 없으면 오늘 단서가 아니다 — 참고
    // (11-02 운영: 11-01 출입처에 더한 금호석유화학의 08-14 반기보고서 '운송/서비스 4426→5577'이 첫 심사에서 A로 떴다)
    else if (c.verdict === '미보도 후보' && c.staleDays) push('C', W['scoop-screen'], { kind, verdict: c.verdict, id: c.id, date: c.published ?? c.filedOn, company: c.company,
      fact: `${title} (${c.kind ?? ''}) — 보도 대조 '미보도 후보' · 오래된 자료(접수 ${c.staleDays}일 전 — 새 시점 고리 필요)`, url: c.url });
    // 12-24: 사업보고서 수치 단서(DART_METRIC)도 접수 14일이 지나서야 처음 심사했으면 새 신호가 아니다 — 참고(특허 밀린 공개와 같이).
    // (12-24 운영: 11-16 접수 고려아연 3분기 보고서 '금 9.29 → 7.34톤'이 38일 뒤 첫 심사돼 오늘의 레이더 24시간 B에 새 항목으로 떴다)
    else if (c.verdict === '미보도 후보' && c.source === 'DART_METRIC' && lagOf(c) > 14) push('C', W['scoop-screen'], { kind, verdict: c.verdict, id: c.id, date: c.published ?? c.filedOn, company: c.company,
      fact: `${title}${c.kind ? ` (${c.kind})` : ''} — 보도 대조 '미보도 후보' · 접수 ${Math.floor(lagOf(c))}일 뒤에 레이더가 처음 심사(밀린 단서 — 새 시점 고리 필요)`, url: c.url });
    // 12-18: 지분공시 단서 중 비율이 그대로인 보고(증감 0 — 계약·담보 변경 등)는 '미보도 후보'여도 B. 보고 사유를 확인하기 전엔 단서다
    // (단독 데스크 '공시(정정 중 큰 변경·소송·계약)' 맨 위에 금호석유화학 임원·주요주주·KG스틸 대량보유 '비율 그대로'가 A로 올랐다)
    else if (c.verdict === '미보도 후보' && c.source === 'DART 지분공시' && /비율\s*그대로/.test(String(c.title ?? ''))) push('B', W['scoop-screen'], { kind, verdict: c.verdict, id: c.id, date: c.published ?? c.filedOn, company: c.company,
      fact: `${title} — 보도 대조 '미보도 후보' · 지분율 변동 없는 보고(계약·담보 변경 등 — 보고 사유 확인 전엔 단서)`, url: c.url });
    else if (c.verdict === '미보도 후보') push('A', W['scoop-screen'], { kind, verdict: c.verdict, id: c.id, date: c.published ?? c.filedOn, company: c.company, fact: `${title} (${c.kind ?? ''}) — 보도 대조 '미보도 후보'${early}${brief}${cmp}`, url: c.url });
    else if (c.verdict === '미확인') push('B', W['scoop-screen'], { kind, verdict: c.verdict, id: c.id, date: c.published ?? c.filedOn, company: c.company, fact: `${title} — 보도 대조 미확인(채널 실패)`, url: c.url });
    // 정정 중 큰 변경(금액 ±10%·기간 90일+·해지): '관련 보도 있음'이어도 그 기사는 원 계약 기사일 수 있다 — B로 올린다
    // (10-31 두산에너빌리티 영광 야월 해상풍력 EPC 정정: 계약기간 종료일 2029-07-01 → 2030-01-28, 보도 대조는 다른 기사)
    else if (c.verdict === '관련 보도 있음' && (fl?.correction?.material ?? []).length) push('B', W['scoop-screen'], { kind, flag: '정정', verdict: c.verdict, id: c.id, date: c.published ?? c.filedOn, company: c.company,
      fact: `${title} — 정정 중 큰 변경(${fl.correction.material.join(', ')}${fixReason(fl.correction.reason)})${brief}${cmp} · ${correctionNote(c.correctionCheck)}`, url: c.url });
    else push('C', W['scoop-screen'], { kind, id: c.id, company: c.company, fact: `${c.verdict}: ${title}` });
  }
  // 12-24: 같은 계약을 자회사와 지주가 같은 날 따로 공시하면(LS일렉트릭 [기재정정]단일판매ㆍ공급계약체결 20261223800475 ·
  // LS 「…(자회사의 주요경영사항)」 20261223800514, 체결계약명·계약금액이 같다) 오늘의 레이더에 같은 줄이 두 번 떴다(12-21 Widow Hill BESS도).
  // 같은 날·같은 체결계약명·같은 계약금액이면 자회사 줄 하나로 접고, 지주 공시 id는 aka로 남겨 판정·알림이 이어지게 한다
  const twinKey = (c) => {
    const f = Object.fromEntries((c.filing?.facts ?? []).map(([k, v]) => [String(k), String(v ?? '')]));
    const name = (f['체결계약명'] ?? '').replace(/\s+/g, '');
    const won = ((f['계약금액(원)'] ?? f['계약금액'] ?? '').match(/[\d,]{6,}/)?.[0] ?? '').replace(/,/g, '');
    const day = String(c.published ?? c.filedOn ?? '').slice(0, 10);
    return name.length > 3 && won && day ? `${day}|${name}|${won}` : null;
  };
  const PARENT_FILING = /(?:자회사|종속회사)의\s*주요\s*경영\s*사항/;
  const twins = new Map();
  for (const c of scoop?.candidates ?? []) {
    const k = twinKey(c);
    if (k) twins.set(String(c.id), { key: k, parent: PARENT_FILING.test(String(c.title ?? '')) });
  }
  const groups = new Map();
  for (const x of items) {
    const t = x.watch === W['scoop-screen'].label && twins.get(String(x.id));
    if (t) (groups.get(t.key) ?? groups.set(t.key, []).get(t.key)).push({ x, parent: t.parent });
  }
  const TIER_RANK = { A: 0, B: 1, C: 2 };
  const dropTwin = new Set();
  for (const g of groups.values()) {
    if (!g.some((r) => r.parent) || !g.some((r) => !r.parent)) continue;
    // 등급이 높은 줄(보도 대조 결과가 다를 수 있다)을 남기고, 같으면 자회사(직접 공시) 줄을 남긴다
    const [lead, ...rest] = [...g].sort((a, b) => (TIER_RANK[a.x.tier] - TIER_RANK[b.x.tier]) || (a.parent - b.parent)).map((r) => r.x);
    for (const r of rest) dropTwin.add(r);
    lead.aka = [...(lead.aka ?? []), ...rest.map((r) => r.id), ...rest.flatMap((r) => r.aka ?? [])];
    lead.fact += ` · 같은 날 ${[...new Set(rest.map((r) => r.company))].join('·')} 공시도 같은 계약(체결계약명·계약금액 같음 — 자회사 공시와 지주 '자회사의 주요경영사항') — 한 줄로 묶음(하나씩은 scoop_screen)`;
  }
  if (dropTwin.size) items.splice(0, items.length, ...items.filter((x) => !dropTwin.has(x)));
  // 11-22: 사업보고서 수치 단서(DART_METRIC — 같은 분기 두 해 보고서 표 숫자 비교, SK온 '해외판매' 5,643,930→5,090,699백만원)는 정기보고서
  // 한 칸이다. 단독 데스크가 공시 주소(dart)만 보고 '공시(정정 중 큰 변경·소송·계약)' 실적 유형 맨 위에 6일째 올렸다 — 정기보고서 숨은 대목과
  // 같이 취재 단서(11-18 기자 결정): A면 B로 내리고 알림을 걸지 않는다. 화면에는 그대로 남는다(〔취재 단서 …〕 표시).
  for (const x of items) {
    if (!metricIds.has(String(x.id))) continue;
    Object.assign(x, { multiTopic: true, metric: true });
    if (x.tier === 'A') Object.assign(x, { tier: 'B', lead: true, leadFrom: 'A' });
    else if (x.tier === 'B') x.lead = true;
  }

  const kr = docs['kr-official'];
  for (const e of kr?.events ?? []) {
    if (!recent(e.detectedAt)) continue;
    const text = factoryEventText(kr, e);
    // 등급 규칙(주소 빈 칸만 채워짐 C·목록에서 빠짐 B 등)은 factoryEventTier — kr_official 화면과 같이
    push(factoryEventTier(e), W['kr-official'], { kind: `공장 ${e.kind}`, id: e.id, date: e.detectedAt, company: e.company, fact: `${e.kind}: ${text}`,
      check: factoryHint(e.company, e.kind, text) });
  }
  const evFactories = all ? new Set() : new Set((kr?.events ?? []).filter((e) => Date.parse(e.detectedAt) >= cut).map((e) => e.factoryId));
  for (const f of kr?.factories ?? []) {
    if (f.registeredOn && (all || f.registeredOn >= cutDay) && !evFactories.has(f.id)) push('A', W['kr-official'], { kind: '공장 새 등록', id: f.id, date: f.registeredOn, company: f.company, fact: `공장 등록 ${f.cmpnyNm} · ${f.rnAdres} · 주생산품 ${uniqueList(f.mainProductCn) || '미기재'} · 업종 ${f.indutyNm || '미기재'} · 고용 ${f.employees ?? '?'}명${f.nameCheck ? ` (⚠ ${f.nameCheck})` : ''}`,
      check: factoryHint(f.company, '새 등록', f.rnAdres) });
  }
  // 환경영향평가: a new stage (초안·본안·변경협의) of a project whose name carries a beat company — plans before announcements.
  for (const x of kr?.eia ?? []) {
    if (!recent(x.firstSeen) && !all) continue;
    const words = String(x.name ?? '').replace(/\(주\)|㈜|주식회사/g, ' ').split(/\s+/).filter((w) => w.length >= 2 && !w.includes(String(x.company ?? '').slice(0, 2)));
    push('A', W['kr-official'], { kind: `환경영향평가 ${x.stage}`, id: x.id, date: x.received || x.firstSeen, company: x.company,
      fact: `환경영향평가(${x.kind}) ${x.stage}: ${x.name} · ${x.category} · 접수 ${x.received}${x.completed ? ` · 완료 ${x.completed}` : ''} — 계획 단계, 착공·투자 확정 아님`,
      url: x.url, check: hint(x.company, [words[0] ?? '환경영향평가', '환경영향평가']) });
  }
  const gzBase = baselineOf(kr?.gazette ?? []);
  // 12-12: 관세 규칙 입법예고는 제목의 '관세' 낱말만으로 '공통' 팀이 붙어 품목과 상관없이 B였다(「중국산 인쇄제판용 평면 모양 사진플레이트에 대한
  // 덤핑방지관세 부과에 관한 규칙」) — 팀이 '공통'뿐이고 품목이 출입 업종 품목이 아니면 참고(C). 후판·PET 수지처럼 팀 낱말에 없는 업종 품목은 B 그대로
  const offBeatTariff = (g) => /덤핑방지관세|상계관세|긴급관세/.test(String(g.title ?? '')) && (g.teams ?? []).every((t) => t === '공통')
    && !KO_TARIFF_BEAT.test((/「([^」]+)」/.exec(String(g.title ?? '')) ?? [])[1] ?? String(g.title ?? ''));
  // 12-18: 화학 팀 낱말 '폐기물'이 「건설폐기물의 재활용촉진에 관한 법률」 시행령·시행규칙 입법예고를 B 두 줄로 올렸다 — 건설 폐자재·순환골재
  // 규정이라 출입 업종 밖. 화학 팀만 걸렸고 제목·개정이유의 폐기물 낱말이 모두 '건설폐기물'이며 다른 화학 낱말이 없으면 참고(C)
  const offBeatWaste = (g) => {
    const text = `${g.title ?? ''} ${g.summary ?? ''}`;
    return (g.teams ?? []).length > 0 && (g.teams ?? []).every((t) => t === '화학') && /건설\s*폐기물/.test(text)
      && !/화학물질|화학제품|석유화학|플라스틱|화평법|화관법|순환경제/.test(text) && !/폐기물/.test(text.replace(/건설\s*폐기물/g, ''));
  };
  // 12-18: 같은 부처·같은 날 같은 법의 법률·시행령·시행규칙 입법예고는 한 줄(공고 번호만 다름). 등급 높은 줄(같으면 앞 번호)의 id
  const gzBare = (t) => String(t ?? '').replace(/^\S*?공고\s*제?\s*[\d-]+\s*호\s*\(/, '').replace(/[「」]/g, '');
  const gzLaw = (t) => gzBare(t).replace(/\s*(?:시행령|시행규칙|(?:일부|전부)?\s*개정|제정|폐지).*$/, '').replace(/\s+/g, ' ').trim();
  const gzPart = (t) => (/시행규칙/.test(gzBare(t)) ? '시행규칙' : /시행령/.test(gzBare(t)) ? '시행령' : '법률');
  const gzNo = (t) => (/공고\s*제?\s*([\d-]+)\s*호/.exec(String(t ?? '')) ?? [])[1];
  const gzRows = [];
  for (const g of kr?.gazette ?? []) {
    if (!fresh(g, gzBase, 'date')) continue;
    // 12-07: 덤핑방지관세·상계관세 부과 규칙 입법예고(「중국산 아연 및 아연합금 표면처리 냉간압연 제품에 대한 덤핑방지관세 부과에 관한 규칙」)는
    // 품목 낱말로 보도 대조 — 출입처(동국씨엠·KG스틸 등)가 신청한 사건의 마지막 단계다
    const off = offBeatTariff(g);
    const waste = !off && offBeatWaste(g);
    gzRows.push({ g, tier: off || waste ? 'C' : 'B', note: off ? ' — 출입 업종 품목이 아닌 관세 규칙(참고)' : waste ? ' — 건설폐기물 규정(출입 업종 밖일 수 있음 · 참고)' : '' });
  }
  const gzGroups = new Map();
  for (const r of gzRows) {
    const law = gzLaw(r.g.title);
    const k = law.length >= 6 ? `${r.g.org}|${r.g.date}|${law}` : `id|${r.g.id}`;
    if (!gzGroups.has(k)) gzGroups.set(k, []);
    gzGroups.get(k).push(r);
  }
  for (const group of gzGroups.values()) {
    group.sort((a, b) => (a.tier === b.tier ? 0 : a.tier === 'B' ? -1 : 1) || String(gzNo(a.g.title) ?? '').localeCompare(String(gzNo(b.g.title) ?? '')));
    const [{ g, tier, note }, ...rest] = group;
    const also = rest.length ? ` · 같은 날 같은 법 ${rest.map((r) => `${gzPart(r.g.title)}${gzNo(r.g.title) ? `(공고 제${gzNo(r.g.title)}호)` : ''}`).join('·')} 입법예고도 — 한 줄로 묶음` : '';
    push(tier, W['kr-official'], { kind: '관보 입법예고', id: g.id, date: g.date, company: [...new Set(group.flatMap((r) => r.g.teams ?? []))].join('·'),
      fact: `관보 입법예고 ${g.org}: ${g.title}${note}${also}`, url: g.url, check: tariffRuleHint(g.title) });
  }
  // 법제처 확정 발령: 출입 업종 부처의 행정규칙(고시·훈령·예규) 새 제정·개정은 B, 관세청 통관 사무처럼 공통 낱말만 걸린 것·법령 일부개정은 C(수집기 등급).
  const lawItems = kr?.lawRules?.items ?? [];
  const lawBase = baselineOf(lawItems);
  // 11-30: 같은 날 같은 제목의 법령해석례 3건(민원인 - 환경친화적 자동차의 전용주차구역…)이 B에 세 줄 — 한 줄로, '외 같은 제목 n건'
  const lawKey = (x) => `${x.kind}|${String(x.title ?? '').replace(/\s+/g, ' ').trim()}|${x.date}`;
  const lawLive = lawItems.filter((x) => !x.grouped && fresh(x, lawBase, 'date'));
  const lawSame = new Map();
  for (const x of lawLive) lawSame.set(lawKey(x), (lawSame.get(lawKey(x)) ?? 0) + 1);
  const lawShown = new Set();
  for (const x of lawLive) {
    if (lawShown.has(lawKey(x))) continue;
    lawShown.add(lawKey(x));
    const more = (lawSame.get(lawKey(x)) ?? 1) - 1;
    // 12-01: 법제처 목록에 늦게 올라온 발령(「석유제품 수출물량 한도 조정 업무처리지침」 11-17 발령 → 레이더 12-01 처음 봄, 11-18 에너지데일리 보도)이
    // 오늘의 새 B로 떴다 — 발령 이레 넘게 뒤 처음 본 것은 참고(C), 사흘 넘으면 늦게 올라왔다고 적는다(출입처 외신 늦게 잡힘과 같은 꼴)
    const verb = x.kind === '법령해석례' ? '회신' : '발령';
    const late = Math.floor((Date.parse(x.firstSeen) - Date.parse(`${x.date}T00:00:00+09:00`)) / 86400000);
    push(x.tier === 'B' && !(late > 7) ? 'B' : 'C', W['kr-official'], { kind: `법제처 ${x.kind}`, id: x.id, date: x.date, company: (x.teams ?? []).join('·'),
      fact: `${x.kind}${x.type ? `(${x.type})` : ''} ${x.change ?? ''} · ${x.org}: ${x.title}${x.siblings ? ` 외 같은 번호 ${x.siblings}건` : ''}${more ? ` 외 같은 제목 ${more}건` : ''} — ${verb} ${x.date}`
        + (late > 3 ? ` · 레이더가 처음 본 날 ${kstDate(Date.parse(x.firstSeen)).slice(5)}(${verb} ${late}일 뒤 — 법제처 목록에 늦게 올라옴)` : ''), url: x.url,
      check: tariffRuleHint(x.title) });
  }

  const ks = docs['kr-signals'];
  const ksBase = baselineOf(ks?.decisions ?? []);
  for (const d of ks?.decisions ?? []) {
    const fd = String(d.fileDate ?? '').slice(0, 10);  // file registration = when the decision went up
    if (!(all || (fd ? fd >= cutDay : isFresh(d, cut, cutDay, ksBase, 'decidedOn')))) continue;
    const ms = d.mentions ?? [];
    const direct = ms.filter((m) => !m.related);
    const named = direct.filter((m) => m.role !== '본문 언급');
    const installment = (d.flags ?? []).some((f) => f.startsWith('과징금 납부기한'));
    const tier = direct.some((m) => m.role === '피심인') || (installment && named.length) ? 'A' : named.length ? 'B' : 'C';
    const lead = direct.find((m) => m.role === '피심인') ?? named[0] ?? ms[0];
    push(tier, W['kr-signals'], { kind: `공정위 ${lead?.role ?? '언급'}`, id: d.id, date: fd || d.decidedOn, company: [...new Set(ms.map((m) => m.company))].join('·'),
      fact: `공정위 의결서(${d.action}${(d.flags ?? []).length ? ` · ${d.flags.join('·')}` : ''}, 의결 ${d.decidedOn}): ${d.name} — ${ms.map((m) => `${m.company} ${m.role}`).join(', ')}`, url: d.url,
      check: hint(lead?.company, ['공정위', '과징금']) });
  }
  // one line per tender: lots of the same notice ('…-01(일반)', '…-02(일반)') are grouped
  const lots = new Map();
  for (const x of ks?.kepco ?? []) {
    const nd = ymd8(x.noticeDate);
    if (!(all || nd >= cutDay)) continue;
    if (!all && !x.big && !((x.price ?? 0) >= 1e9)) continue;  // small lots stay in kr_signals only
    const key = `${x.company}|${nd}|${String(x.name).replace(/-\d{1,2}(\([^)]*\))?\s*$/, '')}`;
    const g = lots.get(key);
    if (g) { g.n += 1; g.sum += x.price ?? 0; g.big = g.big || x.big; } else lots.set(key, { x, nd, n: 1, sum: x.price ?? 0, big: x.big });
  }
  for (const { x, nd, n, sum, big } of lots.values()) {
    const won = (v) => eokWon(v) ?? '미기재';
    push(big ? 'B' : 'C', W['kr-signals'], { kind: '한전 입찰', id: x.id, date: nd, company: x.company,
      fact: `한전 전자입찰 ${x.company} 「${x.name}」${n > 1 ? ` 외 같은 공고 ${n - 1}건(합계 ${won(sum)})` : ''} · 추정가격 ${x.price ? won(x.price) : '미기재'} · ${x.state}`,
      check: kepcoHint(x.name) });
  }
  for (const x of ks?.motir ?? []) {
    if (!(all || String(x.date ?? '') >= cutDay)) continue;
    const t = x.trade;
    const strong = (x.companies ?? []).length || /무역위|덤핑|상계|세이프가드/.test(x.title ?? '') || t;
    const tradeLine = t?.items ? ` — ${t.period} 수출${t.exports ? ` ${t.exports.value}억달러(${t.exports.yoy}%)` : ''} · ${Object.entries(t.items).slice(0, 6).map(([k, v]) => `${k} ${v.value}억달러(${v.yoy}%)`).join(' · ')}` : '';
    push(strong ? 'B' : 'C', W['kr-signals'], { kind: '산업부 발표', id: x.id, date: x.date, company: (x.companies ?? []).join('·') || x.dept,
      fact: `산업통상부 ${x.kind}: ${x.title}${x.embargo ? ` (엠바고: ${x.embargo})` : ''}${tradeLine}`, url: x.url, check: motirTradeHint(x.title) });
  }
  // 공정위 보도·참고·설명자료: 제목에 출입처 이름이 있으면 B, 업종 낱말·관련 기업만이면 C(공개 발표 — 단독 근거 아님)
  for (const x of ks?.ftcPress ?? []) {
    if (!(all || String(x.date ?? '') >= cutDay)) continue;
    const named = (x.companies ?? []).length;
    push(named ? 'B' : 'C', W['kr-signals'], { kind: x.kind === '설명' ? '공정위 설명자료' : '공정위 발표', id: x.id, date: x.date,
      company: [...(x.companies ?? []), ...(x.related ?? [])].join('·') || x.dept,
      fact: `공정위 ${x.kind}${x.dept ? `(${x.dept})` : ''}: ${x.title}`, url: x.url, check: named ? hint(x.companies[0], ['공정위']) : undefined });
  }
  // 정책브리핑 부처 보도자료(기후에너지환경부·국토교통부·관세청·조달청·고용노동부·재정경제부 — 기사 제목은 '재경부'): 제목에 출입처 이름이면 B, 부처별 업종 낱말만이면 C
  // 보도 대조 낱말: 고용노동부는 기사 제목이 '노동부'(11-21 추가) — 나머지는 지금처럼 부처 이름에서 '부'를 뗀 말
  for (const x of ks?.briefing ?? []) {
    if (!(all || String(x.date ?? '') >= cutDay)) continue;
    const named = (x.companies ?? []).length;
    // 12-01: 보건복지부 발표는 국민연금 의결권 행사 방향 결정 — 기사는 '국민연금'으로 쓴다
    const word = x.ministry === '고용노동부' ? '노동부' : x.ministry === '재정경제부' ? '재경부' : x.ministry === '보건복지부' ? '국민연금' : String(x.ministry ?? '').replace(/부$/, '');
    // 12-06 운영: 국토교통부 「현대·기아 등 자발적 시정조치(리콜)」가 "기아 국토교통"으로 대조돼 '미보도 후보' — 기사는 「현대·기아·KG모빌리티 등
    // 9만4584대 시정조치(리콜)」처럼 부처 이름 없이 쓴다(같은 기간 기사 62건). 제목에 사건 낱말이 있으면 그 낱말을 앞에(부처 낱말은 둘째)
    const ev = BRIEF_EVENTS.find(([, rx]) => rx.test(String(x.title ?? '')))?.[0];
    push(named ? 'B' : 'C', W['kr-signals'], { kind: `${x.ministry} 발표`, id: x.id, date: x.date, company: (x.companies ?? []).join('·') || x.ministry,
      fact: `${x.ministry} 보도자료: ${x.title}`, url: x.url, check: named ? hint(x.companies[0], ev ? [ev, word] : [word]) : undefined });
  }
  // 나라장터 낙찰: 출입처가 낙찰자이고 10억원 이상이면 B(낙찰 ≠ 계약), 그 밖(관용차 등 소액·관련 기업)은 C.
  // 12-01: 낙찰자 사업자번호(본점)가 출입처 본사 번호와 다르면 이름만 같은 다른 법인 — C(overseas.otherCorp)
  const beatBiz = beatBizMap(docs['procurement-sanctions']);
  for (const x of ks?.g2bAwards ?? []) {
    if (!(all || String(x.date ?? '') >= cutDay)) continue;
    const eokW = (v) => eokWon(v) ?? '금액 미기재';
    const oc = otherCorp(x.companies, x.bizno, beatBiz);
    push(x.big && !oc ? 'B' : 'C', W['kr-signals'], { kind: `나라장터 낙찰(${x.kind})`, id: x.id, date: x.date, company: [...(x.companies ?? []), ...(x.related ?? [])].join('·'),
      fact: `나라장터 ${x.kind} 낙찰: ${x.winner} · 「${x.title}」 · ${eokW(x.amount)} · 수요기관 ${x.buyer} · 공고 ${x.noticeNo} — 낙찰은 계약 체결이 아님${otherCorpNote(oc)}`,
      check: x.big && !oc ? hint((x.companies ?? [])[0], ['수주', '납품'].filter(Boolean)) : undefined });
  }
  // 나라장터 계약(12-01, 조달청 계약정보서비스): 출입처가 계약 업체(공동계약 포함)이고 10억원 이상이면 B, 그 밖(관용차 등 소액·관련 기업)은 C.
  // 처음 본 날 기준(계약일이 오래된 변경계약도 등록된 날 잡힌다). 앞서 낙찰로 올린 공고와 공고번호가 같으면 C(낙찰 줄에서 이미 봄).
  // 같은 계약번호의 금액이 바뀌면(prevAmount) 바뀐 날 다시 올린다
  const awarded = new Set((ks?.g2bAwards ?? []).map((a) => String(a.noticeNo ?? '').split('-')[0]).filter(Boolean));
  for (const x of ks?.g2bContracts ?? []) {
    const changed = x.prevAmount != null && x.changedAt && recent(x.changedAt);
    if (!changed && !(x.isNew && recent(x.firstSeen))) continue;
    const eokC = (v) => eokWon(v) ?? '금액 미기재';
    const viaAward = x.noticeNo && awarded.has(String(x.noticeNo).split('-')[0]);
    const oc = otherCorp(x.companies, x.bizno, beatBiz);
    const amt = x.total && x.total !== x.amount ? `금회 ${eokC(x.amount)}·총 ${eokC(x.total)}` : eokC(x.amount ?? x.total);
    // 12-02 운영: 에쓰오일 「25년~28년(3년) 항공유 구매」 1조1,325억원(계약일 2025-10-01)·HD현대오일뱅크 군 경유 3건(계약일 07-01·09-28)이
    // 12-02 '미보도 후보' B로 떴다 — 계약일보다 두세 달~1년 넘게 늦게 등록된 줄이다(kr_signals g2b 구역은 '계약일보다 n일 늦게'를 이미 적었다).
    // 등록이 계약일보다 G2B_LATE_NOTE일 넘게 늦으면 radar_today에도 적고, G2B_LATE_C일 넘게 늦은 새 줄(금액 바뀜 아님)은 C로
    const late = g2bLateDays(x);
    const tier = x.big && !viaAward && !oc && !(late > G2B_LATE_C && !changed) ? 'B' : 'C';
    push(tier, W['kr-signals'], { kind: `나라장터 계약(${x.kind})`, id: changed ? `${x.id}:chg:${x.amount}` : x.id,
      date: changed ? x.changedAt : x.firstSeen, company: [...(x.companies ?? []), ...(x.related ?? [])].join('·'),
      fact: `나라장터 ${x.kind} 계약: ${x.corp}${x.partners > 1 ? `(공동계약 ${x.partners}곳)` : ''} · 「${x.title}」 · ${amt} · ${x.method || '계약방법 미기재'}`
        + ` · 수요기관 ${x.buyer || '?'} · 계약일 ${x.date || '미기재'}${x.period ? ` · 기간 ${x.period}` : ''} · 계약번호 ${x.contractNo}`
        + (changed ? ` · 계약금액 바뀜 ${eokC(x.prevAmount)}→${eokC(x.amount)}${x.sameRef ? `(같은 계약참조번호 앞 계약 ${x.sameRef}의 변경·차수)` : ''}` : '')
        + (viaAward ? ` · 앞서 낙찰로 잡힌 공고(${x.noticeNo})의 계약` : '') + otherCorpNote(oc)
        + (late > G2B_LATE_NOTE ? ` · 등록 ${String(x.registered).slice(0, 10)}(계약일보다 ${late}일 늦게 — 계약 자체는 새 일이 아닐 수 있음)` : '') + g2bAheadNote(x)
        // 단가계약(관급 철근·전선 등 제3자단가)의 금액은 계약 기간 동안의 한도·추정일 수 있다 — 실제 납품액이 아니다
        + (/단가/.test(`${x.title ?? ''} ${x.method ?? ''}`) ? ' · 단가계약 — 금액은 한도·추정일 수 있음(실제 납품액 아님)' : '')
        + ' — 조달청 계약정보(원문: 나라장터 계약번호 조회)',
      check: tier === 'B' ? hint((x.companies ?? [])[0], ['납품', '계약']) : undefined });
  }
  // 공정위 심의안건(12-01): 출입처가 사건명에 든 의안이면 A(심의 전 — 결과 미정·엠바고 확인), 관련 기업만이면 C
  for (const a of ks?.ftcAgenda ?? []) {
    if (!a.isNew || !recent(a.firstSeen)) continue;
    for (const c of a.cases ?? []) {
      const named = (c.companies ?? []).length > 0;
      if (!named && !(c.related ?? []).length) continue;
      push(named ? 'A' : 'C', W['kr-signals'], { kind: '공정위 심의 예정', id: `${a.id}:${c.no}`, date: a.firstSeen, company: [...(c.companies ?? []), ...(c.related ?? [])].join('·'),
        fact: `공정위 ${a.kind} 심의 ${a.date}(의안 게시 ${a.posted}): ${c.no} ${c.name} — 심의 전(제재 여부·과징금 미정) · 공정위 기자단 엠바고 여부 대변인실 확인`,
        url: a.url, check: named ? hint(c.companies[0], ['공정위', agendaWord(c.name)], [], [agendaWord(c.name)]) : undefined });
    }
  }
  // 국민연금 의결권 행사(12-01): 출입처 안건에 반대가 있으면 A, 기권·중립·불행사가 있으면 B, 모두 찬성은 C(처음 본 날 기준)
  for (const x of ks?.npsVotes ?? []) {
    if (!x.isNew || !recent(x.firstSeen)) continue;   // 첫 실행(기준선)에 잡힌 옛 기록은 새 항목이 아니다
    if (npsLateDays(x)) continue;   // 12-02: 주총 30일 넘게 뒤 처음 본 옛 기록(목록 번호 재정렬로 더 읽은 쪽) — 새 항목 아님(overseas.mjs NPS_LATE_DAYS)
    const votes = x.votes ?? [];
    const against = votes.includes('반대');
    const odd = (x.agenda ?? []).filter((a) => a.vote !== '찬성');
    const tier = against ? 'A' : odd.length ? 'B' : 'C';
    const lead = odd[0];
    // 12-01: 처음 본 날이 주총일보다 앞이면 주총 전 공개(사전공시) — 표결 전에 알려진 표라 기사 가치가 다르다
    // 12-02: 처음 본 날은 한국 날짜 — UTC 앞 10자를 쓰면 09시 전에 본 것이 하루 앞으로 찍히고, 주총 당일 아침에 본 것이 '주총 전 공개'가 됐다
    const seen = kstSeenDay(x.firstSeen);
    const pre = seen && seen < String(x.meetingDate ?? '');
    push(tier, W['kr-signals'], { kind: '국민연금 의결권', id: x.id, date: x.firstSeen, company: (x.companies ?? []).join('·'),
      fact: `국민연금 의결권 행사: ${(x.companies ?? []).join('·')} ${x.meetingDate} ${x.kind} — ${lead ? `${lead.no} 「${lead.title}」 ${lead.vote}${lead.reason ? `(사유 '${lead.reason}')` : ''}${odd.length > 1 ? ` 외 ${odd.length - 1}건` : ''}` : `안건 ${(x.agenda ?? []).length}건 모두 찬성`} · 기금운용본부 공개 기록${pre ? `(주총 전 공개 — 처음 본 날 ${seen}, 주총 ${x.meetingDate})` : '(주총 뒤 게시가 많음)'}`,
      url: x.url, check: tier !== 'C' ? hint((x.companies ?? [])[0], ['국민연금', lead?.vote === '반대' ? '반대' : '의결권']) : undefined });
  }
  // 시·도 보도자료(울산·충남): 제목에 출입처 이름이면 B(지자체 발표 — 투자 규모는 회사 확인 전 지자체 주장), 투자·위기+업종 낱말만이면 C
  for (const x of ks?.province ?? []) {
    if (!(all || String(x.date ?? '') >= cutDay)) continue;
    const named = (x.companies ?? []).length;
    push(named ? 'B' : 'C', W['kr-signals'], { kind: `${x.site} 발표`, id: x.id, date: x.date, company: (x.companies ?? []).join('·') || x.site,
      fact: `${x.site} 보도자료${x.dept ? `(${x.dept})` : ''}: ${x.title}`, url: x.url, check: named ? hint(x.companies[0], [x.site.replace(/광역시|도$/, '')]) : undefined });
  }
  // 원자재 가격 기록(N일 만 최고·최저)은 반년(PRICE_B_DAYS) 넘은 것과 조회 범위 기록만 B, 그보다 짧은 기록은 C(11-22 기자 기준 '일반 통계 발제는 패스' —
  // 11-20 아연 111일 만·연 125일 만 최저가 B로 떴다. 시황 기사 소재이지 단독감이 아니다)
  const PRICE_B_DAYS = 180;
  const priceTier = (e) => {
    if (!/최고|최저/.test(e.signal ?? '')) return 'C';
    if (/조회 범위/.test(e.signal ?? '')) return 'B';
    const d = Number((/(\d+)일 만/.exec(e.text ?? '') ?? [])[1]);
    return Number.isFinite(d) && d >= PRICE_B_DAYS ? 'B' : 'C';
  };
  for (const e of ks?.events ?? []) {
    if (!recent(e.detectedAt)) continue;
    const tier = e.kind === '원자재 가격' ? priceTier(e) : 'B';
    push(tier, W['kr-signals'], { kind: e.kind === '원자재 가격' ? `원자재 ${e.signal}` : e.kind, id: e.id, date: e.detectedAt, company: e.company, fact: `${e.kind}: ${e.text}` });
  }

  const statGroups = new Map();
  for (const e of docs['kr-stats']?.events ?? []) {
    if (!recent(e.detectedAt)) continue;
    if (e.kind === '모델별 판매') {  // 현대차·기아 IR 엑셀: 끊김·공장 멈춤 A, 급감·급증·첫 판매·세대 교체 B(이유는 회사 확인)
      push(['A', 'B'].includes(e.tier) ? e.tier : 'C', W['kr-stats'], { kind: `판매 ${e.signal}`, id: e.id, date: e.detectedAt, company: e.company,
        fact: `모델별 판매: ${e.text}`, url: e.url, check: hint(e.company, [e.keyword ?? '판매', /급증|첫/.test(e.signal ?? '') ? '판매' : '감산']) });
      continue;
    }
    if (e.kind === '해외 신차 등록') {  // 12-18 영국 SMMT 브랜드별 월간 등록: 현대·기아 증감률 15% 이상이면 B(감시가 정한 등급), 아니면 C
      // 12-22 운영: 나라 이름이 사건 낱말이라 제목에 회사만 있고 본문에 '영국'·'판매'가 있는 기사(「1년 만에 뒤집혔다…中, 美·인도 빼곤
      // '현대차 텃밭' 잠식」)가 11월 영국 등록 -27.6%의 '관련 보도'가 됐다. 나라는 지명(places) — 질의를 좁히고 본문에만 있어도 되는 필수 낱말
      const land = e.keyword ?? '영국';
      push(['B', 'C'].includes(e.tier) ? e.tier : 'C', W['kr-stats'], { kind: `해외 등록 ${e.signal ?? ''}`.trim(), id: e.id, date: e.detectedAt, company: e.company,
        fact: `${e.kind}: ${e.text}`, url: e.url, check: hint(e.company, [land, '판매'], [land], [land]) });
      continue;
    }
    const record = /최고|최저/.test(e.signal ?? '');
    const tier = e.kind === '수입차 등록' ? (e.top ? 'B' : 'C') : record ? 'B' : 'C';
    // 같은 계열·같은 달의 월간 통계 신호는 한 줄(11-22 화면: 냉연강대 2026-10이 B '27개월 만 최고'와 C '6개월 연속 증가', 열연은 C 두 줄) — 아래에서 묶는다
    if (e.kind === '월간 통계' && e.series && e.period) {
      const k = `${e.series}|${e.period}`;
      if (!statGroups.has(k)) statGroups.set(k, []);
      statGroups.get(k).push({ e, tier });
      continue;
    }
    push(tier, W['kr-stats'], { kind: `${e.kind === '수입차 등록' ? '수입차' : '통계'} ${e.signal}`, id: e.id, date: e.detectedAt, company: e.company, fact: `${e.kind}: ${e.text}` });
  }
  // 등급이 높은 줄(최고·최저 B)을 앞에 두고 나머지 신호는 같은 줄 끝에 — id는 앞 줄 것(판정·처리 장부 그대로)
  // 같은 발표(생산자물가 2026-10 등)의 참고(C) 줄이 셋 이상이면 한 줄로(11-23 72시간 화면: 생산자물가 2026-10 '전년 대비 큰 변동' C가 열연·도금·철근·
  // 나동선·알루미늄·변압기·나프타·휘발유·경유·에틸렌·프로필렌·PE·PP·SBR·BR 15줄) — 품목마다 신호 한 토막, 하나씩은 kr_stats
  const statC = new Map();
  for (const list of statGroups.values()) {
    const sorted = [...list].sort((a, b) => (a.tier === 'B' ? 0 : 1) - (b.tier === 'B' ? 0 : 1));
    const [{ e, tier }] = sorted;
    const tails = sorted.slice(1).map((v) => String(v.e.text ?? '').split(' · ').slice(1).join(' · ')).filter(Boolean);
    // 12-01: 관세청 HS6 월별(kr_stats hs6-*) 기록은 품목 낱말로 자동 보도 대조 — 기사는 회사보다 품목('변압기 수출 사상 최대')으로 난다
    const hs6 = /^hs6-/.test(String(e.series)) && e.keyword;
    // 12-01: 광공업동향·철강 생산 '품목 + 재고량·생산량·수출량…' 기록(B)도 품목 낱말로 자동 보도 대조 — 「에틸렌 재고량 2016-01 이후 최고」·
    // 「나동선 재고량 37개월 만 최저」가 '대조 안 함'이었다(기사는 '에틸렌 재고 최대'처럼 품목 + 재고로 난다)
    const qty = !hs6 && tier === 'B' ? statQty(e.text) : null;
    const row = { kind: `통계 ${e.signal}`, id: e.id, date: e.detectedAt, company: e.company,
      fact: `${e.kind}: ${e.text}${tails.length ? ` · 같은 달 다른 신호: ${tails.join(' · ')}` : ''}`,
      ...(hs6 ? { check: hint(e.keyword, [/-import$/.test(e.series) ? '수입' : '수출']) } : qty ? { check: hint(qty.item, [qty.measure]) } : {}) };
    const fam = `${String(e.series).split('-')[0]}|${e.period}`;
    if (tier === 'C') { if (!statC.has(fam)) statC.set(fam, []); statC.get(fam).push({ e, row, tails }); } else push(tier, W['kr-stats'], row);
  }
  for (const list of statC.values()) {
    if (list.length < 3) { for (const { row } of list) push('C', W['kr-stats'], row); continue; }
    const head = list[0].e;
    // 계열 이름(text의 '<이름> <기간>' 앞부분)의 공통 앞말을 묶음 이름으로, 나머지를 품목으로 — 공통 앞말이 없으면(광공업동향 '나동선 생산량' 등) 계열 앞말 이름
    const words = list.map(({ e }) => String(e.text ?? '').split(` ${e.period}`)[0].split(' '));
    let k = 0;
    while (k < words[0].length - 1 && words.every((w) => w.length > k + 1 && w[k] === words[0][k])) k += 1;
    const FAM = { ppi: '생산자물가', xp: '수출물가(원화)', mp: '수입물가(원화)', steel: '철강 생산', mm: '광공업동향', us: '미국 수입(한국산)', hs6: '관세청 HS6 수출입' };
    const label = k ? words[0].slice(0, k).join(' ') : (FAM[String(head.series).split('-')[0]] ?? '같은 발표');
    const clean = (t) => String(t ?? '').replace(/전년 같은 달\([^)]*\) 대비 /, '전년비 ').replace(/^전년 같은 달 대비 /, '전년비 ');
    const bits = ({ e, tails }) => [String(e.text ?? '').split(' · ').slice(1).join(' · ') || e.signal, ...tails].map(clean).filter(Boolean).join(' / ');
    const companies = [...new Set(list.flatMap(({ e }) => String(e.company ?? '').split('·')).filter(Boolean))];
    push('C', W['kr-stats'], { kind: '월간 통계 묶음', id: `stlot:${head.id}`, date: head.detectedAt, company: companies.join('·'),
      fact: `월간 통계 ${label} ${head.period} 참고(C) ${list.length}개 품목: `
        + list.map((v, i) => `${words[i].slice(k).join(' ')} ${bits(v)}`).join(' · ') + ' — 하나씩은 kr_stats' });
  }

  const tr = docs['trade-remedy'];
  const listing = mergeListingLines(tr?.events ?? []);
  // EDIS 문서 저장본(판정 공고의 한국산 결과 itcOutcome은 문서를 다시 읽으면 붙는다 — 먼저 만든 이벤트에도 쓴다)
  const edisDoc = new Map((tr?.edis?.docs ?? []).map((d) => [String(d.id), d]));
  // 인도 DGTR: 사건 페이지를 읽었고(ok) 갈래가 절차 공지면 그 줄은 C. 같은 실행에 잡힌 나라 줄('Country: …', 주소가 목록 쪽)은
  // 그 실행의 사건 줄이 전부 절차 공지일 때만 같이 내린다(어느 사건의 나라 줄인지 알 수 없어서).
  const dgKind = (e) => { const c = /^in-dgtr/.test(e.pageId ?? '') ? tr?.dgtrCases?.[e.url] : null; return c?.status === 'ok' ? c.kind : null; };
  // 캐나다 CBSA(12-01 운영): 같은 사건·같은 실행에서 '새 문서'와 '사건 머리 바뀜'(Concludes → Concluded)이 두 줄로 나왔다 —
  // 같은 사건·같은 실행에 문서 이벤트가 있으면 머리 바뀜은 그 줄에 붙이고 따로 내지 않는다
  const cbsaCase = (e) => String(e.id ?? '').split(':').slice(0, 2).join(':');
  const cbsaState = new Map();
  const cbsaDoc = new Set();
  for (const e of tr?.events ?? []) {
    if (e?.pageId !== 'cbsa') continue;
    const k = `${cbsaCase(e)}|${e.detectedAt}`;
    if (String(e.id ?? '').includes(':state:')) cbsaState.set(k, e); else cbsaDoc.add(k);
  }
  const dgGroups = new Map();
  for (const e of tr?.events ?? []) {
    if (!/^in-dgtr/.test(e?.pageId ?? '')) continue;
    const k = `${e.pageId}|${e.detectedAt}`;
    const g = dgGroups.get(k) ?? { kinds: [], unread: 0 };
    if (tr?.dgtrCases?.[e.url]) { const kind = dgKind(e); if (kind) g.kinds.push(kind); else g.unread += 1; }
    dgGroups.set(k, g);
  }
  const dgtrProcedural = (e) => {
    if (!/^in-dgtr/.test(e.pageId ?? '')) return false;
    if (tr?.dgtrCases?.[e.url]) return dgKind(e) === 'procedural';
    const g = dgGroups.get(`${e.pageId}|${e.detectedAt}`);
    return !!g && !g.unread && g.kinds.length > 0 && g.kinds.every((k) => k === 'procedural');
  };
  for (const e0 of tr?.events ?? []) {
    if (!recent(e0.detectedAt) || e0.renumbered || e0.retracted) continue;  // 목록 일련번호만 밀린 재감지 · 수집기가 잘못 낸 것으로 표시한 이벤트(11-14 CBSA 옛 사건 9건)
    if (listing.drop.has(e0.id)) continue;                  // 같은 조사의 겹친 줄(제목 줄·상태 줄·나라 줄) — 남긴 한 줄에 합쳐 적는다
    const e = listing.merged.get(e0.id) ?? e0;
    if (e.pageId === 'ktc') {
      // 국내 무역위원회: 공식 변화(B)는 출입 업종 품목만. 보도자료는 이미 공개된 뉴스(C). 회사 이름은 누리집에 대개 없다.
      const fresh = e.tier === 'B' && ktcNewDumping(e);
      const typeNote = ktcType(e) === '덤핑' && !/덤핑/.test(`${e.label} ${e.text}`) ? ' · 덤핑 조사(누리집 조사 유형 코드 — 상세 유형은 아직 비어 있음)' : '';
      push(fresh ? 'A' : e.tier === 'B' ? 'B' : 'C', W['trade-remedy'], { kind: fresh ? '무역위 새 반덤핑 조사' : KTC_KIND[e.ktcKind] ?? '무역위원회', id: e.id, date: e.detectedAt,
        company: e.company ?? e.product ?? '', fact: `${e.label}: ${e.text}${typeNote}`
          + (fresh ? ' — 국내 생산자가 신청해야 열리는 조사. 신청인 이름은 누리집에 없음: 출입처가 이 품목을 만드는지·신청했는지 회사 확인' : '')
          // 품목 낱말이 나온 출입처 사업보고서(11-11, scripts/ktc_producers.py) — 신청인 확인 질문을 누구에게 먼저 할지
          + (fresh && docs['trade-remedy']?.ktc?.producers?.[e.id]?.line ? ` · ${docs['trade-remedy'].ktc.producers[e.id].line}` : ''), url: e.url,
        // 보도 대조: 회사 이름이 없어 품목 이름으로(ktcHint). (11-05~11-08 이 자리에 안내 글자를 넣어 두었더니 보도 대조가
        // 힌트를 객체로 읽다 멈췄다 — radar_press_check.py AttributeError, 7회 연속 실패. 힌트는 hint()가 만든 객체이거나 undefined만)
        // 판정 보도자료 첨부 PDF에 출입처가 신청인으로 적힌 것(11-11, ktc_watch.applicants_in) — 회사 이름으로 보도 대조
        check: e.company ? hint(String(e.company).split('·')[0], ['반덤핑', '무역위원회']) : ktcHint(e) });
      continue;
    }
    if (e.pageId === 'kita') {
      // 무역협회 대한 수입규제DB: 출입처 업체가 최신 단계(마진)에 나오면 A(새 사건)·B(진행), 출입 업종 품목 B·C, 미국은 관보 감시가 먼저라 한 단계 낮춤(수집기에서).
      const firms = e.companies ?? [];
      push(['A', 'B'].includes(e.tier) ? e.tier : 'C', W['trade-remedy'], { kind: e.kitaKind ?? '대한 수입규제', id: e.id, date: e.detectedAt,
        company: firms.join('·') || e.country, fact: `${e.kitaKind ?? '대한 수입규제'}(무역협회 DB): ${e.text}`, url: e.url,
        check: firms.length ? withSince(hint(firms[0], [e.country, '관세'], [e.country]), kitaDay(e)) : kitaHint(e) });
      continue;
    }
    if (e.pageId === 'edis') {
      // 미국 ITC 문서(EDIS): 한국산 청원·표지에 출입처가 든 337 제소장(A), 출입처 서면·지켜보는 337 결정·한국 조사 판정(B). 등급은 수집기.
      const firms = e.companies ?? [];
      const is337 = /^337-/.test(String(e.label).replace(/^USITC\s+/, ''));
      // 한국 조사 판정 공고(11-29): 위원회가 판정 날 EDIS에 올린 'Determinations' — 관보 고시(며칠 뒤)와 같은 판정 풀이·등급·보도 대조.
      // 701-525 용접 강관은 EDIS 11-23 · 관보 11-27이었고 그 사이 11-26 기사가 나왔다. 출입 업종 품목(한국어 이름이 있는 것)만
      const d0 = edisDoc.get(String(e.id).replace(/^edis:/, ''));
      const itcE = e.itcOutcome ?? d0?.itcOutcome;
      const caseTitle = String(d0?.investigationTitle ?? /사건 「([^」]+)」/.exec(String(e.text ?? ''))?.[1] ?? '').split(';')[0].trim();
      if (!is337 && itcE?.korea && caseTitle && productKo(caseTitle)) {
        const tierE = itcE.korea === '부정' || (itcE.korea === '긍정' && itcE.phase === '최종') ? 'A' : 'B';
        const filed = String(d0?.officialReceivedDate ?? /접수 (\d{4}\/\d{2}\/\d{2})/.exec(String(e.text ?? ''))?.[1] ?? '').slice(5, 10).replace('/', '-');
        push(tierE, W['trade-remedy'], { kind: '미국 ITC 피해 판정', ruling: true, id: e.id, date: e.detectedAt, company: firms.join('·') || '한국산',
          fact: `미국 ITC ${itcE.phase} 판정: ${caseTitle}; Determinations(EDIS 판정 공고${filed ? ` ${filed} 접수` : ''} — 관보 고시는 보통 며칠 뒤) — ${itcText(itcE)} · 원문 "${itcQuote(itcE.quote, 200)}"`,
          url: e.url, check: itcHint(firms[0], `${caseTitle}; Determinations`, itcE) });
        continue;
      }
      // 12-01: 관보 게재본(F.R. Notice of Determinations)인데 같은 조사의 판정 공고(Determinations)가 앞서 있으면 참고(C) — 수집기(#1314)는
      // 새 문서만 다시 매긴다. 701-525 용접 강관 관보 게재본(11-30 접수, 901988)이 #1314 전에 B로 저장돼 오늘의 레이더 B에 남았다(판정 공고 11-23, 기사 11-26)
      const frFirst = /^\s*F\.?\s*R\.?\s+Notice\b/i.test(String(d0?.documentTitle ?? '')) && [...edisDoc.values()].find((d) => d.investigationNumber === d0.investigationNumber
        && d.id !== d0.id && /^\s*Determinations?\s*$/i.test(String(d.documentTitle ?? '')) && String(d.officialReceivedDate ?? '') <= String(d0.officialReceivedDate ?? ''));
      push(frFirst ? 'C' : ['A', 'B'].includes(e.tier) ? e.tier : 'C', W['trade-remedy'], { kind: is337 ? '미국 ITC 337(특허) 문서' : '미국 ITC 무역구제 문서', id: e.id, date: e.detectedAt,
        company: firms.join('·') || '미국 ITC', fact: `${e.label}: ${e.text}${frFirst ? ` · 관보 게재본 — 앞선 판정 공고(${String(frFirst.officialReceivedDate).slice(5, 10).replace('/', '-')} 접수, 문서 ${frFirst.id})와 같은 판정` : ''}`, url: e.url,
        check: firms.length ? hint(firms[0], is337 ? ['ITC', '특허'] : ['ITC', '반덤핑']) : undefined });
      continue;
    }
    if (e.pageId === 'trafile') {
      // 영국 TRA 공개기록(11-13): 출입처·한국 정부가 낸 문서와 조사기관의 판단·쟁점 문서(A), 절차 문서·출입처 이름이 나온 다른 당사자 문서(B). 등급은 수집기.
      const firms = e.companies ?? [];
      // 보도 대조에 품목 낱말까지(11-19: 'AD0071 Hot-rolled steel plate' 최종 권고를 '포스코 영국 반덤핑'으로만 찾아 EU 베트남 냉연 기사가
      // '관련 보도 있음'으로 붙었다). 영문 품목 → 한국어 이름 둘('열연'·'후판')이면 둘 다 찾는다
      const pk = productKo(e.label);
      // 12-18: 한국 정부(산업부)가 낸 문서는 출입처 이름이 없어 회사 칸이 '영국'으로 떴다(radar_today A 「무역구제 · 영국」 — AD0092 S-PVC
      // MOTIR 제출) — '한국 정부'로 적고, 보도 대조도 산업부·정부 이름으로 한다(그동안 '대조 안 함')
      const gov = !firms.length && /한국 정부/.test(e.why ?? '');
      push(['A', 'B'].includes(e.tier) ? e.tier : 'C', W['trade-remedy'], { kind: '영국 TRA 공개기록 문서', named: /다른 당사자 문서에 출입처 이름/.test(e.why ?? ''), id: e.id, date: e.detectedAt,
        company: firms.join('·') || (gov ? '한국 정부' : '영국'), fact: `${e.label}: ${e.text} — ${e.why ?? ''}(당사자 주장 — 조사기관 판단 아님)`
          + (e.third ? ` · 다른 나라산 조사(${e.caseCountry || '?'}) — 출입처 해외 법인이 당사자, 한국산 조치 아님` : ''), url: e.url,
        check: firms.length ? hint(firms[0], ['영국', '반덤핑'], [], pk?.words ?? [], [], pk?.words ?? [])
          : gov ? hint('산업부', ['영국', '반덤핑'], [], pk?.words ?? [], [], pk?.words ?? [], ['산업통상부', '정부']) : undefined });
      continue;
    }
    if (e.pageId === 'cbsa') {
      // 캐나다 CBSA 사건 문서·시행 중 조치(11-14, cbsa_cases.py): 판정·개시·종결 문서와 출입처 이름이 든 것은 B, 일정·연장 같은 절차 문서는 C. 등급은 수집기.
      // 기자 11-14 22:36: 출입처 이름이 든 문서·수출자 표 변화는 A·'실적 있는 유형'으로. 직접 출입처만(효성중공업·일진전기 같은 '(관련)' 이름만 있으면 B), 일정·연장 문서는 출입처 이름이 있어도 B.
      const firms = e.companies ?? [];
      const ck = `${cbsaCase(e)}|${e.detectedAt}`;
      if (String(e.id ?? '').includes(':state:') && cbsaDoc.has(ck)) continue;
      const st = !String(e.id ?? '').includes(':state:') ? cbsaState.get(ck) : null;
      const stWhat = st ? ((String(st.text ?? '').match(/사건 머리 바뀜[^—]*/) ?? [])[0] ?? '').trim() : '';
      const stBit = stWhat ? ` · 같은 실행 ${stWhat}` : '';
      push(['A', 'B'].includes(e.tier) ? e.tier : 'C', W['trade-remedy'], { kind: '캐나다 CBSA 사건 문서', id: e.id, date: e.detectedAt,
        company: firms.join('·') || '캐나다', fact: `${e.label}: ${e.text}${stBit} — 문서 제목·날짜만 읽음(판정 내용·세율은 원문)`, url: e.url,
        check: firms.length ? hint(firms[0], ['캐나다', '반덤핑']) : undefined });
      continue;
    }
    if (e.pageId === 'citt') {
      // 캐나다 CITT 진행 사건 일정(11-15, citt_cases.py): 새 한국산 사건·결정 문서 나옴·결정 예정일 바뀜·진행 목록에서 빠짐은 B, 그 밖(질문서·공청회 날짜)은 C.
      // 표에 회사 이름이 없어 A는 없다. 등급은 수집기.
      push(e.tier === 'B' ? 'B' : 'C', W['trade-remedy'], { kind: '캐나다 CITT 일정', id: e.id, date: e.detectedAt, company: '캐나다',
        fact: `${e.label}: ${e.text} — 문서 이름·날짜만 읽음(결정 내용은 원문)`, url: e.url });
      continue;
    }
    if (e.pageId === 'au-epr') {
      // 호주 ATRC 진행 사건 공개기록(11-14, au_epr_cases.py). 기자 11-15 02:21: 캐나다 CBSA와 같은 규칙 — 직접 출입처 이름이 든 문서는 A
      // (연장·일정 같은 절차 문서는 B), 이름이 없으면 Report(SEF·종결 보고서 등)·새 사건·목록에서 빠짐만 B,
      // 그 밖(출입처 이름 없는 의견서·질문서, 공지 — TRN 목록 감시가 따로 알림 —, 단계·일정 바뀜)은 C. 등급은 수집기가 매긴다.
      const firms = e.companies ?? [];
      // 12-22 운영: 사건 698 'Final Report 698'(EPR 19번, B)은 제목에 회사 이름이 없어 보도 대조를 안 했다 — 같은 사건 TRN 공지는 사건 당사자(KG스틸)로
      // 대조한다(#2375). 이름 없는 B·A 문서는 사건 공개기록 문서 제목에 나온 출입처로 대조만 한다. 회사 칸·유형은 그대로(이름 든 문서만 실적 있는 유형)
      const caseFirms = firms.length || !['A', 'B'].includes(e.tier) ? [] : tr?.auEpr?.cases?.[(String(e.id ?? '').match(/^au-epr:(\d{3,4}):/) ?? [])[1]]?.companies ?? [];
      const caseNote = caseFirms.length ? ` · 이 문서 제목엔 출입처 이름 없음 — 사건 공개기록 문서 제목에 나온 출입처 ${caseFirms.join('·')}` : '';
      push(['A', 'B'].includes(e.tier) ? e.tier : 'C', W['trade-remedy'], { kind: '호주 ATRC 사건 공개기록', id: e.id, date: e.detectedAt,
        company: firms.join('·') || '호주', fact: `${e.label}: ${e.text}${caseNote} — 문서 제목·날짜만 읽음(내용은 원문 PDF)`, url: e.url,
        check: firms.length ? auCheck(firms[0]) : caseFirms.length ? auCheck(caseFirms[0]) : undefined });
      continue;
    }
    // repeats: 같은 줄이 목록 일련번호만 바뀌어 다시 잡힌 적 있음 → 이 첫 감지도 번호 이동일 수 있어 C(원문 개시일 확인)
    // 인도 DGTR 절차 공지뿐인 줄은 C(기자 11-14 22:36 — 11-14 새 줄 8건 중 7건이 이메일 주소 변경·질문서 기한 연장 같은 공지였다). 사건 페이지를 못 읽었으면 B 그대로
    // EU 쿼터(TARIC) 소진은 참고(C): 기자가 'EU 철강 쿼터 소진 같은 일반 통상 통계 발제는 패스'라고 여러 번 말했다(11-21까지 한국 전용 소진이 A로 떴다)
    // 호주 TRN 줄 끝 공지 날짜가 감지보다 30일 넘게 앞(11-23: 5월 공지가 11-17 '새 줄'로 B) → C, 날짜를 적는다
    const staleLine = staleNoticeLine(e);
    // 12-07: 출입처 업종(자동차·타이어·철강·비철·전력기기·전선·에너지·화학) 밖이 분명한 품목 — 종이·판지·세라믹 타일·목재·합판·설탕·밀가루 —
    // 은 참고(C). 12-07 월요일 화면: 인도네시아 KADI 「…Kertas Karton Dupleks(백판지)…한국산 반덤핑 부과」가 B에 올랐다
    const nonBeat = NON_BEAT_PRODUCT.test(String(e.text ?? '')) && !BEAT_PRODUCT.test(String(e.text ?? ''));
    const krOwn = koreaOwnMeasure(e);
    // 12-22: 호주 TRN 줄이 공개기록(EPR)이 지켜보는 사건이면 그 사건의 당사자(문서 제목의 출입처)로 보도를 대조한다 — 사업보고서 품목 낱말로 고른
    // 출입처(TRN 698 도금강판 줄은 '포스코')가 아니라 실제 당사자(KG스틸)로. au-epr 줄과 같은 낱말(호주·반덤핑)
    const trnCase = auTrnCase(e, tr?.auEpr);
    const krWto = koreaWtoRelay(e);   // 12-22: 한국이 당사자인 WTO 분쟁 소식을 전한 글 → C
    // 12-24 운영: 미국 관보 232조 줄 「Request for Comments: Section 232 … Batteries …, Extension of Comment Period」(이미 12-16 고시로 B에 뜬 배터리
    // 조사의 의견 마감 연장)가 '목록에 새로 보인 줄(새 조사인지는 원문의 개시일 확인)'로 B에 올랐다. 인도 DGTR 질문서 기한 연장 같은 절차 공지를
    // C로 둔 기자 결정(11-14)과 같이 참고(C)로, 새 조사가 아니라고 적는다
    const usExt = usCommentExtension(e);
    const lowLine = e.repeats || dgtrProcedural(e) || e.pageId === 'taric' || staleLine || nonBeat || krOwn || krWto || usExt;
    const init = lowLine ? null : foreignInitiation(e);
    const measure = lowLine || init ? null : foreignMeasure(e);
    if (measure) {
      push('A', W['trade-remedy'], { kind: `해외 조치 ${e.pageId}`, measure: true, id: e.id, date: e.detectedAt, company: e.country,
        fact: `${e.country ?? '해외'} 무역구제 기관이 한국산 ${measure.product}에 ${measure.kind === '부과' ? `${measure.duty} 부과 확정` : `${measure.duty} 부과 안 함`}(줄 날짜 ${measure.day}) — ${e.label}: ${lineText(e)}`
          + (foreignGloss(e.pageId, e.text) ? ` · ${foreignGloss(e.pageId, e.text)}` : '')
          + (tr?.listingProducers?.[e.id]?.line ? ` · ${tr.listingProducers[e.id].line}` : '')
          + ` (${measure.kind === '부과' ? '세율 범위·기간은 줄 글자 — 업체별 세율은 고시·최종 판정 보고서 원문' : '부과 안 함 사유·업체는 고시 원문'})`, url: e.url,
        check: hint(e.country, [measure.product, '반덤핑'], [], ['한국']) });
      continue;
    }
    if (init) {
      push('A', W['trade-remedy'], { kind: `해외 조사 ${e.pageId}`, initiation: true, id: e.id, date: e.detectedAt, company: e.country,
        fact: `${e.country ?? '해외'} 무역구제 기관이 한국산 ${init.product} 조사 개시${init.day ? `(줄 날짜 ${init.day})` : ''} — ${e.label}: ${lineText(e)}`
          + (foreignGloss(e.pageId, e.text) ? ` · ${foreignGloss(e.pageId, e.text)}` : '')
          + (tr?.listingProducers?.[e.id]?.line ? ` · ${tr.listingProducers[e.id].line}` : '')
          + ' (개시 고시·신청인·대상 업체는 원문 — 목록 줄만 읽음)', url: e.url,
        check: hint(e.country, [init.product, '반덤핑'], [], ['한국']) });
      continue;
    }
    push(lowLine ? 'C' : 'B', W['trade-remedy'], { kind: e.pageId === 'taric' ? 'EU 쿼터(TARIC)' : `해외 조사 ${e.pageId}`, id: e.id, date: e.detectedAt, company: e.country,
      // 해외 조사 목록(인도 DGTR 등)의 '새 줄'은 새 조사가 아닐 수 있다 — 11-14 확인: '페놀' 줄은 3-19 개시 조사에 절차 공지가 붙어 다시 뜬 것
      fact: `${e.label}: ${lineText(e)}${e.repeats ? ` — 목록 일련번호만 바뀌어 ${e.repeats}번 다시 잡힌 줄이라 이 감지도 번호 이동일 수 있음(원문 개시일 확인)` : e.pageId === 'taric' || tr?.dgtrCases?.[e.url]?.latest ? '' : trnCase ? ` — ${auTrnCaseNote(trnCase)}` : usExt ? ` — ${US_EXT_NOTE}` : ' — 목록에 새로 보인 줄(새 조사인지는 원문의 개시일 확인)'}`
        // 인도 DGTR: 사건 페이지 일정표에서 읽은 개시일·가장 최근 문서(dgtr_cases.py) — 읽었으면 위 '확인하라' 문구 대신 이것을 적는다
        + (/^in-dgtr/.test(e.pageId) && tr?.dgtrCases?.[e.url] ? ` · ${dgtrCaseNote(tr.dgtrCases[e.url])}` : '')
        + (/^in-dgtr/.test(e.pageId) && dgtrDocNote(tr?.dgtrCases?.[e.url]) ? ` · ${dgtrDocNote(tr.dgtrCases[e.url])}` : '')
        // 영문 품목 낱말이 나온 출입처 사업보고서(11-14, scripts/listing_producers.py) — 누구에게 먼저 물을지. 조사 대상 수출자라는 뜻이 아니다
        + (tr?.listingProducers?.[e.id]?.line ? ` · ${tr.listingProducers[e.id].line}` : '')
        // 베트남어·인도네시아어 줄은 아는 낱말만 짚는다(11-21, gloss.mjs) — 번역 아님
        + (foreignGloss(e.pageId, e.text) ? ` · ${foreignGloss(e.pageId, e.text)}` : '')
        + (staleLine ? ` · ${staleNoticeNote(staleLine)}` : '')
        + (nonBeat ? ' · 출입처 업종 밖 품목(종이·세라믹·목재·식품·항공기·드론·의약품)이라 참고' : '')
        + (krOwn ? ` · ${KOREA_OWN_NOTE}` : '')
        + (krWto ? ` · ${KOREA_WTO_NOTE}` : ''), url: e.url,
      // 12-06: 미국 관보 232조 줄은 보도 대조가 없었다('대조 안 함') — 폴리실리콘 온쇼어링 협정 신청 절차(12-08 게재, 사전 공개 12-04)는
      // 토요경제가 12-05 「…美, 폴리실리콘 관세 면제 8일 접수」로 썼다. 품목 낱말이 사업보고서에 나온 출입처(가장 많이 나온 곳)와 품목으로 대조한다
      // 12-06 오후: 다른 나라 무역구제 목록 줄(인도 DGTR·인도네시아 KADI 등)도 같은 출입처 단서가 붙으면 같은 방식으로 대조한다
      // (단독 데스크에 '안 함 — 검색 낱말을 정할 수 없어'로 남던 줄). EU 쿼터(TARIC)는 통계라 빼고, 단서가 없으면 예전처럼 대조하지 않는다
      check: e.pageId === 'taric' ? undefined : trnCase?.companies?.length ? auCheck(trnCase.companies[0]) : us232Check(tr?.listingProducers?.[e.id]) });
  }
  // 기사 준비(11-04): 레이더가 먼저 잡은 경쟁지 [단독] 5건 중 4건이 무역구제(철강금속신문) — 판정이 뜬 날 바로 쓸 수 있게
  // 다음 절차(미국 법정 기한)와 회사에 물을 것을 붙인다. 기한은 관보 게재일 기준 법정 기한이고, 관보 본문 날짜가 있으면 그 날짜가 우선.
  // 12-24: 다른 나라산 사건(제목에 한국 없음)에도 '부과 시 대미 수출 계획'(한국산 조치 전제)을 물었다 — 멕시코산 밴 트레일러 2026-26088.
  // 절차 안내는 그대로 두고, 판정 고시의 물을 것은 그 사건에서 출입처가 맡은 역할부터 묻는다(법원 판결 고시는 그 질문 그대로)
  const THIRD_COUNTRY_ASK = '회사: 이 사건에서 맡은 역할(수출자·모회사·소재 공급사·청원인) · 해외 법인·납품 물량에 미치는 영향 · 판정 대응(의견서·제소) 여부';
  const tradeReady = (x) => {
    const r = tradeReadyBase(x);
    return x.thirdCountry && r.ask && !/Court Decision|Not in Harmony/i.test(String(x.title ?? '')) ? { ...r, ask: THIRD_COUNTRY_ASK } : r;
  };
  const tradeReadyBase = (x) => {
    const t = String(x.title ?? '');
    const day = /^\d{4}-\d{2}-\d{2}/.test(String(x.date ?? '')) ? String(x.date).slice(0, 10) : null;
    if (!day) return {};
    const plus = (n) => new Date(Date.parse(`${day}T00:00:00Z`) + n * 86400000).toISOString().slice(5, 10);
    // 12-24 radar_today: 독일산 단조 유체 끝 블록 「Notice of Court Decision Not in Harmony with the Final Determination of Antidumping
    // Investigation; Notice of Amended Final Determination; Notice of Amended Order」(2026-26339)에 'ITC 최종 피해 판정은 상무부 최종 뒤
    // 45일 안 — 긍정이면 부과 명령'이 붙었다. 법원 판결을 따르는 상무부 고시는 원심 판정이 아니다(명령은 이미 있다 — ITC 절차·CIT 제소 기한과 무관)
    if (/Court Decision|Not in Harmony/i.test(t)) {
      return { next: `법원(CIT·CAFC) 판결을 따르는 상무부 고시(${day.slice(5)} 게재) — 새 판정이 아니라 ITC 피해 판정·CIT 제소 기한과 무관 · '수정 판정·수정 명령'이 함께 실렸으면 바뀐 세율과 적용 시점은 관보 본문 확인`,
        ask: '회사: 판결로 바뀐 세율과 환급·추가 정산 규모 · 상대측 항소 여부' };
    }
    const review = /administrative review/i.test(t);
    // 12-24: 원심 상계관세 판정 제목은 'Final Affirmative Countervailing Duty Determination' 꼴이라(멕시코산 밴 트레일러 2026-26088, A 항목)
    // 다음 절차가 비어 있었다 — 'Preliminary/Final Affirmative (Antidumping|Countervailing) Duty Determination'도 원심으로 본다
    const invest = /investigation|less[- ]than[- ]fair[- ]value|affirmative (?:preliminary|final) determination|(?:preliminary|final) affirmative (?:antidumping|countervailing)(?: duty)? determination/i.test(t) && !review;
    if (x.stage === '예비 판정' && review) {
      return { next: `연례 재심 최종 판정은 예비 게재(${day.slice(5)})부터 120일 안(${plus(120)}까지, 최대 180일 ${plus(180)}로 연장 가능) — 최종에서 세율이 바뀔 수 있음 · 의견서(사건 요지서) 마감은 관보 본문 날짜 확인`,
        ask: '회사: 최종 판정 전 의견서 제출 계획 · 이 세율로 확정될 때 대미 수출 물량·가격 대응 · 미국 현지 생산 대응 여부' };
    }
    if (x.stage === '최종 판정' && review) {
      return { next: `미국 국제무역법원(CIT) 제소 기한은 게재(${day.slice(5)})부터 30일(${plus(30)}) · 확정 세율로 수입 정산 지시는 보통 게재 15일 뒤(${plus(15)} 무렵)`,
        ask: '회사: CIT 제소 여부(기한 안) · 확정 세율로 정산될 관세 규모(예치금 대비) · 다음 연례 재심 요청 여부' };
    }
    if (x.stage === '예비 판정' && invest) {
      return { next: `원심 최종 판정은 예비 게재(${day.slice(5)})부터 75일 안(${plus(75)}, 연기 시 135일 ${plus(135)}) → 그 뒤 ITC 최종 피해 판정`,
        ask: '회사: 예비 세율 현금 예치 영향 · 최종 판정 전 대응(검증 실사·의견서) · 대미 수출 계약 조정' };
    }
    if (x.stage === '최종 판정' && invest) {
      return { next: `ITC 최종 피해 판정은 상무부 최종(${day.slice(5)}) 뒤 보통 45일 안(${plus(45)} 무렵) — 긍정이면 부과 명령`,
        ask: '회사: ITC 최종 판정 대응 · 부과 시 대미 수출 계획 · CIT 제소 검토' };
    }
    return {};
  };
  const frBase = baselineOf(tr?.federalRegister ?? []);
  // 게재 전 문서(11-15): 관보는 다음 호 문서를 게재 전에 공개한다(사전 공개본 — 게재 전 영업일 08:45 미 동부). 게재일이 오늘 뒤면 그렇게 적는다
  const todayK = new Date(now + 9 * 3600000).toISOString().slice(0, 10);
  const aheadOf = (x) => (String(x.date ?? '') > todayK ? `(게재 예정 ${String(x.date).slice(5)}${x.pi ? ' · 사전 공개본' : ' · 게재 전 공개'})` : '');
  // ITC 고시에는 회사 이름이 거의 없다 — 같은 품목의 상무부 고시에 나온 출입처를 빌려 쓴다(유정용 강관 → 세아제강·현대제철)
  const byProduct = new Map();
  for (const y of tr?.federalRegister ?? []) {
    const n = (y.named ?? []).map((v) => v.company);
    if (n.length && !/International Trade Commission/.test(y.agency ?? '')) byProduct.set(productOf(y.title), [...new Set([...(byProduct.get(productOf(y.title)) ?? []), ...n])]);
  }
  for (const x of tr?.federalRegister ?? []) {
    if (!fresh(x, frBase, 'date')) continue;
    const itc = x.itcOutcome;
    if (itc?.korea && x.beatProduct) {
      // 한국산 철폐·종결·최종 부과는 A, 일몰 유지·예비 계속·섞임은 B(09-29 유정용 강관 일몰 재심: 한국산 반덤핑 유지)
      const linked = (x.named ?? []).map((n) => n.company);
      const who = linked.length ? linked : byProduct.get(productOf(x.title)) ?? [];
      const tierI = itc.korea === '부정' || (itc.korea === '긍정' && itc.phase === '최종') ? 'A' : 'B';
      push(tierI, W['trade-remedy'], { kind: '미국 ITC 피해 판정', ruling: true, id: x.id, date: x.date, company: who.join('·') || '한국산',
        fact: `미국 ITC${aheadOf(x)} ${itc.phase} 판정: ${x.title} — ${itcText(itc)}${who.length && !linked.length ? ` · 같은 품목 상무부 고시의 출입처: ${who.join('·')}` : ''} · 원문 "${itcQuote(itc.quote, 200)}"`,
        // 11-27: 출입처 이름이 없는 판정(「Welded Line Pipe From South Korea and Turkey; Determinations」 일몰 재심 유지)은 '검색 낱말을 정할 수 없어'
        // 자동 대조를 안 했다 — 품목 한국어 이름(강관)을 주어로, 기사 제목의 '한국'(韓)을 필수로 찾는다(일본·태국 무역구제 공고와 같은 꼴)
        url: x.url, check: itcHint(who[0], x.title, itc) });
      continue;
    }
    // 12-08: 상무부 일몰 재심 끝 공고 — 「Welded Line Pipe from the Republic of Korea and … Türkiye: Continuation of Antidumping Duty Orders」(12-08 게재 예정)가
    // 출입처 이름이 없어 C '미국 관보 기타'였다. 명령 계속(5년 더)은 B, 철폐는 A. 이름은 같은 품목 상무부 고시의 출입처를 빌린다(ITC 판정과 같은 방식)
    // 12-12: ITC 판정 사전 공개본 제목에 본문 첫 문단이 붙어 'that revocation of the countervailing duty order on … India and the
    // antidumping duty orders on … South Korea would be likely to lead …'(유지 판정)이 '한국산 상계관세 명령 철폐'(A)로 나갔다 —
    // 상무부 공고 제목의 ': Continuation of … Orders' 꼴만, ITC 판정(; Determinations)은 빼고 본다
    const sunsetEnd = /:\s*(?:Continuation|Revocation) of (?:the )?(?:Antidumping|Countervailing)(?: Duty)? Orders?\b/i.exec(String(x.title ?? ''));
    if (sunsetEnd && !/;\s*Determinations?\b/i.test(String(x.title ?? '')) && x.koreaInTitle && x.beatProduct && !(x.named ?? []).length) {
      const revoke = /Revocation/i.test(sunsetEnd[0]);
      const duty = /Countervailing/i.test(sunsetEnd[0]) ? '상계관세' : '반덤핑';
      const who = byProduct.get(productOf(x.title)) ?? [];
      push(revoke ? 'A' : 'B', W['trade-remedy'], { kind: '미국 관보 일몰 재심 끝', ruling: true, id: x.id, date: x.date, company: who.join('·') || '한국산',
        fact: `미국 관보${aheadOf(x)} 일몰 재심 끝: ${x.title} — 한국산 ${duty} 명령 ${revoke ? '철폐' : '5년 더 유지(계속)'}${who.length ? ` · 같은 품목 상무부 고시의 출입처: ${who.join('·')}` : ''}`
          + ' (상무부·ITC 일몰 판정 뒤 공고 — 세율은 직전 판정 그대로, 대상 업체는 원문)', url: x.url, check: sunsetHint(who[0], x.title, revoke, duty) });
      continue;
    }
    // 12-07: 세율 표에 직접 줄이 있는 회사(개별 조사)를 앞에 — 유정용 강관 예비는 '현대제철·세아제강' 순이라 보도 대조가 '현대제철 관세'로 돌았다
    // (현대제철은 비선정 부록의 현대스틸파이프 승계 표기, 세아제강이 세율 표 0.00%). 같은 칸 안은 원래 순서
    const viaRank = (c) => (x.rateTable?.rates?.[c]?.via === '표' ? 0 : x.rateTable?.rates?.[c] ? 1 : 2);
    const names = (x.named ?? []).map((n) => n.company).sort((a, b) => viaRank(a) - viaRank(b));
    // An unusual topic in the decision-memo appendix of a notice naming a beat company is the story (10-09 열연 'Workplace Nursery' → 10-23 [단독]).
    const odd = names.length ? (x.memoUnusual ?? []) : [];
    const gl = odd.length ? memoGloss(odd[0]) : null;
    const memo = odd.length ? ` · 결정문 목차에 흔치 않은 항목(관보 부록 원문): "${String(odd[0]).slice(0, 160)}"${gl ? `(풀이: ${gl})` : ''}${odd.length > 1 ? ` 외 ${odd.length - 1}` : ''}`
      : (x.memoNamed ?? []).length ? ` · 결정문 목차에 출입처: "${String(x.memoNamed[0]).slice(0, 120)}"` : '';
    // 출입처 세율이 같은 사건 직전 판정보다 5%p 넘게 바뀌거나 0.5% 미만↔2% 이상(12-19 — 5%에서 낮춤, 송유관 4.55%→0% 단독)(새 조사는 처음 5% 이상)이면 A(10-08 도금강판 0%→23.40% → 10-30 [단독])
    const changed = x.rateChange ?? [];
    const rates = names.length || changed.length ? rateText(x) : '';
    const kind = changed.length ? '미국 관보 세율 변화' : odd.length ? '미국 관보 결정문 목차' : '미국 관보';
    const who = changed.length ? changed.map((c) => c.company) : names;
    const frTier = odd.length || changed.length ? 'A' : names.length ? 'B' : 'C';
    push(frTier, W['trade-remedy'], { kind, ruling: Boolean(x.rateTable), id: x.id, date: x.date, company: [...new Set([...who, ...names])].join('·'),
      // 정정 고시(11-15)는 본문에 회사 이름이 없다 — 이름은 정정 대상 판정의 세율 표에서 온 것이라고 밝히고 정정 문장을 그대로 붙인다
      // 12-07 다른 나라산 사건(제목에 한국 없음) 본문에 출입처 이름이 나온 고시 — 한국산 조치가 아니라고 밝힌다.
      // 12-24: 해외 법인만 나오는 게 아니다 — 멕시코산 밴 트레일러 상계관세 최종(2026-26088)은 현대제철 본사를 현대트랜스리드와 한 '국제 컨소시엄'으로 볼지가
      // 쟁점이었는데 '출입처(해외 법인) 이름'으로 적었다. 본사인지 해외 법인인지는 원문에서 가린다.
      // 역할은 고시마다 다르다(말레이시아 태양광 행정재심의 수출자, 인도·인니·라오스 태양광 ITC 판정의 청원인 Hanwha Q CELLS USA)
      fact: `미국 관보${aheadOf(x)} ${frStage(x)}: ${x.title}${changed.length ? ` — 세율 크게 바뀜: ${rateChangeText(x)}` : ''}${names.length ? ` — ${x.namedVia ?? '본문'}에 ${names.join('·')}` : ''}${x.thirdCountry ? ' (제목에 한국 없음 — 다른 나라산 사건 본문에 출입처 이름: 해외 법인인지 본사인지, 수출자·청원인·소재 공급사 등 역할은 원문 확인, 한국산 조치 아님)' : ''}${rates}${memo}${x.correction?.quote ? ` · 정정 문장(원문): "${String(x.correction.quote).slice(0, 260)}"` : ''}`, url: x.url,
      ...(frTier === 'A' || (frTier === 'B' && x.rateTable) ? { ...tradeReady(x), point: tradePoint(x) || undefined } : {}),
      // 보도 대조는 품목 낱말까지(11-05 강관 최종이 '현대제철 관세' 일반 기사로 '관련 보도 있음'이 됐다) — 품목이 없는 기사는 약한 근거로만 남는다
      // 12-08: 같은 고시의 다른 한국 업체(rateTable.peers — 일진제강 등) 이름으로 쓴 기사도 같은 판정의 보도로 잡는다(aka)
      check: frCheck(hint(who[0], ['관세', changed.length ? (x.rateTable?.kind === '상계관세' ? '상계관세' : '반덤핑') : odd.length ? '보조금' : '판정'], [], productKo(x.title)?.words ?? [], [], productKo(x.title)?.words ?? [],
        x.rateTable?.peers ?? []), x.title) });
  }

  const lit = docs['us-litigation'];
  const litBase = baselineOf(lit?.cases ?? []);
  for (const x of lit?.cases ?? []) {
    if (!fresh(x, litBase, 'dateFiled')) continue;
    const tier = x.priority <= 1 ? 'A' : x.priority === 2 ? 'B' : 'C';
    const sus = citSuspectText(citSuspects(x, tr?.federalRegister));
    // 앞선 접수(짧게)를 다툰 판정 후보(긴 관보 제목) 앞에 — 단독 데스크가 글을 420자에서 자른다
    const prior = citPriorShort(citPriorCases(x, lit.cases));
    const what = (x.summary ? `${x.summary} 「${x.caseName}」` : `${x.category} · ${x.role}: ${x.court ?? x.courtId} 「${x.caseName}」 접수`) + (prior ? ` · ${prior}` : '') + (sus ? ` · ${sus}` : '');
    push(tier, W['us-litigation'], { kind: x.category ?? '소송', id: x.id, date: x.dateFiled, company: (x.beat ?? []).join('·'), fact: what, url: x.url, check: caseHint(x) });
  }
  // Rulings of the trade court / Federal Circuit in a beat party's case are the news itself (POSCO CIT 10-27 → [단독] 10-28).
  const opBase = baselineOf(lit?.opinions ?? []);
  for (const x of lit?.opinions ?? []) {
    if (!fresh(x, opBase, 'dateFiled')) continue;
    const h = x.holding ? ` — 요지(원문) "${x.holding.length > 140 ? `${x.holding.slice(0, 140).trimEnd()}…` : x.holding}"${x.holdingKo ? ` (풀이: ${x.holdingKo})` : ''}` : ' — 요지 미추출(판결문 확인)';
    push('A', W['us-litigation'], { kind: '미국 법원 판결', id: x.id, aka: opinionAka(x), date: x.dateFiled, company: (x.beat ?? []).join('·'),
      fact: `${x.courtId === 'cit' ? '국제무역법원' : '연방순회항소법원'} 판결 「${x.caseName}」(${(x.beat ?? []).join('·')} ${x.role})${h}${x.reading ? ` · ${x.reading}` : ''}`, url: x.url,
      check: opinionHint(x) });
  }
  // 12-07 미국 파산 사건 문서 속 출입처(당사자 아님): 대형 무담보 채권자 명단·신청서 대목 A, 채권자·재산 목록·계약·매각·채권 신고 B, 그 밖 C.
  // 2018-10 ATD 11장 신청서 30대 무담보 채권자 명단의 넥센·한국·금호타이어 미국 법인 유형. 금액·거래 관계는 원문·회사 확인 전
  const bkBase = baselineOf(lit?.bankruptcy ?? []);
  for (const x of lit?.bankruptcy ?? []) {
    if (!fresh(x, bkBase, 'latest')) continue;
    const d = (x.docs ?? [])[0] ?? {};
    const quote = (d.quotes ?? [])[0]?.text;
    push(x.tier ?? 'C', W['us-litigation'], { kind: `미국 파산 사건 문서(${x.kind ?? '문서'})`, id: x.id, date: x.latest ?? x.dateFiled, company: (x.beat ?? []).join('·'),
      fact: `「${x.debtor}」 ${x.chapter ? `${x.chapter}장 ` : ''}파산 사건(${x.court ?? x.courtId} ${x.docketNumber ?? ''}, ${x.dateFiled} 접수) 문서 「${String(d.desc ?? '').slice(0, 70)}」에 ${(x.beat ?? []).join('·')} 미국 법인 이름`
        + `${quote ? ` — 대목(원문) "${String(quote).slice(0, 180)}"` : ''} · 채권 금액·거래 관계 미확인`,
      url: x.url, check: x.tier === 'C' ? undefined : hint((x.beat ?? [])[0], ['파산', '미국'], ['미국']) });
  }
  // 12-07 출자 법인 미국 파산(본이름 일치): 출입처 정기보고서 출자 법인 = 파산 법원 채무자 본이름 — A(같은 법인인지는 신청서로 확인 전).
  // 영국 엔비직스 법정관리(현대모비스 출자)를 놓친 일의 미국판
  const ibBase = baselineOf(lit?.investeeBankruptcy ?? []);
  for (const x of lit?.investeeBankruptcy ?? []) {
    if (!fresh(x, ibBase, 'dateFiled')) continue;
    const h = (x.holders ?? [])[0] ?? {};
    push('A', W['us-litigation'], { kind: '출자 법인 미국 파산 신청', id: x.id, date: x.dateFiled, company: [...new Set((x.holders ?? []).map((y) => y.company).filter(Boolean))].join('·'),
      fact: `출자 법인 「${h.raw ?? x.investee}」과 본이름이 같은 「${x.debtor}」 ${x.chapter ? `${x.chapter}장 ` : ''}파산 신청(${x.court ?? x.courtId} ${x.docketNumber ?? ''}, ${x.dateFiled} 접수)`
        + ` · ${h.company ?? '?'} 출자${h.stake ? ` 지분 ${h.stake}%` : ''}${h.book ? ` · 장부가 ${h.book}` : ''}${h.report ? `(${h.report})` : ''} — 같은 법인인지·손상 영향 미확인`,
      url: x.url, check: hint(h.company, ['파산', '미국'], ['미국']) });
  }
  // 12-18 진행 중인 주요 소송의 새 기록(tracked_cases.py — 도난 소송 MDL 3052·대법원 상고 26-661): 합의·승인·판결·대법원 회의 배정은 A.
  // 미국 소송 감시는 새 사건만 찾아, 12-02 「美 지방정부 28곳과 도난 소송 합의」·12-17 「내달 8일 대법원 심의」를 놓쳤다
  for (const c of lit?.tracked?.cases ?? []) {
    for (const e of c.entries ?? []) {
      if ((e.baseline || !e.isNew) && !all) continue;
      if (!recent(e.firstSeen) && !(all || String(e.date ?? '') >= cutDay)) continue;
      push(e.tier ?? 'B', W['us-litigation'], { kind: c.source === 'scotus' ? '미국 대법원 사건 기록' : '주요 소송 새 기록', id: e.id, date: e.date, company: (c.beat ?? []).join('·'),
        fact: `${c.label} — ${e.date}${e.number ? ` 기록 ${e.number}번` : ''} 「${clipAt(e.text, 220)}」`
          + `${e.conference ? ` · 대법원 회의 ${e.conference}(상고 심리 여부를 정하는 비공개 회의 — 결과는 회의 뒤 명령 목록)` : ''} — 원문 확인·회사 입장 확인`,
        url: c.url, check: e.tier === 'C' ? undefined : hint((c.beat ?? [])[0], c.checkTerms ?? ['소송']) });
    }
  }
  const itcBase = baselineOf(lit?.itc ?? []);
  for (const x of lit?.itc ?? []) {
    if (fresh(x, itcBase, 'date')) push('A', W['us-litigation'], { kind: 'ITC 337조', id: x.id, date: x.date, company: (x.named ?? []).map((n) => n.company).join('·'), fact: `ITC 337조 ${x.stage}: ${x.title}`, url: x.url,
      check: hint((x.named ?? [])[0]?.company, ['ITC', '특허침해']) });
  }

  // US recalls (NHTSA full file): Korean brands, GM Korea models, Korean tires and Korean supplier names are direct (A from 1,000 cars);
  // imports alone are B from 10,000 cars, smaller ones C. Park-outside / do-not-drive advisories keep the higher tier.
  const ur = docs['us-recalls'];
  const urBase = baselineOf(ur?.recalls ?? []);
  for (const x of ur?.recalls ?? []) {
    if (!fresh(x, urBase, 'received')) continue;
    const why = x.why ?? [];
    const direct = why.some((w) => ['현대차', '기아', '한국GM'].includes(w.beat) || w.role === '타이어 제조사' || String(w.role).startsWith('부품'));
    const lead = why.find((w) => String(w.role).startsWith('부품')) ?? why[0] ?? {};
    const brand = why.find((w) => String(w.role).startsWith('제조사'))?.name;
    const roles = why.map((w) => `${partyLabel(w.name)}(${w.role})`).join('·');
    // 대상 대수: 출입처 직접 리콜도 1,000대 미만은 B, 수입 브랜드만 걸린 리콜은 1만 대 미만이면 참고(C) — 실외 주차·운행 중지 권고는 그대로 올린다
    // (10-31 운영: 현대차 24대·17대 리콜이 A, BMW 45대 리콜이 B '관련 보도 있음'(다른 BMW 리콜 기사)으로 떴다).
    const n = Number(x.affected ?? 0);
    const urgent = x.parkOutside || x.doNotDrive;
    // 수입 브랜드만 걸린 리콜의 차종이 모두 12년 넘은 연식이면 10만 대 이상만 B(11-22 운영: 혼다 S2000 2004~2005년형 16,387대가 B).
    // 2012~2013년형 81만 대 Takata 리콜(26V765)처럼 큰 리콜은 그대로 B.
    const newestMY = Math.max(0, ...[...String(x.models ?? '').matchAll(/(?<!\d)((?:19|20)\d{2})(?!\d)/g)].map((m) => Number(m[1])));
    const oldOnly = newestMY > 0 && newestMY < new Date(Date.parse(String(x.received ?? '')) || Date.now()).getUTCFullYear() - 12;
    const tier = direct ? (n >= 1000 || urgent ? 'A' : 'B') : ((oldOnly ? n >= 100000 : n >= 10000) || urgent ? 'B' : 'C');
    push(tier, W['us-recalls'], { kind: 'NHTSA 리콜', id: x.id, date: x.received, company: [...new Set(why.map((w) => partyLabel(w.name)))].join('·'),
      fact: `미국 리콜 ${x.campaign} 접수 ${x.received} · ${x.modelsByMake ?? x.models} · ${x.component} · 대상 ${Number(x.affected ?? 0).toLocaleString('en-US')}대${x.parkOutside ? ' · 실외 주차 권고' : ''} — ${roles}${x.supplierBox ? ` · 원보고서 공급사 칸: ${supplierBoxText(x.supplierBox).slice(0, 80)}` : ''}`,
      url: x.url, check: tier === 'C' ? undefined : usRecallHint(x, why) });
  }
  // 결함 신고 급증 보도 대조는 부품 낱말로(11-23: 기아 텔루라이드 '와이퍼·시야' 신고 9건 급증이 「원고 측 "엔진오일 누출 결함…"」 기사로 '관련 보도 있음'이 됐다 —
  // 차명+'리콜'(결함)로만 찾으면 같은 차종의 다른 결함 기사가 붙는다). 첫 부품의 NHTSA 분류를 기사 낱말로, 모르는 분류면 예전대로 '리콜'
  const COMPLAINT_WORD = [[/WIPER/, '와이퍼'], [/VISIBILITY/, '시야'], [/AIR ?BAG/, '에어백'], [/SEAT ?BELT/, '안전벨트'], [/FORWARD COLLISION/, '전방충돌'], [/LANE/, '차로'],
    [/BACK ?OVER/, '후방카메라'], [/STABILITY/, '자세제어'], [/SPEED CONTROL/, '크루즈'], [/ENGINE/, '엔진'], [/ELECTRICAL/, '전기장치'], [/POWER ?TRAIN/, '변속기'],
    [/STEERING/, '조향'], [/BRAKE/, '브레이크'], [/FUEL/, '연료'], [/SEAT/, '시트'], [/SUSPENSION/, '서스펜션'], [/LATCH|LOCK/, '도어'], [/LIGHTING/, '램프'],
    [/WHEEL/, '휠'], [/STRUCTURE/, '차체']];
  // NHTSA 신고 분류 'VISIBILITY/WIPER'는 앞유리·선루프 유리·와이퍼·김서림을 한데 묶는다 — 11-23 기아 텔루라이드 급증 9건의 신고 발췌는
  // 앞유리 금(windshield cracked)·머리 위 '쾅' 소리·중앙 화면 고장이었는데 낱말은 '와이퍼'였다. 신고 발췌 글로 고르고, 단서가 없으면 예전대로 와이퍼
  const VIS_WORD = [[/sun ?roof|moon ?roof|panoramic/i, '선루프'], [/windshield|wind shield|glass|cracked|shatter/i, '앞유리'], [/wiper/i, '와이퍼'], [/defrost|defog/i, '시야']];
  const complaintWord = (parts, samples = []) => {
    const c = String((parts ?? [])[0]?.component ?? '').toUpperCase();
    if (/VISIBILITY/.test(c)) {
      const text = (samples ?? []).map((m) => String(m?.text ?? '')).join(' \n ');
      const hit = VIS_WORD.map(([re, w]) => [w, (text.match(new RegExp(re.source, 'gi')) ?? []).length]).filter(([, n]) => n > 0).sort((a, b) => b[1] - a[1])[0];
      if (hit) return hit[0];
    }
    return (COMPLAINT_WORD.find(([re]) => re.test(c)) ?? [])[1];
  };
  const odiHint = (x) => {
    // 다른 제조사 조사에 함께 적힌 차종(minorShare)·제조사가 여럿인 조사는 차명과 회사를 짝짓지 못한다 — 예전대로
    const who = (x.why ?? [])[0]?.name, models = usRecallModels(x.models);
    if (!models.length || x.minorShare || new Set((x.why ?? []).map((w) => w.name)).size > 1) return hint(who, ['미국', '조사'], ['미국'], ['미국']);
    return hint(who, [models[0], complaintWord([{ component: x.component }]) ?? '조사'], [models[0]], models);
  };
  // NHTSA defect investigations (ODI) on beat cars or naming a Korean supplier: opened on 현대·기아·한국GM 차종 A, closed B.
  const invBase = baselineOf(ur?.investigations ?? []);
  for (const x of ur?.investigations ?? []) {
    if (!fresh(x, invBase, x.closed ? 'closed' : 'opened') && !(x.changedAt && recent(x.changedAt))) continue;
    const who = [...new Set((x.why ?? []).map((w) => w.name))].join('·');
    push(x.tier ?? 'B', W['us-recalls'], { kind: `NHTSA 결함조사 ${x.kind}`, id: x.id, date: x.closed ?? x.opened, company: who,
      fact: `미국 NHTSA ${x.type} ${x.action} ${x.kind} · ${x.models} · ${x.component} · 「${x.subject}」 · 개시 ${x.opened}${x.closed ? ` · 종결 ${x.closed}` : ''}${(x.recallCampaigns ?? []).length ? ` · 연결 리콜 ${x.recallCampaigns.join(',')}` : ''}`
        + `${x.minorShare ? ` · 현대·기아·한국GM 차종은 조사 대상 ${x.minorShare.split('/')[1]}줄 중 ${x.minorShare.split('/')[0]}줄(다른 제조사 조사에 함께 적힘)` : ''} — 조사 개시는 결함 확정 아님`,
      // 12-22: '미국'은 지명으로(질의만 좁히고 본문 필수 낱말로) — 사건 낱말로 두면 제목에 회사, 본문에 '미국'·'조사'(관세 조사 등)만 있는
      // 기사도 결함조사 보도가 된다(영국 신차 등록·홍콩 BAIC 공시에서 같은 식으로 잘못 붙음)
      // 12-24: 차종을 읽으면 차명과 부품 낱말로 찾는다 — DP26017(KIA SELTOS · POWER TRAIN, IVT 고장)을 "기아 미국 조사"로 찾아 「기아, 美 고객 만족도…
      // JD파워 판매 조사 첫 1위」 같은 기사만 걸렸다. 차명은 지명처럼(질의·필수 낱말로만) 두어 차명만 든 다른 기사('셀토스 올해의 차')는 근거로 치지 않는다
      url: x.url, check: x.tier === 'C' ? undefined : odiHint(x) });
  }

  // 미국 소비자 결함 신고 급증(리콜·조사 전 단계): 출입처 차종의 부품별 최근 28일 신고가 앞 24주 평균의 2.5배 넘게 튄 것 B,
  // 같은 부품 리콜이 60일 안에 있으면 C. 신고는 소비자가 낸 것이라 A로 올리지 않는다(수집기 nhtsa_complaints.py).
  for (const x of ur?.complaints?.spikes ?? []) {
    if (!x.active || !recent(x.firstSeen)) continue;
    const models = usRecallModels(x.model);
    const parts = (x.parts ?? []).map((p) => `${p.component} ${p.recent}건(평소 28일 ${p.baselinePer28})`).join(', ');
    const harm = [x.fire && `화재 ${x.fire}`, x.crash && `충돌 ${x.crash}`, x.injured && `부상 ${x.injured}`, x.deaths && `사망 ${x.deaths}`].filter(Boolean).join('·');
    const recall = (x.sameComponentRecall ?? []).length ? ` · 같은 부품 리콜 ${x.sameComponentRecall.join(',')} 뒤 신고일 수 있음` : '';
    const tierX = complaintTier(x);
    const catchall = complaintCatchallOnly(x) && x.tier !== 'C' ? " · '모름·기타' 칸만 튐(서로 다른 불만이 섞이는 칸 — 참고)" : '';
    push(tierX, W['us-recalls'], { kind: '미국 결함 신고 급증', id: `${x.id}:${String(x.firstSeen).slice(0, 10)}`, date: x.firstSeen, company: x.brand,
      fact: `미국 소비자 결함 신고 급증 · ${x.brand} ${x.model}(연식 ${x.years}) · 최근 28일(${(x.window ?? []).join('~')}) 신고 ${x.complaints}건${x.duplicates ? `(같은 글 거듭 낸 ${x.duplicates}건은 한 건으로)` : ''} · ${parts}${harm ? ` · ${harm}` : ''}${recall}${catchall} — 소비자 신고라 결함 확정 아님, 국내 판매 차종 해당 여부는 회사 확인`,
      url: x.url, check: tierX === 'C' ? undefined : (models.length ? hint(x.brand, [models[0], complaintWord(x.parts, x.samples) ?? '리콜'], [models[0]], models) : hint(x.brand, [complaintWord(x.parts, x.samples) ?? '리콜', '미국'])) });
  }

  // 미국 제조사 통신(nhtsa_tsbs.py, 캠페인 단위). 11-12 기자 결정(한 단계 내림): 동력계통 보증 연장 B(예전 A), 그 밖 보증 연장·서비스 캠페인·
  // 보증 프로그램 C(예전 B), 캠페인이 아닌 서비스 공지의 안전 낱말 통신 B 그대로, 나머지·재통지 C.
  // 딜러용 통신이라 리콜·결함 인정이 아니다 — 국내 무상수리 여부는 회사 확인.
  const tsItems = ur?.tsbs?.items ?? [];
  const tsBase = baselineOf(tsItems);
  // 같은 주제 통신이 브랜드·문서를 바꿔 이어 나온다(11-23 us_recalls B: 엔진오일 소모 — 현대 26-EM-015H(10-13)·016H(10-14)·기아 텔루라이드 ENG270(10-13)
  // ·제네시스 26-EM-019G(11-20)가 따로따로). 요약 원문의 동력계통 주제로 앞선 통신을 붙이고, 보도 대조 낱말도 주제로(통신은 무상수리가 아님)
  const TSB_THEME = [[/OIL CONSUMPTION/i, '엔진오일', '엔진오일 소모'], [/\bICCU\b|INTEGRATED CHARGING CONTROL/i, 'ICCU', 'ICCU(통합충전제어장치)'],
    [/HIGH[- ]VOLTAGE BATTERY|\bHV BATTERY|TRACTION BATTERY|BATTERY PACK|\bBMS\b|BATTERY MANAGEMENT/i, '배터리', '고전압 배터리'], [/\bTRANSMISSION\b|\bDCT\b|\bIVT\b|\bCVT\b/i, '변속기', '변속기']];
  const tsbTheme = (y) => TSB_THEME.find(([re]) => re.test(String(y?.summary ?? '')));
  for (const x of tsItems) {
    if (!fresh(x, tsBase, 'added')) continue;
    const theme = ['A', 'B'].includes(x.tier) ? tsbTheme(x) : null;
    const before = theme ? tsItems.filter((y) => y !== x && y.id !== x.id && tsbTheme(y)?.[1] === theme[1] && String(y.added ?? '') <= String(x.added ?? ''))
      .sort((a, b) => String(a.added).localeCompare(String(b.added))) : [];
    const series = before.length ? ` · 같은 주제(${theme[2]}) 앞선 통신 ${before.length}건: ${before.slice(0, 4).map((y) => `${(y.brands ?? [])[0] ?? ''} ${y.campaign || y.doc}(${String(y.added ?? '').slice(5)})`.trim()).join('·')}${before.length > 4 ? ' 외' : ''}(최근 120일, 다른 브랜드 포함)` : '';
    const modelText = (x.models ?? []).map((m) => m.model).join(', ');
    const models = usRecallModels(modelText);
    const brand = (x.brands ?? [])[0] ?? (x.companies ?? [])[0];
    const years = (x.models ?? []).flatMap((m) => m.years ?? []).sort();
    push(['A', 'B'].includes(x.tier) ? x.tier : 'C', W['us-recalls'], { kind: `미국 제조사 통신(${x.kindName ?? x.type})`, id: `tsb:${x.id}`, date: x.added,
      company: (x.companies ?? []).join('·'),
      fact: `미국 NHTSA 제조사 통신 ${x.kindName ?? x.type} · 추가 ${x.added} · ${(x.brands ?? []).join('·')} ${(x.models ?? []).slice(0, 4).map((m) => m.model).join(', ')}${x.modelCount > 4 ? ` 외 ${x.modelCount - 4}개` : ''}`
        + `${years.length ? `(${years[0]}${years.length > 1 && years[years.length - 1] !== years[0] ? `~${years[years.length - 1]}` : ''}년형)` : ''} · ${x.campaign ? `캠페인 ${x.campaign} · ` : ''}문서 ${x.docCount > 1 ? `${x.docCount}건` : x.doc} · 「${clipAt(x.summary ?? '', 160)}」`
        + `${series} — 딜러용 통신이라 리콜·결함 인정 아님, 국내 무상수리 해당 여부는 회사 확인`,
      url: x.url, check: x.tier === 'C' ? undefined : (models.length ? hint(brand, [models[0], theme?.[1] ?? '무상수리'], [models[0]], models) : hint(brand, [theme?.[1] ?? '무상수리', '미국'])) });
  }

  // 출입처 외신(global_collector.py): 한국어 제목에 사건 낱말(공장·투자·수주·원자로 등)이 있으면 B(자동 보도 대조), 없으면 참고(C).
  // 첫 수집에 잡힌 기존 기사는 자기 게재일이 최근일 때만(fresh). AI 번역·요약 — 원문 확인.
  // 한국어 제목의 나라 이름은 검색을 좁히고 기사 본문에 있어야 같은 건으로 센다(11-02 운영: KHNP '체코 원전 컨소시엄 협상 종료' 외신이
  // "두산에너빌리티 원자로"로 대조돼 뉴스케일 SMR 계약 기사로 '관련 보도 있음'). 美·中·日처럼 제목에서 한 글자로 줄이는 나라는 쓰지 않는다.
  // 미국은 주 이름을 쓴다 — 국내 기사도 '美 앨라배마'처럼 주 이름을 그대로 적는다(11-03 운영: WardsAuto '현대차 앨라배마 4억5천만 달러 투자'가
  // "현대차 투자"로 대조돼 새만금 기사로 '관련 보도 있음'). '인도량'(차량 인도)은 나라가 아니다.
  const GB_COUNTRY = /체코|폴란드|루마니아|불가리아|헝가리|슬로바키아|멕시코|캐나다|브라질|칠레|페루|아르헨티나|콜롬비아|튀르키예|이집트|카타르|쿠웨이트|오만|사우디|아랍에미리트|이라크|요르단|모로코|남아공|필리핀|태국|말레이시아|베트남|싱가포르|인도네시아|인도(?!량|분)|대만|몽골|호주|뉴질랜드|우즈베키스탄|카자흐스탄|네덜란드|스웨덴|노르웨이|핀란드|덴마크|스페인|포르투갈|이탈리아|그리스|아일랜드|독일|영국|프랑스|오스트리아|벨기에|스위스|앨라배마|조지아|텍사스|테네시|사우스캐롤라이나|노스캐롤라이나|미시간|오하이오|켄터키|인디애나|애리조나|루이지애나|캘리포니아|일리노이|펜실베이니아|버지니아|뉴저지|네바다|미시시피|오클라호마|캔자스|위스콘신|미네소타|아이오와|유타|콜로라도|온타리오|퀘벡|누에보레온/;
  const gbItems = docs['global-beat']?.items ?? [];
  const gbFx = docs['global-beat']?.fx;
  // 예전 문서(원/달러 하나: {rate, date})와 지금 문서({rates: {달러: {rate, date, label, per}}}) 둘 다 읽는다
  const gbRates = gbFx?.rates ?? (gbFx?.rate ? { 달러: { rate: gbFx.rate, date: gbFx.date, label: '원/달러' } } : {});
  const gbKrw = (krw) => {
    if (!Array.isArray(krw) || !krw.length) return '';
    const used = [...new Set(krw.map((k) => k.cur ?? '달러'))].filter((c) => gbRates[c]);
    if (!used.length) return '';
    const label = used.map((c) => `${gbRates[c].label ?? `원/${c}`} ${Number(gbRates[c].rate).toLocaleString('en-US')}(${gbRates[c].date ?? '?'})`).join(' · ');
    return ` · 원화 환산(자동, 한국은행 매매기준율 ${label}): ${krw.filter((k) => gbRates[k.cur ?? '달러']).map((k) => `${k.amount ?? k.usd}(${k.krw})`).join(', ')}`;
  };
  const gbBase = baselineOf(gbItems);
  for (const x of gbItems) {
    if (!fresh(x, gbBase, 'published')) continue;
    const companies = x.beatCompanies ?? [];
    // 본문 첫머리 주체가 계열사(global_collector.affiliate_lead) — 참고(C)로 내리고 보도 대조도 하지 않는다(11-03 운영: 포스코퓨처엠 계약이 '포스코' B)
    const affiliate = (x.affiliateLead ?? []).filter(Boolean);
    // 출입처 이름이 영어 제목에도 한국어 제목에도 없고 본문(RSS 발췌)에만 있으면 다른 회사 기사일 수 있다 — 참고(C), 대조 안 함
    // (11-10 운영: Automotive News '혼다, 오하이오 조립 공장' 외신이 본문의 Hyundai 언급으로 '현대차' B·"현대차 공장 오하이오" 대조).
    // titleCompanies가 없는 예전 항목은 그대로 둔다.
    const bodyOnly = Array.isArray(x.titleCompanies) && companies.length
      && !companies.some((c) => x.titleCompanies.includes(c) || String(x.koTitle ?? '').includes(c));
    // 보도 대조·표시의 주체는 제목에 나온 출입처를 먼저(한국어 제목에서 앞에 나온 순). 출입처 목록 순서(현대차가 기아보다 앞)를 쓰면
    // 11-10 운영: Just Auto 「기아, 광주에 새 전기차 공장」이 "현대차 공장"으로 대조돼 '미보도 후보'가 떴다.
    const ko = String(x.koTitle ?? '');
    const at = (c) => (ko.includes(c) ? ko.indexOf(c) : (x.titleCompanies ?? []).includes(c) ? 5000 : 9999);
    const ordered = [...companies].sort((a, b) => at(a) - at(b));
    const terms = affiliate.length || bodyOnly ? [] : (x.checkTerms ?? []).slice(0, 2);
    // 12-01: 게재 닷새 넘게 뒤에 처음 잡힌 외신은 참고(C) — upi·Quantum 11-25 '포스코 셰일가스 인수 완료'가 12-01 B로 떴고(국내 11-24 보도),
    // B 34건 가운데 늦게 잡힌 외신이 셋이었다. 사흘~닷새는 그대로 B(늦게 잡힘 표시)
    const lateDays = (Date.parse(x.firstSeen) - Date.parse(x.published)) / 86400000;
    push(terms.length && !(lateDays > 5) ? 'B' : 'C', W['global-beat'], { kind: '출입처 외신', id: x.id, date: x.published, company: ordered.join('·'),
      fact: (affiliate.length ? `⚠ 본문 첫머리 주체가 계열사(${affiliate.join('·')}) — 출입처 외일 수 있음 · ` : '')
        + (bodyOnly ? `⚠ 출입처 이름(${companies.join('·')})이 제목엔 없고 본문에만 — 다른 회사 기사일 수 있음 · ` : '')
        // 12-18: 번역기가 모두 실패한 외신은 버리지 않고 영어 원제로 싣는다(다음 수집 때 다시 번역) — 'AI 번역'이라고 적지 않는다
        + (x.koTitle ? `외신 ${x.source ?? ''} 「${x.koTitle}」${x.koSummary ? ` — ${clipAt(x.koSummary, 220)}` : ''} · 원제 "${clipAt(x.title ?? '', 140)}" (AI 번역·요약 — 원문 확인)`
          : `외신 ${x.source ?? ''} "${clipAt(x.title ?? '', 160)}" (번역 안 됨 — 영어 원제, 다음 수집 때 다시 번역)`)
        // AI가 받은 영어(제목·RSS 발췌)에서 같은 값을 못 찾은 숫자 — 지어냈거나 환산했거나 표기가 달라 못 맞춘 것(global_news_pipeline.check_numbers)
        + (Array.isArray(x.numbersNotInSource) && x.numbersNotInSource.length ? ` · ⚠ 원문 발췌에 없는 숫자: ${x.numbersNotInSource.slice(0, 4).join(', ')} — 기사에 쓰기 전 원문 대조` : '')
        // 12-01: 번역 제목의 '국내'가 원문의 한국이 아닐 수 있다(InsideEVs 'But You Can't Have It' → '국내 출시 계획 없어' — 미국 독자 기준)
        + (domesticSlip(x.koTitle, x.title) ? " · ⚠ 번역 제목의 '국내'는 원문에 없는 말 — 외신 독자 기준(미국 등)일 수 있음, 한국 얘기인지 원문 확인" : '')
        // 외화 금액의 원화(11-11): 한국은행 매매기준율로 코드가 계산(달러·유로·엔·파운드·위안). 기사에 쓸 땐 작성일 환율로 다시
        + gbKrw(x.krw)
        // 게재 사흘 넘게 뒤에 처음 잡힌 기사(출입처 이름 검색은 7일 전 기사까지 읽는다) — 11-22 운영: upi 11-17 고려아연 기사가 11-21 이후 '새 항목' B
        + (Date.parse(x.firstSeen) - Date.parse(x.published) > 3 * 86400000
          ? ` · 레이더가 처음 본 날 ${kstDate(Date.parse(x.firstSeen)).slice(5)}(게재 ${Math.floor((Date.parse(x.firstSeen) - Date.parse(x.published)) / 86400000)}일 뒤 — 외신 검색에 늦게 잡힘)` : ''),
      url: x.url, check: terms.length && companies.length ? gbHint(ordered[0], terms, (GB_COUNTRY.exec(gbPlaceKo(x.koTitle)) ?? [])[0] ?? gbDomesticPlace(x.koTitle), x.published, gbPlaceKo(x.koTitle)) : undefined });
  }

  // 같은 내용 외신 접기(11-22): 같은 출입처·같은 대조 낱말·같은 필수어(상대 회사 영문 이름·나라)로 사흘 안에 난 B 외신은 같은 기사일 가능성이 높다 —
  // 가장 먼저 난 것 하나만 B로 두고 나머지는 C(참고)로 내려 그 줄에 매체를 적는다. 11-22 운영: 포스코-CATL 리튬 공급 계약 외신 3건
  // (Mining.com.au·digitimes·upi)이 B 세 줄로 떠 같은 '관련 보도 있음'을 세 번 대조했다. 필수어가 없는 외신('현대차 공장')은 다른 기사일 수 있어 안 접는다.
  {
    const gb = items.filter((x) => x.watch === W['global-beat'].label && x.tier === 'B' && x.check?.must?.length);
    const sig = (x) => `${x.check.who}|${x.check.terms.join('·')}|${x.check.must.join('·')}`;
    const groups = new Map();
    for (const x of gb) groups.set(sig(x), [...(groups.get(sig(x)) ?? []), x]);
    for (const g of groups.values()) {
      if (g.length < 2) continue;
      g.sort((a, b) => String(a.date ?? '').localeCompare(String(b.date ?? '')));
      const lead = g[0];
      const rest = g.slice(1).filter((x) => Date.parse(x.date) - Date.parse(lead.date) <= 3 * 86400000);
      if (!rest.length) continue;
      const src = (x) => (/^외신 (.+?) 「/.exec(x.fact) ?? [])[1] ?? '';
      lead.fact += ` · 같은 내용으로 보이는 외신 ${rest.length}건 더(${rest.map(src).filter(Boolean).join('·')} — 가장 먼저 난 기사 기준, 참고로 접음)`;
      for (const x of rest) Object.assign(x, { tier: 'C', check: undefined, fact: `〔같은 내용 외신 — 먼저 난 ${src(lead) || '기사'} 줄(id ${lead.id})에 묶음〕 ${x.fact}` });
    }
  }

  // US OSHA: new inspection (fatality/accident A, complaint/referral B), new citations (willful/repeat or $100k+ A, serious B), fatal accident summary A.
  for (const e of docs['us-osha']?.events ?? []) {
    if (!recent(e.detectedAt)) continue;
    push(['A', 'B'].includes(e.tier) ? e.tier : 'C', W['us-osha'], { kind: `미국 OSHA ${e.kind}`, id: e.id, date: e.detectedAt, company: e.company,
      fact: `${e.text} — 점검·통지는 회사 책임 확정 아님(이의 제기 가능)`, url: e.url,
      check: e.tier === 'C' ? undefined : hint(e.company, ['OSHA', e.kind === '위반 통지' ? '벌금' : '사고']) });
  }

  // US EPA certification file: a model new to the company is A, an EV range change B, model-year carryover C.
  // 미국 주 환경청 허가·공고: 신설·증설 낱말이 든 허가 신청 A, 나머지 허가 공고·제재 공고 B(첫 실행 기준선은 이벤트 없음)
  // 주 상공위원회·채권위원회(루이지애나, 11-18) 안건 줄은 B — 심의 대상이고 금액은 상한·신청액
  for (const e of docs['us-state-env']?.events ?? []) {
    if (!recent(e.detectedAt)) continue;
    push(['A', 'B'].includes(e.tier) ? e.tier : 'C', W['us-state-env'], { kind: e.kind, id: e.id, date: e.detectedAt, company: e.company,
      fact: e.text, url: e.url, check: hint(e.company, [e.state, /제재/.test(e.kind ?? '') ? '과징금' : /상공위원회/.test(e.kind ?? '') ? '감면' : /채권위원회|항만청|산업개발위원회/.test(e.kind ?? '') ? '채권' : /카운티/.test(e.kind ?? '') ? '카운티' : /기금위원회/.test(e.kind ?? '') ? '보조금' : /보도자료/.test(e.kind ?? '') ? '투자' : /WARN|해고/.test(e.kind ?? '') ? '감원' : /ECHO|연방 집행 사건/.test(e.kind ?? '') ? (/벌금/.test(e.text ?? '') ? '벌금' : '환경') : /연방 지출/.test(e.kind ?? '') ? (/보조금|대출/.test(e.text ?? '') ? '보조금' : '계약') : '허가'], [e.state], [e.state]) });
  }

  for (const v of docs['us-epa']?.vehicles ?? []) {
    if (!recent(v.firstSeen) && !(all || String(v.created ?? '') >= cutDay)) continue;  // first seen in the window, or registered in it
    const tier = v.kind === '새 모델' ? 'A' : ['주행거리 변화', '새 파워트레인'].includes(v.kind) ? 'B' : 'C';
    const range = v.range ? ` · EPA 주행거리 ${v.range}마일` : '';
    const cmp = v.compare?.newType ? ` (${epaCompare(v.compare)})` : v.compare ? ` (직전 ${v.compare.previousYear}년형 ${v.compare.previousRanges.join('/')}마일)` : '';
    push(tier, W['us-epa'], { kind: `EPA ${v.kind}`, id: v.id, date: v.created ?? v.firstSeen, company: v.company,
      fact: `미국 EPA 등록(${v.kind}): ${v.year} ${v.make} ${v.model}${v.atvType ? ` · ${v.atvType}` : ''}${range}${cmp}${v.comb ? ` · 복합 ${v.comb}${/^(EV|FCV)$/.test(v.atvType ?? '') ? 'MPGe' : 'mpg'}` : ''} · 등록 ${v.created ?? '?'}`,
      url: v.url, check: tier === 'C' ? undefined : hint(v.company, [String(v.baseModel ?? '').split(' ')[0], 'EPA']) });
  }

  // 12-17: EPA 시험 차량 목록(Test Car List) — 처음 보는 시험 구성. 같은 회사에 없던 모델 이름 A, 그 모델에 없던 시험 연료 B, 나머지 C
  for (const v of docs['us-epa']?.testCars ?? []) {
    if (!recent(v.firstSeen) && !(all || String(v.fileDate ?? '') >= cutDay)) continue;
    const tier = v.kind === '시험 새 모델' ? 'A' : v.kind === '시험 새 파워트레인' ? 'B' : 'C';
    push(tier, W['us-epa'], { kind: `EPA ${v.kind}`, id: v.id, date: v.fileDate ?? v.firstSeen, company: v.company,
      fact: `미국 EPA 시험 차량 목록(${v.kind}): ${v.year} ${v.make} ${v.model} · ${v.atvType ?? ''} · ${v.drive ?? ''} — 인증을 위한 시험 자료(출시·판매 확정 아님) · 파일 ${v.fileDate ?? '?'}`,
      url: v.url, check: tier === 'C' ? undefined : hint(v.company, [String(v.baseModel ?? v.model ?? '').split(' ')[0], '미국']) });
  }

  // NHTSA vPIC: a model name new to Hyundai/Kia/Genesis (VIN decoding registered before launch) is A.
  for (const v of docs['us-epa']?.vpicModels ?? []) {
    if (!recent(v.firstSeen) && !all) continue;
    push('A', W['us-epa'], { kind: 'VIN 모델명 등록', id: v.id, date: v.firstSeen, company: v.company,
      fact: `미국 NHTSA에 새 모델명 등록(VIN 해독): ${v.make} '${v.model}' · ${(v.years ?? []).join('·')}년형 — 출시·국내 도입은 미확인`,
      url: v.url, check: hint(v.company, [String(v.model ?? ''), '미국']) });
  }

  // Korean fuel-economy filings (에너지공단 표시연비): a model name new to the maker is A, an EV range change B, other rows C.
  // A bulk reload of the list (many rows at once) is reference only.
  for (const v of docs['kr-fuel']?.vehicles ?? []) {
    if (!recent(v.firstSeen) && !(all || String(v.registered ?? '') >= cutDay)) continue;
    const tier = v.bulk ? 'C' : v.kind === '새 모델명' ? 'A' : v.kind === '주행거리 변화' ? 'B' : 'C';
    const f = (k) => fuelVal(v[k]);   // 원천의 빈 칸은 글자 'NULL'(12-22 화면 '1회 충전 NULLkm')
    const eff = f('eff') ? ` · 표시연비 ${f('eff')}${fuelUnit(v.fuel)}` : '';
    const range = f('range') ? ` · 1회 충전 ${f('range')}km` : '';
    const cmp = v.compare ? ` (같은 모델명 이전 ${v.compare.previousRanges.join('/')}km)` : '';
    push(tier, W['kr-fuel'], { kind: `연비 신고 ${v.kind}`, id: v.id, date: v.registered ?? v.firstSeen, company: v.company,
      fact: `국내 연비 신고(${v.kind}${v.bulk ? ', 일괄 갱신' : ''}): ${fuelName(v.maker, v.model)} · ${f('year') || '?'}년 · ${f('fuel')}${f('displacement') ? ` ${f('displacement')}cc` : ''}${eff}${range}${cmp} · 등록 ${v.registered ?? '?'}`,
      url: v.url, check: tier === 'C' ? undefined : hint(v.company, [String(v.model ?? '').split(/\s+/)[0], '연비']) });
  }

  // 자동차리콜센터 무상점검·수리 게시판(kr-fuel 저장소의 freeRepair 구역, 11-14): 출입처 브랜드의 새 공지만.
  // 대상 1만 대 이상이거나 내용에 안전 낱말이 있으면 A(수집기 등급), 그 밖 B. 다른 브랜드·첫 실행 때 이미 있던 글은 kr_fuel 화면에만.
  // 11-04 아이뉴스24 「구형 팰리세이드 9만대 ABS 무상수리⋯美보다 11개월 늦어」가 이 게시판 공지에서 나온 유형이다.
  const FREE_REPAIR = { label: '국내 무상점검·수리', tool: 'kr_fuel' };
  for (const x of docs['kr-fuel']?.freeRepair?.items ?? []) {
    if (!x.company || !['A', 'B'].includes(x.tier) || (x.baseline && !all)) continue;
    if (!recent(x.firstSeen) && !(all || String(x.date ?? '') >= cutDay)) continue;
    // 차명 낱말: 첫 낱말이 브랜드 이름이면 다음 낱말(12-01 '[비엠더블유] BMW 523d - V 벨트' → 'BMW코리아 BMW 무상수리'로 찾던 것 → 523d)
    const toks = String(x.title ?? '').replace(/^\s*\[[^\]]*\]\s*/, '').split(/\s+-\s+/)[0].split(/\s+/).filter(Boolean);
    const mi = toks.findIndex((t) => !/^(BMW|MINI|벤츠|메르세데스-벤츠|Mercedes-Benz|아우디|Audi|폭스바겐|Volkswagen|혼다|Honda|현대|기아|제네시스)$/i.test(t));
    // 12-07: 벤츠 등급 글자 + 숫자('E 200 AV')는 기사가 'E클래스'·'E200'으로 쓴다 — 'E' 한 글자로 찾으면 아무 기사나 걸리거나 못 찾는다
    // 12-19: 모터사이클 차명은 글자 + 네 자리('[비엠더블유] R 1300 GS')라 'R' 한 글자로 찾았다 — 네 자리도 'R1300'·'R 1300'으로 묶는다
    const cls = mi >= 0 && /^[A-Z]$/.test(toks[mi]) && /^\d{2,4}[a-z]?$/i.test(toks[mi + 1] ?? '') ? toks[mi] : null;
    const benz = /벤츠|메르세데스/.test(`${x.company ?? ''} ${x.title ?? ''}`);
    const model = cls ? (benz ? `${cls}클래스` : `${cls}${toks[mi + 1]}`) : (mi >= 0 ? toks[mi] : toks[0] ?? '');
    const modelAlts = cls ? [...new Set([model, ...(benz ? [`${cls}-클래스`, `${cls} 클래스`] : []), `${cls}${toks[mi + 1]}`, `${cls} ${toks[mi + 1]}`])] : null;
    // 대상 100대 미만은 한 단계 내림(A→B, B→C) — 12-01 운영: BMW 523d V 벨트 2대·740i 2대·330i 8대 무상수리가 B '미보도 후보'로 올랐다
    const few = Number.isFinite(x.units) && x.units < 100;
    const tier = few ? (x.tier === 'A' ? 'B' : 'C') : x.tier;
    const units = Number.isFinite(x.units) ? ` · 대상 ${x.units.toLocaleString('en-US')}대` : '';
    const body = x.detail === 'ok'
      ? `${units}${x.produced ? ` · 생산기간 ${x.produced}` : ''}${x.reason ? ` · ${x.swapped ? '원인(공지 조치 칸)' : '내용'} 「${clipAt(x.reason, 160)}」` : ''}`
      : ` · 상세(대수·내용) 미확인${x.detail === 'pending' ? ' — 다음 실행에서 읽음' : ''}`;
    // 미국 NHTSA 리콜 자동 대조(free_repair_us.py, 11-22): 같은 차종·연식·부품 낱말 리콜 첫 건 — 같은 결함인지는 미확인
    const um = (x.us?.matches ?? [])[0];
    const ut = (x.usTsb ?? [])[0];
    // 12-01: 맞은 낱말도 적는다 — 4895 무선충전 유닛 공지가 '12V 배터리'(방전 증상) 한 낱말로 2024 ICCU 리콜과 맞아 '743일 앞'으로 보였다
    const umParts = (um?.parts ?? []).length ? ` · 맞은 낱말 ${um.parts.join('·')}${um.parts.every((w) => w === '12V 배터리') ? '(증상 낱말 — 부품이 다를 수 있음)' : ''}` : '';
    const usBit = um ? ` · 미국 같은 차종·부품 낱말 리콜 ${um.campaign}(접수 ${um.received ?? '?'}${Number.isFinite(um.leadDays) && um.leadDays > 0 ? `, 국내 공지보다 ${um.leadDays}일 앞` : ''}${beforeBuild(um.received, x.produced) ? `, 국내 대상 생산 시작(${beforeBuild(um.received, x.produced)}) 전 접수 — 다른 생산분일 수 있음` : ''}${umParts} — 같은 결함인지 미확인)`
      : ut ? ` · 미국 같은 차종·부품 낱말 제조사 통신 ${ut.campaign || ut.doc}(${ut.kind} ${ut.date}${Number.isFinite(ut.leadDays) && ut.leadDays > 0 ? `, 국내 공지보다 ${ut.leadDays}일 앞` : ''} — 리콜 아님·같은 결함인지 미확인)` : '';
    push(tier, FREE_REPAIR, { kind: '무상점검·수리 공지', id: x.id, date: x.date || x.firstSeen, company: x.company,
      fact: `자동차리콜센터 무상점검·수리 공지(글 번호 ${x.no}): ${x.title}${x.brandConflict ? ` · ⚠ 게시판 머리말·제작사 칸은 ${x.brandConflict.board}인데 ${x.brandConflict.by}은(는) ${x.brandConflict.found}(공지 오기일 수 있음)` : ''}${body}${usBit}${few ? ` · 대상 100대 미만 — 등급 한 단계 내림(수집기 ${x.tier})` : ''} — 리콜(시정조치) 아님 · 해외 조치 시점·대상 차이와 원인은 미확인(us_recalls·회사 확인)`,
      url: x.url, check: withAlts(hint(x.company, [model, '무상수리'], [model], model ? [model] : []), modelAlts ? { [model]: modelAlts } : null) });
  }

  // 국립전파연구원 전파인증(kr-fuel 저장소의 radioCerts 구역, kr_radio_cert.py, 12-18): 출입처 상호의 새 인증·처분.
  // 12-16 경쟁지 단독 「현대차, 로봇 두뇌 모델 'RION' 첫 전파인증…대량생산 기반 확보」가 이 공개 기록에서 나왔다(레이더에 없던 원천).
  // 화제성 낱말(로봇·드론·위성 등) 인증과 처분은 A(수집기 등급), 그 밖 B. 같은 날 같은 회사 B가 RADIO_GROUP건 넘으면 한 줄로 묶는다(옛 id는 aka).
  const RADIO_CERT = { label: '국내 전파인증', tool: 'kr_fuel' };
  const rcRows = (docs['kr-fuel']?.radioCerts?.items ?? []).filter((x) => x.company && !x.nameCheck && ['A', 'B'].includes(x.tier) && (!x.baseline || all)
    && (recent(x.firstSeen) || all || String(x.date ?? '') >= cutDay));
  const rcGroups = new Map();
  for (const x of rcRows) if (x.tier === 'B' && !x.disposition) rcGroups.set(`${x.company}|${x.date}`, [...(rcGroups.get(`${x.company}|${x.date}`) ?? []), x]);
  for (const x of rcRows) {
    const model = x.modelFull || x.model || '';
    const token = (String(model).match(/[A-Za-z][A-Za-z0-9]{2,}/) ?? [])[0];
    if (x.disposition) {
      push('A', RADIO_CERT, { kind: '전파인증 처분', id: x.id, date: x.date || x.firstSeen, company: x.company,
        fact: `국립전파연구원 전파인증 처분(${x.result || '조치 결과 ?'}): ${x.firmFull || x.firm} · 인증번호 ${x.certNo || '?'} · 모델 ${x.model || '?'} · 처분일 ${x.date || '?'}`
          + `${x.reason ? ` · 처분 사유 「${clipAt(x.reason, 140)}」` : ''} — 대상 기기·조치 범위는 원문 확인`,
        url: x.url, check: hint(x.company, [token || '전파', x.result || '처분'], [], token ? [token] : []) });
      continue;
    }
    const grp = rcGroups.get(`${x.company}|${x.date}`) ?? [];
    if (x.tier === 'B' && grp.length > RADIO_GROUP) {
      if (grp[0] !== x) continue;
      const shown = grp.slice(0, 4).map((g) => `${g.deviceFull || g.device} 모델 ${g.modelFull || g.model}`);
      push('B', RADIO_CERT, { kind: '전파인증 여러 건', id: `rragrp:${x.company}:${x.date}`, aka: grp.map((g) => g.id), date: x.date || x.firstSeen, company: x.company,
        fact: `국립전파연구원 전파인증 ${grp.length}건(${x.date}): ${x.firmFull || x.firm} — ${shown.join(' / ')}${grp.length > 4 ? ` 외 ${grp.length - 4}건` : ''} — 전부는 kr_fuel(출시·양산 확정 아님)`,
        url: x.url });
      continue;
    }
    const word = (String(x.why ?? '').match(/'([^']+)'/) ?? [])[1];
    push(x.tier, RADIO_CERT, { kind: `전파인증${x.tier === 'A' && word ? `(화제성: ${word})` : ''}`, id: x.id, date: x.date || x.firstSeen, company: x.company,
      fact: `국립전파연구원 전파인증(${x.kind || '구분 ?'})${x.tier === 'A' && word ? ` — 화제성 낱말 '${word}'` : ''}: ${x.firmFull || x.firm} · ${x.deviceFull || x.device} · 모델 ${model || '?'}${x.certNo ? ` · 인증번호 ${x.certNo}` : ''}`
        + ` · 제조국 ${x.nation || '?'} · 인증일 ${x.date || '?'}${x.detail === 'ok' ? '' : ' · 상세 창 미확인'} — 전파인증은 출시·양산 확정이 아님(무엇에 쓰는 기기인지 회사 확인)`,
      url: x.url, check: hint(x.company, token ? [token, '전파인증'] : [word || '전파인증', '인증'], [], token ? [token] : []) });
  }

  const pf = docs['partner-filings'];
  const pfBase = baselineOf(pf?.items ?? []);
  for (const x of pf?.items ?? []) {
    if (!fresh(x, pfBase, 'date')) continue;
    let tier;
    if (x.routine) tier = 'C';
    else if (asxWorksContract(x)) tier = 'B';
    else if (x.source === 'ASX' || x.source === 'HKEX') tier = (x.flags ?? []).length ? 'A' : 'C';
    // dealNear(수집기): 계약 낱말이 출입처 이름과 같은 문장에 있나. 예전 저장분은 발췌 전체로 본다.
    // 보도 인용 문장에만 이름이 나온 것은 그 회사 공시가 아니라 기사 인용이다 — 참고(10-31: 넥사 6-K의 '고려아연·텍 벤치마크 TC' 인용)
    else if (x.hearsay || x.boilerplate) tier = 'C';  // 전망·위험 고지 문구 속 언급도 참고(10-31: Cleveland-Cliffs 8-K의 'MOU with POSCO' 위험 요인)
    else if (x.signer) tier = 'B';  // 계약 서명란의 당사자(11-01: Forge Nano 등록권 계약의 LG CHEM FUND I LLC) — 계약 종류는 원문으로
    else if (oldDealOf(x)) tier = 'B';   // 발췌의 거래 날짜가 공시일보다 45일 넘게 오래됨 — 이미 있던 거래 서술(11-04)
    else if (x.source === 'EDGAR' && PERIODIC.test(String(x.title ?? '')) && !snippetDates(x.snippet).length) tier = 'B';   // 날짜 없는 정기 보고서 서술
    else tier = (x.dealNear ?? DEAL_WORDS.test(String(x.snippet ?? ''))) && !x.finNote ? 'A' : 'B';
    const old = tier === 'B' && !LITIGATION.test(String(x.snippet ?? '')) ? oldDealOf(x) : null;   // 소송 문단은 절차 서술로 따로 적는다
    const deal = x.routine ? ` — ${x.routine}` : asxWorksContract(x) ? ' — 사업 공사·용역 낙찰 공고(시공·용역사와의 계약) — 출입처와의 계약 변화가 아니라 사업 진척 단서(공급 일정 영향은 원문·출입처 확인)' : x.source === 'ASX' || x.source === 'HKEX' ? '' : x.hearsay ? ` — ${x.hearsay}` : x.boilerplate ? ` — ${x.boilerplate}` : x.signer ? ` — ${x.signer}` : x.finNote ? ` — ${x.finNote}`
      : old ? ` — 발췌의 거래 날짜 ${old}(공시일보다 ${OLD_DEAL_DAYS}일 넘게 전) — 이미 있던 거래를 다시 적은 것일 수 있음`
      : tier === 'B' && x.source === 'EDGAR' && PERIODIC.test(String(x.title ?? '')) && !snippetDates(x.snippet).length ? ' — 정기 보고서 속 서술(날짜 없음 — 새 내용인지 원문 확인)'
      : tier === 'B' && x.dealNear === false && DEAL_WORDS.test(String(x.snippet ?? '')) ? ' — 계약·공급 낱말이 출입처 이름과 다른 문장에 있음(업계 일반 서술일 수 있음)'
      // 소송·특허 서술은 '계약 낱말 없음'이 아니라 절차 서술이다 — 단계(청원·답변 기한·철회)는 원문으로(10-31: FSLR 10-Q의 USITC 청원 문단)
      : tier === 'B' && LITIGATION.test(String(x.snippet ?? '')) ? ' — 소송·특허 절차 서술(진행 단계·당사자는 원문 확인)'
      : tier === 'B' ? ' — 발췌에 계약·공급·합작 낱말 없음(이름만 언급일 수 있음)' : '';
    const ticker = (/\(([A-Z0-9]{1,5})(?:,[^)]*)?\)\s*$/.exec(String(x.filer ?? '')) ?? [])[1];
    const partner = x.source === 'EDGAR' ? EDGAR_KO[ticker] : ASX_KO[ticker] ?? String(x.filer ?? '').split(/[\s,(]/)[0];
    const word = x.source === 'HKEX' ? '합작' : LITIGATION.test(String(x.snippet ?? '')) ? '특허' : '계약';
    const when = x.source === 'HKEX' && x.time ? ` ${x.time} 홍콩시각` : '';
    // 11-13: A인데 서류 이름만 떠서('EDGAR X-Energy, Inc. (XE): 8-K EX-99.1') 무엇인지 알 수 없었다 — 출입처 이름이 나온 본문 대목을 붙인다.
    // 대목이 없는 것은 A를 주지 않는다(B) — 제목만으로는 계약인지 알 수 없다. ASX·HKEX는 제목이 곧 내용이라 그대로.
    const snip = String(x.snippet ?? '').replace(/\s+/g, ' ').trim();
    if (tier === 'A' && x.source === 'EDGAR' && !snip) tier = 'B';
    const quote = snip && tier !== 'C' ? ` · 본문 대목 「${clipAt(snip, 280)}」` : '';
    push(tier, W['partner-filings'], { kind: x.source ?? '공시', id: x.id, date: x.date, company: (x.beat ?? []).join('·'), fact: `${x.source} ${x.filer}${when}: ${x.title}${(x.flags ?? []).length ? ` (낱말 ${x.flags.join(',')})` : ''}${deal}${quote}`, url: x.url,
      // 공시 회사 이름이 기사에 있어야 같은 건(10-31: '한화솔루션 퍼스트솔라 특허'가 「한화솔루션, ESS·태양전지 특허 폭증」으로 '관련 보도 있음')
      // 12-22: HKEX(BAIC)는 합작 상대 이름을 지명처럼 다룬다 — 본문에 'BAIC'·'합작'(베이징현대 설명)만 있는
      // 「美, 중국차 15년간 빗장 건다…벤츠 0.33%P로 기사회생, 현대차는」이 BAIC 파워트레인 자산 처분의 '관련 보도'가 됐다
      check: partner ? withAlts(hint((x.beat ?? [])[0], [partner, word], x.source === 'HKEX' ? [partner] : [], [partner], [], [], PARTNER_AKA[(x.beat ?? [])[0]] ?? []),
        ASX_PROJECT[ticker] && x.source === 'ASX' ? { [partner]: [partner, ...ASX_PROJECT[ticker]] } : null) : undefined });
  }

  // Overseas public-buyer award notices (EU TED·영국 FTS·세계은행·바레인 월간 보고서·대만 PCC): a beat company in the winner field is A;
  // contract modifications and Bahrain report lines B; other Korean winners C. TED notices trail the contract by weeks.
  // 바레인 개찰(응찰가 공개): a beat company's lowest bid on a big tender is A, its other bids B — never an award.
  const oa = docs['overseas-awards'];
  const oaBase = baselineOf(oa?.items ?? []);
  // A source added later (바레인 개찰) marks its own first run as baseline: those rows count only by their own date.
  for (const x of oa?.items ?? []) {
    if (!fresh(x, x.baseline ? Date.parse(x.firstSeen) : oaBase, 'published')) continue;
    const tier = x.tier ?? (x.company ? 'A' : 'C');
    const money = (v) => `${x.currency ?? ''} ${Number(v).toLocaleString('en-US', { maximumFractionDigits: 0 })}`;
    const value = x.value ? ` · ${money(x.value)}${x.valueOcr ? '(글자 인식 값)' : ''}` : ' · 금액 미기재';
    const where = countryKo(x.buyerCountry);
    if (x.bidder) {  // 개찰(응찰가 공개) — 낙찰 아님
      const rank = x.rank ? `응찰가 ${x.rank}위/${x.priced}곳${x.lowest ? '(최저가)' : x.lowestBid ? ` · 최저 ${x.lowestBid.name} ${money(x.lowestBid.value)}` : ''}` : '응찰가 순위 없음(가격 미공개·탈락)';
      push(tier, W['overseas-awards'], { kind: `${x.source} ${x.kind}`, id: x.id, date: x.published ?? x.firstSeen, company: x.company ?? '',
        fact: `해외 개찰(${x.source}): ${where ? `${where} ` : ''}${x.buyer} · ${String(x.title ?? '').slice(0, 120)} — ${x.bidder}${x.value ? ` ${money(x.value)}` : ' 응찰가 미공개'} · ${rank} · 개찰 ${x.published ?? '?'} · 낙찰 아님`,
        url: x.url, check: tier === 'C' ? undefined : hint(x.company, [where, '입찰'], [where], [where]) });
      continue;
    }
    const more = (x.winnerCount ?? (x.winners ?? []).length) - Math.min(2, (x.winners ?? []).length);
    // 바레인 월간 보고서 줄은 낙찰자 칸이 따로 없다 — 이름이 맞은 출입처로 적고, 공고일 대신 보고서 달(낙찰 결정 달)
    const who = ((x.winners ?? []).slice(0, 2).join('·') + (more > 0 ? ` 외 ${more}곳` : '')) || (x.company ? `${x.company}(보고서 줄${x.ocr ? ', 글자 인식' : ''})` : '보고서 줄 참조');
    const buyer = where && String(x.buyer ?? '').startsWith(where) ? String(x.buyer).slice(where.length).trim() : x.buyer;
    push(tier, W['overseas-awards'], { kind: `${x.source} ${x.kind}`, id: x.id, date: x.published ?? x.firstSeen, company: x.company ?? '',
      fact: `해외 ${x.kind}(${x.source}): ${where ? `${where} ` : ''}${buyer} ← ${who} · ${String(x.title ?? '').slice(0, x.ocr ? 220 : 120)}${value}${x.concluded ? ` · 계약 ${x.concluded}` : ''} · ${x.published ? `공고 ${x.published}` : x.reportMonth ? `${x.reportMonth} 월간 낙찰 보고서` : '공고 ?'}`,
      // 월간 보고서 줄은 낙찰 결정 달이 기준 — 보도 대조는 그 달부터 본다(11-02: 8월 보고서 일진전기 낙찰을 11-02부터 찾아 10-20 더구루 [단독]을
      // '앞선 기사'로 두고 미보도 후보라 했다)
      // 나라 이름이 기사에 있어야 같은 건(11-02 12:55: 바레인 낙찰 줄이 '일진전기 2분기 영업익…해외수주'·'영국 해상풍력 추가 수주'로 '관련 보도 있음')
      url: x.url, check: tier === 'C' ? undefined : sinceMonth(hint(x.company, [where, '수주'], [where], [where]), x.reportMonth) });
  }

  // Court insolvency notices (대법원 회생·파산 공고, 회생회사 M&A 공고): a beat-industry manufacturer (공장등록 업종) entering
  // proceedings is A, a related industry with a beat product word or a 폐지 B, other related industries and name words only C. A court notice is a procedure, not a supply effect.
  const ins = docs['kr-insolvency'];
  const insBase = baselineOf(ins?.events ?? []);
  // 12-23 운영: 회생 폐지 뒤 파산 선고(견련파산)는 법원이 같은 날 새 파산 사건(2026하합 2189)과 옛 회생 사건(2025회합 275) 두 번호로
  // 따로 공고해, 「주식회사 디씨티」 파산 선고 한 건이 B 두 줄이 됐다. 같은 회사·같은 단계·같은 법원·같은 공고일은 한 줄로 묶고 다른 번호를 적는다
  const insGroups = new Map();
  for (const e of ins?.events ?? []) {
    if (!fresh(e, insBase, 'posted')) continue;
    const k = [e.company, e.kind, e.court, e.posted].join('|');
    insGroups.set(k, [...(insGroups.get(k) ?? []), e]);
  }
  for (const group of insGroups.values()) {
    const e = [...group].sort((a, b) => 'ABC'.indexOf(a.tier ?? 'C') - 'ABC'.indexOf(b.tier ?? 'C'))[0];
    const others = [...new Set(group.filter((x) => x !== e).map((x) => x.caseNo).filter((n) => n && n !== e.caseNo))];
    push(e.tier ?? 'C', W['kr-insolvency'], { kind: e.kind, id: e.id, date: e.posted ?? e.firstSeen, company: e.company,
      fact: `${e.kind}: ${insolvencyLine(e)} · 공고 ${e.posted ?? '?'}${others.length ? ` · 같은 날 같은 공고가 ${others.join(', ')}로도 올라옴(한 건으로 셈)` : ''} — 거래 관계·납품 영향 미확인`,
      url: e.url ?? e.listUrl, check: e.tier === 'C' ? undefined : hint(firmName(e.company), [insolvencyWord(e.kind)]) });
  }

  // 전기위원회 발전사업 허가(회차 개최결과·허가대장)·원안위 안건: 출입처 그룹 사업명·원전 건설/운영허가·SMR A, 해상풍력 허가·계속운전 B.
  // 원안위 안건은 의결 결과가 새로 붙을 때 다시 올린다.
  const en = docs['kr-energy'];
  const enBase = baselineOf(en?.items ?? []);
  for (const x of en?.items ?? []) {
    if (!fresh(x, enBase, 'posted') && !(x.resultSeen && recent(x.resultSeen))) continue;
    const nssc = x.source === '원자력안전위원회';
    const res = x.result ? ` → ${x.result}` : nssc ? ' (상정 — 의결 결과 전)' : '';
    const who = x.company || String(x.title ?? '').replace(/\(안\)|발전사업/g, '').split(/\s+/).slice(0, 3).join(' ');
    push(x.tier ?? 'C', W['kr-energy'], { kind: `${x.source} ${x.kind}`, id: x.id, date: x.held ?? x.posted ?? x.firstSeen, company: x.company ?? '',
      fact: `${x.source}${x.meeting && !nssc ? ` ${x.meeting}` : ''} ${x.kind}: ${String(x.title ?? '').slice(0, 140)}${res}${x.held ? ` · ${nssc ? '회의' : '회의·허가일'} ${x.held}` : ''}`,
      url: x.url, check: x.tier === 'C' ? undefined : hint(who, [nssc ? '원안위' : '허가']) });
  }

  // 출입처 공장과 같은 번지의 건축인허가(건축주 비공개): 신축 1,000㎡ 이상 A, 증축·사용승인(준공)·그 밖 B, 300㎡ 미만 C.
  const bd = docs['kr-building'];
  // 축약본(screen.mjs liteBuilding)은 옛 허가를 덜어 내므로 첫 실행 기준 시각을 전체 허가로 미리 재 둔 값을 쓴다
  const bdBase = bd?.permitsBase !== undefined ? bd.permitsBase : baselineOf(bd?.permits ?? []);
  const gone = plantGone(docs);
  const bdSmall = new Map();
  const bdBig = new Map();
  for (const x0 of dedupePermits((bd?.permits ?? []).filter((p) => !p.orphan && !gone(p)))) {
    // 같은 번지 허가의 건물명이 법인 표기 없는 다른 회사 이름(업종 꼬리말로 끝나고 출입처 이름이 없음)이면 참고(C) — 수집기는 '(주)·㈜·주식회사'가 붙은
    // 이름만 다른 회사로 본다(other_company). 11-23 화면: 두산에너빌리티 화성 석우동 2-3번지 사용승인(준공) 건물명 '대효제약', 현대모비스 울산 염포동
    // 265번지 사용승인(준공) 건물명 '현대스틸파이프'가 B '미보도 후보'로 떴다(같은 번지에 든 다른 회사 건물일 수 있음)
    // 부속 시설 건물명('장비출입구')·이웃 필지인데 출입처 이름 건물명도 여기서(overseas.retierPermit — kr_official·겹친 신호 배경과 같은 판단)
    const x = retierPermit(x0);
    // a lot looked at for the first time after the first run (new plant, a lot left over, more pages) is its own baseline
    if (x.orphan || gone(x)) continue;  // its plant left the plant list
    if (x.baseline && !(x.changedAt && recent(x.changedAt))) continue;
    if (!fresh(x, bdBase, 'permitted') && !(x.changedAt && recent(x.changedAt))) continue;
    const late = permitLateNote(x);
    const entry = { kind: `건축 ${x.kind}`, id: x.id, date: x.changedAt ? String(x.changedAt).slice(0, 10) : x.permitted ?? x.firstSeen, company: x.company,
      // 같은 번지 허가의 건물명(허가서의 공사·건물 이름)도 싣는다 — 11-23 LS일렉트릭 청주1공장 '사용승인(준공) 증축 연면적 66,680㎡(건물 전체)'의 건물명은
      // '청주1사업장 본관동 장비출입구', 10-22 증축 허가는 '가공동 드라이어 보관룸'이었다(kr_official 화면에만 있고 radar_today 줄엔 없었다) — 규모·용도의 첫 단서
      fact: `${buildingLine(x)}${late} — 건축주 미표기(${x.sameLot === false ? `공장과 본번만 같은 다른 필지${x.bldNm && !lotOnlyName(x.bldNm, x.plot) ? `, 건물명 '${x.bldNm}'` : ''}${x.ownNameNeighbor ? ' — 건물명에 출입처 이름이 있어 등급을 내리지 않음' : ''}` : '공장과 같은 번지'})`
        + `${x.sameLot !== false && x.bldNm && !lotOnlyName(x.bldNm, x.plot) ? ` · 건물명 '${String(x.bldNm).slice(0, 60)}'` : ''}`
        + `${x.bareOther ? ` — 건물명이 출입처가 아닌 회사 이름(${x.otherName})이라 같은 번지의 다른 회사 건물일 수 있어 참고(C)` : ''}`
        + `${x.minorFacility ? ` — 건물명이 부속 시설('${x.minorFacility}')이라 공사가 작을 수 있어 참고(C)(연면적은 건물 전체)` : ''}`,
      // 시·군 이름이 기사에 있어야 같은 허가로 센다(11-22 운영: 청주1공장 증축 허가가 「LS일렉트릭, 베트남 공장 증설」, 청주·익산 허가가
      // 「LG화학 여수공장 반도체 소재 증설」로 '관련 보도 있음') — 국민연금·공장등록 고용 대조와 같은 규칙
      // 사용승인(준공)을 늦게 본 항목은 항목 날짜가 '처음 본 날'이라 대조가 그 사흘 전부터였다 — 준공 기사는 사용승인 무렵에 난다(11-22: 10-06 사용승인을
      // 11-22에 보고 11-19 이후만 찾음). 대조 시작을 사용승인일로(대조기가 사흘을 더 당긴다)
      check: x.tier === 'C' ? undefined : withSince(hint(x.company, [cityOf(x.plot), '공장', x.archGbCdNm === '신축' ? '신설' : '증설'], [cityOf(x.plot)], [cityOf(x.plot)]), x.changedAt ? x.useApproved : null) };
    // 같은 번지의 참고(C) 새 허가는 번지마다 모은다 — 11-22 운영: 월간 갱신에 포스코 포항 동촌동 5번지 18~342㎡ '용도 미기재' 허가가 수십 줄 C로 깔렸다
    if ((x.tier ?? 'C') === 'C' && !x.changedAt) {
      const k = `${x.company}|${x.plot}`;
      if (!bdSmall.has(k)) bdSmall.set(k, []);
      bdSmall.get(k).push({ x, entry });
    } else if ((x.tier ?? 'C') !== 'C') {
      const k = `${x.company}|${x.plot}`;
      if (!bdBig.has(k)) bdBig.set(k, []);
      bdBig.get(k).push({ x, entry });
    } else push('C', W['kr-building'], entry);
  }
  // 같은 번지의 A·B 인허가가 창 안에 둘 이상이면 줄마다 서로 가리킨다(11-23 72시간 화면: LS일렉트릭 청주1공장 송정동 1번지 사용승인(준공,
  // 허가 08-26)과 증축 건축허가(10-22)가 B 두 줄로 따로 — 같은 공장의 잇단 공사인지 한눈에). 묶지는 않는다(허가마다 기사 각도가 다를 수 있다).
  // 다른 줄 id는 'id ' 없이 적는다(처리 장부가 줄 속 'id …'로 잇는다 — 남의 id로 이 줄을 처리한 것으로 보지 않게)
  // 건물명 칸에 번지만 적힌 허가('상개동 427-3'·'옥산면 남촌리 1114-1') — 대지위치와 같은 말이라 싣지 않는다
  const bdName = (o) => (o.bldNm && !lotOnlyName(o.bldNm, o.plot) ? ` '${String(o.bldNm).slice(0, 40)}'` : '');
  const bdTag = (o) => `${o.kind === '사용승인(준공)' || o.changedAt ? `사용승인(준공) ${o.useApproved ?? '?'}` : `허가 ${o.permitted ?? '?'}`}`
    + ` ${o.archGbCdNm ?? ''}${Number(o.totArea) ? ` ${Math.round(Number(o.totArea)).toLocaleString('en-US')}㎡` : ''}${bdName(o)}(${o.id})`;
  for (const list of bdBig.values()) {
    for (const { x, entry } of list) {
      const others = list.filter((o) => o.x.id !== x.id).map((o) => o.x);
      if (others.length) entry.fact += ` 〔같은 번지 다른 인허가 ${others.length}건: ${others.slice(0, 3).map(bdTag).join(' · ')}${others.length > 3 ? ' 외' : ''}〕`;
      push(x.tier, W['kr-building'], entry);
    }
  }
  // 한 번지에 3건 이상이면 한 줄(C)로 — id는 가장 최근 허가 것을 따서, 새 허가가 붙으면 새 줄로 다시 뜬다. 하나씩은 kr_official(section=building, company=…)
  for (const list of bdSmall.values()) {
    if (list.length < 3) { for (const { entry } of list) push('C', W['kr-building'], entry); continue; }
    const xs = list.map((v) => v.x).sort((a, b) => String(b.permitted ?? '').localeCompare(String(a.permitted ?? '')));
    const head = xs[0];
    const fmt = (v) => Number(v).toLocaleString('en-US', { maximumFractionDigits: 0 });
    const kinds = [...new Set(xs.map((v) => v.archGbCdNm).filter(Boolean))].join('·');
    const late = xs.filter((v) => { const pT = Date.parse(`${v.permitted ?? ''}T00:00:00+09:00`), fT = Date.parse(v.firstSeen ?? ''); return fT - pT > 30 * 86400000; }).length;
    // C 까닭(수집기 kr_building_watch.tier_of와 같은 차례) — 11-22 운영: 71건 묶음에 '소규모'라고 적었는데 3,918,805㎡ 증축(처음 볼 때 이미 1년 지난 옛 허가)이 섞였다.
    // 연면적 합은 뺀다(증축 연면적은 건물 전체라 더하면 뜻이 없다)
    const why = (v) => { const a = Number(v.totArea) || 0;
      if (a < 300 || v.otherName) return v.otherName ? '이웃' : '소규모';
      if ((v.dongs ?? []).length && v.dongs.every((d) => /가설건축물|임시/.test(d.purpose ?? ''))) return '가설';
      if (!v.mainPurpsCdNm && !(v.dongs ?? []).some((d) => d.purpose) && a < 1000) return '용도';
      if (v.sameLot === false) return '이웃';
      return v.staleAtFirstSeen ? '옛' : '기타'; };
    const LABEL = { 소규모: '300㎡ 미만', 용도: '용도 미기재(1,000㎡ 미만)', 가설: '가설건축물', 이웃: '이웃 필지·다른 회사 건물명', 옛: '처음 볼 때 이미 90일 넘은 옛 허가', 기타: '그 밖' };
    const cnt = {};
    for (const v of xs) cnt[why(v)] = (cnt[why(v)] ?? 0) + 1;
    const big = [...xs].sort((a, b) => (Number(b.totArea) || 0) - (Number(a.totArea) || 0))[0];
    const bigNote = Number(big.totArea) >= 1000 ? ` · 가장 큰 줄 ${fmt(big.totArea)}㎡(${big.archGbCdNm ?? '구분 미기재'}${big.archGbCdNm === '증축' ? ' — 건물 전체일 수 있음' : ['대수선', '용도변경', '개축', '재축'].includes(big.archGbCdNm) ? ' — 기존 건물 전체' : ''}, 허가 ${big.permitted ?? '?'}, ${LABEL[why(big)]}, id ${big.id})` : '';
    const lotQ = String(head.plot ?? '').split(/\s+/).slice(-2).join(' ');
    push('C', W['kr-building'], { kind: '건축 참고 허가 묶음', id: `bdlot:${head.id}`, date: head.permitted ?? head.firstSeen, company: head.company,
      fact: `같은 번지 참고(C) 건축허가 ${xs.length}건 묶음: ${head.factory ?? head.company} 부지(${head.plot})${kinds ? ` · ${kinds}` : ''}`
        + ` · 허가 ${xs[xs.length - 1].permitted ?? '?'}~${head.permitted ?? '?'}`
        + ` · C 까닭 ${Object.entries(cnt).sort((a, b) => b[1] - a[1]).map(([k, n]) => `${LABEL[k]} ${n}`).join(' · ')}${bigNote}`
        + `${late ? ` · 그중 ${late}건은 허가 30일 넘게 뒤에 자료에 올라옴` : ''} — 하나씩은 kr_official(section=building, company=${lotQ}, days 늘려서)` });
  }

  // 통합환경허가 정보공개(11-21): 등급은 수집기(변경허가 B, 통합허가·관련 기업 C). 보도 대조는 회사 + 환경 허가 낱말(사업장 지명이 있으면 함께)
  for (const e of docs['ieps-permits']?.events ?? []) {
    if (!recent(e.detectedAt)) continue;
    const place = (/([가-힣]{2,4})(?=\s*(?:\d*공장|제철소|사업장|제련소|공단|산단|CNT공장))/.exec(String(e.site ?? '').replace(/^.*?\)\s*/, '')) ?? [])[1];
    push(['A', 'B'].includes(e.tier) ? e.tier : 'C', W['ieps-permits'], { kind: e.kind ?? '통합환경허가', id: e.id, date: e.date || e.detectedAt, company: e.company,
      fact: e.text, url: e.url, check: e.tier === 'C' ? undefined : hint(e.company, [place, '환경', '허가'].filter(Boolean), place ? [place] : []) });
  }

  // 유럽 공장 환경영향평가(12-07): 등급은 수집기(주민 알림·변경 신고·사업 계획서 접수 A, 선별 절차 결론·이의 B, 본문 언급 C).
  // 보도 대조는 회사 + 나라(필수)·공장 — 기사는 「기아 슬로바키아 공장, ○○ 증설」처럼 쓴다('공장'은 흔한 낱말이라 사건 낱말에서 뺀다)
  for (const e of docs['eu-site-permits']?.events ?? []) {
    if (!recent(e.detectedAt)) continue;
    const land = e.country ?? '슬로바키아';
    push(['A', 'B'].includes(e.tier) ? e.tier : 'C', W['eu-site-permits'], { kind: e.kind ?? '해외 공장 환경영향평가', id: e.id, date: e.date || e.detectedAt, company: e.company,
      fact: e.text, url: e.url, check: e.tier === 'C' ? undefined : hint(e.company, [land, '공장'], ['공장'], [land]) });
  }

  // 해외 기업결합 심사(12-08): 중국 간이 사건 공시(심사 전 공고) — 출입처가 사건 이름에 나온 것 A(관련 기업 C). 보도 대조는 회사 + 중국(필수)·
  // 합작·인수·지분·매각 중 하나(기사는 「포스코, 中 ○○와 합작법인」·「LG화학 중국 법인 지분 매각」처럼 쓴다)
  for (const e of docs['overseas-mergers']?.events ?? []) {
    if (!recent(e.detectedAt)) continue;
    push(['A', 'B'].includes(e.tier) ? e.tier : 'C', W['overseas-mergers'], { kind: e.kind ?? '해외 기업결합 심사', id: e.id, date: e.date || e.detectedAt, company: e.company,
      fact: e.text, url: e.url, check: e.tier === 'C' ? undefined : hint(e.company, [e.country ?? '중국', '합작'], [], [e.country ?? '중국'], [], ['합작', '인수', '지분', '매각']) });
  }

  // 노르웨이 국부펀드(NBIM) 의결권(12-01): 등급은 수집기. 보도 대조는 회사 + 국부펀드·노르웨이(기사는 '노르웨이 국부펀드, ○○ 이사 선임 반대')
  // 투자 제외·관찰 목록(nbimx:, 12-01): 출입처 A만 보도 대조 — 출입처 아닌 한국 회사(B)는 이름이 영문이라 질의가 맞지 않는다(대조 없음 = 미확인)
  for (const e of docs['nbim-votes']?.events ?? []) {
    if (!recent(e.detectedAt)) continue;
    const off = e.tier === 'C' || (String(e.id ?? '').startsWith('nbimx:') && e.related);
    push(['A', 'B'].includes(e.tier) ? e.tier : 'C', W['nbim-votes'], { kind: e.kind ?? 'NBIM 의결권', id: e.id, date: e.date || e.detectedAt, company: e.company, fact: e.text, url: e.url,
      check: off ? undefined : hint(e.company, ['국부펀드', '노르웨이'], [], [], [], []) });
  }
  // 나라장터 부정당제재(11-29): 등급은 수집기(새 줄 A, 바뀜·종료일 전 사라짐 B, 관련 기업·기간 끝남 C). 보도 대조는 회사 + 부정당·입찰 제한(제재 기관 칸이 있으면 '기관 부정당' 질의도)
  for (const e of docs['procurement-sanctions']?.events ?? []) {
    if (!recent(e.detectedAt)) continue;
    push(['A', 'B'].includes(e.tier) ? e.tier : 'C', W['procurement-sanctions'], { kind: e.kind, id: e.id, date: e.detectedAt, company: e.company, fact: e.text, url: e.url,
      check: e.tier === 'C' ? undefined : hint(e.company, ['부정당', '입찰 제한', '입찰참가자격'], [], [], e.agency ? [e.company, e.agency] : []) });
  }

  // 출입처 공장이 있는 시·군의 고시·공고(새올): 출입처 이름+사업 낱말 A, 이름만 B, 제철소·산업단지 계획 등 C. 시·군별 첫 조회는 기준선.
  for (const x of docs['kr-local']?.items ?? []) {
    if (x.baseline || x.routine || !recent(x.firstSeen)) continue;  // routine: 이름 없는 일상 행정(수집기 표시)
    // 상세 페이지를 읽었으면 전체 제목·본문 앞부분(목록 제목은 '...'로 잘린다 — 10-31 울주 '#2ASU O...' → 'O2 COMPRESSOR ROOM 토건공사')
    const d = x.detail;
    // 12-20: 화성시 목록 제목이 '- 송산그린시티 … -'처럼 줄표로 시작했다 — 앞머리 줄표·가운뎃점은 떼고 적는다
    const title = String(d?.title ?? x.title ?? '').replace(/^[\s\-–·]+/, '');
    // 12-20: 공고번호가 시·군 이름으로 시작하면(「화성시 공고 제2026-4294호」) 앞에 시·군을 또 붙이지 않는다 — 오늘 화면 '화성시 화성시 공고'.
    // 목록에 번호 칸이 없는 곳(울산 남구)은 kr_official처럼 상세 본문의 고시공고번호(localNoticeNo)를 쓴다 — 전엔 '울산광역시 남구  「…」'로 빈칸 둘
    const no = localNoticeNo(x);
    const head = no && no.includes(x.city) ? no : [x.city, no].filter(Boolean).join(' ');
    // 첨부 공고문에서 뽑은 사업 개요가 있으면 본문 앞부분 대신(공사기간·시공자·규모가 본문보다 쓸모 있다 — 11-02 울주 고려아연 #2ASU)
    const outline = attachmentOutline(x, ['공사기간', '착공일', '발주자/시공자', '시공자', '규모', '공사비']);
    const body = outline ? ` · 첨부 개요: ${outline}` : d?.body ? ` · 본문: ${String(d.body).slice(0, 140)}${String(d.body).length > 140 ? '…' : ''}` : '';
    const scope = outline ? '제목·본문·첨부 개요 자동 추출(첨부 원문·회사 확인)' : d ? '제목·본문 앞부분 확인(첨부 원문·규모는 지자체·회사 확인)' : '제목만 확인(첨부 원문·규모는 지자체·회사 확인)';
    // 12-24: 수집기가 주유소 공사(울주 GS칼텍스 구영주유소 해체)를 A에서 B로 내렸으면 까닭을 붙인다
    const retail = x.retail ? ' · 주유소 공사라 B(공장·설비 변화 아님)' : '';
    push(x.tier ?? 'C', W['kr-local'], { kind: '지자체 고시·공고', id: x.id, date: x.date ?? String(x.firstSeen).slice(0, 10), company: x.company ?? x.city,
      fact: `${head} 「${title}」 · ${x.dept ?? '담당 부서 미기재'} · 등록 ${x.date ?? '?'}${body}${retail} — ${scope}`,
      url: x.url, check: x.tier === 'C' || !x.company ? undefined
        : localHint(x.company, x.city, title) });
  }

  // 국민연금 사업장(월 자료): 자사 사업장 가입자 급감·탈퇴·새 사업장·투자 낱말 공사 현장 A, 급증·변동·목록에서 빠짐·공사 현장 묶음 B.
  for (const e of docs['kr-workforce']?.events ?? []) {
    if (!recent(e.detectedAt)) continue;
    // 늘어난 '인력 변동'(지난달 대비 +max(15명, 1.5%) 이상, 급증 기준 max(30명, 3%) 미만)은 참고 — 공채 입사 같은 달마다의 출렁임이다
    // (10-31 운영: 한화솔루션 울산1 +15명·기아 본사 +112명(+1.7%)·현대위아 창원 +50명이 B '미보도 후보'로 떴다). 줄어든 변동은 B 그대로.
    const grew = /\(\+[\d,]+명/.test(String(e.text ?? ''));
    // 12-24 운영: 현대차 남양연구소 C지구 인증내구2동·인증시험3동 신축공사(첫 현장 적용 2023-10·11, 가입자 0명)가 '이번에 처음 잡힘'으로 B 두 줄 —
    // 1년 넘게 전에 시작해 지금 가입자가 0명인 현장은 끝났거나 멈춘 공사일 수 있어 '확인할 공식 변화'가 아니다. 참고(C)
    const oldEmpty = e.kind === '새 공사 현장' && OLD_EMPTY_SITE.test(workforceEventText(e));
    const tier = e.kind === '인력 변동' && grew ? 'C' : workforceEventTier(e);
    push(tier, W['kr-workforce'], { kind: e.kind, id: e.id, date: e.detectedAt, company: e.company,
      fact: `${workforceEventText(e)}${oldEmpty ? ' · 1년 넘게 전에 시작해 지금 가입자 0명인 현장(끝났거나 멈춘 공사일 수 있음)이라 참고'
        : oldEmptyBundle(e) ? ' · 묶음의 공사가 모두 1년 넘게 전에 시작해 지금 가입자 0명인 현장(끝났거나 멈춘 공사일 수 있음)이라 참고' : ''}`,
      check: tier === 'C' ? undefined : workforceCheck(e) });
  }

  // 노동위 회의 ↔ 노조 게시판 같은 회사 7일 안(11-04): 조정 신청과 노조 성명(파업·교섭 결렬)은 한 사건의 두 면이다 — 한 줄로 이어 보여 준다
  const WEEK = 7 * 86400000;
  const near = (list, company, at, dateOf) => (list ?? []).filter((y) => (y.company === company || (y.companies ?? []).includes(company))
    && Math.abs(Date.parse(dateOf(y)) - Date.parse(at)) <= WEEK);
  // 노조 글은 회사 이름이 제목에 든 것만(본문에만 이름이 있는 글은 다른 회사 이야기일 때가 많다), 날짜는 글 작성일(없으면 처음 본 때)
  const unionPosts = (docs['union-notices']?.posts ?? []).filter((y) => y.inTitle !== false);
  const laborNotices = docs['kr-labor']?.notices ?? [];
  const postDay = (y) => y.date ?? y.firstSeen;
  const meetingDay = (y) => `${y.day}T09:00:00+09:00`;
  // 노동위 조정 회의 다음 날 결과 확인(11-04): 조정 중지(쟁의권 확보)·성립·연장은 공개 일정에 나오지 않는다. A 조정 회의가 끝난 다음 날
  // 09시 날짜로 B를 다시 올려 자동 보도 대조(회의일 이후 기사만)에 태운다. '미보도 후보'면 결과를 노사에 물을 차례. 원래 항목을 킬했으면 안 올린다(parent).
  const todayKst = kstDate(now);
  for (const n of laborNotices) {
    if (!mediationPast(n, todayKst)) continue;
    const next = new Date(Date.parse(`${n.day}T09:00:00+09:00`) + 86400000);
    if (!Number.isFinite(next.getTime()) || !recent(next.toISOString())) continue;
    const killOf = laborPriorIds(n);
    push('B', W['kr-labor'], { kind: '노동위 조정 결과 확인', id: `${n.id}:result`, parent: n.id, ...(killOf.length ? { killOf } : {}), date: next.toISOString(), company: n.company,
      fact: `${n.commissionName ?? ''} ${n.meeting ?? ''} ${n.day} ${n.time ?? ''} 회의 지남 · 사건 ${n.caseNo} 「${n.caseName}」 — 조정 중지(쟁의권)·성립·연장 결과는 공개 일정에 나오지 않음. 회의일 이후 보도 대조가 '미보도 후보'면 노사에 결과 확인${laterMeetingNote(laterMeeting(n, laborNotices))}`,
      url: n.url, check: { ...hint(n.company, ['노사 교섭', '조정 결과']), after: n.day } });
  }
  // 노동위 회의: 출입처가 사건명 앞 당사자인 오늘 회의 — 노동쟁의 조정·교섭·부당노동행위 A, 그 밖의 구제신청(해고·징계 등) B
  for (const e of docs['kr-labor']?.events ?? []) {
    if (!recent(e.detectedAt)) continue;
    const day = /:(\d{4}-\d{2}-\d{2})$/.exec(String(e.id))?.[1];   // id 끝이 회의 날짜 — 노조 글은 회의 날짜 앞뒤 7일
    const posts = near(unionPosts, e.company, day ? `${day}T09:00:00+09:00` : e.detectedAt, postDay).slice(0, 2);
    const link = posts.length ? ` · 노조 게시판 같은 회사 글(7일 안): ${posts.map((y) => `「${String(y.title).slice(0, 50)}」(${y.board ?? ''} ${String(y.date ?? '').slice(5, 10)})`).join(' / ')}` : '';
    const killOf = laborPriorIds(e);
    push(['A', 'B'].includes(e.tier) ? e.tier : 'C', W['kr-labor'], { kind: e.kind, id: e.id, ...(killOf.length ? { killOf } : {}), date: e.detectedAt, company: e.company,
      fact: `${e.text}${link}`, url: e.url, check: hint(e.company, [e.word || '노동위']) });
  }

  // 지분·자사주 변동(11-04): 기자 기사 「주주가치 높인다며 산 자사주…KG스틸, 임직원 보상에 쓴다」(10-24)는 10-15 처분 결정과 10-23 임원 15명
  // 같은 날 보고로 쓸 수 있었다. 임원 집단 보고(같은 날 5명 이상)·일상 아닌 자사주 처분 결정만 B(공개 공시 — 각도는 기자가 만든다)
  for (const x of docs.governance?.items ?? []) {
    if (x.routine || !['임원 집단 보고', '자사주 처분 결정'].includes(x.kind) || !fresh(x, null, 'date')) continue;
    const treasury = x.kind === '자사주 처분 결정';
    push('B', W.governance, { kind: x.kind, id: x.groupKey ?? `treasury:${x.receiptNo}`, date: x.date, company: x.company, url: x.url ?? undefined,
      fact: treasury ? `${x.company} 자기주식 처분 결정 — ${x.reason}${x.period && x.period !== '~' ? ` · 처분 기간 ${x.period}` : ''} ${(x.tags ?? []).join(' ')}`
        : `${x.company} ${x.reporter} 같은 날 지분 보고 — ${x.reason} ${(x.tags ?? []).join(' ')}`,
      check: hint(x.company, [treasury ? '자사주' : '임원']) });
  }

  // 임원 명단 변화(kr-exec): A·B만. 공개 정기보고서지만 '새로 보임'은 두 기준일 사이 변화일 뿐 — 선임일·영입 경위는 회사 확인
  for (const e of docs['kr-exec']?.events ?? []) {
    if (!['A', 'B'].includes(e.tier) || !recent(e.detectedAt)) continue;
    const name = String(e.person?.name ?? '').trim();
    const flags = (e.flags ?? []).map((f) => f.text).filter(Boolean).join(' / ');
    push(e.tier, W['kr-exec'], { kind: `임원 ${e.kind}`, id: e.id, date: e.detectedAt, company: e.company, url: e.url ?? undefined,
      fact: `${e.text}${flags ? ` 〔표시: ${flags}〕` : ''} (보고서 명단 비교 — 선임일·영입 경위·사유는 회사 확인)`,
      check: name ? hint(e.company, [name, '인사'], [], [name]) : hint(e.company, ['인사', '감원']) });
  }

  // 12-24 화면: HD현대일렉트릭 소송 2줄 중 1줄이 '〔앞 보고서에도 있던 건 · 바뀐 줄〕'(한전 상대 소송의 기일 추가)인데 머리가
  // '앞 보고서에 없던 소송 2줄'이었다 — 있던 건의 바뀐 줄은 따로 센다
  const noteHead = (kind, lines) => {
    const changed = lines.filter((l) => String(l).startsWith('〔앞 보고서에도 있던 건')).length, fresh = lines.length - changed;
    if (!changed) return `앞 보고서에 없던 ${kind} ${lines.length}줄`;
    if (!fresh) return `앞 보고서에도 있던 ${kind} 건의 바뀐 줄 ${changed}줄`;
    return `앞 보고서와 달라진 ${kind} ${lines.length}줄(새 줄 ${fresh} · 있던 건의 바뀐 줄 ${changed})`;
  };
  // 정기보고서 숨은 대목(kr-report-notes, 11-15): 앞 보고서에 없던 제재·소송·연결 범위 줄. 전부 B. 대조 낱말은 새 줄에 적힌 제재 종류·기관 낱말(없으면 대목 이름).
  // 12-02 기자 결정: 매각예정·중단영업·보고기간 후 사건·작성기준일 이후 주요사항의 매각·철수 줄은 취재 단서 표시를 떼고 문서 알림(noteAlertable·docAlert)
  // late(감시 첫 실행·접수 이틀 뒤에 읽음)와 noteLines(새 줄 수)는 문서 알림 판단에 쓴다(docAlert).
  for (const e of docs['kr-report-notes']?.events ?? []) {
    // 12-07 타법인 출자 현황(장부가 감액·새 출자·전량 정리): 접수 14일보다 오래된 보고서를 처음 읽은 것은 기준선(화면에만)
    if (e.tier !== 'B' || !recent(e.detectedAt) || e.baseline) continue;
    const lines = (e.lines ?? []).map(String).filter((l) => !l.startsWith('…'));
    if (!lines.length) continue;
    const more = (e.lines ?? []).map(String).find((l) => l.startsWith('…'));
    const body = lines.join(' ').replace(/공정거래위원회/g, '공정위').replace(/금융감독원/g, '금감원').replace(/금융위원회/g, '금융위');
    const words = NOTE_WORDS.filter((w) => body.includes(w)).slice(0, 3);
    const filed = String(e.filed ?? '').replace(/^(\d{4})(\d{2})(\d{2})$/, '$2-$3');
    const y = { kind: `정기보고서 ${e.kind}`, id: e.id, date: e.detectedAt, company: e.company, url: e.url ?? undefined,
      note: e.kind, noteLines: lines.length + (more ? NOTE_ALERT_MAX : 0), late: Boolean(e.late),
      // 기일만 더해진 진행 상황(앞 보고서에도 있던 사건의 바뀐 줄인데 끝에 판결·합의 같은 결과 낱말이 없음)뿐이면 알림을 걸지 않는다
      // 보고기간 후 사건 중 배당·사채·자사주·차입·지급보증만 있는 것(대개 따로 공시된다)도 알림을 걸지 않는다 — 매각·인수·양도·청산·중단·재협의 같은 낱말이 든 줄이 있어야 한다
      // 11-17 기자 결정: 작성기준일 이후 주요사항(OCI Alabama 매각이 여기 한 줄이었다)도 보고기간 후 사건과 같은 규칙으로 알림
      noteRoutine: ['보고기간 후 사건', '작성기준일 이후 주요사항'].includes(e.kind)
        ? !lines.some((l) => NOTE_DEAL.test(l) && !/자기\s*주식|자사주/.test(l))
        : lines.every((l) => l.startsWith('〔앞 보고서에도 있던 건') && !NOTE_OUTCOME.test(l.slice(-130))),
      // 12-07 타법인 출자 현황(rptnote:…:inv…): 한 보고서 표의 기초·기말 값 — '앞 보고서에 없던 줄'이 아니다
      fact: /^rptnote:[^:]+:[^:]+:inv/.test(String(e.id ?? ''))
        ? `${e.company} ${e.period ?? ''} 보고서${filed ? `(접수 ${filed})` : ''} 타법인 출자 현황의 ${e.kind} ${lines.length}곳${more ? `(${more.replace(/^…\s*/, '')} 더)` : ''}: `
          + `${lines.slice(0, 2).map((l) => `「${l.slice(0, 220)}」`).join(' / ')}${lines.length > 2 ? ' …' : ''}`
          + ` (표 값 그대로 — 단위는 보고서 표 머리. 감액·정리 사유와 영향은 원문 주석·회사 확인${e.late ? ' · 접수 뒤 늦게 읽음' : ''})`
          + `${(e.pairs ?? []).length ? ` · 짝: ${(e.pairs ?? []).slice(0, 2).map((p) => String(p).slice(0, 160)).join(' / ')}` : ''}`
        : `${e.company} ${e.period ?? ''} 보고서${filed ? `(접수 ${filed})` : ''}에 ${noteHead(e.kind, lines)}${more ? `(${more.replace(/^…\s*/, '')} 더)` : ''}: `
        + `${lines.slice(0, 2).map((l) => `「${l.slice(0, 220)}」`).join(' / ')}${lines.length > 2 ? ' …' : ''}`
        + ` (자동 비교 — 서식이 바뀌면 옛 줄이 새 줄로 보일 수 있고, 사건 자체는 앞서 보도됐을 수 있다. 시점·금액·사유는 원문·회사 확인${e.late ? ' · 접수 뒤 늦게 읽음' : ''})`,
      check: hint(e.company, words.length ? words : ({ 제재: ['제재'], 소송: ['소송'], '보고기간 후 사건': ['매각'], '작성기준일 이후 주요사항': ['매각'], '매각예정·중단영업': ['매각'],
        '이행보증·자금보충': ['보증'], '이해관계자 거래(출자·처분)': ['출자'], 수주: ['수주'],
        '출자 법인 장부가 감액(평가손실)': ['지분', '손상'], '올해 새 출자': ['지분', '투자'], '출자 전량 정리(매각·청산 등)': ['지분', '매각'] }[e.kind] ?? ['자회사'])) };
    push('B', W['kr-report-notes'], noteAlertable(y) ? { ...y, lead: false } : y);   // push는 x의 lead가 앞선다
  }

  // 수시 임원 공시·타사 임원 명단(kr-exec-market): A·B만. 회사는 공시 낸 회사(타사면 그 회사) — 기사엔 그 사람 이름이 있어야 같은 건
  for (const e of docs['kr-exec-market']?.events ?? []) {
    if (!['A', 'B'].includes(e.tier) || !recent(e.detectedAt) || e.baseline) continue;   // 지난 소집공고 되짚기 후보는 기준선
    // 11-13 기자 결정: 다른 회사 임원 명단에 출입처 출신이 보인 것은 한 단계 내림(A→B, B는 화면에만) — 출입처 회사의 변화가 아니다.
    // 출입처·시장 전체의 독립이사 선임·중도퇴임·대표이사 변경·이사 후보는 그대로.
    const tierE = e.kind === '타사 등기임원' ? (e.tier === 'A' ? 'B' : 'C') : e.tier;
    if (tierE === 'C') continue;
    const name = String(e.person?.name ?? '').trim();
    const flags = (e.flags ?? []).map((f) => f.text).filter(Boolean).join(' / ');
    push(tierE, W['kr-exec-market'], { kind: `${e.source ?? '임원 공시'} · ${e.kind}`, id: e.id, date: e.detectedAt, company: e.company, url: e.url ?? undefined,
      fact: `${e.text}${flags ? ` 〔표시: ${flags}〕` : ''}${e.source === '임원 현황' ? ' (보고서 명단 비교 — 선임일·경위는 회사 확인)' : ''}`,
      check: name ? hint(e.company, [name, '인사'], [], [name]) : hint(e.company, ['인사']) });
  }

  // 문제 임원 점검(kr-exec-check): A·B. 법정 한도는 '사외이사', 과거 논란은 '논란' 낱말과 그 사람 이름으로 보도 대조
  for (const e of docs['kr-exec-check']?.events ?? []) {
    if (e.kind === '과거 논란 기사' && !(e.flags ?? []).some((f) => f.evidenceVersion === 'executive_article/v1')) continue;
    if (e.reviewStatus !== 'active') continue; // 과거 오탐·재검색 실패·구버전 미검증 기록은 알림으로 재노출하지 않음
    if (!['A', 'B'].includes(e.tier) || e.baseline || !recent(e.detectedAt)) continue;   // 첫 실행 표시는 kr_signals 목록으로만
    const name = String(e.person?.name ?? '').trim();
    const word = /논란 기사/.test(e.kind) ? '논란' : /공식 제재/.test(e.kind) ? '제재' : '사외이사';
    push(e.tier, W['kr-exec-check'], { kind: e.kind, id: e.id, date: e.detectedAt, company: e.company, url: e.url ?? undefined,
      fact: `${e.text} (확인할 단서 — 결격·비위 단정 아님, 회사·당사자 확인)`,
      check: name ? hint(e.company, [name, word], [], [name]) : hint(e.company, [word]) });
  }

  // 지방의회 회의록: 출입처 이름 대목에 인허가·불법·위반·오염·민원·특혜·감면·증설·이전·폐쇄·야적 낱말 B(수집기 A를 한 단계 내림 — 11-13 기자 결정, 그 밖은 저장만). 의원 질의는 주장
  for (const e of docs['council-minutes']?.events ?? []) {
    if (!recent(e.detectedAt)) continue;
    const t = String(e.text ?? '');
    // 11-30: 강원도의회 LS전선 대목은 '지방투자촉진보조금'인데 '감면'으로 찾았다 — 보조금이면 보조금으로
    // 12-06: '자재야적장'(장소 이름 — 울산시의회 S-OIL 매립장 임대 대목)은 불법이 아니다 — 야적 뒤에 '장'이 붙은 것은 뺀다
    const word = /야적(?!장)|불법|위반|행정처분/.test(t) ? '불법' : /오염|유출|악취/.test(t) ? '오염' : /보조금/.test(t) && !/감면|지방세/.test(t) ? '보조금'
      : /감면|특혜|지방세|체납/.test(t) ? '감면' : /증설|신설/.test(t) ? '증설' : /이전|폐쇄|철수/.test(t) ? '폐쇄' : '의회';
    const council = councilPlace(e.council);
    // 11-13 기자 결정: 한 단계 내림(A→B, B→C). 그날 A 16건 중 7건이 포항시의회 회의록 발언이었고 단독감이 없었다(11-12 한정어업 건은 접음).
    push(e.tier === 'A' ? 'B' : 'C', W['council-minutes'], { kind: e.kind ?? '지방의회 회의록', id: e.id, date: e.detectedAt, company: e.company,
      // 대조 시작일은 회의 날짜(11-30): 강원도의회 11-23 회의록이 11-28에 감지돼 '11-25 이후'만 찾았다 — 지역 기사는 회의 당일·이튿날 나온다
      fact: e.text, url: e.url ?? undefined, check: withSince(hint(e.company, [word], [], council ? [council] : []), minutesDay(e.text)) });
  }

  // 국회 회의록: 수집기 A(사건 낱말 + 회의일 14일 안)를 B로(지방의회 회의록과 같이 한 단계 내림 — 새 감시라 기자 판정이 쌓일 때까지). 의원 질의는 주장
  for (const e of docs['assembly-minutes']?.events ?? []) {
    if (!recent(e.detectedAt)) continue;
    const t = String(e.text ?? '');
    const word = assemblyWord(t);
    // 기사는 위원회 이름을 안 쓸 때가 많아 대조 필수 낱말로 넣지 않는다(지방의회는 의회 이름 필수)
    // B: 국정감사 서면질의·답변서가 올라온 날 한 줄(11-18) — 그대로 B
    push(['A', 'B'].includes(e.tier) ? 'B' : 'C', W['assembly-minutes'], { kind: e.kind ?? '국회 회의록', id: e.id, date: e.detectedAt, company: e.company || undefined,
      // 회의록은 회의 날짜부터(11-30, 지방의회와 같다). 서면질의·답변서·보고서는 올라온 날 처음 공개라 감지 시각 그대로
      fact: e.text, url: e.url ?? undefined, check: e.kind === '국회 회의록' ? withSince(hint(e.company, [word, '국회']), minutesDay(e.text)) : hint(e.company, [word, '국회']) });
  }

  // 노조 성명·보도자료: 사망·사고·파업·매각·분할·가처분 등 A, 그 밖 B(이름이 본문에만 있으면 한 단계 내림). 노조 발표는 한쪽 주장
  for (const e of docs['union-notices']?.events ?? []) {
    if (!recent(e.detectedAt)) continue;
    const t = String(e.title ?? '');
    // 12-01: 「현대차비정규직지회 직접고용·해고자복직 촉구 결의대회」가 '해고'로 "현대차 감원" 대조가 됐다 — 불법파견·직접고용·비정규직은
    // 따로 찾는다(해고자 복직은 감원이 아니다)
    const word = /사망|숨|중대재해|끼임|추락|폭발|화재|사고/.test(t) ? '사고' : /파업|쟁의|결렬/.test(t) ? '파업' : /매각|분할/.test(t) ? '인수'
      : /불법\s*파견|직접\s*고용|비정규직|하청/.test(t) ? '불법파견'
      : /구조조정|희망퇴직|해고(?!자\s*복직)/.test(t) ? '감원' : /가처분|고발|고소/.test(t) ? '고발' : /교섭/.test(t) ? '교섭' : '노조';
    const own = unionPosts.find((y) => y.id === e.id);
    const cases = near(laborNotices, e.company, own ? postDay(own) : e.detectedAt, meetingDay).slice(0, 2);
    const link = cases.length ? ` · 노동위 같은 회사 회의(7일 안): ${cases.map((y) => `${y.commissionName ?? ''} ${String(y.day).slice(5)} ${y.caseNo} 「${String(y.caseName).slice(0, 40)}」`).join(' / ')}` : '';
    push(['A', 'B'].includes(e.tier) ? e.tier : 'C', W['union-notices'], { kind: e.kind ?? '노조 성명·보도자료', id: e.id, date: e.detectedAt, company: e.company,
      fact: `${e.text}${link}`, url: e.url, check: hint(e.company, [word]) });
  }

  // 타사 공시 속 출입처: 자산·영업·지분 거래 상대·공급계약 해지·영업정지 공시에 이름 A, 공급계약 500억원 이상 A·그 밖 B, 생산중단·투자판단 B. 기사엔 상대 회사 이름이 있어야 같은 건
  for (const e of docs['dart-counterparty']?.events ?? []) {
    if (!recent(e.detectedAt)) continue;
    const rep = String(e.report ?? '');
    // 12-01: 정정 공시의 큰 변경(수집기 '큰 변경: 계약금액 총액 +27%')은 그 변경 낱말로 찾는다 — 원 계약 기사('공급')는 따로 있다
    // (SGC E&C → OCI 토쿠야마 계약금액 1,014억→1,288억 정정이 "OCI 공급"으로 대조됐다)
    const big = /큰 변경: ([^·]*)/.exec(String(e.text ?? ''))?.[1] ?? '';
    const word = /해지|취소/.test(big) ? '해지' : /금액[^,]*\+\d/.test(big) ? '증액' : /금액[^,]*-\d/.test(big) ? '감액' : /개월|종료일|기간/.test(big) ? '연장'
      : /해지/.test(rep) ? '해지' : /생산중단/.test(rep) ? '감산' : /공급계약|단일판매/.test(rep) ? '공급' : /합병/.test(rep) ? '합병'
      : /분할/.test(rep) ? '분할' : /양수|양도|영업|취득|처분/.test(rep) ? '인수' : '거래';
    const filer = String(e.filer ?? '').replace(/주식회사|㈜|\(주\)/g, '').trim();
    // 대조 시작일은 접수일(11-30): 접수번호 앞 8자리 — 원문 API가 늦게 파일을 주면(파일 없음 대기, 그날 접수한 전자공시는 다음 날까지 — 11-30 탐침) 감지가 하루 넘게 늦을 수 있다
    const filed = /^dcp:(\d{4})(\d{2})(\d{2})\d{6}$/.exec(String(e.id ?? ''));
    const h = hint(e.company, [word], [], filer ? [filer] : []);
    // 12-11: 양수도·합병·분할은 기사 제목이 '인수·매각'보다 통합·재편·출자·양도로 쓴다 — 여천NCC 「영업양수결정」(한화솔루션 여수 PE 9,017억)이
    // 「한화솔루션, 여천NCC에 2725억 투입…석화 통합 속도」 등 4일 새 기사 100건 넘게 났는데 '미보도 후보'였다. 공시 회사(must)가 기사에 있어야 하니 넓혀도 다른 건이 덜 붙는다
    const deal = h && COUNTERPARTY_DEAL_ALT[word] ? { ...h, alts: { ...h.alts, [word]: COUNTERPARTY_DEAL_ALT[word] } } : h;
    push(['A', 'B'].includes(e.tier) ? e.tier : 'C', W['dart-counterparty'], { kind: e.kind ?? '타사 공시', id: e.id, date: e.detectedAt, company: e.company,
      fact: e.text, url: e.url, check: withSince(deal, filed ? `${filed[1]}-${filed[2]}-${filed[3]}` : null) });
  }

  // 인도 법인 공시(NSE): 현대차 인도법인 — 인수·설비·로열티 A, 이사회 결과·보도자료·임원 변경 B. 기사 제목엔 '인도'가 있어야 같은 건
  const MGMT = /director|management|key managerial|kmp|appoint|resign/i;
  const indiaWord = (e) => {
    const subj = `${e.subject ?? ''} ${e.text ?? ''}`;   // 종류(Updates 등)만으로는 모자라 설명 문장까지 본다
    // 12-22 운영: '인도'가 사건 낱말이라 현대차 인도 기사면 다 맞았다 — 12-14 가격 인상 공시가 「현대차·기아, 인도서 연간 판매 첫 90만대 돌파」로,
    // 12-09 R&D센터 착공 보도자료가 「인도, 11월 자동차 소매 판매 역대 최고」로 '관련 보도 있음'이 돼 단독 데스크에서 빠졌다. '인도'는 지명(places)으로
    // 질의만 좁히고 제목 판정은 사건 낱말로. text에 든 첨부 첫머리(땅 배정·가격 인상)도 본다. '공장'은 흔한 말이라 '신설'(증설·착공 등)로
    // 12-23 운영: 'Change in Management' 공시의 첨부 첫머리가 'Outcome of Board Meeting'이라 '이사회'로, 'Resignation of Director'가 '선임'으로 찾았다 —
    // 종류(subject)가 임원 변경이면 그것부터, 낱말은 '인사'(선임·사임·교체·임명 등 바꿔 쓰는 말이 ALT에 있음)
    const word = MGMT.test(e.subject ?? '') ? '인사' : /acqui|amalgamat|merger/i.test(subj) ? '인수' : /\b(?:allotment|acquisition|purchase|lease) of (?:the )?land\b|\bland (?:allotment|parcel)\b/i.test(subj) ? '부지'
      : /plant|capacity|expansion|capex|capital expenditure/i.test(subj) ? '신설' : /price (?:increase|hike|revision)/i.test(subj) ? '가격 인상'
        : /\bR&D\b|research (?:and|&) development/i.test(subj) ? '연구소'
          : /board meeting/i.test(subj) ? '이사회' : MGMT.test(subj) ? '인사'
            : /rating/i.test(subj) ? '신용등급' : /royalt|related party/i.test(subj) ? '로열티' : null;
    return word;
  };
  // 12-24 운영: 12-23 현대차 인도법인 이사회 하나(경영진 교체)가 'Outcome of Board Meeting'·'Change in Management'·'Change in Directors/KMP'·
  // 'Resignation of Director/KMP' 네 공시로 B 넉 줄을 차지했다(둘은 첨부 첫머리까지 같은 'Outcome of Board Meeting – December 23, 2026').
  // 같은 회사·같은 공시일의 이사회·임원 변경 공시는 한 줄로 묶는다 — A(MD·CEO 변경)가 있으면 그 줄, 없으면 임원 변경 줄이 앞(대조 낱말 '인사'), 나머지 id는 aka
  const india = (docs['india-filings']?.events ?? []).filter((e) => recent(e.detectedAt)).map((e) => ({ e, word: indiaWord(e) }));
  // 공시 시각이 글에 적힌 줄만 묶는다(수집기가 'NSE 공시(YYYY-MM-DD HH:MM KST)'로 적음) — 시각 없는 줄은 어느 날 공시인지 몰라 그대로
  const filedDay = (e) => (/NSE 공시\((\d{4}-\d{2}-\d{2})/.exec(String(e.text ?? '')) ?? [])[1];
  const boardDay = new Map();
  for (const x of india) {
    if ((x.word !== '인사' && x.word !== '이사회') || !filedDay(x.e)) continue;
    const k = `${x.e.company}|${filedDay(x.e)}`;
    boardDay.set(k, [...(boardDay.get(k) ?? []), x]);
  }
  const folded = new Set();
  const foldNote = new Map();
  for (const g of boardDay.values()) {
    if (g.length < 2) continue;
    const rank = (x) => (x.e.tier === 'A' ? 0 : 2) + (x.word === '인사' ? 0 : 1);
    const [lead, ...rest] = [...g].sort((a, b) => rank(a) - rank(b) || String(a.e.text ?? '').localeCompare(String(b.e.text ?? '')));
    for (const x of rest) folded.add(x);
    foldNote.set(lead, rest);
  }
  for (const x of india) {
    if (folded.has(x)) continue;
    const { e, word } = x;
    const rest = foldNote.get(x) ?? [];
    const fact = rest.length ? `${e.text} · 같은 날(${filedDay(e)}) 이사회·임원 공시 ${rest.length}건 더: ${[...new Set(rest.map((r) => r.e.subject || '종류 미기재'))].join(' · ')}`
      + ' — 한 이사회 결과로 보여 한 줄로 묶음(하나씩은 partner_filings source=NSE)' : e.text;
    // 12-23: 사건을 못 고른 공시(Updates·Clarification)에 '인도법인'을 붙이면 「현대차 인도법인 ○○」 기사가 다 맞는다 — 회사·지명뿐이라 사건 낱말 없음(대조 안 함)
    push(['A', 'B'].includes(e.tier) ? e.tier : 'C', W['india-filings'], { kind: e.kind ?? '인도 법인 공시', id: e.id, ...(rest.length ? { aka: rest.map((r) => r.e.id) } : {}),
      date: e.detectedAt, company: e.company, fact, url: e.url, check: hint(e.company, word ? ['인도', word] : ['인도'], ['인도'], ['인도']) });
  }

  // 굴뚝 자동측정(TMS): 사업장 가동 중단 신호·(14일 넘게 지켜본 뒤의) 새 배출구·새 사업장 A, 배출구 멈춤·목록에서 빠짐·재가동 B. 측정값만으로는 정지·정비·점검을 가르지 못한다.
  // 같은 초과(같은 배출구·같은 물질·같은 시작 측정)는 처음 초과 → 초과 지속 → 장기 초과로 이어지며 줄이 하나씩 더 생긴다 — 11-22 화면: LG화학 여수 52번
  // 일산화탄소가 B '장기 초과' 아래 C '초과'·'초과 지속'으로 두 번 더 깔렸다. 더 뒤 단계가 있으면 앞 단계의 참고(C) 줄은 접는다(장기 초과 글에 처음 값이 들어 있다)
  const EXC_STAGE = { exceed: 0, exceed2: 1, exceedlong: 2 };
  const excTop = new Map();
  for (const e of docs['kr-stacks']?.events ?? []) {
    const mm = /^stk:(exceed|exceed2|exceedlong):(.+)$/.exec(String(e.id ?? ''));
    if (!mm || !recent(e.detectedAt)) continue;
    excTop.set(mm[2], Math.max(excTop.get(mm[2]) ?? -1, EXC_STAGE[mm[1]]));
  }
  // 되풀이 초과(11-23): 같은 배출구·같은 물질이 최근 7일 따로 시작한 초과 4번 이상이면 B 한 줄(한 번씩은 짧은 초과 C라도). 11-23 기준 7일 기록 —
  // 세아창원특수강 193번 질소산화물 5번(11-20~11-22, 최대 기준의 1.9배)·두산에너빌리티 30번 질소산화물 5번(11-17~11-19), 3번은 포스코 광양 37번 황산화물 하나,
  // 나머지는 1~2번. id는 4번째 초과의 시작일로(새 초과가 붙어도 같은 줄 — 날마다 새 줄을 만들지 않는다)
  const REPEAT_MIN = 4;
  const repeat = new Map();
  const repKeys = new Set();   // B '되풀이 초과'를 낸 회사|사업장|배출구|물질 — 같은 열쇠의 참고(C) 초과 줄은 아래에서 뺀다
  for (const e of docs['kr-stacks']?.events ?? []) {
    const p = String(e.id ?? '').split(':');
    if (p[0] !== 'stk' || !/^exceed(?:2|long)?$/.test(p[1] ?? '') || p.length < 7) continue;
    const t = Date.parse(e.detectedAt);
    if (!Number.isFinite(t) || now - t > 7 * 86400000) continue;
    const key = `${p[2]}|${p[3]}|${p[4]}|${p[5]}`;
    if (!repeat.has(key)) repeat.set(key, { eps: new Map(), company: e.company, site: e.site, last: e });
    const g = repeat.get(key);
    const start = p.slice(6).join(':');
    const mm = /배출구 (\S+)번 (\S+?) 측정값 ([\d.]+)(?:이|가) 배출허용기준 ([\d.]+)(?:을|를) 넘음\(기준의 ([\d.]+)배/.exec(String(e.text ?? ''));
    const ep = g.eps.get(start) ?? { t, max: null };
    ep.t = Math.min(ep.t, t);
    if (mm && (!ep.max || Number(mm[3]) > Number(ep.max.v))) ep.max = { v: mm[3], lim: mm[4], ratio: mm[5], code: mm[1], gas: mm[2] };
    g.eps.set(start, ep);
    if (t > Date.parse(g.last.detectedAt)) g.last = e;
  }
  for (const [key, g] of repeat) {
    if (g.eps.size < REPEAT_MIN || !recent(g.last.detectedAt)) continue;
    const eps = [...g.eps.entries()].sort((a, b) => a[1].t - b[1].t);
    const top = eps.map(([, v]) => v.max).filter(Boolean).sort((a, b) => Number(b.v) - Number(a.v))[0];
    const [co, siteId, code, gas] = key.split('|');
    const cross = eps[REPEAT_MIN - 1][0].slice(0, 10);
    repKeys.add(key);
    push('B', W['kr-stacks'], { kind: '배출허용기준 되풀이 초과', id: `stkrep:${co}:${siteId}:${code}:${gas}:${cross}`, date: g.last.detectedAt, company: g.company, site: g.site,
      fact: `${g.site ?? siteId} 배출구 ${top?.code ?? code}번 ${subjectJosa(top?.gas ?? gas)} 최근 7일 배출허용기준을 ${eps.length}번 따로 넘음(${kstMD(eps[0][1].t)}~${kstMD(eps[eps.length - 1][1].t)}`
        + `${top ? `, 최대 ${top.v} — 기준 ${top.lim}의 ${top.ratio}배` : ''}) — 한 번씩은 짧은 초과(참고)지만 되풀이돼 B · 실시간 자동측정 값(확정 전), 측정기 점검·교정 값일 수 있음`
        + ` — 초과 판정·행정처분은 한국환경공단·관할 지자체 확인 — 같은 배출구·물질의 참고(C) 초과 줄은 이 줄에 합침, 하나씩은 kr_official(section=stacks, company=${g.company})`,
      check: stackHint({ kind: '배출허용기준 초과', company: g.company, site: g.site, text: g.last.text }) });
  }
  // 같은 사업장 '가동 중단 신호'(stk:down:회사:사업장:날짜)는 날마다 새 줄이 생기고, 새 줄에 앞서 멈춘 배출구까지 다시 적힌다 — 11-23 월요일 72시간 화면:
  // KG스틸 당진 11-21·11-22 두 줄이 B에 따로 떴다. 창 안에 같은 사업장의 더 뒤 줄(참고 아님)이 있으면 앞 줄은 참고(C)로 내리고 뒤 줄을 가리킨다
  const stackTier = (e) => (maintFolded(e, maint) || /보수·가동중지 (전환|해제)/.test(e.kind ?? '') ? 'C' : e.tier ?? 'B');
  const downLast = new Map();
  for (const e of docs['kr-stacks']?.events ?? []) {
    const dm = /^stk:down:(.+):(\d{4}-\d{2}-\d{2})$/.exec(String(e.id ?? ''));
    if (!dm || !recent(e.detectedAt) || stackTier(e) === 'C') continue;
    if (!downLast.has(dm[1]) || dm[2] > downLast.get(dm[1])) downLast.set(dm[1], dm[2]);
  }
  // 기자 판정(정기보수 메모)으로 접은 사업장의 멈춤·빠짐 줄은 사업장마다 한 줄로 — 11-23 72시간 화면: 현대제철 순천공장 C가 '오래 멈춤' 30번·25번,
  // '가동 중단 신호'로 석 줄(모두 같은 메모 '정기보수(순천·당진 배출구 가동중지)', 12-07까지 접음). 가장 최근 줄 글을 싣고 나머지는 개수·종류만
  const maintLots = new Map();
  const goneLots = new Map();
  const cycLots = new Map();
  const excLots = new Map();
  const longLots = new Map();
  for (const e of docs['kr-stacks']?.events ?? []) {
    if (!recent(e.detectedAt)) continue;
    // 예전 이름('보수·가동중지 전환·해제', 11-03 11:45 첫 읽기 17개 사업장 B)은 C. 새 이름('가동중지 전환·해제')은 굴뚝 감시가 정한 등급 그대로
    const m = maintFolded(e, maint);
    let tier = stackTier(e);
    const em = /^stk:(exceed|exceed2|exceedlong):(.+)$/.exec(String(e.id ?? ''));
    if (em && tier === 'C' && EXC_STAGE[em[1]] < excTop.get(em[2])) continue;
    // 11-23 화면: 세아창원특수강 193번 질소산화물이 B '되풀이 초과'(5번)와 C '초과 묶음'(193번 2번)에 겹쳐 실렸다 — 참고 줄은 B 한 줄로
    if (em && tier === 'C' && repKeys.has(String(e.id).split(':').slice(2, 6).join('|'))) continue;
    const dm = /^stk:down:(.+):(\d{4}-\d{2}-\d{2})$/.exec(String(e.id ?? ''));
    const later = dm && downLast.get(dm[1]) > dm[2] ? downLast.get(dm[1]) : null;
    if (later) tier = 'C';
    const row = { kind: e.kind, id: e.id, date: e.detectedAt, company: e.company, site: e.site, ...(later ? { stackEarlier: true } : {}),
      fact: `${later ? `〔같은 사업장 ${later.slice(5)} 줄에 이어짐 — 그 줄에 앞서 멈춘 배출구까지 적힘〕 ` : ''}${m ? `${e.text} · ⓘ 기자 판정(${kstMD(m.at)} '${m.reason}') — ${kstMD(m.until)}까지 이 사업장 멈춤·빠짐 신호는 접음` : e.text}`,
      check: later ? undefined : stackHint(e) };
    const lot = m && tier === 'C' ? stackSiteKey(e.id) : null;
    const gone = !lot && tier === 'C' && /^stk:gone:/.test(String(e.id ?? '')) ? stackSiteKey(e.id) : null;
    // 같은 사업장의 참고(C) 배출구 단위 줄(멈춤 신호·가동중지 전환·해제·오래 멈춤). 사업장 단위 '가동 중단·재가동 신호'는 보도 대조가 붙을 수 있어 따로 둔다
    const cyc = !lot && !gone && tier === 'C' && !later && /^stk:(?:stop|halt|resume|longstop):/.test(String(e.id ?? '')) ? stackSiteKey(e.id) : null;
    // 같은 사업장의 참고(C) 배출허용기준 초과 줄(처음 초과·초과 지속 — 더 뒤 단계가 있으면 위에서 이미 접음)
    const exc = !lot && !gone && !cyc && tier === 'C' && /^stk:exceed2?:/.test(String(e.id ?? '')) ? stackSiteKey(e.id) : null;
    // 같은 사업장 B 장기 초과 줄(아래에서 한 줄로)
    const lng = !lot && !gone && !cyc && !exc && !later && tier === 'B' && em?.[1] === 'exceedlong' ? stackSiteKey(e.id) : null;
    if (lot) {
      if (!maintLots.has(lot)) maintLots.set(lot, []);
      maintLots.get(lot).push({ e, row, m });
    } else if (gone) {
      if (!goneLots.has(gone)) goneLots.set(gone, []);
      goneLots.get(gone).push({ e, row });
    } else if (cyc) {
      if (!cycLots.has(cyc)) cycLots.set(cyc, []);
      cycLots.get(cyc).push({ e, row });
    } else if (exc) {
      if (!excLots.has(exc)) excLots.set(exc, []);
      excLots.get(exc).push({ e, row });
    } else if (lng) {
      if (!longLots.has(lng)) longLots.set(lng, []);
      longLots.get(lng).push({ e, row });
    } else push(tier, W['kr-stacks'], row);
  }
  // 12-24 화면: 포스코 포항제철소 14번·15번 황산화물이 12-19 같은 날 시작한 장기 초과로 B 두 줄(12-19 21:31·12-20 00:20)이 따로 떴다 —
  // 같은 사업장 B 장기 초과는 가장 최근 줄 하나에 다른 배출구 값을 붙여 한 줄로(앞 줄 판정·알림은 aka로 이어짐)
  for (const list of longLots.values()) {
    if (list.length < 2) { for (const { row } of list) push('B', W['kr-stacks'], row); continue; }
    list.sort((a, b) => String(b.e.detectedAt).localeCompare(String(a.e.detectedAt)));
    const [lead, ...rest] = list;
    const others = rest.map(({ e }) => {
      const mm = /배출구 (\S+)번 (\S+?) 측정값 ([\d.]+)(?:이|가) 배출허용기준 ([\d.]+)(?:을|를) 넘음\(기준의 ([\d.]+)배/.exec(String(e.text ?? ''));
      return mm ? `${mm[1]}번 ${mm[2]} ${mm[3]}(기준 ${mm[4]}의 ${mm[5]}배, ${kstMD(Date.parse(e.detectedAt))} 잡힘)` : String(e.text ?? '').slice(0, 80);
    });
    push('B', W['kr-stacks'], { ...lead.row, aka: rest.map(({ e }) => e.id),
      fact: `${lead.row.fact} · 같은 사업장 다른 배출구 장기 초과 ${rest.length}줄 함께: ${others.join(' · ')} — 한 줄로 묶음(하나씩은 kr_official(section=stacks, company=${lead.e.company}))` });
  }
  // 같은 사업장 참고(C) 초과 줄이 셋 이상이면 한 줄로 — 11-23 72시간 화면: 세아창원특수강 193번 질소산화물이 11-21 03:20·11-22 15:20·20:40
  // 따로 C(최대 200.98, 기준 105의 1.9배), 195번 11-23 한 줄. 배출구·물질별 횟수·최대값·배수·기간(되풀이 초과 자체가 단서일 수 있어 숫자를 남긴다)
  for (const list of excLots.values()) {
    if (list.length < 3) { for (const { row } of list) push('C', W['kr-stacks'], row); continue; }
    list.sort((a, b) => String(b.e.detectedAt).localeCompare(String(a.e.detectedAt)));
    const head = list[0].e;
    const by = new Map();
    for (const { e } of list) {
      const mm = /배출구 (\S+)번 (\S+?) 측정값 ([\d.]+)(?:이|가) 배출허용기준 ([\d.]+)(?:을|를) 넘음\(기준의 ([\d.]+)배/.exec(String(e.text ?? ''));
      const key = mm ? `${mm[1]}번 ${mm[2]}` : '번호 미상';
      if (!by.has(key)) by.set(key, { n: 0, max: null, limit: mm?.[4], times: [] });
      const g = by.get(key);
      g.n += 1;
      g.times.push(Date.parse(e.detectedAt));
      if (mm && (!g.max || Number(mm[3]) > Number(g.max[0]))) g.max = [mm[3], mm[5]];
    }
    const md = (t) => kstMD(t);
    const parts = [...by.entries()].sort((a, b) => b[1].n - a[1].n).map(([k, g]) => {
      const ts = g.times.filter(Number.isFinite).sort((a, b) => a - b);
      const span = ts.length ? (md(ts[0]) === md(ts[ts.length - 1]) ? md(ts[0]) : `${md(ts[0])}~${md(ts[ts.length - 1])}`) : '';
      return `${k} ${g.n}번(${g.max ? `${g.n > 1 ? '최대 ' : ''}${g.max[0]}, 기준 ${g.limit}의 ${g.max[1]}배` : '값 미상'}${span ? `, ${span}` : ''})`;
    });
    push('C', W['kr-stacks'], { kind: '배출허용기준 초과 묶음', id: `stkxlot:${head.id}`, date: head.detectedAt, company: head.company, site: head.site,
      fact: `같은 사업장 배출허용기준 초과 참고(C) ${list.length}줄 묶음: ${head.site} — ${parts.slice(0, 6).join(' · ')}${parts.length > 6 ? ' 외' : ''}`
        + ` — 실시간 자동측정 값(확정 전), 측정기 점검·교정 값일 수 있음 — 초과 판정·행정처분은 한국환경공단·관할 지자체 확인 — 하나씩은 kr_official(section=stacks, company=${head.company})` });
  }
  // 같은 사업장 참고(C) 굴뚝 줄이 셋 이상이면 한 줄로 — 11-23 72시간 화면: 동국씨엠 부산공장 59번이 '멈춤 신호'(11-21)→'가동중지 해제'(11-22 15:20)→
  // '가동중지 전환'(18:20)→'멈춤 신호'(11-23), 4번 '멈춤 신호'(11-20)로 C 다섯 줄. 배출구 번호·종류별 수·기간과 가장 최근 줄 글(id는 stkclot:<가장 최근 줄 id>)
  for (const list of cycLots.values()) {
    if (list.length < 3) { for (const { row } of list) push('C', W['kr-stacks'], row); continue; }
    list.sort((a, b) => String(b.e.detectedAt).localeCompare(String(a.e.detectedAt)));
    const head = list[0].e;
    const kinds = {};
    for (const { e } of list) kinds[e.kind] = (kinds[e.kind] ?? 0) + 1;
    // 배출구 번호는 '59번(평소 …'·'59번(직전 값 …'·"59번('가동중지' …" 꼴만 — '최근 30일 앞선 멈춤 4번(11-06 …'의 횟수를 번호로 읽지 않게(11-23 운영: 59·4·3·2번)
    const codes = [...new Set(list.flatMap(({ e }) => [...String(e.text ?? '').matchAll(/(?:^|[\s,(—-])([0-9A-Za-z-]{1,8})번\((?:평소|직전|')/g)].map((mm) => mm[1])))];
    const md = (v) => kstMD(Date.parse(v));
    push('C', W['kr-stacks'], { kind: '굴뚝 참고 줄 묶음', id: `stkclot:${head.id}`, date: head.detectedAt, company: head.company, site: head.site,
      fact: `같은 사업장 굴뚝 참고(C) ${list.length}줄 묶음: ${head.site}${codes.length ? ` — 배출구 ${codes.slice(0, 8).join('·')}번${codes.length > 8 ? ' 외' : ''}` : ''}`
        + ` · ${Object.entries(kinds).sort((a, b) => b[1] - a[1]).map(([k, n]) => `${k} ${n}`).join(' · ')}(${md(list[list.length - 1].e.detectedAt)}~${md(head.detectedAt)})`
        + ` — 가장 최근 줄: ${clipAt(String(head.text ?? ''), 160)} — 하나씩은 kr_official(section=stacks, company=${head.company})` });
  }
  // 같은 사업장 '배출구 목록에서 빠짐'(참고 C)은 한 줄로 — 11-23 72시간 화면: S-OIL 온산공장 4·51·6·69번이 실행마다 따로 C 넉 줄.
  // 배출구 번호·기간·다시 나타난 수를 적고 가장 최근 줄 글을 싣는다(id는 stkgone:<가장 최근 줄 id> — 새 줄이 붙으면 다시 뜬다)
  for (const list of goneLots.values()) {
    if (list.length < 2) { for (const { row } of list) push('C', W['kr-stacks'], row); continue; }
    list.sort((a, b) => String(b.e.detectedAt).localeCompare(String(a.e.detectedAt)));
    const head = list[0].e;
    const codes = [...new Set(list.map(({ e }) => String(e.id).split(':')[4]).filter(Boolean))];
    const back = list.filter(({ e }) => /다시 나타남/.test(e.text ?? '')).length;
    const md = (v) => kstMD(Date.parse(v));
    push('C', W['kr-stacks'], { kind: '배출구 목록 빠짐 묶음', id: `stkgone:${head.id}`, date: head.detectedAt, company: head.company, site: head.site,
      fact: `같은 사업장 배출구 목록 빠짐 ${list.length}줄 묶음: ${head.site} — 배출구 ${codes.slice(0, 12).join('·')}번${codes.length > 12 ? ' 외' : ''}`
        + `(${md(list[list.length - 1].e.detectedAt)}~${md(head.detectedAt)})${back ? ` · 그중 ${back}줄은 이후 다시 나타남(일시적 누락)` : ''}`
        + ` — 가장 최근 줄: ${head.text} — 하나씩은 kr_official(section=stacks, company=${head.company})` });
  }
  for (const list of maintLots.values()) {
    if (list.length < 2) { for (const { row } of list) push('C', W['kr-stacks'], row); continue; }
    list.sort((a, b) => String(b.e.detectedAt).localeCompare(String(a.e.detectedAt)));
    const { e: head, m } = list[0];
    const md = (v) => kstMD(Date.parse(v));
    const kinds = {};
    for (const { e } of list) kinds[e.kind] = (kinds[e.kind] ?? 0) + 1;
    const place = (/([가-힣]{2})(?=\s*(?:\d*공장|제철소|사업장|제련소))/.exec(String(head.site ?? '').replace(/^.*?[)㈜]\s*/, '')) ?? [])[1];
    push('C', W['kr-stacks'], { kind: '기자 판정으로 접은 굴뚝 줄 묶음', id: `stkmaint:${head.id}`, date: head.detectedAt, company: head.company, site: head.site,
      fact: `기자 판정으로 접은 사업장 ${head.site}: 굴뚝 멈춤·빠짐 줄 ${list.length}개(${md(list[list.length - 1].e.detectedAt)}~${md(head.detectedAt)} · `
        + `${Object.entries(kinds).map(([k, n]) => `${k} ${n}`).join(' · ')}) — 가장 최근 줄: ${head.text}`
        + ` · ⓘ 기자 판정(${kstMD(m.at)} '${m.reason}') — ${kstMD(m.until)}까지 이 사업장 멈춤·빠짐 신호는 접음`
        + ` — 하나씩은 kr_official(section=stacks, company=${place ?? head.company})` });
  }

  // 영국 Companies House 새 법인: 출입처 본사가 지배 주주(PSC)로 적히면 A, 지배 주주 미기재·본사 전체 이름이면 B, 이름만 같으면 C.
  const rg = docs['overseas-registry'];
  const rgBase = baselineOf(rg?.companies ?? []);
  for (const x of rg?.companies ?? []) {
    if (!fresh(x, rgBase, 'created')) continue;
    push(x.tier ?? 'C', W['overseas-registry'], { kind: '영국 법인 설립', id: x.id, date: x.created ?? x.firstSeen, company: x.company,
      fact: `영국 법인 설립 등기: ${x.name}(${x.number}) · 설립 ${x.created ?? '?'} · SIC ${(x.sic ?? []).join(',') || '미기재'}${(x.psc ?? []).length ? ` · 지배 주주 ${x.psc.slice(0, 2).join(', ')}` : ' · 지배 주주 미기재'}${x.pscMatch ? '' : x.tier === 'B' ? ' — 지배 주주 아직 미기재, 이름이 본사 전체 이름(본사 법인인지 확인)' : ' — 출입처 본사 지배 주주 아님(이름만 같음)'}`,
      url: x.url, check: x.tier === 'C' ? undefined : hint(x.company, ['영국', '법인'], ['영국']) });
  }
  // 12-07: 출입처 출자 영국 법인의 법정관리·청산·해산 서류·상태(수집기 등급: 법정관리인·청산인 선임·청산 결의·상태 A, 해산 신청·관보·계획서 B).
  // 보도 대조는 출입처 + 영국 + 법정관리·청산·해산(필수) — 기사는 「현대모비스, 6년 베팅한 英 '엔비직스' 법정관리」처럼 쓴다. 출자 법인 영어 이름은 다른 이름으로
  for (const e of rg?.investeeEvents ?? []) {
    if (!recent(e.firstSeen)) continue;
    const who = (e.companies ?? [])[0];
    // 12-07: 법정관리 뒤 이름을 바꾼 법인(E REALISATIONS 2026 LTD. ← ENVISICS LTD.)은 옛 이름으로 기사와 맞춘다
    const short = String(e.renamedFrom ?? e.name ?? '').replace(/\b(?:LIMITED|LTD|PLC|LLP)\.?$/i, '').trim();
    // 12-10: 이사 선임·사임 등기(kind 임원) — 보도 대조는 출입처 + 영국 + 법인장(기사는 「현대차, 英 법인장에 ○○○」처럼 쓴다), 영국은 필수
    const officer = e.kind === '임원';
    push(['A', 'B'].includes(e.tier) ? e.tier : 'C', W['overseas-registry'], { kind: officer ? `영국 출자 법인 이사 ${e.change ?? '변경'}` : `영국 출자 법인 ${e.word ?? '법정관리'}`,
      id: e.id, date: e.date || e.firstSeen, company: [...new Set(e.companies ?? [])].join('·'), fact: e.text, url: e.url,
      check: !who ? undefined : officer ? hint(who, ['영국', '법인장'], [], ['영국'], [], ['법인장', '대표', '선임'], short ? [short] : [])
        : hint(who, ['영국', e.word ?? '법정관리'], [], [e.word ?? '법정관리'], [], [], short ? [short] : []) });
  }

  const uc = docs['us-comments'];
  const ucBase = baselineOf(uc?.items ?? []);
  for (const x of uc?.items ?? []) {
    if (fresh(x, ucBase, 'postedDate')) push('B', W['us-comments'], { kind: `의견서${x.agency ? ` ${x.agency}` : ''}`, id: x.id, date: x.postedDate, company: x.company, fact: `${x.submitter} → ${x.agency} 의견서${x.docketTitle ? ` 「${x.docketTitle}」` : ''}`, url: x.url,
      check: hint(x.company, ['의견서', '미국'], ['미국'], ['미국']) });   // 12-22: '미국'은 지명으로(결함조사와 같은 이유)
  }

  // USTR 의견서 속 한국·출입 업종(ustr-comments, 11-15): 감시 시작 전 게시분(baseline)은 올리지 않는다(us_comments 화면에는 보인다).
  // named(본문에 출입처 이름)는 문서 알림 판단에 쓴다 — 영국 TRA '다른 당사자 문서 본문'과 같은 갈래.
  // 영국 정부 무역구제 고시(11-19): 국무장관 결정(확정·잠정·권고 거부·종료·변경) A, 수입 등록 B — 등급은 수집기. 보도 대조는 회사 + 영국 + 조치 낱말 + 품목(두 이름이면 둘 다)
  for (const e of docs['uk-trade-notices']?.events ?? []) {
    if (!recent(e.detectedAt)) continue;
    const pk = productKo(e.product);
    const word = /countervail/i.test(e.text ?? '') ? '상계관세' : /safeguard/i.test(e.text ?? '') ? '세이프가드' : '반덤핑';
    push(e.tier === 'A' ? 'A' : 'B', W['uk-trade-notices'], { kind: e.kind ?? '영국 정부 무역구제 고시', id: e.id, date: e.date || e.detectedAt,
      company: e.company || '영국', fact: e.text, url: e.url,
      check: (e.companies ?? []).length ? hint(e.companies[0], ['영국', word], [], pk?.words ?? [], [], pk?.words ?? []) : undefined });
  }
  // 태국 무역구제 공고(11-19): 등급은 수집기(출입처 이름 + 개시·재심 개시·담보 요구·부과·종료, 한국산 출입 업종 품목의 개시·부과·종료 A, 업종 밖 C).
  // 보도 대조는 회사 + 태국 + 반덤핑 + 품목(석도·크롬도금 등), 회사 이름이 없으면 품목 + 태국 + 한국
  for (const e of docs['th-trade-remedy']?.events ?? []) {
    if (!recent(e.detectedAt)) continue;
    const words = e.productWords ?? [];
    const word = /^CVD/.test(e.code ?? '') ? '상계관세' : /^SG/.test(e.code ?? '') ? '세이프가드' : '반덤핑';
    push(['A', 'B'].includes(e.tier) ? e.tier : 'C', W['th-trade-remedy'], { kind: e.kind ?? '태국 무역구제', id: e.id, date: e.date || e.detectedAt,
      company: e.company || (e.korea ? '한국산' : '태국'), fact: e.text, url: e.url,
      check: (e.companies ?? []).length ? hint(e.companies[0], ['태국', word], [], words, [], words)
        : words.length ? hint(String(e.product ?? '').replace(/\(.*?\)/g, ''), ['태국', word], [], e.korea ? ['한국'] : [], [], []) : undefined });
  }
  // 일본 무역구제 공고(11-21): 등급은 수집기(한국산·세이프가드 출입 업종 품목의 개시·가결정·잠정·확정·종료·일몰 재심 A, 조사 기간 연장 B).
  // 보도 대조는 회사(상세 쪽에 나왔을 때) 또는 품목 + 일본 + 반덤핑
  for (const e of docs['jp-trade-remedy']?.events ?? []) {
    if (!recent(e.detectedAt)) continue;
    const words = e.productWords ?? [];
    const word = e.index === 'CVD' ? '상계관세' : e.index === 'SG' ? '세이프가드' : '반덤핑';
    push(['A', 'B'].includes(e.tier) ? e.tier : 'C', W['jp-trade-remedy'], { kind: e.kind ?? '일본 무역구제', id: e.id, date: e.date || e.detectedAt,
      company: e.company || (e.korea ? '한국산' : '일본'), fact: e.text, url: e.url,
      check: (e.companies ?? []).length ? hint(e.companies[0], ['일본', word], [], words, [], words)
        // 11-27: 확정 관세 「용융아연도금강판」을 그 이름으로만 대조했다 — 기사 제목은 '아연도금강판'·'도금강판'으로 쓴다. 품목 낱말을 이름으로 함께
        : words.length ? hint(String(e.product ?? ''), ['일본', word], [], e.korea ? ['한국'] : [], [...new Set([String(e.product ?? ''), ...words])], []) : undefined });
  }
  // 미국 로비 공개(LDA, 12-07): 새 등록(LD-1) A·분기 보고·종료 B·정정 C(수집기). 기준선(첫 실행 14일 밖)은 안 올린다.
  // 보도 대조는 회사 + 로비(+ 등록·보고 단계 낱말) — 기사는 '美 로비'·'로비 등록'·'로비 자금'으로 쓴다
  for (const x of docs['us-lobbying']?.items ?? []) {
    if (x.baseline || !recent(x.firstSeen)) continue;
    push(['A', 'B'].includes(x.tier) ? x.tier : 'C', W['us-lobbying'], { kind: `미국 로비 공개(${x.kind})`, id: x.id, date: x.posted || x.firstSeen,
      company: x.company, fact: x.text, url: x.url,
      check: hint(x.company, ['로비', /등록/.test(x.kind ?? '') ? '등록' : /종료/.test(x.kind ?? '') ? '종료' : '미국'], [], ['로비']) });
  }
  // 중국 무역구제 공고(12-07): 등급은 수집기(제목에 한국 + 출입 업종 품목 + 개시·예비·최종·일몰 재심, 또는 본문에 출입처 이름 + 굵은 단계 A).
  // 보도 대조는 회사(본문에 나왔을 때) 또는 품목 + 중국 + 반덤핑(필수 한국 — 같은 품목 다른 나라 사건과 가른다)
  for (const e of docs['cn-trade-remedy']?.events ?? []) {
    if (!recent(e.detectedAt)) continue;
    const words = e.productWords ?? [];
    const word = /상계관세/.test(e.duty ?? '') ? '상계관세' : /세이프가드/.test(e.duty ?? '') ? '세이프가드' : '반덤핑';
    push(['A', 'B'].includes(e.tier) ? e.tier : 'C', W['cn-trade-remedy'], { kind: e.kind ?? '중국 무역구제', id: e.id, date: e.date || e.detectedAt,
      company: e.company || (e.korea ? '한국산' : '중국'), fact: e.text, url: e.url,
      check: (e.companies ?? []).length ? hint(e.companies[0], ['중국', word], [], words, [], words)
        : words.length ? hint(String(e.product ?? '').replace(/\(.*?\)/g, ''), ['중국', word], [], e.korea ? ['한국'] : [], [...new Set([String(e.product ?? '').replace(/\(.*?\)/g, ''), ...words])], []) : undefined });
  }
  // EU 관보 무역구제(11-19): 등급은 수집기(출입처 이름 + 확정·잠정·개시·종료, 한국산 출입 업종 품목의 확정·잠정·개시 A). 회사 이름이 없으면 품목으로 대조
  for (const e of docs['eu-trade-defence']?.events ?? []) {
    if (!recent(e.detectedAt)) continue;
    const pk = productKo(e.product);
    const word = e.merger ? '기업결합' : e.cbam ? 'CBAM' : /countervail|anti-subsidy/i.test(e.text ?? '') ? '상계관세' : /safeguard/i.test(e.text ?? '') ? '세이프가드' : '반덤핑';
    // EU 기업결합(11-21, e.merger): 회사 + EU + 기업결합 — 상대 회사 이름은 낱말로 넣지 않는다(영문 약칭이라 국내 기사와 안 맞는다)
    // 기업결합 사전 신고 본문에 Korea가 없으면 수집기가 C(#958, 이름만 같은 회사) — B로 올리지 않는다
    const g = e.merger ? foreignGloss('eu-merger', e.text) : '';
    push(e.tier === 'A' ? 'A' : e.tier === 'C' ? 'C' : 'B', W['eu-trade-defence'], { kind: e.kind ?? 'EU 관보 무역구제', id: e.id, date: e.date || e.detectedAt,
      company: e.company || (e.korea ? '한국산' : 'EU'), fact: `${e.text}${g ? ` · ${g}` : ''}`, url: e.url,
      // 12-07 EU CBAM 법령(e.cbam): 'EU CBAM'·'EU 탄소국경조정'으로 따로 찾는다(기사 제목은 둘 중 하나를 쓴다)
      check: e.cbam ? hint('EU', ['CBAM'], [], [], [], ['CBAM', '탄소국경조정'])
        : (e.companies ?? []).length ? hint(e.companies[0], ['EU', word], [], pk?.words ?? [], [], pk?.words ?? [])
        : e.korea && pk ? hint(pk.ko.replace(/\(.*?\)/g, ''), ['EU', word], [], ['한국'], [], [])
          // 12-08 집행위 무역총국 소식(eunews:): 한국이 없어도 출입 업종 품목이면 품목 + EU + 조치로 대조
          : (e.safeguard || String(e.id ?? '').startsWith('eunews:')) && pk ? hint(pk.ko.replace(/\(.*?\)/g, ''), ['EU', word]) : undefined });
  }
  for (const x of docs['ustr-comments']?.items ?? []) {
    if (x.baseline || !recent(x.firstSeen)) continue;
    const names = (x.companies ?? []).filter(Boolean);
    const sectors = (x.sectors ?? []).join('·');
    push('B', W['ustr-comments'], { kind: 'USTR 의견서', id: x.id, date: x.postedDate, company: names.join('·'), named: names.length > 0, url: x.url,
      fact: `${x.submitter} → USTR${x.docketTitle ? ` 「${String(x.docketTitle).replace(/\s+/g, ' ').slice(0, 90)}」` : ` ${x.docketId ?? ''}`} 의견서(게시 ${x.postedDate})에 한국${sectors ? ` + ${sectors}` : ''} 대목 ${x.passages ?? (x.excerpts ?? []).length}곳`
        + `${names.length ? ` · 본문에 ${names.join('·')}` : ''}: 「${koreaLead((x.excerpts ?? [])[0]).slice(0, 300)}」 (낸 쪽의 주장 — USTR 판단이 아니다. 발췌는 영어 원문)`,
      check: names.length ? hint(names[0], ['USTR', '의견서', '무역장벽']) : undefined });
  }

  // Weekly feed: a new filing stays on the digest for 7 days from first sighting (or until judged).
  // 12-12: 글자 없는 도형 상표는 trademarks 도구처럼 같은 회사·같은 날·이어진 출원번호를 한 줄로(22시 화면: 현대위아 11-27 도형 상표
  // 상품류 6개가 C 6줄 — 4020260259561~563·581~583)
  // 12-19: 마드리드 지정 등은 출원일보다 몇 달 늦게 공개된다 — 12-19 화면에 넥센타이어 EUIPO 「Moani」 등이 '2026-09-03'으로만 떠
  // 레이더가 언제 처음 봤는지(새로 잡힌 건지) 줄에서 안 보였다. 처음 본 날이 출원일보다 30일 넘게 뒤면 적는다
  const seenLate = (f) => {
    const app = Date.parse(String(f.applicationDate ?? '').slice(0, 10));
    const seen = Date.parse(String(f.firstSeen ?? ''));
    if (!Number.isFinite(app) || !Number.isFinite(seen)) return '';
    // 12-19 밤: 날짜는 한국시간으로 적는데 날 수는 UTC 시각으로 세서 하루 모자랐다(넥센 「Moani」 09-03 출원·12-14 처음 봄 → '101일').
    // 적는 날짜와 같은 한국시간 날짜로 센다. '공개'는 레이더가 본 날이지 공개일이 아니라 뺀다
    const seenDay = kstDate(seen);
    const gap = Math.round((Date.parse(seenDay) - app) / 86400000);
    return gap > 30 ? ` · 레이더가 처음 본 날 ${seenDay.slice(5)}(출원 ${gap}일 뒤)` : '';
  };
  // 12-19 운영: 글자 없는 도형 상표('(FIGURATIVE)'·국내 '(문자 없는 도형 상표)')는 기사와 맞댈 이름이 없어, 보도 대조가 회사+'상표'만으로
  // 판정했다 — 현대차 미국 도형 상표 50268287이 같은 날 다른 이름('에센셜') 상표 단독 기사로 '관련 보도 있음'이 됐다. 대조 안 함(news_check로 직접)
  const figureOnly = (t) => { const s = String(t ?? '').trim(); return !s || s.startsWith(FIGURE) || /^\(?FIGURATIVE\)?$/i.test(s); };
  const tmNew = (docs.trademarks?.filings ?? []).filter((f) => f.isNew && (all || Date.parse(f.addedClassesAt ?? f.firstSeen) >= Math.min(cut, now - 7 * 86400000)));
  for (const f of foldFigurative(tmNew)) {
    const classes = (f.classes ?? []).map(classLabel).join(', ');
    push(f.tier === 'B' ? 'B' : 'C', W.trademarks, { kind: f.titleNew ? '상표 새 이름' : '상표 출원', id: f.id, date: f.applicationDate, company: f.company,
      fact: `상표 출원 「${f.title}」 ${classes}${f.addedClassesAt ? ' — 같은 이름 상품류 추가' : ''}${f.titleNew ? ' — 감시 시작 이후 처음 보는 이름' : ''} (출원 ${f.applicationDate}, 출원번호 ${(f.applicationNumbers ?? [])[0] ?? '?'}${(f.applicationNumbers ?? []).length > 1 ? ` 외 ${f.applicationNumbers.length - 1}` : ''})${seenLate(f)}`,
      lateNote: seenLate(f), check: figureOnly(f.title) ? undefined : hint(f.company, ['상표', f.title]) });
  }
  // 유럽 상표 출원(EUIPO, 같은 주 1회 실행의 'eu' 칸): 처음 보는 이름+업종 핵심 상품류 B, 그 밖의 새 출원 C.
  // 같은 회사·같은 이름·같은 출원일은 한 줄(trademarks 도구와 같은 groupSameName) — 11-22 화면: 'Genesis Magma'·'Hyundai Essential Parts'·'Essential by Hyundai'가
  // 상품류마다 한 줄씩 C에 깔렸다. 등급은 가장 높은 줄, 상품류는 합치고 출원번호는 '외 N건'(id는 가장 높은 등급 줄 것)
  const more = (f) => ((f.moreNumbers ?? []).length ? ` 외 ${f.moreNumbers.length}건(${f.moreNumbers.slice(0, 3).join(', ')}${f.moreNumbers.length > 3 ? ' …' : ''})` : '');
  const recentTm = (f) => f.isNew && (all || Date.parse(f.firstSeen) >= Math.min(cut, now - 7 * 86400000));
  for (const f of groupSameName((docs.trademarks?.eu?.filings ?? []).filter(recentTm))) {
    push(f.tier === 'B' ? 'B' : 'C', W.trademarks, { kind: f.titleNew ? '유럽 상표 새 이름' : '유럽 상표 출원', id: f.id, date: f.applicationDate, company: f.company,
      fact: `유럽연합(EUIPO) 상표 출원 「${markName(f)}」 ${(f.classes ?? []).map(classLabel).join(', ')}${f.titleNew ? ' — 감시 시작 이후 처음 보는 이름' : ''} (출원 ${f.applicationDate || '?'}${f.route ? `(${f.route})` : ''}, 출원번호 ${f.applicationNumber}${more(f)}, 출원인 ${(f.applicants ?? [])[0] ?? '?'})${irNote(f)}${goodsNote(f)}${f.via === 'signa' ? ' · Signa 2차 자료 — EUIPO eSearch 원문 확인' : ''}${seenLate(f)}`,
      lateNote: seenLate(f), url: f.url, check: figureOnly(f.title) ? undefined : hint(f.company, ['상표', f.title]) });
  }

  // 미국 상표 출원(USPTO, Signa 경유 — 11-09, 같은 실행의 'us' 칸): 유럽과 같은 등급
  for (const f of groupSameName((docs.trademarks?.us?.filings ?? []).filter(recentTm))) {
    push(f.tier === 'B' ? 'B' : 'C', W.trademarks, { kind: f.titleNew ? '미국 상표 새 이름' : '미국 상표 출원', id: f.id, date: f.applicationDate, company: f.company,
      fact: `미국(USPTO) 상표 출원 「${markName(f)}」 ${(f.classes ?? []).map(classLabel).join(', ')}${f.titleNew ? ' — 감시 시작 이후 처음 보는 이름' : ''} (출원 ${f.applicationDate || '?'}${f.route ? `(${f.route})` : ''}, 일련번호 ${f.applicationNumber}${more(f)}, 출원인 ${(f.applicants ?? [])[0] ?? '?'})${basisNote(f)}${irNote(f)}${goodsNote(f)} · Signa 2차 자료 — USPTO TSDR 원문 확인${seenLate(f)}`,
      lateNote: seenLate(f), url: f.url, check: figureOnly(f.title) ? undefined : hint(f.company, ['상표', f.title]) });
  }

  // 같은 회사·같은 이름의 나라별 상표 출원은 한 줄(11-23 72시간 화면: 현대차 'HYUNDAI ESSENTIAL PARTS'·'ESSENTIAL BY HYUNDAI'가 미국 B·유럽 C로, 'GENESIS MAGMA'가
  // 미국 C·유럽 C로 두 줄씩 — 여러 나라에 같은 이름을 낸 것 자체가 한 사실). 등급 높은 줄(같으면 먼저 낸 것)에 다른 나라 출원일·번호를 적고 나머지 줄은 뺀다(trademarks 도구엔 그대로)
  {
    const tmNorm = (t) => String(t ?? '').toLowerCase().replace(/[^0-9a-z가-힣]/g, '');
    const tmItems = items.filter((x) => x.watch === W.trademarks.label);
    const jur = (x) => (/^유럽/.test(x.kind) ? '유럽연합(EUIPO)' : /^미국/.test(x.kind) ? '미국(USPTO)' : '국내(KIPRIS)');
    const titleOf = (x) => (/상표 출원 「([^」]+)」/.exec(x.fact) ?? [])[1];
    const numOf = (x) => (/(?:출원번호|일련번호) ([^\s,)]+)/.exec(x.fact) ?? [])[1];
    const groups = new Map();
    for (const x of tmItems) {
      const t = titleOf(x);
      if (!t) continue;
      const k = `${x.company}|${tmNorm(t)}`;
      if (!groups.has(k)) groups.set(k, []);
      groups.get(k).push(x);
    }
    const drop = new Set();
    for (const g of groups.values()) {
      if (new Set(g.map(jur)).size < 2) continue;
      g.sort((a, b) => (a.tier === b.tier ? 0 : a.tier === 'B' ? -1 : 1) || String(a.date ?? '').localeCompare(String(b.date ?? '')));
      const [lead, ...rest] = g;
      lead.fact += ` · 같은 이름 다른 나라 출원: ${rest.map((x) => `${jur(x)} ${x.date ?? '?'}(${numOf(x) ?? '?'})`).join(' · ')} — 여러 나라에 같은 이름(한 줄로 묶음, 하나씩은 trademarks)`;
      lead.aka = [...(lead.aka ?? []), ...rest.map((x) => x.id), ...rest.flatMap((x) => x.aka ?? [])];   // 12-18: 묶인 줄 id로 남은 판정·알림도 이 줄에
      for (const x of rest) drop.add(x);
    }
    if (drop.size) for (let i = items.length - 1; i >= 0; i -= 1) if (drop.has(items[i])) items.splice(i, 1);
    // 12-18: 같은 회사·같은 나라·같은 출원일에 다른 이름 셋 이상은 한 줄 — 제품군을 한꺼번에 낸 것(12-18 화면: 금호타이어 USPTO 12-16
    // 'MARSHAL TOUR A/S'·'MARSHAL SPORT A/S'·'MARSHAL HIGHWAY TERRAIN'·'MARSHAL ALL TERRAIN' B 4줄). 등급 높은 줄의 id를 쓰고, 이름들의
    // 공통 앞말(MARSHAL)이 있으면 그 낱말로 보도 대조. 하나씩은 trademarks 도구에 그대로
    const byDay = new Map();
    for (const x of items.filter((y) => y.watch === W.trademarks.label)) {
      const t = titleOf(x);
      // 도형 상표는 위 foldFigurative가 이어진 번호끼리 묶었다(다른 도형일 수 있어 더 안 합침). 12-19 화면: 유럽 도형 상표의 '(FIGURATIVE)'가
      // 넥센타이어 09-03 「Moani」·「WINGUARDY」와 함께 '이름 3건'으로 묶였다 — 이름이 아니라 세지 않는다
      if (!t || !x.date || t.startsWith(FIGURE) || /^\(?FIGURATIVE\)?$/i.test(t)) continue;
      const k = `${x.company}|${jur(x)}|${x.date}`;
      if (!byDay.has(k)) byDay.set(k, []);
      byDay.get(k).push(x);
    }
    const drop2 = new Set();
    for (const g of byDay.values()) {
      if (g.length < 3) continue;
      g.sort((a, b) => (a.tier === b.tier ? 0 : a.tier === 'B' ? -1 : 1) || String(titleOf(a)).localeCompare(String(titleOf(b))));
      const [lead, ...rest] = g;
      const titles = g.map(titleOf);
      const words = titles.map((t) => String(t).split(/\s+/));
      const common = [];
      for (let i = 0; i < Math.min(...words.map((w) => w.length)); i += 1) {
        if (words.every((w) => w[i].toLowerCase() === words[0][i].toLowerCase())) common.push(words[0][i]); else break;
      }
      const stem = common.join(' ');
      const abroad = g.filter((x) => /같은 이름 다른 나라 출원/.test(x.fact)).map(titleOf);   // 위에서 나라별로 묶은 이름은 그 사실을 남긴다
      lead.fact = `${jur(lead)} 상표 출원 ${g.length}건(같은 날 ${lead.date}): ${titles.map((t) => `「${t}」`).join('·')} — 같은 날 한꺼번에 낸 이름들(한 줄로 묶음 · 상품류·번호·출원인은 trademarks)`
        + `${abroad.length ? ` · 다른 나라에도 같은 이름: ${abroad.map((t) => `「${t}」`).join('·')}` : ''}${g.find((x) => x.lateNote)?.lateNote ?? ''}`;
      if (stem.length >= 3) lead.check = hint(lead.company, ['상표', stem]);
      lead.aka = [...(lead.aka ?? []), ...rest.map((x) => x.id), ...rest.flatMap((x) => x.aka ?? [])];
      for (const x of rest) drop2.add(x);
    }
    if (drop2.size) for (let i = items.length - 1; i >= 0; i -= 1) if (drop2.has(items[i])) items.splice(i, 1);
    // 12-18: 처음 보는 이름(B)을 다른 나라 관청에도 낸 것(이번 화면 밖 지난 출원 포함)은 A — 12-17 현대경제신문 [단독] 「현대차, 美·유럽에
    // 정비부품 상표 '에센셜' 출원」을 레이더는 11-16 유럽·11-23 미국 '새 이름' B로 따로 봤다(서로 다른 주라 위 나라별 묶음이 안 걸림).
    // 같은 새 이름을 여러 나라에 낸 것은 해외 브랜드·제품 준비 신호(출원은 출시 확정 아님 — 방어 출원일 수 있음)
    const offices = new Map();
    const addOffice = (rows, name) => {
      for (const f of rows ?? []) {
        const t = String(f?.title ?? '');
        if (!t || t.startsWith(FIGURE) || /^\(?FIGURATIVE\)?$/i.test(t)) continue;
        const k = `${f.company}|${tmNorm(t)}`;
        if (!offices.has(k)) offices.set(k, new Map());
        const m = offices.get(k);
        const d = String(f.applicationDate ?? '');
        if (!m.has(name) || (d && d < m.get(name))) m.set(name, d);
      }
    };
    addOffice(docs.trademarks?.filings, '국내');
    addOffice(docs.trademarks?.eu?.filings, '유럽');
    addOffice(docs.trademarks?.us?.filings, '미국');
    for (const x of items.filter((y) => y.watch === W.trademarks.label && y.tier === 'B' && /새 이름/.test(y.kind ?? ''))) {
      const t = titleOf(x);
      const m = t && offices.get(`${x.company}|${tmNorm(t)}`);
      if (!m || m.size < 2) continue;
      x.tier = 'A';
      x.multiOffice = [...m.keys()];
      x.fact += ` · 〔여러 나라 같은 새 이름: ${[...m].map(([o, d]) => `${o} ${d || '?'}`).join(' · ')} — 해외 브랜드·제품 준비 신호일 수 있음(출원은 출시 확정 아님, 회사 확인)〕`;
    }
  }

  // 해외 특허 공개(EPO OPS, 주 1회 토요일): 새로 본 EP·WO·US 공개는 참고(C) — 공개는 출원 약 18개월 뒤라 개발 완료·양산이 아니다.
  // 같은 패밀리(EP와 WO)는 한 줄. 보도 대조는 하지 않는다(기술 낱말이 영문 제목뿐이라 네이버 대조가 맞지 않음 — patents_abroad에서 직접).
  // 12-18: 화제성 기술(buzz) 공개만은 회사+한글 기술 낱말+'특허'로 자동 대조한다.
  const epoFam = new Map();
  const epoRows = [];
  for (const f of docs['epo-patents']?.filings ?? []) {
    if (!f.isNew) continue;
    if (!all && !(Date.parse(f.firstSeen) >= Math.min(cut, now - 7 * 86400000))) continue;
    const famKey = f.family ? `fam:${f.family}` : f.id;
    if (!epoFam.has(famKey)) epoFam.set(famKey, []);
    epoFam.get(famKey).push(f);
  }
  for (const group of epoFam.values()) {
    // 11-10: 같은 패밀리(EP·WO)는 한 줄 — 국내 공개(KIPRIS 감시)와 이어진 쪽을 대표로, 한글 제목을 앞에.
    // '처음 보는 기술 분야'(이력 180일 뒤부터)는 확인할 변화(B), 나머지는 참고(C)
    const f = group.find((g) => g.kr) ?? group.find((g) => g.newField) ?? group[0];
    const kr = group.find((g) => g.kr)?.kr;
    const krp = group.find((g) => g.krPriority)?.krPriority;
    const abroad = group.find((g) => g.priorityAbroad)?.priorityAbroad;
    const krPct = group.find((g) => g.krPct)?.krPct;
    const pct = group.find((g) => g.pctPriority)?.pctPriority;
    const nfm = group.find((g) => g.newField)?.newField;
    const nf = nfm ? Object.entries(nfm).map(([c, v]) => `${c} ${v.join('·')}`).join(', ') : '';
    const pr = f.priorities ?? (f.priority ? [f.priority] : []);
    const ids = group.map((g) => g.id).join('·');
    // 12-18: 미국(US) 공개도 같은 감시(EPO OPS)에서 — 경쟁지 '美 특허 공개' 단독을 놓쳐서
    const office = { WO: ['국제특허(PCT) 공개', '국제특허(PCT·WO)'], US: ['미국특허 공개', '미국특허(US)'] }[f.country] ?? ['유럽특허 공개', '유럽특허(EP)'];
    // 12-18: 화제성 기술(epo_ops_watch.buzz_of — 로봇·화재·페로브스카이트·새 충전·원전, 무게 3 이상)도 확인할 변화(B). 보도 대조는 회사+한글 기술 낱말+특허
    // (경쟁지 '美 특허 공개' 기사 제목은 '특허'를 쓴다 — 12-15 「한화솔루션, 차세대 태양전지 효율 높일 신소재 美 특허 2건 공개」)
    const bz = group.find((g) => g.buzz)?.buzz;
    const firm = (f.companies ?? [])[0];
    // 12-18: 같은 패밀리의 다른 공개 id도 이 줄의 옛 id(aka) — 대표 공개가 바뀌어도(미국 공개가 늦게 붙는 등) 판정·알림·처리 기록이 이어지게
    epoRows.push({ tier: nf || bz ? 'B' : 'C', nf, bz, country: f.country, title: kr?.title || f.title, row: { kind: `${office[0]}${nf ? '(처음 보는 기술 분야)' : bz ? `(화제성: ${bz.topic})` : ''}`, id: `epo:${f.id}`,
      aka: group.filter((g) => g !== f).map((g) => `epo:${g.id}`), date: f.date, company: (f.companies ?? []).join('·'),
      // 12-19: '특허'는 필수 낱말 — 「LG화학 화재 특허」(EP 소화 장치)에 「LG엔솔·LG화학 美법인 3곳, 니콜라 배터리 화재 소환장 받았다」가
      // 회사+'화재'만으로 '관련 보도 있음'이 됐다. 화재·로봇처럼 흔한 기술 낱말은 다른 사건 기사 제목에도 나온다(국내 공개 대조는 기술 낱말을 필수로 둔다)
      ...(bz && firm ? { check: hint(firm, [bz.word, '특허'], [], ['특허']) } : {}),
      fact: `${office[1]} 공개 ${kr?.title ? `「${kr.title}」(영문 「${f.title ?? '?'}」)` : `「${f.title ?? '제목 없음'}」`} (공개 ${f.date ?? '?'}, ${ids}${(f.ipc ?? []).length ? `, IPC ${f.ipc.slice(0, 2).join('·')}` : ''}`
        + `${kr ? `, 국내 공개 ${kr.publicationNumber ?? kr.applicationNumber}(${kr.publicationDate ?? '?'})` : krp ? `, 국내 ${isKrDesign(krp) ? '디자인 출원 ' : ''}우선권${isKrDesign(krp) ? '' : ' 출원'} ${krp}` : krPct ? `, 우선권 한국 특허청 PCT ${krPct}` : pct ? `, 우선권 PCT ${pct[0]}(먼저 낸 곳 미확인)` : abroad && ownFilingOnly(group.find((g) => g.priorityAbroad)) ? `, ${ownFilingNote(group.find((g) => g.priorityAbroad))} — 국내 출원이 없을 수 있음` : abroad ? `, 외국 출원 우선권(${abroad.join('·')}) — 국내보다 해외 먼저일 수 있음` : pr[0] ? `, 우선권 ${pr[0].number}` : ''})`
        + `${nf ? ` · 처음 보는 기술 분야(이력 ${docs['epo-patents']?.ipcHistorySince ?? '?'}부터): ${nf} — 새 사업 단서일 뿐 진출 확정 아님` : ''}`
        + `${bz ? ` · 화제성 기술 '${bz.topic}' — 특허 공개만으로는 단독이 아님(적용·사업화 확인)` : ''}`,
      url: f.url } });
  }
  // 12-18: 첫 미국(US) 조회(12-19)부터 지난 14일 공개도 새 공개로 올린다(AGENTS.md 12-01) — 화제성 B가 한꺼번에 몰리면 다른 B(관보·공시)를 밀어낸다.
  // 화제성만으로 B인 줄은 무게·공개일 순 EPO_BUZZ_B개까지, 나머지는 참고(C)로 내리고(보도 대조도 안 함) patents_abroad로 안내
  const buzzB = epoRows.filter((r) => r.tier === 'B' && !r.nf)
    .sort((a, b) => (b.bz?.weight ?? 0) - (a.bz?.weight ?? 0) || String(b.row.date ?? '').localeCompare(String(a.row.date ?? '')));
  const buzzDown = new Set(buzzB.slice(EPO_BUZZ_B));
  // 12-18: 첫 미국 조회는 회사마다 수백 건이 한꺼번에 '새 공개'(지난 14일)라 참고(C) 줄이 수백 개가 된다 — 화제성·처음 보는 분야가 아닌
  // 보통 공개는 회사마다 EPO_C_GROUP건 넘으면 한 줄로 묶는다(나라별 건수·최근 제목 몇 개). 하나하나는 patents_abroad에서.
  const plainC = new Map();
  for (const r of epoRows) {
    if (r.tier !== 'C') continue;
    const firm = String(r.row.company ?? '').split('·')[0] || '?';
    plainC.set(firm, [...(plainC.get(firm) ?? []), r]);
  }
  const grouped = new Set([...plainC.values()].filter((g) => g.length > EPO_C_GROUP).flat());
  for (const r of epoRows) {
    if (grouped.has(r)) continue;
    if (buzzDown.has(r)) {
      delete r.row.check;
      r.row.fact += ` · 〔화제성 특허 공개가 한 번에 ${buzzB.length}건 — 무게·공개일 순 앞 ${EPO_BUZZ_B}건만 B, 이 줄은 참고(C). 전부는 patents_abroad〕`;
    }
    push(buzzDown.has(r) ? 'C' : r.tier, W['epo-patents'], r.row);
  }
  for (const [firm, g] of plainC) {
    if (g.length <= EPO_C_GROUP) continue;
    const byOffice = { US: 0, EP: 0, WO: 0 };
    for (const r of g) byOffice[r.country] = (byOffice[r.country] ?? 0) + 1;
    const counts = [['미국', byOffice.US], ['유럽', byOffice.EP], ['국제(PCT)', byOffice.WO]].filter(([, n]) => n).map(([k, n]) => `${k} ${n}`).join(' · ');
    const latest = [...g].sort((a, b) => String(b.row.date ?? '').localeCompare(String(a.row.date ?? '')));
    const days = latest.map((r) => r.row.date).filter(Boolean);
    push('C', W['epo-patents'], { kind: '해외 특허 공개 묶음', id: `epogrp:${firm}:${days[0] ?? ''}`, date: days[0], company: firm,
      fact: `${firm} 해외 특허 공개 ${g.length}건(${counts}, 공개 ${days[days.length - 1] ?? '?'}~${days[0] ?? '?'}) — 화제성·처음 보는 기술 분야가 아닌 보통 공개 `
        + `· 최근 「${latest.slice(0, 3).map((r) => r.title ?? '?').join('」 「')}」${g.length > 3 ? ` 외 ${g.length - 3}건` : ''} — 하나하나는 patents_abroad(company=${firm})`,
      url: latest[0]?.row.url });
  }

  const ab = docs['assembly-bills'];
  for (const g of groupBillEvents(ab, { all: true })) {
    if (!recent(g.detectedAt)) continue;
    // 소관위 회부는 발의 며칠 뒤 모든 법안이 거치는 절차라 참고(C) — 발의 줄이 이미 B로 떠 있다(10-31: 대외무역법·산업기술보호법이 발의·회부로 두 번씩 B).
    // 보도 대조는 대표발의 의원 이름이 기사에 있어야 같은 법안으로 친다(같은 주에 같은 법 개정안이 여럿 나온다).
    const tier = g.core && g.kind !== '소관위 회부' && !adminCleanupBill(g) ? 'B' : 'C';
    push(tier, W['assembly-bills'], { kind: g.kind === '발의' ? '법안 발의' : `법안 ${g.kind}`, id: g.id, date: g.date,
      company: g.core ?? '', fact: billLine(g), url: g.urls[0], check: tier === 'B' ? billHint(g) : undefined });
  }

  const pw = docs['page-watch'];
  for (const e of pw?.events ?? []) {
    if (!recent(e.detectedAt)) continue;
    // 가격 줄에는 페이지에서 그 앞 차명(배치로 추정)을 붙인다(10-31: 현대차 미국 차종 목록 가격만 바뀌어 어느 차인지 몰랐다)
    const lines = (obj) => Object.entries(obj ?? {}).flatMap(([cat, list]) => list.map((x) => (cat === 'price' && e.priceModels?.[String(x).toLowerCase()]
      ? `${x}(근처 차명 ${e.priceModels[String(x).toLowerCase()]})` : x))).slice(0, 3).join(' / ');
    const added = lines(e.added);
    // 12-02 운영: 제네시스 미국 홈에서 '2026 Genesis GV80'·'Starting MSRP $57,700' 줄이 빠지기만 했는데 radar_today에는 '제네시스 미국 홈 문구 변화'만
    // A로 떴다(무엇이 빠졌는지 없음). 빠진 줄도 적고, 새로 생긴 문구 없이 빠지기만 한 변화는 B(홈 배너 교체일 때가 많다 — 차종 페이지 내림은 '페이지 넘어감')
    const removed = lines(e.removed);
    const onlyRemoved = !added && Boolean(removed) && !e.kind;
    // 다른 주소로 넘어가던 페이지의 예전 '변경'은 넘어간 곳의 문구(10-31: kia.com/us/en/ev4 → 기아 미국 홈페이지) — C
    const tier = e.redirectNote ? 'C' : e.scope === 'page' ? (onlyRemoved ? 'B' : 'A') : 'C';
    const what = e.kind === 'moved' ? ` 페이지 넘어감 → ${e.movedTo}(차종 페이지 내림·판매 중단·개편 가능성)`
      : e.kind === 'opened' ? ` 페이지 열림(전에는 ${e.openedFrom}(으)로 넘어가던 주소 — 출시 준비 신호일 수 있음)${added ? `: ${added}` : ''}`
      : ` 문구 변화${added || removed ? `: ${[added && `+ ${added}`, removed && `− ${removed}`].filter(Boolean).join(' · ')}` : ''}${onlyRemoved ? '(빠지기만 함 — 배너 교체·연식 변경일 수 있음)' : ''}${uniformPriceNote(e)}${e.redirectNote ? ` — ${e.redirectNote}` : ''}`;
    push(tier, W['page-watch'], { kind: e.scope === 'site' ? '사이트 공통 문구' : e.kind === 'moved' ? '페이지 넘어감' : e.kind === 'opened' ? '페이지 열림' : '페이지 문구',
      id: `${e.pageId}:${e.detectedAt}`, date: e.detectedAt, company: e.company, fact: `${e.label ?? e.pageId}${e.scope === 'site' ? ' [사이트 공통]' : ''}${what}`, url: e.url,
      check: e.scope === 'page' && tier === 'A' && !e.kind ? pageHint(e, added) : undefined });
  }

  // 해외 법인 경영진 페이지(12-10): 등급은 수집기(대표급 A — 대표 대행·이사회 의장 포함, 그 밖·웹 아카이브 비교 B). 보도 대조는 국내 기사가
  // 그 법인을 부르는 이름(press[0] — 크레이튼·아크에너지·두산스코다파워 등)이 주어, 다른 표기만 aka(출입처 이름은 넣지 않는다 — 12월 인사철
  // 「DL케미칼 대표 교체」 같은 모회사 인사 기사가 자회사 대표 바뀜을 '관련 보도 있음'으로 덮지 않게). 기사 제목은 「CJ슈완스 대표 대행에 …」처럼
  // 법인 이름 + 대표·CEO(대표급) / 선임·임원(그 밖)
  // 12-17: entry — 폴란드 등기 일일 변경 목록에 감시 법인 번호가 오름(무엇이 바뀌었는지 모름, 공개 API 발췌는 2주쯤 늦다)
  const LDR = { added: '경영진 새 이름', removed: '경영진 빠진 이름', changed: '경영진 직함 바뀜', recent: '경영진 최근 선임', release: '본사 인사 보도자료',
    entry: '해외 법인 등기 새 기록(내용 미확인)' };
  for (const e of docs['leadership-watch']?.events ?? []) {
    if (!recent(e.detectedAt)) continue;
    const press = (e.press ?? []).filter(Boolean);
    // 12-10: 상업 등기(체코·슬로바키아 — 등기 이사 jednatel·konateľ) 사건은 수집기가 낱말을 준다(국내 기사는 「○○ 체코 법인장에 …」 꼴)
    // 12-18 운영: 크레이튼(DL케미칼 미국 자회사) 이사회 의장 교체(Kilsu Kim 'Chairman of the Board')를 "크레이튼 대표"로 찾아 미보도 후보 —
    // 의장 자리 바뀜은 기사도 '의장'으로 쓴다(「크레이튼 이사회 의장에 …」). 대표급인데 직함이 의장이면 '의장'으로 찾는다
    const chair = /\bChair(?:man|woman|person)?\b/i.test(e.text ?? '') && !/\b(?:CEO|Chief Executive)\b|(?<!Vice[\s-])\bPresident\b/i.test(e.text ?? '');   // 'Vice President'는 대표가 아니다
    const terms = e.terms ?? (e.top ? (chair ? ['의장'] : ['대표', 'CEO']) : ['선임', '임원']);
    const either = e.either ?? (e.top ? ['대표', 'CEO', '사장', '의장', '대행', '교체'] : ['선임', '임원', '영입', '인사', '총괄']);
    // 12-11: 회사 화면 ↔ 등기 짝에서 한쪽만 바뀐 변화는 사실 줄 끝에 짝 쪽 상태(수집기 annotate_pairs — 매 실행 다시 봄)
    const side = ['missing', 'still'].includes(e.pair?.state)
      ? ` · 한쪽만 바뀜(${e.pair.label ?? '짝 페이지'}엔 ${e.pair.state === 'missing' ? '아직 없음' : '아직 남아 있음'})` : '';
    // 12-19: 같은 대표급 자리 교체(수집기 pair_swaps)는 새 이름 줄 하나로 — 빠진 이름 줄은 수집기가 참고(C)로 내린다
    push(['A', 'B'].includes(e.tier) ? e.tier : 'C', W['leadership-watch'], { kind: e.replaces ? '경영진 교체' : LDR[e.kind] ?? '경영진 페이지 변화', id: e.id, date: e.detectedAt,
      company: e.company, fact: e.text + side, url: e.url, check: press.length ? hint(press[0], terms, [], [], [], either, press.slice(1)) : undefined });
  }
  // 12-24 운영: 같은 미국 관보 문서가 단독 후보 심사 단서 줄과 무역구제 줄로 두 번 떴다(현대제철 fr:2026-26088 Van-Type 상계관세 최종 — A 두 줄,
  // fr:2026-26207 일반강관 연례재심 예비 — 심사 단서 A '미보도 후보' · 무역구제 B 세율 표·'관련 보도 있음'). 관보 문서 번호가 같으면 무역구제 줄
  // 하나로 접는다(세율·다음 절차·보도 대조가 붙은 줄). 등급은 둘 중 높은 쪽(12-24 자회사·지주 공시 묶음과 같이), 단서 id는 aka로 남겨 판정·알림이 이어지게
  const frNo = (x) => (/^fr:(\d{4}-\d{5})$/.exec(String(x.id ?? '')) ?? /federalregister\.gov\/(?:documents\/\d{4}\/\d{2}\/\d{2}|public-inspection|d)\/(\d{4}-\d{5})(?:\/|$)/.exec(String(x.url ?? '')) ?? [])[1];
  const tradeFr = new Map();
  for (const x of items) if (x.watch === W['trade-remedy'].label && frNo(x)) tradeFr.set(frNo(x), x);
  const dropFr = new Set();
  if (tradeFr.size) {
    const RANK = { A: 0, B: 1, C: 2 };
    for (const x of items) {
      const lead = x.watch === W['scoop-screen'].label && frNo(x) && tradeFr.get(frNo(x));
      if (!lead) continue;
      dropFr.add(x);
      lead.aka = [...(lead.aka ?? []), x.id, ...(x.aka ?? [])];
      if ((RANK[x.tier] ?? 9) < (RANK[lead.tier] ?? 9)) lead.tier = x.tier;
      lead.fact += ` · 같은 관보 문서가 단독 후보 심사 단서로도 잡힘(${x.verdict ? `심사 보도 대조 '${x.verdict}' · ` : ''}한 줄로 묶음, 단서는 scoop_screen ${x.id})`;
    }
  }
  if (dropFr.size) items.splice(0, items.length, ...items.filter((x) => !dropFr.has(x)));
  return items;
}

// Bearer-only list for radar_press_check.py: A/B items that carry a press-check hint, minus ones the reporter closed.
const PRESS_SKIP = new Set(['킬', '씀', '봤음']);
export async function radarItems(request, env, deps = {}) {
  const m = /^Bearer\s+([A-Za-z0-9_-]{16,128})$/.exec(request.headers.get('Authorization') ?? '');
  if (!m || !(await safeEqual(m[1], env?.MCP_ACCESS_TOKEN))) return new Response('Not found', { status: 404 });
  if (request.method !== 'GET') return new Response('Method not allowed', { status: 405, headers: { Allow: 'GET' } });
  const ctx = { env, now: deps.now ?? new Date() };
  const nowMs = ctx.now.getTime();
  const hours = clampInt(new URL(request.url).searchParams.get('hours'), 1, 168, 72);
  const cut = nowMs - hours * 3600000;
  const docs = await readFeeds(ctx, WATCHES.map((w) => w.feed), 8, { lite: true });   // 12-18: 큰 문서는 읽기용 축약본(screen.mjs LITE)
  const { rows: fb } = await storeOp(ctx, 'feedback.latest', {});
  const judged = new Map(fb.map((r) => [r.item_id, r.verdict]));
  const items = collect(docs, cut, kstDate(cut), { now: nowMs, maint: maintenanceMemo(fb) })
    .filter((x) => (x.tier === 'A' || x.tier === 'B') && x.check && typeof x.check === 'object' && !PRESS_SKIP.has(viaAka(judged, x.id, x.aka)) && !parentKilled(judged, x))
    .map(({ tier, watch, id, date, company, fact, url, check }) => ({ tier, watch, id: String(id), date, company, fact: String(fact ?? '').slice(0, 300), url, check }));
  return Response.json({ generatedAt: ctx.now.toISOString(), hours, items }, { headers: { 'Cache-Control': 'no-store' } });
}

const PRESS_LEAD_DAYS = 3;   // scripts/radar_press_check.py LEAD_DAYS — 항목 날짜(since) 사흘 전 기사부터 센다
const PRESS_RANK = { '미보도 후보': 0, 미확인: 1, '관련 보도 있음': 2, '같은 수치 선행': 2 };
// 항목마다 자기 대조 시각을 쓴다(11-09: 11-05 강관·후판 관보 항목은 72시간 대조 범위를 벗어나 08:50에 다시 대조되지 않았는데,
// 이전 결과(바뀌기 전 낱말 '현대제철 관세 보조금')가 '자동 11-09 08:50'으로 보였다).
// 알림 직전 네이버 대조·자동 대조(radar_press_check.GENERIC)에서 사건 낱말로 치지 않는 흔한 말
const EVENT_GENERIC = new Set(['미국', '공장', '계약']);
// 12-24: 대조 힌트는 있는데 사건 낱말(흔한 말·지명을 뺀 낱말)이 없으면 자동 대조(radar_press_check.event_words)가 보지 않는다 — 국회 법안은 예외
// (12-24 운영: 인도 법인 'Additional details' 공시(B, 12-22 21:09)는 힌트가 '인도'뿐이라 세 번 실행이 지나도 '아직 대조 전(다음 자동 대조 …)'으로 떴다)
export const noEventWords = (x) => {
  const c = x?.check;
  if (!c || typeof c !== 'object' || x.watch === WATCHES.find((w) => w.feed === 'assembly-bills')?.label) return false;
  const places = new Set((c.places ?? []).map(String));
  return !(c.terms ?? []).map(String).some((t) => t.trim() && !EVENT_GENERIC.has(t) && !places.has(t));
};
// 마지막 자동 보도 대조 뒤에 잡힌 항목(대조 낱말이 있어 다음 대조가 볼 것). 날짜만 있는 항목은 그날 00시(KST)로 본다.
export function notYetChecked(x, pressAt) {
  const p = Date.parse(pressAt ?? '');
  const hint = x?.check;
  if (!Number.isFinite(p) || !hint || typeof hint !== 'object' || !hint.who || !(hint.terms ?? []).length || noEventWords(x)) return false;
  const d = String(x.date ?? '');
  const t = /^\d{4}-\d{2}-\d{2}$/.test(d) ? Date.parse(`${d}T00:00:00+09:00`) : Date.parse(d);
  return Number.isFinite(t) && t > p;
}

// 대조 기록의 낱말(terms)과 지금 항목의 대조 낱말이 다른가(같은 id의 내용이 바뀜, 12-24) — 둘 다 있을 때만 견준다
export function pressTermsMoved(r, check) {
  const list = (v) => JSON.stringify([...new Set((Array.isArray(v) ? v : []).map(String))].sort());
  return Boolean(r && check && Array.isArray(check.terms) && Array.isArray(r.terms) && list(check.terms) !== list(r.terms));
}
export function pressLines(r, stamp, docAt, fact = '', itemDate = '', check = null) {
  if (!r) return [];
  const at = Date.parse(r.checkedAt ?? '');
  const own = Number.isFinite(at) ? kstStamp(r.checkedAt) : stamp;
  const old = Number.isFinite(at) && at < Date.parse(docAt ?? '') - 60000;
  // 12-19: 항목 날짜가 마지막 대조 실행 기준 72시간 안이면 범위를 지난 게 아니다 — 까닭은 상한뿐(OCI 군산 굴뚝 12-19 00:21 항목이
  // 02:59 대조에서 빠졌는데 '72시간 대조 범위를 지났거나'로 적혔다). 날짜만 있는 항목은 그날 00시로 보아 범위 안일 때만 줄인다.
  const d = String(itemDate ?? '');
  const iT = /^\d{4}-\d{2}-\d{2}$/.test(d) ? Date.parse(`${d}T00:00:00+09:00`)
    : /^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}$/.test(d) ? Date.parse(`${d.replace(' ', 'T')}:00+09:00`) : Date.parse(d);
  const inWindow = Number.isFinite(iT) && Number.isFinite(Date.parse(docAt ?? '')) && iT >= Date.parse(docAt) - 72 * 3600000;
  // 11-22: 늦게 잡힌 옛 날짜 항목(허가 40일 뒤 자료에 올라온 건축허가)은 72시간 안에 있어도 한 번 대조한 뒤엔 실행 상한(40건)에서 뒤로 밀린다 —
  // '최근 72시간 범위 밖'만 적으면 오늘 처음 본 항목에 맞지 않았다(LG화학 익산 11-22 09:55 대조 뒤 15:33 안 봄). 두 까닭을 함께 적는다.
  const staleWhy = inWindow ? '대조 규칙이 그대로라 실행 상한 40건에서 처음 보는 항목·더 오래전에 대조한 항목에 밀림'
    : '72시간 대조 범위를 지났거나, 대조 규칙이 그대로라 실행 상한 40건에서 처음 보는 항목에 밀림';
  // 12-19: 지금 항목의 대조 규칙(검색 시작일·필수 낱말)이 지난 대조 때와 다르면 '규칙이 그대로라'는 틀린 말이다 — 다음 대조 실행이 먼저 다시 본다
  // (OCI 군산 굴뚝: 00:31 대조 since 12-16 → 03:54 #2148로 지금 since 12-10인데 '대조 규칙이 그대로라'로 적힘)
  const list = (v) => JSON.stringify([...new Set((Array.isArray(v) ? v : []).map(String))].sort());
  // 12-19: 대조 시작일은 항목이 준 since의 사흘 전이다(radar_press_check LEAD_DAYS) — check.since와 그대로 견주면 since를 준 항목은 늘
  // '바뀜'으로 적혔다(LS일렉트릭 Utah 외신: since 12-11 → 대조 12-08, '검색 시작 2026-12-08 → 2026-12-11' 거짓 표시)
  const leadT = /^\d{4}-\d{2}-\d{2}$/.test(String(check?.since ?? '')) ? Date.parse(`${check.since}T00:00:00Z`) - PRESS_LEAD_DAYS * 86400000 : NaN;
  const wantSince = Number.isFinite(leadT) ? new Date(leadT).toISOString().slice(0, 10) : '';
  const sinceMoved = Boolean(wantSince && !check.after && r.since && wantSince !== r.since);   // after가 있으면 대조는 after부터(radar_press_check)
  const mustMoved = Boolean(check && Array.isArray(r.must) && list(check.must) !== list(r.must));
  // 12-24 13:46 화면: HD현대일렉트릭 3분기 소송 줄(id rptnote:…:suit, 13:14 다시 잡힘 — 지금 대조 낱말 '소송')에 12:50 대조의
  // '"HD현대일렉트릭 분할", "HD현대일렉트릭 분할 유상증자"로 못 찾음'이 지금 판정처럼 붙었다 — 같은 id의 앞 내용 낱말이다.
  // 대조 낱말(terms)이 지난 대조와 다르면 그 판정은 바뀌기 전 내용 것이라고 적는다(질의가 바뀌면 다음 대조가 먼저 다시 본다 — radar_press_check.same_rule)
  const termsMoved = pressTermsMoved(r, check);
  const termsWhy = termsMoved ? `대조 낱말 ${r.terms.join('·') || '없음'} → ${check.terms.join('·')}` : '';
  const moved = sinceMoved || mustMoved || termsMoved;
  const movedWhy = `대조 규칙이 그 뒤 바뀜(${sinceMoved ? `검색 시작 ${r.since} → ${wantSince}` : mustMoved ? '필수 낱말' : termsWhy}) — 다음 대조 실행(평일 08:50·12:50·18:50·주말 21:00)에 먼저 다시 봄`;
  const stale = old && !r.recheck && !r.late ? ` · 그 뒤 대조에서는 다시 안 봄(${moved ? movedWhy : staleWhy}) — 질의·판정은 ${own} 것`
    : termsMoved ? ` · 그 뒤 항목 내용이 바뀌어 대조 낱말이 달라짐(${termsWhy}) — 위 질의·판정은 바뀌기 전 내용 것, 다음 대조 실행(평일 08:50·12:50·18:50·주말 21:00)에 먼저 다시 봄` : '';
  const failed = Object.entries(r.channels ?? {}).filter(([, v]) => v.status !== 'ok' && v.status !== 'off').map(([k, v]) => `${k} ${v.status}${v.error ? `(${v.error})` : ''}`);
  const qs = (r.queries ?? []).map((q) => `"${q}"`).join(', ');
  const tail = r.verdict === '미보도 후보' ? ` — ${qs}로 ${r.since} 이후 관련 기사 못 찾음(검색 범위 결과, 단독 판정 아님)`
    : r.verdict === '미확인' ? ` — ${failed.length ? `채널 ${failed.join(', ')}` : '기사 날짜 오류 또는 사건 식별 불가'}(0건 아님)` : ` — ${qs}`;
  // 판정에 안 세는 앞선 기사(항목 날짜 전, 제목에 회사·사건 낱말)는 미보도 후보에 한 줄 맥락으로(10-31 울주 산소공장 안전점검 공고 ↔ 10-20 증설 기사)
  const ev = r.evidence ?? [];
  // 11-22: '처음(08:45) 관련 보도 있음 → 지금 미보도 후보'만 적으면 기사가 사라진 것처럼 읽혔다(LS일렉트릭·LG화학 청주 건축허가 — 그때 근거는 시 이름 없는
  // 베트남·여수 기사였고, 시 이름을 필수로 넣은 뒤 약한 근거로 내려감). 지금 근거가 필수 낱말 없는 약한 근거면 그렇다고 붙인다
  const weakNow = ev.filter((e) => !e.before && /있으나 .+? 없음|겹치나 .+? 없음/.test(String(e.why ?? ''))).length;
  const why = r.firstVerdict === '관련 보도 있음' && r.verdict === '미보도 후보' && weakNow
    ? ` — 지금은 회사 이름이 든 기사 ${weakNow}건에 필수 낱말(시·군 등)이 없어 약한 근거로만 셈(아래 ↳)` : '';
  const was = r.firstVerdict && r.firstVerdict !== r.verdict ? ` · 처음(${kstStamp(r.firstCheckedAt)}) ${r.firstVerdict}${why}` : '';
  // 11-30: 같은 기사가 채널마다 주소 꼴만 달라(www·http) 두 줄을 차지했다(kpinews 비스페놀A — 네이버·빙) — 주소(호스트 www·m 뺌, 끝 / 뺌)나
  // 날짜+제목이 같으면 한 줄로, 채널은 '네이버·빙'처럼 묶는다
  const shown = [...uniqueEvidence(ev.filter((e) => !e.before)).slice(0, 2), ...uniqueEvidence(ev.filter((e) => e.before)).slice(0, 1)];
  // 다시 본 항목은 그 뒤 실행에서 또 보지 않는다 — 두 표시를 한 줄로(11-09 13:10: '다시 봄 · 다시 안 봄'이 함께 떠 헷갈림)
  const again = r.recheck ? (old ? ` · 대조 규칙이 바뀌어 72시간 지난 뒤 ${own}에 한 번 다시 봄(그 뒤로는 범위 밖)` : ' · 대조 규칙이 바뀌어 72시간 지난 뒤 다시 봄')
    // 11-22: 대조 낱말이 늦게 생겼거나 실행이 비어 72시간 안에 못 본 A를 그 뒤 한 번 처음 본 것(radar_press_check.rechecks late)
    : r.late ? ` · 항목 72시간 지난 뒤 ${own}에 처음 대조(대조 낱말이 늦게 생겼거나 실행이 비었음 — 그 사이 기사가 났을 수 있음)` : '';
  // 근거 기사 제목 숫자가 항목 숫자와 같은지(11-09, scoop_screen.title_numbers) — 같은 사건인지 가르는 근거, 판정은 그대로
  const sameNum = uniqueEvidence(ev.filter((e) => !e.before && e.numbers?.found?.length)).length;
  const numSum = r.verdict === '관련 보도 있음' && sameNum ? ` · 제목 숫자까지 항목과 같은 기사 ${sameNum}건 — 같은 사건일 가능성 높음` : '';
  return [`   보도 대조(자동 ${own}): ${r.verdict}${tail}${was}${numSum}${again}${stale}`,
    ...shown.map((e) => `     ↳ ${e.date ?? '날짜?'} [${e.channel}] ${e.title}${e.url ? ` ${e.url}` : ''}${evidenceNote(e, r.verdict)}${numberNote(e, fact)}`)];
}
export function evidenceKey(e) {
  const u = String(e?.url ?? '').trim();
  const m = /^https?:\/\/(?:www\.|m\.)?([^/?#]+)([^#]*)/i.exec(u);
  return m ? `${m[1].toLowerCase()}${m[2].replace(/\/+$/, '')}` : `${e?.date ?? ''}|${String(e?.title ?? '').replace(/\s+/g, ' ').trim()}`;
}
// 네이버 제목은 끝이 잘린다('…3건 최...') — 날짜가 같고 한쪽 제목(잘린 꼬리 뺌, 열 글자 이상)이 다른 쪽의 앞부분이면 같은 기사
const bareTitle = (t) => String(t ?? '').replace(/\s+/g, ' ').trim().replace(/(?:\.{2,}|…)$/u, '').trim();
function sameArticle(a, b) {
  if (evidenceKey(a) === evidenceKey(b)) return true;
  if (!a?.date || a.date !== b?.date) return false;
  const [x, y] = [bareTitle(a.title), bareTitle(b.title)].sort((p, q) => p.length - q.length);
  return x.length >= 10 && y.startsWith(x);
}
export function uniqueEvidence(list) {
  const out = [];
  for (const e of list ?? []) {
    const same = out.find((r) => sameArticle(r, e));
    if (same) {
      if (e.channel && !same.channels.includes(e.channel)) same.channels.push(e.channel);
      if (bareTitle(e.title).length > bareTitle(same.title).length) same.title = e.title;   // 안 잘린 제목으로
      continue;
    }
    out.push({ ...e, channels: e.channel ? [e.channel] : [] });
  }
  return out.map(({ channels, ...r }) => ({ ...r, channel: channels.join('·') || r.channel }));
}
// 11-30: 항목은 세율을 범위로 적는데(일본 BPA '세율 2.4~8.7%') 기사 제목은 업체 하나의 세율('7% 반덤핑 관세')을 쓴다 — 범위 안이면
// '다름'이 아니다. 제목의 % 숫자가 모두 항목에 적힌 범위 안에 들 때만 그렇게 적는다(다른 숫자가 섞이면 그대로 '다름').
const PCT_RANGE = /(\d+(?:\.\d+)?)\s*%?\s*[~∼～–-]\s*(\d+(?:\.\d+)?)\s*%/g;
export function pctRanges(text) {
  return [...String(text ?? '').matchAll(PCT_RANGE)].map((m) => [Number(m[1]), Number(m[2])]).filter(([lo, hi]) => lo < hi);
}
function numberNote(e, fact = '') {
  const n = e.numbers;
  if (!n?.article?.length) return '';
  if (n.found?.length) return ` (숫자 ${n.found.join('·')} 항목과 같음)`;
  const ranges = pctRanges(fact);
  const inRange = (a) => { const m = /^(\d+(?:\.\d+)?)\s*[%％]$/.exec(String(a).trim()); return m && ranges.some(([lo, hi]) => Number(m[1]) >= lo && Number(m[1]) <= hi); };
  if (ranges.length && n.article.every(inRange)) {
    const hit = ranges.filter(([lo, hi]) => n.article.some((a) => { const v = Number(String(a).replace(/[^\d.]/g, '')); return v >= lo && v <= hi; }));
    return ` (숫자 ${n.article.join('·')} — 항목 세율 범위 ${hit.map(([lo, hi]) => `${lo}~${hi}%`).join('·')} 안, 업체 하나의 세율일 수 있음 — 원문 업체별 표로 확인)`;
  }
  return ` (숫자 ${n.article.join('·')} — 항목 숫자와 다름, 다른 건일 수 있음)`;
}
// 근거 줄 꼬리표. 미보도 후보에 붙은 근거는 모두 판정에 안 센 약한 근거다 — 꼬리표가 없으면 뒷받침 기사로 읽힌다
// (10-31 운영: 퍼스트솔라 10-Q 항목에 「한화솔루션, ESS·태양전지 특허 폭증」이 꼬리표 없이 붙었다 — 퍼스트솔라 없음).
export function evidenceNote(e, verdict) {
  const why = String(e.why ?? '');
  if (e.before) return ' (앞선 기사: 항목 날짜 전이라 판정에 안 셈 — 같은 사업의 앞선 보도일 수 있음)';
  if (/^본문에만/.test(why)) return ' (약한 근거: 본문에만, 제목 불일치)';
  const missing = (/있으나 (.+?) 없음/.exec(why) ?? [])[1] ?? (/낱말\(.*?\)은 겹치나 (.+?) 없음/.exec(why) ?? [])[1];
  if (missing) return ` (약한 근거: ${missing} 없음 — 다른 건일 수 있음)`;
  return verdict === '미보도 후보' ? ' (약한 근거: 판정에 안 셈)' : '';
}

// id → how radar_today would show it now (watch, kind, tier, short title). Used to label judgments.
export async function itemIndex(ctx) {
  const docs = await readFeeds(ctx, WATCHES.map((w) => w.feed), 8, { lite: true });   // 12-18: 큰 문서는 읽기용 축약본(screen.mjs LITE)
  const index = new Map();
  for (const x of collect(docs, 0, '', { all: true })) {
    if (!x.id || index.has(x.id)) continue;
    const head = String(x.fact ?? '').split(' — ')[0];  // the headline, without the digest's notes
    const row = { watch: x.watch, kind: x.kind ?? '', tier: x.tier, flag: x.flag ?? '',
      title: `${x.company && !head.startsWith(x.company) ? `${x.company} · ` : ''}${head}`.slice(0, 120) };
    index.set(String(x.id), row);
    // 12-24: 한 줄로 묶인 줄(관보 심사 단서·자회사·지주 공시·상표)의 id도 묶은 줄로 찾게 한다 — 그 id로 남은 판정이 제목을 잃지 않게
    for (const a of x.aka ?? []) if (!index.has(String(a))) index.set(String(a), row);
  }
  return index;
}

// radar_health(기자 전용)에도 감시의 수집 상태를 싣는다 — 11-29: 굴뚝 측정(CleanSYS 0줄)·한전 전자입찰(접속 시간 초과)·태국 무역구제 실패 동안
// radar_health 첫 줄은 '문제 0곳'(공개 원천만 센다)이었고, 감시 상태는 radar_today 맨 위에만 있었다
const STALE_SOURCE_DAYS = 90;   // 12-19: 목록의 가장 늦은 등록일이 이만큼 지나면 원천이 멈춘 것일 수 있다(kr_fuel 화면과 같은 90일)
const CHRONIC_FAIL_DAYS = 7;   // 12-18: 확인된 원천 쪽 사정으로 이만큼 넘게 연속 실패하면 안내 줄(scripts/radar_tool_views.py CHRONIC_DAYS와 같은 7일)

export async function watchHealthLines(ctx) {
  const docs = await readFeeds(ctx, WATCHES.map((w) => w.feed), 8, { lite: true });   // 12-18: 큰 문서는 읽기용 축약본(screen.mjs LITE)
  return { lines: health(ctx, docs), total: WATCHES.length };
}

function health(ctx, docs) {
  const lines = [];
  // 11-21: 알림·아침 화면은 수집 상태를 4줄까지만 옮긴다 — 실패가 아닌 안내(토큰 만료 예고·'새 글 없음 연속'만 있는 감시)는 맨 뒤로
  // (11-21 22:11 알림 화면: 토큰 예고·인천 파산 '새 글 없음'이 4줄 중 2줄, 문제 임원 점검 일부 실패는 '그 밖 1줄'로 밀림)
  const low = [];
  const info = [];   // 고장이 아닌 안내(읽기 대기만) — '· '로 시작, 맨 끝
  for (const w of WATCHES) {
    const d = docs[w.feed];
    if (!d) { lines.push(`- ${w.label}: 결과 없음 — 미확인(${w.schedule} 실행 확인)`); continue; }
    if (d.broken) { lines.push(`- ${w.label}: 저장 형식 오류 — 미확인`); continue; }
    const rawH = (ctx.now.getTime() - Date.parse(d.generatedAt)) / 3600000;
    // 평일에만 도는 감시는 토·일을 빼고 잰다(screen.mjs weekdayHours). 주 1회(월) 감시는 문턱(192시간)이 이미 주말을 품는다
    const ageH = /^평일/.test(w.schedule) ? weekdayHours(Date.parse(d.generatedAt), ctx.now.getTime()) : rawH;
    const waiting = (d.checks ?? []).filter((c) => c.status === 'partial' && !c.error && c.pending);  // read budget, not a failure
    const paused = (d.checks ?? []).filter((c) => c.status === 'waiting');  // call budget or provider cooldown: 미확인, not a failure
    // 지분 감시(governance)는 정상 조회를 'checked', 자료 없음을 'no_data'로 적는다(11-04 첫 화면: '일부 실패 102건'으로 잘못 보임)
    const failedAll = (d.checks ?? []).filter((c) => c.status && !['ok', 'unset', 'waiting', 'checked', 'no_data', 'off'].includes(c.status) && !waiting.includes(c) && !String(c.source ?? '').startsWith('공장등록 이름 규칙'));
    const unset = (d.checks ?? []).filter((c) => c.status === 'unset');
    const issues = [];
    if (Number.isFinite(ageH) && ageH > (w.staleHours ?? 36)) issues.push(`⚠ ${Math.round(rawH)}시간 전 결과`);
    // 11-21: 노동위 첫 화면만 실패하고 달력(기자 컴퓨터 수집) 회의는 읽은 곳은 그렇게 적는다 — 빠진 건 달력 수집 뒤 새로 잡힌 회의뿐
    // 11-23: 주 1회 감시 중 평일에 실패분만 다시 묻는 곳(상표·건축허가)은 그렇게 적는다 — '상표 포스코홀딩스 일부 실패'가 한 주 내내 미확인인지 안 보였다
    // 11-27: 연달아 3번 넘게 실패한 원천은 몇 번째·언제부터인지 붙이고 앞에 둔다(한전 전자입찰 11-23부터 — 한 번 실패와 구분)
    const srcCount = sourceCounts(d.checks);
    const streak = (c) => d._returnedWatch?.fail?.[failKey(c, srcCount)];
    // 12-01: 원인을 확인해 둔 실패(수집기가 오류 뒤 ' · '로 붙인 확인 사정 — 한전 포털 전체 503)는 짧게 붙인다(우리 쪽 고장인지 바로 보이게)
    const causeOf = (c) => String(c.error ?? '').split(' · ').slice(1).join(' · ').replace(/\s+/g, ' ').trim().split(' — ')[0];
    const sinceNote = (f) => (Date.parse(f.since) < Date.parse(FAIL_TRACK_START) + 6 * 3600000 ? `${kstStamp(f.since)}(기록 시작) 전부터` : `${kstStamp(f.since)}부터`);
    // 12-20: 90자에서 그냥 자르면 한전 사정이 "첨부 이름도 '(…"처럼 따옴표 안에서 끊겼다 — 넘으면 90자 안의 마지막 쉼표·마침표 앞에서 끊는다
    const shortCause = (cause) => {
      if (cause.length <= 90) return cause;
      const head = cause.slice(0, 89);
      const at = Math.max(head.lastIndexOf(', '), head.lastIndexOf('. '));
      return `${(at >= 30 ? head.slice(0, at) : head).trimEnd()}…`;
    };
    const streakNote = (c) => {
      const f = streak(c);
      if (!f || !(f.n >= 3) || !Number.isFinite(Date.parse(f.since))) return '';
      const cause = causeOf(c);
      return ` — ${f.n}회 연속 실패, ${sinceNote(f)}` + (cause ? ` · 확인된 사정: ${shortCause(cause)}` : '');
    };
    // 12-18: 원천 쪽 사정이 확인된(수집기가 붙인 확인 사정이 있는) 연속 실패가 7일을 넘으면 알려진 한계로 보고 '확인할 곳'(⚠)이 아니라
    // 맨 끝 안내 줄(· )로 — 한전 전자입찰(전력데이터개방포털 전체 중단, 52회)이 3주째 즉시 알림·아침 화면이 옮기는 수집 상태 4줄 중 한 줄을
    // 차지했다. 그 부분은 여전히 미확인이라 줄은 지우지 않는다. 사정이 확인되지 않은 실패는 며칠째든 그대로 확인할 곳
    const chronicDays = (c) => {
      const f = streak(c);
      const t = Date.parse(f?.since ?? '');
      return f && f.n >= 3 && causeOf(c) && Number.isFinite(t) ? (ctx.now.getTime() - t) / 86400000 : 0;
    };
    const chronic = failedAll.filter((c) => chronicDays(c) >= CHRONIC_FAIL_DAYS);
    const failed = failedAll.filter((c) => !chronic.includes(c));
    for (const c of chronic) {
      const f = streak(c);
      const before = Date.parse(f.since) < Date.parse(FAIL_TRACK_START) + 6 * 3600000;
      info.push(`· ${w.label}: ${c.source ?? c.company ?? c.target} — 원천 쪽 장기 중단 ${Math.floor(chronicDays(c))}일${before ? ' 넘게' : '째'}`
        + `(${f.n}회 연속 실패, ${sinceNote(f)}) · 확인된 사정: ${shortCause(causeOf(c))} — 알려진 한계라 확인할 곳에는 안 셈 · 그 부분 0건은 미확인`);
    }
    // 12-19: 조회는 되는데 원천 목록에 새 행이 오래 안 들어오는 곳(수집기가 목록 전체의 가장 늦은 등록일을 적은 곳 — 연비 신고는
    // 2024-11-29가 마지막) — 실패가 아니라 상태에는 안 보였다. 안내 줄로 남긴다(확인할 곳에는 안 셈 · 그 원천의 '새 항목 없음'은 미확인)
    for (const c of d.checks ?? []) {
      const lag = c.status === 'ok' && c.latestRegistered ? Math.floor((Date.parse(String(d.generatedAt).slice(0, 10)) - Date.parse(c.latestRegistered)) / 86400000) : NaN;
      if (lag >= STALE_SOURCE_DAYS) info.push(`· ${w.label}: ${c.source ?? w.label} — 조회는 되나 목록 전체에서 가장 늦은 등록일 ${c.latestRegistered}(${lag}일째 새 등록 없음) · 원천 목록이 갱신을 멈췄을 수 있어 '새 항목 없음'은 미확인 — 확인할 곳에는 안 셈`);
    }
    const shown = [...failed].sort((a, b) => (streak(b)?.n ?? 0) - (streak(a)?.n ?? 0));
    // 11-30: 3곳만 이름을 적고 나머지는 '외 n곳'(화면이 '일부 실패 4건(양산시, 구미시, 청주시)'로 한 곳이 말없이 빠졌다)
    // 12-01: 같은 질의 묶음(원천 이름 첫 낱말이 같은 것 — '공장등록 HL만도'·'공장등록 한국지엠' …)이 셋 넘게 실패하면 한 덩어리로 세고
    // 오류 종류별 수를 적는다(아침 '일부 실패 54건(공장등록 에이치엘만도, 공장등록 HL만도, 공장등록 한국지엠 외 51곳)'은 제공기관 응답 없음
    // ReadTimeout 31·실행 시간 상한 23이었는데 이름 세 개만 보였다). 연속 실패 표시가 붙는 원천은 따로 둔다
    // 12-08: 관보 확인 화면·호출 제한으로 '일부'가 된 것은 우리 쪽 고장이 아니다 — 이유를 짧게 붙인다(00:06 '일부 실패 1건(미국 관보)'만 보였다)
    // 12-19 운영: 문제 임원 점검 오류 글이 'ConnectTimeout: HTTPSConnectionPool(…)'로 시작해 괄호에 원천 이름 대신 파이썬 오류 이름
    // '(ConnectTimeout:)'이 보였다 — 앞 낱말이 오류 이름이면 우리말 까닭으로 바꾸고(모르는 이름은 뺀다), 원천 이름('CBAM 목록')은 그대로
    const connWhere = (err) => {
      // 12-23: 협력사 회생·파산의 '공장등록 업종 조회'는 '4건 실패(대상레미콘: ConnectionError · …)'로 적어, 아래 규칙이 앞 두 낱말을 떼어
      // '(4건 실패(대상레미콘:)'로 보였다 — 몇 곳 중 어느 회사인지로 바꾼다
      // 12-23: 국민연금 '지난 달 채우기 1곳 이름 검색 실패(주식회사 영풍: ReadTimeout)'처럼 앞에 무엇을 하다 실패했는지가 붙은 꼴도
      // '3회 연속 실패 — 원천 서버 연결 끊김'으로만 보여 실행마다 같은 사업장 하나가 걸리는 것인지 안 보였다
      const many = /^(?:[^(]*? )?(\d+)(?:건|곳)(?: [^(]*?)? 실패\((.+)$/.exec(String(err));
      if (many) {
        const n = Number(many[1]);
        const names = many[2].split(' · ').map((x) => x.split(/:\s/)[0].trim()).filter(Boolean).slice(0, 3);
        return names.length ? `(${n}곳 실패: ${names.join('·')}${n > names.length ? ` 외 ${n - names.length}곳` : ''})` : `(${n}곳 실패)`;
      }
      const m = String(err).match(/^([^ ]+(?: [^ ]+)?) (?=HTTPS|Connection|Read|Connect|Remote|Max)/);
      if (!m) return '';
      if (!/^[A-Za-z.]*(?:Error|Timeout|Disconnected|Exception):?$/.test(m[1])) return `(${m[1]})`;
      const ko = fetchErrKo(m[1].replace(/:$/, ''));
      return /[가-힣]/.test(ko) ? `(${ko})` : '';
    };
    // 12-23: 나라장터 부정당제재는 원천 전체가 '5회 연속 실패'로 보였지만 못 읽은 회사는 실행마다 달랐다(동국씨엠·르노코리아는
    // 12-22까지 정상) — 수집기가 남긴 '한 회사 최장 연속 실패'(companyStreak)가 원천 연속 횟수보다 짧으면 그렇다고 붙인다
    const companyNote = (c) => {
      const k = Number(c.companyStreak);
      const n = streak(c)?.n ?? 0;
      if (!(k >= 1) || !(n >= 3)) return '';
      return k < n ? ` · 못 읽은 회사는 실행마다 바뀜(한 회사 최장 ${k}회 연속)` : ` · 같은 회사가 ${k}회 연속 못 읽힘`;
    };
    const why = (c) => (/자동 접속 확인 화면/.test(String(c.error ?? '')) ? ' — 관보가 자동 접속 확인 화면을 띄움(넘지 않음 · 저장된 세율 그대로 · 다음 실행에 이어 읽음)'
      : /HTTP 429/.test(String(c.error ?? '')) && c.status === 'partial' ? ' — 호출 제한(HTTP 429) · 다음 실행에 이어 읽음'
      // 12-08: EU 관보 01:10 실행 'CBAM 목록 HTTPSConnectionPool(host=…'처럼 연결이 끊겨 일부만 못 읽은 것 — 원천 쪽 일시 장애일 수 있다
        : !c.calendarOnly && /HTTPSConnectionPool|ConnectionError|ConnectTimeout|ReadTimeout|RemoteDisconnected|Max retries/.test(String(c.error ?? '')) && c.status === 'partial'
          ? ` — 원천 서버 연결 끊김${connWhere(c.error)} · 다음 실행에 다시`
          // 12-19: 나라장터 부정당제재는 오류 글 없이 곳 수(ok/of)와 오류 종류별 수(errors)만 적는다 — '이번 실행 처음 실패'만 보여
          // 49곳 중 3곳(연결 실패)만 못 읽은 것인지 안 보였다(12-18 11:20 실행 46/49)
          : c.status === 'partial' && !c.error && Number.isFinite(c.ok) && Number.isFinite(c.of) && c.of > c.ok && c.errors && typeof c.errors === 'object'
            ? ` — ${c.of}곳 중 ${c.of - c.ok}곳 못 읽음(${Object.entries(c.errors).map(([k, n]) => `${fetchErrKo(k)} ${n}`).join('·')})${companyNote(c)} · 다음 실행에 다시`
            // 12-19: 해외 법인 인사 — 늘 읽히던 경영진 화면이 거의 빈 채로 온 것(Sun Metals 13:48 '줄 2')이 '이번 실행 처음 실패'로만 보였다
            : c.status === 'partial' && /^늘 읽히던 화면이 거의 빈 채로 옴/.test(String(c.error ?? ''))
              ? ' — 늘 읽히던 화면이 거의 빈 채로 옴(일시 응답·확인 화면일 수 있음 · 지난 명단 그대로) · 다음 실행에 다시' : '');
    // 12-11: 연속 실패가 3번 안 된 원천은 몇 번째인지 붙인다 — 12-11 20시 radar_health '확인할 곳 6곳' 가운데 넷(슬로바키아 등기 RPO 503 셋·
    // 튀르키예 관보 ConnectTimeout)은 직전 실행까지 정상이던 한 번 실패였는데, 이름만 보여 며칠째 고장인 곳(국회 회의록 7회)과 구분이 안 됐다
    // 12-20: 3번 안 된 실패는 까닭(오류 글)이 안 보여 원천 서버가 안 열린 것(캐나다 CBSA·CITT 연결 시간 초과)인지, 수집기가 남긴 사정
    // (국민연금 '목록 번호가 다시 매겨짐')인지 알 수 없었다 — 연결 오류는 우리말로, 우리말 사정은 짧게, 파이썬 글·모르는 영문은 뺀다
    const freshWhy = (c) => {
      const e = String(c.error ?? '').split(' · ')[0].replace(/\s+/g, ' ').trim();
      if (!e) return '';
      if (/HTTPS?ConnectionPool|Max retries|RemoteDisconnected/.test(e)) return /Timeout|timed out/.test(e) ? '응답 시간 초과' : '원천 서버 연결 끊김';
      const ko = fetchErrKo(e);
      return /^HTTP \d{3}$/.test(ko) || (/[가-힣]/.test(ko) && !/[A-Za-z]+(?:Error|Exception)|Traceback/.test(ko)) ? shortCause(ko) : '';
    };
    const fresh = (c) => {
      const f = streak(c);
      if (!f || !(f.n >= 1 && f.n < 3) || !Number.isFinite(Date.parse(f.since)) || Date.parse(f.since) < Date.parse(FAIL_TRACK_START) + 6 * 3600000) return '';
      const w = freshWhy(c);
      return `${f.n === 1 ? '이번 실행 처음 실패' : '2회 연속 실패'}${w ? `(${w})` : ''}`;
    };
    // 이유가 이미 붙는 '일부'(관보 확인 화면·호출 제한·연결 끊김 — 모두 '다음 실행에' 문구가 있다)는 그대로 둔다
    const tail = (c) => why(c) || (fresh(c) ? ` — ${fresh(c)}` : '');
    // 12-19: 국회 회의록이 'n회 연속 실패, 언제부터'로만 보여 회의록 PDF 사이트에 닿지 않아 미룬 것(넘기지 않음 · 다음 실행에 다시)인지
    // 안 보였다(12-19 09:50·13:05 실행 7건) — 수집기가 적은 미룬 수(unreachable)를 붙인다
    const held = (c) => (Number(c.unreachable) > 0 ? ` · 회의록 PDF 사이트 접속 안 됨 — ${c.unreachable}건 미룸(넘기지 않음) · 다음 실행에 다시` : '');
    // 12-22: 나라장터 부정당제재가 매일 50곳 중 몇 곳만 못 읽는데(12-22 46/50, 못 읽은 곳도 날마다 다름) 3번째부터 '4회 연속 실패, 언제부터'만
    // 보여 원천 전체가 나흘째 안 되는 것처럼 읽혔다 — 이번 실행이 일부 실패면 연속 표시 뒤에도 이번에 몇 곳을 못 읽었는지(why) 붙인다(미룬 수가 붙는 국회 회의록은 그것만)
    const partialNow = (c) => (c.status === 'partial' ? why(c) : '');
    // 12-23: 해외 파트너 공시는 EDGAR 질의 문구 27개가 모두 원천 'EDGAR'라 '일부 실패 4건(EDGAR — 이번 실행 처음 실패(HTTP 500), EDGAR — …,
    // EDGAR — … 외 1곳)'으로 어느 출입처 문구가 빠졌는지 안 보였다 — 같은 원천 이름이 저장본에 여럿이면 대상(target)을 붙인다
    const nameOf = (c) => (c.source && c.target && srcCount[c.source] > 1 && String(c.target) !== String(c.source)
      ? `${c.source} ${String(c.target).slice(0, 40)}` : c.source ?? c.company ?? c.target);
    // 12-23: 연속 표시(3회)가 안 된 국회 회의록은 미룬 수가 빠지고 '원천 서버 연결 끊김'(열린국회정보가 끊긴 것처럼)으로만 보였다 —
    // 목록은 읽혔고 회의록 PDF 사이트에만 닿지 않은 것이라 미룬 수를 먼저 쓴다
    const heldNow = (c) => (Number(c.unreachable) > 0 ? ` — 회의록 PDF 사이트 접속 안 됨 · ${c.unreachable}건 미룸(넘기지 않음) · 다음 실행에 다시` : '');
    // 12-24: 지자체 고시·공고 광양시가 '2회 연속 실패(응답 시간 초과)'로만 보여 기자 컴퓨터 대신 수집도 실패한 것(브라우저 수집 HTTP 400)이
    // kr_official 구역 머리에만 있었다 — 수집기가 남긴 대신 수집 실패 까닭(fallback)을 붙인다(기자 컴퓨터 쪽이라 기자가 손볼 수 있는 일)
    const backup = (c) => (c.fallback ? ` · 대신 수집도 못 씀: ${String(c.fallback).slice(0, 60)}` : '');
    const label = (c) => `${nameOf(c)}${c.calendarOnly ? '(첫 화면만 실패 — 달력 회의는 읽음)' : ''}${streakNote(c)}${streakNote(c) ? held(c) || partialNow(c) : heldNow(c) || tail(c)}${backup(c)}`;
    const head = (c) => String(c.source ?? '').split(' ')[0];
    const bunch = new Map();
    for (const c of shown) if (!streakNote(c) && String(c.source ?? '').includes(' ')) bunch.set(head(c), [...(bunch.get(head(c)) ?? []), c]);
    const kindOf = (c) => String(c.error ?? '오류 미기록').replace(/\s*—.*$/, '').replace(/\s+/g, ' ').trim().slice(0, 24);
    const parts = [];
    const done = new Set();
    // 12-22 23:36 운영: 지자체 고시·공고가 40곳 중 27곳 ConnectTimeout(1분 뒤 다시도 0곳 — 수집기가 networkOutage로 적음)인데 수집 상태는
    // '일부 실패 27건(여수시…, 서산시…, 당진시 — 이번 실행 처음 실패 외 24곳)'으로 시·군마다 고장처럼 보였다. 저장본에 러너 쪽 접속 장애
    // 표시가 있으면 연속 표시(3회 이상)가 없는 연결 오류는 한 덩어리로 묶고 그 까닭을 적는다(연속 실패한 곳은 따로 그대로)
    const outage = d.networkOutage;
    const netRx = NET_ERROR_RX;
    const netDown = outage && Number(outage.down) > 0 ? shown.filter((c) => !streakNote(c) && netRx.test(String(c.error ?? ''))) : [];
    const outageSet = new Set(netDown.length >= 3 ? netDown : []);
    if (outageSet.size) {
      parts.push(`한꺼번에 접속 실패 ${outageSet.size}곳 — 러너 쪽 접속 장애로 보임(${Number(outage.of) > 0 ? `${outage.of}곳 중 ` : ''}${outage.down}곳 연결 오류${/^kr-local$/.test(w.feed) ? ' · 1분 뒤 다시 읽어도 안 됨' : ''}) · 원천 고장으로 단정 못 함 · 다음 실행에 다시`);
    }
    for (const c of shown) {
      if (outageSet.has(c)) continue;
      const g = bunch.get(head(c))?.filter((x) => !outageSet.has(x));
      if (g && g.length > 3) {
        if (done.has(head(c))) continue;
        done.add(head(c));
        const kinds = {};
        for (const x of g) kinds[kindOf(x)] = (kinds[kindOf(x)] ?? 0) + 1;
        parts.push(`${head(c)} ${g.length}건(${Object.entries(kinds).sort((a, b) => b[1] - a[1]).slice(0, 3).map(([k, n]) => `${k} ${n}`).join('·')})`);
      } else parts.push(label(c));
    }
    if (failed.length) issues.push(`일부 실패 ${failed.length}건(${parts.slice(0, 3).join(', ')}${parts.length > 3 ? ` 외 ${parts.length - 3}곳` : ''})${w.retry ? ` — ${w.retry}` : ''}`);
    if (unset.length) issues.push(`미설정 ${unset.map((c) => `${c.source}(${c.error ?? '열쇠 없음'})`).join(', ')}`);
    // 11-30: 대기 이유가 읽기 한도가 아닌 곳(타사 공시 원문 — DART가 아직 파일을 안 줌)은 그 이유(pendingWhy)를 적는다
    const waitAt = issues.length;
    // 12-17: 건축허가는 시간 한도로 남은 번지(pendingWhat '번지', pendingUnit '곳')를 대기로 적는다 — '원문 대기 n건'이 아니다
    if (waiting.length) issues.push(waiting.map((c) => `${c.source}${c.pendingWhat ? ` ${c.pendingWhat}` : /(?:원문|본문)$/.test(String(c.source ?? '')) ? '' : ' 원문'} 대기 ${c.pending}${c.pendingUnit ?? '건'}(${c.pendingWhy ?? '실행당 읽기 한도, 다음 실행에서 읽음'})`).join(', '));
    if (paused.length) issues.push(`대기 ${paused.length}곳(${[...new Set(paused.map((c) => waitReason(c.reason)))].join(', ')})`);
    // 조용한 0건(screen.mjs returnedWatch): 감시는 '정상'인데 원천이 두 번 연달아 0줄·급감 — 사이트 형식이 바뀌었을 수 있다
    // 12-23: #2365(재시도 실행의 줄 수는 의심에 안 셈)는 다음 재시도 실행이 와야 저장된 의심을 내린다. 그런데 12-22 13:30 재시도가 남은 번지를
    // 다 물어 다음 재시도(12-23 13:30)는 '남은 번지 없음 — 건너뜀(결과 유지)'으로 아무것도 저장하지 않는다 — 12-22 고치기 전에 저장된
    // '건축인허가: 2줄로 급감'이 다음 월요일 전체 실행까지 radar_today 맨 위에 남는다. 지금 문서가 그 재시도 실행이고 의심 줄 수가 재시도 크기
    // 이하면(그 재시도에서 생긴 의심) 보이지 않는다
    const retryOf = (x) => (d.checks ?? []).find((c) => c?.source === x.source && c.retriedAt && Number.isFinite(c.retried));
    const silentAll = (Array.isArray(d._returnedWatch?.silent) ? d._returnedWatch.silent : [])
      .filter((x) => !(x.kind !== 'quiet' && Number.isFinite(x.now) && retryOf(x) && x.now <= retryOf(x).retried));
    const silent = silentAll.filter((x) => x.kind !== 'quiet');
    const quiet = silentAll.filter((x) => x.kind === 'quiet');
    if (silent.length) {
      // 11-29: 굴뚝 측정은 끊김 의심 실행에서 이름 없이 한 번 확인 조회한다(#1216·#1218) — 그 결과가 있으면 '사이트 목록 확인' 대신 적는다
      // (11-29 18:29 실행: '이름 없이 조회해도 0줄 — 원천 전체가 비어 있음(제공기관 장애·점검 의심)')
      const probeOf = (src) => (/이름 없이 (?:조회해도 0줄|조회하면 줄이 온다)[^;]*/.exec(String((d.checks ?? []).find((c) => c.source === src)?.error ?? '')) ?? [])[0] ?? null;
      const probes = silent.slice(0, 3).map((x) => probeOf(x.source));
      issues.push(`⚠ 형식 변경 의심 ${silent.length}곳(${silent.slice(0, 3).map((x, i) => `${x.source}: ${x.kind === 'zero' ? '정상 응답인데 0줄' : `${x.now}줄로 급감`}`
        + `, 이전 ${(x.before ?? []).join('·')}줄${probes[i] ? ` · 확인 조회: ${probes[i]}` : ''}`).join(' / ')})`
        + (probes.every(Boolean) ? '' : ' — 원문 사이트 목록이 보이는지 확인'));
    }
    // 11-21: 기간 안 새 글만 0이고 목록 전체(total)는 응답 — 한산한 기간일 수 있다(공고가 다른 번호로 옮겨 간 경우도 total은 남는다)
    let quietExplained = false;
    if (quiet.length) {
      // 11-23 문구: '새 글 없음 연속 1곳 … 이전 5·5·5·5줄 → 0'이 무슨 뜻인지(언제부터·어느 쪽이 최근인지) 바로 읽히지 않았다
      // since는 '두 번째 0건'을 받은 시각(screen.mjs returnedWatch) — 0건이 시작된 시각이 아니므로 '처음 표시'로 적는다
      const sinceOf = (x) => { const t = Date.parse(x.since ?? ''); return Number.isFinite(t) ? `, ${kstStamp(new Date(t).toISOString())} 실행에서 처음 표시` : ''; };
      // 12-01: 감시가 목록 맨 위(가장 최근) 게시일(latest)을 남기면 그것으로 가른다 — 조회 시작일(since)보다 앞이면 그 뒤 새 공고가 없는 것(부산·창원·광주
      // 법인파산: 맨 위 11-26~27, 조회 시작 11-28), 시작일 뒤인데 0건이면 거르기가 잘못됐을 수 있다
      const dayRx = /^\d{4}-\d\d-\d\d$/;
      const listDay = (x) => {
        const c = (d.checks ?? []).find((k) => k?.source === x.source) ?? {};
        const l = String(c.latest ?? ''); const s = String(c.since ?? '');
        if (!dayRx.test(l)) return { note: '', quietOk: false };
        // 맨 위 게시일이 시작일보다 3주 넘게 앞이면 한산함보다 목록 정렬·위치가 바뀐 쪽을 의심한다(옛 글부터 주면 맨 위가 몇 달 전)
        const gapD = (Date.parse(s) - Date.parse(l)) / 86400000;
        if (dayRx.test(s) && l < s && gapD > 21) return { note: `, 목록 맨 위 게시 ${l.slice(5)} — 조회 시작 ${s.slice(5)}보다 ${Math.round(gapD)}일 앞(목록 정렬·위치 확인)`, quietOk: false };
        if (dayRx.test(s) && l < s) return { note: `, 목록 맨 위 게시 ${l.slice(5)}(조회 시작 ${s.slice(5)}보다 앞)`, quietOk: true };
        return { note: `, 목록 맨 위 게시 ${l.slice(5)}${dayRx.test(s) ? ` — 조회 시작 ${s.slice(5)} 뒤 게시가 있는데 0건(거르기 확인 필요)` : ''}`, quietOk: false };
      };
      const shownQ = quiet.slice(0, 3).map((x) => ({ x, ...listDay(x) }));
      quietExplained = quiet.every((x) => listDay(x).quietOk);
      const tail = quietExplained ? '그 뒤 새 공고가 없는 한산한 기간(목록은 정상 응답)' : '한산한 기간이거나 공고 위치가 바뀌었을 수 있음';
      issues.push(`새 글 0건이 이어지는 곳 ${quiet.length}곳(${shownQ.map(({ x, note }) => `${x.source}: 기간 안 새 글 0건이 두 번 이상 연달아${sinceOf(x)} — 0건 전 실행(최근부터) ${(x.before ?? []).join('·')}건, 목록 자체는 ${Number(x.total).toLocaleString('en-US')}건 응답${note}`).join(' / ')}) — ${tail}`);
    }
    const onlyQuiet = issues.length === 1 && quiet.length && issues[0].startsWith('새 글 0건이 이어지는 곳');
    // 12-01: 읽기 대기(실행당 한도·DART 원문 아직 없음)만 있는 감시는 고장이 아니다 — '확인할 곳'(⚠)이 아니라 맨 끝 안내 줄(· )로
    // (radar_health가 '타사 공시 속 출입처: 공시 원문 대기 1건'을 ⚠ 확인할 곳으로 셌다 — 다음 실행에서 읽힌다)
    if (waiting.length && issues.length === 1 && waitAt === 0) {
      info.push(`· ${w.label}: ${issues[0]} — 그 부분은 아직 안 읽음(0건 아님)`);
      continue;
    }
    // 12-01: 0건 연속이 모두 '목록 맨 위 게시일이 조회 시작 앞(3주 안)'으로 설명되고 다른 문제가 없으면 수집 상태에 싣지 않는다 —
    // 목록을 읽었고 새 공고가 없는 것이라 '확인할 곳'이 아니다(radar_health가 부산·창원·광주 법인파산을 ⚠ 확인할 곳으로 셌다)
    if (issues.length && !(onlyQuiet && quietExplained)) (onlyQuiet ? low : lines).push(`- ${w.label}: ${issues.join(' · ')} — 해당 부분 0건은 미확인`);
    // 12-17: 같은 회의 상세가 여러 실행 연속으로 안 열려(경남지노위 2건 5회) 원천 쪽 오류로 따로 둔 것 — 고장 줄이 아니라 안내 줄로,
    // 그 회의 사건은 못 읽었으니 미확인이라고 적는다(노동위 kr_labor_watch.py STUCK_RUNS)
    const stuck = (d.checks ?? []).filter((c) => Number(c.stuck) > 0);
    if (stuck.length) {
      const n = stuck.reduce((a, c) => a + Number(c.stuck), 0);
      info.push(`· ${w.label}: 원천에서 계속 안 열리는 회의 상세 ${n}건(${stuck.slice(0, 3).map((c) => `${c.source} ${c.stuck}`).join(', ')}${stuck.length > 3 ? ` 외 ${stuck.length - 3}곳` : ''}) — 여러 실행 연속 실패라 원천 쪽 오류로 보고 상태에는 안 셈 · 그 회의 사건은 미확인`);
    }
    // 감시가 남긴 운영 제안(11-08 지자체: 직접 조회 실패가 잦은 시·군 → 기자 컴퓨터 대신 수집 후보)은 실패 줄과 따로
    // 12-23: 제안은 고장이 아니라 안내 줄(· )로 — radar_health가 '확인할 곳 9곳'이라 했는데 실제 감시는 8곳이었다(지자체 고시·공고가
    // 여수시 실패 줄과 이 제안 줄로 두 번 셈). 실패한 날의 시·군 실패는 위 실패 줄이 따로 센다
    if (typeof d.healthNote === 'string' && d.healthNote) info.push(`· ${w.label}: ${d.healthNote.slice(0, 300)}`);
    // 11-17 기자 결정('전부 추천대로'): EDIS 첨부 본문 토큰 만료 7일 전부터 한 줄. 고장이 아니다 — 만료돼도 목록·제목·당사자는 계속 읽는다(11-15 기자: 필요할 때만 갱신)
    const exp = Date.parse(d.edis?.tokenExpires ?? '');
    if (w.feed === 'trade-remedy' && Number.isFinite(exp) && !d.edis?.tokenNote) {
      // 12-08: D-day는 한국 날짜 차이로 — 12-08 11:47 화면에 12-13 만료가 'D-6'으로 떴다(남은 시간을 올림해 하루가 더 붙음). 날짜도 한국 날짜로
      const kstDay = (ms) => Math.floor((ms + 9 * 3600000) / 86400000);
      const left = kstDay(exp) - kstDay(ctx.now.getTime());
      const kst = new Date(exp + 9 * 3600000).toISOString();
      const state = exp <= ctx.now.getTime() ? '만료' : left > 0 ? `만료 D-${left}(${kst.slice(0, 10)})` : `오늘 ${kst.slice(11, 16)} KST 만료`;
      if (left <= 7) (left > 2 ? low : lines).push(`- ${w.label}: 미국 ITC 문서(EDIS) 첨부 본문 토큰 ${state} — 만료돼도 목록·제목·당사자는 계속 읽는다. 337 본문이 필요하면 EDIS에서 새로 받아 EDIS_API_TOKEN 비밀값을 바꾼다`);
    }
  }
  return [...lines, ...low, ...info];
}

// 겹친 신호: 공장·부지에 닿는 감시(공장등록·건축허가·지자체 고시·국민연금 사업장·굴뚝 측정·단독 후보·전기위)가 14일 안에
// 같은 출입처·같은 시군을 가리키면 묶는다. 하나씩은 공개 자료여도, 여러 감시가 한곳을 가리키면 투자·가동 변화일 가능성이 커진다.
// 장소는 항목 문장에서 시군 이름(공장 이름 포함)을 찾는다 — 못 찾으면 묶지 않는다.
const PLACE_WATCHES = new Set(['kr_official', 'kr_signals', 'scoop_screen']);
const PLACES = [['당진'], ['아산'], ['화성'], ['광양'], ['포항'], ['울산', /울산|온산|울주/], ['여수'], ['순천'], ['인천', /인천|부평/], ['창원'],
  ['평택'], ['군산', /군산|새만금/], ['익산'], ['서산', /서산|대산/], ['대전', /대전|대덕/], ['금산'], ['곡성'], ['함평'], ['광주', /광주(?:광역시|1공장|2공장|\s*기아|공장)|AutoLand\s*광주|광산구/],
  ['완주', /완주|전주공장/], ['봉화', /봉화|석포/], ['구미'], ['청주'], ['원주'], ['예산'], ['진천'], ['음성'], ['동해'], ['부산'], ['양산'],
  ['창녕'], ['안성'], ['광명'], ['천안'], ['영주'], ['삼척'], ['김해'], ['세종'], ['나주']].map(([name, rx]) => [name, rx ?? new RegExp(name)]);
// 사업장 이름에 시군이 없는 큰 공장(굴뚝 측정·국민연금 이름 그대로)
const AGENCY_PLACE = /[가-힣]{2,6}(?:지방|고등|가정|행정|회생|특허)?법원(?:\s*[가-힣]{2,4}지원)?|[가-힣]{2,6}검찰청(?:\s*[가-힣]{2,4}지청)?|[가-힣]{2,4}지청/g;
const SITE_PLACE = [[/현대제철㈜(?![가-힣])|현대제철주식회사(?![가-힣])/, '당진'], [/지에스칼텍스㈜|GS칼텍스주식회사/, '여수'], [/두산에너빌리티\(주\)/, '창원'],
  [/엘에스엠앤엠/, '울산'], [/동국제강㈜(?![가-힣\s]*공장)/, '인천'], [/르노코리아 주식회사/, '부산'], [/케이지모빌리티 주식회사/, '평택'], [/한국지엠주식회사/, '인천'],
  // 11-01 석유화학·정유: 굴뚝 측정 사업장 이름이 회사 이름뿐(대산공장)
  [/에이치디현대오일뱅크(?![^·]*지점)/, '서산']];
const canonCompany = (c) => String(c ?? '').replace(/\s+|\(주\)|㈜|주식회사/g, '').replace(/^현대자동차$/, '현대차').replace(/^기아자동차$/, '기아');

// 묶음의 배경: 새 항목은 아니지만 같은 곳에서 이미 진행 중인 것(국민연금 공사 현장 A·B, 120일 안 건축허가, 지금 멈춘 굴뚝).
export function background(docs, nowMs) {
  const out = [];
  const W = Object.fromEntries(WATCHES.map((w) => [w.feed, w]));
  for (const p of docs['kr-workforce']?.projects ?? []) {
    if (p.tier === 'C' || !p.company) continue;
    out.push({ id: `bg:wf:${p.id}`, background: true, tier: p.tier, tool: 'kr_official', watch: W['kr-workforce'].label, company: p.company, date: p.firstSeen,
      fact: `국민연금 공사 현장 「${p.title ?? p.name ?? ''}」 현장 ${p.sites ?? 1}곳${p.addr ? ` · ${p.addr}` : ''}` });
  }
  const from = new Date(nowMs - 120 * 86400000).toISOString().slice(0, 10);
  const gone = plantGone(docs);
  for (const x0 of docs['kr-building']?.permits ?? []) {
    const x = retierPermit(x0);   // 화면과 같은 등급(다른 회사 건물명·부속 시설은 배경에서도 빼고, 출입처 이름 건물명인 이웃 필지는 넣는다)
    if (x.orphan || gone(x) || x.tier === 'C' || !x.company || String(x.permitted ?? '') < from) continue;
    out.push({ id: `bg:bd:${x.id}`, background: true, tier: x.tier, tool: 'kr_official', watch: W['kr-building'].label, company: x.company, date: x.permitted,
      fact: `건축 ${x.kind ?? ''} ${buildingLine(x)}` });
  }
  for (const s of docs['kr-stacks']?.sites ?? []) {
    if (!(s.stopped ?? []).length) continue;
    // 배출구가 많은 제철소의 한두 개 멈춤은 일상 정비 수준이라 배경으로도 묶지 않는다(굴뚝 감시의 B 기준과 같은 5%)
    // (10-31 운영: 포스코 광양 137개 중 2개·포항 101개 중 2개가 '겹친 신호' 배경으로 붙어 감시 2곳 묶음을 만들었다)
    // 다만 사흘 넘게 멈춘 배출구(굴뚝 감시가 '오래 멈춤'으로 알린 것)는 일상 정비보다 길어 개수와 상관없이 묶는다
    const long = s.stopped.filter((c) => s.stacks?.[c]?.longStopFor);
    if (!long.length && (s.meaningful ?? 0) >= 40 && s.stopped.length < Math.ceil(s.meaningful * 0.05)) continue;
    // 11-29: 원천이 끊긴 뒤(11-28부터 측정 줄 0)에도 마지막 성공 측정의 멈춤이 실행 시각(11-29 14:52)을 달고 '지금 멈춘 굴뚝'으로 붙었다 —
    // 이 사업장 측정이 마지막으로 보인 실행이 6시간 넘게 지났으면 그 시각을 날짜로 쓰고 지금 상태는 미확인이라고 적는다
    const seenAt = Date.parse(String(s.lastSeen ?? ''));
    const stale = docs['kr-stacks'].status === 'failed' || (Number.isFinite(seenAt) && nowMs - seenAt > STACK_STALE_MS);
    out.push({ id: `bg:stk:${s.id}`, background: true, tier: 'B', tool: 'kr_official', watch: W['kr-stacks'].label, company: s.company,
      date: stale && Number.isFinite(seenAt) ? s.lastSeen : docs['kr-stacks'].generatedAt,
      fact: `${s.name} 굴뚝 배출구 멈춤 ${s.stopped.length}개(평소 움직이던 ${s.meaningful ?? '?'}개 중)`
        + (long.length ? ` · 사흘 넘게 멈춤 ${long.length}개(${long.slice(0, 3).map((c) => `${c}번 ${s.stacks[c].stoppedSince}부터`).join(', ')})` : '')
        + (stale ? ` — 마지막으로 측정이 보인 실행(${Number.isFinite(seenAt) ? kstStamp(s.lastSeen) : '시각 미상'}) 기준, 그 뒤 측정 줄 없음(원천 끊김·빠짐) — 지금 상태 미확인` : '') });
  }
  return out;
}

// 문서 알림(11-15 기자 승인): 실제로 단독이 나온 갈래의 문서는 B여도 직접 출입처 이름이 있고 자동 보도 대조가 '관련 보도 있음'이 아니면
// 즉시 알림 대상이다. 60일 동안 즉시 알림 32건 중 이 갈래는 0건이었다(A만 나갔고 21건이 굴뚝) — 기자는 화면을 먼저 열지 않으므로 B에 쌓인 것은 못 본다.
//   · 미국 관보: 세율 표가 든 판정(예비·최종)과 ITC 피해 판정. 개시 공고·기한 연장처럼 표가 없는 고시는 아니다.
//   · 국내 무역위: 회사 칸에 직접 출입처가 적힌 줄(출입처 신청 품목의 회의 안건·진행일정).
//   · 영국 TRA 공개기록: 다른 당사자 문서 본문에 출입처 이름(11-10 S-PVC '한국 특별시장상황' 의견서가 이 꼴이었다). 절차 문서는 아니다.
//   · 공시: 정정 중 큰 변경(금액·기간·해지) — 붙은 '관련 보도'는 원 계약 기사일 수 있다 — 과 보도 대조가 실패한 소송·가처분·정정 공시.
// A는 원래 알림 대상이라 표시하지 않는다. 미국 법원(CIT·CAFC)·영국/호주 출입처 의견서는 수집기가 이미 A를 준다.
// 굴뚝처럼 시끄러워지면 기자가 다시 좁힌다 — 등급(A·B·C)은 바꾸지 않는다.
// 정기보고서 새 줄의 보도 대조 낱말(새 줄에 적힌 것만 고른다)과, 문서 알림을 거는 새 줄 수 상한
const NOTE_WORDS = ['과징금', '과태료', '벌금', '추징', '시정명령', '영업정지', '조업정지', '입찰참가자격', '기소', '담합', '하도급', '중대재해', '산업안전', '퇴직연금', '통상임금',
  '손해배상', '가처분', '특허', '세무조사', '화학물질', '공정위', '국세청', '관세청', '고용노동부', '금감원', '금융위', '환경부', '검찰',
  '매각', '인수', '합병', '분할', '청산', '폐쇄', '중단', '양도', '유상증자', '출자', '사채', '차입', '설립'];
// 나라장터 계약의 늦은 등록(12-02): 등록일 − 계약일(일). 날짜를 못 읽으면 0
export const G2B_LATE_NOTE = 7, G2B_LATE_C = 60;
export function g2bLateDays(x) {
  const a = Date.parse(String(x?.date ?? '').slice(0, 10)), b = Date.parse(String(x?.registered ?? '').slice(0, 10));
  return Number.isFinite(a) && Number.isFinite(b) ? Math.round((b - a) / 86400000) : 0;
}
export const NOTE_ALERT_MAX = 5;
// 취재 단서 감시(11-18 기자 '추천대로'): 최근 30일 레이더 판정 85건 중 씀 1·킬 80 — 킬 59건이 정기보고서 숨은 대목(30)·굴뚝(16)·임원 명단(13).
// 실제 단독(기자 3건, 경쟁지 단독을 레이더가 먼저 잡은 9건 중 5건)은 무역구제 문서·미국 관보 판정·법원 문서에서 나왔다.
// 아래 감시는 단독 후보(A)·즉시 알림·아침 발제 단독 칸에서 빼고 B(취재 단서)로 화면에만 둔다 — 등급을 다시 올리는 건 기자가 정한다.
export const LEAD_FEEDS = ['kr-report-notes', 'kr-exec', 'kr-exec-market', 'kr-stacks', 'union-notices', 'kr-labor', 'council-minutes', 'assembly-minutes', 'kr-workforce'];
// 12-02 기자 결정('숨은대목 다시 올려줘'): 정기보고서 숨은 대목 가운데 사업 매각·철수 줄은 취재 단서에서 다시 올린다 — 12-02 06:00 조선비즈 [단독]
// 「美시마론 팔고 공장도 매물로… 한화솔루션, 수소탱크 사업 손뗀다」를 11-15 18:08 한화솔루션 3분기 보고서 새 줄(보고기간 후 사건: Hanwha Cimarron LLC 지분
// 전부 매각 / 매각예정·중단영업: 오펠라이카 공장 운영 중단)로 396시간 앞서 잡았는데, 취재 단서라 알림이 없었다.
// 올리는 대목: 매각예정·중단영업·보고기간 후 사건·작성기준일 이후 주요사항(11-17 OCI Alabama 매각이 여기 한 줄) — 이 줄은 취재 단서 표시를 떼고(lead:false) 문서 알림.
// 그대로 취재 단서: 제재·소송·연결 범위·이행보증·이해관계자 거래·수주·보고서 전체 새 낱말(11-18 킬 30건의 대부분), 그리고 위 대목이라도
// 늦게 읽은 것·한꺼번에 NOTE_ALERT_MAX줄 넘게 바뀐 것(서식 변경일 수 있음)·매각·인수·청산·중단·재협의 같은 낱말 없이 배당·사채·자사주·보증뿐인 것(noteRoutine).
// 12-07(기자 일괄 승인 — '선택은 너가 추천하는대로'): 타법인 출자 현황의 '출자 법인 장부가 감액(평가손실)'도 올린다. 12-02 블로터 「몸값 3000억이 30억으로…
// 고려아연, 타이드스퀘어 투자 '참패'」·12-04 블로터 「현대모비스, 6년 베팅한 英 '엔비직스' 법정관리…'장부가 969억→0원 위기'」 두 경쟁지 단독이 이 표였다.
// 올해 새 출자·전량 정리(합병 같은 내부 정리가 섞인다)는 그대로 취재 단서. 늦게 읽은 것·한꺼번에 NOTE_ALERT_MAX곳 넘는 감액(서식 변경일 수 있음)은 알림 안 검.
export const INV_ALERT_KIND = '출자 법인 장부가 감액(평가손실)';
export const NOTE_ALERT_KINDS = new Set(['매각예정·중단영업', '보고기간 후 사건', '작성기준일 이후 주요사항', INV_ALERT_KIND]);
export const noteAlertable = (x) => NOTE_ALERT_KINDS.has(x.note) && !x.late && !x.noteRoutine && Number(x.noteLines ?? 0) > 0 && Number(x.noteLines) <= NOTE_ALERT_MAX;
const NOTE_DEAL = /매각|처분|인수|취득|양도|양수|합병|분할|청산|해산|폐쇄|중단|철수|소송|제재|과징금|벌금|화재|폭발|사고|재협의|해지|파업|매입|출자/;
const NOTE_OUTCOME = /판결|선고|승소|패소|기각|인용|화해|조정\s*성립|합의|취하|확정|종결|결정/;
export function docAlert(x, verdict) {
  if (x.tier !== 'B' || verdict === '같은 수치 선행' || x.lead) return null;   // 취재 단서(11-18)는 문서 알림을 걸지 않는다
  const names = [...new Set(String(x.company ?? '').split('·').map((n) => beatName(n)).filter(Boolean))];
  if (!names.length) return null;
  const trade = WATCHES.find((w) => w.feed === 'trade-remedy')?.label, screen = WATCHES.find((w) => w.feed === 'scoop-screen')?.label;
  const ustr = WATCHES.find((w) => w.feed === 'ustr-comments')?.label;
  const notes = WATCHES.find((w) => w.feed === 'kr-report-notes')?.label;
  const covered = verdict === '관련 보도 있음';
  let what = null;
  if (x.watch === trade && !covered) {
    if (x.ruling) what = x.kind === '미국 ITC 피해 판정' ? '미국 ITC 피해 판정' : '세율 표가 든 미국 관보 판정';
    else if (/^무역위 /.test(x.kind ?? '')) what = `국내 ${x.kind}`;
    else if (x.named) what = '영국 TRA 공개기록 — 다른 당사자 문서 본문';
  } else if (x.watch === screen) {
    if (x.flag === '정정') what = '공시 정정 중 큰 변경(붙은 보도는 원 공시 기사일 수 있음)';
    else if (!covered && /소송|가처분|판결|정정/.test(`${x.kind ?? ''} ${x.fact ?? ''}`)) what = '소송·정정 공시(보도 대조 미확인)';
  } else if (x.watch === ustr) {
    // USTR 의견서 본문에 출입처 이름(11-15 감시와 함께 넣음 — 영국 TRA '다른 당사자 문서 본문'과 같은 갈래, 기자가 뺄 수 있다)
    if (!covered && x.named) what = 'USTR 의견서 — 다른 단체·기업 문서 본문';
  } else if (x.watch === notes && !covered && noteAlertable(x)) {
    // 12-02 기자 결정: 숨은 대목 중 사업 매각·철수 줄(NOTE_ALERT_KINDS)만 다시 알림 — 그 밖 대목은 취재 단서라 위 x.lead에서 걸러진다
    if (x.note === INV_ALERT_KIND) return `문서 알림 — 정기보고서 타법인 출자 현황의 ${x.note}에 ${names.join('·')}(B여도 보냄 · 12-07 결정 — 경쟁지 단독 2건이 이 표)`;
    return `문서 알림 — 정기보고서 ${x.note}(앞 보고서에 없던 줄)에 ${names.join('·')}(B여도 보냄 · 12-02 기자 결정)`;
  }
  return what ? `문서 알림 — ${what}에 ${names.join('·')}(B여도 보냄 · 11-15 기자 결정)` : null;
}

// 굴뚝 측정 항목이 즉시 알림 대상인지(11-04): ① 같은 출입처·같은 시군을 다른 감시의 새 항목(배경 아님, 킬 안 한 것)이 함께 가리킴,
// ② 그 사업장에서 평소 움직이던 배출구의 절반 넘게가 사흘 넘게 '가동중지'(사업장이 보낸 시설 멈춤 신고)이거나, 11-12부터 신고 없이
//    측정값 0만 사흘 넘게 이어짐(zeroOnlyLongStop). 아니면 null.
export const STACK_ALERT_HOURS = 72;
// 공장 이름 조각(11-04): '현대제철㈜순천공장' → 순천공장, '롯데케미칼㈜울산2공장' → 울산2공장, '㈜엘지화학 여수공장(용성1단지)' → 여수공장·용성1단지.
// 숫자뿐인 앞말('PBV 2공장'의 2공장)은 어느 공장인지 말해 주지 않아 뺀다.
// 앞말이 '신·새·증설·전기차' 같은 일반 낱말이면 어느 공장인지 말해 주지 않는다('기아 화성 증설공장'은 화성공장과 다른 공장이 아님).
const GENERIC_PLANT = /^(?:[가-힣]|증설|신설|신규|전용|전기차|배터리|합작|해외|국내|현지|생산|완성차|부품|소재|기존|제2|제3|미국|중국|인도|유럽|베트남|멕시코|산업)$/;
export function plantTokens(text) {
  const t = String(text ?? '').replace(/㈜|\(주\)|주식회사/g, ' ');
  return [...new Set([...t.matchAll(/([가-힣0-9]{1,8})(공장|제철소|제련소|단지)/g)]
    .filter((m) => /[가-힣]/.test(m[1]) && !GENERIC_PLANT.test(m[1].replace(/\d/g, '')) && !GENERIC_PLANT.test(m[1])).map((m) => m[1] + m[2]))];
}
// 같은 공장 이름인가: 회사 이름이 붙어 '금호타이어함평공장'처럼 뽑혀도 '함평공장'과 같은 공장으로 본다(끝이 같으면 같음).
export const samePlant = (a, b) => a.endsWith(b) || b.endsWith(a);
// 같은 출입처·같은 시군 묶음을 공장 이름으로 나눈다(11-04): 공장 이름이 적힌 항목끼리 겹치지 않으면 다른 공장 묶음.
// 공장 이름이 없는 항목(국민연금 주소·공장등록 주소)은 어느 공장인지 몰라 나뉜 묶음 모두에 붙는다.
// 의원·노조 발언 같은 자유 글에 나온 공장 이름은 그 출입처 공장이 아닐 때가 많다(11-22: 포항시의회 행감 '협화라고하는 비료공장' 발언으로
// '포스코 · 포항 · 비료공장' 묶음이 따로 생겨 같은 의회 대목 4줄이 묶음 셋에 되풀이됐다) — 공장 이름으로 나누지 않고 모든 묶음에 붙인다.
const FREE_TEXT_WATCHES = new Set(WATCHES.filter((w) => ['council-minutes', 'assembly-minutes', 'union-notices'].includes(w.feed)).map((w) => w.label));
// 노동위 개별 구제신청(부당해고·부당전직·차별시정 — 조정·중재·교섭이 아닌 심판)은 한 사람 사건이라 공장 가동·투자 신호가 아니다
// (11-22 운영: 르노코리아 부산 '부당전직 구제신청' 심판회의가 국민연금 공사 현장 배경과 '르노코리아 · 부산 — 감시 2곳'으로 묶였다). 단독 데스크도 약한 유형(hearing).
const LABOR_LABEL = WATCHES.find((w) => w.feed === 'kr-labor')?.label;
const soloLaborCase = (x) => x.watch === LABOR_LABEL && !/조정|중재|교섭/.test(`${x.kind ?? ''} ${x.fact ?? ''}`.slice(0, 160));
export function splitByPlant(g) {
  const tok = new Map(g.items.map((x) => [x.id, FREE_TEXT_WATCHES.has(x.watch) ? [] : plantTokens(`${x.fact ?? ''} ${x.site ?? ''}`)]));
  const clusters = [];
  for (const x of g.items.filter((y) => tok.get(y.id).length)) {
    const mine = tok.get(x.id);
    const hit = clusters.filter((c) => [...c.tokens].some((k) => mine.some((m) => samePlant(k, m))));
    const merged = { tokens: new Set(mine), items: [x] };
    for (const c of hit) { c.tokens.forEach((k) => merged.tokens.add(k)); merged.items.push(...c.items); clusters.splice(clusters.indexOf(c), 1); }
    clusters.push(merged);
  }
  if (clusters.length < 2) return [g];
  // 공장별로 나뉘면 자유 글(의회·노조 발언)은 어느 공장 묶음에도 붙이지 않는다 — 공장 이름이 아니라 시군 언급이라 묶음마다 같은 줄이 되풀이되고
  // 감시 수만 부풀린다(11-22 운영: 포항시의회 행정사무감사 대목 4줄이 '포항제철소'·'후판제품공장' 두 묶음에 똑같이 붙어 각각 감시 4곳·3곳)
  // 숫자뿐인 공장 이름('롯데케미칼(주) 1공장 부지')은 같은 시군 묶음 안에서 같은 번호 공장('여수1공장')이 하나뿐일 때 그 묶음에만 붙인다
  // (11-22 운영: 여수 중흥동 '1공장 부지' 사용승인이 '여수1공장'과 '첨단소재 여수공장' 두 묶음에 붙어 뒤쪽이 겹친 신호 묶음으로 잘못 생김)
  const numbered = new Map();
  for (const x of g.items) {
    if (tok.get(x.id).length || FREE_TEXT_WATCHES.has(x.watch)) continue;
    const t = String(`${x.fact ?? ''} ${x.site ?? ''}`).replace(/㈜|\(주\)|주식회사/g, ' ');
    const nums = [...new Set([...t.matchAll(/(?:^|[^가-힣A-Za-z0-9])제?(\d{1,2})공장/g)].map((m) => m[1]))];
    if (nums.length !== 1) continue;
    const rx = new RegExp(`^[가-힣]+${nums[0]}공장$`);
    const hit = clusters.filter((c) => [...c.tokens].some((k) => rx.test(k)));
    if (hit.length === 1) numbered.set(x.id, hit[0]);
  }
  const plain = g.items.filter((x) => !tok.get(x.id).length && !FREE_TEXT_WATCHES.has(x.watch) && !numbered.has(x.id));
  const short = (ks) => [...ks].sort((a, b) => a.length - b.length)[0];
  return clusters.map((c) => ({ ...g, plant: short(c.tokens), items: [...c.items, ...g.items.filter((x) => numbered.get(x.id) === c), ...plain] }));
}
// 신고('가동중지') 없이 측정값 0만 이어진 오래 멈춘 배출구(11-12 기자 결정). 셋 다 맞아야 센다:
// ① 굴뚝 감시가 '사흘 넘게 멈춤'으로 표시(longStopFor — 평일 교대 공장은 일하는 시간 72시간으로 센 것),
// ② 측정기 쪽 상태(보수중·기기점검·미수신·측정자료확인중)가 아님 — 그건 측정기 사정이라 판단하지 않는다,
// ③ 쌓인 관측(약 4일) 가운데 멈춘 뒤 숫자가 3번 넘게 있고 모두 0(화면 한 자리 반올림 0.0) — 평소의 10% 아래로 낮게 도는 배출구는 세지 않는다.
const INSTRUMENT_STATUS = new Set(['보수중', '기기점검', '미수신', '측정자료확인중']);
export function zeroOnlyLongStop(st) {
  const status = (st?.status ?? [])[0];
  if (!st?.longStopFor || status === '가동중지' || INSTRUMENT_STATUS.has(status)) return false;
  const since = String(st.stoppedSince ?? '');
  const vals = (st.obs ?? []).filter((o) => Array.isArray(o) && String(o[0] ?? '') >= since).map((o) => o[1]).filter((v) => typeof v === 'number');
  return vals.length >= 3 && vals.every((v) => Math.abs(v) < 0.05);
}
export function stackAlert(x, conv, stacksDoc, nowMs, judged = new Map(), maint = null) {
  const label = WATCHES.find((w) => w.feed === 'kr-stacks')?.label;
  if (!label || x.watch !== label || !['A', 'B'].includes(x.tier)) return null;
  const s = (stacksDoc?.sites ?? []).find((y) => y.company === x.company && (y.name === x.site || String(x.id).includes(`:${y.name}:`)));
  const mine = plantTokens(s?.name ?? x.site ?? '');
  for (const g of conv ?? []) {
    if (!g.items.some((y) => y.id === x.id)) continue;
    // 킬한 항목은 증거로 세지 않는다(include_judged로 화면에 보일 때도). 같은 시군이라도 다른 공장 이름이 적힌 항목
    // (울산1공장 굴뚝 ↔ 울산2공장 공고)은 다른 공장이라 세지 않는다.
    // 11-08: 시군까지만 맞는 겹침은 세지 않고 공장 이름까지 맞을 때만 — 포항·광양·당진처럼 큰 제철소 도시는 도로점용 공고·의회 회의록이
    // 늘 함께 걸려, 기준의 1.0~1.1배 실시간 초과 값까지 즉시 알림으로 갔다(굴뚝 알림 21건 중 킬 9·판정 없음 12, 판정한 굴뚝 16건 모두 킬).
    const ev = g.items.filter((y) => !y.background && y.watch !== label && judged.get(y.id) !== '킬').map((y) => {
      const theirs = plantTokens(y.fact);
      return { y, same: theirs.length && mine.length ? theirs.some((k) => mine.some((m) => samePlant(k, m))) : null };
    }).filter((e) => e.same === true);
    if (ev.length) {
      const others = [...new Set(ev.map((e) => e.y.watch))];
      return `겹친 신호 — ${g.place}에서 ${others.join('·')}도 이 공장을 가리킴(공장 이름까지 맞음)`;
    }
  }
  const m = s?.meaningful ?? 0;
  // 정기보수 메모가 있는 사업장은 '장기 가동중지 신고'로 알리지 않는다(회사가 이미 정기보수라고 확인함)
  const mm = maint?.get(stackSiteKey(x.id));
  if (m >= 2 && !(mm && nowMs <= mm.until)) {
    const at = (v) => Date.parse(`${String(v ?? '').replace(' ', 'T')}:00+09:00`);
    // 멈춘 때는 숫자가 끊긴 첫 측정(stoppedSince)을 먼저 쓴다 — 상태 글자는 11-03부터 읽어 '처음 본 때'가 실제 멈춤보다 늦다(순천 10-31 멈춤 → 11-03 10:30 처음 봄)
    const entries = Object.entries(s.stacks ?? {});
    // 11-29: '사흘 넘게'는 이 사업장 측정이 마지막으로 보인 실행까지만 센다 — 원천이 끊긴 동안(11-28부터 측정 줄 0) 시계만 흘러 사흘을 넘기지 않게
    const seen = Date.parse(String(s.lastSeen ?? ''));
    const ref = Number.isFinite(seen) ? Math.min(nowMs, seen) : nowMs;
    const halted = entries.filter(([, st]) => (st.status ?? [])[0] === '가동중지'
      && ref - Math.min(...[at(st.stoppedSince), at(st.status[1])].filter(Number.isFinite)) >= STACK_ALERT_HOURS * 3600000).map(([c]) => c);
    // 11-12 기자 결정: '가동중지' 신고가 없어도 측정값 0만 사흘 넘게 이어진 배출구도 센다(KG스틸 당진 34번 — 11-04 19:00부터 값 0, 신고 없음).
    const stoppedNow = new Set((s.stopped ?? []).map(String));
    const zero = entries.filter(([c, st]) => !halted.includes(c) && stoppedNow.has(String(c)) && zeroOnlyLongStop(st)).map(([c]) => c);
    const long = halted.length + zero.length;
    if (long * 2 > m) {
      return zero.length
        ? `장기 멈춤 — 평소 움직이던 배출구 ${m}개 중 ${long}개가 사흘 넘게 멈춤('가동중지' 신고 ${halted.length}개 · 신고 없이 측정값 0만 ${zero.length}개: ${zero.slice(0, 4).map((c) => `${c}번`).join(', ')})`
        : `장기 가동중지 신고 — 평소 움직이던 배출구 ${m}개 중 ${long}개가 사흘 넘게 '가동중지'`;
    }
  }
  return null;
}

export function convergence(items, { cut } = {}) {
  const groups = new Map();
  for (const x of items) {
    // 같은 사업장 뒤 줄 때문에 참고로 내린 굴뚝 앞 줄(stackEarlier)은 묶음에는 넣는다 — '같은 사업장 굴뚝 신호 N번(기간)' 횟수가 그대로 나오게
    if ((x.tier === 'C' && !x.stackEarlier) || !x.company || !PLACE_WATCHES.has(x.tool)) continue;
    // 법원·검찰청·지청 이름 속 지명은 공장 자리가 아니다(11-22 운영: 두산에너빌리티 3분기 소송 줄 '창원지방법원 2023구합14037'이 창원 굴뚝과,
    // KG스틸 제재 표 '대전지방법원서산지원'·'고용노동청 천안지청'이 서산·천안으로 읽혔다)
    const text = `${x.fact ?? ''} ${x.company ?? ''}`.replace(AGENCY_PLACE, ' ');
    const places = new Set(PLACES.filter(([, rx]) => rx.test(text)).map(([name]) => name));
    // 사업장 이름으로 정한 시군은 문장에 시군이 하나도 없을 때만(11-22: 두산에너빌리티(주) 화성 동탄 부지 건축허가가 '창원' 묶음에 붙었다)
    if (!places.size) for (const [rx, name] of SITE_PLACE) if (rx.test(text)) places.add(name);
    for (const place of places) {
      const key = `${canonCompany(x.company)}|${place}`;
      if (!groups.has(key)) groups.set(key, { company: canonCompany(x.company), place, items: [] });
      const g = groups.get(key);
      if (!g.items.some((y) => y.id === x.id)) g.items.push(x);
    }
  }
  const out = [];
  for (const g0 of [...groups.values()].flatMap(splitByPlant)) {
    // 같은 허가가 새 항목(bld:…)과 배경(bg:bd:bld:…)으로 두 번 붙지 않게 — 11-22 운영: 포스코 포항 동촌동 증축 허가가 묶음마다 B 줄과 (배경) 줄로 두 번
    const ids = new Set(g0.items.map((x) => String(x.id)));
    const g = { ...g0, items: g0.items.filter((x) => !(x.background && ids.has(String(x.id).replace(/^bg:bd:/, '')) && String(x.id).startsWith('bg:bd:'))) };
    const watches = [...new Set(g.items.map((x) => x.watch))];
    // 배경(기준선 공사 현장·최근 허가·지금 멈춘 굴뚝)만으로는 묶지 않는다 — 최근 14일 A·B 항목이 하나는 있어야 한다.
    // 그 새 항목이 자유 글(지방의회·국회 회의록·노조 성명)뿐이어도 묶지 않는다 — 시군 이름과 회사 이름이 한 대목에 나온 발언일 뿐이고, 큰 공장 도시는
    // 굴뚝·공사 현장 배경이 늘 있어 발언 하나로 묶음이 생긴다(11-22 운영: 울산시의회 '국제정원박람회' 질의 대목이 굴뚝·명촌천 공사 배경과 '현대차 · 울산 — 감시 3곳')
    if (watches.length < 2 || !g.items.some((x) => !x.background && !FREE_TEXT_WATCHES.has(x.watch) && !soloLaborCase(x))) continue;
    const times = g.items.map((x) => Date.parse(x.date)).filter(Number.isFinite);
    const latest = times.length ? Math.max(...times) : null;
    // 날짜만 있는 항목(공고일·허가일)은 한국 날짜로 견준다
    const isNew = (x) => { if (x.background || cut == null) return false; const d = String(x.date ?? ''); if (/^\d{4}-\d{2}-\d{2}$/.test(d)) return d >= kstDate(cut); const t = Date.parse(d); return Number.isFinite(t) && t >= cut; };
    out.push({ ...g, watches, latest, fresh: g.items.some(isNew),
      hasA: g.items.some((x) => x.tier === 'A') });
  }
  return out.sort((a, b) => b.watches.length - a.watches.length || Number(b.fresh) - Number(a.fresh) || Number(b.hasA) - Number(a.hasA) || (b.latest ?? 0) - (a.latest ?? 0));
}

// 묶음에 보일 줄: 새 신호(배경 아님)를 먼저, 배경은 감시별로 한 줄로 합친다
// (10-31 운영: 금호타이어 함평 정련동 공사가 시공사마다 이름이 조금씩 달라 국민연금 공사 현장 배경 3줄이 묶음 4줄 중 3줄을 채웠다).
export function convergenceRows(g, max = 4) {
  const byDate = (a, b) => String(b.date ?? '').localeCompare(String(a.date ?? ''));
  // 같은 사업장의 굴뚝 신호가 날마다 새 항목으로 쌓이면 한 줄로 접는다(가장 최근 줄 + 횟수·기간). 11-22 운영: 'KG스틸 · 당진' 묶음이
  // 11-18·11-19·11-21·11-22 굴뚝 줄 넷으로 넉 줄을 다 써, 함께 가리킨 다른 감시(정기보고서 숨은 대목) 줄이 '같은 묶음 2줄 더'에 묻혔다
  const stackLabel = WATCHES.find((w) => w.feed === 'kr-stacks')?.label;
  const site = (x) => (x.watch === stackLabel && /^stk:/.test(String(x.id)) ? String(x.id).replace(/:\d{4}-\d{2}-\d{2}$/, '') : null);
  const bySite = new Map();
  const fore = [];
  for (const x of g.items.filter((y) => !y.background).sort(byDate)) {
    const k = site(x);
    if (!k) { fore.push(x); continue; }
    if (!bySite.has(k)) { bySite.set(k, [x]); fore.push(x); } else bySite.get(k).push(x);
  }
  for (const [i, x] of fore.entries()) {
    const xs = bySite.get(site(x) ?? '') ?? [];
    if (xs.length < 2 || xs[0] !== x) continue;
    const day = (v) => (String(v.date ?? '').length > 10 ? kstStamp(v.date).slice(0, 5) : String(v.date ?? '').slice(5, 10));
    // id는 그대로 둔다(보도 대조 결과를 id로 찾는다 — 바꾸면 '[미보도 후보]' 표시가 빠진다) — 화면은 idMore로 '외 N'을 붙인다
    fore[i] = { ...x, idMore: xs.length - 1, fact: `같은 사업장 굴뚝 신호 ${xs.length}번(${day(xs[xs.length - 1])}~${day(x)}, 가장 최근 줄) — ${x.fact}` };
  }
  const back = new Map();
  for (const x of g.items.filter((y) => y.background).sort(byDate)) {
    if (!back.has(x.watch)) back.set(x.watch, []);
    back.get(x.watch).push(x);
  }
  const merged = [...back.values()].map((xs) => {
    if (xs.length === 1) return xs[0];
    const titles = xs.map((x) => /「([^」]+)」/.exec(x.fact ?? '')?.[1]);
    const lead = /^[^「]*/.exec(xs[0].fact ?? '')[0].trim();
    const fact = titles.every(Boolean)
      ? `${lead} ${xs.length}건 · ${titles.map((t) => `「${clipAt(t, 40)}」`).join(' · ')}`
      : `${xs.length}건 · ${xs.map((x) => clipAt(x.fact, 50)).join(' · ')}`;
    return { ...xs[0], fact, id: `${xs[0].id} 외 ${xs.length - 1}` };
  });
  const rows = [...fore, ...merged];
  return { rows: rows.slice(0, max), more: Math.max(0, rows.length - max) };
}

// 최근 72시간 안에 처음 본 업종 비교 후보가 있을 때만 줄을 낸다(머리·읽는 법만 남으면 빼기)
function recentPeers(v, q, nowMs) {
  if (!v) return [];
  const lines = peerLines(v, { q, limit: 6, since: new Date(nowMs - 72 * 3600000).toISOString() });
  return lines.some((l) => l.startsWith('- ')) ? lines : [];
}

export async function radarToday(ctx, args) {
  return textResult(await radarTodayText(ctx, args));
}

export { mergeListingLines };

// 판결의 옛 id(12-18): 국제무역법원 목록에서 먼저 본 판결은 'cit:번호'로 알림·판정·처리 기록이 남고, CourtListener가 올린 뒤에는 같은 판결이
// 'op:…' 줄 하나로 합쳐진다(us_litigation_watch.merge_opinions). 12-17 12:46 현대제철 Slip Op. 26-150 즉시 알림이 A 줄(op:11441618)에 안 붙었다.
export function opinionAka(x) {
  const slip = String(x?.slipOp ?? '').trim();
  return slip && !String(x?.id ?? '').startsWith('cit:') ? [`cit:${slip}`] : undefined;
}

// 오늘의 레이더 자료(도구 글과 기자 전용 화면 board.mjs가 같이 쓴다). 글 모양은 radarTodayText, 카드 모양은 board.mjs.
export async function radarTodayData(ctx, args) {
  const nowMs = ctx.now.getTime();
  const monday = new Date(nowMs + KST_MS).getUTCDay() === 1;
  const hours = clampInt(args.hours, 1, 336, monday ? 72 : 24);
  const cut = nowMs - hours * 3600000;
  const cutDay = kstDate(cut);
  const q = String(args.company ?? '').trim();
  const limit = clampInt(args.limit, 1, 60, 15);
  const showC = args.include_minor === true || args.include_minor === 'true';
  const docs = await readFeeds(ctx, WATCHES.map((w) => w.feed), 8, { lite: true });   // 12-18: 큰 문서는 읽기용 축약본(screen.mjs LITE)
  const { rows: fb } = await storeOp(ctx, 'feedback.latest', {});
  const judged = new Map(fb.map((r) => [r.item_id, r.verdict]));
  const maint = maintenanceMemo(fb);
  const showJudged = args.include_judged === true || args.include_judged === 'true';
  // 이어 올린 항목(노동위 조정 결과 확인 등)은 원래 항목을 킬했으면 숨긴다
  const found = collect(docs, cut, cutDay, { now: nowMs, maint }).filter((x) => has(q, x.company, queryFact(x.fact), x.watch) && !parentKilled(judged, x));
  const hiddenBy = {};
  // 처리 장부(11-13, handled.mjs): 기자가 접음·보류(답변 대기·예약·후배 토스)·발제함으로 남긴 취재 패키지와 이어지는 항목은 판정한 항목처럼 숨긴다.
  // 장부를 못 읽으면 숨기지 않는다(숨김은 덤이고, 못 읽었다고 항목이 사라지면 안 된다).
  const ledger = await loadLedger(ctx, fb).catch(() => null);
  const handledOf = (x) => {
    if (!ledger) return null;
    const h = matchHandled(x, ledger);
    if (h?.entry && EXCLUDING.has(h.entry.state)) return h;
    if (h?.entry) x.prior = h.entry;            // 앞서 추천했고 판정이 없는 패키지(숨기지 않고 표시만)
    else if (h?.similar && EXCLUDING.has(h.similar.state)) x.similar = h.similar;   // 처리한 뒤 새로 잡힌 비슷한 항목(숨기지 않고 표시만)
    // 앞서 추천(판정 없음)한 패키지 뒤에 새로 잡힌 비슷한 항목 — 새 사실일 수 있어 후보에 그대로 두고 이어지는 건이라는 표시만(11-23 scoop_desk:
    // 금호석유화학 여수고무제2공장 '사용승인(준공)'이 11-09 앞서 추천 '여수고무 2공장 증축(9월 착공) — 용도 미상, 약한 단서'와 같은 부지인데 표시가 없었다)
    else if (h?.similar) x.priorSimilar = h.similar;
    return null;
  };
  const ledgerHidden = [];
  const all = found.filter((x) => {
    const v = viaAka(judged, x.id, x.aka);
    if (v && !showJudged) { hiddenBy[v] = (hiddenBy[v] ?? 0) + 1; return false; }
    const h = handledOf(x);
    if (h) {
      x.handled = h;
      if (!showJudged) { ledgerHidden.push(x); return false; }
    }
    // 옛 id(aka)로 보낸 알림도 이 항목의 알림이다(12-17 cit:26-150 → op:11441618)
    const sent = viaAka(ledger?.alerted, x.id, x.aka);
    if (sent !== undefined) x.alerted = sent;
    const skip = viaAka(ledger?.skipped, x.id, x.aka);
    if (skip !== undefined) x.alertSkip = skip;
    return true;
  });
  // Automatic press check (radar_press_check.py): unreported first, then unchecked/미확인, then already covered.
  const press = await readFeed(ctx, 'radar-check');
  const checked = new Map((press?.broken ? [] : press?.items ?? []).map((r) => [String(r.id), r]));
  // 11-22: 지금 규칙으로 대조 낱말이 없는 항목(자동 대조 대상에서 빠짐)의 옛 대조 결과는 쓰지 않는다 — 규칙이 바뀐 뒤에도 옛 '관련 보도 있음'이
  // 남아 단독 데스크에서 '이미 보도'로 걷혔다(Nikkei '현대차 투자', #1072). 단독 후보 심사 항목(x.verdict)은 자기 대조 결과를 쓴다.
  for (const x of found) if (!x.check && !x.verdict) checked.delete(String(x.id));
  const pressOf = (x) => x.verdict ?? checked.get(String(x.id))?.verdict;
  // 12-12: 즉시 알림 검토가 '이미 기사 있음'으로 뺀 항목은 자동 대조가 '미보도 후보'여도 '관련 보도 있음'처럼 뒤로 둔다 — 알림 검토가 자동 대조보다 나중에
  // 기사를 찾았다(12-12 운영: 한화솔루션 영업양수·DL케미칼 채무보증 단서가 A 맨 위 '미보도 후보'인데 줄 끝은 〔알림 검토 12-12: 이미 기사 있어 안 보냄〕).
  for (const x of found) if (x.alertSkip && pressOf(x) === '미보도 후보') x.alertSkipLater = true;
  const rank = (x) => (x.alertSkip ? Math.max(PRESS_RANK[pressOf(x)] ?? 1, PRESS_RANK['관련 보도 있음']) : PRESS_RANK[pressOf(x)] ?? 1);
  const byTier = (t) => all.filter((x) => x.tier === t)
    .sort((a, b) => rank(a) - rank(b) || String(b.date ?? '').localeCompare(String(a.date ?? '')));
  const byTierRows = { A: byTier('A'), B: byTier('B'), C: byTier('C') };
  const h = health(ctx, docs);
  const dh = await dispatchHealth(ctx);
  if (dh) h.unshift(`- ${dh}`);
  // GitHub 실행이 연달아 실패한 프로그램(11-08 보도 대조 7회 연속 실패가 36시간 뒤에야 보였다) — 감시 결과 나이보다 먼저 본다
  const gh = await runsHealth(ctx).catch((e) => [`GitHub 실행 상태: 읽기 실패(${String(e?.message ?? e).slice(0, 60)}) — 미확인`]);
  h.unshift(...gh.map((x) => `- ${x}`));
  // 기자 컴퓨터 Aside 수집(11-08): 컴퓨터가 꺼져 예약 수집이 빠져도 다른 감시 상태로는 안 보인다
  // 상태 읽기가 실패하면 줄을 숨기지 않고 미확인으로 적는다(줄이 없으면 '이상 없음'으로 읽히기 때문)
  const bh = await browserHealth(ctx).catch((e) => `기자 컴퓨터 수집: 상태 읽기 실패(${String(e?.message ?? e).slice(0, 60)}) — 미확인`);
  // 11-17('추천대로'): 맨 위로 — 단독 알림(scoop_desk alerts)은 수집 상태를 4줄까지만 옮기고, 아침 발제는 첫 줄을 요약한다.
  // 공장등록 일부 실패 같은 상시 줄 아래에 묻혀 11-17 09:00 수집이 빠진 것을 radar_health를 열어야만 알았다.
  if (bh) h.unshift(`- ${bh}`);
  // 단독 후보 즉시 알림(11-17): 예약 시각마다 남기는 기록 줄이 빈 곳 — 알림이 안 온 게 '보낼 것 없음'인지 '실행 실패'인지 가른다
  const ah = await alertHealth(ctx).catch((e) => `단독 후보 즉시 알림: 기록 읽기 실패(${String(e?.message ?? e).slice(0, 60)}) — 미확인`);
  if (ah) h.unshift(`- ${ah}`);
  // 아침 발제·오후 체크(11-18): 오늘 저장본이 없거나 '진행 중'에서 멈춘 예약 작업 — 11-18 08:57 아침 발제가 28초 만에 끝났는데 어디에도 안 보였다
  const th = await taskHealth(ctx).catch((e) => [`오후 체크 예약 작업: 저장본 읽기 실패(${String(e?.message ?? e).slice(0, 60)}) — 미확인`]);
  h.unshift(...th.map((x) => `- ${x}`));
  if (!press) h.push('- 보도 대조(자동): 결과 없음 — 미확인(평일 08:50·12:50·18:50·주말 21:00 실행 확인)');
  else if (press.broken) h.push('- 보도 대조(자동): 저장 형식 오류 — 미확인');
  else {
    const ageH = (nowMs - Date.parse(press.generatedAt)) / 3600000;
    if (Number.isFinite(ageH) && ageH > 36) h.push(`- 보도 대조(자동): ⚠ ${Math.round(ageH)}시간 전 결과 — 이후 항목은 대조 전`);
  }
  const span = nowMs - 14 * 86400000;
  // 배경도 처리 장부와 맞춘다(11-22 운영: 기자가 'LG화학 사실무근'으로 접은 대산 'HPM BR A Line 변성 SSBR' 공사 현장이 국민연금 배경으로 'LG화학 · 서산' 묶음을 만들었다).
  // 장부의 시간 조건(패키지 뒤에 새로 생긴 배경은 '비슷한 건'일 뿐)이 그대로라 처리 뒤 새로 멈춘 굴뚝 같은 배경은 남는다.
  const conv = convergence([...collect(docs, span, kstDate(span), { now: nowMs, maint }).filter((x) => !(judged.get(x.id) && !showJudged) && !(!showJudged && handledOf(x))),
    ...background(docs, nowMs).filter((x) => showJudged || !handledOf(x))]
    .filter((x) => has(q, x.company, queryFact(x.fact), x.watch)), { cut });
  // 묶음을 만든 새 신호(배경 아님)가 모두 이미 보도된 묶음은 뒤로(10-31 운영: 금호타이어 함평 묶음의 유일한 새 신호인
  // 부지 취득 완료 정정은 10-28 '함평 이전 부지 1160억원에 취득 완료' 기사로 '관련 보도 있음'인데 맨 위에 표시 없이 떴다)
  const coveredGroup = (g) => g.items.filter((x) => !x.background).every((x) => rank(x) === 2);
  conv.sort((a, b) => Number(coveredGroup(a)) - Number(coveredGroup(b)));
  // 굴뚝 측정 항목의 즉시 알림 대상(11-04 기자 결정: 굴뚝 실시간 신호만 있는 항목 9건을 모두 킬 — '뒷받침할 증거가 없음').
  // 화면에는 그대로 두고, 아래 둘 중 하나일 때만 〔즉시 알림 대상〕을 붙인다(즉시 알림 예약 작업이 이 표시만 본다).
  // 11-18: 굴뚝은 취재 단서(LEAD_FEEDS) — 즉시 알림 표시를 붙이지 않는다(겹친 신호는 화면의 '겹친 신호' 묶음에 그대로)
  for (const t of ['A', 'B']) for (const x of byTierRows[t]) { const why = !x.lead && stackAlert(x, conv, docs['kr-stacks'], nowMs, judged, maint); if (why) x.alert = why; }
  // 문서 알림(11-15): 무역구제·공시 문서 갈래는 B여도 출입처 이름이 있고 미보도면 알림 대상
  for (const x of byTierRows.B) { const why = !x.alert && !x.alertSkip && docAlert(x, pressOf(x)); if (why) x.alert = why; }   // 알림이 이미 검토해 뺀 것은 다시 표시하지 않는다
  // 실적 업종 비교(11-04, earnings_compare 공개 결과): 최근 72시간 안에 처음 본 데이터 기사 후보만 radar_today에 올린다.
  let peerV = null;
  try { peerV = await fetchJson(ctx, 'digests/earnings_compare_latest.json'); } catch { peerV = null; }
  // 출입처 일정 달력(12-04, beat_calendar.py 공개 결과 + 노동위 회의): 앞으로 14일 — calendar.mjs
  let calV = null;
  try { calV = await fetchJson(ctx, CAL_PATH); } catch { calV = null; }
  // 신용등급 변동(12-04, bond_ratings.py 공개 결과): 최근 14일 접수 회사채 신고서 중 등급·전망이 바뀐 것 — ratings.mjs
  let rateV = null;
  try { rateV = await fetchJson(ctx, RATING_PATH); } catch { rateV = null; }
  // Competitor exclusives the radar had first (reverse_prior_capture.py). Shown here too, so the reporter can prepare Y/P/N
  // judgments even when the chat's connector list is stale and scoop_reverse is not offered.
  const rev = await readFeed(ctx, 'reverse-check');
  // 기자 기사 자동 대조(my_articles_check.py): 레이더 항목 id → 그 뒤 기자가 쓴 아이뉴스24 기사(같은 회사·사건 낱말). 판정이 아니라 표시만.
  const mine = await readFeed(ctx, 'my-articles');
  const wrote = new Map(Object.entries(mine && !mine.broken ? mine.itemHits ?? {} : {}));
  // 기자가 쓴 같은 공장 설비 공사 기사를 굴뚝 줄에 붙인다(11-23: 「KG스틸, 380억 들인 당진 PLTCM 합리화 준공」(11-20) 뒤에도 당진공장 굴뚝
  // '가동중지' 줄이 B '미보도 후보'로 떴다 — 자동 대조는 사건 낱말이 안 겹쳐 '같은 회사 항목만'). 등급은 그대로, 판단은 기자
  stackOwnArticleNotes(byTierRows, mine, nowMs);
  let firsts = [];
  if (rev && !rev.broken) {
    const from = Date.parse(rev.generatedAt) - 14 * 86400000;
    firsts = (rev.articles ?? []).filter((a) => a.verdict === '먼저 잡은 후보' && Date.parse(a.published) >= from && a.best
      && (!q || has(q, a.title, (a.companies ?? []).join(' '), a.best.text)))
      .sort((a, b) => String(b.published).localeCompare(String(a.published)));
  }
  return { now: ctx.now, hours, monday, defaultHours: !args.hours, q, limit, showC, judged, hiddenBy, press, checked, pressOf, rank,
    tiers: byTierRows, health: h, conv, coveredGroup, rev, firsts, wrote, ledger, ledgerHidden, docs,
    peers: recentPeers(peerV, q, nowMs), calendar: calendarRows(calV, docs['kr-labor'], nowMs, q, docs['union-notices'], docs['us-state-env'],
      safeAhead(docs, nowMs)), ratings: ratingRecent(rateV, nowMs, q) };
}

// 12-08: radar_today '앞으로 14일' 칸의 해외 무역구제 시한(출입 업종 품목만). 계산이 실패해도 화면은 그대로 낸다
function safeAhead(docs, nowMs) {
  try { return foreignAhead(docs, nowMs, { days: 14 }).filter((a) => a.beat); } catch { return []; }
}

// 처리 장부 표시(줄 끝): 숨기지 않고 보여 줄 때의 처리 상태, 처리한 뒤 새로 잡힌 비슷한 항목, 앞서 추천한 패키지, 즉시 알림으로 이미 보낸 것
// 경쟁 속도(11-21): 최근 30일 경쟁지가 미국 관보 판정(상무부 반덤핑·상계관세 고시)을 근거로 쓴 단독이 레이더가 잡은 뒤 몇 시간 만에 나왔는지.
// 11-21 냉연강판 상계관세 예비 — 레이더 11-20 23:00·알림 23:43 → 토요경제 [단독] 11-21 07:35. 관보 사전 공개 문서는 다음 날 아침 전에 기사가 된다.
// 역추적 '먼저 잡은 후보' 가운데 레이더 항목이 관보 판정(fr:… 또는 단서 글의 Antidumping·Countervailing)인 것만 센다.
// 12-18: 특허 공개도 — 역추적에 국내 특허(KIPRIS)를 넣자 경쟁지 특허 [단독]이 레이더가 공개를 본 뒤 0.8~50시간에 나왔다
// (가상 엔진음 31.9·로봇 타스크 49.7·이동형 충전 0.8시간). 화제성 특허 줄에 같은 꼴로 붙인다
// 해외 특허 공개 화제성 줄을 확인할 변화(B)로 두는 최대 수(12-18) — 나머지는 참고(C)
export const EPO_BUZZ_B = 5;
// 회사마다 보통(화제성·처음 보는 분야 아님) 해외 특허 공개가 이보다 많으면 참고(C) 한 줄로 묶는다(12-18)
export const EPO_C_GROUP = 3;
// 같은 날 같은 회사 전파인증 B를 한 줄로 묶는 문턱(12-18 — 하루 몇 건인지 아직 모름, 운영 보고 조정)
export const RADIO_GROUP = 3;

const PACE_KINDS = {
  fr: { test: (a) => /^fr:/.test(String(a.best.id)) || /Antidumping|Countervailing|Anti-Dumping/i.test(String(a.best.text ?? '')), what: '미국 관보 판정으로 쓴 단독' },
  patent: { test: (a) => /^(?:kipris|epo)-patents$/.test(String(a.best.source ?? '')), what: '특허 공개(국내·해외)로 쓴 단독' },
};
export const isPatentItem = (x) => x?.kind === '특허'
  || (/화제성/.test(String(x?.kind ?? '')) && x?.watch === WATCHES.find((w) => w.feed === 'epo-patents')?.label);

export function rivalPaceLine(rev, nowMs = Date.now(), kind = 'fr') {
  const from = nowMs - 30 * 86400000;
  const pk = PACE_KINDS[kind] ?? PACE_KINDS.fr;
  const rows = (rev?.articles ?? []).filter((a) => a.verdict === '먼저 잡은 후보' && a.best && Date.parse(a.published) >= from && pk.test(a));
  if (rows.length < 2) return '';
  const lead = rows.map((a) => Number(a.best.leadHours)).filter(Number.isFinite).sort((p, q) => p - q);
  const med = lead.length % 2 ? lead[(lead.length - 1) / 2] : (lead[lead.length / 2 - 1] + lead[lead.length / 2]) / 2;
  const by = {};
  for (const a of rows) by[a.source ?? '?'] = (by[a.source ?? '?'] ?? 0) + 1;
  return `〔경쟁 속도〕 최근 30일 경쟁지가 ${pk.what} ${rows.length}건 — 레이더가 잡은 뒤 빠르면 ${leadSpan(Math.round(lead[0] * 10) / 10)}, 중간 ${leadSpan(Math.round(med))}(`
    + `${Object.entries(by).sort((p, q) => q[1] - p[1]).map(([k, n]) => `${k} ${n}`).join('·')})`;
}

export const ledgerMark = (x) => `${x.handled ? ` 〔이미 처리: ${entryLabel(x.handled.entry)} — 단독 추천에서 뺀다〕` : ''}`
  + `${x.similar ? ` 〔비슷한 건 처리 이력: ${entryLabel(x.similar)} — 새 사실인지 확인〕` : ''}`
  + `${x.prior ? ` 〔앞서 추천: ${x.prior.subject || x.prior.key}(패키지 ${x.prior.key})〕` : ''}`
  + `${x.priorSimilar ? ` 〔앞서 추천한 비슷한 건: ${x.priorSimilar.subject || x.priorSimilar.key}(패키지 ${x.priorSimilar.key}${x.priorSimilar.at ? `, ${kstMD(x.priorSimilar.at)}` : ''}) — 그 뒤 새로 잡힘, 이어지는 새 사실인지 확인〕` : ''}${x.alerted ? ` 〔즉시 알림 보냄 ${x.alerted}〕` : ''}${x.alertSkip ? ` 〔알림 검토 ${x.alertSkip}: 이미 기사 있어 안 보냄${x.alertSkipLater ? ' — 자동 대조 \'미보도 후보\'보다 나중에 기사 확인, 미보도로 보지 않음' : ''}〕` : ''}`;

// '…로/으로' — 끝 글자에 받침이 있으면(ㄹ 받침은 빼고) '으로'(12-01 화면: 'company=고려아연로')
export const roJosa = (word) => {
  const c = String(word ?? '').trim().slice(-1).charCodeAt(0);
  if (!(c >= 0xac00 && c <= 0xd7a3)) return '로';
  const jong = (c - 0xac00) % 28;
  return jong === 0 || jong === 8 ? '로' : '으로';
};

export async function radarTodayText(ctx, args) {
  const d = await radarTodayData(ctx, args);
  const { hours, monday, limit, showC, judged, hiddenBy, press, checked, pressOf, conv, coveredGroup, rev, firsts } = d;
  const h = d.health;
  const out = [`오늘의 레이더 · ${kstStamp(d.now.toISOString())} KST 기준 최근 ${hours}시간${monday && d.defaultHours ? '(월요일: 주말 포함)' : ''} · 기자 전용 감시 ${WATCHES.length}개`];
  out.push(h.length ? `\n[먼저 볼 것: 수집 상태]\n${h.join('\n')}` : `\n[수집 상태] ${WATCHES.length}개 감시 모두 최근 정상`);
  // 12-04 기자 결정('전부 다 바로 시작해'): 출입처 일정 달력 — 수집 상태 바로 아래
  out.push(...calendarLines(d.calendar));
  out.push(...ratingTodayLines(d.ratings));
  if (conv.length) {
    out.push(`\n[겹친 신호 · 최근 14일 같은 출입처·같은 시군을 감시 여러 곳이 가리킴] ${conv.length}곳 — 하나씩은 공개 자료, 함께 보면 투자·가동 변화 단서(배경: 국민연금 공사 현장·120일 안 건축허가·지금 멈춘 굴뚝)`);
    for (const g of conv.slice(0, 5)) {
      out.push(`- ${g.fresh ? '[새 항목 포함] ' : ''}${g.company} · ${g.place}${g.plant ? ` · ${g.plant}` : ''} — 감시 ${g.watches.length}곳(${g.watches.join(', ')})${coveredGroup(g) ? ' · 새 신호는 모두 관련 보도 있음(같은 사건인지 열어 볼 것)' : ''}`);
      const { rows: all, more } = convergenceRows(g);
      // 12-01: 새 항목이 없는 묶음(지난 신호)은 대표 한 줄만 — 매일 아침 같은 배경 줄이 맨 위 30줄을 차지했다. company로 좁히면 전부 보인다
      const brief = !g.fresh && !args?.company;
      const rows = brief ? all.filter((x) => !x.background).slice(0, 1) : all;
      const folded = all.length - rows.length + (brief ? more : 0);
      for (const x of rows) out.push(`   ${x.background ? '(배경) ' : `${x.tier} · ${pressOf(x) ? `[${pressOf(x)}] ` : ''}`}${x.date ? `${String(x.date).length > 10 ? kstStamp(x.date) : x.date} · ` : ''}${x.watch}: ${clipAt(x.fact, 110, x.company)} · id ${x.id}${x.idMore ? ` 외 ${x.idMore}` : ''}`);
      if (brief && folded) out.push(`   … 새 항목 없는 지난 신호 — ${folded}줄 접음(company=${g.company}${roJosa(g.company)} 펼치기)`);
      else if (more) out.push(`   … 같은 묶음 ${more}줄 더`);
    }
    if (conv.length > 5) out.push(`… 남은 ${conv.length - 5}곳(company로 좁히기)`);
    out.push('   읽는 법: 같은 시군 이름이 문장에 있으면 묶는다(같은 공장·같은 사업이라는 확인이 아님). 같은 시군이라도 서로 다른 공장 이름(울산1공장·울산2공장)이 적힌 항목은 공장별로 나눠 묶고, 공장 이름이 없는 항목(주소만 있는 국민연금·공장등록)은 양쪽에 붙인다. 각 원문을 열어 같은 부지·사업인지 본다.');
  }
  if ((d.peers ?? []).length) out.push(...d.peers);
  const tiers = [['A', '단독 후보·직접 변화 — 원문·보도 대조부터'], ['B', '확인할 공식 변화'], ['C', '참고(접힘)']];
  // 글자 예산(11-23): 월요일 72시간 화면이 응답 상한(2만 자)을 넘어 B 중간에서 '…(응답 예산 2만 자 초과로 잘림)'으로 끊겼다 — 뒤 B·C·역추적이 통째로 안 보였다.
  // 상한에서 뒤 구역(역추적·숨김·규칙) 몫을 남기고, 넘치는 항목부터는 한 줄(날짜·감시·회사·글 앞부분·id)로 줄여 모두 보이게 한다
  const ITEM_BUDGET = MAX_TEXT - 3500;
  const COMPACT = 170;   // 한 줄 꼴의 대략 길이 — 남은 항목이 모두 한 줄로라도 들어갈 자리를 남기며 온전한 꼴을 싣는다
  // 자리를 남기는 몫은 A·B끼리만 센다 — C를 함께 세면(include_minor, limit 60) A·B까지 모두 한 줄이 됐다(11-23 02:07 화면). C는 남은 자리에 한 줄로, 넘치면 수만
  const shown = (t) => Math.min(d.tiers[t].length, limit);
  let left = shown('A') + shown('B');
  let used = out.reduce((a, l) => a + l.length + 1, 0);
  let squeezed = 0;
  let cut = 0;
  const add = (...lines) => { for (const l of lines) { out.push(l); used += l.length + 1; } };
  // 12-12: 경쟁 속도 줄이 관보 항목마다 같은 글로 네 번 붙었다 — 첫 항목에만 온전히, 그 뒤는 짧게
  const pace = rivalPaceLine(rev, d.now.getTime());
  let paceShown = false;
  const patentPace = rivalPaceLine(rev, d.now.getTime(), 'patent');
  let patentPaceShown = false;
  for (const [t, title] of tiers) {
    const rows = d.tiers[t];
    if (t === 'C' && !showC) {
      if (rows.length) out.push(`\n[C · ${title}] ${rows.length}건 — 소비자 소송·사이트 공통 문구·기보도 후보 등 (include_minor=true)`);
      continue;
    }
    if (t === 'C') left = shown('C');
    add(`\n[${t} · ${title}] ${rows.length}건`);
    if (press && !press.broken && rows.length) {
      // 12-13: 단독 후보 심사 줄은 자동 대조(radar-check) 대상이 아니고 심사 자체의 보도 대조 결과를 갖는다 — 그 결과도 센다
      // (12-13 00:23 화면: A 머리 '미보도 후보 0'인데 아래 단독 후보 심사 3줄이 모두 「보도 대조 '미보도 후보'」)
      // 12-24: 내용이 바뀌어 대조 낱말이 달라진 줄(HD현대일렉트릭 소송 — 분할·유상증자 → 소송)은 앞 판정으로 세지 않고 '대조 전'으로 센다
      const movedRow = (x) => x.watch !== WATCHES[0].label && pressTermsMoved(checked.get(String(x.id)), x.check);
      const n = (v) => rows.filter((x) => !movedRow(x) && (checked.get(String(x.id))?.verdict ?? (x.watch === WATCHES[0].label ? x.verdict : undefined)) === v).length;
      // 12-24 12:49 화면: 12:20에 잡힌 롯데케미칼 여수1공장 굴뚝 B(대조 낱말 있음)가 08:50 대조 뒤라 '대조 안 함 1'로 셌다 — 12:50 대조가 볼
      // 항목이다. 마지막 대조 뒤 잡힌 항목은 '대조 전'으로 따로 센다(대조 낱말이 없거나 그 앞에 잡혔는데 빠진 것만 '대조 안 함')
      const unchecked = rows.filter((x) => x.watch !== WATCHES[0].label && !checked.has(String(x.id)));
      const late = unchecked.filter((x) => notYetChecked(x, press.generatedAt)).length, changed = rows.filter(movedRow).length;
      const early = late + changed;
      const none = unchecked.length - late;
      add(`(보도 대조 자동 ${kstStamp(press.generatedAt)}: 미보도 후보 ${n('미보도 후보')} · 관련 보도 있음 ${n('관련 보도 있음') + n('같은 수치 선행')} · 미확인 ${n('미확인')}${early ? ` · 대조 전 ${early}(그 뒤 ${late && changed ? '잡히거나 내용이 바뀜' : changed ? '내용이 바뀜' : '잡힘'} — 다음 자동 대조에)` : ''} · 대조 안 함 ${none} — 미보도 후보부터)`);
    }
    for (const x of rows.slice(0, limit)) {
      const when = x.date ? `${String(x.date).length > 10 ? kstStamp(x.date) : x.date} · ` : '';
      const block = [`- ${when}${x.watch}${x.company ? ` · ${x.company}` : ''}`, `   ${x.fact}`];
      // 기사 준비(무역구제 등): 다음 절차·회사에 물을 것
      if (x.point) block.push(`   〔기사 포인트〕 ${x.point}`);
      if (/^fr:/.test(String(x.id)) && (x.tier === 'A' || x.tier === 'B') && pace) block.push(`   ${paceShown ? '〔경쟁 속도〕 위 관보 항목과 같음' : pace}`);
      if (isPatentItem(x) && (x.tier === 'A' || x.tier === 'B') && patentPace) block.push(`   ${patentPaceShown ? '〔경쟁 속도〕 위 특허 항목과 같음' : patentPace}`);
      if (x.next) block.push(`   〔기사 준비〕 다음 절차: ${x.next}`);
      if (x.ask) block.push(`   물을 것: ${x.ask}`);
      block.push(...pressLines(checked.get(String(x.id)), kstStamp(press?.generatedAt), press?.generatedAt, x.fact, x.date, x.check));
      if (press && !press.broken && !checked.has(String(x.id)) && notYetChecked(x, press.generatedAt)) {
        block.push(`   보도 대조: 아직 안 함 — 마지막 자동 대조(${kstStamp(press.generatedAt)}) 뒤 잡힘 · 다음 대조(평일 08:50·12:50·18:50·주말 21:00)에 봄, 급하면 news_check`);
      }
      const w = d.wrote?.get(String(x.id));
      block.push(`   ${x.url ? `원문: ${x.url} · ` : ''}자세히: ${x.tool} · id ${x.id}${viaAka(judged, x.id, x.aka) ? ` 〔판정: ${viaAka(judged, x.id, x.aka)}〕` : ''}${ledgerMark(x)}${w ? ` 〔기자 기사(자동 대조) ${String(w.published).slice(5, 10)} 「${String(w.title).slice(0, 40)}」〕` : ''}${x.alert ? ` 〔즉시 알림 대상: ${x.alert}〕` : ''}${x.leadFrom ? ' 〔취재 단서 — 감시 등급 A였지만 단독 후보에서 내림(11-18)〕' : ''}`);
      const size = block.reduce((a, l) => a + l.length + 1, 0);
      left -= 1;
      // 한 번 줄이기 시작하면 그 뒤(아래 등급 포함)는 모두 한 줄 — 긴 항목만 한 줄이 되고 짧은 다음 항목이 다시 온전한 꼴로 섞이지 않게(11-23 02:29 단독 데스크)
      if (!squeezed && !cut && used + size + left * COMPACT <= ITEM_BUDGET) {
        add(...block);
        if (pace && block.includes(`   ${pace}`)) paceShown = true;
        if (patentPace && block.includes(`   ${patentPace}`)) patentPaceShown = true;
        continue;
      }
      const v = checked.get(String(x.id))?.verdict;
      const line = `- ${when}${x.watch}${x.company ? ` · ${x.company}` : ''} · ${clipAt(x.fact, 70, x.company)}${v ? ` · 〔${v}〕` : ''} · id ${x.id}`;
      // 한 줄로도 넘치면(뒤 구역 몫 3,000자는 남긴다) 거기서 멈추고 남은 수만 적는다
      if (used + line.length + 1 > MAX_TEXT - 3000) { cut += 1; continue; }
      add(line);
      squeezed += 1;
    }
    if (cut) { add(`… 글자 예산으로 ${cut}건 더 못 실음(company·hours·limit로 좁혀 다시 보기)`); cut = 0; }
    if (rows.length > limit) add(`… 남은 ${rows.length - limit}건(limit 또는 company로 좁히기)`);
    if (!rows.length) add('없음');
  }
  if (squeezed) out.push(`\n(글자 예산 때문에 ${squeezed}건은 한 줄로 줄임 — 줄 끝 id로 각 감시 도구를 열거나 company·hours로 좁혀 다시 보면 전체 글)`);
  if (firsts.length) {
    const alertedFirst = firsts.filter((a) => alertBeforeArticle(d.ledger?.alerted, a.best.id, a.published, a.best.aka)).length;
    out.push(`\n[경쟁지 단독 역추적 · 자동 후보, 사람 판정(Y/P/N) 전] 최근 14일 레이더가 먼저 잡은 후보 ${firsts.length}건${alertedFirst ? `(그중 즉시 알림을 보낸 항목 ${alertedFirst}건)` : ''} · 확인 ${kstStamp(rev.generatedAt)}`);
    for (const a of firsts.slice(0, 5)) {
      out.push(`- 기사 ${kstStamp(a.published)} · ${a.source ?? '?'} 「${String(a.title ?? '').slice(0, 70)}」 · 기사 id ${a.articleId}`);
      out.push(`   레이더: ${kstStamp(a.best.seen)} ${a.best.label} — ${reverseClip(reverseLeadText(a.best.text), 90)} (${leadSpan(a.best.leadHours)} 앞${(a.best.why ?? []).length ? `, 겹친 낱말 ${a.best.why.join('·')}` : ''})${reverseNumbersNote(a.best)} · id ${a.best.id}${alertBeforeArticle(d.ledger?.alerted, a.best.id, a.published, a.best.aka)}`);
    }
    if (firsts.length > 5) out.push(`… 남은 ${firsts.length - 5}건`);
    out.push('판정은 기자가 한다: 기사 원문(매체 사이트)·최초 게재 시각과 레이더 원천 원문을 열어 같은 사실인지 본다. 자세히: scoop_reverse.');
  }
  if ((d.ledgerHidden ?? []).length) {
    const by = new Map();
    for (const x of d.ledgerHidden) { const k = x.handled.entry.key; by.set(k, [...(by.get(k) ?? []), x]); }
    out.push(`\n(처리 장부로 숨김 ${d.ledgerHidden.length}건 — 기자가 이미 처리한 취재 패키지와 이어진 항목 · include_judged=true로 보기)`);
    for (const [, xs] of [...by].slice(0, 8)) out.push(`   ${entryLabel(xs[0].handled.entry)} ← ${xs.length}건(${xs[0].watch}, ${xs[0].handled.how})`);
    if (by.size > 8) out.push(`   … 그 밖 패키지 ${by.size - 8}개`);
  }
  const hiddenN = Object.values(hiddenBy).reduce((a, b) => a + b, 0);
  if (hiddenN) out.push(`\n(판정한 ${hiddenN}건 숨김: ${Object.entries(hiddenBy).map(([v, n]) => `${v} ${n}`).join(' · ')} — include_judged=true로 보기)`);
  out.push('정리: 다 본 항목은 candidate_feedback(verdict=봤음, item_ids=[…])로 표시하면 다음부터 안 뜬다.');
  out.push('\n규칙: 모두 자동 수집 단계다. A도 단독 확정이 아니다 — 원문 확인 → news_check(낱말 바꿔 2~3번) → 회사 확인 → candidate_check. 첫 실행에 잡힌 기존 항목은 자기 날짜가 최근일 때만 새 항목으로 센다.');
  out.push("보도 대조(자동)는 네이버 뉴스 API·빙에서(구글 뉴스는 12-18부터 끔 — robots.txt) 항목 날짜 3일 전부터 찾은 결과다. '미보도 후보'도 단독 판정이 아니고, '관련 보도 있음'은 같은 사건인지 열어 봐야 한다. 채널 실패는 미확인.");
  return out.join('\n');
}
