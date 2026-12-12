"""12-13: investigation_radar.py·pitch_builder.py의 정규식이 원시 문자열 안 역슬래시 두 번(r'\\d')이라
기사 숫자를 하나도 못 뽑고 제목 머리·꼬리도 못 뗐다. 두 스크립트를 임시 폴더에서 실제로 돌려 본다."""
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(script, files):
    with tempfile.TemporaryDirectory() as d:
        for name, body in files.items():
            Path(d, name).write_text(json.dumps(body, ensure_ascii=False), encoding='utf-8')
        subprocess.run([sys.executable, str(ROOT / script)], cwd=d, check=True, capture_output=True, text=True)
        out = {'investigation_radar.py': 'dig_today.json', 'pitch_builder.py': 'pitch.json'}[script]
        return json.loads(Path(d, out).read_text(encoding='utf-8'))


def news(title, source, hours, **kw):
    when = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
    return {'title': title, 'sourceName': source, 'published': when, 'category': '철강', 'companies': ['현대제철'], **kw}


class InvestigationRadarNumbers(unittest.TestCase):
    def setUp(self):
        self.items = [
            news('현대제철, 당진 전기로 1,500억원 투자…증설 속도', '연합뉴스', 5),
            news('현대제철 수주 늘어 공장 가동률 상승', '한국경제', 10),
            news('현대제철 원가 부담에 가격 인상 검토', '매일경제', 20),
        ]
        self.numeric = {'items': [{'corpName': '현대제철', 'reportName': '분기보고서', 'numbers': ['1,500억원']}]}

    def test_dart_amount_already_in_news_is_not_unreported(self):
        out = run('investigation_radar.py', {'data.json': self.items, 'dart_numeric.json': self.numeric})
        self.assertFalse([x for x in out['items'] if x['kind'] == '공시 미보도 숫자'], out['items'])

    def test_dart_amount_missing_from_news_stays_a_lead(self):
        numeric = {'items': [{'corpName': '현대제철', 'reportName': '분기보고서', 'numbers': ['2,300억원']}]}
        out = run('investigation_radar.py', {'data.json': self.items, 'dart_numeric.json': numeric})
        lead = [x for x in out['items'] if x['kind'] == '공시 미보도 숫자']
        self.assertEqual(len(lead), 1, out['items'])
        self.assertIn('2,300억원', lead[0]['lines'][0])


class PitchBuilderRegex(unittest.TestCase):
    def test_numbers_and_title_trim(self):
        src = (ROOT / 'pitch_builder.py').read_text(encoding='utf-8')
        ns = {}
        # 스크립트는 불러오는 순간 data.json을 읽고 pitch.json을 쓰므로 정규식 줄·함수만 떼어 실행한다
        exec(compile('import re\nNUM_RE=' + src.split('NUM_RE=', 1)[1].split('\n', 1)[0], 'num', 'exec'), ns)
        self.assertEqual(ns['NUM_RE'].findall('반덤핑 마진 46.37%, 투자 1,500억원'), ['46.37%', '1,500억원'])
        body = src.split('def clean_title(x):', 1)[1].split('\ndef ', 1)[0]
        exec(compile('import re\ndef clean_title(x):' + body, 'ct', 'exec'), ns)
        self.assertEqual(ns['clean_title']({'title': '[단독] 현대제철, 당진 전기로 투자 - 연합뉴스'}), '현대제철, 당진 전기로 투자')
        self.assertEqual(ns['clean_title']({'title': '【속보】 세아제강 반덤핑 마진 | 한국경제'}), '세아제강 반덤핑 마진')


if __name__ == '__main__':
    unittest.main()
