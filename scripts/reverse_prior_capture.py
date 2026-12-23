"""경쟁지 [단독] 자동 역추적: 레이더가 기사보다 먼저 같은 회사·같은 사건 낱말을 잡았는지(자동 후보, 미검토).

- 입력: digests/reverse_trace_latest.json(업종 [단독] 제목 색인)과 레이더 기억 — 기자 전용 저장소의 감시 결과(처음 본 시각)와
  tools/clues.json(공개 원자료 단서, 게시일).
- 판정은 사람이 하는 Y/P/N(exclusive_reverse_trace.py, 기사 전문·원자료 비교)과 다르다. 여기서는 '먼저 잡은 후보 있음 /
  같은 회사 항목만 / 없음'만 자동으로 세고, 원천별로 몇 건을 몇 시간 먼저 잡았는지 모은다. 같은 사건인지는 열어 봐야 한다.
- 결과는 기자 전용 저장소(reverse-check)로만(레이더 기억에 비공개 항목이 있다). 공개 로그는 건수만.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

KST = dt.timezone(dt.timedelta(hours=9))
SCHEMA = "reverse_check/v1"
WINDOW_DAYS = 30
LOOKBACK_DAYS = 60   # how far before an article a radar item can count
NEW_FEEDS = ["jp-trade-remedy", "eu-trade-defence", "uk-trade-notices", "th-trade-remedy", "ieps-permits", "kr-report-notes", "assembly-minutes", "procurement-sanctions", "nbim-votes",
             # 12-07: 중국 무역구제 공고(이벤트 모양이 같다), 유럽 공장 환경영향평가(슬로바키아 질리나 EIA)
             "cn-trade-remedy", "eu-site-permits",
             # 12-08: 해외 기업결합 심사(중국 지방 시장감독국 간이 사건 공시 — 이벤트 모양이 같다)
             "overseas-mergers",
             # 12-10: 해외 법인 경영진(공식 경영진·이사회 페이지 이름·직함 변화 — 이벤트 모양이 같다: id·company·kind·text·detectedAt·url)
             "leadership-watch"]
FEEDS = ["us-litigation", "partner-filings", "trade-remedy", "kr-official", "kr-signals", "us-comments", "page-watch",
         "trademarks", "assembly-bills", "us-recalls", "scoop-screen", "us-epa", "kr-fuel", "overseas-awards",
         "kr-insolvency", "kr-energy", "kr-building", "overseas-registry", "kr-local", "kr-workforce", "kr-stacks",
         # 11-03 추가 감시(이벤트 모양이 같다: id·company·kind·text|title·detectedAt·url) — 역추적·기자 기사 대조가 이 감시들도 본다
         "us-osha", "us-state-env", "kr-labor", "india-filings", "dart-counterparty", "union-notices", "council-minutes",
         # 11-04: 지분·자사주 변동(임원 집단 보고·자기주식 처분 결정) — KG스틸 자사주 임직원 보상 기사가 '없음'이었다
         "governance",
         # 11-22: 11-15 뒤 더한 감시(이벤트 모양이 같다). 11-21 22:12 토요경제 [단독] 「LG화학, 日 BPA 반덤핑관세 대상 제외…금호피앤비 7% 권고」를
         # 레이더가 11-20 일본 특수관세부회 자료(A·11-21 18:43 즉시 알림)로 먼저 잡았는데, 일본 무역구제 감시를 안 읽어 '같은 회사 항목만'으로 셌다
         *NEW_FEEDS,
         # 12-07: 미국 로비 공개(LDA) — 12-03 경쟁지 단독 「현대차, 美 워싱턴 로비 등록 주체 추가」의 원천(항목 모양이 달라 따로 읽는다)
         "us-lobbying",
         # 12-18: 해외 특허 공개(EPO OPS — EP·WO·US). 경쟁지 '美 특허 공개' 단독(8~12월 출입처 5건)을 센 적이 없다 — 레이더 기억에 넣는다
         "epo-patents"]
LABEL = {"us-litigation": "미국 소송·판결", "partner-filings": "해외 파트너 공시", "trade-remedy": "무역구제·미국 관보",
         "kr-official": "공장등록·관보", "kr-signals": "공정위·한전·산업부", "us-comments": "미 연방 의견서", "page-watch": "해외 공식 페이지",
         "trademarks": "상표 출원", "assembly-bills": "국회 법안", "us-recalls": "미국 리콜", "scoop-screen": "단독 후보 심사",
         "us-epa": "미국 EPA 인증", "kr-fuel": "국내 연비 신고", "overseas-awards": "해외 발주처 낙찰",
         "kr-insolvency": "협력사 회생·파산", "kr-energy": "전기위·원안위", "kr-building": "공장 부지 건축허가", "overseas-registry": "해외 법인 등기", "kr-local": "지자체 고시·공고",
         "kr-workforce": "사업장 인력(국민연금)", "kr-stacks": "굴뚝 측정(가동 신호)", "clues": "공개 원자료 단서(DART 등)",
         "us-osha": "미국 OSHA 점검·위반", "us-state-env": "미국 주 환경 허가·공고", "kr-labor": "노동위 회의", "india-filings": "인도 법인 공시",
         "dart-counterparty": "타사 공시 속 출입처", "union-notices": "노조 성명·보도자료", "council-minutes": "지방의회 회의록",
         "jp-trade-remedy": "일본 무역구제 공고", "eu-trade-defence": "EU 관보 무역구제", "uk-trade-notices": "영국 무역구제 고시",
         "th-trade-remedy": "태국 무역구제 공고", "cn-trade-remedy": "중국 무역구제 공고", "us-lobbying": "미국 로비 공개(LDA)", "eu-site-permits": "해외 공장 환경영향평가", "overseas-mergers": "해외 기업결합 심사", "leadership-watch": "해외 법인 경영진(인사)", "ieps-permits": "통합환경허가 공개", "kr-report-notes": "정기보고서 숨은 대목", "assembly-minutes": "국회 회의록", "procurement-sanctions": "나라장터 부정당제재", "nbim-votes": "노르웨이 국부펀드 의결권",
         "governance": "지분·자사주 변동", "epo-patents": "해외 특허 공개(EP·WO·US)", "kipris-patents": "국내 특허 공개(KIPRIS)", "ktc": "국내 무역위원회", "us-tsbs": "미국 제조사 통신", "kr-free-repair": "국내 무상점검·수리"}
# Group-level names: an article about 포스코 and a radar item about 포스코홀딩스 concern the same group.
GROUP = {"한국타이어앤테크놀로지": "한국타이어", "S-Oil": "S-OIL", "현대자동차": "현대차", "제네시스": "현대차", "현대차(제네시스)": "현대차", "포스코홀딩스": "포스코", "엘에스일렉트릭": "LS일렉트릭",
         "아우디코리아": "아우디", "폭스바겐코리아": "폭스바겐", "BMW코리아": "BMW", "메르세데스-벤츠 코리아": "벤츠", "혼다코리아": "혼다",
         "효성중공업(관련)": "효성중공업", "일진전기(관련)": "일진전기", "OCI홀딩스": "OCI", "세아홀딩스": "세아제강", "LS지주": "LS",
         # 아우디는 폭스바겐그룹 브랜드: 10-26 '[단독] 아우디, 미국서 Q4 e-트론 9048대 리콜…SK온 배터리'는 회사가 '폭스바겐·SK온'으로
         # 분류된다. 리콜 항목 회사는 '아우디'라, 기사 전에 잡았더라도 회사가 달라 '없음'이 됐을 것이다. 대조에서는 한 그룹으로 본다.
         # (이 기사 자체는 '없음'이 맞다: 10-21은 NHTSA 접수일이고, 아우디를 보는 미국 리콜 감시는 기사 뒤 10-28에 생겼다.)
         "아우디": "폭스바겐", "아우디코리아": "폭스바겐",
         # 12-06: [단독] 색인의 줄임·한글 이름 — 레이더 항목은 정식 이름으로 적는다(에쓰오일 기사 4건이 S-OIL 항목과 회사가 달라 '없음'이 될 수 있었다)
         "SK이노": "SK이노베이션", "금호석화": "금호석유화학", "에쓰오일": "S-OIL", "현대오일뱅크": "HD현대오일뱅크"}
# 12-19: 기자 직접 출입처(canon 뒤 이름) — 자동차·부품·타이어 16, 철강·비철 10, 전력·전선·에너지 9, 화학·소재 6, 석유화학·정유.
# 색인은 업종 [단독]을 넓게 모아 배터리(LG에너지솔루션·삼성SDI·SK온·천보)·효성중공업·BYD 같은 회사도 들어온다 — 이 회사들만 나온 기사는
# 레이더가 회사 단위로 보지 않아 늘 '없음'이 된다(12-18 '없음' 9건이 모두 배터리 회사). '출입처 밖'으로 따로 세고 판정 수에서 뺀다.
# 'GM'은 한국 기사에서 한국GM(GM 한국사업장)을 가리키는 일이 많아 넣는다
BEAT = {"현대차", "기아", "현대모비스", "현대위아", "HL만도", "한국GM", "GM", "KG모빌리티", "르노코리아", "벤츠", "BMW", "폭스바겐", "혼다",
        "한국타이어", "넥센타이어", "금호타이어", "포스코", "현대제철", "KG스틸", "세아제강", "동국제강", "동국씨엠", "고려아연", "영풍",
        "HD현대일렉트릭", "LS일렉트릭", "대한전선", "LS전선", "LS MnM", "LS엠앤엠", "LS", "두산에너빌리티", "GS", "GS칼텍스",
        "한화솔루션", "OCI", "OCI테라서스", "태광산업", "태광", "동성케미칼", "동성케미컬", "DL케미칼", "LG화학", "롯데케미칼", "금호석유화학",
        "S-OIL", "SK이노베이션", "HD현대오일뱅크", "솔루스첨단소재"}   # 12-20 기자 명시
OUT_OF_BEAT = "출입처 밖"
# 리콜 원보고서 공급사 칸·결함 설명의 한국 부품사 영문 이름 → 대조용 회사 이름(기사 회사 분류는 부품사 이름으로도 붙는다)
SUPPLIERS = [(re.compile(r"SK\s*(?:On|Battery|Innovation)", re.I), "SK온"), (re.compile(r"LG\s*(?:Energy\s*Solution|Chem)", re.I), "LG에너지솔루션"),
             (re.compile(r"Samsung\s*SDI", re.I), "삼성SDI"), (re.compile(r"Hyundai\s*Mobis|\bMobis\b", re.I), "현대모비스"),
             (re.compile(r"\bMando\b", re.I), "HL만도"), (re.compile(r"Hyundai\s*Wia", re.I), "현대위아"), (re.compile(r"Hyundai\s*Transys", re.I), "현대트랜시스"),
             (re.compile(r"Hankook", re.I), "한국타이어"), (re.compile(r"Kumho", re.I), "금호타이어"), (re.compile(r"Nexen", re.I), "넥센타이어"),
             (re.compile(r"LS\s*(?:Cable|Electric)", re.I), "LS"), (re.compile(r"POSCO", re.I), "포스코")]


def suppliers_in(*texts):
    t = " ".join(str(x or "") for x in texts)
    return [name for rx, name in SUPPLIERS if rx.search(t)]
# (concept, Korean headline words, words in radar items — Korean or English)
CONCEPTS = [
    ("소송·판결", r"소송|제소|항소|불복|패소|승소|판결|법원|배상", r"v\. United States|\bIn re\b|lawsuit|complaint|appeal|opinion|court|소송|판결|항소|법원|Sustaining|Remand"),
    # 레이더 쪽 영문 낱말은 단어 경계로: 'quota'가 'quotation'(ASX 'Application for quotation of securities')에, 'subsid'가
    # 'subsidiary'에 걸렸다(10-31: 현대차 인도 관세 분쟁 [단독]이 아라푸라 증권 상장 신청과 묶임). 'Light-Duty·Heavy-Duty' 차량의 duty도
    # 관세가 아니다(같은 날 고친 뒤 그 기사가 EPA 'Tier 4 … Light-Duty and Medium-Duty Vehicles' 의견서와 다시 묶임).
    # 12-18: '가격약속'(덤핑 관세 대신 가격을 올리겠다는 약속)도 무역구제 낱말 — 「[단독] 철강 가격약속 수락 전례 없는 日…13社 전원 퇴짜」가
    # 무역구제 기사로 안 읽혀 나라 거르기를 건너뛰고 미국 송유관 반덤핑 관보와 '가격·열연'으로 '먼저 잡은 후보'가 됐다
    ("관세·무역구제", r"관세|상계|반덤핑|덤핑|무역구제|세이프가드|보조금|가격\s*약속", r"countervail|anti-?dumping|price undertaking|価格約束|"
     r"(?<!light-)(?<!light )(?<!heavy-)(?<!heavy )(?<!medium-)(?<!medium )\bdut(?:y|ies)\b(?!-free)|tariff|subsid(?!iar)|관세|덤핑|쿼터|\bquotas?\b"),
    ("리콜·결함", r"리콜|결함|화재|발화|시정조치", r"recall|defect|fire|리콜|결함"),
    # 11-27: 무상수리·보증 기사 ↔ 국내 무상점검·수리 공지·미국 제조사 통신(서비스 캠페인·보증 연장·수리 지침). '지급보증'·'채무보증'은 아니다
    ("무상수리·보증", r"무상\s*(?:수리|교환|점검)|보증\s*(?:연장|기간|프로그램)|워런티",
     r"무상\s*(?:수리|점검)|warranty|service campaign|product improvement|보증\s*(?:연장|프로그램)|제조사 통신|\bTSB\b"),
    ("특허·상표", r"특허|상표|브랜드|명칭", r"patent|PTAB|trademark|상표|특허"),
    ("지분·합작·거래", r"지분|합작|매각|인수|철수|정리|양도|합병", r"equity|joint venture|disposal|acquisition|exit|transaction|investment in|양도|합병|지분|merger"),
    # 11-27: 「온라인 힘 주는 현대차, 英 아마존서 자동차 판매」의 '온라인'이 '라인'으로 공장·생산이 됐다 — 온라인·오프라인·파이프라인·
    # 가이드라인·헤드라인·데드라인의 '라인'은 생산 라인이 아니다
    ("공장·생산", r"공장|증설|감산|생산|가동|(?<![온프드])라인|투자", r"plant|factory|공장|고용|주생산품|production|capacity"),
    ("수주·입찰", r"수주|낙찰|입찰|공급계약|계약", r"tender|award|bid|입찰|낙찰|supply agreement|contract|offtake"),
    ("건축·증설", r"증설|신설|착공|짓는다|짓기로|신축|증축|새 공장", r"건축허가|신축|증축"),
    ("회생·파산", r"회생|파산|법정관리|부도|워크아웃", r"회생|파산|포괄적 금지명령"),
    ("허가·원전", r"허가|원전|원자력|발전사업|해상풍력|계속운전|원안위", r"허가|원자력|발전사업|해상풍력|계속운전|원안의결|심의"),
    # 11-09: 영문 회사 이름 끝의 Ltd.가 법인 설립으로 잡혔다(LS전선 누리이음 자회사 [단독] ↔ 노동위 'LS Cable & System Ltd.' 재심 사건).
    # 영국 법인 등기 항목은 글에 '법인 설립 Companies House'가 있어 LIMITED·LTD 없이도 맞는다.
    ("법인 설립", r"법인|현지법인|자회사|설립", r"법인 설립|incorporat|Companies House"),
    # 11-04: 「주주가치 높인다며 산 자사주…KG스틸, 임직원 보상에 쓴다」가 자기주식 처분 결정과 '자사주' 한 낱말만 겹쳐 '같은 회사 항목만'이었다
    ("자사주·주주환원", r"자사주|자기주식|주주환원|주식\s*소각|주주가치", r"자기주식|자사주|treasury|share buyback|소각"),
    ("인력·고용", r"인력|감원|희망퇴직|구조조정|채용|고용|직원|인원|감축", r"국민연금 가입자|인력 감소|인력 증가|취득|상실"),
    ("가동·중단", r"가동|중단|셧다운|정지|휴업|멈춰|멈춘|재가동|조업", r"가동 중단|멈춤|재가동|새 배출구|배출구"),
    ("입법·규제", r"법안|입법|개정안|국회|규제|시행령|입법예고", r"법률안|개정안|입법예고|bill|regulation|rule"),
    ("보육·복지", r"어린이집|보육|직장", r"nursery|child ?care|daycare|어린이집"),
    # 12-06 운영: 중노위 SK이노베이션 등 7개사 2차 조정(12-03) 다음 날 「[단독] SK이노, 연말 격려금 200% 쏜다…임금교섭 타결」 — 노동위 조정 항목과 이을 낱말이 없었다
    ("노사·쟁의", r"임금\s*교섭|임단협|단체\s*교섭|노조|노사|파업|쟁의|타결|잠정\s*합의|격려금|성과급", r"노동쟁의|조정\s*신청|조정\s*회의|쟁의|교섭|노조|파업|부당노동행위"),
    # 굴뚝 배출허용기준 초과(실시간 측정값) ↔ 대기오염·배출 기사
    ("대기 배출", r"배출|대기오염|오염물질|미세먼지|질소산화물|황산화물|굴뚝|TMS", r"배출허용기준|대기 배출|질소산화물|황산화물"),
    ("가격", r"가격|값|인상|인하", r"MSRP|price|\$\s?\d|가격"),
    ("배터리", r"배터리|셀|전지", r"battery|cell|배터리"),
    # 레이더 쪽은 차량 항목(EPA 연비 인증·VIN 새 모델명·국내 연비 신고)의 낱말만: 맨 'EPA'·'range'는 EPA 규제 의견서·영문 공시에도 나온다
    # (10-30: 머니투데이 '[단독]현대차 미래항공·새만금 사업 가속..신차로 본업 경쟁력↑'이 'EPA 의견서 Tier 4 Phase-in'과 묶였다).
    ("신차·인증", r"신차|출시|투입|연식|연비|인증|주행거리|부분변경|신형|트림", r"연비|새 모델|model year|주행거리|1회 충전|연식"),
]
# 판결 기사(패소·승소 등)는 판결 항목만 같은 사건으로 센다. 같은 회사의 다른 소송 접수는 다른 사건번호일 수 있다
# (10-28: 포스코 패소 기사 = 국제무역법원 24-00006 판결(Slip Op. 26-131), 레이더가 먼저 본 것은 1:26-cv-04229 접수).
RULING_TITLE = re.compile(r"패소|승소|판결|기각|인용|선고")
RULING_ITEM = re.compile(r"\bopinion\b|Sustain|Remand|Affirm|Revers|holding|판결|결정 유지|환송", re.I)
# 11-27: 새 소송 기사(「'현대차 투자' 美 배터리사, … 韓 배터리사에 특허 소송」)가 이미 끝난 판결 항목(「현대차 아산공장 기름유출 사고…대법,
# 회사·직원 벌금형 확정」)과 '법원' 한 낱말로 소송·판결이 됐다. 판결·항소 낱말 없는 새 소송 기사는 끝난 판결 항목과 소송·판결로 잇지 않는다.
APPEAL_TITLE = re.compile(r"항소|상고|불복|재심|이의")
DONE_RULING_ITEM = re.compile(RULING_ITEM.pattern + r"|벌금형|형\s*확정|판결\s*확정|선고|대법원?\s*[,·]?", re.I)
# 출입 업종에서 너무 흔한 사건 낱말: 이것 하나만 겹치면 같은 사건 근거로 약하다(10-28 첫 실행: '배터리'·'공장'만 겹친 오탐 2건).
# '신차·인증'도 약하다: 현대차·기아는 새 모델·연식 항목이 늘 있어서, 모델명·EPA 같은 낱말이 함께 겹쳐야 같은 사건으로 본다(10-30).
# '특허·상표'도 약하다: 현대차·기아는 미국 'Schedule A' 상표 위조품 소송이 늘 있어, 상표 기사마다 묶였다
# (10-31: 쿠키뉴스 'E-pit 상표권 현대엔지니어링 이전' [단독] ↔ Hyundai Motor Company v. The Partnerships … Schedule A). 상표명·특허 이름 같은 낱말이 함께 겹쳐야 한다.
WEAK_CONCEPTS = {"공장·생산", "배터리", "가격", "신차·인증", "특허·상표"}
# 11-08 정확도: 30일 '먼저 잡은 후보' 11건을 열어 보니 4~5건이 엉뚱한 연결이었다 — 사건 개념 하나만 겹친 긴 영문 공시
# (Aptiv 10-Q ↔ 제네시스PE GS건설 지분, Verisk 10-Q ↔ 현대차 중노위 소송, EMAT S-1 ↔ 포스코인터 인니 법인)와 다른 소송
# (POSCO v. United States ↔ 포스코인터 러시아 강제집행). 이제 '먼저'는 ① 같은 사건 낱말(지명 빼고)·한·영 대응 품목·쟁점·판결↔판결이
# 하나 이상 겹치거나 ② 사건 개념 점수(강 2·약 1)가 3 이상일 때만이다. 한·영 대응이 있어야 미국 관보(영문)와 한국 기사(강관·후판)가 이어진다.
SPECIFICS = [("강관", r"강관", r"\bpipe|tube|tubular"), ("후판", r"후판", r"\bplate\b|cut-to-length"), ("열연", r"열연|열간\s*압연", r"hot-rolled"),
             ("냉연", r"냉연|냉간\s*압연", r"cold-rolled"), ("도금강판", r"도금", r"corrosion-resistant|galvaniz"), ("석도강판", r"석도", r"tin mill"),
             ("변압기", r"변압기", r"transformer"), ("철근", r"철근", r"rebar|reinforcing bar"), ("선재", r"선재", r"wire rod"),
             ("스테인리스", r"스테인리스", r"stainless"), ("전선", r"전선|케이블", r"\bcable|\bwire\b"), ("타이어", r"타이어", r"\btires?\b"),
             ("탄소배출권", r"탄소배출권|배출권", r"\bKAUs?\b|K-?ETS|emission (?:permit|allowance)"), ("전기요금", r"전기요금|전력요금", r"electricity"),
             ("특별시장상황", r"특별시장상황|PMS", r"particular market situation"),
             ("비스페놀A", r"BPA|비스페놀", r"\bBPA\b|비스페놀|bisphenol"),
             # 11-11 기자 기사 대조: 「금호석유화학, 특수가스 자회사 흡수합병 마무리」(11-11)가 전날 DART '합병등종료보고서(합병)' 단서와
             # '합병' 개념 하나만 겹쳐 '같은 회사 항목만'이었다. 합병을 끝냈다는 기사 ↔ 합병 종료 보고서는 같은 사건.
             ("합병 종료", r"합병.{0,12}(?:마무리|완료|종료|마쳐|마친|매듭)", r"합병등\s*종료\s*보고서|합병\s*종료"),
             # 11-27: 「[단독] 제네시스, 엔진오일 6회 무상교환이라더니…」 ↔ 미국 제조사 통신 26-EM-019G 'higher-than-expected engine oil consumption'
             ("엔진오일", r"엔진\s*오일|오일\s*소모", r"engine oil|oil consumption|엔진\s*오일"),
             # 12-06: 우회수출 판정 기사 ↔ 미국 관보 'Circumvention' 결정(같은 사건 쟁점)
             ("우회수출", r"우회\s*(?:수출|덤핑|판정|조사|수입)", r"circumvent|우회\s*(?:수출|덤핑|판정|조사)"),
             # 12-07: 미국 로비 공개(LDA) 항목 — '로비'는 흔한 낱말(건물 로비)이라 빼 두었고, 미국 대관 로비는 신고 종류·쟁점(영문)으로 잇는다
             ("로비 등록", r"로비\s*(?:등록|계약|업체|회사|법인|주체|자금|비용|지출)|로비스트", r"LD-[12]\b|lobbying disclosure|로비 공개\(LDA\)"),
             ("커넥티드카", r"커넥티드\s*카", r"connected vehicle"),
             # 12-07: 「[단독] LG화학, 英 PVC 반덤핑 조사에 뿔났다…」(12-04) ↔ 11-27 영국 TRA 공개기록 LG화학 제출 문서(Suspension Polyvinyl Chloride)
             ("PVC", r"PVC|폴리염화비닐", r"\bPVC\b|polyvinyl chloride"), ("폴리실리콘", r"폴리실리콘", r"polysilicon"),
             # 12-18: 「[단독]현대스틸·휴스틸·넥스틸...美, 한국산 송유관 반덤핑 관세 0%→...」(12-16 23:34)가 34분 앞 미국 관보 'Welded Line Pipe'
             # 최종이 아니라 무역협회 DB '스탠다드 강관'(536시간 앞)에 붙었다 — 송유관(라인파이프)은 강관 안의 다른 품목
             ("송유관", r"송유관|라인\s*파이프", r"line pipe"),
             # 12-18 주요 소송 추적: 「[단독] … 현대차 美 도난 소송, 내달 8일 대법원 심의」(12-17) ↔ 대법원 26-661 회의 배정(12-16 기록) — 쟁점(도난)과
             # 법원(대법원 상고)이 둘 다 겹쳐야 같은 사건. 국내 대법원 기사는 '도난'이 없으면 낱말 하나라 잇지 않는다
             ("차량 도난", r"도난|절도", r"\btheft|\bstolen|도난"), ("대법원 상고", r"대법원|상고", r"Supreme Court|certiorari"),
             # 12-23 운영: 「[단독]현대차, 인도 텔랑가나주에 165만m² 규모 부지 확보」(thetracker 12-23 06:24)가 17시간 앞 인도 법인 NSE 공시(A,
             # 'Allotment of Land to Wholly Owned Subsidiary … Telangana Industrial Infrastructure Corporation')와 낱말이 안 겹쳐 '같은 회사 항목만'이었다.
             # 영문 공시의 땅 배정·해외 지명을 한국어 기사 낱말과 잇는다(레이더 쪽은 영문만 — 국내 건축허가 글의 '부지'와 잇지 않게, 맨 'land'는
# 상표 지정상품 'land vehicles'·'Land Rover'에 걸려 뺌)
             ("부지", r"부지|토지|용지", r"allotment of land|\bland\s+(?:parcel|allotment|acquisition|lease|purchase)|\bacres?\b|plots? of land"),
             ("텔랑가나", r"텔랑가나", r"Telangana"), ("타밀나두", r"타밀\s*나두", r"Tamil\s*Nadu"), ("첸나이", r"첸나이", r"Chennai"),
             ("푸네", r"푸네", r"\bPune\b"), ("마하라슈트라", r"마하라슈트라", r"Maharashtra"), ("자히라바드", r"자히라바드", r"Zaheerabad")]   # 레이더 쪽은 영문만(국내 문서의 '대법원' 낱말과 잇지 않게)
SPECIFIC_RX = [(name, re.compile(ko), re.compile(en, re.I)) for name, ko, en in SPECIFICS]
# 12-18: 해외 특허 공개(EPO) 기억 글은 머리에 '특허 공개 patent'를 붙여 두어 특허 기사 제목의 '특허'·'공개'가 늘 겹쳤다. 특허 기사는 같은 기술
# 낱말(한·영 대응)이 겹칠 때만 잇는다 — 「[단독] 기아차, 주차 중 화재 감지하면 차량 스스로 대피하는 기술 특허」(12-08)가 EP '배터리 소화 시스템
# (BATTERY FIRE SUPPRESSION)'과 '화재(리콜·결함)·특허'로 '먼저 잡은 후보'가 됐다(화재 감지 ≠ 소화). 특허 항목에만 쓰는 기술 낱말 짝
PATENT_GENERIC = {"특허", "공개", "출원", "기술", "patent", "신소재", "차세대", "차량", "장치", "방법", "시스템"}
PATENT_TECH = [("태양전지", r"태양\s*전지|태양광\s*(?:셀|모듈)|페로브스카이트", r"solar cell|photovoltaic|perovskite"),
               ("페로브스카이트", r"페로브스카이트", r"perovskite"), ("전고체", r"전고체", r"solid[- ]state|all[- ]solid"),
               ("열폭주", r"열\s*폭주", r"thermal runaway"),
               ("소화", r"소화\s*(?:시스템|장치|약제|설비)|화재\s*(?:진압|억제)", r"fire[- ]?(?:suppress|extinguish)|extinguish"),
               ("전력반도체", r"전력\s*반도체|SiC|탄화규소|실리콘\s*카바이드", r"power semiconductor|silicon carbide|\bSiC\b"),
               ("수전해", r"수전해", r"electroly[sz]"), ("액화수소", r"액화\s*수소", r"liquid hydrogen"), ("라이다", r"라이다", r"\blidar\b"),
               ("무선충전", r"무선\s*충전", r"wireless (?:charg|power)"), ("배터리 교체", r"배터리\s*(?:교체|스와핑)", r"battery (?:swap|exchang)"),
               ("로봇", r"로봇", r"\brobot"), ("작업 계획", r"작업\s*(?:계획|마다)|행동\s*계획|태스크|타스크", r"\btask|타스크|태스크|작업\s*계획"), ("자율주행", r"자율\s*주행", r"autonomous|self-driving"), ("수소", r"수소(?!화)", r"hydrogen")]
PATENT_TECH_RX = [(n, re.compile(k), re.compile(e, re.I)) for n, k, e in PATENT_TECH]
PATENT_TECH_NAMES = {n for n, _, _ in PATENT_TECH}
# 회사 이름 속 품목 낱말은 사건 낱말이 아니다(11-09: 기사 'LS전선'의 전선 ↔ 항목 'LS Cable & System'의 cable로 '먼저'가 됨).
# 기사 쪽은 그 기사의 회사 이름을 지운 제목, 항목 쪽은 아래 영문 회사 이름을 지운 글로 품목을 맞춘다.
EN_COMPANY = re.compile(r"LS\s*Cable(?:\s*&\s*System)?|Taihan\s*Cable|(?:Kumho|Hankook|Nexen)\s*Tires?", re.I)
NOT_COMPANY = [("제네시스", re.compile(r"제네시스\s*(?:PE|프라이빗|자산운용|랩)"))]   # 사모펀드 제네시스PE는 제네시스(현대차) 아님
# 11-27: '자동차'는 현대차·기아 항목 거의 모두에 든다('현대자동차(주)'·'자동차용') — 영국 아마존 판매 기사가 공장등록 항목과 이 낱말로 이어졌다
GENERIC_WORDS = {"공장", "배터리", "미국", "생산", "가격", "투자", "계약", "중국", "한국", "글로벌", "사업", "신규", "자동차",
                 # 11-30: 「[단독분석] 철강 4사 AI 전환 투자」 ↔ 미국 상장사 ROZE AI F-1/A(회사 이름 'AI')가 '먼저 잡은 후보'로 떴다
                 "AI", "전환",
                 # 12-06: '로비'는 국내 항목(노조 성명·회의록)에선 건물 로비(농성)가 대부분 — 대관 로비 기사와 잇는 근거가 못 된다
                 "로비",
                 # 12-12: '전기차'는 현대차·기아 무상수리·연비·인증 항목 대부분에 든다 — 「[단독] 현대차, BYD 배터리까지 뜯어본다…정의선의 中
                 # 전기차 승부수」(12-10)가 12-01 무상수리 공지 '아이오닉6 등 4차종 무선충전 유닛'과 '배터리·전기차'로 '먼저 잡은 후보'가 됐다
                 "전기차",
                 # 12-18: '투쟁'은 노조 성명·보도자료 거의 모두에 든다 — 「[단독] 현대차 노조, 사내 방송국 '타격' 투쟁…」(12-15)이 40일 앞
                 # 금속노조 '금속노동자대회 취재요청'과 '노사·쟁의·투쟁'으로 '먼저 잡은 후보'가 됐다
                 "투쟁",
                 # 12-24: '의무'는 공시 머리말('의무공시'·'신고의무')에 늘 든다 — 「[단독] 한화솔루션 여수공장, 대기오염물질 자가측정 의무 또
                 # 위반해 과...」(12-23)가 12일 앞 여천NCC 영업양수 공시(한화솔루션이 거래 상대)와 '공장·생산·의무'로 '먼저 잡은 후보'가 됐다
                 "의무"}


def distinctive_number(raw):
    """둥글지 않은 숫자(세율 3.55%·금액 969억)만 — 25%·1000억처럼 흔한 둥근 수는 다른 사실과도 겹친다."""
    got = numbers_in(raw)
    if not got:
        return False
    v, unit = got[0][0], got[0][1]
    return (v % 5 != 0) if unit == "%" else (v % 100 != 0)


def has_word(w, text):
    """기사 제목 낱말이 항목 글에 있는지 — 로마자 낱말은 낱말 경계로(11-30: 'AI' ↔ 'MAIN'·'AIRBAG'), 한글은 그대로 포함.
    12-06: 숫자로 시작하는 낱말('0원'·'6년')은 앞에 숫자가 붙으면 다른 수다 — 「[단독] 현대모비스, 6년 베팅한 英 '엔비직스' 법정관리…
    '장부가 969억→0원 위기'」가 자사주 처분 공시 글의 '353,000원'·'2026년'과 '0원·6년'으로 '먼저 잡은 후보'가 됐다."""
    if re.fullmatch(r"[A-Za-z0-9]+", w):
        return re.search(r"(?<![A-Za-z0-9])" + re.escape(w) + r"(?![A-Za-z0-9])", str(text or "")) is not None
    if w[:1].isdigit():
        return re.search(r"(?<![0-9.,])" + re.escape(w), str(text or "")) is not None
    return w in str(text or "")
# 장소가 있는 항목(건축허가·굴뚝·지자체 공고·국민연금 현장·공장등록·지방의회·미국 주 환경·OSHA)은 기사 제목에 같은 지역 이름이
# 있어야 사건 대조에 넣는다. 11-04 기자 기사 대조: 구미 진평동 공장 건축허가가 'LS전선·LS마린솔루션, 504MW 태안해상풍력 해저케이블
# 일정 확보'와, 광양 태인동 공장 건축허가가 'OCI그룹, 반도체소재사업본부·AX조직 신설'과 '허가·건축·신설' 낱말만으로 묶였다.
# 기사 제목에 지역 이름이 없으면(예: '포스코 2열연') 놓칠 수 있다 — 정확도를 우선한다(같은 회사 항목으로는 남는다).
PLACE_SOURCES = {"kr-building", "kr-stacks", "kr-local", "kr-workforce", "kr-official", "council-minutes", "us-state-env", "us-osha"}
# 흔한 낱말과 겹치는 지명(예산·음성·상주·장성)은 뺐다
KR_PLACES = ["포항", "광양", "당진", "울산", "울주", "온산", "여수", "대산", "서산", "아산", "천안", "화성", "평택", "광명", "광주", "구미",
             "김천", "영천", "경주", "창원", "김해", "양산", "거제", "통영", "사천", "진주", "부산", "인천", "시흥", "안산", "김포", "파주",
             "이천", "여주", "용인", "안성", "오산", "청주", "충주", "제천", "진천", "군산", "익산", "전주", "완주", "순천", "목포", "나주",
             "함평", "영암", "해남", "무안", "곡성", "고흥", "보성", "담양", "봉화", "석포", "태안", "서천", "보령", "대전", "세종", "원주",
             "춘천", "강릉", "동해", "삼척"]
US_PLACES = [("조지아", r"Georgia|조지아"), ("앨라배마", r"Alabama|앨라배마"), ("루이지애나", r"Louisiana|루이지애나"), ("테네시", r"Tennessee|테네시"),
             ("텍사스", r"Texas|텍사스"), ("캘리포니아", r"California|캘리포니아"), ("오하이오", r"Ohio|오하이오"), ("미시간", r"Michigan|미시간"),
             ("인디애나", r"Indiana|인디애나"), ("켄터키", r"Kentucky|켄터키"), ("사우스캐롤라이나", r"South Carolina|사우스캐롤라이나"),
             ("노스캐롤라이나", r"North Carolina|노스캐롤라이나"), ("애리조나", r"Arizona|애리조나"), ("일리노이", r"Illinois|일리노이"),
             ("펜실베이니아", r"Pennsylvania|펜실베이니아"), ("미시시피", r"Mississippi|미시시피"), ("버지니아", r"(?<!West )Virginia|(?<!웨스트)버지니아")]
US_PLACE_RX = [(name, re.compile(rx, re.I)) for name, rx in US_PLACES]
US_STATE_NAMES = {name for name, _ in US_PLACES}
US_STATE_SOURCES = {"us-state-env", "us-osha"}
US_TITLE = re.compile(r"美|미국")
PLACE_WORDS = set(KR_PLACES) | {name for name, _ in US_PLACES}   # 지명만 겹친 것은 같은 사건 낱말로 치지 않는다(11-08)
# 11-21 역추적 '먼저 잡은 후보' 4건 중 2건이 엉뚱한 연결:
#  ① 「[단독] AI發 변압기 수요 급증…효성중공업, 中 공장 연산 250대로」 ↔ 10-26 공장등록 '효성중공업(주) 팔용공장 변압기'(창원) — 해외 공장 기사 ↔ 국내 공장 항목
#  ② 「[단독] 포스코, 카자흐서 2500만달러 중재판정 집행 항소 기각」 ↔ 'POSCO v. United States opinion'(미국 국제무역법원) — 다른 나라·중재 사건 ↔ 미국 관세 소송 판결
# 제목이 해외 공장·법인 기사면 국내 장소 원천(공장등록·건축허가·굴뚝·지자체·국민연금·지방의회)과 잇지 않는다.
# 판결끼리 연결은 제목이 중재 사건이면 항목에도 중재가, 제목에 미국 밖 나라가 있으면(미국 없이) 미국 법원 항목이 아니어야 센다.
DOMESTIC_SOURCES = {"kr-building", "kr-stacks", "kr-local", "kr-workforce", "kr-official", "council-minutes", "kr-free-repair"}
FOREIGN = r"(?:中|중국|美|미국|日|일본|印|인도(?!네)|베트남|인니|인도네시아|카자흐\w*|러시아|브라질|멕시코|캐나다|호주|유럽|EU|英|영국|독일|폴란드|헝가리|체코|슬로바키아|튀르키예|터키|사우디|UAE|태국|말레이시아|필리핀|인도|북미|남미|중남미)"
# 12-12 역추적: 「[단독]현대차, 인도 텔랑가나 연구센터 착공...1조2000억 투자」(나라와 시설 사이에 주 이름)가 11-22 충북 옥천 건축허가와,
# 「[단독] 제네시스 '메이드 인 인디아' 가속…첸나이 생산 앞두고 韓실무통 파견」(도시 이름만)이 12-01 금속노조 결의대회 성명('파견')과
# '먼저 잡은 후보'가 됐다 — 나라 뒤 지명 한 낱말·연구시설·착공·준공도 해외 시설로, 출입처 해외 공장 도시 이름 뒤 생산·공장도 해외로 본다.
# 사이 낱말이 조사로 끝나거나 수출·관세·시장 같은 말이면('美 관세에 공장'·'美 수출 공장') 국내 공장 기사일 수 있어 뺀다
FOREIGN_CITY = r"(?:첸나이|아난타푸르|텔랑가나|푸네|몬테레이|누에보레온|이즈미트|노쇼비체|질리나|피라시카바|칼루가|엘라벨|서배너)"
FOREIGN_SITE = re.compile(r"(?:" + FOREIGN + r"|인디아)\s*(?:(?!수출|수입|관세|시장|대응|겨냥|전용|수요|정부|공략)[가-힣]{1,7}[가-힣](?<![에로의은는이가을를과와도])\s*(?:주\s*)?)?(?:현지\s*)?(?:공장|법인|사업장|생산\s*기지|라인|연구\s*(?:소|센터)|R&D\s*센터|착공|준공)"
                          r"|(?:현지|해외)\s*(?:공장|법인|생산)|" + FOREIGN_CITY + r"\s*(?:공장|법인|생산|연구\s*(?:소|센터)|착공|준공)")
# 해외 시설 기사와 잇지 않는 국내 원천 — 장소 원천에 더해 국내 노조 성명·노동위 회의(12-12)
FOREIGN_SKIP = DOMESTIC_SOURCES | {"union-notices", "kr-labor"}
NON_US_COUNTRY = re.compile(r"中|중국|日|일본|印|인도(?!네)|베트남|인니|인도네시아|카자흐|러시아|브라질|멕시코|캐나다|호주|유럽|EU|英|영국|독일|폴란드|튀르키예|터키|사우디|UAE|태국|말레이시아")
US_WORD = re.compile(r"美|미국|연방|국제무역법원|CIT|ITC|상무부")
# 해외 발주처 낙찰(TED·영국·세계은행·바레인·대만) 항목은 기사 제목이 해외 사업일 때만 잇는다(11-21 기자 기사 대조: 「LS전선, 한전 '화원-안좌'
# 해저케이블 2차 증설 수주」가 10-29 EU TED 'Energinet(덴마크) 220 kV Submarine cable' 낙찰과 수주·입찰·전선 낱말로 '먼저 잡은 후보'가 됐다 — 국내 한전 사업)
AWARD_SOURCES = {"overseas-awards"}
# 12-23 운영: 「[단독] '불량 엔진 부품' 의혹…시민단체, 정의선 회장 또 고발」(세계일보 12-22, 협력사 부품 '라벨갈이' 고발 후속)이
# 12-16 국내 무상수리 공지 'K5 1.6T 엔진 제어장치(ECU) … 작동불량'과 '불량·엔진' 두 낱말로 '먼저 잡은 후보'가 됐다(즉시 알림 뒤
# 150시간이라는 줄까지 붙음). 무상수리 공지·리콜·제조사 통신은 기사 제목이 고장·수리·리콜 기사일 때만 잇고, 고발·의혹·수사 기사는
# 제목에 리콜·결함·무상수리 낱말이 있을 때만 잇는다
REPAIR_SOURCES = {"kr-free-repair", "us-recalls", "us-tsbs"}
REPAIR_TITLE = re.compile(r"불량|고장|결함|리콜|무상|수리|교환|점검|보증|워런티|경고등|화재|누유|누수|소모")
COMPLAINT_TITLE = re.compile(r"고발|고소|의혹|수사|압수\s*수색|기소")
ABROAD = re.compile(FOREIGN + r"|덴마크|네덜란드|스웨덴|노르웨이|핀란드|벨기에|프랑스|이탈리아|스페인|포르투갈|아일랜드|그리스|루마니아|불가리아|"
                    r"크로아티아|에스토니아|라트비아|리투아니아|대만|바레인|쿠웨이트|카타르|오만|이집트|모로코|남아공|칠레|페루|콜롬비아|아르헨티나|"
                    r"뉴질랜드|싱가포르|방글라데시|파키스탄|해외|유럽|중동|북해|발트해|세계은행")
DOMESTIC_BUYER = re.compile(r"한전|한국전력|국내|발전사|한수원|LH|국가철도|조달청")
PLANT_TITLE = re.compile(r"공장|(?<![온프드])라인|설비|증설|착공|준공|가동|부지|짓는|짓기|신설")
# 12-06: 무역구제 기사 ↔ 다른 나라 무역구제 항목. 「[단독] LG화학, 英 PVC 반덤핑 조사에 뿔났다… "멕시코 단일기업 기준 부당"」(영국 조사)이
# 11-27 일본 재무성 확정 관세 공고와 '반덤핑' 낱말로 '먼저 잡은 후보'가 됐다. 제목에 나라가 있고, 항목의 나라(감시 원천의 나라 + 항목 글에
# 나온 나라 — 미국 관보의 'Vietnam' 우회수출처럼 원산지·우회국도 센다)와 하나도 안 겹치면 같은 회사 항목으로만 센다. 제목에 나라가 없거나
# 국내 무역위 품목 항목은 그대로 둔다(국내 조사 기사는 원산지 나라만 쓰기 때문).
# 12-18: 미국 안에서만 나오는 감시(로비 공개·의견서·리콜·EPA·OSHA·주 정부) 항목도 나라 '미국'으로 거른다 — 「[단독] 철강 가격약속 수락 전례 없는 日…」이
# 미국 관보 셋(#2077·#2079·#2081)을 걸러 내자 이번엔 미국 로비 공개(LDA) POSCO AMERICA 분기 보고와 이어졌다
US_ONLY_SOURCES = {"us-lobbying", "us-comments", "us-recalls", "us-tsbs", "us-epa", "us-osha", "us-state-env"}
TRADE_SOURCE_COUNTRY = {"trade-remedy": "미국", "us-litigation": "미국", "jp-trade-remedy": "일본", "eu-trade-defence": "EU",
                        "uk-trade-notices": "영국", "th-trade-remedy": "태국"}
TRADE_COUNTRIES = [
    ("미국", r"美|미국|(?<!中)(?<!中\s)(?<!중국)(?<!중국\s)상무부|국제무역(?:위원회|법원)|(?<![A-Za-z])ITC(?![A-Za-z])|관세국경보호청",
     r"미국|United States|U\.S\.|USITC|Department of Commerce|米国"),
    ("일본", r"(?<!\d)日|일본|재무성|경제산업성", r"일본|日本|Japan|財務省"),
    ("EU", r"(?<![A-Za-z])EU(?![A-Za-z])|유럽|집행위", r"(?<![A-Za-z])EU(?![A-Za-z])|유럽|European|欧州"),
    ("영국", r"英|영국|무역구제청|(?<![A-Za-z])TRA(?![A-Za-z])", r"영국|United Kingdom|(?<![A-Za-z])UK(?![A-Za-z])|Trade Remedies Authority|英国"),
    ("태국", r"泰|태국", r"태국|Thailand"),
    ("인도", r"印|인도(?!네|양)", r"인도(?!네|양)|India(?!n Ocean)|インド"),
    ("호주", r"濠|豪|호주", r"호주|Australia|豪州|オーストラリア"),
    ("캐나다", r"加|캐나다", r"캐나다|Canada|カナダ"),
    ("중국", r"中(?!\s*$)|중국", r"중국|China|中国|中華人民共和国"),
    ("베트남", r"越|베트남", r"베트남|Vietnam|Viet Nam|ベトナム"),
    ("인도네시아", r"인니|인도네시아", r"인도네시아|Indonesia|インドネシア"),
    ("말레이시아", r"말레이시아", r"말레이시아|Malaysia|マレーシア"),
    ("대만", r"台|대만", r"대만|Taiwan|台湾"),
    ("튀르키예", r"튀르키예|터키", r"튀르키예|터키|T[üu]rkiye|Turkey"),
    ("브라질", r"브라질", r"브라질|Brazil|ブラジル"),
    ("멕시코", r"멕시코", r"멕시코|Mexico|メキシコ"),
]
TRADE_COUNTRIES = [(n, re.compile(t), re.compile(i)) for n, t, i in TRADE_COUNTRIES]
TRADE_NAMES = {n for n, _, _ in TRADE_COUNTRIES}
# 12-07: 무역구제 기사의 철강 품목과 항목 품목이 다르면(열연 기사 ↔ 냉연 재심 항목) 같은 사건이 아니다 — 「[단독]포스코·현대제철, 美 열연강판
# 반덤핑·상계관세 재심…」(12-02)이 11-23 무역협회 DB '미국 상계관세 냉간압연강판 재심 예비판정'과 '관세·무역구제·재심'으로 '먼저 잡은 후보'가 됐다
STEEL_PRODUCTS = {"강관", "후판", "열연", "냉연", "도금강판", "석도강판", "철근", "선재", "스테인리스", "송유관"}


def steel_products(text, korean=True):
    """글 속 철강 품목(SPECIFICS 이름) — korean=False면 영문 낱말로도 찾는다(항목 글)."""
    return {name for name, ko, en in SPECIFIC_RX if name in STEEL_PRODUCTS and (ko.search(text or "") or (not korean and en.search(text or "")))}


def trade_countries(title):
    return {n for n, t, _ in TRADE_COUNTRIES if t.search(title)}


# 12-18: 미국 상무부 관보 제목 꼴('… From the Republic of Korea: Final Results …') — 어느 감시에서 왔든(단독 후보 심사·공개 원자료 단서)
# 미국 무역구제 문서다. 「[단독] 철강 가격약속 수락 전례 없는 日…」이 단독 후보 심사 줄의 미국 열연 상계관세 예비 판정 제목과
# '관세·무역구제·열연'으로 '먼저 잡은 후보'가 됐다(나라 거르기가 무역구제 감시·미국 관보 단서에만 걸려 있었다). EU 관보는 'originating in' 꼴
US_NOTICE = re.compile(r"\bFrom (?:the Republic of |South )?Korea\b[^:\n]{0,80}:\s*(?:Final|Preliminary|Initiation|Amended|Notice|Continuation|"
                       r"Rescission|Antidumping|Countervailing|Affirmative|Negative|Postponement|Extension|Correction|Partial|Termination|Revocation)")


def trade_item_countries(m):
    # 12-07: 무역구제 감시(trade-remedy) 묶음엔 미국 관보 말고도 영국 TRA 공개기록·대만·인도 목록·무역협회 DB 이벤트가 든다 — 원천 기본값
    # '미국'을 다 붙이면 영국 TRA 열연 후판 문서가 「美 열연강판 덤핑마진율」 기사와 '먼저 잡은 후보'가 됐다. 이벤트 나라(own)가 있으면 그것을 쓴다
    own = m["own"] if "own" in m else TRADE_SOURCE_COUNTRY.get(m["source"]) or ("미국" if m["source"] in US_ONLY_SOURCES else None)
    return (({own} if own else set()) | {n for n, _, i in TRADE_COUNTRIES if i.search(m["text"])}
            | ({"미국"} if US_NOTICE.search(m["text"]) else set()))


US_COURT_ITEM = re.compile(r"v\.\s*United States|United States v\.|Court of International Trade|국제무역법원|연방(?:순회)?항소법원|Federal Circuit", re.I)


# 기사 종류(제목 낱말, 첫 일치) — 레이더가 놓친 기사를 어떤 원천으로 메울지 보려고 묶는다. 순서가 판정 순서다
# ('금호타이어, 롯데카드와 제휴카드 출시'는 계약이 아니라 제품·마케팅, '대미 타이어 수출 25% 감소…관세 복병'은 통계·시장).
KINDS = [("실적", r"영업익|영업이익|매출|순이익|순손실|실적|흑자|적자|어닝"), ("인사·조직", r"사장|회장|대표이사|임원|인사|선임|승진|조직|본부|영입|CEO"),
         ("노사·안전", r"노조|파업|임단협|교섭|노사|사망|사고|산재|중대재해"),
         # 11-04 첫 화면: '고려아연 자사주 공개매수 손배소'가 '공개'로, '동국제강, 하나카드와 맞손'이 '카드'로 제품·마케팅에 들어갔다
         ("논란·법적", r"불법|위반|논란|의혹|소송|손배|제소|항소|판결|승소|패소|법원|명령|검찰|과징금|제재|리콜|결함"),
         ("자본·지배구조", r"자사주|배당|지분|유상증자|주주|공개매수|인수|매각|경영권"),
         ("제품·마케팅", r"출시|할인|프로모션|신차|사전예약|시승|세일|캠페인"),
         ("투자·공장", r"공장|투자|증설|착공|준공|(?<![온프드])라인|짓는다|부지|설비|가동"),
         ("수주·계약", r"수주|계약|공급|MOU|협약|제휴|합작|파트너|낙찰|맞손|협력|턴키"),
         ("통계·시장", r"수출|수입|재고|판매량|판매|점유율|생산량|가격|시황|감소|증가|최저|최고"),
         ("정책·통상", r"관세|규제|법안|보조금|정부|무역|통상|정책")]
KIND_RX = [(k, re.compile(rx)) for k, rx in KINDS]


def kind_of(title):
    return next((k for k, rx in KIND_RX if rx.search(title or "")), "기타")


def places_in(text):
    t = str(text or "")
    return {p for p in KR_PLACES if p in t} | {name for name, rx in US_PLACE_RX if rx.search(t)}
STOP = {"단독", "기자", "업계", "관계자", "국내", "최대", "최초", "올해", "내년", "전략", "본격", "사업", "추진", "확대", "주목", "위해",
        "이유", "속도", "결국", "다시", "직접", "모두", "현대", "그룹",
        # 12-06: 「[단독] 현대차, 美 워싱턴 로비 등록 주체 추가…대응 나서」가 노조 성명(「…교섭에 나서라」·'로비 농성')과 '나서·로비'로
        # '먼저 잡은 후보'가 됐다 — 동사 조각은 사건 낱말이 아니다
        "나서", "나선", "나선다", "나섰다", "나설", "나서나",
        # 12-22: 연예 기사 「[단독] 싸이커스 "무대 끝나고 숨이 차야 우리답죠…KGMA 대상 받는 날...」(기보도 색인 회사 GM·기아)이 11-30 국내 특허
        # '이동식 충전 서비스를 제공받는 충전 대상 차량…'과 '대상·받는' 두 낱말로 '먼저 잡은 후보'가 됐다 — 흔한 낱말·동사 조각이다
        "대상", "받는", "받은", "받아", "받을", "받고", "받았다"}


def canon(name):
    n = re.sub(r"\(.*?\)", "", str(name or "")).strip()
    return GROUP.get(str(name or "").strip(), GROUP.get(n, n))


def parse_time(v):
    v = str(v or "").strip()
    if not v:
        return None
    try:
        if re.fullmatch(r"\d{8}", v):
            return dt.datetime(int(v[:4]), int(v[4:6]), int(v[6:8]), tzinfo=KST)
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
            return dt.datetime.fromisoformat(v).replace(tzinfo=KST)
        t = dt.datetime.fromisoformat(v.replace("Z", "+00:00"))
        return t if t.tzinfo else t.replace(tzinfo=KST)
    except ValueError:
        return None


# 상표 기억 글의 관청 꼬리표(_marks) ↔ 기사 제목의 출원 나라 낱말
MARK_OFFICES = (("미국 美 USPTO", r"美|미국|USPTO"), ("유럽 EUIPO", r"유럽|\bEU\b|EUIPO"))


def mem(source, iid, companies, text, seen, url=None, origin=None, own=None, aka=None):
    """aka(12-18): 같은 항목의 옛 id — 국제무역법원 목록에서 먼저 본 판결('cit:26-150')이 CourtListener 줄('op:11441618')로 합쳐지면
    즉시 알림 기록은 옛 id에 남는다. 화면이 알림 기록을 옛 id로도 찾게 넘긴다."""
    when = parse_time(seen)
    names = sorted({canon(c) for c in companies if isinstance(c, str) and c.strip()})
    if not when or not names:
        return None
    return {"source": source, "id": str(iid), "companies": names, "text": re.sub(r"\s+", " ", str(text or ""))[:500], "seen": when, "url": url,
            **({"origin": str(origin)[:40]} if origin else {}), **({"own": own} if own is not None else {}),
            **({"aka": [str(a) for a in aka][:3]} if aka else {})}


def product_mem(source, iid, product, text, seen, url=None):
    """회사 이름 없이 품목 이름만 있는 항목(무역위 조사 — 누리집에 신청인·피신청인 이름이 없다, 11-11). 같은 회사 대조에는 안 쓰고,
    기사 제목·첫 문단에 그 품목 이름이 그대로 있을 때만 쓴다(match)."""
    when = parse_time(seen)
    p = re.sub(r"\s+", " ", str(product or "")).strip()
    if not when or len(p) < 2:
        return None
    return {"source": source, "id": str(iid), "companies": [], "products": [p], "text": re.sub(r"\s+", " ", str(text or ""))[:500], "seen": when, "url": url}


# 단서 원천 이름 중 영문 코드(11-03 역추적 화면: '공개 원자료 단서(OVERSEAS)')
ORIGIN_KO = {"OVERSEAS": "해외 원자료", "DART_METRIC": "DART 수치", "CUSTOMS_FIVE": "관세청 수출입"}


def label_of(m):
    """원천 이름. 공개 원자료 단서는 단서마다 실제 원천(DART·미 연방관보·나라장터 등)을 붙인다 — 11-03 역추적: 미국 관보 상계관세 문서가
    '공개 원자료 단서(DART 등)'로 보였다."""
    if m.get("source") == "clues" and m.get("origin"):
        return f"공개 원자료 단서({ORIGIN_KO.get(m['origin'], m['origin'])})"
    return LABEL.get(m["source"], m["source"])


def split_names(v):
    return [x for x in re.split(r"[·,/]", str(v or "")) if x.strip()]


def memory(docs, clues, errors=None):
    """Radar items with the time the radar first had them. Each feed is read by its own adapter; a shape surprise in one feed
    is recorded (feed name and exception type only) and does not stop the others."""
    out = []
    for name, fn in ADAPTERS:
        try:
            got = []
            fn(docs.get(name) or {} if name != "clues" else clues or {}, lambda m: m and got.append(m))
            out += got
        except Exception as e:  # noqa: BLE001 — one feed's shape must not stop the measurement
            if errors is not None:
                errors[name] = type(e).__name__
    return out


def _litigation(d, add):
    for x in d.get("cases") or []:
        add(mem("us-litigation", x.get("id"), x.get("beat") or [], f"{x.get('caseName')} {x.get('summary') or ''} {x.get('category') or ''}", x.get("firstSeen") or x.get("dateFiled"), x.get("url")))
    for x in d.get("opinions") or []:
        slip = str(x.get("slipOp") or "").strip()
        aka = [f"cit:{slip}"] if slip and not str(x.get("id") or "").startswith("cit:") else None
        add(mem("us-litigation", x.get("id"), x.get("beat") or [], f"{x.get('caseName')} opinion {x.get('holding') or ''}", x.get("firstSeen") or x.get("dateFiled"), x.get("url"),
                aka=aka))
    for x in d.get("itc") or []:
        add(mem("us-litigation", x.get("id"), [n.get("company") for n in x.get("named") or []], f"ITC 337 patent {x.get('title')}", x.get("firstSeen") or x.get("date"), x.get("url")))
    # 12-18 진행 중인 주요 소송의 새 기록(tracked_cases.py — 도난 소송 MDL·대법원 상고): 기준선이 아닌 기록만. 대법원 기록은 '대법원'·'Supreme Court'를
    # 붙인다(12-17 「현대차 美 도난 소송, 내달 8일 대법원 심의」 같은 기사 제목과 잇도록)
    for c in (d.get("tracked") or {}).get("cases") or []:
        if not isinstance(c, dict):
            continue
        court = "대법원 Supreme Court 상고" if c.get("source") == "scotus" else "소송 litigation"
        for e in c.get("entries") or []:
            if not isinstance(e, dict) or e.get("baseline") or e.get("tier") == "C":
                continue
            add(mem("us-litigation", e.get("id"), c.get("beat") or [], f"{c.get('label') or ''} {court} {e.get('text') or ''}",
                    e.get("firstSeen") or e.get("date"), c.get("url")))


def _partners(d, add):
    for x in d.get("items") or []:
        add(mem("partner-filings", x.get("id"), x.get("beat") or [], f"{x.get('filer')} {x.get('title')} {x.get('snippet') or ''}", x.get("firstSeen") or x.get("date"), x.get("url")))


# 12-07: 무역구제 감시 문서의 이벤트(영국 TRA 공개기록 제출 문서·무역협회 DB·캐나다 CBSA·EDIS 등) 중 출입처 이름이 붙은 것도 기억에 넣는다 —
# 11-27 영국 TRA 공개기록 'LG Chem … Comments on representative country'(멕시코 대표 제3국 반대)를 레이더가 A로 잡았는데, 관보 줄만 기억에 넣어
# 12-04 「[단독] LG화학, 英 PVC 반덤핑 조사에 뿔났다… "멕시코 단일기업 기준 부당"」이 '같은 회사 항목만'(굴뚝 측정)으로 나왔다.
# 영국 사건 번호의 앞 글자(AD 반덤핑·AS 반보조금·SG 세이프가드)는 사건 종류 낱말로 붙인다(공개기록 문서 글에는 'dumping'이 없을 수 있다).
TRA_KIND = {"AD": "anti-dumping", "AS": "anti-subsidy countervailing", "CV": "countervailing", "SG": "safeguard", "TS": "safeguard"}


def _trade(d, add):
    for e in d.get("events") or []:
        if not isinstance(e, dict) or not e.get("companies"):
            continue
        kind = TRA_KIND.get(str(e.get("caseId") or "")[:2].upper(), "")
        # 이벤트 나라(영국 TRA·대만 목록 등) — 아는 나라 이름이 아니면(국내 무역위 'KR' 등) 원천 기본값('미국')을 붙이지 않는다(빈 값)
        c = str(e.get("country") or "")
        own = c if c in TRADE_NAMES else ""
        # 12-19: 무역협회 DB 이벤트는 글(text)이 이름(label)과 같은 말로 시작해(「미국 반덤핑 스탠다드 강관 (Circular Welded … 미국 반덤핑 · 스탠다드
        # 강관 (Circular Welded…」) 역추적 화면 '레이더:' 줄에 두 번 나왔다 — 글이 이름을 이미 담으면 이름을 빼고 적는다(맞댈 낱말은 같다)
        label, body = str(e.get("label") or ""), str(e.get("text") or "")
        squash = lambda v: re.sub(r"\s+", " ", re.sub(r"\s*·\s*", " ", v)).strip()
        if label and squash(body).startswith(squash(label)):
            label = ""
        add(mem("trade-remedy", e.get("id"), e.get("companies"), f"{label} {kind} {body}".strip(), e.get("detectedAt"), e.get("url"),
                own=own))
    for x in d.get("federalRegister") or []:
        # 관보 표에서 읽은 세율도 글에 넣는다(11-09): 기사 제목의 '4.20%'가 레이더 원문에도 있는지 본다. 500자에서 잘리지 않게 결정문 목차 앞에.
        table = x.get("rateTable") or {}
        rates = [v.get("rate") for v in (table.get("rates") or {}).values() if isinstance(v, dict)] + [table.get("othersRate")]
        rate_text = " ".join(f"{float(v):.2f}%" for v in rates if isinstance(v, (int, float)))
        add(mem("trade-remedy", x.get("id"), [n.get("company") for n in x.get("named") or []],
                f"{x.get('title')} duty {rate_text} {' '.join(x.get('memoTopics') or [])}", x.get("firstSeen") or x.get("date"), x.get("url")))


def _ktc(d, add):
    # 국내 무역위원회 새 조사·새 진행일정(11-11): 이벤트만 — 기준선에 있던 옛 사건 목록은 그때 새로 본 게 아니라 넣지 않는다
    for e in d.get("events") or []:
        if e.get("pageId") == "ktc" and e.get("ktcKind") in ("case", "step") and e.get("product"):
            add(product_mem("ktc", e.get("id"), e.get("product"), f"{e.get('label') or ''} {e.get('text') or ''}", e.get("detectedAt"), e.get("url")))


def _official(d, add):
    for x in d.get("events") or []:
        add(mem("kr-official", x.get("id"), [x.get("company")], f"공장 {x.get('kind')} {x.get('text')}", x.get("detectedAt"), None))
    for x in d.get("factories") or []:
        if x.get("registeredOn"):
            add(mem("kr-official", x.get("id"), [x.get("company")], f"공장 새 등록 {x.get('cmpnyNm')} {x.get('mainProductCn') or ''}", x.get("firstSeen") or x.get("registeredOn"), None))


def _eia(d, add):
    for x in d.get("eia") or []:
        add(mem("kr-official", x.get("id"), [x.get("company")], f"공장 환경영향평가 {x.get('stage')} {x.get('name')} {x.get('category') or ''} 증설 투자",
                x.get("firstSeen"), x.get("url")))


def _signals(d, add):
    for x in d.get("decisions") or []:
        add(mem("kr-signals", x.get("id"), [m.get("company") for m in x.get("mentions") or []], f"공정위 {x.get('name')} {x.get('action') or ''}", x.get("fileDate") or x.get("decidedOn"), x.get("url")))
    for x in d.get("kepco") or []:
        add(mem("kr-signals", x.get("id"), [x.get("company")], f"한전 입찰 {x.get('name')}", x.get("noticeDate"), None))
    for x in d.get("motir") or []:
        add(mem("kr-signals", x.get("id"), x.get("companies") or [], f"산업부 {x.get('title')}", x.get("date"), x.get("url")))
    for x in d.get("ftcPress") or []:
        add(mem("kr-signals", x.get("id"), x.get("companies") or [], f"공정위 {x.get('title')}", x.get("date"), x.get("url")))
    for x in d.get("briefing") or []:
        add(mem("kr-signals", x.get("id"), x.get("companies") or [], f"{x.get('ministry')} {x.get('title')}", x.get("date"), x.get("url")))
    for x in d.get("g2bAwards") or []:
        add(mem("kr-signals", x.get("id"), x.get("companies") or [], f"나라장터 낙찰 {x.get('title')}", x.get("date"), None))
    for x in d.get("province") or []:
        add(mem("kr-signals", x.get("id"), x.get("companies") or [], f"{x.get('site')} {x.get('title')}", x.get("date"), x.get("url")))


def _comments(d, add):
    for x in d.get("items") or []:
        add(mem("us-comments", x.get("id"), [x.get("company")], f"{x.get('agency')} 의견서 {x.get('docketTitle') or ''}", x.get("firstSeen") or x.get("postedDate"), x.get("url")))


def _pages(d, add):
    for x in d.get("events") or []:
        a = x.get("added") or {}
        added = " ".join(str(v) for vs in (a.values() if isinstance(a, dict) else [a]) for v in (vs if isinstance(vs, list) else [vs]))
        add(mem("page-watch", f"{x.get('pageId')}:{x.get('detectedAt')}", [x.get("company")], f"{x.get('label')} {added}", x.get("detectedAt"), x.get("url")))


def _marks(d, add):
    for x in d.get("filings") or []:
        add(mem("trademarks", x.get("id"), [x.get("company")], f"상표 {x.get('title')}{' 새 이름' if x.get('titleNew') else ''}",
                x.get("firstSeen") or x.get("applicationDate"), None))
    # 12-18: 유럽(EUIPO)·미국(USPTO) 상표 출원도 — 12-17 경쟁지 [단독] 「현대차, 美·유럽에 정비부품 상표 '에센셜' 출원」을 레이더가 11-23에
    # 미국 B('HYUNDAI ESSENTIAL PARTS')로 잡았는데, 국내(KIPRIS) 출원만 읽어 '같은 회사 항목만'으로 셌다
    for key, where in (("eu", "유럽 EUIPO"), ("us", "미국 美 USPTO")):
        for x in ((d.get(key) or {}).get("filings") or []) if isinstance(d.get(key), dict) else []:
            if not x.get("isNew"):
                continue
            add(mem("trademarks", x.get("id"), [x.get("company")], f"상표 {x.get('title')} {where}{' 새 이름' if x.get('titleNew') else ''}",
                    x.get("firstSeen") or x.get("applicationDate"), x.get("url")))


def _kipris(d, add):
    """국내 특허 공개(KIPRIS, 저장소 digests/patent_hunt_latest.json — 12-18): 레이더가 처음 본 날(firstObservedAt, 날짜만 — 매일 08:30께 조회라
    그날 09:00으로 센다). 첫 실행 기준선(initialBaseline)·지난 기록 채우기(historicalBackfill)는 새로 본 것이 아니라 뺀다. 같은 공개번호의
    공동 출원(기아·현대차)은 한 항목. 12-16 [단독] 「기아, '작업마다 스스로 행동계획 바꾸는 로봇' 기술 특허 출원」을 레이더는 12-14
    '로봇 타스크 제어 방법 및 장치'로 봤는데 역추적이 이 자료를 안 읽어 '같은 회사 항목만'이었다."""
    by = {}
    for x in d.get("items") or []:
        if not isinstance(x, dict) or x.get("initialBaseline") or x.get("historicalBackfill") or not x.get("firstObservedAt"):
            continue
        key = str(x.get("publicationNumber") or x.get("applicationNumber") or "")
        if not key:
            continue
        g = by.setdefault(key, {"x": x, "companies": []})
        g["companies"].append(x.get("company"))
    for key, g in by.items():
        x = g["x"]
        seen = f"{str(x['firstObservedAt'])[:10]}T09:00:00+09:00"
        themes = " ".join(str(t.get("theme") if isinstance(t, dict) else t) for t in x.get("themes") or [])
        add(mem("kipris-patents", f"kipris:{key}", g["companies"], f"특허 공개 patent 국내 KIPRIS {x.get('title') or ''} {themes}",
                seen, f"https://doi.org/10.8080/{x.get('applicationNumber')}" if x.get("applicationNumber") else None))


def _patents(d, add):
    """해외 특허 공개(EPO OPS): 레이더가 새로 본 공개(isNew)만 — 기준선(첫 조회)으로 받은 옛 공개는 '먼저 잡음'으로 세지 않는다.
    나라는 낱말로 남긴다(美·미국·유럽·국제) — 기사 제목의 '美 특허'와 겹치게."""
    office = {"US": "미국 美 US", "EP": "유럽 EP", "WO": "국제 PCT WO"}
    for x in d.get("filings") or []:
        if not x.get("isNew"):
            continue
        kr = (x.get("kr") or {}).get("title") or ""
        add(mem("epo-patents", x.get("id"), x.get("companies") or [],
                f"특허 공개 patent {office.get(x.get('country'), x.get('country') or '')} {kr} {x.get('title') or ''}", x.get("firstSeen") or x.get("date"), x.get("url")))


def _recalls(d, add):
    for x in d.get("recalls") or []:
        add(mem("us-recalls", x.get("id"), [w.get("name") for w in x.get("why") or []] + [w.get("beat") for w in x.get("why") or []]
                + suppliers_in(x.get("supplierBox"), x.get("defect"), x.get("component")),
                f"recall 리콜 {x.get('models')} {x.get('component')} {x.get('defect') or ''} {x.get('supplierBox') or ''}", x.get("firstSeen") or x.get("received"), x.get("url")))


def _tsbs(d, add):
    """미국 제조사 통신(us-recalls 저장소 tsbs.items — 서비스 캠페인·보증 연장·서비스 공지). 11-27: 「[단독] 제네시스, 엔진오일 6회 무상교환이라더니…」가
    11-20 B 통신 26-EM-019G(엔진오일 소모)를 못 봤다 — 역추적 기억에 통신이 없었다. 참고(C)는 뺀다(회생·파산과 같다)."""
    for x in (d.get("tsbs") or {}).get("items") or []:
        if not isinstance(x, dict) or x.get("tier") == "C":
            continue
        models = " ".join(str(m.get("model") or "") for m in x.get("models") or [] if isinstance(m, dict))
        # 통신 요약은 늘 '2023 – 2025 model year Genesis GV60'처럼 연식을 적는다 — 'model year'가 신차·인증 개념이 되면
        # 「[단독] 제네시스 G80 하이브리드 연내 나온다」 같은 신차 기사가 G80 보증 연장 통신과 이어진다(#1188 첫 실행 3건). 연식 표기만 줄인다
        summary = re.sub(r"\bmodel\s+years?\b", "MY", str(x.get("summary") or ""), flags=re.I)
        add(mem("us-tsbs", x.get("id"), list(x.get("companies") or []) + list(x.get("brands") or []),
                f"제조사 통신 TSB {x.get('kindName') or ''} {models} {' '.join(x.get('components') or [])} {summary}",
                x.get("firstSeen") or x.get("added"), x.get("url")))


def _free_repair(d, add):
    """국내 무상점검·수리 공지(kr-fuel 저장소 freeRepair.items, 자동차리콜센터 게시판) — 출입처 브랜드 A·B만."""
    for x in (d.get("freeRepair") or {}).get("items") or []:
        if not isinstance(x, dict) or not x.get("company") or x.get("tier") == "C":
            continue
        add(mem("kr-free-repair", x.get("id"), [x.get("company")], f"국내 무상수리 무상점검 공지 {x.get('title') or ''} {x.get('model') or ''} {x.get('reason') or ''}",
                x.get("firstSeen") or x.get("date"), x.get("url")))


def _epa(d, add):
    for v in d.get("vehicles") or []:
        add(mem("us-epa", v.get("id"), [v.get("company")], f"EPA 연비 인증 {v.get('kind')} {v.get('year')} {v.get('make')} {v.get('model')} {v.get('baseModel') or ''}"
                f"{' 주행거리 range ' + str(v.get('range')) if v.get('range') else ''}", v.get("firstSeen"), v.get("url")))


def _vin(d, add):
    for v in d.get("vpicModels") or []:
        add(mem("us-epa", v.get("id"), [v.get("company")], f"VIN 새 모델명 등록 {v.get('make')} {v.get('model')} {' '.join(str(y) for y in v.get('years') or [])} 연식",
                v.get("firstSeen"), v.get("url")))


def _fuel(d, add):
    for v in d.get("vehicles") or []:
        add(mem("kr-fuel", v.get("id"), [v.get("company")], f"연비 신고 표시연비 {v.get('kind')} {v.get('maker')} {v.get('model')} {v.get('year')}년 {v.get('fuel') or ''}"
                f"{' 1회 충전 주행거리 ' + str(v.get('range')) if v.get('range') else ''}", v.get("firstSeen"), v.get("url")))


def _awards(d, add):
    for x in d.get("items") or []:
        if not x.get("company"):
            continue
        add(mem("overseas-awards", x.get("id"), x.get("companies") or [x.get("company")],
                f"해외 낙찰 award {x.get('source')} {x.get('buyer')} {x.get('buyerCountry') or ''} {x.get('title')} {' '.join(x.get('winners') or [])}",
                x.get("firstSeen"), x.get("url")))


def _investigations(d, add):
    for x in d.get("investigations") or []:
        add(mem("us-recalls", x.get("id"), [w.get("name") for w in x.get("why") or []] + [w.get("beat") for w in x.get("why") or []],
                f"NHTSA 결함조사 defect investigation {x.get('kind')} {x.get('models')} {x.get('component')} {x.get('subject') or ''} 결함 조사",
                x.get("firstSeen") or x.get("opened"), x.get("url")))


def _insolvency(d, add):
    for x in d.get("events") or []:
        if x.get("tier") == "C":
            continue
        add(mem("kr-insolvency", x.get("id"), [x.get("company"), (x.get("watch") or {}).get("beat")],
                f"회생 파산 {x.get('kind')} {x.get('company')} {(x.get('industry') or {}).get('product') or ''}", x.get("firstSeen") or x.get("posted"), x.get("url")))


def _energy(d, add):
    for x in d.get("items") or []:
        add(mem("kr-energy", x.get("id"), [x.get("company")], f"허가 {x.get('source')} {x.get('kind')} {x.get('title')} {x.get('result') or ''}",
                x.get("firstSeen") or x.get("held"), x.get("url")))


def _building(d, add):
    for x in d.get("permits") or []:
        if x.get("orphan") or x.get("tier") == "C":
            continue  # a plant gone from the list, or a small/neighbouring-lot permit
        add(mem("kr-building", x.get("id"), x.get("companies") or [x.get("company")],
                f"공장 건축허가 {x.get('archGbCdNm') or ''} {x.get('mainPurpsCdNm') or ''} {x.get('plot') or ''} 증설 신축 plant factory",
                x.get("firstSeen") or x.get("permitted"), None))


def _registry(d, add):
    for x in d.get("companies") or []:
        if x.get("tier") not in ("A", "B"):
            continue  # name-only companies (dealers, unrelated firms)
        add(mem("overseas-registry", x.get("id"), [x.get("company")], f"영국 법인 설립 Companies House {x.get('name')} LIMITED",
                x.get("firstSeen") or x.get("created"), x.get("url")))
    # 12-07: 출입처 출자 영국 법인의 법정관리·청산·해산(uk_investees) — 「현대모비스, 6년 베팅한 英 '엔비직스' 법정관리…」 같은 기사와 잇는다
    for e in d.get("investeeEvents") or []:
        if e.get("tier") not in ("A", "B"):
            continue
        add(mem("overseas-registry", e.get("id"), e.get("companies") or [],
                f"영국 출자 법인 {e.get('name')} {e.get('word') or '법정관리'} 도산(회생·파산) 절차 Companies House {e.get('text') or ''}",
                e.get("firstSeen") or e.get("date"), e.get("url")))


def _local(d, add):
    for x in d.get("items") or []:
        if x.get("tier") == "C" or not x.get("companies"):
            continue
        add(mem("kr-local", x.get("id"), x.get("companies") or [], f"지자체 고시 공고 {x.get('city')} {x.get('title')} 공장 증설 신축",
                x.get("firstSeen") or x.get("date"), x.get("url")))


def _workforce(d, add):
    # 자사 사업장 인력 변화·탈퇴·새 사업장, 새 공사 현장(A는 하나씩, B는 묶음) — 국민연금 월 자료
    for e in d.get("events") or []:
        words = "공사 현장 신설 증설 신축 착공" if "공사" in str(e.get("kind")) else "인력 고용 공장"
        add(mem("kr-workforce", e.get("id"), [e.get("company")], f"{e.get('kind')} {e.get('text')} {words}", e.get("detectedAt"), None))


STACK_OPS = ("가동 중단", "재가동", "멈춤", "새 배출구", "새 사업장", "빠짐", "목록 보강")


def _stacks(d, add):
    # 굴뚝 측정 가동 신호(사업장 가동 중단·배출구 멈춤·새 배출구·재가동)는 '공장 가동' 사건, 배출허용기준 초과는 '대기 배출' 사건.
    # 사업장 이름의 '공장'(여수1공장·포항1공장)은 사건 낱말이 아니다 — 11-02 철강금속신문 '[단독] 포스코 포항 2열연, 가열로 한 기 더'가
    # 포스코 포항제철소 질소산화물 초과 측정값과 '공장·생산·포항'으로 묶였다.
    for e in d.get("events") or []:
        # 참고(C)·일시적 누락(다시 나타남)은 사건이 아니다 — 11-02 '[단독] 포스코 포항 2열연 가열로'가 이번엔 포항제철소 배출구 135번
        # '목록에서 빠짐 — 이후 다시 나타남'(C)과 묶였다
        if e.get("tier") not in ("A", "B") or "다시 나타남" in str(e.get("text") or ""):
            continue
        kind = str(e.get("kind") or "")
        text = str(e.get("text") or "").replace("공장", "사업장")
        tail = " 공장 가동" if any(k in kind for k in STACK_OPS) else " 대기 배출"
        add(mem("kr-stacks", e.get("id"), [e.get("company")], f"{kind} {text}{tail}", e.get("detectedAt"), None))


def _screen(d, add):
    for x in d.get("candidates") or []:
        add(mem("scoop-screen", x.get("id"), split_names(x.get("company")), x.get("title"), x.get("published") or x.get("filedOn"), x.get("url")))


def _events_of(source):
    """11-03 추가 감시들의 이벤트(A·B만 — C는 참고)."""
    def fn(d, add):
        for e in d.get("events") or []:
            if e.get("tier") not in ("A", "B"):
                continue
            comps = e.get("companies") if isinstance(e.get("companies"), list) else [e.get("company")]
            add(mem(source, e.get("id"), [c for c in comps if c], f"{e.get('kind') or ''} {e.get('text') or e.get('title') or ''}",
                    e.get("detectedAt"), e.get("url")))
    return fn


def _governance(d, add):
    """지분·자사주 변동(공개 공시): 일상(routine) 아닌 것만. 자기주식 처분은 '자사주'·'보상' 낱말로도 찾게 붙인다."""
    for x in d.get("items") or []:
        if x.get("routine"):
            continue
        tags = " ".join(x.get("tags") or [])
        extra = (" 자사주 자기주식 처분" if x.get("kind") == "자사주 처분 결정" else " 임원 지분") + (" 임직원 보상" if "임직원 보상" in tags or "보상" in str(x.get("reason")) else "")
        add(mem("governance", x.get("groupKey") or x.get("receiptNo"), [x.get("company")], f"{x.get('kind')} {x.get('reason') or ''} {tags}{extra}",
                x.get("date"), x.get("url")))


def _lobbying(d, add):
    """미국 로비 공개(LDA): 정정(C)은 빼고 등록·분기 보고·종료. 기사 낱말('로비'·'등록')로 찾게 붙인다."""
    for x in d.get("items") or []:
        if x.get("tier") not in ("A", "B"):
            continue
        add(mem("us-lobbying", x.get("id"), [x.get("company")], f"{x.get('kind') or ''} 로비 미국 {x.get('text') or ''}", x.get("firstSeen"), x.get("url")))


# 12-18: 미국 관보에서 온 공개 원자료 단서는 무역구제 항목처럼 나라를 붙인다 — 「[단독] 철강 가격약속 수락 전례 없는 日…」이 미국 열연
# 상계관세 예비 판정 단서('미 연방관보')와 '관세·무역구제·열연'으로 '먼저 잡은 후보'가 됐다(무역구제 감시 항목만 나라를 걸렀다)
CLUE_TRADE_ORIGIN = {"미 연방관보": "미국", "US Federal Register": "미국"}


def _clues(d, add):
    for x in d.get("items") or []:
        own = CLUE_TRADE_ORIGIN.get(str(x.get("source") or ""))
        add(mem("clues", x.get("id"), x.get("companies") or [], x.get("title"), x.get("firstSeen") or x.get("published"), x.get("url"),
                origin=x.get("source"), own=own))


ADAPTERS = [("us-litigation", _litigation), ("partner-filings", _partners), ("trade-remedy", _trade), ("trade-remedy", _ktc), ("kr-official", _official), ("kr-official", _eia),
            ("kr-signals", _signals), ("us-comments", _comments), ("page-watch", _pages), ("trademarks", _marks),
            ("us-recalls", _recalls), ("us-recalls", _tsbs), ("scoop-screen", _screen), ("us-epa", _epa), ("us-epa", _vin), ("kr-fuel", _fuel), ("kr-fuel", _free_repair),
            ("overseas-awards", _awards),
            ("us-recalls", _investigations), ("kr-insolvency", _insolvency), ("kr-energy", _energy), ("kr-building", _building),
            ("overseas-registry", _registry), ("kr-local", _local), ("kr-workforce", _workforce), ("kr-stacks", _stacks), ("clues", _clues),
            ("governance", _governance), ("us-lobbying", _lobbying), ("epo-patents", _patents), ("kipris-patents", _kipris), *[(f, _events_of(f)) for f in ("us-osha", "us-state-env", "kr-labor", "india-filings", "dart-counterparty", "union-notices", "council-minutes", *NEW_FEEDS)]]


# 기사 제목 숫자 ↔ 레이더 글 숫자(11-09) — 보도 대조와 같은 규칙이라 title_numbers에 둔다
from title_numbers import NUM_RX, numbers_in, same_numbers  # noqa: E402,F401


def doc_key(url):
    """같은 원문 문서를 가리키는 열쇠: 미국 관보는 문서 번호(관보 항목·단서·심사가 주소 모양이 달라도 같은 문서), 그 밖은 주소."""
    u = str(url or "").strip()
    m = re.search(r"federalregister\.gov/(?:documents|d|api/v1/documents)/(?:\d{4}/\d{2}/\d{2}/)?(\d{4}-\d{4,6})", u)
    return f"fr:{m.group(1)}" if m else re.sub(r"^https?://|/+$", "", u.split("#")[0])


# 12-07 운영: 「[단독] 포스코, UAE·일본 3사와 저탄소 철원 합작 추진…간접 지분 2% 참여 - https://www.the-today.」(제목 끝에 매체 주소가 붙은 색인 제목)이
# 일본 특수관세부회 항목과 'https·www·일본'으로 '먼저 잡은 후보'가 됐다 — 주소 조각은 낱말이 아니다(매체 이름 꼬리 ' - 매체'는 주소에 '-'가 있어 안 지워졌다)
URLISH = re.compile(r"https?://\S*|\bwww\.\S*|\b[\w-]+\.(?:co\.kr|com|net|org|kr)\b\S*", re.I)


def outlet_name(name):
    """12-12 scoop_reverse: 색인이 매체 이름 칸에 주소를 넣은 것('https://www.the-today.com/')은 도메인으로 — 매체별 표에
    'https://www.the-today.com/ 7'과 'the-today.com 5'가 따로 섰다."""
    s = str(name or "").strip()
    m = re.fullmatch(r"(?:https?://)?(?:www\.)?([a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,})/?", s, re.I)
    return m.group(1).lower() if m else (s or None)


def nouns(title):
    t = URLISH.sub(" ", title)
    t = re.sub(r"\[[^\]]*\]|\([^)]*\)|\s+-\s+[^-]{0,40}$", " ", t)
    return {w for w in re.findall(r"[가-힣A-Za-z0-9]{2,}", t) if w not in STOP and not re.fullmatch(r"\d+", w)}


NOT_A_FACT_SCOOP = re.compile(r"[\[(【]\s*단독\s*(?:분석|인터뷰|기고|칼럼|대담|르포|기획|진단|해설)\s*[\])】]")


def match(article, items):
    """Best radar item for an article: same group company first seen before publication, ranked by event overlap."""
    pub = parse_time(article.get("published"))
    title = article.get("title") or ""
    comps = {canon(c) for c in article.get("companies") or [] if not any(c == n and rx.search(title) for n, rx in NOT_COMPANY)}
    if not pub or not comps:
        return "회사 미상", None, 0
    concepts = {name for name, ko, _ in CONCEPTS if re.search(ko, title)}
    bare = title
    for c in sorted({*(article.get("companies") or []), *comps}, key=len, reverse=True):
        bare = bare.replace(c, " ")
    # 11-21: 계열사 이름 낱말('포스코퓨처엠' ⊃ '포스코')이 사건 낱말로 세져 「포스코퓨처엠, 광양 양극재 신공장 가동 연기」 ↔ 공장등록 '포스코퓨처엠
    # 청림공장 내화물'이 '먼저 잡은 후보'가 됐다 — 회사 이름을 품은 낱말은 사건 낱말이 아니다
    names = {c for c in comps | set(article.get("companies") or []) if len(c) >= 2}
    words = {w for w in nouns(title) - comps if not any(n in w for n in names)}
    same = [m for m in items if comps & set(m["companies"]) and pub - dt.timedelta(days=LOOKBACK_DAYS) <= m["seen"] < pub]
    # 11-30: 「[단독분석] 철강 4사 AI 전환 투자…」가 낱말(공장·생산·철강)만 겹친 ROZE AI 공시·포스코 공장등록(32일 앞)과 '먼저 잡은 후보'가
    # 됐다. 분석·인터뷰·기고는 새 사실을 처음 알린 기사가 아니라 레이더가 먼저 잡을 사건이 없다 — 같은 회사 항목만 센다
    not_fact = bool(NOT_A_FACT_SCOOP.search(title))
    tplaces = places_in(title)
    best, best_score = None, 0
    concept_words = {w for w in words if any(name in concepts and re.search(ko, w) for name, ko, _ in CONCEPTS)}
    # 숫자 대조는 같은 원문 문서(같은 주소)를 가리키는 항목 글을 모두 본다 — 단서 글엔 세율이 없어도 같은 관보 항목 글(표 세율)엔 있다.
    # 시점과 상관없이 같은 문서라 레이더가 그때 이미 그 문서를 가졌다(숫자를 언제 읽었는지는 따지지 않는다).
    pool = {}
    for m in items:
        if m.get("url"):
            pool.setdefault(doc_key(m["url"]), []).append(m["text"])
    foreign_site = bool(FOREIGN_SITE.search(title)) and not places_in(title) & set(KR_PLACES)
    tcountries = trade_countries(title) if "관세·무역구제" in concepts else set()
    tproducts = steel_products(bare) if "관세·무역구제" in concepts else set()
    for m in ([] if not_fact else same):
        if foreign_site and m["source"] in FOREIGN_SKIP:
            continue   # 해외 공장·법인 기사 ↔ 국내 장소 항목(11-21 ①) — 같은 회사 항목으로만 센다
        if m["source"] in REPAIR_SOURCES and (not REPAIR_TITLE.search(title) or (
                COMPLAINT_TITLE.search(title) and not concepts & {"리콜·결함", "무상수리·보증"})):
            continue   # 고장·수리 기사가 아니거나 고발·의혹 기사 ↔ 무상수리·리콜 항목(12-23) — 같은 회사 항목으로만 센다
        if m["source"] in AWARD_SOURCES and (not ABROAD.search(title) or DOMESTIC_BUYER.search(title)):
            continue   # 국내 발주 기사 ↔ 해외 발주처 낙찰 항목 — 같은 회사 항목으로만 센다
        # 12-18: 무역구제 기사 ↔ 공장 새 등록(주생산품 목록) — 공장등록의 품목 나열(열연·냉연·BPA)은 사건이 아니다. 「[단독] 철강 가격약속 수락
        # 전례 없는 日…」이 미국 쪽 경로를 다 걸러 내자 10-26 '(주)포스코 공장 새 등록 … 열연·후판·냉연'과 이어졌다(11-21 「LG화학, 日 BPA
        # 반덤핑관세 대상 제외」 ↔ '(주)엘지화학 … BPA' 공장 등록도 같은 꼴). 공장 기사(짓는다·증설·가동 등)면 그대로 잇는다
        if ("관세·무역구제" in concepts and m["source"] == "kr-official" and m["text"].startswith("공장 새 등록")
                and not PLANT_TITLE.search(title)):
            continue
        # 무역구제 감시 항목 + 미국 관보 단서 + 어느 감시든 미국 상무부 관보 제목 꼴(12-18)
        trade_item = (m["source"] in TRADE_SOURCE_COUNTRY or m["source"] in US_ONLY_SOURCES or bool(m.get("own"))
                      or bool(US_NOTICE.search(m["text"])))
        if tcountries and trade_item and not (tcountries & trade_item_countries(m)):
            continue   # 다른 나라 무역구제 항목(12-06) — 같은 회사 항목으로만 센다
        if tproducts and trade_item:
            iproducts = steel_products(EN_COMPANY.sub(" ", m["text"]), korean=False)
            if iproducts and not (tproducts & iproducts):
                continue   # 다른 철강 품목의 무역구제 항목(12-07) — 같은 회사 항목으로만 센다
        no_place, us_loose = False, False
        if m["source"] in PLACE_SOURCES:
            mp = places_in(m["text"])
            # 12-06: 미국 주 정부·항만청 항목은 기사 제목이 주 이름 없이 '美'만 쓰면(다른 주 이름도 없으면) 사건 낱말 둘 이상일 때 잇는다 —
            # 「[단독]현대제철·포스코 美 제철소, 부두 건설 탄력...항만청 5300억 채권 발행 승인」(12-03)은 11-24 항만청 공청회 공고(현대제철 제철소
            # 부두용 상한 4억 달러 수익채권)와 같은 사안인데 제목에 '루이지애나'가 없다
            us_loose = (m["source"] in US_STATE_SOURCES and bool(mp) and not (mp & tplaces) and bool(US_TITLE.search(title))
                        and not (tplaces & US_STATE_NAMES))
            if mp and not (mp & tplaces) and not us_loose:
                continue   # 다른 지역(또는 기사에 지역 없음) — 같은 회사 항목으로만 센다
            no_place = not mp
        hit_c = sorted(name for name, _, rx in CONCEPTS if name in concepts and re.search(rx, m["text"], re.I))
        if "소송·판결" in hit_c and RULING_TITLE.search(title) and not RULING_ITEM.search(m["text"]):
            hit_c.remove("소송·판결")
        elif ("소송·판결" in hit_c and not RULING_TITLE.search(title) and not APPEAL_TITLE.search(title)
              and DONE_RULING_ITEM.search(m["text"])):
            hit_c.remove("소송·판결")   # 새 소송 기사 ↔ 끝난 판결 항목(11-27)
        # 사건 낱말로 이미 센 단어·흔한 단어는 따로 세지 않는다
        hit_w = sorted(w for w in words - concept_words - GENERIC_WORDS if has_word(w, m["text"]))
        hit_s = sorted(name for name, ko, en in SPECIFIC_RX if ko.search(bare) and en.search(EN_COMPANY.sub(" ", m["text"])) and name not in hit_w)
        patent = m["source"] in ("epo-patents", "kipris-patents")
        if patent:   # 특허 항목: 머리말 낱말은 빼고, 특허 전용 기술 낱말 짝을 더한다(12-18)
            hit_w = [w for w in hit_w if w not in PATENT_GENERIC]
            hit_s = sorted({*hit_s, *(n for n, k, e in PATENT_TECH_RX if k.search(bare) and e.search(m["text"]) and n not in hit_w)})
        score = sum(1 if c in WEAK_CONCEPTS else 2 for c in hit_c) + len(hit_w) + len(hit_s)
        art_nums, same_nums, comparable = same_numbers(title, " ".join(pool.get(doc_key(m.get("url")), []) + [m["text"]]) if m.get("url") else m["text"])
        # 판결 기사 ↔ 먼저 본 판결 항목은 같은 사건 근거로 센다(위에서 판결 아닌 소송 접수는 이미 뺐다)
        ruling = "소송·판결" in hit_c and bool(RULING_TITLE.search(title))
        # 11-21 ②: 중재 사건 기사는 중재 항목만, 미국 밖 나라 사건 기사(미국 낱말 없이)는 미국 법원 항목과 판결끼리 잇지 않는다
        if ruling and (("중재" in title and not re.search(r"arbitra|중재", m["text"], re.I))
                       or (NON_US_COUNTRY.search(title) and not US_WORD.search(title) and US_COURT_ITEM.search(m["text"]))):
            ruling = False
            hit_c = [c for c in hit_c if c != "소송·판결"]
        # 한국어 항목 본문에 기사 제목의 세 글자 넘는 낱말이 그대로 있으면(사건 낱말이라도: '임직원') 같은 사건 근거 — 두 글자 개념 낱말
        # ('법원'·'소송'·'관세')은 너무 흔해 뺀다
        literal = [w for w in words - GENERIC_WORDS - PLACE_WORDS - (PATENT_GENERIC if patent else set()) if len(w) >= 3 and has_word(w, m["text"])]
        # 12-18: 상표 출원 기사 ↔ 레이더가 '새 이름'으로 본 상표 출원 — 기사는 이름을 한글로 옮겨 쓴다('에센셜' ↔ 'ESSENTIAL')라 낱말이
        # 안 겹친다. 같은 회사의 새 이름 상표를 기사 전에 봤으면 잇는다(같은 상표인지는 미확정 — 사람 판정)
        new_mark = m["source"] == "trademarks" and "새 이름" in m["text"] and "특허·상표" in hit_c and bool(re.search(r"상표", title))
        # 12-18 운영: 같은 회사 '새 이름' 상표가 둘 이상이면 날짜가 늦은 쪽이 골라졌다 — 「현대차, 美·유럽에 정비부품 상표 '에센셜' 출원」이
        # 11-23 미국 'HYUNDAI ESSENTIAL PARTS'가 아니라 11-30 국내 'Genesis Magma'에 붙었다. 기사 제목의 출원 나라(美·유럽)와 같은 관청 출원을 앞에 둔다
        mark_office = new_mark and any(tag in m["text"] and re.search(rx, title) for tag, rx in MARK_OFFICES)
        # 12-18: 기사 제목의 숫자(둥글지 않은 세율·금액)가 레이더 글에도 있으면 같은 사실 근거 — 「[단독]금호타이어, 베트남산 美 상계관세 3.55% 확정…」이
        # 4.4시간 앞 미국 관보 최종(표 세율 3.55%, 즉시 알림 12-15 23:45)과 '관세·무역구제' 개념 하나만 겹쳐 '같은 회사 항목만'이었다
        exact = [n for n in same_nums if distinctive_number(n)]
        specific = sorted({*[w for w in hit_w if w not in PLACE_WORDS], *literal, *hit_s, *(["판결"] if ruling else []), *(f"같은 숫자 {n}" for n in exact),
                           *(["상표 새 이름"] if new_mark else []), *(["상표 출원 나라"] if mark_office else [])})
        # 12-06: 노동위 조정·교섭 사건(회의 일정) 뒤 14일 안의 노사 기사(교섭 타결·파업)는 개념 하나로도 잇는다 — 회의 결과를 알린 기사다
        labor_hit = m["source"] == "kr-labor" and "노사·쟁의" in hit_c and pub - m["seen"] <= dt.timedelta(days=14)
        if not specific and sum(1 if c in WEAK_CONCEPTS else 2 for c in hit_c) < 3 and not labor_hit:
            continue   # 사건 개념 하나(+지명)만 겹침 — 같은 회사 항목으로만 센다
        # 특허 항목은 같은 기술 낱말이 있어야(12-18) — 개념(화재·전지·특허)만 겹친 다른 특허. 기술 낱말 둘 이상, 또는 특허 기사(특허·출원)에서
        # 정해 둔 기술 짝(PATENT_TECH) 하나. 국내 특허 공개 742건을 넣어 본 모의에서 「현대차, 로봇 두뇌 모델 'RION' 첫 전파인증」 ↔ '로봇용 배터리 팩'
        # ('로봇' 하나), 「기아차, 주차 중 화재 감지하면 차량 스스로 대피하는 기술 특허」 ↔ '기억주차에 기반한 자율주차'('주차' 하나)가 이어졌다
        if patent and not (len(specific) >= 2 or ("특허·상표" in hit_c and any(x in PATENT_TECH_NAMES for x in specific))):
            continue
        # 12-01: 주소(지명)를 못 읽은 국내 장소 항목은 사건 낱말이 하나뿐이면 기사 제목이 공장·설비 기사일 때만 잇는다 —
        # 「[단독] 포스코 리튬, 살타주 생산 2위인데 로열티 263분의 1」(아르헨티나 광산 로열티)이 11-05 공장등록 '주식회사 포스코 · ·
        # 주생산품 … 리튬분말 …'(주소 칸 빈 항목)과 리튬 한 낱말로 '먼저 잡은 후보'가 됐다('생산'은 흔한 낱말). '배터리셀 생산라인 갖춘다'·
        # '열연 공장 새로 짓는다'처럼 제목이 공장 기사면 그대로 잇는다.
        if no_place and m["source"] in DOMESTIC_SOURCES and len(specific) < 2 and not ruling and not PLANT_TITLE.search(title):
            continue
        if us_loose and len(specific) < 2:
            continue   # 주 이름 없는 '美' 기사 ↔ 주 정부·항만청 항목은 사건 낱말 둘 이상일 때만(12-06)
        # 12-12: 정기보고서 숨은 대목은 한 항목에 여러 건(매각예정 8줄·소송 여러 줄)이 들어 있어 흔한 사건 낱말이 늘 겹친다 —
        # 「[단독] 글로벌 트레이딩社 비톨, SK인천석화 지분 절반 인수…SK이노와 공동 경영」이 SK이노 매각예정 8줄(산둥 주유소·BESK 등,
        # SK인천석화 없음)과 '지분·합작·거래·공동'으로, 「[단독] LG화학·LG에너지솔루션, 美 제조물책임 소송 피소」가 LG화학 '계류중인 소송사건
        # 14건' 줄과 '소송·판결·피소'로 '먼저 잡은 후보'가 됐다. 세 글자 넘는 낱말(시마론·특수사업부)·영문 이름·같은 숫자가 겹칠 때만 잇는다
        if m["source"] == "kr-report-notes" and not same_nums and not any(len(w) >= 3 or re.search(r"[A-Za-z0-9]", w) for w in specific):
            continue
        score += 1 if same_nums else 0   # 사건 낱말이 겹친 항목끼리는 숫자까지 같은 쪽을 고른다
        score += 1 if new_mark else 0
        score += 1 if mark_office else 0
        if score > best_score or (score == best_score and best and m["seen"] > best["seen"]):
            best, best_score = {**m, "why": hit_c + hit_s + hit_w + (["상표 새 이름"] if new_mark else []) + (["상표 출원 나라"] if mark_office else [])
                                + [f"같은 숫자 {n}" for n in exact],
                                **({"numbers": {"article": art_nums, "found": same_nums, "comparable": comparable}} if art_nums else {})}, score
    # 품목 항목(11-11): 무역위 조사처럼 회사 이름이 없는 항목은 기사 제목·첫 문단(lead)에 그 품목 이름이 그대로 있고 제목이 무역구제
    # 기사일 때만 같은 사건으로 본다. 11-06 「[단독] LG화학, 수입산 점착제 원료 반덤핑 조사 신청」(첫 문단 '아크릴산 2-에틸헥실') ↔
    # 11-05 무역위 새 조사 '아크릴산 2-에틸헥실'이 '같은 회사 항목만'으로 남았다(Claude가 이 항목으로 발제를 추천해 쓴 기사).
    if not not_fact and not (best and best_score >= 2) and "관세·무역구제" in concepts:
        body = f"{title} {article.get('lead') or ''}"
        prods = [m for m in items if m.get("products") and pub - dt.timedelta(days=LOOKBACK_DAYS) <= m["seen"] < pub
                 and any(p in body for p in m["products"])]
        if prods:
            m = max(prods, key=lambda x: x["seen"])
            best, best_score = {**m, "why": ["관세·무역구제", *[f"품목 {p}" for p in m["products"] if p in body]]}, 3
    if best and best_score >= 2:
        verdict = "먼저 잡은 후보"
    elif same:
        verdict = "같은 회사 항목만"
        best = max(same, key=lambda m: m["seen"])
        best = {**best, "why": []}
    else:
        verdict = "없음"
    if best:
        best = {"source": best["source"], "label": label_of(best), "id": best["id"], "text": best["text"][:240],
                "seen": best["seen"].isoformat(timespec="minutes"), "url": best.get("url"), "why": best["why"][:6],
                "leadHours": round((pub - best["seen"]).total_seconds() / 3600, 1), **({"numbers": best["numbers"]} if best.get("numbers") else {}),
                **({"aka": best["aka"]} if best.get("aka") else {})}
    return verdict, best, len(same)


def run(trace, docs, clues, *, now):
    since = now - dt.timedelta(days=WINDOW_DAYS)
    adapter_errors = {}
    items = memory(docs, clues, adapter_errors)
    rows = []
    seen_titles = set()
    for a in trace.get("items") or []:
        pub = parse_time(a.get("published"))
        if not pub or pub < since or pub > now:
            continue
        # 같은 기사가 색인에 두 번 들어온 경우(같은 제목·같은 날) 한 번만 센다
        tkey = (re.sub(r"\s+", "", re.sub(r"\s+-\s+[^-]{1,40}$", "", a.get("title") or "")), pub.date().isoformat())
        # 12-01: 같은 기사의 다른 제목판(뉴스핌 「[단독] 정유사 44조원 담합 심의, 내년으로 미뤄져…SK·HD현대오일뱅크 기한 연장 요청」과
        # newspim.com 「…미뤄져…HD현대오일뱅크 기...」)이 두 줄로 '먼저 잡은 후보'를 부풀렸다 — [단독] 뗀 앞 20글자(공백 빼고)가 같은 날 같으면 한 번
        head = re.sub(r"^[\[(【][^\])】]*단독[^\])】]*[\])】]", "", tkey[0])[:20]
        pkey = ("head", head, tkey[1]) if len(head) >= 12 else None
        if tkey in seen_titles or (pkey and pkey in seen_titles):
            continue
        seen_titles.add(tkey)
        if pkey:
            seen_titles.add(pkey)
        names = {canon(c) for c in a.get("companies") or [] if isinstance(c, str) and c.strip()}
        verdict, best, n = (OUT_OF_BEAT, None, 0) if names and not names & BEAT else match(a, items)
        clean_title = re.sub(r"\s+-\s+[^-]{1,40}$", "", a.get("title") or "")
        rows.append({"articleId": a.get("articleId"), "title": clean_title[:200], "published": a.get("published"),
                     "source": outlet_name(a.get("sourceName")), "companies": a.get("companies") or [], "kind": a.get("kind"),
                     "type": kind_of(re.sub(r"^\s*[\[(【][^\])】]*단독[^\])】]*[\])】]\s*", "", clean_title)), "verdict": verdict,
                     "best": best, "sameCompanyItems": n})
    rows.sort(key=lambda r: r["published"] or "", reverse=True)
    by_source = {}
    for r in rows:
        if r["verdict"] == "먼저 잡은 후보":
            s = by_source.setdefault(r["best"]["label"], {"caught": 0, "lead": []})
            s["caught"] += 1
            s["lead"].append(r["best"]["leadHours"])
    summary = {k: {"caught": v["caught"], "leadHoursMedian": median(v["lead"])} for k, v in sorted(by_source.items(), key=lambda t: -t[1]["caught"])}
    counts = {v: sum(1 for r in rows if r["verdict"] == v) for v in ("먼저 잡은 후보", "같은 회사 항목만", "없음", "회사 미상", OUT_OF_BEAT)}
    # 11-04: 어디서 지는지 — 기사 종류(기자 기사 대조와 같은 규칙)·매체별 판정 수
    def tally(key):
        out = {}
        for r in rows:
            t = out.setdefault(r.get(key) or "기타", {"total": 0, **{v: 0 for v in counts}})
            t["total"] += 1
            t[r["verdict"]] += 1
        return dict(sorted(out.items(), key=lambda kv: -kv[1]["total"]))
    by_type, by_outlet = tally("type"), tally("source")
    loaded = {f: f in docs for f in FEEDS}
    return {"schema": SCHEMA, "generatedAt": now.isoformat(timespec="seconds"), "windowDays": WINDOW_DAYS, "articles": rows, "counts": counts, "byType": by_type, "byOutlet": by_outlet,
            "bySource": summary, "memoryItems": len(items), "feedsLoaded": loaded, "adapterErrors": adapter_errors, "traceGeneratedAt": trace.get("generatedAt"),
            "rules": ["자동 후보다. 사람이 기사 전문과 원자료를 비교하는 Y/P/N 판정(역추적 기록)과 다르고, 그 수를 바꾸지 않는다.",
                      "먼저 잡은 후보마다 기사 제목의 숫자(세율·금액·규모)가 레이더 원문(같은 문서를 가리키는 항목 글 포함)에도 있는지 붙인다 — 숫자까지 같으면 같은 사실일 가능성이 높고, 원문 숫자와 다르면 같은 분야 다른 사실일 수 있다. 원문 글에 같은 단위 숫자가 없으면 비교 못 함(0은 흔해서 안 셈).",
                      "'먼저 잡은 후보'는 같은 회사(그룹) 항목을 기사 60일 전~직전에 레이더가 처음 봤고, 사건 낱말(한·영 대응)이 겹친 경우다. 같은 사건인지는 열어 봐야 한다.",
                      "장소가 있는 항목(건축허가·굴뚝·지자체 공고·국민연금 현장·공장등록·지방의회·미국 주 정부·OSHA)은 기사 제목에 같은 지역 이름이 있어야 센다.",
                      "레이더 기억은 지금 저장된 결과뿐이다(보관 기간이 지나 지워진 항목·저장 실패한 감시는 '없음'으로 나올 수 있다 — 0건 아님).",
                      "출입처 밖: 기사에 나온 회사가 모두 기자 직접 출입처가 아닌 [단독](배터리 3사·천보·효성중공업·BYD 등 — 레이더가 회사 단위로 보지 않음)은 판정에서 빼고 따로 센다(12-19).",
                      "경쟁지 [단독] 목록은 뉴스 제목 색인이라 일부다 — 12-18부터 네이버 뉴스 검색(빙 보조), 그 전 기사는 구글 뉴스 제목 색인(최근 4일은 네이버 뉴스 검색 보강)."],
            "confirmedScoops": 0}


def main():
    import private_store
    now = dt.datetime.now(KST)
    token = os.environ.get("MCP_ACCESS_TOKEN", "").strip()
    if not token:
        sys.exit("MCP_ACCESS_TOKEN 미설정 — 레이더 기억을 읽을 수 없음(미확인)")
    trace = json.loads((ROOT / "digests" / "reverse_trace_latest.json").read_text(encoding="utf-8"))
    clues = json.loads((ROOT / "tools" / "clues.json").read_text(encoding="utf-8"))
    docs, failed, empty = {}, [], []
    try:   # 국내 특허 공개(KIPRIS) — 저장소 파일(12-18). 못 읽으면 그 원천만 미확인
        docs["kipris-patents"] = json.loads((ROOT / "digests" / "patent_hunt_latest.json").read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        failed.append(f"kipris-patents:{type(e).__name__}")
    for f in FEEDS:
        try:
            d = private_store.get(f, token)
            if isinstance(d, dict):
                docs[f] = d
            else:
                empty.append(f)  # 저장된 결과가 아직 없음(첫 실행 전 등) — 조회 실패와 구분
        except Exception as e:  # noqa: BLE001 — network, HTTP or JSON: this feed is 미확인, the rest still count
            failed.append(f"{f}:{type(e).__name__}")
    doc = run(trace, docs, clues, now=now)
    doc["feedsFailed"] = failed
    doc["feedsEmpty"] = empty
    # Public log: counts, feed names and exception types only.
    print(f"::notice title=reverse-check::경쟁지 단독 {len(doc['articles'])}건 · {json.dumps(doc['counts'], ensure_ascii=False)} · "
          f"레이더 기억 {doc['memoryItems']}건 · 감시 읽음 {sum(1 for f in FEEDS if f in docs)}/{len(FEEDS)}" + (f" · 조회 실패 {failed}" if failed else "")
          + (f" · 저장 결과 없음 {empty}" if empty else "")
          + (f" · 읽기 오류 {doc['adapterErrors']}" if doc["adapterErrors"] else ""))
    try:
        status = private_store.put("reverse-check", doc, token)
    except Exception as e:  # noqa: BLE001
        sys.exit(f"저장 실패: {type(e).__name__}")
    print(f"::notice title=reverse-check-push::기자 전용 저장소 전송 HTTP {status}")
    if status != 200:
        sys.exit(1)


if __name__ == "__main__":
    main()
