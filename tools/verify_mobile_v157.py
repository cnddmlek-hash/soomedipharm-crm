#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
v1.57 검증 — 💉 주사 셋팅 폰 한 화면 맞춤(추천 표 → 카드형 2단 행)
-------------------------------------------------------------------
로컬 파일(기본) 또는 라이브 배포본(--live)을 폰390·폰360·PC1280에서 열어 확인합니다.

 1) 버전 v1.57 · sw.js 캐시 v50
 2) 폰(≤768px): 추천 표(.desktop-table) 숨김 · 카드(.inj-mi) 표시 · 가로 스크롤 0
 3) 카드 한 장에 체크·카테고리·품목명(전체)·성분·제약사·규격·보험코드·급여구분·약가·수수료율·수수료액·[🛒 매출]
 4) 긴 품목명·긴 성분명도 잘리지 않음(요소 scrollWidth ≤ clientWidth, 화면 밖으로 안 나감)
 5) 체크 → «선택 항목 매출 등록 (N)» 라벨 갱신 · [🛒 매출] 버튼이 그 품목 코드를 부름
 6) MASTER — 약가 옆 «/ 원가» 슬래시(7,260원) · STAFF·비회원 — 원가 없음
 7) PC1280 — 기존 9열 표 그대로(카드 숨김) · 표 10행
 8) 성분별 주사·수액 품목·프로토콜 카드도 화면 밖으로 안 나감 · 페이지 오류 0

사용: python3 tools/verify_mobile_v157.py            (로컬 index.html)
      python3 tools/verify_mobile_v157.py --live --shots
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


LONG_NAME = '(의료기기)더마샤인 프로 9Pin 멸균주사침 (31G/32G/34G)'
LONG_ING = 'Acetaminophen 325mg+Tramadol hydrochloride 37.5mg'

PICKS = """
[
 {보험코드:'647202372', 품목명:'코러스세프트리악손나트륨주/1g', 규격:'10V', 약가:78000, 수수료율:72, 급여구분:'급여', 카테고리:'항생제', 성분:'Ceftriaxone Sodium Hydrate 1g', 수수료액:56160},
 {보험코드:'678901282', 품목명:'프리브로펜주208ml(백)', 규격:'1백(1bx=20백)', 약가:25000, 수수료율:71, 급여구분:'비급여', 카테고리:'전통·소염', 성분:'Ibuprofen 400mg', 수수료액:17750},
 {보험코드:'690300460', 품목명:'본큐어주/3ml/10A', 규격:'3ml', 약가:33000, 수수료율:68, 급여구분:'비급여', 카테고리:'골다공증·근골격', 성분:'Ibandronate Sodium', 수수료액:22440},
 {보험코드:'690305011', 품목명:'삼성레보플록사신주/100ml', 규격:'100ml(1bx=10)', 약가:18000, 수수료율:66, 급여구분:'급여', 카테고리:'항생제', 성분:'Levofloxacin Hydrate', 수수료액:11880},
 {보험코드:'647203501', 품목명:'코러스세포탁심주/1g/10V', 규격:'10V', 약가:22000, 수수료율:65, 급여구분:'급여', 카테고리:'항생제', 성분:'Cefotaxime Sodium', 수수료액:14300},
 {보험코드:'640000001', 품목명:'글루타치온주600mg(백옥주사)', 규격:'1V', 약가:44000, 수수료율:75, 급여구분:'비급여', 카테고리:'백옥·미용', 성분:'Glutathione', 수수료액:33000},
 {보험코드:'640000002', 품목명:'리마프로주100ml(라임증)', 규격:'100ml', 약가:29000, 수수료율:70, 급여구분:'비급여', 카테고리:'피로·숙취·항산화', 성분:'Thioctic Acid', 수수료액:20300},
 {보험코드:'640000003', 품목명:'푸르설타민주사100mg/2ml', 규격:'2ml 10A', 약가:12000, 수수료율:62, 급여구분:'급여', 카테고리:'영양·회복', 성분:'Fursultiamine', 수수료액:7440},
 {보험코드:'640000004', 품목명:'메코발라민주500mcg', 규격:'1ml 10A', 약가:8800, 수수료율:58, 급여구분:'급여', 카테고리:'영양·회복', 성분:'Mecobalamin', 수수료액:5104},
 {보험코드:'', 품목명:'%s', 규격:'9Pin 31G·32G·34G 1박스(100개입)', 약가:210000, 수수료율:0, 급여구분:'비급여', 카테고리:'의료기기·소모품', 성분:'%s', 수수료액:0}
]
""" % (LONG_NAME, LONG_ING)

