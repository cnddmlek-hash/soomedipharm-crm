#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
v1.49 💊 경구 셋팅 — 진료과별 카테고리 → 세부내역 아코디언 검증 (Playwright · 오프라인)
--------------------------------------------------------------------
index.html 을 file:// 로 열고, 시트 서버 호출(runServer)만 `진료과성분` fixture 모양의
가짜 데이터로 바꿔 다음을 확인합니다.

 1) 상단 카드: 「내과·가정의학과」 5칩 + 「진료과」 11칩 (요청한 순서 그대로)
 2) 첫 화면 = 「내과·가정의학과 · 순환기」, 시트 두 과(내과·가정의학과)를 합쳐 중복 성분 없음
 3) [순위] 탭: 한 줄 = 순위·성분명·대표제품·품목수·최고요율·▾, 누르면 세부내역(처방포인트·품목·약가·요율·담기)
 4) [＋ 담기] → STATE.guidePending 에 담김
 5) [세팅 묶음] 탭: v1.48 도구(모드·추천 세팅·전체 선택/해제·선택 항목 담기·원장님 출력)와 추천 결과 유지
 6) 카테고리/진료과/질환군 칩 전환 → 제목·목록 수가 시트와 일치
 7) 폰(390) 가로 스크롤 0 · 오류 0
 8) 스크린샷 downloads/CRM-v1.49-경구카테고리-데스크톱.png · -폰390.png

사용: LD_LIBRARY_PATH=/workspace/.local/browser-libs/usr/lib/x86_64-linux-gnu \
      python3 tools/verify_guide_v149.py [--shots]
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

fails = []
checks = 0


def check(cond, label):
    global checks
    checks += 1
    if not cond:
        fails.append(label)


# --- 시트 `진료과성분` 으로 서버 응답을 만듭니다 -------------------------------------
ROWS = json.load(open(SHEETS, encoding='utf-8'))['진료과성분']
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
    import re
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


def products_for(성분명, n):
    """성분 하나의 우리 취급 경구제 n개 (보험코드·약가·수수료율 결정적)"""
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


# 특정 성분은 품목 0개(경구제 없음)·6개(외 N 보기)로 만듭니다
NO_PROD = '아스코르브산(비타민C)'
MANY_PROD = '라베프라졸'


def n_products(성분명):
    if 성분명 == NO_PROD:
        return 0
    if 성분명 == MANY_PROD:
        return 5          # 서버는 품목 5개까지만 내려 주고, 경구제수로 전체 개수를 알려 줍니다
    return 2 + (abs(hash(성분명)) % 2)


def dept_res(dept):
    items = []
    for r in BODY:
        if r[0] != dept:
            continue
        성분명, 영문키, 대표, 질환군, 순위 = r[3], r[4], r[5], r[1], r[2]
        n = n_products(성분명)
        prods = products_for(성분명, n)
        items.append({
            '성분명': 성분명, '영문키': 영문키, '대표제품예': 대표,
            '질환군': 질환군, '순위': int(순위),
            '처방포인트': '%s — %s 케이스 처방 포인트' % (성분명, 질환군),
            '우리제품': prods, '경구제수': (8 if 성분명 == MANY_PROD else n),
            '주사제수': 2 if n == 0 else 0,
        })
    if not items:
        return None
    return {
        'dept': dept, 'form': '경구', 'items': items,
        'stats': {'성분수': len(items), '매칭성분': len([x for x in items if x['우리제품']]),
                  '경구품목': 1203, '주사품목': 212},
    }


DEPTS = []
for d in DEPT_ORDER:
    res = dept_res(d)
    if res:
        DEPTS.append({'진료과': d, '성분수': len(res['items'])})
for extra in ('내과', '가정의학과'):
    res = dept_res(extra)
    if res:
        DEPTS.append({'진료과': extra, '성분수': len(res['items'])})

GUIDE_DATA = {d['진료과']: dept_res(d['진료과']) for d in DEPTS}


def merged_expected():
    """내과+가정의학과를 프론트와 같은 규칙으로 합친 기대값 (건수)"""
    seen = {}
    order = []
    for dept in ('내과', '가정의학과'):
        for it in GUIDE_DATA[dept]['items']:
            key = it['영문키']
            cat = cat_of(it['성분명'], it['질환군'])
            if key not in seen:
                seen[key] = {'cats': [cat] if cat else [], 'groups': [it['질환군']]}
                order.append(key)
            else:
                if cat and cat not in seen[key]['cats']:
                    seen[key]['cats'].append(cat)
                if it['질환군'] not in seen[key]['groups']:
                    seen[key]['groups'].append(it['질환군'])
    counts = {'전체': len(order)}
    for cat in ('순환기', '내분비', '소화기', '비만·대사·피로'):
        counts[cat] = len([k for k in order if cat in seen[k]['cats']])
    return counts, seen


