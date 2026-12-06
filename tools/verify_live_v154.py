#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
v1.54 라이브 검증 — GitHub Pages 배포본(https://cnddmlek-hash.github.io/soomedipharm-crm/)
-------------------------------------------------------------------
 1) 라이브 APP_VERSION v1.54 · sw.js 캐시 soomedipharm-crm-v47
 2) 실제 시트 스냅샷(fixture)을 물려 진료과 4곳(정형외과·이비인후과·신경과·마취통증의학과)
    세부 질환군 칩이 라이브 화면에서 뜨고, 칩을 눌러 필터링되는지
 3) 비회원 맛보기(enterGuestPreview) 정상 동작
 4) 폰(390)·PC(1280) 가로 넘침 0 · 페이지 오류 0
 5) 스크린샷 downloads/CRM-v1.54-라이브-*.png

사용: LD_LIBRARY_PATH=/workspace/.local/browser-libs/root/usr/lib/x86_64-linux-gnu:/workspace/.local/browser-libs/root/lib/x86_64-linux-gnu \
      python3 tools/verify_live_v154.py [--shots]
"""
import json
import pathlib
import sys

from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import verify_guide_v154 as V  # noqa: E402   (fixture·기대값·mock 재사용)

LIVE = 'https://cnddmlek-hash.github.io/soomedipharm-crm/'
SHOTS = V.SHOTS

fails = []
checks = 0


def check(cond, label):
    global checks
    checks += 1
    if not cond:
        fails.append(label)


def run(browser, w, h, tag, dsf, shots, payload):
    pg = browser.new_page(viewport={'width': w, 'height': h}, device_scale_factor=dsf)
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(LIVE, wait_until='load')
    pg.wait_for_timeout(1500)

    ver = pg.evaluate("() => (typeof APP_VERSION === 'string' ? APP_VERSION : '')")
    check(ver == 'v1.54', '%s: 라이브 APP_VERSION이 v1.54가 아닙니다 (%s)' % (tag, ver))
    sw = pg.evaluate("""async () => {
      const r = await fetch('./sw.js', { cache: 'no-store' });
      const t = await r.text();
      const m = t.match(/soomedipharm-crm-v\\d+/);
      return m ? m[0] : '';
    }""")
    check(sw == 'soomedipharm-crm-v47', '%s: 라이브 sw.js 캐시가 v47이 아닙니다 (%s)' % (tag, sw))
    title = pg.title()
    check('v1.54' in title, '%s: 라이브 타이틀에 v1.54가 없습니다 (%s)' % (tag, title))

    # 비회원 맛보기 (로그인 없이)
    pg.evaluate("() => { if (typeof enterGuestPreview === 'function') enterGuestPreview(); }")
    pg.wait_for_timeout(400)
    guest = pg.evaluate("() => document.body.innerText")
    check('비회원' in guest or '맛보기' in guest, '%s: 비회원 맛보기 화면이 뜨지 않았습니다' % tag)

    # 로그인 상태로 mock → 진료과 세부 칩
    pg.evaluate(payload)
    pg.evaluate(V.GO_JS)
    check(pg.evaluate("() => STATE.activeMenu") == 'guide', '%s: 라이브에서 경구 셋팅 화면으로 넘어가지 않았습니다' % tag)

    for dept in ('정형외과', '이비인후과', '신경과', '마취통증의학과'):
        V.load_dept(pg, dept, 420)
        counts, groups, total = V.expected_sub(dept)
        chips = pg.evaluate(V.CHIPS_JS)
        want = [['전체', total]] + [[g, counts[g]] for g in groups]
        check(chips == want, '%s/%s: 라이브 세부 칩이 기대와 다릅니다\n     기대 %s\n     실제 %s' % (tag, dept, want, chips))
        head = pg.evaluate(V.HEAD_JS)
        check(dept in head and '세부 질환군' in head, '%s/%s: 라이브 패널 머리줄이 틀렸습니다: %s' % (tag, dept, head))
        pg.evaluate("() => document.querySelectorAll('.gcc-sub-row .gcc-chip')[1].click()")
        pg.wait_for_timeout(220)
        check(pg.evaluate(V.TITLE_JS) == '%s · %s' % (dept, groups[0]),
              '%s/%s: 라이브 칩 클릭 후 제목이 틀렸습니다: %s' % (tag, dept, pg.evaluate(V.TITLE_JS)))
        check(len(pg.evaluate(V.ROWS_JS)) == counts[groups[0]],
              '%s/%s: 라이브 칩 클릭 후 성분 수가 틀렸습니다' % (tag, dept))
        pg.evaluate("() => document.querySelectorAll('.gcc-sub-row .gcc-chip')[0].click()")
        pg.wait_for_timeout(150)

    # 내과·가정의학과학 5칩 + 세부 패널 없음
    pg.evaluate("() => loadGuideDept('내과·가정의학과')")
    pg.wait_for_timeout(600)
    internal = pg.evaluate("() => Array.from(document.querySelectorAll('#guide-depts .gcc-sec')[0].querySelectorAll('.gcc-chip')).map(x => x.textContent)")
    check(internal == ['순환기(고혈압·지질)', '내분비(당뇨·통풍)', '소화기(위염·간담도)', '비만·대사·피로', '전체'],
          '%s: 라이브 내과·가정의학과 5칩이 다릅니다: %s' % (tag, internal))

    ov = pg.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
    check(ov <= 1, '%s: 라이브 가로 스크롤 (%s)' % (tag, ov))

    if shots:
        V.load_dept(pg, '정형외과', 420)
        pg.evaluate("""() => {
          const el = document.querySelector('.gcc-sub-row');
          (el.closest('.card') || el).scrollIntoView({ block: 'start' });
          window.scrollBy(0, -70);
        }""")
        pg.wait_for_timeout(300)
        pg.screenshot(path=str(SHOTS / ('CRM-v1.54-라이브-' + tag + '.png')), full_page=False)

    check(not errs, '%s: 라이브 페이지 오류 — %s' % (tag, errs[:3]))
    pg.close()


def main():
    shots = '--shots' in sys.argv
    payload = V.MOCK_JS % (json.dumps(V.GUIDE_DATA, ensure_ascii=False), json.dumps(V.DEPTS, ensure_ascii=False))
    with sync_playwright() as p:
        br = p.chromium.launch()
        run(br, 390, 844, '폰390', 2, shots, payload)
        run(br, 1280, 900, 'PC1280', 1, shots, payload)
        br.close()
    print('v1.54 라이브 검증 %d항목 / 실패 %d' % (checks, len(fails)))
    for f in fails:
        print('  ✗', f)
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