INJ_DATA = """
{ mode:'maxrate',
  summary:{추천품목수:10, 카테고리수:7, 평균수수료율:61, 수수료액합계:186374, 후보수:255, 급여수:4, 비급여수:6, 평균약가:85209},
  picks: %s,
  items:[
    {성분명:'Ceftriaxone Sodium Hydrate 1g', 카테고리:'항생제', 최고수수료율:72,
     제품:[{보험코드:'647202372', 품목명:'코러스세프트리악손나트륨주/1g', 규격:'10V', 약가:78000, 수수료율:72, 급여구분:'급여'},
           {보험코드:'647202373', 품목명:'코러스세프트리악손나트륨주/2g', 규격:'10V', 약가:96000, 수수료율:72, 급여구분:'급여'},
           {보험코드:'647202374', 품목명:'세프트리악손나트륨주(타사)', 규격:'10V', 약가:52000, 수수료율:66, 급여구분:'급여'},
           {보험코드:'647202375', 품목명:'세프트리악손나트륨주(수입)', 규격:'10V', 약가:48000, 수수료율:64, 급여구분:'급여'},
           {보험코드:'647202376', 품목명:'세프트리악손나트륨주(제네릭)', 규격:'10V', 약가:45000, 수수료율:61, 급여구분:'급여'}]},
    {성분명:'Ibuprofen 400mg', 카테고리:'전통·소염', 최고수수료율:71,
     제품:[{보험코드:'678901282', 품목명:'프리브로펜주208ml(백)', 규격:'1백(1bx=20백)', 약가:25000, 수수료율:71, 급여구분:'비급여'}]}
  ],
  itemsTotal: 255,
  categories:[{카테고리:'항생제', 개수:44}],
  filters:{} }
""" % PICKS

# STATE.products — MASTER 원가(프리브로펜 7,260원) 확인용
PRODUCTS = """
  [ { 보험코드: '647202372', 제품명: '코러스세프트리악손나트륨주/1g', 규격: '10V', 기준단가: 78000, 수수료율: 72,
      급여구분: '급여', 시장가: '', 성분명: 'Ceftriaxone Sodium Hydrate 1g', 제약사: '한국코러스', 원가: 21840 },
    { 보험코드: '678901282', 제품명: '프리브로펜주208ml(백)', 규격: '1백(1bx=20백)', 기준단가: 25000, 수수료율: 71,
      급여구분: '비급여', 시장가: 25000, 성분명: 'Ibuprofen 400mg', 제약사: '중외제약', 원가: 7260 } ]
"""

# 주사 프로토콜·배합금기·참고제품 카드 — 주사 셋팅 안의 나머지 블록(폰 390 넘침 확인)
INJ_PROTO = """
{ protocols: [
    { 분류: '백옥·미용', 케이스: '백옥 주사 (글루타치온 + 라이넥)', 참고제품: '글루타치온주600mg · 라이넥주/2ml (참고제품 예시)',
      성분: 'Glutathione+Thioctic Acid', 수액: '생리식염수 250ml', 용법: '주 1~2회 천천히 IV', 추천: '글루타치온 1200mg + 라이넥 1A',
      기대효과: '항산화·피부 톤 개선 목적의 비급여 주사 조합입니다. 환자 상태에 따라 용량을 조절합니다.',
      주의: '고용량 투여 시 드물게 알레르기·저혈압 보고가 있어 첫 투여는 천천히 관찰합니다.',
      우리제품: [ { 보험코드: '640000001', 품목명: '글루타치온주600mg(백옥주사)', 수수료율: 75 },
                 { 보험코드: '640000002', 품목명: '리마프로주100ml(라임증)', 수수료율: 70 } ],
      출처: '비급여 주사제·수액 프로토콜 PPT' },
    { 분류: '통증·해열', 케이스: '통증·발열 (프리브로펜 단독)', 참고제품: '프리브로펜주208ml(백)',
      성분: 'Ibuprofen 400mg', 수액: '단독 투여', 용법: '1일 1~2백', 추천: '프리브로펜 208ml',
      기대효과: '해열·진통 목적', 주의: '신기능 저하·위장관 출혈 위험 환자 주의',
      우리제품: [ { 보험코드: '678901282', 품목명: '프리브로펜주208ml(백)', 수수료율: 71 } ],
      출처: '실무 기준' }
  ],
  cautions: [
    { 케이스: '글루타치온 + 비타민C 고용량 혼합 금지', 주의: '같은 라인에서 혼합 투여하지 않습니다.', 출처: '비치라이트 프로토콜 PDF' },
    { 케이스: '칼슘 + 세프트리악손 혼합 금지', 주의: '세프트리악손과 칼슘 함유 수액을 같은 라인에서 섞지 않습니다.', 출처: '허가사항' }
  ],
  rules: [ { keys: ['glutathione'], with: ['ascorbic'], 케이스: '글루타치온+비타민C', 주의: '혼합 금지', 출처: '실무 기준' } ],
  cards: [ { 케이스: '백옥 주사', 참고제품: '글루타치온주 600mg', 출처: '허가사항', 기대효과: '항산화', 추천: '주 1~2회', 주의: '',
             우리제품: [ { 보험코드: '640000001', 품목명: '글루타치온주600mg(백옥주사)', 수수료율: 75 } ] } ]
}
"""


