#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
v1.59 검증 — ① 낱개 단가 병기 «(1바이알 7,800원)» ② 페이서·팜서스 어느 탭에서든 ⚖️ 단가 비교 동시 표시
              ③ 제약사(실제 제조사) + 도매상(페이서써플라이·팜서스) 구분 ④ 📦 제품마스터 페이서+팜서스 동시 검색
              ⑤ 도매 원가·이익률 로그인 담당자 전체 공개(비회원·원장님 출력 제외)

로컬 파일(기본) 또는 라이브 배포본(--live)을 폰390·PC1280에서 열어 확인합니다.

사용: python3 tools/verify_live_v159.py            (로컬 index.html)
      python3 tools/verify_live_v159.py --live --shots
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


PRODUCTS = """
[
  { 보험코드: '647202372', 제품명: '코러스세프트리악손나트륨주/1g', 규격: '10V', 기준단가: 78000, 수수료율: 72,
    급여구분: '급여', 시장가: '', 성분명: '세프트리악손나트륨', 성분키: 'ceftriaxone',
    제약사: '한국코러스', 원가: 21840 },
  { 보험코드: '642100120', 제품명: '아다셀주50A', 규격: '50A', 기준단가: 55000, 수수료율: 70,
    급여구분: '급여', 시장가: '', 성분명: '티옥트산', 성분키: 'thioctic',
    제약사: '대웅제약', 원가: 30000 },
  { 보험코드: '650000001', 제품명: '리볼라인200', 규격: '1박스(2시린지) / 낱개(1시린지)', 기준단가: 0, 수수료율: 55,
    급여구분: '비급여', 시장가: 28000, 성분명: '히알루로니다제', 성분키: 'hyaluronidase',
    제약사: '휴메딕스', 원가: 14000 },
  { 보험코드: '651000002', 제품명: '필로드주5PFS', 규격: '5PFS', 기준단가: 0, 수수료율: 60,
    급여구분: '비급여', 시장가: 100000, 성분명: '폴리뉴클레오티드', 성분키: 'pn',
    제약사: '파마리서치', 원가: 60000 },
  { 보험코드: '652100111', 제품명: '본큐어주20ml', 규격: '1V', 기준단가: 13000, 수수료율: 60,
    급여구분: '급여', 시장가: '', 성분명: '이노시톨', 성분키: 'inositol',
    제약사: '대한약품', 원가: 11000 },
  { 보험코드: '678901282', 제품명: '프리브로펜주208ml(백)', 규격: '1백(1bx=20백)', 기준단가: 0, 수수료율: 71,
    급여구분: '비급여', 시장가: 25000, 성분명: '이부프로펜', 성분키: 'ibuprofen',
    제약사: '중외제약', 원가: 7260 }
]
"""

INJ_DATA = """
{
  mode: 'maxrate',
  summary: { 추천품목수: 3, 카테고리수: 2, 평균수수료율: 70, 수수료액합계: 120000, 후보수: 3, 급여수: 1, 비급여수: 2, 평균약가: 60000 },
  picks: [
    { 보험코드: '647202372', 품목명: '코러스세프트리악손나트륨주/1g', 규격: '10V', 약가: 78000, 수수료율: 72, 급여구분: '급여', 카테고리: '항생제', 성분: 'Ceftriaxone Sodium 1g', 수수료액: 56160 },
    { 보험코드: '651000002', 품목명: '필로드주5PFS', 규격: '5PFS', 약가: 100000, 수수료율: 60, 급여구분: '비급여', 카테고리: '미용', 성분: 'Polynucleotide', 수수료액: 60000 },
    { 보험코드: '652100111', 품목명: '본큐어주20ml', 규격: '1V', 약가: 13000, 수수료율: 60, 급여구분: '급여', 카테고리: '영양', 성분: 'Inositol 1g', 수수료액: 7800 }
  ],
  items: [
    { 성분명: 'Ceftriaxone Sodium', 카테고리: '항생제', 최고수수료율: 72,
      제품: [ { 보험코드: '647202372', 품목명: '코러스세프트리악손나트륨주/1g', 규격: '10V', 약가: 78000, 수수료율: 72, 급여구분: '급여' } ] }
  ],
  stats: { 전체: 3, 급여: 1, 비급여: 2, 성분수: 1, 카테고리수: 2 },
  categories: [ { 카테고리: '항생제', 개수: 1 } ]
}
"""

