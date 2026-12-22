// Morning collectors on time: GitHub's own cron is often hours late (2026-10-27: 06:30 → 09:41, 07:00 → 09:57),
// so a Cloudflare cron (every 10 minutes, all day) asks GitHub to run each
// watch at its slot through workflow_dispatch. GitHub's cron stays as a fallback. Results go to a private log blob.
import { storeOp } from './store.mjs';
import { outageCandidates, outageDoc, pollDue, pollRuns, rerunCandidates } from './gh_runs.mjs';
import { readFeed } from './screen.mjs';

const REPO = 'shhong9173-art/seoul-reporting-radar';
const KST_MS = 9 * 3600000;
const LOG_BLOB = 'dispatch_log';
const LOG_KEEP = 200;

// KST weekday (Mon–Fri) slots, matching each workflow's GitHub cron. `days: [1]` limits a slot to those KST days (0=일 … 6=토).
// `daily: true` slots also run on Sat·Sun. `tz: 'ET'` slots read `at` and the weekday in US Eastern time (12-19 — 서머타임을 따라간다):
// 주말에 GitHub 예약만 믿던 매일 감시가 늦거나 빠졌다(10-31 토: OSHA 06:40 예약이 돌지 않음, EPA·연비는 3시간 반 늦게).
export const SLOTS = [
  // 영국 Companies House: 영국 업무일이 끝난 뒤.
  { at: '06:00', workflow: 'overseas-registry.yml' },
  { at: '06:10', workflow: 'kr-fuel.yml', daily: true },
  // 11-14: 같은 워크플로가 자동차리콜센터 '무상점검·수리' 게시판도 읽는다 — 공지는 업무시간에 올라온다. 낮 칸은 게시판만 읽고
  // 연비 목록은 다시 받지 않는다(18시간 안에 정상으로 받았으면 건너뜀). 즉시 알림(:43) 전에 끝나게 :30.
  { at: '11:30', workflow: 'kr-fuel.yml' }, { at: '14:30', workflow: 'kr-fuel.yml' }, { at: '16:30', workflow: 'kr-fuel.yml' },
  // EPA·vPIC: GitHub 예약('20 21 * * *')이 10-29 아침에 돌지 않았다.
  { at: '06:20', workflow: 'us-epa.yml', daily: true },
  { at: '06:30', workflow: 'page-watch.yml' },
  // 12-10: 출입처 해외 법인 공식 경영진 페이지(인사) — 미국 오후 뒤 아침(매일 — 주말 아침에 금요일 미국 변경), 호주 업무일 뒤·유럽 오후(평일 16:40).
  // 보도 대조(08:50·18:50)와 아침 발제 전에 끝나게 — 18:50·06:50은 보도 대조·아침 발제와 같은 칸이라 피함
  { at: '06:20', workflow: 'leadership-watch.yml', daily: true }, { at: '16:40', workflow: 'leadership-watch.yml' },
  // 미국 OSHA: 노동부 API는 매일 적재. 호출 간 12초라 2~3분.
  { at: '06:40', workflow: 'us-osha.yml', daily: true },
  // 미국 주 환경청 허가·공고: 조지아 주간 공고 PDF는 주 초에, ADEM·LDEQ 목록은 수시로 바뀐다. 하루 한 번.
  // 12-01: '07:05'로 적혀 있어 한 번도 요청되지 않았다(dueAt은 분을 10분 단위로 내린다 — 칸은 07:00). GitHub 예약(07:05)만 돌았고 12-01엔 19:41에야 돌았다.
  { at: '07:00', workflow: 'us-state-env.yml', daily: true },
  // 노동위원회 회의: 첫 화면은 오늘 회의만 — 평일 아침 한 번(회의는 09:30 무렵부터). 보도 대조 08:50·아침 발제 08:57 전에 끝나게.
  { at: '08:20', workflow: 'kr-labor.yml' },
  // 인도 거래소(NSE) 공시: 인도 업무시간(한국 12:30~21:30)에 몰린다. RSS가 최신 약 1,400건(11-03: 17시간 폭)뿐이라 세 시간마다.
  { at: '13:10', workflow: 'india-filings.yml' }, { at: '16:10', workflow: 'india-filings.yml' },
  { at: '19:10', workflow: 'india-filings.yml' }, { at: '22:10', workflow: 'india-filings.yml' },
  // 11-04: NSE RSS는 인도 자정(03:30 KST)에 하루치를 새로 시작한다 — 22:10(인도 18:40) 뒤 저녁 공시를 놓치지 않게 화~토 03:10(인도 월~금 23:40)
  { at: '03:10', workflow: 'india-filings.yml', days: [2, 3, 4, 5, 6] },
  // 타사 공시 속 출입처(DART 시장 전체 목록, 최근 2일): 공시가 몰리는 낮 시간 세 시간마다 + 장 마감 뒤.
  { at: '10:50', workflow: 'dart-counterparty.yml' }, { at: '13:50', workflow: 'dart-counterparty.yml' },
  { at: '16:50', workflow: 'dart-counterparty.yml' }, { at: '19:50', workflow: 'dart-counterparty.yml' },
  // 노조 성명·보도자료(금속노조·화섬식품노조 게시판): 주말에도 올린다 — 매일 세 시간마다(즉시 알림 :43 전에 끝나게 :30).
  { at: '09:30', workflow: 'union-notices.yml', daily: true }, { at: '12:30', workflow: 'union-notices.yml', daily: true },
  { at: '15:30', workflow: 'union-notices.yml', daily: true }, { at: '18:30', workflow: 'union-notices.yml', daily: true },
  { at: '21:30', workflow: 'union-notices.yml', daily: true },
  // 지방의회 회의록(국회도서관 API, 키 CLIK_API_KEY): 회의록은 몇 주 늦게 올라온다 — 하루 한 번.
  { at: '09:10', workflow: 'council-minutes.yml', daily: true },
  // 국회 회의록(열린국회정보, 키 ASSEMBLY_API_KEY): 회의 며칠 뒤 PDF가 올라온다 — 하루 한 번(PDF 30개까지).
  { at: '09:50', workflow: 'assembly-minutes.yml', daily: true },
  // 기자 기사 자동 대조(아이뉴스24 사이트맵·작성자 메타): 점심·저녁 기사 출고 뒤.
  // 11-04: 실적 업종 비교 — 공시 마감 주간에 하루 두 번(GitHub 예약 18:40은 새벽까지 밀려 대비용)
  { at: '17:40', workflow: 'earnings-compare.yml' }, { at: '21:40', workflow: 'earnings-compare.yml' },
  // 12-04: 출입처 일정 달력(고정 일정 + DART IR·실적 발표 예고·주총 일정) — 아침 레이더 전과 오후 공시 뒤
  { at: '07:20', workflow: 'beat-calendar.yml', daily: true }, { at: '16:50', workflow: 'beat-calendar.yml', daily: true },
  { at: '13:00', workflow: 'my-articles.yml', daily: true },
  { at: '19:40', workflow: 'my-articles.yml', daily: true },
  // 지자체 고시·공고(새올): 아침·오후 한 번씩.
  { at: '06:30', workflow: 'kr-local.yml' },
  // 공식 원자료 직접 수집(pre_scoop.json: 대법원·NTIS·IRIS 등). GitHub 예약 '7,37 * * * *'은 10-28에 4번만 돌았다.
  // 07:10 단독 후보 심사·08:50 보도 대조·08:57 아침 발제 전에 한 번씩 새로 받는다.
  { at: '06:40', workflow: 'scoop-radar.yml' },
  // 해외 발주처 낙찰(TED는 평일 17시께 KST에 그날 공고를 낸다): 아침에 밤사이 FTS·세계은행, 저녁에 그날 TED.
  // 아침 DART 요약(reporter-morning)·지분공시(governance-watch)·해외 계약 단서(official-overseas-contracts): GitHub 예약이 11-02에 각각
  // 06:50→10:03, 07:40→10:48, 08:10→11:28. 늦게 온 예약 사본은 워크플로가 건너뛴다(6시간 안 정시 실행 성공 시).
  { at: '06:50', workflow: 'reporter-morning.yml' },
  { at: '06:50', workflow: 'overseas-awards.yml' },
  { at: '07:00', workflow: 'partner-filings.yml' },
  { at: '07:10', workflow: 'scoop-screen.yml' },
  // 주 1회(월) 감시: GitHub 예약만 믿으면 늦거나 한 주를 통째로 거를 수 있다(10-31 토 OSHA 예약 누락). 상표는 KIPRIS 무료 한도를 쓰므로
  // 수집기가 6시간 안 직전 결과가 있으면 건너뛴다(GitHub 예약과 겹쳐도 한 번만 호출).
  { at: '07:10', workflow: 'trademark-watch.yml', days: [1] },
  // 화~금 같은 칸: 월요일에 실패·대기한 회사만 다시 묻는다(모두 정상이면 KIPRIS를 부르지 않고 끝남 — 11-02 영풍 이름 불일치 실패가 한 주 남았다).
  { at: '07:10', workflow: 'trademark-watch.yml', days: [2, 3, 4, 5] },
  // 11-10: 출입처 유럽(EP)·국제(WO) 특허 공개(EPO OPS) — EP는 수요일·WO는 목요일 공개라 토요일 아침 한 번.
  // 토 14:40·일 06:40은 재시도 칸: EPO 서버 과부하(검색 red·black·robot 판정)로 멈춘 회사만 다시 묻고, 직전이 정상이면 EPO를 부르지 않는다.
  { at: '06:40', workflow: 'epo-ops-watch.yml', days: [6] }, { at: '14:40', workflow: 'epo-ops-watch.yml', days: [6] },
  { at: '06:40', workflow: 'epo-ops-watch.yml', days: [0] },
  // 평일 10:50은 EPO를 부르지 않고 저장된 EP·WO 공개를 그날 특허 감시(KIPRIS, 08:30)의 국내 공개와 다시 잇기만 한다(11-10).
  { at: '10:50', workflow: 'epo-ops-watch.yml', days: [1, 2, 3, 4, 5] },
  // 협력사 회생·파산(대법원 공고): 아침에 전날 공고, 저녁에 그날 공고.
  { at: '07:20', workflow: 'kr-insolvency.yml' },
  // 경쟁지 [단독] 역추적: GitHub 예약(19:20 KST)이 11-03엔 05:25에야 돌았다(10시간 늦음). 아침 레이더 전에 한 번 더.
  { at: '07:20', workflow: 'reverse-check.yml', daily: true },
  { at: '07:30', workflow: 'kr-stats.yml' },
  { at: '07:40', workflow: 'trade-remedy.yml' },
  // 11-14: 무역구제 저녁·토요일 칸. 인도 DGTR은 인도 업무시간(한국 13:00~21:30)에 올린다 — 아침 한 번뿐이라 금요일(11-06) 흄드실리카 일몰재심
  // 'Final Findings'를 월요일(11-09)에야 봤고 다른 매체가 11-11에 썼다. 평일 21:30(인도 18:00)과 토 09:30(금요일 저녁 인도·영국·미국 게시분).
  // 11-15: 평일 저녁 칸을 21:30 → 23:00으로. 미국 관보 사전 공개본이 08:45 미 동부(한국 22:45, 여름 21:45)에 올라온다 — 토요경제가 11-13(금) 밤 공개된
  // 유정용 강관 정정 고시를 11-14에 썼다. 23:00은 인도 업무 종료(18:00 IST=21:30 KST) 뒤라 DGTR 게시분도 그대로 잡는다. 실행 수는 늘리지 않는다.
  // (칸은 10분 단위로만 맞춘다 — dueAt이 분을 10분으로 내린다. 처음에 23:05로 넣었다가 한 번도 안 돌 뻔했다. 사전 공개본 목록은 08:45 정각에 갱신된다.)
  // 12-19: 미 동부 09:00(평일, 미 동부 요일)로 — 한국 시각으로 겨울 23:00(지금과 같음)·여름 22:00. 한국 시각 23:00 고정은 미국 서머타임
  // (3월 둘째 일요일~11월 첫 일요일) 동안 사전 공개(한국 21:45)보다 75분 늦었다. 경쟁지가 관보 사전 공개본을 0.6~8.6시간 뒤에 단독으로 쓴다
  // (12-16 23:34 송유관 반덤핑 연례재심 최종 — 레이더 23:00 수집 34분 뒤). 즉시 알림 밤 칸(미 동부 09:18)이 이 수집 뒤에 돈다
  { at: '09:00', tz: 'ET', workflow: 'trade-remedy.yml' }, { at: '09:30', workflow: 'trade-remedy.yml', days: [6] },
  // DART 출입처 공시(목록·원문): GitHub 예약 07:45가 11-02에 10:50에야 돌았고 OpenDART 시간 초과로 실패했다. 정시 07:45·17:45,
  // 재시도 10:45·20:45(직전 결과가 4시간 안이면 워크플로 첫 단계에서 건너뜀). 주말에도 공시가 올라온다(정정·자회사).
  { at: '07:40', workflow: 'dart-beat-monitor.yml', daily: true },
  { at: '07:40', workflow: 'governance-watch.yml' },
  { at: '07:50', workflow: 'us-litigation.yml' },
  // 11-05: 출입처 정기보고서 임원 명단 비교 — 아침 발제(08:57) 전과 저녁(그날 제출분, OpenDART 정리 뒤). 새 보고서가 없으면 API만 묻고 끝남.
  { at: '07:50', workflow: 'kr-exec.yml' }, { at: '21:50', workflow: 'kr-exec.yml' },
  // 11-15: 정기보고서 숨은 대목(보고기간 후 사건·제재·소송·연결 범위) — 아침 알림(08:43)·발제(08:57) 전, 낮, 그날 제출분이 모인 저녁(19:43 알림 직전), 금요일 늦은 제출분은 토요일 아침.
  // 새 보고서가 없으면 목록만 묻고 끝난다(원문은 회사마다 한 번).
  { at: '06:40', workflow: 'kr-report-notes.yml' }, { at: '13:10', workflow: 'kr-report-notes.yml' }, { at: '19:40', workflow: 'kr-report-notes.yml' },
  // 18:10: 장 마감 뒤 제출분을 18:43 알림에 싣는다(마감일에는 오후 늦게 몰린다 — 19:40 실행분은 21:43 알림까지 기다려야 한다)
  { at: '18:10', workflow: 'kr-report-notes.yml' },
  // 11-16 마감일: 큰 회사는 저녁에 내고, 접수 뒤 몇 시간은 원문 파일이 없다(OpenDART 014) — 19:40에 못 읽은 10곳 중 8곳이 20:27에 읽혔다.
  // 21:43 알림 전에 한 번 더(새 보고서가 없는 날은 목록만 보고 끝난다).
  { at: '21:10', workflow: 'kr-report-notes.yml' },
  { at: '09:40', workflow: 'kr-report-notes.yml', days: [6] },
  // 11-05: 수시 임원 공시(독립이사 신고·대표이사 변경·소집공고) + 상장사 등기임원 명단 순환 — 매일 세 번(주말에도 정정·수시 공시가 있다)
  { at: '06:20', workflow: 'kr-exec-market.yml', daily: true }, { at: '12:20', workflow: 'kr-exec-market.yml', daily: true },
  { at: '18:20', workflow: 'kr-exec-market.yml', daily: true },
  // 12-01 노르웨이 국부펀드(NBIM) 의결권: 자료가 매일 10시 CET(한국 18시 무렵) 갱신 — 회의 전 투표 의사가 단독이 된다(블로터 11-23 현대모비스).
  // 즉시 알림(:43) 전에 들어오게 18:20, NBIM 갱신이 늦은 날 대비 21:20. GitHub 예약(22:50)은 대비용.
  { at: '18:20', workflow: 'nbim-votes.yml', daily: true }, { at: '21:20', workflow: 'nbim-votes.yml', daily: true },
  // 11-05: 문제 임원 점검(법정 결격·과거 논란 기사) — 아침 발제(08:57) 전, 매일(사람마다 기사 점검은 14일 간격)
  { at: '05:50', workflow: 'kr-exec-check.yml', daily: true },
  { at: '07:50', workflow: 'kr-building.yml', days: [1] },
  // 건축허가 평일 재시도: 월요일 실행에서 조회 실패한 번지만 다시(11-03: 빈 응답 3·HTTP 503 1개 번지가 한 주 미확인). 실패 번지가 없으면 스크립트가 건너뛴다.
  // 12-17: 월요일 13:30도 — 아침 전체 실행이 시간 한도(25분)로 남긴 번지를 그날 이어 묻는다(공장 305곳 — 남은 205개 번지)
  { at: '13:30', workflow: 'kr-building.yml', days: [1, 2, 3, 4, 5] },
  // 12-12(토): 주말엔 단독 판정·공식 원자료(scoop.json·pre_scoop.json)를 GitHub 예약('7,37 * * * *')만 믿었다 — 금 18:00 뒤
  // 토 02:58 한 번만 돌아 15:53 원천 상태에 '12.6시간 전' ⚠가 떴다(지난 주말엔 8~9시간마다 돌았다). 08:00·18:00은 주말에도 요청한다
  // (주말 21:00 보도 대조·월요일 아침 발제가 새 판정을 읽게). 06:40·15:00은 평일만.
  { at: '08:00', workflow: 'scoop-radar.yml', daily: true },
  { at: '08:10', workflow: 'kr-official.yml' },
  { at: '08:10', workflow: 'official-overseas-contracts.yml' },
  { at: '08:20', workflow: 'us-comments.yml' },
  // 11-15: USTR 의견서 속 한국·출입 업종 — 미국 업무시간(한국 밤)에 게시된 것을 아침 알림(08:43)·발제(08:57) 전에, 밤 것은 23:43 알림 전에. 금요일 밤 게시분은 토요일 아침.
  { at: '07:20', workflow: 'us-ustr.yml' }, { at: '23:20', workflow: 'us-ustr.yml' }, { at: '09:20', workflow: 'us-ustr.yml', days: [6] },
  // 영국 정부 무역구제 고시(11-19): gov.uk 고시는 영국 업무시간(한국 18~03시)에 올라온다 — 11-18 22:00 한국산 열연 후판 확정 고시를 글로벌이코노믹이
  // 11-19 06:58에 썼다. 즉시 알림(21:43·23:43·08:43) 전에 끝나게. 모음 API 한 번이면 끝나는 가벼운 실행
  { at: '18:20', workflow: 'uk-trade-notices.yml', daily: true }, { at: '20:20', workflow: 'uk-trade-notices.yml', daily: true },
  { at: '22:20', workflow: 'uk-trade-notices.yml', daily: true }, { at: '23:20', workflow: 'uk-trade-notices.yml', daily: true },
  { at: '01:40', workflow: 'uk-trade-notices.yml', daily: true }, { at: '05:50', workflow: 'uk-trade-notices.yml', daily: true },
  // 태국 무역구제 공고(11-19): 태국 근무 시간(한국 11~19시) 공고 — 12:43·15:43·18:43 알림 전, 밤 한 번
  { at: '12:10', workflow: 'th-trade-remedy.yml' }, { at: '14:50', workflow: 'th-trade-remedy.yml' }, { at: '17:00', workflow: 'th-trade-remedy.yml' },
  { at: '21:20', workflow: 'th-trade-remedy.yml' },
  // 일본 무역구제 공고(11-21): 재무성 보도자료는 일본 근무 시간(한국과 같은 시각) — 12:43·15:43·18:43 알림 전, 저녁 한 번
  { at: '11:50', workflow: 'jp-trade-remedy.yml' }, { at: '14:20', workflow: 'jp-trade-remedy.yml' }, { at: '16:40', workflow: 'jp-trade-remedy.yml' },
  { at: '19:20', workflow: 'jp-trade-remedy.yml' },
  // 중국 무역구제 공고(12-07): 상무부 공고는 베이징 근무 시간(한국 10~19시)·저녁 늦게도 — 12:43·18:43·21:43 알림 전(17:20은 다른 실행 칸이라 16:50)
  { at: '12:20', workflow: 'cn-trade-remedy.yml' }, { at: '16:50', workflow: 'cn-trade-remedy.yml' }, { at: '21:20', workflow: 'cn-trade-remedy.yml' },
  // 미국 로비 공개(LDA, 12-07): 신고는 미국 업무시간(한국 밤~아침)에 게시된다 — 아침 알림(08:43) 전 매일(토·일 아침은 금요일 게시분), 저녁은 평일
  { at: '05:40', workflow: 'us-lobbying.yml', daily: true }, { at: '19:50', workflow: 'us-lobbying.yml' },
  // 통합환경허가 정보공개(11-21): 국립환경과학원 게시판은 묶어서 올린다(주 20건 안팎) — 평일 한 번
  // 나라장터 부정당제재(11-29): 지금 유효한 제재만 주는 API라 하루 한 번 다시 부른다. 보도 대조 12:50 전에 끝나게.
  { at: '11:20', workflow: 'g2b-sanctions.yml' },
  { at: '13:40', workflow: 'ieps-permits.yml' },
  // 유럽 공장 환경영향평가(12-07): 슬로바키아 질리나 지방청은 현지 근무 시간(한국 16:00~00:30)에 게시한다 — 현지 하루가 끝난 뒤 화~토 아침 한 번
  // (07:10 단독 심사·08:50 보도 대조 전에 끝나게 — 목록 한 화면 + 새 PDF 몇 건이라 1~2분)
  { at: '07:00', workflow: 'eu-site-permits.yml', days: [2, 3, 4, 5, 6] },
  // EU 관보 무역구제(11-19): 관보는 브뤼셀 오전(한국 16~18시)에 나오고 출판청 목록에 곧 오른다 — 18:43·21:43 알림 전, 그리고 아침 08:43 알림 전
  { at: '17:50', workflow: 'eu-trade-defence.yml', daily: true }, { at: '21:10', workflow: 'eu-trade-defence.yml', daily: true },
  { at: '07:00', workflow: 'eu-trade-defence.yml', daily: true },
  { at: '08:30', workflow: 'kr-signals.yml' },
  // KIPRIS 특허 공보: GitHub 예약 06:30이 10-29에 10시까지 오지 않아 22 재조회(08:25 이후)가 밀렸다. 늦은 예약 실행은 워크플로가 건너뛴다.
  { at: '08:30', workflow: 'kipris-patent-hunt.yml' },
  // 12-18: 평일 09:40 단독 후보 심사 한 번 더 — 08:30 KIPRIS 공개(화제성 특허 단서)와 아침 DART 공시가 15:10까지 심사를 기다렸다.
  // 경쟁지 특허 [단독]이 공개 그날 아침에도 나왔다(11-30 '이동형 충전기' 09:00 공개 → 09:47 EBN). Auto Desk 요청(:10·:30·:50)과 안 겹치는 :40
  { at: '09:40', workflow: 'scoop-screen.yml' },
  { at: '08:40', workflow: 'assembly-bills.yml' },
  { at: '08:50', workflow: 'radar-press-check.yml' },
  // 나라장터 입찰공고: GitHub 예약(00:35 UTC = 09:35 KST)이 10-16~10-30 평일 내내 14:00~15:30 KST에야 돌았다(4.5~6시간 늦음).
  { at: '09:30', workflow: 'g2b-tender-official.yml' },
  // 낮 보도 대조: 08:50 뒤 오전에 새로 잡힌 A·B(11-02: 바레인 월간 보고서 일진전기 낙찰 11:17, 지자체 공고 첨부 개요)가 18:50까지 대조 없이 남았다.
  // 미국 OSHA 낮 재시도: 11-03 06:40 노동부 API가 HTTP 502(네 묶음 모두)라 하루 내내 어제 결과였다. 오늘 결과가 정상이면 스크립트가 건너뛴다.
  { at: '12:40', workflow: 'us-osha.yml', daily: true },
  // 12-08 미국 소송 낮 재시도: CourtListener 검색이 느린 때(12-07 22:50·12-08 10:04 질의 4/8·3/8, 90초 다시도 시간 초과) 아침 결과가 일부만이면
  // 13:50에 다시(평일). 오늘 결과가 정상이면 스크립트가 건너뛴다(호출 예산 하루 125 안 — 한 실행 30)
  { at: '13:50', workflow: 'us-litigation.yml' },
  // 12-08 해외 기업결합 심사(평일 12:30·19:30은 GitHub 예약): 미국 FTC 조기 종결 월간 고시의 사전 공개본(게재 전날 08:45 ET = 22:45 KST, 여름 21:45)을
  // 그날 밤 읽는다 — 글로벌이코노믹이 10-22 17:13 KST(관보 게재 전) 고려아연·솔라사이클 조기 종결을 썼다
  { at: '23:10', workflow: 'overseas-mergers.yml' },
  { at: '12:50', workflow: 'radar-press-check.yml' },
  // 공장등록·관보·법제처 낮 재시도: 아침 실행이 실패·시간 상한으로 못 읽은 질의가 있을 때만 스크립트가 다시 읽는다(11-02 공장등록 API 아침 시간 초과).
  { at: '13:10', workflow: 'kr-official.yml' },
  { at: '10:40', workflow: 'dart-beat-monitor.yml', daily: true },
  // 12-18: GitHub 예약('7,37 * * * *')이 11:45~14:04 오지 않아 단독 판정·공식 원자료(scoop.json·pre_scoop.json)가 11:05 뒤 15:00 칸까지 빌 뻔했다
  // (08:00 칸 요청도 쓰기 묶음 대기 중 취소). 평일 낮 한 번 더 — 12:50 보도 대조 전에 새 판정을 읽게. Auto Desk 요청(:10·:30·:50)과 안 겹치는 :40
  { at: '11:40', workflow: 'scoop-radar.yml' },
  { at: '15:00', workflow: 'scoop-radar.yml' },
  { at: '15:10', workflow: 'scoop-screen.yml' },
  { at: '15:20', workflow: 'kr-signals.yml' },
  // 전기위원회 개최결과(오후 게시)·원안위 안건(회의 며칠 전 아침 게시).
  { at: '15:40', workflow: 'kr-energy.yml' },
  // 국민연금 사업장(월 자료): 표지 조회로 새 달만 전체를 읽고, 남는 시간에 지난 12개월을 채운다(최대 22분).
  { at: '15:50', workflow: 'kr-workforce.yml' },
  { at: '16:20', workflow: 'kr-local.yml' },
  // 미국 리콜·소비자 신고·TSB: 토요일 17:10이 미국 금요일 파일을 받는다(평일만 돌면 금요일 리콜이 월요일 저녁에야 잡혔다).
  { at: '17:10', workflow: 'us-recalls.yml', daily: true },
  { at: '17:20', workflow: 'kr-insolvency.yml' },
  { at: '17:30', workflow: 'overseas-awards.yml' },
  { at: '17:40', workflow: 'assembly-bills.yml' },
  { at: '17:40', workflow: 'dart-beat-monitor.yml', daily: true },
  { at: '18:00', workflow: 'scoop-radar.yml', daily: true },
  { at: '18:10', workflow: 'kr-energy.yml' },
  { at: '18:30', workflow: 'page-watch.yml' },
  { at: '18:50', workflow: 'radar-press-check.yml' },
  // 11-21 기자 "응 돌려": 주말에 잡힌 A(11-21 일본 특수관세부회 자료 등)가 21:43 즉시 알림에 '대조 전'으로 나가지 않게 토·일 저녁 한 번
  { at: '21:00', workflow: 'radar-press-check.yml', days: [6, 0] },
  // 12-07: 평일 저녁 A(20:00 대만 한국·중국산 냉연 반덤핑 개시)가 21:43·23:43 즉시 알림에 '대조 안 함'으로 남았다(18:50 대조 뒤에 잡힘).
  // 저녁 수집(21:10~21:20 무역구제·EU·보고서 주석) 뒤 21:43 알림 전, 무역구제 23:00(약 6분)·미국 USTR·영국 23:20 뒤 23:43 알림 전에 한 번씩 더 대조(약 3분)
  { at: '21:30', workflow: 'radar-press-check.yml' }, { at: '23:30', workflow: 'radar-press-check.yml' },
  { at: '20:40', workflow: 'dart-beat-monitor.yml', daily: true },
  // 굴뚝 자동측정(3시간 칸, 주말 포함): GitHub 예약('23 */3 * * *')이 10-30~11-01에 4~10시간 간격으로만 돌아 평일 '2번 연속 빠짐'
  // 확인(동국제강 포항·KG스틸 당진·세아제강 창원)이 반나절 늦었다. 늦게 온 GitHub 예약은 스크립트가 100분 간격 규칙으로 건너뛴다.
  ...['00:20', '03:20', '06:20', '09:20', '12:20', '15:20', '18:20', '21:20'].map((at) => ({ at, workflow: 'kr-stacks.yml', daily: true })),
  // 배포 뒤 운영 점검(worker-smoke.yml, 11-14): GitHub 예약('23 */3 * * *')이 11-13 18:25 병합 뒤 8시간 동안 한 번도 돌지 않았다 — 코드가 올라올 때만
  // 돌았다(5번 모두 push). 코드가 안 올라오는 날에도 운영 도구가 끊겼는지 보려면 정시 요청이 필요하다. 주말 포함 하루 일곱 번.
  ...['01:30', '04:30', '09:00', '13:40', '16:40', '19:30', '22:30'].map((at) => ({ at, workflow: 'worker-smoke.yml', daily: true })),
];

