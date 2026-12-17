"""기사 제목의 핵심 숫자(세율·금액·규모)가 레이더 글에도 있는지 — 역추적(reverse_prior_capture)과 보도 대조(scoop_screen)가 같이 쓴다.

품목·쟁점 낱말만 겹치면 '같은 분야'일 뿐이다. 숫자까지 같으면 같은 사실일 가능성이 높고(강관 '4.20%' ↔ 관보 표 4.20%),
레이더 글 숫자와 다르면 같은 분야 다른 사실일 수 있다(도금강판 '70%대'). 레이더 글에 같은 단위 숫자가 없으면 비교 못 함.
"""
import math
import re

# 11-22: '74억달러'의 '74억'을 74억원으로 셌다(고려아연 외신 줄) — 조·억 뒤에 달러·유로·위안·엔이 붙으면 원화 금액이 아니다
NUM_RX = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(%|％|조\s*원|억\s*원|조(?!\s*(?:달러|유로|위안|엔|파운드))|억(?!\s*(?:달러|유로|위안|엔|파운드))|MW|GW|kV|만\s*대|만\s*톤|톤)(대)?")
NUM_UNIT = {"％": "%", "조원": "억", "조": "억", "억원": "억", "만대": "만대", "만톤": "만톤"}


# 12-13: 제목은 '1조5천억'·'2천500억'·'3천억'처럼 천·백을 한글로 쓴다 — 읽지 못해 '1조5천억'을 1조(1만억)로, '2천500억'을 500억으로 세고
# 레이더 글의 1조5000억원과 '숫자 다름'으로 적었다. 천·백이 든 금액·물량은 한 값으로 먼저 읽는다
KOR_AMOUNT = re.compile(r"(?:(\d[\d,]*)\s*조\s*)?(?:(\d+)\s*천\s*)?(?:(\d+)\s*백\s*)?(\d{1,3})?\s*"
                        r"(억(?!\s*(?:달러|유로|위안|엔|파운드))\s*원?|만\s*(?:대|톤))(대)?")


def _korean_amounts(text):
    """천·백이 든 금액·물량 → [(값, 단위, 원문, '대' 여부)], 읽은 자리를 비운 글."""
    out = []

    def take(m):
        jo, cheon, baek, rest, unit, band = m.groups()
        if cheon is None and baek is None:
            return m.group(0)
        v = int(cheon or 0) * 1000 + int(baek or 0) * 100 + int(rest or 0)
        u = re.sub(r"\s+", "", unit)
        if u.startswith("억"):
            v, u = v + int(jo.replace(",", "")) * 10000 if jo else v, "억"
        elif jo:
            return m.group(0)
        if v:
            out.append((v, u, m.group(0).strip(), bool(band)))
        return " "
    return out, KOR_AMOUNT.sub(take, text or "")


def numbers_in(text):
    """[(값, 단위, 원문, '대' 여부)] — 조는 억으로 바꾼다('1조2000억'은 한 값). 0은 흔해서 뺀다(휴스틸 0%)."""
    kor, text = _korean_amounts(text)
    both = re.compile(r"(\d[\d,]*)\s*조\s*(\d[\d,]*)\s*억(?!\s*(?:달러|유로|위안|엔|파운드))\s*원?")
    out = kor + [(int(m.group(1).replace(",", "")) * 10000 + int(m.group(2).replace(",", "")), "억", m.group(0).strip(), False)
                 for m in both.finditer(text or "")]
    t = both.sub(" ", text or "")
    for m in NUM_RX.finditer(t):
        try:
            v = float(m.group(1).replace(",", ""))
        except ValueError:
            continue
        unit = re.sub(r"\s+", "", m.group(2))
        if unit in ("조", "조원"):
            v *= 10000
        unit = NUM_UNIT.get(unit, unit)
        if v:
            out.append((v, unit, m.group(0).strip(), bool(m.group(3))))
    return out


def round_figure(v):
    """유효숫자 두 자리 이하(10조=100000억 → '1', 1조2000억=12000억 → '12', 500억 → '5')."""
    digits = f"{v:.6f}".rstrip("0").rstrip(".").replace(".", "").lstrip("0").rstrip("0")
    return 0 < len(digits) <= 2


def same_numbers(title, text):
    """기사 제목 숫자 중 레이더 원문에도 있는 것: (제목 숫자 원문 목록, 원문에도 있는 것 목록, 비교할 숫자가 원문에 있었는지).
    원문 글에 같은 단위 숫자가 하나도 없으면 '다름'이 아니라 비교 못 함이다(11-09: 세율 없는 단서 글 ↔ 강관 4.20%)."""
    art, item = numbers_in(title), numbers_in(text)
    comparable = any(u2 == unit for _, unit, _, _ in art for _, u2, _, _ in item)
    found = []
    for v, unit, raw, band in art:
        for w, u2, _, _ in item:
            if u2 != unit:
                continue
            # 11-22: 제목은 금액을 둥글려 쓴다 — '10조원 프로젝트' ↔ 레이더 '74억달러(약 9조8479억원)'(1.5% 차이)를 '다름'으로 적었다.
            # 유효숫자 두 자리 이하로 둥근 제목 숫자(10조·500억·1조2000억)는 5%까지, 그 밖(4882억·9조8479억)은 1%까지 같다고 본다. 세율(%)은 그대로 엄격
            tol = 0.05 if round_figure(v) else 0.01
            if (band and v <= w < v + (10 if unit == "%" else 10 ** math.floor(math.log10(v)))) or (not band and (abs(v - w) < 0.005 if unit == "%" else abs(v - w) <= max(v, w) * tol)):
                found.append(raw)
                break
    return [raw for _, _, raw, _ in art], found, comparable
