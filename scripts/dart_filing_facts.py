"""DART 수시공시 원문 요점과 같은 회사 직전 동종 공시 비교 (단독 후보 심사용).

- 한국거래소 수시공시(채무보증·공급계약·유형자산·타법인주식·신규시설투자·소송 등)는 '항목 | 값' 표 한 장이다
  (2026-10-27 실제 공시로 형식 확인: HD현대일렉트릭 20261026800468, 고려아연 20261023801005, 엘에스일렉트릭
  20261019800108, 한화솔루션 20260908800375·20260908800378, 대한전선 20260513801130·20250716800108,
  현대자동차 20260424800636). 표의 항목명 그대로 값을 뽑는다. 값을 만들거나 단위를 추정하지 않는다.
- '※ 관련공시' 칸은 회사가 직접 적은 이전 공시라 그대로 보여 준다.
- 직전 비교: OpenDART 공시검색(list.json, 거래소공시)으로 같은 회사의 최근 3년 같은 종류 공시를 찾아
  원문을 몇 건 읽고, 같은 상대(채무자·계약상대·발행회사)가 있으면 금액을 나란히 놓는다.
- 일상 판정은 원문 숫자로만: 같은 자회사·계열사 채무자 반복 보증이면서 자기자본 대비 5% 미만, 임원·주요주주
  거래계획 보고 같은 형식 공시. 그 밖은 판정하지 않는다(단독 여부는 기자 판단).
"""
from __future__ import annotations

import datetime as dt
import difflib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

from dart_contract_tables import CellTableParser, clean_label, plain  # noqa: E402

LIST_API = "https://opendart.fss.or.kr/api/list.json"
YEARS_BACK = 3
MAX_PREV_DOCS = 4
SUBSIDIARY = re.compile(r"자회사|종속|계열|손자회사|관계회사")
CELL_XML = re.compile(r"<(/?)t[eu](?![A-Za-z0-9_])", re.I)


def norm(label):
    return clean_label(label).replace("·", "ㆍ").replace(" ", "")


# (key, report-name pattern, fields shown in this order, counterparty field)
TYPES = [
    ("채무보증", r"타인에대한채무보증", ["채무자", "회사와의관계", "채권자", "채무보증금액(원)", "자기자본대비(%)",
                                     "채무보증기간 시작일", "채무보증기간 종료일", "채무보증총잔액(원)"], "채무자"),
    ("공급계약", r"단일판매ㆍ공급계약", ["체결계약명", "계약금액(원)", "매출액대비(%)", "계약상대", "회사와의관계",
                                    "판매ㆍ공급지역", "계약기간 시작일", "계약기간 종료일"], "계약상대"),
    ("유형자산취득", r"유형자산취득", ["취득물건구분", "취득물건명", "취득가액(원)", "자산총액대비(%)", "거래상대", "취득목적", "취득예정일자"], "거래상대"),
    ("유형자산처분", r"유형자산처분", ["처분물건구분", "처분물건명", "처분가액(원)", "자산총액대비(%)", "거래상대", "처분목적", "처분예정일자"], "거래상대"),
    ("타법인주식취득", r"타법인주식및출자증권취득", ["회사명", "회사와관계", "주요사업", "취득금액(원)", "자기자본대비(%)", "지분비율(%)",
                                              "취득목적", "취득예정일자"], "회사명"),
    ("타법인주식처분", r"타법인주식및출자증권처분", ["회사명", "회사와관계", "처분금액(원)", "자기자본대비(%)", "지분비율(%)", "처분목적",
                                              "처분예정일자"], "회사명"),
    ("신규시설투자", r"신규시설투자", ["투자구분", "투자대상", "투자금액(원)", "자기자본대비(%)", "투자목적",
                                  "투자기간 시작일", "투자기간 종료일"], "투자대상"),
    # 12-24 단독 화면: OCI홀딩스 20261223800391 「금전대여 결정」(말레이시아 OCI TerraSus 3,478억원 · 이율 6.09% · 2026-12-28~2028-12-28)이
    # 요점 표를 모르는 종류라 '원문 요점'·직전 비교 없이 'OCI홀딩스 · 금전대여결정' 한 줄로만 떴다. 표는 채무보증과 같은 '항목 | 값' 한 장이다
    ("금전대여", r"금전대여", ["대여상대", "회사와의관계", "대여금액(원)", "자기자본대비(%)", "이율(%)", "대여기간 시작일", "대여기간 종료일",
                           "금전대여목적", "금전대여총잔액(원)"], "대여상대"),
    # a lawsuit is identified by its case number; case names like '주주대표소송' repeat across different cases
    ("소송판결", r"소송등의판결", ["사건의명칭", "사건번호", "원고ㆍ신청인", "판결ㆍ결정내용", "관할법원", "판결ㆍ결정일자"], "사건번호"),
    ("소송제기", r"소송등의제기", ["사건의명칭", "사건번호", "원고ㆍ신청인", "청구내용", "관할법원", "제기ㆍ신청일자"], "사건번호"),
    # 거래계획 보고: 표지의 '보고자 : | 이름'(2026-10-28 영풍 20261028000440 장세환). 본문 '성명' 칸은 연락 담당자일 수 있어 쓰지 않는다
    # (같은 공시에서 '성명 권순광'이 읽혔다).
    ("거래계획", r"특정증권등거래계획", ["보고자", "거래시작일(결제일)", "거래목적"], None),
    # 형식 공시명만으로는 내용을 알 수 없는 공시: 원문의 제목 칸을 읽는다(2026-10-31 실제 공시로 형식 확인:
    # OCI홀딩스 20261029800315 수시공시의무관련사항(공정공시) '1. 정보내용 | 공시제목 | …',
    # 현대자동차 20261029800231 장래사업ㆍ경영계획(공정공시) '1. 장래계획 사항 | …'). 같은 상대 비교는 하지 않는다.
    ("공정공시", r"수시공시의무관련사항|장래사업ㆍ?경영계획|기타경영사항|투자판단관련주요경영사항",
     ["공시제목", "장래계획사항", "제목", "관련수시공시내용", "세부내용", "주요내용"], None),
]
NO_PREVIOUS = ("거래계획", "공정공시")
AMOUNT_KEY = {"채무보증": "채무보증금액(원)", "공급계약": "계약금액(원)", "유형자산취득": "취득가액(원)", "유형자산처분": "처분가액(원)",
              "타법인주식취득": "취득금액(원)", "타법인주식처분": "처분금액(원)", "신규시설투자": "투자금액(원)", "금전대여": "대여금액(원)"}
RATIO_KEY = {"채무보증": "자기자본대비(%)", "공급계약": "매출액대비(%)", "유형자산취득": "자산총액대비(%)", "유형자산처분": "자산총액대비(%)",
             "타법인주식취득": "자기자본대비(%)", "타법인주식처분": "자기자본대비(%)", "신규시설투자": "자기자본대비(%)", "금전대여": "자기자본대비(%)"}
PERIOD_PARENTS = ("계약기간", "채무보증기간", "투자기간", "보증기간", "대여기간")
SAME_LABEL = {"채무보증": "같은 채무자", "공급계약": "같은 계약상대", "유형자산취득": "같은 거래상대", "유형자산처분": "같은 거래상대",
              "타법인주식취득": "같은 발행회사", "타법인주식처분": "같은 발행회사", "신규시설투자": "같은 투자대상",
              "소송판결": "같은 사건(사건번호)", "소송제기": "같은 사건(사건번호)", "금전대여": "같은 대여 상대"}


def filing_type(report_name):
    t = re.sub(r"\s+", "", str(report_name or "")).replace("·", "ㆍ")
    for key, rx, *_ in TYPES:
        if re.search(rx, t):
            return key
    return None