// 뉴스 수집(auto-desk.yml: 국내·산업·외신 기사)은 GitHub 예약('*/15 * * * *')이 10-31~11-01 24시간에 5번만 돌았다 —
// 코드가 올라올 때만 새로 고쳐졌다. 워커 예약(10분마다, 하루 종일)으로 20분마다(KST 매시 10·30·50분) 주말에도 요청한다.
// 성공은 기록하지 않고(기록이 아침 칸 기록을 밀어내지 않게) 실패만 남긴다. 같은 동시 실행 묶음이라 GitHub가 대기 실행을 하나로 줄인다.
export const NEWS_WORKFLOW = 'auto-desk.yml';
export function newsDue(when) {
  const m = new Date(when.getTime() + KST_MS).getUTCMinutes();
  return (Math.floor(m / 10) * 10) % 20 === 10;
}

// 12-19: 미 동부 시각의 UTC 차(시간) — 서머타임은 3월 둘째 일요일 02:00 EST(07:00 UTC)부터 11월 첫 일요일 02:00 EDT(06:00 UTC)까지 -4, 그 밖 -5
export function usEasternOffsetH(ms) {
  const y = new Date(ms).getUTCFullYear();
  const sunday = (month, n) => { const first = new Date(Date.UTC(y, month, 1)).getUTCDay(); return Date.UTC(y, month, 1 + ((7 - first) % 7) + 7 * (n - 1)); };
  return ms >= sunday(2, 2) + 7 * 3600000 && ms < sunday(10, 1) + 6 * 3600000 ? -4 : -5;
}

