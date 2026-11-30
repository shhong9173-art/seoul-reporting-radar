"""중국 산권거래소·한전 빅데이터 포털 — GitHub 실행에서 닿는지 첫 확인(11-30 탐침).

11-30 데일리안 [단독] 「LG화학 中 톈진 PVC 설비 멈춰…국유 파트너 지분 전량 매물로」의 근거는 중국 공공자원거래 플랫폼·
톈진산권거래센터의 지분 매각 공고(11-26)였다. 출입처 중국 합작사 지분 매물 공고를 감시로 붙일 수 있을지, 먼저
GitHub 실행(해외 IP)에서 첫 화면·robots.txt가 열리는지만 본다. 한전 빅데이터 포털(bigdata.kepco.co.kr)은 11-21 뒤
접속 시간 초과라 같은 방식으로 다시 본다.

- 사이트마다 robots.txt 한 번, (robots.txt가 전부 막지 않으면) 첫 화면 한 번(GET)만. 다시 부르지 않는다. 로그인·양식 제출·숨은 API 찾기 없음.
- 공개 로그에는 HTTP 상태·걸린 시간·응답 크기·robots.txt가 모든 로봇(User-agent: *)에 '/'를 막는지만 남긴다. 저장 안 함.
"""
from __future__ import annotations

import sys
import time

SITES = (
    ("북경산권거래소(cbex)", "https://www.cbex.com.cn"),
    ("상해연합산권거래소(suaee)", "https://www.suaee.com"),
    ("천진산권거래센터(tpre)", "https://www.tpre.cn"),
    ("중경연합산권거래소(cquae)", "https://www.cquae.com"),
    ("광동연합산권거래센터(gduaee)", "https://www.gduaee.com"),
    ("강소성산권거래소(jscq)", "https://www.jscq.com.cn"),
    ("전국 공공자원거래 플랫폼(ggzy)", "http://deal.ggzy.gov.cn"),
    ("한전 빅데이터 포털(kepco)", "https://bigdata.kepco.co.kr"),
)
# 11-30(기자 '새 원천은 언제든지 환영'): 각국 무역구제 기관 — 무역협회 DB(2차 정리, 며칠 늦음)보다 원문 공고를 먼저 보려고 닿는지부터
TRADE_SITES = (
    ("중국 상무부 무역구제조사국(trb.mofcom)", "http://trb.mofcom.gov.cn"),
    ("중국 상무부(mofcom)", "http://www.mofcom.gov.cn"),
    ("브라질 관보(in.gov.br)", "https://www.in.gov.br"),
    ("브라질 정부(gov.br)", "https://www.gov.br"),
    ("멕시코 관보(dof.gob.mx)", "https://www.dof.gob.mx"),
    ("남아공 ITAC(itac.org.za)", "http://www.itac.org.za"),
    ("말레이시아 MITI(miti.gov.my)", "https://www.miti.gov.my"),
    ("걸프 GCC 사무국(gcc-sg.org)", "https://www.gcc-sg.org"),
    ("대만 무역조사위(moeaitc)", "https://www.moeaitc.gov.tw"),
    ("필리핀 관세위원회(tariffcommission)", "https://tariffcommission.gov.ph"),
)
UA = {"User-Agent": "seoul-reporting-radar (newsroom research; reachability probe)"}
TIMEOUT = 20


def blocks_all(robots):
    """robots.txt가 'User-agent: *' 묶음에서 'Disallow: /'(전부 막음)인지. 형식이 이상하면 None."""
    if not isinstance(robots, str):
        return None
    group, star, out = [], False, False
    for raw in robots.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        k, v = (x.strip() for x in line.split(":", 1))
        k = k.lower()
        if k == "user-agent":
            if group and group[-1] != "ua":
                star = False
            star = star or v == "*"
            group.append("ua")
        elif k == "disallow":
            group.append("rule")
            if star and v == "/":
                out = True
        elif k == "allow":
            group.append("rule")
    return out


def probe(get=None, out=print, clock=time.monotonic, sites=SITES):
    if get is None:
        import requests
        get = requests.get
    rows = []
    for label, base in sites:
        row = {"site": label}
        for part, path in (("robots", "/robots.txt"), ("home", "/")):
            if part == "home" and row.get("robotsBlocksAll"):
                row["home"], row["homeSec"] = "robots.txt가 막아 안 엶", 0
                continue
            t0 = clock()
            try:
                r = get(base + path, headers=UA, timeout=TIMEOUT, allow_redirects=True)
                row[part] = f"HTTP {r.status_code}"
                row[part + "Bytes"] = len(r.content or b"")
                if part == "robots" and r.status_code == 200:
                    b = blocks_all(r.text)
                    row["robotsBlocksAll"] = b
            except Exception as e:  # noqa: BLE001 — 닿지 않음을 그대로 적는다
                row[part] = type(e).__name__
            row[part + "Sec"] = round(clock() - t0, 1)
        rows.append(row)
        out(f"::notice title=cn-probe::{label}: robots {row['robots']}({row['robotsSec']}초"
            f"{', 전부 막음' if row.get('robotsBlocksAll') else ', 전부 막지는 않음' if row.get('robotsBlocksAll') is False else ''})"
            f" · 첫 화면 {row['home']}({row['homeSec']}초, {row.get('homeBytes', 0)}바이트)")
    return rows


if __name__ == "__main__":
    probe(sites=TRADE_SITES if "--trade" in sys.argv else SITES)
    sys.exit(0)