def pairs(documents):
    """Label/value pairs in table order. Period dates keep their parent ('채무보증기간 시작일')."""
    out, related = [], None
    for doc in documents:
        if not isinstance(doc, str):
            continue
        # DART 정기·주요공시 XML(dart4.xsd)은 입력 칸을 <TE>·<TU>로 쓴다(거래계획 보고서의 '보고자 : | 이름' 등) — 칸으로 읽는다.
        doc = CELL_XML.sub(lambda m: f"<{m.group(1)}td", doc)
        p = CellTableParser()
        try:
            p.feed(doc)
            p.close()
        except (ValueError, TypeError):
            continue
        for table in p.tables:
            parent = None
            for row in table:
                if any(c.get("nested") for c in row):
                    continue
                cells = [c["text"] for c in row]
                found = []
                if len(cells) == 2:
                    found = [(cells[0], cells[1])]
                elif len(cells) == 3:
                    if norm(cells[1]) in ("시작일", "종료일"):
                        parent = norm(cells[0])
                    found = [(cells[1], cells[2])]
                elif len(cells) == 4:
                    found = [(cells[0], cells[1]), (cells[2], cells[3])]
                for label, value in found:
                    key = norm(label)
                    if key in ("시작일", "종료일") and parent and any(x in parent for x in PERIOD_PARENTS):
                        key = f"{parent} {key}"
                    value = plain(value)
                    if key == "※관련공시":  # not '※ 관련 공시법규' (the statute line)
                        related = value if value not in ("", "-") else related
                        continue
                    if key.startswith("※"):
                        continue
                    if key and value and value not in ("-", "－"):
                        out.append((key, value))
    return out, related


VALUE_LINE = re.compile(r"-|[-+]?[\d,]+(?:\.\d+)?\s*(?:%|원|주|배)?|\d{4}[-.]\d{1,2}[-.]\d{1,2}\.?")


def numbered(label):
    """정정 표 항목 이름: 띄어쓰기는 살리고 앞 번호(5. · 9-1. · 가.)만 뗀다."""
    item = re.sub(r"^(?:\d{1,2}(?:-\d{1,2})?|[가-하])[.)]\s*", "", re.sub(r"\s+", " ", label).strip())
    return re.sub(r"\s*-\s*", " - ", item).strip()


BLANK = ("", "-", "－", "−")


def unchanged(before, after):
    """정정 표의 전·후가 같은 줄(띄어쓰기·쉼표만 다르거나 둘 다 '-'·빈칸) — 바뀐 항목이 아니다.
    12-24 운영: LS일렉트릭 20261223800475 정정 표의 묶음 이름 줄 '2. 계약내역 | - | -'(아래 줄이 계약금액(원)·매출액대비(%))이
    한 줄 요약에 '계약내역 -→-'로 나와 바뀐 항목처럼 읽혔다."""
    b, a = re.sub(r"[,\s]", "", str(before or "")), re.sub(r"[,\s]", "", str(after or ""))
    return b == a or (b in BLANK and a in BLANK)


def correction(documents):
    """정정신고 표: 정정사유와 (항목, 정정전, 정정후). '정정항목 | 정정전 | 정정후' 머리 줄 다음의 3칸 줄만 읽는다
    (2026-10-31 실제 공시로 형식 확인: 효성중공업 20261027800518 — 정정사유 '계약 사양 일부 변경에 따른 계약금액 조정',
    계약금액(원) 113,586,046,173 → 113,044,698,813). 정정 공시가 아니면 None."""
    reason, changes, row_reasons, numbers, afters, note, seen = None, [], [], [], [], None, False
    clip = lambda v: v if len(v) <= 120 else v[:117] + "…"  # noqa: E731
    for doc in documents:
        if not isinstance(doc, str):
            continue
        p = CellTableParser()
        try:
            p.feed(CELL_XML.sub(lambda m: f"<{m.group(1)}td", doc))
            p.close()
        except (ValueError, TypeError):
            continue
        for table in p.tables:
            width = 0  # 0: 정정 표 밖, 3: 거래소 형식(항목·전·후), 4: 정기·주요공시 형식(항목·사유·전·후)
            for row in table:
                cells = [c["text"] for c in row]
                keys = [norm(c) for c in cells]
                if len(cells) == 2 and keys[0] == "정정사유" and plain(cells[1]) not in ("", "-"):
                    reason = reason or plain(cells[1])[:160]
                # 거래소 수시공시 '정정항목 | 정정전 | 정정후', 주요사항보고서 등 '항 목 | 정정사유 | 정 정 전 | 정 정 후'
                # (2026-10-31: LS전선 20261030000651 교환사채권발행결정 정정 — 사채만기일·청약일·납입일 11-09 → 11-06)
                if keys[-2:] == ["정정전", "정정후"] and keys[0] in ("정정항목", "항목"):
                    width, seen = len(cells), True
                    continue
                # 12-24 운영: LS일렉트릭 20261223800475 정정 표 아래 한 칸 글 「금번 계약금액 변경은 … 수입신고인을 LS ELECTRIC AMERICA로
                # 변경한 데 따른 것 … 공급물량 축소 또는 계약 취소에 따른 감액은 아닙니다」 — 줄에는 '계약금액 -16.4%'만 남아 감액 기사처럼 읽혔다
                # 정정 표 바로 아래 첫 한 칸만 설명으로 본다. 12-24 운영: LS 20261221800127(계약기간 종료일 정정)은 그 칸이 '-'(설명 없음)였는데
                # 더 아래 본문 '9. 기타 투자판단과 관련한 중요사항' 칸(「최근 매출액은 2022년 말 … 기준임」)을 정정 설명으로 붙였다
                if seen and note is None and len(cells) == 1 and not row[0].get("nested"):
                    text = plain(cells[0])
                    note = sentences(text, 220) if NOTE_SENTENCE.search(text) else ""
                    width = 0
                    continue
                if not width:
                    continue
                if len(cells) != width:
                    width = 0
                    continue
                # 12-01: 한 칸에 <br>로 쌓은 항목·값(SGC E&C 20261130901061 계약금액 정정: 항목 칸 '2. 계약내역 / 확정 계약금액 /
                # 계약금액 총액(원) / 매출액 대비(%)', 전·후 칸 각 3줄) — 줄마다 한 항목으로 나눈다. 첫 항목 줄은 묶음 이름이라 항목 줄이 값보다
                # 하나 많고, 값 줄은 모두 숫자·비율·날짜일 때만(현대차 정정의 '5.정보제공내역<br>- 행사명(장소)'·'… 발표<br>(Conference Call)'은
                # 한 항목·한 문구를 줄바꿈한 것이다)
                if width == 3 and not any(c.get("nested") for c in row):
                    labels, bl, al = (row[0].get("lines") or []), (row[1].get("lines") or []), (row[2].get("lines") or [])
                    n = len(bl)
                    if n >= 2 and len(al) == n and len(labels) == n + 1 and all(VALUE_LINE.fullmatch(v) for v in bl + al):
                        group = numbered(labels[0])
                        for label, before, after in zip(labels[1:], bl, al):
                            if before == after:
                                continue
                            item = f"{group} - {numbered(label)}"
                            changes.append([item[:60], before, after])
                            afters.append(after)
                            numbers.append([[k, b, a, None if pct is None else round(pct, 1)] for k, b, a, pct in number_changes(before, after) or []] or None)
                        continue
                # 항목 이름은 띄어쓰기를 살린다('공정거래위원회 신고대상 여부'); 앞 번호(5. · 9-1.)만 뗀다
                item = numbered(plain(cells[0]))
                if any(c.get("nested") for c in row):
                    before, after = "(표)", "(표 바뀜)"  # 칸 안 표(교환청구기간 시작·종료일 등)는 바뀌었다는 것만
                else:
                    before, after = (plain(c) for c in cells[-2:])
                if width == 4 and plain(cells[1]) and plain(cells[1]) not in row_reasons:
                    row_reasons.append(plain(cells[1])[:60])
                if item and not unchanged(before, after):
                    afters.append(after)   # 판결 문구는 120자에서 잘리기 전 전체 칸에서 찾는다
                    changes.append([item[:60], clip(before), clip(after)])
                    # 숫자 변경은 자르기 전 전체 문구로 찾는다(긴 칸은 120자에서 잘려 끝이 어긋날 수 있다)
                    numbers.append([[n, b, a, None if pct is None else round(pct, 1)] for n, b, a, pct in number_changes(before, after) or []] or None)
    reason = reason or (" · ".join(row_reasons[:2]) if row_reasons else None)
    if not reason and not changes:
        return None
    out = {"reason": reason, "changes": changes[:10]}
    if note:
        out["note"] = note
    rule = ruling(reason, afters)
    if rule:
        out["ruling"] = rule
    if any(numbers[:10]):
        out["numbers"] = numbers[:10]  # changes와 같은 순서: 칸 안에서 숫자만 바뀐 곳 [이름, 전, 후, 증감%]
    big = material(out)
    if big:
        out["material"] = big
    return out