export function dueAt(when) {
  const local = (offsetMs) => {
    const k = new Date(when.getTime() + offsetMs);
    const day = k.getUTCDay();
    return { day, weekend: day === 0 || day === 6,
      slot: `${String(k.getUTCHours()).padStart(2, '0')}:${String(Math.floor(k.getUTCMinutes() / 10) * 10).padStart(2, '0')}` };
  };
  const kst = local(KST_MS);
  const et = local(usEasternOffsetH(when.getTime()) * 3600000);
  return SLOTS.filter((s) => {
    const l = s.tz === 'ET' ? et : kst;
    return s.at === l.slot && (s.days ? s.days.includes(l.day) : (!l.weekend || s.daily));
  }).map((s) => s.workflow);
}

async function appendLog(ctx, entries) {
  const { row } = await storeOp(ctx, 'blobs.get', { name: LOG_BLOB });
  let log = [];
  try { log = row ? JSON.parse(row.body) : []; } catch { log = []; }
  log = [...entries, ...log].slice(0, LOG_KEEP);
  await storeOp(ctx, 'blobs.put', { name: LOG_BLOB, body: JSON.stringify(log) });
}

export async function runSchedule(env, when, deps = {}) {
  const entries = await requestSlots(env, when, deps);
  // GitHub 실행 실패 감시(gh_runs.mjs): 매시 00·30분 칸, 요청을 보낸 뒤. 실패해도 다음 칸에 다시 읽는다.
  if (pollDue(when)) {
    let polled = null;
    try { polled = await pollRuns(env, when, deps.fetch ?? fetch); } catch { /* 저장소 오류 등 — radar_today가 '확인이 멈춤'으로 알림 */ }
    if (polled?.status === 'ok' && env?.GITHUB_DISPATCH_TOKEN) {
      try { entries.push(...await rerunFailed(env, when, polled.workflows, deps)); } catch { /* 다음 확인에서 */ }
    }
  }
  return entries;
}