def mock_js(is_master, with_cost=True):
    products = PRODUCTS
    if not with_cost:
        products = products.replace(', 원가: 21840 ', ' ').replace(', 원가: 7260 ', ' ')
    js = """
(() => {
  window.runServer = function () { return Promise.resolve([]); };
  const PRODUCTS = __PRODUCTS__;
  STATE.user = { 아이디: '__ID__', 담당자명: '최충의', 권한: '__ROLE__' };
  STATE.isMaster = __MASTER__; STATE.authToken = 'test-token'; STATE.guestMode = false;
  STATE.settings = { '회사명': '수메디팜', '담당자명': '최충의', '부가세율': '10' };
  STATE.clients = []; STATE.products = PRODUCTS;
  document.getElementById('login-overlay').classList.add('hidden');
  document.getElementById('setup-overlay').classList.add('hidden');
  updateUserUi(); buildNavMenus();
  document.getElementById('main-content').innerHTML = renderInjectPanelHtml_();
  STATE.injData = __INJ__;
  STATE.injSelected = {}; STATE.injMode = 'maxrate'; STATE.injLimit = 20; STATE.injProtoQuery = '';
  renderInjectRecommend(); renderInjectBody();
  return true;
})()
"""
    return (js.replace('__PRODUCTS__', products)
              .replace('__INJ__', INJ_DATA)
              .replace('__ID__', 'master' if is_master else 'choi')
              .replace('__ROLE__', 'MASTER' if is_master else 'STAFF')
              .replace('__MASTER__', 'true' if is_master else 'false'))


OVERFLOW = """() => {
  const win = window.innerWidth;
  const vis = (el) => el && el.offsetParent !== null;
  const bad = [];
  document.querySelectorAll('body *').forEach(function (c) {
    if (!vis(c)) return;
    const r = c.getBoundingClientRect();
    if (r.width === 0 && r.height === 0) return;
    if (r.right > win + 1) bad.push({ tag: c.tagName.toLowerCase(), cls: (c.className || '').toString(),
                                      right: Math.round(r.right), txt: (c.innerText || '').trim().replace(/\\s+/g, ' ').slice(0, 24) });
  });
  return { win: win, doc: Math.max(document.documentElement.scrollWidth, document.body.scrollWidth),
           badCount: bad.length, bad: bad.slice(0, 6) };
}"""

LAYOUT = """() => {
  const rec = document.getElementById('inj-recommend');
  const table = rec ? rec.querySelector('.table-wrap') : null;
  const list = rec ? rec.querySelector('.inj-list') : null;
  const cards = rec ? Array.from(rec.querySelectorAll('.inj-mi')) : [];
  const tb = rec ? rec.querySelector('table') : null;
  const clipped = [];
  cards.forEach(function (card, i) {
    const name = card.querySelector('.mi-name strong');
    if (name && name.scrollWidth > name.clientWidth + 1) clipped.push(i + ':' + name.textContent.trim());
    const r = card.getBoundingClientRect(), pr = card.parentElement.getBoundingClientRect();
    if (r.right > window.innerWidth + 1) clipped.push(i + ':card-right');
    if (r.left < pr.left - 1) clipped.push(i + ':card-left');
  });
  return {
    tableVisible: table ? table.offsetParent !== null : null,
    listVisible: list ? list.offsetParent !== null : null,
    cards: cards.length,
    rows: tb ? tb.querySelectorAll('tbody tr').length : 0,
    heads: tb ? Array.from(tb.querySelectorAll('thead th')).map(th => th.innerText.trim()) : [],
    cardTexts: cards.map(c => c.innerText.replace(/\\s+/g, ' ').trim()),
    clipped: clipped
  };
}"""


