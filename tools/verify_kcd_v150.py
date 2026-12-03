#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
v1.50 🏷️ 경구 성분별 추천 상병코드 검증 (Playwright · 오프라인)
------------------------------------------------------------------
index.html 을 file:// 로 열고, 시트 서버(runServer)만 `진료과성분` fixture 로 바꿔 확인합니다.

 1) 데이터: `진료과성분` 173성분 전부가 매핑(또는 비급여)을 갖고, 성분마다 1~3개 코드
 2) 코드: 쓰인 상병기호가 모두 심평원 상병마스터(KCD-9)에 있고, 공식 상병명과 일치
 3) 화면: 💊 경구 셋팅 [순위] 세부내역에 🏷️ 추천 상병코드 칩
 4) 진료과 맥락: 치과 아목시실린 → K04.0 치수염 (기본 J06.9 대신)
 5) [세팅 묶음] 성분 행·🔎 성분 검색 카드에도 상병코드 칩
 6) 🖨️ 원장님 안내용 출력에 «성분별 추천 상병코드» 표
 7) 비회원 맛보기에서도 코드는 보임 (요율만 숨김)
 8) 폰(390) 가로 스크롤 0 · 페이지 오류 0 · 스크린샷

사용: LD_LIBRARY_PATH=/workspace/.local/browser-libs/usr/lib/x86_64-linux-gnu \
      python3 tools/verify_kcd_v150.py [--shots]
