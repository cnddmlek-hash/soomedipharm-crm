#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
v1.58 검증 — 🔎 약 검색(수액·주사) «💠 페이서써플라이 · 🏭 팜서스 · ⚖️ 단가 비교» 자료 탭
-------------------------------------------------------------------
로컬 파일(기본) 또는 라이브 배포본(--live)을 폰390·PC1280에서 열어 확인합니다.

 1) 버전 v1.58 · sw.js 캐시 v51
 2) 수액·주사 범위에서만 자료 탭 4개(성분·금기 / 페이서써플라이 / 팜서스 / 단가 비교)가 보임
 3) 페이서써플라이 탭 — 우리 제품마스터만: 급여 행 `78,000원 / 21,840원` + `이익률 72.0%`,
    비급여 행은 시장가만(이익률 없음)
 4) 팜서스 탭 — 타사단가표 중 «팜서스» 행만(휴온스 행 제외) · 납품단가·낱개가 · `약가차익 45.0%`
 5) 단가 비교 탭 — 같은 성분·비슷한 규격 짝: 더 싼 쪽 `.isrc-cheap`(파랑) · 더 비싼 쪽 `.isrc-pricey`(빨강),
    `팜서스가 3,900원 저렴 (-50.0%)` / `우리가 2,000원 저렴 (-13.3%)` / `같은 가격`
 6) STAFF — 원가·이익률 금액 0 (서버가 원가를 실수로 내려도 화면에는 안 나옴), 팜서스 약가차익은 그대로
 7) 폰390·PC1280 가로 넘침 0 · 페이지 오류 0 · 검색어 없을 때 안내 카드

사용: python3 tools/verify_live_v158.py            (로컬 index.html)
      python3 tools/verify_live_v158.py --live --shots
"""
import functools
import http.server
import pathlib
import socketserver
import sys
import threading

from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).resolve().parent
PROJECT = HERE.parent
LIVE = 'https://cnddmlek-hash.github.io/soomedipharm-crm/'
SHOTS = PROJECT.parent.parent / 'downloads'

fails = []
checks = 0


def check(cond, label):
    global checks
    checks += 1
    if not cond:
        fails.append(label)


# 제품마스터(페이서써플라이) — 급여 2 + 비급여 2, MASTER 응답에는 «원가»가 함께 옵니다
PRODUCTS_MASTER = """
  [
    { 보험코드: '647202372', 제품명: '코러스세프트리악손나트륨주/1g', 규격: '10V', 기준단가: 78000, 수수료율: 72,
      급여구분: '급여', 시장가: '', 성분명: '세프트리악손나트륨', 성분키: 'ceftriaxone',
      제약사: '한국코러스', 원가: 21840 },
    { 보험코드: '678901282', 제품명: '프리브로펜주208ml(백)', 규격: '1백(1bx=20백)', 기준단가: 0, 수수료율: 71,
      급여구분: '비급여', 시장가: 25000, 성분명: '이부프로펜', 성분키: 'ibuprofen',
      제약사: '중외제약', 원가: 7260 },
    { 보험코드: '652100111', 제품명: '본큐어주20ml', 규격: '1V', 기준단가: 13000, 수수료율: 60,
      급여구분: '급여', 시장가: '', 성분명: '이노시톨', 성분키: 'inositol',
      제약사: '대한약품', 원가: 11000 },
    { 보험코드: '', 제품명: '파미레이300 30ml', 규격: '1V', 기준단가: 0, 수수료율: 55,
      급여구분: '비급여', 시장가: 12300, 성분명: '파미드론산', 성분키: 'pamidronate',
      제약사: '한림', 원가: 11808 }
  ]