# 정정 표 아래 회사가 적은 설명 한 칸(문장으로 끝나는 30자 넘는 글)
NOTE_SENTENCE = re.compile(r"^.{30,}(?:니다|다|음|임)\.$", re.S)


def sentences(text, n):
    """n자 안에서 문장 끝(다. 음. 임.)으로 자른다 — 한 문장도 안 들어가면 n-1자 뒤에 …."""
    t = re.sub(r"\s+", " ", text).strip()
    if len(t) <= n:
        return t
    ends = [m.end() for m in re.finditer(r"(?:다|음|임)\.(?=\s|$)", t[:n])]
    return t[:ends[-1]] if ends else t[:n - 1] + "…"


# 소송·판결로 고친 정정(11-11 경쟁지 단독 역추적): 영풍 20261102800394 [기재정정]생산중단 — 정정사유 '조업정지처분취소 소송 1심 판결에
# 따른 정정', 정정 후 칸에 '"원고(당사)에게 한 10일 의 조업정지 처분을 취소한다."라고 결정받음'. 레이더는 15:07에 잡았지만 한 줄이
# '이사회결의일 2025-10-02→2026-11-02 · 문구 1곳'이라 판결이 안 보였고, 사유의 '취소'가 '해지·취소'로 읽혔다. 44분 뒤 조선비즈 [단독]
# 「영풍, '조업정지 10일' 취소소송 1심 승소」.
LEGAL = re.compile(r"판결|소송|승소|패소|집행정지|가처분|항소|상고|선고|결정문|행정심판|중재")
QUOTED = re.compile(r'["“”]([^"“”]{8,200})["“”]')


def ruling(reason, cells):
    """정정 후 칸에 회사가 옮겨 적은 판결·결정 문구(따옴표 안) — 사유나 그 칸에 소송·판결 낱말이 있을 때만. 없으면 None."""
    if not (LEGAL.search(reason or "") or any(LEGAL.search(c or "") for c in cells)):
        return None
    for c in cells:
        q = QUOTED.search(c or "")
        if q and (LEGAL.search(c) or LEGAL.search(reason or "")):
            return re.sub(r"\s+", " ", q.group(1)).strip()[:160]
    return None


FOOTNOTE = re.compile(r"^주\s*\d+\)")  # '주1) 정정 전' — 본문 각주로 넘긴 칸
MATERIAL_PCT = 10
MATERIAL_DAYS = 90
CANCEL = re.compile(r"해지|해제|취소|중단|철회|파기")


def won_item(name, before, after):
    """원 단위 금액 칸이면 (전, 후) 정수 — 칸 이름이 '(원)'로 끝나거나 '금액'이 든 칸에 숫자만 있을 때.
    12-01: 비에이치아이 20261118900419 정정 '확정 계약금액 70,590,720,000 → 65,413,768,000'(-7.3%)이 이름에 '(원)'이 없어
    억·백분율 없이 숫자만 나왔고, 큰 변경(±10%) 판정에서도 빠졌다."""
    b, a = re.sub(r"[,\s]", "", before), re.sub(r"[,\s]", "", after)
    if not (re.fullmatch(r"\d+", b) and re.fullmatch(r"\d+", a) and int(b)):
        return None
    if name.endswith("(원)") or (re.search(r"금액|대금|가액", name) and int(b) >= 1_000_000 and not re.search(r"USD|달러|외화|EUR|JPY|CNY", name, re.I)):
        return int(b), int(a)
    return None


def shift_confirmed(reason, item):
    """시작·끝이 함께 옮겨진 기간을 '확정'으로 볼 곳: 보증·담보 기간(실제 인출일로 기간을 정함)이거나 사유에 '확정'.
    공급계약 기간이 통째로 늦춰진 건(착공·납기 지연) 여기 안 든다."""
    return bool(re.search(r"확정", reason or "") or re.search(r"보증|담보", item or ""))


