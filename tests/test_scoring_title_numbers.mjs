import test from 'node:test';
import assert from 'node:assert/strict';
import { checkCandidate } from '../cloudflare/scoring.mjs';

const holdOf = (title, quote) => checkCandidate({ title, companies: ['현대차'] }, { quotes: [quote] }).hold.filter((h) => h.includes('제목 숫자 근거 없음'));

test('제목 숫자: 한글 천·백과 원 붙임 차이는 같은 금액으로 본다(12-13)', () => {
  // 고치기 전: '2천852억'을 852억으로, '2,852억'과 '2,852억원'을 다른 숫자로 봐 '제목 숫자 근거 없음'
  assert.deepEqual(holdOf('현대차, 포티투닷에 2천852억 투입', '타법인 주식 취득 금액 2,852억원'), []);
  assert.deepEqual(holdOf('현대차, 포티투닷에 2,852억 투입', '타법인 주식 취득 금액 2,852억원'), []);
  assert.deepEqual(holdOf('현대차 1조5천억 수주', '계약금액 1조5,000억원'), []);
  assert.deepEqual(holdOf('현대차 2.6조 투자', '투자금액 2조6,000억원'), []);
  assert.deepEqual(holdOf('현대차 12% 늘려', '전년 대비 12% 증가'), []);
});

test('제목 숫자: 다른 금액·다른 단위는 그대로 잡는다', () => {
  assert.equal(holdOf('현대차 3천억 투자', '투자금액 2,852억원').length, 1);
  assert.equal(holdOf('현대차 1조2천억 수주', '계약금액 1조5,000억원').length, 1);
  assert.equal(holdOf('현대차 2배 확대', '2% 증가').length, 1);
});
