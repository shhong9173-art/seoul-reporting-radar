"""협력사 회생·파산: 자동차 재제조 부품(KSIC 304)은 핵심 업종 — '주생산품 낱말'로만 붙던 것(동북, 30400)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import kr_insolvency_watch as k  # noqa: E402


class RemanufacturedPartsTest(unittest.TestCase):
    def test_304_is_core(self):
        f = {"rprsntvIndutyCode": "30400", "indutyNm": "자동차 재제조 부품 제조업", "mainProductCn": "자동차 변속기 재제조",
             "allEmplyCo": "12", "rnAdres": "경상북도 경주시"}
        self.assertEqual(k.factory_match(f), ("core", "자동차 재제조 부품"))
        # 주생산품에 출입 업종 낱말이 없어도 코드로 핵심
        self.assertEqual(k.factory_match({**f, "mainProductCn": "재제조품"}), ("core", "자동차 재제조 부품"))

    def test_cached_product_label_is_upgraded(self):
        cached = {"v": k.CACHE_VERSION, "match": "product", "factories": 1, "owners": 1,
                  "cands": [{"m": "product", "l": "주생산품 낱말", "c": "30400", "i": "자동차 재제조 부품 제조업",
                             "p": "자동차 변속기 재제조", "e": 12, "a": "경상북도 경주시 …"}]}
        got = k.pick(cached, "대구회생법원")
        self.assertEqual((got["match"], got["label"]), ("core", "자동차 재제조 부품"))

    def test_consumer_chem_and_other_codes_unchanged(self):
        cached = {"v": k.CACHE_VERSION, "match": "related", "factories": 1, "owners": 1,
                  "cands": [{"m": "related", "l": "세제·화장품·광택제", "c": "20423", "i": "화장품 제조업", "p": "오마샤리프", "e": 69, "a": "충청남도 아산시"},
                            {"m": "product", "l": "주생산품 낱말", "c": "46510", "i": "도매업", "p": "자동차 부품", "e": 3, "a": "충청남도"}]}
        got = k.pick(cached, "대전회생법원")
        self.assertEqual((got["match"], got["label"]), ("product", "주생산품 낱말"))

    def test_plastic_film_sheet_is_not_a_car_seat_12_19(self):
        # 12-19 운영: 케이에이치리텍(22212 플라스틱 필름, 주생산품 '플라스틱 필름시트 및 판', 27명) 포괄적 금지명령이 B
        f = {"rprsntvIndutyCode": "22212", "indutyNm": "플라스틱 필름 제조업", "mainProductCn": "플라스틱 필름시트 및 판",
             "allEmplyCo": "27", "rnAdres": "울산광역시 울주군 웅촌면"}
        self.assertEqual(k.factory_match(f), ("related", "플라스틱 제품"))
        self.assertEqual(k.factory_match({**f, "mainProductCn": "자동차 시트 커버"})[0], "product")
        self.assertEqual(k.factory_match({**f, "mainProductCn": "시트프레임"})[0], "product")
        self.assertEqual(k.factory_match({**f, "rprsntvIndutyCode": "25999", "mainProductCn": "강 시트파일"})[0], "product")
        # 저장된 분류(product로 들고 있는 것)도 다시 매긴다
        cached = {"v": k.CACHE_VERSION, "match": "product", "factories": 1, "owners": 1,
                  "cands": [{"m": "product", "l": "플라스틱 제품", "c": "22212", "i": "플라스틱 필름 제조업",
                             "p": "플라스틱 필름시트 및 판", "e": 27, "a": "울산광역시 울주군 웅촌면 …"}]}
        got = k.pick(cached, "부산회생법원")
        self.assertEqual(got["match"], "related")
        self.assertEqual(k.tier_of("start", got["match"], None, got), "C")


if __name__ == "__main__":
    unittest.main()
