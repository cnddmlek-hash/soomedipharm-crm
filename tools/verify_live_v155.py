#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
v1.55 검증 — 비급여 표시 정리(기준단가 중복 제거) · MASTER 제품마스터 «원가» 열
-------------------------------------------------------------------
로컬 파일(기본) 또는 라이브 배포본(--live)을 폰390·PC1280에서 열어 확인합니다.

 1) 버전 v1.55 · sw.js 캐시 v48
 2) MASTER 제품마스터(표) — 비급여 행: 기준단가 칸 «-», 시장가 25,000원 · 원가 7,260원 / 급여 행: 약가만, 원가 21,840원
 3) MASTER 폰 카드 — 비급여 카드에 «시장가» 한 칸 + «원가» 칸 (기준단가·시장가 중복 없음)
 4) STAFF — 원가 열·원가 글자 없음 (서버가 원가를 실수로 내려도 화면에는 안 나옴)
 5) 비회원 맛보기 — 제품마스터에 원가 없음(잠김 화면) · 원가 글자 없음
 6) 주문 등록 상품 정보 띠 — 비급여는 시장가 한 번 + 원가 / 급여는 약가 + 원가
 7) 폰390·PC1280 가로 넘침 0 · 페이지 오류 0

사용: python3 tools/verify_live_v155.py            (로컬 index.html)
      python3 tools/verify_live_v155.py --live --shots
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


# 시트에서 오는 그대로의 모양(급여=기준단가만, 비급여=기준단가·시장가 같은 금액) + MASTER 원가
PRODUCTS_MASTER = """
  [
    { 보험코드: '647202372', 제품명: '코러스세프트리악손나트륨주/1g', 규격: '10V', 기준단가: 78000, 수수료율: 72,
      급여구분: '급여', 시장가: '', 성분명: 'Ceftriaxone Sodium Hydrate 1g', 성분키: 'ceftriaxone',
      제약사: '한국코러스', 원가: 21840 },
    { 보험코드: '678901282', 제품명: '프리브로펜주208ml(백)', 규격: '1백(1bx=20백)', 기준단가: 25000, 수수료율: 71,
      급여구분: '비급여', 시장가: 25000, 성분명: 'Ibuprofen 400mg', 성분키: 'ibuprofen',
      제약사: '중외제약', 원가: 7260 },
    { 보험코드: '678901281', 제품명: '프리브로펜주104ml(백)', 규격: '1백(1bx=20백)', 기준단가: 15000, 수수료율: 68,
      급여구분: '비급여', 시장가: 15000, 성분명: 'Ibuprofen 400mg', 성분키: 'ibuprofen',
      제약사: '중외제약', 원가: 4840 },
    { 보험코드: '', 제품명: '(의료기기)더마샤인 프로', 규격: '본체(1SET)', 기준단가: 3300000, 수수료율: 0,
      급여구분: '비급여', 시장가: '3,300,000 (부가세 포함)', 성분명: '전동식의약품주입펌프', 성분키: 'dermashine pro',
      제약사: '휴메딕스', 원가: 0 }
  ]
"""


def mock_js(is_master, with_cost=True):
    """STATE 를 로그인 상태로 만들고 제품마스터 목록을 채웁니다."""
    products = PRODUCTS_MASTER
    if not with_cost:
        import re
        products = re.sub(r", 원가: \d+ ", " ", products)
        products = products.replace(", 원가: 0 ", " ")
    return """
(() => {
  window.runServer = function () { return Promise.resolve([]); };
  const PRODUCTS = """ + products + """;
  STATE.user = { 아이디: '%s', 담당자명: '최충의', 권한: '%s' };
  STATE.isMaster = %s; STATE.authToken = 'test-token'; STATE.guestMode = false;
  STATE.settings = { '회사명': '수메디팜', '담당자명': '최충의', '부가세율': '10' };
  STATE.clients = [];
  STATE.products = PRODUCTS;
  document.getElementById('login-overlay').classList.add('hidden');
  document.getElementById('setup-overlay').classList.add('hidden');
  updateUserUi(); buildNavMenus();
  return true;
})()
""" % ('master' if is_master else 'choi', 'MASTER' if is_master else 'STAFF', 'true' if is_master else 'false')