// 12-18: 실패한 수집 실행 한 번 다시 요청(gh_runs.mjs RERUN_ON_FAIL). 같은 실패 실행에는 한 번만(요청 기록 rerunOf),
// 그 워크플로의 예약 칸이 20분 전~60분 뒤에 있으면 그 칸에 맡긴다(겹쳐 돌지 않게). 한 확인에 3곳까지.
const RERUN_PER_POLL = 3;
export function slotNear(workflow, when) {
  for (let m = -20; m <= 60; m += 10) if (dueAt(new Date(when.getTime() + m * 60000)).includes(workflow)) return true;
  return false;
}
export function rerunDue(workflows, log, when) {
  const asked = new Set((Array.isArray(log) ? log : []).map((e) => e?.rerunOf).filter(Boolean));
  return rerunCandidates(workflows, when.getTime()).filter((c) => !asked.has(c.runId) && !slotNear(c.workflow, when)).slice(0, RERUN_PER_POLL);
}
// 12-18: 접속 장애 표시 저장본(gh_runs.mjs RERUN_ON_OUTAGE) 다시 요청 후보 — 같은 실행에 한 번, 같은 워크플로는 3시간에 한 번까지
// (다시 요청한 실행도 장애면 다음 예약 칸에 맡긴다). 저장본은 이 걸러내기를 지난 것만 읽는다.
const OUTAGE_GAP_MS = 3 * 3600000;
export function outageDue(workflows, log, when) {
  const rows = Array.isArray(log) ? log : [];
  const asked = new Set(rows.map((e) => e?.rerunOf).filter(Boolean));
  const recent = new Set(rows.filter((e) => e?.rerunWhy === 'outage' && when.getTime() - Date.parse(e.at ?? '') < OUTAGE_GAP_MS).map((e) => e.workflow));
  return outageCandidates(workflows, when.getTime())
    .filter((c) => !asked.has(c.runId) && !recent.has(c.workflow) && !slotNear(c.workflow, when)).slice(0, RERUN_PER_POLL * 2);
}
async function rerunFailed(env, when, workflows, deps) {
  const ctx = { env, now: when };
  const { row } = await storeOp(ctx, 'blobs.get', { name: LOG_BLOB });
  let log = [];
  try { log = row ? JSON.parse(row.body) : []; } catch { log = []; }
  const due = rerunDue(workflows, log, when);
  const outage = [];
  const docs = new Map();
  for (const c of outageDue(workflows, log, when)) {
    if (outage.some((o) => o.workflow === c.workflow)) continue;   // 워크플로마다 한 번
    if (!docs.has(c.feed)) {
      let doc = null;
      try { doc = await readFeed(ctx, c.feed); } catch { doc = null; }
      docs.set(c.feed, doc);
    }
    if (outageDoc(docs.get(c.feed), c.at)) outage.push(c);
  }
  if (!due.length && !outage.length) return [];
  const doFetch = deps.fetch ?? fetch;
  const out = [];
  for (const c of due) out.push({ at: when.toISOString(), workflow: c.workflow, ...await requestRun(env, c.workflow, doFetch, deps.sleep), rerunOf: c.runId, ...(c.why ? { rerunWhy: c.why } : {}) });
  for (const c of outage.slice(0, Math.max(0, RERUN_PER_POLL - due.length))) {
    out.push({ at: when.toISOString(), workflow: c.workflow, ...await requestRun(env, c.workflow, doFetch, deps.sleep), rerunOf: c.runId, rerunWhy: 'outage' });
  }
  if (!out.length) return [];
  await appendLog(ctx, out);
  return out;
}

