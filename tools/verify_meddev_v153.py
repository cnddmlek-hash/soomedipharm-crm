#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
v1.53 검증 — 더마샤인 프로 판매원(휴온스) 표기 제거 · 9Pin 멸균주사침 31G·32G·34G + 1박스 210,000원
-------------------------------------------------------------------
index.html 을 file:// 로 열고 시트 서버(runServer)는 mock 으로 바꿔 확인합니다.

 1) 🩺 의료기기 · 필러 화면에 «휴온스»·«판매원» 표기가 없다 (제조 (주)휴메딕스만)
 2) «9Pin 멸균주사침 (31G · 32G · 34G)» 3가지 굵기 표기 + 소모품 카드 1박스 210,000원(부가세 포함)
 3) 주문 금액: 9Pin 멸균주사침 1박스 210,000 → 합계 210,000 / 공급가액 190,909 / 부가세 19,091
 4) 비회원 맛보기 카드에도 같은 품목·가격이 보이고 «휴온스»가 없다
 5) 폰(390)·PC(1280) 가로 넘침 0 · 페이지 오류 0
 6) 스크린샷: downloads/CRM-v1.53-의료기기-폰390.png · -PC1280.png · -맛보기-폰390.png

사용: python3 tools/verify_meddev_v153.py [--shots]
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
    if (fn === 'getRecentTransactions') return Promise.resolve([]);
    return Promise.resolve(null);
  };
  window.print = function () {};
  window.confirm = function () { return true; };
  STATE.user = { 아이디: 'master', 담당자명: '최충의', 권한: 'MASTER' };
  STATE.isMaster = true; STATE.authToken = 'test-token'; STATE.guestMode = false;
  STATE.settings = { '회사명': '수메디팜', '담당자명': '최충의', '부가세율': '10' };
  STATE.clients = [{ 거래처코드: 'C0001', 거래처명: '테스트의원', 원장성함: '김원장' }];
  STATE.products = [
    { 보험코드: '', 제품명: '(의료기기)더마샤인 프로', 규격: '본체(1SET) / 9Pin 31G·32G·34G',
      기준단가: 3300000, 수수료율: 0, 급여구분: '비급여',
      시장가: '3,300,000 (부가세 포함)', 성분명: '전동식의약품주입펌프 (9Pin 31G·32G·34G 멸균주사침)',
      성분키: 'dermashine pro', 제약사: '휴메딕스' },
    { 보험코드: '', 제품명: '(의료기기)더마샤인 프로 9Pin 멸균주사침 (31G/32G/34G)', 규격: '1박스',
      기준단가: 210000, 수수료율: 0, 급여구분: '비급여',
      시장가: '210,000 (31G·32G·34G·부가세 포함)',
      성분명: '전동식의약품주입펌프 전용 9Pin 멸균주사침 (31G·32G·34G)',
      성분키: 'dermashine pro 9pin needle', 제약사: '휴메딕스' },
    { 보험코드: '', 제품명: '(필러)리볼라인 L', 규격: '1박스(2시린지) / 낱개(1시린지)',
      기준단가: 28000, 수수료율: 0, 급여구분: '비급여',
      시장가: '28,000 (1박스 2시린지·부가세 포함)', 성분명: 'Cross-linked Hyaluronic Acid + Lidocaine',
      성분키: 'hyaluronic acid lidocaine', 제약사: '휴메딕스' }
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


def boot(browser, w, h, dsf=1):
    pg = browser.new_page(viewport={'width': w, 'height': h}, device_scale_factor=dsf)
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(INDEX.as_uri())
    pg.wait_for_timeout(300)
    pg.evaluate(MOCK_JS)
    return pg, errs


def text_of(pg, sel):
    return pg.evaluate("(s) => { const el = document.querySelector(s); return el ? el.innerText.replace(/\\s+/g, ' ') : ''; }", sel)


def content_checks(pg, tag):
    body = text_of(pg, '#main-content')
    for word in ['의료기기 · 필러', '더마샤인', '(주)휴메딕스',
                 '9Pin 멸균주사침', '31G · 32G · 34G', '210,000', '1박스',
                 '3,300,000', '리볼라인 컨투어-L', '리볼라인 L', '28,000',
                 '부가세 포함', '7가지 주입량', '4가지 주입모드']:
        check(word in body, '%s: 화면에 «%s»가 없습니다' % (tag, word))
    for bad in ['휴온스', '판매원', '9Pin 32G ']:
        check(bad not in body, '%s: 화면에 지워야 할 «%s»가 남아 있습니다' % (tag, bad))
    # 버전
    ver = pg.evaluate("() => APP_VERSION")
    check(ver == 'v1.53', '%s: APP_VERSION이 v1.53이 아닙니다 (%s)' % (tag, ver))
    # 소모품 카드 = 3가지 굵기 칩
    gauges = pg.evaluate("""() => Array.from(document.querySelectorAll('#md-needle .md-gauges span')).map(e => e.textContent.trim())""")
    check(gauges == ['31G', '32G', '34G'], '%s: 소모품 카드의 굵기 칩이 31G·32G·34G가 아닙니다 — %s' % (tag, gauges))
    needle_txt = text_of(pg, '#md-needle')
    check('210,000' in needle_txt and '부가세 포함' in needle_txt, '%s: 소모품 카드에 가격·부가세 안내가 없습니다 — %s' % (tag, needle_txt[:120]))
    # 의료기기 카드에 판매원 없음
    dev = text_of(pg, '#md-device')
    check('휴온스' not in dev and '판매원' not in dev, '%s: 더마샤인 카드에 판매원 표기가 남아 있습니다' % tag)
    imgs = pg.evaluate("""() => Array.from(document.querySelectorAll('.md-wrap img')).map(i => ({
        src: i.getAttribute('src'), w: i.naturalWidth, h: i.naturalHeight }))""")
    check(len(imgs) == 3, '%s: 카탈로그 사진이 3장이 아닙니다 (%s)' % (tag, len(imgs)))
    for im in imgs:
        check(im['w'] > 100 and im['h'] > 100, '%s: 사진이 로드되지 않았습니다 — %s' % (tag, im['src']))


def price_checks(pg, tag):
    a = pg.evaluate("""() => {
      switchMenu('order');
      applyProductToForm(STATE.products[1]);
      const num = (id) => Number(document.getElementById(id).value);
      return { total: num('tx-total'), supply: num('tx-supply'), vat: num('tx-vat'), price: num('tx-price') };
    }""")
    check(a['price'] == 210000, '%s: 9Pin 주사침 단가가 210,000이 아닙니다 (%s)' % (tag, a['price']))
    check(a['total'] == 210000, '%s: 9Pin 주사침 합계가 210,000이 아닙니다 (%s)' % (tag, a['total']))
    check(a['supply'] == 190909, '%s: 9Pin 주사침 공급가액이 190,909가 아닙니다 (%s)' % (tag, a['supply']))
    check(a['vat'] == 19091, '%s: 9Pin 주사침 부가세가 19,091이 아닙니다 (%s)' % (tag, a['vat']))
    b = pg.evaluate("""() => {
      document.getElementById('tx-qty').value = 2; calcSaleAmounts();
      return { total: Number(document.getElementById('tx-total').value),
               supply: Number(document.getElementById('tx-supply').value),
               vat: Number(document.getElementById('tx-vat').value) };
    }""")
    check(b['total'] == 420000, '%s: 2박스 합계가 420,000이 아닙니다 (%s)' % (tag, b['total']))
    check(b['supply'] == 381818 and b['vat'] == 38182, '%s: 2박스 역산이 틀립니다 — %s' % (tag, b))


def guest_checks(pg, tag):
    err = pg.evaluate("""() => {
      window.__gelErr = '';
      try { STATE.guestMode = true; renderGuestMenuPage('meddev'); }
      catch (e) { window.__gelErr = String(e); }
      return window.__gelErr;
    }""")
    check(not err, '%s: 비회원 맛보기 카드 렌더 오류 — %s' % (tag, err))
    body = text_of(pg, '#main-content')
    for word in ['의료기기 · 필러', '9Pin 멸균주사침', '31G · 32G · 34G', '210,000', '3,300,000', '28,000']:
        check(word in body, '%s: 맛보기 카드에 «%s»가 없습니다' % (tag, word))
    check('휴온스' not in body, '%s: 맛보기 카드에 «휴온스»가 남아 있습니다' % tag)
    m = pg.evaluate(MEASURE)
    check(m['doc'] <= m['win'] + 2, '%s(맛보기): 문서 가로 스크롤 (doc=%s win=%s)' % (tag, m['doc'], m['win']))


def run(browser, w, h, tag, dsf, shots, shot_prefix):
    pg, errs = boot(browser, w, h, dsf)
    pg.evaluate("(async () => { switchMenu('meddev'); await new Promise(r => setTimeout(r, 500)); })()")
    pg.wait_for_timeout(600)
    check(pg.evaluate("() => STATE.activeMenu") == 'meddev', '%s: 의료기기 · 필러로 들어가지 않았습니다' % tag)

    content_checks(pg, tag)
    m = pg.evaluate(MEASURE)
    check(m['doc'] <= m['win'] + 2, '%s: 문서 가로 스크롤 (doc=%s win=%s)' % (tag, m['doc'], m['win']))
    check(m['nOver'] == 0, '%s: 화면 밖으로 나간 요소 %s' % (tag, m['over'][:4]))
    bad = [x for x in m['wraps'] if x['sw'] > x['cw'] + 1]
    check(not bad, '%s: 표 안쪽 가로 스크롤 %s' % (tag, bad[:2]))
    if shots:
        pg.screenshot(path=str(SHOTS / (shot_prefix + '-의료기기-' + tag + '.png')), full_page=True)

    price_checks(pg, tag)
    guest_checks(pg, tag)
    if shots and w <= 768:
        pg.screenshot(path=str(SHOTS / (shot_prefix + '-맛보기-' + tag + '.png')), full_page=True)
    check(not errs, '%s: 페이지 오류 — %s' % (tag, errs[:3]))
    pg.close()


def main():
    shots = '--shots' in sys.argv
    if shots:
        SHOTS.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        br = p.chromium.launch()
        run(br, 390, 844, '폰390', 2, shots, 'CRM-v1.53')
        run(br, 1280, 900, 'PC1280', 1, shots, 'CRM-v1.53')
        br.close()
    print('검증 %d항목 / 실패 %d' % (checks, len(fails)))
    for f in fails:
        print('  ✗', f)
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
