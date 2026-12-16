#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v1.62 검증 — 팜서스 6개 탭(급여·비급여·기초수액제·영양수액제·의료기기·백신류) 967행 등록과
💉 주사 검색 → 🏭 팜서스 / ⚖️ 단가 비교 매칭(콘쥬란·하트만·뉴트리헥스·백신·아테본)
라이브 배포본(--live) 또는 로컬 index.html 을 실제 시트에서 읽은 데이터(fixtures/v162_data.json)로 검사합니다.

사용: python3 tools/verify_live_v162.py            (로컬)
      python3 tools/verify_live_v162.py --live --shots
"""
import functools
import http.server
import json
import pathlib
import socketserver
import sys
import threading
import urllib.request

from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).resolve().parent
PROJECT = HERE.parent
LIVE = 'https://cnddmlek-hash.github.io/soomedipharm-crm/'
SHOTS = PROJECT.parent.parent / 'downloads'
FIXTURE = HERE / 'fixtures' / 'v162_data.json'

fails = []
checks = 0


def check(cond, label):
    global checks
    checks += 1
    if not cond:
        fails.append(label)


DATA = json.loads(FIXTURE.read_text(encoding='utf-8'))
PRODUCTS_JS = json.dumps(DATA['products'], ensure_ascii=False)
TP_JS = json.dumps(DATA['thirdParty'], ensure_ascii=False)


def num(v):
    try:
        return float(str(v if v is not None else '').replace(',', '').strip() or 0)
    except ValueError:
        return 0.0


def farm_groups():
    """서버와 같은 묶음 (도매상|제약사|제품명|규격)"""
    out = {}
    for r in DATA['thirdParty']:
        if (r.get('도매상') or '') != '팜서스':
            continue
        k = '|'.join([r.get('도매상') or '', r.get('제약사') or '', r.get('제품명') or '', r.get('규격') or ''])
        out.setdefault(k, []).append(r)
    return out


FARM_GROUPS = farm_groups()


def rate(v):
    s = str(v if v is not None else '').strip()
    if not s or s == '-':
        return -1.0
    if '%' in s:
        return num(s.replace('%', ''))
    x = num(s)
    if 0 < x <= 1:
        return round(x * 1000) / 10
    return x if x > 0 else -1.0


def farm_top(n):
    rows = []
    for k, tiers in FARM_GROUPS.items():
        best = min(tiers, key=lambda t: (num(t.get('낱개가')) or num(t.get('단가'))))
        unit = num(best.get('낱개가')) or num(best.get('단가'))
        rows.append((-rate(best.get('할인율')), unit, best.get('제품명') or ''))
    rows.sort()
    names, seen = [], set()
    for _, _, nm in rows:
        if nm in seen:
            continue
        seen.add(nm)
        names.append(nm)
        if len(names) >= n:
            break
    return names


MOCK = r"""
(() => {
  window.__SERVER_MODE = 'v1.48';
  const TP = __TP__;
  const PRODUCTS = __PRODUCTS__;
  function dealerOfRow_(r) {
    if (r.도매상) return r.도매상;
    const s = String(r.자료 || '');
    if (s.indexOf('팜서스') !== -1) return '팜서스';
    return '';
  }
  function tpSearch(query, limit, dealer) {
    const q = String(query || '').trim().toLowerCase().replace(/\s+/g, '');
    const nd = String(dealer || '').trim().toLowerCase();
    const cap = Math.min(3000, Math.max(5, Number(limit) || 60));
    const hits = TP.filter(function (r) {
      if (nd && dealerOfRow_(r).toLowerCase().indexOf(nd) === -1) return false;
      if (!q) return true;
      const hay = (r.제품명 + ' ' + r.성분명 + ' ' + r.제약사 + ' ' + (r.도매상 || '')).toLowerCase().replace(/\s+/g, '');
      return hay.indexOf(q) !== -1;
    });
    const map = {}, order = [];
    hits.forEach(function (r) {
      const k = (r.도매상 || '') + '|' + r.제약사 + '|' + r.제품명 + '|' + r.규격;
      if (!map[k]) {
        map[k] = { 제약사: r.제약사, 도매상: r.도매상 || '', 제품명: r.제품명, 성분명: r.성분명, 성분키: r.성분키, 규격: r.규격, 자료: r.자료, tiers: [] };
        order.push(k);
      }
      map[k].tiers.push(r);
    });
    return Promise.resolve({ query: String(query || ''), total: hits.length,
      products: order.slice(0, cap).map(function (k) { return map[k]; }), all: TP.length });
  }
  function searchProductsV14(query, opts) {
    const q = String(query || '').trim().toLowerCase().replace(/\s+/g, '');
    const hits = PRODUCTS.filter(function (p) {
      const hay = (p.제품명 + ' ' + p.성분명 + ' ' + p.성분키 + ' ' + p.제약사 + ' ' + p.보험코드).toLowerCase().replace(/\s+/g, '');
      return q && hay.indexOf(q) !== -1;
    }).map(function (p) {
      const price = Number(p.급여구분 === '비급여' ? (String(p.시장가 || '').replace(/,/g, '') || p.기준단가) : p.기준단가) || 0;
      return { 보험코드: p.보험코드, 품목명: p.제품명, 제품명: p.제품명, 규격: p.규격, 약가: price,
        수수료율: Number(p.수수료율) || 0, 급여구분: p.급여구분, 표: '주사·수액', 제약사: p.제약사,
        성분명: p.성분명, 성분키: p.성분키 };
    });
    const groups = [], gm = {};
    hits.forEach(function (p) {
      const k = p.성분키 || ('기타:' + p.품목명);
      if (!gm[k]) { gm[k] = { key: k, 성분명: p.성분명 || '', 성분한글: '', 분류: '', items: [] }; groups.push(gm[k]); }
      if (gm[k].items.length < 8) gm[k].items.push(p);
    });
    return Promise.resolve({ query: String(query || ''), scope: (opts && opts.scope) || 'all', groups: groups, items: hits, similar: [], total: hits.length, thirdParty: [] });
  }
  window.runServer = function (fn, args) {
    args = args || [];
    if (fn === 'searchThirdPartyPrices') return tpSearch(args[0], args[1], args[2]);
    if (fn === 'searchProductsV14') return searchProductsV14(args[0], args[1]);
    return Promise.resolve(null);
  };
  STATE.user = { 아이디: 'master', 담당자명: '최충의', 권한: 'MASTER' };
  STATE.isMaster = true; STATE.authToken = 'test-token'; STATE.guestMode = false;
  STATE.settings = { '회사명': '수메디팜', '담당자명': '최충의', '부가세율': '10' };
  STATE.serverVersion = 'v1.48';
  STATE.clients = [];
  STATE.products = PRODUCTS;
  STATE.drugScope = '주사·수액'; STATE.drugSrc = 'all'; STATE.drugQuery = '';
  STATE.farmData = null; STATE.farmQuery = '';
  STATE.tpData = null; STATE.tpGroups = null; STATE.tpLoading = false; STATE.tpError = '';
  STATE.pmDealer = ''; STATE.pmFarmAll = null; STATE.pmFarmAllLoaded = false; STATE.pmFarmAllLoading = false;
  STATE.pmFarmAllError = ''; STATE.pmFarmAllProg = ''; STATE.pmFarmShow = 60;
  STATE.productQuery = ''; STATE.productFilter = '';
  STATE.turnoverSubtab = 'products';
  document.getElementById('login-overlay').classList.add('hidden');
  document.getElementById('setup-overlay').classList.add('hidden');
  updateUserUi(); buildNavMenus();
  return true;
})()
"""

MEASURE = """() => {
  const vis = (el) => el && el.offsetParent !== null;
  const inScroll = (el) => { let p = el.parentElement; while (p) { if (p.classList && (p.classList.contains('table-wrap') || p.classList.contains('mobile-cards'))) return true; p = p.parentElement; } return false; };
  const over = [];
  document.querySelectorAll('#main-content *').forEach(function (c) {
    if (!vis(c) || inScroll(c)) return;
    const r = c.getBoundingClientRect();
    if (r.right > window.innerWidth + 1 || r.left < -1) over.push((c.textContent || '').trim().slice(0, 20));
  });
  return { doc: Math.max(document.documentElement.scrollWidth, document.body.scrollWidth),
           win: window.innerWidth, nOver: over.length, over: over.slice(0, 5) };
}"""

PAIRS = """(q) => {
  const ours = (STATE.products || []).filter(function (p) { return p && (p.품목명 || p.제품명) && isrcHit_(p, q); });
  const d = STATE.farmData;
  if (!d) return null;
  const r = isrcBuildPairs_(ours, d.rows || []);
  return r.pairs.map(function (x) {
    return { our: x.our.품목명 || x.our.제품명, ourUnit: x.ourUnit, farm: x.farm.제품명, farmUnit: x.farmUnit, cheaper: x.cmp ? x.cmp.cheaper : '' };
  });
}"""


def text_of(pg, sel):
    return pg.evaluate("(s) => { const el = document.querySelector(s); return el ? el.innerText.replace(/\\s+/g, ' ') : ''; }", sel)


def open_inject(pg, src, q=''):
    pg.evaluate("""(a) => {
      STATE.drugScope = '주사·수액'; STATE.drugSrc = a.src; STATE.drugQuery = a.q;
      STATE.farmData = null; STATE.farmQuery = '';
      switchMenu('injectsearch');
    }""", {'src': src, 'q': q})
    pg.wait_for_timeout(400)
    if q:
        pg.evaluate("""(q) => { STATE.drugQuery = q; searchDrugProducts(q); }""", q)
        pg.wait_for_timeout(900)


def pairs_for(pg, q):
    open_inject(pg, 'compare', q)
    return pg.evaluate(PAIRS, q) or []


def run(pg, tag, w, h, dsf, shots):
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(BASE, wait_until='load')
    pg.wait_for_timeout(900)

    ver = pg.evaluate("() => (typeof APP_VERSION === 'string' ? APP_VERSION : '')")
    check(ver == 'v1.62', '%s: APP_VERSION %s (기대 v1.62)' % (tag, ver))
    chip = pg.evaluate("() => { const c = document.querySelector('.ver-chip'); return c ? c.innerText.trim() : ''; }")
    check(chip == 'v1.62', '%s: 화면 버전 칩 %s' % (tag, chip))

    pg.evaluate(MOCK.replace('__TP__', TP_JS).replace('__PRODUCTS__', PRODUCTS_JS))
    pg.wait_for_timeout(300)

    # ① 제품마스터 — 팜서스 967행 전체(의료기기·수액·백신 포함) 로드
    pg.evaluate("() => { STATE.turnoverSubtab = 'products'; switchMenu('price'); }")
    pg.wait_for_timeout(1500)
    check(pg.evaluate("() => STATE.pmFarmAllLoaded") is True, '%s: 제품마스터 팜서스 목록 로드 실패' % tag)
    n = pg.evaluate("() => (STATE.pmFarmAll || []).length")
    check(n == len(FARM_GROUPS), '%s: 팜서스 품목 %s (기대 %s)' % (tag, n, len(FARM_GROUPS)))
    allf = pg.evaluate("() => (STATE.pmFarmAll || []).map(p => [p.제품명, p.구분, p.할인율, p.성분키])")
    names = [x[0] for x in allf]
    for want in ['콘쥬란', '뉴트리헥스주100ml (1bx20병)', '[생물]박타PFS주(성인용)', '중외하트만용액500ml (1bx20백)']:
        check(want in names, '%s: 팜서스 목록에 %s 없음' % (tag, want))
    dev = [x for x in allf if x[0] == '콘쥬란']
    check(bool(dev) and dev[0][1] == '급여', '%s: 콘쥬란 구분이 급여가 아님 (%s)' % (tag, dev))
    check(bool(dev) and rate(dev[0][2]) == 45.0, '%s: 콘쥬란 할인율 %s (기대 45.0)' % (tag, dev and dev[0][2]))
    check(not any(str(x[1]).find('타사') != -1 for x in allf), '%s: 팜서스 목록에 «타사» 구분이 남음' % tag)
    # v1.62 — «비급여»에 «급여»가 들어 있어 모두 급여로 보이던 배지 수정 확인
    paid = pg.evaluate("""() => {
      const f = STATE.pmFarmAll || [];
      const g = (n) => { const p = f.find(x => x.제품명 === n); return p ? isrcTpPaid_(p) : null; };
      return { 콘쥬란: g('콘쥬란'), 뉴트리헥스: g('뉴트리헥스주100ml (1bx20병)'),
               테트락심: g('[생물]테트락심주'), 하트만: g('중외하트만용액500ml (1bx20백)'),
               후라바솔: g('이노엔8.5%후라바솔주 250ml (1bx20백)') };
    }""")
    check(paid.get('콘쥬란') is True, '%s: 콘쥬란 급여 판정 %s' % (tag, paid.get('콘쥬란')))
    check(paid.get('하트만') is True, '%s: 하트만 급여 판정 %s' % (tag, paid.get('하트만')))
    check(paid.get('후라바솔') is True, '%s: 후라바솔(영양수액 급여) 판정 %s' % (tag, paid.get('후라바솔')))
    check(paid.get('뉴트리헥스') is False, '%s: 뉴트리헥스 비급여 판정 %s' % (tag, paid.get('뉴트리헥스')))
    check(paid.get('테트락심') is False, '%s: 테트락심(백신 비급여) 판정 %s' % (tag, paid.get('테트락심')))

    # ①-2 제품 검색(제품마스터)에서 의료기기·수액·백신이 검색되는지
    for q, want in [('아테본', '아테본프리필드30mg'), ('뉴트리헥스', '뉴트리헥스주100ml (1bx20병)'),
                    ('콘쥬란', '콘쥬란'), ('박타', '[생물]박타PFS주(성인용)')]:
        n = pg.evaluate("""(q) => {
          STATE.productQuery = q;
          const list = pmFarmFiltered_();
          return list.map(p => p.제품명);
        }""", q)
        check(want in n, '%s: 제품 검색 «%s» 에서 팜서스 %s 안 나옴 (%s)' % (tag, q, want, n[:5]))
    pm = pg.evaluate("""() => {
      STATE.productQuery = '';
      STATE.productFilter = '급여';
      const paid = pmFarmFiltered_().map(p => p.제품명);
      STATE.productFilter = '비급여';
      const free = pmFarmFiltered_().map(p => p.제품명);
      STATE.productFilter = '';
      return { paidN: paid.length, freeN: free.length, paidHasConjuran: paid.indexOf('콘쥬란') !== -1,
               freeHasNutri: free.indexOf('뉴트리헥스주100ml (1bx20병)') !== -1, freeHasConjuran: free.indexOf('콘쥬란') !== -1 };
    }""")
    check(pm['paidHasConjuran'] and not pm['freeHasConjuran'], '%s: 제품마스터 급여/비급여 필터에 콘쥬란 분류 오류 %s' % (tag, pm))
    check(pm['freeHasNutri'], '%s: 제품마스터 비급여 필터에 뉴트리헥스 없음' % tag)
    check(pm['paidN'] + pm['freeN'] == len(FARM_GROUPS), '%s: 급여+비급여 합 %s (기대 %s)' % (tag, pm['paidN'] + pm['freeN'], len(FARM_GROUPS)))
    # 실제 검색창(#pm-search)에 «콘쥬란» 을 치면 팜서스 표가 콘쥬란만 남는지
    pg.evaluate("""() => {
      const el = document.getElementById('pm-search');
      if (!el) return;
      el.value = '콘쥬란';
      el.dispatchEvent(new Event('input', { bubbles: true }));
    }""")
    pg.wait_for_timeout(600)
    farm_rows = pg.evaluate("() => [...document.querySelectorAll('#pm-farm-table tbody tr')].map(tr => (tr.querySelector('td:nth-child(2) strong') || {}).innerText || '')")
    check(farm_rows and all('콘쥬란' in x for x in farm_rows), '%s: 제품 검색 «콘쥬란» 팜서스 표가 안 걸러짐 (%s)' % (tag, farm_rows[:4]))
    if shots and w >= 1024:
        pg.evaluate("() => { const el = document.getElementById('pm-farm'); if (el) el.scrollIntoView({block: 'start'}); }")
        pg.wait_for_timeout(400)
        pg.screenshot(path=str(SHOTS / ('CRM-v1.62-제품검색-팜서스-의료기기-%s.png' % tag)))
    pg.evaluate("""() => {
      const el = document.getElementById('pm-search');
      if (!el) return;
      el.value = '';
      el.dispatchEvent(new Event('input', { bubbles: true }));
    }""")
    pg.wait_for_timeout(300)

    # ② 🏭 팜서스 탭 — 검색 전 약가차익 높은 순 20
    open_inject(pg, 'farm')
    pg.wait_for_timeout(1600)
    rows = pg.evaluate("() => [...document.querySelectorAll('#drug-src table.isrc-farm-table tbody tr')].map(tr => (tr.querySelector('td:nth-child(2) strong') || {}).innerText || '')")
    check(len(rows) == 20, '%s: 🏭 팜서스 기본 %s행 (기대 20)' % (tag, len(rows)))
    check(rows == farm_top(20), '%s: 🏭 팜서스 약가차익 순서 불일치 (%s vs %s)' % (tag, rows[:4], farm_top(4)))
    top_txt = text_of(pg, '#drug-src')
    check('약가차익' in top_txt, '%s: 🏭 팜서스 기본 목록에 약가차익 배지 없음' % tag)
    if shots:
        pg.screenshot(path=str(SHOTS / ('CRM-v1.62-주사검색-팜서스-기본20-%s.png' % tag)))

    # ③ 콘쥬란 — 의료기기 급여가 검색·비교에 나오고 «같은 제품»끼리 붙는지
    open_inject(pg, 'farm', '콘쥬란')
    pg.wait_for_timeout(600)
    farm_txt = text_of(pg, '#drug-src')
    check('콘쥬란' in farm_txt, '%s: 콘쥬란 팜서스 검색 결과 없음' % tag)
    check('급여' in farm_txt, '%s: 콘쥬란 급여 배지 없음' % tag)
    p = pairs_for(pg, '콘쥬란')
    cj = [x for x in p if x['our'].startswith('파마리서치/콘쥬란')]
    check(bool(cj), '%s: 콘쥬란 비교 짝 없음 (%s)' % (tag, p))
    if cj:
        check(cj[0]['farm'] == '콘쥬란', '%s: 콘쥬란 짝이 다른 제품(%s)' % (tag, cj[0]['farm']))
        check(cj[0]['ourUnit'] == 63540 and cj[0]['farmUnit'] == 34947,
              '%s: 콘쥬란 낱개단가 %s/%s (기대 63540/34947)' % (tag, cj[0]['ourUnit'], cj[0]['farmUnit']))
        check(cj[0]['cheaper'] == 'tp', '%s: 콘쥬란 더 싼 쪽 표시 %s' % (tag, cj[0]['cheaper']))
    if shots:
        pg.wait_for_timeout(300)
        pg.screenshot(path=str(SHOTS / ('CRM-v1.62-콘쥬란-단가비교-%s.png' % tag)))

    # ④ 하트만 — 하트만액/하트만덱스가 섞이지 않고 각각 짝이 붙는지
    p = pairs_for(pg, '하트만')
    hm = {x['our']: x['farm'] for x in p}
    check(len([k for k in hm if '하트만' in k]) >= 4, '%s: 하트만 비교 짝 %s건 (기대 4건 이상) — %s' % (tag, len([k for k in hm if '하트만' in k]), list(hm)))
    for our, farm in hm.items():
        if '하트만덱스' in our:
            check('하트만덱스' in farm, '%s: %s 가 하트만덱스가 아닌 %s 와 붙음' % (tag, our, farm))
        elif '하트만' in our:
            check('하트만덱스' not in farm, '%s: %s 가 하트만덱스 %s 와 붙음' % (tag, our, farm))
    if shots and w >= 1024:
        open_inject(pg, 'compare', '하트만')
        pg.wait_for_timeout(900)
        pg.screenshot(path=str(SHOTS / ('CRM-v1.62-하트만-단가비교-%s.png' % tag)))

    # ④-2 보툴리눔 톡신 — 100unit ↔ 100IU 를 같은 함량으로 읽는지
    pf = {x['our']: x['farm'] for x in pairs_for(pg, '원더톡스')}
    check('(생)원더톡스주/100unit/1V' in pf, '%s: 원더톡스 100unit 짝 없음 (%s)' % (tag, pf))
    if '(생)원더톡스주/100unit/1V' in pf:
        check('원더톡스' in pf['(생)원더톡스주/100unit/1V'] and '100IU' in pf['(생)원더톡스주/100unit/1V'],
              '%s: 원더톡스 100unit 이 다른 함량(%s)과 붙음' % (tag, pf['(생)원더톡스주/100unit/1V']))

    # ⑤ 뉴트리헥스 — 영양수액제(비급여)가 우리 제품과 짝
    p = pairs_for(pg, '뉴트리헥스')
    check(len(p) >= 3, '%s: 뉴트리헥스 비교 짝 %s건 (기대 3건)' % (tag, len(p)))
    check(all(x['farm'].startswith('뉴트리헥스') for x in p), '%s: 뉴트리헥스 짝이 다른 제품 (%s)' % (tag, p))
    if shots and w >= 1024:
        pg.wait_for_timeout(200)
        pg.screenshot(path=str(SHOTS / ('CRM-v1.62-뉴트리헥스-단가비교-%s.png' % tag)))

    # ⑥ 백신 — 백신류 35행이 통째로 검색되고, 브랜드명으로 찾으면 «같은 제품»끼리 짝
    open_inject(pg, 'farm', '백신')
    pg.wait_for_timeout(700)
    vtxt = text_of(pg, '#drug-src')
    check('팜서스 주사제 3' in vtxt, '%s: 백신 검색 결과 머리 없음 (%s)' % (tag, vtxt[:120]))
    check('가다실9가' in vtxt, '%s: 백신 검색에 가다실9가 없음' % tag)
    check('인플루엔자독감백신' in vtxt or '백신' in vtxt, '%s: 백신 검색 결과 없음' % tag)
    nv = pg.evaluate("() => (STATE.farmData && (STATE.farmData.rows || []).length) || 0")
    check(nv == 32, '%s: «백신» 팜서스 검색 %s행 (기대 32 — 면역글로불린 3행 제외)' % (tag, nv))
    open_inject(pg, 'farm', '면역글로불린')
    pg.wait_for_timeout(600)
    check('하이퍼테트' in text_of(pg, '#drug-src'), '%s: «면역글로불린» 검색에 하이퍼테트 없음' % tag)
    for q, ours, farm in [('박타', '(생)박타프리필드시린지/1ml', '박타'),
                          ('가다실', '(생)가다실9프리필드/0.5ml', '가다실'),
                          ('싱그릭스', '(생)싱그릭스주/0.5ml', '싱그릭스'),
                          ('티디', '(생)녹십자티디백신/0.5ml', '티디'),
                          ('부스트릭스', '(생)부스트릭스프리필드시린지/0.5ml', '부스트릭스')]:
        pf = {x['our']: x['farm'] for x in pairs_for(pg, q)}
        check(ours in pf, '%s: «%s» 짝에 %s 없음 (%s)' % (tag, q, ours, list(pf)))
        if ours in pf:
            check(farm in pf[ours], '%s: «%s» %s 가 %s 와 붙음 (기대 %s)' % (tag, q, ours, pf[ours], farm))
    if shots and w >= 1024:
        open_inject(pg, 'farm', '백신')
        pg.wait_for_timeout(700)
        pg.screenshot(path=str(SHOTS / ('CRM-v1.62-백신-팜서스검색-%s.png' % tag)))

    # ⑦ 의료기기 나머지도 검색(더마샤인 프로만 빼고 전부)
    for q, want in [('아테본', '아테본'), ('아슬란', '아슬란'), ('뉴라미스', '뉴라미스')]:
        open_inject(pg, 'farm', q)
        pg.wait_for_timeout(600)
        t = text_of(pg, '#drug-src')
        check(want in t, '%s: 의료기기 «%s» 검색 결과 없음' % (tag, q))

    # ⑧ 화면 넘침
    open_inject(pg, 'compare', '하트만')
    pg.wait_for_timeout(700)
    m = pg.evaluate(MEASURE)
    check(m['doc'] <= m['win'] + 2, '%s: 가로 스크롤 (doc=%s win=%s)' % (tag, m['doc'], m['win']))
    check(m['nOver'] == 0, '%s: 화면 밖 요소 %s' % (tag, m['over']))
    if w >= 1024:
        pg.set_viewport_size({'width': 1024, 'height': 768})
        pg.wait_for_timeout(500)
        m = pg.evaluate(MEASURE)
        check(m['doc'] <= m['win'] + 2, '%s→1024: 가로 스크롤' % tag)
        check(m['nOver'] == 0, '%s→1024: 화면 밖 요소 %s' % (tag, m['over']))
        pg.set_viewport_size({'width': w, 'height': h})

    check(not errs, '%s: 페이지 오류 — %s' % (tag, errs[:3]))
    pg.close()


def serve_local():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(PROJECT))
    httpd = socketserver.TCPServer(('127.0.0.1', 0), handler)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, 'http://127.0.0.1:%d/index.html' % port


BASE = None


def main():
    global BASE
    live = '--live' in sys.argv
    shots = '--shots' in sys.argv
    httpd = None
    if live:
        BASE = LIVE
    else:
        httpd, BASE = serve_local()

    sw = (LIVE if live else BASE.rsplit('/index.html', 1)[0] + '/') + 'sw.js'
    try:
        body = urllib.request.urlopen(sw + '?cb=2', timeout=25).read().decode('utf-8', 'replace')
        check("const CACHE = 'soomedipharm-crm-v55'" in body, 'sw.js 캐시가 v55가 아닙니다')
    except Exception as e:
        check(False, 'sw.js 를 읽지 못했습니다 (%s)' % e)

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        run(browser.new_page(viewport={'width': 1280, 'height': 900}, device_scale_factor=1),
            'PC1280', 1280, 900, 1, shots)
        run(browser.new_page(viewport={'width': 390, 'height': 844}, device_scale_factor=2),
            '폰390', 390, 844, 2, shots)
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
