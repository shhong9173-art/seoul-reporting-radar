"""12-13: DART 뷰어 목차 이름(label)을 못 읽어 주요사항 문서를 먼저 읽는 순서가 안 먹던 것(정규식 역슬래시 두 번)."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import dart_numeric_extractor as dart

RCP = "20261201000123"
TOC = [("1. 정정신고(보고)", 1), ("2. 첨부 정정", 2), ("3. 대표이사 확인", 3), ("4. 회사 개요", 4), ("단일판매ㆍ공급계약체결", 5)]
MAIN = "\n".join(
    f"var node{i} = {{}}; node{i} = {{ text: \"{label}\", id: '{i}' }};\n"
    f"<a href=\"#\" onclick=\"viewDoc('{RCP}', '{900 + i}', null, '{off}0', '500', 'dart3.xsd', '{i}');\">{label}</a>"
    for i, (label, off) in enumerate(TOC, 1))
BODY = "<html><body><p>" + "계약금액 1,234억원 공급계약 본문 " * 6 + "</p></body></html>"


class ViewerTocLabel(unittest.TestCase):
    def test_priority_document_is_read_even_when_fifth(self):
        fetched = []

        def fake(url, timeout=10):
            fetched.append(url)
            return (MAIN if "main.do" in url else BODY).encode("utf-8")

        diag = {}
        with patch.object(dart, "fetch_bytes", side_effect=fake), patch.object(dart.time, "sleep", lambda *_: None):
            dart.fetch_dart_viewer_text(RCP, diag)
        self.assertEqual(diag["documentLabels"][:2], ["1. 정정신고(보고)", "2. 첨부 정정"])
        dcms = [parse_qs(urlparse(u).query).get("dcmNo", [""])[0] for u in fetched if "viewer.do" in u]
        self.assertEqual(dcms[0], "905", fetched)   # 공급계약 목차가 먼저


if __name__ == "__main__":
    unittest.main()
