"""regulations.gov /v4/comments HTTP 500 — 어떤 질의 꼴이 500인지 한 번 확인(11-30 탐침).

us-comments 감시가 11-27 14:03 뒤 '질의 정상 0/30 · 실패 이유 HTTP 500 ×30'으로 멈췄다(/documents는 정상). 감시가 쓰는 꼴
(searchTerm 따옴표 + postedDate ge + sort)과 줄인 꼴 몇 가지를 공용 시험 열쇠(DEMO_KEY)로 한 번씩만 부른다.
공개 로그에는 꼴 이름·HTTP 상태·totalElements(있으면)만 남긴다. 저장 안 함.
"""
from __future__ import annotations

import datetime as dt
import sys

API = "https://api.regulations.gov/v4"
UA = {"User-Agent": "seoul-reporting-radar (newsroom research; api probe)"}


def variants(today):
    since = (today - dt.timedelta(days=30)).isoformat()
    return (
        ("감시와 같은 꼴(따옴표+날짜+정렬)", "/comments", {"filter[searchTerm]": '"Hyundai"', "filter[postedDate][ge]": since, "page[size]": 5, "sort": "-postedDate"}),
        ("따옴표 없이", "/comments", {"filter[searchTerm]": "Hyundai", "filter[postedDate][ge]": since, "page[size]": 5, "sort": "-postedDate"}),
        ("정렬 없이", "/comments", {"filter[searchTerm]": '"Hyundai"', "filter[postedDate][ge]": since, "page[size]": 5}),
        ("날짜만", "/comments", {"filter[postedDate][ge]": since, "page[size]": 5}),
        ("낱말만", "/comments", {"filter[searchTerm]": "Hyundai", "page[size]": 5}),
        ("견줌: 문서 목록", "/documents", {"filter[searchTerm]": "Hyundai", "page[size]": 5}),
        # 11-30 16:30: /comments는 그대로 500. 게시된 의견서는 문서 목록에도 '공개 제출물'로 잡히는지(대체 경로 후보)
        ("문서 목록: 공개 제출물(Public Submission)", "/documents", {"filter[searchTerm]": "Hyundai", "filter[documentType]": "Public Submission", "page[size]": 5}),
        ("문서 목록: 공개 제출물+날짜+정렬", "/documents", {"filter[searchTerm]": '"Hyundai"', "filter[documentType]": "Public Submission",
                                                  "filter[postedDate][ge]": since, "page[size]": 5, "sort": "-postedDate"}),
    )


def probe(get=None, out=print, today=None, key="DEMO_KEY"):
    if get is None:
        import requests
        get = requests.get
    rows = []
    for name, path, params in variants(today or dt.date.today()):
        try:
            r = get(API + path, params={**params, "api_key": key}, headers=UA, timeout=30)
            total = None
            if r.status_code == 200:
                try:
                    total = (r.json().get("meta") or {}).get("totalElements")
                except ValueError:
                    total = "JSON 아님"
            row = (name, f"HTTP {r.status_code}", total)
        except Exception as e:  # noqa: BLE001
            row = (name, type(e).__name__, None)
        rows.append(row)
        out(f"::notice title=regs-probe::{row[0]}: {row[1]}{'' if row[2] is None else f' · totalElements {row[2]}'}")
    return rows


if __name__ == "__main__":
    probe()
    sys.exit(0)