"""
import json
import pathlib
import sys

from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).resolve().parent
PROJECT = HERE.parent
INDEX = PROJECT / 'index.html'
SHOTS = PROJECT.parent.parent / 'downloads'
SHEETS = HERE / 'fixtures' / 'sheets.json'
ING = HERE / 'fixtures' / 'kcd_ingredients_v150.json'
CODES = HERE / 'fixtures' / 'kcd9_codes_used.json'

fails = []
checks = 0


def check(cond, label):
    global checks
    checks += 1
    if not cond:
        fails.append(label)


ROWS = json.load(open(SHEETS, encoding='utf-8'))['진료과성분']
BODY = ROWS[1:]
KEYS = json.load(open(ING, encoding='utf-8'))['keys']
OFFICIAL = json.load(open(CODES, encoding='utf-8'))['codes']

DEPT_ORDER = ['정형외과', '이비인후과', '피부과', '소아청소년과', '안과', '비뇨의학과',
              '산부인과', '정신건강의학과', '신경과', '마취통증의학과', '치과']


def products_for(name, n):
    out = []
    makers = ['이엘파마', '한미약품', '대웅제약']
    for i in range(n):
        out.append({
            '보험코드': 'KCDTEST%04d' % (abs(hash(name + str(i))) % 9999),
            '품목명': '%s정 %dmg' % (name, 5 * (i + 1)),
            '성분': name, '규격': '30정', '제약사': makers[i % len(makers)],
            '약가': 500 + 100 * i, '수수료율': 40 + i,
        })
    return out


def dept_res(dept):
    items = []
    for r in BODY:
        if r[0] != dept:
            continue
        성분명, 영문키, 대표, 질환군, 순위 = r[3], r[4], r[5], r[1], r[2]
        prods = products_for(성분명, 3 if 성분명 == '암로디핀' else 2)
        items.append({
            '성분명': 성분명, '영문키': 영문키, '대표제품예': 대표, '질환군': 질환군,
            '순위': int(float(순위)),
            '처방포인트': '%s — %s 케이스 처방 포인트' % (성분명, 질환군),
            '우리제품': prods, '경구제수': 2, '주사제수': 0,
        })
    if not items:
        return None
    return {'dept': dept, 'form': '경구', 'items': items,
            'stats': {'성분수': len(items), '매칭성분': len(items), '경구품목': 1203, '주사품목': 212}}


DEPT_RES = {d: dept_res(d) for d in DEPT_ORDER}
DEPT_RES = {k: v for k, v in DEPT_RES.items() if v}
GUIDE = dict(DEPT_RES)
GUIDE['내과'] = dept_res('내과')
GUIDE['가정의학과'] = dept_res('가정의학과')

MOCK_JS = """
(() => {
  window.__guide = %s;
  window.runServer = function (fn, args, opts) {
    if (fn === 'getDeptGuide') {
      const dept = String((args || [])[0] || '');
      return Promise.resolve(window.__guide[dept] || null);
    }
    if (fn === 'searchGuideIngredients') {
      const opt = (args || [])[0] || {};
      const wantKey = String(opt.성분키 || '');
      const groups = [];
      Object.keys(window.__guide).forEach(function (d) {
        (window.__guide[d].items || []).forEach(function (it) {
          if (wantKey && it.영문키 !== wantKey) return;
          if (groups.some(function (g) { return g.성분키 === it.영문키; })) return;
          groups.push({ 성분키: it.영문키, 성분명: it.성분명, 분류: '테스트',
            제약사수: 3, 품목수: 3, 최고수수료율: 42, 최저약가: 500,
            items: it.우리제품.map(function (p) { return Object.assign({}, p); }) });
        });
      });
      return Promise.resolve({ q: opt.q || '', groups: groups, total성분: groups.length,
        shown성분: groups.length, total품목: groups.length * 3 });
    }
    if (fn === 'searchProductsV14') {
      const q = String((args || [])[0] || '');
      const items = [], groups = [];
      Object.keys(window.__guide).forEach(function (d) {
        (window.__guide[d].items || []).forEach(function (it) {
          if (String(it.성분명).indexOf(q) !== 0 && String(it.대표제품예 || '').indexOf(q) < 0) return;
          if (groups.some(function (g) { return g.key === it.영문키; })) return;
          const prods = it.우리제품.map(function (p) { return Object.assign({ 표: '경구' }, p); });
          items.push.apply(items, prods);
          groups.push({ key: it.영문키, 성분명: it.성분명, 성분한글: it.성분명, 분류: '테스트', items: prods });
        });
      });
      return Promise.resolve({ query: q, total: items.length, items: items.slice(0, 100),
        groups: groups, similar: [] });
    }
    if (fn === 'getSameIngredientProducts') {
      const key = String((args || [])[0] || '');
      let name = '', prods = [];
      Object.keys(window.__guide).forEach(function (d) {
        (window.__guide[d].items || []).forEach(function (it) {
          if (it.영문키 !== key) return;
          name = it.성분명; prods = it.우리제품;
        });
      });
      return Promise.resolve({ key: key, 성분한글: name, 분류: '테스트', items: prods,
        sameGroup: [], thirdParty: [], 금기: {} });
    }
    if (fn === 'searchElpharmaProducts') return Promise.resolve({ items: [], total: 0 });
    if (fn === 'recommendRegimen') return Promise.resolve({ form: '경구', picks: [], summary: {} });
    return Promise.resolve(null);
  };
  window.print = function () {};        // 출력은 #print-area 로만 확인
  STATE.user = { 아이디: 'master', 담당자명: '최충의', 권한: 'MASTER' };
  STATE.isMaster = true;
  STATE.authToken = 'test-token';
  STATE.guestMode = false;
  STATE.settings = { '회사명': '수메디팜', '담당자명': '최충의' };
  STATE.clients = []; STATE.products = []; STATE.today = '2026-12-03'; STATE.currentMonth = '2026-12';
  document.getElementById('login-overlay').classList.add('hidden');
  document.getElementById('setup-overlay').classList.add('hidden');
  updateUserUi(); buildNavMenus();
  return true;
})()
"""

GO_JS = """
(async () => { switchMenu('guide'); await new Promise(r => setTimeout(r, 700)); return true; })()
"""

DESKTOP_SHOT = SHOTS / 'CRM-v1.50-상병코드-데스크톱.png'
PHONE_SHOT = SHOTS / 'CRM-v1.50-상병코드-폰390.png'
SEARCH_SHOT = SHOTS / 'CRM-v1.50-상병코드-검색카드.png'
KCD_SHOT = SHOTS / 'CRM-v1.50-상병코드-조회검색-데스크톱.png'
DRUG_SHOT = SHOTS / 'CRM-v1.50-상병코드-약검색-데스크톱.png'
KCD_PHONE_SHOT = SHOTS / 'CRM-v1.50-상병코드-조회검색-폰390.png'


def main():
    shots = '--shots' in sys.argv
    url = INDEX.as_uri()
    payload = MOCK_JS % json.dumps(GUIDE, ensure_ascii=False)

    with sync_playwright() as p:
        browser = p.chromium.launch()

        # ── 데스크톱 1280
        pc = browser.new_page(viewport={'width': 1280, 'height': 950})
        errs = []
        pc.on('pageerror', lambda e: errs.append(str(e)))
        pc.goto(url)
        pc.wait_for_timeout(300)
        pc.evaluate(payload)
        pc.evaluate(GO_JS)
        check(pc.evaluate("() => STATE.activeMenu") == 'guide', '경구 셋팅 화면으로 가지 않았습니다')

        # 1) 데이터 — 173성분 전부 매핑
        cov = pc.evaluate("""() => {
          const keys = %s;
          const map = KCD_MAP_, nb = KCD_NONBENEFIT_;
          const missing = keys.filter(k => !(map[k] || nb.indexOf(k) !== -1));
          const sizes = {}; Object.keys(map).forEach(k => sizes[k] = map[k].length);
          const badSize = Object.keys(sizes).filter(k => sizes[k] < 1 || sizes[k] > 3);
          const dup = Object.keys(map).filter(k => new Set(map[k]).size !== map[k].length);
          return { keys: keys.length, mapped: Object.keys(map).length, missing: missing,
                   badSize: badSize, dup: dup, nb: nb.length };
        }""" % json.dumps(KEYS, ensure_ascii=False))
        check(not cov['missing'], '매핑 없는 성분: %s' % cov['missing'])
        check(not cov['badSize'], '코드 1~3개가 아닌 성분: %s' % cov['badSize'])
        check(not cov['dup'], '한 성분에 중복 코드: %s' % cov['dup'])
        check(cov['mapped'] + cov['nb'] == cov['keys'],
              '성분 수와 매핑+비급여 수가 다릅니다: %s vs %s' % (cov['mapped'] + cov['nb'], cov['keys']))

        # 2) 코드·상병명이 심평원 마스터와 일치
        codes = pc.evaluate("""() => {
          const out = { unknown: [], mismatch: [], total: 0 };
          const seen = {};
          function scan(c) {
            if (seen[c]) return; seen[c] = 1; out.total++;
            if (!(c in KCD_NAME_)) { out.unknown.push(c); return; }
          }
          Object.keys(KCD_MAP_).forEach(k => KCD_MAP_[k].forEach(scan));
          Object.keys(KCD_DEPT_).forEach(d => Object.keys(KCD_DEPT_[d]).forEach(k => KCD_DEPT_[d][k].forEach(scan)));
          return { unknown: out.unknown, total: out.total, names: KCD_NAME_ };
        }""")
        check(not codes['unknown'], '상병마스터에 없는 코드: %s' % codes['unknown'])
        name_bad = [c for c, n in OFFICIAL.items() if codes['names'].get(c) != n]
        check(not name_bad, '공식 상병명과 다른 코드: %s' % name_bad[:5])
        check(codes['total'] == len(OFFICIAL), '코드 수가 다릅니다: %s vs %s' % (codes['total'], len(OFFICIAL)))
        src = pc.evaluate("() => KCD_SRC_")
        check('KCD-9' in src, '출처 표기가 KCD-9가 아닙니다: %s' % src)

        # 3) 순위 탭 세부내역 — 첫 성분(암로디핀) 칩
        first = pc.evaluate("() => (document.querySelector('#guide-rank-view .grank-name b') || {}).textContent")
        pc.click('#guide-rank-view .grank-row')
        pc.wait_for_timeout(200)
        blk = pc.evaluate("() => { const b = document.querySelector('#guide-rank-view .grank-item.open .grank-kcd'); return b ? b.textContent : ''; }")
        chips = pc.evaluate("() => Array.from(document.querySelectorAll('#guide-rank-view .grank-item.open .grank-kcd .kcd-chip')).map(x => x.textContent.trim())")
        check('추천 상병코드' in blk, '세부내역에 🏷️ 추천 상병코드 블록이 없습니다: %s' % blk[:80])
        check(chips == ['I10 본태성(원발성) 고혈압'], '암로디핀 칩이 I10 본태성(원발성) 고혈압이 아닙니다: %s (첫 성분 %s)' % (chips, first))
        check('KCD-9' in blk, '블록에 KCD-9 출처가 없습니다: %s' % blk[:120])
        if shots:
            pc.screenshot(path=str(DESKTOP_SHOT), full_page=False)

        # 4) 치과 맥락 — 아목시실린은 K04.0 치수염
        pc.evaluate("(async () => { await loadGuideDept('치과'); })()")
        pc.wait_for_timeout(600)
        idx = pc.evaluate("""() => Array.from(document.querySelectorAll('#guide-rank-view .grank-name b')).findIndex(x => x.textContent.trim() === '아목시실린')""")
        check(idx >= 0, '치과 목록에 아목시실린이 없습니다')
        if idx >= 0:
            pc.evaluate("(i) => document.querySelectorAll('#guide-rank-view .grank-row')[i].click()", idx)
            pc.wait_for_timeout(200)
            dchips = pc.evaluate("""() => Array.from(document.querySelectorAll('#guide-rank-view .grank-item.open .grank-kcd .kcd-chip')).map(x => x.textContent.trim())""")
            check(dchips and dchips[0].startswith('K04.0 '), '치과 아목시실린이 K04.0이 아닙니다: %s' % dchips)
            check(any('K04.7' in c for c in dchips), '치과 아목시실린에 K04.7이 없습니다: %s' % dchips)

        # 5) 세팅 묶음 탭 — 성분 행 인라인 칩
        pc.evaluate("() => guideSetView('set')")
        pc.wait_for_timeout(250)
        inline = pc.evaluate("() => Array.from(document.querySelectorAll('#guide-rank-view, .card.guide-main-card .kcd-inline')).map(x => x.textContent.trim())")
        check(any('상병코드' in x and 'K04.0' in x for x in inline), '세팅 묶음에 상병코드 칩이 없습니다: %s' % inline[:3])

        # 6) 성분 검색 카드
        pc.evaluate("() => guideOpenIngredient('amlodipine', '암로디핀')")
        pc.wait_for_timeout(600)
        sres = pc.evaluate("() => { const el = document.getElementById('guide-ing-result'); return el ? el.textContent : ''; }")
        check('I10' in sres and '본태성' in sres, '성분 검색 결과 카드에 상병코드가 없습니다: %s' % sres[:120])
        if shots:
            pc.evaluate("() => { const el = document.getElementById('guide-ing-result'); if (el && el.scrollIntoView) el.scrollIntoView(); }")
            pc.wait_for_timeout(200)
            pc.screenshot(path=str(SEARCH_SHOT), full_page=False)

        # 7) 원장님 안내용 출력
        pc.evaluate("(async () => { await loadGuideDept('치과'); })()")
        pc.wait_for_timeout(500)
        pc.evaluate("() => printGuideSheet()")
        pc.wait_for_timeout(300)
        pr = pc.evaluate("() => { const el = document.getElementById('print-area'); return el ? el.innerHTML : ''; }")
        check('성분별 추천 상병코드' in pr, '출력물에 상병코드 표 제목이 없습니다')
        check('K04.0' in pr and '치수염' in pr, '출력물에 치과 아목시실린 코드가 없습니다')
        check('KCD-9' in pr, '출력물에 KCD-9 출처가 없습니다')
        check('수수료율' not in pr, '출력물에 수수료율이 들어갔습니다')

        # 8) 비회원 — 요율 없이 코드는 보임
        pc.evaluate("""() => { STATE.guestMode = true; STATE.guideOpen = {}; guideSetView('rank'); loadGuideDept('내과'); }""")
        try:
            pc.wait_for_selector('#guide-rank-view .grank-row', timeout=5000)
        except Exception:
            pass
        if pc.evaluate("() => !!document.querySelector('#guide-rank-view .grank-row')"):
            pc.click('#guide-rank-view .grank-row')
            pc.wait_for_timeout(200)
            gchips = pc.evaluate("""() => Array.from(document.querySelectorAll('#guide-rank-view .grank-item.open .grank-kcd .kcd-chip')).map(x => x.textContent.trim())""")
            gbody = pc.evaluate("() => { const b = document.querySelector('#guide-rank-view .grank-item.open .grank-body'); return b ? b.textContent : ''; }")
            check(len(gchips) >= 1, '비회원 화면에 상병코드가 없습니다')
            check('%' not in gbody, '비회원 화면에 요율(%%)이 보입니다: %s' % gbody[:80])
        else:
            check(False, '비회원 모드에서 성분 목록이 비었습니다')

        # 9) 약 검색 화면 — 성분 카드 바로 아래 코드
        pc.evaluate("() => { STATE.guestMode = false; }")
        pc.evaluate("(async () => { switchMenu('drug'); })()")
        pc.wait_for_timeout(500)
        pc.evaluate("(async () => { await searchDrugProducts('암로디핀'); })()")
        pc.wait_for_timeout(600)
        dres = pc.evaluate("() => { const el = document.getElementById('drug-result'); return el ? el.textContent : ''; }")
        check('I10' in dres and '본태성' in dres, '약 검색 결과 카드에 상병코드가 없습니다: %s' % dres[:150])
        dorder = pc.evaluate("""() => {
          const g = document.querySelector('#drug-result .v14-group');
          if (!g) return [];
          return Array.from(g.children).slice(0, 3).map(function (x) { return x.className || x.tagName; });
        }""")
        check(any('grank-kcd' in str(c) for c in dorder), '약 검색 카드에서 코드가 성분명 바로 아래가 아닙니다: %s' % dorder)
        if shots:
            pc.evaluate("() => { const el = document.getElementById('drug-result'); if (el && el.scrollIntoView) el.scrollIntoView({block:'start'}); }")
            pc.wait_for_timeout(250)
            pc.screenshot(path=str(DRUG_SHOT), full_page=False)

        # 10) 동일성분 패널
        pc.evaluate("(async () => { await showSameIngredient('amlodipine'); })()")
        pc.wait_for_timeout(500)
        same = pc.evaluate("() => { const el = document.getElementById('drug-same'); return el ? el.textContent : ''; }")
        check('I10' in same and '추천 상병코드' in same, '동일성분 패널에 상병코드가 없습니다: %s' % same[:120])

        # 11) 처방 입력 — 새 약 추가 검색 결과(성분키 없이 성분명만) 아래 코드
        pc.evaluate("(async () => { switchMenu('prescription'); })()")
        pc.wait_for_timeout(500)
        pc.evaluate("""() => {
          STATE.rxClient = 'S001';
          STATE.rxResults = { query: '아목시', items: [
            { 품목명: '휴온스아목시실린캡슐 500mg', 보험코드: '670603250', 제약사: '휴온스', 약가: 500, 수수료율: 45, 성분명: '아목시실린' }
          ], total: 1 };
          renderRxResults();
        }""")
        pc.wait_for_timeout(200)
        hit = pc.evaluate("() => { const el = document.getElementById('rx-results'); return el ? el.textContent : ''; }")
        check('J06.9' in hit and '추천 상병코드' in hit, '새 약 추가 검색 결과에 상병코드가 없습니다: %s' % hit[:120])

        # 12) 처방 입력 행 아래 코드
        pc.evaluate("""() => {
          STATE.rxRows = [
            { 품목명: '노바스크정 5mg', 보험코드: '641900040', 규격: '30정', 제약사: '한국화이자', 약가: 800, 수수료율: 40, 수량: 10, 성분명: '암로디핀' }
          ];
          renderRxRows();
        }""")
        pc.wait_for_timeout(200)
        rxrow = pc.evaluate("() => { const el = document.getElementById('rx-rows'); return el ? el.textContent : ''; }")
        check('I10' in rxrow and '추천 상병코드' in rxrow, '처방 입력 줄에 상병코드가 없습니다: %s' % rxrow[:120])

        # 13) 🛒 담은 품목 목록 — 품목명 아래 코드
        pc.evaluate("(async () => { switchMenu('guide'); })()")
        pc.wait_for_timeout(600)
        pc.evaluate("""() => {
          STATE.guidePick = {}; STATE.guidePending = [];
          guideCacheProduct_({ 보험코드: '641900040', 품목명: '노바스크정 5mg', 성분키: 'amlodipine', 성분명: '암로디핀',
                               규격: '30정', 제약사: '한국화이자', 약가: 800, 수수료율: 40 });
          STATE.guidePick['641900040'] = true;
          renderGuidePicked();
        }""")
        pc.wait_for_timeout(250)
        picked = pc.evaluate("() => { const el = document.getElementById('guide-picked'); return el ? el.textContent : ''; }")
        check('I10' in picked and '추천 상병코드' in picked, '담은 품목 목록에 상병코드가 없습니다: %s' % picked[:150])

        # 14) 🏷️ 상병코드 조회·검색 카드 — 역방향(코드→추천 약제)
        check(pc.evaluate("() => !!document.getElementById('guide-kcd-q')"), '상병코드 조회·검색 카드가 없습니다')
        pc.fill('#guide-kcd-q', '고혈압')
        pc.wait_for_timeout(700)
        kr = pc.evaluate("() => { const el = document.getElementById('guide-kcd-result'); return el ? el.textContent : ''; }")
        check('I10' in kr and '본태성' in kr and '암로디핀' in kr, '상병명(고혈압) 검색 결과가 이상합니다: %s' % kr[:160])
        pc.fill('#guide-kcd-q', 'I109')
        pc.wait_for_timeout(500)
        kr2 = pc.evaluate("() => { const el = document.getElementById('guide-kcd-result'); return el ? el.textContent : ''; }")
        check('I10.9' in kr2, '코드(I109) 검색이 되지 않습니다: %s' % kr2[:120])
        pc.fill('#guide-kcd-q', '요통')
        pc.wait_for_timeout(500)
        kr3 = pc.evaluate("() => { const el = document.getElementById('guide-kcd-result'); return el ? el.textContent : ''; }")
        check('M54.56' in kr3, '상병명(요통) 검색이 되지 않습니다: %s' % kr3[:120])
        pc.fill('#guide-kcd-q', '아목시실린')
        pc.wait_for_timeout(500)
        kr4 = pc.evaluate("() => { const el = document.getElementById('guide-kcd-result'); return el ? el.textContent : ''; }")
        check('J06.9' in kr4, '성분명(아목시실린) 검색이 되지 않습니다: %s' % kr4[:120])

        # 성분 블록 — 요율 높은 1~2개만, 누르면 동일성분 전체
        pc.fill('#guide-kcd-q', '고혈압')
        pc.wait_for_timeout(800)
        blk = pc.evaluate("""() => {
          const res = document.querySelector('#guide-kcd-result .kcd-res');
          if (!res) return null;
          const ing = Array.from(res.querySelectorAll('.kcd-ing')).find(x => (x.textContent || '').indexOf('암로디핀') !== -1);
          if (!ing) return null;
          return {
            rows: ing.querySelectorAll('.kcd-prow').length,
            more: (ing.querySelector('.kcd-more') || {}).textContent || '',
            rates: Array.from(ing.querySelectorAll('.kcd-prate')).map(x => x.textContent.trim()),
            names: Array.from(ing.querySelectorAll('.kcd-pname')).map(x => x.textContent.trim()),
            addBtns: ing.querySelectorAll('.kcd-padd').length
          };
        }""")
        check(blk is not None, '상병코드 결과에 암로디핀 성분 블록이 없습니다')
        if blk:
            check(blk['rows'] == 2, '성분 블록이 요율 상위 2개만 보여 주지 않습니다: %s' % blk['rows'])
            check(blk['rates'] == ['42%', '41%'], '요율 높은 순 2개가 아닙니다: %s' % blk['rates'])
            check('동일성분 3개 전체 보기' in blk['more'], '동일성분 전체 보기 버튼이 없습니다: %s' % blk['more'])
            check(blk['addBtns'] == 2, '대표 품목마다 담기 버튼이 없습니다: %s' % blk['addBtns'])
        # 대표 약제를 누르면 그 성분 우리 품목 전체
        pc.evaluate("() => { const b = Array.from(document.querySelectorAll('#guide-kcd-result .kcd-ing')).find(x => (x.textContent||'').indexOf('암로디핀') !== -1); const btn = b && b.querySelector('.kcd-pname'); if (btn) btn.click(); }")
        pc.wait_for_timeout(400)
        exp = pc.evaluate("""() => {
          const ing = Array.from(document.querySelectorAll('#guide-kcd-result .kcd-ing')).find(x => (x.textContent || '').indexOf('암로디핀') !== -1);
          return ing ? { rows: ing.querySelectorAll('.kcd-prow').length, meta: Array.from(ing.querySelectorAll('.kcd-pmeta')).map(x => x.textContent) } : null;
        }""")
        check(exp and exp['rows'] == 3, '대표 약제를 눌렀을 때 동일성분 전체가 펼쳐지지 않습니다: %s' % (exp and exp['rows']))
        check(exp and any('한미약품' in m for m in exp['meta']), '펼친 품목에 제약사가 함께 보이지 않습니다: %s' % (exp and exp['meta']))
        pc.evaluate("() => { const b = Array.from(document.querySelectorAll('#guide-kcd-result .kcd-ing')).find(x => (x.textContent||'').indexOf('암로디핀') !== -1); const btn = b && b.querySelector('.kcd-pname'); if (btn) btn.click(); }")
        pc.wait_for_timeout(300)
        check(pc.evaluate("() => { const ing = Array.from(document.querySelectorAll('#guide-kcd-result .kcd-ing')).find(x => (x.textContent||'').indexOf('암로디핀') !== -1); return ing ? ing.querySelectorAll('.kcd-prow').length : 0; }") == 2,
              '다시 누르면 접혀서 2개로 돌아와야 합니다')
        # 대표 품목 [💊 담기]
        pc.evaluate("() => { STATE.guidePending = []; }")
        pc.evaluate("() => { const b = document.querySelector('#guide-kcd-result .kcd-padd'); if (b) b.click(); }")
        pc.wait_for_timeout(300)
        check(pc.evaluate("() => (STATE.guidePending || []).length") == 1, '상병코드 결과의 [💊 담기]가 동작하지 않습니다')
        pc.evaluate("() => { STATE.guidePending = []; STATE.guidePick = {}; renderGuidePicked(); }")
        # 세부내역 링크
        pc.evaluate("() => { STATE.guideIngData = null; renderGuideIngResult(); }")
        pc.evaluate("() => { const b = Array.from(document.querySelectorAll('#guide-kcd-result .kcd-ing')).find(x => (x.textContent||'').indexOf('암로디핀') !== -1); const btn = b && b.querySelector('.kcd-ing-open'); if (btn) btn.click(); }")
        pc.wait_for_timeout(700)
        moved = pc.evaluate("() => { const el = document.getElementById('guide-ing-result'); return el ? el.textContent : ''; }")
        check('암로디핀' in moved, '성분 세부내역 링크가 성분 검색으로 이어지지 않습니다: %s' % moved[:120])
        # 비회원 — 요율 없이 상위 품목만
        pc.evaluate("() => { STATE.guestMode = true; renderKcdResult(); }")
        pc.wait_for_timeout(400)
        gres = pc.evaluate("() => { const el = document.getElementById('guide-kcd-result'); return el ? el.textContent : ''; }")
        check('%' not in gres, '비회원 상병코드 결과에 요율이 보입니다: %s' % gres[:120])
        check('암로디핀' in gres, '비회원 상병코드 결과에 추천 성분이 없습니다')
        pc.evaluate("() => { STATE.guestMode = false; renderKcdResult(); }")
        if shots:
            pc.wait_for_timeout(3200)          # 토스트가 사라진 뒤에 찍습니다
            pc.fill('#guide-kcd-q', '고혈압')
            pc.wait_for_timeout(800)
            pc.evaluate("() => { const el = document.getElementById('guide-kcd-q'); const c = el && el.closest('.card'); if (c && c.scrollIntoView) c.scrollIntoView({block:'center'}); }")
            pc.wait_for_timeout(300)
            pc.screenshot(path=str(KCD_SHOT), full_page=False)

        check(not errs, '데스크톱 페이지 오류: %s' % errs[:2])
        pc.close()

        # ── 폰 390
        ph = browser.new_page(viewport={'width': 390, 'height': 844})
        perrs = []
        ph.on('pageerror', lambda e: perrs.append(str(e)))
        ph.goto(url)
        ph.wait_for_timeout(300)
        ph.evaluate(payload)
        ph.evaluate(GO_JS)
        ph.click('#guide-rank-view .grank-row')
        ph.wait_for_timeout(250)
        pchips = ph.evaluate("""() => Array.from(document.querySelectorAll('#guide-rank-view .grank-item.open .grank-kcd .kcd-chip')).map(x => x.textContent.trim())""")
        check(len(pchips) >= 1, '폰 화면에 상병코드 칩이 없습니다')
        sw = ph.evaluate("() => Math.max(document.documentElement.scrollWidth, document.body.scrollWidth)")
        check(sw <= 392, '폰(390) 가로 스크롤이 생겼습니다: scrollWidth=%s' % sw)
        chip_over = ph.evaluate("""() => Array.from(document.querySelectorAll('.grank-kcd .kcd-chip')).some(function (c) {
            const r = c.getBoundingClientRect(); return r.right > window.innerWidth + 1 || r.left < -1;
        })""")
        check(not chip_over, '폰에서 칩이 화면 밖으로 나갔습니다')
        ph.fill('#guide-kcd-q', '고혈압')
        ph.wait_for_timeout(900)
        pkr = ph.evaluate("() => { const el = document.getElementById('guide-kcd-result'); return el ? el.textContent : ''; }")
        check('I10' in pkr, '폰에서 상병코드 검색이 되지 않습니다: %s' % pkr[:100])
        psw2 = ph.evaluate("() => Math.max(document.documentElement.scrollWidth, document.body.scrollWidth)")
        check(psw2 <= 392, '폰 상병코드 결과에서 가로 스크롤이 생겼습니다: %s' % psw2)
        check(not perrs, '폰 페이지 오류: %s' % perrs[:2])
        if shots:
            ph.screenshot(path=str(PHONE_SHOT), full_page=False)
            ph.locator("xpath=//div[contains(@class,'card')][.//input[@id='guide-kcd-q']]").screenshot(path=str(KCD_PHONE_SHOT))
        ph.close()
        browser.close()

    print('=' * 62)
    if fails:
        print('실패 %d / 검사 %d' % (len(fails), checks))
        for f in fails:
            print(' -', f)
    else:
        print('v1.50 성분별 추천 상병코드 검사: %d개 모두 통과' % checks)
    print('=' * 62)
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