MEASURE = """() => {
  const vis = (el) => el && el.offsetParent !== null;
  const over = [];
  document.querySelectorAll('#main-content *, .page-header *').forEach(function (c) {
    if (!vis(c)) return;
    const r = c.getBoundingClientRect();
    if (r.right > window.innerWidth + 1 || r.left < -1) over.push((c.textContent || '').trim().slice(0, 20));
  });
  return { doc: Math.max(document.documentElement.scrollWidth, document.body.scrollWidth),
           win: window.innerWidth, nOver: over.length, over: over.slice(0, 5) };
}"""


def text_of(pg, sel):
    return pg.evaluate("(s) => { const el = document.querySelector(s); return el ? el.innerText.replace(/\\s+/g, ' ') : ''; }", sel)


def open_products(pg):
    pg.evaluate("(async () => { STATE.turnoverSubtab = 'products'; switchMenu('price'); await new Promise(r => setTimeout(r, 500)); })()")
    pg.wait_for_timeout(900)


def run(browser, base, w, h, tag, dsf, shots):
    pg = browser.new_page(viewport={'width': w, 'height': h}, device_scale_factor=dsf)
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(base, wait_until='load')
    pg.wait_for_timeout(1200)

    ver = pg.evaluate("() => (typeof APP_VERSION === 'string' ? APP_VERSION : '')")
    check(ver == 'v1.55', '%s: APP_VERSION이 v1.55가 아닙니다 (%s)' % (tag, ver))

    # ── 비회원 맛보기 — 원가 없음
    pg.evaluate("() => enterGuestPreview()")
    pg.wait_for_timeout(400)
    guest = text_of(pg, '#main-content')
    # «회원가입» 의 부분 문자열이 걸리지 않게 지우고 확인합니다
    check('원가' not in guest.replace('회원가입', ''), '%s: 비회원 맛보기 화면에 «원가»가 보입니다' % tag)

    # ── MASTER
    pg.evaluate(mock_js(True))
    open_products(pg)
    table = pg.evaluate("""() => {
      const t = document.getElementById('pm-table');
      if (!t) return null;
      const heads = Array.from(t.querySelectorAll('thead th')).map(th => th.innerText.replace(/\\s+/g, ' ').trim());
      const rows = Array.from(t.querySelectorAll('tbody tr[data-q]')).map(tr =>
        Array.from(tr.children).map(td => td.innerText.replace(/\\s+/g, ' ').trim()));
      return { heads, rows };
    }""")
    check(table is not None, '%s: 제품마스터 표가 없습니다' % tag)
    if table:
        heads = table['heads']
        check(any('원가' in x for x in heads), '%s: MASTER 표에 «원가» 머리글이 없습니다 — %s' % (tag, heads))
        check(heads.index([x for x in heads if '원가' in x][0]) == 8, '%s: 원가 열 위치가 수수료율 앞이 아닙니다 — %s' % (tag, heads))
        row_free = [r for r in table['rows'] if '프리브로펜주208ml' in r[1]]
        row_paid = [r for r in table['rows'] if '코러스세프트리악손' in r[1]]
        check(bool(row_free) and bool(row_paid), '%s: 확인할 품목 행이 없습니다' % tag)
        if row_free and row_paid:
            f, p = row_free[0], row_paid[0]
            check(f[6] == '-', '%s: 비급여 기준단가 칸이 «-»가 아닙니다 (%s)' % (tag, f[6]))
            check('25,000' in f[7], '%s: 비급여 시장가가 25,000원이 아닙니다 (%s)' % (tag, f[7]))
            check('7,260' in f[8], '%s: 비급여 원가가 7,260원이 아닙니다 (%s)' % (tag, f[8]))
            check(p[6] == '78,000원' or '78,000' in p[6], '%s: 급여 기준단가(약가)가 78,000원이 아닙니다 (%s)' % (tag, p[6]))
            check(p[7] == '-', '%s: 급여 시장가 칸이 «-»가 아닙니다 (%s)' % (tag, p[7]))
            check('21,840' in p[8], '%s: 급여 원가가 21,840원이 아닙니다 (%s)' % (tag, p[8]))

    # 폰 카드
    card = pg.evaluate("""() => {
      const c = Array.from(document.querySelectorAll('#pm-cards .pm-card')).filter(e => /프리브로펜주208ml/.test(e.innerText))[0];
      return c ? c.innerText.replace(/\\s+/g, ' ') : '';
    }""")
    if card:
        check('시장가' in card and '25,000' in card, '%s: 폰 카드에 시장가 25,000원이 없습니다 (%s)' % (tag, card))
        check('원가' in card and '7,260' in card, '%s: 폰 카드에 원가 7,260원이 없습니다 (%s)' % (tag, card))
        check('약가 25,000' not in card, '%s: 폰 카드에 기준단가·시장가가 중복됩니다 (%s)' % (tag, card))

    if shots:
        pg.screenshot(path=str(SHOTS / ('CRM-v1.55-제품마스터-표-' + tag + '.png')), full_page=True)

    # 주문 등록 상품 정보 띠
    pg.evaluate("() => switchMenu('order')")
    pg.wait_for_timeout(700)
    pg.evaluate("""() => {
      const p = STATE.products.filter(x => x.보험코드 === '678901282')[0];
      applyProductToForm(p);
    }""")
    pg.wait_for_timeout(300)
    strip = text_of(pg, '#tx-product-info')
    check('시장가 25,000원' in strip, '%s: 주문 띠에 시장가가 없습니다 (%s)' % (tag, strip))
    check('기준단가 25,000' not in strip, '%s: 주문 띠에 기준단가가 중복됩니다 (%s)' % (tag, strip))
    check('원가 7,260원' in strip, '%s: 주문 띠에 원가가 없습니다 (%s)' % (tag, strip))
    price_val = pg.evaluate("() => Number((document.getElementById('tx-price')||{}).value || 0)")
    check(price_val == 25000, '%s: 주문 단가 기본값이 시장가(25,000)가 아닙니다 (%s)' % (tag, price_val))

    m = pg.evaluate(MEASURE)
    check(m['doc'] <= m['win'] + 2, '%s: 가로 스크롤 (doc=%s win=%s)' % (tag, m['doc'], m['win']))
    check(m['nOver'] == 0, '%s: 화면 밖 요소 — %s' % (tag, m['over']))
    if shots:
        pg.screenshot(path=str(SHOTS / ('CRM-v1.55-제품마스터-' + tag + '.png')), full_page=True)

    # ── STAFF — 원가가 데이터에 있어도 화면에는 안 나옴
    pg.evaluate(mock_js(False))          # STAFF + (일부러) 원가 필드까지 넣어 봄
    open_products(pg)
    staff = text_of(pg, '#main-content')
    check('원가' not in staff.replace('회원가입', ''), '%s: STAFF 화면에 «원가»가 보입니다' % tag)
    staff_table = pg.evaluate("""() => {
      const t = document.getElementById('pm-table');
      return t ? Array.from(t.querySelectorAll('thead th')).map(th => th.innerText.replace(/\\s+/g,' ').trim()) : null;
    }""")
    check(bool(staff_table) and not any('원가' in x for x in staff_table),
          '%s: STAFF 표에 원가 열이 있습니다 — %s' % (tag, staff_table))
    m2 = pg.evaluate(MEASURE)
    check(m2['doc'] <= m2['win'] + 2, '%s(STAFF): 가로 스크롤 (doc=%s win=%s)' % (tag, m2['doc'], m2['win']))
    if shots:
        pg.screenshot(path=str(SHOTS / ('CRM-v1.55-제품마스터-STAFF-' + tag + '.png')), full_page=True)

    # ── 서버가 원가를 안 내려주는 경우(v1.45 서버) — 원가 열 없이 안내만
    pg.evaluate(mock_js(True, with_cost=False))
    open_products(pg)
    raw = text_of(pg, '#main-content')
    check('v1.46' in raw, '%s: 서버가 원가를 안 줄 때 안내 문구가 없습니다' % tag)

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
    print('v1.55 검증(%s) %d항목 / 실패 %d' % ('라이브' if live else '로컬', checks, len(fails)))
    for f in fails:
        print('  ✗', f)
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
