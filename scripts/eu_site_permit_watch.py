"""유럽 출입처 공장 부지 환경영향평가(EIA) 공고 — 슬로바키아 질리나 지방청(Okresný úrad Žilina) 환경과 게시 목록,
체코 환경영향평가 정보시스템(CENIA IS EIA) 최근 변경 목록(12-07 2판 — 아래 CZ_* 설명), 헝가리 정부 기관 문서고의 한국타이어 공고(아래 HU_* 설명).

12-07 기자 "새 원천은 언제든지 환영이야". 기아 슬로바키아 공장(Teplička nad Váhom)과 현대모비스 슬로바키아 공장(Gbeľany)이 있는
질리나의 환경영향평가(슬로바키아 법 24/2006) 공고·결정은 내무부 누리집 한 화면(https://www.minv.sk/?EIA_za_oszp)에
'제목, zverejnené dňa D.M.YYYY (PDF, N kB)' 링크로 올라온다(12-07 확인: 80줄, 2025-01~, 한 달 서너 건. robots.txt는 '/?poslat-stranku'만 막는다).
제목에 회사 이름이 없는 공고가 많다 — 2026-02-03 정보 공개 'EPP (Výroba elektronických súčiastok)'의 PDF 표 신청인(Navrhovateľ) 칸은
'MOBIS Slovakia s. r. o.'였고, 같은 문서 a) 문단에는 앞 공고의 사업 이름('Fotovoltická elektráreň Kia Slovakia')이 남아 있었다.
그래서 새로 보인 PDF를 받아 표 칸(사업 이름·장소·사업 종류·신청인)을 먼저 읽고, 문단 따옴표는 표가 없을 때만 쓴다.

- 한 실행에 새 PDF 4건까지(요청 사이 3초). 못 받은 PDF는 다음 실행에 다시(3번까지).
- 출입처 이름이 신청인 칸이나 사업 이름에 있으면 출입처 공고. 신청인이 다르고 본문에만 나오면 '본문 언급'(C).
- 등급: 주민 알림(선별 절차 시작)·(변경) 신고·사업 계획서(zámer) 접수 = A(출입처 공장 변경 계획의 첫 공식 기록),
  선별 절차 결론(구속 의견·결정)·최종 의견·이의 = B, 본문 언급 = C. 공고는 허가·착공 확정이 아니다.
- 첫 실행은 기준선: 옛 공고는 PDF를 받지 않고 제목에 출입처 이름이 있는 것만 목록에 남긴다 — 게시일이 14일 안·앞날이면 첫 실행이라도
  읽고 새 항목으로 다룬다(AGENTS.md). 게시일이 45일 넘은 공고가 새로 보이면 목록에만.
- 결과는 기자 전용 저장소(eu-site-permits)로만. 공개 로그에는 건수만(회사·사업 이름은 찍지 않는다).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import html
import io
import os
import re
import sys
import time
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

KST = dt.timezone(dt.timedelta(hours=9))
SCHEMA = "eu_site_permits/v1"
UA = {"User-Agent": "seoul-reporting-radar (newsroom research; EU plant-site environmental notices)"}
SK_SITE = "https://www.minv.sk"
SK_LIST = SK_SITE + "/?EIA_za_oszp"
SK_LABEL = "슬로바키아 질리나 지방청 환경영향평가 게시 목록"
SK_LINK = re.compile(r'<a\b[^>]*href="(/swift_data/source/miestna_statna_sprava/[^"]+?\.pdf)"[^>]*>(.*?)</a>', re.S | re.I)
SK_POSTED = re.compile(r"zverejn\S*\s+(?:d[ňn]a\s*)?(\d{1,2})\s*\.\s*(\d{1,2})\s*\.\s*(\d{4})", re.I)
PDF_MAX = 4
PAUSE = 3.0
RETRY_MAX = 3
FRESH_DAYS = 14
STALE_DAYS = 45
SEEN_MAX = 600
KEEP_NOTICES = 300
KEEP_EVENTS_DAYS = 400
# 12-07 첫 실행 뒤: 실제 PDF에서 표 칸이 읽히는지 한 번 시험한다 — 2026-02-03 주민 알림(EPP, 표 신청인 칸 MOBIS Slovakia, 문단엔 앞 공고 이름).
# 첫 실행에서 읽은 PDF 2건은 출입처가 아니라 저장하지 않아, 실제 문서로 칸 읽기가 맞는지 알 길이 없었다. 시험은 한 번(실패면 3번까지).
PROBE_URL = SK_SITE + "/swift_data/source/miestna_statna_sprava/l_rybarik_cp_za/oszp_za/2026/2026_1.pdf"
PROBE_TITLE = "Informácia pre verejnosť: „EPP (Výroba elektronických súčiastok)“"
PROBE_WANT = "현대모비스"
PROBE_TRIES = 3
# 12-07 체코: 환경영향평가 정보시스템(CENIA IS EIA, robots.txt 없음 — 404) '최근 변경순' 목록(GET ?p=N, 한 쪽 10건)과 사업 상세(GET).
# 이름·신청인 검색은 POST 양식이라 쓰지 않는다. 출입처 공장: 현대차 체코(HMMC, 노쇼비체)·현대모비스(모슈노프·노쇼비체 배터리 조립)·넥센타이어(자테츠)·
# 현대제철 체코(노쇼비체)·두산에너빌리티 자회사 두산스코다파워(플젠). 평일 하루 변경 10~15건 — 4쪽(40건)이면 사나흘, 새 변경 상세 20건까지(요청 사이 2초).
CZ_SITE = "https://portal.cenia.cz"
CZ_LIST = CZ_SITE + "/eiasea/view/eia100_cr?p={p}&lang=en"
CZ_DETAIL = CZ_SITE + "/eiasea/detail/EIA_{code}?lang=en"
CZ_LABEL = "체코 환경영향평가 정보시스템(CENIA) 최근 변경 목록"
CZ_PAGES = 4
CZ_DETAIL_MAX = 20
CZ_PAUSE = 2.0
# 12-07 되찾기 실행(#1509 push): 상세 20건 중 앞 10건을 읽은 뒤 10건이 잇달아 실패했다 — 사이트가 연달아 오는 요청을 막았을 수 있다.
# 상세가 두 번 잇달아 실패하면 그 실행에서는 더 묻지 않고(나머지는 넘긴 변경으로 다음 실행에) 실패 까닭 하나를 확인 줄에 남긴다.
CZ_FAIL_STREAK = 2
# 12-23: 12-22·12-23 실행이 상세 12건을 읽은 뒤 2건이 잇달아 실패했고, 까닭 칸은 'HTTPSConnectionPool(host=…): Max r'에서 잘려
# 원인(시간 초과·끊김)이 안 보였다. 까닭은 예외 이름과 그 안의 원인 이름으로 적고, 한 번 실패하면 다음 상세는 CZ_FAIL_WAIT초 쉬고 묻는다.
CZ_FAIL_WAIT = 20.0


def cz_why(e):
    """상세 실패 까닭 한 토막: 우리가 만든 RuntimeError(HTTP 번호)는 문구 그대로, requests 예외는 'ConnectionError(ReadTimeoutError)'처럼."""
    if isinstance(e, RuntimeError):
        return str(e)[:60] or type(e).__name__
    inner = getattr(e.args[0], "reason", None) if e.args else None
    return type(e).__name__ + (f"({type(inner).__name__})" if inner is not None else "")
CZ_SEEN_MAX = 3000
CZ_CODE = r"[A-Z]{2,4}\d{1,5}[A-Z]?"
CZ_ROW_START = re.compile(r'<td style="font-weight: bold;">\s*(' + CZ_CODE + r")\s*</td>")
# 상세를 먼저 읽을 줄(출입처 공장이 있는 마을·지역·부처) — 순서만 바꾸고 거르지는 않는다
CZ_HINT = re.compile(r"Nošovic|Mošnov|Žatec|Hyundai|Mobis|Nexen|Doosan|Škoda\s+Power", re.I)
CZ_REGION = re.compile(r"Moravskoslezsk|Ústeck|Plzeňsk|Ministerstvo\s+životního", re.I)
# 12-07 헝가리: 정부 기관 문서고(kormanyhivatalok.hu/dokumentumtar — 누리집 메뉴 'Hirdetmények'·'Dokumentumok'의 GET 거르기 화면, robots.txt는 /search/·/admin/ 등만 막음)에서
# 'Hankook'으로 거른 공고(12-07: 31건 — 페이에르주 환경·소방·용수·건축 공고와 부다페스트 소방). 한국타이어 라찰마시 공장 4단계(TBR) 증설의 허가 절차가 건물별로 올라온다
# (예: 2026-11-17 대기 배출 시설 운영 허가 절차, 2026-03-16 '4. ütem' 30동 TBR 건물 소화 설비). 정렬이 날짜순이 아니라 결과 쪽을 모두 읽는다(8쪽까지).
HU_SITE = "https://kormanyhivatalok.hu"
HU_LIST = HU_SITE + "/dokumentumtar?combine={q}&kozzeteve=All&page={p}"
HU_QUERIES = (("Hankook", "한국타이어"),
              # 12-20 기자 명시 출입처 솔루스첨단소재: 헝가리 타타반야 전지박 공장 법인 Volta Energy Solutions Hungary Kft.
              # (2026.09 분기보고서 20261113001549 주요 종속회사). 이미 기준선이 있는 원천이라 게시 14일 안 공고만 새 항목, 옛 공고는 목록에만
              ("Volta Energy", "솔루스첨단소재"))
# 회사마다 공고를 받아들이는 이름(법인 이름·공장 주소) — 검색 낱말만 비슷한 문서는 뺀다
HU_ACCEPT = {"한국타이어": re.compile(r"Hankook\s+Tir|Hankook\s+tér", re.I),
             "솔루스첨단소재": re.compile(r"Volta\s+Energy\s+Solutions", re.I)}
HU_LABEL = "헝가리 정부 기관 문서고 공고(한국타이어 라찰마시·솔루스첨단소재 타타반야)"
HU_PAGES = 8
HU_PAUSE = 2.0
# 12-17: 12-15부터 단추 class가 'btn btn-link collapsed'로 바뀌어 'btn btn-link"'만 찾던 정규식이 0건(화면 모양 바뀜?)이었다 — 뒤에 붙는 class를 받는다.
# (같은 날 탐침: 결과 2건 · '시스템 내부 식별자' 라벨 2 · 문서 고리 2 — 다른 라벨·고리 꼴은 그대로. 'Hankook' 결과 수는 12-07 31건에서 2건으로 줄었다 — 문서고 쪽 변화)
HU_CARD = re.compile(r'<button class="btn btn-link(?: [^"]*)?"[^>]*>(.*?)</button>(.*?)(?=<button class="btn btn-link|<nav class="pager|<h4 id="pagination-heading"|$)', re.S)
HU_ENV = re.compile(r"környezet|légszennyez|kibocsát|hatásvizsgálat|előzetes vizsgálat|IPPC|hulladék", re.I)
HU_START = re.compile(r"eljárás(?:a)?\s+indult|megindul|engedélyezési eljárás|kérelme(?:zett)?|kérelmére", re.I)
HU_DECISION = re.compile(r"határozat|döntés", re.I)
HU_BUILD = re.compile(r"építési engedély|használatbavétel|vízjogi|építés", re.I)
HU_FIRE = re.compile(r"tűzolt|tűzjelz|tűzvédelm|füst", re.I)
HU_PHASE = re.compile(r"\d+\.\s*ütem|bővít|gyártósor", re.I)
HU_INSPECT = re.compile(r"helyszíni\s+ellenőrz|ellenőrzéséről|ellenőrzésről", re.I)
# 12-13: 2024-07-02 'gyárban lévő fecskefészkek eltávolításának engedélyezése'(공장 안 제비 둥지 제거 허가)가 kérelmére 때문에 '환경 허가 절차 시작(대기 배출…)' A로 떴다 — 자연 보호 허가는 공장 증설·배출과 별개라 C
HU_NATURE = re.compile(r"fecske|fészk|madár|denevér|fakivágás", re.I)
# 12-08 멕시코 환경부(SEMARNAT) 환경영향평가 주간 관보(Gaceta Ecológica, DGIRA) — 제철·석유화학·전력 등 연방 소관 사업의 새 신청
# (PROYECTOS INGRESADOS AL PEIA)·결정(RESOLUTIVOS)이 신청인(promovente)·사업 이름과 함께 실린다(포스코 멕시코 알타미라 도금강판 등).
# 탐침(#1564·#1565·#1566): 목록 화면(www.semarnat.gob.mx/gobmx/transparencia/gaceta.html)은 robots.txt가 막아 읽지 않는다.
# 관보 PDF 호스트(sinat.semarnat.gob.mx:8443, robots /Gacetas/ 허용)에서 번호(gaceta_00NN-YY.pdf)를 직접 잇는다 —
# 12-08 기준 올해 59호까지(56호는 신청인 안내 공지 호, 번호가 ISO 주보다 앞선다).
MX_HOST = "https://sinat.semarnat.gob.mx:8443"
MX_PDF = MX_HOST + "/Gacetas/archivos{y}/gaceta_{n:04d}-{yy:02d}.pdf"
MX_LABEL = "멕시코 환경부(SEMARNAT) 환경영향평가 주간 관보"
MX_AHEAD = 3          # 한 실행에 마지막 번호 위로 확인할 호 수(404면 멈춤)
MX_FIRST_BACK = 2     # 첫 실행: 찾은 가장 큰 번호와 그 앞 두 호까지 읽는다(14일 안일 수 있는 호 — 출입처 줄은 게재일 14일 안이면 새 항목)
MX_GUESS_AHEAD, MX_GUESS_BACK = 10, 6
MX_PAGES = 80
MX_PAUSE = 3.0
MX_CLAVE = re.compile(r"\b\d{2}[A-Z]{2}\d{4}[A-Z]{1,2}\d{3,5}\b")
MX_SECTION = re.compile(r"(?m)^\s*\d{1,2}\)\s*([A-ZÁÉÍÓÚÑ][A-ZÁÉÍÓÚÑ0-9 ,.\-()]{8,220})")
MX_DATE = re.compile(r"\ba\s+(\d{1,2})\s+de\s+([A-Za-záéíóú]+)\s+de\s+(\d{4})", re.I)
MX_MONTHS = {m: i for i, m in enumerate(["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"], 1)}
# 멕시코 법인 이름(신청인 칸은 대문자). KIA는 \bKIA\b(멕시코 법인 KIA MEXICO·KIA MOTORS MEXICO), 계열사(포스코인터내셔널·현대글로비스·현대트랜시스)는 뺀다
MX_BEATS = [
    ("포스코", re.compile(r"\bPOSCO\b(?!\s*(?:INTERNATIONAL|FUTURE|E\s?&\s?C|DX)\b)", re.I)),
    ("기아", re.compile(r"\bKIA\b", re.I)), ("현대차", re.compile(r"\bHYUNDAI\s+MOTOR\b", re.I)), ("현대모비스", re.compile(r"\bMOBIS\b", re.I)),
    ("현대제철", re.compile(r"\bHYUNDAI\s+STEEL\b", re.I)), ("현대위아", re.compile(r"\bHYUNDAI\s+WIA\b", re.I)), ("HL만도", re.compile(r"\b(?:HL\s+)?MANDO\b", re.I)),
    ("세아제강", re.compile(r"\bSEAH\s+STEEL\b", re.I)), ("LS전선", re.compile(r"\bLS\s+CABLE\b", re.I)), ("LS일렉트릭", re.compile(r"\bLS\s+ELECTRIC\b", re.I)),
    ("한국타이어", re.compile(r"\bHANKOOK\b", re.I)), ("넥센타이어", re.compile(r"\bNEXEN\b", re.I)),
    ("금호석유화학", re.compile(r"\bKUMHO\s+P(?:ETRO|\s?&\s?B)", re.I)), ("금호타이어", re.compile(r"\bKUMHO\b", re.I)),
    ("LG화학", re.compile(r"\bLG\s+CHEM\b", re.I)), ("롯데케미칼", re.compile(r"\bLOTTE\s+CHEM", re.I)), ("한화솔루션", re.compile(r"\bHANWHA\s+(?:SOLUTIONS|Q\s?CELLS)\b|\bQCELLS\b", re.I)),
    # 12-08: 멕시코 코일센터 Dongkuk Steel Mexico(DKSM)는 동국씨엠 분기보고서(2026.09)에 '기타특수관계자' — 동국제강·동국씨엠 법인이 아니라 뺀다
    ("두산에너빌리티", re.compile(r"\bDOOSAN\s+ENERBILITY\b", re.I)), ("동국씨엠", re.compile(r"\bDONGKUK\s+(?:CM|COATED)\b", re.I)),
    ("동국제강", re.compile(r"\bDONGKUK\s+STEEL\b(?!\s+(?:MEXICO|DE\s+MEXICO))", re.I)), ("고려아연", re.compile(r"\bKOREA\s+ZINC\b", re.I)),
    ("HD현대일렉트릭", re.compile(r"\bHD\s+HYUNDAI\s+ELECTRIC\b|\bHYUNDAI\s+(?:POWER\s+TRANSFORMERS|ELECTRIC)\b", re.I)), ("효성중공업(관련)", re.compile(r"\bHYOSUNG\s+HEAVY\b", re.I)),
]
HU_GLOSS = [
    (r"környezethasználati engedély", "통합 환경 사용 허가"), (r"légszennyező pontforrás\w*", "대기 배출 시설(점오염원)"),
    (r"működtetési engedély\w*", "운영 허가"), (r"létesítési engedély\w*", "설치 허가"), (r"használatbavétel\w*", "사용 승인"),
    (r"\d+\.\s*ütem", "단계(증설 공정)"), (r"bővítés\w*", "확장"), (r"gyártósor\w*", "생산 라인"), (r"beépített tűzoltó berendezés\w*", "고정식 소화 설비"),
    (r"tűzjelző berendezés\w*", "화재 감지 설비"), (r"előzetes vizsgálat\w*", "사전 검토(환경영향 선별)"), (r"hatásvizsgálat\w*", "영향평가"),
    (r"vízjogi", "용수(물) 법"), (r"csapadékvíz", "빗물"), (r"Hirdetmény", "공고"), (r"Tájékoztatás", "안내"), (r"határozat", "결정"),
    (r"\bTBR\b", "트럭·버스용 타이어"), (r"épület\w*", "건물"), (r"telephely\w*", "사업장"),
    (r"helyszíni\s+ellenőrz\w*", "현장 점검"), (r"jelentés\w*", "보고서"), (r"módosítás\w*", "변경"), (r"levegőtisztaság-védelmi", "대기 보전"),
]
# 12-07 첫 실행 뒤: 목록·상세 칸 이름(영어 화면·체코어 화면 — 실행기에 따라 언어가 다를 수 있다)
CZ_LIST_LABELS = {"authority": ("Competent authority:", "Příslušný úřad:"), "categorization": ("Categorization:", "Zařazení:"),
                  "lastChange": ("Last change:", "Změněno:"), "state": ("State of the project:", "Stav:")}
CZ_DETAIL_LABELS = {"name": ("Name of the project:", "Název záměru:"), "state": ("State of the project:", "Stav:"),
                    "categorization": ("Categorization:", "Zařazení:"), "authority": ("Competent authority:", "Příslušný úřad:"),
                    "developer": ("Developer:", "Oznamovatel:"), "cin": ("CIN of the developer:", "IČO oznamovatele:"),
                    "lastChange": ("Date and time of last modifications:", "Datum a čas posledních úprav:")}
CZ_STATES = {
    "záznam založen": ("접수(Record filed)", "A"), "oznámení": ("사업 신고서(Oznámení) 공개", "A"),
    "závěry zjišťovacího řízení": ("선별·범위 결론(Závěr zjišťovacího řízení)", "B"), "dokumentace": ("환경영향평가서(Dokumentace) 제출", "B"),
    "posudek": ("전문가 검토서(Posudek)", "B"), "veřejné projednání": ("공청회", "B"), "stanovisko": ("최종 의견(Stanovisko)", "B"),
    "nepodléhá dalšímu posuzování": ("전면 평가 안 함(선별 결론)", "B"), "prodloužení platnosti stanoviska": ("최종 의견 유효기간 연장", "B"),
    "ukončeno z jiných důvodů": ("절차 종료(다른 사유)", "B"), "dokončeno pod jiným kódem (viz. poznámka)": ("다른 번호로 이어짐(비고)", "C"),
    "record filed": ("접수(Record filed)", "A"),
    "notification": ("사업 신고서(Oznámení) 공개", "A"),
    "screening and scoping procedure": ("선별·범위 결론(Závěr zjišťovacího řízení)", "B"),
    "is not subject to further environmental impact assessment": ("전면 평가 안 함(선별 결론)", "B"),
    "environmental report": ("환경영향평가서(Dokumentace) 제출", "B"),
    "expert report": ("전문가 검토서(Posudek)", "B"),
    "public hearing": ("공청회", "B"),
    "statement": ("최종 의견(Stanovisko)", "B"),
    "statement validity extension": ("최종 의견 유효기간 연장", "B"),
    "terminated for other reasons": ("절차 종료(다른 사유)", "B"),
    "completed within a different code (see note)": ("다른 번호로 이어짐(비고)", "C"),
}

# 출입처 이름(신청인 칸·사업 이름). 계열사(현대트랜시스·현대글로비스 등)는 출입처가 아니다. 포스코인터내셔널·포스코퓨처엠은 포스코가 아니다.
BEATS = [
    ("현대모비스", re.compile(r"\bMOBIS\b", re.I)),
    ("기아", re.compile(r"\bKia\b", re.I)),
    ("현대차", re.compile(r"\bHyundai\s+Motor\b", re.I)),
    ("현대제철", re.compile(r"\bHyundai\s+Steel\b", re.I)),
    ("현대위아", re.compile(r"\bHyundai\s+WIA\b", re.I)),
    ("HL만도", re.compile(r"\b(?:HL\s+)?Mando\b", re.I)),
    ("한국타이어", re.compile(r"\bHankook\b", re.I)),
    ("넥센타이어", re.compile(r"\bNexen\b", re.I)),
    ("포스코", re.compile(r"\bPOSCO\b(?!\s*(?:International|Future|E\s?&\s?C|DX)\b)", re.I)),
    ("LS전선", re.compile(r"\bLS\s+Cable\b", re.I)),
    # 두산에너빌리티의 체코 자회사(터빈) — 신청인 칸 이름 그대로 보이고 회사는 두산에너빌리티로 센다
    ("두산에너빌리티", re.compile(r"\bDoosan\s+(?:Škoda|Skoda)\s+Power\b|\bDoosan\s+Enerbility\b", re.I)),
    # 12-20: 솔루스첨단소재의 전지박 자회사(헝가리·룩셈부르크·캐나다) — 회사는 솔루스첨단소재로 센다
    ("솔루스첨단소재", re.compile(r"\bVolta\s+Energy\s+Solutions\b|\bSolus\s+Advanced\s+Materials\b", re.I)),
]

# (코드, 한국어, 등급) — 제목(없으면 본문 첫머리)의 문서 종류. 순서가 중요하다: 이의 알림·전략 문서가 '알림'·'결정'보다 먼저.
KINDS = [
    ("appeal", re.compile(r"odvolan", re.I), "이의(항고) 알림", "B"),
    ("sea", re.compile(r"strategick|územn\w*\s+plán|zmeny\s+a\s+doplnky", re.I), "전략 문서(국토·도시계획 등, SEA)", "C"),
    ("final", re.compile(r"záverečn\w*\s+stanovisk", re.I), "최종 의견(전면 평가 결론)", "B"),
    ("binding", re.compile(r"záväzn\w*\s+stanovisk", re.I), "선별 절차 구속 의견(전면 평가가 필요한지 결론)", "B"),
    ("decision", re.compile(r"\brozhodnuti", re.I), "선별 절차 결정", "B"),
    ("zamer", re.compile(r"\bzámer", re.I), "사업 계획서(zámer) 접수", "A"),
    ("change", re.compile(r"oznámeni\w*\s+o\s+zmene", re.I), "변경 신고 접수", "A"),
    ("notice", re.compile(r"oznámeni\w*\s+o\s+navrhovanej", re.I), "사업 신고 접수", "A"),
    ("info", re.compile(r"informáci\w*\s+(?:pre\s+verejnosť|o\s+navrhovanej)", re.I), "주민 알림(선별 절차 시작)", "A"),
]
OTHER = ("other", "공고", "B")

# PDF 표 칸 이름(pypdf는 표를 '칸 이름 값' 순서로 푼다; 좁은 칸은 'Názov navrhovanej\nčinnosti'처럼 줄이 나뉜다)
# 문단 표시 'b) Okresný…'는 큰 글자로 시작한다 — 칸 안의 'a) zemného plynu' 같은 하위 항목에서 끊지 않는다
PARA = r"[a-j]\)\s+[A-ZÁÄČĎÉÍĹĽŇÓÔŔŠŤÚÝŽ]"
FIELD_END = r"(?=\s+(?:Príslušný\s+orgán|Názov\s+navrhovanej|Miesto\s+realizácie|Predmet\s+činnosti|Navrhovateľ|Povoľujúci\s+orgán|" + PARA + r")|$)"
F_NAME = re.compile(r"Názov\s+(?:zmeny\s+)?navrhovanej\s+činnosti\s*:?\s*(.{3,240}?)" + FIELD_END, re.S)
F_PLACE = re.compile(r"Miesto\s+realizácie\s*:?\s*(.{3,500}?)" + FIELD_END, re.S)
F_SUBJECT = re.compile(r"Predmet\s+činnosti\s*:?\s*(.{3,500}?)" + FIELD_END, re.S)
# 표의 '신청인 이름, 주소 IČO: …' 또는 결정문의 'Navrhovateľ, 이름, 주소, IČO: … (ďalej len „navrhovateľ“)'
F_PROPOSER = re.compile(r"Navrhovateľ\s*[:,]?\s+(?!podľa|je\s|bol|môže|doručil|predložil)(.{3,220}?)"
                        r"(?=,?\s*IČO\b|\s+\(ďalej|\s+doručil|\s+predložil|\s+" + PARA + r"|$)", re.S)
# 신청인 칸 뒤에 이어 붙은 문단 낱말(pypdf가 표 뒤 문장을 붙여 푸는 경우) — 여기서 자른다
PROPOSER_TAIL = re.compile(r"\s+(?:oznámeni\w*|doručil\w*|predložil\w*|navrhovateľ\w*|ktor\w+|zastúpen\w*|podľa)\b.*$", re.S)
F_AUTHORITY = re.compile(r"Povoľujúci\s+orgán\s*:?\s*(.{3,160}?)(?=\s+(?:-\s|" + PARA + r"|Informácie|Rozhodnutie|Stavebné|výsledkom)|,?\s*$)", re.S)
F_STARTED = re.compile(r"(\d{1,2})\s*\.\s*(\d{1,2})\s*\.\s*(\d{4})\s+sa\s+začalo\s+zisťovacie\s+konanie", re.I)
# 사업 이름 따옴표: 'činnosť „…“'·'činnosti: „…“' 가 먼저 — 결정문 첫 따옴표는 대개 '(ďalej len „zákon EIA“)'라 쓰지 않는다
ACT_QUOTE = re.compile(r"činnos\w*\s*:?\s*(?:„|,,|\")\s*(.{3,200}?)\s*[“”\"]", re.S)
TITLE_QUOTE = re.compile(r"(?:„|,,|\")\s*(.{3,200}?)\s*[“”\"]", re.S)
RESULT = [("assess", re.compile(r"\bsa\s+bude\s+posudzovať", re.I), "전면 평가 대상(sa bude posudzovať)"),
          ("no_assess", re.compile(r"\bsa\s+nebude\s+posudzovať", re.I), "전면 평가 안 함(sa nebude posudzovať) — 다른 법의 허가 절차로")]

# 사업 이름·종류에 자주 나오는 낱말(뜻 풀이 — 번역이 아니라 낱말 대응)
GLOSS = [
    (r"fotovoltick", "태양광"), (r"elektráre[ňn]", "발전소"), (r"výrob\w*", "생산"), (r"elektronick\w*\s+súčiast\w*", "전자부품"),
    (r"\bhal[ay]\b", "동(공장 건물)"), (r"sklad\w*", "창고"), (r"rozšíren\w*", "확장"), (r"zmen[ay]\b", "변경"), (r"prístavb\w*", "증축"),
    (r"novostavb\w*", "신축"), (r"lakovn\w*", "도장 공장"), (r"lisovn\w*", "프레스 공장"), (r"zvarovn\w*", "용접 공장"),
    (r"montáž\w*", "조립"), (r"batéri\w*", "배터리"), (r"akumulátor\w*", "축전지"), (r"elektromobil\w*", "전기차"),
    (r"parkov\w*", "주차"), (r"stojísk", "주차면"), (r"kotol\w*", "보일러"), (r"čistiar\w*\s+odpadových\s+vôd", "폐수처리장"),
    (r"odpad\w*", "폐기물"), (r"plynov\w*\s+zariaden\w*", "가스 설비"), (r"logistick\w*", "물류"), (r"administratívn\w*\s+budov\w*", "사무동"),
    (r"skúšobn\w*", "시험"), (r"kapacit\w*", "용량"), (r"strojársk\w*", "기계"), (r"elektrotechnick\w*", "전기·전자"),
    (r"zlievar\w*", "주조"), (r"pneumatik\w*", "타이어"), (r"vodík\w*", "수소"), (r"energetick\w*", "에너지"),
]


def tidy(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"(?s)<[^>]+>", " ", str(s or "")))).strip()


def iso(d, m, y):
    try:
        return dt.date(int(y), int(m), int(d)).isoformat()
    except ValueError:
        return None


def sk_items(page):
    """목록 화면의 공고 링크 → [{id, path, url, title, posted, raw}] (게시 순서 그대로, 쿠키 안내 등 다른 PDF는 뺀다)."""
    out, seen = [], set()
    for path, label in SK_LINK.findall(page or ""):
        path = html.unescape(path)
        if path in seen:
            continue
        seen.add(path)
        raw = tidy(label)
        m = SK_POSTED.search(raw)
        title = re.sub(r"\s*\((?:PDF|DOCX?|ZIP)[^)]*\)\s*$", "", raw, flags=re.I)
        title = re.sub(r"[\s,.;]*\bzverejn\S*\s+(?:d[ňn]a\s*)?\d{1,2}\s*\.\s*\d{1,2}\s*\.\s*\d{4}.*$", "", title, flags=re.I).strip(" ,;")
        out.append({"id": "skza:" + hashlib.sha1(path.encode("utf-8")).hexdigest()[:12], "path": path, "url": SK_SITE + path,
                    "title": title or raw, "posted": iso(*m.groups()) if m else None})
    return out


def title_name(title):
    """목록 제목의 사업 이름(따옴표 안, 닫는 따옴표가 없으면 끝까지) — 기준선 줄은 PDF를 안 읽어 이것만 있다."""
    m = re.search(r"(?:„|,,|\")\s*(.{3,200}?)\s*(?:[“”\"]|$)", title or "")
    return m.group(1).strip(" ,") if m else None


def beat_of(s):
    for name, rx in BEATS:
        if rx.search(s or ""):
            return name
    return None


def kind_of(title, text=""):
    for code, rx, ko, tier in KINDS:
        if rx.search(title or ""):
            return code, ko, tier
    head = (text or "")[:700]
    for code, rx, ko, tier in KINDS:
        if code in ("binding", "decision", "final", "appeal") and rx.search(head):
            return code, ko, tier
    return OTHER


def _one(rx, text, n=400):
    m = rx.search(text)
    return re.sub(r"\s+", " ", m.group(1)).strip(" ,;:")[:n] if m else None


def fields(text, title=""):
    """PDF 본문 → 표 칸·결론. 칸 이름이 없는 결정문은 신청인 문장, 사업 이름은 목록 제목의 따옴표·'činnosti „…“' 순서로."""
    t = re.sub(r"[ \t ]+", " ", unicodedata.normalize("NFC", text or ""))
    t = re.sub(r"\s*\n\s*", "\n", t)
    flat = re.sub(r"\s+", " ", t)
    f = {"name": _one(F_NAME, flat, 240), "place": _one(F_PLACE, flat, 300), "subject": _one(F_SUBJECT, flat, 300),
         "proposer": _one(F_PROPOSER, flat, 200), "authority": _one(F_AUTHORITY, flat, 160)}
    if f["name"]:
        f["name"] = f["name"].strip("„“\"” ,")
    if f["proposer"]:
        f["proposer"] = PROPOSER_TAIL.sub("", f["proposer"]).strip(" ,;:") or None
    m = F_STARTED.search(flat)
    f["started"] = iso(*m.groups()) if m else None
    f["result"] = next((ko for code, rx, ko in RESULT if rx.search(flat)), None)
    f["table"] = bool(f["name"] and (f["proposer"] or f["place"]))
    if not f["name"]:
        q = TITLE_QUOTE.search(title or "") or ACT_QUOTE.search(flat)
        if q:
            f["name"] = q.group(1).strip(" ,")[:240] or None
    return {k: v for k, v in f.items() if v not in (None, "")}


def gloss(*texts):
    s = " ".join(t for t in texts if t)
    out = []
    for rx, ko in GLOSS:
        m = re.search(rx, s, re.I)
        if m and ko not in [k for _, k in out]:
            out.append((m.group(0), ko))
    return " · ".join(f"{w}={ko}" for w, ko in out[:8])


def mention(text, company):
    rx = dict(BEATS)[company]
    m = rx.search(text or "")
    if not m:
        return None
    flat = re.sub(r"\s+", " ", text)
    m = rx.search(flat)
    return flat[max(0, m.start() - 140):m.end() + 140].strip()


def pdf_text(content):
    from pypdf import PdfReader
    return "\n".join((pg.extract_text() or "") for pg in PdfReader(io.BytesIO(content)).pages[:6])


def assess(item, text):
    """새 공고 하나 → 출입처 기록(dict) 또는 None. 신청인 칸·사업 이름이 먼저, 본문 언급은 C."""
    f = fields(text, item["title"]) if text else {}
    code, ko, tier = kind_of(item["title"], text)
    company = beat_of(f.get("proposer")) or beat_of(f.get("name")) or beat_of(item["title"])
    how = "신청인" if beat_of(f.get("proposer")) else "사업 이름" if company else None
    rec = {**{k: item[k] for k in ("id", "url", "title", "posted")}, "country": "슬로바키아", "office": "질리나 지방청",
           "docKind": code, "kindKo": ko, **f}
    g = gloss(f.get("name") or item["title"], f.get("subject"))
    if g:
        rec["gloss"] = g
    if company:
        if f.get("proposer") and not beat_of(f["proposer"]) and how == "사업 이름":
            how = "사업 이름(신청인은 다른 회사)"
        return {**rec, "company": company, "matchedBy": how, "tier": tier}
    hit = next((name for name, rx in BEATS if rx.search(text or "")), None)
    if hit:
        return {**rec, "company": hit, "matchedBy": "본문 언급", "tier": "C", "quote": mention(text, hit)}
    return None


def line(x):
    name = x.get("name") or x.get("title") or ""
    parts = [f"{x.get('country', '슬로바키아')} {x.get('office', '질리나 지방청')} 환경영향평가 {x.get('kindKo') or '공고'}"
             f"({x.get('posted') or '게시일 미기재'} 게시) · 사업 「{name[:200]}」"]
    if x.get("proposer"):
        parts.append(f"신청인 {x['proposer'][:160]}")
    if x.get("place"):
        parts.append(f"장소 {x['place'][:140]}")
    if x.get("subject"):
        parts.append(f"사업 종류 {x['subject'][:200]}")
    if x.get("started"):
        parts.append(f"선별 절차 시작 {x['started']}")
    if x.get("result"):
        parts.append(f"결론 {x['result']}")
    if x.get("authority"):
        parts.append(f"허가 기관 {x['authority'][:100]}")
    if x.get("matchedBy") == "본문 언급":
        parts.append(f"출입처는 본문에만 나옴 「{(x.get('quote') or '')[:300]}」")
    elif x.get("matchedBy") and x["matchedBy"] != "신청인":
        parts.append(f"출입처 이름은 {x['matchedBy']}에")
    g = gloss(name, x.get("subject"))
    if g:
        parts.append(f"낱말 풀이 {g}")
    return " · ".join(parts)


def event_of(x, stamp):
    return {"id": x["id"], "kind": f"{x.get('country', '슬로바키아')} 공장 환경영향평가 {x.get('kindKo') or '공고'}",
            "tier": x["tier"], "company": x["company"], "country": x.get("country", "슬로바키아"), "date": x.get("posted"),
            "detectedAt": stamp, "url": x["url"],
            "text": line(x) + " · 슬로바키아 정부 공개 공고(선별 절차·의견 — 허가·착공·투자 확정 아님, 규모·일정은 원문 PDF·회사 확인)"}


def slovakia(now, prev, get, sleep, pdf, stamp):
    """슬로바키아 질리나 지방청 목록 한 화면 → 부분 결과(check·seen·retry·notices·events·baselineAt·probe)."""
    seen = [s for s in prev.get("seen") or [] if isinstance(s, str)]
    seen_set = set(seen)
    retry = {k: v for k, v in (prev.get("retry") or {}).items() if isinstance(v, int)}
    known = {x["id"]: x for x in prev.get("notices") or [] if isinstance(x, dict) and str(x.get("id") or "").startswith("skza:")}
    for x in known.values():   # 12-07 첫 실행 기준선 줄에는 사업 이름이 없었다 — 제목 따옴표에서 채운다
        if x.get("baseline") and not x.get("name") and title_name(x.get("title")):
            x["name"] = title_name(x["title"])
    events = [e for e in prev.get("events") or [] if isinstance(e, dict) and str(e.get("id") or "").startswith("skza:")]
    have = {e["id"] for e in events}
    first = not prev.get("baselineAt")
    check = {"source": SK_LABEL, "status": "ok", "listed": 0, "new": 0, "read": 0, "beat": 0, "mention": 0, "unread": 0, "deferred": 0,
             "table": 0, "proposer": 0, "textless": 0}

    def keep(status, error):   # 목록 실패: 이전 결과 그대로(실패한 실행으로 기준선을 잡지 않는다)
        check.update(status=status, error=error)
        return {"check": check, "seen": seen, "retry": retry, "notices": list(known.values()), "events": events,
                "baselineAt": prev.get("baselineAt"), "probe": prev.get("probe")}

    try:
        r = get(SK_LIST, headers=UA, timeout=40)
    except Exception as e:  # noqa: BLE001
        return keep("failed", type(e).__name__)
    if r.status_code != 200:
        return keep("failed", f"HTTP {r.status_code}")
    items = sk_items(r.text)
    check["listed"] = len(items)
    if not items:
        return keep("failed", "목록 0줄(화면 모양 바뀜?)")
    fresh_from = (now.date() - dt.timedelta(days=FRESH_DAYS)).isoformat()
    stale_from = (now.date() - dt.timedelta(days=STALE_DAYS)).isoformat()

    def mark(i):
        if i not in seen_set:
            seen_set.add(i)
            seen.append(i)
        retry.pop(i, None)

    todo = []
    for it in items:
        if it["id"] in seen_set:
            if it["id"] in known:
                known[it["id"]]["lastSeen"] = stamp
            continue
        check["new"] += 1
        if first and not ((it.get("posted") or "") >= fresh_from):
            mark(it["id"])   # 기준선: 옛 공고는 PDF를 받지 않는다 — 제목에 출입처 이름이 있는 것만 목록에
            co = beat_of(it["title"])
            if co:
                code, ko, tier = kind_of(it["title"])
                known[it["id"]] = {**{k: it[k] for k in ("id", "url", "title", "posted")}, "country": "슬로바키아", "office": "질리나 지방청",
                                   "docKind": code, "kindKo": ko, "company": co, "matchedBy": "제목", "tier": tier,
                                   **({"name": title_name(it["title"])} if title_name(it["title"]) else {}),
                                   "baseline": True, "firstSeen": stamp, "lastSeen": stamp}
            continue
        todo.append(it)
    read = 0
    for it in todo:
        if read >= PDF_MAX:
            check["deferred"] += 1   # 다음 실행에
            continue
        if read:
            sleep(PAUSE)
        read += 1
        text, err = None, None
        try:
            pr = get(it["url"], headers=UA, timeout=60)
            if pr.status_code != 200:
                err = f"HTTP {pr.status_code}"
            else:
                text = pdf(pr.content) or ""
        except Exception as e:  # noqa: BLE001
            err = type(e).__name__
        if err is not None:
            retry[it["id"]] = retry.get(it["id"], 0) + 1
            if retry[it["id"]] < RETRY_MAX:
                continue
            check["unread"] += 1   # 세 번 못 받으면 제목만으로
            text = ""
        check["read"] += 1 if err is None else 0
        mark(it["id"])
        if err is None:   # 실제 PDF에서 칸이 읽히는지(출입처 아닌 공고 포함) — 건수만
            f = fields(text, it["title"]) if text.strip() else {}
            check["textless"] += 0 if text.strip() else 1
            check["table"] += 1 if f.get("table") else 0
            check["proposer"] += 1 if f.get("proposer") else 0
        rec = assess(it, text)
        if rec is None:
            continue
        if not text:
            rec["unreadPdf"] = err or "본문 글자 없음(스캔)"
        rec.update(firstSeen=stamp, lastSeen=stamp)
        known[rec["id"]] = rec
        check["mention" if rec["matchedBy"] == "본문 언급" else "beat"] += 1
        stale = bool(rec.get("posted")) and rec["posted"] < stale_from
        if stale:
            rec["stale"] = True
        elif rec["id"] not in have:
            events.append(event_of(rec, stamp))
            have.add(rec["id"])
    probe = probe_of(prev.get("probe"), get, sleep, pdf, stamp, bool(todo))
    failed_reads = sum(1 for it in todo[:PDF_MAX] if it["id"] in retry)
    check["status"] = "partial" if failed_reads else "ok"
    if failed_reads:
        check["error"] = f"PDF {failed_reads}건 못 받음(다음 실행에 다시)"
    return {"check": check, "seen": seen[-SEEN_MAX:], "retry": retry, "notices": list(known.values()), "events": events,
            "baselineAt": prev.get("baselineAt") or stamp, "probe": probe}



def czech_rows(page):
    """체코 IS EIA 최근 변경 목록 한 쪽 → [{code, name, authority, categorization, state, lastChange}] (변경 시각 순서 그대로)."""
    out = []
    starts = list(CZ_ROW_START.finditer(page or ""))
    for i, m in enumerate(starts):
        chunk = page[m.start(): starts[i + 1].start() if i + 1 < len(starts) else len(page)]
        a = re.search(r'<a href="/eiasea/detail/EIA_(' + CZ_CODE + r')(?:\?lang=\w+)?"[^>]*>(.*?)</a>', chunk, re.S)
        if not a:
            continue

        def cell(key):
            for label in CZ_LIST_LABELS[key]:
                x = re.search(r"<i>\s*" + re.escape(label) + r"\s*</i>\s*</td>\s*<td[^>]*>(.*?)</td>", chunk, re.S)
                if x:
                    return tidy(x.group(1))
            return None
        raw = cell("lastChange")
        out.append({"code": a.group(1), "name": tidy(a.group(2)), "authority": cell("authority"),
                    "categorization": cell("categorization"), "state": cell("state"), "lastChange": cz_when(raw), "lastRaw": raw})
    return out


MONTHS_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def cz_when(s):
    """체코 화면의 변경 시각 → 'YYYY-MM-DDTHH:MM'. 12-07 첫 실행: GitHub 실행기에서 받은 목록은 10줄인데 변경 시각을 하나도 못 읽었다
    (기자 브라우저에서는 '04.12.2026 14:05') — 언어·지역 설정에 따라 꼴이 다를 수 있어 몇 가지 꼴을 받는다. 못 읽으면 None(원문 글자로 변경을 가린다)."""
    s = (s or "").strip()
    m = re.match(r"(\d{1,2})\.\s*(\d{1,2})\.\s*(\d{4})\s+(\d{1,2}):(\d{2})", s)
    if m:
        d, mo, y, h, mi = m.groups()
        return f"{y}-{int(mo):02d}-{int(d):02d}T{int(h):02d}:{mi}"
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})", s)
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}T{m.group(4)}:{m.group(5)}"
    # 12-07 둘째 실행 진단: GitHub 실행기가 받은 꼴은 'Mon Dec 07 09:13:13 CET 2026'(Java 기본 날짜 글자) — 현지 시각 그대로 적는다
    m = re.match(r"[A-Za-z]{3}\s+([A-Za-z]{3})\s+(\d{1,2})\s+(\d{1,2}):(\d{2})(?::\d{2})?\s+[A-Z]{2,5}\s+(\d{4})", s)
    if m and m.group(1).title() in MONTHS_EN:
        mo, d, h, mi, y = m.groups()
        return f"{y}-{MONTHS_EN.index(mo.title()) + 1:02d}-{int(d):02d}T{int(h):02d}:{mi}"
    m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{2,4}),?\s+(\d{1,2}):(\d{2})(?::\d{2})?\s*([AP]M)?", s, re.I)
    if m:
        mo, d, y, h, mi, ap = m.groups()
        y = int(y) + (2000 if len(y) == 2 else 0)
        h = int(h) % 12 + (12 if (ap or "").upper() == "PM" else 0) if ap else int(h)
        return f"{y}-{int(mo):02d}-{int(d):02d}T{h:02d}:{mi}"
    return None


def czech_detail(page):
    """상세 화면 → 사업 이름·신청인(Developer)·사업자 번호·장소(마을)·관할·단계·문서(최근 5개)."""
    page = page or ""

    def val(key):
        for label in CZ_DETAIL_LABELS[key]:
            m = re.search(r'<td class="label">\s*' + re.escape(label) + r'\s*</td>\s*<td class="value"[^>]*>(.*?)</td>', page, re.S)
            if m:
                return tidy(m.group(1))
        return None
    loc = ""
    for start, end in (("Location:", "Competent authority:"), ("Umístění:", "Příslušný úřad:")):
        if start in page:
            loc = page.split(start, 1)[1].split(end, 1)[0]
            break
    places = []
    for row in re.findall(r"<tr>(.*?)</tr>", loc, re.S):
        cells = [tidy(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
        if len(cells) >= 3 and cells[2]:
            places.append(cells[2])   # Kraj · Okres · Obec · Katastr — 마을(Obec)
    docs = []
    for label, href, file, size, when in re.findall(
            r'<td class="label">\s*([^<]{3,90}?):\s*</td>\s*<td class="value"[^>]*>\s*<a[^>]*href="(/eiasea/download/[^"]+)"[^>]*>([^<]+)</a>'
            r"\s*\(([^)]*)\)\s*-\s*([^<]{6,30})</td>", page):
        docs.append({"label": tidy(label), "file": file.strip(), "url": CZ_SITE + href, "size": size.strip(), "at": cz_when(when) or tidy(when)})
    docs.sort(key=lambda x: x["at"], reverse=True)
    return {"name": val("name"), "state": val("state"), "categorization": val("categorization"),
            "authority": val("authority"), "developer": val("developer"), "cin": val("cin"),
            "lastChange": cz_when(val("lastChange")), "places": list(dict.fromkeys(places)), "docs": docs[:5]}


def czech_assess(row, det):
    """출입처 신청(Developer 칸) 또는 사업 이름에 출입처 이름 → 기록. 아니면 None(체코는 마을 이름만으로 잡지 않는다)."""
    name = det.get("name") or row.get("name") or ""
    company = beat_of(det.get("developer")) or beat_of(name)
    if not company:
        return None
    how = "신청인" if beat_of(det.get("developer")) else "사업 이름(신청인은 다른 회사)" if det.get("developer") else "사업 이름"
    state = det.get("state") or row.get("state") or ""
    ko, tier = CZ_STATES.get(state.lower(), (state or "단계 미기재", "B"))
    return {"id": f"czeia:{row['code']}", "country": "체코", "office": det.get("authority") or row.get("authority") or "",
            "code": row["code"], "name": name, "developer": det.get("developer"), "cin": det.get("cin"), "places": det.get("places") or [],
            "categorization": det.get("categorization") or row.get("categorization"), "state": state, "kindKo": ko, "tier": tier,
            "company": company, "matchedBy": how, "lastChange": row.get("lastChange"), "posted": (row.get("lastChange") or "")[:10] or None,
            "docs": det.get("docs") or [], "url": CZ_DETAIL.format(code=row["code"])}


def czech_line(x):
    doc = (x.get("docs") or [None])[0]
    return " · ".join(p for p in (
        f"체코 환경영향평가 정보시스템 {x.get('kindKo') or '단계'}({(x.get('lastChange') or '')[:16].replace('T', ' ')} 갱신) · 사업 「{(x.get('name') or '')[:200]}」({x['code']})",
        x.get("developer") and f"신청인(Developer) {x['developer'][:160]}",
        x.get("places") and f"장소 {', '.join(x['places'][:4])}",
        x.get("office") and f"관할 {x['office']}",
        x.get("categorization") and f"분류 {x['categorization']}",
        doc and f"새 문서 {doc['label']} {doc['file']}({doc['at'].replace('T', ' ')})",
        x.get("matchedBy") not in (None, "신청인") and f"출입처 이름은 {x['matchedBy']}에") if p)


def czechia(now, prev, get, sleep, stamp):
    """체코 IS EIA 최근 변경 목록(GET 쪽 번호만 — 검색은 POST 양식이라 쓰지 않는다) → 부분 결과(check·czSeen·notices·events)."""
    check = {"source": CZ_LABEL, "status": "ok", "pages": 0, "listed": 0, "new": 0, "read": 0, "beat": 0, "deferred": 0, "errors": 0}
    # 원문 글자로 적어 둔 변경('raw:Mon Dec 07 09:13:13 CET 2026')은 지금 읽을 수 있으면 시각으로 바꿔 둔다 — 같은 변경을 다시 읽지 않게
    seen = {k: ((cz_when(v[4:]) or v) if v.startswith("raw:") else v) for k, v in (prev.get("czSeen") or {}).items() if isinstance(v, str)}
    # 다음 실행으로 넘긴 변경(상세 상한·상세 실패) — 12-07 push: 첫 쪽이 모두 본 변경이라 1쪽에서 멈춰, 앞 실행이 넘긴 20건(2~4쪽)을 다시 못 봤다.
    # 넘긴 변경이 남아 있으면 그 줄을 찾을 때까지 쪽을 더 읽는다. 넘긴 목록이 없던 옛 저장본은 한 번 끝 쪽까지 읽는다(잃은 20건 되찾기).
    pending = {k: v for k, v in (prev.get("czPending") or {}).items() if isinstance(v, str)}
    catch_up = bool(prev.get("czSeen")) and "czPending" not in prev
    known = {x["id"]: x for x in prev.get("notices") or [] if isinstance(x, dict) and str(x.get("id") or "").startswith("czeia:")}
    events = [e for e in prev.get("events") or [] if isinstance(e, dict) and str(e.get("id") or "").startswith("czeia:")]
    have = {e["id"] for e in events}
    rows, err = [], None
    for p in range(1, CZ_PAGES + 1):
        if p > 1:
            sleep(CZ_PAUSE)
        try:
            r = get(CZ_LIST.format(p=p), headers=UA, timeout=40)
        except Exception as e:  # noqa: BLE001
            err = type(e).__name__
            break
        if r.status_code != 200:
            err = f"HTTP {r.status_code}"
            break
        got = czech_rows(r.text)
        if not got:
            err = None if rows else "목록 0줄(화면 모양 바뀜?)"
            break
        rows += got
        check["pages"] = p
        listed = {x["code"] for x in rows}
        # 이 쪽은 모두 본 변경 — 더 옛 쪽은 안 읽는다(넘긴 변경을 아직 못 찾았거나 옛 저장본 되찾기면 계속)
        if (all(seen.get(x["code"]) == (x.get("lastChange") or (f"raw:{x['lastRaw']}" if x.get("lastRaw") else "?")) for x in got)
                and not (set(pending) - listed) and not catch_up):
            break
    if not rows:
        check.update(status="failed", error=err or "목록 0줄")
        return {"check": check, "czSeen": seen, "czPending": pending, "notices": list(known.values()), "events": events, "czBaselineAt": prev.get("czBaselineAt")}
    if err:
        check.update(status="partial", error=f"{check['pages'] + 1}쪽 {err}")
    check["listed"] = len(rows)
    fresh_from = (now - dt.timedelta(days=FRESH_DAYS)).isoformat()[:16]
    for x in rows:   # 변경을 가리는 열쇠: 읽은 시각, 못 읽었으면 원문 글자
        x["changeKey"] = x.get("lastChange") or (f"raw:{x['lastRaw']}" if x.get("lastRaw") else None)
    check["dated"] = sum(1 for x in rows if x.get("lastChange"))
    if rows and not check["dated"]:
        check["dateSample"] = (rows[0].get("lastRaw") or "(칸 없음)")[:40]   # 꼴 진단(날짜 글자뿐)
    todo = [x for x in rows if x.get("changeKey") and seen.get(x["code"]) != x["changeKey"]]
    check["new"] = len(todo)
    todo.sort(key=lambda x: 0 if (beat_of(x["name"]) or CZ_HINT.search(x["name"] or "") or CZ_REGION.search(x.get("authority") or "")) else 1)
    read = 0
    # 넘긴 변경 목록은 이번 todo로 새로 쓴다 — 목록에서 사라진(더 새 변경이 덮은) 넘긴 변경은 다음 실행의 새 변경으로 잡힌다.
    # 쪽 상한 안에서 못 찾은 넘긴 변경(목록이 많이 밀림)은 버리지 않고 남긴다(쪽 상한까지 계속 찾는다)
    pending = {k: v for k, v in pending.items() if k not in {x["code"] for x in rows}}
    if catch_up:
        check["catchUp"] = True
    streak = 0
    for x in todo:
        if read >= CZ_DETAIL_MAX or streak >= CZ_FAIL_STREAK:
            check["deferred"] += 1   # 다음 실행에
            pending[x["code"]] = x["changeKey"]
            continue
        sleep(CZ_FAIL_WAIT if streak else CZ_PAUSE)
        read += 1
        try:
            d = get(CZ_DETAIL.format(code=x["code"]), headers=UA, timeout=40)
            if d.status_code != 200:
                raise RuntimeError(f"HTTP {d.status_code}")
        except Exception as e:  # noqa: BLE001
            check["errors"] += 1   # 다음 실행에 다시(본 것으로 적지 않는다)
            check.setdefault("errorSample", cz_why(e))
            pending[x["code"]] = x["changeKey"]
            streak += 1
            if streak >= CZ_FAIL_STREAK:
                check["stoppedAfterFails"] = True
            continue
        streak = 0
        check["read"] += 1
        seen[x["code"]] = x["changeKey"]
        det = czech_detail(d.text)
        if not x.get("lastChange") and det.get("lastChange"):
            x["lastChange"] = det["lastChange"]   # 목록 시각을 못 읽었으면 상세의 '마지막 수정 시각'으로
        rec = czech_assess(x, det)
        if rec is None:
            continue
        old = known.get(rec["id"]) or {}
        known[rec["id"]] = {**rec, "firstSeen": old.get("firstSeen") or stamp, "lastSeen": stamp}
        check["beat"] += 1
        eid = f"{rec['id']}:{x.get('lastChange') or x['changeKey']}"
        if x.get("lastChange") and x["lastChange"] < fresh_from:
            known[rec["id"]]["stale"] = True   # 14일 넘게 지난 변경이 처음 보임 — 목록에만
        elif eid not in have:
            events.append({"id": eid, "notice": rec["id"], "kind": f"체코 공장 환경영향평가 {rec['kindKo']}", "tier": rec["tier"],
                           "company": rec["company"], "country": "체코", "date": rec["posted"], "detectedAt": stamp, "url": rec["url"],
                           "text": czech_line(rec) + " · 체코 정부 공개 기록(절차 단계 — 허가·착공·투자 확정 아님, 규모·일정은 첨부 문서·회사 확인)"})
            have.add(eid)
    if check["errors"] and check["status"] == "ok":
        check.update(status="partial", error=f"상세 {check['errors']}건 못 받음(다음 실행에 다시)")
    seen = dict(list(seen.items())[-CZ_SEEN_MAX:])
    check["pending"] = len(pending)
    return {"check": check, "czSeen": seen, "czPending": dict(list(pending.items())[-CZ_SEEN_MAX:]), "notices": list(known.values()), "events": events,
            "czBaselineAt": prev.get("czBaselineAt") or stamp}


def hu_cards(page):
    """문서고 결과 한 쪽 → [{id, title, posted, summary, category, source, docs}] (화면 순서 그대로)."""
    out = []
    for head, body in HU_CARD.findall(page or ""):
        mid = re.search(r"Rendszeren belüli azonosító:\s*</b>\s*(\d+)", body)
        if not mid:
            continue
        posted = re.search(r"Közzététel ideje:\s*</b>\s*(\d{4})\.(\d{2})\.(\d{2})", head + body)
        title = re.sub(r"\s*-\s*Közzététel ideje:.*$", "", tidy(head)).strip(" -")
        summ = re.search(r'views-label-field-tajekoztato">[^<]*</span>\s*<span class="field-content">(.*?)</span>\s*</div>', body, re.S)
        cat = re.search(r"Kategória, típus:\s*</b>(.*?)</p>", body, re.S)
        src = re.search(r"Dokumentum forrása:\s*</b>(.*?)</p>", body, re.S)
        docs = [{"label": tidy(lab), "url": HU_SITE + html.unescape(href), "size": tidy(size)}
                for href, lab, size in re.findall(r'<a href="(/system/files/dokumentum/[^"]+)"[^>]*>(.*?)</a>\s*</span>\s*</td>\s*<td>([^<]*)</td>', body, re.S)]
        out.append({"id": f"huk:{mid.group(1)}", "media": mid.group(1), "title": title, "posted": iso(posted.group(3), posted.group(2), posted.group(1)) if posted else None,
                    "summary": tidy(summ.group(1)) if summ else None, "category": hu_category(tidy(cat.group(1))) or None if cat else None,
                    "source": tidy(src.group(1)) if src else None, "docs": docs[:4]})
    return out


def hu_kind(x):
    """제목·안내·분류로 단계와 등급. 환경 허가 절차 시작 A, 환경 결정·건축·용수 허가·증설 단계 건물 소방 B, 그 밖의 소방·안내 C."""
    t = " ".join(v for v in (x.get("title"), x.get("summary"), x.get("category")) if v)
    if HU_NATURE.search(" ".join(v for v in (x.get("title"), x.get("summary")) if v)):
        return "자연 보호 허가(둥지 제거·벌목 등 — 공장 증설·배출과 별개)", "C"
    if HU_ENV.search(t):
        if HU_INSPECT.search(x.get("title") or ""):   # 12-07 첫 실행: 'FE/KTF/11783-4/2026 … 2026.11.25-i helyszíni ellenőrzéséről készült jelentés'
            return "환경 현장 점검 보고(당국 점검)", "B"
        # 12-13: 'rácalmási gumiabroncsgyár bővítése IV. ütem előzetes vizsgálati eljárás'(공장 4단계 증설 환경영향 선별)가 신청 낱말이 없어 '환경 공고' B로 묻혔다
        if re.search(r"előzetes\s+vizsgálat", t, re.I) and HU_PHASE.search(t):
            if re.search(r"munkásszáll", t, re.I):
                return "노동자 숙소 증설 환경영향 사전 검토(선별)", "B"
            return "공장 증설 환경영향 사전 검토(선별) — 증설 계획 공개", "A"
        if HU_DECISION.search(x.get("title") or "") and not HU_START.search(x.get("title") or ""):
            return "환경 허가 결정", "B"
        if HU_START.search(t):
            return "환경 허가 절차 시작(대기 배출·통합 환경 허가 등)", "A"
        return "환경 공고", "B"
    if HU_BUILD.search(t):
        return "건축·용수 허가 공고", "B"
    if HU_FIRE.search(t):
        return ("증설 단계 건물 소방 설비 허가" if HU_PHASE.search(t) else "소방 설비 허가"), ("B" if HU_PHASE.search(t) else "C")
    return "기타 공고·안내", "C"


def hu_gloss(*texts):
    s = " ".join(t for t in texts if t)
    out = []
    for rx, ko in HU_GLOSS:
        m = re.search(rx, s, re.I)
        if m and ko not in [k for _, k in out]:
            out.append((m.group(0), ko))
    return " · ".join(f"{w}={ko}" for w, ko in out[:8])


def hu_category(s):
    """문서고 '분류' 칸 → 겹친 분류어 하나로. 12-07 운영: 'Hirdetmény - környezetvédelmi, Hirdetmény - környezetvédelmi, természetvédelmi,
    hulladékgazdálkodási' — 분류어 두 개('…környezetvédelmi'와 '…környezetvédelmi, természetvédelmi, …')가 붙어 앞말이 되풀이돼 읽혔다.
    분류어는 대문자로 시작하므로 그 앞 쉼표에서만 자르고, 다른 분류어의 앞부분일 뿐인 것은 뺀다(순서 유지)."""
    terms = [t.strip() for t in re.split(r",\s*(?=[A-ZÁÉÍÓÖŐÚÜŰ])", str(s or "")) if t.strip()]
    keep = [t for i, t in enumerate(terms)
            if t not in terms[:i] and not any(o != t and o.startswith(t + ",") for o in terms)]
    return ", ".join(keep)


def hu_line(x):
    doc = (x.get("docs") or [None])[0]
    return " · ".join(p for p in (
        f"헝가리 {x.get('source') or '정부 기관'} {x.get('kindKo') or '공고'}({x.get('posted') or '게시일 미기재'} 게시) · 「{(x.get('title') or '')[:300]}」",
        x.get("summary") and x["summary"] != x.get("title") and f"안내 「{x['summary'][:300]}」",
        x.get("category") and f"분류 {hu_category(x['category'])[:120]}",
        doc and f"문서 {doc['label']}({doc['size']})",
        x.get("gloss") and f"낱말 풀이 {x['gloss']}") if p)


def hungary(now, prev, get, sleep, stamp):
    """헝가리 정부 기관 문서고(GET 거르기 화면)에서 출입처 이름으로 거른 공고 → 부분 결과(check·notices·events·huBaselineAt)."""
    check = {"source": HU_LABEL, "status": "ok", "pages": 0, "listed": 0, "new": 0, "beat": 0}
    known = {x["id"]: x for x in prev.get("notices") or [] if isinstance(x, dict) and str(x.get("id") or "").startswith("huk:")}
    events = [e for e in prev.get("events") or [] if isinstance(e, dict) and str(e.get("id") or "").startswith("huk:")]
    have = {e["id"] for e in events}
    first = not prev.get("huBaselineAt")
    fresh_from = (now.date() - dt.timedelta(days=FRESH_DAYS)).isoformat()
    cards, err, taken = [], None, set()
    for q, company in HU_QUERIES:
        for p in range(HU_PAGES):
            if p or cards:
                sleep(HU_PAUSE)
            try:
                r = get(HU_LIST.format(q=q, p=p), headers=UA, timeout=40)
            except Exception as e:  # noqa: BLE001
                err = type(e).__name__
                break
            if r.status_code != 200:
                err = f"HTTP {r.status_code}"
                break
            got = hu_cards(r.text)
            if not got:
                break
            fresh = [c for c in got if c["id"] not in taken]   # 두 검색에 같은 공고가 나오면 한 번만(12-20 검색 둘)
            taken.update(c["id"] for c in fresh)
            cards += [(c, company) for c in fresh]
            check["pages"] += 1
            if f"page={p + 1}" not in r.text:   # 다음 쪽 링크가 없으면 끝
                break
    if not cards:
        check.update(status="failed", error=err or "결과 0건(화면 모양 바뀜?)")
        return {"check": check, "notices": list(known.values()), "events": events, "huBaselineAt": prev.get("huBaselineAt")}
    if err:
        check.update(status="partial", error=f"{check['pages'] + 1}쪽 {err}")
    check["listed"] = len(cards)
    for c, company in cards:
        if c["id"] in known:
            k = known[c["id"]]
            k["lastSeen"] = stamp
            if c.get("category") and c["category"] != k.get("category"):
                k["category"] = c["category"]   # 저장된 분류 칸도 겹친 앞말을 접은 꼴로(12-12) — 레이더 화면은 이 칸을 그대로 보인다
            # 분류 규칙이 바뀌면 저장된 공고에도 다시 매긴다(12-07: 11-26 현장 점검 보고가 #1507 전 규칙의 '환경 공고'로 남았다) — 사건 글자도 같이
            ko, tier = hu_kind(c)
            g = hu_gloss(c["title"], c.get("summary"))
            if (ko, tier) != (k.get("kindKo"), k.get("tier")) or (g and g != k.get("gloss")):
                k.update(kindKo=ko, tier=tier, **({"gloss": g} if g else {}))
                for e in events:
                    if e.get("id") == k["id"]:
                        e.update(kind=f"헝가리 공장 {ko}", tier=tier, text=hu_line(k) + " · 헝가리 정부 공개 공고(허가 절차 — 가동·투자 확정 아님, 규모·일정은 원문 PDF·회사 확인)")
                check["rekinded"] = check.get("rekinded", 0) + 1
            continue
        t = " ".join(v for v in (c["title"], c.get("summary")) if v)
        accept = HU_ACCEPT.get(company)
        if not accept or not accept.search(t):
            continue   # 이름만 비슷한 문서(출입처 법인·공장 주소가 없는 것)는 뺀다
        check["new"] += 1
        ko, tier = hu_kind(c)
        rec = {**c, "country": "헝가리", "company": company, "kindKo": ko, "tier": tier, "matchedBy": "공고 제목·안내",
               "firstSeen": stamp, "lastSeen": stamp}
        g = hu_gloss(c["title"], c.get("summary"))
        if g:
            rec["gloss"] = g
        recent = (c.get("posted") or "") >= fresh_from
        if first and not recent:
            rec["baseline"] = True   # 첫 실행 기준선(게시 14일 안·앞날은 새 항목)
        known[rec["id"]] = rec
        check["beat"] += 1
        if rec.get("baseline") or rec["id"] in have:
            continue
        if not recent:
            rec["stale"] = True   # 기준선 뒤 처음 보인 옛 공고 — 목록에만
            continue
        events.append({"id": rec["id"], "kind": f"헝가리 공장 {ko}", "tier": tier, "company": company, "country": "헝가리", "date": rec.get("posted"),
                       "detectedAt": stamp, "url": (rec["docs"][0]["url"] if rec.get("docs") else HU_SITE + f"/medianezet/{rec['media']}"),
                       "text": hu_line(rec) + " · 헝가리 정부 공개 공고(허가 절차 — 가동·투자 확정 아님, 규모·일정은 원문 PDF·회사 확인)"})
        have.add(rec["id"])
    return {"check": check, "notices": list(known.values()), "events": events, "huBaselineAt": prev.get("huBaselineAt") or stamp}


def mx_pdf_text(content):
    from pypdf import PdfReader
    return "\n".join((pg.extract_text() or "") for pg in PdfReader(io.BytesIO(content)).pages[:MX_PAGES])


def mx_beat(s):
    for name, rx in MX_BEATS:
        if rx.search(s or ""):
            return name
    return None


def mx_date(text):
    """관보 머리 'Ciudad de México, a 03 de julio de 2025' → YYYY-MM-DD(첫 번째)."""
    m = MX_DATE.search(text or "")
    if not m or m.group(2).lower() not in MX_MONTHS:
        return None
    try:
        return dt.date(int(m.group(3)), MX_MONTHS[m.group(2).lower()], int(m.group(1))).isoformat()
    except ValueError:
        return None


# 12-19 운영: 관보 62/26호는 머리 날짜('Ciudad de México, a … de … de 2026')를 못 읽어 기아 결정 줄이 '날짜 미기재'로만 나왔다 — 절 제목에는
# 다루는 기간이 있다('RESOLUTIVOS EMITIDOS …, DEL 10 AL 16 DE DICIEMBRE DE'(해는 잘림)). 게재일 대신 그 기간의 끝을 따로 적는다(게재일 아님)
MX_SPAN_END = re.compile(r"\bAL\s+(\d{1,2})\s+DE\s+([A-ZÁÉÍÓÚÑ]+)(?:\s+DE(?:L)?\s+(\d{4}))?", re.I)


def mx_span_end(head, year, today):
    """절 제목의 'DEL 10 AL 16 DE DICIEMBRE DE 2026' → 기간 끝 YYYY-MM-DD. 해가 잘렸으면 관보 해(year), 그 날이 오늘보다 뒤면 한 해 앞."""
    m = MX_SPAN_END.search(head or "")
    if not m:
        return None
    mon = MX_MONTHS.get(m.group(2).lower().replace("á", "a").replace("é", "e").replace("í", "i").replace("ó", "o").replace("ú", "u"))
    if not mon:
        return None
    try:
        d = dt.date(int(m.group(3) or year), mon, int(m.group(1)))
        if not m.group(3) and today and d > today:
            d = d.replace(year=d.year - 1)
        return d.isoformat()
    except ValueError:
        return None


MX_SUFFIX = re.compile(r"S\.?\s?A\.?\s?P\.?\s?I\.?(?:\s+DE\s+C\.?\s?V\.?)?|S\.?\s?DE\s+R\.?\s?L\.?(?:\s+DE\s+C\.?\s?V\.?)?|S\.?\s?A\.?\s+DE\s+C\.?\s?V\.?|"
                       r"S\.?\s?A\.?\s?B\.?(?:\s+DE\s+C\.?\s?V\.?)?|\bS\.\s?A\.|\bS\.\s?C\.|\bA\.\s?C\.", re.I)


def mx_rows(text):
    """관보 글 → 사업 열쇠(clave)마다 (열쇠, 절 제목, 신청인 칸, 줄 전체 글). 신청인 칸은 열쇠 바로 뒤부터 법인 꼬리(S.A. DE C.V. 등)까지,
    꼬리가 없으면 열쇠 뒤 첫 줄. 줄 전체는 이 열쇠의 앞 줄머리부터 다음 열쇠가 든 줄 앞까지(사업 설명 포함)."""
    text = text or ""
    keys = list(MX_CLAVE.finditer(text))
    heads = [(m.start(), re.sub(r"\s+", " ", m.group(1)).strip()) for m in MX_SECTION.finditer(text)]
    line_start = lambda pos: text.rfind("\n", 0, pos) + 1
    out = []
    for i, m in enumerate(keys):
        begin = line_start(m.start())
        if i:
            begin = max(begin, keys[i - 1].end())
        end = line_start(keys[i + 1].start()) if i + 1 < len(keys) else len(text)
        end = max(end, m.end())
        after = text[m.end():end]
        suf = MX_SUFFIX.search(after[:220])
        prom = after[:suf.end()] if suf else after.split("\n", 1)[0]
        head = next((h for pos, h in reversed(heads) if pos < m.start()), "")
        out.append((m.group(0), head, re.sub(r"\s+", " ", prom).strip()[:160], re.sub(r"\s+", " ", text[begin:end]).strip()))
    return out


def mx_kind(head):
    h = (head or "").upper()
    if "INGRESAD" in h:
        return "연방 환경영향평가 신청 접수", "A"
    if "RESOLUTIV" in h or "RESUEL" in h:
        return "연방 환경영향평가 결정", "B"
    return "연방 환경영향평가 관보 줄", "B"


def mx_fetch(get, sleep, y, n, paused=True):
    """관보 한 호 → (응답 또는 None, 오류). 404는 (None, None) — 아직 없는 호."""
    if paused:
        sleep(MX_PAUSE)
    try:
        r = get(MX_PDF.format(y=y, n=n, yy=y % 100), headers=UA, timeout=90)
    except Exception as e:  # noqa: BLE001
        return None, type(e).__name__
    if r.status_code == 404:
        return None, None
    if r.status_code != 200:
        return None, f"HTTP {r.status_code}"
    return r, None


def mexico(now, prev, get, sleep, stamp, pdf=mx_pdf_text):
    """멕시코 환경부 환경영향평가 주간 관보 → 부분 결과(check·notices·events·mx 상태)."""
    check = {"source": MX_LABEL, "status": "ok", "read": 0, "new": 0, "beat": 0}
    st = dict(prev.get("mx") or {})
    known = {x["id"]: x for x in prev.get("notices") or [] if isinstance(x, dict) and str(x.get("id") or "").startswith("mx:")}
    events = [e for e in prev.get("events") or [] if isinstance(e, dict) and str(e.get("id") or "").startswith("mx:")]
    have = {e["id"] for e in events}
    # 12-19 운영: 기간 끝 규칙(#2165)보다 먼저(12-18) 저장된 기아 62/26호 줄은 다시 읽지 않는 호라 kr 화면에 여전히 '게재일 미기재'만 —
    # 저장된 절 제목으로 기간 끝을 채우고, 같은 줄의 레이더 사건 글도 같은 말로 고친다(여러 번 돌아도 같은 결과)
    for rec in known.values():
        if rec.get("posted") or rec.get("spanEnd"):
            continue
        gy = re.match(r"\d+/(\d{2})$", str(rec.get("gaceta") or ""))
        span = mx_span_end(rec.get("section"), 2000 + int(gy.group(1)) if gy else now.year, now.date())
        if span:
            rec["spanEnd"] = span
            for e in events:
                if e["id"] == rec["id"] and not e.get("date"):
                    e["text"] = str(e.get("text") or "").replace("호(날짜 미기재)", f"호(게재일 미기재 — 절에 적힌 기간 끝 {span})", 1)
    fresh_from = (now.date() - dt.timedelta(days=FRESH_DAYS)).isoformat()
    y = now.year
    first = not st.get("last")
    got, err = [], None    # [(해, 번호, 응답)]
    if first:
        # 올해 번호 하나를 찾는다(ISO 주 +10 ~ −6, 처음 200), 그 위로 404까지 올라가 가장 큰 번호 — 그 번호와 앞 두 호만 읽는다
        week, hit = now.isocalendar()[1], None
        for i, n in enumerate(range(week + MX_GUESS_AHEAD, max(week - MX_GUESS_BACK, 0), -1)):
            r, e = mx_fetch(get, sleep, y, n, paused=bool(i))
            if e:
                err = e
                break
            if r is not None:
                hit = (n, r)
                break
        if hit:
            last, lastr = hit
            for n in range(hit[0] + 1, hit[0] + 1 + MX_GUESS_AHEAD):
                r, e = mx_fetch(get, sleep, y, n)
                if e or r is None:
                    err = err or e
                    break
                last, lastr = n, r
            got = [(y, last, lastr)]
            for n in range(last - 1, max(last - 1 - MX_FIRST_BACK, 0), -1):
                r, e = mx_fetch(get, sleep, y, n)
                if r is not None:
                    got.append((y, n, r))
            st.update(year=y, last=last)
    else:
        ly, last = int(st.get("year") or y), int(st["last"])
        for i in range(MX_AHEAD):
            r, e = mx_fetch(get, sleep, ly, last + 1, paused=bool(i))
            if e:
                err = e
                break
            if r is None:
                if ly < y:              # 지난해 마지막 호까지 읽었으면 올해 1호부터(연말 호를 건너뛰지 않는다)
                    ly, last = y, 0
                    continue
                break
            last += 1
            got.append((ly, last, r))
            st.update(year=ly, last=last)
    if not got and (first or err):
        check.update(status="failed", error=err or "올해 관보 번호를 못 찾음")
        return {"check": check, "notices": list(known.values()), "events": events, "mx": st}
    if err:
        check.update(status="partial", error=err)
    check["last"] = st.get("last")
    for gy, n, r in sorted(got, key=lambda g: g[:2]):
        try:
            text = pdf(r.content) or ""
        except Exception as e:  # noqa: BLE001
            check["unread"] = check.get("unread", 0) + 1
            check.update(status="partial", error=f"{n}호 PDF {type(e).__name__}")
            continue
        check["read"] += 1
        day = mx_date(text)
        url = MX_PDF.format(y=gy, n=n, yy=gy % 100)
        rows = mx_rows(text)
        # 12-08 첫 실행(59·58·57호 출입처 줄 0): 줄을 읽기는 했는지 보이게 — 호마다 게재일·사업 열쇠 줄 수(알림 호는 0이 정상)
        check.setdefault("issues", []).append({"n": n, "year": gy, "date": day, "rows": len(rows), "chars": len(text)})
        check["rows"] = check.get("rows", 0) + len(rows)
        for clave, head, after, body in rows:
            who = mx_beat(after)
            how = "신청인" if who else None
            if not who:
                who = mx_beat(body)
                how = "사업 설명 언급" if who else None
            if not who:
                continue
            rid = f"mx:{clave}:{gy % 100:02d}-{n}"     # 호 번호는 해마다 새로 — 해를 붙인다
            check["beat"] += 1
            if rid in known:
                known[rid]["lastSeen"] = stamp
                continue
            ko, tier = mx_kind(head)
            if how != "신청인":
                tier = "C"
            span = None if day else mx_span_end(head, gy, dt.date.fromisoformat(stamp[:10]))
            rec = {"id": rid, "country": "멕시코", "company": who, "code": clave, "kindKo": ko, "tier": tier, "matchedBy": how,
                   "posted": day, "gaceta": f"{n}/{gy % 100:02d}", "section": head[:200], "promovente": after[:160],
                   "snippet": body[:600], "url": url, "firstSeen": stamp, "lastSeen": stamp, **({"spanEnd": span} if span else {})}
            recent = bool(day) and day >= fresh_from
            if first and not recent:
                rec["baseline"] = True
            known[rid] = rec
            check["new"] += 1
            if rec.get("baseline") or rid in have:
                continue
            if day and not recent:
                rec["stale"] = True
                continue
            events.append({"id": rid, "kind": f"멕시코 공장 {ko}", "tier": tier, "company": who, "country": "멕시코", "date": day,
                           "detectedAt": stamp, "url": url,
                           "text": f"멕시코 환경부 환경영향평가 관보 {rec['gaceta']}호({day or (f'게재일 미기재 — 절에 적힌 기간 끝 {span}' if span else '날짜 미기재')}) · {ko} · 사업 열쇠 {clave} · "
                                   f"{'신청인' if how == '신청인' else '사업 설명'} 줄 「{after[:160]}」 · 대목 「{body[:240]}」"
                                   " · 멕시코 연방 환경부 공개 관보(환경영향평가 신청·결정 — 허가·착공 확정 아님, 규모·일정은 원문 PDF·회사 확인)"})
            have.add(rid)
    return {"check": check, "notices": list(known.values()), "events": events, "mx": st}


def run(now, previous=None, *, get=None, sleep=time.sleep, pdf=pdf_text, mxpdf=None):
    if get is None:
        import requests
        get = requests.get
    prev = previous or {}
    stamp = now.isoformat(timespec="seconds")
    sk = slovakia(now, prev, get, sleep, pdf, stamp)
    sleep(PAUSE)
    cz = czechia(now, prev, get, sleep, stamp)
    sleep(PAUSE)
    hu = hungary(now, prev, get, sleep, stamp)
    sleep(PAUSE)
    # 시험이 PDF 읽기를 바꿔 주면(pdf) 멕시코 관보도 같은 것으로 읽는다(운영은 전 쪽 읽기 mx_pdf_text)
    mx = mexico(now, prev, get, sleep, stamp, mxpdf or (pdf if pdf is not pdf_text else mx_pdf_text))   # 12-08 멕시코 환경부 환경영향평가 주간 관보
    checks = [sk["check"], cz["check"], hu["check"], mx["check"]]
    status = "failed" if all(c["status"] == "failed" for c in checks) else "partial" if any(c["status"] != "ok" for c in checks) else "ok"
    keep_from = (now - dt.timedelta(days=KEEP_EVENTS_DAYS)).isoformat()
    notices = sorted(sk["notices"] + cz["notices"] + hu["notices"] + mx["notices"], key=lambda x: (x.get("posted") or "", x.get("firstSeen") or ""), reverse=True)[:KEEP_NOTICES]
    events = sorted((e for e in sk["events"] + cz["events"] + hu["events"] + mx["events"] if str(e.get("detectedAt")) >= keep_from), key=lambda e: e["detectedAt"], reverse=True)[:150]
    doc = {"schema": SCHEMA, "generatedAt": stamp, "status": status, "checks": checks, "seen": sk["seen"], "retry": sk["retry"],
           "czSeen": cz["czSeen"], "czPending": cz.get("czPending", {}), "notices": notices, "events": events, "list": SK_LIST, "czList": CZ_LIST.format(p=1), "rules": RULES}
    for k in ("baselineAt", "probe"):
        if sk.get(k):
            doc[k] = sk[k]
    if cz.get("czBaselineAt"):
        doc["czBaselineAt"] = cz["czBaselineAt"]
    if hu.get("huBaselineAt"):
        doc["huBaselineAt"] = hu["huBaselineAt"]
    if mx.get("mx"):
        doc["mx"] = mx["mx"]
    return doc


def probe_of(prev, get, sleep, pdf, stamp, paused):
    """알려진 출입처 PDF로 칸 읽기 시험(한 번). 이미 끝났거나 세 번 실패했으면 이전 결과 그대로."""
    if isinstance(prev, dict) and (prev.get("status") == "ok" or int(prev.get("tries") or 0) >= PROBE_TRIES):
        return prev
    tries = int((prev or {}).get("tries") or 0) + 1
    if paused:
        sleep(PAUSE)
    try:
        r = get(PROBE_URL, headers=UA, timeout=60)
        if r.status_code != 200:
            return {"status": f"HTTP {r.status_code}", "tries": tries, "at": stamp, "url": PROBE_URL}
        text = pdf(r.content) or ""
    except Exception as e:  # noqa: BLE001
        return {"status": type(e).__name__, "tries": tries, "at": stamp, "url": PROBE_URL}
    f = fields(text, PROBE_TITLE) if text.strip() else {}
    rec = assess({"id": "probe", "url": PROBE_URL, "title": PROBE_TITLE, "posted": "2026-02-03"}, text) or {}
    return {"status": "ok", "tries": tries, "at": stamp, "url": PROBE_URL, "chars": len(text), "table": bool(f.get("table")),
            "name": f.get("name"), "proposer": f.get("proposer"), "started": f.get("started"), "company": rec.get("company"),
            "matchedBy": rec.get("matchedBy"), "want": PROBE_WANT, "pass": rec.get("company") == PROBE_WANT and rec.get("matchedBy") == "신청인"}


RULES = [
    "슬로바키아 질리나 지방청(Okresný úrad Žilina) 환경과 EIA 게시 목록(minv.sk/?EIA_za_oszp): 기아 슬로바키아(Teplička nad Váhom)·현대모비스 슬로바키아(Gbeľany) 공장이 있는 곳. "
    "새 공고 PDF의 표 칸(사업 이름·장소·사업 종류·신청인)과 선별 절차 시작일·결론을 읽는다.",
    "출입처 이름이 신청인 칸이나 사업 이름에 있으면 출입처 공고 — 주민 알림·(변경) 신고·사업 계획서 접수는 A(공장 변경 계획의 첫 공식 기록), "
    "선별 절차 결론(구속 의견·결정)·최종 의견·이의는 B. 신청인이 다르고 본문에만 나오면 C(본문 언급).",
    "공고는 허가·착공·투자 확정이 아니다(선별 절차는 전면 환경영향평가가 필요한지 정하는 단계). 규모·일정은 원문 PDF와 회사로 확인.",
    "첫 실행은 기준선(옛 공고는 PDF를 받지 않고 제목에 출입처 이름이 있는 것만 목록에) — 게시일 14일 안·앞날은 첫 실행이라도 새 항목. "
    "게시일 45일 넘은 공고가 새로 보이면 목록에만. 조회 실패는 0건이 아니라 미확인.",
    "체코 환경영향평가 정보시스템(CENIA IS EIA): '최근 변경순' 목록 4쪽(GET)과 새로 바뀐 사업의 상세(신청인 Developer·사업자 번호·마을·관할·단계·문서)를 읽는다. "
    "검색은 POST 양식이라 쓰지 않는다. 신청인 칸이나 사업 이름에 출입처 이름(현대차 체코 HMMC·현대모비스·넥센타이어·현대제철 체코·두산스코다파워)이 있으면 "
    "사업 신고서 공개·접수 A, 선별 결론·평가서·공청회·최종 의견 B. 변경이 14일 넘게 지나 처음 보이면 목록에만. 마을 이름만으로는 잡지 않는다.",
    "멕시코 환경부(SEMARNAT) 환경영향평가 주간 관보(Gaceta Ecológica, 12-08): 목록 화면은 robots.txt가 막아 읽지 않고 관보 PDF 호스트(sinat.semarnat.gob.mx:8443)에서 "
    "번호를 직접 잇는다(한 실행에 마지막 번호 위로 3호까지). 사업 열쇠마다 신청인 칸(열쇠 뒤)에 출입처 멕시코 법인 이름이 있으면 새 신청 접수 A·결정 B, 사업 설명에만 나오면 C. "
    "첫 실행은 기준선(게재일 14일 안 호의 출입처 줄은 새 항목). 신청·결정은 허가·착공 확정이 아니다.",
    "헝가리 정부 기관 문서고(kormanyhivatalok.hu): 'Hankook'·'Volta Energy'로 거른 공고(GET 거르기 화면, 결과 쪽 모두) 중 출입처 법인 이름·공장 주소(Hankook tér, "
    "솔루스첨단소재 타타반야 전지박 공장 법인 Volta Energy Solutions Hungary Kft.)가 든 것 — "
    "환경 허가 절차 시작(대기 배출·통합 환경 허가 등)·공장 증설 환경영향 사전 검토 A, 환경 결정·건축·용수 허가·증설 단계 건물 소방 설비 B, 그 밖의 소방·안내 C. 첫 실행은 기준선(게시 14일 안은 새 항목).",
]


def main():
    import private_store
    now = dt.datetime.now(KST)
    token = os.environ.get("MCP_ACCESS_TOKEN", "").strip()
    previous = None
    if token:
        try:
            previous = private_store.get("eu-site-permits", token)
        except private_store.StoreError as e:
            print(f"::warning title=eu-site-permits-state::이전 상태 조회 실패({e}) — 이번 실행은 기준선")
    doc = run(now, previous)
    c, z = doc["checks"][0], doc["checks"][1]
    new = [e for e in doc.get("events") or [] if e.get("detectedAt") == doc["generatedAt"]]
    print(f"::notice title=eu-site-permits::상태 {doc['status']} · 이번 새 이벤트 {len(new)} · {c['source']} {c['status']} {c['listed']}줄 · 새 공고 {c['new']} · PDF 읽음 {c['read']}"
          f"(표 칸 {c.get('table', 0)} · 신청인 칸 {c.get('proposer', 0)} · 글자 없음 {c.get('textless', 0)})"
          f" · 출입처 {c['beat']} · 본문 언급 {c['mention']} · 못 읽음 {c['unread']} · 다음 실행으로 {c['deferred']}"
          + (f" · {c['error']}" if c.get("error") else ""))
    print(f"::notice title=eu-site-permits-cz::{z['source']} {z['status']} · 최근 변경 {z['listed']}건({z['pages']}쪽) · 변경 시각 읽음 {z.get('dated', 0)}"
          f"{' · 시각 꼴 ' + repr(z['dateSample']) if z.get('dateSample') else ''} · 새 변경 {z['new']} · 상세 읽음 {z['read']}"
          f" · 출입처 {z['beat']} · 다음 실행으로 {z['deferred']} · 상세 실패 {z['errors']} · 넘긴 변경 남음 {z.get('pending', 0)}"
          + (" · 옛 저장본 되찾기(끝 쪽까지)" if z.get("catchUp") else "")
          + (f" · 상세 실패 까닭 {z['errorSample']}" if z.get("errorSample") else "")
          + (" · 잇단 실패로 이번 상세 멈춤" if z.get("stoppedAfterFails") else "") + (f" · {z['error']}" if z.get("error") else ""))
    hz = doc["checks"][2]
    print(f"::notice title=eu-site-permits-hu::{hz['source']} {hz['status']} · 결과 {hz['listed']}건({hz['pages']}쪽) · 새 공고 {hz['new']}"
          + (f" · {hz['error']}" if hz.get("error") else ""))
    mz = doc["checks"][3]   # 12-08 멕시코 관보(건수만)
    issues = " · ".join(f"{i['n']}호({i.get('date') or '날짜 못 읽음'}, 사업 열쇠 {i['rows']}줄, 글자 {i['chars']})" for i in mz.get("issues") or [])
    print(f"::notice title=eu-site-permits-mx::{mz['source']} {mz['status']} · 마지막 관보 {mz.get('last') or '?'}호 · 이번에 읽은 호 {mz['read']}"
          f"{' — ' + issues if issues else ''} · 출입처 줄 {mz['beat']} · 새 줄 {mz['new']}" + (f" · PDF 못 읽음 {mz['unread']}" if mz.get("unread") else "")
          + (f" · {mz['error']}" if mz.get("error") else ""))
    pb = doc.get("probe") or {}
    if pb and pb.get("at") == doc["generatedAt"]:   # 시험한 실행에만(회사·사업 이름은 찍지 않는다)
        print(f"::notice title=eu-site-permits-probe::확인용 PDF(2026-02-03 공고) {pb['status']} · 글자 {pb.get('chars', 0)}자"
              f" · 표 칸 {'예' if pb.get('table') else '아니오'} · 신청인 칸 {'예' if pb.get('proposer') else '아니오'}"
              f" · 기대한 출입처와 신청인 칸 일치 {'예' if pb.get('pass') else '아니오'} · 시도 {pb.get('tries')}")
    if not token:
        print("::warning title=eu-site-permits-push::MCP_ACCESS_TOKEN 미설정 — 결과를 저장하지 않음")
        return
    if doc["status"] == "failed" and not previous:
        sys.exit("유럽 공장 환경영향평가 목록 조회 실패 — 저장하지 않음(0건 아님)")
    status = private_store.put("eu-site-permits", doc, token)
    print(f"::notice title=eu-site-permits-push::기자 전용 저장소 전송 HTTP {status}")
    if status != 200:
        sys.exit(1)


if __name__ == "__main__":
    main()
