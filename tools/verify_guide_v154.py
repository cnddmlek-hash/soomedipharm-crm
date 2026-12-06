#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
v1.54 💊 경구 셋팅 — 전 진료과 «세부 질환군» 칩 검증 (Playwright · 오프라인)
--------------------------------------------------------------------
index.html 을 file:// 로 열고, 시트 서버 호출(runServer)만 `진료과성분` fixture 로 바꿔 확인합니다.
fixture `tools/fixtures/진료과성분_v154.json` 은 2026-12-06 실제 시트(`CSO_미니CRM` › `진료과성분`)를
그대로 내려받아 만든 것이라, 시트 B열(질환군) 120행 재분류 결과가 화면에 어떻게 나오는지 그대로 봅니다.

 1) 버전 v1.54 · sw.js 캐시 v47 (타이틀·헤더·모바일 헤더·APP_VERSION)
 2) 4개 과(정형외과·이비인후과·신경과·마취통증의학과) 세부 질환군 칩:
    과 이름 라벨 + 전체 + 질환군 칩(성분 수 배지) · 성분 많은 분류부터 · 칩 수/성분 수 합계 일치
 3) 칩을 실제로 눌러 필터링: 제목 「과 · 질환군」, 성분 수·성분명이 그 질환군과 정확히 일치, 전체로 복귀
 4) 진료과 11개 모두 세부 칩이 뜨고, 내과·가정의학과 5칩은 그대로(세부 패널 없음)
 5) [순위 | 세팅 묶음] 전환 · KCD-9 추천 상병코드 · 비회원 요율 숨김
 6) 폰(390)·PC(1280) 가로 넘침 0 · 오류 0 · 스크린샷 downloads/

사용: LD_LIBRARY_PATH=/workspace/.local/browser-libs/usr/lib/x86_64-linux-gnu \
      python3 tools/verify_guide_v154.py [--shots]