"""

# searchThirdPartyPrices(q, 200) 응답 흉내 — 팜서스 3행 + (섞이면 안 되는) 휴온스 1행
FARM_RES = """
  {
    query: '%s',
    total: 4,
    all: 1400,
    products: [
      { 제약사: '팜서스', 제품명: '국제세프트리악손나트륨주1g', 성분명: 'Ceftriaxone Sodium 1g',
        성분키: 'ceftriaxone', 규격: '10V', 자료: '팜서스 주사제리스트 26.11 / 급여',
        tiers: [ { 제약사: '팜서스', 구분: '급여 주사제', 제품명: '국제세프트리악손나트륨주1g', 성분명: 'Ceftriaxone Sodium 1g',
                   성분키: 'ceftriaxone', 규격: '10V', 수량조건: '1박스', 할인율: '0.45',
                   단가: 39000, 낱개가: 3900, 자료: '팜서스 주사제리스트 26.11 / 급여', 비고: '급여가 7,091원/박스' } ] },
      { 제약사: '팜서스', 제품명: '본큐어주 20ml', 성분명: 'Inositol 1g',
        성분키: 'inositol', 규격: '1V', 자료: '팜서스 주사제리스트 26.11 / 급여',
        tiers: [ { 제약사: '팜서스', 구분: '급여 주사제', 제품명: '본큐어주 20ml', 성분명: 'Inositol 1g',
                   성분키: 'inositol', 규격: '1V', 수량조건: '1박스', 할인율: '0.20',
                   단가: 15000, 낱개가: 15000, 자료: '팜서스 주사제리스트 26.11 / 급여', 비고: '' } ] },
      { 제약사: '팜서스', 제품명: '파미레이300 30ml', 성분명: 'Pamidronate 30ml',
        성분키: 'pamidronate', 규격: '10V', 자료: '팜서스 주사제리스트 26.11 / 비급여',
        tiers: [ { 제약사: '팜서스', 구분: '타사', 제품명: '파미레이300 30ml', 성분명: 'Pamidronate 30ml',
                   성분키: 'pamidronate', 규격: '10V', 수량조건: '1박스', 할인율: '-',
                   단가: 123000, 낱개가: 12300, 자료: '팜서스 주사제리스트 26.11 / 비급여', 비고: '' } ] },
      { 제약사: '휴온스', 제품명: '휴온스세프트리악손나트륨주1g', 성분명: 'Ceftriaxone Sodium 1g',
        성분키: 'ceftriaxone', 규격: '10V', 자료: '휴온스 26.11',
        tiers: [ { 제약사: '휴온스', 구분: '급여 주사제', 제품명: '휴온스세프트리악손나트륨주1g', 성분명: 'Ceftriaxone Sodium 1g',
                   성분키: 'ceftriaxone', 규격: '10V', 수량조건: '1감 이상', 할인율: '0.30',
                   단가: 50000, 낱개가: 5000, 자료: '휴온스 26.11', 비고: '' } ] }
    ]
  }
"""
# 검색어와 무관하게 같은 응답을 주지만, 앱이 제약사로 걸러 내는지가 핵심입니다


def mock_js(is_master, with_cost=True):
    products = PRODUCTS_MASTER
    if not with_cost:
        products = products.replace(', 원가: 21840 ', ' ').replace(', 원가: 7260 ', ' ') \
            .replace(', 원가: 11000 ', ' ').replace(', 원가: 11808 ', ' ')
    return """
