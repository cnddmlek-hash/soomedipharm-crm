#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
v1.52 검증 — 🩺 의료기기 · 필러 탭 + 부가세 포함가(주문 금액에 부가세가 더 붙지 않는지)
-------------------------------------------------------------------
index.html 을 file:// 로 열고 시트 서버(runServer)는 mock 으로 바꿔 확인합니다.

 1) 메뉴: 좌측 사이드바·상단 알약 탭·폰 하단 바에 «의료기기 · 필러»가 있고 눌러서 들어간다
 2) 화면: 더마샤인 프로(3,300,000원 · 부가세 포함 · 제조원/판매원 · 7가지 주입량 · 4가지 주입모드)
          리볼라인 2종(1박스(2시린지)/낱개(1시린지) · 28,000/20,000/18,000 · 14,000/10,000/9,000)
 3) 가로 넘침 없음(폰 390 · PC 1280), 카탈로그 사진 3장 로드
 4) 부가세: 주사 주문 담기·매출 등록란이 «단가 = 부가세 포함»으로 계산된다
      · 리볼라인 28,000 → 합계 28,000 (공급가액 25,455 / 부가세 2,545)
      · 2개 → 56,000 (50,909 / 5,091)
      · 더마샤인 3,300,000 → 3,300,000 (3,000,000 / 300,000)
 5) 페이지 오류 0
 6) 스크린샷: downloads/CRM-v1.52-의료기기필러-폰390.png · -PC1280.png