// 11-30: 놓친 칸 메우기 — 3초 뒤 다시 요청도 실패한 칸(5xx·연결 끊김)을 다음 10분 칸에서 한 번 더 요청한다(GitHub 장애가 몇 분 이어질 때).
// 5~25분 전 기록만 본다. 그 뒤 같은 워크플로가 성공했거나 이미 메우기를 했으면 안 한다. 뉴스(20분마다)·기자 컴퓨터 요청은 빼고, 4xx·429는 안 한다.
const CATCHUP_MIN_MS = 5 * 60000;
const CATCHUP_MAX_MS = 25 * 60000;
const transientStatus = (st) => Boolean(st) && st !== 'ok' && st !== 'no-token' && (/^HTTP 5\d\d$/.test(st) || !String(st).startsWith('HTTP '));
export function catchUpDue(log, when, due = []) {
  const now = when.getTime();
  const settled = new Set();
  const out = [];
  for (const e of Array.isArray(log) ? log : []) {          // 새것부터
    const t = Date.parse(e?.at ?? '');
    if (!Number.isFinite(t) || t < now - CATCHUP_MAX_MS || t > now || e.kind === 'news' || e.by) continue;
    if (e.catchup || e.status === 'ok') { settled.add(e.workflow); continue; }
    if (t > now - CATCHUP_MIN_MS) continue;
    if (transientStatus(e.status) && !settled.has(e.workflow) && !due.includes(e.workflow) && !out.includes(e.workflow)) out.push(e.workflow);
  }
  return out;
}

