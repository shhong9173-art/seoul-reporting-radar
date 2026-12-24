"""DART exchange disclosure facts: real table layouts (2026-10 filings), period labels, related-filing pointer,
same-counterparty comparison, routine guarantees, failures kept as 미확인."""
import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import dart_filing_facts as f  # noqa: E402


def table(rows):
    def cell(c):
        if isinstance(c, tuple):
            text, rowspan = c
            return f'<TD ROWSPAN="{rowspan}">{text}</TD>'
        return f"<TD>{c}</TD>"
    return "<TABLE>" + "".join("<TR>" + "".join(cell(c) for c in r) + "</TR>" for r in rows) + "</TABLE>"


# Rows as read from HD현대일렉트릭 20261026800468 (타인에대한채무보증결정), 2026-10-27.
HDE = table([["1. 채무자", "유럽법인(HD Hyundai Electric Europe GmbH)"], ["- 회사와의 관계", "자회사"],
             ["2. 채권자", "ING Bank, a branch of ING-DiBa AG, Germany"], ["3. 채무(차입)금액(원)", "44,514,300,000"],
             [("4. 채무보증내역", 6), "채무보증금액(원)", "53,417,160,000"], ["자기자본(원)", "2,032,934,924,019"],
             ["자기자본대비(%)", "2.63"], ["대규모법인여부", "해당"], [("채무보증기간", 2), "시작일", "2026-11-01"], ["종료일", "2027-11-01"],
             ["5. 채무보증 총 잔액(원)", "542,037,341,654"], ["6. 이사회결의일(결정일)", "2026-10-26"], ["※ 관련공시", "-"],
             ["※ 관련 공시법규", "자본시장법"]])
HDE_PREV = table([["1. 채무자", "유럽법인(HD Hyundai Electric Europe GmbH)"], ["- 회사와의 관계", "자회사"],
                  [("4. 채무보증내역", 3), "채무보증금액(원)", "48,000,000,000"], ["자기자본대비(%)", "2.90"]])
OTHER_PREV = table([["1. 채무자", "미국법인(Hyundai Power Transformers USA)"], ["- 회사와의 관계", "자회사"],
                    [("4. 채무보증내역", 3), "채무보증금액(원)", "120,000,000,000"], ["자기자본대비(%)", "6.10"]])
# 고려아연 20261023801005 (소송등의판결ㆍ결정)
KZ = table([["1. 사건의 명칭", "주주대표소송(손해배상)", "사건번호", "2025가합10683"],
            ["2. 원고ㆍ신청인", "원고: 주식회사 한국기업투자홀딩스 원고공동소송참가인: 주식회사 엠제이파트너스 피고: 최**"],
            ["3. 판결ㆍ결정내용", "[주문] 1. 원고 공동소송참가인의 공동소송참가신청을 각하한다. " + "가" * 200],
            ["5. 관할법원", "서울중앙지방법원"], ["6. 판결ㆍ결정일자", "2026-10-22"],
            ["※ 관련공시", "2026-06-10 소송 등의 제기ㆍ신청(경영권 분쟁 소송)"]])
# 엘에스일렉트릭 20261019800108 (단일판매ㆍ공급계약체결)
LSE = table([["1. 판매ㆍ공급계약 구분", "기타 판매ㆍ공급계약"], ["- 체결계약명", "2027년 북미 데이터센터 전력설비 공급 PJT"],
             [("2. 계약내역", 3), "계약금액(원)", "168,871,711,050"], ["최근매출액(원)", "4,965,798,552,980"], ["매출액대비(%)", "3.40"],
             ["3. 계약상대", "LS ELECTRIC AMERICA Inc."], ["- 회사와의 관계", "자회사"], ["4. 판매ㆍ공급지역", "미국"],
             [("5. 계약기간", 2), "시작일", "2026-10-16"], ["종료일", "2027-12-31"], ["※ 관련공시", "2026-04-13 단일판매ㆍ공급계약체결"]])

# OCI홀딩스 20261029800315 ([기재정정]수시공시의무관련사항(공정공시)), 2026-10-31: 정정 표 다음에 본문 표
OCI_FAIR = (table([["정정일자", "2026-10-29"], ["1. 정정관련 공시서류", "수시공시의무관련사항(공정공시)"],
                   ["정정항목", "정정전", "정정후"], ["1. 정보내용 - 관련 수시공시내용", "-", "- 당사는 정정일자 기준으로 본 주주환원 정책의 이행을 완료하였으며"]])
            + table([[("1. 정보내용", 2), "공시제목", "2024년 ~ 2026년 자기주식 취득 및 소각 계획"],
                     ["관련 수시공시내용", "- 당사는 중장기 주주환원 정책을 수립중에 있으며"], ["예정 공시 일시", "2024-03-29"]]))
# 현대자동차 20261029800231 ([기재정정]장래사업ㆍ경영계획(공정공시)), 2026-10-31
HMC_PLAN = (table([["정정일자", "2026-10-29"], ["2.주요내용 및 추진 일정 - 세부내용", "·2026년 판매목표 : 416만대", "·2026년 판매목표 : 400만대"]])
            + table([["1. 장래계획 사항", "2026년 현대자동차 가이던스"], [("2. 주요내용 및 추진일정", 2), "목적", "2026년 경영계획 공개를 통한 투자자 이해 제고"],
                     ["세부내용", "◎ 판매, 수익성, 투자 등 2026년 주요 경영 계획 및 정책 방향성 ·2026년 판매목표 : 400만대"]]))

# 현대자동차 20261029800231 정정 표 전체(2026-10-31 source_document 원문 그대로, 칸 안 줄바꿈은 <br>)
HMC_FIX = table([["정정일자", "2026-10-29"], ["1. 정정관련 공시서류", "장래사업ㆍ경영 계획(공정공시)"], ["2. 정정관련 공시서류제출일", "2026-01-29"],
                 ["3. 정정사유", "경영환경 등의 변화를 반영하여 연초 공개한 2026년 가이던스 업데이트"], ["4. 정정사항", ""], ["정정항목", "정정전", "정정후"],
                 ["2.주요내용 및 추진<br>일정<br>- 세부내용",
                  "·2026년 판매목표 : 416만대<br>·2026년 연결 기준 영업이익률 목표<br>: 6.3 ~ 7.3% 수준<br>·2026년 투자계획 : 17.8조원",
                  "·2026년 판매목표 : 400만대<br>·2026년 연결 기준 영업이익률 목표<br>: 5.5 ~ 6.5% 수준<br>·2026년 투자계획 : 16조원"],
                 ["2. 주요내용 및 추진일정<br>- 예상투자금액", "17.8조원", "16조원"], ["4. 이사회결의일<br>(결정일)", "2026-01-29", "2026-10-29"],
                 ["5.정보제공내역<br>- 정보제공(예정)일시", "2026-01-29", "2026-10-29"],
                 ["5.정보제공내역<br>- 행사명(장소)", "현대자동차 2025년 4분기 경영실적 발표<br>(Conference Call)", "현대자동차 2026년 3분기 경영실적 발표<br>(Conference Call)"],
                 ["※ 관련공시", "2026-01-05 영업실적 등에 대한 전망(공정공시)", "2026-01-05 영업실적 등에 대한 전망(공정공시)<br>2026-01-29 장래사업ㆍ경영계획(공정공시)"]])
# 효성중공업 20261027800518 ([기재정정]단일판매ㆍ공급계약체결, 2026-10-31 source_document로 읽은 구조): 정정 표 + 본문 표
HYO_FIX = table([["정정일자", "2026-10-26"], ["1. 정정관련 공시서류", "[정정]단일판매ㆍ공급계약 체결"], ["2. 정정관련 공시서류제출일", "2026-02-10"],
                 ["3. 정정사유", "계약 사양 일부 변경에 따른 계약금액 조정"], ["4. 정정사항", ""], ["정정항목", "정정전", "정정후"],
                 ["2. 계약내역 - 계약금액(원)", "113,586,046,173", "113,044,698,813"], ["2. 계약내역 - 매출액대비(%)", "3.24", "3.22"],
                 ["9. 기타 투자판단과 관련한 중요사항", "(...) NOK 973,149,813을 계약 체결일(2023-11-08) 매매기준율(1NOK = 116.72원)을 적용하여 환산한 금액임. (...)",
                  "(...) NOK 968,511,813을 계약 체결일(2023-11-08) 매매기준율(1NOK = 116.72원)을 적용하여 환산한 금액임. (...)"]])