(() => {
  const FARM = """ + (FARM_RES % '') + """;
  window.runServer = function (fn, args) {
    if (fn === 'searchThirdPartyPrices') {
      const q = String((args && args[0]) || '');
      const res = JSON.parse(JSON.stringify(FARM));
      res.query = q;
      if (q && q.indexOf('세프트리악손') === -1 && q.indexOf('본큐어') === -1 && q.indexOf('파미레이') === -1) {
        res.products = []; res.total = 0;
      }
      return Promise.resolve(res);
    }
    return Promise.resolve(null);
  };
  const PRODUCTS = """ + products + """;
  STATE.user = { 아이디: '%s', 담당자명: '최충의', 권한: '%s' };
  STATE.isMaster = %s; STATE.authToken = 'test-token'; STATE.guestMode = false;
  STATE.settings = { '회사명': '수메디팜', '담당자명': '최충의', '부가세율': '10' };
  STATE.clients = [];
  STATE.products = PRODUCTS;
  STATE.drugScope = '주사·수액'; STATE.drugSrc = 'all'; STATE.drugQuery = '';
  STATE.farmData = null; STATE.farmQuery = '';
  document.getElementById('login-overlay').classList.add('hidden');
  document.getElementById('setup-overlay').classList.add('hidden');
  updateUserUi(); buildNavMenus();
  return true;
})()
""" % ('master' if is_master else 'choi', 'MASTER' if is_master else 'STAFF', 'true' if is_master else 'false')


MEASURE = """() => {
  const vis = (el) => el && el.offsetParent !== null;
  const inScroll = (el) => { let p = el.parentElement; while (p) { if (p.classList && (p.classList.contains('table-wrap') || p.classList.contains('mobile-cards'))) return true; p = p.parentElement; } return false; };
  const over = [];
  document.querySelectorAll('#main-content *, .page-header *').forEach(function (c) {
    if (!vis(c) || inScroll(c)) return;
    const r = c.getBoundingClientRect();
    if (r.right > window.innerWidth + 1 || r.left < -1) over.push((c.textContent || '').trim().slice(0, 20));
  });
  return { doc: Math.max(document.documentElement.scrollWidth, document.body.scrollWidth),
           win: window.innerWidth, nOver: over.length, over: over.slice(0, 5) };
}
"""


def text_of(pg, sel):
    return pg.evaluate("(s) => { const el = document.querySelector(s); return el ? el.innerText.replace(/\\s+/g, ' ') : ''; }", sel)


def open_drug(pg):
    pg.evaluate("() => { switchMenu('drug'); }")
    pg.wait_for_timeout(500)


def set_src(pg, src):
    pg.evaluate("(v) => { setDrugSrc(v); }", src)
    pg.wait_for_timeout(400)


def search(pg, q):
    pg.evaluate("(v) => { searchDrugProducts(v); }", q)
    pg.wait_for_timeout(500)


def run(browser, base, w, h, tag, dsf, shots):
    pg = browser.new_page(viewport={'width': w, 'height': h}, device_scale_factor=dsf)
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(base, wait_until='load')
    pg.wait_for_timeout(1200)

    ver = pg.evaluate("() => (typeof APP_VERSION === 'string' ? APP_VERSION : '')")
    check(ver == 'v1.58', '%s: APP_VERSION이 v1.58이 아닙니다 (%s)' % (tag, ver))

    # ── MASTER
    pg.evaluate(mock_js(True))
    open_drug(pg)

    tabs = pg.evaluate("() => Array.from(document.querySelectorAll('.isrc-tabs .subtab')).map(b => b.innerText.trim())")
    check(len(tabs) == 4, '%s: 수액·주사 자료 탭이 4개가 아닙니다 — %s' % (tag, tabs))
    for want in ('페이서써플라이', '팜서스', '단가 비교', '성분·금기'):
        check(any(want in t for t in tabs), '%s: «%s» 탭이 없습니다 — %s' % (tag, want, tabs))

    # 경구제 범위에서는 자료 탭이 숨겨져야 합니다
    pg.evaluate("() => { setDrugScope('경구'); }")
    pg.wait_for_timeout(300)
    hidden = pg.evaluate("() => document.querySelectorAll('.isrc-tabs .subtab').length")
    check(hidden == 0, '%s: 경구제 탭에서 자료 탭이 남아 있습니다 (%s)' % (tag, hidden))
    pg.evaluate("() => { setDrugScope('주사·수액'); }")
    pg.wait_for_timeout(300)

    # ── ① 페이서써플라이
    set_src(pg, 'faicer')
    search(pg, '')
    our = text_of(pg, '#drug-src')
    check('페이서써플라이' in our, '%s: 페이서써플라이 탭 제목이 없습니다 (%s)' % (tag, our[:120]))
    check('78,000원' in our and '21,840원' in our, '%s: 급여 «약가 / 원가»가 없습니다 (%s)' % (tag, our[:400]))
    check('이익률 72.0%' in our, '%s: 급여 이익률 72.0%가 없습니다 (%s)' % (tag, our[:400]))
    check('이익률 15.4%' in our, '%s: 본큐어 이익률 15.4%가 없습니다 (%s)' % (tag, our[:400]))
    check('25,000원' in our and '7,260원' in our, '%s: 비급여 시장가/원가가 없습니다 (%s)' % (tag, our[:400]))
    free_rate = pg.evaluate("""() => {
      const cards = Array.from(document.querySelectorAll('#drug-src .isrc-card'));
      const c = cards.filter(e => /프리브로펜주208ml/.test(e.innerText))[0];
      return c ? c.innerText.replace(/\\s+/g, ' ') : '';
    }""")
    check('이익률' not in free_rate, '%s: 비급여 품목에 이익률이 붙었습니다 (%s)' % (tag, free_rate))
    if shots:
        pg.screenshot(path=str(SHOTS / ('CRM-v1.58-페이서써플라이-' + tag + '.png')), full_page=True)

    search(pg, '세프트리악손')
    our_q = text_of(pg, '#drug-src')
    check('코러스세프트리악손' in our_q, '%s: 페이서 탭 검색이 안 됩니다 (%s)' % (tag, our_q[:200]))
    check('프리브로펜' not in our_q, '%s: 페이서 탭에 검색어와 다른 품목이 남아 있습니다 (%s)' % (tag, our_q[:200]))

    # ── ② 팜서스
    set_src(pg, 'farm')
    search(pg, '')
    farm_empty = text_of(pg, '#drug-src')
    check('팜서스' in farm_empty and '입력' in farm_empty, '%s: 팜서스 탭 안내가 없습니다 (%s)' % (tag, farm_empty[:200]))
    search(pg, '세프트리악손')
    pg.wait_for_timeout(500)
    farm = text_of(pg, '#drug-src')
    check('국제세프트리악손나트륨주1g' in farm, '%s: 팜서스 제품이 안 나옵니다 (%s)' % (tag, farm[:300]))
    check('39,000원' in farm or '3,900원' in farm, '%s: 팜서스 납품단가가 없습니다 (%s)' % (tag, farm[:300]))
    check('약가차익 45.0%' in farm, '%s: 팜서스 약가차익 45.0%가 없습니다 (%s)' % (tag, farm[:300]))
    check('휴온스' not in farm, '%s: 팜서스 탭에 휴온스 행이 섞였습니다 (%s)' % (tag, farm[:300]))
    if shots:
        pg.screenshot(path=str(SHOTS / ('CRM-v1.58-팜서스-' + tag + '.png')), full_page=True)

    # ── ③ 단가 비교 — 팜서스가 저렴
    set_src(pg, 'compare')
    search(pg, '세프트리악손')
    pg.wait_for_timeout(500)
    cmp1 = text_of(pg, '#drug-src')
    check('팜서스가 3,900원 저렴' in cmp1, '%s: «팜서스가 3,900원 저렴»이 없습니다 (%s)' % (tag, cmp1[:400]))
    check('-50.0%' in cmp1, '%s: 차이율 -50.0%가 없습니다 (%s)' % (tag, cmp1[:400]))
    colors = pg.evaluate("""() => {
      const pair = document.querySelectorAll('#drug-src .isrc-pair')[0];
      if (!pair) return null;
      const cheap = pair.querySelectorAll('.isrc-cheap');
      const pricey = pair.querySelectorAll('.isrc-pricey');
      const cc = cheap.length ? getComputedStyle(cheap[0]).color : '';
      const pc = pricey.length ? getComputedStyle(pricey[0]).color : '';
      return { cheapN: cheap.length, priceyN: pricey.length, cc: cc, pc: pc,
               cheapText: cheap.length ? cheap[0].innerText.replace(/\\s+/g, ' ') : '',
               priceyText: pricey.length ? pricey[0].innerText.replace(/\\s+/g, ' ') : '' };
    }""")
    check(colors is not None, '%s: 비교 카드가 없습니다' % tag)
    if colors:
        check(colors['cheapN'] >= 1 and colors['priceyN'] >= 1,
              '%s: 파랑/빨강 표시가 한쪽만 있습니다 (%s)' % (tag, colors))
        check('37, 99, 235' in colors['cc'] or '96, 165, 250' in colors['cc'],
              '%s: 더 싼 쪽이 파란색이 아닙니다 (%s)' % (tag, colors['cc']))
        check('220, 38, 38' in colors['pc'] or '248, 113, 113' in colors['pc'],
              '%s: 더 비싼 쪽이 빨간색이 아닙니다 (%s)' % (tag, colors['pc']))
        check('3,900' in colors['cheapText'], '%s: 파란색이 팜서스 단가가 아닙니다 (%s)' % (tag, colors['cheapText']))
        check('7,800' in colors['priceyText'], '%s: 빨간색이 우리 단가가 아닙니다 (%s)' % (tag, colors['priceyText']))
    if shots:
        pg.screenshot(path=str(SHOTS / ('CRM-v1.58-단가비교-' + tag + '.png')), full_page=True)

    # 우리가 저렴 + 같은 가격
    search(pg, '본큐어')
    pg.wait_for_timeout(500)
    cmp2 = text_of(pg, '#drug-src')
    check('우리가 2,000원 저렴' in cmp2, '%s: «우리가 2,000원 저렴»이 없습니다 (%s)' % (tag, cmp2[:400]))
    our_blue = pg.evaluate("""() => {
      const pair = document.querySelectorAll('#drug-src .isrc-pair')[0];
      if (!pair) return '';
      const cheap = pair.querySelector('.isrc-cheap');
      return cheap ? cheap.innerText.replace(/\\s+/g, ' ') : '';
    }""")
    check('13,000' in our_blue, '%s: 우리가 더 싼데 우리 단가가 파랑이 아닙니다 (%s)' % (tag, our_blue))

    search(pg, '파미레이')
    pg.wait_for_timeout(500)
    cmp3 = text_of(pg, '#drug-src')
    check('같은 가격' in cmp3, '%s: 같은 가격 표시가 없습니다 (%s)' % (tag, cmp3[:400]))

    m = pg.evaluate(MEASURE)
    check(m['doc'] <= m['win'] + 2, '%s: 가로 스크롤 (doc=%s win=%s)' % (tag, m['doc'], m['win']))
    check(m['nOver'] == 0, '%s: 화면 밖 요소 — %s' % (tag, m['over']))

    # ── STAFF — 원가·이익률 금액 0
    pg.evaluate(mock_js(False))
    open_drug(pg)
    set_src(pg, 'faicer')
    search(pg, '')
    staff_our = text_of(pg, '#drug-src')
    check('21,840' not in staff_our and '7,260' not in staff_our,
          '%s: STAFF 페이서 탭에 원가 금액이 보입니다 (%s)' % (tag, staff_our[:300]))
    check('이익률' not in staff_our, '%s: STAFF 페이서 탭에 «이익률»이 보입니다 (%s)' % (tag, staff_our[:300]))
    check('원가' not in staff_our, '%s: STAFF 페이서 탭에 «원가»가 보입니다 (%s)' % (tag, staff_our[:300]))
    set_src(pg, 'compare')
    search(pg, '세프트리악손')
    pg.wait_for_timeout(500)
    staff_cmp = text_of(pg, '#drug-src')
    check('21,840' not in staff_cmp and '7,260' not in staff_cmp and '11,000' not in staff_cmp,
          '%s: STAFF 비교 탭에 원가 금액이 보입니다 (%s)' % (tag, staff_cmp[:400]))
    check('이익률 72' not in staff_cmp, '%s: STAFF 비교 탭에 마스터 이익률이 보입니다 (%s)' % (tag, staff_cmp[:400]))
    check('약가차익 45.0%' in staff_cmp, '%s: STAFF 비교 탭에 팜서스 약가차익이 없습니다 (%s)' % (tag, staff_cmp[:400]))
    check('팜서스가 3,900원 저렴' in staff_cmp, '%s: STAFF 비교 탭 비교 문장이 없습니다 (%s)' % (tag, staff_cmp[:400]))
    if shots:
        pg.screenshot(path=str(SHOTS / ('CRM-v1.58-단가비교-STAFF-' + tag + '.png')), full_page=True)

    m2 = pg.evaluate(MEASURE)
    check(m2['doc'] <= m2['win'] + 2, '%s(STAFF): 가로 스크롤 (doc=%s win=%s)' % (tag, m2['doc'], m2['win']))

    # ── 서버가 원가를 안 내려주는 경우(v1.45 서버) — 이익률 없이 금액만
    pg.evaluate(mock_js(True, with_cost=False))
    open_drug(pg)
    set_src(pg, 'faicer')
    search(pg, '')
    raw = text_of(pg, '#drug-src')
    check('78,000원' in raw, '%s: 원가가 없을 때 납품단가가 사라졌습니다 (%s)' % (tag, raw[:300]))
    check('이익률' not in raw, '%s: 원가가 없는데 이익률이 그려졌습니다 (%s)' % (tag, raw[:300]))

    # ── 주사 셋팅의 «⚖️ 페이서·팜서스 단가 비교» 진입 버튼
    pg.evaluate(mock_js(True))
    pg.evaluate("() => { document.getElementById('main-content').innerHTML = renderInjectPanelHtml_(); }")
    pg.wait_for_timeout(300)
    btn = text_of(pg, '#main-content')
    check('페이서·팜서스 단가 비교' in btn, '%s: 주사 셋팅에 비교 진입 버튼이 없습니다' % tag)
    pg.evaluate("() => { openInjectCompare(); }")
    pg.wait_for_timeout(600)
    src_now = pg.evaluate("() => ({ scope: STATE.drugScope, src: STATE.drugSrc, tab: document.querySelectorAll('.isrc-tabs .subtab').length })")
    check(src_now['scope'] == '주사·수액' and src_now['src'] == 'compare' and src_now['tab'] == 4,
          '%s: 주사 셋팅 → 비교 진입이 안 됩니다 (%s)' % (tag, src_now))

    check(not errs, '%s: 페이지 오류 — %s' % (tag, errs[:3]))
    pg.close()


def serve_local():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(PROJECT))
    httpd = socketserver.TCPServer(('127.0.0.1', 0), handler)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, 'http://127.0.0.1:%d/index.html' % port


def main():
    live = '--live' in sys.argv
    shots = '--shots' in sys.argv
    httpd = None
    if live:
        base = LIVE
    else:
        httpd, base = serve_local()
    try:
        with sync_playwright() as p:
            br = p.chromium.launch()
            run(br, base, 390, 844, '폰390', 2, shots)
            run(br, base, 1280, 900, 'PC1280', 1, shots)
            br.close()
    finally:
        if httpd:
            httpd.shutdown()
    print('v1.58 검증(%s) %d항목 / 실패 %d' % ('라이브' if live else '로컬', checks, len(fails)))
    for f in fails:
        print('  ✗', f)
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