async function requestSlots(env, when, deps) {
  const ctx = { env, now: when };
  const due = dueAt(when);
  const news = newsDue(when);
  let catchups = [];
  if (env?.GITHUB_DISPATCH_TOKEN) {
    try {
      const { row } = await storeOp(ctx, 'blobs.get', { name: LOG_BLOB });
      catchups = catchUpDue(row ? JSON.parse(row.body) : [], when, due);
    } catch { /* 기록을 못 읽으면 메우기 없이 */ }
  }
  if (!due.length && !news && !catchups.length) return [];
  const stamp = when.toISOString();
  if (!env?.GITHUB_DISPATCH_TOKEN) {
    const entries = due.map((workflow) => ({ at: stamp, workflow, status: 'no-token' }));
    if (entries.length) await appendLog(ctx, entries);
    return entries;
  }
  const doFetch = deps.fetch ?? fetch;
  const entries = [];
  for (const workflow of due) entries.push({ at: stamp, workflow, ...await requestRun(env, workflow, doFetch, deps.sleep) });
  for (const workflow of catchups) entries.push({ at: stamp, workflow, ...await requestRun(env, workflow, doFetch, deps.sleep), catchup: true });
  const toLog = [...entries];
  if (news) {
    const e = { at: stamp, workflow: NEWS_WORKFLOW, ...await requestRun(env, NEWS_WORKFLOW, doFetch, deps.sleep), kind: 'news' };
    entries.push(e);
    if (e.status !== 'ok') toLog.push(e);
  }
  if (toLog.length) await appendLog(ctx, toLog);
  return entries;
}