HYO_BODY = table([["- 체결계약명", "420kV 변압기 등 공급계약"], [("2. 계약내역", 3), "계약금액(원)", "113,044,698,813"], ["최근매출액(원)", "3,510,143,917,637"],
                  ["매출액대비(%)", "3.22"], ["3. 계약상대", "노르웨이 송전청(Statnett SF)"], ["4. 판매ㆍ공급지역", "노르웨이"], ["7. 계약(수주)일자", "2023-11-08"]])

# LS전선 20261030000651 ([기재정정]주요사항보고서(교환사채권발행결정), dart4.xsd XML, 2026-10-31 source_document로 읽은 구조):
# '항 목 | 정정사유 | 정 정 전 | 정 정 후' 4칸 표, 값 칸은 <TE>, 교환청구기간은 칸 안 표, 긴 칸은 '주1) 정정 전' 각주
LSC_FIX = ('<TABLE><TR><TD>1. 정정대상 공시서류 :</TD><TE>주요사항보고서(교환사채권발행결정)</TE></TR></TABLE>'
           '<TABLE><TR><TD>항 목</TD><TD>정정사유</TD><TD>정 정 전</TD><TD>정 정 후</TD></TR>'
           '<TR><TD>5. 사채만기일</TD><TD>납입일 변경에 따른 정정</TD><TE>2031년 11월 09일</TE><TE>2031년 11월 06일</TE></TR>'
           '<TR><TD>7. 원금상환방법</TD><TD>납입일 변경에 따른 정정</TD><TE>주1) 정정 전</TE><TE>주2) 정정 후</TE></TR>'
           '<TR><TD>9. 교환에 관한 사항 - 교환청구기간</TD><TD>납입일 변경에 따른 정정</TD>'
           '<TD><TABLE><TR><TD>시작일</TD><TD>2026년 11월 10일</TD></TR></TABLE></TD><TD><TABLE><TR><TD>시작일</TD><TD>2026년 11월 09일</TD></TR></TABLE></TD></TR>'
           '<TR><TD>11. 납입일</TD><TD>납입일 변경에 따른 정정</TD><TE>2026년 11월 09일</TE><TE>2026년 11월 06일</TE></TR>'
           '<TR><TD>18. 공정거래위원회 신고대상 여부</TD><TD>인수인 최종 확정에 따른 정정</TD><TE>미해당</TE><TE>해당</TE></TR></TABLE>'
           '<P>주1) 정정 전 만기일까지 …</P>')


class R:
    def __init__(self, body, code=200):
        self.body, self.status_code = body, code

    def json(self):
        return self.body