DRUG_RES = """
{
  query: '세프트리악손', total: 1,
  groups: [ { 성분명: 'Ceftriaxone Sodium', 성분한글: '세프트리악손', key: 'ceftriaxone', 분류: '항생제',
    items: [ { 보험코드: '647202372', 품목명: '코러스세프트리악손나트륨주/1g', 규격: '10V', 약가: 78000, 수수료율: 72,
               급여구분: '급여', 표: '수액·주사', 제약사: '한국코러스' } ] } ],
  similar: []
}
"""

# 서버 v1.47 — 제약사=실제 제조사, 도매상=팜서스
FARM_RES = """
  { query: '%s', total: 1, all: 1399,
    products: [
      { 제약사: '한화제약', 도매상: '팜서스', 제품명: '뮤테란주사3ml', 성분명: '아세틸시스테인',
        성분키: 'acetylcysteine', 규격: '10A', 자료: '팜서스 주사제리스트 26.11 / 급여',
        tiers: [ { 제약사: '한화제약', 도매상: '팜서스', 구분: '급여 주사제', 제품명: '뮤테란주사3ml', 성분명: '아세틸시스테인',
                   성분키: 'acetylcysteine', 규격: '10A', 수량조건: '1박스', 할인율: '0.10',
                   단가: 5274, 낱개가: 527, 자료: '팜서스 주사제리스트 26.11 / 급여', 비고: '' } ] },
      { 제약사: '한국코러스', 도매상: '팜서스', 제품명: '국제세프트리악손나트륨주1g', 성분명: 'Ceftriaxone Sodium 1g',
        성분키: 'ceftriaxone', 규격: '10V', 자료: '팜서스 주사제리스트 26.11 / 급여',
        tiers: [ { 제약사: '한국코러스', 도매상: '팜서스', 구분: '급여 주사제', 제품명: '국제세프트리악손나트륨주1g', 성분명: 'Ceftriaxone Sodium 1g',
                   성분키: 'ceftriaxone', 규격: '10V', 수량조건: '1박스', 할인율: '0.45',
                   단가: 39000, 낱개가: 3900, 자료: '팜서스 주사제리스트 26.11 / 급여', 비고: '' } ] },
      { 제약사: '휴온스', 도매상: '휴온스', 제품명: '비비에스주사(마늘주사)', 성분명: '푸르설티아민',
        성분키: 'fursultiamine', 규격: '10ml*25amp', 자료: '휴온스 비급여 주사제 (vat 포함) 2026-06-01 개정',
        tiers: [ { 제약사: '휴온스', 도매상: '휴온스', 구분: '자사 비급여', 제품명: '비비에스주사(마늘주사)', 성분명: '푸르설티아민',
                   성분키: 'fursultiamine', 규격: '10ml*25amp', 수량조건: '1갑 이상', 할인율: '-',
                   단가: 110000, 낱개가: 4400, 자료: '휴온스 비급여 주사제 (vat 포함) 2026-06-01 개정', 비고: '' } ] }
    ] }
""" 