"""
import json
import pathlib
import re
import sys

from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).resolve().parent
PROJECT = HERE.parent
INDEX = PROJECT / 'index.html'
ROWS_F = HERE / 'fixtures' / '진료과성분_v154.json'
SHOTS = PROJECT.parent.parent / 'downloads'

fails = []
checks = 0


def check(cond, label):
    global checks
    checks += 1
    if not cond:
        fails.append(label)


# --- 시트 `진료과성분`(실제 시트 스냅샷) 으로 서버 응답을 만듭니다 -------------------------
ROWS = json.load(open(ROWS_F, encoding='utf-8'))
HEAD = ROWS[0]
BODY = ROWS[1:]
MAKERS = ['이엘파마', '한미약품', '대웅제약', '종근당', '유한양행', '일동제약']

GROUP_CAT = {
    '고혈압·이상지질혈증': '순환기', '고지혈증': '순환기', '만성질환 관리': '순환기',
    '당뇨병': '내분비', '통풍·골다공증': '내분비',
    '소화기·위염': '소화기', '간·담도': '소화기',
    '비만·대사': '비만·대사·피로', '영양·피로': '비만·대사·피로',
}
ING_CAT = {'메트포르민': '내분비', '레보티록신': '내분비'}


def cat_of(성분명, 질환군):
    if ING_CAT.get(성분명):
        return ING_CAT[성분명]
    if GROUP_CAT.get(질환군):
        return GROUP_CAT[질환군]
    if re.search('혈압|지질|고지혈|순환', 질환군):
        return '순환기'
    if re.search('당뇨|통풍|내분비|갑상', 질환군):
        return '내분비'
    if re.search('소화|위염|간|담', 질환군):
        return '소화기'
    if re.search('비만|대사|영양|피로', 질환군):
        return '비만·대사·피로'
    return ''


DEPT_ORDER = ['정형외과', '이비인후과', '피부과', '소아청소년과', '안과', '비뇨의학과',
              '산부인과', '정신건강의학과', '신경과', '마취통증의학과', '치과']
NEW_DEPTS = ['정형외과', '이비인후과', '신경과', '마취통증의학과']


def products_for(성분명, n):
    out = []
    for i in range(n):
        code = '99%07d' % (abs(hash((성분명, i))) % 9999999)
        out.append({
            '보험코드': code,
            '품목명': '%s정 %dmg' % (성분명, 10 * (i + 1)),
            '제약사': MAKERS[i % len(MAKERS)],
            '규격': '30T',
            '표': '경구',
            '약가': 120 + (abs(hash((성분명, 'p'))) % 400),
            '수수료율': round(8 + i * 1.7, 1),
        })
    return out


def n_products(성분명):
    if 성분명 == '라베프라졸':
        return 5
    return 2 + (abs(hash(성분명)) % 2)


def dept_rows(dept):
    return [r for r in BODY if r[0] == dept]


def dept_items(dept):
    """앱과 같은 규칙: 영문키로 묶고, 질환군은 목록으로 (v1.49 guideCollectItems_)"""
    items, seen = [], {}
    for r in dept_rows(dept):
        성분명, 영문키, 질환군, 순위, 대표 = r[3], r[4], r[1], r[2], r[5]
        key = 영문키 or 성분명
        if key in seen:
            it = seen[key]
            if 질환군 not in it['_groups']:
                it['_groups'].append(질환군)
            continue
        it = {'성분명': 성분명, '영문키': 영문키, '대표제품예': 대표, '질환군': 질환군,
              '순위': int(순위), '_groups': [질환군]}
        seen[key] = it
        items.append(it)
    for it in items:
        n = n_products(it['성분명'])
        it['처방포인트'] = '%s — %s 케이스 처방 포인트' % (it['성분명'], it['질환군'])
        it['우리제품'] = products_for(it['성분명'], n)
        it['경구제수'] = 8 if it['성분명'] == '라베프라졸' else n
        it['주사제수'] = 0
    return items


def dept_res(dept):
    items = dept_items(dept)
    if not items:
        return None
    return {
        'dept': dept, 'form': '경구', 'items': items,
        'stats': {'성분수': len(items),
                  '매칭성분': len([x for x in items if x['우리제품']]),
                  '경구품목': 1203, '주사품목': 212},
    }


GUIDE_DATA = {d: dept_res(d) for d in DEPT_ORDER if dept_res(d)}
for extra in ('내과', '가정의학과'):
    if dept_res(extra):
        GUIDE_DATA[extra] = dept_res(extra)

DEPTS = [{'진료과': d, '성분수': len(GUIDE_DATA[d]['items'])} for d in DEPT_ORDER if d in GUIDE_DATA]
for extra in ('내과', '가정의학과'):
    if extra in GUIDE_DATA:
        DEPTS.append({'진료과': extra, '성분수': len(GUIDE_DATA[extra]['items'])})


def expected_sub(dept):
    """앱과 같은 순서 규칙: 성분 많은 분류부터, 같으면 시트 순서"""
    counts, order = {}, []
    for it in GUIDE_DATA[dept]['items']:
        for g in it['_groups']:
            if g not in counts:
                counts[g] = 0
                order.append(g)
            counts[g] += 1
    groups = sorted(order, key=lambda g: (-counts[g], order.index(g)))
    return counts, groups, len(GUIDE_DATA[dept]['items'])


def names_in_group(dept, g):
    return [it['성분명'] for it in GUIDE_DATA[dept]['items'] if g in it['_groups']]


MOCK_JS = """
(() => {
  window.__guide = %s;
  window.__depts = %s;
  window.runServer = function (fn, args, opts) {
    if (fn === 'getDeptGuide') {
      const dept = String((args || [])[0] || '');
      if (!dept) return Promise.resolve({ form: '경구', depts: window.__depts });
      return Promise.resolve(window.__guide[dept] || null);
    }
    if (fn === 'recommendRegimen') {
      const opt = (args || [])[0] || {};
      const keys = opt.ingredients || [];
      const picks = [];
      Object.keys(window.__guide).forEach(function (d) {
        (window.__guide[d].items || []).forEach(function (it) {
          if (keys.indexOf(it.영문키) === -1) return;
          if ((it.우리제품 || []).length === 0) return;
          if (picks.some(function (p) { return p.보험코드 === it.우리제품[0].보험코드; })) return;
          const p = it.우리제품[0];
          picks.push(Object.assign({ 성분: it.성분명, 성분키: it.영문키, 표: '경구' }, p));
        });
      });
      const makers = {};
      let rate = 0;
      picks.forEach(function (p) { makers[p.제약사] = 1; rate += Number(p.수수료율) || 0; });
      return Promise.resolve({ form: '경구', mode: opt.mode || 'maxrate', maxMakers: opt.maxMakers || 3,
        picks: picks,
        summary: { 추천품목수: picks.length, 제약사수: Object.keys(makers).length,
          제약사: Object.keys(makers), 평균수수료율: picks.length ? Math.round(rate / picks.length * 10) / 10 : 0,
          성분수: keys.length, 수수료액합계: 0 } });
    }
    return Promise.resolve(null);
  };
  STATE.user = { 아이디: 'master', 담당자명: '최충의', 권한: 'MASTER' };
  STATE.isMaster = true;
  STATE.authToken = 'test-token';
  STATE.guestMode = false;
  STATE.settings = { '회사명': '수메디팜', '담당자명': '최충의' };
  STATE.clients = [];
  STATE.products = [];
  STATE.today = '2026-12-06';
  STATE.currentMonth = '2026-12';
  document.getElementById('login-overlay').classList.add('hidden');
  document.getElementById('setup-overlay').classList.add('hidden');
  updateUserUi();
  buildNavMenus();
  return true;
})()
"""

GO_JS = """
(async () => {
  switchMenu('guide');
  await new Promise(r => setTimeout(r, 700));
  return true;
})()
"""

TITLE_JS = "() => { const el = document.querySelector('.guide-view-title'); return el ? el.childNodes[0].textContent.trim() : ''; }"
ROWS_JS = "() => Array.from(document.querySelectorAll('#guide-rank-view .grank-name b')).map(x => x.textContent.trim())"
CHIPS_JS = """() => Array.from(document.querySelectorAll('.gcc-sub-row .gcc-sub-chips .gcc-chip')).map(function (b) {
  const sm = b.querySelector('small');
  return [b.childNodes[0] ? b.childNodes[0].textContent.trim() : '', sm ? Number(sm.textContent) : null];
})"""
HEAD_JS = "() => { const el = document.querySelector('.gcc-sub-row .gcc-sub-head'); return el ? el.innerText.replace(/\\s+/g, ' ').trim() : ''; }"


def load_dept(pg, dept, wait=420):
    pg.evaluate("(d) => loadGuideDept(d)", dept)
    pg.wait_for_timeout(wait)


def main():
    shots = '--shots' in sys.argv
    url = INDEX.as_uri()
    payload = MOCK_JS % (json.dumps(GUIDE_DATA, ensure_ascii=False), json.dumps(DEPTS, ensure_ascii=False))

    # --- 버전·캐시 (파일 기준)
    html = INDEX.read_text(encoding='utf-8')
    sw = (PROJECT / 'sw.js').read_text(encoding='utf-8')
    check("const APP_VERSION = 'v1.54'" in html, 'APP_VERSION 이 v1.54 가 아닙니다')
    check('<title>수메디팜 미니 CRM v1.54</title>' in html, '타이틀이 v1.54 가 아닙니다')
    check(html.count('ver-chip">v1.54</span>') == 2 and html.count('ver-chip dark">v1.54</span>') == 1,
          '헤더·모바일 헤더 버전 칩이 v1.54 가 아닙니다')
    check("const CACHE = 'soomedipharm-crm-v47'" in sw, 'sw.js 캐시가 v47 이 아닙니다')
    readme = (PROJECT / 'README.md').read_text(encoding='utf-8')
    check('v1.54' in readme, 'README.md 에 v1.54 이력이 없습니다')

    with sync_playwright() as p:
        browser = p.chromium.launch()

        # ================= 데스크톱 1280 · MASTER =================
        pc = browser.new_page(viewport={'width': 1280, 'height': 950})
        errs = []
        pc.on('pageerror', lambda e: errs.append(str(e)))
        pc.goto(url)
        pc.wait_for_timeout(300)
        pc.evaluate(payload)
        pc.evaluate(GO_JS)

        check(pc.evaluate("() => STATE.activeMenu") == 'guide', '경구 셋팅 화면으로 넘어가지 않았습니다')
        check(pc.evaluate("() => document.querySelector('.ver-chip') && document.querySelector('.ver-chip').textContent") == 'v1.54',
              '화면 헤더 버전 칩이 v1.54 가 아닙니다')

        # --- 내과·가정의학과: 세부 패널 없음 + 5칩 그대로
        check(pc.evaluate("() => document.querySelectorAll('#guide-depts .gcc-sub-row').length") == 0,
              '내과·가정의학과 화면에 진료과용 세부 패널이 붙었습니다')
        internal = pc.evaluate("() => Array.from(document.querySelectorAll('#guide-depts .gcc-sec')[0].querySelectorAll('.gcc-chip')).map(x => x.textContent)")
        check(internal == ['순환기(고혈압·지질)', '내분비(당뇨·통풍)', '소화기(위염·간담도)', '비만·대사·피로', '전체'],
              '내과·가정의학과 5칩이 달라졌습니다: %s' % internal)
        check((pc.evaluate(TITLE_JS) or '').startswith('내과·가정의학과 · 순환기'),
              '내과·가정의학과 기본 화면 제목이 다릅니다: %s' % pc.evaluate(TITLE_JS))

        # --- 진료과 11개 모두 세부 패널
        for dept in DEPT_ORDER:
            load_dept(pc, dept, 300)
            has = pc.evaluate("() => document.querySelectorAll('.gcc-sub-row').length")
            counts, groups, total = expected_sub(dept)
            want = len(groups) >= 2
            check(bool(has) == want, '%s: 세부 패널 표시가 기대와 다릅니다(기대 %s, 실제 %s)' % (dept, want, has))

        # --- 4개 과: 칩 구성·개수·순서·라벨
        for dept in NEW_DEPTS:
            counts, groups, total = expected_sub(dept)
            load_dept(pc, dept)
            head = pc.evaluate(HEAD_JS)
            check(dept in head, '%s: 세부 패널 머리줄에 과 이름 라벨이 없습니다: %s' % (dept, head))
            check('세부 질환군' in head, '%s: 세부 패널 머리줄에 «세부 질환군» 이 없습니다: %s' % (dept, head))
            check(('%d분류' % len(groups)) in head and ('%d성분' % total) in head,
                  '%s: 머리줄에 분류·성분 수가 없습니다: %s' % (dept, head))
            chips = pc.evaluate(CHIPS_JS)
            want = [['전체', total]] + [[g, counts[g]] for g in groups]
            check(chips == want, '%s: 세부 칩이 기대와 다릅니다\n     기대 %s\n     실제 %s' % (dept, want, chips))
            check(chips and chips[0][0] == '전체', '%s: 첫 칩이 전체가 아닙니다' % dept)
            check(sum(n for _, n in chips[1:]) == total, '%s: 분류 성분 수 합계가 전체와 다릅니다' % dept)
            # 기본은 «전체»
            on = pc.evaluate("() => (document.querySelector('.gcc-sub-row .gcc-chip.on') || {}).textContent || ''")
            check(on.startswith('전체'), '%s: 처음 열었을 때 전체 칩이 켜져 있지 않습니다: %s' % (dept, on))
            check(pc.evaluate(TITLE_JS) == dept, '%s: 전체일 때 제목은 과 이름만이어야 합니다: %s' % (dept, pc.evaluate(TITLE_JS)))
            rows = pc.evaluate(ROWS_JS)
            check(len(rows) == total, '%s: 전체 성분 수가 %d가 아닙니다: %d' % (dept, total, len(rows)))

            # --- 칩을 실제로 눌러 필터링
            for i, g in enumerate(groups, start=1):
                pc.evaluate("(i) => document.querySelectorAll('.gcc-sub-row .gcc-chip')[i].click()", i)
                pc.wait_for_timeout(160)
                title = pc.evaluate(TITLE_JS)
                check(title == '%s · %s' % (dept, g), '%s/%s: 제목이 틀렸습니다: %s' % (dept, g, title))
                got = pc.evaluate(ROWS_JS)
                want_names = names_in_group(dept, g)
                check(got == want_names, '%s/%s: 성분 목록이 틀렸습니다\n     기대 %s\n     실제 %s' % (dept, g, want_names, got))
                check(len(got) == counts[g], '%s/%s: 성분 수가 %d가 아닙니다: %d' % (dept, g, counts[g], len(got)))
                on = pc.evaluate("() => (document.querySelector('.gcc-sub-row .gcc-chip.on') || {}).textContent || ''")
                check(on.startswith(g), '%s/%s: 누른 칩이 켜지지 않았습니다: %s' % (dept, g, on))
            # 전체로 복귀
            pc.evaluate("() => document.querySelectorAll('.gcc-sub-row .gcc-chip')[0].click()")
            pc.wait_for_timeout(160)
            check(pc.evaluate(TITLE_JS) == dept, '%s: 전체 복귀 후 제목이 틀렸습니다' % dept)
            check(len(pc.evaluate(ROWS_JS)) == total, '%s: 전체 복귀 후 성분 수가 틀렸습니다' % dept)

        # --- 순위/세팅 묶음 전환 · KCD · 처방포인트 (정형외과 소염·진통)
        load_dept(pc, '정형외과')
        pc.evaluate("() => guideSetView('rank')")
        pc.click('#guide-rank-view .grank-row')
        pc.wait_for_timeout(250)
        body = pc.evaluate("() => { const b = document.querySelector('#guide-rank-view .grank-item.open .grank-body'); return b ? b.textContent : ''; }")
        check('처방 포인트' in body or '처방포인트' in body or '케이스 처방 포인트' in body,
              '세부내역에 처방포인트가 없습니다: %s' % body[:80])
        check('추천 상병코드' in body, 'KCD-9 추천 상병코드가 없습니다: %s' % body[:120])
        check(bool(re.search(r'[A-Z]\d{2}', body)), 'KCD-9 상병코드가 보이지 않습니다: %s' % body[:160])
        pc.click('.guide-seg button:nth-child(2)')
        pc.wait_for_timeout(250)
        tb = pc.evaluate("() => Array.from(document.querySelectorAll('#guide-body .toolbar button, #guide-body .toolbar select')).map(b => b.textContent || b.id)")
        for want in ('🎯 추천 세팅 보기', '전체 선택', '선택 해제', '🖨️ 원장님 안내용 출력 / PDF'):
            check(want in tb, '[세팅 묶음]에 %s 가 없습니다: %s' % (want, tb))
        groups = pc.evaluate("() => Array.from(document.querySelectorAll('#guide-body .v14-group .g-head strong')).map(x => x.textContent)")
        check(len(groups) >= 3, '정형외과 세팅 묶음이 세부 질환군으로 묶이지 않았습니다: %s' % groups)
        pc.evaluate("() => guideSetView('rank')")
        pc.wait_for_timeout(150)

        # --- 비회원이면 요율 숨김
        pc.evaluate("() => { STATE.guestMode = true; renderGuideBody(); }")
        pc.wait_for_timeout(150)
        metas = pc.evaluate("() => Array.from(document.querySelectorAll('#guide-rank-view .grank-meta')).map(x => x.textContent)")
        check(metas and not any('%' in m for m in metas), '비회원인데 요율이 보입니다: %s' % metas[:3])
        pc.evaluate("() => { STATE.guestMode = false; renderGuideBody(); }")
        pc.wait_for_timeout(150)

        check(not errs, '데스크톱 스크립트 오류: %s' % errs[:3])
        ow = pc.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
        check(ow <= 1, '데스크톱 가로 스크롤: %s' % ow)

        if shots:
            load_dept(pc, '정형외과')
            pc.wait_for_timeout(300)
            pc.screenshot(path=str(SHOTS / 'CRM-v1.54-세부분류-PC1280-정형외과.png'), full_page=False)
            pc.evaluate("(i) => document.querySelectorAll('.gcc-sub-row .gcc-chip')[1].click()", 0)
            pc.wait_for_timeout(250)
            pc.screenshot(path=str(SHOTS / 'CRM-v1.54-세부분류-PC1280-소염진통.png'), full_page=False)
        pc.close()

        # ================= 폰 390 · MASTER =================
        ph = browser.new_page(viewport={'width': 390, 'height': 844}, device_scale_factor=2)
        perrs = []
        ph.on('pageerror', lambda e: perrs.append(str(e)))
        ph.goto(url)
        ph.wait_for_timeout(300)
        ph.evaluate(payload)
        ph.evaluate(GO_JS)

        for dept in ('정형외과', '이비인후과', '마취통증의학과'):
            load_dept(ph, dept)
            ow = ph.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
            check(ow <= 1, '폰(390) %s 화면 가로 스크롤: %s' % (dept, ow))
            box = ph.evaluate("""() => { const el = document.querySelector('.gcc-sub-row'); if (!el) return null;
              const r = el.getBoundingClientRect(); return [Math.round(r.left), Math.round(r.right), window.innerWidth, !!el.offsetParent]; }""")
            check(box and box[3], '폰(390) %s: 세부 패널이 보이지 않습니다: %s' % (dept, box))
            check(box and box[0] >= 0 and box[1] <= box[2] + 1, '폰(390) %s: 세부 패널이 화면 밖으로 나갑니다: %s' % (dept, box))
            chips_box = ph.evaluate("""() => Array.from(document.querySelectorAll('.gcc-sub-row .gcc-chip')).map(function (b) {
              const r = b.getBoundingClientRect(); return [b.childNodes[0] ? b.childNodes[0].textContent.trim() : '', Math.round(r.left), Math.round(r.right)]; })""")
            bad = [c for c in chips_box if c[1] < -1 or c[2] > 391]
            check(not bad, '폰(390) %s: 화면 밖으로 나간 칩 %s' % (dept, bad))
            # 첫 질환군 칩을 탭
            counts, groups, total = expected_sub(dept)
            ph.evaluate("() => document.querySelectorAll('.gcc-sub-row .gcc-chip')[1].click()")
            ph.wait_for_timeout(200)
            check(ph.evaluate(TITLE_JS) == '%s · %s' % (dept, groups[0]),
                  '폰(390) %s: 칩 탭 후 제목이 틀렸습니다: %s' % (dept, ph.evaluate(TITLE_JS)))
            check(len(ph.evaluate(ROWS_JS)) == counts[groups[0]],
                  '폰(390) %s/%s: 성분 수가 틀렸습니다' % (dept, groups[0]))
            check(ph.evaluate("() => document.documentElement.scrollWidth - window.innerWidth") <= 1,
                  '폰(390) %s: 칩 선택 후 가로 스크롤' % dept)
            if shots and dept == '정형외과':
                ph.screenshot(path=str(SHOTS / 'CRM-v1.54-세부분류-폰390-정형외과.png'), full_page=False)
            if shots and dept == '이비인후과':
                ph.screenshot(path=str(SHOTS / 'CRM-v1.54-세부분류-폰390-이비인후과.png'), full_page=False)

        check(not perrs, '폰(390) 스크립트 오류: %s' % perrs[:3])
        ph.close()
        browser.close()

    print('v1.54 세부 질환군 검증 %d항목 / 실패 %d' % (checks, len(fails)))
    for f in fails:
        print('  ✗', f)
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