class Facts(unittest.TestCase):
    def test_guarantee_fields_and_period(self):
        x = f.facts("타인에대한채무보증결정", [HDE])
        got = dict(x["facts"])
        self.assertEqual(x["type"], "채무보증")
        self.assertEqual(got["채무자"], "유럽법인(HD Hyundai Electric Europe GmbH)")
        self.assertEqual(got["채무보증금액(원)"], "53,417,160,000원(약 534억원)")
        self.assertEqual(got["자기자본대비(%)"], "2.63")
        self.assertEqual((got["채무보증기간 시작일"], got["채무보증기간 종료일"]), ("2026-11-01", "2027-11-01"))
        self.assertEqual(got["채무보증총잔액(원)"], "542,037,341,654원(약 5,420억원)")
        self.assertIsNone(x["related"])  # '-' is not a related filing, and the statute line is not one either (real run 2026-10-27)

    def test_loan_fields_and_period_12_24(self):
        # 행은 OCI홀딩스 20261223800391 「금전대여 결정」(2026-12-23) 원문 그대로
        doc = table([["1. 대여 상대", "OCI TerraSus Sdn. Bhd.", "영문", "OCI TerraSus Sdn. Bhd."], ["- 회사와의 관계", "계열회사"],
                     [("2. 금전대여 내역", 8), "거래일자", "2026-12-23"], ["대여금액(원)", "347,776,000,000"], ["자기자본(원)", "4,731,526,377,306"],
                     ["자기자본대비(%)", "7.35"], ["대규모법인여부", "해당"], ["이율(%)", "6.09"], [("대여기간", 2), "시작일", "2026-12-28"],
                     ["종료일", "2028-12-28"], ["3. 금전대여 목적", "시설 투자 등을 위한 자금 대여"], ["4. 금전대여 총잔액(원)", "347,776,000,000"],
                     ["5. 이사회결의일(결정일)", "2026-12-23"], ["※ 관련공시", "-"]])
        x = f.facts("금전대여결정", [doc])
        got = dict(x["facts"])
        self.assertEqual(x["type"], "금전대여")
        self.assertEqual((got["대여상대"], got["회사와의관계"]), ("OCI TerraSus Sdn. Bhd.", "계열회사"))
        self.assertEqual(got["대여금액(원)"], "347,776,000,000원(약 3,478억원)")
        self.assertEqual((got["자기자본대비(%)"], got["이율(%)"]), ("7.35", "6.09"))
        self.assertEqual((got["대여기간 시작일"], got["대여기간 종료일"]), ("2026-12-28", "2028-12-28"))
        self.assertEqual(got["금전대여목적"], "시설 투자 등을 위한 자금 대여")
        self.assertEqual(f.amount(x["raw"], "금전대여"), 347776000000)
        self.assertEqual(f.party(x["raw"], "금전대여"), "ocitERRASUSsdnbhd".lower())

    def test_lawsuit_four_cell_row_related_and_truncation(self):
        x = f.facts("소송등의판결ㆍ결정", [KZ])
        got = dict(x["facts"])
        self.assertEqual((got["사건의명칭"], got["사건번호"]), ("주주대표소송(손해배상)", "2025가합10683"))
        self.assertTrue(got["판결ㆍ결정내용"].endswith("…") and len(got["판결ㆍ결정내용"]) == 158)
        self.assertEqual(x["related"], "2026-06-10 소송 등의 제기ㆍ신청(경영권 분쟁 소송)")

    def test_supply_contract(self):
        got = dict(f.facts("단일판매ㆍ공급계약체결", [LSE])["facts"])
        self.assertEqual(got["계약금액(원)"], "168,871,711,050원(약 1,689억원)")
        self.assertEqual(got["매출액대비(%)"], "3.40")
        self.assertEqual(got["계약상대"], "LS ELECTRIC AMERICA Inc.")
        self.assertEqual(got["계약기간 종료일"], "2027-12-31")

    def test_fair_disclosure_subject_is_read_from_the_body(self):
        x = f.facts("[기재정정]수시공시의무관련사항(공정공시)", [OCI_FAIR])
        got = dict(x["facts"])
        self.assertEqual(x["type"], "공정공시")
        self.assertEqual(got["공시제목"], "2024년 ~ 2026년 자기주식 취득 및 소각 계획")
        self.assertTrue(got["관련수시공시내용"].startswith("- 당사는 중장기"))  # the body table, not the correction table
        got = dict(f.facts("[기재정정]장래사업ㆍ경영계획(공정공시)", [HMC_PLAN])["facts"])
        self.assertEqual(got["장래계획사항"], "2026년 현대자동차 가이던스")
        self.assertIn("400만대", got["세부내용"])
        self.assertEqual(f.filing_type("기타경영사항(자율공시)"), "공정공시")
        self.assertEqual(f.filing_type("투자판단관련주요경영사항"), "공정공시")
        self.assertEqual(f.filing_type("[기재정정]영업실적등에대한전망(공정공시)"), None)  # 실적 전망은 형식 공시(scoop_screen ADMIN)

    def test_trading_plan_holder_from_dart_xml_cells(self):
        # 영풍 20261028000440 표지(dart4.xsd XML): 값 칸이 <TE>·<TU>
        cover = ('<TABLE><TBODY><TR><TD>거래시작일(결제일) :</TD><TE ACODE="X">2026년 11월 27일</TE></TR>'
                 '<TR><TD>보고자 :</TD><TU AUNIT="Y">장세환</TU></TR></TBODY></TABLE><TEXT>본문</TEXT>')
        got = dict(f.facts("임원ㆍ주요주주특정증권등거래계획보고서", [cover])["facts"])
        self.assertEqual((got["보고자"], got["거래시작일(결제일)"]), ("장세환", "2026년 11월 27일"))

    def test_correction_table_and_line(self):
        x = f.facts("[기재정정]단일판매ㆍ공급계약체결", [HYO_FIX + HYO_BODY])
        fix = x["correction"]
        self.assertEqual(fix["reason"], "계약 사양 일부 변경에 따른 계약금액 조정")
        self.assertEqual(fix["changes"][0], ["계약내역 - 계약금액(원)", "113,586,046,173", "113,044,698,813"])
        line = f.correction_line(fix)
        self.assertTrue(line.startswith("정정(계약 사양 일부 변경에 따른 계약금액 조정): 계약내역 - 계약금액(원) "
                                        "113,586,046,173원(약 1,136억원) → 113,044,698,813원(약 1,130억원)(-0.5%)"))
        # 긴 설명 칸에서 숫자만 바뀐 곳은 꺼낸다(외화 계약금액)
        self.assertTrue(line.endswith(" · 기타 투자판단과 관련한 중요사항: NOK 973,149,813 → 968,511,813"))
        self.assertNotIn("correction", f.facts("단일판매ㆍ공급계약체결", [LSE]))  # 정정 공시가 아니면 없음
        self.assertEqual(dict(x["facts"])["체결계약명"], "420kV 변압기 등 공급계약")  # 본문 표는 그대로

    def test_stacked_cells_split_12_01(self):
        # SGC E&C 20261130901061(12-01 탐침: 항목 칸 <br> 4줄, 전·후 칸 각 3줄) — 줄마다 한 항목, 같은 금액 쌍은 한 번만
        sgc = table([["3. 정정사유", "계약금액 변경"], ["정정항목", "정정전", "정정후"],
                     ["2. 계약내역<br/>확정 계약금액<br/>계약금액 총액(원)<br/>매출액 대비(%)", "101,433,466,057<br/>101,433,466,057<br/>8.4%",
                      "128,764,176,527<br/>128,764,176,527<br/>10.6%"],
                     ["9. 기타 투자판단에 참고할 사항", "세부 내역<br/>- 본사 계약분 : 101,433,466,057원<br/>- 말레이시아 법인 계약분 : 108,152,530,696원",
                      "세부 내역<br/>- 본사 계약분 : 128,764,176,527원<br/>- 말레이시아 법인 계약분 : 189,474,534,587원"]])
        fix = f.correction([sgc])
        self.assertEqual(fix["changes"][:3], [["계약내역 - 확정 계약금액", "101,433,466,057", "128,764,176,527"],
                                              ["계약내역 - 계약금액 총액(원)", "101,433,466,057", "128,764,176,527"],
                                              ["계약내역 - 매출액 대비(%)", "8.4%", "10.6%"]])
        self.assertEqual(fix["material"], ["계약금액 총액 +27%"])
        self.assertEqual(f.correction_short(fix), "정정: 계약금액 총액 1,014억→1,288억(+26.9%) · 매출액 대비 8.4%→10.6% · "
                                                  "말레이시아 법인 계약분 108,152,530,696원→189,474,534,587원")
        # 줄바꿈한 한 항목·한 문구(현대차 '5.정보제공내역<br>- 행사명(장소)')는 나누지 않는다 — 값 줄이 숫자·날짜가 아니다
        wrapped = table([["정정항목", "정정전", "정정후"], ["5.정보제공내역<br>- 행사명(장소)", "현대자동차 2025년 4분기 발표<br>(Conference Call)",
                                                          "현대자동차 2026년 3분기 발표<br>(Conference Call)"]])
        self.assertEqual(len(f.correction([wrapped])["changes"]), 1)

    def test_group_label_row_not_a_change_12_24(self):
        # 12-24 운영: LS일렉트릭 20261223800475 정정 표 — 묶음 이름 줄 '2. 계약내역 | - | -' 아래에 계약금액(원)·매출액대비(%) 줄.
        # 한 줄 요약이 '정정: 계약내역 -→- · 계약금액 1,382억→1,156억(-16.4%) · …'로 나왔다
        lse = table([["3. 정정사유", "계약금액 변경"], ["정정항목", "정정전", "정정후"], ["2. 계약내역", "-", "-"],
                     ["계약금액(원)", "138,190,662,343", "115,592,674,853"], ["매출액대비(%)", "3.04", "2.54"]])
        fix = f.correction([lse])
        self.assertEqual([c[0] for c in fix["changes"]], ["계약금액(원)", "매출액대비(%)"])
        self.assertEqual(f.correction_short(fix), "정정: 계약금액 1,382억→1,156억(-16.4%) · 매출액대비 3.04→2.54")
        # 예전에 저장한 정정(묶음 이름 줄이 든 채)도 한 줄에서 뺀다 — 빈칸·'-'·쉼표만 다른 줄도 같은 값
        old = {"reason": "계약금액 변경", "changes": [["계약내역", "-", "-"], ["비고", "", "-"], ["계약금액(원)", "138,190,662,343", "115,592,674,853"]]}
        self.assertEqual(f.correction_short(old), "정정: 계약금액 1,382억→1,156억(-16.4%)")
        self.assertNotIn("계약내역", f.correction_line(old))
        self.assertTrue(f.unchanged("1,000", "1000") and not f.unchanged("-", "2026-12-31"))

    def test_issuer_note_under_table_12_24(self):
        # 12-24 운영: LS일렉트릭 20261223800475 — 정정 표 아래 한 칸 글이 감액 이유(관세 부담 주체 변경, 축소·취소 아님)를 적었는데
        # 한 줄은 '계약금액 -16.4%'뿐이라 감액 기사처럼 읽혔다
        lse = table([["3. 정정사유", "계약금액 변경"], ["정정항목", "정정전", "정정후"], ["2. 계약내역", "-", "-"],
                     ["계약금액(원)", "138,190,662,343", "115,592,674,853"], ["매출액대비(%)", "3.04", "2.54"]])
        say = table([["금번 계약금액 변경은 미국의 외국 수입신고인(IOR, Importer of Record) 요건 강화에 대응하여 수입신고인 및 관세납부 주체를 "
                      "당사에서 LS ELECTRIC AMERICA Inc.로 변경한 데 따른 것입니다. 계약금액은 수입신고인이 부담하는 관세 등 제반 비용이 "
                      "계약금액에서 제외됨에 따라 감소하였으며, 공급물량 축소 또는 계약 취소에 따른 감액은 아닙니다."]])
        body = table([["1. 판매ㆍ공급계약 구분", "기타 판매ㆍ공급계약"], ["- 체결계약명", "신재생에너지 발전사업 PJT"],
                      ["향후 진행과정에서 계약기간 및 계약금액 등은 변경될 수 있음."]])
        fix = f.correction([lse + say + body])
        self.assertTrue(fix["note"].startswith("금번 계약금액 변경은 미국의 외국 수입신고인"))
        self.assertTrue(fix["note"].endswith("계약 취소에 따른 감액은 아닙니다."))   # '축소·취소 아님'이 끝 문장이라 다 싣는다
        line = f.correction_line(fix)
        self.assertIn("계약금액(원) 138,190,662,343원(약 1,382억원) → 115,592,674,853원(약 1,156억원)(-16.4%)", line)
        self.assertIn("회사가 적은 정정 설명 「금번 계약금액 변경은", line)
        self.assertNotIn("사유에 해지·취소", fix.get("material") or [])   # 설명 속 '취소'는 해지·취소 판정에 안 쓴다
        # 설명 없는 정정(효성중공업)은 그대로, 정정 표 앞의 한 칸 글은 설명이 아니다
        self.assertNotIn("note", f.facts("[기재정정]단일판매ㆍ공급계약체결", [HYO_FIX + HYO_BODY])["correction"])
        self.assertNotIn("note", f.correction([say + lse]))
        self.assertEqual(f.sentences("가" * 300, 50), "가" * 49 + "…")
        # 12-24 운영: LS 20261221800127 — 정정 표 아래 첫 한 칸이 '-'(설명 없음)이면 더 아래 본문의 '기타 투자판단' 글은 설명이 아니다
        end = table([["3. 정정사유", "계약기간 종료일 변경"], ["정정항목", "정정전", "정정후"], ["5. 계약기간 종료일", "2027-02-28", "2027-09-30"]])
        dash = table([["-"]])
        other = table([["1. 판매ㆍ공급계약 구분", "공사수주"], ["9. 기타 투자판단과 관련한 중요사항"],
                       ["- 최근 매출액은 2022년 말 연결재무제표 기준임. - 상기 2항의 계약금액(원)은 GBP 74,232,000(VAT 20% 포함)을 환산한 금액임."]])
        self.assertNotIn("note", f.correction([end + dash + other]))
        self.assertNotIn("note", f.correction([end + other]))

    def test_material_corrections(self):
        self.assertNotIn("material", f.facts("[기재정정]단일판매ㆍ공급계약체결", [HYO_FIX + HYO_BODY])["correction"])  # -0.5%
        # 두산에너빌리티 20261026800529(10-31 운영): 계약기간 종료일 2029-07-01 → 2030-01-28
        dsn = table([["3. 정정사유", "계약기간 종료일 변경"], ["정정항목", "정정전", "정정후"], ["5. 계약기간 - 종료일", "2029-07-01", "2030-01-28"]])
        self.assertEqual(f.correction([dsn])["material"], ["종료일 +7개월"])
        cut = table([["3. 정정사유", "발주처 요청에 따른 계약 일부 해지"], ["정정항목", "정정전", "정정후"],
                     ["2. 계약내역 - 계약금액(원)", "100,000,000,000", "60,000,000,000"]])
        self.assertEqual(f.correction([cut])["material"], ["사유에 해지·취소", "계약금액 -40%"])
        small = table([["정정항목", "정정전", "정정후"], ["5. 계약기간 - 종료일", "2029-07-01", "2029-08-15"]])
        self.assertNotIn("material", f.correction([small]))

    def test_amount_cell_without_won_suffix_12_01(self):
        # 비에이치아이 20261118900419(→ 두산에너빌리티): '확정 계약금액' 칸에 '(원)'이 없어 숫자만 나왔고 큰 변경 판정에서도 빠졌다
        bhi = table([["3. 정정사유", "계약금액 변경"], ["정정항목", "정정전", "정정후"], ["2. 계약내역 - 확정 계약금액", "70,590,720,000", "65,413,768,000"],
                     ["2. 계약내역 - 계약금액(USD)", "49,600,000", "48,860,000"]])
        fix = f.correction([bhi])
        self.assertNotIn("material", fix)                                     # -7.3%
        self.assertTrue(f.correction_short(fix).startswith("정정: 확정 계약금액 706억→654억(-7.3%)"))
        cut = table([["정정항목", "정정전", "정정후"], ["2. 계약내역 - 확정 계약금액", "70,590,720,000", "49,000,000,000"]])
        self.assertEqual(f.correction([cut])["material"], ["확정 계약금액 -31%"])
        self.assertIsNone(f.won_item("계약금액(USD)", "49,600,000", "48,860,000"))
        self.assertIsNone(f.won_item("확정 계약금액", "70,590,720,000", "미정"))

    def test_period_range_in_one_cell_12_01(self):
        # 한전기술 20261124800429(→ 두산에너빌리티, 신고리 5·6호기 원자로계통설계): 계약기간 '2014.08.28 ~ 2026.11.30' → '2014.08.28 ~ 미정'
        # — 20자를 넘어 '문구 1곳'으로만 셌다. 끝 날짜가 미정이 되면 큰 변경(연장 폭 모름)
        kepco = table([["3. 정정사유", "계약기간 연장"], ["정정항목", "정정전", "정정후"], ["5. 계약기간", "2014.08.28 ~ 2026.11.30", "2014.08.28 ~ 미정"],
                       ["9. 기타 투자판단과 관련한 중요사항", "- 상기 매출액은 2017 회계연도 매출액 기준임",
                        "- 상기 매출액은 2017 회계연도 매출액 기준임<br/>- 현재 발주처와 계약기간 및 계약금액 협의 중에 있으며, 최종 변경 확정 시 추가 정정공시 예정임"]])
        fix = f.correction([kepco])
        self.assertEqual(fix["material"], ["계약기간 끝 미정(연장 폭 모름)"])
        self.assertEqual(f.correction_short(fix), "정정: 계약기간 끝 2026-11-30→미정 · 문구 1곳")
        self.assertEqual(f.range_change("계약기간", "2024.01.02 ~ 2026.11.30", "2024.01.02 ~ 2027.06.30"), ("계약기간 끝 2026-11-30→2027-06-30", "계약기간 끝 +7개월"))
        self.assertEqual(f.range_change("계약기간", "2024-01-02 ~ 2026-11-30", "2024-01-02 ~ 2026-12-30"), ("계약기간 끝 2026-11-30→2026-12-30", None))
        self.assertEqual(f.range_change("계약기간", "2024년 1월 2일 ~ 2026년 11월 30일", "2024년 1월 5일 ~ 2026년 11월 30일")[0], "계약기간 시작 2024-01-02→2024-01-05")
        self.assertIsNone(f.range_change("계약명", "2024.01.02 ~ 2026.11.30", "2024.01.02 ~ 미정"))   # 기간 칸만

    def test_open_end_date_shown_as_undecided_12_24(self):
        # 12-24 운영: 두산에너빌리티 20261223800550 — A 줄에 '계약기간 종료일 2026-12-23→-'. 큰 변경은 '미정으로 바뀜'으로 셌다
        shym = {"reason": "계약기간 종료일 변경", "changes": [
            ["계약기간 종료일", "2026-12-23", "-"],
            ["기타 투자판단과 관련한 중요사항", "- 납기 종료일 : 2026년 12월 23일", "- 납기 종료일 : 미정 - 현재 발주처와 변경계약 협의 중"]]}
        self.assertEqual(f.correction_short(shym), "정정: 계약기간 종료일 2026-12-23→미정('-') · 문구 1곳")
        self.assertIn("계약기간 종료일 2026-12-23 → 미정('-')", f.correction_line(shym))
        self.assertEqual(f.material(shym), ["계약기간 종료일 미정으로 바뀜"])
        self.assertEqual(f.shown_after("계약기간 종료일", "2026-12-23", ""), "미정(빈칸)")
        # 미정·비공개라고 적힌 칸, 시작일, 날짜가 아니던 칸은 그대로
        self.assertEqual(f.shown_after("계약기간 종료일", "2026-12-23", "미정"), "미정")
        self.assertEqual(f.shown_after("계약기간 종료일", "2026-12-23", "비공개"), "비공개")
        self.assertEqual(f.shown_after("계약기간 시작일", "2026-12-23", "-"), "-")
        self.assertEqual(f.shown_after("계약기간 종료일", "-", "-"), "-")
        self.assertEqual(f.correction_short({"reason": "x", "changes": [["계약기간 시작일", "2026-12-23", "-"]]}),
                         "정정: 계약기간 시작일 2026-12-23→-")

    def test_same_date_change_in_two_cells_shown_once_12_24(self):
        # 금호타이어 20261222800794: 두 칸이 같은 기간 변경(2026-08-13~2036-08-13 → 2026-12-22~2036-12-22)을 되풀이했다
        kumho = {"reason": "채무보증기간 확정에 따른 정정", "changes": [
            ["채무보증내역 - 채무보증기간", "시작일 : 2026-08-13 종료일 : 2036-08-13", "시작일 : 2026-12-22 종료일 : 2036-12-22"],
            ["[채무자별 채무보증 잔액] - 채무보증기간", "2026-08-13~2036-08-13", "2026-12-22~2036-12-22"]]}
        line = f.correction_line(kumho, "채무보증")
        self.assertEqual(line.count("2036-12-22"), 1, line)
        self.assertTrue(line.startswith("정정(채무보증기간 확정에 따른 정정): 채무보증내역 - 채무보증기간"), line)
        self.assertEqual(f.correction_short(kumho).count("2036-12-22"), 1)
        # 날짜가 다르거나 날짜 말고 숫자가 섞인 칸은 그대로 둘 다 적는다
        two = {"reason": "x", "changes": [["계약기간", "2026-01-01~2027-01-01", "2026-07-01~2027-07-01"],
                                          ["납기", "2026-01-01~2027-01-01", "2026-08-01~2027-08-01"]]}
        self.assertIn("2026-08-01", f.correction_line(two))
        self.assertIsNone(f.dates_only("1차 2026-01-01~2026-03-01", "1차 2026-02-01~2026-04-01"))
        self.assertIsNone(f.dates_only("2026-01-29", "2026-10-29"))   # 날짜 하나짜리 칸은 합치지 않는다

    def test_whole_period_shift_is_not_extension_12_23(self):
        # 금호타이어 20261222800794 [기재정정]타인에대한채무보증결정: 사유 '채무보증기간 확정에 따른 정정', 시작·끝이 함께 +131일
        # — 기간 길이는 10년 그대로인데 '채무보증기간 끝 +4개월' 큰 변경으로 읽혔다
        kumho = {"reason": "채무보증기간 확정에 따른 정정", "changes": [
            ["채무보증내역 - 채무보증기간", "시작일 : 2026-08-13 종료일 : 2036-08-13", "시작일 : 2026-12-22 종료일 : 2036-12-22"],
            ["[채무자별 채무보증 잔액] - 채무보증기간", "2026-08-13~2036-08-13", "2026-12-22~2036-12-22"]]}
        self.assertEqual(f.material(kumho), [])
        self.assertEqual(f.range_change("채무보증기간", "2026-08-13~2036-08-13", "2026-12-22~2036-12-22", shift_ok=True),
                         ("채무보증기간 시작 2026-08-13→2026-12-22 · 끝 2036-08-13→2036-12-22", None))
        # 공급계약 기간이 통째로 6개월 늦춰진 건 일정 지연 — 그대로 큰 변경(사유에 '확정' 없음, 보증·담보 기간 아님)
        delay = {"reason": "착공 지연에 따른 계약기간 변경", "changes": [["계약기간", "2026-01-01~2027-01-01", "2026-07-01~2027-07-01"]]}
        self.assertEqual(f.material(delay), ["계약기간 끝 +6개월"])
        split = table([["정정항목", "정정전", "정정후"], ["5. 계약기간 - 시작일", "2026-01-01", "2026-07-01"],
                       ["5. 계약기간 - 종료일", "2027-01-01", "2027-07-01"]])
        self.assertTrue(f.correction([split]).get("material"))
        self.assertEqual(f.material(dict(delay, reason="계약기간 확정에 따른 정정")), [])   # 사유에 '확정'이면 이동
        # 시작일·종료일이 따로 적힌 칸도 같다
        rows = table([["정정항목", "정정전", "정정후"], ["4. 채무보증내역 - 채무보증기간 - 시작일", "2026-08-13", "2026-12-22"],
                      ["4. 채무보증내역 - 채무보증기간 - 종료일", "2036-08-13", "2036-12-22"]])
        self.assertNotIn("material", f.correction([rows]))
        # 12-23 운영: 두산에너빌리티 카자흐스탄 Shymkent 정정 — 종료일 2026-12-23 → '-'(납기 미정, 변경계약 협의 중)는 큰 변경
        shym = table([["정정항목", "정정전", "정정후"], ["5. 계약기간 종료일", "2026-12-23", "-"]])
        self.assertEqual(f.correction([shym]).get("material"), ["계약기간 종료일 미정으로 바뀜"])
        self.assertEqual(f.material({"reason": "계약기간 종료일 변경", "changes": [["계약기간 종료일", "2026-12-23", "미정"]]}),
                         ["계약기간 종료일 미정으로 바뀜"])
        self.assertEqual(f.material({"reason": "x", "changes": [["계약기간 시작일", "2026-12-23", "-"]]}), [])   # 시작일은 뺀다
        self.assertEqual(f.material({"reason": "x", "changes": [["계약기간 종료일", "-", "-"]]}), [])
        # 끝만 더 멀리 가면(길이가 늘면) 그대로 큰 변경
        self.assertEqual(f.range_change("계약기간", "2026-01-01~2027-01-01", "2026-02-01~2027-08-01")[1], "계약기간 끝 +7개월")
        longer = table([["정정항목", "정정전", "정정후"], ["5. 계약기간 - 시작일", "2026-01-01", "2026-02-01"],
                        ["5. 계약기간 - 종료일", "2027-01-01", "2027-08-01"]])
        self.assertEqual(f.correction([longer])["material"], ["종료일 +7개월"])

    def test_ruling_correction_11_11(self):
        # 영풍 20261102800394 [기재정정]생산중단(11-11 source_document로 읽은 원문 구조 그대로): 정정사유·정정 표 3칸
        yp = table([["정정일자", "2026-11-02"], ["1. 정정관련 공시서류", "생산중단"], ["3. 정정사유", "조업정지처분취소 소송 1심 판결에 따른 정정"],
                    ["정정항목", "정정전", "정정후"],
                    ["9. 이사회결의일(결정일)", "2025-10-02", "2026-11-02"],
                    ["10. 기타 투자판단과 관련한 중요사항",
                     "- 이사회결의일(결정일)은<br>서울행정법원의 결정문<br>접수일임.<br>- 석포제련소 10일 조업정지<br>처분취소 사건의 판결<br>선고일로부터 30일이<br>되는 날까지 집행정지 결정",
                     "- 이사회결의일(결정일)은<br>당사의 소송대리인으로<br>부터 판결문을 전달받은<br>일자임.<br>- 석포제련소 10일 조업정지<br>처분취소 사건에 대하여<br>"
                     "\"원고(당사)에게 한 10일<br>의 조업정지 처분을 취소<br>한다.\"라고 결정받음.<br>- 당사는 조업정지 처분에<br>대한 주요 변경사항은<br>향후 재공시할 예정임."]])
        fix = f.correction([yp])
        self.assertEqual(fix["material"], ["사유에 소송·판결"])                # '처분취소'를 계약 해지로 읽지 않음
        self.assertEqual(fix["ruling"], "원고(당사)에게 한 10일 의 조업정지 처분을 취소 한다.")
        self.assertEqual(f.correction_short(fix), "정정(조업정지처분취소 소송 1심 판결에 따른 정정): 판결 문구(원문 대조) 「원고(당사)에게 한 10일 의 조업정지 처분을 취소 한다.」"
                         " · 이사회결의일 2025-10-02→2026-11-02")
        self.assertIn("공시에 옮긴 판결·결정 문구 「원고(당사)에게 한 10일 의 조업정지 처분을 취소 한다.」(칸 줄바꿈을 띄어 씀 — 인용은 원문 대조)", f.correction_line(fix))
        # 소송 낱말 없는 따옴표(계약명 등)는 판결 문구가 아니다
        plain_q = table([["3. 정정사유", "계약명 오기 정정"], ["정정항목", "정정전", "정정후"], ["1. 체결계약명", "\"A 변전소 공사\"", "\"B 변전소 공사\""]])
        self.assertNotIn("ruling", f.correction([plain_q]))
        self.assertNotIn("material", f.correction([plain_q]))
        # 해지 사유는 그대로
        cut = table([["3. 정정사유", "발주처 요청에 따른 계약 일부 해지"], ["정정항목", "정정전", "정정후"], ["2. 계약내역 - 계약금액(원)", "100,000,000,000", "60,000,000,000"]])
        self.assertEqual(f.correction([cut])["material"], ["사유에 해지·취소", "계약금액 -40%"])

    def test_numbers_inside_text_cells(self):
        # 현대차 20261029800231 정정 표(2026-10-31 source_document로 읽은 구조) — 판매목표·영업이익률·투자계획이 '세부내용' 한 칸에
        fix = f.correction([HMC_FIX])
        self.assertEqual(fix["material"], ["예상투자금액 -10%"])  # 글로 적은 금액 17.8조원 → 16조원
        line = f.correction_line(fix)
        self.assertEqual(line, "정정(경영환경 등의 변화를 반영하여 연초 공개한 2026년 가이던스 업데이트): "
                         "주요내용 및 추진 일정 - 세부내용: 2026년 판매목표 416만대 → 400만대(-3.8%), 연결 기준 영업이익률 목표 6.3~7.3% → 5.5~6.5%, "
                         "2026년 투자계획 17.8조원 → 16조원(-10.1%) · 주요내용 및 추진일정 - 예상투자금액 17.8조원 → 16조원(-10.1%) · "
                         "이사회결의일 (결정일) 2026-01-29 → 2026-10-29 · 정보제공내역 - 정보제공(예정)일시 2026-01-29 → 2026-10-29 · "
                         "정보제공내역 - 행사명(장소): 현대자동차 2025년 4분기 → 2026년 3분기 · 문구·표 변경 1곳(※ 관련공시)")
        self.assertEqual(f.correction_short(fix), "정정: 2026년 판매목표 416만대→400만대(-3.8%) 외 2곳 · 예상투자금액 17.8조원→16조원(-10.1%) · "
                         "이사회결의일 2026-01-29→2026-10-29")
        # 현대모비스 20261028000138: 한 칸에 시작일·종료일이 붙어 있던 정정 — 바뀐 날짜만
        mobis = table([["정정항목", "정정전", "정정후"], ["분할일정 - 분할반대의사통지 접수기간",
                       "시작일 : 2026년 11월 09일<br>종료일 : 2026년 11월 23일", "시작일 : 2026년 10월 28일<br>종료일 : 2026년 11월 23일"]])
        self.assertEqual(f.correction_line(f.correction([mobis])), "정정: 분할일정 - 분할반대의사통지 접수기간: 시작일 2026-11-09 → 2026-10-28")
        self.assertEqual([f.korean_amount(v) for v in ("3조 4,000억원", "1,234억원", "16조원", "400만대", "-")],
                         [3_400_000_000_000, 123_400_000_000, 16_000_000_000_000, None, None])
        # 낱말이 바뀌거나 더해진 칸은 숫자만 꺼내지 않는다(뜻을 지어내지 않음)
        self.assertIsNone(f.number_changes("주1) 정정 전", "주2) 정정 후"))
        self.assertIsNone(f.number_changes("주1) 참조", "주2) 참조"))
        self.assertIsNone(f.number_changes("2026-01-05 영업실적 전망", "2026-01-05 영업실적 전망 2026-01-29 경영계획"))
        self.assertIsNone(f.number_changes("A사와 100억원 계약", "B사와 100억원 계약"))
        self.assertIsNone(f.number_changes("전혀 다른 문장 1개", "완전히 새로 쓴 설명 2개 추가"))
        # 긴 칸: 120자에서 잘리기 전 전체 문구로 찾는다
        lead = "본 계약은 발주처와의 협의에 따라 체결되었으며 세부 조건은 당사와 발주처 간 비밀유지 약정에 따라 공개하지 않습니다. " * 2
        long_b, long_a = lead + "선급금 100억원", lead + "선급금 90억원"
        lf = f.correction([table([["정정항목", "정정전", "정정후"], ["9. 기타 투자판단과 관련한 중요사항", long_b, long_a]])])
        self.assertEqual(lf["numbers"], [[["선급금", "100억원", "90억원", -10.0]]])
        self.assertTrue(f.correction_line(lf).endswith("기타 투자판단과 관련한 중요사항: 선급금 100억원 → 90억원(-10.0%)"))
        self.assertIsNone(f.number_changes(long_b[:117] + "…", long_a[:117] + "…"))

    def test_period_confirmed_and_counterparty_revealed(self):
        # LS일렉트릭 20260605800561 정정 표(2026-10-31 source_document로 읽은 원문 그대로): 계약기간 '-' → 시작·종료일
        ntp = table([["정정일자", "2026-06-05"], ["3. 정정사유", "착공지시서(NTP) 수령에 따른 계약기간 확정"], ["정정항목", "정정전", "정정후"],
                     ["5. 계약기간", "-", "시작일 : 2026-06-05<br>종료일 : 2028-07-20"],
                     ["8. 기타 투자판단과 관련한 중요사항", "- 상기 5의 계약기간은 착공지시서(NTP) 발행일을 기준으로 상업운전개시(COD)까지 약 21.5개월, "
                      "최종완공까지 약 25.5개월로 예정되어 있으며, 실제 착공지시서 수령 시 확정 계약기간에 대하여 추가 공시할 예정입니다.",
                      "- 상기 5의 계약기간은 착공지시서(NTP)발행일인 2026년 6월 5일부터 25.5개월 후인 2028년 7월 20일입니다."]])
        fix = f.correction([ntp])
        self.assertEqual(fix["material"], ["계약기간 확정"])
        self.assertIn("계약기간 - → 시작일 : 2026-06-05 종료일 : 2028-07-20", f.correction_line(fix))
        # 계약상대 공개·공시유보 해제(형식: 공급계약 본문 '8. 공시유보 관련내용' 칸 — 실제 해제 정정 예시는 아직 없음)
        reveal = table([["3. 정정사유", "공시유보 기한 도래"], ["정정항목", "정정전", "정정후"], ["3. 계약상대", "-", "Saudi Electricity Company"],
                        ["8. 공시유보 관련내용 - 유보사유", "영업비밀 보호", "-"], ["8. 공시유보 관련내용 - 유보기한", "2026-10-31", "-"]])
        self.assertEqual(f.correction([reveal])["material"], ["계약상대 공개(Saudi Electricity Company)", "공시유보 해제"])
        self.assertEqual(f.correction([table([["정정항목", "정정전", "정정후"], ["3. 계약상대", "비공개(영업비밀)", "현대건설"]])])["material"], ["계약상대 공개(현대건설)"])
        # 이름만 고친 정정(이미 공개된 상대)·유보 유지는 큰 변경이 아니다
        same = table([["정정항목", "정정전", "정정후"], ["3. 계약상대", "LS ELECTRIC America", "LS ELECTRIC America Inc."],
                      ["8. 공시유보 관련내용 - 유보기한", "2026-10-31", "2027-04-30"]])
        self.assertNotIn("material", f.correction([same]))

    def test_four_column_correction_of_any_filing(self):
        fix = f.correction([LSC_FIX])
        self.assertEqual(fix["reason"], "납입일 변경에 따른 정정 · 인수인 최종 확정에 따른 정정")
        self.assertEqual([c[0] for c in fix["changes"]], ["사채만기일", "원금상환방법", "교환에 관한 사항 - 교환청구기간", "납입일",
                                                           "공정거래위원회 신고대상 여부"])
        self.assertNotIn("material", fix)  # 3일 당김은 큰 변경 아님
        self.assertEqual(f.correction_short(fix), "정정: 사채만기일 2031-11-09→2031-11-06 · 납입일 2026-11-09→2026-11-06 · 공정거래위원회 신고대상 여부 미해당→해당")
        self.assertEqual(f.correction_line(fix), "정정(납입일 변경에 따른 정정 · 인수인 최종 확정에 따른 정정): 사채만기일 2031-11-09 → 2031-11-06 · "
                         "납입일 2026-11-09 → 2026-11-06 · 공정거래위원회 신고대상 여부 미해당 → 해당 · "
                         "문구·표 변경 2곳(원금상환방법, 교환에 관한 사항 - 교환청구기간)")
        moved = f.correction([LSC_FIX.replace("2031년 11월 06일", "2032년 05월 06일")])
        self.assertEqual(moved["material"], ["사채만기일 +6개월"])

    def test_unknown_type_correction_is_read_for_its_table_only(self):
        cand = {"id": "clue:lsc", "kind": "단서", "company": "LS전선", "title": "LS전선 · 정기·주요공시 · [기재정정]주요사항보고서(교환사채권발행결정)",
                "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261030000651"}
        plain_one = {"id": "clue:x", "kind": "단서", "company": "LS전선", "title": "LS전선 · 주요사항보고서(교환사채권발행결정)",
                     "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20260911000001"}
        used = f.enrich([cand, plain_one], "k", {}, fetch_documents=lambda k, r: [LSC_FIX], get=lambda *a, **k: R({"status": "013"}))
        self.assertEqual(used, 1)  # 정정이 아닌 미지원 종류는 읽지 않는다
        self.assertIsNone(cand["filing"]["type"])
        self.assertTrue(cand["filing"]["correctionShort"].startswith("정정: 사채만기일 2031-11-09→2031-11-06"))
        self.assertNotIn("filing", plain_one)

    def test_same_counterparty_other_contract_is_not_a_change(self):
        # 10-31 운영: 9-30 다른 Statnett 계약(3,833억)과 비교해 '-71%'로 보였다 — 계약일·계약명이 다르면 다른 계약
        cur = f.facts("[기재정정]단일판매ㆍ공급계약체결", [HYO_FIX + HYO_BODY])["raw"]
        other = f.facts("단일판매ㆍ공급계약체결", [table([["- 체결계약명", "400kV 변압기 공급계약"], [("2. 계약내역", 1), "계약금액(원)", "383,338,819,710"],
                                                     ["3. 계약상대", "노르웨이 송전청(Statnett SF)"], ["7. 계약(수주)일자", "2025-06-01"]])])["raw"]
        lines, _ = f.compare("공급계약", cur, [({"date": "20260930", "rcept_no": "20260930800924"}, other)], 40)
        self.assertTrue(lines[0].startswith("같은 계약상대의 다른 계약 직전 공시 2026-09-30(접수 20260930800924, 계약일 2025-06-01 ↔ 이번 2023-11-08"))
        self.assertNotIn("%)", lines[0])
        same = f.facts("단일판매ㆍ공급계약체결", [table([["- 체결계약명", "420kV 변압기 등 공급계약"], [("2. 계약내역", 1), "계약금액(원)", "113,586,046,173"],
                                                    ["3. 계약상대", "노르웨이 송전청(Statnett SF)"], ["7. 계약(수주)일자", "2023-11-08"]])])["raw"]
        lines, _ = f.compare("공급계약", cur, [({"date": "20260210", "rcept_no": "20260210800001"}, same)], 40)
        self.assertEqual(lines[0], "같은 계약(계약일·계약명 같음) 직전 공시 2026-02-10(접수 20260210800001): "
                                   "113,586,046,173원(약 1,136억원) → 113,044,698,813원(약 1,130억원)(-0.5%)")
        # 12-24: 금액이 같으면 '→ 같은 금액(+0.0%)'이 아니라 '금액 그대로'
        lines, _ = f.compare("공급계약", cur, [({"date": "20260210", "rcept_no": "20260210800001"}, {**same, **{k: v for k, v in cur.items() if "금액" in k}})], 40)
        self.assertEqual(lines[0], "같은 계약(계약일·계약명 같음) 직전 공시 2026-02-10(접수 20260210800001): 금액 그대로 113,044,698,813원(약 1,130억원)")

    def test_types(self):
        self.assertEqual(f.filing_type("[기재정정]타인에대한채무보증결정"), "채무보증")
        self.assertEqual(f.filing_type("타법인주식및출자증권취득결정(자율공시)"), "타법인주식취득")
        self.assertEqual(f.filing_type("임원ㆍ주요주주특정증권등거래계획철회보고서"), "거래계획")
        self.assertIsNone(f.filing_type("영업양도결정"))  # not mapped yet: no facts rather than guessed ones