# 서버 v1.46 (도매상 열 없음) — 제약사는 이미 실제 제조사, 자료 문구로 팜서스 판별
FARM_RES_LEGACY = """
  { query: '%s', total: 1, all: 1399,
    products: [
      { 제약사: '한화제약', 제품명: '뮤테란주사3ml', 성분명: '아세틸시스테인',
        성분키: 'acetylcysteine', 규격: '10A', 자료: '팜서스 주사제리스트 26.11 / 급여',
        tiers: [ { 제약사: '한화제약', 구분: '급여 주사제', 제품명: '뮤테란주사3ml', 성분명: '아세틸시스테인',
                   성분키: 'acetylcysteine', 규격: '10A', 수량조건: '1박스', 할인율: '0.10',
                   단가: 5274, 낱개가: 527, 자료: '팜서스 주사제리스트 26.11 / 급여', 비고: '' } ] }
    ] }
"""


def mock_js(is_master, with_cost=True, legacy=False, guest=False):
    products = PRODUCTS
    if not with_cost:
        for c in (21840, 30000, 14000, 60000, 11000, 7260):
            products = products.replace(', 원가: %d ' % c, ' ')
    farm = FARM_RES_LEGACY if legacy else FARM_RES
    js = """
(() => {
  const FARM = """ + (farm % '') + """;
  window.runServer = function (fn, args) {
    if (fn === 'searchThirdPartyPrices') {
      const q = String((args && args[0]) || '');
      const res = JSON.parse(JSON.stringify(FARM));
      res.query = q;
      if (q && q.indexOf('세프트리악손') === -1 && q.indexOf('뮤테란') === -1) { res.products = []; res.total = 0; }
      return Promise.resolve(res);
    }
    if (fn === 'searchProductsV14') return Promise.resolve(""" + DRUG_RES + """);
    return Promise.resolve(null);
  };
  const PRODUCTS = """ + products + """;
  STATE.user = __USER__;
  STATE.isMaster = %s; STATE.authToken = 'test-token'; STATE.guestMode = %s;
  STATE.settings = { '회사명': '수메디팜', '담당자명': '최충의', '부가세율': '10' };
  STATE.clients = [];
  STATE.products = PRODUCTS;
  STATE.drugScope = '주사·수액'; STATE.drugSrc = 'all'; STATE.drugQuery = '';
  STATE.farmData = null; STATE.farmQuery = '';
  STATE.pmFarm = null; STATE.pmFarmQuery = '';
  STATE.productQuery = ''; STATE.productFilter = '';
  document.getElementById('login-overlay').classList.add('hidden');
  document.getElementById('setup-overlay').classList.add('hidden');
  updateUserUi(); buildNavMenus();
  return true;
})()
""" % ('true' if is_master else 'false', 'true' if guest else 'false')
    user = 'null' if guest else ("{ 아이디: '%s', 담당자명: '최충의', 권한: '%s' }" % ('master' if is_master else 'choi', 'MASTER' if is_master else 'STAFF'))
    return js.replace('__USER__', user)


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


def run_unit_parser(pg, tag):
    cases = [
        ('10V', 10, '바이알'), ('50A', 50, '앰플'), ('10A', 10, '앰플'),
        ('10PFS', 10, '시린지'), ('4PFS', 4, '시린지'), ('5PFS', 5, '시린지'),
        ('1g/10V', 10, '바이알'), ('20ml/50A[PP]', 50, '앰플'),
        ('1박스(2시린지) / 낱개(1시린지)', 2, '시린지'),
        ('1V', 1, ''), ('1EA', 1, ''), ('1병(1bx=10병)', 1, ''), ('1백(1bx=20백)', 1, ''),
    ]
    got = pg.evaluate("(specs) => specs.map(s => packUnitOf_(s))", [c[0] for c in cases])
    for (spec, qty, unit), g in zip(cases, got):
        check(g['qty'] == qty and g['unit'] == unit,
              '%s: 규격 %r 파싱이 %s/%s (기대 %s/%s)' % (tag, spec, g['qty'], g['unit'], qty, unit))
    check(pg.evaluate("() => packUnitPriceText_(78000, '10V')") == '1바이알 7,800원', '%s: 10V·78,000원 낱개 금액' % tag)
    check(pg.evaluate("() => packUnitPriceText_(55000, '50A')") == '1앰플 1,100원', '%s: 50A·55,000원 낱개 금액' % tag)
    check(pg.evaluate("() => packUnitPriceText_(100000, '5PFS')") == '1시린지 20,000원', '%s: 5PFS·100,000원 낱개 금액' % tag)
    check(pg.evaluate("() => packUnitPriceText_(13000, '1V')") == '', '%s: 1개짜리 규격(1V) 낱개 표기' % tag)