def serve_local():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(PROJECT))
    httpd = socketserver.TCPServer(('127.0.0.1', 0), handler)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, 'http://127.0.0.1:%d/index.html' % port


def run_phone(browser, base, w, h, tag, shots, is_master=True):
    pg = browser.new_page(viewport={'width': w, 'height': h}, device_scale_factor=2)
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(base, wait_until='load')
    pg.wait_for_timeout(1200)

    ver = pg.evaluate("() => (typeof APP_VERSION === 'string' ? APP_VERSION : '')")
    check(ver == 'v1.57', '%s: APP_VERSION이 v1.57이 아닙니다 (%s)' % (tag, ver))
    chip = pg.evaluate("() => { const c = document.querySelector('.mobile-header .ver-chip, .ver-chip'); return c ? c.innerText.trim() : ''; }")
    check(chip == 'v1.57', '%s: 화면 버전 칩이 v1.57이 아닙니다 (%s)' % (tag, chip))

    pg.evaluate(mock_js(is_master))
    pg.wait_for_timeout(500)

    lay = pg.evaluate(LAYOUT)
    check(lay['tableVisible'] is False, '%s: 폰에서 추천 표가 아직 보입니다' % tag)
    check(lay['listVisible'] is True, '%s: 폰 카드 목록이 보이지 않습니다' % tag)
    check(lay['cards'] == 10, '%s: 카드 수가 10장이 아닙니다 (%s)' % (tag, lay['cards']))
    check(not lay['clipped'], '%s: 카드 안 글자가 잘렸습니다 — %s' % (tag, lay['clipped']))

    of = pg.evaluate(OVERFLOW)
    check(of['doc'] <= of['win'] + 2, '%s: 가로 스크롤 (doc=%s win=%s)' % (tag, of['doc'], of['win']))
    check(of['badCount'] == 0, '%s: 화면 밖 요소 %s개 — %s' % (tag, of['badCount'], of['bad']))

    # 카드 한 장에 들어가야 하는 정보 (코러스세프트리악손 = MASTER 원가 21,840원)
    c0 = lay['cardTexts'][0] if lay['cardTexts'] else ''
    for token in ('항생제', '코러스세프트리악손나트륨주/1g', 'Ceftriaxone', '급여', '78,000원', '72%',
                  '56,160원', '한국코러스', '10V', '647202372', '매출'):
        check(token in c0, '%s: 카드에 «%s»가 없습니다 (%s)' % (tag, token, c0))
    if is_master:
        check('/ 21,840원' in c0, '%s: MASTER 카드에 «/ 원가»가 없습니다 (%s)' % (tag, c0))
        c1 = lay['cardTexts'][1] if len(lay['cardTexts']) > 1 else ''
        check('/ 7,260원' in c1, '%s: MASTER 카드(프리브로펜)에 «/ 7,260원»이 없습니다 (%s)' % (tag, c1))
    else:
        joined = ' '.join(lay['cardTexts'])
        check('원가' not in joined, '%s: STAFF 카드에 «원가»가 보입니다' % tag)
        check('7,260' not in joined and '21,840' not in joined, '%s: STAFF 카드에 원가 금액이 보입니다' % tag)

    # 긴 품목명 카드 — 잘림 없이 전체가 보이는가
    longcard = [t for t in lay['cardTexts'] if '더마샤인' in t]
    check(bool(longcard), '%s: 긴 품목명 카드가 없습니다' % tag)
    if longcard:
        check(LONG_NAME in longcard[0], '%s: 긴 품목명이 잘렸습니다 (%s)' % (tag, longcard[0]))
        check('Acetaminophen' in longcard[0], '%s: 긴 성분명이 잘렸습니다 (%s)' % (tag, longcard[0]))
        check('210,000원' in longcard[0], '%s: 긴 카드에 약가가 없습니다' % tag)

    # 체크 → 라벨 갱신 · 카드 체크박스 1개
    pg.evaluate("() => { const c = document.querySelector('.inj-list .inj-mi .mi-chk'); c.click(); }")
    pg.wait_for_timeout(250)
    sel = pg.evaluate("() => ({ n: Object.keys(STATE.injSelected || {}).length, label: injBulkOrderLabel_() })")
    check(sel['n'] == 1, '%s: 카드 체크가 STATE.injSelected 에 반영되지 않았습니다 (%s)' % (tag, sel['n']))
    check('(1)' in sel['label'], '%s: «선택 항목 매출 등록 (1)» 라벨이 아닙니다 (%s)' % (tag, sel['label']))
    checked = pg.evaluate("() => document.querySelector('.inj-list .inj-mi .mi-chk').checked")
    check(checked is True, '%s: 다시 그린 뒤 카드 체크 상태가 유지되지 않았습니다' % tag)

    # 🛒 매출 버튼 — 그 품목의 보험코드를 부름
    btn = pg.evaluate("""() => {
      const b = document.querySelector('.inj-list .inj-mi .inj-cart');
      return b ? { txt: b.innerText.trim(), oc: b.getAttribute('onclick') || '' } : null;
    }""")
    check(bool(btn), '%s: 카드에 [🛒 매출] 버튼이 없습니다' % tag)
    if btn:
        check('injectSendToOrder' in btn['oc'] and '647202372' in btn['oc'],
              '%s: [🛒 매출] 버튼이 그 품목을 부르지 않습니다 (%s)' % (tag, btn['oc']))

    if shots:
        pg.screenshot(path=str(SHOTS / ('CRM-v1.57-주사셋팅-' + tag + '.png')), full_page=True)

    # 프로토콜·배합금기 · 참고제품 카드 — 주사 셋팅 안의 나머지 블록도 펼쳐서 넘침 0
    pg.evaluate("""(proto) => {
      STATE.injProto = eval('(' + proto + ')');
      STATE.injCautionsOpen = true; STATE.injProtoOpen = { '백옥·미용': true, '통증·해열': true };
      const c = document.getElementById('inj-cautions');
      if (c) c.outerHTML = injCautionsHtml_();
      renderInjectProtocols();
    }""", INJ_PROTO)
    pg.wait_for_timeout(400)
    proto_txt = pg.evaluate("() => ((document.getElementById('inj-protocol') || {}).innerText || '') + ' ' + ((document.getElementById('inj-cautions') || {}).innerText || '') + ' ' + ((document.getElementById('inj-cards') || {}).innerText || '')")
    check('글루타치온' in proto_txt, '%s: 프로토콜 카드가 비었습니다' % tag)
    check('칼슘' in proto_txt, '%s: 배합금기(주의) 카드가 비었습니다' % tag)
    check('참고제품' in proto_txt, '%s: 참고제품 카드가 비었습니다' % tag)
    ofp = pg.evaluate(OVERFLOW)
    check(ofp['badCount'] == 0, '%s: 프로토콜 펼친 뒤 화면 밖 요소 %s개 — %s' % (tag, ofp['badCount'], ofp['bad']))
    check(ofp['doc'] <= ofp['win'] + 2, '%s: 프로토콜 펼친 뒤 가로 스크롤 (doc=%s win=%s)' % (tag, ofp['doc'], ofp['win']))
    if shots:
        pg.screenshot(path=str(SHOTS / ('CRM-v1.57-주사셋팅-프로토콜-' + tag + '.png')), full_page=True)

    # [🛒 매출] 실제 클릭 — 그 품목이 주문 등록란에 채워지고 탭이 바뀌는가
    got = pg.evaluate("""() => {
      try {
        document.querySelector('.inj-list .inj-mi .inj-cart').click();
      } catch (e) { return { err: String(e) }; }
      const name = (document.getElementById('tx-prodname') || {}).value || '';
      const code = (document.getElementById('tx-inscode') || {}).value || '';
      return { code: code, name: name, tab: STATE.orderTab, menu: STATE.activeMenu };
    }""")
    check(got.get('code') == '647202372', '%s: [🛒 매출] 클릭이 품목을 담지 못했습니다 (%s)' % (tag, got))
    check(got.get('tab') == 'entry', '%s: 주문 등록 탭으로 가지 않았습니다 (%s)' % (tag, got.get('tab')))
    pg.wait_for_timeout(400)

    # 다시 주사 셋팅으로 돌아와 두 품목 체크 → «선택 항목 매출 등록» 일괄
    pg.evaluate("() => { STATE.pendingOrderProducts = []; }")
    pg.evaluate(mock_js(is_master))
    pg.wait_for_timeout(400)
    pg.evaluate("() => { document.querySelectorAll('.inj-list .inj-mi .mi-chk')[0].click(); }")
    pg.wait_for_timeout(250)
    pg.evaluate("() => { document.querySelectorAll('.inj-list .inj-mi .mi-chk')[1].click(); }")
    pg.wait_for_timeout(250)
    bulk = pg.evaluate("""() => {
      const label = (document.getElementById('inj-bulk-order') || {}).innerText || '';
      try { document.getElementById('inj-bulk-order').click(); } catch (e) { return { err: String(e), label: label }; }
      return { label: label, n: (STATE.pendingOrderProducts || []).length, tab: STATE.orderTab };
    }""")
    check('(2)' in (bulk.get('label') or ''), '%s: «선택 항목 매출 등록 (2)» 라벨이 아닙니다 (%s)' % (tag, bulk.get('label')))
    check(bulk.get('n') == 2, '%s: 선택 항목 일괄 담기가 2건이 아닙니다 (%s)' % (tag, bulk.get('n')))
    check(bulk.get('tab') == 'entry', '%s: 일괄 담기 뒤 주문 등록 탭이 아닙니다 (%s)' % (tag, bulk.get('tab')))

    # STAFF — 같은 화면 원가 없음 (데이터에 원가가 있어도)
    pg.evaluate(mock_js(False))
    pg.wait_for_timeout(400)
    staff = pg.evaluate("() => (document.getElementById('inj-recommend') || {}).innerText || ''")
    check('원가' not in staff, '%s: STAFF 주사 셋팅 화면에 «원가»가 있습니다' % tag)
    check('7,260' not in staff and '21,840' not in staff, '%s: STAFF 주사 셋팅 화면에 원가 금액이 있습니다' % tag)
    of2 = pg.evaluate(OVERFLOW)
    check(of2['doc'] <= of2['win'] + 2, '%s(STAFF): 가로 스크롤 (doc=%s win=%s)' % (tag, of2['doc'], of2['win']))

    # 비회원 맛보기 — 화면 밖 요소 0
    pg.evaluate("() => { try { enterGuestPreview(); } catch (e) {} }")
    pg.wait_for_timeout(500)
    of3 = pg.evaluate(OVERFLOW)
    check(of3['doc'] <= of3['win'] + 2, '%s(비회원): 가로 스크롤 (doc=%s win=%s)' % (tag, of3['doc'], of3['win']))

    check(not errs, '%s: 페이지 오류 — %s' % (tag, errs[:3]))
    pg.close()