class LawsuitIdentity(unittest.TestCase):
    def test_same_case_name_different_case_number_is_not_the_same_lawsuit(self):
        other = table([["1. 사건의 명칭", "주주대표소송(손해배상)", "사건번호", "2025가합99999"], ["6. 판결ㆍ결정일자", "2026-10-22"]])
        same = table([["1. 사건의 명칭", "주주대표소송(손해배상)", "사건번호", "2025가합10683"], ["6. 판결ㆍ결정일자", "2026-03-02"]])
        cur = f.facts("소송등의판결ㆍ결정", [KZ])["raw"]
        lines, _ = f.compare("소송판결", cur, [({"date": "20261023", "rcept_no": "20261023800867"}, f.facts("소송등의판결ㆍ결정", [other])["raw"])], 1)
        self.assertFalse(any(l.startswith("같은 사건") for l in lines))
        lines, _ = f.compare("소송판결", cur, [({"date": "20260302", "rcept_no": "20260302800001"}, f.facts("소송등의판결ㆍ결정", [same])["raw"])], 1)
        self.assertTrue(lines[0].startswith("같은 사건(사건번호) 직전 공시 2026-03-02"))


class Enrich(unittest.TestCase):
    def run_enrich(self, docs, listing, cand=None):
        cand = cand or {"id": "clue:1", "kind": "단서", "company": "HD현대일렉트릭", "title": "HD현대일렉트릭 · 타인에대한채무보증결정",
                        "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261026800468"}
        def fetch_documents(key, rcept):
            if rcept not in docs:
                raise ValueError("no doc")
            return [docs[rcept]]
        def get(url, params=None, timeout=None):
            self.assertEqual(params["corp_code"], "01205851")
            self.assertEqual(params["pblntf_ty"], "I")
            return R(listing)
        corp = {"companies": {"HD현대일렉트릭": {"corp_code": "01205851"}}}
        f.enrich([cand], "k", corp, fetch_documents=fetch_documents, get=get)
        return cand["filing"]

    def test_same_subsidiary_repeat_small_ratio_is_routine(self):
        listing = {"status": "000", "total_page": 1, "list": [
            {"rcept_no": "20260601800100", "rcept_dt": "20260601", "report_nm": "타인에대한채무보증결정"},
            {"rcept_no": "20251103800200", "rcept_dt": "20251103", "report_nm": "타인에대한채무보증결정"},
            {"rcept_no": "20251001800300", "rcept_dt": "20251001", "report_nm": "단일판매ㆍ공급계약체결"}]}
        fl = self.run_enrich({"20261026800468": HDE, "20260601800100": OTHER_PREV, "20251103800200": HDE_PREV}, listing)
        self.assertEqual(fl["type"], "채무보증")
        self.assertIn("같은 채무자 직전 공시 2025-11-03(접수 20251103800200): 48,000,000,000원(약 480억원) → 53,417,160,000원(약 534억원)(+11%)", fl["compare"])
        self.assertIn("최근 3년 같은 종류 공시 2건(정정 포함, 목록 기준)", fl["compare"])
        self.assertEqual(fl["routine"], "같은 자회사 채무자 반복 보증 · 자기자본 대비 2.63%")

    def test_correction_same_debtor_same_amount_no_big_change_is_routine_12_23(self):
        # 금호타이어 20261222800794: 직전 공시(원 공시)와 같은 채무자·같은 금액, 정정은 기간 확정뿐 — 오늘의 레이더 A·즉시 알림이 됐다
        fix = table([["정정사유", "채무보증기간 확정에 따른 정정"], ["정정항목", "정정전", "정정후"],
                     ["4. 채무보증내역 - 채무보증기간 - 시작일", "2026-08-13", "2026-12-22"],
                     ["4. 채무보증내역 - 채무보증기간 - 종료일", "2036-08-13", "2036-12-22"]])
        cur = HDE.replace("2.63", "32.8")
        prev = HDE.replace("2.63", "32.8")
        listing = {"status": "000", "total_page": 1, "list": [{"rcept_no": "20260813801291", "rcept_dt": "20260813", "report_nm": "타인에대한채무보증결정"}]}
        cand = {"id": "clue:k", "kind": "단서", "company": "HD현대일렉트릭", "title": "HD현대일렉트릭 · [기재정정]타인에대한채무보증결정",
                "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261222800794"}
        fl = self.run_enrich({"20261222800794": fix + cur, "20260813801291": prev}, listing, cand)
        self.assertNotIn("material", fl["correction"])
        self.assertEqual(fl["routine"], "정정 공시 — 같은 채무자 직전 공시 2026-08-13와 금액 같고 큰 변경 없음(원 공시 때 이미 공개된 거래)")
        # 금액이 바뀐 정정, 큰 변경이 있는 정정, 정정이 아닌 같은 금액 반복 보증(자기자본 대비 5% 이상)은 일상이 아니다
        fl = self.run_enrich({"20261222800794": fix + cur, "20260813801291": prev.replace("53,417,160,000", "50,000,000,000")}, listing, cand)
        self.assertIsNone(fl["routine"])
        big = fix.replace("2036-12-22", "2037-12-22")
        fl = self.run_enrich({"20261222800794": big + cur, "20260813801291": prev}, listing, cand)
        self.assertTrue(fl["correction"]["material"])
        self.assertIsNone(fl["routine"])
        plain = {**cand, "title": "HD현대일렉트릭 · 타인에대한채무보증결정"}
        fl = self.run_enrich({"20261222800794": cur, "20260813801291": prev}, listing, plain)
        self.assertIsNone(fl["routine"])

    def test_new_debtor_is_not_routine(self):
        listing = {"status": "000", "total_page": 1, "list": [{"rcept_no": "20260601800100", "rcept_dt": "20260601", "report_nm": "타인에대한채무보증결정"}]}
        fl = self.run_enrich({"20261026800468": HDE, "20260601800100": OTHER_PREV}, listing)
        self.assertIsNone(fl["routine"])
        self.assertEqual(fl["compare"], [
            "최근 3년 같은 종류 공시 1건(정정 포함, 목록 기준) 중 원문 1건 확인 — 같은 채무자 없음(확인한 범위 안)",
            "직전 같은 종류 공시 2026-06-01(접수 20260601800100) · 금액 120,000,000,000원(약 1,200억원)"])  # count said once

    def test_shared_previous_filings_are_fetched_once_and_do_not_use_budget_twice_12_24(self):
        # 12-24 01:00 실행: 같은 회사 정정·원 공시가 같은 직전 공시를 다시 받아 예산을 먼저 다 썼다
        listing = {"status": "000", "total_page": 1, "list": [
            {"rcept_no": "20260601800100", "rcept_dt": "20260601", "report_nm": "타인에대한채무보증결정"},
            {"rcept_no": "20251103800200", "rcept_dt": "20251103", "report_nm": "타인에대한채무보증결정"}]}
        docs = {"20261026800468": HDE, "20261027800500": HDE, "20260601800100": OTHER_PREV, "20251103800200": HDE_PREV}
        calls = []
        def fetch_documents(key, rcept):
            calls.append(rcept)
            return [docs[rcept]]
        a = {"id": "clue:a", "kind": "단서", "company": "HD현대일렉트릭", "title": "HD현대일렉트릭 · 타인에대한채무보증결정",
             "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261026800468"}
        b = {**a, "id": "clue:b", "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261027800500"}
        corp = {"companies": {"HD현대일렉트릭": {"corp_code": "01205851"}}}
        used = f.enrich([a, b], "k", corp, fetch_documents=fetch_documents, get=lambda *x, **k: R(listing), budget=4)
        self.assertEqual(used, 4)
        self.assertEqual(sorted(calls), sorted(docs))
        self.assertNotIn("error", b["filing"])
        self.assertIn("같은 채무자 직전 공시 2025-11-03(접수 20251103800200): 48,000,000,000원(약 480억원) → 53,417,160,000원(약 534억원)(+11%)", b["filing"]["compare"])

    def test_no_previous_and_list_failure_and_doc_failure(self):
        fl = self.run_enrich({"20261026800468": HDE}, {"status": "013", "message": "조회된 데이타가 없습니다."})
        self.assertEqual(fl["compare"], ["최근 3년 같은 종류 거래소 공시 없음(목록 기준)"])
        fl = self.run_enrich({"20261026800468": HDE}, {"status": "020", "message": "요청 제한"})
        self.assertEqual(fl["compare"], ["직전 공시 목록 조회 실패(RuntimeError) — 미확인"])
        self.assertIsNone(fl["routine"])
        fl = self.run_enrich({}, {"status": "013"})
        self.assertEqual(fl["error"], "원문 조회 실패(ValueError) — 미확인")

    def test_trading_plan_is_routine_by_type_and_non_dart_skipped(self):
        cand = {"id": "clue:2", "kind": "단서", "company": "GS", "title": "GS · 임원ㆍ주요주주특정증권등거래계획철회보고서",
                "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261023000362"}
        fl = self.run_enrich({"20261023000362": "<TABLE><TR><TD>보 고 자:</TD><TD>(성 명)</TD></TR></TABLE>"}, {"status": "013"}, cand)
        self.assertTrue(fl["routine"].startswith("임원·주요주주 거래계획 보고"))
        patent = {"id": "clue:3", "kind": "특허", "company": "기아", "title": "기아 · 고정자 냉각 장치", "url": "https://doi.org/x"}
        f.enrich([patent], "k", {}, fetch_documents=lambda *a: [], get=lambda *a, **k: None)
        self.assertNotIn("filing", patent)

    def test_fair_disclosure_skips_previous_comparison(self):
        cand = {"id": "clue:o", "kind": "단서", "company": "OCI홀딩스", "title": "OCI홀딩스 · [기재정정]수시공시의무관련사항(공정공시)",
                "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261029800315"}
        def get(*a, **k):
            raise AssertionError("no previous-filing list for fair disclosures")
        used = f.enrich([cand], "k", {}, fetch_documents=lambda k, r: [OCI_FAIR], get=get)
        self.assertEqual(used, 1)
        self.assertEqual((cand["filing"]["type"], cand["filing"]["compare"], cand["filing"]["routine"]), ("공정공시", [], None))
        self.assertEqual(dict(cand["filing"]["facts"])["공시제목"], "2024년 ~ 2026년 자기주식 취득 및 소각 계획")

    def test_correction_reaches_the_candidate(self):
        cand = {"id": "clue:h", "kind": "단서", "company": "효성중공업", "title": "효성중공업 · [기재정정]단일판매ㆍ공급계약체결",
                "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261027800518"}
        f.enrich([cand], "k", {}, fetch_documents=lambda k, r: [HYO_FIX + HYO_BODY], get=lambda *a, **k: R({"status": "013"}))
        self.assertEqual(cand["filing"]["correction"]["reason"], "계약 사양 일부 변경에 따른 계약금액 조정")
        self.assertIn("(-0.5%)", cand["filing"]["correctionLine"])
        self.assertEqual(cand["filing"]["correctionShort"], "정정: 계약금액 1,136억→1,130억(-0.5%) · 매출액대비 3.24→3.22 · NOK 973,149,813→968,511,813")

    def test_corp_code_display_names_12_20(self):
        # 레이더 표시 이름(S-OIL·LS지주·태광)도 고유번호 장부 이름으로 찾는다 — 화면에 '고유번호 없음'이 떴다
        codes = {"companies": {"S-Oil": {"corp_code": "00138279"}, "LS": {"corp_code": "00105952"},
                               "태광산업": {"corp_code": "00153393"}}}
        self.assertEqual(f.corp_code_of("S-OIL", codes), "00138279")
        self.assertEqual(f.corp_code_of("LS지주", codes), "00105952")
        self.assertEqual(f.corp_code_of("태광", codes), "00153393")
        self.assertIsNone(f.corp_code_of("태광그룹", codes))

    def test_budget_marks_unread(self):
        cands = [{"id": f"clue:{i}", "kind": "단서", "company": "X", "title": "X · 타인에대한채무보증결정",
                  "url": f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo=2026102680046{i}"} for i in range(3)]
        f.enrich(cands, "k", {}, fetch_documents=lambda k, r: [HDE], get=lambda *a, **k: R({"status": "013"}), budget=1)
        self.assertIn("facts", cands[0]["filing"])
        self.assertEqual(cands[0]["filing"]["compare"], ["회사 고유번호 없음 — 직전 비교 못 함 — 미확인"])
        self.assertEqual(cands[2]["filing"]["error"], "원문 조회 예산 초과 — 미확인")

    def test_current_documents_come_before_previous_comparisons_12_24(self):
        # 12-24 09:23 심사: 앞 후보들의 직전 공시 비교가 예산을 다 써서 OCI홀딩스 금전대여(12-23)가 원문 요점 없이 '예산 초과'
        listing = {"status": "000", "total_page": 1, "list": [
            {"rcept_no": "20260601800100", "rcept_dt": "20260601", "report_nm": "타인에대한채무보증결정"},
            {"rcept_no": "20251103800200", "rcept_dt": "20251103", "report_nm": "타인에대한채무보증결정"}]}
        docs = {"20261026800468": HDE, "20261223800391": HDE, "20260601800100": OTHER_PREV, "20251103800200": HDE_PREV}
        old = {"id": "clue:old", "kind": "단서", "company": "HD현대일렉트릭", "title": "HD현대일렉트릭 · 타인에대한채무보증결정",
               "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261026800468"}
        new = {"id": "clue:new", "kind": "단서", "company": "X", "title": "X · 타인에대한채무보증결정",
               "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261223800391"}
        corp = {"companies": {"HD현대일렉트릭": {"corp_code": "01205851"}}}
        used = f.enrich([old, new], "k", corp, fetch_documents=lambda k, r: [docs[r]], get=lambda *x, **k: R(listing), budget=3)
        self.assertEqual(used, 3)
        self.assertIn("facts", new["filing"])   # 예전: old가 원문 1 + 직전 2로 예산 3을 다 써서 new는 '예산 초과'
        self.assertIn("facts", old["filing"])
        self.assertNotIn("error", old["filing"])


if __name__ == "__main__":
    unittest.main()