def run_drug(pg, tag, shots, master=True):
    pg.evaluate("() => { switchMenu('drug'); }")
    pg.wait_for_timeout(500)

    # ① 💠 페이서써플라이 — 낱개 표기 + 도매상
    pg.evaluate("() => { setDrugSrc('faicer'); searchDrugProducts(''); }")
    pg.wait_for_timeout(700)
    our = text_of(pg, '#drug-src')
    check('78,000원' in our and '(1바이알 7,800원)' in our, '%s: 페이서 «78,000원 (1바이알 7,800원)» 없음 (%s)' % (tag, our[:400]))
    check('(1앰플 1,100원)' in our, '%s: 페이서 50A «(1앰플 1,100원)» 없음 (%s)' % (tag, our[:400]))
    check('(1시린지 20,000원)' in our, '%s: 페이서 5PFS «(1시린지 20,000원)» 없음 (%s)' % (tag, our[:400]))
    check('(1시린지 14,000원)' in our, '%s: 페이서 1박스(2시린지) «(1시린지 14,000원)» 없음 (%s)' % (tag, our[:400]))
    check('페이서써플라이' in our, '%s: 페이서 탭에 도매상 «페이서써플라이» 표기 없음 (%s)' % (tag, our[:400]))
    if master:
        check('이익률' in our, '%s: 페이서 탭에 급여 이익률 없음 (%s)' % (tag, our[:400]))
    if shots:
        pg.screenshot(path=str(SHOTS / ('CRM-v1.59-페이서-낱개단가-' + tag + '.png')), full_page=True)

    # ①-b 페이서 탭에서 검색 → ⚖️ 단가 비교 함께
    pg.evaluate("() => { searchDrugProducts('세프트리악손'); }")
    pg.wait_for_timeout(1000)
    cmp_in = text_of(pg, '#drug-src-cmp')
    check('페이서 · 팜서스 단가 비교' in cmp_in, '%s: 페이서 탭 아래 비교 블록 없음 (%s)' % (tag, cmp_in[:300]))
    check('1바이알 7,800원' in cmp_in and '1바이알 3,900원' in cmp_in,
          '%s: 페이서 탭 비교에 양쪽 낱개 단가 없음 (%s)' % (tag, cmp_in[:400]))
    check('한국코러스' in cmp_in, '%s: 비교 카드에 우리 제약사(한국코러스) 없음 (%s)' % (tag, cmp_in[:400]))
    if shots:
        pg.screenshot(path=str(SHOTS / ('CRM-v1.59-페이서-비교함께-' + tag + '.png')), full_page=True)

    # ② 🏭 팜서스 — 제약사(실제 제조사) + 도매상 배지 + 낱개
    pg.evaluate("() => { setDrugSrc('farm'); searchDrugProducts('뮤테란'); }")
    pg.wait_for_timeout(1000)
    farm = text_of(pg, '#drug-src')
    check('한화제약' in farm, '%s: 팜서스 목록에 실제 제조사 «한화제약»이 없습니다 (%s)' % (tag, farm[:400]))
    check('팜서스' in farm, '%s: 팜서스 목록에 도매상 배지가 없습니다 (%s)' % (tag, farm[:300]))
    check('1앰플 527원' in farm, '%s: 팜서스 목록에 «1앰플 527원»이 없습니다 (%s)' % (tag, farm[:400]))
    check('휴온스' not in farm, '%s: 팜서스 탭에 휴온스 행이 섞였습니다 (%s)' % (tag, farm[:300]))
    cmp_farm = text_of(pg, '#drug-src-cmp')
    check('페이서 · 팜서스 단가 비교' in cmp_farm, '%s: 팜서스 탭 아래 비교 블록 없음 (%s)' % (tag, cmp_farm[:300]))
    if shots:
        pg.screenshot(path=str(SHOTS / ('CRM-v1.59-팜서스-제약사도매상-' + tag + '.png')), full_page=True)

    # ③ ⚖️ 단가 비교 탭
    pg.evaluate("() => { setDrugSrc('compare'); searchDrugProducts('세프트리악손'); }")
    pg.wait_for_timeout(900)
    cmp_text = text_of(pg, '#drug-src')
    check('1바이알 7,800원' in cmp_text, '%s: 비교 탭 우리 줄 낱개 없음 (%s)' % (tag, cmp_text[:300]))
    check('1바이알 3,900원' in cmp_text, '%s: 비교 탭 팜서스 줄 낱개 없음 (%s)' % (tag, cmp_text[:300]))
    check('한국코러스' in cmp_text, '%s: 비교 탭 제약사 없음 (%s)' % (tag, cmp_text[:300]))

    # ④ 🔎 성분·금기
    pg.evaluate("() => { setDrugSrc('all'); searchDrugProducts('세프트리악손'); }")
    pg.wait_for_timeout(900)
    res = text_of(pg, '#drug-result')
    check('(1바이알 7,800원)' in res, '%s: 성분·금기結果 낱개 없음 (%s)' % (tag, res[:400]))
    check('페이서써플라이' in res, '%s: 성분·금기 결과에 도매상 없음 (%s)' % (tag, res[:400]))