def material(fix):
    """정정 중 큰 변경: 금액 ±10% 이상, 기간·종료일·예정일 90일 이상 이동, 사유에 해지·취소. 원 계약 기사가 이미 있어도
    이 변경은 새 사실일 수 있다(10-31 두산에너빌리티 영광 야월 해상풍력 EPC 정정: 계약기간 종료일 2029-07-01 → 2030-01-28)."""
    out = []
    if LEGAL.search(fix.get("reason") or ""):
        out.append("사유에 소송·판결")   # '처분취소 소송'의 '취소'를 계약 해지로 읽지 않는다
    elif CANCEL.search(fix.get("reason") or ""):
        out.append("사유에 해지·취소")
    # 같은 금액 쌍은 '(원)' 칸 하나로만 센다(SGC E&C: '확정 계약금액'·'계약금액 총액(원)'이 같은 1,014억→1,288억)
    won_seen = {won_item(i.split(" - ")[-1], b, a) for i, b, a in fix.get("changes") or [] if i.split(" - ")[-1].endswith("(원)")} - {None}
    # 같은 묶음의 시작일이 같은 날수만큼 옮겨진 종료일은 기간 이동이지 연장이 아니다(range_change의 12-23 설명)
    # — 보증·담보 기간이거나 사유에 '확정'이 있을 때만. 공급계약 기간이 통째로 늦춰진 건 일정 지연이라 그대로 큰 변경이다
    reason = fix.get("reason") or ""
    starts = {}
    for item, before, after in fix.get("changes") or []:
        d1, d2 = as_date(before), as_date(after)
        if d1 and d2 and re.search(r"시작일", item.split(" - ")[-1]):
            starts[item.rsplit(" - ", 1)[0] if " - " in item else ""] = (d2 - d1).days
    for item, before, after in fix.get("changes") or []:
        name = item.split(" - ")[-1]
        wi = won_item(name, before, after)
        if wi:
            if not name.endswith("(원)") and wi in won_seen:
                continue
            won_seen.add(wi)
            pct = (wi[1] - wi[0]) / wi[0] * 100
            if abs(pct) >= MATERIAL_PCT:
                out.append(f"{re.sub(r'[(]원[)]$', '', name)} {pct:+.0f}%")
            continue
        k1, k2 = korean_amount(before), korean_amount(after)
        if k1 and k2:  # 글로 적은 금액(10-29 현대차 가이던스 정정: 예상투자금액 17.8조원 → 16조원)
            pct = (k2 - k1) / k1 * 100
            if abs(pct) >= MATERIAL_PCT:
                out.append(f"{name} {pct:+.0f}%")
            continue
        rc = range_change(name, before, after, shift_ok=shift_confirmed(reason, item))
        if rc:
            if rc[1]:
                out.append(rc[1])
            continue
        d1, d2 = as_date(before), as_date(after)
        if d1 and d2 and re.search(r"종료일|기간|예정일|완료|만기일|납입일", name):
            days = (d2 - d1).days
            shifted = (re.search(r"종료일", name) and shift_confirmed(reason, item)
                       and starts.get(item.rsplit(" - ", 1)[0] if " - " in item else "") == days)
            if abs(days) >= MATERIAL_DAYS and not shifted:
                out.append(f"{name} {'+' if days > 0 else '-'}{round(abs(days) / 30.4)}개월")
            continue
        # 12-23 운영: 두산에너빌리티 20261223800550 [기재정정]단일판매ㆍ공급계약 카자흐스탄 Shymkent 복합화력(1.21조원) — 계약기간
        # 종료일 2026-12-23 → '-'(기타 칸 '납기 종료일 : 미정 - 현재 발주처와 변경계약 협의 중'). 금액이 같아 '큰 변경 없음 — 일상 공시'로
        # 내려갔다. 날짜가 적혀 있던 끝·완료·만기 날짜가 비거나 미정이 되면 일정이 다시 열린 것이라 큰 변경이다(시작일·기간 범위 칸은 뺀다)
        if re.search(r"종료일|완료일|만기일|예정일", name) and as_date(before) and withheld(after):
            out.append(f"{name} 미정으로 바뀜")
            continue
        # 비어 있던 계약기간이 날짜로 채워짐 — 착공지시서(NTP) 수령 등으로 사업이 시작됐다는 뜻일 수 있다
        # (2026-06-05 LS일렉트릭 20260605800561 영광 그린 태양광 EPC 정정: 계약기간 '-' → 시작일 2026-06-05·종료일 2028-07-20,
        # 사유 '착공지시서(NTP) 수령에 따른 계약기간 확정')
        if re.search(r"기간|시작일|종료일|만기|예정일", name) and withheld(before) and DATE_ANY.search(after):
            out.append(f"{name} 확정")
            continue
        # 비공개였던 상대가 드러남(공시유보 해제 등). 형식 근거: 공급계약 본문 '8. 공시유보 관련내용 | 유보사유 | 유보기한' 칸
        # (2026-09-14 효성중공업 20260914800537 원문). 실제 해제 정정 예시는 아직 못 봤다 — 정정 전 칸이 비었거나
        # '비공개·공시유보·영업비밀' 같은 표시일 때만 센다.
        if re.search(r"계약상대|거래상대|상대방|발행대상|인수인|양수인|채무자", name) and withheld(before) and not withheld(after):
            out.append(f"{name} 공개({plain(after)[:30]})")  # 드러난 이름이 새 사실이라 줄에 바로 보인다
            continue
        if re.search(r"유보사유|유보기한", name) and re.sub(r"\s+", "", before) not in ("", "-", "－", "—") \
                and re.sub(r"\s+", "", after) in ("", "-", "－", "—", "해당없음", "해당사항없음"):
            out.append("공시유보 해제")
    return list(dict.fromkeys(out))


SECRET = ("비공개", "비공시", "공시유보", "영업비밀", "미공개", "미정", "보류")
DATE_ANY = re.compile(r"\d{4}\s*[-.년]\s*\d{1,2}\s*[-.월]\s*\d{1,2}")


def withheld(v):
    """비었거나('-') 비공개 표시인 칸."""
    t = re.sub(r"\s+", "", str(v or ""))
    return t in ("", "-", "－", "—") or any(m in t for m in SECRET)


KOREAN_AMOUNT = re.compile(r"(?:(\d+(?:\.\d+)?)\s*조)?\s*(?:([\d,]+(?:\.\d+)?)\s*억)?\s*(?:([\d,]+)\s*만)?\s*원")


def korean_amount(v):
    """'17.8조원'·'1,234억원'·'3조 4,000억원' → 원. 글로 적은 금액이 아니면 None('400만대'·'-')."""
    m = KOREAN_AMOUNT.fullmatch(str(v or "").strip())
    if not m or not any(m.groups()):
        return None
    jo, eok_, man = (float(g.replace(",", "")) if g else 0.0 for g in m.groups())
    return round(jo * 10 ** 12 + eok_ * 10 ** 8 + man * 10 ** 4) or None


# 문구 칸 안의 숫자 변경: '·2026년 판매목표 : 416만대' → '400만대'처럼 긴 설명 칸에서 숫자만 바뀐 곳을 꺼낸다.
# 낱말이 더해지거나 빠진 곳, 숫자 없는 변경이 하나라도 있으면 문구 변경으로 둔다(뜻을 지어내지 않음).
NUM_TOKEN = re.compile(r"(?P<date>\d{4}\s*(?:년|[-.])\s*\d{1,2}\s*(?:월|[-.])\s*\d{1,2}\s*(?:일|\.)?)"
                       r"|(?P<num>\d[\d,]*(?:\.\d+)?(?:%p|%|조원|억원|만원|원|조|억|만대|대|만톤|톤|MWh|GWh|MW|GW|kW|kV|개월|년|분기|월|일|주|명|건|개)?)"
                       r"|(?P<word>[가-힣A-Za-z]+)|(?P<mark>\S)")
LABEL_STOP = set("·ㆍ◎○●•▶-※(")
BRIDGE = ("~", "∼", "〜")
COUNT_UNIT = re.compile(r"(만대|대|만톤|톤|MWh|GWh|MW|GW|kW|명|건|개)$")


def tokens(text):
    out = []
    for m in NUM_TOKEN.finditer(str(text or "")):
        kind, val = m.lastgroup, m.group()
        if kind == "date":
            d = as_date(val.rstrip(".")) or as_date(val)
            val = d.isoformat() if d else re.sub(r"\s+", "", val)
        out.append((kind, val))
    return out


def number_changes(before, after):
    """[(이름, 전, 후, 증감%|None)] — 두 칸이 숫자만 다를 때만. 아니면 None. 잘린 문구('…'로 끝남)는 보지 않는다."""
    if str(before).endswith("…") or str(after).endswith("…") or FOOTNOTE.match(str(before)) or FOOTNOTE.match(str(after)):
        return None  # 각주 번호(주1)→주2))는 숫자 변경이 아니다
    tb, ta = tokens(before), tokens(after)
    if len(tb) < 2 or len(ta) < 2:
        return None
    sm = difflib.SequenceMatcher(None, [v for _, v in tb], [v for _, v in ta], autojunk=False)
    if sm.ratio() < 0.5:
        return None
    ops, groups = sm.get_opcodes(), []
    for k, (tag, i1, i2, j1, j2) in enumerate(ops):
        if tag != "equal":
            if groups and groups[-1][4]:
                groups[-1][1], groups[-1][3] = i2, j2
            else:
                groups.append([i1, i2, j1, j2, True])
        elif groups and groups[-1][4] and i2 - i1 == 1 and tb[i1][1] in BRIDGE and k + 1 < len(ops) and ops[k + 1][0] != "equal":
            continue  # '6.3 ~ 7.3%' → '5.5 ~ 6.5%'는 한 변경
        elif groups:
            groups[-1][4] = False
    out = []
    for i1, i2, j1, j2, _ in groups:
        bs, as_ = tb[i1:i2], ta[j1:j2]
        if not bs or not as_ or len(bs) > 6 or len(as_) > 6:
            return None
        if not any(k in ("num", "date") for k, _ in bs) or not any(k in ("num", "date") for k, _ in as_):
            return None
        label = []
        for kind, val in reversed(tb[:i1]):
            if val in (":", "："):
                continue
            if val in LABEL_STOP or len(label) >= 4 or len(val) > 15 or kind == "date" or (kind == "num" and not val.endswith("년")) or kind == "mark":
                break
            label.insert(0, val)
        show = lambda ts: re.sub(r"\s*([~∼〜])\s*", r"\1", " ".join(v for _, v in ts))  # noqa: E731
        pct = None
        if len(bs) == 1 and len(as_) == 1:
            k1, k2 = korean_amount(bs[0][1]), korean_amount(as_[0][1])
            u1, u2 = COUNT_UNIT.search(bs[0][1]), COUNT_UNIT.search(as_[0][1])
            if not (k1 and k2) and u1 and u2 and u1.group() == u2.group():
                n1, n2 = (float(re.sub(r"[^\d.]", "", v[1])) for v in (bs[0], as_[0]))
                k1, k2 = (n1, n2) if n1 else (None, None)
            if k1 and k2:
                pct = (k2 - k1) / k1 * 100
        out.append((" ".join(label), show(bs), show(as_), pct))
    return out or None


