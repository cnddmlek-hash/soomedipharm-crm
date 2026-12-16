#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
v1.60 검증 — ① PC 표 오른쪽 잘림 수정(제품마스터 · 팜서스 · 타사단가표 · 약 검색 · 주사 셋팅)
              ② 📦 제품마스터 투트랙(페이서써플라이 + 팜서스 항상 함께 · 검색 전에도 팜서스 표시 · 도매상 필터 칩)
              ③ 💰 타사단가표는 순수 타사만(팜서스 제외)
              ④ 🔎 약 검색 → 💧 수액·주사 전용 검색창 2개(💠 페이서써플라이 · 🏭 팜서스) — 어느 쪽이든 단가 비교 함께
              ⑤ 검색 시 «우리 도매상보다 더 싼 타사»만 표시(없으면 숨김)
              ⑥ 구 서버(v1.47 · limit 200) 폴백으로도 팜서스 전체 목록 로드

로컬 파일(기본) 또는 라이브 배포본(--live)을 폰390 · PC1280 · PC1024 에서 확인합니다.

사용: python3 tools/verify_live_v160.py            (로컬 index.html)
      python3 tools/verify_live_v160.py --live --shots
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
FIXTURE = HERE / 'fixtures' / 'v160_data.json'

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

INJ_DATA = """
{
  mode: 'maxrate',
  summary: { 추천품목수: 3, 카테고리수: 2, 평균수수료율: 70, 수수료액합계: 120000, 후보수: 3, 급여수: 1, 비급여수: 2, 평균약가: 60000 },
  picks: [
    { 보험코드: '647202372', 품목명: '코러스세프트리악손나트륨주/1g', 규격: '10V', 약가: 78000, 수수료율: 72, 급여구분: '급여', 카테고리: '항생제', 성분: 'Ceftriaxone Sodium 1g', 수수료액: 56160 },
    { 보험코드: '650000001', 품목명: '리볼라인200', 규격: '1박스(2시린지) / 낱개(1시린지)', 약가: 28000, 수수료율: 55, 급여구분: '비급여', 카테고리: '미용', 성분: '히알루로니다제', 수수료액: 15400 },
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


def mock_js(mode='v1.48', guest=False, staff=False):
    """mode: 'v1.48' 완전 지원(도매상 필터·limit 3000) | 'v1.47' 배포된 구 서버(limit 200·dealer 없음)"""
    js = r"""
