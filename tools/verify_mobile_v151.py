#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
v1.51 폰(390) 표 → 카드형 2단 행 검증 (Playwright · 오프라인)
-------------------------------------------------------------------
index.html 을 file:// 로 열고 시트 서버(runServer)만 fixture 로 바꿔 확인합니다.

 1) 폰(390): 💊 경구·처방 → 성분 검색 품목 표를 펼쳤을 때
    · 문서·카드 어디에도 좌우 스크롤(넘침)이 없다 (scrollWidth <= clientWidth)
    · 품목 카드에 체크·품목명·제약사·규격·보험코드·약가·수수료율·[담기]가 모두 보인다
    · 화면 밖으로 나간 요소(td/th/카드 텍스트) 0
 2) 폰: 🛒 담은 품목 목록 133개
    · 제목(🛒 담은 품목 목록 + 총 133개)이 눌려 세로로 찢어지지 않는다(한 줄, 폭 300px 이상)
    · 버튼은 제목 아래 줄에, 목록은 카드형으로 잘림 없이 한 화면 폭
    · 표(.table-wrap)는 폰에서 숨고 카드(.mi-list)만 보인다
 3) 폰: 🎯 추천 세팅 — 카드형, 가로 넘침 0
 4) 폰: 🔍 약 검색·고시 결과 — 카드형, 가로 넘침 0
 5) 데스크톱(1280): 표 레이아웃 그대로(카드 숨김), 표가 정상 렌더
 6) 두 화면 모두 페이지 오류 0
 7) 스크린샷: downloads/CRM-v1.51-모바일-한화면.png (+ 보조 컷)

사용: LD_LIBRARY_PATH=/workspace/.local/browser-libs/usr/lib/x86_64-linux-gnu \
      python3 tools/verify_mobile_v151.py [--shots]
