from __future__ import annotations

import collections
import html
import json
import re
import threading
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from scripts.rss_concurrent import collect_feeds
from scripts.global_news_pipeline import same_text_identity, shortlist_with_beats, summarize_selected, translate_selected
from scripts.auto_news_feed_health import build as build_feed_health, persist as persist_feed_health
from scripts import robots_rfc
from scripts.news_rss_provider import bing_as_google_rss, news_search_url

KST = ZoneInfo("Asia/Seoul")
DATA = Path("data.json")
GLOBAL_FEED_CHECKS=[]

# 12-18: 빙 뉴스는 'site:X a OR b OR c'를 '(site:X a) OR b OR c'로 읽는다 — 매체 지정이 첫 낱말에만 걸려 scmp.com·WPLG 같은 다른 매체의
# 지난 기사(96시간 안 0건)가 왔다(12-18 11:28 Auto Desk, 같은 날 탐침: Reuters 질의 12건 중 Reuters 0건). 낱말 묶음을 괄호로 싸고 두 낱말
# 이름은 따옴표로 묶으면 12건 모두 그 매체·24시간 안(탐침 #1 Reuters 12/12). 구글은 괄호 없이도 매체 지정을 전체에 걸었다
QUERIES = [
    ("Reuters", 'site:reuters.com (automotive OR EV OR "electric vehicle" OR battery OR "auto tariff" OR Hyundai OR Kia OR "LG Energy Solution" OR "Samsung SDI" OR "SK On" OR CATL OR BYD)'),
    ("Bloomberg", 'site:bloomberg.com (automotive OR EV OR "electric vehicle" OR battery OR "auto tariff" OR Hyundai OR Kia OR "LG Energy Solution" OR "Samsung SDI" OR "SK On")'),
    ("Nikkei Asia", 'site:asia.nikkei.com (automotive OR EV OR battery OR Hyundai OR Kia OR Toyota OR Panasonic OR CATL OR BYD)'),
    ("Automotive News", 'site:autonews.com (EV OR battery OR supplier OR Hyundai OR Kia OR GM OR Ford OR Toyota OR tariffs)'),
    ("Automotive World", 'site:automotiveworld.com (EV OR battery OR OEM OR supplier OR Hyundai OR Kia OR Toyota OR China)'),
    ("WardsAuto", 'site:wardsauto.com (EV OR battery OR supplier OR production OR tariff)'),
    ("InsideEVs", 'site:insideevs.com (EV OR battery OR Hyundai OR Kia OR BYD OR Tesla OR CATL)'),
    ("Electrek", 'site:electrek.co (EV OR battery OR Tesla OR Hyundai OR Kia OR BYD)'),
    ("CnEVPost", 'site:cnevpost.com (BYD OR CATL OR Xiaomi OR Zeekr OR Geely OR EV OR battery)'),
    ("CarNewsChina", 'site:carnewschina.com (BYD OR Geely OR Zeekr OR Xiaomi OR CATL OR EV)'),
    ("EV.com", 'site:ev.com (EV OR battery OR charging OR automotive)'),
    ("The Verge", 'site:theverge.com (EV OR Tesla OR autonomous OR battery OR car)'),
    # 11-01 기자 요청("내 출입처 관련 외신"): 자동차·배터리만 보던 검색에 철강·비철·전력기기·전선·에너지·화학·타이어·부품 출입처를 더한다.
    # 매체 제한 없이 출입처 영문 이름으로 찾고, 국내 매체의 영문판(코리아헤럴드·연합 등)은 아래 DOMESTIC_EN으로 뺀다(외신만).
    ("출입처·철강비철", '"POSCO" OR "Hyundai Steel" OR "Dongkuk Steel" OR "SeAH Steel" OR "KG Steel" OR "Korea Zinc" OR "Young Poong" OR "LS MnM"'),
    ("출입처·전력기기전선", '"HD Hyundai Electric" OR "LS Electric" OR "Hyosung Heavy Industries" OR "LS Cable" OR "Taihan Cable" OR "Doosan Enerbility"'),
    ("출입처·에너지화학", '"Hanwha Qcells" OR "Hanwha Solutions" OR "OCI Holdings" OR "GS Caltex" OR "Solus Advanced Materials" OR "Volta Energy Solutions" OR "Korean refiner" OR "Korean steelmakers"'),
    # 11-01 기자 명시: 석유화학·정유 6곳(자회사 SK Energy·SK Geo Centric·LG Energy Solution은 출입처 아님)
    ("출입처·석유화학정유", '"LG Chem" OR "Lotte Chemical" OR "Kumho Petrochemical" OR "S-Oil" OR "SK Innovation" OR "Hyundai Oilbank"'),
    ("출입처·타이어부품", '"Hankook Tire" OR "Kumho Tire" OR "Nexen Tire" OR "Hyundai Mobis" OR "HL Mando" OR "Hyundai Wia" OR "KG Mobility" OR "GM Korea"'),
    # 12-06: 출입처 미국 공장 현지 보도 — 이 검색만 미국 현지 매체(US_LOCAL_OK)도 받는다. 12-06 브라우저 확인(구글 뉴스 100건): 루이지애나
    # 제철소 대기 허가 '승인'은 WBRZ 10-28 보도가 국내 경쟁지 [단독](10-29)보다 하루 빨랐고, 부두 채권 소송·법원 결정(Louisiana Illuminator
    # 11-16·11-18, WBRZ 10-21)과 시에라클럽 등의 대기 허가 취소 소송(11-20)도 현지 매체가 먼저 썼다.
    # 12-06 첫 실행: 낱말 11개를 한 검색에 넣으니 구글이 관련도 순 옛 기사 78건만 줘서(12-02 부두 채권 기사들이 빠짐) 최근 7일 0건 — 넷씩 나눈다
    # (넷 이하 검색은 최근 기사부터 온다, 12-06 브라우저 확인). 이 검색은 출입처 이름이 제목·요약에 없는 현지 기사는 받지 않는다.
    ("출입처·미국 공장(루이지애나·조지아)", '"Hyundai steel mill" OR "Hyundai-POSCO" OR "Hyundai Metaplant" OR "HMGMA"'),
    ("출입처·미국 공장(조지아·앨라배마)", '"Kia Georgia" OR "Hyundai Motor Manufacturing Alabama" OR "Qcells Cartersville" OR "Qcells Dalton"'),
    ("출입처·미국 공장(테네시·버지니아)", '"LG Chem Clarksville" OR "Hankook Tire Clarksville" OR "Crucible Metals" OR "LS GreenLink"'),
]

# 12-18: 출입처 회사 하나씩 검색(관련도 순) — 구글 뉴스를 끈 뒤(robots.txt) 빙은 검색 하나에 최신 12건 남짓만 줘서, 회사 6~8곳을 OR로 묶은
# 출입처 검색이 매체 거르기(FOREIGN_OK)를 지나 남는 외신이 실행당 6건에서 3건으로 줄었다(11:05 첫 빙 실행: 받은 96건 중 매체 65·국내 22 버림).
# 실행마다 회사 6곳을 차례로(15분마다 → 약 1시간 45분에 한 바퀴) 관련도 순으로 묻는다 — 큰 외신 기사가 먼저 온다. 7일 창·매체 거르기는 같다
BEAT_COMPANIES_EN = []
for _label, _q in [q for q in QUERIES if q[0].startswith("출입처·") and not q[0].startswith("출입처·미국 공장")]:
    BEAT_COMPANIES_EN += [n for n in re.findall(r'"([^"]+)"', _q) if not n.startswith("Korean ")]
BEAT_COMPANIES_EN = list(dict.fromkeys(BEAT_COMPANIES_EN))
BEAT_ROTATION_PER_RUN = 6


# 12-18: 큰 외신 매체 지정 + 출입처 이름 묶음(빙 최신순). 매체 제한 없는 출입처 검색은 작은 매체가 12건을 채워 Reuters·Nikkei 기사가 밀린다 —
# 같은 날 탐침: 'site:reuters.com (POSCO OR "Hyundai Steel" OR …)' 12건이 모두 Reuters, 7일 안 2건(12-18·12-17). 실행마다 둘씩 차례로
# (매체 셋 × 묶음 둘 = 여섯 → 45분에 한 바퀴). 출입처 검색과 같은 7일 창·매체 거르기·국내 매체 빼기를 지난다
BEAT_OUTLETS = (("Reuters", "reuters.com"), ("Nikkei Asia", "asia.nikkei.com"), ("Bloomberg", "bloomberg.com"))
BEAT_OUTLET_GROUPS = (("철강·전력·에너지", ("출입처·철강비철", "출입처·전력기기전선", "출입처·에너지화학")),
                      ("화학·정유·타이어·부품", ("출입처·석유화학정유", "출입처·타이어부품")))
BEAT_OUTLET_PER_RUN = 2


def beat_outlet_queries():
    """[(이름표, 검색어)] — 매체마다 출입처 이름 묶음 둘."""
    by_label = dict(QUERIES)
    out = []
    for outlet, domain in BEAT_OUTLETS:
        for group, labels in BEAT_OUTLET_GROUPS:
            names = list(dict.fromkeys(n for label in labels for n in re.findall(r'"([^"]+)"', by_label.get(label, ""))
                                       if not n.startswith("Korean ")))
            if names:
                out.append((f"출입처·외신 {outlet} {group}"[:40], f"site:{domain} (" + " OR ".join(f'"{n}"' for n in names) + ")"))
    return out