def number_text(nums, arrow, limit=3):
    """[('2026년 판매목표', '416만대', '400만대', -3.8)] → '2026년 판매목표 416만대 → 400만대(-3.8%)'."""
    shown = [f"{n + ' ' if n else ''}{b}{arrow}{a}{f'({p:+.1f}%)' if p is not None else ''}" for n, b, a, p in nums[:limit]]
    return ", ".join(shown) + (f" 외 {len(nums) - limit}곳" if len(nums) > limit else "")


# 결의일·정보제공일 같은 절차 날짜는 실제 내용 변경 뒤에 보인다
PROCEDURAL = re.compile(r"이사회결의일|결정일|정보제공|제출일|공시일|정정일자|행사명")


DATE_FORMS = (re.compile(r"(\d{4})-(\d{1,2})-(\d{1,2})"), re.compile(r"(\d{4})\s*년\s*(\d{1,2})\s*월\s*(\d{1,2})\s*일"),
              re.compile(r"(\d{4})\.\s*(\d{1,2})\.\s*(\d{1,2})\.?"))


# 기간 칸 하나에 '시작 ~ 끝'(12-01 한전기술 20261124800429 정정: 계약기간 '2014.08.28 ~ 2026.11.30' → '2014.08.28 ~ 미정').
# 20자를 넘어 '문구 1곳'으로만 셌고, 끝 날짜가 '미정'이 된 것(기한 없는 연장 — 발주처와 기간·금액 협의 중)을 못 보였다
RANGE = re.compile(r"^\s*(\d{4}\s*[.\-/년]\s*\d{1,2}\s*[.\-/월]\s*\d{1,2}\s*[.일]?)\s*[~∼～]\s*(.*?)\s*$")
OPEN_END = re.compile(r"^(?:미정|미확정|추후\s*(?:확정|결정)|-|)$")


def date_range(v):
    """'2014.08.28 ~ 2026.11.30' → (시작, 끝 날짜 또는 None, 끝 글자). 기간 꼴이 아니면 None."""
    m = RANGE.match(str(v or ""))
    if not m:
        return None
    start = as_date(re.sub(r"\s+", "", m.group(1)).replace("년", "-").replace("월", "-").replace("일", "").rstrip(".-"))
    end_raw = m.group(2).strip()
    end = as_date(re.sub(r"\s+", "", end_raw).rstrip("."))
    return (start, end, end_raw) if start else None


def range_change(name, before, after, shift_ok=False):
    """기간 칸 전·후가 둘 다 '시작 ~ 끝'이면 (짧은 글, 큰 변경 글 또는 None). 아니면 None.
    shift_ok: 시작·끝이 함께 옮겨진 기간을 큰 변경으로 세지 않는다(보증·담보 기간이나 사유에 '확정' — shift_confirmed)."""
    r1, r2 = date_range(before), date_range(after)
    if not (r1 and r2) or not re.search(r"기간", name):
        return None
    (s1, e1, raw1), (s2, e2, raw2) = r1, r2
    label = re.sub(r"\s*[(].*?[)]$", "", name)
    bits, big = [], None
    if s1 != s2:
        bits.append(f"시작 {s1.isoformat()}→{s2.isoformat()}")
    if e1 and e2 and e1 != e2:
        bits.append(f"끝 {e1.isoformat()}→{e2.isoformat()}")
        days = (e2 - e1).days
        # 12-23: 시작·끝이 같은 날수만큼 함께 옮겨지면 기간 길이는 그대로다 — 연장이 아니라 실제 시작일(인출일 등)로 기간을 확정한 것
        # (금호타이어 20261222800794 [기재정정]타인에대한채무보증결정, 사유 '채무보증기간 확정에 따른 정정': 2026-08-13~2036-08-13 →
        # 2026-12-22~2036-12-22, 금액 7,340억원 그대로 — '끝 +4개월' 큰 변경으로 읽혔다)
        if abs(days) >= MATERIAL_DAYS and not (shift_ok and (s2 - s1).days == days):
            big = f"{label} 끝 {'+' if days > 0 else '-'}{round(abs(days) / 30.4)}개월"
    elif e1 and not e2 and OPEN_END.match(raw2):
        bits.append(f"끝 {e1.isoformat()}→{raw2 or '미기재'}")
        big = f"{label} 끝 {raw2 or '미기재'}(연장 폭 모름)"
    elif e1 != e2 or raw1 != raw2:
        bits.append(f"끝 {raw1 or '-'}→{raw2 or '-'}")
    return (f"{label} " + " · ".join(bits), big) if bits else None


def as_date(v):
    for rx in DATE_FORMS:
        m = rx.fullmatch(str(v or "").strip())
        if m:
            try:
                return dt.date(*map(int, m.groups()))
            except ValueError:
                return None
    return None


def numbers_of(fix, i, before, after):
    """correction()이 전체 문구로 찾아 둔 숫자 변경. 없으면(예전 기록) 잘리지 않은 칸만 다시 본다."""
    if "numbers" in fix:
        got = (fix["numbers"] + [None] * 10)[i]
        return [tuple(x) for x in got] if got else None
    return number_changes(before, after)


OPEN_DATE = re.compile(r"종료일|완료일|만기일|예정일")


ISO_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")


def dates_only(before, after):
    """전·후 칸이 날짜(YYYY-MM-DD) 둘 이상과 낱말·기호뿐이면 (전 날짜들, 후 날짜들), 다른 숫자가 섞이면 None.
    12-24 단독 화면: 금호타이어 20261222800794 채무보증 정정이 '채무보증내역 - 채무보증기간'(시작일 : … 종료일 : …)과
    '[채무자별 채무보증 잔액] - 채무보증기간'(…~…) 두 칸의 같은 날짜 변경을 한 줄에 두 번 적었다 — 같은 날짜 쌍은 한 번만 적는다."""
    got = []
    for v in (before, after):
        days = tuple(ISO_DAY.findall(str(v or "")))
        # 날짜 하나만 같은 건 다른 칸의 우연일 수 있다(정보제공일시·결의일이 같은 날로 함께 바뀜) — 시작·끝 두 날짜가 다 같을 때만 같은 변경
        if len(days) < 2 or re.search(r"\d", ISO_DAY.sub("", str(v or ""))):
            return None
        got.append(days)
    return tuple(got)


