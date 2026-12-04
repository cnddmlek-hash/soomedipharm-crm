#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v1.51 모바일 390 가로 넘침 실태 조사 (수정 전/후 비교용)"""
import json
import pathlib
import sys

from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).resolve().parent
PROJECT = HERE.parent
INDEX = PROJECT / 'index.html'
SHEETS = HERE / 'fixtures' / 'sheets.json'

ROWS = json.load(open(SHEETS, encoding='utf-8'))['진료과성분']
BODY = ROWS[1:]


def products_for(name, n):
    out = []
    makers = ['이엘파마', '한미약품', '대웅제약']
    for i in range(n):
        out.append({
            '보험코드': '%09d' % (653403271 - i * 17),
            '품목명': '%s정 %dmg' % (name, 5 * (i + 1)),
            '성분': name, '규격': '30정', '제약사': makers[i % len(makers)],
            '약가': 500 + 100 * i, '수수료율': 40 + i,
        })
    return out


def dept_res(dept):
    items = []
    for r in BODY:
        if r[0] != dept:
            continue
        성분명, 영문키, 대표, 질환군, 순위 = r[3], r[4], r[5], r[1], r[2]
        items.append({
            '성분명': 성분명, '영문키': 영문키, '대표제품예': 대표, '질환군': 질환군,
            '순위': int(float(순위)),
            '처방포인트': '%s — %s 케이스 처방 포인트' % (성분명, 질환군),
            '우리제품': products_for(성분명, 3), '경구제수': 3, '주사제수': 0,
        })
    return {'dept': dept, 'form': '경구', 'items': items,
            'stats': {'성분수': len(items), '매칭성분': len(items), '경구품목': 1203, '주사품목': 212}} or None


GUIDE = {}
for d in ['내과', '가정의학과', '치과', '정형외과']:
    r = dept_res(d)
    if r['items']:
        GUIDE[d] = r
GUIDE['내과'] = GUIDE.get('내과') or next(iter(GUIDE.values()))

MOCK_JS = """
(() => {
  window.__guide = %s;
  window.runServer = function (fn, args, opts) {
    if (fn === 'getDeptGuide') {
      const dept = String((args || [])[0] || '');
      return Promise.resolve(window.__guide[dept] || window.__guide['내과']);
    }
    if (fn === 'searchGuideIngredients') {
      const opt = (args || [])[0] || {};
      const wantKey = String(opt.성분키 || '');
      const groups = [];
      Object.keys(window.__guide).forEach(function (d) {
        (window.__guide[d].items || []).forEach(function (it) {
          if (wantKey && it.영문키 !== wantKey) return;
          if (groups.some(function (g) { return g.성분키 === it.영문키; })) return;
          groups.push({ 성분키: it.영문키, 성분명: it.성분명, 분류: '테스트',
            제약사수: 3, 품목수: 3, 최고수수료율: 42, 최저약가: 500,
            items: it.우리제품.map(function (p) { return Object.assign({}, p); }) });
        });
      });
      return Promise.resolve({ q: opt.q || '', groups: groups, total성분: groups.length,
        shown성분: groups.length, total품목: groups.length * 3 });
    }
    if (fn === 'searchElpharmaProducts') return Promise.resolve({ items: [], total: 0 });
    if (fn === 'recommendRegimen') {
      const picks = [];
      Object.keys(window.__guide).forEach(function (d) {
        (window.__guide[d].items || []).forEach(function (it) {
          if (picks.length >= 6) return;
          const p = it.우리제품[0];
          picks.push({ 성분: it.성분명, 품목명: p.품목명, 규격: p.규격, 제약사: p.제약사,
                       약가: p.약가, 수수료율: p.수수료율, 보험코드: p.보험코드 });
        });
      });
      return Promise.resolve({ form: '경구', mode: 'maxrate', picks: picks,
        summary: { 추천품목수: picks.length, 제약사수: 3, 평균수수료율: 41, 성분수: picks.length },
        maxMakers: 3 });
    }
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
    out.push({ cls: w.className, sw: w.scrollWidth, cw: w.clientWidth,
               cols: (w.querySelectorAll('thead th').length || 0) });
  });
  const doc = Math.max(document.documentElement.scrollWidth, document.body.scrollWidth);
  const over = [];
  document.querySelectorAll('td, th').forEach(function (c) {
    if (!c.offsetParent) return;
    const r = c.getBoundingClientRect();
    if (r.right > window.innerWidth + 1) over.push({ tag: c.tagName, txt: (c.textContent||'').slice(0, 18) });
  });
  const titleW = [];
  document.querySelectorAll('.card-title').forEach(function (t) {
    const sp = t.querySelector(':scope > span');
    if (!sp) return;
    titleW.push({ txt: (sp.textContent||'').trim().slice(0, 24), w: Math.round(sp.getBoundingClientRect().width),
                  lines: Math.round(sp.getBoundingClientRect().height / 20) });
  });
  return { doc: doc, wraps: out, over: over.slice(0, 12), nOver: over.length, titles: titleW };
}"""


def main():
    url = INDEX.as_uri()
    payload = MOCK_JS % json.dumps(GUIDE, ensure_ascii=False)
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={'width': 390, 'height': 844})
        errs = []
        pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.goto(url)
        pg.wait_for_timeout(300)
        pg.evaluate(payload)
        pg.evaluate("(async () => { switchMenu('guide'); await new Promise(r=>setTimeout(r,700)); })()")
        # 1) 성분 검색 → 그룹 펼치기
        pg.evaluate("(async () => { await guideOpenIngredient('amlodipine', '암로디핀'); })()")
        pg.wait_for_timeout(900)
        pg.evaluate("() => { const g = STATE.guideIngData && STATE.guideIngData.groups[0]; if (g) STATE.guideIngOpen[guideIngGroupKey_(g)] = true; renderGuideIngResult(); }")
        pg.wait_for_timeout(400)
        print('--- 성분 검색 표 펼친 상태 ---')
        print(json.dumps(pg.evaluate(MEASURE), ensure_ascii=False, indent=1)[:2500])

        # 2) 담은 품목 목록 133개
        pg.evaluate("""() => {
          STATE.guidePending = []; STATE.guidePick = {};
          const codes = [];
          Object.keys(window.__guide).forEach(function (d) {
            (window.__guide[d].items || []).forEach(function (it) {
              it.우리제품.forEach(function (p) {
                guideCacheProduct_(Object.assign({ 성분명: it.성분명, 성분키: it.영문키 }, p));
                if (codes.indexOf(p.보험코드) === -1) codes.push(p.보험코드);
              });
            });
          });
          STATE.guidePending = codes;
          renderGuidePicked();
        }""")
        pg.wait_for_timeout(400)
        print('--- 담은 품목 목록 ---')
        print(json.dumps(pg.evaluate(MEASURE), ensure_ascii=False, indent=1)[:2500])
        print('items:', pg.evaluate("() => guidePickedList_().length"))
        print('errs:', errs[:3])
        pg.screenshot(path=str(PROJECT.parent.parent / 'downloads' / 'probe-before.png'), full_page=False)
        b.close()


if __name__ == '__main__':
    sys.exit(main())