def run_pc(browser, base, shots):
    tag = 'PC1280'
    pg = browser.new_page(viewport={'width': 1280, 'height': 900}, device_scale_factor=1)
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(base, wait_until='load')
    pg.wait_for_timeout(1200)
    pg.evaluate(mock_js(True))
    pg.wait_for_timeout(500)
    lay = pg.evaluate(LAYOUT)
    check(lay['tableVisible'] is True, '%s: 표가 보이지 않습니다' % tag)
    check(lay['listVisible'] is False, '%s: 데스크톱에 폰 카드가 보입니다' % tag)
    check(len(lay['heads']) == 10, '%s: 표 열이 10개가 아닙니다 — %s' % (tag, lay['heads']))
    check(lay['rows'] == 10, '%s: 표 행 수가 10이 아닙니다 (%s)' % (tag, lay['rows']))
    check('담기' in lay['heads'], '%s: 표에 «담기» 열이 없습니다' % tag)
    of = pg.evaluate(OVERFLOW)
    check(of['badCount'] == 0, '%s: 화면 밖 요소 %s개 — %s' % (tag, of['badCount'], of['bad']))
    if shots:
        pg.screenshot(path=str(SHOTS / ('CRM-v1.57-주사셋팅-PC1280.png')), full_page=True)
    check(not errs, '%s: 페이지 오류 — %s' % (tag, errs[:3]))
    pg.close()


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
            run_phone(br, base, 390, 844, '폰390', shots)
            run_phone(br, base, 360, 800, '폰360', shots)
            run_pc(br, base, shots)
            br.close()
    finally:
        if httpd:
            httpd.shutdown()

    # 서비스워커 캐시 버전
    if not live:
        sw = (PROJECT / 'sw.js').read_text(encoding='utf-8')
        check("soomedipharm-crm-v50" in sw, 'sw.js 캐시가 v50이 아닙니다')

    print('v1.57 검증(%s) %d항목 / 실패 %d' % ('라이브' if live else '로컬', checks, len(fails)))
    for f in fails:
        print('  ✗', f)
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