def beat_rotation(now, per_run=BEAT_ROTATION_PER_RUN, outlet_per_run=BEAT_OUTLET_PER_RUN):
    """이번 실행에 물을 출입처 차례 검색 [(이름표, 검색어)] — 15분 칸마다 다음 묶음: 회사 하나씩 per_run개 + 매체 지정 outlet_per_run개."""
    slot = int(now.timestamp() // 900)
    picked = []
    if BEAT_COMPANIES_EN:
        chunks = [BEAT_COMPANIES_EN[i:i + per_run] for i in range(0, len(BEAT_COMPANIES_EN), per_run)]
        picked += [(f"출입처·회사 {n}"[:40], f'"{n}"') for n in chunks[slot % len(chunks)]]
    outlets = beat_outlet_queries()
    if outlets and outlet_per_run:
        chunks = [outlets[i:i + outlet_per_run] for i in range(0, len(outlets), outlet_per_run)]
        picked += chunks[slot % len(chunks)]
    return picked


# 출입처 검색(매체 제한 없음)은 이 외신 매체만 받는다 — 11-01 탐침 63: 매체 제한 없이 찾으니 48건 중 국내 한글 기사(헤럴드경제·매일경제·조선일보 등)와
# 주가 모음 사이트(BigGo Finance·TradingView·Yahoo Finance)가 대부분이었다.
FOREIGN_OK = re.compile(r"reuters|bloomberg|nikkei|financial times|\bft\b|wall street journal|\bwsj\b|cnbc|associated press|\bap news\b|economist|fortune|barron|"
                        r"s&p global|platts|fastmarkets|argus|mining\.com|kallanish|metal bulletin|utility dive|power engineering|t&d world|recharge|pv magazine|pv tech|"
                        r"electrek|insideevs|automotive news|automotive world|just auto|just-auto|wardsauto|tire business|tyrepress|rubber|tire technology|"
                        r"energy-storage|energy storage news|chemical & engineering|icis|hydrogen insight|financial post|politico|axios|the information|"
                        r"south china morning post|scmp|caixin|nikkei asia|the japan times|asahi|digitimes|electrive|autocar|carscoops|motor1|the verge|techcrunch|"
                        r"hydrocarbon processing|chemical week|chemweek|oil & gas journal|\bogj\b|energy intelligence|\bopis\b|"
                        # 11-01 탐침 74(석유화학·정유 검색 매체 분포): 에너지·화학 전문지
                        r"quantum commodity intelligence|hydrocarbon engineering|rigzone|\bupstream\b|energy voice|plastics news|plasticstoday|"
                        r"european rubber journal|chemanager|"
                        # 11-02 탐침 109(출입처 검색에서 허용 밖으로 버린 매체 7일치): 업계 전문지·통신만 더한다. 주가 모음(BigGo·TradingView·
                        # Yahoo Finance·MarketScreener·Investing.com)·보도자료 배포(Business Wire·PR Newswire·GlobeNewswire)·지역 방송은 그대로 뺀다.
                        r"manufacturing dive|data ?center dynamics|datacenterdynamics|\bdcd\b|tire review|modern tire dealer|gmk center|"
                        r"industrial info resources|\bec&m\b|\bupi\b|united press international", re.I)

# 국내 매체 영문판·국내 통신 — 외신 화면에서 뺀다(이미 국내 보도).
# 12-06: '출입처·미국 공장' 검색에서만 받는 미국 현지 매체(출입처 공장이 있는 루이지애나·조지아·앨라배마·테네시·버지니아의 신문·방송·
# 지역 경제지)와 철강·제조·지방채 전문지. 일반 출입처 이름 검색(차 도난·사고 기사가 많다)에는 그대로 받지 않는다(11-02 원칙 유지).
US_LOCAL_OK = re.compile(r"louisiana illuminator|the advocate|nola\.com|times-picayune|\bwbrz\b|\bwafb\b|\bwgno\b|\bwwl\b|\bwdsu\b|\bkplc\b|american press|"
                         r"baton rouge business report|10/12 industry report|biz new orleans|new orleans citybusiness|gonzales weekly citizen|donaldsonville chief|"
                         r"louisiana ?radio ?network|the center square|"
                         r"atlanta journal|\bajc\b|savannah morning news|bryan county news|coastal courier|statesboro herald|\bwtoc\b|\bwsav\b|\bwjcl\b|"
                         r"georgia recorder|\bthe current\b|atlanta business chronicle|daily citizen-news|daily tribune news|lagrange daily news|\bwrbl\b|capitol beat|"
                         r"\bal\.com\b|montgomery advertiser|\bwsfa\b|alabama daily news|alabama reflector|yellowhammer|opelika-auburn news|birmingham business journal|"
                         r"tennessean|leaf-chronicle|clarksville ?now|clarksville online|tennessee lookout|\bwkrn\b|\bwaka\b|\bwsmv\b|daily memphian|commercial appeal|"
                         # 12-07: 버지니아 체서피크(LS전선 LS GreenLink 공장)를 자주 쓰는 공영방송 WHRO·주 경제지·주 정책 매체·노퍽 방송 WVEC(13NewsNow)
                         r"virginian-pilot|\bwavy\b|\bwtkr\b|\bwhro\b|virginia business|virginia mercury|13newsnow|\bwvec\b|cardinal news|houston chronicle|"
                         r"steel market update|assembly magazine|bond buyer|inside climate news|insideclimate|\bgrist\b|e&e news", re.I)

# 12-07: 미국 공장 현지 보도 가운데 지역 행사·기부 기사(공장 소식이 아님) — 'HMGMA honors Veterans Day with $10,000 investment in …'처럼
# 'investment' 낱말로 B(투자)에 오를 수 있었다. '출입처·미국 공장' 검색에서만 뺀다
US_COMMUNITY = re.compile(r"\bdonat(?:es|ed|ion|ions)\b|\bcharit|\bscholarships?\b|\bunited way\b|\bvolunteer|\btoy drive\b|\bfood bank\b|"
                          r"\bsoftball\b|\bgolf (?:tournament|classic)\b|\bholiday (?:parade|celebration|party)\b|\bveterans day\b|"
                          r"\bbest for vets\b|\bheroes make america\b|\bschool supplies\b|\bblood drive\b|\b5k\b|"
                          # 12-07: Statesboro Herald 'Hyundai Metaplant … employee-led initiative for veterans'(참전용사 행사)가 C로 남았다
                          r"\bveterans\b|\bemployee-led\b|"
                          # 12-12: WSFA 'Hyundai Motor Manufacturing Alabama holds 22nd annual Toys for Tots drive'(장난감 기부)가 '공장' 낱말로 B에 올랐다 —
                          # 'toy drive'만 있어 'Toys for Tots drive'를 못 걸렀다. 물품 모으기 행사(drive) 이름도 같이
                          r"\btoys? for tots\b|\b(?:toy|coat|food|clothing|school supply) drives?\b|\bangel tree\b", re.I)

DOMESTIC_EN = re.compile(r"korea herald|korea times|joongang|yonhap|korea economic daily|ked global|businesskorea|business korea|pulse by maeil|maeil|"
                         r"chosun|donga|hankyoreh|aju|seoul economic|the investor|korea bizwire|korea\.net|arirang|kbs|mbc|sbs|kpop|asiae|"
                         r"etnews|thelec|the elec|biz\.chosun|koreatechtoday|koreaittimes|newsis|news1|edaily|businesspost|mk\.co\.kr|hankyung", re.I)

KOREA_SIGNALS = [
    "hyundai", "kia", "genesis", "hyundai mobis", "lg energy solution", "lg energy", "samsung sdi", "sk on",
    "sk innovation", "posco", "hanwha", "hl mando", "hyundai transys", "hyundai wia", "kg mobility",
    "gm korea", "renault korea", "korea", "south korea", "korean", "seoul",
    # 철강·비철·전력기기·전선·에너지·화학·타이어 출입처
    "hyundai steel", "dongkuk", "seah", "kg steel", "korea zinc", "young poong", "ls mnm", "ls electric", "ls cable", "taihan",
    "hd hyundai electric", "hyosung heavy", "doosan enerbility", "qcells", "oci holdings", "gs caltex", "hankook tire", "kumho tire", "nexen tire",
    # 11-01 석유화학·정유
    "lg chem", "lotte chemical", "kumho petrochemical", "s-oil", "hyundai oilbank", "hd hyundai oilbank",
]
INDUSTRY = [
    "ev", "electric vehicle", "battery", "ess", "autonomous", "self-driving", "tariff", "trade", "recall",
    "plant", "factory", "production", "investment", "contract", "supply", "order", "sales", "price",
    "lithium", "lfp", "solid-state", "charging", "software", "robotaxi", "export",
    "steel", "steelmaker", "zinc", "copper", "smelter", "transformer", "transformers", "cable", "cables", "grid", "power equipment",
    "solar", "polysilicon", "refinery", "refiner", "petrochemical", "chemical", "tire", "tires", "nuclear", "turbine", "antidumping", "anti-dumping",
    "reactor", "reactors", "smr", "wind", "offshore wind", "subsea", "hvdc", "substation", "module", "modules", "wafer", "cell", "cells", "lng",
    # 11-01 석유화학·정유('refining'·'naphtha cracker'가 없어 출입처·석유화학정유 검색 결과가 모두 점수 없음으로 빠졌다)
    "refining", "refineries", "petrochemicals", "chemicals", "naphtha", "cracker", "crackers", "ethylene", "propylene",
    "polyethylene", "polypropylene", "olefins", "aromatics", "paraxylene", "synthetic rubber", "crude", "jet fuel",
]
HIGH_IMPACT = [
    "tariff", "investment", "contract", "order", "supply", "factory", "plant", "production", "recall",
    "fire", "battery", "ess", "autonomous", "export", "sales", "price", "shutdown", "strike", "union"
]


def _word_re(words):
    # 낱말 경계로만 센다 — 예전 부분 문자열 비교는 'ev'가 every·seven, 'ess'가 business·less, 'oci'가 social에도 걸렸다(11-01 점검).
    return [re.compile(r"(?<![a-z0-9])" + re.escape(w) + r"(?![a-z0-9])") for w in words]


INDUSTRY_RE, KOREA_RE, IMPACT_RE = _word_re(INDUSTRY), _word_re(KOREA_SIGNALS), _word_re(HIGH_IMPACT)


def hits(patterns, text: str) -> int:
    return sum(1 for p in patterns if p.search(text))


# 직접 출입처(AGENTS.md 목록)만 — 계열사·부분 일치는 빼고(포스코퓨처엠·포스코인터내셔널은 포스코가 아님, HD현대중공업·현대엔지니어링·
# 두산밥캣은 출입처 아님), 긴 이름을 먼저 본다. 외신 출입처 항목은 오늘의 레이더(출입처 외신)와 자동 보도 대조에 오른다.
BEAT_EN = [
    (r"posco holdings", "포스코홀딩스"),
    (r"posco(?!\s+(?:holdings|future\s*m|international|e&c|dx|steeleon|m-tech|eco))", "포스코"),
    (r"hyundai steel", "현대제철"), (r"hyundai[\s-]*posco", "현대제철"),   # 12-06 현대제철·포스코 루이지애나 합작(HPLS)
    (r"crucible metals", "고려아연"), (r"ls greenlink", "LS전선"), (r"\bhmgma\b|\bhmma\b", "현대차"),   # 12-06 미국 법인 — us_osha_watch.RULES와 같게
    # 12-06 #1450이 위 줄 끝 주석에 동국 두 규칙을 붙여 넣어 출입처 외신에서 동국제강·동국씨엠이 빠졌다(약 30분) — 따로 줄로 되돌림
    (r"dongkuk\s+(?:cm|coated)", "동국씨엠"), (r"dongkuk(?!\s+(?:cm|coated))", "동국제강"),
    (r"seah steel", "세아제강"), (r"seah holdings", "세아홀딩스"), (r"kg steel", "KG스틸"),
    (r"korea zinc", "고려아연"), (r"young\s?poong", "영풍"), (r"ls\s?mnm", "LS MnM"),
    (r"hd hyundai electric", "HD현대일렉트릭"), (r"ls electric", "LS일렉트릭"), (r"ls cable", "LS전선"), (r"taihan", "대한전선"),
    (r"doosan enerbility|doosan(?!\s+(?:bobcat|robotics|fuel cell|tesna|corp))", "두산에너빌리티"),
    (r"hanwha solutions|hanwha q\s?cells|\bq\s?cells\b", "한화솔루션"), (r"oci holdings|\boci\b", "OCI"), (r"gs caltex", "GS칼텍스"),
    (r"lg chem\b", "LG화학"), (r"lotte chemical(?!\s+titan)", "롯데케미칼"), (r"kumho petrochemical", "금호석유화학"),
    # 12-20 기자 명시 출입처. 전지박 자회사 Volta Energy Solutions(헝가리·캐나다 공장)는 현지 기사에 모회사 이름 없이 나온다
    (r"solus advanced materials|volta energy solutions", "솔루스첨단소재"),
    (r"s-oil\b", "S-OIL"), (r"(?:hd\s+)?hyundai oil\s?bank", "HD현대오일뱅크"), (r"sk innovation", "SK이노베이션"),
    (r"hankook tire", "한국타이어"), (r"kumho tire", "금호타이어"), (r"nexen tire", "넥센타이어"),
    (r"hyundai mobis", "현대모비스"), (r"hl mando|\bmando\b", "HL만도"), (r"hyundai wia", "현대위아"),
    (r"kg mobility", "KG모빌리티"), (r"gm korea", "한국GM"), (r"renault korea", "르노코리아"),
    # 12-06: 'Hyundai Power Transformers'(HD현대일렉트릭 미국 법인, 앨라배마)가 현대차로, 'Hyundai electric SUV'가 아무 출입처도 아닌 것으로 읽혔다 —
    # 'electric'은 옛 회사 이름(Hyundai Electric & Energy)일 때만 빼고, 트레일러 회사 Hyundai Translead(출입처 아님)도 뺀다
    (r"hyundai power transformers", "HD현대일렉트릭"),
    (r"(?<!hd )hyundai(?:\s+motor)?(?![\s-]*posco)(?!\s+(?:steel|mobis|wia|engineering|e&c|heavy|rotem|glovis|marine|merchant|card|capital|department|hope|transys|elevator|electric\s+(?:&|and)\s+energy|power\s+transformers|translead|oil\s?bank))", "현대차"),
    (r"\bkia\b", "기아"),
]
BEAT_RE = [(re.compile(r"(?<![a-z0-9])" + p, re.I), ko) for p, ko in BEAT_EN]


# 영어 제목은 그룹 이름만 쓰고(「Posco to supply new battery materials to LGES」) 본문 첫머리 주체는 계열사인 기사가 있다
# (11-03 운영: Just Auto — 실제는 포스코퓨처엠·LG에너지솔루션 예비 계약인데 '포스코' 외신 B로 떴다). 본문 첫 400자에 계열사 이름이 나오면
# 그 계열사를 적어 둔다 — 레이더는 참고(C)로 내리고 '출입처 외일 수 있음'을 붙인다(빼지는 않는다: 그룹 기사일 수도 있다).
AFFILIATE_LEAD = {
    # 12-01 운영: electrive·Automotive World 「Altilium … POSCO HY Clean Metal」(포스코홀딩스·화유 합작 재활용 법인)이 '포스코' B로 떴다
    # — 셋째 칸은 한국어 요약에서 찾을 낱말(요약은 「포스코(POSCO) HY클린메탈」처럼 띄어 적는다)
    # 12-23 운영: Automotive News 「Battery materials production at Posco, GM plant in Quebec delayed again」(본문 없이 제목만)이
    # '포스코' B·"포스코 공장 퀘벡"으로 대조돼 '미보도 후보' — 퀘벡 베캉쿠르 양극재 공장은 GM·포스코퓨처엠 합작(얼티엄캠)이고 국내 기사도
    # 「포스코퓨처엠·GM 캐나다 공장」으로 쓴다. 배터리·양극재 문맥에서 포스코와 GM이 나란히 나오면 포스코퓨처엠으로 본다
    "포스코": [(r"posco\s+future\s*m|ultium\s*cam|b[ée]cancour"
              r"|(?s:(?=.*\b(?:battery|batteries|cathode)\b).*(?:posco[\s,&]+(?:and\s+)?(?:gm|general\s+motors)|(?:gm|general\s+motors)[\s,&]+(?:and\s+)?posco)\b)",
              "포스코퓨처엠", r"포스코퓨처엠|얼티엄\s?캠"), (r"posco\s+international", "포스코인터내셔널"), (r"posco\s+e&c", "포스코이앤씨"),
             (r"posco\s+dx", "포스코DX"), (r"posco\s+hy\s*clean\s*metal", "포스코HY클린메탈", r"HY\s?클린\s?메탈")],
    "LG화학": [(r"lg energy solution|\blges\b", "LG에너지솔루션")],
    "SK이노베이션": [(r"\bsk on\b", "SK온"), (r"\bsk energy\b", "SK에너지"), (r"sk geo\s?centric", "SK지오센트릭"), (r"\bsk e&s\b", "SK E&S")],
    "현대차": [(r"hyundai rotem", "현대로템"), (r"hyundai glovis", "현대글로비스"), (r"hyundai transys", "현대트랜시스"),
             (r"hyundai (?:engineering|e&c)", "현대건설·현대엔지니어링")],
    "두산에너빌리티": [(r"doosan bobcat", "두산밥캣"), (r"doosan robotics", "두산로보틱스")],
    "한화솔루션": [(r"hanwha aerospace", "한화에어로스페이스"), (r"hanwha ocean", "한화오션")],
}


def affiliate_lead(companies: list[str], text: str, ko_summary: str = "", title: str = "", ko_title: str = "") -> list[str]:
    """제목(영어·한국어), 본문 첫 400자(영어) 또는 한국어 요약 첫 150자에 나온 출입처 계열사 이름(출입처별 하나).
    11-03 운영: 매체 RSS 창에서 빠진 뒤엔 본문(articleText) 없이 번역 캐시로만 다시 올라와 영어 본문을 못 본다 — 한국어 요약도 본다.
    12-01 운영: Automotive World 「Altilium and Marubeni line up POSCO HY Clean Metal deal」은 본문·요약 없이 제목만 들어와
    계열사 이름이 제목에 있는데도 '포스코' B로 떴다 — 제목도 본다."""
    lead = ((title or "") + "\n" + (text or "")[:400]).lower()
    ko = (ko_title or "") + "\n" + (ko_summary or "")[:150]
    out = []
    for c in companies or []:
        for rx, name, *ko_rx in AFFILIATE_LEAD.get(c, []):
            in_ko = re.search(ko_rx[0], ko) if ko_rx else any(n and n in ko for n in name.split("·"))
            if (re.search(rx, lead) or in_ko) and name not in out:
                out.append(name)
                break
    return out


def beat_companies(text: str) -> list[str]:
    out = []
    for rx, ko in BEAT_RE:
        if rx.search(text or "") and ko not in out:
            out.append(ko)
    return out


# 국내 기사 제목에 나올 사건 낱말(한국어 제목에서 고른다) — 자동 보도 대조 검색어. 회사 이름에 든 낱말(한국'타이어')은 쓰지 않는다.
KO_EVENTS = [("원자로", r"원자로|원전|SMR|소형모듈"), ("해상풍력", r"해상풍력"), ("해저케이블", r"해저\s?케이블|HVDC"), ("변압기", r"변압기"),
             ("모노파일", r"모노파일"), ("제련소", r"제련"), ("관세", r"관세|반덤핑|상계"), ("리콜", r"리콜"),
             # 법원 사건(11-11 운영): digitimes 「서울 법원, LG화학의 론베이 단위 양극재 생산 중단 신청 기각한 것으로 알려져」가 '생산 중단'
             # 때문에 "LG화학 감산"으로 대조돼 '미보도 후보' — 국내 기사는 「법원, 中 양극재 특허침해금지 가처분 기각…LG화학 "즉시항고"」
             # (디일렉 11-06)·「법원, LG화학 낸 中 롱바이 양극재 특허 가처분 기각」(한국신용신문 11-10). 법원 낱말을 '감산'보다 앞에 둔다.
             ("가처분", r"가처분|금지\s?명령"), ("법원", r"법원|기각|판결|항소|항고|승소|패소|배심"), ("소송", r"소송|제소|고소"),
             # 11-23 운영: Tyrepress 「금호타이어, 함평공장 100억원 보조금 신청」이 "금호타이어 공장"으로만 대조됐다 — 지원금 낱말을 공장보다 앞에
             # 12-06: 회사의 가격 조정(인상·인하)은 보조금보다 앞에 — '하락·상승'(시장 가격)·'할인'(판촉)은 회사 사건이 아니라 넣지 않는다
             ("가격 인상", r"(?:가격|값|판매가)\s?(?:[가-힣A-Za-z0-9%$.,]{1,6}\s){0,2}(?:인상|올려|올린|올렸)"),
             # 12-06 운영: Electrek 「세액공제 종료 이후 전기차 가격 최대 하락 TOP 10…현대차 아이오닉 5」가 '하락'을 몰라 '보조금'(세액공제)으로만
             # 대조돼 국내 생산세액공제 기사로 '관련 보도 있음'. 차값의 '하락'은 가격 인하로 본다 — 원자재·철강 '가격 하락'(시세)은 그대로 뺀다.
             ("가격 인하", r"(?:가격|값|판매가)\s?(?:[가-힣A-Za-z0-9%$.,]{1,6}\s){0,2}(?:인하|내려|내린|내렸|낮춰|낮춘|낮췄)"
                          r"|(?:전기차|차량|자동차|차|EV|SUV)\s?(?:가격|값|판매가)\s?(?:[가-힣A-Za-z0-9%$.,]{1,6}\s){0,2}(?:하락|떨어)"),
             ("보조금", r"보조금|지원금|인센티브|세액\s?공제"),
             ("수주", r"수주|공급\s?계약"), ("공장", r"공장|생산기지|생산\s?시설|제조\s?시설"),
             # 12-06 운영: 「현대차, 울산 전기차 공장 준공」·「…공장 한국에 오픈」·「…신규 전기차 공장 개설」이 '공장' 하나로만 대조됐다 — '공장'은 대조기에서
             # 흔한 말(radar_press_check.GENERIC)이라 제목 판정에 못 써서, 국내 기사 「현대차 울산EV공장 준공」이 수백 건인데도 '미보도 후보'로 떴다.
             # 준공·개설·오픈은 '신설'(digest.mjs ALT: 준공·가동·건설·착공·증설·새 공장)로 대조한다
             # 12-06 운영(같은 날 다시 번역): Nikkei 「현대차, 판매 부진 속 한국에 새 전기차 공장 열어」 — '새 ○○ 공장'·'공장 열어'도
             ("신설", r"준공|완공|착공|개설|증설|신공장|새\s?(?:[가-힣A-Za-z]{1,6}\s?)?공장|공장\s?(?:을\s?)?(?:열어|열었|연다|열고)|문을?\s?열|오픈(?!AI|에이아이|소스)"), ("투자", r"투자"), ("MOU", r"MOU|양해각서"),
             # 12-18 운영: Automotive News 「현대차, 글로벌 판매 부문장에 랜디 파커 승진 임명…북미 CEO에 테드로스 멩기스테」가 사건 낱말이 없어
             # 참고(C)·대조 안 함이었다 — 기자는 인사를 단독으로 잡길 원한다(12-10). 직함과 함께 쓴 교체·물러남, '신임 ○○'도 인사로 본다
             ("입찰", r"입찰"), ("인수", r"인수|매각"),
             ("인사", r"임명|선임(?!연구)|승진|내정|발탁|영입|사임|퇴임|용퇴"
                     r"|(?:CEO|COO|CFO|CTO|사장|대표|법인장|본부장|부문장|수장|경영진|회장|의장)\s?(?:[가-힣]{1,3}\s?)?(?:교체|물러)"
                     r"|신임\s?(?:CEO|COO|CFO|CTO|사장|대표|법인장|본부장|부문장|회장|의장|최고)"),
             ("파업", r"파업|노조"), ("양극재", r"양극재|음극재|전구체"), ("감산", r"감산|생산\s?중단|가동\s?중단"), ("ESS", r"ESS|에너지\s?저장"),
             # 11-23 운영: InsideEVs 「"포기할 수 없다" 현대차 R&D 수장, 전고체 배터리 베팅에 대해 언급하다」가 "현대차 배터리"로 대조돼
             # 「삼성SDI, 현대차 신차 배터리 수주전 가세」·「현대차 美 증설…배터리 ESS행」으로 '관련 보도 있음' — 전고체를 배터리보다 앞에
             ("태양광", r"태양광|폴리실리콘"), ("철강", r"철강|강판|열연|냉연"), ("전고체", r"전고체|고체\s?(?:배터리|전지)"), ("배터리", r"배터리"), ("타이어", r"타이어"),
             # 11-01 석유화학·정유 — '석유화학'은 금호석유화학 이름에 들어 있어 그 회사 기사에서는 위 규칙대로 빠진다
             ("구조조정", r"구조조정|사업\s?재편|통폐합"), ("나프타", r"나프타|NCC|크래커|에틸렌"), ("정제마진", r"정제\s?마진|정유"),
             ("석유화학", r"석유화학|유화")]


# 더 좁은 낱말이 이미 잡히면 넓은 낱말은 더하지 않는다 — 대조기는 낱말 하나만 제목에 있어도 맞추므로 '배터리'가 남으면 다른 배터리 기사가 붙는다
NARROWER = {"배터리": ("전고체",),
             # 가격 기사에 붙은 '세액공제'·'보조금'은 배경 낱말이다 — "현대차 보조금"으로 찾으면 국내 보조금 기사가 붙는다(12-06)
             "보조금": ("가격 인상", "가격 인하")}


# 12-18: 번역이 안 된 외신(영어 원제로 실음, #2044)은 한국어 제목이 없어 사건 낱말이 비고 늘 참고(C)·대조 안 함이 된다 — Workers AI 한도가
# 바닥난 날(12-17 밤~12-18) 출입처 외신이 모두 그랬다. 한국어 제목이 없을 때만 영어 제목에서 같은 낱말(같은 순서·좁은 낱말 규칙)을 찾는다.
# 모호한 말(deal·order 단독 등)은 넣지 않는다 — 대조 낱말이 넓으면 다른 기사가 붙는다
EN_EVENTS = {
    "원자로": r"\b(?:reactors?|nuclear|SMRs?)\b", "해상풍력": r"\boffshore wind\b", "해저케이블": r"\b(?:subsea|submarine) cables?\b|\bHVDC\b",
    "변압기": r"\btransformers?\b", "모노파일": r"\bmonopiles?\b", "제련소": r"\bsmelt(?:er|ers|ing)\b",
    "관세": r"\b(?:tariffs?|anti-?dumping|countervailing)\b", "리콜": r"\brecall(?:s|ed|ing)?\b",
    "가처분": r"\binjunctions?\b", "법원": r"\b(?:court|ruling|verdict|jury|appeals? court)\b", "소송": r"\b(?:lawsuits?|sues|sued|suing)\b",
    "가격 인상": r"\b(?:price (?:hikes?|increases?)|raises? prices?|hikes? prices?)\b",
    "가격 인하": r"\b(?:price cuts?|cuts? prices?|slashes prices?|lowers prices?)\b",
    "보조금": r"\b(?:subsid(?:y|ies)|incentives?|tax credits?)\b",
    "수주": r"\b(?:wins?|won|secures?|secured|lands?|landed) (?:an? )?(?:[\w$.,-]+ ){0,5}(?:orders?|contracts?)\b|\bsupply (?:deal|contract|agreement)s?\b",
    "공장": r"\b(?:plants?|factor(?:y|ies)|manufacturing facilit(?:y|ies))\b",
    "신설": r"\b(?:breaks? ground|groundbreaking|new (?:\w+ )?(?:plant|factory)|opens? (?:\w+ )?(?:plant|factory)|completes? (?:construction|plant))\b",
    "투자": r"\binvest(?:s|ed|ing|ment|ments)?\b", "MOU": r"\b(?:MOU|memorandum of understanding)\b",
    "입찰": r"\b(?:bids?|bidding|tenders?)\b", "인수": r"\b(?:acquir(?:e|es|ed|ing)|acquisition|takeover|divest\w*|sells? (?:its )?stake)\b",
    "인사": r"\b(?:appoint(?:s|ed)?|names? (?:new )?(?:CEO|president|chief)|promot(?:es|ed)|steps? down|resign(?:s|ed)?|new (?:CEO|chief executive))\b",
    "파업": r"\b(?:strikes?|walkouts?|union)\b", "양극재": r"\b(?:cathode|anode|precursor)s?\b",
    "감산": r"\b(?:production cuts?|cuts? production|halts? production|idles?|suspends? production)\b",
    "ESS": r"\b(?:ESS|energy storage)\b", "태양광": r"\b(?:solar|polysilicon)\b", "철강": r"\bsteel\b",
    "전고체": r"\bsolid-state\b", "배터리": r"\bbatter(?:y|ies)\b", "타이어": r"\btyres?\b|\btires?\b",
    "구조조정": r"\b(?:restructur\w+|reorgani[sz]\w+)\b", "나프타": r"\b(?:naphtha|NCC|crackers?|ethylene)\b",
    "정제마진": r"\brefining margins?\b|\brefiner(?:y|ies)\b", "석유화학": r"\bpetrochemicals?\b",
}


def check_terms(ko_title: str, companies: list[str], en_title: str = "") -> list[str]:
    out = []
    use_en = not (ko_title or "").strip() and bool((en_title or "").strip())
    for term, pat in KO_EVENTS:
        if any(term in c for c in companies):
            continue
        if any(n in out for n in NARROWER.get(term, ())):
            continue
        hit = (re.search(EN_EVENTS[term], en_title, re.I) if use_en and term in EN_EVENTS else re.search(pat, ko_title or ""))
        if hit and term not in out:
            out.append(term)
        if len(out) == 2:
            break
    return out


def drop_cut_number(desc: str) -> str:
    """매체 RSS 설명이 숫자 중간에서 잘린 꼴('… more than 287,0 ...')이면 잘린 숫자 조각을 떼고 '…'만 남긴다.
    12-18: InsideEVs 설명 '… stations to more than 287,0 ...'가 '통합 급속 충전소 287곳 돌파'로 옮겨졌다(실제 28만7천여 곳 — 숫자 꼬리가 잘림)."""
    m = re.search(r"\s*(?:[\d.,]*\d[\d.,]*)\s*(?:\.\.\.|…)\s*$", desc or "")
    if not m:
        return desc or ""
    return (desc[:m.start()].rstrip(" ,;:-") + " …").strip()


def title_only(summary: str, title: str) -> bool:
    """구글 뉴스 RSS 설명 칸은 '제목 + 매체 이름'뿐이다 — 이걸 '요약'으로 번역하지 않는다(11-01: 요약 칸이 제목 번역 되풀이)."""
    norm = lambda t: re.sub(r"[^a-z0-9]+", "", (t or "").lower())
    s, t = norm(summary), norm(re.sub(r"\s+-\s+[^-]+$", "", title or ""))
    return not s or (bool(t) and s.startswith(t) and len(s) - len(t) <= 60)


def get(url: str, timeout: int = 15) -> bytes:
    # 요청 이름은 하나로 고정한다(11-01 기자 결정): 매체가 거절하면 다른 이름으로 다시 묻지 않고 '수집 실패'로 기록한다.
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 AutoIndustryGlobalRadar/1.1", "Accept": "application/rss+xml,application/xml,text/xml,*/*"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def clean(text: str) -> str:
    text = re.sub(r"<script.*?</script>|<style.*?</style>|<[^>]+>", " ", text or "", flags=re.I | re.S)
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def looks_korean(text: str) -> bool:
    return bool(re.search(r"[가-힣]", text or ""))


WORKER_TRANSLATE = "https://seoul-reporting-radar.shhong9173.workers.dev/ingest/translate"


# 12-18: 워커 번역·요약이 실패한 이유를 건수로 센다(HTTP 상태·예외 이름·워커가 돌려준 모델별 이유 앞부분) — 12-17 밤부터 워커 번역이
# 0건이었는데 로그에 이유가 없었다. 키·토큰·기사 글은 남기지 않는다
WORKER_FAILS = collections.Counter()
_WORKER_FAILS_LOCK = threading.Lock()


# 12-18: Workers AI 무료 일일 한도 소진(4006)을 한 번 받으면 이번 실행에서는 워커 번역·요약을 더 부르지 않는다(다음 실행에 다시 본다 —
# 문서상 00:00 UTC에 다시 차지만 12-18엔 09:00 KST 뒤에도 4006이 이어지다 13:25 KST께 풀렸다)
QUOTA_OUT = re.compile(r"\b4006\b|daily free allocation|한도 소진", re.I)
_WORKER_STATE = {"quotaOut": False, "skipped": 0}


def reset_worker_state():
    with _WORKER_FAILS_LOCK:
        WORKER_FAILS.clear()
        _WORKER_STATE.update(quotaOut=False, skipped=0)


def _worker_fail(reason):
    reason = re.sub(r"\s+", " ", str(reason or "이유 없음"))
    with _WORKER_FAILS_LOCK:
        WORKER_FAILS[reason[:220]] += 1
        if QUOTA_OUT.search(reason):
            _WORKER_STATE["quotaOut"] = True


def _worker_post(body, timeout):
    """워커 번역 경로 호출 → 첫 결과(dict) 또는 None(실패 이유는 WORKER_FAILS에)."""
    import os
    token = os.environ.get("MCP_ACCESS_TOKEN", "").strip()
    if not token:
        return None
    with _WORKER_FAILS_LOCK:
        if _WORKER_STATE["quotaOut"]:
            _WORKER_STATE["skipped"] += 1
            return None
    req = urllib.request.Request(WORKER_TRANSLATE, data=json.dumps(body).encode(), method="POST",
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json",
                                          "User-Agent": "seoul-reporting-radar global_collector"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return (json.loads(r.read()).get("results") or [{}])[0]
    except urllib.error.HTTPError as e:
        _worker_fail(f"HTTP {e.code}")
    except Exception as e:  # noqa: BLE001
        _worker_fail(type(e).__name__)
    return None


def translation_summary(rows):
    """12-18: 외신 번역 상태(건수·한도 소진·대표 이유 앞부분) — 수집 상태 줄(radar_tool_views '외신 번역')이 읽는다. 기사 글은 넣지 않는다."""
    statuses = collections.Counter(str(x.get("translationStatus") or "?") for x in rows if isinstance(x, dict))
    with _WORKER_FAILS_LOCK:
        top = WORKER_FAILS.most_common(1)
        out = {"statuses": dict(statuses), "workerFailures": sum(WORKER_FAILS.values()), "quotaOut": bool(_WORKER_STATE["quotaOut"])}
    if top:
        out["topReason"] = top[0][0][:160]
    return out


def _worker_post_many(body, timeout):
    """워커 번역 경로 호출 → 결과 목록(입력 순서) 또는 None(실패 이유는 WORKER_FAILS에)."""
    import os
    token = os.environ.get("MCP_ACCESS_TOKEN", "").strip()
    if not token:
        return None
    with _WORKER_FAILS_LOCK:
        if _WORKER_STATE["quotaOut"]:
            _WORKER_STATE["skipped"] += 1
            return None
    req = urllib.request.Request(WORKER_TRANSLATE, data=json.dumps(body).encode(), method="POST",
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json",
                                          "User-Agent": "seoul-reporting-radar global_collector"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            res = json.loads(r.read()).get("results")
    except urllib.error.HTTPError as e:
        _worker_fail(f"HTTP {e.code}")
        return None
    except Exception as e:  # noqa: BLE001
        _worker_fail(type(e).__name__)
        return None
    return res if isinstance(res, list) and len(res) == len(body.get("texts") or []) else None


def worker_translate(text: str) -> str:
    """워커(Cloudflare Workers AI)에 번역을 맡긴다 — MCP_ACCESS_TOKEN이 있을 때만. 실패하면 빈 문자열(다음 번역기로)."""
    res = _worker_post({"texts": [text]}, 40)
    if res is None:
        return ""
    ko = str(res.get("ko") or "").strip()
    if res.get("status", "").startswith("translated_ai") and looks_korean(ko):
        return ko
    _worker_fail(res.get("reason") or res.get("status") or "응답 없음")
    return ""


# 12-18: 지난 실행의 보조 번역(MyMemory) — 워커 번역이 안 될 때 MyMemory를 다시 부르지 않고 이것을 쓴다(MyMemory 무료 한도도 닿았다).
# 워커가 되면 예전처럼 워커로 다시 번역한다(보조 번역은 다시 쓰지 않는 규칙 그대로). 열쇠는 번역할 때와 같은 꼴(clean·1000자)
FALLBACK_PREV: dict[str, str] = {}


def remember_fallbacks(previous):
    """지난 global.json에서 보조 번역으로 옮긴 제목·설명 → 그 번역."""
    out = {}
    for x in previous if isinstance(previous, list) else []:
        if not isinstance(x, dict):
            continue
        if x.get("translationStatus") == "translated_fallback" and x.get("title") and looks_korean(x.get("koTitle") or ""):
            out[clean(x["title"])[:1000]] = x["koTitle"]
        if x.get("summaryTranslationStatus") == "translated_fallback" and x.get("summary") and looks_korean(x.get("koSummary") or ""):
            out[clean(str(x["summary"])[:900])[:1000]] = x["koSummary"]   # translate_selected가 설명 앞 900자만 번역에 보낸다
    return out


# 12-18: 제목 묶음 번역 — 이번 실행에서 새로 옮길 제목을 워커에 16개씩 한 요청으로(워커가 8개씩 지시문 한 번에 옮긴다, translate.mjs
# BATCH_MAX). 제목 하나마다 긴 지시문을 보내던 것이 Workers AI 무료 한도를 빨리 썼다. 받은 번역은 아래 translate()가 먼저 쓴다
PRE_TITLES: dict[str, str] = {}
PRE_TITLE_REQUEST = 16


def pretranslate_titles(rows, previous):
    """지난 번역을 다시 쓸 줄(same_text_identity)을 빼고 남은 제목·설명을 묶어 워커에 — {정리한 글: 번역}. 실패는 WORKER_FAILS에(그 글은 하나씩).
    12-18 저녁: 설명(요약 칸 앞 900자 — translate_selected가 번역에 보내는 그대로)도 같은 묶음으로. 설명은 평균 150자 안팎인데 하나씩 보내면
    지시문(SYSTEM, 약 800토큰)이 글마다 붙어 무료 한도의 대부분이 지시문 값이었다. 제목을 다 보낸 뒤 설명(출입처 먼저)."""
    cache = {x.get("url"): x for x in previous if isinstance(x, dict)} if isinstance(previous, list) else {}
    # 출입처 외신(beatCompanies)을 먼저 — 한도가 실행 중간에 바닥나면 기자 출입처 기사가 AI 번역을 먼저 받게(12-18)
    ordered = sorted((r for r in rows if isinstance(r, dict)), key=lambda r: not r.get("beatCompanies"))
    need = [r for r in ordered if r.get("title") and not same_text_identity(r, cache.get(r.get("url")))]
    titles = list(dict.fromkeys([clean(r.get("title") or "")[:1000] for r in need]
                                + [clean(str(r.get("summary") or "")[:900])[:1000] for r in need]))
    titles = [t for t in titles if t and not (looks_korean(t) and not re.search(r"[A-Za-z]{3,}", t))]
    out = {}
    for i in range(0, len(titles), PRE_TITLE_REQUEST):
        part = titles[i:i + PRE_TITLE_REQUEST]
        res = _worker_post_many({"texts": part, "batch": True}, 90)
        if res is None:
            break
        for t, r in zip(part, res):
            ko = str((r or {}).get("ko") or "").strip()
            if str((r or {}).get("status") or "").startswith("translated_ai") and looks_korean(ko):
                out[t] = ko
            elif r and r.get("status") == "failed":
                _worker_fail(r.get("reason") or "failed")
        if _WORKER_STATE["quotaOut"]:
            break
    return out


def translate(text: str) -> tuple[str, str]:
    text = clean(text)[:1000]
    if not text:
        return "", "empty"
    if text in PRE_TITLES:
        return PRE_TITLES[text], "translated_ai"
    if looks_korean(text) and not re.search(r"\b(the|and|of|to|for|with|after|before|reportedly|starts|launches|says)\b", text, re.I):
        return text, "already_ko"
    # 11-01: 구글 비공식 번역 주소가 Actions에서 막혀 거의 전부 보조 번역기로 넘어갔다 — 워커(Workers AI)를 먼저 쓴다.
    # 제목 끝 매체 이름(" - Automotive News")은 수집할 때 그 기사의 매체 이름과 같을 때만 뗀다(strip_source_suffix).
    # 여기서 아무 ' – 뒤 글'이나 떼면 본문 제목이 잘린다(11-01 운영: 'Three in a row – Nexen Tire …' → '3연패').
    ko = worker_translate(text)
    if ko:
        return ko, "translated_ai"

    # 12-17: 구글 비공식 번역 주소(translate.googleapis.com/translate_a, client=gtx)는 robots.txt가 'Disallow: /translate_a/'로 막고
    # 공식 API도 아니다(탐침 12-17 — 옛 파서·RFC 9309 같음). 부르지 않는다 — 워커(Workers AI) 다음은 공식 무료 API(MyMemory)만.

    # 12-18: 지난 실행에서 보조 번역한 같은 글이면 MyMemory를 다시 부르지 않는다
    if text in FALLBACK_PREV:
        return FALLBACK_PREV[text], "translated_fallback"

    # Second provider fallback (official MyMemory API) — only when the Worker translation failed.
    translated = mymemory(text)
    if translated:
        return translated, "translated_fallback"
    return text, "translation_failed"


# 12-18 기자 결정: MyMemory에 연락용 이메일(MYMEMORY_EMAIL, GitHub 비밀값)을 붙이면 하루 한도가 5,000자(IP 기준) → 50,000자(이메일 기준).
# 문서상 방법은 주소 뒤 질의(?de=)지만, 개인 이메일을 주소(URL)에 넣지 않는다(서버·중계 기록에 남는다) — 요청 본문(POST form)으로 보낸다.
# MyMemory가 본문을 읽지 않으면(번역 없음·오류) 이번 실행은 예전처럼 이메일 없는 익명 GET으로 돌아간다. 공개 로그에는 건수만(이메일 안 찍음)
MYMEMORY_URL = "https://api.mymemory.translated.net/get"
MYMEMORY_STATS = collections.Counter()
_MYMEMORY = {"post": None, "limited": False}   # post: None 아직 모름 · True 본문으로 됨 · False 이번 실행은 익명 GET
# 12-18: limited — MyMemory가 HTTP 429(요청 너무 많음)를 주면 이번 실행에서는 더 부르지 않는다. 12-18 19:10·18:10 실행에서 본문 POST가
# 429를 받자마자 익명 GET으로 같은 글을 다시 불러(429 뒤 우회 재시도) 두 번씩 거절받았다(이메일(본문) HTTP 429 6 · 익명 GET HTTPError 6)


def _mymemory_text(raw):
    data = json.loads(raw)
    translated = str((data.get("responseData") or {}).get("translatedText") or "").strip()
    if "MYMEMORY WARNING" in translated.upper() or data.get("quotaFinished") is True:
        MYMEMORY_STATS["한도 경고"] += 1
        return ""
    return translated if translated and looks_korean(translated) else ""


def mymemory(text):
    import os
    if _MYMEMORY["limited"]:
        MYMEMORY_STATS["429 뒤 안 부름"] += 1
        return ""
    q = text[:500]
    email = os.environ.get("MYMEMORY_EMAIL", "").strip()
    if email and _MYMEMORY["post"] is not False:
        body = urllib.parse.urlencode({"q": q, "langpair": "en|ko", "de": email}).encode()
        req = urllib.request.Request(MYMEMORY_URL, data=body, method="POST",
                                     headers={"User-Agent": "Mozilla/5.0 AutoIndustryGlobalRadar/1.1",
                                              "Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=8) as r:
                ko = _mymemory_text(r.read())
            if ko:
                MYMEMORY_STATS["이메일(본문) 성공"] += 1
                _MYMEMORY["post"] = True
                return ko
            MYMEMORY_STATS["이메일(본문) 번역 없음"] += 1
        except urllib.error.HTTPError as e:
            MYMEMORY_STATS[f"이메일(본문) HTTP {e.code}"] += 1
            if e.code == 429:
                _MYMEMORY["limited"] = True   # 호출 제한 — 익명으로 돌려 다시 부르지 않는다
                return ""
            if e.code in (400, 403, 405, 415):
                _MYMEMORY["post"] = False   # 본문 방식을 안 받음 — 이번 실행은 익명 GET
        except Exception as e:  # noqa: BLE001
            MYMEMORY_STATS[f"이메일(본문) {type(e).__name__}"] += 1
        if _MYMEMORY["post"] is None and MYMEMORY_STATS["이메일(본문) 번역 없음"] >= 3:
            _MYMEMORY["post"] = False       # 세 번 내리 번역이 없으면 본문을 안 읽는 것으로 보고 익명 GET
    try:
        ko = _mymemory_text(get(f"{MYMEMORY_URL}?q={urllib.parse.quote(q)}&langpair=en|ko", 8))
        MYMEMORY_STATS["익명 GET 성공" if ko else "익명 GET 번역 없음"] += 1
        return ko
    except Exception as e:  # noqa: BLE001
        MYMEMORY_STATS[f"익명 GET {type(e).__name__}"] += 1
        if getattr(e, "code", None) == 429:
            _MYMEMORY["limited"] = True
        return ""


# 매체 자체 RSS — 본문 앞부분(설명)이나 전문(content:encoded)이 있어 한국어 요약을 만들 수 있다(11-01 탐침 65: GitHub 서버에서 열림).
# 구글 뉴스 검색 결과와 같은 기사면 본문을 붙이고 주소를 매체 직접 주소로 바꾼다. 영어 본문은 요약에만 쓰고 저장하지 않는다(공개 저장소).
PUBLISHER_FEEDS = [
    ("Electrek", "https://electrek.co/feed/"), ("InsideEVs", "https://insideevs.com/rss/articles/all/"),
    ("CnEVPost", "https://cnevpost.com/feed/"), ("CarNewsChina", "https://carnewschina.com/feed/"),
    ("Automotive World", "https://www.automotiveworld.com/feed/"), ("Automotive News", "https://www.autonews.com/arc/outboundfeeds/rss/"),
    ("Just Auto", "https://www.just-auto.com/feed/"), ("electrive", "https://www.electrive.com/feed/"),
    ("Utility Dive", "https://www.utilitydive.com/feeds/news/"), ("pv magazine", "https://www.pv-magazine.com/feed/"),
    ("Energy-Storage.news", "https://www.energy-storage.news/feed/"),
    # 11-01 출입처 외신 넓히기(탐침 68: GitHub 서버에서 열리는 것만) — 철강·비철·전력기기·전선·원전·태양광·타이어
    ("GMK Center", "https://gmk.center/en/feed/"), ("MetalMiner", "https://agmetalminer.com/feed/"),
    ("Northern Miner", "https://www.northernminer.com/feed/"), ("Transformers Magazine", "https://transformers-magazine.com/feed/"),
    ("offshoreWIND.biz", "https://www.offshorewind.biz/feed/"), ("Offshore Energy", "https://www.offshore-energy.biz/feed/"),
    ("Canary Media", "https://www.canarymedia.com/rss"), ("World Nuclear News", "https://www.world-nuclear-news.org/rss"),
    ("PV Tech", "https://www.pv-tech.org/feed/"), ("Tire Business", "https://www.tirebusiness.com/arc/outboundfeeds/rss/"),
    ("Tyrepress", "https://www.tyrepress.com/feed/"), ("Automotive News Europe", "https://europe.autonews.com/arc/outboundfeeds/rss/"),
    # 12-18 출입처 미국 공장 지역 비영리 매체 — 경쟁지(the-today) 루이지애나 단독(11-04 '상생 협약 청구서'·11-18 '부두 채권 승인 제동'·
    # 12-18 '사탕수수 농가 반대로 철도')이 현지 보도·공공 회의에서 나왔다. 현대제철·포스코 루이지애나 제철소(동널슨빌)는 Louisiana Illuminator
    # (꼬리말 RSS /feed/localFeed/ — 12-18 확인)·The Lens가, 현대차 메타플랜트(조지아)는 The Current GA가 꾸준히 쓴다. 한국·출입처 이름이 나온 글만
    ("Louisiana Illuminator", "https://lailluminator.com/feed/localFeed/"), ("The Lens NOLA", "https://thelensnola.org/feed/"),
    ("The Current GA", "https://thecurrentga.org/feed/"),
]
# 거절하는 매체 RSS는 쉬었다가 다시 묻는다(1·2·4…24시간). 11-01 오후부터 Automotive News·Tire Business·Automotive News Europe
# (같은 회사 Crain의 /arc/outboundfeeds/rss/)가 HTTPError — 이 수집은 15~20분마다 돌아 하루 70번 넘게 같은 거절을 받았다.
# 요청 이름은 바꾸지 않는다(11-01 기자 결정). 쉬는 동안은 '수집 실패'(BackoffAfterRefusal)로 남겨 0건으로 세지 않는다.
FEED_HEALTH = Path("digests/global_news_feed_health_latest.json")
BACKOFF_MAX_HOURS = 24


def load_backoff(path=FEED_HEALTH):
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    b = doc.get("publisherFeedBackoff") if isinstance(doc, dict) else None
    return {k: v for k, v in (b or {}).items() if isinstance(v, dict)}


# 12-17: 매체 RSS도 robots.txt를 지킨다. 탐침(12-17 mode:robots): electrek·cnevpost·electrive·pv-magazine·tyrepress가 robots.txt로
# AI 수집기 이름(ClaudeBot·anthropic-ai·Claude-Web)을 막는데 이 수집은 15~20분마다 읽어 왔다. 매체마다 하루 한 번 robots.txt를 읽어
# (기억은 피드 상태 파일 publisherRobots) 이 수집기 이름·AI 수집기 이름·*에 3.12 robotparser와 RFC 9309가 모두 허용할 때만 읽는다.
# 막히면 읽지 않고(실패 아님 — 상태 줄에 '막힘'), robots.txt를 못 읽으면(5xx·406·429·연결 실패) 이번에는 읽지 않는다(미확인 — 6시간 뒤 다시)
ROBOTS_AGENTS = ("AutoIndustryGlobalRadar", *robots_rfc.OUR_AGENTS)
ROBOTS_TTL_HOURS, ROBOTS_UNKNOWN_TTL_HOURS = 24, 6


def _robots_fetch(url: str):
    """(HTTP 코드, 글) — robots.txt는 글 꼴로 받는다(12-17 ORSR: Accept에 text/plain이 없으면 406)."""
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 AutoIndustryGlobalRadar/1.1", "Accept": "text/plain, */*;q=0.8"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""


class PublisherRobots:
    """매체 피드 주소 → True(읽어도 됨)/False(robots.txt가 막음)/None(robots.txt를 못 읽음 — 이번엔 안 읽음). 판단은 memo에 TTL과 함께."""

    def __init__(self, memo, now, fetch=None):
        self.memo = {k: dict(v) for k, v in (memo or {}).items() if isinstance(v, dict)}
        self.now, self.fetch = now, fetch or _robots_fetch

    def __call__(self, name, url):
        m = self.memo.get(name)
        if m and m.get("url") == url:
            try:
                age = (self.now - datetime.fromisoformat(str(m.get("checkedAt")))).total_seconds() / 3600
            except (TypeError, ValueError):
                age = None
            ttl = ROBOTS_UNKNOWN_TTL_HOURS if m.get("allowed") is None else ROBOTS_TTL_HOURS
            if age is not None and 0 <= age < ttl:
                return m.get("allowed")
        u = urllib.parse.urlsplit(url)
        path = (u.path or "/") + (f"?{u.query}" if u.query else "")
        rule, code = None, None
        try:
            code, text = self.fetch(f"{u.scheme}://{u.netloc}/robots.txt")
            if code == 200:
                allowed = robots_rfc.allowed_both(text, ROBOTS_AGENTS, path)
                if not allowed:
                    hits = [(a, robots_rfc.decide(text, a, path)[1]) for a in (*ROBOTS_AGENTS, "*") if not robots_rfc.decide(text, a, path)[0]]
                    rule = " / ".join(f"{a} ← {r}" for a, r in hits[:4]) or "옛 robotparser 판단"
            else:
                allowed = True if 400 <= int(code) < 500 and int(code) not in (406, 429) else None
        except Exception as exc:  # noqa: BLE001
            allowed, rule = None, type(exc).__name__
        self.memo[name] = {"url": url, "checkedAt": self.now.isoformat(timespec="seconds"), "allowed": allowed,
                           **({"rule": rule[:200]} if rule else {}), **({"code": code} if code is not None else {})}
        return allowed

    def blocked(self):
        return sorted(k for k, v in self.memo.items() if v.get("allowed") is False)


def load_robots_memo(path=FEED_HEALTH):
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    m = doc.get("publisherRobots") if isinstance(doc, dict) else None
    return {k: v for k, v in (m or {}).items() if isinstance(v, dict)}


def fetch_publishers(feeds, backoff, now, parse=None, robots=None):
    """매체 RSS를 차례로 읽는다. robots.txt가 막은 매체는 읽지 않고(실패 아님), 못 읽으면 이번엔 건너뛴다(미확인).
    쉬는 중인 매체는 건너뛰고, 실패하면 쉬는 시간을 두 배로. (기사 줄, 새 쉬는 표)."""
    parse = parse or parse_publisher
    rows, out = [], {}
    stamp = now.isoformat(timespec="seconds")
    for name, url in feeds:
        b = backoff.get(name)
        if robots is not None:
            verdict = robots(name, url)
            if verdict is False:
                continue                                 # robots.txt가 막음 — 읽지 않는다(상태는 publisherRobots)
            if verdict is None:
                GLOBAL_FEED_CHECKS.append({"category": name[:40], "globalFeed": True, "status": "transport_or_xml_error", "recentRows": 0,
                                           "errorType": "RobotsUnknown", "durationMs": 0})
                # 쉬는 표는 그대로 두되(피드를 안 불렀다) robots.txt를 못 읽어 안 읽는 중임을 적는다 — 지난 '다음 재시도' 시각이 그대로 보이지 않게
                m = (getattr(robots, "memo", None) or {}).get(name) or {}
                out[name] = {**(b or {}), "robotsUnknown": m.get("code") or m.get("rule") or True, "robotsCheckedAt": m.get("checkedAt")}
                continue
        if b and str(b.get("until") or "") > stamp:
            GLOBAL_FEED_CHECKS.append({"category": name[:40], "globalFeed": True, "status": "transport_or_xml_error", "recentRows": 0,
                                       "errorType": "BackoffAfterRefusal", "durationMs": 0})
            out[name] = b
            continue
        before = len(GLOBAL_FEED_CHECKS)
        rows += parse(name, url)
        err = next((c.get("errorType") for c in GLOBAL_FEED_CHECKS[before:]
                    if c.get("category") == name[:40] and c.get("status") == "transport_or_xml_error"), None)
        if err:
            n = int((b or {}).get("failures") or 0) + 1
            out[name] = {"failures": n, "since": (b or {}).get("since") or stamp, "errorType": err,
                         "until": (now + timedelta(hours=min(BACKOFF_MAX_HOURS, 2 ** (n - 1)))).isoformat(timespec="seconds")}
    return rows, out


# 전력·태양광·에너지저장 전문지는 한국 회사 이름이 나올 때만(미국 전력망 일반 기사로 넘치지 않게)
STRICT_KOREA = {"Utility Dive", "pv magazine", "Energy-Storage.news", "GMK Center", "MetalMiner", "Northern Miner", "Transformers Magazine",
                "offshoreWIND.biz", "Offshore Energy", "Canary Media", "World Nuclear News", "PV Tech", "Tire Business", "Tyrepress",
                "Louisiana Illuminator", "The Lens NOLA", "The Current GA"}
LOCAL_BEAT = {"Louisiana Illuminator", "The Lens NOLA", "The Current GA"}   # 출입처 이름이 나온 글만, 업종 낱말은 묻지 않음
CONTENT = "{http://purl.org/rss/1.0/modules/content/}encoded"


# 판매·광고·팟캐스트 안내는 기사로 올리지 않는다(11-01 운영: 'available now on EV.com!'·'ANC Podcast'·
# 'pre-order deals'가 출입처 외신에 섞였다). '공급 계약(deal)'·'매각(sale)' 같은 기사 낱말은 건드리지 않게 좁게 잡는다.
NOT_NEWS = re.compile(r"\bpodcast\b|\bwebinar\b|\bsponsored\b|available now on\b|\bgreen deals\b|\b(?:pre-order|launch|best) deals?\b|"
                      r"\bpromo code\b|\bcoupons?\b", re.I)
MODEL_ONLY = re.compile(r"^(?:19|20)\d{2}\s+\S+(?:\s+\S+){0,3}$")   # '2027 Hyundai Ioniq 5' 같은 차종 소개·판매 페이지
# 차 판매 중개 사이트 — 외신 화면에는 남기되 기자 전용 레이더(출입처 외신)로는 보내지 않는다
MARKETPLACES = {"ev.com"}
NOT_NEWS_DROPPED = []


# 매체 주소의 광고성(스폰서·제휴) 구역 — 제목에는 'sponsored'가 없다(11-10 운영: Automotive News
# /sponsored/publishing-partners/ 'Hyundai's Boldest SUV, the All-New Tucson, is More American Than Ever'가 출입처 외신 C로 올라왔다).
# 구글 뉴스 중계 주소(news.google.com)는 경로를 알 수 없어 매체 RSS로 직접 주소가 붙은 기사에만 걸린다.
SPONSORED_PATH = re.compile(r"/(?:sponsored(?:-content)?|publishing-partners|partner-content|brandvoice|brand-?studio|branded-content|"
                            r"paid-?post|advertorials?|presented-by)(?:/|$)", re.I)


def not_news(title: str, url: str = "") -> bool:
    t = (title or "").strip()
    path = urllib.parse.urlsplit(url or "").path if url else ""
    return bool(NOT_NEWS.search(t) or MODEL_ONLY.match(t) or (path and SPONSORED_PATH.search(path)))


# 원화 환산(11-11 기자 요청 방향): 한국어 제목·요약의 달러 금액에 한국은행 ECOS 원/달러 매매기준율(731Y001·0000001, 일별)로
# 코드가 계산한 원화를 붙인다. AI는 환산하지 않는다(번역 지시: 원문 통화 그대로). 기사에 쓸 때는 작성일 환율로 다시 계산.
FX_URL = "https://ecos.bok.or.kr/api/StatisticSearch/{key}/json/kr/1/30/731Y001/D/{start}/{end}/{item}"
# 한국은행 731Y001 주요국 통화의 대원화환율(매매기준율) 항목 — 11-11 ecos_find로 확인. 엔은 100엔당 값이라 1엔으로 나눈다.
FX_ITEMS = {"달러": ("0000001", 1), "유로": ("0000003", 1), "엔": ("0000002", 100), "파운드": ("0000012", 1), "위안": ("0000053", 1)}
FX_LABEL = {"달러": "원/달러", "유로": "원/유로", "엔": "원/100엔", "파운드": "원/파운드", "위안": "원/위안"}


def _fx_one(key, item, now, fetch):
    url = FX_URL.format(key=urllib.parse.quote(key), start=(now - timedelta(days=14)).strftime("%Y%m%d"), end=now.strftime("%Y%m%d"), item=item)
    body = json.loads((fetch or get)(url, 15))
    rows = ((body or {}).get("StatisticSearch") or {}).get("row") or []
    pts = sorted((str(r.get("TIME")), float(str(r.get("DATA_VALUE")).replace(",", ""))) for r in rows
                 if re.fullmatch(r"\d{8}", str(r.get("TIME") or "")) and r.get("DATA_VALUE") not in (None, ""))
    if not pts:
        return None
    t, v = pts[-1]
    return {"rate": round(v, 2), "date": f"{t[:4]}-{t[4:6]}-{t[6:]}"}


def fx_rates(key: str, now, cached=None, fetch=None):
    """매매기준율(통화마다 최근 14일 중 최신 기준일) → {"rates": {"달러": {"rate", "date"}, …}, "fetched"(받은 날 KST)}.
    같은 날 받은 것은 다시 묻지 않는다(뉴스 수집 20분마다 — 하루 통화 수만큼만). 키가 없거나 통화별 조회가 실패하면 그 통화는
    직전 값(기준일 그대로)을 쓰고, 그것도 없으면 뺀다. 키가 든 주소·오류 글은 찍지 않는다. 예전 캐시(원/달러 하나, 'rate')도 읽는다."""
    today = now.strftime("%Y-%m-%d")
    old = {}
    if isinstance(cached, dict):
        if isinstance(cached.get("rates"), dict):
            old = {c: v for c, v in cached["rates"].items() if isinstance(v, dict) and v.get("rate")}
        elif cached.get("rate"):
            old = {"달러": {"rate": cached["rate"], "date": cached.get("date")}}
        if cached.get("fetched") == today and set(old) >= set(FX_ITEMS):
            return cached
    if not key:
        return {"rates": old, "fetched": cached.get("fetched")} if old else None
    rates = {}
    for cur, (item, _per) in FX_ITEMS.items():
        try:
            got = _fx_one(key, item, now, fetch)
        except Exception:  # noqa: BLE001 — 조회 실패는 그 통화 직전 값으로(주소에 키가 있어 오류 글은 찍지 않는다)
            got = None
        if got or old.get(cur):
            rates[cur] = got or old[cur]
    return {"rates": rates, "fetched": today} if rates else None


def krw_text(won: float) -> str:
    """원화 금액 → '약 4조3860억원'·'약 6604억원'·'약 150만원' (기사 표기: 쉼표 없이)."""
    if won >= 1e8:
        t = int(round(won / 1e8))          # 억 단위로 먼저 반올림(9999.99억 → 1조)
        if t >= 10000:
            jo, eok = divmod(t, 10000)
            return f"약 {jo}조{eok}억원" if eok else f"약 {jo}조원"
        return f"약 {t}억원"
    if won >= 1e4:
        return f"약 {int(round(won / 1e4))}만원"
    return f"약 {int(round(won))}원"


def foreign_amounts(korean: str) -> list[tuple[str, float, str]]:
    """한국어 글의 외화 금액(표기, 값, 통화) — '30억달러'·'4억5천만 달러'·'20억유로'·'1조엔'·'5억파운드'·'100억위안'.
    '엔진'·'파운드리'·'유로존'은 통화가 아니다. 같은 표기는 한 번."""
    try:
        from scripts.number_check import KO_SPAN, ko_value
    except ImportError:  # pragma: no cover
        from number_check import KO_SPAN, ko_value
    rx = re.compile("(" + KO_SPAN.pattern + r")\s*(달러|유로(?!존)|파운드(?!리)|위안|엔(?![진트터지드씨비]))")
    out = []
    for m in rx.finditer(korean or ""):
        raw = m.group(0).strip()
        try:
            value = ko_value(m.group(1).strip())
        except ValueError:
            continue
        if value > 0 and raw not in [r for r, _, _ in out]:
            out.append((raw, value, m.group(2)))
    return out


def dollar_amounts(korean: str) -> list[tuple[str, float]]:
    return [(raw, v) for raw, v, cur in foreign_amounts(korean) if cur == "달러"]


def fx_note(fx) -> str:
    rates = (fx or {}).get("rates") or {}
    if not rates:
        return "환율 없음(ECOS_API_KEY 미설정 또는 조회 실패) — 원화 환산 생략"
    return " · ".join(f"{FX_LABEL[c]} {v['rate']}({v.get('date')})" for c, v in rates.items())


def krw_notes(item: dict, fx) -> list[dict]:
    rates = (fx or {}).get("rates") or ({"달러": {"rate": fx["rate"]}} if (fx or {}).get("rate") else {})
    if not rates:
        return []
    text = f"{item.get('koTitle') or ''}\n{item.get('koSummary') or ''}"
    out = []
    for raw, v, cur in foreign_amounts(text):
        r = rates.get(cur)
        if r and r.get("rate"):
            out.append({"amount": raw, "cur": cur, "krw": krw_text(v * float(r["rate"]) / FX_ITEMS[cur][1])})
    return out[:3]


SOURCE_SEP = re.compile(r"\s+[-–—|]\s+")


def _alnum(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (text or "").lower())


def strip_source_suffix(title: str, source: str) -> str:
    """구글 뉴스 제목 끝 ' - 매체'를, 뒤 글이 그 기사의 매체 이름(<source>)과 같을 때만 뗀다.
    11-01 운영: 아무 ' – 뒤 글'이나 떼던 규칙이 'Three in a row – Nexen Tire receives …'를 '3연패'로 자르고
    같은 기사의 매체 RSS 제목과도 못 맞춰 두 번 올렸다."""
    t = title or ""
    want = _alnum(source)
    if not want:
        return t
    for m in reversed(list(SOURCE_SEP.finditer(t))):
        if _alnum(t[m.end():]) == want:
            return t[:m.start()].strip() or t
    return t


def title_key(title: str) -> str:
    """글자·숫자만 — 구글 뉴스 제목(수집 때 매체 이름을 뗌)과 매체 RSS 제목을 맞춰 본다."""
    return _alnum(title)


def score_text(text: str):
    """(점수, 출입처 신호 수) 또는 None(업종 낱말 없음·한국 신호 없이 업종 낱말 1개)."""
    industry_score = hits(INDUSTRY_RE, text)
    korea_score = hits(KOREA_RE, text)
    if industry_score == 0 or (korea_score == 0 and industry_score < 2):
        return None
    impact = hits(IMPACT_RE, text)
    return min(99, 45 + korea_score * 9 + min(industry_score, 5) * 4 + min(impact, 5) * 4), korea_score


def parse_publisher(source: str, url: str) -> list[dict]:
    started = time.monotonic()
    try:
        # 거절하는 매체(11-01: Automotive News RSS)는 수집 실패로 남는다 — 요청 이름을 바꿔 다시 묻지 않는다
        root = ET.fromstring(get(url, 20))
    except Exception as exc:
        # 12-23: InsideEVs가 4회 연속 'HTTPError'로만 남아 거절(403)인지 서버 오류(5xx)인지 몰랐다 — 상태 번호를 붙인다(HTTPError_403)
        GLOBAL_FEED_CHECKS.append({"category": source[:40], "globalFeed": True, "status": "transport_or_xml_error", "recentRows": 0,
                                   "errorType": _error_type(exc), "durationMs": min(600000, int((time.monotonic() - started) * 1000))})
        return []
    cutoff = datetime.now(KST) - timedelta(hours=96)
    rows = []
    for item in root.iter("item"):
        title = clean(item.findtext("title") or "")
        link = (item.findtext("link") or "").strip()
        if not title or not link.startswith("https://") or looks_korean(title):
            continue
        if not_news(title, link):
            NOT_NEWS_DROPPED.append(source)
            continue
        try:
            dt = parsedate_to_datetime((item.findtext("pubDate") or "").strip()).astimezone(KST)
        except Exception:
            continue   # 날짜 없는 항목을 오늘 기사로 만들지 않는다
        if dt < cutoff:
            continue
        body = clean(item.findtext(CONTENT) or "") or clean(item.findtext("description") or "")
        scored = score_text((title + " " + body[:800]).lower())
        if source in LOCAL_BEAT:
            # 12-18: 공장 지역 매체는 업종 낱말이 없어도(폐수 벌금·주민 소송·철도 반대) 출입처 이름이 나오면 싣는다 — 없으면 뺀다
            if not beat_companies(title + " " + body[:1500]):
                continue
            scored = scored or (55, 1)
        elif not scored or (source in STRICT_KOREA and scored[1] == 0):   # 전문지는 한국·출입처 이름이 나올 때만
            continue
        rows.append({"title": title, "url": link, "published": dt.isoformat(), "sourceName": source, "category": "글로벌", "global": True,
                     "globalSource": source, "summary": "", "globalScore": scored[0], "koTitle": "", "koSummary": "",
                     "translationStatus": "not_attempted_until_deduplication", "articleText": body[:2000], "summarySource": f"{source} RSS",
                     "globalWhy": "한국 자동차·부품·배터리·전력·에너지 산업과 연결되거나 글로벌 공급망·통상·생산 변화가 큰 해외 신호입니다.",
                     "globalBeat": scored[1] > 0 and source in STRICT_KOREA, "globalPitch": scored[0] >= 70,
                     "beatCompanies": beat_companies(title + " " + body[:1500])})
    GLOBAL_FEED_CHECKS.append({"category": source[:40], "globalFeed": True, "status": "checked_recent_rows" if rows else "checked_no_recent_rows",
                               "recentRows": min(100, len(rows)), "errorType": None, "durationMs": min(600000, int((time.monotonic() - started) * 1000))})
    return rows


def attach_publisher_text(google_rows: list[dict], publisher_rows: list[dict]) -> list[dict]:
    """같은 기사(제목이 같으면)는 매체 RSS 본문·직접 주소를 구글 뉴스 항목에 붙이고, 남은 매체 RSS 기사는 그대로 후보에 더한다."""
    by_key = {}
    for p in publisher_rows:
        by_key.setdefault(title_key(p["title"]), p)
    used = set()
    out = []
    for g in google_rows:
        k = title_key(g.get("title", ""))
        p = by_key.get(k)
        if p and k:
            g = {**g, "url": p["url"], "articleText": p["articleText"], "summarySource": p["summarySource"],
                 "beatCompanies": list(dict.fromkeys((g.get("beatCompanies") or []) + (p.get("beatCompanies") or [])))}
            used.add(k)
        out.append(g)
    out += [p for k, p in by_key.items() if k not in used]
    return out


def worker_summarize(title: str, text: str) -> str:
    """워커(Workers AI)로 매체 RSS 본문 발췌를 한국어 2~3문장 요약. 실패하면 빈 문자열."""
    if not text.strip():
        return ""
    res = _worker_post({"kind": "summary", "texts": [f"{title}\n\n{text}"]}, 60)
    if res is None:
        return ""
    ko = str(res.get("ko") or "").strip()
    if res.get("status") == "summarized_ai" and looks_korean(ko):
        return ko
    _worker_fail("요약 " + str(res.get("reason") or res.get("status") or "응답 없음"))
    return ""


# 12-18: 구글 뉴스를 끈 뒤 외신 검색은 빙 하나(실행마다 26번) — 빙이 HTTP 429·503을 BING_STOP_AFTER번 잇따라 돌려주면 이번 실행에서는
# 더 부르지 않는다(호출 제한에 걸린 곳을 계속 두드리지 않는다). 남은 검색은 '실패'로 남는다(0건 아님). 성공 한 번이면 셈을 처음부터.
# 검색 셋이 함께 돌아(collect_feeds workers=3) 셈은 잠금으로 지킨다.
BING_STOP_AFTER = 3
_BING_LOCK = threading.Lock()
_BING = {"blocked": 0, "stopped": False, "skipped": 0}


def reset_bing():
    with _BING_LOCK:
        _BING.update(blocked=0, stopped=False, skipped=0)


def bing_note():
    """공개 로그 한 줄(건수만) — 이번 실행에서 빙을 멈췄으면."""
    with _BING_LOCK:
        if not _BING["stopped"]:
            return None
        return f"빙 뉴스가 {BING_STOP_AFTER}번 잇따라 HTTP 429·503 — 이번 실행에서 외신 검색 {_BING['skipped']}개를 더 부르지 않음(실패로 남김)"


def _error_type(exc):
    """'HTTPError_429'처럼 상태 번호를 붙인 이름(식별자 꼴 — 피드 점검표가 받는 꼴). 주소·검색어는 남기지 않는다."""
    code = getattr(exc, "code", None)
    return f"{type(exc).__name__}_{code}" if isinstance(code, int) else type(exc).__name__


def parse(source: str, query: str) -> list[dict]:
    started=time.monotonic()
    with _BING_LOCK:
        stopped=_BING["stopped"]
        if stopped:
            _BING["skipped"]+=1
    if stopped:
        GLOBAL_FEED_CHECKS.append({"category":source[:40],"globalFeed":True,"status":"transport_or_xml_error",
                                   "recentRows":0,"errorType":"BingRateLimitSkip","durationMs":0})
        return []
    # 12-18 기자 결정(robots.txt가 막는 원천 정리 ③): 구글 뉴스 RSS 대신 빙 뉴스 RSS(en-US, 최신순) — 구글 꼴로 바꿔 아래 해석 그대로
    url = news_search_url(query, global_feed=True, recent=not source.startswith("출입처·회사"))
    try:
        root = ET.fromstring(bing_as_google_rss(get(url)))
        if root.tag!="rss" or root.find("channel") is None:
            raise ValueError("rss_channel_missing")
    except Exception as exc:
        if getattr(exc, "code", None) in (429, 503):
            with _BING_LOCK:
                _BING["blocked"]+=1
                _BING["stopped"]=_BING["stopped"] or _BING["blocked"]>=BING_STOP_AFTER
        GLOBAL_FEED_CHECKS.append({
            "category":source[:40],"globalFeed":True,
            "status":"malformed_rss" if isinstance(exc,(ET.ParseError,ValueError))
                    else "transport_or_xml_error",
            "recentRows":0,"errorType":_error_type(exc),
            "durationMs":min(600000,int((time.monotonic()-started)*1000))})
        return []
    with _BING_LOCK:
        _BING["blocked"]=0
    # 출입처(철강·전력기기 등) 외신은 드물다(11-01 탐침 64: 96시간에 1건) — 출입처 검색은 7일까지 본다
    cutoff = datetime.now(KST) - timedelta(hours=168 if source.startswith("출입처") else 96)
    rows = []
    # 검색이 0건인지, 걸렀는지 구분하려고 버린 이유별로 센다(11-01: 석유화학·정유 검색이 계속 0줄 — 건수만 공개 진단에 남긴다)
    items = root.findall("./channel/item")
    dropped = {"notNews": 0, "domestic": 0, "outlet": 0, "old": 0, "unscored": 0}
    for item in items:
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        pub = (item.findtext("pubDate") or "").strip()
        desc = clean(item.findtext("description") or "")
        src = item.find("source")
        actual_source = (src.text or "").strip() if src is not None else source
        title = strip_source_suffix(title, actual_source)
        if not_news(title, link):
            NOT_NEWS_DROPPED.append(actual_source or source)
            dropped["notNews"] += 1
            continue
        if not title or not link:
            continue
        if DOMESTIC_EN.search(actual_source or "") or looks_korean(title) or looks_korean(actual_source or ""):
            dropped["domestic"] += 1
            continue   # 외신만: 국내 매체 영문판·한글 기사는 뺀다
        if source.startswith("출입처") and not FOREIGN_OK.search(actual_source or "") and not (
                source.startswith("출입처·미국 공장") and US_LOCAL_OK.search(actual_source or "")):
            dropped["outlet"] += 1
            continue   # 매체 제한 없는 출입처 검색은 믿을 만한 외신만
        try:
            dt = parsedate_to_datetime(pub).astimezone(KST)
        except Exception:
            dt = datetime.now(KST)
        if dt < cutoff:
            dropped["old"] += 1
            continue
        scored = score_text((title + " " + desc).lower())
        if source.startswith("출입처·미국 공장") and US_COMMUNITY.search(title):
            dropped["notNews"] += 1
            continue
        if source.startswith("출입처·미국 공장") and not beat_companies(title + " " + desc):
            dropped["unscored"] += 1
            continue   # 현지 매체 기사는 출입처 이름이 제목·요약에 있어야 받는다(지역 소식 모음·행사 기사 거르기)
        if not scored and source.startswith("출입처") and beat_companies(title + " " + desc):
            # 출입처 이름 검색: 업종 낱말 목록에 없는 사업(11-01 석유화학·정유 6곳이 그랬다)이어도 출입처 이름이 있으면 둔다
            scored = (55, 1)
        if not scored:
            dropped["unscored"] += 1
            continue
        score = scored[0]

        # Translation happens after cross-feed headline deduplication and priority ranking.
        # Calling external translation here multiplies latency for duplicate RSS hits.
        rows.append({
            "title": title,
            "url": link,
            "published": dt.isoformat(),
            "sourceName": actual_source or source,
            "category": "글로벌",
            "global": True,
            "globalSource": source,
            "summary": "" if title_only(desc, title) else drop_cut_number(desc[:1000]),
            "globalScore": score,
            "koTitle": "",
            "koSummary": "",
            "translationStatus": "not_attempted_until_deduplication",
            "globalWhy": ("출입처 관련 해외 보도" if source.startswith("출입처") else
                          "한국 자동차·부품·배터리 산업과 연결되거나 글로벌 공급망·통상·생산 변화가 큰 해외 신호입니다."),
            "globalBeat": source.startswith("출입처"),
            "beatCompanies": beat_companies(title + " " + desc),
            "globalPitch": score >= 70,
        })
    GLOBAL_FEED_CHECKS.append({
        "category":source[:40],"globalFeed":True,
        "status":"checked_recent_rows" if rows else "checked_no_recent_rows",
        "recentRows":min(100,len(rows)),"errorType":None,
        "feedItems":min(1000,len(items)),"dropped":{k:min(1000,v) for k,v in dropped.items()},
        "durationMs":min(600000,int((time.monotonic()-started)*1000))})
    return rows


def push_beat(rows: list[dict], stamp: str, fx=None) -> None:
    """직접 출입처 이름이 나온 외신만 기자 전용 저장소(global-beat)로 — 오늘의 레이더 '출입처 외신'과 자동 보도 대조가 읽는다.
    공개 자료(외신 제목·한국어 요약)라도 레이더 판단과 함께 보이므로 저장소로 보낸다. 공개 로그는 건수만."""
    import os
    token = os.environ.get("MCP_ACCESS_TOKEN", "").strip()
    if not token:
        return
    from scripts import private_store
    import types
    import urllib.error

    # 뉴스 수집 작업에는 requests가 없다(11-01 첫 운영: ModuleNotFoundError로 전송 실패) — 표준 라이브러리로 보낸다.
    def _send(url, data=None, headers=None, timeout=30, params=None, method="POST"):
        req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return types.SimpleNamespace(status_code=r.status, text=r.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            return types.SimpleNamespace(status_code=e.code, text="")
    post = lambda url, data=None, headers=None, timeout=30: _send(url, data, headers, timeout)
    get = lambda url, headers=None, timeout=30, params=None: _send(url, None, headers, timeout, method="GET")
    items = [{"id": "gl:" + __import__("hashlib").sha1(x["url"].encode()).hexdigest()[:12], "url": x["url"], "title": x.get("title", ""),
              "koTitle": x.get("koTitle", ""), "koSummary": (x.get("koSummary") or "")[:500], "source": x.get("sourceName") or x.get("globalSource"),
              "published": x.get("published"), "firstSeen": x.get("firstSeen"), "beatCompanies": x.get("beatCompanies") or [],
              "checkTerms": x.get("checkTerms") or [], "numbersNotInSource": (x.get("numbersNotInSource") or [])[:6],
              "affiliateLead": (x.get("affiliateLead") or [])[:3], "titleCompanies": x.get("titleCompanies") or [],
              **({"krw": x["krw"]} if x.get("krw") else {})} for x in rows
             if x.get("beatCompanies") and (x.get("sourceName") or "").strip().lower() not in MARKETPLACES]
    refused = sorted({c["category"] for c in GLOBAL_FEED_CHECKS if c.get("status") == "transport_or_xml_error"})
    doc = {"schema": "global_beat/v1", "generatedAt": stamp, "items": items, "checks": [{"source": "외신 수집", "status": "ok"}],
           "feedErrors": refused,
           **({"fx": {"rates": {c: {"rate": v["rate"], "date": v.get("date"), "label": FX_LABEL[c], "per": FX_ITEMS[c][1]}
                              for c, v in fx["rates"].items()},
                    "source": "한국은행 ECOS 731Y001 주요국 통화의 대원화환율(매매기준율)"}} if fx and fx.get("rates") else {}),
           "rules": ["해외 매체 기사(구글 뉴스·매체 RSS) 중 직접 출입처 이름이 나온 것만. 제목·요약은 AI 번역·요약이라 원문 확인.",
                     "사건 낱말(공장·투자·수주·원자로 등)이 한국어 제목에 있으면 B(자동 보도 대조), 없으면 참고(C)."]}
    try:
        status = private_store.put("global-beat", doc, token, post=post, get=get)
        print(f"global beat push: {len(items)} items, HTTP {status}")
    except Exception as exc:  # noqa: BLE001
        print(f"::warning title=global-beat-push::기자 전용 저장소 전송 실패({type(exc).__name__}) — 레이더의 출입처 외신은 이전 결과")


def feed_error_summary(checks, extra=0):   # extra: 이번 실행의 출입처 회사 차례 검색 수(12-18)
    """로그 한 줄: 뉴스 검색(12-18부터 빙 — 구글 뉴스 끔) 오류와 매체 RSS 오류·거절 대기를 나눠 센다.
    12-06: 'RSS query errors 5/17'은 검색 17개 중 5개 실패처럼 읽혔지만 실제로는 GitHub 접속을 거절하는 매체 RSS 5곳이 쉬는 중이었다."""
    pubs = {name[:40] for name, _ in PUBLISHER_FEEDS}
    err = [c for c in checks if c.get("status") == "transport_or_xml_error"]
    backoff = sum(1 for c in err if c.get("errorType") == "BackoffAfterRefusal")
    pub_err = sum(1 for c in err if c.get("category") in pubs and c.get("errorType") != "BackoffAfterRefusal")
    query_err = len(err) - backoff - pub_err
    return (f"빙 뉴스 검색 오류 {query_err}/{len(QUERIES) + extra} · 매체 RSS 오류 {pub_err}/{len(PUBLISHER_FEEDS)} · "
            f"거절로 쉬는 매체 RSS {backoff}")


# 12-06: 외신은 실행마다 점수 상위 60건만 남겨(global.json) 처음 본 시각을 그 60건에서만 이어 받았다 — 한 번 밖으로 밀렸다 돌아오면
# 처음 본 시각이 새로 찍혀 pv magazine 「OCI Holdings signs long-term polysilicon supply deal」(12-02 게재)이 12-06에 처음 본 것으로,
# 'S-Oil inaugurates €6.5-billion petrochemical complex'(12-01)가 12-05로 '게재 n일 뒤 — 외신 검색에 늦게 잡힘'이 붙고 레이더 새 항목이 됐다.
# 주소·제목 글자 열쇠 → 처음 본 시각을 14일 남긴다(주소·제목은 이미 공개 global.json에 있는 값).
FIRST_SEEN = Path("digests/global_first_seen.json")
FIRST_SEEN_DAYS = 14


def first_seen_keys(x):
    """주소·제목 글자의 짧은 해시(기억표가 커지지 않게)."""
    import hashlib
    raw=[("u:",x.get("url") or ""),("t:",title_key(x.get("title","")))]
    return [p+hashlib.sha1(v.encode()).hexdigest()[:16] for p,v in raw if v]


def remember_first_seen(rows,previous,memory,stamp,now,*,keep_days=FIRST_SEEN_DAYS):
    """rows에 firstSeen을 붙이고(지난 60건 → 기억표 → 이번) 새 기억표를 돌려준다."""
    memory=memory if isinstance(memory,dict) else {}
    seen_at={x.get("url"):x.get("firstSeen") for x in previous or [] if isinstance(x,dict) and x.get("firstSeen")}
    for x in rows:
        keys=first_seen_keys(x)
        old=[t for t in [seen_at.get(x.get("url"))]+[memory.get(k) for k in keys] if isinstance(t,str) and t]
        x["firstSeen"]=min(old) if old else stamp
        for k in keys:
            memory[k]=min(x["firstSeen"],memory.get(k) or x["firstSeen"])
    cutoff=(now-timedelta(days=keep_days)).isoformat(timespec="seconds")
    return {k:t for k,t in memory.items() if isinstance(t,str) and t>=cutoff}


def unexpected_feed_error(category,is_global,error_type):
    GLOBAL_FEED_CHECKS.append({
        "category":category[:40],"globalFeed":True,
        "status":"transport_or_xml_error","recentRows":0,"errorType":error_type})


def main() -> None:
    try:
        current = json.loads(DATA.read_text(encoding="utf-8"))
    except Exception:
        current = []

    domestic = [x for x in current if not x.get("global")]
    try:
        previous_global=json.loads(Path("global.json").read_text(encoding="utf-8"))
        if not isinstance(previous_global,list):previous_global=[]
    except (OSError,ValueError):previous_global=[]

    # Twelve independent source-bound queries: max 3 simultaneous RSS fetches.
    rotation=beat_rotation(datetime.now(KST))
    reset_bing()
    _,raw_globals=collect_feeds([],QUERIES+rotation,
        lambda cat,q,global_feed=False,source_hint="":parse(source_hint,q),
        on_error=unexpected_feed_error,workers=3)
    if bing_note():
        print(f"::warning title=global-bing::{bing_note()}")
    robots=PublisherRobots(load_robots_memo(),datetime.now(KST))
    publisher_rows,backoff=fetch_publishers(PUBLISHER_FEEDS,load_backoff(),datetime.now(KST),robots=robots)   # 매체 RSS를 차례로(한 곳당 한 번)
    raw_globals=attach_publisher_text(raw_globals,publisher_rows)
    candidates=shortlist_with_beats(raw_globals,limit=60,beat_limit=20)
    FALLBACK_PREV.clear()
    FALLBACK_PREV.update(remember_fallbacks(previous_global))
    PRE_TITLES.clear()
    PRE_TITLES.update(pretranslate_titles(candidates, previous_global))
    unique=translate_selected(candidates,translate,
        previous=previous_global,workers=2)
    unique=summarize_selected(unique,worker_summarize,previous=previous_global,workers=2)
    # 12-18: 번역이 모두 실패한 기사도 영어 원제로 싣는다(global_news_pipeline.translate_selected) — 버리면 번역기가 막힌 날 외신이 사라진다
    diagnostic=build_feed_health(GLOBAL_FEED_CHECKS,expected=len(QUERIES)+len(rotation)+len(PUBLISHER_FEEDS)-len(robots.blocked()),
        news_items=len(unique),now=datetime.now(KST),threshold=1)
    diagnostic["publisherFeedBackoff"]=backoff
    diagnostic["publisherRobots"]=robots.memo
    diagnostic["translation"]=translation_summary(unique)
    import os as _os
    try:
        _prev_fx=(json.loads(FEED_HEALTH.read_text(encoding="utf-8")) or {}).get("fx")
    except (OSError, ValueError):
        _prev_fx=None
    fx=fx_rates(_os.environ.get("ECOS_API_KEY","").strip(),datetime.now(KST),_prev_fx)
    if fx:
        diagnostic["fx"]=fx
    persist_feed_health(diagnostic,FEED_HEALTH)
    # Do not overwrite previously verified worldwide stories with a blackout.
    if not unique:
        raise SystemExit("No translated global stories: previous news dataset preserved")

    # 처음 본 시각(주소·제목 기준 — 60건 밖으로 밀렸다 돌아와도 처음 본 때를 지킨다)과 자동 보도 대조 낱말
    stamp=datetime.now(KST).isoformat(timespec="seconds")
    try:
        memory=json.loads(FIRST_SEEN.read_text(encoding="utf-8"))
    except (OSError,ValueError):
        memory={}
    memory=remember_first_seen(unique,previous_global,memory,stamp,datetime.now(KST))
    FIRST_SEEN.write_text(json.dumps(memory,ensure_ascii=False,indent=0,sort_keys=True),encoding="utf-8")
    for x in unique:
        x["checkTerms"]=check_terms(x.get("koTitle",""),x.get("beatCompanies") or [],x.get("title","")) if x.get("beatCompanies") else []
        x["affiliateLead"]=affiliate_lead(x.get("beatCompanies") or [], x.get("articleText") or x.get("summary") or "", x.get("koSummary") or "",
                                         x.get("title") or "", x.get("koTitle") or "")
        # 영어 제목에 나온 출입처(11-10 운영: Automotive News '혼다 오하이오 30억달러 공장' — 본문에 Hyundai가 나와 '현대차' B로 떴다)
        x["titleCompanies"]=beat_companies(x.get("title",""))
        x["krw"]=krw_notes(x,fx)
    print(f"global fx: {fx_note(fx)}"
          f" · 환산 붙인 기사 {sum(1 for x in unique if x.get('krw'))}")
    push_beat(unique,stamp,fx=fx)

    merged = domestic + unique
    merged.sort(key=lambda x: x.get("published", ""), reverse=True)

    DATA.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
    Path("data.js").write_text("window.ITEMS = " + json.dumps(merged, ensure_ascii=False, indent=2) + ";\n", encoding="utf-8")
    Path("global.json").write_text(json.dumps(unique, ensure_ascii=False, indent=2), encoding="utf-8")
    reused=sum(bool(x.get("translationCacheUsed")) for x in unique)
    statuses={}
    for x in unique:
        statuses[x.get("translationStatus")]=statuses.get(x.get("translationStatus"),0)+1
    print(f"global translation status counts: {statuses}")
    if WORKER_FAILS:
        print(f"global worker translation failures: {sum(WORKER_FAILS.values())} — "
              + " / ".join(f"{k} ×{v}" for k, v in WORKER_FAILS.most_common(3)))
    if PRE_TITLES:
        print(f"global batch titles: 제목·설명 {len(PRE_TITLES)}개를 묶음 번역으로(지시문 한 번에 8개까지)")
    if MYMEMORY_STATS:
        print("global mymemory: " + " · ".join(f"{k} {v}" for k, v in MYMEMORY_STATS.most_common())
              + (" · 이메일 설정됨" if __import__("os").environ.get("MYMEMORY_EMAIL", "").strip() else " · 이메일 없음(익명, 하루 5,000자)"))
    if _WORKER_STATE["quotaOut"]:
        print(f"global worker quota: Workers AI 무료 일일 한도 소진(4006) — 이번 실행에서 워커 번역·요약 {_WORKER_STATE['skipped']}번 더 부르지 않음"
              f" · 지난 보조 번역 다시 씀 {sum(1 for x in unique if x.get('translationStatus') == 'translated_fallback' and clean(x.get('title') or '')[:1000] in FALLBACK_PREV)}")
    print(f"global not-news dropped: {len(NOT_NEWS_DROPPED)} (판매·광고·팟캐스트 안내·광고성 주소)")
    print(f"global numbers not in source: {sum(1 for x in unique if x.get('numbersNotInSource'))} items")
    print(f"global summaries: {sum(1 for x in unique if x.get('summaryTranslationStatus')=='summarized_ai')} AI 요약 / "
          f"publisher RSS rows {len(publisher_rows)}")
    print(f"global radar: {len(unique)} source-filtered translated records; "
          f"{reused} exact-title/URL/summary translations reused; "
          f"{feed_error_summary(GLOBAL_FEED_CHECKS, extra=len(rotation))}; "
          f"total feed {len(merged)}")


if __name__ == "__main__":
    main()