(() => {
  window.__SERVER_MODE = '__MODE__';
  const TP = __TP__;
  const PRODUCTS = __PRODUCTS__;
  window.__tpCalls = 0;
  function dealerOfRow_(r) {
    if (r.도매상) return r.도매상;
    const s = String(r.자료 || '');
    if (s.indexOf('팜서스') !== -1) return '팜서스';
    if (s.indexOf('휴온스') !== -1) return '휴온스';
    if (s.indexOf('녹십자웰빙') !== -1) return '녹십자웰빙';
    if (String(r.제약사 || '').trim() === '팜서스') return '팜서스';
    return '';
  }
  function tpSearch(query, limit, dealer, legacy) {
    window.__tpCalls++;
    const q = String(query || '').trim().toLowerCase().replace(/\s+/g, '');
    const nd = String(dealer || '').trim().toLowerCase();
    const cap = legacy ? Math.min(200, Math.max(5, Number(limit) || 60)) : Math.min(3000, Math.max(5, Number(limit) || 60));
    const all = TP;
    const hits = all.filter(function (r) {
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
    return { query: String(query || ''), total: hits.length, products: order.slice(0, cap).map(function (k) { return map[k]; }), all: all.length };
  }
  function searchProductsV14(query, opts) {
    const q = String(query || '').trim().toLowerCase().replace(/\s+/g, '');
    const hits = PRODUCTS.filter(function (p) {
      const hay = (p.제품명 + ' ' + p.성분명 + ' ' + p.성분키 + ' ' + p.제약사 + ' ' + p.보험코드).toLowerCase().replace(/\s+/g, '');
      return q && hay.indexOf(q) !== -1;
    }).map(function (p) {
      return { 보험코드: p.보험코드, 품목명: p.제품명, 제품명: p.제품명, 규격: p.규격, 약가: Number(p.급여구분 === '비급여' ? (p.시장가 || p.기준단가) : p.기준단가) || 0,
        수수료율: Number(p.수수료율) || 0, 급여구분: p.급여구분, 표: '주사·수액', 제약사: p.제약사, 성분명: p.성분명, 성분키: p.성분키 };
    });
    const groups = [];
    const gm = {};
    hits.forEach(function (p) {
      const k = p.성분키 || ('기타:' + p.품목명);
      if (!gm[k]) { gm[k] = { key: k, 성분명: p.성분명 || '', 성분한글: '', 분류: '', items: [] }; groups.push(gm[k]); }
      if (gm[k].items.length < 8) gm[k].items.push(p);
    });
    return Promise.resolve({ query: String(query || ''), scope: (opts && opts.scope) || 'all', groups: groups, items: hits, similar: [], total: hits.length, thirdParty: [] });
  }
  window.runServer = function (fn, args) {
    args = args || [];
    if (fn === 'searchThirdPartyPrices') {
      if (window.__SERVER_MODE === 'v1.48') return Promise.resolve(tpSearch(args[0], args[1], args[2], false));
      return Promise.resolve(tpSearch(args[0], args[1], '', true));   // 구 서버: dealer 인자 없음 · limit 200 상한
    }
    if (fn === 'searchProductsV14') return searchProductsV14(args[0], args[1]);
    if (fn === 'getTurnoverDashboard') return Promise.resolve(null);
    return Promise.resolve(null);
  };
  STATE.user = __USER__;
  STATE.isMaster = __ISMASTER__; STATE.authToken = 'test-token'; STATE.guestMode = __GUEST__;
  STATE.settings = { '회사명': '수메디팜', '담당자명': '최충의', '부가세율': '10' };
  STATE.serverVersion = '__SV__';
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
    sv = 'v1.47' if mode == 'v1.47' else 'v1.48'
    user = 'null' if guest else ("{ 아이디: '%s', 담당자명: '최충의', 권한: '%s' }" % ('choi' if staff else 'master', 'STAFF' if staff else 'MASTER'))
    js = (js.replace('__MODE__', mode).replace('__TP__', TP_JS).replace('__PRODUCTS__', PRODUCTS_JS)
            .replace('__USER__', user).replace('__ISMASTER__', 'false' if (guest or staff) else 'true')
            .replace('__GUEST__', 'true' if guest else 'false').replace('__SV__', sv))
    return js


MEASURE = """() => {
  const vis = (el) => el && el.offsetParent !== null;
  const inScroll = (el) => { let p = el.parentElement; while (p) { if (p.classList && (p.classList.contains('table-wrap') || p.classList.contains('mobile-cards'))) return true; p = p.parentElement; } return false; };
  const over = [];
  document.querySelectorAll('#main-content *, .page-header *').forEach(function (c) {
    if (!vis(c) || inScroll(c)) return;
    const r = c.getBoundingClientRect();
    if (r.right > window.innerWidth + 1 || r.left < -1) over.push((c.textContent || '').trim().slice(0, 20));
  });
  const wraps = [];
  document.querySelectorAll('.table-wrap').forEach(function (w) {
    if (!vis(w)) return;
    const t = w.querySelector('table');
    wraps.push({ id: (t && t.id) || '', cw: w.clientWidth, sw: w.scrollWidth, tw: Math.round(t.getBoundingClientRect().width) });
  });
  return { doc: Math.max(document.documentElement.scrollWidth, document.body.scrollWidth),
           win: window.innerWidth, nOver: over.length, over: over.slice(0, 5), wraps: wraps };
}"""


def text_of(pg, sel):
    return pg.evaluate("(s) => { const el = document.querySelector(s); return el ? el.innerText.replace(/\\s+/g, ' ') : ''; }", sel)


def wraps_ok(m, label):
    check(m['doc'] <= m['win'] + 2, '%s: 가로 스크롤 (doc=%s win=%s)' % (label, m['doc'], m['win']))
    bad = [w for w in m['wraps'] if w['sw'] > w['cw'] + 1]
    check(not bad, '%s: 표 가로 잘림 — %s' % (label, bad))


def last_col_ok(pg, table_sel, label):
    r = pg.evaluate("""(sel) => {
      const t = document.querySelector(sel); if (!t) return {ok:false, why:'no table'};
      const ths = [...t.querySelectorAll('thead th')];
      const last = ths[ths.length - 1];
      const lr = last.getBoundingClientRect();
      const rows = [...t.querySelectorAll('tbody tr')].filter(tr => tr.offsetParent !== null).slice(0, 20);
      let maxR = 0;
      rows.forEach(tr => { const tds = [...tr.querySelectorAll('td')]; if (tds.length) maxR = Math.max(maxR, tds[tds.length-1].getBoundingClientRect().right); });
      return {ok: lr.right <= window.innerWidth + 1 && maxR <= window.innerWidth + 1, th: last.innerText.replace(/\\s+/g,' '), thRight: Math.round(lr.right), cellRight: Math.round(maxR), win: window.innerWidth};
    }""", table_sel)
    check(r.get('ok'), '%s: 마지막 열이 화면 밖 (%s)' % (label, r))


def test_menu_nav(pg, tag, w):
    """사이드바(PC) · 모바일 하단 «주사» → 중분류 탭 «주사 검색» 으로 바로 열리는지"""
    pg.evaluate("() => switchMenu('drug')")
    pg.wait_for_timeout(400)
    if w >= 1024:
        ok = pg.evaluate("""() => { const b = [...document.querySelectorAll('#sidebar-nav button.nav-sub')].find(x => x.innerText.indexOf('주사 검색') !== -1); if (!b) return false; b.click(); return true; }""")
        check(ok, '%s: 사이드바 «주사 검색» 버튼을 못 찾음' % tag)
    else:
        ok = pg.evaluate("""() => { const b = [...document.querySelectorAll('#mobile-nav .mnav-btn')].find(x => x.innerText.indexOf('주사') !== -1); if (!b) return false; b.click(); return true; }""")
        check(ok, '%s: 모바일 하단 «주사» 탭을 못 찾음' % tag)
        pg.wait_for_timeout(400)
        ok2 = pg.evaluate("""() => { const b = [...document.querySelectorAll('#group-tabs .gt-pill')].find(x => x.innerText.indexOf('주사 검색') !== -1); if (!b) return false; b.click(); return true; }""")
        check(ok2, '%s: 모바일 중분류 탭에 «주사 검색» 없음' % tag)
    pg.wait_for_timeout(500)
    check(pg.evaluate("() => STATE.activeMenu") == 'injectsearch', '%s: «주사 검색» 클릭 후 화면이 안 열림 (%s)' % (tag, pg.evaluate("() => STATE.activeMenu")))


def test_products_pc(pg, tag, w, shots):
    pg.evaluate("() => { STATE.turnoverSubtab = 'products'; switchMenu('price'); }")
    pg.wait_for_timeout(900)
    check(pg.evaluate("() => STATE.pmFarmAllLoaded") is True, '%s: 제품마스터에서 팜서스 목록이 자동으로 안 불러와짐' % tag)
    n = pg.evaluate("() => (STATE.pmFarmAll || []).length")
    check(n == 960, '%s: 팜서스 품목 수 %s (기대 960)' % (tag, n))
    txt = text_of(pg, '#main-content')
    check('🏭 팜서스 품목 960' in txt, '%s: 검색 전 팜서스 블록이 안 보임 (%s)' % (tag, txt[:180]))
    check('도매상: 팜서스' in txt, '%s: 팜서스 도매상 표기 없음' % tag)
    farm_txt = text_of(pg, '#pm-farm')
    check('타사' not in farm_txt, '%s: 팜서스 블록에 «타사» 표기가 남아 있음' % tag)
    # 도매상 필터 칩
    chips = pg.evaluate("() => [...document.querySelectorAll('button[data-pm-dealer]')].map(b => b.innerText.replace(/\\s+/g,' '))")
    check(len(chips) == 3 and any('페이서써플라이' in c for c in chips) and any('팜서스' in c for c in chips),
          '%s: 도매상 필터 칩 없음 (%s)' % (tag, chips))
    # 표 구조
    head = pg.evaluate("() => { const t = document.getElementById('pm-table'); return t ? [...t.querySelectorAll('thead th')].map(x => x.innerText.replace(/\\s+/g,' ')) : []; }")
    check(any('제약사' in h and '도매상' in h for h in head), '%s: 제약사·도매상 합친 열 없음 (%s)' % (tag, head))
    check(any('수수료율' in h for h in head), '%s: 수수료율 열 없음 (%s)' % (tag, head))
    # 낱개 단가는 아랫줄 (<br> + small.unit-note)
    br_ok = pg.evaluate("""() => { const td = document.querySelector('#pm-table tbody td .unit-note'); if (!td) return false; return td.tagName === 'SMALL' && !!td.previousSibling && td.previousSibling.nodeName === 'BR'; }""")
    check(br_ok, '%s: 낱개 단가가 아랫줄(<br><small>)이 아님' % tag)
    # 잘림 검사
    m = pg.evaluate(MEASURE)
    wraps_ok(m, tag + ' 제품마스터')
    last_col_ok(pg, '#pm-table', tag + ' 제품마스터')
    last_col_ok(pg, '#pm-farm-table', tag + ' 팜서스표')
    # 더 보기
    rows0 = pg.evaluate("() => document.querySelectorAll('#pm-farm-table tbody tr').length")
    check(rows0 == 60, '%s: 팜서스 첫 표시 행 %s (기대 60)' % (tag, rows0))
    pg.evaluate("() => pmFarmMore()")
    pg.wait_for_timeout(150)
    rows1 = pg.evaluate("() => document.querySelectorAll('#pm-farm-table tbody tr').length")
    check(rows1 == 180, '%s: 팜서스 더 보기 후 %s행 (기대 180)' % (tag, rows1))
    # 도매상 필터 동작
    pg.evaluate("() => setPmDealer('팜서스')"); pg.wait_for_timeout(150)
    check(pg.evaluate("() => document.getElementById('pm-own-block').style.display") == 'none', '%s: 팜서스 칩에서 페이서 블록이 안 숨음' % tag)
    check(pg.evaluate("() => (document.getElementById('pm-farm').innerText || '').indexOf('팜서스 품목 960') !== -1"), '%s: 팜서스 칩에서 팜서스 블록 없음' % tag)
    pg.evaluate("() => setPmDealer('페이서써플라이')"); pg.wait_for_timeout(150)
    check(pg.evaluate("() => (document.getElementById('pm-farm').innerHTML || '').trim() === ''"), '%s: 페이서 칩에서 팜서스 블록이 안 숨음' % tag)
    check(pg.evaluate("() => document.getElementById('pm-own-block').style.display") == '', '%s: 페이서 칩에서 페이서 블록이 안 보임' % tag)
    pg.evaluate("() => setPmDealer('')"); pg.wait_for_timeout(150)
    check(pg.evaluate("() => document.getElementById('pm-own-block').style.display") == '', '%s: 전체 칩에서 페이서 블록이 안 보임' % tag)

    # 검색: 원더톡스 → 더 싼 타사(리즈톡스)만 표시
    pg.evaluate("""() => { const el = document.getElementById('pm-search'); el.value = '원더톡스'; applyProductFilter(); }""")
    pg.wait_for_timeout(600)
    farmw = text_of(pg, '#pm-farm')
    check('원더톡스' in farmw, '%s: 제품마스터 검색 «원더톡스» 팜서스 결과 없음 (%s)' % (tag, farmw[:200]))
    third = text_of(pg, '#pm-third')
    check('더 싼 타사' in third and '리즈톡스' in third and '14,000원' in third,
          '%s: 제품마스터 «원더톡스» 더 싼 타사(리즈톡스 14,000원) 없음 (%s)' % (tag, third[:240]))
    check('하이코민' not in third and '지씨비타' not in third, '%s: 더 비싼 타사가 섞임' % tag)

    # 검색: 레드업주 → 더 싼 타사 없음 → 블록 숨김
    pg.evaluate("""() => { const el = document.getElementById('pm-search'); el.value = '레드업주'; applyProductFilter(); }""")
    pg.wait_for_timeout(500)
    check('레드업주' in text_of(pg, '#pm-farm'), '%s: «레드업주» 팜서스 결과 없음' % tag)
    check((text_of(pg, '#pm-third')).strip() == '', '%s: «레드업주» 는 더 싼 타사가 없는데 블록이 뜸 (%s)' % (tag, text_of(pg, '#pm-third')[:200]))

    # 검색: 세프트리악손 — 페이서·팜서스 모두 검색됨
    pg.evaluate("""() => { const el = document.getElementById('pm-search'); el.value = '세프트리악손'; applyProductFilter(); }""")
    pg.wait_for_timeout(500)
    own_txt = text_of(pg, '#pm-own-block') if pg.evaluate("() => !!document.querySelector('#pm-own-block table')") else ''
    check('세프트리악손' in text_of(pg, '#pm-table'), '%s: «세프트리악손» 페이서 결과 없음' % tag)
    check('세프트리악손' in text_of(pg, '#pm-farm'), '%s: «세프트리악손» 팜서스 결과 없음' % tag)

    pg.evaluate("""() => { const el = document.getElementById('pm-search'); el.value = ''; applyProductFilter(); }""")
    pg.wait_for_timeout(300)
    check((text_of(pg, '#pm-third')).strip() == '', '%s: 검색어 지웠는데 더 싼 타사 블록이 남음' % tag)

    # 다시 60개 상태로 → 1024 폭에서도 같은 잘림 검사
    if shots and w == 1280:
        pg.evaluate("() => window.scrollTo(0, 0)")
        pg.screenshot(path=str(SHOTS / 'CRM-v1.60-제품마스터-PC1280.png'), full_page=False)
        pg.evaluate("""() => { const el = document.getElementById('pm-search'); el.value = '원더톡스'; applyProductFilter(); }""")
        pg.wait_for_timeout(500)
        pg.screenshot(path=str(SHOTS / 'CRM-v1.60-제품마스터-원더톡스-더싼타사-PC1280.png'), full_page=True)
        pg.evaluate("""() => { const el = document.getElementById('pm-search'); el.value = ''; applyProductFilter(); }""")
        pg.wait_for_timeout(200)
    if shots and w == 1024:
        pg.evaluate("() => window.scrollTo(0, 0)")
        pg.screenshot(path=str(SHOTS / 'CRM-v1.60-제품마스터-PC1024.png'), full_page=False)


def test_tp_tab(pg, tag, w, shots):
    pg.evaluate("() => { STATE.turnoverSubtab = 'tp'; switchMenu('price'); loadTpModule(); }")
    pg.wait_for_timeout(900)
    cnt = pg.evaluate("() => tpProductCount_()")
    check(cnt == 177, '%s: 타사단가표 품목 수 %s (기대 177 · 팜서스 제외)' % (tag, cnt))
    badges = pg.evaluate("() => [...document.querySelectorAll('#turnover-body .dlr-tag')].map(x => x.innerText.trim())")
    check('팜서스' not in badges, '%s: 타사단가표에 팜서스 배지가 남아 있음' % tag)
    body = text_of(pg, '#turnover-body')
    check('리즈톡스' in body, '%s: 타사단가표에 리즈톡스 없음' % tag)
    # 타사단가표 «타사 원문 표»(.tp-raw)에는 팜서스 제품(원더톡스 · [생물]원더톡스주)이 없어야 합니다
    raw = pg.evaluate("() => [...document.querySelectorAll('#turnover-body .tp-raw tbody tr')].map(tr => tr.innerText).join(' ')")
    check('원더톡스' not in raw, '%s: 타사단가표에 팜서스 원더톡스가 섞임' % tag)
    m = pg.evaluate(MEASURE)
    wraps_ok(m, tag + ' 타사단가표')
    if shots and w == 1280:
        pg.screenshot(path=str(SHOTS / 'CRM-v1.60-타사단가표-PC1280.png'), full_page=False)


def test_drug(pg, tag, w, shots):
    # ① 🔎 약 검색·금기(💊 경구·처방) — 주사 도매상 탭·전용 검색창은 없고 경구·전체 검색 중심
    pg.evaluate("() => { STATE.drugSrc = 'all'; STATE.drugScope = 'all'; STATE.drugQuery = ''; switchMenu('drug'); }")
    pg.wait_for_timeout(700)
    tabs = pg.evaluate("() => [...document.querySelectorAll('#main-content .subtabs .subtab')].map(b => b.innerText.trim())")
    check(not any(('페이서' in t or '팜서스' in t or '단가 비교' in t) for t in tabs),
          '%s: 약 검색·금기에 주사 도매상 탭이 남아 있음 (%s)' % (tag, tabs))
    check(not any('수액' in t for t in tabs), '%s: 약 검색·금기에 «수액·주사» 범위 탭이 남아 있음 (%s)' % (tag, tabs))
    check(pg.evaluate("() => !document.getElementById('isrc-q-faicer') && !document.getElementById('isrc-q-farm')"),
          '%s: 약 검색·금기에 전용 검색창이 남아 있음' % tag)
    hint = text_of(pg, '#main-content')
    check('주사 검색' in hint and '주사제 도매상' in hint, '%s: 약 검색·금기에 «주사 검색» 안내 없음' % tag)

    # 🔎 약 검색: «원더톡스» → 더 싼 타사(리즈톡스)만 / «레드업주» → 숨김
    pg.evaluate("() => searchDrugProducts('원더톡스')")
    pg.wait_for_timeout(1000)
    tp = text_of(pg, '#drug-thirdparty')
    check('더 싼 타사' in tp and '리즈톡스' in tp and '14,000원' in tp, '%s: 약 검색 «원더톡스» 더 싼 타사 없음 (%s)' % (tag, tp[:240]))
    check('하이코민' not in tp, '%s: 약 검색 더 싼 타사에 비싼 타사가 섞임' % tag)

    pg.evaluate("() => searchDrugProducts('레드업주')")
    pg.wait_for_timeout(900)
    check((text_of(pg, '#drug-thirdparty')).strip() == '', '%s: 약 검색 «레드업주» 더 싼 타사 블록이 뜸 (%s)' % (tag, text_of(pg, '#drug-thirdparty')[:200]))

    pg.evaluate("() => searchDrugProducts('세프트리악손')")
    pg.wait_for_timeout(900)
    m = pg.evaluate(MEASURE)
    wraps_ok(m, tag + ' 약검색-성분금기')

    # ② 💉 주사 검색 (💉 주사·직납 그룹) — 사이드바·그룹 탭에 «주사 검색»
    side = pg.evaluate("() => document.getElementById('sidebar-nav').innerText")
    check('주사 검색' in side, '%s: 사이드바에 «주사 검색» 메뉴 없음' % tag)
    pg.evaluate("() => { STATE.drugQuery = ''; STATE.drugSrc = 'all'; switchMenu('injectsearch'); }")
    pg.wait_for_timeout(800)
    check(pg.evaluate("() => STATE.activeMenu") == 'injectsearch', '%s: 주사 검색 메뉴로 안 열림' % tag)
    check(pg.evaluate("() => STATE.drugScope") == '주사·수액', '%s: 주사 검색 범위가 주사·수액이 아님' % tag)
    gt = pg.evaluate("() => document.getElementById('group-tabs').innerText")
    check('주사 검색' in gt, '%s: 상단 그룹 탭에 «주사 검색» 없음 (%s)' % (tag, gt[:200]))
    check(any(('페이서' in t or '팜서스' in t or '단가 비교' in t) for t in pg.evaluate("() => [...document.querySelectorAll('#isrc-src-tabs .subtab')].map(b => b.innerText.trim())")),
          '%s: 주사 검색에 도매상 탭이 없음' % tag)
    # 전용 검색창 2개
    boxes = pg.evaluate("""() => ['isrc-q-faicer','isrc-q-farm'].map(id => { const el = document.getElementById(id); return el ? {id, ph: el.getAttribute('placeholder'), shown: el.offsetParent !== null} : null; })""")
    check(boxes[0] and boxes[0]['shown'] and '페이서써플라이' in boxes[0]['ph'], '%s: 페이서써플라이 전용 검색창 없음 (%s)' % (tag, boxes))
    check(boxes[1] and boxes[1]['shown'] and '팜서스' in boxes[1]['ph'], '%s: 팜서스 전용 검색창 없음 (%s)' % (tag, boxes))
    hs = pg.evaluate("() => [...document.querySelectorAll('.dual-search .ds-box')].map(b => Math.round(b.getBoundingClientRect().height))")
    check(all(h <= 130 for h in hs), '%s: 전용 검색창 상자가 세로로 늘어남 (%s)' % (tag, hs))

    # 💠 페이서써플라이 검색창에 입력 → 우리 목록 + 단가 비교
    pg.evaluate("() => { const el = document.getElementById('isrc-q-faicer'); el.value = '세프트리악손'; isrcDualRun('faicer', el.value); }")
    pg.wait_for_timeout(1000)
    check(pg.evaluate("() => STATE.drugSrc") == 'faicer', '%s: 페이서 검색창 → 탭이 faicer 로 안 바뀜' % tag)
    src_txt = text_of(pg, '#drug-src')
    check('세프트리악손' in src_txt and '페이서써플라이' in src_txt, '%s: 페이서 검색 결과 없음 (%s)' % (tag, src_txt[:200]))
    cmp_txt = text_of(pg, '#drug-src-cmp')
    check('페이서 · 팜서스 단가 비교' in cmp_txt, '%s: 페이서 검색창 → 단가 비교 카드 없음 (%s)' % (tag, cmp_txt[:200]))
    check(pg.evaluate("() => document.getElementById('isrc-q-farm').value") == '세프트리악손', '%s: 두 검색창 검색어 동기화 안 됨' % tag)
    check(pg.evaluate("() => document.querySelector('#isrc-src-tabs .subtab.active').getAttribute('data-src')") == 'faicer', '%s: 페이서 탭 활성 표시 안 됨' % tag)
    m = pg.evaluate(MEASURE)
    wraps_ok(m, tag + ' 주사검색-페이서탭')

    # 🏭 팜서스 검색창에 입력 → 팜서스 목록 + 단가 비교
    pg.evaluate("() => { const el = document.getElementById('isrc-q-farm'); el.value = '원더톡스'; isrcDualRun('farm', el.value); }")
    pg.wait_for_timeout(1000)
    check(pg.evaluate("() => STATE.drugSrc") == 'farm', '%s: 팜서스 검색창 → 탭이 farm 로 안 바뀜' % tag)
    fs = text_of(pg, '#drug-src')
    check('원더톡스' in fs and '팜서스' in fs, '%s: 팜서스 검색 결과 없음 (%s)' % (tag, fs[:200]))
    fc = text_of(pg, '#drug-src-cmp')
    check('단가 비교' in fc, '%s: 팜서스 검색창 → 단가 비교 카드 없음 (%s)' % (tag, fc[:200]))
    check(pg.evaluate("() => document.getElementById('isrc-q-faicer').value") == '원더톡스', '%s: 두 검색창 검색어 동기화 안 됨(팜서스)' % tag)
    if shots and w == 390:
        pg.evaluate("() => window.scrollTo(0, 0)")
        pg.screenshot(path=str(SHOTS / 'CRM-v1.60-주사검색-전용검색창-폰390.png'), full_page=False)
    if shots and w == 1280:
        pg.evaluate("() => window.scrollTo(0, 0)")
        pg.screenshot(path=str(SHOTS / 'CRM-v1.60-주사검색-전용검색창-PC1280.png'), full_page=False)

    # 🔎 성분·금기 탭(주사 검색 안) — «원더톡스» 더 싼 타사만 / «레드업주» 숨김
    pg.evaluate("() => { setDrugSrc('all'); }")
    pg.wait_for_timeout(700)
    pg.evaluate("() => searchDrugProducts('원더톡스')")
    pg.wait_for_timeout(1000)
    tp = text_of(pg, '#drug-thirdparty')
    check('더 싼 타사' in tp and '리즈톡스' in tp, '%s: 주사 검색 «원더톡스» 더 싼 타사 없음 (%s)' % (tag, tp[:240]))
    pg.evaluate("() => searchDrugProducts('레드업주')")
    pg.wait_for_timeout(900)
    check((text_of(pg, '#drug-thirdparty')).strip() == '', '%s: 주사 검색 «레드업주» 더 싼 타사 블록이 뜸' % tag)


def test_inject(pg, tag):
    pg.evaluate("""() => {
      STATE.injData = """ + INJ_DATA + """;
      STATE.injSelected = {}; STATE.injMode = 'maxrate'; STATE.injLimit = 20; STATE.injProtoQuery = '';
      document.getElementById('main-content').innerHTML = renderInjectPanelHtml_();
      renderInjectRecommend(); renderInjectBody();
    }""")
    pg.wait_for_timeout(500)
    m = pg.evaluate(MEASURE)
    wraps_ok(m, tag + ' 주사셋팅')
    txt = text_of(pg, '#main-content')
    check('페이서써플라이' in txt and '팜서스' in txt, '%s: 주사 셋팅에 두 도매상 표기 없음' % tag)


def run(browser, base, w, h, tag, dsf, shots, mode='v1.48'):
    pg = browser.new_page(viewport={'width': w, 'height': h}, device_scale_factor=dsf)
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(base, wait_until='load')
    pg.wait_for_timeout(1000)

    ver = pg.evaluate("() => (typeof APP_VERSION === 'string' ? APP_VERSION : '')")
    check(ver == 'v1.60', '%s: APP_VERSION이 v1.60가 아닙니다 (%s)' % (tag, ver))
    chip = pg.evaluate("() => { const c = document.querySelector('.mobile-header .ver-chip, .ver-chip'); return c ? c.innerText.trim() : ''; }")
    check(chip == 'v1.60', '%s: 화면 버전 칩이 v1.60가 아닙니다 (%s)' % (tag, chip))

    pg.evaluate(mock_js(mode))
    test_menu_nav(pg, tag, w)
    test_products_pc(pg, tag, w, shots)

    if w >= 1024:
        # 1024 창모드에서도 표 잘림 없음 (같은 페이지를 폭만 바꿔 재측정)
        pg.set_viewport_size({'width': 1024, 'height': 768})
        pg.wait_for_timeout(400)
        m1024 = pg.evaluate(MEASURE)
        wraps_ok(m1024, tag + '→1024 제품마스터')
        last_col_ok(pg, '#pm-table', tag + '→1024 제품마스터')
        last_col_ok(pg, '#pm-farm-table', tag + '→1024 팜서스표')
        pg.set_viewport_size({'width': w, 'height': h})
        pg.wait_for_timeout(300)

    test_tp_tab(pg, tag, w, shots)
    if w >= 1024:
        pg.set_viewport_size({'width': 1024, 'height': 768})
        pg.wait_for_timeout(400)
        m1024 = pg.evaluate(MEASURE)
        wraps_ok(m1024, tag + '→1024 타사단가표')
        pg.set_viewport_size({'width': w, 'height': h})
        pg.wait_for_timeout(300)
        test_drug(pg, tag + '→1024', 1024, False)

    test_drug(pg, tag, w, shots)
    if w >= 1024:
        test_inject(pg, tag)

    if w == 390:
        # 폰: 팜서스 카드 · 가로 넘침 없음
        pg.evaluate("() => { STATE.turnoverSubtab = 'products'; switchMenu('price'); }")
        pg.wait_for_timeout(900)
        m = pg.evaluate(MEASURE)
        wraps_ok(m, tag + ' 제품마스터(폰)')
        check(m['nOver'] == 0, '%s: 화면 밖 요소 — %s' % (tag, m['over']))
        cards = pg.evaluate("() => document.querySelectorAll('#pm-farm .m-card').length")
        check(cards > 0, '%s: 폰에서 팜서스 카드가 안 보임' % tag)
        cards_txt = text_of(pg, '#pm-farm .mobile-cards')
        check('타사' not in cards_txt, '%s: 폰 팜서스 카드에 «타사» 표기' % tag)
        if shots:
            pg.evaluate("() => window.scrollTo(0, 0)")
            pg.screenshot(path=str(SHOTS / 'CRM-v1.60-제품마스터-폰390.png'), full_page=False)

    check(not errs, '%s: 페이지 오류 — %s' % (tag, errs[:3]))
    pg.close()


def run_legacy(browser, base):
    """구 서버 v1.47(limit 200 · dealer 인자 없음)에서도 팜서스가 자동으로 다 불러와지는지"""
    pg = browser.new_page(viewport={'width': 1280, 'height': 900})
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(base, wait_until='load')
    pg.wait_for_timeout(800)
    pg.evaluate(mock_js('v1.47'))
    pg.evaluate("() => { STATE.turnoverSubtab = 'products'; switchMenu('price'); }")
    pg.wait_for_timeout(2500)
    n = pg.evaluate("() => (STATE.pmFarmAll || []).length")
    calls = pg.evaluate("() => window.__tpCalls")
    check(n == 960, '구서버(v1.47) 폴백: 팜서스 %s품목 (기대 960)' % n)
    check(calls >= 20, '구서버(v1.47) 폴백: 나눠 받기 호출 %s회 (기대 20회 이상)' % calls)
    txt = text_of(pg, '#pm-farm')
    check('🏭 팜서스 품목 960' in txt, '구서버(v1.47) 폴백: 팜서스 블록 머리 없음 (%s)' % txt[:100])
    check(not errs, '구서버(v1.47) 폴백: 페이지 오류 — %s' % errs[:3])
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
        body = urllib.request.urlopen(sw + '?cb=1', timeout=20).read().decode('utf-8', 'replace')
        check("const CACHE = 'soomedipharm-crm-v53'" in body, 'sw.js 캐시가 v53이 아닙니다')
    except Exception as e:
        check(False, 'sw.js 를 읽지 못했습니다 (%s)' % e)

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        run(browser, base, 1280, 800, 'PC1280', 1, shots)
        run(browser, base, 390, 844, '폰390', 2, shots)
        if not live:
            run_legacy(browser, base)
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