MERGED_COUNTS, MERGED_SEEN = merged_expected()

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
  STATE.today = '2026-12-03';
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

RANK_JS = """
(async () => {
  guideSetView('rank');
  await new Promise(r => setTimeout(r, 150));
  return true;
})()
"""

ROW_TITLES = "() => Array.from(document.querySelectorAll('#guide-rank-view .grank-name b')).map(x => x.textContent)"


def main():
    shots = '--shots' in sys.argv
    url = INDEX.as_uri()
    payload = MOCK_JS % (json.dumps(GUIDE_DATA, ensure_ascii=False), json.dumps(DEPTS, ensure_ascii=False))

    with sync_playwright() as p:
        browser = p.chromium.launch()

        # ---------------- 데스크톱 1280 · MASTER ----------------
        pc = browser.new_page(viewport={'width': 1280, 'height': 950})
        errs = []
        pc.on('pageerror', lambda e: errs.append(str(e)))
        pc.goto(url)
        pc.wait_for_timeout(300)
        pc.evaluate(payload)
        pc.evaluate(GO_JS)

        check(pc.evaluate("() => STATE.activeMenu") == 'guide', '경구 셋팅 화면으로 넘어가지 않았습니다')

        # 1) 상단 카탈로그 칩
        secs = pc.evaluate("() => Array.from(document.querySelectorAll('#guide-depts .gcc-sec .gcc-label')).map(x => x.textContent)")
        check(secs == ['내과·가정의학과', '진료과'], '카테고리 카드가 2단(내과·가정의학과 / 진료과)이 아닙니다: %s' % secs)
        internal = pc.evaluate("() => Array.from(document.querySelectorAll('#guide-depts .gcc-sec'))[0] ? Array.from(document.querySelectorAll('#guide-depts .gcc-sec')[0].querySelectorAll('.gcc-chip')).map(x => x.textContent) : []")
        check(internal == ['순환기(고혈압·지질)', '내분비(당뇨·통풍)', '소화기(위염·간담도)', '비만·대사·피로', '전체'],
              '내과·가정의학과 칩이 요청과 다릅니다: %s' % internal)
        depts = pc.evaluate("() => Array.from(document.querySelectorAll('#guide-depts .gcc-sec')[1].querySelectorAll('.gcc-chip')).map(x => x.textContent)")
        check(depts == DEPT_ORDER, '진료과 칩 순서가 요청과 다릅니다: %s' % depts)
        active_chip = pc.evaluate("() => (document.querySelector('#guide-depts .gcc-chip.on') || {}).textContent")
        check(active_chip == '순환기(고혈압·지질)', '첫 화면 기본 칩이 순환기가 아닙니다: %s' % active_chip)

        # 2) 제목 · 순위 목록
        title = pc.evaluate("() => (document.querySelector('.guide-view-title') || {}).textContent")
        check(title.startswith('내과·가정의학과 · 순환기'), '제목이 「내과·가정의학과 · 순환기」가 아닙니다: %s' % title)
        seg = pc.evaluate("() => Array.from(document.querySelectorAll('.guide-seg button')).map(b => [b.textContent, b.className])")
        check([s[0] for s in seg] == ['순위', '세팅 묶음'], '순위/세팅 묶음 전환이 없습니다: %s' % seg)
        check('on' in seg[0][1], '기본 탭이 순위가 아닙니다: %s' % seg)

        rows = pc.evaluate(ROW_TITLES)
        check(len(rows) == MERGED_COUNTS['순환기'],
              '순환기 성분 수가 %d가 아닙니다(중복 제거 확인): %d — %s' % (MERGED_COUNTS['순환기'], len(rows), rows))
        check(rows[:1] == ['암로디핀'], '순환기 첫 성분이 암로디핀이 아닙니다: %s' % rows[:3])
        metas = pc.evaluate("() => Array.from(document.querySelectorAll('#guide-rank-view .grank-meta')).map(x => x.textContent)")
        check(metas and '품목 · 최고' in metas[0] and '%' in metas[0], '품목 수·최고 요율이 한 줄에 없습니다: %s' % metas[:2])
        rank_no = pc.evaluate("() => Array.from(document.querySelectorAll('#guide-rank-view .grank-no')).map(x => x.textContent)")
        check(rank_no == [str(i + 1) for i in range(len(rows))], '순위 번호가 1..N 으로 이어지지 않습니다: %s' % rank_no[:5])

        # 3) 아코디언 — 첫 성분 세부내역
        pc.click('#guide-rank-view .grank-row')
        pc.wait_for_timeout(200)
        body = pc.evaluate("() => { const b = document.querySelector('#guide-rank-view .grank-item.open .grank-body'); return b ? b.textContent : ''; }")
        check('처방 포인트' in body, '펼친 세부내역에 처방포인트가 없습니다: %s' % body[:80])
        prods = pc.evaluate("() => Array.from(document.querySelectorAll('#guide-rank-view .grank-item.open .grp')).map(r => r.textContent)")
        check(len(prods) == n_products('암로디핀'), '암로디핀 품목 수가 %d가 아닙니다: %d' % (n_products('암로디핀'), len(prods)))
        check(all('원' in x and '%' in x for x in prods), '품목 줄에 약가·요율이 없습니다: %s' % prods)
        check(pc.evaluate("() => document.querySelectorAll('#guide-rank-view .grank-item.open .grp-add').length") == len(prods),
              '[＋ 담기] 버튼이 품목마다 없습니다')
        # ＋ 담기
        pc.click('#guide-rank-view .grank-item.open .grp-add')
        pc.wait_for_timeout(200)
        pending = pc.evaluate("() => (STATE.guidePending || []).length")
        check(pending == 1, '[＋ 담기]가 담은 목록에 들어가지 않았습니다: %d' % pending)
        added_code = pending and pc.evaluate("() => (STATE.guidePending || [])[0]") or ''
        check(bool(added_code) and added_code in pc.evaluate("() => (document.getElementById('guide-picked') || {}).textContent || ''"),
              '담은 품목 목록에 방금 담은 품목(%s)이 안 보입니다' % added_code)

        # 4) 품목이 5개 넘는 성분 — [외 N 보기]
        pc.evaluate("() => guideSetCat('소화기')")
        pc.wait_for_timeout(250)
        idx = pc.evaluate("() => Array.from(document.querySelectorAll('#guide-rank-view .grank-name b')).findIndex(x => x.textContent === '%s')" % MANY_PROD)
        check(idx >= 0, '소화기에 %s 성분이 없습니다' % MANY_PROD)
        if idx >= 0:
            pc.evaluate("(i) => document.querySelectorAll('#guide-rank-view .grank-row')[i].click()", idx)
            pc.wait_for_timeout(200)
            detail = pc.evaluate("() => { const b = document.querySelector('#guide-rank-view .grank-item.open .grank-body'); return b ? b.textContent : ''; }")
            check('외 3 보기' in detail, '5개를 넘는 품목에 [외 N 보기]가 없습니다: %s' % detail[-60:])

        # 5) 세팅 묶음 탭 — v1.48 기능 유지
        pc.click(".guide-seg button:nth-child(2)")
        pc.wait_for_timeout(250)
        tb = pc.evaluate("() => Array.from(document.querySelectorAll('#guide-body .toolbar button, #guide-body .toolbar select')).map(b => b.textContent || b.id)")
        for want in ('🎯 추천 세팅 보기', '전체 선택', '선택 해제', '🖨️ 원장님 안내용 출력 / PDF'):
            check(want in tb, '[세팅 묶음]에 %s 가 없습니다: %s' % (want, tb))
        check(pc.evaluate("() => document.querySelectorAll('#guide-mode option').length") == 3, '세팅 모드 3가지가 없습니다')
        groups = pc.evaluate("() => Array.from(document.querySelectorAll('#guide-body .v14-group .g-head strong')).map(x => x.textContent)")
        check(len(groups) >= 1, '세팅 묶음이 질환군으로 묶이지 않았습니다: %s' % groups)
        pc.click("text=🎯 추천 세팅 보기")
        pc.wait_for_timeout(400)
        rec = pc.evaluate("() => (document.getElementById('guide-recommend') || {}).textContent || ''")
        check('추천 세팅' in rec and '평균 수수료율' in rec, '추천 세팅 결과가 나오지 않았습니다: %s' % rec[:100])
        rec_rows = pc.evaluate("() => document.querySelectorAll('#guide-recommend tbody tr').length")
        check(rec_rows > 0, '추천 세팅 표에 품목이 없습니다')

        # 6) 전체 칩 → 두 과 합침
        pc.evaluate(RANK_JS)
        pc.evaluate("() => guideSetCat('전체')")
        pc.wait_for_timeout(250)
        title = pc.evaluate("() => (document.querySelector('.guide-view-title') || {}).textContent")
        check(title.startswith('내과·가정의학과 · 전체'), '전체 칩 제목이 틀렸습니다: %s' % title)
        rows_all = pc.evaluate(ROW_TITLES)
        check(len(rows_all) == MERGED_COUNTS['전체'],
              '전체 성분 수(두 과 합침·중복 제거)가 %d가 아닙니다: %d' % (MERGED_COUNTS['전체'], len(rows_all)))
        check(len(rows_all) == len(set(rows_all)), '전체 목록에 같은 성분이 두 번 나옵니다')
        for cat, n in MERGED_COUNTS.items():
            if cat == '전체':
                continue
            pc.evaluate("(c) => guideSetCat(c)", cat)
            pc.wait_for_timeout(120)
            got = len(pc.evaluate(ROW_TITLES))
            check(got == n, '%s 성분 수가 %d가 아닙니다: %d' % (cat, n, got))

        # 7) 진료과 + 세부 질환군 칩
        pc.evaluate(RANK_JS)
        pc.evaluate("() => loadGuideDept('피부과')")
        pc.wait_for_timeout(400)
        title = pc.evaluate("() => (document.querySelector('.guide-view-title') || {}).textContent")
        check(title.startswith('피부과'), '진료과 선택 제목이 틀렸습니다: %s' % title)
        # v1.54 — 칩에 성분 수 배지(<small>)가 붙으므로 라벨만 봅니다
        subs = pc.evaluate("() => Array.from(document.querySelectorAll('.gcc-sub-row .gcc-chip')).map(x => (x.childNodes[0] ? x.childNodes[0].textContent : '').trim())")
        check(len(subs) == 5 and subs[0] == '전체', '피부과 세부 질환군 칩(전체+4)이 없습니다: %s' % subs)
        check(len(pc.evaluate(ROW_TITLES)) == 19, '피부과 전체 성분이 19가 아닙니다')
        pc.evaluate("() => guideSetSub('여드름')")
        pc.wait_for_timeout(200)
        title = pc.evaluate("() => (document.querySelector('.guide-view-title') || {}).textContent")
        check(title.startswith('피부과 · 여드름'), '세부 질환군 제목이 틀렸습니다: %s' % title)
        check(len(pc.evaluate(ROW_TITLES)) == 4, '여드름 성분이 4가 아닙니다')

        # 8) 경구제 없는 성분(주사 링크) — 가정의학과 비만·대사·피로
        pc.evaluate(RANK_JS)
        pc.evaluate("() => loadGuideDept('가정의학과')")
        pc.wait_for_timeout(400)
        check(len(pc.evaluate("() => Array.from(document.querySelectorAll('.gcc-sub-row .gcc-chip'))")) == 4,
              '가정의학과 세부 칩(전체+3)이 아닙니다')
        pc.evaluate("() => guideSetSub('영양·피로')")
        pc.wait_for_timeout(200)
        empty_idx = pc.evaluate("() => Array.from(document.querySelectorAll('#guide-rank-view .grank-name b')).findIndex(x => x.textContent === '%s')" % NO_PROD)
        check(empty_idx >= 0, '가정의학과에 %s 성분이 없습니다' % NO_PROD)
        if empty_idx >= 0:
            empty_meta = pc.evaluate("(i) => document.querySelectorAll('#guide-rank-view .grank-meta')[i].textContent", empty_idx)
            check('경구제 없음' in empty_meta, '경구제 없는 성분의 요약이 틀렸습니다: %s' % empty_meta)
            pc.evaluate("(i) => document.querySelectorAll('#guide-rank-view .grank-row')[i].click()", empty_idx)
            pc.wait_for_timeout(200)
            empty_body = pc.evaluate("() => { const b = document.querySelector('#guide-rank-view .grank-item.open .grank-body'); return b ? b.textContent : ''; }")
            check('취급 경구제 없음' in empty_body and '주사·수액' in empty_body,
                  '경구제 없는 성분에 주사·수액 안내가 없습니다: %s' % empty_body[:80])

        # 9) 비회원이면 요율·금액 숨김 (이 화면은 회원 전용이지만 안전 장치 확인)
        pc.evaluate("() => { STATE.guestMode = true; renderGuideBody(); }")
        pc.wait_for_timeout(150)
        guest_metas = pc.evaluate("() => Array.from(document.querySelectorAll('#guide-rank-view .grank-meta')).map(x => x.textContent)")
        check(guest_metas and not any('%' in m for m in guest_metas), '비회원인데 요율이 보입니다: %s' % guest_metas[:3])
        pc.evaluate("() => { STATE.guestMode = false; renderGuideBody(); }")
        pc.wait_for_timeout(150)

        check(not errs, '데스크톱에서 스크립트 오류: %s' % errs[:3])
        ow = pc.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
        check(ow <= 1, '데스크톱에 가로 스크롤이 생겼습니다: %s' % ow)
        pc.close()

        # ---------------- 폰 390 · MASTER ----------------
        ph = browser.new_page(viewport={'width': 390, 'height': 844}, device_scale_factor=2)
        perrs = []
        ph.on('pageerror', lambda e: perrs.append(str(e)))
        ph.goto(url)
        ph.wait_for_timeout(300)
        ph.evaluate(payload)
        ph.evaluate(GO_JS)
        check(ph.evaluate("() => document.documentElement.scrollWidth - window.innerWidth") <= 1,
              '폰(390) 경구 셋팅 화면에 가로 스크롤이 생겼습니다')
        pw = ph.evaluate("""() => {
          const c = document.querySelector('#guide-depts');
          const r = c.getBoundingClientRect();
          return [Math.round(r.left), Math.round(r.right), window.innerWidth];
        }""")
        check(pw[0] >= 0 and pw[1] <= pw[2] + 1, '폰에서 카테고리 칩이 화면 밖으로 나갑니다: %s' % pw)
        ph.click('#guide-rank-view .grank-row')
        ph.wait_for_timeout(250)
        check(ph.evaluate("() => document.documentElement.scrollWidth - window.innerWidth") <= 1,
              '폰에서 세부내역을 펼치면 가로 스크롤이 생깁니다')
        check(ph.evaluate("() => document.querySelectorAll('#guide-rank-view .grank-item.open .grp').length") > 0,
              '폰에서 세부내역이 펼쳐지지 않습니다')
        tap = ph.evaluate("""() => {
          const b = document.querySelector('.guide-seg button');
          const r = b.getBoundingClientRect();
          const r2 = document.querySelector('#guide-rank-view .grank-row').getBoundingClientRect();
          return [Math.round(r.height), Math.round(r2.height)];
        }""")
        check(tap[0] >= 34 and tap[1] >= 40, '터치 영역이 너무 작습니다(전환 %s / 행 %s)' % (tap[0], tap[1]))
        check(not perrs, '폰에서 스크립트 오류: %s' % perrs[:3])
        ph.close()

        # ---------------- 스크린샷 ----------------
        if shots:
            SHOTS.mkdir(parents=True, exist_ok=True)
            for vb, dsf, name, full, sel in [({'width': 1280, 'height': 950}, 1, 'CRM-v1.49-경구카테고리-데스크톱.png', True, ''),
                                             ({'width': 390, 'height': 844}, 2, 'CRM-v1.49-경구카테고리-폰390.png', False, '.guide-main-card'),
                                             ({'width': 390, 'height': 844}, 2, 'CRM-v1.49-경구카테고리-폰390-카테고리.png', False, '.guide-cat-card')]:
                shot = browser.new_page(viewport=vb, device_scale_factor=dsf)
                shot.goto(url)
                shot.wait_for_timeout(300)
                shot.evaluate(payload)
                shot.evaluate(GO_JS)
                shot.evaluate("() => { const rows = document.querySelectorAll('#guide-rank-view .grank-row'); if (rows[3]) rows[3].click(); }")
                shot.wait_for_timeout(300)
                shot.evaluate("() => { const n = document.getElementById('mobile-nav'); if (n) n.style.display = 'none'; }")
                if not full and sel:
                    # 고정 탭 머리(약 150px)에 가리지 않게 그만큼 띄워 스크롤합니다
                    shot.evaluate("(s) => { const el = document.querySelector(s); if (!el) return; "
                                  "const y = el.getBoundingClientRect().top + window.scrollY - 150; "
                                  "window.scrollTo(0, Math.max(0, y)); }", sel)
                    shot.wait_for_timeout(250)
                shot.screenshot(path=str(SHOTS / name), full_page=full)
                shot.close()
        browser.close()

    print('=' * 62)
    if fails:
        print('실패 %d / 검사 %d' % (len(fails), checks))
        for f in fails:
            print(' -', f)
    else:
        print('v1.49 경구 카테고리·세부내역 검사: %d개 모두 통과' % checks)
    print('=' * 62)
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
