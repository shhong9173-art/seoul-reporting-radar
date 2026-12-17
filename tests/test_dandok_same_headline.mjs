import test from 'node:test';
import assert from 'node:assert/strict';
import { foldSameHeadline } from '../cloudflare/radar_tools.mjs';

// 12-12 dandok_monitor: 같은 조선비즈 기사가 biz.chosun.com·Chosunbiz 두 줄로 떴다
test('dandok_monitor: 같은 날 같은 출입처의 거의 같은 제목은 한 줄로, 다른 출처는 같은 기사로', () => {
  const rows = [
    { published: '2026-12-08', source: 'biz.chosun.com', title: "[단독] ‘26조 유가 담합 혐의’ 구속된 현대오일뱅크 팀장 보석으로 풀려나", companies: ['HD현대오일뱅크'] },
    { published: '2026-12-08', source: 'Chosunbiz', title: "[단독] ‘26조 유가 담합’ 구속된 현대오일뱅크 팀장 보석으로 풀려나", companies: ['HD현대오일뱅크'] },
    { published: '2026-12-09', source: 'fnnews.com', title: '[단독]현대차 연금 따낸 한투…증권사, 500조 퇴직연금 시장 공략', companies: ['현대차'] },
    { published: '2026-12-09', source: '부산파이낸셜뉴스', title: '[단독]한투, 현대차 퇴직연금 따냈다…증권사, 500조 시장 영역확대', companies: ['현대차'] },
    { published: '2026-12-10', source: '한국경제', title: '[단독] 현대차그룹, 협력사 대미관세 보전…"車산업 생태계 뿌리 지켜야"', companies: ['현대차'] },
    { published: '2026-12-10', source: '한국경제', title: '[단독] 현대차그룹, 1차 협력사 부품 관세 보전키로', companies: ['현대차'] },
  ];
  const got = foldSameHeadline(rows);
  assert.equal(got.length, 5);
  assert.deepEqual(got[0].also, ['Chosunbiz']);
  assert.equal(got[0].source, 'biz.chosun.com');
  // 고쳐 쓴 전재 제목·같은 매체의 다른 기사는 접지 않는다
  assert.deepEqual(got.slice(1).map((r) => r.also.length), [0, 0, 0, 0]);
  // 날짜나 출입처가 다르면 접지 않는다
  assert.equal(foldSameHeadline([rows[0], { ...rows[1], published: '2026-12-09' }]).length, 2);
  assert.equal(foldSameHeadline([rows[0], { ...rows[1], companies: ['S-OIL'] }]).length, 2);
  // 같은 출처가 두 번이면 출처를 되풀이하지 않는다
  assert.deepEqual(foldSameHeadline([rows[0], { ...rows[1], source: 'biz.chosun.com' }])[0].also, []);
});