def shown_after(name, before, after):
    """정정 후 칸 글자. 날짜였던 끝·완료·만기 날짜 칸이 '-'·빈칸이 되면 '미정('-')'으로 적는다.
    12-24 운영: 두산에너빌리티 20261223800550 카자흐스탄 Shymkent 정정이 오늘의 레이더 A 줄에 '계약기간 종료일 2026-12-23→-'로
    보였다 — 큰 변경 판단(material)은 같은 칸을 '미정으로 바뀜'으로 세고, 원문 기타 칸도 '납기 종료일 : 미정'이다.
    '-'만 보면 칸이 지워진 건지 미정인지 모른다. 비공개·공시유보 같은 다른 표시는 그대로 둔다."""
    if OPEN_DATE.search(name) and as_date(before) and re.sub(r"\s+", "", str(after or "")) in ("", "-", "－", "—"):
        return f"미정('{after.strip() or '빈칸'}')" if str(after or "").strip() else "미정(빈칸)"
    return after


def correction_line(fix, kind=None):
    """'정정(사유): 항목 전 → 후(±%)' 한 줄. 금액 칸은 억원과 증감률을 붙인다."""
    if not fix:
        return None
    # 값이 바뀐 칸을 먼저(금액·날짜·짧은 값), 문구·표만 바뀐 칸은 끝에 이름만 모은다(10-31 LS전선 교환사채 정정: 각주 칸이
    # 앞에 끼어 납입일·공정위 신고대상 변경이 4칸 제한에 잘렸다)
    parts, texts, day_pairs = [], [], set()
    for i, (item, before, after) in enumerate(fix.get("changes") or []):
        # 예전에 저장한 묶음 이름 줄('계약내역 | - | -')은 뺀다 — 120자에서 자른 긴 칸은 끝이 달라도 같아 보이니 그대로 둔다
        if unchanged(before, after) and not str(before).endswith("…"):
            continue
        dd = dates_only(before, after)
        if dd and dd in day_pairs:
            continue
        if dd:
            day_pairs.add(dd)
        b, a = re.sub(r"[,\s]", "", before), re.sub(r"[,\s]", "", after)
        k1, k2 = korean_amount(before), korean_amount(after)
        d1, d2 = as_date(before), as_date(after)
        nums = None if (d1 and d2) or (k1 and k2) else numbers_of(fix, i, before, after)
        if item.endswith("(원)") and re.fullmatch(r"\d+", b) and re.fullmatch(r"\d+", a) and int(b):
            pct = (int(a) - int(b)) / int(b) * 100
            parts.append((item, f"{item} {won(before)} → {won(after)}({pct:+.1f}%)"))
        elif k1 and k2:
            parts.append((item, f"{item} {before} → {after}({(k2 - k1) / k1 * 100:+.1f}%)"))
        elif nums:
            # 10-29 현대차 가이던스 정정: '세부내용' 칸의 판매목표 416만대 → 400만대 등이 '문구 변경'에 묻혀 있었다
            parts.append((item, f"{item}: {number_text(nums, ' → ')}"))
        elif len(before) <= 40 and len(after) <= 40 and not FOOTNOTE.match(before) and not before.startswith("(표"):
            parts.append((item, f"{item} {d1.isoformat() if d1 else before or '-'} → {d2.isoformat() if d2 and d1 else shown_after(item, before, after) or '-'}"))
        elif item not in texts:
            texts.append(item)
    parts = [t for _, t in sorted(parts, key=lambda x: bool(PROCEDURAL.search(x[0])))]
    head = f"정정({fix['reason']})" if fix.get("reason") else "정정"
    tail = [f"문구·표 변경 {len(texts)}곳({', '.join(texts[:3])}{' 등' if len(texts) > 3 else ''})"] if texts else []
    lead = [f"공시에 옮긴 판결·결정 문구 「{fix['ruling']}」(칸 줄바꿈을 띄어 씀 — 인용은 원문 대조)"] if fix.get("ruling") else []
    body = lead + parts[:5] + tail
    note = f" · 회사가 적은 정정 설명 「{fix['note']}」" if fix.get("note") else ""
    return f"{head}: " + (" · ".join(body) if body else "바뀐 항목 표 없음") + note


def correction_short(fix):
    """오늘의 레이더 한 줄용: '정정: 계약금액 1,136억→1,130억(-0.5%) · 매출액대비 3.24→3.22 · 문구 1곳'."""
    if not fix:
        return None
    parts, text_changes = [], 0
    # 12-01: 같은 금액 변경을 여러 칸이 되풀이한다(SGC E&C 정정: '확정 계약금액'·'계약금액 총액(원)'·기타 칸 '본사 계약분'이 모두
    # 1,014억→1,288억) — 원 단위 금액 칸에 나온 전·후 쌍은 다른 칸에서 다시 적지 않는다(세 칸 한도에 말레이시아 법인 계약분이 밀렸다)
    digits = lambda v: re.sub(r"[^\d]", "", str(v))  # noqa: E731
    won_pairs = {(digits(b), digits(a)) for item, b, a in fix.get("changes") or []
                 if item.split(" - ")[-1].endswith("(원)") and re.fullmatch(r"[\d,\s]+", b) and re.fullmatch(r"[\d,\s]+", a)}
    # 같은 시작·끝 날짜 변경을 두 칸이 되풀이하면(dates_only) 한 칸만 — 한 줄 글은 숫자 하나만 보이니 '시작~끝' 기간 칸을 남긴다
    changes = fix.get("changes") or []
    is_range = lambda ch: bool(range_change(ch[0].split(" - ")[-1], ch[1], ch[2]))  # noqa: E731
    keep_day = {}
    for i, (item, before, after) in enumerate(changes):
        dd = dates_only(before, after)
        if dd and (dd not in keep_day or (is_range(changes[i]) and not is_range(changes[keep_day[dd]]))):
            keep_day[dd] = i
    for i, (item, before, after) in enumerate(fix.get("changes") or []):
        name = item.split(" - ")[-1]
        # 예전에 저장한 묶음 이름 줄('계약내역 | - | -')은 뺀다 — 120자에서 자른 긴 칸은 끝이 달라도 같아 보이니 그대로 둔다
        if unchanged(before, after) and not str(before).endswith("…"):
            continue
        dd = dates_only(before, after)
        if dd and keep_day.get(dd) != i:
            continue
        b, a = re.sub(r"[,\s]", "", before), re.sub(r"[,\s]", "", after)
        k1, k2 = korean_amount(before), korean_amount(after)
        d1, d2 = as_date(before), as_date(after)
        nums = None if (d1 and d2) or (k1 and k2) else numbers_of(fix, i, before, after)
        wi = won_item(name, before, after)
        if not name.endswith("(원)") and (digits(before), digits(after)) in won_pairs:
            continue
        if nums:
            nums = [x for x in nums if (digits(x[1]), digits(x[2])) not in won_pairs] or None
            if nums is None and not (d1 and d2) and not (k1 and k2):
                continue
        rc = range_change(name, before, after)
        if rc:
            parts.append((item, rc[0]))
        elif wi:
            pct = (wi[1] - wi[0]) / wi[0] * 100
            won_pairs.add((digits(before), digits(after)))   # 같은 금액 쌍을 다른 '금액' 칸이 되풀이하면 한 번만
            parts.append((item, f"{re.sub(r'[(]원[)]$', '', name)} {eok(wi[0])}→{eok(wi[1])}({pct:+.1f}%)"))
        elif k1 and k2:
            parts.append((item, f"{name} {before}→{after}({(k2 - k1) / k1 * 100:+.1f}%)"))
        elif nums:
            parts.append((item, number_text(nums, "→", limit=1)))
        elif len(before) <= 20 and len(after) <= 20 and not FOOTNOTE.match(before) and not before.startswith("(표"):
            shown = (d1.isoformat(), d2.isoformat()) if d1 and d2 else (before or "-", shown_after(name, before, after) or "-")
            parts.append((item, f"{re.sub(r'\s*[(].*?[)]$', '', name)} {shown[0]}→{shown[1]}"))
        else:
            text_changes += 1
    parts = [t for _, t in sorted(parts, key=lambda x: bool(PROCEDURAL.search(x[0])))]
    if text_changes:
        parts.append(f"문구 {text_changes}곳")
    if fix.get("ruling"):   # 판결 문구가 바뀐 날짜보다 먼저다
        r = fix["ruling"]
        return f"정정({(fix.get('reason') or '소송·판결')[:30]}): 판결 문구(원문 대조) 「{r if len(r) <= 70 else r[:69] + '…'}」" + (f" · {parts[0]}" if parts else "")
    return "정정: " + (" · ".join(parts[:3]) if parts else (fix.get("reason") or "바뀐 항목 표 없음")[:40])