// GitHub가 잠깐 5xx를 주거나 연결이 끊기면 한 번만 3초 뒤 다시 요청한다(11-29 일 21:00 보도 대조: HTTP 500 한 번에 그날 대조가 통째로
// 빠졌다 — 주말 21:00 칸은 GitHub 예약 대비도 없다). 4xx(토큰·권한·없는 워크플로)와 429는 다시 보내지 않는다.
// 반환 { status, retry? } — retry는 첫 요청의 실패 상태.
async function requestRun(env, workflow, doFetch, sleep = (ms) => new Promise((r) => setTimeout(r, ms))) {
  const first = await requestOnce(env, workflow, doFetch);
  const transient = first !== 'ok' && (/^HTTP 5\d\d$/.test(first) || !first.startsWith('HTTP '));
  if (!transient) return { status: first };
  await sleep(RETRY_MS);
  return { status: await requestOnce(env, workflow, doFetch), retry: first };
}
const RETRY_MS = 3000;

async function requestOnce(env, workflow, doFetch) {
  try {
    const r = await doFetch(`https://api.github.com/repos/${REPO}/actions/workflows/${workflow}/dispatches`, {
      method: 'POST',
      headers: { Authorization: `Bearer ${env.GITHUB_DISPATCH_TOKEN}`, Accept: 'application/vnd.github+json',
        'X-GitHub-Api-Version': '2022-11-28', 'User-Agent': 'seoul-reporting-radar-cron', 'Content-Type': 'application/json' },
      body: JSON.stringify({ ref: 'main' }),
    });
    return r.status === 204 ? 'ok' : `HTTP ${r.status}`;
  } catch (e) {
    return e?.name ?? 'error';
  }
}

// One run asked outside the slots (e.g. right after the reporter's computer submitted browser-read notices). Logged like
// the slot requests, with who asked.
export async function dispatchNow(ctx, workflow, by) {
  const r = ctx.env?.GITHUB_DISPATCH_TOKEN ? await requestRun(ctx.env, workflow, ctx.fetch ?? fetch, ctx.sleep) : { status: 'no-token' };
  await appendLog(ctx, [{ at: ctx.now.toISOString(), workflow, ...r, by }]);
  return r.status;
}

// The next KST slot after `when` (for telling the reporter when the first request will go out).
export function nextSlot(when) {
  for (let i = 1; i <= 7 * 24 * 6; i++) {
    const t = new Date(when.getTime() + i * 600000);
    const due = dueAt(t);
    if (due.length) {
      const k = new Date(t.getTime() + KST_MS);
      return `${k.toISOString().slice(5, 10)} ${String(k.getUTCHours()).padStart(2, '0')}:${String(Math.floor(k.getUTCMinutes() / 10) * 10).padStart(2, '0')} ${due.join(',')}`;
    }
  }
  return null;
}

