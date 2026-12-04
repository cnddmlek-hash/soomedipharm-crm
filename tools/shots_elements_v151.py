#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v1.51 폰(390) 요소별 스크린샷 — 카드 자체를 잘라 저장"""
import json
import pathlib
import sys

from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).resolve().parent
PROJECT = HERE.parent
INDEX = PROJECT / 'index.html'
OUT = PROJECT.parent.parent / 'downloads'

sys.path.insert(0, str(HERE))
import probe_mobile_overflow as PM  # noqa: E402
import probe_drug_overflow as PD  # noqa: E402


def main():
    url = INDEX.as_uri()
    payload = PM.MOCK_JS % json.dumps(PM.GUIDE, ensure_ascii=False)
    HIDE_CHROME = """() => {
      const st = document.createElement('style');
      st.textContent = '.mobile-header,.group-tabs,.mobile-nav{display:none !important} .app-main{padding-top:8px !important}';
      document.head.appendChild(st);
    }"""
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={'width': 390, 'height': 844}, device_scale_factor=2)
        errs = []
        pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.goto(url)
        pg.wait_for_timeout(300)
        pg.evaluate(payload)
        pg.evaluate("(async () => { switchMenu('guide'); await new Promise(r=>setTimeout(r,700)); })()")
        pg.evaluate("(async () => { await guideOpenIngredient('amlodipine', '암로디핀'); })()")
        pg.wait_for_timeout(900)
        pg.evaluate("() => { const g = STATE.guideIngData && STATE.guideIngData.groups[0]; if (g) STATE.guideIngOpen[guideIngGroupKey_(g)] = true; renderGuideIngResult(); }")
        pg.wait_for_timeout(400)
        pg.evaluate(HIDE_CHROME)
        pg.wait_for_timeout(150)
        pg.locator("#guide-ing-result .card").first.screenshot(path=str(OUT / 'v151-card-ing.png'))

        # 담은 품목 목록 133개
        pg.evaluate("""() => {
          STATE.guidePending = []; STATE.guidePick = {};
          const codes = [];
          const names = ['암로디핀', '라베프라졸', '아토르바스타틴', '로수바스타틴', '메트포르민'];
          for (let i = 0; i < 133; i++) {
            const code = '6' + String(40000000 + i * 137);
            guideCacheProduct_({ 보험코드: code, 품목명: '노바스크정 ' + (i % 7 + 1) + 'mg (' + i + ')',
              성분명: names[i % names.length], 성분키: 'amlodipine', 규격: '30정',
              제약사: ['한국화이자제약', '한미약품', '대웅제약', '종근당'][i % 4],
              약가: 800 + i, 수수료율: 40 + (i % 5) });
            codes.push(code);
          }
          STATE.guidePending = codes;
          renderGuidePicked();
        }""")
        pg.wait_for_timeout(400)
        pg.locator("#guide-picked-card").screenshot(path=str(OUT / 'v151-card-picked.png'))
        print('picked:', pg.evaluate("() => guidePickedList_().length"))
        print('table visible:', pg.evaluate("() => { const t = document.querySelector('#guide-picked-card .table-wrap'); return t ? getComputedStyle(t).display : 'none'; }"))
        print('card wrap cw/sw:', pg.evaluate("""() => {
          const el = document.getElementById('guide-picked-card');
          return { cw: el.clientWidth, sw: el.scrollWidth };
        }"""))

        # 추천 세팅 카드
        pg.evaluate("(async () => { runGuideRecommend(); })()")
        pg.wait_for_timeout(1200)
        pg.evaluate("() => { const el = document.getElementById('guide-recommend'); if (el) el.scrollIntoView({block:'start'}); }")
        pg.wait_for_timeout(300)
        pg.locator("#guide-recommend .card").first.screenshot(path=str(OUT / 'v151-card-recommend.png'))
        print('errs:', errs[:3])
        pg.close()

        pg2 = b.new_page(viewport={'width': 390, 'height': 844}, device_scale_factor=2)
        e2 = []
        pg2.on('pageerror', lambda e: e2.append(str(e)))
        pg2.goto(url)
        pg2.wait_for_timeout(300)
        pg2.evaluate(PD.MOCK_JS)
        pg2.evaluate("(async () => { switchMenu('drug'); await new Promise(r=>setTimeout(r,600)); })()")
        pg2.evaluate("(async () => { await searchDrugProducts('암로디핀'); })()")
        pg2.wait_for_timeout(900)
        pg2.evaluate(HIDE_CHROME)
        pg2.wait_for_timeout(150)
        pg2.locator("#drug-result .card").first.screenshot(path=str(OUT / 'v151-card-drug.png'))
        print('errs2:', e2[:3])
        b.close()


if __name__ == '__main__':
    sys.exit(main())