def run(browser, base, w, h, tag, dsf, shots):
    pg = browser.new_page(viewport={'width': w, 'height': h}, device_scale_factor=dsf)
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(base, wait_until='load')
    pg.wait_for_timeout(1200)

    ver = pg.evaluate("() => (typeof APP_VERSION === 'string' ? APP_VERSION : '')")
    check(ver == 'v1.59', '%s: APP_VERSION이 v1.59가 아닙니다 (%s)' % (tag, ver))
    chip = pg.evaluate("() => { const c = document.querySelector('.mobile-header .ver-chip, .ver-chip'); return c ? c.innerText.trim() : ''; }")
    check(chip == 'v1.59', '%s: 화면 버전 칩이 v1.59가 아닙니다 (%s)' % (tag, chip))

    run_unit_parser(pg, tag)

    # ── MASTER
    pg.evaluate(mock_js(True))
    run_drug(pg, tag, shots, master=True)

    m = pg.evaluate(MEASURE)
    check(m['doc'] <= m['win'] + 2, '%s: 가로 스크롤 (doc=%s win=%s)' % (tag, m['doc'], m['win']))
    check(m['nOver'] == 0, '%s: 화면 밖 요소 — %s' % (tag, m['over']))

    # ⑤ 💉 주사 셋팅 — 낱개 + 도매상 + 원가
    pg.evaluate("""() => {
      STATE.injData = """ + INJ_DATA + """;
      STATE.injSelected = {}; STATE.injMode = 'maxrate'; STATE.injLimit = 20; STATE.injProtoQuery = '';
      document.getElementById('main-content').innerHTML = renderInjectPanelHtml_();
      renderInjectRecommend(); renderInjectBody();
    }""")
    pg.wait_for_timeout(500)
    rec = text_of(pg, '#inj-recommend')
    check('(1바이알 7,800원)' in rec, '%s: 주사 셋팅 추천 낱개 없음 (%s)' % (tag, rec[:400]))
    check('페이서써플라이' in rec, '%s: 주사 셋팅에 도매상 없음 (%s)' % (tag, rec[:400]))
    check('/ 21,840원' in rec, '%s: MASTER 주사 셋팅에 원가 슬래시 없음 (%s)' % (tag, rec[:400]))
    if shots:
        pg.screenshot(path=str(SHOTS / ('CRM-v1.59-주사셋팅-' + tag + '.png')), full_page=True)

    # ⑥ 📦 제품마스터 — 도매상 열 + 페이서+팜서스 동시 검색  (📦 제품마스터 = 💰 회전일·가격 탭의 «products»)
    pg.evaluate("() => { STATE.turnoverSubtab = 'products'; switchMenu('price'); }")
    pg.wait_for_timeout(700)
    pm = text_of(pg, '#main-content')
    check('(1바이알 7,800원)' in pm, '%s: 제품마스터 낱개 없음 (%s)' % (tag, pm[:400]))
    check('페이서써플라이' in pm, '%s: 제품마스터 도매상 없음 (%s)' % (tag, pm[:400]))
    pm_head = pg.evaluate("() => { const t = document.querySelector('#pm-table thead'); return t ? t.innerText.replace(/\\s+/g, ' ') : ''; }")
    check('도매상' in pm_head, '%s: 제품마스터 «도매상» 열 없음 (%s)' % (tag, pm_head[:200]))
    # 검색어 입력 → 팜서스 동시 검색
    pg.evaluate("""() => {
      const el = document.getElementById('pm-search');
      if (el) { el.value = '뮤테란'; }
      applyProductFilter();
    }""")
    pg.wait_for_timeout(1200)
    farmbox = text_of(pg, '#pm-farm')
    check('팜서스 (동시 검색)' in farmbox, '%s: 제품마스터 검색에 팜서스 동시 검색 블록 없음 (%s)' % (tag, farmbox[:300]))
    check('뮤테란주사3ml' in farmbox, '%s: 제품마스터 동시 검색에 팜서스 품목 없음 (%s)' % (tag, farmbox[:300]))
    check('한화제약' in farmbox, '%s: 동시 검색에 실제 제조사 없음 (%s)' % (tag, farmbox[:300]))
    check('(1앰플 527원)' in farmbox, '%s: 동시 검색에 «(1앰플 527원)» 없음 (%s)' % (tag, farmbox[:400]))
    if shots:
        pg.screenshot(path=str(SHOTS / ('CRM-v1.59-제품마스터-동시검색-' + tag + '.png')), full_page=True)

    m2 = pg.evaluate(MEASURE)
    check(m2['doc'] <= m2['win'] + 2, '%s(제품마스터): 가로 스크롤 (doc=%s win=%s)' % (tag, m2['doc'], m2['win']))

    # ⑥-b 💰 타사단가표 — 제약사(실제 제조사) + 도매상 배지
    pg.evaluate("(txt) => { const farm = eval('(' + txt + ')'); STATE.tpData = { total: 3, all: 1399, products: farm.products }; STATE.tpGroups = null; STATE.tpError = ''; STATE.turnoverSubtab = 'tp'; switchMenu('price'); }", FARM_RES % '')
    pg.wait_for_timeout(900)
    tp = text_of(pg, '#main-content')
    check('한국코러스' in tp or '한화제약' in tp, '%s: 타사단가표에 실제 제조사가 없습니다 (%s)' % (tag, tp[:400]))
    check('팜서스' in tp, '%s: 타사단가표에 도매상 «팜서스» 표기가 없습니다 (%s)' % (tag, tp[:400]))
    tp_hit = pg.evaluate("() => { const b = document.querySelector('.tp-group[data-pcount]'); return b ? b.innerText.replace(/\\s+/g, ' ').slice(0, 300) : ''; }")
    check(('한국코러스' in tp_hit or '한화제약' in tp_hit) and '팜서스' in tp_hit,
          '%s: 타사단가표 묶음에 제약사·도매상이 함께 나오지 않습니다 (%s)' % (tag, tp_hit[:300]))

    # ⑦ STAFF — 원가·이익률 똑같이 보임 / 비회원·원장님 출력은 제외
    pg.evaluate(mock_js(False))
    pg.evaluate("() => { switchMenu('drug'); }")
    pg.wait_for_timeout(400)
    pg.evaluate("() => { setDrugSrc('faicer'); searchDrugProducts(''); }")
    pg.wait_for_timeout(700)
    staff = text_of(pg, '#drug-src')
    check('/ 21,840원' in staff, '%s: STAFF 페이서 탭에 원가 슬래시가 없습니다 (%s)' % (tag, staff[:400]))
    check('이익률' in staff, '%s: STAFF 페이서 탭에 이익률이 없습니다 (%s)' % (tag, staff[:400]))
    pg.evaluate("() => { STATE.turnoverSubtab = 'products'; switchMenu('price'); }")
    pg.wait_for_timeout(700)
    staff_pm = text_of(pg, '#main-content')
    check('/ 21,840원' in staff_pm, '%s: STAFF 제품마스터에 원가가 없습니다 (%s)' % (tag, staff_pm[:400]))

    # 비회원(게스트) — 원가 없음
    pg.evaluate(mock_js(False, guest=True))
    pg.evaluate("() => { STATE.turnoverSubtab = 'products'; switchMenu('price'); }")
    pg.wait_for_timeout(700)
    guest_pm = text_of(pg, '#main-content')
    check('21,840' not in guest_pm, '%s: 비회원 화면에 원가가 보입니다 (%s)' % (tag, guest_pm[:400]))
    check(pg.evaluate("() => (typeof productCostOf_ === 'function' ? productCostOf_(STATE.products[0]) : 0)") == 0,
          '%s: 비회원 상태에서 productCostOf_ 가 0을 돌려주지 않습니다' % tag)

    # 원장님 안내용 출력·카톡 카드에는 원가·낱개 표기가 섞이지 않음
    sheet = pg.evaluate("() => { try { return String(printInjectSheet.toString()); } catch (e) { return ''; } }")
    check('costSlash' not in sheet and 'unit-note' not in sheet and 'productCostOf_' not in sheet,
          '%s: printInjectSheet 에 원가·낱개 표기 코드가 섞였습니다' % tag)

    # ⑧ v1.46 서버(도매상 열 없음) — 자료 문구로 팜서스 판별
    pg.evaluate(mock_js(True, legacy=True))
    pg.evaluate("() => { switchMenu('drug'); }")
    pg.wait_for_timeout(400)
    pg.evaluate("() => { setDrugSrc('farm'); searchDrugProducts('뮤테란'); }")
    pg.wait_for_timeout(1000)
    legacy = text_of(pg, '#drug-src')
    check('뮤테란주사3ml' in legacy, '%s: v1.46 서버 모의(도매상 열 없음)에서 팜서스 목록이 비었습니다 (%s)' % (tag, legacy[:300]))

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

    sw = (LIVE + 'sw.js') if live else (base.rsplit('/index.html', 1)[0] + '/sw.js')
    try:
        import urllib.request
        body = urllib.request.urlopen(sw + '?cb=1', timeout=20).read().decode('utf-8', 'replace')
        check("const CACHE = 'soomedipharm-crm-v52'" in body, 'sw.js 캐시가 v52가 아닙니다')
    except Exception as e:
        check(False, 'sw.js 를 읽지 못했습니다 (%s)' % e)

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        run(browser, base, 390, 844, '폰390', 2, shots)
        run(browser, base, 1280, 900, 'PC1280', 1, shots)
        browser.close()

    if httpd:
        httpd.shutdown()

    print('검증 %d항목 · 실패 %d' % (checks, len(fails)))
    for f in fails:
        print('  ✗', f)
    print('✅ 모두 통과' if not fails else '❌ 실패 %d' % len(fails))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
