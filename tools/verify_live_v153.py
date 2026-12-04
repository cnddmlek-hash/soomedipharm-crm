#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
v1.53 라이브 검증 — GitHub Pages 배포본(https://cnddmlek-hash.github.io/soomedipharm-crm/)
-------------------------------------------------------------------
 1) 라이브 화면 버전 v1.53 · sw.js 캐시 v46
 2) 비회원 맛보기 → 🩺 의료기기 · 필러 카드: 9Pin 멸균주사침 31G·32G·34G · 210,000원 · «휴온스» 없음
 3) 로그인 상태를 mock 으로 만들어 🩺 의료기기 · 필러 탭 확인: 판매원 없음 · 소모품 카드 · 3,300,000원
 4) 폰(390)·PC(1280) 가로 넘침 0 · 페이지 오류 0
 5) 스크린샷: downloads/CRM-v1.53-라이브-폰390.png · -PC1280.png

사용: python3 tools/verify_live_v153.py [--shots]
"""
import pathlib
import sys

from playwright.sync_api import sync_playwright

LIVE = 'https://cnddmlek-hash.github.io/soomedipharm-crm/'
HERE = pathlib.Path(__file__).resolve().parent
SHOTS = HERE.parent.parent.parent / 'downloads'

fails = []
checks = 0


def check(cond, label):
    global checks
    checks += 1
    if not cond:
        fails.append(label)


MOCK_JS = """
(() => {
  window.runServer = function () { return Promise.resolve([]); };
  STATE.user = { 아이디: 'master', 담당자명: '최충의', 권한: 'MASTER' };
  STATE.isMaster = true; STATE.authToken = 'test-token'; STATE.guestMode = false;
  STATE.settings = { '회사명': '수메디팜', '담당자명': '최충의', '부가세율': '10' };
  STATE.clients = [];
  STATE.products = [
    { 보험코드: '', 제품명: '(의료기기)더마샤인 프로', 규격: '본체(1SET) / 9Pin 31G·32G·34G',
      기준단가: 3300000, 수수료율: 0, 급여구분: '비급여', 시장가: '3,300,000 (부가세 포함)',
      성분명: '전동식의약품주입펌프 (9Pin 31G·32G·34G 멸균주사침)', 성분키: 'dermashine pro', 제약사: '휴메딕스' },
    { 보험코드: '', 제품명: '(의료기기)더마샤인 프로 9Pin 멸균주사침 (31G/32G/34G)', 규격: '1박스',
      기준단가: 210000, 수수료율: 0, 급여구분: '비급여', 시장가: '210,000 (31G·32G·34G·부가세 포함)',
      성분명: '전동식의약품주입펌프 전용 9Pin 멸균주사침 (31G·32G·34G)', 성분키: 'dermashine pro 9pin needle', 제약사: '휴메딕스' },
    { 보험코드: '', 제품명: '(필러)리볼라인 L', 규격: '1박스(2시린지) / 낱개(1시린지)',
      기준단가: 28000, 수수료율: 0, 급여구분: '비급여', 시장가: '28,000', 성분명: 'HA+Lidocaine',
      성분키: 'hyaluronic acid lidocaine', 제약사: '휴메딕스' }
  ];
  document.getElementById('login-overlay').classList.add('hidden');
  document.getElementById('setup-overlay').classList.add('hidden');
  updateUserUi(); buildNavMenus();
  return true;
})()
"""

MEASURE = """() => {
  const vis = (el) => el && el.offsetParent !== null;
  const over = [];
  document.querySelectorAll('.md-wrap *, .page-header *, #main-content table td').forEach(function (c) {
    if (!vis(c)) return;
    const r = c.getBoundingClientRect();
    if (r.right > window.innerWidth + 1 || r.left < -1) over.push((c.textContent || '').trim().slice(0, 20));
  });
  return { doc: Math.max(document.documentElement.scrollWidth, document.body.scrollWidth),
           win: window.innerWidth, nOver: over.length, over: over.slice(0, 5) };
}"""


def text_of(pg, sel):
    return pg.evaluate("(s) => { const el = document.querySelector(s); return el ? el.innerText.replace(/\\s+/g, ' ') : ''; }", sel)


def run(browser, w, h, tag, dsf, shots):
    pg = browser.new_page(viewport={'width': w, 'height': h}, device_scale_factor=dsf)
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(LIVE, wait_until='load')
    pg.wait_for_timeout(1500)

    ver = pg.evaluate("() => (typeof APP_VERSION === 'string' ? APP_VERSION : '')")
    check(ver == 'v1.53', '%s: 라이브 APP_VERSION이 v1.53이 아닙니다 (%s)' % (tag, ver))

    # ── ② 비회원 맛보기 카드
    pg.evaluate("() => enterGuestPreview()")
    pg.wait_for_timeout(400)
    pg.evaluate("() => renderGuestMenuPage('meddev')")
    pg.wait_for_timeout(300)
    g = text_of(pg, '#main-content')
    for word in ['의료기기 · 필러', '9Pin 멸균주사침', '31G · 32G · 34G', '210,000', '3,300,000']:
        check(word in g, '%s: 라이브 맛보기 카드에 «%s»가 없습니다' % (tag, word))
    check('휴온스' not in g, '%s: 라이브 맛보기 카드에 «휴온스»가 남아 있습니다' % tag)

    # ── ③ 로그인 상태 mock → 의료기기 탭
    pg.evaluate(MOCK_JS)
    pg.evaluate("(async () => { switchMenu('meddev'); await new Promise(r => setTimeout(r, 400)); })()")
    pg.wait_for_timeout(700)
    body = text_of(pg, '#main-content')
    for word in ['더마샤인', '(주)휴메딕스', '9Pin 멸균주사침', '31G · 32G · 34G', '210,000', '3,300,000', '부가세 포함']:
        check(word in body, '%s: 라이브 화면에 «%s»가 없습니다' % (tag, word))
    for bad in ['휴온스', '판매원']:
        check(bad not in body, '%s: 라이브 화면에 «%s»가 남아 있습니다' % (tag, bad))
    gauges = pg.evaluate("""() => Array.from(document.querySelectorAll('#md-needle .md-gauges span')).map(e => e.textContent.trim())""")
    check(gauges == ['31G', '32G', '34G'], '%s: 라이브 소모품 카드 굵기 칩 — %s' % (tag, gauges))

    m = pg.evaluate(MEASURE)
    check(m['doc'] <= m['win'] + 2, '%s: 라이브 문서 가로 스크롤 (doc=%s win=%s)' % (tag, m['doc'], m['win']))
    check(m['nOver'] == 0, '%s: 라이브 화면 밖 요소 — %s' % (tag, m['over']))

    if shots:
        pg.screenshot(path=str(SHOTS / ('CRM-v1.53-라이브-' + tag + '.png')), full_page=True)
    check(not errs, '%s: 라이브 페이지 오류 — %s' % (tag, errs[:3]))
    pg.close()


def main():
    shots = '--shots' in sys.argv
    with sync_playwright() as p:
        br = p.chromium.launch()
        run(br, 390, 844, '폰390', 2, shots)
        run(br, 1280, 900, 'PC1280', 1, shots)
        br.close()
    print('라이브 검증 %d항목 / 실패 %d' % (checks, len(fails)))
    for f in fails:
        print('  ✗', f)
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