"""
import json
import pathlib
import sys

from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).resolve().parent
PROJECT = HERE.parent
INDEX = PROJECT / 'index.html'
SHOTS = PROJECT.parent.parent / 'downloads'

sys.path.insert(0, str(HERE))
import probe_mobile_overflow as PM  # noqa: E402  (진료과성분 fixture·mock 재사용)
import probe_drug_overflow as PD  # noqa: E402

fails = []
checks = 0


def check(cond, label):
    global checks
    checks += 1
    if not cond:
        fails.append(label)


MEASURE = """() => {
  const visible = (el) => el && el.offsetParent !== null;
  const wraps = [];
  document.querySelectorAll('.table-wrap').forEach(function (w) {
    if (!visible(w)) return;
    wraps.push({ sw: w.scrollWidth, cw: w.clientWidth,
      head: Array.from(w.querySelectorAll('thead th')).map(t => (t.textContent||'').trim()).join('|') });
  });
  const over = [];
  document.querySelectorAll('td, th, .mi, .mi-name, .mi-sub, .mi-meta, .kcd-chip, .badge').forEach(function (c) {
    if (!visible(c)) return;
    const r = c.getBoundingClientRect();
    if (r.right > window.innerWidth + 1 || r.left < -1) {
      over.push({ cls: c.className, txt: (c.textContent || '').trim().slice(0, 20) });
    }
  });
  return {
    doc: Math.max(document.documentElement.scrollWidth, document.body.scrollWidth),
    win: window.innerWidth,
    wraps: wraps,
    nOver: over.length,
    over: over.slice(0, 8)
  };
}"""

MK_133 = """() => {
  STATE.guidePending = []; STATE.guidePick = {};
  const codes = [];
  const names = ['암로디핀', '라베프라졸', '아토르바스타틴', '로수바스타틴', '메트포르민'];
  for (let i = 0; i < 133; i++) {
    const code = '6' + String(40000000 + i * 137);
    guideCacheProduct_({ 보험코드: code, 품목명: '노바스크정 ' + (i % 7 + 1) + 'mg (' + i + ')',
      성분명: names[i % names.length], 성분키: 'amlodipine', 규격: '30정',
      제약사: ['한국화이자제약', '한미약품', '대웅제약', '종근당'][i % 4],
      약가: 800 + i, 수수료율: 40 + (i % 5) });
    codes.push(code);
  }
  STATE.guidePending = codes;
  renderGuidePicked();
  return guidePickedList_().length;
}"""


def run_phone(browser, shots):
    url = INDEX.as_uri()
    payload = PM.MOCK_JS % json.dumps(PM.GUIDE, ensure_ascii=False)
    pg = browser.new_page(viewport={'width': 390, 'height': 844}, device_scale_factor=2)
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url)
    pg.wait_for_timeout(300)
    pg.evaluate(payload)
    pg.evaluate("(async () => { switchMenu('guide'); await new Promise(r=>setTimeout(r,700)); })()")
    check(pg.evaluate("() => STATE.activeMenu") == 'guide', '폰: 경구 셋팅 화면으로 가지 않았습니다')

    # ── 1) 성분 검색 품목 표 펼치기
    pg.evaluate("(async () => { await guideOpenIngredient('amlodipine', '암로디핀'); })()")
    pg.wait_for_timeout(900)
    pg.evaluate("() => { const g = STATE.guideIngData && STATE.guideIngData.groups[0]; if (g) STATE.guideIngOpen[guideIngGroupKey_(g)] = true; renderGuideIngResult(); }")
    pg.wait_for_timeout(400)

    m = pg.evaluate(MEASURE)
    check(m['doc'] <= m['win'] + 2, '폰(390) 문서 가로 스크롤: doc=%s win=%s' % (m['doc'], m['win']))
    bad_wrap = [w for w in m['wraps'] if w['sw'] > w['cw'] + 1]
    check(not bad_wrap, '폰(390) 표 안쪽 가로 스크롤: %s' % bad_wrap[:2])
    check(m['nOver'] == 0, '폰(390) 화면 밖으로 나간 요소: %s' % m['over'][:4])

    # 품목 카드에 모든 항목이 보이는가 (첫 품목: 이엘파마 · 30정 · 653403271 · 500원 · 40%)
    card = pg.evaluate("""() => {
      const el = document.querySelector('#guide-ing-result .mi');
      if (!el) return null;
      return { txt: el.textContent.replace(/\\s+/g, ' ').trim(),
               hasChk: !!el.querySelector('input[type=checkbox]'),
               hasAdd: !!el.querySelector('[data-guide-kind=add]'),
               tableShown: !!document.querySelector('#guide-ing-result .table-wrap') &&
                           getComputedStyle(document.querySelector('#guide-ing-result .table-wrap')).display !== 'none' };
    }""")
    check(card is not None, '폰: 성분 품목 카드(.mi)가 없습니다')
    if card:
        for word in ['암로디핀정', '이엘파마', '30정', '653403271', '500원', '40%']:
            check(word in card['txt'], '폰: 성분 품목 카드에 «%s»가 없습니다 — %s' % (word, card['txt'][:60]))
        check(card['hasChk'], '폰: 성분 품목 카드에 체크박스가 없습니다')
        check(card['hasAdd'], '폰: 성분 품목 카드에 [담기] 버튼이 없습니다')
        check(not card['tableShown'], '폰: 성분 품목 표(데스크톱용)가 아직 보입니다')
    if shots:
        pg.evaluate("""() => { const s = document.createElement('style');
          s.textContent = '.mobile-header,.group-tabs,.mobile-nav{display:none!important}.app-main{padding-top:8px!important}';
          document.head.appendChild(s); }""")
        pg.wait_for_timeout(150)
        pg.locator('#guide-ing-result .card').first.screenshot(path=str(SHOTS / 'CRM-v1.51-성분표-폰390.png'))
        pg.reload()
        pg.wait_for_timeout(300)
        pg.evaluate(payload)
        pg.evaluate("(async () => { switchMenu('guide'); await new Promise(r=>setTimeout(r,700)); })()")
        pg.evaluate("(async () => { await guideOpenIngredient('amlodipine', '암로디핀'); })()")
        pg.wait_for_timeout(900)
        pg.evaluate("() => { const g = STATE.guideIngData && STATE.guideIngData.groups[0]; if (g) STATE.guideIngOpen[guideIngGroupKey_(g)] = true; renderGuideIngResult(); }")
        pg.wait_for_timeout(300)

    # ── 2) 담은 품목 목록 133개
    n = pg.evaluate(MK_133)
    pg.wait_for_timeout(400)
    check(n == 133, '폰: 담은 품목이 133개가 아닙니다 (%s)' % n)
    m2 = pg.evaluate(MEASURE)
    check(m2['doc'] <= m2['win'] + 2, '폰: 담은 목록에서 문서 가로 스크롤: %s' % m2['doc'])
    bad2 = [w for w in m2['wraps'] if w['sw'] > w['cw'] + 1]
    check(not bad2, '폰: 담은 목록 표 안쪽 가로 스크롤: %s' % bad2[:2])
    check(m2['nOver'] == 0, '폰: 담은 목록에서 화면 밖 요소: %s' % m2['over'][:4])

    head = pg.evaluate("""() => {
      const card = document.getElementById('guide-picked-card');
      if (!card) return null;
      const title = card.querySelector('.card-title > span');
      const box = title.getBoundingClientRect();
      const badge = card.querySelector('.card-title .badge');
      const btns = card.querySelectorAll('.card-title .btn');
      const b0 = btns.length ? btns[0].getBoundingClientRect() : null;
      const list = card.querySelector('.mi-list');
      const table = card.querySelector('.table-wrap');
      return {
        titleText: (title.textContent || '').replace(/\\s+/g, ' ').trim(),
        titleW: Math.round(box.width), titleH: Math.round(box.height),
        titleTop: Math.round(box.top), firstBtnTop: b0 ? Math.round(b0.top) : null,
        badgeInTitle: !!(badge && title.contains(badge)),
        listVisible: !!list && getComputedStyle(list).display !== 'none',
        tableVisible: !!table && getComputedStyle(table).display !== 'none',
        cards: card.querySelectorAll('.mi').length,
        cardW: Math.round(card.clientWidth), cardSW: card.scrollWidth
      };
    }""")
    check(head is not None, '폰: 담은 품목 목록 카드가 없습니다')
    if head:
        check('총 133개' in head['titleText'], '폰: 제목에 «총 133개»가 없습니다 — %s' % head['titleText'])
        check(head['titleW'] >= 300, '폰: 제목이 눌려 좁습니다 (%spx)' % head['titleW'])
        check(head['titleH'] <= 30, '폰: 제목이 여러 줄로 찢어졌습니다 (높이 %spx)' % head['titleH'])
        check(head['badgeInTitle'], '폰: 총 개수 배지가 제목 밖으로 밀렸습니다')
        check(head['firstBtnTop'] is not None and head['firstBtnTop'] > head['titleTop'] + 18,
              '폰: 버튼 줄이 제목과 같은 줄에 있습니다')
        check(head['listVisible'], '폰: 담은 목록 카드(.mi-list)가 보이지 않습니다')
        check(not head['tableVisible'], '폰: 담은 목록 표(데스크톱용)가 아직 보입니다')
        check(head['cards'] == 133, '폰: 담은 목록 카드 수가 133이 아닙니다 (%s)' % head['cards'])
        check(head['cardSW'] <= head['cardW'] + 1, '폰: 담은 목록 카드가 가로로 넘칩니다 (%s>%s)' % (head['cardSW'], head['cardW']))

    # 첫 카드에 품목명·성분·제약사·보험코드·약가·수수료율·빼기가 다 있는가
    pc0 = pg.evaluate("""() => {
      const el = document.querySelector('#guide-picked-card .mi');
      if (!el) return null;
      return { txt: el.textContent.replace(/\\s+/g, ' ').trim(), hasRemove: !!el.querySelector('button') };
    }""")
    if pc0:
        for word in ['노바스크정', '암로디핀', '한국화이자제약', '640000000', '800원', '40%']:
            check(word in pc0['txt'], '폰: 담은 목록 카드에 «%s»가 없습니다 — %s' % (word, pc0['txt'][:70]))
        check(pc0['hasRemove'], '폰: 담은 목록 카드에 [✕ 빼기]가 없습니다')

    # ── 2-b) 카드 조작이 실제로 동작하는가 (체크·＋ 담기·✕ 빼기)
    pg.evaluate("() => { STATE.guidePick = {}; STATE.guidePending = []; guideSyncPickUI_(); guideSyncPendingUI_(); }")
    pg.wait_for_timeout(250)
    before = pg.evaluate("() => guidePickedList_().length")
    pg.evaluate("() => document.querySelector('#guide-ing-result .mi-chk').click()")
    pg.wait_for_timeout(250)
    after_chk = pg.evaluate("() => guidePickedList_().length")
    check(after_chk == before + 1, '폰: 카드 체크로 담은 목록이 늘지 않았습니다 (%s→%s)' % (before, after_chk))
    pg.evaluate("() => document.querySelector('#guide-ing-result .mi-add').click()")
    pg.wait_for_timeout(250)
    addLabel = pg.evaluate("() => document.querySelector('#guide-ing-result .mi-add').textContent.trim()")
    check('담김' in addLabel, '폰: [＋ 담기]를 눌렀는데 카드 버튼이 «%s»입니다' % addLabel)
    pg.evaluate("() => { const b = document.querySelector('#guide-picked-card .mi-side button'); if (b) b.click(); }")
    pg.wait_for_timeout(250)
    after_rm = pg.evaluate("() => guidePickedList_().length")
    check(after_rm == after_chk - 1, '폰: ✕ 빼기로 담은 목록이 줄지 않았습니다 (%s→%s)' % (after_chk, after_rm))
    pg.evaluate("() => { STATE.guidePick = {}; STATE.guidePending = []; guideSyncPickUI_(); guideSyncPendingUI_(); }")
    pg.wait_for_timeout(200)

    # ── 3) 추천 세팅
    pg.evaluate("(async () => { runGuideRecommend(); })()")
    pg.wait_for_timeout(1200)
    m3 = pg.evaluate(MEASURE)
    check(m3['doc'] <= m3['win'] + 2, '폰: 추천 세팅에서 가로 스크롤: %s' % m3['doc'])
    bad3 = [w for w in m3['wraps'] if w['sw'] > w['cw'] + 1]
    check(not bad3, '폰: 추천 세팅 표 안쪽 가로 스크롤: %s' % bad3[:2])
    rec = pg.evaluate("""() => {
      const el = document.querySelector('#guide-recommend .mi');
      if (!el) return null;
      return { txt: el.textContent.replace(/\\s+/g, ' ').trim(),
               tableVisible: (function () {
                 const t = document.querySelector('#guide-recommend .table-wrap');
                 return !!t && getComputedStyle(t).display !== 'none';
               })() };
    }""")
    check(rec is not None, '폰: 추천 세팅 카드(.mi)가 없습니다')
    if rec:
        for word in ['암로디핀정', '30정', '이엘파마', '500원', '40%']:
            check(word in rec['txt'], '폰: 추천 카드에 «%s»가 없습니다 — %s' % (word, rec['txt'][:70]))
        check(not rec['tableVisible'], '폰: 추천 세팅 표가 아직 보입니다')

    check(not errs, '폰 페이지 오류: %s' % errs[:2])

    # ── 3-b) 순위·세팅 묶음 아코디언도 390에서 넘치지 않는가
    pg.evaluate("() => { STATE.guideOpen = {}; guideSetView('rank'); }")
    pg.wait_for_timeout(300)
    if pg.evaluate("() => !!document.querySelector('#guide-rank-view .grank-row')"):
        pg.evaluate("() => document.querySelector('#guide-rank-view .grank-row').click()")
        pg.wait_for_timeout(250)
    m4 = pg.evaluate(MEASURE)
    check(m4['doc'] <= m4['win'] + 2, '폰: 순위 아코디언에서 가로 스크롤 %s' % m4['doc'])
    check(m4['nOver'] == 0, '폰: 순위 세부내역에서 화면 밖 요소 %s' % m4['over'][:3])
    pg.evaluate("() => guideSetView('set')")
    pg.wait_for_timeout(350)
    m5 = pg.evaluate(MEASURE)
    check(m5['doc'] <= m5['win'] + 2, '폰: 세팅 묶음에서 가로 스크롤 %s' % m5['doc'])
    check(m5['nOver'] == 0, '폰: 세팅 묶음에서 화면 밖 요소 %s' % m5['over'][:3])

    # ── 3-c) 🏷️ 상병코드 조회·검색 결과
    pg.evaluate("() => guideSetView('rank')")
    pg.fill('#guide-kcd-q', '고혈압')
    pg.wait_for_timeout(1200)
    m6 = pg.evaluate(MEASURE)
    check(m6['doc'] <= m6['win'] + 2, '폰: 상병코드 결과에서 가로 스크롤 %s' % m6['doc'])
    check(m6['nOver'] == 0, '폰: 상병코드 결과에서 화면 밖 요소 %s' % m6['over'][:3])
    pg.fill('#guide-kcd-q', '')
    pg.wait_for_timeout(200)
    check(not errs, '폰 페이지 오류(2): %s' % errs[:2])

    # ── 최종 스크린샷: 담은 목록 + 위쪽 성분 표가 한 화면 폭에
    if shots:
        pg.evaluate(MK_133)          # 조작 검사로 비운 담은 목록을 다시 133개로
        pg.wait_for_timeout(400)
        pg.evaluate("""() => {
          const el = document.getElementById('guide-picked-card');
          if (!el) return;
          const y = el.getBoundingClientRect().top + window.scrollY - 205;   /* 고정 헤더·탭 아래로 */
          window.scrollTo(0, Math.max(0, y));
        }""")
        pg.wait_for_timeout(400)
        pg.screenshot(path=str(SHOTS / 'CRM-v1.51-모바일-한화면.png'))
        pg.locator('#guide-picked-card').screenshot(path=str(SHOTS / 'CRM-v1.51-담은목록-폰390.png'))
    pg.close()
    return errs


def run_desktop(browser, shots):
    url = INDEX.as_uri()
    payload = PM.MOCK_JS % json.dumps(PM.GUIDE, ensure_ascii=False)
    pc = browser.new_page(viewport={'width': 1280, 'height': 950})
    errs = []
    pc.on('pageerror', lambda e: errs.append(str(e)))
    pc.goto(url)
    pc.wait_for_timeout(300)
    pc.evaluate(payload)
    pc.evaluate("(async () => { switchMenu('guide'); await new Promise(r=>setTimeout(r,700)); })()")
    pc.evaluate("(async () => { await guideOpenIngredient('amlodipine', '암로디핀'); })()")
    pc.wait_for_timeout(900)
    pc.evaluate(MK_133)
    pc.wait_for_timeout(300)
    st = pc.evaluate("""() => {
      const ing = document.querySelectorAll('#guide-ing-result table');
      const picked = document.querySelector('#guide-picked-card .table-wrap');
      const cards = document.querySelectorAll('#guide-picked-card .mi-list');
      return {
        ingTables: ing.length,
        ingHeaders: ing.length ? Array.from(ing[0].querySelectorAll('thead th')).map(t => t.textContent.trim()) : [],
        pickedVisible: !!picked && getComputedStyle(picked).display !== 'none',
        pickedRows: picked ? picked.querySelectorAll('tbody tr').length : 0,
        mobileHidden: cards.length ? getComputedStyle(cards[0]).display === 'none' : true
      };
    }""")
    check(st['ingTables'] >= 1, '데스크톱: 성분 품목 표가 사라졌습니다')
    check(st['ingHeaders'] == ['선택', '품목명', '제약사', '규격', '보험코드', '약가', '수수료율', '담기'],
          '데스크톱: 성분 표 머리글이 바뀌었습니다 — %s' % st['ingHeaders'])
    check(st['pickedVisible'], '데스크톱: 담은 목록 표가 숨겨졌습니다')
    check(st['pickedRows'] == 133, '데스크톱: 담은 목록 표 행이 133이 아닙니다 (%s)' % st['pickedRows'])
    check(st['mobileHidden'], '데스크톱: 모바일 카드(.mi-list)가 보입니다')
    check(not errs, '데스크톱 페이지 오류: %s' % errs[:2])
    if shots:
        pc.screenshot(path=str(SHOTS / 'CRM-v1.51-데스크톱-표유지.png'))
    pc.close()
    return errs


def run_drug_phone(browser, shots):
    url = INDEX.as_uri()
    pg = browser.new_page(viewport={'width': 390, 'height': 844}, device_scale_factor=2)
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url)
    pg.wait_for_timeout(300)
    pg.evaluate(PD.MOCK_JS)
    pg.evaluate("(async () => { switchMenu('drug'); await new Promise(r=>setTimeout(r,600)); })()")
    pg.evaluate("(async () => { await searchDrugProducts('암로디핀'); })()")
    pg.wait_for_timeout(900)
    m = pg.evaluate(MEASURE)
    check(m['doc'] <= m['win'] + 2, '폰 약 검색: 가로 스크롤 %s' % m['doc'])
    bad = [w for w in m['wraps'] if w['sw'] > w['cw'] + 1]
    check(not bad, '폰 약 검색: 표 안쪽 가로 스크롤 %s' % bad[:2])
    check(m['nOver'] == 0, '폰 약 검색: 화면 밖 요소 %s' % m['over'][:3])
    dr = pg.evaluate("""() => {
      const el = document.querySelector('#drug-result .mi');
      if (!el) return null;
      return { txt: el.textContent.replace(/\\s+/g, ' ').trim(),
               t: !!document.querySelector('#drug-result .mi-list') };
    }""")
    check(dr is not None, '폰 약 검색: 카드(.mi)가 없습니다')
    if dr:
        for word in ['노바스크정', '한국화이자제약', '30정/병', '641900040', '800원', '40%']:
            check(word in dr['txt'], '폰 약 검색 카드에 «%s»가 없습니다 — %s' % (word, dr['txt'][:70]))
    check(not errs, '폰 약 검색 페이지 오류: %s' % errs[:2])
    if shots:
        pg.evaluate("""() => { const s = document.createElement('style');
          s.textContent = '.mobile-header,.group-tabs,.mobile-nav{display:none!important}.app-main{padding-top:8px!important}';
          document.head.appendChild(s); }""")
        pg.wait_for_timeout(150)
        pg.locator('#drug-result .card').first.screenshot(path=str(SHOTS / 'CRM-v1.51-약검색-폰390.png'))
    pg.close()
    return errs


def main():
    shots = '--shots' in sys.argv
    with sync_playwright() as p:
        b = p.chromium.launch()
        run_phone(b, shots)
        run_desktop(b, shots)
        run_drug_phone(b, shots)
        b.close()

    print('=' * 64)
    if fails:
        print('실패 %d / 검사 %d' % (len(fails), checks))
        for f in fails:
            print(' -', f)
    else:
        print('v1.51 폰 표→카드 검사: %d개 모두 통과' % checks)
    print('=' * 64)
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
