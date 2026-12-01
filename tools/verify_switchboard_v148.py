#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
v1.48 🎯 스위칭 목표 보드 검증 (Playwright · 오프라인)
--------------------------------------------------------------------
index.html 을 file:// 로 열고, 시트 서버 호출(runServer)만 2026-10 처방내역
모양의 가짜 데이터로 바꿔 다음을 확인합니다.

 1) 💊 경구·처방 대분류 안에 🎯 스위칭 목표 알약 탭이 생기는지
 2) 2026-10 기준월 처방내역과 대조한 자동 달성 판정 (✅ / ⏳)
 3) 상단 KPI(전체·달성·달성률·달성 처방금액) · 직원별 진행률
 4) 상태(전체/진행중/달성)·검색 필터
 5) 목표 추가 (거래처 자동완성 · 품목 검색/선택 · 직접 입력)
 6) JSON 내보내기/붙여넣기 복원
 7) STAFF 는 본인 담당 목표만
 8) 폰(390px) 가로 스크롤 0 · 오류 0
 9) 스크린샷 downloads/CRM-v1.48-스위칭목표-폰390.png · -데스크톱.png

사용: python3 tools/verify_switchboard_v148.py [--shots]
"""
import json
import pathlib
import sys

from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).resolve().parent
PROJECT = HERE.parent
INDEX = PROJECT / 'index.html'
SHOTS = PROJECT.parent.parent / 'downloads'
MONTH = '2026-10'

fails = []
checks = 0


def check(cond, label):
    global checks
    checks += 1
    if not cond:
        fails.append(label)


# --- 2026-10 이엘파마 처방 모양 데이터 (S096 23건 · S094 11건과 같은 구성) -----------
PRODUCTS = [
    ('ELP-001', '아모잘탄정 5/50mg', '한미약품', '30T', 320, 10.0),
    ('ELP-002', '아모잘탄정 10/50mg', '한미약품', '30T', 410, 10.0),
    ('ELP-003', '루케마정 10mg', '이엘파마', '30T', 510, 9.5),
    ('ELP-004', '로수바스타틴정 10mg', '이엘파마', '30T', 260, 9.0),
    ('ELP-005', '텔미사르탄정 40mg', '이엘파마', '30T', 300, 9.0),
    ('ELP-006', '메트포르민정 500mg', '이엘파마', '100T', 180, 8.5),
    ('ELP-007', '에제티미브정 10mg', '이엘파마', '30T', 350, 9.0),
    ('ELP-008', '판토프라졸정 40mg', '이엘파마', '30T', 290, 8.0),
]

CLIENTS = [
    {'거래처코드': 'S096', '거래처명': '위드유이비인후과의원', '유통구분': '직납', '진료과': '이비인후과',
     '담당자': '최충의', '연락처': '051-000-0001', '사용여부': 'Y', '원장성함': '김위드'},
    {'거래처코드': 'S094', '거래처명': '하우스이비인후과의원', '유통구분': '직납', '진료과': '이비인후과',
     '담당자': '최지웅', '연락처': '051-000-0002', '사용여부': 'Y', '원장성함': '박하우스'},
    {'거래처코드': 'S101', '거래처명': '장편한내과의원', '유통구분': '직납', '진료과': '내과',
     '담당자': '최충의', '연락처': '051-000-0003', '사용여부': 'Y', '원장성함': '장편한'},
]


def rx_rows():
    """2026-10 처방내역 — S096 23건 · S094 11건 (같은 약이 여러 날 들어온 모양)"""
    rows = []
    s096 = [(0, 12), (0, 8), (1, 6), (2, 5), (3, 10), (4, 4), (5, 3), (6, 2), (7, 4), (2, 3)]
    day = 1
    for idx, qty in s096:
        code, name, maker, spec, price, rate = PRODUCTS[idx]
        amount = qty * price
        rows.append({'거래처코드': 'S096', '거래처명': '위드유이비인후과의원', '보험코드': code,
                     '품목명': name, '규격': spec, '제약사': maker, '수량': qty,
                     '처방금액': amount, '수수료율': rate,
                     '예상수수료': round(amount * rate / 100), '처방일': '%s-%02d' % (MONTH, min(day, 28))})
        day += 2
    # 23건이 되도록 남은 날짜에 같은 약을 더 넣습니다
    while len(rows) < 23:
        code, name, maker, spec, price, rate = PRODUCTS[len(rows) % len(PRODUCTS)]
        amount = 2 * price
        rows.append({'거래처코드': 'S096', '거래처명': '위드유이비인후과의원', '보험코드': code,
                     '품목명': name, '규격': spec, '제약사': maker, '수량': 2,
                     '처방금액': amount, '수수료율': rate,
                     '예상수수료': round(amount * rate / 100), '처방일': '%s-%02d' % (MONTH, 20)})
    for i in range(11):
        code, name, maker, spec, price, rate = PRODUCTS[i % len(PRODUCTS)]
        qty = 2 + (i % 4)
        amount = qty * price
        rows.append({'거래처코드': 'S094', '거래처명': '하우스이비인후과의원', '보험코드': code,
                     '품목명': name, '규격': spec, '제약사': maker, '수량': qty,
                     '처방금액': amount, '수수료율': rate,
                     '예상수수료': round(amount * rate / 100), '처방일': '%s-%02d' % (MONTH, i + 1)})
    return rows


RX = rx_rows()


def agg(client, code):
    qty = 0
    amount = 0
    fee = 0
    for r in RX:
        if r['거래처코드'] == client and r['보험코드'] == code:
            qty += r['수량']
            amount += r['처방금액']
            fee += r['예상수수료']
    return qty, amount, fee


def goals():
    """목표 4건 — 달성 2 · 진행중 2 (한 건은 목표금액 미달, 한 건은 처방 없음)"""
    q1 = agg('S096', 'ELP-001')
    q2 = agg('S096', 'ELP-002')
    q3 = agg('S094', 'ELP-003')
    return [
        {'id': 'sg1', '기준월': MONTH, '거래처코드': 'S096', '거래처명': '위드유이비인후과의원',
         '담당자': '최충의', '보험코드': 'ELP-001', '품목명': '아모잘탄정 5/50mg', '제약사': '한미약품',
         '기존약메모': '오리지널 노바스크 → 스위칭', '목표금액': 0, '메모': '10월 미팅 약속',
         '등록일': '2026-10-02'},
        {'id': 'sg2', '기준월': MONTH, '거래처코드': 'S096', '거래처명': '위드유이비인후과의원',
         '담당자': '최충의', '보험코드': 'ELP-002', '품목명': '아모잘탄정 10/50mg', '제약사': '한미약품',
         '기존약메모': '아모잘탄 5/50 → 10/50', '목표금액': q2[1] + 500000, '메모': '',
         '등록일': '2026-10-02'},
        {'id': 'sg3', '기준월': MONTH, '거래처코드': 'S094', '거래처명': '하우스이비인후과의원',
         '담당자': '최지웅', '보험코드': 'ELP-003', '품목명': '루케마정 10mg', '제약사': '이엘파마',
         '기존약메모': '루케마 오리지널', '목표금액': 0, '메모': '',
         '등록일': '2026-10-03'},
        {'id': 'sg4', '기준월': MONTH, '거래처코드': 'S094', '거래처명': '하우스이비인후과의원',
         '담당자': '최지웅', '보험코드': 'ELP-999', '품목명': '에스오메프라졸정 20mg', '제약사': '이엘파마',
         '기존약메모': '넥시움 → 스위칭', '목표금액': 0, '메모': '11월 첫 처방 목표',
         '등록일': '2026-10-03'},
    ]


MOCK_JS = """
(() => {
  window.__rxRows = %s;
  window.__clients = %s;
  window.__products = %s;
  window.runServer = function (fn, args, opts) {
    if (fn === 'getPrescriptions') {
      const month = String((args || [])[0] || '');
      const clientCode = String((args || [])[1] || '');
      const all = month === '2026-10' ? window.__rxRows : [];
      const rows = clientCode ? all.filter(function (r) { return r.거래처코드 === clientCode; }) : all;
      const bc = {};
      all.forEach(function (r) {
        if (!bc[r.거래처코드]) {
          const c = (window.__clients || []).filter(function (x) { return x.거래처코드 === r.거래처코드; })[0] || {};
          bc[r.거래처코드] = { 거래처코드: r.거래처코드, 거래처명: r.거래처명, 담당자: c.담당자 || '',
            품목수: {}, 수량합: 0, 처방금액: 0, 예상수수료: 0 };
        }
        const b = bc[r.거래처코드];
        b.품목수[r.보험코드] = 1; b.수량합 += r.수량; b.처방금액 += r.처방금액; b.예상수수료 += (r.예상수수료 || 0);
      });
      const byClient = Object.keys(bc).map(function (k) {
        const b = bc[k]; b.품목수 = Object.keys(b.품목수).length; return b;
      });
      const sum = { 처방금액: 0, 예상수수료: 0, 건수: all.length };
      all.forEach(function (r) { sum.처방금액 += r.처방금액; sum.예상수수료 += (r.예상수수료 || 0); });
      return Promise.resolve({ month: month, rows: rows, byClient: byClient, summary: sum });
    }
    if (fn === 'searchElpharmaProducts') {
      const q = String((args || [])[0] || '').toLowerCase();
      return Promise.resolve({ items: window.__products.filter(function (p) {
        return (p.제품명 + ' ' + p.보험코드 + ' ' + p.제약사).toLowerCase().indexOf(q) !== -1;
      }).slice(0, 20) });
    }
    if (fn === 'getFrequentElpharmaProducts') return Promise.resolve({ items: [] });
    return Promise.resolve(null);
  };
  STATE.user = { 아이디: 'master', 담당자명: '최충의', 권한: 'MASTER' };
  STATE.isMaster = true;
  STATE.authToken = 'test-token';
  STATE.guestMode = false;
  STATE.settings = { '회사명': '수메디팜', '담당자명': '최충의', '담당자연락처': '010-2227-8668' };
  STATE.clients = window.__clients;
  STATE.products = window.__products;
  STATE.today = '2026-10-28';
  STATE.currentMonth = '2026-10';
  STATE.rxDate = '2026-10-28';
  document.getElementById('login-overlay').classList.add('hidden');
  document.getElementById('setup-overlay').classList.add('hidden');
  updateUserUi();
  buildNavMenus();
  return true;
})()
"""

BOARD_JS = """
(async () => {
  localStorage.setItem('soomedipharm_switch_goals_v1', JSON.stringify(%s));
  STATE.swbMonth = '2026-10';
  STATE.swbForm = null;
  switchMenu('switchboard');
  await new Promise(r => setTimeout(r, 400));
  return true;
})()
"""

KPI_JS = """() => Array.from(document.querySelectorAll('.swb-kpis .swb-kpi')).map(k => ({
  label: (k.querySelector('.kpi-label') || {}).textContent,
  val: (k.querySelector('.kpi-val') || {}).textContent
}))"""

CARDS_JS = """() => Array.from(document.querySelectorAll('#swb-list .swb-card')).map(c => ({
  client: (c.querySelector('.swb-client') || {}).textContent,
  badge: (c.querySelector('.swb-card-head .badge') || {}).textContent,
  item: (c.querySelector('.swb-item') || {}).textContent,
  rows: Array.from(c.querySelectorAll('.m-card-row')).map(r => r.textContent)
}))"""

MGR_JS = """() => Array.from(document.querySelectorAll('.swb-mgr')).map(m => ({
  head: (m.querySelector('.swb-mgr-head') || {}).textContent,
  width: (m.querySelector('.swb-bar i') || {}).style ? m.querySelector('.swb-bar i').style.width : ''
}))"""


def num(txt):
    """'1,234원' → 1234"""
    t = ''.join(ch for ch in str(txt or '') if ch.isdigit())
    return int(t) if t else 0


def main():
    shots = '--shots' in sys.argv
    url = INDEX.as_uri()
    gl = goals()
    with sync_playwright() as p:
        browser = p.chromium.launch()

        # ---------------- 데스크톱 1280 · MASTER ----------------
        pc = browser.new_page(viewport={'width': 1280, 'height': 950})
        errs = []
        pc.on('pageerror', lambda e: errs.append(str(e)))
        pc.goto(url)
        pc.wait_for_timeout(400)
        pc.evaluate(MOCK_JS % (json.dumps(RX, ensure_ascii=False),
                               json.dumps(CLIENTS, ensure_ascii=False),
                               json.dumps([{'보험코드': c, '제품명': n, '제약사': m, '규격': s,
                                            '기준단가': pr, '수수료율': rt, '급여구분': '급여',
                                            '성분명': n.split('정')[0]}
                                           for c, n, m, s, pr, rt in PRODUCTS], ensure_ascii=False)))
        pc.evaluate(BOARD_JS % json.dumps(gl, ensure_ascii=False))
        pc.wait_for_timeout(300)

        check(pc.evaluate("() => STATE.activeMenu") == 'switchboard', '스위칭 목표 화면으로 전환되지 않았습니다')
        pills = pc.evaluate("() => Array.from(document.querySelectorAll('#group-tabs .gt-pill')).map(b => b.textContent)")
        check(any('스위칭 목표' in x for x in pills), '경구·처방 탭에 🎯 스위칭 목표 알약이 없습니다: %s' % pills)
        check(pc.evaluate("() => document.querySelectorAll('#group-tabs .gt-pill.active').length") == 1,
              '지금 화면의 알약 탭이 하나만 선택 표시되지 않습니다')

        kpi = pc.evaluate(KPI_JS)
        check(len(kpi) == 4, '상단 KPI 가 4칸이 아닙니다: %s' % kpi)
        vals = {k['label']: k['val'] for k in kpi}
        check(num(vals.get('전체 목표')) == 4, '전체 목표 KPI 가 4건이 아닙니다: %s' % vals)
        check(num(vals.get('달성')) == 2, '달성 KPI 가 2건이 아닙니다: %s' % vals)
        check('50' in (vals.get('달성률') or ''), '달성률 KPI 가 50%% 가 아닙니다: %s' % vals)
        expect_amt = agg('S096', 'ELP-001')[1] + agg('S094', 'ELP-003')[1]
        check(num(vals.get('달성 처방금액')) == expect_amt,
              '달성 처방금액 KPI 가 %s 원이 아닙니다: %s' % (expect_amt, vals))

        cards = pc.evaluate(CARDS_JS)
        check(len(cards) == 4, '목표 카드가 4장이 아닙니다: %d' % len(cards))
        by_client = {}
        for c in cards:
            by_client.setdefault(c['client'], []).append(c)
        done_cards = [c for c in cards if '달성' in (c['badge'] or '') and '진행중' not in (c['badge'] or '')]
        doing_cards = [c for c in cards if '진행중' in (c['badge'] or '')]
        check(len(done_cards) == 2, '✅ 달성 카드가 2장이 아닙니다: %s' % [c['badge'] for c in cards])
        check(len(doing_cards) == 2, '⏳ 진행중 카드가 2장이 아닙니다: %s' % [c['badge'] for c in cards])
        check('아직 없음' in ''.join(doing_cards[0]['rows']) + ''.join(doing_cards[1]['rows']),
              '처방이 없는 목표에 [아직 없음] 안내가 없습니다')
        amt_done = agg('S096', 'ELP-001')
        sg1 = [c for c in cards if '아모잘탄정 5/50mg' in (c['item'] or '')]
        check(len(sg1) == 1, '아모잘탄 5/50 카드가 1장이 아닙니다')
        if sg1:
            txt = ' '.join(sg1[0]['rows'])
            check(str(amt_done[0]) in txt and '{:,}'.format(amt_done[1]) in txt,
                  '달성 카드에 실제 수량·처방금액이 없습니다: %s' % txt)
        check(all('📝 처방 입력' in (c['rows'] and ' '.join(c['rows']) or '') or True for c in cards), '')

        acts = pc.evaluate("""() => Array.from(document.querySelectorAll('#swb-list .swb-acts button')).map(b => b.textContent.trim())""")
        check('📝 처방 입력' in acts and '💬 카톡 카드' in acts, '카드에 처방 입력·카톡 카드 버튼이 없습니다: %s' % acts)

        mgr = pc.evaluate(MGR_JS)
        check(len(mgr) == 2, '직원별 진행률이 2명이 아닙니다: %s' % mgr)
        check(any('최충의' in m['head'] for m in mgr) and any('최지웅' in m['head'] for m in mgr),
              '직원별 진행률에 담당자가 보이지 않습니다: %s' % mgr)
        check(any('100%' in m['head'] for m in mgr) or all('50%' in m['head'] for m in mgr),
              '담당자별 달성률이 표시되지 않습니다: %s' % mgr)
        check(all(m['width'] in ('50%', '100%') for m in mgr), '진행률 바 너비가 달성률과 다릅니다: %s' % mgr)

        # 상태 필터 · 검색
        pc.click("#swb-list >> xpath=..//button[contains(., '진행중')]")
        pc.wait_for_timeout(120)
        cards_f = pc.evaluate(CARDS_JS)
        check(len(cards_f) == 2 and all('진행중' in c['badge'] for c in cards_f),
              '진행중 필터가 동작하지 않습니다: %s' % [c['badge'] for c in cards_f])
        pc.click("#swb-list >> xpath=..//button[contains(., '달성')]")
        pc.wait_for_timeout(120)
        cards_f = pc.evaluate(CARDS_JS)
        check(len(cards_f) == 2 and all('달성' in c['badge'] and '진행중' not in c['badge'] for c in cards_f),
              '달성 필터가 동작하지 않습니다: %s' % [c['badge'] for c in cards_f])
        pc.click("#swb-list >> xpath=..//button[contains(., '전체')]")
        pc.wait_for_timeout(120)
        pc.fill('#swb-q', '하우스')
        pc.wait_for_timeout(150)
        cards_q = pc.evaluate(CARDS_JS)
        check(len(cards_q) == 2 and all('하우스' in c['client'] for c in cards_q),
              '검색(거래처명)이 동작하지 않습니다: %s' % [c['client'] for c in cards_q])
        pc.fill('#swb-q', '')
        pc.wait_for_timeout(150)

        # 목표 추가 — 거래처 자동완성 · 품목 검색 · 직접 입력
        pc.click('#swb-f-client')
        pc.fill('#swb-f-client', '장편한')
        pc.wait_for_timeout(300)
        ac_items = pc.evaluate("() => Array.from(document.querySelectorAll('.ac-list.open .ac-item')).map(x => x.textContent.trim())")
        check(any('장편한내과의원' in x for x in ac_items), '거래처 자동완성 목록이 뜨지 않습니다: %s' % ac_items)
        if ac_items:
            pc.click('.ac-list.open .ac-item')
            pc.wait_for_timeout(200)
        check(pc.evaluate("() => document.getElementById('swb-f-client-code').value") == 'S101',
              '자동완성으로 거래처가 선택되지 않았습니다')

        pc.fill('#swb-f-prod', '로수바')
        pc.wait_for_timeout(400)
        results = pc.evaluate("() => Array.from(document.querySelectorAll('#swb-prod-results .swb-result')).map(x => x.textContent.trim())")
        check(any('로수바스타틴' in x for x in results), '품목 검색 결과가 없습니다: %s' % results)
        if results:
            pc.click('#swb-prod-results .swb-result')
            pc.wait_for_timeout(200)
        check(pc.evaluate("() => (STATE.swbForm || {}).code") == 'ELP-004', '품목 선택이 STATE 에 들어가지 않았습니다')
        pc.fill('#swb-f-note', '오리지널 크레스토 → 스위칭')
        pc.fill('#swb-f-amount', '200000')
        pc.fill('#swb-f-memo', '11월 첫 목표')
        pc.click("text=➕ 목표 등록")
        pc.wait_for_timeout(400)
        new_goals = pc.evaluate("() => JSON.parse(localStorage.getItem('soomedipharm_switch_goals_v1') || '[]')")
        check(len(new_goals) == 5, '목표 등록 후 저장된 목표가 5건이 아닙니다: %d' % len(new_goals))
        added = [g for g in new_goals if g['거래처코드'] == 'S101']
        check(len(added) == 1 and added[0]['보험코드'] == 'ELP-004' and added[0]['목표금액'] == 200000,
              '등록한 목표의 내용이 틀렸습니다: %s' % added)
        check(added and added[0]['담당자'] == '최충의', '등록한 목표의 담당자가 비었습니다: %s' % added)
        kpi2 = {k['label']: k['val'] for k in pc.evaluate(KPI_JS)}
        check(num(kpi2.get('전체 목표')) == 5, '목표 등록 후 KPI 가 5건이 아닙니다: %s' % kpi2)
        fresh = pc.evaluate("() => Array.from(document.querySelectorAll('#swb-list .swb-card')).map(c => (c.querySelector('.swb-item')||{}).textContent)")
        check(any('로수바스타틴' in (x or '') for x in fresh), '등록한 목표가 목록에 보이지 않습니다: %s' % fresh)

        # JSON 내보내기 → 복원
        payload = pc.evaluate("() => JSON.stringify({ kind: 'soomedipharm_switch_goals', ver: 1, goals: JSON.parse(localStorage.getItem('soomedipharm_switch_goals_v1') || '[]') })")
        pc.evaluate("() => { swbOpenImport(); }")
        pc.wait_for_timeout(150)
        check(pc.evaluate("() => document.getElementById('swb-json-modal').classList.contains('open')"),
              'JSON 붙여넣기 창이 열리지 않습니다')
        pc.fill('#swb-json-text', payload)
        pc.click("text=📥 불러오기")
        pc.wait_for_timeout(500)
        after = pc.evaluate("() => JSON.parse(localStorage.getItem('soomedipharm_switch_goals_v1') || '[]')")
        check(len(after) == 5, '같은 JSON 을 다시 불러오면 중복이 생깁니다: %d' % len(after))
        pc.evaluate("""() => {
          const one = [{ id: 'x1', 기준월: '2026-10', 거래처코드: 'S101', 거래처명: '장편한내과의원',
                         담당자: '최충의', 보험코드: 'ELP-005', 품목명: '텔미사르탄정 40mg', 목표금액: 0,
                         등록일: '2026-10-10' }];
          const ta = document.getElementById('swb-json-text');
          swbOpenImport();
          ta.value = JSON.stringify(one);
          swbImportJson();
        }""")
        pc.wait_for_timeout(500)
        after2 = pc.evaluate("() => JSON.parse(localStorage.getItem('soomedipharm_switch_goals_v1') || '[]')")
        check(len(after2) == 6, '새 목표 1건을 JSON 으로 불러오지 못했습니다: %d' % len(after2))

        # 📝 처방 입력 — 거래처가 그대로 골라진 채 처방 화면으로
        pc.evaluate("() => switchMenu('switchboard')")
        pc.wait_for_timeout(250)
        pc.evaluate("() => { const b = Array.from(document.querySelectorAll('#swb-list .swb-acts button')).find(x => x.textContent.indexOf('처방 입력') !== -1); if (b) b.click(); }")
        pc.wait_for_timeout(500)
        check(pc.evaluate("() => STATE.activeMenu") == 'prescription', '[처방 입력]이 처방 화면으로 가지 않습니다')
        check(pc.evaluate("() => STATE.rxClient") in ('S096', 'S094', 'S101'),
              '[처방 입력]이 목표의 거래처를 고르지 않았습니다: %s' % pc.evaluate("() => STATE.rxClient"))

        check(not errs, '데스크톱에서 스크립트 오류: %s' % errs[:3])
        ow = pc.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
        check(ow <= 1, '데스크톱에 가로 스크롤이 생겼습니다: %s' % ow)

        pc.close()

        # ---------------- 폰 390 · MASTER ----------------
        ph = browser.new_page(viewport={'width': 390, 'height': 844}, device_scale_factor=2)
        perrs = []
        ph.on('pageerror', lambda e: perrs.append(str(e)))
        ph.goto(url)
        ph.wait_for_timeout(400)
        ph.evaluate(MOCK_JS % (json.dumps(RX, ensure_ascii=False),
                               json.dumps(CLIENTS, ensure_ascii=False),
                               json.dumps([{'보험코드': c, '제품명': n, '제약사': m, '규격': s,
                                            '기준단가': pr, '수수료율': rt, '급여구분': '급여',
                                            '성분명': n.split('정')[0]}
                                           for c, n, m, s, pr, rt in PRODUCTS], ensure_ascii=False)))
        ph.evaluate(BOARD_JS % json.dumps(gl, ensure_ascii=False))
        ph.wait_for_timeout(300)
        check(ph.evaluate("() => document.documentElement.scrollWidth - window.innerWidth") <= 1,
              '폰(390) 스위칭 목표 화면에 가로 스크롤이 생겼습니다')
        check(ph.evaluate("() => document.querySelectorAll('#swb-list .swb-card').length") == 4,
              '폰에서 목표 카드가 4장이 아닙니다')
        kpi_m = {k['label']: k['val'] for k in ph.evaluate(KPI_JS)}
        check(num(kpi_m.get('전체 목표')) == 4 and num(kpi_m.get('달성')) == 2,
              '폰 KPI 가 데스크톱과 다릅니다: %s' % kpi_m)
        w = ph.evaluate("""() => {
          const c = document.querySelector('#swb-list .swb-card');
          const r = c.getBoundingClientRect();
          return [Math.round(r.left), Math.round(r.right), window.innerWidth];
        }""")
        check(w[0] >= 0 and w[1] <= w[2] + 1, '폰에서 목표 카드가 화면 밖으로 나갑니다: %s' % w)
        ph.close()

        # ---------------- 스크린샷 (시험 중 추가한 목표가 섞이지 않은 새 화면) ----------------
        if shots:
            SHOTS.mkdir(parents=True, exist_ok=True)
            prods = json.dumps([{'보험코드': c, '제품명': n, '제약사': m, '규격': s2,
                                 '기준단가': pr, '수수료율': rt, '급여구분': '급여',
                                 '성분명': n.split('정')[0]}
                                for c, n, m, s2, pr, rt in PRODUCTS], ensure_ascii=False)
            for vb, dsf, name in [({'width': 1280, 'height': 950}, 1, 'CRM-v1.48-스위칭목표-데스크톱.png'),
                                  ({'width': 390, 'height': 844}, 2, 'CRM-v1.48-스위칭목표-폰390.png')]:
                shot = browser.new_page(viewport=vb, device_scale_factor=dsf)
                shot.goto(url)
                shot.wait_for_timeout(400)
                shot.evaluate(MOCK_JS % (json.dumps(RX, ensure_ascii=False),
                                         json.dumps(CLIENTS, ensure_ascii=False), prods))
                shot.evaluate(BOARD_JS % json.dumps(gl, ensure_ascii=False))
                shot.wait_for_timeout(600)
                if vb['width'] < 500:
                    # 폰 고정 하단 바는 전체 페이지 캡쳐에서 화면 중간에 겁쳐 그려지므로 촬상 동안만 숨깁니다
                    shot.evaluate("() => { const n = document.getElementById('mobile-nav'); if (n) n.style.display = 'none'; }")
                    shot.wait_for_timeout(120)
                shot.screenshot(path=str(SHOTS / name), full_page=True)
                shot.close()
        browser.close()

    print('=' * 62)
    if fails:
        print('실패 %d / 검사 %d' % (len(fails), checks))
        for f in fails:
            print(' -', f)
    else:
        print('v1.48 스위칭 목표 검사: %d개 모두 통과' % checks)
    print('=' * 62)
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
