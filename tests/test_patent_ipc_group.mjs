import test from 'node:test';
import assert from 'node:assert/strict';
import { ipcLabels } from '../cloudflare/patents_abroad.mjs';

// 12-12 patents_abroad: LG화학 「BATTERY SEPARATOR AND BATTERY」 줄이 'H01M 10/052(전지), H01M 10/056(전지), …'로 같은 풀이를 네 번 되풀이했다
test('patents_abroad: 같은 IPC 분류는 풀이를 한 번만 붙이고 부호는 모두 남긴다', () => {
  assert.equal(ipcLabels(['H01M 10/052', 'H01M 10/056', 'H01M 10/0562', 'H01M 10/0565']), 'H01M 10/052·10/056·10/0562·10/0565(전지)');
  assert.equal(ipcLabels(['C21D 8/12', 'C22C 38/00', 'C22C 38/02', 'C22C 38/04']), 'C21D 8/12(강 열처리), C22C 38/00·38/02·38/04(합금)');
  // 풀이 없는 분류는 부호만, 첫 등장 순서 유지 — 통합 맞춤: A62C·A62D는 다른 PR(12-12)이 풀이를 붙여 풀이 없는 분류(A01B·A01C)로 시험
  assert.equal(ipcLabels(['A01B 3/16', 'A01B 35/00', 'A01C 1/00']), 'A01B 3/16·35/00, A01C 1/00');
  assert.equal(ipcLabels(['A62C 3/16', 'A62C 35/00', 'A62D 1/00']), 'A62C 3/16·35/00(소화·방화), A62D 1/00(소화 약제·유해물 방호)');
  assert.equal(ipcLabels(['B60L 53/80', 'H01M 50/204']), 'B60L 53/80(전기차 동력·충전), H01M 50/204(전지)');
  assert.equal(ipcLabels([]), '');
  assert.equal(ipcLabels(undefined), '');
  assert.equal(ipcLabels(['C25B']), 'C25B(전기분해(수소))');
});
