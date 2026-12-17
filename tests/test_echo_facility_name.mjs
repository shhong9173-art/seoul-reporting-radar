// EPA ECHO 시설 이름: 겹친 띄어쓰기·깨진 줄표 정리(12-12 'MANDO AMERICA  CORPORATION ? G2')
import test from 'node:test';
import assert from 'node:assert/strict';
import { echoName } from '../cloudflare/overseas.mjs';

test('ECHO 시설 이름의 겹친 띄어쓰기와 깨진 줄표', () => {
  assert.equal(echoName('MANDO AMERICA  CORPORATION ? G2'), 'MANDO AMERICA CORPORATION - G2');
  assert.equal(echoName('KRATON CHEMICAL, PANAMA CITY FACILITY'), 'KRATON CHEMICAL, PANAMA CITY FACILITY');
  assert.equal(echoName(' KIA GEORGIA, INC. '), 'KIA GEORGIA, INC.');
  assert.equal(echoName('WHY? PLANT'), 'WHY? PLANT');
  assert.equal(echoName(null), '');
});