// One line for radar_today: how the requests went, and whether the worker can see the token right now
// (only presence is checked — the value is never read out).
export async function dispatchHealth(ctx) {
  const { row } = await storeOp(ctx, 'blobs.get', { name: LOG_BLOB });
  let log = null;
  if (row) { try { log = JSON.parse(row.body); } catch { return '예약 요청(Cloudflare): 기록 형식 오류'; } }
  const main = requestHealth(ctx, row ? (Array.isArray(log) ? log : []) : null);
  const again = rerunLine(Array.isArray(log) ? log : [], ctx.now);
  return [main, again].filter(Boolean).join(' · ') || null;
}

// 12-18: 자동 다시 요청(rerunFailed — 실패 실행·접속 장애 저장본)은 기자 모르게 돈다. 최근 24시간 것을 맨 위 상태 줄에 적는다
// (무엇을 왜 다시 요청했는지 — 그 실행의 결과는 GitHub 실행 상태·감시 결과 나이로 본다).
export function rerunLine(log, now) {
  const rows = (Array.isArray(log) ? log : []).filter((e) => e?.rerunOf && now.getTime() - Date.parse(e.at ?? '') < 24 * 3600000
    && now.getTime() >= Date.parse(e.at ?? ''));
  if (!rows.length) return null;
  // 12-19 15:43: '09:00, 19:30, 18:30, 17:00'처럼 날짜 없이 적혀 19:30이 오늘 밤 일처럼 읽혔다 — 오늘(KST)이 아닌 것은 '어제'를 붙인다
  const day = (t) => new Date(t + KST_MS).toISOString().slice(0, 10);
  const hm = (iso) => `${day(Date.parse(iso)) === day(now.getTime()) ? '' : '어제 '}${new Date(Date.parse(iso) + KST_MS).toISOString().slice(11, 16)}`;
  // 12-19: 취소된 실행(scoop-radar — 다음 실행에 밀려 취소)을 다시 요청한 것은 '실패'가 아니다(12-19 09:00 scoop-radar가 '앞 실행 실패'로 적힘)
  const why = { outage: '앞 실행 접속 장애', cancelled: '앞 실행 취소됨' };
  const name = (e) => String(e.workflow ?? '').replace(/\.yml$/, '');
  const reason = (e) => why[e.rerunWhy] ?? '앞 실행 실패';
  const one = (e) => `${name(e)} ${hm(e.at)}(${reason(e)}${e.status === 'ok' ? '' : ` — 요청 ${e.status}`})`;
  // 12-22 15:15: '8건: assembly-minutes 06:00, assembly-minutes 05:30, assembly-minutes 02:30, assembly-minutes 어제 23:30 외'로 앞 4줄이
  // 모두 같은 감시라 나머지 4건이 무엇인지 안 보였다 — 같은 감시는 한 묶음(횟수·최근 시각 3개·이유별 수)으로, 최근 것부터
  const groups = new Map();
  for (const e of [...rows].sort((a, b) => Date.parse(b.at) - Date.parse(a.at))) {
    if (!groups.has(name(e))) groups.set(name(e), []);
    groups.get(name(e)).push(e);
  }
  const many = (es) => {
    const reasons = new Map();
    for (const e of es) reasons.set(reason(e), (reasons.get(reason(e)) ?? 0) + 1);
    const failed = es.filter((e) => e.status !== 'ok');
    return `${name(es[0])} ${es.length}건(${es.slice(0, 3).map((e) => hm(e.at)).join('·')}${es.length > 3 ? ` 외 ${es.length - 3}` : ''} — `
      + `${reasons.size === 1 ? `모두 ${[...reasons.keys()][0]}` : [...reasons].map(([r, n]) => `${r} ${n}`).join('·')}`
      + `${failed.length ? ` · 요청 실패 ${failed.length}(${failed[0].status})` : ''})`;
  };
  const parts = [...groups.values()].map((es) => (es.length === 1 ? one(es[0]) : many(es)));
  return `자동 다시 요청(최근 24시간) ${rows.length}건: ${parts.slice(0, 4).join(', ')}${parts.length > 4 ? ` 외 ${parts.length - 4}곳` : ''}`;
}

function requestHealth(ctx, log) {
  const hasToken = Boolean(ctx.env?.GITHUB_DISPATCH_TOKEN);
  const missingNow = '지금도 워커에서 GITHUB_DISPATCH_TOKEN이 보이지 않음 — Cloudflare → Workers → seoul-reporting-radar → Settings → Variables and Secrets(Build 아님)에 종류 Secret, 이름 정확히 확인';
  if (!log) return hasToken ? null : `예약 요청(Cloudflare): 기록 없음 · ${missingNow}`;
  const day = new Date(ctx.now.getTime() + KST_MS).toISOString().slice(0, 10);
  const today = log.filter((e) => new Date(Date.parse(e.at) + KST_MS).toISOString().slice(0, 10) === day);
  if (!today.length) return hasToken ? null : `예약 요청(Cloudflare): ${missingNow}`;
  if (today.every((e) => e.status === 'no-token')) {
    return hasToken
      ? `예약 요청(Cloudflare): 오늘 앞선 칸은 토큰 없이 지나감 · 지금은 토큰 보임 — 다음 칸(${nextSlot(ctx.now) ?? '?'})부터 요청`
      : `예약 요청(Cloudflare): 토큰 없음 — GitHub 예약만 사용 중(지연 가능) · ${missingNow}`;
  }
  // 놓친 칸 메우기로 그 뒤 성공한 실패는 세지 않는다(메우기 줄은 그 실패보다 앞에 — 새것부터 쌓인다)
  const saved = (e, i) => today.slice(0, i).some((x) => x.catchup && x.status === 'ok' && x.workflow === e.workflow);
  const bad = today.filter((e, i) => e.status !== 'ok' && !saved(e, i));
  return bad.length ? `예약 요청(Cloudflare): 오늘 ${today.length}건 중 실패 ${bad.length}건(${bad.slice(0, 3).map((e) => `${e.workflow} ${e.status}${e.catchup ? '(놓친 칸 메우기도 실패)' : e.retry ? '(3초 뒤 다시 요청도 실패)' : ''}`).join(', ')})` : null;
}