def eok(n):
    return f"{n / 10 ** 12:,.2f}조" if n >= 10 ** 12 else f"{n / 10 ** 8:,.0f}억" if n >= 10 ** 8 else f"{n:,}원"


def won(value):
    """'53,417,160,000' → '53,417,160,000원(약 534억원)'. The exact figure always stays first."""
    digits = re.sub(r"[,\s]", "", str(value))
    if not re.fullmatch(r"\d+", digits):
        return str(value)
    n = int(digits)
    if n >= 10 ** 12:
        approx = f"약 {n / 10 ** 12:,.2f}조원"
    elif n >= 10 ** 8:
        approx = f"약 {n / 10 ** 8:,.0f}억원"
    else:
        return f"{value}원"
    return f"{value}원({approx})"


def facts(report_name, documents):
    kind = filing_type(report_name)
    got, related = pairs(documents)
    if kind is None:
        return {"type": None, "facts": [], "related": related}
    fields = next(f for k, _, f, _ in TYPES if k == kind)
    table = {}
    for k, v in got:
        table.setdefault(k, v)
    shown = []
    for f in fields:
        if f in table:
            v = table[f]
            v = won(v) if f.endswith("(원)") else (v if len(v) <= 160 else v[:157] + "…")
            shown.append([f, v])
    out = {"type": kind, "facts": shown, "related": related, "raw": table}
    fix = correction(documents)
    if fix:
        out["correction"] = fix
    return out


def amount(table, kind):
    v = (table or {}).get(AMOUNT_KEY.get(kind, ""), "")
    d = re.sub(r"[,\s]", "", v)
    return int(d) if re.fullmatch(r"\d+", d) else None


def ratio(table, kind):
    v = (table or {}).get(RATIO_KEY.get(kind, ""), "")
    try:
        return float(str(v).replace(",", ""))
    except ValueError:
        return None


def party(table, kind):
    key = next((c for k, _, _, c in TYPES if k == kind), None)
    v = (table or {}).get(key or "", "")
    m = re.search(r"\(([A-Za-z][^()]{3,})\)", v)  # '유럽법인(HD Hyundai Electric Europe GmbH)' → the legal name
    return re.sub(r"[\s.,()]", "", (m.group(1) if m else v)).lower()


def previous_filings(api_key, corp_code, kind, before_day, rcept_no, *, get):
    """Same-type exchange disclosures of the same company in the last YEARS_BACK years, newest first."""
    rx = next(r for k, r, *_ in TYPES if k == kind)
    start = (before_day - dt.timedelta(days=365 * YEARS_BACK)).strftime("%Y%m%d")
    rows, page = [], 1
    while page <= 5:
        r = get(LIST_API, params={"crtfc_key": api_key, "corp_code": corp_code, "bgn_de": start, "end_de": before_day.strftime("%Y%m%d"),
                                  "pblntf_ty": "I", "page_no": page, "page_count": 100}, timeout=30)
        body = r.json() if getattr(r, "status_code", 200) == 200 else {}
        if body.get("status") == "013":
            break
        if body.get("status") != "000":
            raise RuntimeError(f"OpenDART 목록 {body.get('status') or getattr(r, 'status_code', '?')}")
        for x in body.get("list") or []:
            nm = re.sub(r"\s+", "", x.get("report_nm", "")).replace("·", "ㆍ")
            if re.search(rx, nm) and x.get("rcept_no") != rcept_no and x.get("rcept_no", "") < rcept_no:
                rows.append({"rcept_no": x["rcept_no"], "date": x.get("rcept_dt"), "report": x.get("report_nm", "").strip(),
                             "corrected": "정정" in nm})
        if page >= int(body.get("total_page") or 1):
            break
        page += 1
    return sorted(rows, key=lambda x: x["rcept_no"], reverse=True)


def other_contract(cur, prev):
    """같은 계약상대의 두 공급계약이 다른 계약인지: 계약(수주)일자나 체결계약명이 다르면 그 차이 문구, 같으면 '', 모르면 None."""
    diffs, known = [], False
    for key, label in (("계약(수주)일자", "계약일"), ("체결계약명", "계약명")):
        a, b = (cur or {}).get(key), (prev or {}).get(key)
        if a and b:
            known = True
            if re.sub(r"\s+", "", a) != re.sub(r"\s+", "", b):
                diffs.append(f"{label} {b[:30]} ↔ 이번 {a[:30]}")
    if diffs:
        return " · ".join(diffs)
    return "" if known else None


def day_of(d):
    return f"{d[:4]}-{d[4:6]}-{d[6:8]}" if d and len(d) == 8 else d


def compare(kind, cur, prev_docs, n_listed, fix=None):
    """prev_docs: [(meta, table)] newest first. Returns (lines, routine_reason).
    fix: 이 공시가 정정이면 correction() 결과 — 같은 상대·같은 금액 직전 공시가 있고 큰 변경이 없으면 일상(12-23)."""
    lines, routine = [], None
    if kind == "거래계획":
        return [], "임원·주요주주 거래계획 보고(형식 공시) — 거래 규모·당사자는 원문 확인"
    if kind == "공정공시":
        return [], None
    if not n_listed:
        return [f"최근 {YEARS_BACK}년 같은 종류 거래소 공시 없음(목록 기준)"], None
    same = None
    me = party(cur, kind)
    if me:
        same = next(((m, t) for m, t in prev_docs if party(t, kind) == me), None)
    a_now = amount(cur, kind)
    if same:
        m, t = same
        a_prev = amount(t, kind)
        other = other_contract(cur, t) if kind == "공급계약" else None
        if other:
            # 같은 상대와 맺은 다른 계약 — 금액을 나란히 놓으면 계약이 줄거나 는 것처럼 읽힌다(10-31 효성중공업 Statnett 정정:
            # 9-30 다른 Statnett 계약 3,833억과 비교해 '-71%'로 보였다. 실제 정정은 1,135.9억 → 1,130.4억)
            money = " · 금액 " + won(f"{a_prev:,}") if a_prev else ""
            lines.append(f"같은 계약상대의 다른 계약 직전 공시 {day_of(m['date'])}(접수 {m['rcept_no']}, {other}){money}")
        else:
            change = ""
            if a_now and a_prev and a_now == a_prev:
                # 12-24 단독 화면: 두산에너빌리티 Shymkent 정정(종료일만 바뀜)이 '1,205,568,000,625원(약 1.21조원) → 같은 금액(+0.0%)'으로
                # 금액이 바뀐 것처럼 읽혔다 — 같으면 같다고 적는다
                change = ": 금액 그대로 " + won(f"{a_now:,}")
            elif a_now and a_prev:
                pct = (a_now - a_prev) / a_prev * 100
                change = ": " + won(f"{a_prev:,}") + " → " + won(f"{a_now:,}") + (f"({pct:+.1f}%)" if abs(pct) < 1 else f"({pct:+.0f}%)")
            label = "같은 계약(계약일·계약명 같음)" if kind == "공급계약" and other is not None else SAME_LABEL.get(kind, '같은 상대')
            lines.append(f"{label} 직전 공시 {day_of(m['date'])}(접수 {m['rcept_no']}){change}")
            # 12-23: 정정 공시가 직전 공시와 상대·금액이 같고 큰 변경(dart_filing_facts.material)도 없으면 새 사건이 아니다 — 원 공시 날
            # 이미 공개된 거래다(금호타이어 20261222800794 채무보증 정정: 폴란드 법인 7,340억원 그대로, 기간만 확정 — 오늘의 레이더 A·즉시 알림)
            if fix is not None and not fix.get("material") and a_now and a_prev and a_now == a_prev:
                routine = f"정정 공시 — {label} 직전 공시 {day_of(m['date'])}와 금액 같고 큰 변경 없음(원 공시 때 이미 공개된 거래)"
    elif me and prev_docs:
        lines.append(f"최근 {YEARS_BACK}년 같은 종류 공시 {n_listed}건(정정 포함, 목록 기준) 중 원문 {len(prev_docs)}건 확인 — {SAME_LABEL.get(kind, '같은 상대')} 없음(확인한 범위 안)")
    counted = bool(me and prev_docs and not same)
    if prev_docs and not same:
        m, t = prev_docs[0]
        a_prev = amount(t, kind)
        money = " · 금액 " + won(f"{a_prev:,}") if a_prev else ""
        lines.append(f"직전 같은 종류 공시 {day_of(m['date'])}(접수 {m['rcept_no']}){money}")
    if not counted:
        lines.append(f"최근 {YEARS_BACK}년 같은 종류 공시 {n_listed}건(정정 포함, 목록 기준)")
    r = ratio(cur, kind)
    rel = (cur or {}).get("회사와의관계", "")
    if kind == "채무보증" and same and SUBSIDIARY.search(rel) and r is not None and r < 5 and not routine:
        routine = f"같은 {rel} 채무자 반복 보증 · 자기자본 대비 {r}%"
    return lines, routine