사용: python3 tools/verify_meddev_v152.py
"""
import pathlib
import sys

from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).resolve().parent
PROJECT = HERE.parent
INDEX = PROJECT / 'index.html'
SHOTS = PROJECT.parent.parent / 'downloads'

fails = []
checks = 0


def check(cond, label):
    global checks
    checks += 1
    if not cond:
        fails.append(label)


MOCK_JS = """
(() => {
  window.runServer = function (fn, args) {
    if (fn === 'searchThirdPartyPrices') return Promise.resolve({ items: [], total: 0 });
    if (fn === 'getRecentTransactions') return Promise.resolve({ items: [], total: 0 });
    return Promise.resolve(null);
  };
  window.print = function () {};
  window.confirm = function () { return true; };
  STATE.user = { 아이디: 'master', 담당자명: '최충의', 권한: 'MASTER' };
  STATE.isMaster = true; STATE.authToken = 'test-token'; STATE.guestMode = false;
  STATE.settings = { '회사명': '수메디팜', '담당자명': '최충의', '부가세율': '10' };
  STATE.clients = [{ 거래처코드: 'C0001', 거래처명: '테스트의원', 원장성함: '김원장' }];
  STATE.products = [
    { 보험코드: '', 제품명: '(필러)리볼라인 L', 규격: '1박스(2시린지) / 낱개(1시린지)',
      기준단가: 28000, 수수료율: 0, 급여구분: '비급여',
      시장가: '28,000 (1박스 2시린지·부가세 포함)', 성분명: 'Cross-linked Hyaluronic Acid + Lidocaine',
      성분키: 'hyaluronic acid lidocaine', 제약사: '휴메딕스' },
    { 보험코드: '', 제품명: '(의료기기)더마샤인 프로', 규격: '본체(1SET) / 9Pin 32G',
      기준단가: 3300000, 수수료율: 0, 급여구분: '비급여',
      시장가: '3,300,000 (부가세 포함)', 성분명: '전동식의약품주입펌프',
      성분키: 'dermashine pro', 제약사: '휴메딕스 (판매: 휴온스)' }
  ];
  STATE.today = '2026-12-05'; STATE.currentMonth = '2026-12';
  document.getElementById('login-overlay').classList.add('hidden');
  document.getElementById('setup-overlay').classList.add('hidden');
  updateUserUi(); buildNavMenus();
  return true;
})()
"""

MEASURE = """() => {
  const vis = (el) => el && el.offsetParent !== null;
  const over = [];
  document.querySelectorAll('.md-wrap *, .page-header *').forEach(function (c) {
    if (!vis(c)) return;
    const r = c.getBoundingClientRect();
    if (r.right > window.innerWidth + 1 || r.left < -1) {
      over.push({ cls: c.className, txt: (c.textContent || '').trim().slice(0, 24) });
    }
  });
  const wraps = [];
  document.querySelectorAll('.md-wrap .table-wrap, .md-ptable').forEach(function (w) {
    if (!vis(w)) return;
    wraps.push({ sw: w.scrollWidth, cw: w.clientWidth });
  });
  return {
    doc: Math.max(document.documentElement.scrollWidth, document.body.scrollWidth),
    win: window.innerWidth,
    nOver: over.length, over: over.slice(0, 6),
    wraps: wraps
  };
}"""

NAV = """() => {
  const txt = (el) => (el ? (el.textContent || '').replace(/\\s+/g, ' ').trim() : '');
  const side = Array.from(document.querySelectorAll('#sidebar-nav .nav-btn')).map(txt);
  const groups = Array.from(document.querySelectorAll('#sidebar-nav .nav-group-head')).filter(e => e.offsetParent).map(txt);
  const mob = Array.from(document.querySelectorAll('#mobile-nav .mnav-btn')).filter(e => e.offsetParent).map(function (b) {
    const r = b.getBoundingClientRect();
    return { t: txt(b), w: Math.round(r.width), sw: b.scrollWidth, cw: b.clientWidth };
  });
  const pills = Array.from(document.querySelectorAll('#group-tabs .gt-pill')).map(txt);
  return { side: side, groups: groups, mob: mob, pills: pills };
}"""


def boot(browser, w, h, dsf=1):
    pg = browser.new_page(viewport={'width': w, 'height': h}, device_scale_factor=dsf)
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(INDEX.as_uri())
    pg.wait_for_timeout(300)
    pg.evaluate(MOCK_JS)
    return pg, errs


def content_checks(pg, tag):
    body = pg.evaluate("() => document.getElementById('main-content').innerText.replace(/\\s+/g, ' ')")
    for word in ['의료기기 · 필러', '더마샤인', '리볼라인 컨투어-L', '리볼라인 L',
                 '3,300,000', '28,000', '18,000', '9,000',
                 '1박스(2시린지)', '낱개(1시린지)', '부가세 포함',
                 '(주)휴메딕스', '(주)휴온스',
                 '7가지 주입량', '4가지 주입모드', '7인치 터치스크린',
                 '10-1372403-0000', 'Auto Sensing', '별도 문의']:
        check(word in body, '%s: 화면에 «%s»가 없습니다' % (tag, word))
    imgs = pg.evaluate("""() => Array.from(document.querySelectorAll('.md-wrap img')).map(i => ({
        src: i.getAttribute('src'), w: i.naturalWidth, h: i.naturalHeight }))""")
    check(len(imgs) == 3, '%s: 카탈로그 사진이 3장이 아닙니다 (%s)' % (tag, len(imgs)))
    for im in imgs:
        check(im['w'] > 100 and im['h'] > 100, '%s: 사진이 로드되지 않았습니다 — %s (%sx%s)' % (tag, im['src'], im['w'], im['h']))
    # 단가표 값 확인
    pt = pg.evaluate("""() => Array.from(document.querySelectorAll('.md-ptable tbody tr')).map(function (tr) {
        return Array.from(tr.querySelectorAll('td')).map(td => (td.textContent || '').replace(/\\s+/g, ' ').trim()); })""")
    check(len(pt) == 3, '%s: 단가표가 3줄이 아닙니다 (%s)' % (tag, len(pt)))
    if len(pt) == 3:
        check('28,000' in pt[0][1] and '14,000' in pt[0][2], '%s: 기본 단가 줄이 틀립니다 — %s' % (tag, pt[0]))
        check('20,000' in pt[1][1] and '10,000' in pt[1][2], '%s: 50개 이상 줄이 틀립니다 — %s' % (tag, pt[1]))
        check('18,000' in pt[2][1] and '9,000' in pt[2][2], '%s: 100개 이상 줄이 틀립니다 — %s' % (tag, pt[2]))


def vat_checks(pg):
    # ① 매출 등록란 — 리볼라인 1박스(28,000) / 수량 1
    a = pg.evaluate("""() => {
      switchMenu('order');
      applyProductToForm(STATE.products[0]);
      const num = (id) => Number(document.getElementById(id).value);
      return { total: num('tx-total'), supply: num('tx-supply'), vat: num('tx-vat'), price: num('tx-price') };
    }""")
    check(a['total'] == 28000, '주문 등록란: 합계가 28,000이 아닙니다 (%s)' % a['total'])
    check(a['supply'] == 25455, '주문 등록란: 공급가액이 25,455가 아닙니다 (%s)' % a['supply'])
    check(a['vat'] == 2545, '주문 등록란: 부가세가 2,545가 아닙니다 (%s)' % a['vat'])
    # ② 수량 2
    b = pg.evaluate("""() => {
      document.getElementById('tx-qty').value = 2; calcSaleAmounts();
      return { total: Number(document.getElementById('tx-total').value),
               supply: Number(document.getElementById('tx-supply').value),
               vat: Number(document.getElementById('tx-vat').value) };
    }""")
    check(b['total'] == 56000, '수량 2: 합계가 56,000이 아닙니다 (%s)' % b['total'])
    check(b['supply'] == 50909, '수량 2: 공급가액이 50,909가 아닙니다 (%s)' % b['supply'])
    check(b['vat'] == 5091, '수량 2: 부가세가 5,091이 아닙니다 (%s)' % b['vat'])
    # ③ 합계를 직접 고치면 역산
    c = pg.evaluate("""() => {
      document.getElementById('tx-total').value = 28000; calcFromTotal();
      return { supply: Number(document.getElementById('tx-supply').value),
               vat: Number(document.getElementById('tx-vat').value) };
    }""")
    check(c['supply'] == 25455 and c['vat'] == 2545, '합계 역산이 틀립니다 — %s' % (c,))
    # ④ 더마샤인 3,300,000
    d = pg.evaluate("""() => {
      document.getElementById('tx-qty').value = 1;
      applyProductToForm(STATE.products[1]);
      return { total: Number(document.getElementById('tx-total').value),
               supply: Number(document.getElementById('tx-supply').value),
               vat: Number(document.getElementById('tx-vat').value) };
    }""")
    check(d['total'] == 3300000, '더마샤인: 합계가 3,300,000이 아닙니다 (%s)' % d['total'])
    check(d['supply'] == 3000000, '더마샤인: 공급가액이 3,000,000이 아닙니다 (%s)' % d['supply'])
    check(d['vat'] == 300000, '더마샤인: 부가세가 300,000이 아닙니다 (%s)' % d['vat'])
    # ⑤ 셋팅에서 담은 품목(예전에 부가세가 한 번 더 붙던 곳)
    e = pg.evaluate("""() => {
      STATE.pendingOrderProducts = [{ 제품명: '(필러)리볼라인 L', 기준단가: 28000, 수량: 2, 급여구분: '비급여' }];
      const a = pendingOrderRowAmount_(STATE.pendingOrderProducts[0]);
      renderActiveMenu();
      const card = document.getElementById('pending-order-card');
      const txt = card ? card.innerText.replace(/\\s+/g, ' ') : '';
      return { 합계: a.합계, 공급가액: a.공급가액, 부가세: a.부가세, txt: txt };
    }""")
    check(e['합계'] == 56000, '담은 품목: 합계가 56,000이 아닙니다 (%s)' % e['합계'])
    check(e['공급가액'] == 50909 and e['부가세'] == 5091, '담은 품목: 역산이 틀립니다 — %s' % (e,))
    check('부가세 포함' in e['txt'], '담은 품목 카드에 «부가세 포함» 안내가 없습니다')
    # ⑥ 라벨 확인 (단가 칸·합계 칸)
    labels = pg.evaluate("""() => Array.from(document.querySelectorAll('.form-group label')).map(l => (l.textContent || '').trim())""")
    check(any('단가 (부가세 포함)' in l for l in labels), '단가 칸 라벨이 «단가 (부가세 포함)»이 아닙니다 — %s' % labels)
    check(any('합계금액 (부가세 포함)' in l for l in labels), '합계금액 칸 라벨이 «부가세 포함»이 아닙니다')


def run(browser, w, h, tag, dsf, shot_name, shots):
    pg, errs = boot(browser, w, h, dsf)
    pg.evaluate("(async () => { switchMenu('meddev'); await new Promise(r => setTimeout(r, 500)); })()")
    pg.wait_for_timeout(600)
    check(pg.evaluate("() => STATE.activeMenu") == 'meddev', '%s: 의료기기 · 필러로 들어가지 않았습니다' % tag)

    nav = pg.evaluate(NAV)
    check(any('의료기기 · 필러' in t for t in nav['side']), '%s: 사이드바에 «의료기기 · 필러»가 없습니다 — %s' % (tag, nav['side'][:20]))
    check(any('의료기기' in t for t in nav['pills']), '%s: 상단 알약 탭에 «의료기기 · 필러»가 없습니다 — %s' % (tag, nav['pills']))
    if w <= 768:
        check(len(nav['mob']) == 6, '%s: 폰 하단 바가 6칸이 아닙니다 (%s)' % (tag, len(nav['mob'])))
        clipped = [m for m in nav['mob'] if m['sw'] > m['cw'] + 1]
        check(not clipped, '%s: 폰 하단 바 글자가 잘립니다 — %s' % (tag, clipped))
        check(all(m['w'] >= 50 for m in nav['mob']), '%s: 폰 하단 바 칸이 너무 좁습니다 — %s' % (tag, [m['w'] for m in nav['mob']]))

    content_checks(pg, tag)
    m = pg.evaluate(MEASURE)
    check(m['doc'] <= m['win'] + 2, '%s: 문서 가로 스크롤 (doc=%s win=%s)' % (tag, m['doc'], m['win']))
    check(m['nOver'] == 0, '%s: 화면 밖으로 나간 요소 %s' % (tag, m['over'][:4]))
    bad = [x for x in m['wraps'] if x['sw'] > x['cw'] + 1]
    check(not bad, '%s: 표 안쪽 가로 스크롤 %s' % (tag, bad[:2]))

    if shots:
        pg.screenshot(path=str(SHOTS / shot_name), full_page=True)

    vat_checks(pg)
    check(not errs, '%s: 페이지 오류 — %s' % (tag, errs[:3]))
    pg.close()


def main():
    shots = '--shots' in sys.argv
    if shots:
        SHOTS.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        br = p.chromium.launch()
        run(br, 390, 844, '폰(390)', 2, 'CRM-v1.52-의료기기필러-폰390.png', shots)
        run(br, 1280, 900, 'PC(1280)', 1, 'CRM-v1.52-의료기기필러-PC1280.png', shots)
        br.close()
    print('검증 %d항목 / 실패 %d' % (checks, len(fails)))
    for f in fails:
        print('  ✗', f)
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
