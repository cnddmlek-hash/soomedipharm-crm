#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v1.51 약 검색·고시(390) 표 넘침 실태 조사"""
import json
import pathlib
import sys

from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).resolve().parent
PROJECT = HERE.parent
INDEX = PROJECT / 'index.html'

MOCK_JS = """
(() => {
  const mk = function (n, i) {
    return { 품목명: '노바스크정 5mg (오리지널 ' + i + ')', 제품명: '노바스크정 5mg ' + i,
      보험코드: '6419000' + (40 + i), 규격: '30정/병', 제약사: '한국화이자제약' + i,
      약가: 800 + i, 수수료율: 40 + i, 표: '경구', 성분한글: '암로디핀', 성분명: 'amlodipine',
      단가: 700 + i, 수량조건: '10박스 이상', 할인율: '3%', 낱개가: 690 + i, 비고: '조건부' };
  };
  window.runServer = function (fn, args, opts) {
    const list = [0, 1, 2, 3].map(function (i) { return mk(1, i); });
    if (fn === 'searchProductsV14' || fn === 'searchDrugProducts' || fn === 'searchProducts') {
      return Promise.resolve({ query: '암로디핀', total: 4,
        items: list, groups: [{ key: 'amlodipine', 성분명: 'amlodipine', 성분한글: '암로디핀', 분류: '칼슘채널차단제',
          품목수: 4, items: list }], similar: [] });
    }
    if (fn === 'getSameIngredientProducts') {
      return Promise.resolve({ key: 'amlodipine', 성분한글: '암로디핀', 분류: '칼슘채널차단제',
        items: list, sameGroup: list, thirdParty: list, 금기: { 병용: '심한 저혈압' } });
    }
    if (fn === 'drugAutoLink') {
      return Promise.resolve({ query: '암로디핀', 성분: [], 프로토콜: [],
        kpic: [{ name: '노바스크정 5mg', maker: '한국화이자제약', form: '정제', cls: '보험', 보험가: '900', 우리제품수: 1, drugCode: 'A11' }] });
    }
    if (fn === 'getDeptGuide') return Promise.resolve(null);
    if (fn === 'searchGuideIngredients') return Promise.resolve({ groups: [], total성분: 0, shown성분: 0, total품목: 0 });
    if (fn === 'searchElpharmaProducts') return Promise.resolve({ items: [], total: 0 });
    return Promise.resolve(null);
  };
  window.print = function () {};
  STATE.user = { 아이디: 'master', 담당자명: '최충의', 권한: 'MASTER' };
  STATE.isMaster = true; STATE.authToken = 'test-token'; STATE.guestMode = false;
  STATE.settings = { '회사명': '수메디팜', '담당자명': '최충의' };
  STATE.clients = []; STATE.products = []; STATE.today = '2026-12-03'; STATE.currentMonth = '2026-12';
  document.getElementById('login-overlay').classList.add('hidden');
  document.getElementById('setup-overlay').classList.add('hidden');
  updateUserUi(); buildNavMenus();
  return true;
})()
"""

MEASURE = """() => {
  const out = [];
  document.querySelectorAll('.table-wrap').forEach(function (w) {
    if (!w.offsetParent) return;
    out.push({ sw: w.scrollWidth, cw: w.clientWidth,
               head: Array.from(w.querySelectorAll('thead th')).map(function (t) { return (t.textContent||'').trim(); }).join('|') });
  });
  return { doc: Math.max(document.documentElement.scrollWidth, document.body.scrollWidth),
           wraps: out };
}"""


def main():
    url = INDEX.as_uri()
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={'width': 390, 'height': 844})
        errs = []
        pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.goto(url)
        pg.wait_for_timeout(300)
        pg.evaluate(MOCK_JS)
        pg.evaluate("(async () => { switchMenu('drug'); await new Promise(r=>setTimeout(r,600)); })()")
        pg.evaluate("(async () => { await searchDrugProducts('암로디핀'); })()")
        pg.wait_for_timeout(900)
        print('== 약 검색 결과 ==')
        print(json.dumps(pg.evaluate(MEASURE), ensure_ascii=False, indent=1))
        # 동일성분 패널
        pg.evaluate("(async () => { await showSameIngredient('amlodipine'); })()")
        pg.wait_for_timeout(900)
        print('== 동일성분 패널 ==')
        print(json.dumps(pg.evaluate(MEASURE), ensure_ascii=False, indent=1))
        # 약학정보원 자동 연결
        pg.evaluate("(async () => { await loadAutoLink('암로디핀'); await new Promise(r=>setTimeout(r,700)); })()")
        pg.wait_for_timeout(900)
        print('== 약학정보원 연결 ==')
        print(json.dumps(pg.evaluate(MEASURE), ensure_ascii=False, indent=1))
        print('errs:', errs[:3])
        pg.screenshot(path=str(PROJECT.parent.parent / 'downloads' / 'probe-drug-before.png'), full_page=True)
        b.close()


if __name__ == '__main__':
    sys.exit(main())
