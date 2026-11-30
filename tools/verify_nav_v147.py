#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
v1.47 메뉴 개편 검증 (Playwright · 오프라인)
--------------------------------------------------------------------
index.html 을 file:// 로 열고, 시트 서버 호출(runServer)만 가짜로 바꿔
로그인 화면을 건너뛴 뒤 다음을 확인합니다.

 1) PC(1280) 사이드바 = 대분류 5섹션 + 그 안의 중분류 메뉴
 2) 폰(390) 하단 바 = MASTER 5칸 · STAFF 4칸, 칸 너비 균등, 가로 스크롤 0
 3) 화면 위 알약 탭으로 모든 중분류 전환 — 오류 0
 4) switchMenu('order'/'turnover'/'notice' …) 예전 호출 완전 호환
 5) 비회원 맛보기 그대로 동작 (하단 바 = 순위 + 4대분류)

사용: python3 tools/verify_nav_v147.py [--shots]
"""
import json
import os
import pathlib
import sys

from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).resolve().parent
PROJECT = HERE.parent
INDEX = PROJECT / 'index.html'
SHOTS = HERE.parent.parent.parent / 'downloads'

fails = []
checks = 0


def check(cond, label):
    global checks
    checks += 1
    if not cond:
        fails.append(label)


LOGIN_JS = """
(() => {
  window.runServer = function () { return Promise.resolve(null); };
  STATE.user = { 아이디: 'master', 담당자명: '최충의', 권한: 'MASTER' };
  STATE.isMaster = true;
  STATE.authToken = 'test-token';
  STATE.guestMode = false;
  STATE.settings = { '회사명': '수메디팜' };
  STATE.clients = [];
  STATE.products = [];
  STATE.today = '2026-12-01';
  STATE.currentMonth = '2026-12';
  document.getElementById('login-overlay').classList.add('hidden');
  document.getElementById('setup-overlay').classList.add('hidden');
  updateUserUi();
  buildNavMenus();
  switchMenu('board');
  return true;
})()
"""

LEAVES = ['board', 'clients', 'clientinfo', 'perf', 'settle', 'drug', 'notice', 'guide',
          'prescription', 'injectset', 'price', 'order', 'collection', 'turnover',
          'ledger', 'proofs', 'docs']


def nav_state(pg):
    return pg.evaluate("""() => ({
      mnav: Array.from(document.querySelectorAll('#mobile-nav .mnav-btn')).map(b => ({
        group: b.dataset.group, label: b.textContent.trim(),
        w: Math.round(b.getBoundingClientRect().width), active: b.classList.contains('active')
      })),
      side: Array.from(document.querySelectorAll('#sidebar-nav .nav-group')).map(g => ({
        head: g.querySelector('.nav-group-head') ? g.querySelector('.nav-group-head').textContent.trim() : '',
        items: Array.from(g.querySelectorAll('.nav-btn')).map(b => b.textContent.trim())
      })),
      pills: Array.from(document.querySelectorAll('#group-tabs .gt-pill')).map(b => ({
        label: b.textContent.trim(), active: b.classList.contains('active')
      })),
      subs: Array.from(document.querySelectorAll('#group-tabs .gt-sub')).map(b => ({
        label: b.textContent.trim(), active: b.classList.contains('active')
      })),
      docW: document.documentElement.scrollWidth,
      winW: window.innerWidth,
      activeMenu: STATE.activeMenu,
      mainOverflowX: (() => { const m = document.getElementById('main-content');
        return m.scrollWidth - m.clientWidth; })()
    })""") if pg.evaluate("() => typeof STATE !== 'undefined'") else {}


def main():
    shots = '--shots' in sys.argv
    url = INDEX.as_uri()
    with sync_playwright() as p:
        browser = p.chromium.launch()

        # ---------------- PC 1280 · MASTER ----------------
        pc = browser.new_page(viewport={'width': 1280, 'height': 900})
        errs = []
        pc.on('pageerror', lambda e: errs.append(str(e)))
        pc.goto(url)
        pc.wait_for_timeout(400)
        pc.evaluate(LOGIN_JS)
        pc.wait_for_timeout(200)
        st = nav_state(pc)
        check(len(st['side']) == 5, 'PC 사이드바 대분류 섹션이 5개가 아닙니다: %d' % len(st['side']))
        check(all(s['items'] for s in st['side']), 'PC 사이드바에 중분류 메뉴가 없는 섹션: %s' % st['side'])
        check(len(st['pills']) == 3, '홈 대분류의 알약 탭이 3개가 아닙니다: %s' % [x['label'] for x in st['pills']])
        check(st['docW'] <= st['winW'] + 1, 'PC 화면에 가로 스크롤이 생겼습니다: %d > %d' % (st['docW'], st['winW']))

        # 모든 화면 전환 — 오류 0 · 알약 탭 존재
        for leaf in LEAVES:
            pc.evaluate("(id) => switchMenu(id)", leaf)
            pc.wait_for_timeout(60)
            s = nav_state(pc)
            check(s['activeMenu'] == leaf, '%s 전환 후 activeMenu 가 다릅니다: %s' % (leaf, s['activeMenu']))
            check(len(s['pills']) >= 1, '%s 화면에 알약 탭이 없습니다' % leaf)
            check(s['mainOverflowX'] <= 1, '%s 화면에 가로 스크롤이 생겼습니다: %d' % (leaf, s['mainOverflowX']))
        check(not errs, 'PC 화면 전환 중 스크립트 오류: %s' % errs[:3])

        # 알약 탭을 실제로 눌러 전환
        pc.evaluate("() => switchMenu('injectset')")
        pc.wait_for_timeout(80)
        pc.evaluate("""() => { const b = Array.from(document.querySelectorAll('#group-tabs .gt-pill'))
            .find(x => x.textContent.includes('수금 등록')); b.click(); }""")
        pc.wait_for_timeout(120)
        check(pc.evaluate("() => STATE.activeMenu") == 'collection', '알약 탭 클릭으로 수금 등록 전환이 안 됩니다')

        # 예전 호출 호환
        compat = pc.evaluate("""() => {
          const out = {};
          openInjectSetting();                                   out.injectSet = STATE.activeMenu;
          switchMenu('order');                                   out.orderFromInject = STATE.activeMenu;
          STATE.orderTab = 'entry';   switchMenu('order');       out.order = STATE.activeMenu;
          switchMenu('turnover');                                out.turnover = STATE.activeMenu;
          switchTurnoverTab('tp');                               out.tp = STATE.activeMenu; out.tpSub = STATE.turnoverSubtab;
          switchTurnoverTab('dashboard');                        out.backDash = STATE.activeMenu;
          switchMenu('notice');                                  out.notice = STATE.activeMenu;
          switchMenu('guide');                                   out.guide = STATE.activeMenu;
          switchMenu('prescription');                            out.rx = STATE.activeMenu;
          switchMenu('clientinfo');                              out.clientinfo = STATE.activeMenu;
          switchMenu('collection');                              out.collection = STATE.activeMenu;
          openGroup('inject');                                   out.groupInject = STATE.activeMenu;
          openGroup('result');                                   out.groupResult = STATE.activeMenu;
          openGroup('home');                                     out.groupHome = STATE.activeMenu;
          return out;
        }""")
        check(compat['injectSet'] == 'injectset', "openInjectSetting 흐름(switchMenu('order')+orderTab=inject) 이 주사 셋팅으로 안 갑니다: %s" % compat['injectSet'])
        check(compat['order'] == 'order', "switchMenu('order') 가 주사 주문으로 안 갑니다: %s" % compat['order'])
        check(compat['orderFromInject'] == 'order',
              "주사 셋팅을 보던 중 다른 화면의 switchMenu('order') 가 주사 셋팅으로 새면 안 됩니다: %s"
              % compat['orderFromInject'])
        check(compat['turnover'] == 'turnover', "switchMenu('turnover') 가 회전일로 안 갑니다: %s" % compat['turnover'])
        check(compat['tp'] == 'price' and compat['tpSub'] == 'tp', 'switchTurnoverTab(tp) 가 단가·견적 타사단가표로 안 갑니다: %s/%s' % (compat['tp'], compat['tpSub']))
        check(compat['backDash'] == 'turnover', 'switchTurnoverTab(dashboard) 가 회전일로 안 돌아옵니다: %s' % compat['backDash'])
        check(compat['notice'] == 'notice', "switchMenu('notice') 실패: %s" % compat['notice'])
        check(compat['guide'] == 'guide' and compat['rx'] == 'prescription' and compat['clientinfo'] == 'clientinfo',
              '기존 화면 전환 실패: %s' % compat)
        check(compat['groupInject'] in ('injectset', 'price', 'order', 'collection', 'turnover'),
              '주사 대분류로 이동하지 못했습니다: %s' % compat['groupInject'])
        first = pc.evaluate("() => { STATE.groupLeaf = {}; openGroup('inject'); return STATE.activeMenu; }")
        check(first == 'injectset', '주사 대분류의 첫 화면이 주사 셋팅이 아닙니다: %s' % first)
        check(compat['groupResult'] in ('perf', 'settle', 'ledger'), '실적 대분류 이동 실패: %s' % compat['groupResult'])

        # 약 검색·고시 합친 탭 — 서브 토글
        pc.evaluate("() => switchMenu('notice')")
        pc.wait_for_timeout(80)
        s = nav_state(pc)
        check([x['label'] for x in s['pills']].count('🔎약 검색·고시') or any('약 검색' in x['label'] for x in s['pills']),
              '약 검색·고시 알약 탭이 없습니다: %s' % [x['label'] for x in s['pills']])
        check(len(s['subs']) == 2 and any(x['active'] for x in s['subs']),
              '약 검색/고시 서브 토글이 2개이거나 선택 표시가 없습니다: %s' % s['subs'])

        # 서브 토글을 눌러 약 검색 ↔ 고시 전환
        pc.evaluate("""() => { const b = Array.from(document.querySelectorAll('#group-tabs .gt-sub'))
            .find(x => x.textContent.includes('약 검색')); b.click(); }""")
        pc.wait_for_timeout(150)
        check(pc.evaluate("() => STATE.activeMenu") == 'drug', '서브 토글로 약 검색·금기 전환이 안 됩니다')
        check(pc.evaluate("() => document.querySelectorAll('#group-tabs .gt-pill.active').length") == 1,
              '알약 탭이 하나만 선택 표시되지 않습니다')

        if shots:
            SHOTS.mkdir(parents=True, exist_ok=True)
            pc.evaluate("() => switchMenu('injectset')")
            pc.wait_for_timeout(150)
            pc.screenshot(path=str(SHOTS / 'CRM-v1.47-desktop-1280.png'))
        pc.close()

        # ---------------- 폰 390 · MASTER ----------------
        ph = browser.new_page(viewport={'width': 390, 'height': 844}, device_scale_factor=2)
        perrs = []
        ph.on('pageerror', lambda e: perrs.append(str(e)))
        ph.goto(url)
        ph.wait_for_timeout(400)
        ph.evaluate(LOGIN_JS)
        ph.wait_for_timeout(200)
        s = nav_state(ph)
        check(len(s['mnav']) == 5, '폰(MASTER) 하단 바가 5칸이 아닙니다: %d %s' % (len(s['mnav']), s['mnav']))
        check([x['label'] for x in s['mnav']] == ['🏠홈', '💊경구', '💉주사', '📊실적', '⚙️설정'],
              '폰 하단 바 5칸 구성이 다릅니다: %s' % [x['label'] for x in s['mnav']])
        widths = [x['w'] for x in s['mnav']]
        check(max(widths) - min(widths) <= 1, '폰 하단 바 칸 너비가 균등하지 않습니다: %s' % widths)
        check(s['docW'] <= s['winW'] + 1, '폰 화면에 가로 스크롤이 생겼습니다: %d > %d' % (s['docW'], s['winW']))
        mob = ph.evaluate("() => { const n = document.getElementById('mobile-nav'); return [n.scrollWidth, n.clientWidth]; }")
        check(mob[0] <= mob[1] + 1, '하단 바 안에 가로 스크롤이 있습니다: %s' % mob)

        # 폰에서 모든 화면 전환 — 오류 0 · 가로 스크롤 0
        for leaf in LEAVES:
            ph.evaluate("(id) => switchMenu(id)", leaf)
            ph.wait_for_timeout(60)
            s = nav_state(ph)
            check(s['activeMenu'] == leaf, '폰 %s 전환 실패: %s' % (leaf, s['activeMenu']))
            check(s['docW'] <= s['winW'] + 1, '폰 %s 화면 가로 스크롤: %d' % (leaf, s['docW']))
            check(len(s['pills']) >= 1, '폰 %s 화면 알약 탭 없음' % leaf)
        check(not perrs, '폰 화면 전환 중 스크립트 오류: %s' % perrs[:3])

        # 하단 바 칸을 눌러 대분류 이동
        ph.evaluate("() => switchMenu('board')")
        ph.wait_for_timeout(80)
        ph.evaluate("""() => { const b = Array.from(document.querySelectorAll('#mobile-nav .mnav-btn'))
            .find(x => x.dataset.group === 'inject'); b.click(); }""")
        ph.wait_for_timeout(120)
        check(ph.evaluate("() => STATE.activeMenu") in ('injectset', 'price', 'order', 'collection', 'turnover'),
              '하단 바 주사 칸으로 이동하지 못했습니다')

        if shots:
            ph.evaluate("() => switchMenu('injectset')")
            ph.wait_for_timeout(150)
            ph.screenshot(path=str(SHOTS / 'CRM-v1.47-phone-390.png'))

        # ---------------- 폰 390 · STAFF ----------------
        ph.evaluate("""() => {
          STATE.isMaster = false;
          STATE.user = { 아이디: 'wldnd', 담당자명: '최지웅', 권한: 'STAFF' };
          buildNavMenus(); switchMenu('board');
        }""")
        ph.wait_for_timeout(150)
        s = nav_state(ph)
        check(len(s['mnav']) == 4, '폰(STAFF) 하단 바가 4칸이 아닙니다: %d %s' % (len(s['mnav']), s['mnav']))
        check(all(x['group'] != 'setting' for x in s['mnav']), 'STAFF 하단 바에 설정 칸이 남아 있습니다')
        check(len(s['side']) == 4, 'STAFF 사이드바 대분류가 4개가 아닙니다: %d' % len(s['side']))
        ph.evaluate("() => switchMenu('docs')")
        ph.wait_for_timeout(100)
        txt = ph.evaluate("() => document.getElementById('main-content').innerText")
        check('MASTER 권한 전용' in txt, 'STAFF 가 설정 화면을 열 수 있습니다')
        if shots:
            ph.evaluate("() => switchMenu('board')")
            ph.wait_for_timeout(120)
            ph.screenshot(path=str(SHOTS / 'CRM-v1.47-phone-390-staff.png'))

        # ---------------- 비회원 맛보기 ----------------
        ph.evaluate("() => { STATE.isMaster = false; STATE.user = null; enterGuestPreview(); }")
        ph.wait_for_timeout(200)
        s = nav_state(ph)
        check(len(s['mnav']) == 5, '비회원 하단 바(👀 순위 + 4대분류)가 5칸이 아닙니다: %d' % len(s['mnav']))
        check(s['docW'] <= s['winW'] + 1, '비회원 화면 가로 스크롤: %d' % s['docW'])
        guild = ph.evaluate("() => enterGuestPreview() ? 1 : 0")
        ph.evaluate("() => switchMenu('drug')")
        ph.wait_for_timeout(100)
        txt = ph.evaluate("() => document.getElementById('main-content').innerText")
        check('비회원 미리보기 화면' in txt, '비회원 미리보기 화면이 뜨지 않습니다')
        check(len(nav_state(ph)['pills']) >= 1, '비회원 미리보기에 알약 탭이 없습니다')
        ph.close()
        browser.close()

    print('=' * 62)
    if fails:
        print('실패 %d / 검사 %d' % (len(fails), checks))
        for f in fails:
            print(' -', f)
    else:
        print('v1.47 메뉴 개편 검사: %d개 모두 통과' % checks)
    print('=' * 62)
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