def corp_code_of(company, corp_codes):
    names = corp_codes.get("companies", corp_codes) if isinstance(corp_codes, dict) else {}
    alias = {"현대차": "현대자동차", "LS일렉트릭": "엘에스일렉트릭", "LS ELECTRIC": "엘에스일렉트릭", "한국타이어": "한국타이어앤테크놀로지",
             "포스코": "포스코", "LS": "LS",
             # 12-20: 레이더가 붙이는 표시 이름이 고유번호 장부 이름과 달라 직전 비교가 '고유번호 없음'으로 빠졌다
             "S-OIL": "S-Oil", "LS지주": "LS", "태광": "태광산업"}
    for n in (company, alias.get(company)):
        if n and isinstance(names.get(n), dict) and names[n].get("corp_code"):
            return names[n]["corp_code"]
    return None


def enrich(cands, api_key, corp_codes, *, fetch_documents, get, budget=40):
    """Adds c['filing'] to DART candidates. Failures are recorded, never silently treated as 'nothing'."""
    used = 0
    # 12-24: 같은 회사의 정정·원 공시 여러 건이 같은 직전 공시를 다시 내려받아 예산 40건을 먼저 다 썼다
    # (12-24 01:00 실행: 원문 10건 읽고 7건 '예산 초과' — LS지주 타법인주식 정정 등). 한 실행 안에서 이미 받은 원문은 다시 받지 않고 예산도 쓰지 않는다.
    got = {}

    def docs_of(rcept):
        if rcept not in got:
            got[rcept] = fetch_documents(api_key, rcept)
        return got[rcept]
    # 12-24: 앞 후보의 직전 공시 비교(후보당 최대 MAX_PREV_DOCS건)가 예산을 먼저 써서 뒤 후보는 원문 요점조차 못 읽었다
    # (12-24 09:23 심사: OCI홀딩스 금전대여 12-23 '원문 조회 예산 초과 — 미확인'). 원문 요점을 먼저 모두 읽고(부르는 쪽 순서 그대로 —
    # scoop_screen은 소송·원문 제목이 필요한 후보를 앞에 둔다), 직전 비교는 남은 예산으로 한다 — 요점이 비교보다 먼저다.
    dart = []
    for c in cands:
        m = re.search(r"rcpNo=(\d{14})", str(c.get("url") or ""))
        if m and c.get("kind") == "단서":
            dart.append((m.group(1), c))
    pending = []
    for rcept, c in dart:
        # report: 제목이 공시 이름이 아닌 후보(레이더 기사 틀 — scoop_screen.SCOUT_CONTRACT)가 알려 준 공시 종류
        report = str(c.get("report") or str(c.get("title") or "").split(" · ", 1)[-1])
        kind = filing_type(report)
        if not kind:
            # 요점 표를 모르는 종류라도 정정 공시면 원문 정정 표만 읽는다(무엇이 바뀌었는지가 먼저 — 10-31 LS전선 교환사채 정정)
            if "정정" in report:
                used = correction_only(c, report, rcept, api_key, lambda _k, r: docs_of(r), used, budget, cached=rcept in got)
            continue
        info = {"type": kind, "rcept_no": rcept}
        if used >= budget and rcept not in got:
            c["filing"] = {**info, "error": "원문 조회 예산 초과 — 미확인"}
            continue
        try:
            used += rcept not in got
            docs = docs_of(rcept)
            f = facts(report, docs)
        except Exception as e:
            c["filing"] = {**info, "error": f"원문 조회 실패({type(e).__name__}) — 미확인"}
            continue
        info.update(facts=f["facts"], related=f["related"])
        if f.get("correction"):
            info["correction"] = f["correction"]
            info["correctionLine"] = correction_line(f["correction"], kind)
            info["correctionShort"] = correction_short(f["correction"])
        pending.append((c, info, kind, rcept, f.get("raw") or {}))
    for c, info, kind, rcept, cur in pending:
        corp = corp_code_of(c.get("company"), corp_codes)
        prev_docs, listed, err = [], 0, None
        if kind not in NO_PREVIOUS and corp:
            try:
                rows = previous_filings(api_key, corp, kind, dt.date(int(rcept[:4]), int(rcept[4:6]), int(rcept[6:8])), rcept, get=get)
                listed = len(rows)
                for meta in rows[:MAX_PREV_DOCS]:
                    if meta["rcept_no"] not in got:
                        if used >= budget:
                            break
                        used += 1
                    try:
                        prev_docs.append((meta, facts(meta["report"], docs_of(meta["rcept_no"])).get("raw") or {}))
                    except Exception:
                        continue
            except Exception as e:
                err = f"직전 공시 목록 조회 실패({type(e).__name__})"
        elif kind not in NO_PREVIOUS:
            err = "회사 고유번호 없음 — 직전 비교 못 함"
        lines, routine = compare(kind, cur, prev_docs, listed, fix=info.get("correction")) if not err else ([], None)
        if err:
            lines = [err + " — 미확인"]
        info.update(compare=lines, routine=routine)
        c["filing"] = info
    return used


def correction_only(c, report, rcept, api_key, fetch_documents, used, budget, cached=False):
    """요점 종류가 없는 정정 공시: 정정 표만. type은 비워 둔다(주간 판정 묶음은 공시 이름으로)."""
    info = {"type": None, "rcept_no": rcept, "facts": [], "related": None, "compare": [], "routine": None}
    if used >= budget and not cached:
        c["filing"] = {**info, "error": "원문 조회 예산 초과 — 미확인"}
        return used
    try:
        fix = correction(fetch_documents(api_key, rcept))
    except Exception as e:  # noqa: BLE001
        c["filing"] = {**info, "error": f"원문 조회 실패({type(e).__name__}) — 미확인"}
        return used + 1
    if fix:
        info.update(correction=fix, correctionLine=correction_line(fix), correctionShort=correction_short(fix))
    c["filing"] = info
    return used + (not cached)


def load_corp_codes():
    try:
        return json.loads((ROOT / "dart_corp_codes.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
