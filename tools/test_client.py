#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
클라이언트(index.html) 정적 검사 + 순수 함수 실행 검사
--------------------------------------------------------------------
1) 스크립트 문법(esprima)
2) v1.4 필수 요소(버전·메뉴·회원가입 예시·신규 함수) 확인
3) onclick 등에서 부르는 함수가 실제로 정의되어 있는지 확인
4) 화면이 runServer('함수명')으로 부르는 서버 함수가 Code.gs 공개 목록에 있는지 확인
5) Date/STATE 만 있으면 도는 순수 함수(생일 D-day 등)는 QuickJS 로 실제 실행

사용: python3 tools/test_client.py
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)
INDEX = os.path.join(PROJECT, 'index.html')
CODEGS = os.path.abspath(os.path.join(PROJECT, '..', '..', 'downloads', 'Code.gs'))

fails = []
checks = 0


def check(cond, label):
    global checks
    checks += 1
    if not cond:
        fails.append(label)



def extract_fn(js, name):
    """`   function name(...) { ... }` 블록을 중괄호 깊이로 잘라 냅니다 (QuickJS 실행용)."""
    m = re.search(r'\n   (?:async )?function %s\(' % re.escape(name), js)
    if not m:
        return None
    start = m.start() + 1
    i = js.index('{', m.start())
    depth = 0
    while i < len(js):
        ch = js[i]
        if ch == '{':
            depth += 1
        elif ch == '}':
            depth -= 1
            if depth == 0:
                return js[start:i + 1]
        i += 1
    return None


def extract_maker_map(js):
    """index.html 의 /* MAKER_MAP_START */ … /* MAKER_MAP_END */ 안의 선언을 그대로 꺼냅니다."""
    m = re.search(r'/\* MAKER_MAP_START \*/\n(.*?)\n\s*/\* MAKER_MAP_END \*/', js, re.S)
    return m.group(1) if m else None


def load_maker_ctx(ctx, js):
    """makerOf_ 가 쓰는 '예전 자사 표기 판정 + 앱 내장 제약사 목록' 을 실행 문맥에 넣습니다."""
    block = extract_maker_map(js)
    if not block:
        return False
    ctx.eval("const LEGACY_MAKER_LABELS = ['자사(휴온스·페이서)', '자사(페이서)', '자사'];")
    ctx.eval("const DISTRIBUTOR_LABEL = '페이서써플라이(주)';")
    ctx.eval(block)
    for name in ['isLegacyMakerLabel_', 'builtinMakerOf_']:
        fn = extract_fn(js, name)
        if fn is None:
            return False
        ctx.eval(fn)
    return True



ING_FUNCS = ['ingKoSyl_', 'ingKoAscii_', 'ingKoIsVowelAt_', 'ingKoTranslit_', 'ingKoKey_', 'ingKoWord_',
             'ingKoBaseToken_', 'ingKoTokenKo_', 'ingKoOf_', 'ingLabel_', 'ingText_']
ING_CONSTS = ['ING_KO_SALT_', 'ING_KO_FORM_', 'ING_KO_ONSET_', 'ING_KO_CODA_', 'ING_KO_VOWELS_',
              'ING_KO_O_IDX_', 'ING_KO_V_IDX_', 'ING_KO_C_IDX_']


def load_ing_ctx(ctx, js):
    """v1.22 — 영문 성분명 → 한글 발음 병기(사전·음차 함수)를 QuickJS 문맥에 넣습니다."""
    m = re.search(r'/\* ING_KO_START \*/\n(.*?)\n\s*/\* ING_KO_END \*/', js, re.S)
    if not m:
        return False
    ctx.eval(m.group(1))
    for name in ING_CONSTS:
        mm = re.search(r'\n   const %s = (.*?);\n' % name, js, re.S)
        if not mm:
            return False
        ctx.eval('const %s = %s;' % (name, mm.group(1)))
    for name in ING_FUNCS:
        block = extract_fn(js, name)
        if block is None:
            return False
        ctx.eval(block)
    ctx.eval("if (typeof esc !== 'function') {"
             " function esc(s) { return String(s == null ? '' : s)"
             ".replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;'); } }")
    return True


def ing_dict(js):
    """index.html 에 심은 성분 사전(영문 → 한글)을 dict 로."""
    m = re.search(r'/\* ING_KO_START \*/\n(.*?)\n\s*/\* ING_KO_END \*/', js, re.S)
    if not m:
        return {}
    out = {}
    for k, v in re.findall(r'"((?:[^"\\]|\\.)*)"\s*:\s*"((?:[^"\\]|\\.)*)"', m.group(1)):
        out[k] = v
    return out

def main():
    html = open(INDEX, encoding='utf-8').read()
    scripts = re.findall(r'<script>(.*?)</script>', html, re.S)
    check(len(scripts) >= 1, '인라인 스크립트를 찾지 못했습니다')
    js = scripts[0] if scripts else ''
    # v1.50 🏷️ 추천 상병코드 — 앱에 박아 둔 KCD 상수 블록
    m_kcd = re.search(r'/\* KCD_START.*?/\* KCD_END \*/', js, re.S)

    # 1) 문법
    try:
        import esprima
        try:
            esprima.parseScript(js)
            check(True, '')
        except Exception as e:  # noqa: BLE001
            check(False, '스크립트 문법 오류: %s' % e)
    except ImportError:
        print('(esprima 없음 — 문법 검사 생략: pip install esprima)')

    # 2) v1.14 요소
    check("const APP_VERSION = 'v1.56'" in js, 'APP_VERSION 이 v1.56 이 아닙니다')
    check('<title>수메디팜 미니 CRM v1.56</title>' in html, '브라우저 탭 제목의 버전이 v1.56 이 아닙니다')
    check('ver-chip">v1.56' in html and 'ver-chip dark">v1.56' in html, '로그인 화면·상단 바의 버전 칩이 v1.56 이 아닙니다')
    check('id: \'drug\'' in js and 'renderDrugPage' in js, '약 검색 메뉴가 없습니다')
    check("id: 'guide'" in js and 'renderGuidePage' in js, '처방 셋팅 메뉴가 없습니다')
    # v1.11 — 🧭 처방 셋팅은 경구제 전용 · 💉 주사제 셋팅은 💉 주사제 주문 메뉴 안 탭
    check('guideTabBar_' not in js and 'switchGuideTab' not in js and 'guideTab:' not in js,
          '처방 셋팅에 경구제/주사제 2탭 전환이 남아 있습니다')
    # v1.47 — 주사제 셋팅은 '주사 셋팅' 중분류로 분리, 예전 두 탭 호출은 switchOrderTab 이 이어 줌
    check("id: 'injectset'" in js and "id: 'price'" in js and 'switchOrderTab' in js and "orderTab: 'entry'" in js,
          '주사 셋팅·단가견적 중분류나 switchOrderTab 호환이 없습니다')
    check('💳 주문(매출) 등록' in js, '주문(매출) 등록 탭 이름이 없습니다')
    check('주사제 셋팅 (프로토콜·배합금기)' in js, '주사제 셋팅 탭 이름이 없습니다')
    check('renderInjectPanelHtml_' in js and 'renderInjectBody' in js, '주사제 셋팅 화면이 없습니다')
    check('runInjectRecommend' in js and 'loadInjectGuide' in js, '주사제 셋팅 조회가 없습니다')
    check('injectSendToOrder' in js and 'copyInjectSet' in js, '주사제 → 매출/세팅 연결이 없습니다')
    check('경구제(원외처방) 전용' in js and '💉 주사제 셋팅' in js, '제형 전용 배지가 없습니다')
    check('function openInjectSetting' in js, '경구 화면 → 주사제 셋팅 탭 이동 함수가 없습니다')
    check("form: '경구'" in js, '경구 추천에 form:경구 가 없습니다')
    check('guideOralOnlyRec_' in js, '경구 전용 안전장치가 없습니다')
    check('guideRateLiftHtml_' in js and '상한1평균수수료율' in js and '요율향상' in js, '최소 제약사 요율 향상 안내가 없습니다')
    check('guideMakerChipsHtml_' in js, '제약사별 품목 배지가 없습니다')
    check('guideFindProduct_' in js and 'guideCacheProduct_' in js, '가이드 품목 캐시가 없습니다')
    check('setGuideMaxMakers' in js and 'guideMaxMakers' in js, '최소 제약사 개수 선택이 없습니다')
    check("maxMakers: STATE.guideMaxMakers" in js, '최소 제약사 상한이 서버로 전달되지 않습니다')
    check('injCautionsHtml_' in js and 'renderInjectProtocols' in js and 'renderInjectCards' in js, '주사 프로토콜·배합금기 화면이 없습니다')
    check('injWarnHtml_' in js and 'toggleInjPick' in js, '배합금기 자동 경고가 없습니다')
    check('loadCoverageNotes' in js and 'renderCoverageCard' in js, '급여·삭감 가이드 카드가 없습니다')
    check('onInjectProtoQuery' in js, '프로토콜 검색이 없습니다')
    check('pendingOrderProduct' in js, '주문 등록 자동 채우기가 없습니다')
    check('serverAtLeast_' in js and 'versionNum_' in js, '서버 버전 비교가 없습니다')
    check('id="rg-name" autocomplete="name" placeholder="홍길동"' in html, '회원가입 이름 예시가 홍길동이 아닙니다')
    check('renderDashSearchCard' in js and 'onDashSearch' in js, '대시보드 바로 검색이 없습니다')
    check('birthday-banner' in js and 'renderBirthdayBanner' in js, '생일 알림 배너가 없습니다')
    check('kpicSearch' in js and 'kpicDrugDetail' in js, '약학정보원 연계 호출이 없습니다')
    check('drugAutoLink' in js and 'renderAutoLink' in js and 'loadAutoLink' in js, '약학정보원 자동 연동 화면이 없습니다')
    check('checkKpicHealth' in js and 'kpicHealth' in js, '약학정보원 연동 점검이 없습니다')
    check("id=\\\"drug-autolink\\\"" in js or "'<div id=\"drug-autolink\"></div>'" in js, '약학정보원 자동 연동 자리가 없습니다')
    check('getDeptGuide' in js and 'recommendRegimen' in js, '처방 셋팅/추천 호출이 없습니다')
    check('saveClientProfile' in js and 'submitClientProfile' in js, '원장 정보 저장이 없습니다')
    check('loadBirthdaySettings' in js and 'installBirthdayTrigger' in js, '생일 알림 설정이 없습니다')
    check('applyGuidePending' in js, '처방전으로 보내기 연결이 없습니다')

    # 2-d) v1.22 — 영문 성분명 한글 발음 병기
    check('/* ING_KO_START */' in js and '/* ING_KO_END */' in js, '성분 한글 발음 사전 구역이 없습니다')
    _dict = ing_dict(js)
    check(len(_dict) >= 600, '성분 한글 발음 사전이 너무 작습니다: %d개' % len(_dict))
    for en, ko in [('amlodipine', '암로디핀'), ('acetylcysteine', '아세틸시스테인'),
                   ('acebrophylline', '아세브로필린'), ('ambroxol', '암브록솔'),
                   ('atorvastatin', '아토르바스타틴'), ('rosuvastatin', '로수바스타틴'),
                   ('rabeprazole', '라베프라졸'), ('esomeprazole', '에소메프라졸'),
                   ('rebamipide', '레바미피드'), ('mosapride', '모사프리드'),
                   ('metformin', '메트포르민'), ('losartan', '로사르탄'),
                   ('valsartan', '발사르탄'), ('telmisartan', '텔미사르탄'),
                   ('sitagliptin', '시타글립틴'), ('dapagliflozin', '다파글리플로진'),
                   ('empagliflozin', '엠파글리플로진'), ('celecoxib', '셀레콕시브'),
                   ('loxoprofen', '록소프로펜'), ('aceclofenac', '아세클로페낙'),
                   ('acetaminophen', '아세트아미노펜'), ('pregabalin', '프레가발린'),
                   ('gabapentin', '가바펜틴'), ('levofloxacin', '레보플록사신'),
                   ('cefaclor', '세파클러'), ('choline alfoscerate', '콜린알포세레이트')]:
        check(_dict.get(en) == ko, '성분 사전 %s → %s 가 아닙니다(%s)' % (en, ko, _dict.get(en)))
    # 화면 적용 — 한글 발음 병기를 거치는 자리
    for label, needle in [
        ('처방 셋팅 제약사 성분 칩', "ingLabel_(g.성분명) + ' <small>' + fmtNum(g.품목수)"),
        ('처방 셋팅 성분 품목 표 제목', "'<div class=\"card-title\"><span>💊 ' + ingLabel_(g.성분명)"),
        ('처방 셋팅 성분 검색 그룹 머리', "ingLabel_(g.성분명 || key)"),
        ('담은 품목 목록 성분 열', "(r.성분 ? ingLabel_(r.성분) : '-')"),
        ('주사제 셋팅 카테고리 성분', "ingLabel_(g.성분명) + '</strong>"),
        ('약 검색 성분 묶음', "ingLabel_(g.성분명 || '성분 미등록')"),
        ('약학정보원 상세 성분', "it.성분한글 ? esc(it.성분한글) : ingLabel_(it.성분명)"),
        ('타사단가표 성분', "(p.성분명 ? ingLabel_(p.성분명) : '-')"),
    ]:
        check(needle in js, '%s 에 한글 발음 병기가 없습니다' % label)
    check('function ingLabel_' in js and 'function ingText_' in js and 'function ingKoOf_' in js,
          '한글 발음 병기 함수(ingLabel_·ingText_·ingKoOf_)가 없습니다')
    check('.ing-ko' in html, '한글 발음 표시용 CSS(.ing-ko)가 없습니다')
    check('guideMakerKoQ' in js and 'koFilter' in js, '한글 발음으로 제약사 성분을 거르는 처리가 없습니다')

    try:
        import quickjs
        ctx22 = quickjs.Context()
        check(load_ing_ctx(ctx22, js), '성분 한글 발음 함수를 실행 문맥에 넣지 못했습니다')

        def q22(expr):
            v = ctx22.eval(expr)
            return v.decode() if isinstance(v, bytes) else v

        def ing22(name):
            return q22('ingKoOf_(%s)' % json.dumps(name, ensure_ascii=False))

        cases = [
            ('Acebrophylline 100mg', '아세브로필린'),
            ('Acetylcysteine 200mg', '아세틸시스테인'),
            ('Ambroxol HCl 30mg', '암브록솔'),
            ('Amlodipine Besylate 5mg', '암로디핀'),
            ('Acetaminophen 325mg+Tramadol hydrochloride 37.5mg', '아세트아미노펜+트라마돌'),
            ('Valsartan 80mg+Hydrochlorothiazide 12.5mg', '발사르탄+히드로클로로티아지드'),
            ('Atorvastatin calcium trihydrate 10.85mg (10mg as atorvastatin)', '아토르바스타틴'),
            ('S-amlodipine besylate 2.5mg', '에스암로디핀'),
            ('라베프라졸 10mg', ''),
            ('글루타치온', ''),
            ('중 Hyaluronate 20mg', '히알루론산'),
            ('Ezetimibe 10mg+Rosuvastatin calcium 10.4mg (Rosuvastatin으로서 10mg)', '에제티미브+로수바스타틴'),
        ]
        for name, want in cases:
            got = ing22(name)
            check(got == want, '성분 한글 발음 %r → %r (기대 %r)' % (name, got, want))
        check(ing22('Xyzabepine 10mg') != '', '사전에 없는 영문 성분이 빈 발음으로 나옵니다')

        label = q22('ingLabel_("Acebrophylline 100mg")')
        check('Acebrophylline 100mg' in label and '(아세브로필린)' in label and 'ing-ko' in label,
              '성분 표시 형식이 영문+(한글) 이 아닙니다: %s' % label)
        label_ko = q22('ingLabel_("라베프라졸 10mg")')
        check(label_ko == '라베프라졸 10mg', '한글 성분명에 괄호가 겹쳐 붙었습니다: %s' % label_ko)
        txt = q22('ingText_("Acetylcysteine 200mg")')
        check(txt == 'Acetylcysteine 200mg (아세틸시스테인)', '출력물용 글자 형식이 다릅니다: %s' % txt)
    except ImportError:
        print('(quickjs 없음 — 성분 한글 발음 실행 검사 생략: pip install quickjs)')

    # 2-e) v1.23 — 인쇄/PDF 합계 행: 연회색 배경 + 진한 글자색 (어두운 배경에 검은 글자 금지)
    def lum_(hexcolor):
        """#rrggbb 의 상대 밝기(0=검정, 1=흰색)"""
        h = hexcolor.strip().lstrip('#')
        if len(h) == 3:
            h = ''.join(c * 2 for c in h)
        r, g, b = (int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    def print_rules_(doc):
        """@media print 안의 #print-area 규칙을 (선택자, 본문) 으로 뽑습니다."""
        block = re.search(r'/\* ---------------- Print / PDF A4 Styles ---------------- \*/([\s\S]*?)</style>', doc)
        out = []
        if not block:
            return out
        body = re.sub(r'/\*[\s\S]*?\*/', ' ', block.group(1))   # 주석 제거 후 선택자 비교
        for m in re.finditer(r'([^{}]+)\{([^{}]*)\}', body):
            sel = ' '.join(m.group(1).split())
            if sel.startswith('#print-area'):
                out.append((sel, m.group(2)))
        return out

    _doc23 = open(INDEX, encoding='utf-8').read()
    _rules23 = print_rules_(_doc23)
    check(bool(_rules23), '인쇄용 CSS(#print-area) 규칙을 찾지 못했습니다')
    _tot23 = next((body for sel, body in _rules23 if sel == '#print-area .tot'), '')
    _totcell23 = next((body for sel, body in _rules23 if sel == '#print-area .tot > td'), '')
    check(bool(_tot23) and bool(_totcell23), '합계 행(.tot / .tot > td) 인쇄 스타일이 없습니다')
    _bg23 = re.search(r'background:\s*(#[0-9a-fA-F]{3,6})', _tot23)
    _fg23 = re.search(r'(?<!-)color:\s*(#[0-9a-fA-F]{3,6})', _tot23)
    check(bool(_bg23), '합계 행 인쇄 배경색이 없습니다')
    check(bool(_fg23), '합계 행 인쇄 글자색이 없습니다')
    if _bg23 and _fg23:
        check(lum_(_bg23.group(1)) >= 0.85, '합계 행 배경이 연한 색이 아닙니다: %s' % _bg23.group(1))
        check(lum_(_bg23.group(1)) - lum_(_fg23.group(1)) >= 0.7,
              '합계 행 배경과 글자색 대비가 부족합니다: %s / %s' % (_bg23.group(1), _fg23.group(1)))
        check(lum_(_fg23.group(1)) <= 0.15, '합계 행 글자색이 진한 색이 아닙니다: %s' % _fg23.group(1))
    check('border-top: 2px solid #334155' in _tot23 or 'border-top: 2px solid #334155' in _totcell23,
          '합계 행 위쪽 구분선(2px #334155)이 없습니다')
    check('color: #0f172a' in _totcell23 or 'color: #0f172a' in _tot23, '합계 행 글자색(#0f172a)이 없습니다')
    check('font-weight: 700' in _totcell23 or 'font-weight: bold' in _totcell23, '합계 행 굵은 글씨가 없습니다')
    check('print-color-adjust: exact' in _tot23 and 'print-color-adjust: exact' in _totcell23,
          '합계 행 배경이 인쇄되도록 하는 print-color-adjust: exact 가 없습니다')
    check('color-scheme: light' in _doc23, '인쇄 영역의 color-scheme: light(기기 다크모드 차단)가 없습니다')
    _th23 = next((body for sel, body in _rules23 if sel == '#print-area table.data th'), '')
    check('background: #f3f4f6' in _th23 and 'color: #111827' in _th23,
          '표 머리글(thead)이 연회색 배경 + 진한 글씨(v1.33 색)가 아닙니다')
    _bgth23 = re.search(r'background:\s*(#[0-9a-fA-F]{3,6})', _th23)
    _fgth23 = re.search(r'(?<!-)color:\s*(#[0-9a-fA-F]{3,6})', _th23)
    if _bgth23 and _fgth23:
        check(lum_(_bgth23.group(1)) - lum_(_fgth23.group(1)) >= 0.7,
              '표 머리글 배경·글자 대비가 부족합니다: %s / %s' % (_bgth23.group(1), _fgth23.group(1)))
    # 인쇄 규칙 어디에도 '어두운 배경 + 어두운 글자' 조합이 없어야 합니다
    for sel, body in _rules23:
        b = re.search(r'background(?:-color)?:\s*(#[0-9a-fA-F]{3,6})', body)
        f = re.search(r'(?<!-)color:\s*(#[0-9a-fA-F]{3,6})', body)
        if b and f:
            check(not (lum_(b.group(1)) < 0.5 and lum_(f.group(1)) < 0.35),
                  '인쇄 규칙이 어두운 배경에 어두운 글자를 씁니다: %s' % sel)
    # 합계 행이 들어가는 출력물 전부에 합계 클래스가 붙어 있는지
    for label, needle in [
        ('처방 내역(내부용·원장님용)', "'<tr class=\"tot\"><td colspan=\"5\" class=\"center\">합계 ('"),
        ('거래명세서', "'<tr class=\"tot\"><td colspan=\"5\" class=\"center\">합 계</td>"),
        ('거래원장 기간 합계', "'<tr class=\"tot\"><td colspan=\"3\" class=\"center\">기간 합계 / 기말잔액</td>"),
        ('회전일 현황표', "'<tr class=\"tot\"><td colspan=\"5\">합계</td>"),
    ]:
        check(needle in js, '%s 출력물의 합계 행에 합계 클래스(tot)가 없습니다' % label)
    for m in re.finditer(r'<tr class="tot"[^>]*>', js):
        check('style=' not in m.group(0), '합계 행에 인라인 스타일이 붙어 인쇄 색상 규칙을 덮습니다: %s' % m.group(0))
    # 서비스워커 캐시·배포 사본
    _sw = open(os.path.join(PROJECT, 'sw.js'), encoding='utf-8').read()
    check("'soomedipharm-crm-v49'" in _sw, '서비스워커 캐시가 v49 가 아닙니다')
    check('soomedipharm-crm-v40' not in _sw, '서비스워커 캐시 이름이 v40 으로 남아 있습니다')
    check('soomedipharm-crm-v39' not in _sw, '서비스워커 캐시 이름이 v39 로 남아 있습니다')
    check('soomedipharm-crm-v35' not in _sw, '서비스워커 캐시 이름이 v35 로 남아 있습니다')
    check('soomedipharm-crm-v34' not in _sw, '서비스워커 캐시 이름이 v34 로 남아 있습니다')
    check('soomedipharm-crm-v32' not in _sw, '서비스워커 캐시 이름이 v32 로 남아 있습니다')
    check('soomedipharm-crm-v30' not in _sw, '서비스워커 캐시 이름이 v30 으로 남아 있습니다')

    # 기본 시트 서버 주소 고정 (v1.36) — 새 기기·빈 캐시에서 '시트 서버 연결하기' 없이 바로 로그인
    #   v1.34 재배포(2026-11-29)로 주소가 바뀌었고, 예전 v1.19 주소는 getServerUrl 이 자동 교체합니다.
    _DEFAULT_MAIN = 'AKfycbyQ-Ie7hAGEBF5Ge53kwuGUkQ3qSPUzv9RDlZ0UaDBv2iaMVTgc5UQZDH7m3UDBWSepvw'
    _LEGACY_MAIN = 'AKfycbwUsVA1XUyCTVRxHOma-umbixyb3ctObwWwiQEwFR_qlOvgJ-NXTTSjjKs3P9mJFctoQQ'
    check("const DEFAULT_SERVER_URL = 'https://script.google.com/macros/s/%s/exec';" % _DEFAULT_MAIN in js,
          '기본 시트 서버 주소(DEFAULT_SERVER_URL)가 새 v1.34 주소로 고정되지 않았습니다')
    check("const DEFAULT_SERVER_URL = 'https://script.google.com/macros/s/%s/exec';" % _LEGACY_MAIN not in js,
          '예전 v1.19 주소가 기본 주소(DEFAULT_SERVER_URL)로 남아 있습니다')
    _gs = extract_fn(js, 'getServerUrl') or ''
    check('DEFAULT_SERVER_URL' in _gs and 'localStorage.getItem(SERVER_URL_KEY)' in _gs,
          'getServerUrl 이 localStorage → 기본 주소 순으로 동작하지 않습니다')
    check('LEGACY_SERVER_IDS' in _gs, 'getServerUrl 이 예전 배포 주소를 자동 교체하지 않습니다')
    try:
        import quickjs
        _c = quickjs.Context()
        _c.eval("var localStorage = { _v: null, getItem: function(){ return localStorage._v; }, "
                "setItem: function(k, v){ localStorage._v = v; } };")
        _c.eval("const SERVER_URL_KEY = 'crm_server_url';")
        _c.eval("const DEFAULT_SERVER_URL = 'https://script.google.com/macros/s/%s/exec';" % _DEFAULT_MAIN)
        _c.eval("const LEGACY_SERVER_IDS = ['%s'];" % _LEGACY_MAIN)
        _c.eval(extract_fn(js, 'serverDeployId_') or '')
        _c.eval(extract_fn(js, 'setServerUrl') or '')
        _c.eval(_gs)
        _NEW_URL = 'https://script.google.com/macros/s/%s/exec' % _DEFAULT_MAIN
        check(_c.eval('getServerUrl()') == _NEW_URL,
              'localStorage 가 비어 있으면 기본 주소로 연결하지 않습니다')
        _c.eval("localStorage._v = 'https://script.google.com/macros/s/ZZZ_test/exec';")
        check(_c.eval('getServerUrl()') == 'https://script.google.com/macros/s/ZZZ_test/exec',
              'localStorage 에 등록한 주소가 기본 주소보다 우선하지 않습니다')
        # 예전 v1.19 주소가 남아 있으면 새 주소로 자동 교체되고, localStorage 값까지 갱신되어야 합니다
        _c.eval("localStorage._v = 'https://script.google.com/macros/s/%s/exec';" % _LEGACY_MAIN)
        check(_c.eval('getServerUrl()') == _NEW_URL,
              'localStorage 의 예전 v1.19 주소가 새 기본 주소로 자동 교체되지 않습니다')
        check(_c.eval('localStorage._v') == _NEW_URL,
              '예전 주소 자동 교체 시 localStorage 값이 갱신되지 않았습니다(새로고침마다 다시 옛 주소를 읽음)')
        # 앞뒤 공백·/dev 주소처럼 배포 ID 가 같은 경우도 교체
        _c.eval("localStorage._v = '  https://script.google.com/macros/s/%s/dev  ';" % _LEGACY_MAIN)
        check(_c.eval('getServerUrl()') == _NEW_URL,
              '예전 배포 ID 의 /dev·공백 변형 주소가 자동 교체되지 않습니다')
        # 사용자가 직접 등록한 다른 주소는 그대로 유지
        _c.eval("localStorage._v = 'https://script.google.com/macros/s/ZZZ_test/exec';")
        check(_c.eval('localStorage._v') == 'https://script.google.com/macros/s/ZZZ_test/exec',
              '사용자가 직접 등록한 주소를 예전 주소로 잘못 판단해 바꿨습니다')
    except ImportError:
        print('(quickjs 없음 — getServerUrl 실행 검사 생략: pip install quickjs)')
    _dl = os.path.abspath(os.path.join(PROJECT, '..', '..', 'downloads', 'Index.html'))
    if os.path.exists(_dl):
        import hashlib
        def md5_(p):
            return hashlib.md5(open(p, 'rb').read()).hexdigest()
        check(md5_(_dl) == md5_(INDEX), 'downloads/Index.html 이 현재 프로젝트 index.html 과 다릅니다')

    # 2-c) v1.7 — 비거래처 사전조회(심평원 HIRA)
    check('renderHiraPage' in js and '비거래처 심평원(HIRA) 사전조회' in js, '비거래처 사전조회 화면이 없습니다')
    # 메뉴 순서 (v1.35): 공지사항·게시판 → 거래처 등록/관리 → 거래처 상세정보 → 월별 실적 → 약 검색 → 고시·삭감 자료실
    #   → 처방 셋팅 → 처방전 입력 → 주사제 주문 → 수금 등록 → 주문 → 원장 → (v1.44) 처방 증빙 사진함 → 설정
    _menu_only = js[js.index('const APP_MENUS = ['):]
    _menu_only = _menu_only[:_menu_only.index('\n   ];')]
    order_ids = re.findall(r"\n       id: '([a-z]+)',", _menu_only)
    expect_order = ['board', 'clients', 'clientinfo', 'perf', 'settle', 'drug', 'notice', 'guide',
                    'prescription', 'switchboard', 'injectset', 'price', 'order', 'collection', 'turnover',
                    'ledger', 'proofs', 'docs']
    check(order_ids[:len(expect_order)] == expect_order, '사이드바 메뉴 순서가 다릅니다: %s' % order_ids)
    check(not re.search(r"label: '\s*\d+\.", js), '메뉴 이름 앞에 숫자가 붙었습니다')
    check('loadHiraModule' in js and 'hiraBase' in js, '사전조회 초기 로딩이 없습니다')
    check("runServer('getHiraPrevisitBriefing'" in js, 'getHiraPrevisitBriefing 호출이 없습니다')
    check('hiraSearch' in js and 'hiraPickDept' in js and 'hiraPickHospital' in js, '병원·진료과 선택 흐름이 없습니다')
    check('hiraKeyGuideHtml_' in js and 'HIRA_API_KEY' in js, 'HIRA_API_KEY 안내가 없습니다')
    check("runServer('checkHiraApi'" in js and 'hiraCheckApi' in js, '심평원 연동 점검이 없습니다')
    check('hiraRegisterClient' in js and 'openClientModal' in js, '거래처 등록 연결이 없습니다')
    check('hiraClientMatch_' in js, '이미 등록된 거래처 판별이 없습니다')
    check('hiraOpenGuide' in js and 'hiraCopyBriefing' in js, '처방 셋팅·복사 연결이 없습니다')
    check('방문 전 영업 브리핑' in js, '브리핑 카드 제목이 없습니다')
    check('TOP 30' in js and 'hiraToggleMore' in js, 'TOP 30 펼치기가 없습니다')
    check('고요율 추천 품목' in js and '비급여·주사 타깃' in js, '추천·주사 타깃 섹션이 없습니다')
    check('예상 추천' in js or '공개하지 않습니다' in js, '예상 추천 고지가 없습니다')
    check('심평원 신고' in js and '평가등급' in js, '진료과목·평가등급 표시가 없습니다')

    # 2-b) 요율등급 3단계 (v1.6) — MASTER 전용 화면 요소
    check('RATE_TIER_CHOICES' in js, '요율등급 선택지가 없습니다')
    check('1단계 (-1%p)' in js and '2단계 (-2%p)' in js and '3단계 (-3%p)' in js,
          '요율등급 1·2·3단계 표기가 없습니다')
    check('function userSetTier' in js, 'userSetTier 함수가 없습니다')
    check("runServer('updateUserTier'" in js, 'updateUserTier 호출이 없습니다')
    check('tierOptionsHtml_' in js, '등급 선택지 생성 함수가 없습니다')
    users_fn = re.search(r'function usersSectionHtml_\(\)\s*\{(.*?)\n   \}', js, re.S)
    check(bool(users_fn), 'usersSectionHtml_ 를 찾지 못했습니다')
    if users_fn:
        body = users_fn.group(1)
        check('tierCell' in body and 'userSetTier' in body, '사용자 목록에 등급 선택기가 없습니다')
        check('요율등급' in body, '사용자 목록에 요율등급 열이 없습니다')
        check('차감 없음' in body, 'MASTER 행의 차감 없음 표기가 없습니다')

    # 2-f) v1.24 — 뒤로 가기·로그인 세션 유지 (최지웅 님 "팅김현상")
    sess_blk = extract_fn(js, 'saveStoredSession') or ''
    clear_blk = extract_fn(js, 'clearLocalSession') or ''
    init_blk = extract_fn(js, 'initApp') or ''
    check("const SESSION_KEY = 'crm_session_v1'" in js, 'v1.24 로그인 세션 저장 키가 없습니다')
    check('localStorage.setItem(SESSION_KEY' in sess_blk, '로그인 세션이 localStorage 에 저장되지 않습니다')
    check('비밀번호' not in sess_blk and 'password' not in sess_blk.lower(),
          '세션 저장에 비밀번호 관련 값이 들어갑니다')
    check('removeStoredSession()' in clear_blk, '로그아웃·세션 만료 시 저장된 세션을 지우지 않습니다')
    check('readStoredSession()' in init_blk, '앱 시작 시 저장된 세션을 복원하지 않습니다')
    check('showOfflineNotice_' in init_blk, '연결 실패와 세션 만료를 구분하지 않습니다(세션 삭제 위험)')
    check("window.addEventListener('popstate', onAppPopState_)" in js, '뒤로 가기(popstate) 처리가 없습니다')
    check('history.pushState' in (extract_fn(js, 'syncHistoryToMenu_') or ''), '메뉴 이동 시 히스토리를 쌓지 않습니다')
    check('history.pushState' in (extract_fn(js, 'pushModalHistory_') or ''), '모달 열기 시 히스토리를 쌓지 않습니다')
    check('history.back()' in (extract_fn(js, 'dropModalHistory_') or ''), '모달을 닫을 때 히스토리를 걷어내지 않습니다')
    check('한 번 더 뒤로 가면 앱에서 나갑니다' in (extract_fn(js, 'handleRootBack_') or ''),
          '첫 화면에서 뒤로 가기 안내가 없습니다')

    try:
        import quickjs

        def q24(v):
            return v.decode() if isinstance(v, bytes) else v

        names24 = ['historyState_', 'currentHistoryState_', 'replaceHistoryBase_', 'resetAppHistory_',
                   'syncHistoryToMenu_', 'pushModalHistory_', 'dropModalHistory_',
                   'handleRootBack_', 'onAppPopState_', 'topOpenModal_', 'openModal', 'closeModal',
                   'switchMenu', 'switchMenuCore_', 'canUseMenu', 'readStoredSession',
                   'saveStoredSession', 'removeStoredSession', 'applySessionHint_', 'clearLocalSession']
        blocks24 = [extract_fn(js, n) for n in names24]
        missing24 = [n for n, b in zip(names24, blocks24) if b is None]
        check(not missing24, '뒤로 가기·세션 함수를 추출하지 못했습니다: %s' % missing24)
        if not missing24:
            c = quickjs.Context()
            c.eval("""
            var __els = {};
            function mkEl(id) { return { id: id, _h: '', value: '', textContent: '', style: {},
              _cls: {},
              classList: { add: function (c) { this._s = this._s || {}; this._s[c] = 1; },
                remove: function (c) { this._s = this._s || {}; delete this._s[c]; },
                contains: function (c) { this._s = this._s || {}; return !!this._s[c]; } },
              focus: function () {}, querySelector: function () { return null; },
              set innerHTML(v) { this._h = v; }, get innerHTML() { return this._h; } }; }
            var document = { title: '', getElementById: function (id) {
              if (!__els[id]) __els[id] = mkEl(id); return __els[id]; } };
            var window = { scrollTo: function () {} };
            var __toasts = [];
            function showToast(m) { __toasts.push(String(m)); }
            function esc(s) { return String(s == null ? '' : s); }
            function buildNavMenus() {}
            function renderActiveMenu() {}
            var __ui = 0;
            function updateUserUi() { __ui++; }
            var APP_MENUS = [ { id: 'board', label: '공지사항' }, { id: 'clients', label: '거래처' },
                              { id: 'drug', label: '약 검색' }, { id: 'docs', label: '설정', masterOnly: true } ];
            /* v1.47 — 메뉴 묶음 도우미 (화면 전환만 확인하므로 최소 구현) */
            function menuById_(id) { return APP_MENUS.filter(function (m) { return m.id === id; })[0] || null; }
            function resolveMenuId_(id) { return String(id); }
            function rememberGroupLeaf_() {}
            var STATE_GROUP_LEAF = {};
            var STATE = { authToken: '', user: null, isMaster: false, guestMode: false,
              activeMenu: 'board', openModals: [], exitArmedAt: 0, clients: [], products: [],
              turnoverData: null, ledgerData: null, detailData: null, pastOrders: null,
              orderClientCode: '', collectionClientCode: '', collectionBalances: {}, mailLogs: [] };
            const SESSION_KEY = 'crm_session_v1';
            const HISTORY_MARK = 'crm';
            let _suppressHistoryPush = false;
            let _suppressPopOnce = 0;
            var __popCb = null;
            var __hist = [];
            var history = {
              get state() { return __hist.length ? __hist[__hist.length - 1] : null; },
              pushState: function (st) { __hist.push(st); },
              replaceState: function (st) { if (__hist.length) __hist[__hist.length - 1] = st; else __hist.push(st); },
              back: function () { __hist.pop(); if (__popCb) __popCb({ state: __hist.length ? __hist[__hist.length - 1] : null }); }
            };
            var __ls = {};
            var localStorage = { getItem: function (k) { return __ls[k] === undefined ? null : __ls[k]; },
              setItem: function (k, v) { __ls[k] = String(v); }, removeItem: function (k) { delete __ls[k]; } };
            var sessionStorage = { getItem: function () { return ''; }, setItem: function () {}, removeItem: function () {} };
            """)
            for b in blocks24:
                c.eval(b)
            c.eval('__popCb = onAppPopState_;')

            # (A) 세션 저장 → 복원 → 로그아웃 버튼에서만 삭제
            c.eval("STATE.authToken = 'tok123'; STATE.user = { 아이디: 'wldnd', 담당자명: '최지웅', 권한: 'STAFF' };")
            c.eval('saveStoredSession();')
            check(q24(c.eval("JSON.parse(localStorage.getItem(SESSION_KEY)).token")) == 'tok123',
                  '로그인 토큰이 localStorage 에 저장되지 않았습니다')
            c.eval("STATE.authToken = ''; STATE.user = null;")
            saved24 = q24(c.eval('JSON.stringify(readStoredSession())'))
            check('tok123' in saved24, '앱을 다시 열었을 때 저장된 세션을 읽지 못합니다')
            c.eval("applySessionHint_(JSON.parse(localStorage.getItem(SESSION_KEY)));")
            check(q24(c.eval('STATE.user.담당자명')) == '최지웅', '복원한 세션으로 사용자 표시를 되살리지 못합니다')
            check(c.eval("document.getElementById('login-overlay').classList.contains('hidden') ? 1 : 0") == 1,
                  '세션이 남아 있는데 로그인 화면이 그대로 보입니다')
            c.eval('clearLocalSession();')
            check(c.eval('readStoredSession() === null ? 1 : 0') == 1, '로그아웃해도 저장된 세션이 남아 있습니다')

            # (B) 메뉴 이동 → 히스토리 한 칸 · 뒤로 가기 → 직전 메뉴
            c.eval("STATE.authToken = 'tok123'; STATE.user = { 아이디: 'wldnd', 담당자명: '최지웅', 권한: 'STAFF' }; STATE.activeMenu = 'board';")
            c.eval('resetAppHistory_();')
            check(int(c.eval('__hist.length')) == 2, '로그인 직후 히스토리 기준점이 없습니다(뒤로 가기 시 앱이 닫힘): %s' % c.eval('__hist.length'))
            c.eval("switchMenu('drug');")
            check(q24(c.eval('STATE.activeMenu')) == 'drug', '메뉴 전환이 실패했습니다')
            check(int(c.eval('__hist.length')) == 3, '메뉴 이동이 히스토리에 쌓이지 않습니다')
            c.eval("switchMenu('drug');")
            check(int(c.eval('__hist.length')) == 3, '같은 메뉴를 다시 눌러도 히스토리가 쌓입니다')
            c.eval('history.back();')          # → 직전 메뉴(기준점)
            check(q24(c.eval('STATE.activeMenu')) == 'board', '뒤로 가기로 직전 화면으로 돌아가지 않습니다: %s' % c.eval('STATE.activeMenu'))
            check(int(c.eval('__hist.length')) == 2, '뒤로 간 뒤 히스토리 깊이가 맞지 않습니다')
            c.eval('history.back();')          # → 앱 바닥(base): 바로 닫지 않고 안내
            check('한 번 더' in q24(c.eval('__toasts.join("|")')),
                  '첫 화면에서 뒤로 가기 안내가 뜨지 않습니다')

            # (C) 모달 열기 → 뒤로 가기는 모달만 닫기 / 닫기 버튼은 히스토리도 정리
            c.eval('__toasts.length = 0;')
            c.eval("switchMenu('clients');")
            depth_menu = int(c.eval('__hist.length'))
            c.eval("openModal('client-modal');")
            check(int(c.eval('__hist.length')) == depth_menu + 1, '모달을 열어도 히스토리에 쌓이지 않습니다')
            check(c.eval("document.getElementById('client-modal').classList.contains('open') ? 1 : 0") == 1,
                  '모달이 열리지 않았습니다')
            c.eval('history.back();')          # 뒤로 가기 → 모달만 닫힘
            check(c.eval("document.getElementById('client-modal').classList.contains('open') ? 1 : 0") == 0,
                  '뒤로 가기로 모달이 닫히지 않습니다')
            check(q24(c.eval('STATE.activeMenu')) == 'clients', '모달을 닫을 때 메뉴까지 바뀌었습니다')
            check(int(c.eval('__hist.length')) == depth_menu, '모달 히스토리가 정리되지 않았습니다')
            c.eval("openModal('drug-modal');")
            check(int(c.eval('__hist.length')) == depth_menu + 1, '두 번째 모달 히스토리가 없습니다')
            c.eval("closeModal('drug-modal');")     # ✕ 버튼
            check(c.eval("document.getElementById('drug-modal').classList.contains('open') ? 1 : 0") == 0,
                  '닫기 버튼으로 모달이 닫히지 않습니다')
            check(int(c.eval('__hist.length')) == depth_menu, '닫기 버튼을 눌러도 모달 히스토리가 남습니다')
            check(q24(c.eval('STATE.activeMenu')) == 'clients', '닫기 버튼에서 화면이 바뀌었습니다')
    except ImportError:
        print('(quickjs 없음 — 뒤로 가기·세션 검사 생략: pip install quickjs)')

    # 3) 정의된 함수 목록
    defined = set(re.findall(r'function\s+([A-Za-z_$][\w$]*)\s*\(', js))
    defined |= set(re.findall(r'const\s+([A-Za-z_$][\w$]*)\s*=\s*function', js))
    builtin = {'event', 'confirm', 'alert', 'if', 'for', 'while', 'return', 'document', 'window'}

    called = set()
    for attr in re.findall(r'on(?:click|input|change|keydown|focus|submit)="([^"]+)"', html):
        for name in re.findall(r'(?<![.\w$])([A-Za-z_$][\w$]*)\s*\(', attr):
            called.add(name)
    unknown = sorted(n for n in called if n not in defined and n not in builtin)
    check(not unknown, '정의되지 않은 함수 호출: %s' % ', '.join(unknown))

    # 4) 서버 함수 목록 대조
    if os.path.exists(CODEGS):
        code = open(CODEGS, encoding='utf-8').read()
        reg = re.search(r'function apiFunctions_\(\)\s*\{(.*?)\n\}', code, re.S)
        api = set(re.findall(r'(\w+)\s*:\s*\w+', reg.group(1))) if reg else set()
        used = set(re.findall(r"runServer\('([A-Za-z_$][\w$]*)'", js))
        missing = sorted(u for u in used if u not in api)
        check(not missing, 'Code.gs 에 없는 서버 함수 호출: %s' % ', '.join(missing))
        mver = re.search(r"const APP_VERSION = '(v1\.\d+)'", code)
        check(bool(mver) and int(mver.group(1).split('.')[1]) >= 15,
              'Code.gs 버전이 v1.15 이상이 아닙니다: %s' % (mver.group(1) if mver else '없음'))
        check(re.search(r'getHiraPrevisitBriefing\s*:\s*getHiraPrevisitBriefing', code) is not None,
              'Code.gs apiFunctions_ 에 getHiraPrevisitBriefing 이 없습니다')
        check(re.search(r'checkHiraApi\s*:\s*checkHiraApi', code) is not None,
              'Code.gs apiFunctions_ 에 checkHiraApi 가 없습니다')
        for name in ['nextClientCode_', 'hiraCall_', 'hiraHospitalExtras_', 'buildHiraBriefing_',
                     'hiraMapDeptsToGuide_', 'hiraNonPayTagsOf_', 'hiraAuthMessage_', 'HIRA_SERVICES_']:
            check(name in code, 'Code.gs 에 %s 가 없습니다' % name)
        check('/hospInfoServicev2/getHospBasisList' in code, '병원정보서비스 엔드포인트가 없습니다')
        check('/MadmDtlInfoService2.8/getDgsbjtInfo2.8' in code, '진료과목정보 엔드포인트가 없습니다')
        check('/nonPaymentDamtInfoService/getNonPaymentItemHospDtlList' in code, '비급여 엔드포인트가 없습니다')
        check('/hospAsmInfoService1/getHospAsmInfo1' in code, '병원평가 엔드포인트가 없습니다')
        check("'S' + (next <= 999" in code, '거래처코드 Sxxx 채번 규칙이 없습니다')
        check(re.search(r'updateUserTier\s*:\s*updateUserTier', code) is not None,
              'Code.gs apiFunctions_ 에 updateUserTier 가 없습니다')
        for name in ['rateCutPercent_', 'applyRateCut_', 'normalizeTier_', 'productsForUser_', 'setUserTierCell_']:
            check(name in code, 'Code.gs 에 %s 가 없습니다' % name)
        for name in ['getInjectGuide', 'getInjectProtocols', 'getCoverageNotes', 'getDeptGuide', 'recommendRegimen', 'looksParenteral_', 'dosageFormOf_',
                     'recommendMinMakers_', 'evalMakerSet_', 'cmpMakerEval_', 'betterPick_',
                     'nameStem_', 'similarNameHits_', 'drugAutoLink', 'injectProtocolMatches_', 'kpicHealth']:
            check(name in code, 'Code.gs 에 %s 가 없습니다' % name)
    else:
        print('(Code.gs 없음 — 서버 함수 대조 생략)')

    # 4-b) 가이드 → 처방전 연결 (v1.7 버그 수정)
    check('STATE.rxGuideCodes' in js and 'rxGuideCodes: []' in js, '가이드 품목 유지 목록(rxGuideCodes)이 없습니다')
    rec_fn = re.search(r'function renderGuideRecommend\(\)\s*\{(.*?)\n   \}', js, re.S)
    check(bool(rec_fn) and 'forEach(guideCacheProduct_)' in rec_fn.group(1), '추천 렌더에서 품목 캐시가 없습니다')
    send_fn = re.search(r'function guideSendToRx\(\)\s*\{(.*?)\n   \}', js, re.S)
    check(bool(send_fn) and 'guideCacheProduct_' in send_fn.group(1), '보내기 시점 캐시가 없습니다')
    check(bool(send_fn) and 'rxGuideCodes' in send_fn.group(1), '보내기 시점 유지목록 기록이 없습니다')
    add_fn = re.search(r'function guideAddItem\(code\)\s*\{(.*?)\n   \}', js, re.S)
    check(bool(add_fn) and 'guideFindProduct_' in add_fn.group(1), '+담기 시점 품목 조회가 없습니다')
    # v1.7 보수 — + 담기 토글 / 담은 것만 보내기 / 보내기 버튼 문구
    check(bool(add_fn) and 'state.guidepending' in add_fn.group(1).lower() and 'filter' in add_fn.group(1),
          '+담기가 토글(다시 누르면 빼기)이 아닙니다')
    check('guideSendBtnLabel_' in js and '담은 ' in js and '개 처방전으로 보내기' in js,
          '보내기 버튼 문구가 담은 개수로 바뀌지 않습니다')
    check('전체 ' in js and 'guideSendBtnLabel_' in js, '담은 것이 없을 때 전체 개수 표시가 없습니다')
    check('✓ 담김' in js and 'data-guide-code' in js, '이미 담은 품목의 ✓ 담김 표시가 없습니다')
    check('guideSyncPendingUI_' in js and "getElementById('guide-send-rx')" in js,
          '담기 클릭 시 버튼/행 즉시 갱신이 없습니다')
    check(bool(send_fn) and 'picked.length' in send_fn.group(1) and 'const picked' in send_fn.group(1),
          '보내기가 담은 품목(picked)을 우선하지 않습니다')
    lrx = re.search(r'async function loadRxData\(opts\)\s*\{(.*?)\n   \}', js, re.S)
    check(bool(lrx) and 'applyGuidePending()' in lrx.group(1), '처방전 목록 로드 후 가이드 품목 재적용이 없습니다')
    ap = re.search(r'function applyGuidePending\(\)\s*\{(.*?)\n   \}', js, re.S)
    check(bool(ap) and 'rxGuideCodes' in ap.group(1), 'applyGuidePending 이 유지목록을 쓰지 않습니다')
    check(bool(ap) and 'if (!STATE.rxClient) return 0' in ap.group(1), '병원 미선택 시 보류 처리가 없습니다')

    # 4-c) 처방전 ↔ 처방 셋팅 병원 연결 (v1.7 UX)
    check('rxOpenGuideFromRx' in js and '🎯 처방 셋팅에서 가져오기' in js, '처방전 화면에서 처방 셋팅으로 가는 버튼이 없습니다')
    check('rxApplyGuideRecNow' in js and '품목 바로 담기' in js, '추천을 현재 병원에 바로 담는 버튼이 없습니다')
    check('guideHospitalBarHtml_' in js and 'guideSetHospital' in js, '처방 셋팅의 담을 병원 선택기가 없습니다')
    check('guideRxTargetBadge_' in js and '담을 병원' in js, '처방 셋팅의 담을 병원 배지가 없습니다')
    check('rxOpenFromGuide' in js, '처방 셋팅 → 처방전 이동 버튼이 없습니다')

    # 4-d) 사이드바 '거래처 상세정보' 메뉴 (v1.7)
    check("id: 'clientinfo'" in js and 'renderClientInfoPage' in js, '거래처 상세정보 메뉴가 없습니다')
    check("label: '거래처 상세'" in js, '메뉴 이름이 거래처 상세가 아닙니다')
    check('setClientInfoTab' in js and 'clientInfoTab' in js, '내 거래처/심평원 탭 전환이 없습니다')
    check('renderClientInfoList' in js and 'clientInfoHira' in js, '내 거래처 목록·심평원 바로가기가 없습니다')
    check('loadHiraBase_' in js, '심평원 진료과 목록 로딩이 없습니다')
    check('원장님 성함·생일·취향' in js, '원장님 정보 안내가 없습니다')

    # 4-e) 보험코드 앞자리 0 보존 · 중복 방지 (v1.7 보수)
    check('function rxCodeNorm_' in js and 'function rxCodeKey_' in js, '보험코드 정규화 헬퍼가 없습니다')
    check('function rxDedupeRows_' in js and 'rxDedupeRows_(rows)' in js, '처방 목록 중복 정리가 없습니다')
    check('function rxCacheNormalize_' in js, '사이트 캐시 보험코드 정규화가 없습니다')
    check("'지난 ' + fmtNum(r.지난수량)" in js, '수량 입력칸 안내문(지난 N개)이 없습니다')
    check("placeholder=\"' + (r.지난수량 ? String(r.지난수량) : '0') + '\"" not in js,
          '수량 입력칸이 지난 수량을 실제 값처럼 보이게 표시합니다')

    # 4-f) 월별 실적 — 직납(거래내역) + 예상 처방(처방내역) 합산 (v1.8)
    check('예상 총매출' in js and '예상 처방금액' in js and '예상 수수료' in js,
          '월별 실적에 예상 표기(예상 총매출·예상 처방금액·예상 수수료)가 없습니다')
    check('익익월' in js, '처방 실적 예상 안내(익익월 정산) 문구가 없습니다')
    check('직납 매출 (확정)' in js or '직납 매출(확정)' in js, '직납 매출 확정 표기가 없습니다')
    check('function perfCell_' in js and 'function perfSumRows' in js, '실적 셀 정리 함수가 없습니다')
    check('setPerfMatrixMetric' in js and 'perfMatrixValue_' in js, '담당자×월 기준 전환이 없습니다')
    check('perfRxNote_' in js, '처방 예상 안내 함수가 없습니다')
    perf_fn = re.search(r'function renderPerfPage\(container\)\s*\{(.*?)\n   \}', js, re.S)
    check(bool(perf_fn), 'renderPerfPage 를 찾지 못했습니다')
    if perf_fn:
        body = perf_fn.group(1)
        check(body.count('table-wrap') >= 4, '월별 실적 표가 table-wrap 으로 감싸지지 않았습니다')
        check('예상 총매출' in body and '예상 처방금액' in body and '예상 수수료' in body,
              '월별 실적 표에 예상 항목 열이 없습니다')
        check('직납 매출' in body and '수금' in body, '직납·수금 열이 없습니다')
        check('perf-note' in body, '예상 안내 문구(perf-note)가 화면에 없습니다')

    # 5) 순수 함수 실행 (QuickJS)
    try:
        import quickjs
        ctx = quickjs.Context()
        load_ing_ctx(ctx, js)
        fn = re.search(r'(function birthDday_\(.*?\n   \})', js, re.S)
        if fn:
            ctx.eval('var STATE = { today: "2026-11-27" };')
            ctx.eval(fn.group(1))
            got = {
                'today': ctx.eval('birthDday_("11-27")'),
                'tomorrow': ctx.eval('birthDday_("11-28")'),
                'nextYear': ctx.eval('birthDday_("11-26")'),
                'full': ctx.eval('birthDday_("1991-11-28")'),
                'bad': ctx.eval('String(birthDday_("생일없음"))'),
            }
            check(got['today'] == 0, 'birthDday_ 오늘 계산 오류: %s' % got['today'])
            check(got['tomorrow'] == 1, 'birthDday_ 내일 계산 오류: %s' % got['tomorrow'])
            check(got['nextYear'] == 364, 'birthDday_ 지난 생일 계산 오류: %s' % got['nextYear'])
            check(got['full'] == 1, 'birthDday_ 연도 포함 계산 오류: %s' % got['full'])
            check(got['bad'] == 'null', 'birthDday_ 잘못된 값 처리 오류: %s' % got['bad'])
        else:
            check(False, 'birthDday_ 함수를 추출하지 못했습니다')
    except ImportError:
        print('(quickjs 없음 — 순수 함수 실행 검사 생략: pip install quickjs)')

    # 6) 가이드 → 처방전 연결 실행 검사 (이엘파마 경구 품목이 STATE.products 에 없어도 유지되는지)
    try:
        import quickjs
        names = ['guideCacheProduct_', 'guideFindProduct_', 'guideAddItem', 'guideSendToRx', 'applyGuidePending',
                 'guidePendingSet_', 'guidePendingCount_', 'guideSendBtnLabel_', 'guideSyncPendingUI_',
                 'guideRxTargetBadge_', 'guideHospitalBarHtml_', 'guideSetHospital', 'rxOpenFromGuide',
                 'rxApplyGuideRecNow', 'rxOpenGuideFromRx',
                 'rxCodeNorm_', 'rxCodeKey_', 'rxDedupeRows_',
                 'makerFromName_', 'makerOf_']
        blocks = [extract_fn(js, n) for n in names]
        if any(b is None for b in blocks):
            check(False, '가이드→처방전 함수를 추출하지 못했습니다: %s' % [n for n, b in zip(names, blocks) if b is None])
        else:
            ctx = quickjs.Context()
            load_ing_ctx(ctx, js)
            check(load_maker_ctx(ctx, js), '앱 내장 제약사 목록을 실행 문맥에 넣지 못했습니다')
            ctx.eval('''
            var STATE = {
              guideRec: { picks: [
                { 보험코드: 'E100', 품목명: '베아셋정', 규격: '', 제약사: '대웅바이오', 약가: 1063, 수수료율: 54, 성분: '아세트아미노펜' },
                { 보험코드: 'E200', 품목명: '아토타틴정10mg', 규격: '', 제약사: '(주)일화', 약가: 1971, 수수료율: 34, 성분: '아토르바스타틴' }
              ] },
              guideData: null, guideProductCache: {}, guidePending: [], rxGuideCodes: [],
              rxRows: [], rxClient: '', rxFrequent: [], products: [],
              rxDirty: false, rxMonth: '2026-11', clients: [],
              guideDept: ''
            };
            STATE.clients = [
              { 거래처코드: 'S001', 거래처명: '수아의원', 사용여부: 'Y' },
              { 거래처코드: 'S002', 거래처명: '장편한내과의원', 사용여부: 'Y' }
            ];
            var __toasts = [], __menus = [], __renders = 0, __sums = 0, __menus2 = 0;
            function findClient(code) {
              code = String(code || '');
              for (var i = 0; i < STATE.clients.length; i++) if (STATE.clients[i].거래처코드 === code) return STATE.clients[i];
              return null;
            }
            function renderActiveMenu() { __menus2++; }
            function showToast(m) { __toasts.push(String(m)); }
            function switchMenu(id) { __menus.push(String(id)); }
            function renderRxRows() { __renders++; }
            function updateRxSummary() { __sums++; }
            function esc(s) { return String(s == null ? '' : s); }
            ''')
            for b in blocks:
                ctx.eval(b)

            # (A) 추천에서 '처방전 입력으로 보내기' → 병원 선택 후 서버 목록이 0건이어도 유지
            ctx.eval("guideSendToRx();")
            check(ctx.eval("__menus.join(',')").decode() if isinstance(ctx.eval("__menus.join(',')"), bytes) else ctx.eval("__menus.join(',')") == 'prescription', '보내기가 처방전 화면으로 이동하지 않음')
            ctx.eval("STATE.rxClient = 'S001'; STATE.rxRows = [];")   # 서버가 저장·빠른 품목 0건을 돌려준 상황
            ctx.eval("applyGuidePending();")
            got = ctx.eval("[STATE.rxRows.length, (STATE.rxRows[0]||{}).보험코드, (STATE.rxRows[0]||{}).품목명, (STATE.rxRows[0]||{}).수량, String((STATE.rxRows[0]||{}).saved)].join('|')")
            got = got.decode() if isinstance(got, bytes) else got
            check(got == '2|E100|베아셋정||false', '병원 선택 후 가이드 품목이 유지되지 않음: %s' % got)
            check(ctx.eval("Object.keys(STATE.guideProductCache).length") == 2, '추천 품목이 보험코드로 캐시되지 않음')

            # (B) 캐시가 비어 있어도 +담기/보내기 시점에 되찾아 담는지
            ctx.eval("STATE.guideProductCache = {}; STATE.rxRows = []; STATE.guidePending = []; STATE.rxGuideCodes = []; guideAddItem('E200');")
            ctx.eval("applyGuidePending();")
            got2 = ctx.eval("[STATE.rxRows.length, (STATE.rxRows[0]||{}).보험코드].join('|')")
            got2 = got2.decode() if isinstance(got2, bytes) else got2
            check(got2 == '1|E200', '+담기 품목이 처방전 목록에 안 들어감: %s' % got2)

            # (C) 병원 미선택이면 보류 — 목록을 비우지 않음
            ctx.eval("STATE.rxClient = ''; STATE.rxRows = []; STATE.guidePending = ['E100'];")
            ctx.eval("applyGuidePending();")
            hold = ctx.eval("[STATE.rxRows.length, STATE.guidePending.join(',')].join('|')")
            hold = hold.decode() if isinstance(hold, bytes) else hold
            check(hold == '0|E100', '병원 미선택 시 품목이 사라짐: %s' % hold)

            # (D) 처방전에서 병원을 고른 채 처방 셋팅으로 → 담을 병원 배지/선택기, 추천 한 번에 담기
            ctx.eval("STATE.rxClient = 'S001'; STATE.guidePending = []; STATE.rxGuideCodes = []; STATE.rxRows = [];")
            badge = ctx.eval('guideRxTargetBadge_()')
            badge = badge.decode() if isinstance(badge, bytes) else badge
            check('수아의원' in badge, '처방 셋팅 배지에 병원명이 없습니다: %s' % badge)
            bar = ctx.eval('guideHospitalBarHtml_()')
            bar = bar.decode() if isinstance(bar, bytes) else bar
            check('수아의원' in bar and 'selected' in bar, '병원 선택기에서 현재 병원이 선택돼 있지 않습니다')
            ctx.eval("rxApplyGuideRecNow();")
            got3 = ctx.eval("[STATE.rxRows.length, (STATE.rxRows[0]||{}).보험코드].join('|')")
            got3 = got3.decode() if isinstance(got3, bytes) else got3
            check(got3 == '2|E100', '추천 바로 담기가 현재 병원에 안 들어감: %s' % got3)
            ctx.eval("STATE.rxClient = ''; rxOpenGuideFromRx();")
            no_client_toast = ctx.eval('__toasts[__toasts.length - 1]')
            no_client_toast = no_client_toast.decode() if isinstance(no_client_toast, bytes) else no_client_toast
            check('병원을 선택' in no_client_toast, '병원 없이 셋팅 이동 시 안내가 없습니다: %s' % no_client_toast)
            ctx.eval("guideSetHospital('S002');")
            check(ctx.eval('STATE.rxClient').decode() if isinstance(ctx.eval('STATE.rxClient'), bytes) else ctx.eval('STATE.rxClient') == 'S002',
                  '처방 셋팅에서 병원 선택이 처방전 선택으로 이어지지 않습니다')

            # (E) 제보된 버그 — 추천 28개 중 3개만 ＋ 담기 후 보내면, 28개가 아니라 담은 3개만
            def q(v):
                return v.decode() if isinstance(v, bytes) else v

            ctx.eval("""
              (function () {
                var picks = [];
                for (var i = 1; i <= 28; i++) {
                  picks.push({ 보험코드: 'T' + (100 + i), 품목명: '테스트정' + i, 규격: '', 제약사: '테스트제약' + (i % 7),
                               약가: 1000 + i, 수수료율: 50, 성분: '성분' + i });
                }
                STATE.guideRec = { picks: picks, mode: 'maxrate', maxMakers: 3,
                                   summary: { 추천품목수: 28, 제약사수: 7, 평균수수료율: 50, 성분수: 28 } };
                STATE.guideProductCache = {};
                STATE.rxClient = 'S001';
                STATE.guidePending = []; STATE.rxGuideCodes = []; STATE.rxRows = [];
              })();
            """)
            empty_label = q(ctx.eval("guideSendBtnLabel_(STATE.guideRec)"))
            check('전체 28개 처방전으로 보내기' in empty_label, '담은 것이 없을 때 보내기 버튼 문구가 다릅니다: %s' % empty_label)

            ctx.eval("guideAddItem('T101'); guideAddItem('T102'); guideAddItem('T103');")
            check(q(ctx.eval("STATE.guidePending.join(',')")) == 'T101,T102,T103',
                  '3개 ＋ 담기 결과가 다릅니다: %s' % q(ctx.eval("STATE.guidePending.join(',')")))
            three_label = q(ctx.eval("guideSendBtnLabel_(STATE.guideRec)"))
            check('담은 3개 처방전으로 보내기' in three_label, '담은 3개일 때 버튼 문구가 다릅니다: %s' % three_label)

            # 같은 ＋를 다시 누르면 빠지고, 한 번 더 누르면 다시 담긴다(토글)
            ctx.eval("guideAddItem('T102');")
            check(q(ctx.eval("STATE.guidePending.join(',')")) == 'T101,T103',
                  '＋를 다시 눌러도 빠지지 않습니다(토글 아님): %s' % q(ctx.eval("STATE.guidePending.join(',')")))
            check(q(ctx.eval("STATE.rxGuideCodes.join(',')")) == 'T101,T103',
                  '뺀 품목이 유지목록(rxGuideCodes)에 남았습니다: %s' % q(ctx.eval("STATE.rxGuideCodes.join(',')")))
            ctx.eval("guideAddItem('T102');")
            check(int(ctx.eval("guidePendingCount_()")) == 3, '다시 담은 뒤 담은 개수가 3이 아닙니다')

            # 보내기 — 28개가 아니라 담은 3개만 유지되고 처방전 목록에도 3개만
            ctx.eval("guideSendToRx();")
            sent = q(ctx.eval("[STATE.guidePending.length, STATE.guidePending.slice().sort().join(','), STATE.rxGuideCodes.length, STATE.rxRows.length].join('|')"))
            check(sent == '3|T101,T102,T103|3|0', '담은 3개만 보내지지 않았습니다: %s' % sent)
            check(q(ctx.eval("__menus[__menus.length - 1]")) == 'prescription', '보내기가 처방전 화면으로 이동하지 않음')
            ctx.eval("applyGuidePending();")
            rows3 = q(ctx.eval("STATE.rxRows.map(function (r) { return r.보험코드; }).sort().join(',')"))
            check(rows3 == 'T101,T102,T103', '처방전 목록에 담은 3개만 들어가지 않았습니다: %s' % rows3)

            # ＋로 담은 것이 하나도 없으면 예전처럼 추천 전체(28개)를 보냅니다
            ctx.eval("STATE.guidePending = []; STATE.rxGuideCodes = []; STATE.rxRows = []; guideSendToRx();")
            allsent = q(ctx.eval("[STATE.guidePending.length, STATE.rxGuideCodes.length].join('|')"))
            check(allsent == '28|28', '담은 것이 없을 때 전체 보내기가 깨졌습니다: %s' % allsent)
    except ImportError:
        pass

    # 7) 보험코드 정규화·중복 정리 실행 검사 (v1.7 보수)
    try:
        import quickjs
        ctx = quickjs.Context()
        load_ing_ctx(ctx, js)
        ctx.eval('var STATE = { rxMonth: "2026-11" };')
        ctx.eval('var __CACHE = { products: {}, byClient: {} };')
        ctx.eval('function rxCacheRead() { return JSON.parse(JSON.stringify(__CACHE)); }')
        for name in ['rxCodeNorm_', 'rxCodeKey_', 'rxDedupeRows_', 'rxBuildRows_']:
            block = extract_fn(js, name)
            check(block is not None, '%s 를 추출하지 못했습니다' % name)
            if block:
                ctx.eval(block)
        got = ctx.eval('''
          [ rxCodeNorm_("73001620"), rxCodeNorm_("073001620"), rxCodeNorm_(73001620),
            rxCodeNorm_("01291"), rxCodeNorm_("M2094163"),
            rxCodeKey_("073001620") === rxCodeKey_("73001620"),
            rxCodeKey_("073001620") === rxCodeKey_("073001480") ].join("|")
        ''')
        got = got.decode() if isinstance(got, bytes) else got
        check(got == '073001620|073001620|073001620|01291|M2094163|true|false',
              '보험코드 정규화 결과가 다릅니다: %s' % got)
        dedup = ctx.eval('''
          (function () {
            var rows = rxDedupeRows_([
              { 보험코드: "073001620", 품목명: "건피드정", 수량: 5 },
              { 보험코드: "73001620", 품목명: "건피드정", 수량: 9 },
              { 보험코드: "073001480", 품목명: "라베건정10mg", 수량: 3 },
              { 보험코드: "73001480", 품목명: "라베건정10mg", 수량: 3 }
            ]);
            return [rows.length, rows.map(function (r) { return r.보험코드; }).join(",")].join("|");
          })()
        ''')
        dedup = dedup.decode() if isinstance(dedup, bytes) else dedup
        check(dedup == '2|073001620,073001480', '보험코드 표기 차이 중복이 남습니다: %s' % dedup)

        # 현장 상황: 시트는 73001620(숫자), 사이트 캐시는 073001620 → 4줄이 아니라 2줄
        built = ctx.eval('''
          (function () {
            var saved = { rows: [
              { 보험코드: 73001620, 품목명: '건피드정', 규격: '', 제약사: '건일바이오팜㈜', 약가: 119, 수수료율: 52, 수량: 10000, 처방ID: 'RX1' },
              { 보험코드: 73001480, 품목명: '라베건정10mg', 규격: '', 제약사: '건일바이오팜㈜', 약가: 454, 수수료율: 58, 수량: 10000, 처방ID: 'RX2' }
            ] };
            var quick = { items: [
              { 보험코드: '073001620', 품목명: '건피드정', 규격: '', 제약사: '건일바이오팜㈜', 약가: 119, 수수료율: 52, 최근수량: 10000, 최근월: '2026-11' },
              { 보험코드: '073001480', 품목명: '라베건정10mg', 규격: '', 제약사: '건일바이오팜㈜', 약가: 454, 수수료율: 58, 최근수량: 10000, 최근월: '2026-11' }
            ] };
            __CACHE.byClient['C0001'] = {
              '073001620': { lastQty: 10000, lastMonth: '2026-11', at: 2 },
              '073001480': { lastQty: 10000, lastMonth: '2026-11', at: 1 }
            };
            __CACHE.products['073001620'] = { 보험코드: '073001620', 품목명: '건피드정', 약가: 119, 수수료율: 52, at: 2 };
            __CACHE.products['073001480'] = { 보험코드: '073001480', 품목명: '라베건정10mg', 약가: 454, 수수료율: 58, at: 1 };
            var rows = rxBuildRows_(saved, quick, 'C0001', {});
            return [rows.length, rows.map(function (r) { return r.보험코드 + ':' + (r.saved ? 'saved' : 'no') + ':' + r.수량; }).join(',')].join('|');
          })()
        ''')
        built = built.decode() if isinstance(built, bytes) else built
        check(built == '2|073001620:saved:10000,073001480:saved:10000',
              '현장 상황에서 처방 목록이 두 줄로 정리되지 않았습니다: %s' % built)

        # 수량 입력칸: 지난 수량을 실제 입력값처럼 보이지 않게 ('지난 10,000' 안내)
        rowfn = extract_fn(js, 'renderRxRows')
        check(rowfn is not None, 'renderRxRows 를 추출하지 못했습니다')
        if rowfn:
            q = quickjs.Context()
            load_ing_ctx(q, js)
            q.eval('''
            var STATE = { rxClient: 'C0001', rxRows: [
              { 보험코드: '073001620', 품목명: '건피드정', 규격: '', 제약사: '건일바이오팜㈜',
                약가: 119, 수수료율: 52, 수량: '', 지난수량: 10000, 지난월: '2026-11', saved: false }
            ] };
            var __html = '';
            var document = { getElementById: function () { return { set innerHTML(v) { __html = v; } }; } };
            function esc(s) { return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;'); }
            function fmtNum(n) { return String(Math.round(Number(n || 0))).replace(/\\B(?=(\\d{3})+(?!\\d))/g, ','); }
            ''')
            q.eval(rowfn)
            if m_kcd:
                q.eval(m_kcd.group(0))      # v1.50 — 추천 상병코드 상수
            q.eval('var KCD_KO_INDEX_ = null;')
            for _fn in ('kcdFmt_', 'kcdLabel_', 'kcdNormName_', 'kcdKoIndex_', 'kcdOfKey_',
                        'kcdKeyOfProduct_', 'kcdForKey_', 'kcdForProduct_',
                        'kcdChipsHtml_', 'kcdProductLineHtml_'):
                _b = extract_fn(js, _fn)
                if _b:
                    q.eval(_b)
            q.eval('renderRxRows();')
            html = q.eval('__html')
            html = html.decode() if isinstance(html, bytes) else html
            check('placeholder="지난 10,000"' in html, '수량칸 안내가 지난 10,000 이 아닙니다: %s' % html[:200])
            check('value=""' in html, '수량칸이 빈 값으로 그려지지 않습니다')
            check('073001620' in html, '보험코드가 표시되지 않습니다')
    except ImportError:
        print('(quickjs 없음 — 보험코드 정규화 실행 검사 생략: pip install quickjs)')

    # 8) 월별 실적 셀 정리·합산 실행 검사 (직납 + 예상 처방)
    try:
        import quickjs
        ctx = quickjs.Context()
        load_ing_ctx(ctx, js)

        def q(v):
            return v.decode() if isinstance(v, bytes) else v

        ctx.eval('function fmtNum(n) { return String(Math.round(Number(n || 0))); }')
        for name in ['perfCell_', 'perfSumRows']:
            block = extract_fn(js, name)
            check(block is not None, '%s 를 추출하지 못했습니다' % name)
            if block:
                ctx.eval(block)
        # 예전 서버(처방 항목 없음) 응답 — 직납=매출합계, 예상 처방 0으로 채워야 함
        old = q(ctx.eval("JSON.stringify(perfCell_({ month: '2026-11', 매출합계: 1000000, 매출공급가: 909091, 매출건수: 2, 수금합계: 400000, 수금건수: 1 }))"))
        check('"직납매출":1000000' in old and '"예상처방금액":0' in old and '"예상총매출":1000000' in old,
              '예전 서버 응답에서 직납/예상 처방 채우기가 틀립니다: %s' % old)
        # 새 서버 응답 — 직납·예상 처방·예상 총매출이 각각 유지
        new = q(ctx.eval(
            "JSON.stringify(perfCell_({ month: '2026-11', 매출합계: 1000000, 직납매출: 1000000,"
            " 처방금액: 20000, 예상처방금액: 20000, 예상수수료: 11000, 총매출: 1020000, 예상총매출: 1020000,"
            " 총건수: 3, 수금합계: 400000 }))"))
        check('"직납매출":1000000' in new and '"예상처방금액":20000' in new and '"예상총매출":1020000' in new,
              '직납/예상 처방/예상 총매출이 유지되지 않습니다: %s' % new)
        # 담당자 두 명 합산 — 직납·예상 처방·예상 총매출·수금·미수금
        summed = q(ctx.eval(
            "JSON.stringify(perfSumRows(["
            "{ 담당자: 'A', 거래처수: 2, 미수금: 600000, 전월총매출: 0,"
            "  당월: { 직납매출: 1000000, 직납공급가: 909091, 직납건수: 1, 처방금액: 20000, 예상처방금액: 20000,"
            "          처방건수: 2, 예상수수료: 11000, 총매출: 1020000, 예상총매출: 1020000, 총건수: 3,"
            "          수금합계: 400000, 수금건수: 1 } },"
            "{ 담당자: 'B', 거래처수: 1, 미수금: 0, 전월총매출: 0,"
            "  당월: { 직납매출: 0, 처방금액: 2000, 예상처방금액: 2000, 처방건수: 1, 예상수수료: 800,"
            "          총매출: 2000, 예상총매출: 2000, 총건수: 1, 수금합계: 0 } }"
            "]))"))
        d = json.loads(summed)
        check(d['직납매출'] == 1000000, '합산 직납 오류: %s' % d['직납매출'])
        check(d['예상처방금액'] == 22000, '합산 예상 처방 오류: %s' % d['예상처방금액'])
        check(d['예상총매출'] == 1022000, '합산 예상 총매출 오류: %s' % d['예상총매출'])
        check(d['예상수수료'] == 11800, '합산 예상 수수료 오류: %s' % d['예상수수료'])
        check(d['수금합계'] == 400000 and d['미수금'] == 600000, '합산 수금·미수금 오류')
        check(d['전월총매출'] == 0 and d['전월대비'] is None, '전월 없을 때 전월비가 null 이 아닙니다')
    except ImportError:
        pass

    # 9) 월별 실적 화면 렌더 실행 검사 — 예상 표기·열 구성·서버 재배포 안내
    try:
        import quickjs
        names = ['perfCell_', 'perfAmt_', 'perfDeltaHtml', 'perfSumRows', 'perfMatrixMetric_',
                 'perfMatrixValue_', 'perfRxNote_', 'renderPerfPage', 'versionNum_', 'serverAtLeast_']
        blocks = [extract_fn(js, n) for n in names]
        missing = [n for n, b in zip(names, blocks) if b is None]
        check(not missing, '월별 실적 렌더 함수를 추출하지 못했습니다: %s' % missing)
        if not missing:
            def q(v):
                return v.decode() if isinstance(v, bytes) else v

            def render(server_version, metric):
                ctx = quickjs.Context()
                load_ing_ctx(ctx, js)
                ctx.eval("""
                var STATE = {
                  perfManager: '', perfShowClients: true, perfMatrixMetric: '%s',
                  serverVersion: '%s', perfData: null
                };
                var __html = '';
                var container = { set innerHTML(v) { __html = v; } };
                function esc(s) { return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;'); }
                function fmtNum(n) { return String(Math.round(Number(n || 0))).replace(/\\B(?=(\\d{3})+(?!\\d))/g, ','); }
                function renderActiveMenu() {}
                function togglePerfClients() {}
                function loadPerfModule() {}
                function changePerfMonth(v) {}
                function setPerfMonths(v) {}
                function setPerfManager(v) {}
                function setPerfMatrixMetric(v) {}
                """ % (metric, server_version))
                for b in blocks:
                    ctx.eval(b)
                ctx.eval("""
                STATE.perfData = {
                  targetMonth: '2026-11', monthEnd: '2026-11-30', isMaster: true,
                  months: ['2026-09', '2026-10', '2026-11'],
                  rxNote: '처방 실적은 익익월 정산 확정 전 입력 기준 예상치입니다.',
                  managers: [
                    { 담당자: '최충의', 거래처수: 3, 미수금: 600000, 전월총매출: 0, 전월대비: null,
                      당월: { 직납매출: 1000000, 직납공급가: 909091, 직납건수: 1, 처방금액: 20000,
                              예상처방금액: 20000, 처방건수: 2, 예상수수료: 11000,
                              총매출: 1020000, 예상총매출: 1020000, 총건수: 3, 수금합계: 400000, 수금건수: 1 },
                      series: [
                        { month: '2026-09', 직납매출: 0, 예상처방금액: 0, 예상총매출: 0, 예상수수료: 0, 수금합계: 0 },
                        { month: '2026-10', 직납매출: 500000, 예상처방금액: 0, 예상총매출: 500000, 예상수수료: 0, 수금합계: 0 },
                        { month: '2026-11', 직납매출: 1000000, 직납공급가: 909091, 직납건수: 1, 예상처방금액: 20000,
                          처방건수: 2, 예상수수료: 11000, 예상총매출: 1020000, 총건수: 3, 수금합계: 400000, 수금건수: 1 }
                      ] }
                  ],
                  totals: {
                    거래처수: 3, 미수금: 600000, 전월매출: 0, 전월총매출: 0, 전월대비: null,
                    당월: { 직납매출: 1000000, 직납공급가: 909091, 직납건수: 1, 예상처방금액: 20000,
                            처방건수: 2, 예상수수료: 11000, 예상총매출: 1020000, 총건수: 3,
                            수금합계: 400000, 수금건수: 1 },
                    series: [
                      { month: '2026-09', 직납매출: 0, 예상처방금액: 0, 예상총매출: 0, 예상수수료: 0, 수금합계: 0 },
                      { month: '2026-10', 직납매출: 500000, 예상처방금액: 0, 예상총매출: 500000, 예상수수료: 0, 수금합계: 0 },
                      { month: '2026-11', 직납매출: 1000000, 예상처방금액: 20000, 예상수수료: 11000, 예상총매출: 1020000, 수금합계: 400000 }
                    ]
                  },
                  clients: [
                    { 거래처코드: 'S001', 거래처명: '푸른정의원', 담당자: '최충의', 미수금: 600000,
                      직납매출: 1000000, 직납건수: 1, 예상처방금액: 20000, 처방건수: 2, 예상수수료: 11000,
                      예상총매출: 1020000, 총건수: 3, 수금합계: 400000, 수금건수: 1 }
                  ]
                };
                renderPerfPage(container);
                """)
                return q(ctx.eval('__html'))

            html_new = render('v1.8', 'total')
            for label in ['예상 총매출', '예상 처방금액', '예상 수수료', '직납 매출', '당월 수금 / 미수금',
                          '익익월', '1,020,000', '20,000', '11,000', 'table-wrap', 'perf-note']:
                check(label in html_new, '월별 실적 화면에 %s 가 없습니다' % label)
            check(html_new.count('table-wrap') >= 4, '월별 실적 표가 모두 table-wrap 으로 감싸지지 않았습니다')
            check('⚠️ 시트 서버' not in html_new, '서버가 최신인데 재배포 안내가 나옵니다')
            check('푸른정의원' in html_new, '병원별 표에 거래처가 없습니다')
            check('onchange="setPerfMatrixMetric' in html_new, '담당자×월 기준 선택기가 없습니다')
            check('담당자 × 월 예상 총매출' in html_new, '담당자×월 표 제목이 없습니다')

            html_old = render('v1.7', 'rx')
            check('⚠️ 시트 서버' in html_old and '재배포' in html_old,
                  '시트 서버가 예전일 때 재배포 안내가 없습니다')
            html_master = render('v1.8', 'direct')
            check('담당자 × 월 직납 매출(확정)' in html_master, '담당자×월 기준(직납) 표시가 없습니다')
    except ImportError:
        pass

    # 10) v1.10 — 매출(주사제 주문) / 수금 등록 화면 완전 분리
    check("id: 'order'" in js and 'renderOrderPage' in js and 'loadOrderModule' in js,
          '🛒 주사 주문 단독 메뉴가 없습니다')
    check("label: '주사 주문'" in js, '메뉴 이름이 주사 주문이 아닙니다')
    check("shortLabel: '주문'" in js, '메뉴 짧은 이름(주문)이 없습니다')
    check("id: 'collection'" in js and 'renderCollectionPage' in js and 'loadCollectionModule' in js,
          '💰 수금 등록 단독 메뉴가 없습니다')
    check("label: '수금 등록'" in js, '메뉴 이름이 수금 등록이 아닙니다')
    check("shortLabel: '수금'" in js, '모바일 메뉴 짧은 이름(수금)이 없습니다')
    check(order_ids[:len(expect_order)][-1] == 'docs', '사이드바 맨 마지막이 (마스터) 이메일 발송이력 · 설정이 아닙니다')
    # 매출·수금을 한 폼에 섮는 구분 드롭다운이 남아 있지 않은지
    check('tx-type' not in js and '매출 · 수금 등록' not in js and '매출·수금 등록' not in js,
          '매출·수금을 섮는 구분 드롭다운(또는 합쳐진 메뉴)이 남아 있습니다')
    check('toggleTxFields' not in js and 'sale-only' not in js and 'collect-only' not in js,
          '한 화면 안의 매출/수금 칸 숨기기(sale-only·collect-only)가 남아 있습니다')

    # 10-a) 💰 수금 등록 화면 — 품목·수량·부가세 칸 없이 날짜·거래처·입금액·비고만
    ce = re.search(r'function renderCollectionEntry\(el\)\s*\{(.*?)\n   \}', js, re.S)
    check(bool(ce), 'renderCollectionEntry 를 찾지 못했습니다')
    if ce:
        ce_body = ce.group(1)
        for bad in ['품목', '수량', '부가세', '단가', '보험코드', 'tx-qty', 'tx-price', 'tx-vat', 'tx-supply', 'tx-prodname', 'tx-inscode', 'tx-type']:
            check(bad not in ce_body, '수금 등록 화면에 %s 관련 칸이 남아 있습니다' % bad)
        for need in ['col-date', 'col-client-ac', 'col-amount', 'col-paytype', 'col-memo',
                     "recentTxTableHtml_('수금')", '최근 등록 수금 내역']:
            check(need in ce_body, '수금 등록 화면에 %s 가 없습니다' % need)
    check('function renderCollectionClientStrip' in js and '미수금' in js, '수금 화면 거래처 잔고(미수금) 표시가 없습니다')
    check("runServer('getClientDetail'" in js and 'loadCollectionBalance_' in js, '거래처 잔고 조회가 없습니다')
    check('fillCollectionBalance' in js and '미수금 전액 채우기' in js, '미수금 전액 채우기가 없습니다')

    # 10-b) 💉 주사제 주문 화면 — 수량·단가·공급가/부가세·합계 + 최근 매출 내역
    oe = re.search(r'function renderOrderEntry\(el\)\s*\{(.*?)\n   \}', js, re.S)
    check(bool(oe), 'renderOrderEntry 를 찾지 못했습니다')
    if oe:
        oe_body = oe.group(1)
        for need in ['tx-date', 'tx-client-ac', 'tx-product-ac', 'tx-prodname', 'tx-qty', 'tx-price',
                     'tx-supply', 'tx-vat', 'tx-total', 'tx-memo', "recentTxTableHtml_('매출')", '최근 등록 매출 내역']:
            check(need in oe_body, '주사제 주문 화면에 %s 가 없습니다' % need)
        check('수금' not in oe_body, '주사제 주문 화면에 수금 입력이 남아 있습니다')

    # 10-c) 주문·수금 → 서버 전송값이 Code.gs addTransaction 형식 그대로인지 (실행 검사)
    try:
        import quickjs
        ctx = quickjs.Context()
        load_ing_ctx(ctx, js)

        def qz(v):
            return v.decode() if isinstance(v, bytes) else v

        blocks = [extract_fn(js, n) for n in ['orderTxPayload_', 'collectionTxPayload_']]
        missing = [n for n, b in zip(['orderTxPayload_', 'collectionTxPayload_'], blocks) if b is None]
        check(not missing, '전송값 함수를 추출하지 못했습니다: %s' % missing)
        if not missing:
            for b in blocks:
                ctx.eval(b)
            cl = "{ 거래처코드: 'S001', 거래처명: '수아의원' }"
            sale = json.loads(qz(ctx.eval(
                "JSON.stringify(orderTxPayload_(%s, { 날짜: '2026-11-28', 보험코드: '642100120', 품목명: ' 아다셀주 ', "
                "수량: '3', 단가: '10000', 공급가액: '30000', 부가세: '3000', 합계금액: '33000', 수금유형: '어음', 비고: ' 납품 ' }))" % cl)))
            check(sale['구분'] == '매출', '주문 전송값 구분이 매출이 아닙니다: %s' % sale['구분'])
            check(sale['품목명'] == '아다셀주' and sale['수량'] == 3 and sale['단가'] == 10000,
                  '주문 전송값 품목·수량·단가가 다릅니다: %s' % sale)
            check(sale['공급가액'] == 30000 and sale['부가세'] == 3000 and sale['합계금액'] == 33000,
                  '주문 전송값 금액이 다릅니다: %s' % sale)
            check(sale['수금유형'] == '' and sale['비고'] == '납품', '주문 전송값의 수금유형·비고가 다릅니다: %s' % sale)
            check(sale['거래처코드'] == 'S001' and sale['거래처명'] == '수아의원', '주문 전송값 거래처가 다릅니다')

            coll = json.loads(qz(ctx.eval(
                "JSON.stringify(collectionTxPayload_(%s, { 날짜: '2026-11-28', 입금액: '500000', 수금유형: '어음', 비고: '만기 12/31' }))" % cl)))
            check(coll['구분'] == '수금', '수금 전송값 구분이 수금이 아닙니다: %s' % coll['구분'])
            check(coll['합계금액'] == 500000 and coll['공급가액'] == 500000 and coll['부가세'] == 0,
                  '수금 전송값 금액(합계=공급가, 부가세 0)이 Code.gs 형식과 다릅니다: %s' % coll)
            check(coll['품목명'] == '' and coll['수량'] == 0 and coll['단가'] == 0 and coll['보험코드'] == '',
                  '수금 전송값에 품목·수량이 섮여 있습니다: %s' % coll)
            check(coll['수금유형'] == '어음' and coll['비고'] == '만기 12/31', '수금 전송값 수금유형·비고가 다릅니다: %s' % coll)
            check(coll['거래처코드'] == 'S001', '수금 전송값 거래처가 다릅니다')
            # 수금유형을 고르지 않으면 기존 서버 기본값(계좌)
            coll2 = json.loads(qz(ctx.eval(
                "JSON.stringify(collectionTxPayload_(%s, { 날짜: '2026-11-28', 입금액: 1000 }))" % cl)))
            check(coll2['수금유형'] == '계좌', '수금유형 기본값이 계좌가 아닙니다: %s' % coll2['수금유형'])
    except ImportError:
        print('(quickjs 없음 — 주문/수금 전송값 실행 검사 생략: pip install quickjs)')

    # 10-d) 두 등록 함수가 각각 addTransaction 으로 보내는지 · 버튼이 정의된 함수를 부르는지
    for name, kind in [('submitOrderTx', '매출'), ('submitCollectionTx', '수금')]:
        fn = re.search(r'async function %s\(\)\s*\{(.*?)\n   \}' % name, js, re.S)
        check(bool(fn) and "runServer('addTransaction'" in fn.group(1),
              '%s 가 addTransaction 으로 등록하지 않습니다' % name)
    check('onclick="submitOrderTx()"' in js, '주문 화면 등록 버튼이 submitOrderTx 를 부르지 않습니다')
    check('onclick="submitCollectionTx()"' in js, '수금 화면 등록 버튼이 submitCollectionTx 를 부르지 않습니다')
    check('function collectionFromDetail' in js and "switchMenu('collection')" in js,
          '거래처 상세 → 수금 등록 이동이 없습니다')
    tv = re.search(r'function renderTurnoverPage\(container\)\s*\{(.*?)\n   \}', js, re.S)
    check(bool(tv), 'renderTurnoverPage 를 찾지 못했습니다')
    if tv:
        check('매출 / 수금 등록' not in tv.group(1), '회전일 관리에 매출/수금 탭이 남아 있습니다')
        check('renderTurnoverDashboard' in tv.group(1) and '제품마스터' not in tv.group(1),
              '회전일 관리가 회전일 대시보드만 그리지 않습니다 (제품마스터는 단가·견적 탭)')
    for name in ['orderFromDetail', 'injectSendToOrder']:
        body_fn = re.search(r'function %s\([^)]*\)\s*\{(.*?)\n   \}' % name, js, re.S)
        check(bool(body_fn) and "switchMenu('order')" in body_fn.group(1),
              '%s 가 주사제 주문 메뉴로 이동하지 않습니다' % name)
    check('recentTxTableHtml_' in js and 'recent-tx-box' in js, '최근 등록 내역 박스가 없습니다')
    check('function renderRecentTxBox_' in js and 'function recentTxTableHtml_' in js, '최근 내역 렌더 함수가 없습니다')

    # 10-e) v1.47 모바일 하단 바 — 대분류 5칸(MASTER)/4칸(STAFF) 고정 · 가로 스크롤 없음
    page = open(INDEX, encoding='utf-8').read()   # html 은 위쪽 실행 검사에서 덮어써졌을 수 있음
    nav_i = page.find('.mobile-nav {')
    mnav_block = page[nav_i:nav_i + 900] if nav_i >= 0 else ''
    check(nav_i >= 0 and 'overflow-x: auto' not in mnav_block and 'overflow: hidden' in mnav_block,
          '모바일 하단 바에 가로 스크롤(overflow-x:auto)이 남아 있습니다 — 고정 5칸이어야 합니다')
    btn_i = page.find('.mnav-btn {')
    mb_block = page[btn_i:btn_i + 400] if btn_i >= 0 else ''
    check(btn_i >= 0 and 'flex: 1 1 0' in mb_block and 'min-width: 0' in mb_block,
          '모바일 하단 바 칸이 균등 분할(flex:1 1 0 · min-width:0)로 되어 있지 않습니다')
    check('openGroup(' in js and 'function openGroup' in js, '하단 바 대분류 이동 함수가 없습니다')
    check('scrollIntoView' not in (extract_fn(js, 'buildNavMenus') or ''),
          '가로 스크롤이 없는데 예전 스크롤 맞춤 코드가 남아 있습니다')

    # 10-f) 두 화면을 실제로 그려 보기 — 템플릿·필터·버튼 연결 확인
    try:
        import quickjs
        names = ['renderOrderEntry', 'renderCollectionEntry', 'recentTxTableHtml_',
                 'clientAcItems', 'collectionClientAcItems_', 'activeClients', 'productAcItems']
        blocks = [extract_fn(js, n) for n in names]
        missing = [n for n, b in zip(names, blocks) if b is None]
        check(not missing, '화면 렌더 함수를 추출하지 못했습니다: %s' % missing)
        if not missing:
            ctx = quickjs.Context()
            load_ing_ctx(ctx, js)
            ctx.eval("""
              var STATE = { today: '2026-11-28', orderClientCode: '', collectionClientCode: '',
                            collectionBalances: {}, pendingOrderProduct: null, products: [],
                            clients: [{ 거래처코드: 'S001', 거래처명: '수아의원', 사용여부: 'Y',
                                        유통구분: '직납', 진료과: '내과', 담당자: '최충의' }],
                            recentTxs: [
                              { _rowIndex: 5, 날짜: '2026-11-28', 구분: '매출', 거래처명: '수아의원',
                                품목명: '아다셀주', 수량: 3, 합계금액: 33000, 비고: '' },
                              { _rowIndex: 6, 날짜: '2026-11-27', 구분: '수금', 거래처명: '수아의원',
                                수금유형: '어음', 합계금액: 500000, 비고: '만기 12/31' }
                            ] };
              var __el = { innerHTML: '' };
              var document = { getElementById: function () { return null; } };
              function esc(s) { return String(s == null ? '' : s); }
              function fmtNum(n) { return String(Math.round(Number(n || 0))); }
              function createAutocomplete() { return null; }
              function showToast() {}
              function renderActiveMenu() {}
            """)
            for b in blocks:
                ctx.eval(b)

            def qh(v):
                return v.decode() if isinstance(v, bytes) else v

            ctx.eval('renderOrderEntry(__el);')
            sale_html = qh(ctx.eval('__el.innerHTML'))
            for need in ['tx-date', 'tx-client-ac', 'tx-product-ac', 'tx-prodname', 'tx-qty', 'tx-price',
                         'tx-supply', 'tx-vat', 'tx-total', 'tx-memo', 'submitOrderTx()', '최근 등록 매출 내역']:
                check(need in sale_html, '그린 주사제 주문 화면에 %s 가 없습니다' % need)
            check('col-amount' not in sale_html and 'submitCollectionTx' not in sale_html,
                  '주사제 주문 화면에 수금 칸이 섞여 있습니다')
            check('아다셀주' in sale_html, '주사제 주문 화면 최근 매출 내역이 비어 있습니다')
            check('만기 12/31' not in sale_html, '주사제 주문 화면에 수금 건이 섞여 나옵니다')

            ctx.eval('renderCollectionEntry(__el);')
            col_html = qh(ctx.eval('__el.innerHTML'))
            for need in ['col-date', 'col-client-ac', 'col-paytype', 'col-amount', 'col-memo',
                         'submitCollectionTx()', '최근 등록 수금 내역']:
                check(need in col_html, '그린 수금 화면에 %s 가 없습니다' % need)
            for bad in ['tx-qty', 'tx-vat', 'tx-product-ac', 'tx-prodname', 'tx-supply']:
                check(bad not in col_html, '수금 화면에 %s 칸이 남아 있습니다' % bad)
            check('만기 12/31' in col_html, '수금 화면 최근 수금 내역이 비어 있습니다')
            check('아다셀주' not in col_html, '수금 화면에 매출 건이 섞여 나옵니다')
    except ImportError:
        print('(quickjs 없음 — 화면 렌더 실행 검사 생략: pip install quickjs)')

    # 10-g) v1.47 — 💉 주사 셋팅은 '주사 셋팅' 중분류, 🛒 주사 주문은 매출 전용, 🧭 경구 셋팅은 경구제 전용
    rp = re.search(r'function renderOrderPage\(container\)\s*\{(.*?)\n   \}', js, re.S)
    check(bool(rp), 'renderOrderPage 를 찾지 못했습니다')
    if rp:
        rp_body = rp.group(1)
        check('orderTabBar_' not in rp_body, '주사 주문 화면에 예전 두 탭 바가 남아 있습니다')
        check('renderInjectPanelHtml_' not in rp_body, '주사 주문 화면에 주사 셋팅이 남아 있습니다(별도 중분류로 분리)')
        check('renderOrderEntry(body)' in rp_body, '주사 주문 화면이 매출 등록 폼을 그리지 않습니다')
        check('switchMenuTab' in rp_body and 'injectset' in rp_body,
              '주사 주문 화면에서 주사 셋팅으로 가는 버튼이 없습니다')
    iset = re.search(r'function renderInjectSetPage\(container\)\s*\{(.*?)\n   \}', js, re.S)
    check(bool(iset), 'renderInjectSetPage(주사 셋팅 중분류)를 찾지 못했습니다')
    if iset:
        check('renderInjectPanelHtml_()' in iset.group(1) and 'renderInjectBody()' in iset.group(1),
              '주사 셋팅 화면이 프로토콜·배합금기 화면을 그리지 않습니다')
    liset = re.search(r'function loadInjectSetModule\(\)\s*\{(.*?)\n   \}', js, re.S)
    check(bool(liset) and 'loadInjectGuide' in liset.group(1) and 'loadInjectProtocols' in liset.group(1),
          '주사 셋팅 진입에서 주사 자료를 불러오지 않습니다')
    price = re.search(r'function renderPricePage\(container\)\s*\{(.*?)\n   \}', js, re.S)
    check(bool(price) and 'renderProductsTab' in price.group(1) and 'renderTpTab' in price.group(1),
          '단가·견적 화면이 제품마스터·타사단가표를 그리지 않습니다')
    gp = re.search(r'function renderGuidePage\(container\)\s*\{(.*?)\n   \}', js, re.S)
    check(bool(gp), 'renderGuidePage 를 찾지 못했습니다')
    if gp:
        gp_body = gp.group(1)
        check('renderInjectPanelHtml_' not in gp_body and 'inj' not in re.findall(r"renderInject\w+", gp_body),
              '처방 셋팅 화면에 주사제 셋팅이 남아 있습니다')
        check('renderGuideOralHtml_()' in gp_body, '처방 셋팅 화면이 경구제 전용 화면을 그리지 않습니다')
        check('guideHospitalBarHtml_()' in gp_body, '처방 셋팅 담을 병원 줄이 없습니다')
    lm = re.search(r'async function loadGuideModule\(\)\s*\{(.*?)\n   \}', js, re.S)
    if lm:
        check('loadInject' not in lm.group(1), '처방 셋팅 진입에서 주사제 자료를 불러오고 있습니다')
        check('loadCoverageNotes' in lm.group(1), '처방 셋팅이 급여·삭감 가이드 자료(삭감 예방 브리핑·원내 참고용)를 불러오지 않습니다')
    nm0 = re.search(r'async function loadNoticeModule\(\)\s*\{(.*?)\n   \}', js, re.S)
    if nm0:
        check('loadCoverageNotes' in nm0.group(1), '고시 · 삭감 자료실 진입에서 급여·삭감 가이드를 불러오지 않습니다')
    om = re.search(r'async function loadOrderModule\(\)\s*\{(.*?)\n   \}', js, re.S)
    if om:
        check('injData' not in om.group(1) and 'injProto' not in om.group(1),
              '주사 주문 진입에서 주사 셋팅 자료까지 불러옵니다 — 셋팅은 별도 중분류(loadInjectSetModule)여야 합니다')
        _im = extract_fn(js, 'loadInjectSetModule') or ''
        check('injData' in _im and 'injProto' in _im, '주사 셋팅 중분류 진입이 주사 자료를 불러오지 않습니다')

    # 두 탭을 실제로 그려 보기 (quickjs)
    try:
        import quickjs
        ctx = quickjs.Context()
        load_ing_ctx(ctx, js)
        ctx.eval('''
          var STATE = { orderTab: 'entry', orderClientCode: '', injPay: '', injMode: 'maxrate',
                        guideIngQ: '', guideIngKey: '', guideIngData: null, guideIngOpen: {},
                        guideIngLoading: false, guidePick: {},
                        injLimit: 20, injCat: '', injQuery: '', injProtoQuery: '', injData: null,
                        injProto: null, injSelected: {}, clients: [], guideDept: '', coverage: null };
          var document = { getElementById: function () { return null; } };
          function esc(s) { return String(s == null ? '' : s); }
          function fmtNum(n) { return String(Math.round(Number(n || 0))); }
          function payTypeBadge() { return ''; }
          function findClient() { return null; }
          function guideMakerOptionsHtml_() { return ''; }
          function renderGuideMakerBar() {}
          function renderGuideMakerResult() {}
          function loadInjectGuide() {} function loadInjectProtocols() {}
          function loadCoverageNotes() {} function renderGuideDeptChips() {} function renderGuideBody() {}
          function v14NoticeHtml_() { return ''; }
          function renderActiveMenu() {}
          function renderGuidePicked() {}      // v1.21 — 담은 품목 목록은 별도 검사에서 그립니다
          function noticeDocCardHtml_() { return ''; }      // v1.28 — 고시문·삭감통보서 카드
          function noticeArchiveCardHtml_() { return ''; }  // v1.33 — 분석·교육 자료 아카이브 카드
          function noticeRestoreUi_() {}
          function noticeAlertPanelHtml_() { return ''; }   // v1.34 — 삭감·고시 연결 경고 자리
        ''')
        names = ['orderInjectStripHtml_', 'injCautionsHtml_', 'renderInjectPanelHtml_',
                 'renderInjectBody', 'renderInjectRecommend', 'renderInjectProtocols', 'renderInjectCards',
                 'renderOrderPage', 'renderInjectSetPage', 'renderGuidePage', 'renderGuideOralHtml_', 'guideHospitalBarHtml_',
                 'guideIngSearchCardHtml_', 'renderGuideIngResult', 'guideIngResultHtml_',
                 'guideIngGroupHtml_', 'guideIngGroupKey_',
                 'guideKcdSearchCardHtml_']
        blocks = [extract_fn(js, n) for n in names]
        missing = [n for n, b in zip(names, blocks) if b is None]
        check(not missing, '화면 렌더 함수를 추출하지 못했습니다: %s' % missing)
        if not missing:
            if m_kcd:
                ctx.eval(m_kcd.group(0))     # v1.50 — 추천 상병코드 상수
            for b in blocks:
                ctx.eval(b)

            def qh2(v):
                return v.decode() if isinstance(v, bytes) else v

            ctx.eval('var __c = { innerHTML: "" }; renderOrderPage(__c);')
            entry_html = qh2(ctx.eval('__c.innerHTML'))
            check('🛒 주사 주문' in entry_html and '매출 전용' in entry_html, '주사 주문 화면 제목·배지가 없습니다')
            check('id="turnover-body"' in entry_html, '주사 주문 화면이 매출 등록 폼 자리를 그리지 않습니다')
            check('inj-protocol' not in entry_html, '주사 주문 화면에 주사 셋팅이 섞여 있습니다')
            check('switchMenuTab' in entry_html and 'injectset' in entry_html,
                  '주사 주문 화면에 [💉 주사 셋팅] 바로가기가 없습니다')

            ctx.eval("var __i = { innerHTML: '' }; renderInjectSetPage(__i);")
            inj_html = qh2(ctx.eval('__i.innerHTML'))
            for need in ['inj-cautions', 'inj-protocol', 'inj-recommend', 'inj-body', 'inj-cards']:
                check(need in inj_html, '주사 셋팅 화면에 %s 가 없습니다' % need)
            check('id="turnover-body"' not in inj_html, '주사 셋팅 화면에 매출 등록 폼이 남아 있습니다')

            ctx.eval("STATE.orderTab = 'entry'; var __g = { innerHTML: '' }; renderGuidePage(__g);")
            guide_html = qh2(ctx.eval('__g.innerHTML'))
            check('진료과별 처방 성분 조회' in guide_html and '경구제(원외처방) 전용' in guide_html,
                  '처방 셋팅이 경구제 전용 화면이 아닙니다')
            check('inj-protocol' not in guide_html and 'inj-cautions' not in guide_html,
                  '처방 셋팅 화면에 주사제 셋팅이 섞여 있습니다')
            check('switchGuideTab' not in guide_html and '2탭' not in guide_html, '처방 셋팅에 탭 전환 바가 남아 있습니다')
    except ImportError:
        print('(quickjs 없음 — 주사제 주문 두 탭 실행 검사 생략: pip install quickjs)')

    # 10-a) 접기·펼치기
    check('function toggleInjCautions' in js and 'injCautionsOpen' in js, '배합금기 접기/펼치기가 없습니다')
    check('function toggleCoverageGuide' in js and 'coverageOpen' in js, '급여·삭감 가이드 접기/펼치기가 없습니다')
    check('function toggleInjProtoGroup' in js and 'injProtoOpen' in js and 'function setInjProtoAll' in js,
          '프로토콜 목적별 아코디언이 없습니다')
    check('collapse-caret' in js and '펼치기 ▼' in js and '접기 ▲' in js, '접기/펼치기 버튼 표기가 없습니다')
    check('injWarnHtml_' in js and '선택한 조합에 배합·혼합 주의' in js,
          '품목 체크 시 배합금기 경고 배너가 없습니다')
    check('검색어와 맞는 그룹을 펼쳤습니다' in js, '프로토콜 검색 자동 펼침 표시가 없습니다')

    # 10-b) 접기·펼치기 실행 검사 (기본은 접힘 · 1줄 요약)
    try:
        import quickjs
        ctx = quickjs.Context()
        load_ing_ctx(ctx, js)
        ctx.eval('function esc(s) { return String(s == null ? "" : s); }')
        ctx.eval('function fmtNum(n) { return String(Math.round(Number(n || 0))); }')
        ctx.eval('function payTypeBadge() { return ""; }')
        ctx.eval('function injectSendToOrder() {}')
        ctx.eval('''
          var STATE = { injCautionsOpen: false, injProtoOpen: {}, injProtoQuery: '', coverageOpen: false,
                        coverage: null, coverageCat: '', injProto: null };
          var __els = {};
          var document = { getElementById: function (id) {
            if (!__els[id]) __els[id] = { _html: '', set innerHTML(v) { this._html = v; }, get innerHTML() { return this._html; } };
            return __els[id];
          } };
        ''')
        for name in ['injCautionsHtml_', 'toggleInjCautions', 'renderCoverageCard', 'toggleCoverageGuide',
                     'renderInjectProtocols', 'toggleInjProtoGroup', 'setInjProtoAll', 'renderInjectCards']:
            block = extract_fn(js, name)
            check(block is not None, '%s 를 추출하지 못했습니다' % name)
            if block:
                ctx.eval(block)

        def qv(v):
            return v.decode() if isinstance(v, bytes) else v

        ctx.eval('''
          STATE.injProto = {
            cautions: [
              { 케이스: '태반주사(자하거추출물)', 주의: '정맥 믹스 금지 — 허가사항 확인', 출처: '실무 기준' },
              { 케이스: '푸르설티아민(마늘주사) + 알칼리성 주사제', 주의: '같은 백 혼합 금지', 출처: '실무 기준' },
              { 케이스: '글루타치온 + 고용량 비타민C', 주의: '투여일 나누기', 출처: 'RNT p14' }
            ],
            protocols: [
              { 분류: '수액 기본', 케이스: '생리식염수 고르기', 성분: '염화나트륨 0.9%', 참고제품: '중외', 출처: 'a', 우리제품: [] },
              { 분류: '수액 기본', 케이스: '5% 포도당 고르기', 성분: '포도당', 참고제품: '중외', 출처: 'a', 우리제품: [] },
              { 분류: '통증·해열', 케이스: '감기 몸살', 성분: '아세트아미노펜', 참고제품: '아세트', 출처: 'b', 우리제품: [] }
            ],
            cards: []
          };
        ''')
        closed = qv(ctx.eval('injCautionsHtml_()'))
        check('펼치기 ▼' in closed, '배합금기가 기본으로 펼쳐져 있습니다')
        check('(3건)' in closed, '배합금기 건수가 제목에 없습니다')
        check('태반주사(자하거추출물)' in closed, '접힌 상태의 1줄 요약이 없습니다')
        check('정맥 믹스 금지' not in closed, '접힌 상태인데 배합금기 상세가 그대로 보입니다')
        opened = qv(ctx.eval('STATE.injCautionsOpen = true; injCautionsHtml_()'))
        check('정맥 믹스 금지' in opened and '접기 ▲' in opened, '배합금기를 펼치면 상세가 나오지 않습니다')

        ctx.eval('''
          STATE.coverage = {
            items: [
              { 구분: '당뇨', 항목: 'HbA1c 기준', 내용: '당뇨 1·2·3제 기준 확인', 근거: '고시' },
              { 구분: '용량', 항목: '상한 초과', 내용: '1일 상한 초과 시 삭감', 근거: '고시' }
            ],
            categories: [ { 구분: '당뇨', 개수: 1 }, { 구분: '용량', 개수: 1 } ]
          };
          STATE.coverageOpen = false; STATE.coverageCat = '';
          renderCoverageCard();
        ''')
        cov_closed = qv(ctx.eval('__els["notice-coverage"].innerHTML'))
        check('펼치기 ▼' in cov_closed and '당뇨' in cov_closed, '급여·삭감 가이드가 접힌 상태로 안 나옵니다')
        check('HbA1c' not in cov_closed, '접힌 급여 가이드에 표 내용이 그대로 보입니다')
        ctx.eval('toggleCoverageGuide();')
        cov_open = qv(ctx.eval('__els["notice-coverage"].innerHTML'))
        check('HbA1c' in cov_open and '접기 ▲' in cov_open, '급여·삭감 가이드를 펼치면 표가 나오지 않습니다')

        # 프로토콜 — 기본은 그룹 헤더만, 검색하면 매칭 그룹 자동 펼침
        ctx.eval('STATE.injProtoQuery = ""; STATE.injProtoOpen = {}; renderInjectProtocols();')
        p_closed = qv(ctx.eval('__els["inj-protocol"].innerHTML'))
        check('수액 기본' in p_closed and '통증·해열' in p_closed, '프로토콜 그룹 헤더가 없습니다')
        check('생리식염수 고르기' not in p_closed, '기본 상태에서 프로토콜이 전부 펼쳐져 있습니다')
        check(p_closed.count('펼치기 ▼') == 2, '접힌 그룹마다 펼치기 버튼이 없습니다: %d' % p_closed.count('펼치기 ▼'))
        ctx.eval('toggleInjProtoGroup("통증·해열");')
        p_one = qv(ctx.eval('__els["inj-protocol"].innerHTML'))
        check('감기 몸살' in p_one, '그룹을 눌러도 펼쳐지지 않습니다')
        check('생리식염수 고르기' not in p_one, '다른 그룹까지 같이 펼쳐졌습니다')
        ctx.eval('STATE.injProtoQuery = "숙취"; STATE.injProtoOpen = {}; renderInjectProtocols();')
        p_search = qv(ctx.eval('__els["inj-protocol"].innerHTML'))
        check('감기 몸살' in p_search and '생리식염수 고르기' in p_search,
              '검색어가 있을 때 매칭 그룹이 자동으로 펼쳐지지 않습니다')
        ctx.eval('STATE.injProtoQuery = ""; STATE.injProtoOpen = {}; renderInjectProtocols();')
        p_back = qv(ctx.eval('__els["inj-protocol"].innerHTML'))
        check('감기 몸살' not in p_back, '검색어를 비우면 다시 접힌 상태로 돌아가지 않습니다')
        ctx.eval('setInjProtoAll(true);')
        p_all = qv(ctx.eval('__els["inj-protocol"].innerHTML'))
        check('감기 몸살' in p_all and '생리식염수 고르기' in p_all, '모두 펼치기가 동작하지 않습니다')
        ctx.eval('setInjProtoAll(false);')
        p_none = qv(ctx.eval('__els["inj-protocol"].innerHTML'))
        check('감기 몸살' not in p_none, '모두 접기가 동작하지 않습니다')
    except ImportError:
        print('(quickjs 없음 — 접기·펼치기 실행 검사 생략: pip install quickjs)')

    # 11) v1.12 — 선택 담기 · 금액 '원' · 거래원장 회전일 · 원장님 안내용 출력/PDF
    raw = open(INDEX, encoding='utf-8').read()   # html 은 위쪽 실행 검사에서 바뀔 수 있어 다시 읽음
    check('function fmtWon' in js, "금액 '원' 표기 헬퍼(fmtWon)가 없습니다")
    check('makerOf_' in js and 'makerCellHtml_' in js, '제약사 공통 표기 헬퍼가 없습니다')
    # v1.15 — 제약사 칸에는 실제 제조사. 페이서(써플라이)는 취급 도매상으로만 표기합니다.
    check("const LEGACY_MAKER_LABELS = ['자사(휴온스·페이서)', '자사(페이서)', '자사'];" in js,
          '예전 자사(페이서) 표기를 제약사로 쓰지 않는 규칙이 없습니다')
    check("const DISTRIBUTOR_LABEL = '페이서써플라이(주)';" in js, '취급 도매상(페이서써플라이) 표기가 없습니다')
    check('PRODUCT_MAKER_BY_CODE_' in js and 'builtinMakerOf_' in js, '앱 내장 제약사(실제 제조사) 목록이 없습니다')
    # 2026-11-28 — 이엘파마품목에서 주사제로 넘어오는 2품목도 '제약사 미확인'이 아니어야 합니다
    for code, maker in [('648508321', '하이알플렉스주'), ('648507821', '하이알원샷주')]:
        check('"%s": "신풍제약(이엘파마)"' % code in js, '앱 내장 제약사 목록에 %s(%s)이 없습니다' % (maker, code))
    # v1.41 — 제품마스터 목록: 폰에서는 표 대신 카드(가로 스크롤 없이) — 표는 데스크톱에서만
    check('class="table-wrap desktop-table"><table id="pm-table"' in js, '제품마스터 표가 데스크톱 전용(.desktop-table)으로 감싸지지 않았습니다')
    check('class="mobile-cards" id="pm-cards"' in js, '제품마스터 모바일 카드 목록(pm-cards)이 없습니다')
    for _need in ['pm-card', 'pm-name', 'pm-ing', 'pm-nums', 'pm-meta']:
        check('.' + _need in raw, '제품마스터 모바일 카드 스타일(%s)이 없습니다' % _need)
    check('id="pm-search" class="pm-search-input"' in js, '제품마스터 검색창이 폰 폭에 맞는 클래스(pm-search-input)를 쓰지 않습니다')
    check("cardBox.querySelectorAll('.pm-card')" in js, '검색·필터가 모바일 카드에도 적용되지 않습니다')
    check('<th>보험코드</th><th>제품명</th><th>성분</th><th>제약사</th>' in js, '제품마스터 목록에 제약사 열이 없습니다')
    check("'<td>' + makerCellHtml_(p, 'inject') + '</td>'" in js, '제품마스터 목록 행에 제약사 값이 없습니다')
    check('return SELF_MAKER_LABEL' not in js and 'const SELF_MAKER_LABEL' not in js,
          '아직 자사(페이서)를 제약사 기본값으로 씁니다')
    # 11-a) 처방 셋팅 — 품목 체크 + 선택 항목 담기
    for need in ['guidePick', 'guideAddSelected', 'guideToggleProduct', 'guideToggleIngredient',
                 'guideBulkAddLabel_', 'guidePickCodes_', 'guideSyncPickUI_', 'data-guide-pick']:
        check(need in js, '처방 셋팅 선택 담기에 %s 가 없습니다' % need)
    check('💊 선택 항목 담기' in js, '처방 셋팅에 선택 항목 담기 버튼이 없습니다')
    check('data-guide-ing' in js and 'data-guide-codes' in js, '성분 체크가 품목 체크와 함께 움직이지 않습니다')
    check("'✓ 담김'" in js and 'guideAddItem' in js, '개별 + 담기(✓ 담김)가 남아 있지 않습니다')
    # 11-b) 주사제 셋팅 — 선택 항목 매출 등록 (여러 품목 한 번에)
    for need in ['pendingOrderProducts', 'pendingOrderCardHtml_', 'submitPendingOrderProducts',
                 'injectSendSelectedToOrder', 'injBulkOrderLabel_', 'mergePendingOrderProducts_',
                 'pendingOrderRowAmount_', 'changePendingOrderQty']:
        check(need in js, '주사제 셋팅 일괄 매출 등록에 %s 가 없습니다' % need)
    check('🛒 선택 항목 매출 등록' in js, '주사제 셋팅에 선택 항목 매출 등록 버튼이 없습니다')
    check('💾 선택 품목 매출 일괄 등록' in js, '담은 품목 일괄 등록 버튼이 없습니다')
    check('🛒 주사제 셋팅에서 담은 품목' in js, '주문 화면에 담은 품목 카드가 없습니다')
    check('🛒 매출 등록' in js, '개별 매출 등록 버튼이 남아 있지 않습니다')
    # 11-c) 금액 '원' — 금액 열에 '원'이 빠진 곳이 없는지 (핵심 화면)
    for label, pattern in [
        ('거래원장 이월잔액', "fmtNum(d.carryOver) + '원"),
        ('거래명세서 단가', "fmtNum(s.단가) + '원"),
        ('월별 실적 합계 수금', "fmtNum(sum.수금합계) + '원"),
        ('처방 요약 처방금액', "fmtNum(b.처방금액) + '원"),
        ('처방 상세 예상수수료', "fmtNum(r.예상수수료) + '원"),
    ]:
        check(pattern in js, '금액 원 표기가 빠졌습니다: %s' % label)
    check("const main = has ? fmtNum(v) + '원'" in js, '월별 실적 금액 셀에 원 표기가 없습니다')
    # 11-d) 거래원장 · 명세서 — 회전일 함께 표기
    for need in ['ledgerTurnoverHtml_', 'loadLedgerTurnover_', 'ledgerTurnoverText_', 'ledgerTurnover']:
        check(need in js, '거래원장 회전일 표기에 %s 가 없습니다' % need)
    check("'회전일 ' + (days >= 999" in js, '회전일 표기 문구가 없습니다')
    check('경고기준 ' in js, '회전일 경고기준 표기가 없습니다')
    # 11-e) 출력/PDF — 처방 셋팅 · 주사제 셋팅(원장님 안내용) + 처방전 입력
    for need in ['printGuideSheet', 'printInjectSheet', 'printRxSheet', 'printDocHtml_',
                 'guidePrintRows_', 'injectPrintRows_', 'rxPrintRows_', 'printStamp_']:
        check(need in js, '출력/PDF 기능에 %s 가 없습니다' % need)
    check('🖨️ 원장님 안내용 출력 / PDF' in js, '원장님 안내용 출력 버튼이 없습니다')
    # v1.13 — 처방전 입력 출력을 원장님용 / 내부용 두 가지로 분리
    check('🖨️ 원장님용 출력 / PDF' in js, '처방전 입력 원장님용 출력 버튼이 없습니다')
    check('🖨️ 내부용 출력 / PDF' in js, '처방전 입력 내부용 출력 버튼이 없습니다')
    check("printRxSheet(\\'owner\\')" in js and "printRxSheet(\\'internal\\')" in js,
          '처방전 출력 버튼이 원장님용/내부용을 구분해 부르지 않습니다')
    check('🖨️ 출력 / PDF 저장' not in js, '처방전 입력에 예전 단일 출력 버튼(출력 / PDF 저장)이 남아 있습니다')
    for fn_name in ['printGuideSheet', 'printInjectSheet']:
        body = re.search(r'function %s\(\)\s*\{(.*?)\n   \}' % fn_name, js, re.S)
        check(bool(body), '%s 를 찾지 못했습니다' % fn_name)
        if body:
            check('수수료율' not in body.group(1) and '예상수수료' not in body.group(1),
                  '%s 출력물에 내부 수수료율이 들어갑니다' % fn_name)
    rx_body = re.search(r'function printRxSheet\([^)]*\)\s*\{(.*?)\n   \}', js, re.S)
    check(bool(rx_body) and '예상수수료' in rx_body.group(1), '처방전 내부용 출력물에 예상수수료가 없습니다')
    check(bool(rx_body) and "owner ? ''" in rx_body.group(1), '처방전 원장님용에서 수수료 열을 빼는 분기가 없습니다')
    check('#print-area thead' in raw and 'page-break-inside: avoid' in raw, '인쇄용 페이지 나눔 스타일이 없습니다')
    check('window.print()' in js, 'window.print() 호출이 없습니다')

    # 12) v1.12 실행 검사 — 금액 '원' · 제약사 · 선택 담기 · 일괄 매출 · 회전일 · 출력물
    try:
        import quickjs

        def q12(v):
            return v.decode() if isinstance(v, bytes) else v

        def load(ctx, names, label):
            blocks = []
            for n in names:
                b = extract_fn(js, n)
                check(b is not None, '%s: %s 를 추출하지 못했습니다' % (label, n))
                blocks.append(b)
            if any(b is None for b in blocks):
                return False
            for b in blocks:
                ctx.eval(b)
            return True

        # (A) 금액 '원' · 제약사 표기 규칙
        ctx = quickjs.Context()
        load_ing_ctx(ctx, js)
        ctx.eval('var STATE = { products: [], guideProductCache: {}, settings: { 부가세율: "10" } };')
        check(load_maker_ctx(ctx, js), '앱 내장 제약사 목록·판정 함수를 실행 문맥에 넣지 못했습니다')
        ctx.eval('function esc(s) { return String(s == null ? "" : s); }')
        if load(ctx, ['fmtNum', 'fmtWon', 'rxCodeNorm_', 'rxCodeKey_', 'makerFromName_', 'makerOf_',
                      'makerCellHtml_', 'perfAmt_', 'vatIncludedAmounts_', 'pendingOrderRowAmount_'], '금액/제약사'):
            check(q12(ctx.eval('fmtWon(1234567)')) == '1,234,567원', "fmtWon 천단위 오류: %s" % q12(ctx.eval('fmtWon(1234567)')))
            check(q12(ctx.eval('fmtWon(0)')) == '0원', "0원 표기 오류: %s" % q12(ctx.eval('fmtWon(0)')))
            check(q12(ctx.eval('fmtWon("-")')) == '-', '대시(-)는 그대로 두어야 합니다')
            check(q12(ctx.eval('fmtWon("12,000원")')) == '12,000원', "'원'이 중복됩니다")
            check('1,020,000원' in q12(ctx.eval('perfAmt_(1020000, 3)')), '월별 실적 금액에 원이 없습니다')
            check('0원' in q12(ctx.eval('perfAmt_(0)')), '금액 0 이 0원으로 표기되지 않습니다')
            check(q12(ctx.eval("makerOf_({ 품목명: '베아셋정', 제약사: '대웅바이오' })")) == '대웅바이오',
                  '제약사 값이 그대로 표기되지 않습니다')
            check(q12(ctx.eval("makerOf_({ 품목명: '아다셀주' }, 'inject')")) == '제약사 미확인',
                  '제약사를 모를 때 자사(페이서)로 채우면 안 됩니다')
            check(q12(ctx.eval("makerOf_({ 품목명: '코러스세프트리악손나트륨주/1g', 보험코드: '647202372' }, 'inject')")) == '한국코러스',
                  '앱 내장 목록에서 실제 제조사를 찾지 못합니다')
            check(q12(ctx.eval("makerOf_({ 품목명: '코러스세프트리악손나트륨주/1g', 보험코드: '647202372', 제약사: '자사(페이서)' }, 'inject')")) == '한국코러스',
                  '예전 자사(페이서) 값이 실제 제조사를 가립니다')
            check(q12(ctx.eval("makerOf_({ 품목명: '스카이지플러스겔/15g', 보험코드: '02627' }, 'inject')")) == '성지메디칼',
                  '도매 리스트의 기타제조사 항목이 실제 제조사로 채워지지 않습니다')
            check(q12(ctx.eval("makerOf_({ 품목명: '대웅바이오 베아셋정' })")) == '대웅바이오',
                  '품목명 앞 제약사명을 살리지 못합니다')
            check(q12(ctx.eval("makerOf_({ 품목명: '베아셋정' })")) == '제약사 미확인',
                  '제약사 미상일 때 - 대신 안내가 없습니다')
            # v1.52 — 단가는 «부가세 포함가»: 합계 = 수량 × 단가, 공급가액·부가세는 합계에서 역산
            amt = json.loads(q12(ctx.eval('JSON.stringify(pendingOrderRowAmount_({ 수량: 3, 기준단가: 10000 }))')))
            check(amt['합계'] == 30000 and amt['공급가액'] == 27273 and amt['부가세'] == 2727,
                  '담은 품목 금액 계산이 다릅니다(부가세 포함가 기준): %s' % amt)

        # (B) 처방 셋팅 — 성분 체크 + 선택 항목 담기
        c2 = quickjs.Context()
        load_ing_ctx(c2, js)
        c2.eval('''
          var STATE = {
            guideData: { dept: '내과', items: [
              { 영문키: 'k1', 성분명: '아세트아미노펜', 우리제품: [
                { 보험코드: '073001620', 품목명: '베아셋정', 제약사: '대웅바이오', 약가: 1063, 수수료율: 54 },
                { 보험코드: '073001480', 품목명: '아토타틴정', 제약사: '(주)일화', 약가: 1971, 수수료율: 34 } ] },
              { 영문키: 'k2', 성분명: '아토르바스타틴', 우리제품: [
                { 보험코드: 'E300', 품목명: '아토르정', 제약사: '한미약품', 약가: 500, 수수료율: 20 } ] }
            ] },
            guideSelected: {}, guidePick: {}, guidePending: [], rxGuideCodes: [],
            rxClient: '', guideProductCache: {}, guideRec: null, products: [], rxFrequent: [], clients: []
          };
          var __toasts = [];
          function showToast(m) { __toasts.push(String(m)); }
          function findClient() { return null; }
          var document = { querySelectorAll: function () { return []; }, getElementById: function () { return null; } };
        ''')
        c2.eval('function esc(s) { return String(s == null ? "" : s); }')
        if load(c2, ['rxCodeNorm_', 'rxCodeKey_', 'guideCacheProduct_', 'guideFindProduct_',
                     'guideCodesOfIngredient_', 'guidePickCodes_', 'guidePickCount_',
                     'guideBulkAddLabel_', 'guidePendingSet_', 'guidePendingCount_',
                     'guideSyncPickUI_', 'guideSyncPendingUI_', 'guideToggleIngredient', 'guideToggleProduct',
                     'guideAddSelected', 'renderGuidePicked'], '처방 셋팅 선택 담기'):
            check('073001620,073001480' in q12(c2.eval('guideCodesOfIngredient_(STATE.guideData.items[0])')),
                  '성분 체크가 제품 보험코드를 함께 기억하지 않습니다')
            c2.eval("guideToggleIngredient('k1', true);")
            check(int(c2.eval('guidePickCount_()')) == 2, '성분 체크로 2개 품목이 체크되지 않았습니다')
            check('(2)' in q12(c2.eval('guideBulkAddLabel_()')), '선택 항목 담기 버튼에 개수가 없습니다')
            c2.eval('guideAddSelected();')
            check(q12(c2.eval('STATE.guidePending.join(",")')) == '073001620,073001480',
                  '선택 항목 담기 결과가 다릅니다: %s' % q12(c2.eval('STATE.guidePending.join(",")')))
            check(int(c2.eval('STATE.rxGuideCodes.length')) == 2, '담은 품목이 처방전 유지목록에 없습니다')
            c2.eval("guideToggleIngredient('k1', false); guideToggleProduct('E300', true); guideAddSelected();")
            check(q12(c2.eval('STATE.guidePending.join(",")')) == '073001620,073001480,E300',
                  '두 번째 선택 담기가 합쳐지지 않았습니다: %s' % q12(c2.eval('STATE.guidePending.join(",")')))
            c2.eval('guideAddSelected();')
            check(int(c2.eval('STATE.guidePending.length')) == 3, '같은 품목이 중복으로 담겼습니다')

        # (C) 주사제 셋팅 — 체크한 품목을 한 번에 매출 등록으로
        c3 = quickjs.Context()
        load_ing_ctx(c3, js)
        c3.eval('''
          var STATE = {
            injData: { picks: [
              { 보험코드: 'A1', 품목명: '아다셀주', 규격: '1mL', 카테고리: '수액', 성분: '아다셀',
                급여구분: '급여', 약가: 10000, 수수료율: 40, 제약사: '한국코러스' },
              { 보험코드: 'A2', 품목명: '리도카인주', 규격: '2%', 카테고리: '통증', 성분: '리도카인',
                급여구분: '급여', 약가: 5000, 수수료율: 30, 제약사: '중외제약' },
              { 보험코드: 'A3', 품목명: '비타민C주', 규격: '10mL', 카테고리: '영양', 성분: '아스코르빈산',
                급여구분: '비급여', 약가: 8000, 수수료율: 50 }
            ], items: [] },
            injSelected: { A1: true, A2: true }, pendingOrderProducts: [], orderTab: 'inject',
            orderClientCode: '', guideProductCache: {}, products: [], clients: []
          };
          var __menus = [], __toasts = [];
          function showToast(m) { __toasts.push(String(m)); }
          function switchMenu(id) { __menus.push(String(id)); }
        ''')
        check(load_maker_ctx(c3, js), '앱 내장 제약사 목록을 실행 문맥에 넣지 못했습니다')
        c3.eval('function esc(s) { return String(s == null ? "" : s); }')
        if load(c3, ['rxCodeNorm_', 'rxCodeKey_', 'makerFromName_', 'makerOf_', 'injPickedProducts_',
                     'mergePendingOrderProducts_', 'injBulkOrderLabel_', 'injectSendSelectedToOrder'],
                '주사제 선택 매출'):
            check('(2)' in q12(c3.eval('injBulkOrderLabel_()')), '주사제 선택 매출 버튼에 개수가 없습니다')
            c3.eval('injectSendSelectedToOrder();')
            check(int(c3.eval('STATE.pendingOrderProducts.length')) == 2,
                  '선택 항목 매출 등록이 담은 품목을 모두 담지 않았습니다')
            check(q12(c3.eval('STATE.orderTab')) == 'entry', '매출 등록은 주문(매출) 등록 탭으로 가야 합니다')
            check(q12(c3.eval('__menus[__menus.length - 1]')) == 'order', '주사제 주문 메뉴로 이동하지 않았습니다')
            check(q12(c3.eval("STATE.pendingOrderProducts.map(function (r) { return r.제약사; }).join(',')")) == '한국코러스,중외제약',
                  '담은 품목에 실제 제조사가 없습니다')
            c3.eval('injectSendSelectedToOrder();')
            check(int(c3.eval('STATE.pendingOrderProducts.length')) == 2, '같은 품목이 중복으로 담겼습니다')

        # (D) 거래원장 — 회전일 표기
        c4 = quickjs.Context()
        load_ing_ctx(c4, js)
        c4.eval('var STATE = { ledgerTurnover: null };')
        c4.eval('function esc(s) { return String(s == null ? "" : s); }')
        if load(c4, ['fmtNum', 'ledgerTurnoverText_', 'ledgerTurnoverHtml_'], '거래원장 회전일'):
            c4.eval("""
              STATE.ledgerTurnover = { 거래처코드: 'S001', 회전일: 30, 경고여부: false, 회전일경고기준: 100 };
              var __d = { client: { 거래처코드: 'S001', 거래처명: '푸른정의원', 유통구분: '직납', 진료과: '내과', 담당자: '최충의' }, endingBalance: 1234567 };
            """)
            strip = q12(c4.eval('ledgerTurnoverHtml_(__d)'))
            check('회전일 30일' in strip, '거래원장 상단에 회전일이 없습니다: %s' % strip[:300])
            check('경고기준 100일' in strip, '거래원장 상단에 회전일 경고기준이 없습니다')
            check('1,234,567원' in strip, '거래원장 상단 기말잔액에 원 표기가 없습니다')
            check('미수 관리 필요' not in strip, '정상 거래처에 경고가 나옵니다')
            c4.eval("STATE.ledgerTurnover = { 회전일: 120, 경고여부: true, 회전일경고기준: 100 };")
            warn = q12(c4.eval('ledgerTurnoverHtml_(__d)'))
            check('⚠️' in warn and '미수 관리 필요' in warn, '회전일 경고 상태가 표시되지 않습니다')
            check('회전일 120일' in warn, '경고 회전일 숫자가 없습니다')
            c4.eval('STATE.ledgerTurnover = null;')
            none = q12(c4.eval('ledgerTurnoverHtml_(__d)'))
            check('회전일 확인 중' in none, '회전일을 못 받았을 때 안내가 없습니다')

        # (E) 출력물 — 원장님 안내용(수수료율 제외) · 처방전(수수료 포함)
        c5 = quickjs.Context()
        load_ing_ctx(c5, js)
        c5.eval('''
          var STATE = {
            settings: { 회사명: '수메디팜', 담당자명: '최충의', 담당자연락처: '010-2227-8668', 부가세율: '10' },
            guideData: { dept: '내과', items: [
              { 영문키: 'acetaminophen', 성분명: '아세트아미노펜', 우리제품: [
                { 보험코드: '073001620', 품목명: '베아셋정', 규격: '10정', 제약사: '대웅바이오', 약가: 1063, 수수료율: 54 } ] } ] },
            guideSelected: {}, guidePick: { '073001620': true }, guideRec: null, guideProductCache: {},
            injData: { picks: [
              { 보험코드: 'A1', 품목명: '아다셀주', 규격: '1mL', 카테고리: '수액', 성분: '아다셀',
                급여구분: '급여', 약가: 10000, 수수료율: 40, 제약사: '한국코러스' } ] },
            injSelected: {}, injProto: null, orderClientCode: '',
            rxClient: 'S001', rxMonth: '2026-11', rxDate: '2026-11-28',
            rxRows: [ { 품목명: '베아셋정', 보험코드: '073001620', 규격: '10정', 제약사: '대웅바이오',
                        약가: 1063, 수수료율: 54, 수량: 10 } ],
            rxSaved: null, products: [], clients: []
          };
          var __printed = '', __printCalls = 0;
          var document = { querySelectorAll: function () { return []; },
            getElementById: function () { return { set innerHTML(v) { __printed = v; } }; } };
          var window = { print: function () { __printCalls++; } };
          function showToast(m) {}
          function findClient(code) { return { 거래처코드: 'S001', 거래처명: '푸른정의원' }; }
        ''')
        check(load_maker_ctx(c5, js), '앱 내장 제약사 목록을 실행 문맥에 넣지 못했습니다')
        c5.eval('function esc(s) { return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/"/g, "&quot;"); }')
        check(m_kcd is not None, '추천 상병코드(KCD) 상수 블록을 찾지 못했습니다')
        if m_kcd:
            c5.eval(m_kcd.group(0))
        names5 = ['fmtNum', 'rxCodeNorm_', 'rxCodeKey_', 'makerFromName_', 'makerOf_', 'makerCellHtml_',
                  'guidePickCodes_', 'guidePickedList_', 'guideCacheProduct_', 'guideFindProduct_', 'printItemRows_',
                  'guidePrintRows_', 'injectPrintRows_', 'injPickedProducts_', 'rxPrintRows_',
                  'printStamp_', 'printDocHtml_', 'printArea_', 'printGuideSheet', 'printInjectSheet',
                  'printRxSheet',
                  'kcdFmt_', 'kcdLabel_', 'kcdOfKey_', 'kcdParseField_', 'kcdForItem_',
                  'kcdChipsHtml_', 'kcdBlockHtml_', 'kcdInlineHtml_', 'kcdPrintHtml_']
        if load(c5, names5, '출력물'):
            c5.eval('printGuideSheet();')
            ghtml = q12(c5.eval('__printed'))
            check('처방 셋팅 안내' in ghtml, '처방 셋팅 출력물 제목이 없습니다')
            check('수메디팜' in ghtml and '출력일시' in ghtml, '출력물에 수메디팜 헤더·출력일시가 없습니다')
            check('대웅바이오' in ghtml, '처방 셋팅 출력물에 제약사가 없습니다')
            check('1,063원' in ghtml, '처방 셋팅 출력물 약가에 원이 없습니다')
            check('수수료율' not in ghtml and '54%' not in ghtml, '원장님 안내용 출력물에 내부 수수료율이 들어갑니다')
            check('성분별 추천 상병코드' in ghtml, '처방 셋팅 출력물에 상병코드 표가 없습니다')
            check('KCD-9' in ghtml, '처방 셋팅 출력물에 KCD 출처가 없습니다')
            check(int(c5.eval('__printCalls')) >= 1, 'window.print() 가 호출되지 않았습니다')
            c5.eval('printInjectSheet();')
            ihtml = q12(c5.eval('__printed'))
            check('주사·수액 셋팅 안내' in ihtml, '주사제 셋팅 출력물 제목이 없습니다')
            check('한국코러스' in ihtml, '주사제 셋팅 출력물에 실제 제조사가 없습니다')
            check('수수료율' not in ihtml and '40%' not in ihtml, '주사제 안내용 출력물에 내부 수수료율이 들어갑니다')
            # v1.13 — 내부용: 수수료율·예상수수료 포함
            c5.eval("printRxSheet('internal');")
            rhtml = q12(c5.eval('__printed'))
            check('처방 내역' in rhtml and '푸른정의원' in rhtml, '처방전 내부용 출력물에 병원 정보가 없습니다')
            check('2026-11' in rhtml, '처방전 내부용 출력물에 기준월이 없습니다')
            check('10,630원' in rhtml, '입력한 수량이 내부용 출력물 처방금액에 반영되지 않았습니다')
            check('수수료율' in rhtml and '54%' in rhtml, '처방전 내부용 출력물에 수수료율이 없습니다')
            check('5,740원' in rhtml, '예상수수료(54%)가 내부용 출력물에 없습니다')
            check('대웅바이오' in rhtml, '처방전 내부용 출력물에 제약사가 없습니다')
            # v1.13 — 원장님용: 수수료율·예상수수료·요율등급 완전 제외
            c5.eval("printRxSheet('owner');")
            ohtml = q12(c5.eval('__printed'))
            check('처방 품목 내역서' in ohtml, '원장님용 출력물 제목(처방 품목 내역서)이 없습니다')
            check('푸른정의원' in ohtml and '2026-11' in ohtml and '2026-11-28' in ohtml,
                  '원장님용 출력물에 병원·기준월·처방일이 없습니다')
            check('수메디팜' in ohtml and '출력일시' in ohtml, '원장님용 출력물에 수메디팜 헤더·출력일시가 없습니다')
            check('베아셋정' in ohtml and '073001620' in ohtml and '대웅바이오' in ohtml,
                  '원장님용 출력물에 품목명·보험코드·제약사가 없습니다')
            check('1,063원' in ohtml and '10개' in ohtml and '10,630원' in ohtml,
                  '원장님용 출력물에 기준단가·수량·처방금액이 없습니다')
            check('합계 (1품목)' in ohtml and '10개' in ohtml, '원장님용 출력물 합계행(품목수·수량)이 없습니다')
            check('수수료' not in ohtml, '원장님용 출력물에 수수료 관련 문구가 남아 있습니다')
            check('54%' not in ohtml and '5,740원' not in ohtml, '원장님용 출력물에 수수료율·예상수수료가 들어갑니다')
            check('예상수수료' not in ohtml and '요율등급' not in ohtml, '원장님용 출력물에 내부 영업 수치가 들어갑니다')
        # (F) 처방 셋팅 · 주사제 셋팅 화면에 제약사·선택 담기 버튼이 실제로 그려지는지
        c6 = quickjs.Context()
        load_ing_ctx(c6, js)
        c6.eval('''
          var STATE = {
            guideData: { dept: '내과', stats: { 매칭성분: 1, 성분수: 1 }, items: [
              { 영문키: 'k1', 성분명: '아세트아미노펜', 처방포인트: '공복', 우리제품: [
                { 보험코드: '073001620', 품목명: '베아셋정', 규격: '10정', 제약사: '대웅바이오', 약가: 1063, 수수료율: 54 } ], 경구제수: 1, 주사제수: 0 }
            ] },
            guideSelected: {}, guidePick: {}, guideMode: 'maxrate', guideMaxMakers: 3,
            guideView: 'set', guideSub: '전체', guideCat: '', guideOpen: {},
            guideRec: null, guideDept: '내과', guideProductCache: {}, products: [], clients: [],
            injData: { mode: 'maxrate', summary: { 추천품목수: 1, 카테고리수: 1, 평균수수료율: 40, 수수료액합계: 4000, 평균약가: 10000, 후보수: 1, 급여수: 1, 비급여수: 0 },
                       picks: [ { 보험코드: 'A1', 품목명: '아다셀주', 규격: '1mL', 카테고리: '수액', 성분: '아다셀', 급여구분: '급여', 약가: 10000, 수수료율: 40, 수수료액: 4000, 제약사: '한국코러스' } ],
                       items: [], categories: [] },
            injSelected: {}, injProto: null, orderClientCode: ''
          };
          var __els = {};
          var document = {
            querySelectorAll: function () { return []; },
            getElementById: function (id) {
              if (!__els[id]) __els[id] = { _h: '', textContent: '', style: {}, set innerHTML(v) { this._h = v; }, get innerHTML() { return this._h; } };
              return __els[id];
            }
          };
          function esc(s) { return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;'); }
          function payTypeBadge(v) { return v ? '<span>' + v + '</span>' : ''; }
          /* v1.49 — 진료과 카테고리 화면 상수 */
          const GUIDE_INTERNAL_KEY = '내과·가정의학과';
          const GUIDE_INTERNAL_DEPTS = ['내과', '가정의학과'];
          const GUIDE_INTERNAL_CATS = [
            { key: '순환기', label: '순환기(고혈압·지질)' }, { key: '내분비', label: '내분비(당뇨·통풍)' },
            { key: '소화기', label: '소화기(위염·간담도)' }, { key: '비만·대사·피로', label: '비만·대사·피로' },
            { key: '전체', label: '전체' }
          ];
          const GUIDE_DEPT_ORDER = ['정형외과', '이비인후과', '피부과', '소아청소년과', '안과', '비뇨의학과',
            '산인과', '정신건강의학과', '신경과', '마취통증의학과', '치과'];
          const GUIDE_INTERNAL_GROUP_CAT = {};
          const GUIDE_INTERNAL_ING_CAT = {};
        ''')
        check(load_maker_ctx(c6, js), '앱 내장 제약사 목록을 실행 문맥에 넣지 못했습니다')
        if m_kcd:
            c6.eval(m_kcd.group(0))       # v1.50 — KCD 상수 블록
        names6 = ['fmtNum', 'rxCodeNorm_', 'rxCodeKey_', 'makerFromName_', 'makerOf_', 'makerCellHtml_',
                  'kcdFmt_', 'kcdLabel_', 'kcdOfKey_', 'kcdParseField_', 'kcdForItem_',
                  'kcdChipsHtml_', 'kcdBlockHtml_', 'kcdInlineHtml_',
                  'guideCodesOfIngredient_', 'guidePickCodes_', 'guidePickCount_', 'guideBulkAddLabel_',
                  'guidePendingSet_',
                  'guidePendingCount_', 'guideSendBtnLabel_', 'guideCacheProduct_', 'guideFindProduct_',
                  'guideRxTargetBadge_', 'renderGuideRecommend', 'renderGuideBody',
                  'guideInternalCatOf_', 'guideCollectItems_', 'guideVisibleItems_', 'guideSubChipsHtml_',
                  'guideViewTitle_', 'guideViewSub_', 'guideIngMeta_', 'guideIngSubline_',
                  'guideRankViewHtml_', 'guideRankDetailHtml_', 'guideProductRowHtml_', 'guideSetViewHtml_',
                  'injPickedProducts_', 'injBulkOrderLabel_', 'injWarnHtml_', 'injectPickTable_',
                  'productCostOf_', 'injProductCostOf_', 'costSlashHtml_',
                  'renderInjectRecommend']
        if load(c6, names6, '셋팅 화면'):
            c6.eval('renderGuideBody();')
            gbody = q12(c6.eval('__els["guide-body"].innerHTML'))
            check('data-guide-pick' in gbody, '처방 셋팅 표에 품목 체크박스가 없습니다')
            check('대웅바이오' in gbody, '처방 셋팅 표에 제약사가 없습니다: %s' % gbody[:400])
            check('💊 선택 항목 담기' in gbody, '처방 셋팅에 선택 항목 담기 버튼이 없습니다')
            check('🖨️ 원장님 안내용 출력 / PDF' in gbody, '처방 셋팅에 원장님 안내용 출력 버튼이 없습니다')
            # v1.49 — [순위] 탭: 성분 아코디언 한 줄 + 매칭 품목 수·최고 요율
            c6.eval("STATE.guideView = 'rank'; renderGuideBody();")
            rbody = q12(c6.eval('__els["guide-body"].innerHTML'))
            check('grank-row' in rbody and '순위' in rbody and '세팅 묶음' in rbody,
                  '처방 셋팅 순위 탭(성분 아코디언)이 그려지지 않습니다')
            check('품목 · 최고 54%' in rbody, '순위 줄에 매칭 품목 수·최고 요율이 없습니다: %s' % rbody[:300])
            c6.eval("STATE.guideView = 'set';")
            c6.eval('renderInjectRecommend();')
            ibody = q12(c6.eval('__els["inj-recommend"].innerHTML'))
            check('<th>제약사</th>' in ibody, '주사제 셋팅 표에 제약사 열이 없습니다')
            check('한국코러스' in ibody, '주사제 셋팅 표에 실제 제조사가 없습니다')
            check('페이서써플라이' in ibody, '주사제 셋팅 표에 취급 도매상 안내가 없습니다')
            check('🛒 선택 항목 매출 등록' in ibody, '주사제 셋팅에 선택 항목 매출 등록 버튼이 없습니다')
    except ImportError:
        print('(quickjs 없음 — v1.12 실행 검사 생략: pip install quickjs)')

    # 13) v1.16~v1.17 — 📢 공지사항 · 게시판 (한 화면 위아래: 위 공지 / 아래 소통 게시판, v1.17 게시물 목록 위 / 글쓰기 입력란 아래)
    check("id: 'board'" in js and 'renderBoardPage' in js and 'loadBoardModule' in js,
          '📢 공지사항 · 게시판 메뉴가 없습니다')
    check("label: '공지 · 게시판'" in js and "shortLabel: '공지'" in js,
          '메뉴 이름이 공지사항 · 게시판이 아닙니다')
    check("activeMenu: 'board'" in js, '로그인 후 첫 진입 화면이 공지사항이 아닙니다')
    check("STATE.activeMenu = 'board';" in js, '로그아웃 후 기본 메뉴가 공지사항이 아닙니다')
    check("icon: '📢'" in js, '공지사항 메뉴 아이콘이 없습니다')
    # v1.16 — 탭 전환 없이 한 화면 위아래
    check('boardTabBar_' not in js and 'switchBoardTab' not in js and 'boardTab:' not in js,
          '게시판에 공지/자유 탭 전환이 남아 있습니다(한 화면 위아래로 바뀌어야 함)')
    check('💬 자유 게시판' not in js, '아래 영역이 아직 자유 게시판 탭 이름입니다')
    check('💬 소통 · 특이사항 게시판' in js and '📌 공지사항' in js,
          '한 화면의 위 공지사항 · 아래 소통 · 특이사항 게시판 제목이 없습니다')
    for need in ['boardPageHtml_', 'boardNoticeCardHtml_', 'boardFreeCardHtml_', 'boardSectionHeadHtml_',
                 'boardToolbarHtml_', 'onBoardSearch', 'setBoardCategory', 'toggleBoardNoticeFold',
                 'toggleBoardNoticeMore', 'boardFiltered_', 'boardListHtml_', 'boardItemHtml_',
                 'boardComposerHtml_', 'focusBoardComposer', 'openBoardComposer', 'openBoardEdit',
                 'submitBoardPost', 'cancelBoardComposer', 'toggleBoardPin', 'boardDeletePost',
                 'toggleBoardPost', 'boardPreview_']:
        check(need in js, '공지사항·게시판에 %s 가 없습니다' % need)
    check("'미지급 사유'" in js and "'특별 수수료율'" in js and "'일반 공지'" in js,
          '공지사항 카테고리(미지급 사유·특별 수수료율·일반 공지)가 없습니다')
    check("BOARD_FREE_CATS = ['전체', '소통', '특이사항', '정보공유', '질문']" in js,
          '소통 게시판 말머리(소통·특이사항·정보공유·질문)가 없습니다')
    check('-search"' in js and '-list"' in js and "onBoardSearch(" in js,
          '위·아래 두 영역의 검색창·목록 자리가 없습니다')
    check('제목·내용·작성자 검색' in js, '게시판 검색 안내가 없습니다')
    check("runServer('boardList'" in js and "runServer('boardCreate'" in js and
          "runServer('boardUpdate'" in js and "runServer('boardDelete'" in js,
          '게시판 서버 호출이 빠졌습니다')
    check('공지 작성은 MASTER만' in js, 'STAFF 에게 공지 작성 불가 안내가 없습니다')
    check('boardDraft' in js and 'boardEditNo' in js, '게시판 작성/수정 상태가 없습니다')
    check('data-board-no' in js, '게시판 글 카드 식별자가 없습니다')
    # v1.37 — 좁은 화면에서 글 제목이 버튼에 눌리지 않게 (제목 전체 폭 · 버튼은 아래 줄)
    check('board-item-head' in js and 'board-item-title' in js and 'board-item-actions' in js,
          'v1.37 — 게시판 글 카드 머리 클래스(board-item-head/title/actions)가 없습니다')
    _item_fn = extract_fn(js, 'boardItemHtml_') or ''
    check('class="board-item-head"' in _item_fn and 'class="board-item-actions"' in _item_fn,
          'v1.37 — 글 카드가 머리·버튼 묶음 클래스를 쓰지 않습니다')
    check('style="display:flex;gap:8px;align-items:flex-start;justify-content:space-between;"' not in _item_fn,
          'v1.37 — 글 카드 머리에 예전 인라인 flex 가 남아 있습니다')
    _html37 = open(INDEX, encoding='utf-8').read()   # (앞에서 html 변수가 실행 결과로 바뀌어 있어 원본을 다시 읽습니다)
    check('.board-item-head { display: flex; gap: 8px;' in _html37 and
          '.board-item-actions { display: flex; gap: 4px; flex-shrink: 0;' in _html37,
          'v1.37 — 게시판 글 카드 머리 기본(가로) 스타일이 없습니다')
    _mq37 = re.search(r'@media \(max-width: 720px\) \{(.*?)\n   \}', _html37, re.S)
    check(bool(_mq37) and '.board-item-head { flex-direction: column' in _mq37.group(1),
          'v1.37 — 모바일에서 글 카드 머리가 위아래로 바뀌지 않습니다')
    if _mq37:
        _mq37b = _mq37.group(1)
        check('.board-item-title { display: block; }' in _mq37b,
              'v1.37 — 모바일에서 제목 줄이 가로 전체를 쓰지 않습니다')
        check('.board-item-actions { margin-top: 6px;' in _mq37b and 'justify-content: flex-start;' in _mq37b,
              'v1.37 — 모바일에서 액션 버튼이 제목 아래 줄로 내려가지 않습니다')
    check('data-board-section' in js and 'board-notice-list' in js and 'board-free-list' in js,
          '한 화면 두 영역(공지·소통)의 자리가 없습니다')
    # v1.17 — 소통 게시판 카드 안은 위에서부터 [게시물 목록] → [글쓰기 입력란]
    free_fn = extract_fn(js, 'boardFreeCardHtml_') or ''
    check(bool(free_fn) and 'board-free-list' in free_fn and 'boardComposerHtml_' in free_fn and
          free_fn.index('board-free-list') < free_fn.index('boardComposerHtml_'),
          '소통 게시판이 게시물 목록 → 글쓰기 입력란 순서가 아닙니다')
    check('title="아래 글쓰기 입력란으로"' in js or '아래 글쓰기 입력란으로' in js,
          '✏️ 새 글 버튼이 아래 글쓰기 입력란으로 안내하지 않습니다')
    check('아래 입력란에 첫 글을 남겨 보세요' in js,
          '글이 없을 때 아래 입력란 안내가 없습니다')
    check('BOARD_NOTICE_SHOW' in js and '＋ 공지 ' in js, '공지 영역 컴팩트 표시(더 보기)가 없습니다')
    # 메뉴가 실제로 가장 첫 번째인지
    first_menu = re.search(r"const APP_MENUS = \[\s*\{\s*\n\s*id: '([a-z]+)'", js)
    check(bool(first_menu) and first_menu.group(1) == 'board', 'APP_MENUS 첫 메뉴가 board 가 아닙니다')

    # 13-a) 화면을 실제로 그려 보기 — 한 화면에 위(공지) · 아래(소통)가 동시에, STAFF·MASTER 모두 글쓰기
    try:
        import quickjs

        def q13(v):
            return v.decode() if isinstance(v, bytes) else v

        names13 = ['boardSectionKind_', 'boardItems_', 'boardCatOf_', 'boardQueryOf_', 'boardOpenMap_',
                   'boardDraftOf_', 'boardFindItem_', 'boardErrorHtml_', 'boardPageHtml_',
                   'boardSectionHeadHtml_', 'boardNoticeCardHtml_', 'boardFreeCardHtml_',
                   'boardCatsOf_', 'boardCatCount_', 'boardToolbarHtml_', 'onBoardSearch',
                   'setBoardCategory', 'toggleBoardNoticeFold', 'toggleBoardNoticeMore',
                   'boardFiltered_', 'boardListHtml_', 'boardPreview_', 'boardItemHtml_',
                   'toggleBoardPost', 'boardComposerHtml_', 'focusBoardComposer',
                   'openBoardComposer', 'openBoardEdit', 'cancelBoardComposer', 'submitBoardPost',
                   'renderBoardList_',
                   # v1.45 — 첫 화면 '오늘 챙길 거래처' 카드 (boardPageHtml_ 가 부릅니다)
                   'todayCareCardHtml_', 'todayCareInnerHtml_', 'careBuild_', 'todayCareAction_', 'birthDday_']
        blocks13 = [extract_fn(js, n) for n in names13]
        missing13 = [n for n, b in zip(names13, blocks13) if b is None]
        check(not missing13, '게시판 렌더 함수를 추출하지 못했습니다: %s' % missing13)
        if not missing13:
            NOTICE_PINNED = {
                '번호': 3, '구분': '공지', '카테고리': '미지급 사유',
                '제목': '이엘파마 소액처 기준', '내용': '국제약품 소액처 정산 가능\n라온파마 직전 3개월',
                '작성자아이디': 'master', '작성자명': '마스터', '고정여부': 'Y',
                '작성일시': '2026-11-28 09:10:00', '수정일시': '',
                '수정가능': True, '삭제가능': True, '고정가능': True,
            }
            NOTICE_NEW = {
                '번호': 4, '구분': '공지', '카테고리': '특별 수수료율',
                '제목': '<b>2026.12 EDI</b> 캠페인', '내용': '371품목 추가 수수료',
                '작성자아이디': 'master', '작성자명': '마스터', '고정여부': 'N',
                '작성일시': '2026-11-28 09:07:00', '수정일시': '2026-11-28 09:30:00',
                '수정가능': True, '삭제가능': True, '고정가능': True,
            }
            NOTICE_OLD = {
                '번호': 1, '구분': '공지', '카테고리': '일반 공지', '제목': '게시판 사용 안내',
                '내용': '직원 모두 소통 게시판에 글을 남길 수 있습니다.', '작성자아이디': 'master',
                '작성자명': '마스터', '고정여부': 'N', '작성일시': '2026-11-27 09:00:00',
                '수정일시': '', '수정가능': True, '삭제가능': True, '고정가능': True,
            }
            FREE_MINE = {
                '번호': 5, '구분': '자유', '카테고리': '특이사항', '제목': '수아의원 단가 문의',
                '내용': '이번 달 단가 확인 부탁드립니다.', '작성자아이디': 'choi', '작성자명': '최충의',
                '고정여부': 'N', '작성일시': '2026-11-28 10:00:00', '수정일시': '',
                '수정가능': True, '삭제가능': True, '고정가능': False,
            }
            FREE_OTHER = {
                '번호': 2, '구분': '자유', '카테고리': '정보공유', '제목': '타사 단가표 공유',
                '내용': '받은 자료 올려 둡니다.', '작성자아이디': 'gii4', '작성자명': '정아름',
                '고정여부': 'N', '작성일시': '2026-11-27 15:00:00', '수정일시': '',
                '수정가능': False, '삭제가능': False, '고정가능': False,
            }

            def items_for(is_master, extra=()):
                out = []
                base = [FREE_OTHER, FREE_MINE, NOTICE_NEW, NOTICE_PINNED] + list(extra)
                for it in base:
                    r = dict(it)
                    if not is_master:
                        if r['구분'] == '공지':
                            r.update({'수정가능': False, '삭제가능': False, '고정가능': False})
                        elif r['작성자아이디'] != 'choi':
                            r.update({'수정가능': False, '삭제가능': False, '고정가능': False})
                    out.append(r)
                return out

            def build_ctx(is_master, items):
                c = quickjs.Context()
                load_ing_ctx(c, js)
                counts = {'공지': 0, '자유': 0}
                for it in items:
                    counts[it['구분']] = counts.get(it['구분'], 0) + 1
                c.eval("""
                var STATE = {
                  boardNoticeCat: '', boardNoticeQuery: '', boardNoticeOpen: {}, boardNoticeMore: false,
                  boardNoticeFolded: false, boardFreeCat: '', boardFreeQuery: '', boardFreeOpen: {},
                  boardDraft: null, boardEditNo: 0, boardSaving: false, boardError: '',
                  isMaster: %s, user: { 아이디: 'choi', 담당자명: '최충의' },
                  boardData: { items: %s, total: %d, counts: %s,
                               categories: { '공지': [{ 카테고리: '미지급 사유', 개수: 1 },
                                                      { 카테고리: '특별 수수료율', 개수: 1 }],
                                             '자유': [{ 카테고리: '특이사항', 개수: 1 }, { 카테고리: '정보공유', 개수: 1 }] },
                               isMaster: %s, me: { 아이디: 'choi', 담당자명: '최충의' } }
                };
                var __toasts = [], __els = {}, __calls = [], __renders = 0, __focus = [], __scroll = [];
                function showToast(m) { __toasts.push(String(m)); }
                function esc(s) { return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
                  .replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;'); }
                function fmtNum(n) { return String(Math.round(Number(n || 0))); }
                function renderActiveMenu() { __renders++; }
                function loadBoardModule() { __calls.push({ fn: 'loadBoardModule', args: [] }); }
                function runServer(fn, args) { __calls.push({ fn: fn, args: args }); return __RESULT[fn] || { success: true }; }
                var __RESULT = {};
                var window = { confirm: function () { return true; } };
                var document = { getElementById: function (id) {
                  if (!__els[id]) __els[id] = { _h: '', value: '',
                    focus: function (o) { __focus.push({ id: id, opts: o || null }); },
                    scrollIntoView: function (o) { __scroll.push({ id: id, opts: o || null }); },
                    set innerHTML(v) { this._h = v; }, get innerHTML() { return this._h; } };
                  return __els[id];
                } };
                """ % ('true' if is_master else 'false', json.dumps(items, ensure_ascii=False),
                       len(items), json.dumps(counts, ensure_ascii=False),
                       'true' if is_master else 'false'))
                c.eval("const BOARD_NOTICE_CATS = ['전체', '미지급 사유', '특별 수수료율', '일반 공지'];"
                       " const BOARD_FREE_CATS = ['전체', '소통', '특이사항', '정보공유', '질문'];"
                       " const BOARD_NOTICE_SHOW = 4; const BOARD_CONTENT_MAX = 45000;"
                       " const CARE_SHOW_ = 5; const CARE_UNPAID_DAYS_ = 30; const CARE_BIRTH_DAYS_ = 7;")
                for b in blocks13:
                    c.eval(b)
                return c

            def section_html(html, sec):
                """data-board-section="sec" 카드만 잘라 냅니다."""
                head = 'data-board-section="%s"' % sec
                if head not in html:
                    return ''
                rest = html.split(head, 1)[1]
                other = 'data-board-section="'
                return rest.split(other, 1)[0]

            # (A) MASTER — 한 화면에 위 공지 · 아래 소통 게시판이 동시에
            cm = build_ctx(True, items_for(True))
            page_m = q13(cm.eval('boardPageHtml_()'))
            check('data-board-section="notice"' in page_m and 'data-board-section="free"' in page_m,
                  '한 화면에 공지·소통 두 영역이 함께 그려지지 않았습니다')
            check(page_m.index('📌 공지사항') < page_m.index('💬 소통 · 특이사항 게시판'),
                  '공지사항이 소통 게시판보다 위에 있지 않습니다')
            check(page_m.count('data-board-no') == 4, '두 영역의 글이 한 화면에 다 그려지지 않았습니다')
            top = section_html(page_m, 'notice')
            bottom = section_html(page_m, 'free')
            check('data-board-no="3"' in top and 'data-board-no="4"' in top and 'data-board-no="5"' not in top,
                  '위 공지 영역에 공지만 그려지지 않았습니다')
            check('data-board-no="5"' in bottom and 'data-board-no="2"' in bottom and 'data-board-no="3"' not in bottom,
                  '아래 소통 영역에 소통 글만 그려지지 않았습니다')
            check('📌 공지사항' in top and '💬 소통 · 특이사항 게시판' in bottom,
                  '위아래 영역 제목이 없습니다')
            check(top.index('data-board-no="3"') < top.index('data-board-no="4"'), '고정 글이 맨 위가 아닙니다')
            for label in ['📌', '미지급 사유', '이엘파마 소액처 기준', '마스터', '2026-11-28 09:10',
                          '펼치기 ▼', '📌 해제', '✏️', '🗑️']:
                check(label in top, 'MASTER 공지 카드에 %s 가 없습니다' % label)
            check('수정 2026-11-28 09:30' in top, '수정일시가 표시되지 않습니다')
            check('&lt;b&gt;2026.12 EDI&lt;/b&gt;' in top, '제목이 이스케이프되지 않았습니다(XSS)')
            check('white-space:pre-wrap' not in top, '접힌 글의 본문 상자가 그대로 그려집니다')
            check('371품목 추가 수수료' in top, '미리보기 본문이 없습니다')
            check('공지 접기 ▲' in top, '공지 영역 접기 버튼이 없습니다')

            # 펼치기 — 본문 줄바꿈 유지
            cm.eval('toggleBoardPost(3);')
            page_open = q13(cm.eval('boardPageHtml_()'))
            check('라온파마 직전 3개월' in page_open, '펼쳐도 본문이 나오지 않습니다')
            check('white-space:pre-wrap' in page_open, '본문 줄바꿈 처리가 없습니다')
            check('접기 ▲' in section_html(page_open, 'notice'), '펼친 글의 접기 버튼이 없습니다')
            cm.eval('toggleBoardPost(3);')

            # (B) 위 공지 툴바 — 카테고리 칩·검색·MASTER 공지 쓰기
            bar_m = q13(cm.eval('boardToolbarHtml_("notice")'))
            for label in ['🔍 제목·내용·작성자 검색', '✏️ 공지 쓰기', '미지급 사유 1', '특별 수수료율 1',
                          '전체 2', '일반 공지 0']:
                check(label in bar_m, 'MASTER 공지 툴바에 %s 가 없습니다' % label)
            check('onclick="setBoardCategory(\'notice\', \'미지급 사유\')"' in bar_m, '카테고리 필터 버튼이 없습니다')
            check('id="board-notice-search"' in top, '위 공지 검색창이 없습니다')
            check('id="board-free-search"' in bottom, '아래 소통 게시판 검색창이 없습니다')

            # (C) 아래 소통 게시판 — 늘 열린 글쓰기 폼(MASTER) + 말머리 4종
            check('💬 소통 · 특이사항 남기기' in bottom, '아래 게시판 글쓰기 폼이 없습니다')
            for label in ['board-free-cat', 'board-free-title', 'board-free-content',
                          "submitBoardPost('free')", '소통', '특이사항', '정보공유', '질문']:
                check(label in bottom, '소통 게시판 글쓰기 폼에 %s 가 없습니다' % label)
            check('💾 저장' in bottom, '저장 버튼이 없습니다')
            bar_free = q13(cm.eval('boardToolbarHtml_("free")'))
            for label in ['🔍 제목·내용·작성자 검색', '특이사항 1', '정보공유 1', '전체 2']:
                check(label in bar_free, '소통 게시판 툴바에 %s 가 없습니다' % label)

            # (C-2) v1.17 — 화면 위에서부터 공지사항 → 게시물 목록 → 글쓰기 입력란
            check(page_m.index('data-board-section="free"') < page_m.index('board-free-list')
                  < page_m.index('board-free-composer'),
                  '소통 게시판이 게시물 목록 → 글쓰기 입력란 순서가 아닙니다')
            check(bottom.index('data-board-no="5"') < bottom.index('board-free-composer')
                  and bottom.index('💬 소통 · 특이사항 게시판') < bottom.index('board-free-list'),
                  '게시물이 글쓰기 입력란보다 위에 있지 않습니다')
            check(page_m.index('📌 공지사항') < page_m.index('💬 소통 · 특이사항 게시판')
                  < page_m.index('board-free-composer'),
                  '공지사항 → 게시물 → 글쓰기 입력란 순서가 아닙니다')
            check('아래 글쓰기 입력란으로' in bar_free, '✏️ 새 글 버튼이 아래 입력란으로 안내하지 않습니다')

            # ✏️ 새 글 — 아래 입력란으로 부드럽게 내려가 제목칸에 포커스
            cm.eval('__focus.length = 0; __scroll.length = 0; focusBoardComposer("free");')
            scrolls = json.loads(q13(cm.eval('JSON.stringify(__scroll)')))
            focuses = json.loads(q13(cm.eval('JSON.stringify(__focus)')))
            check(any(v['id'] == 'board-free-composer' and (v.get('opts') or {}).get('behavior') == 'smooth'
                      for v in scrolls),
                  '✏️ 새 글이 아래 글쓰기 입력란으로 부드럽게 내려가지 않습니다: %s' % scrolls)
            check(any(v['id'] == 'board-free-title' for v in focuses),
                  '✏️ 새 글이 글쓰기 제목칸에 포커스를 주지 않습니다: %s' % focuses)

            # ✏️ 수정 — 그 글을 아래 입력란으로 불러오고 역시 부드럽게 내려간다
            cm.eval('__focus.length = 0; __scroll.length = 0; openBoardEdit(5);')
            check(int(cm.eval('STATE.boardEditNo')) == 5, '✏️ 를 눌러도 수정 상태가 아닙니다')
            scrolls_e = json.loads(q13(cm.eval('JSON.stringify(__scroll)')))
            focuses_e = json.loads(q13(cm.eval('JSON.stringify(__focus)')))
            check(any(v['id'] == 'board-free-composer' for v in scrolls_e),
                  '✏️ 수정이 아래 글쓰기 입력란으로 내려가지 않습니다: %s' % scrolls_e)
            check(any(v['id'] == 'board-free-title' for v in focuses_e), '수정 시 제목칸 포커스가 없습니다')
            check('✏️ 글 수정 (#' in section_html(q13(cm.eval('boardPageHtml_()')), 'free'),
                  '수정 폼이 게시물 목록 아래에 그려지지 않았습니다')
            cm.eval('STATE.boardDraft = null; STATE.boardEditNo = 0;')

            # 검색·말머리 거르기 (두 영역이 서로 영향 없이)
            cm.eval("STATE.boardNoticeQuery = 'EDI';")
            top_q = section_html(q13(cm.eval('boardPageHtml_()')), 'notice')
            check(top_q.count('data-board-no') == 1 and 'data-board-no="4"' in top_q, '공지 검색이 동작하지 않습니다')
            free_q = section_html(q13(cm.eval('boardPageHtml_()')), 'free')
            check(free_q.count('data-board-no') == 2, '공지 검색이 소통 게시판까지 걸렀습니다')
            cm.eval("STATE.boardNoticeQuery = ''; STATE.boardNoticeCat = '미지급 사유';")
            check(section_html(q13(cm.eval('boardPageHtml_()')), 'notice').count('data-board-no') == 1,
                  '공지 카테고리 필터가 동작하지 않습니다')
            cm.eval("STATE.boardNoticeCat = '일반 공지';")
            check('조건에 맞는 글이 없습니다' in section_html(q13(cm.eval('boardPageHtml_()')), 'notice'),
                  '조건에 맞는 글이 없을 때 안내가 없습니다')
            cm.eval("STATE.boardNoticeCat = '';")
            cm.eval("STATE.boardFreeQuery = '정아름';")
            check(section_html(q13(cm.eval('boardPageHtml_()')), 'free').count('data-board-no') == 1,
                  '소통 게시판 작성자 검색이 동작하지 않습니다')
            cm.eval("STATE.boardFreeQuery = ''; STATE.boardFreeCat = '특이사항';")
            free_cat = section_html(q13(cm.eval('boardPageHtml_()')), 'free')
            check(free_cat.count('data-board-no') == 1 and 'data-board-no="5"' in free_cat,
                  '소통 게시판 말머리 필터가 동작하지 않습니다')
            cm.eval("STATE.boardFreeCat = '';")

            # (D) MASTER 공지 쓰기 — 위 영역에만 폼이 열리고, 접혀 있었으면 펴집니다
            cm.eval('STATE.boardNoticeFolded = true; openBoardComposer("notice");')
            page_c = q13(cm.eval('boardPageHtml_()'))
            top_c = section_html(page_c, 'notice')
            check('📌 공지 쓰기' in top_c, 'MASTER 공지 작성 폼이 없습니다')
            for label in ['board-notice-cat', 'board-notice-title', 'board-notice-content',
                          "submitBoardPost('notice')"]:
                check(label in top_c, '공지 작성 폼에 %s 가 없습니다' % label)
            check(cm.eval('STATE.boardNoticeFolded') is False or cm.eval('STATE.boardNoticeFolded') == 0,
                  '공지 쓰기를 열어도 접힌 공지 영역이 펴지지 않았습니다')
            check('value="일반 공지" selected' in top_c, '공지 기본 말머리가 일반 공지가 아닙니다')
            cm.eval("STATE.boardDraft = null; STATE.boardEditNo = 0;")

            # 접기/펼치기 — 접어도 아래 게시판은 그대로
            cm.eval('toggleBoardNoticeFold();')
            page_fold = q13(cm.eval('boardPageHtml_()'))
            top_fold = section_html(page_fold, 'notice')
            check('data-board-no' not in top_fold and '공지 펼치기 ▼' in top_fold, '공지 영역 접기가 동작하지 않습니다')
            check(section_html(page_fold, 'free').count('data-board-no') == 2, '공지를 접으면 아래 게시판도 사라집니다')
            cm.eval('toggleBoardNoticeFold();')
            check('data-board-no' in section_html(q13(cm.eval('boardPageHtml_()')), 'notice'),
                  '공지 영역 다시 펼치기가 동작하지 않습니다')

            # (E) STAFF — 아래 글쓰기 폼은 보이고, 위 공지 작성·수정·삭제는 없다
            cs = build_ctx(False, items_for(False))
            page_s = q13(cs.eval('boardPageHtml_()'))
            top_s = section_html(page_s, 'notice')
            bottom_s = section_html(page_s, 'free')
            check('data-board-section="notice"' in page_s and 'data-board-section="free"' in page_s,
                  'STAFF 화면에 두 영역이 함께 그려지지 않았습니다')
            check('💬 소통 · 특이사항 남기기' in bottom_s and 'board-free-title' in bottom_s,
                  'STAFF 에게 소통 게시판 글쓰기 폼이 보이지 않습니다')
            check("submitBoardPost('free')" in bottom_s, 'STAFF 소통 글 저장 버튼이 없습니다')
            check('🗑️' not in top_s and '📌 해제' not in top_s and '✏️' not in top_s,
                  'STAFF 공지 카드에 관리 버튼이 보입니다')
            bar_s = q13(cs.eval('boardToolbarHtml_("notice")'))
            check('공지 작성은 MASTER만' in bar_s and '✏️ 공지 쓰기' not in bar_s,
                  'STAFF 에게 공지 작성 버튼이 보입니다')
            cs.eval('openBoardComposer("notice");')
            check(q13(cs.eval('__toasts[__toasts.length - 1]')).find('MASTER') != -1,
                  'STAFF 가 공지를 쓰려 하면 안내가 없습니다')
            check(cs.eval('STATE.boardDraft === null'), 'STAFF 인데 공지 작성 폼이 열렸습니다')
            check('📌 공지 쓰기' not in q13(cs.eval('boardPageHtml_()')), 'STAFF 화면에 공지 작성 폼이 그려졌습니다')

            # STAFF — 소통 글: 내 글만 수정·삭제
            card_mine = bottom_s.split('data-board-no="5"')[1].split('data-board-no=')[0]
            check('✏️' in card_mine and '🗑️' in card_mine, '내 소통 글에 수정·삭제 버튼이 없습니다')
            card_other = bottom_s.split('data-board-no="2"')[1]
            check('✏️' not in card_other and '🗑️' not in card_other, '남의 소통 글에 수정·삭제 버튼이 보입니다')

            # STAFF — 소통 글 저장은 그대로 boardCreate(자유)
            cs.eval("openBoardComposer('free');")
            check(q13(cs.eval('STATE.boardDraft.구분')) == '자유', '소통 게시판 작성 구분이 자유가 아닙니다')
            check(q13(cs.eval('STATE.boardDraft.카테고리')) == '소통', '소통 게시판 기본 말머리가 소통이 아닙니다')
            cs.eval("document.getElementById('board-free-title'); document.getElementById('board-free-content');"
                    " document.getElementById('board-free-cat');"
                    " __els['board-free-title'].value = '오후 방문 결과'; __els['board-free-content'].value = '수아의원 방문 완료'; "
                    "__els['board-free-cat'].value = '특이사항';")
            cs.eval("submitBoardPost('free');")
            for _ in range(40):
                try:
                    if not cs.execute_pending_job():
                        break
                except Exception:  # noqa: BLE001
                    break
            calls_s = json.loads(q13(cs.eval('JSON.stringify(__calls)')))
            creates = [c for c in calls_s if c['fn'] == 'boardCreate']
            check(len(creates) == 1, 'STAFF 소통 글 저장이 서버로 가지 않았습니다: %s' % calls_s)
            if creates:
                arg = creates[0]['args'][0]
                check(arg['구분'] == '자유' and arg['카테고리'] == '특이사항',
                      '소통 글 저장 값이 다릅니다: %s' % arg)
                check(arg['제목'] == '오후 방문 결과' and arg['내용'] == '수아의원 방문 완료',
                      '소통 글 제목·내용이 서버로 전달되지 않았습니다: %s' % arg)
            check(q13(cs.eval('__toasts[__toasts.length - 1]')) == '올렸습니다.', '소통 글 저장 안내가 없습니다')

            # (F) 공지가 많으면 위 영역은 컴팩트하게, 더 보기로 펼침
            extra = []
            for k in range(5):
                extra.append({'번호': 10 + k, '구분': '공지', '카테고리': '일반 공지',
                              '제목': '공지 %d' % (k + 1), '내용': '내용 %d' % (k + 1),
                              '작성자아이디': 'master', '작성자명': '마스터', '고정여부': 'N',
                              '작성일시': '2026-11-27 09:%02d:00' % (10 + k), '수정일시': '',
                              '수정가능': True, '삭제가능': True, '고정가능': True})
            c_many = build_ctx(True, items_for(True, extra))
            many_top = section_html(q13(c_many.eval('boardPageHtml_()')), 'notice')
            check(many_top.count('data-board-no') == 4, '공지 영역이 기본 4건으로 접히지 않았습니다')
            check('＋ 공지 3건 더 보기' in many_top, '공지 더 보기 버튼이 없습니다')
            c_many.eval('toggleBoardNoticeMore();')
            many_all = section_html(q13(c_many.eval('boardPageHtml_()')), 'notice')
            check(many_all.count('data-board-no') == 7, '공지 더 보기가 동작하지 않습니다')
            check('공지 접기 ▲' in many_all, '공지 더 보기 접기가 없습니다')

            # (G) 서버 오류(재배포 전) 안내 · 불러오는 중
            c = build_ctx(True, items_for(True))
            c.eval("STATE.boardError = 'SERVER_HINT'; STATE.boardData = null;")
            err_html = q13(c.eval('boardPageHtml_()'))
            check('SERVER_HINT' in err_html and '불러오는 중' in err_html,
                  '게시판 서버 오류 안내가 없습니다')
            check('data-board-section="free"' in err_html, '오류가 나도 아래 소통 게시판 자리가 없습니다')
    except ImportError:
        print('(quickjs 없음 — 공지사항·게시판 실행 검사 생략: pip install quickjs)')

    # 14) v1.14 — 처방 셋팅 성분 검색 (여러 제약사 품목 비교·선택)
    check('guide-ing-q' in js and 'onGuideIngQuery' in js, '처방 셋팅에 성분 검색창이 없습니다')
    check('guideIngSearchCardHtml_' in js and '🔎 성분 · 제약사 검색' in js,
          '처방 셋팅 성분 검색 카드가 없습니다')
    check("runServer('searchGuideIngredients'" in js, '성분 검색 서버 호출이 없습니다')
    for need in ['loadGuideIngSearch', 'guideIngResultHtml_', 'guideIngGroupHtml_',
                 'toggleGuideIngGroup', 'guideIngSelectAll', 'guideOpenIngredient',
                 'clearGuideIngSearch', 'renderGuideIngResult']:
        check(need in js, '성분 검색에 %s 가 없습니다' % need)
    check("+' 외 ' + (it.경구제수 - 3) + ' 보기" in js or "외 ' + (it.경구제수 - 3) + ' 보기" in js,
          '성분 줄의 [외 N 보기] 버튼이 없습니다')
    check('guideOpenIngredient' in js and '성분키: key' in js, '성분키로 펼치는 요청이 없습니다')
    check('data-guide-pick' in js and 'guideToggleProduct' in js, '검색 품목 체크가 선택 담기에 연결되지 않습니다')
    check('guide-ing-bulk-add' in js, '검색 결과에서 바로 담는 버튼이 없습니다')
    check('최고 ' in js and '최저 ' in js, '성분별 수수료율·약가 요약이 없습니다')
    if os.path.exists(CODEGS):
        check(re.search(r'searchGuideIngredients\s*:\s*searchGuideIngredients',
                        open(CODEGS, encoding='utf-8').read()) is not None,
              'Code.gs apiFunctions_ 에 searchGuideIngredients 가 없습니다')

    # 14-a) 성분 검색 화면·선택 담기 실행 검사
    try:
        import quickjs

        def q14(v):
            return v.decode() if isinstance(v, bytes) else v

        names14 = ['guideIngGroupKey_', 'guideIngGroupHtml_', 'guideIngResultHtml_', 'renderGuideIngResult',
                   'toggleGuideIngGroup', 'guideIngSelectAll', 'onGuideIngQuery', 'clearGuideIngSearch',
                   'guideOpenIngredient', 'loadGuideIngSearch', 'guideIngSearchCardHtml_',
                   'rxCodeNorm_', 'rxCodeKey_', 'guideCacheProduct_', 'guideFindProduct_',
                   'guidePickCodes_', 'guidePickCount_', 'guideBulkAddLabel_', 'guidePendingSet_',
                   'guidePendingCount_', 'guideSendBtnLabel_', 'guideToggleProduct', 'guideAddSelected',
                   'guideSyncPickUI_', 'guideSyncPendingUI_', 'guideAddItem', 'guidePrintRows_',
                   'printItemRows_', 'makerOf_', 'makerFromName_', 'guideCodesOfIngredient_',
                   'guideIngItemsTableHtml_',
                   'renderGuidePicked', 'guidePickedList_', 'guidePickedRow_', 'guidePickedCardHtml_',
                   'kcdFmt_', 'kcdLabel_', 'kcdOfKey_', 'kcdForSearch_', 'kcdChipsHtml_', 'kcdInlineHtml_',
                   'kcdForKey_', 'kcdBlockHtml_', 'kcdNormName_', 'kcdKoIndex_', 'kcdKeyOfProduct_',
                   'kcdForProduct_', 'kcdProductLineHtml_', 'kcdRememberProducts_']
        blocks14 = [extract_fn(js, n) for n in names14]
        missing14 = [n for n, b in zip(names14, blocks14) if b is None]
        check(not missing14, '성분 검색 함수를 추출하지 못했습니다: %s' % missing14)
        if not missing14:
            def drain(c, limit=40):
                for _ in range(limit):
                    try:
                        if not c.execute_pending_job():
                            break
                    except Exception:  # noqa: BLE001
                        break

            def new_ctx():
                c = quickjs.Context()
                load_ing_ctx(c, js)
                c.eval("""
                var STATE = {
                  guideIngQ: '', guideIngKey: '', guideIngData: null, guideIngOpen: {},
                  guideIngLoading: false, guidePick: {}, guidePending: [], rxGuideCodes: [],
                  rxClient: '', guideProductCache: {}, guideData: null, guideRec: null,
                  guideDept: '', guideSelected: {}, products: [], clients: [],
                  guideMaxMakers: 3, guideMode: 'maxrate'
                };
                var __toasts = [], __els = {}, __calls = [];
                function showToast(m) { __toasts.push(String(m)); }
                function esc(s) { return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
                  .replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;'); }
                function fmtNum(n) { return String(Math.round(Number(n || 0))).replace(/\\B(?=(\\d{3})+(?!\\d))/g, ','); }
                function findClient(code) { return code ? { 거래처코드: code, 거래처명: '푸른정의원' } : null; }
                function renderActiveMenu() {}
                function switchMenu() {}
                function v14ErrorText_(e) { return String((e && e.message) || e); }
                var document = { querySelectorAll: function () { return []; },
                  getElementById: function (id) {
                    if (!__els[id]) __els[id] = { _h: '', value: '', focus: function () {},
                      scrollIntoView: function () {},
                      set innerHTML(v) { this._h = v; }, get innerHTML() { return this._h; } };
                    return __els[id];
                  } };
                function runServer(fn, args) { __calls.push({ fn: fn, args: args }); return __RESULT[fn]; }
                function noticeAlertBadgeHtml_() { return ''; }   // v1.34 — 삭감·고시 배지는 별도 검사에서 확인
                var __RESULT = {};
                """)
                check(load_maker_ctx(c, js), '앱 내장 제약사 목록을 실행 문맥에 넣지 못했습니다')
                if m_kcd:
                    c.eval(m_kcd.group(0))    # v1.50 — KCD 상수 블록
                c.eval('var KCD_KO_INDEX_ = null; var KCD_PROD_CACHE_ = {};')
                for b in blocks14:
                    c.eval(b)
                return c

            ATOR = {
                '성분키': 'atorvastatin', '성분명': '아토르바스타틴', '분류': '고지혈증치료제',
                '품목수': 3, '제약사수': 3, '최고수수료율': 57, '최저약가': 345, '잘림': False,
                'items': [
                    {'표': '경구', '보험코드': '621804250', '품목명': '아토브정10/10mg', '규격': '10정',
                     '제약사': '한국파비스제약', '약가': 1254, '수수료율': 57, '급여구분': '급여', '성분': '아토르바스타틴'},
                    {'표': '경구', '보험코드': '640902490', '품목명': '아토타틴정10mg', '규격': '10정',
                     '제약사': '(주)일화', '약가': 1971, '수수료율': 34, '급여구분': '급여', '성분': '아토르바스타틴'},
                    {'표': '경구', '보험코드': '628800340', '품목명': '휴스타정10mg', '규격': '10정',
                     '제약사': '휴비스트제약', '약가': 345, '수수료율': 42, '급여구분': '급여', '성분': '아토르바스타틴'},
                ],
            }
            ROSU = {
                '성분키': 'rosuvastatin', '성분명': '로수바스타틴', '분류': '고지혈증치료제',
                '품목수': 1, '제약사수': 1, '최고수수료율': 40, '최저약가': 500, '잘림': False,
                'items': [
                    {'표': '경구', '보험코드': '641601230', '품목명': '로수정10mg', '규격': '10정',
                     '제약사': '한화제약㈜', '약가': 500, '수수료율': 40, '급여구분': '급여', '성분': '로수바스타틴'},
                ],
            }

            # (A) 성분 하나 = 여러 제약사 품목 표
            c = new_ctx()
            c.eval('STATE.guideIngData = %s; STATE.guideIngOpen = { atorvastatin: true, rosuvastatin: false };'
                   % json.dumps({'q': '아토르', 'total성분': 2, 'total품목': 4, 'shown성분': 2,
                                 'groups': [ATOR, ROSU]}, ensure_ascii=False))
            html = q14(c.eval('guideIngResultHtml_()'))
            check('성분 2개 · 품목 4개' in html, '성분·품목 합계가 없습니다: %s' % html[:200])
            check('💊 아토르바스타틴' in html and '제약사 3곳 · 3품목' in html,
                  '성분 헤더(제약사 수·품목 수)가 없습니다')
            check('최고 57%' in html and '최저 345원' in html, '성분별 요약(최고 요율·최저 약가)이 없습니다')
            for label in ['한국파비스제약', '(주)일화', '휴비스트제약', '아토브정10/10mg', '621804250',
                          '1,254원', '57%', '+ 담기', 'data-guide-pick']:
                check(label in html, '성분 표에 %s 가 없습니다' % label)
            check(html.count('data-guide-pick') == 3, '펼친 성분의 품목만 그려지지 않았습니다')
            check('로수정10mg' not in html, '접힌 성분의 품목이 그려졌습니다')
            check('외 ' in js, '외 N 표기가 없습니다')

            # (B) 접기/펼치기
            c.eval("toggleGuideIngGroup('atorvastatin');")
            folded = q14(c.eval('__els["guide-ing-result"].innerHTML'))
            check('아토브정10/10mg' not in folded and '펼치기 ▼' in folded, '성분 접기가 동작하지 않습니다')
            c.eval("toggleGuideIngGroup('atorvastatin');")
            check('아토브정10/10mg' in q14(c.eval('__els["guide-ing-result"].innerHTML')),
                  '다시 펼치기가 동작하지 않습니다')

            # (C) 체크 → 선택 담기 → 담은 목록·처방전 유지목록
            c.eval("guideToggleProduct('621804250', true);")
            check(int(c.eval('guidePickCount_()')) == 1, '품목 체크가 선택 담기에 반영되지 않습니다')
            check('(1)' in q14(c.eval('guideBulkAddLabel_()')), '담기 버튼 개수가 없습니다')
            c.eval('guideIngSelectAll(true);')
            check(int(c.eval('guidePickCount_()')) == 4, '결과 전체 체크가 동작하지 않습니다')
            c.eval("STATE.rxClient = 'S001'; guideAddSelected();")
            check(int(c.eval('STATE.guidePending.length')) == 4, '선택 항목이 담기지 않았습니다')
            check(int(c.eval('STATE.rxGuideCodes.length')) == 4, '처방전 유지목록에 들어가지 않았습니다')
            toast = q14(c.eval('__toasts[__toasts.length - 1]'))
            check('4개 품목을 담았습니다' in toast, '담기 안내가 없습니다: %s' % toast)
            check('푸른정의원' in toast, '담을 병원 안내가 없습니다')
            c.eval('guideIngSelectAll(false);')
            check(int(c.eval('guidePickCount_()')) == 0, '체크 해제가 동작하지 않습니다')

            # (D) 검색 결과에서 고른 품목이 원장님 안내용 출력 대상에 들어간다
            c.eval("STATE.guideIngData.groups.forEach(function (g) { (g.items || []).forEach(guideCacheProduct_); });")
            c.eval("STATE.guidePending = []; STATE.rxGuideCodes = [];")   # v1.21 — 담은 목록이 비었을 때의 출력 대상
            c.eval("guideToggleProduct('640902490', true);")
            rows = json.loads(q14(c.eval('JSON.stringify(guidePrintRows_())')))
            check(len(rows) == 1 and rows[0]['보험코드'] == '640902490',
                  '검색에서 고른 품목이 출력 대상이 아닙니다: %s' % rows)
            check(rows[0]['제약사'] == '(주)일화', '출력물 제약사가 다릅니다: %s' % rows[0]['제약사'])
            check(rows[0]['성분'] == '아토르바스타틴', '출력물 성분이 다릅니다: %s' % rows[0]['성분'])

            # (E) 검색어 입력 → 서버 검색 호출 (입력란 값은 그대로 유지)
            c2 = new_ctx()
            c2.eval("__RESULT['searchGuideIngredients'] = %s;"
                    % json.dumps({'q': '아토르', '성분키': '', 'total성분': 1, 'total품목': 3,
                                  'shown성분': 1, 'groups': [ATOR]}, ensure_ascii=False))
            c2.eval("STATE.guideIngQ = '아토르'; loadGuideIngSearch();")
            drain(c2)
            calls = json.loads(q14(c2.eval('JSON.stringify(__calls)')))
            check(len(calls) == 1 and calls[0]['fn'] == 'searchGuideIngredients',
                  '성분 검색 서버 호출이 없습니다: %s' % calls)
            check(calls[0]['args'][0]['q'] == '아토르' and calls[0]['args'][0]['성분키'] == '',
                  '검색어가 서버로 전달되지 않았습니다: %s' % calls[0]['args'][0])
            check(int(c2.eval('STATE.guideIngData.total성분')) == 1, '검색 결과가 저장되지 않았습니다')
            check(int(c2.eval('Object.keys(STATE.guideProductCache).length')) == 3,
                  '검색 품목이 캐시되지 않았습니다')
            check('로수' not in q14(c2.eval('STATE.guideIngQ')), '검색어가 바뀌었습니다')
            check(int(c2.eval('STATE.guideIngOpen.atorvastatin ? 1 : 0')) == 1,
                  '검색 결과 성분이 자동으로 펼쳐지지 않았습니다')

            # (F) 성분 줄 '외 N 보기' → 성분키로 그 성분 전체 조회
            c3 = new_ctx()
            c3.eval("__RESULT['searchGuideIngredients'] = %s;"
                    % json.dumps({'q': '', '성분키': 'atorvastatin', 'total성분': 1, 'total품목': 3,
                                  'shown성분': 1, 'groups': [ATOR]}, ensure_ascii=False))
            c3.eval("guideOpenIngredient('atorvastatin', '아토르바스타틴');")
            drain(c3)
            calls3 = json.loads(q14(c3.eval('JSON.stringify(__calls)')))
            check(calls3[0]['args'][0]['성분키'] == 'atorvastatin' and calls3[0]['args'][0]['q'] == '',
                  '성분키 조회가 아닙니다: %s' % calls3[0]['args'][0])
            check(q14(c3.eval('STATE.guideIngQ')) == '아토르바스타틴', '검색창에 성분명이 안 들어갔습니다')
            check(q14(c3.eval('__els["guide-ing-q"].value')) == '아토르바스타틴',
                  '검색창 입력칸이 갱신되지 않았습니다')
            check(int(c3.eval('STATE.guideIngOpen.atorvastatin ? 1 : 0')) == 1, '성분이 펼쳐지지 않았습니다')

            # (G) 지우기·빈 검색어
            c3.eval('clearGuideIngSearch();')
            check(q14(c3.eval('STATE.guideIngQ')) == '' and c3.eval('STATE.guideIngData === null'),
                  '지우기가 동작하지 않습니다')
            hint = q14(c3.eval('guideIngResultHtml_()'))
            check('로수바스타틴' in hint and '💊 선택 항목 담기' in hint, '검색 안내 문구가 없습니다')
            c4 = new_ctx()
            c4.eval("STATE.guideIngData = { q: '없는약', groups: [], total성분: 0, total품목: 0 };")
            empty = q14(c4.eval('guideIngResultHtml_()'))
            check('맞는 경구제가 없습니다' in empty, '검색 결과 없음 안내가 없습니다')
    except ImportError:
        print('(quickjs 없음 — 성분 검색 실행 검사 생략: pip install quickjs)')

    # 15) v1.20 — 👀 비회원 맛보기 (메뉴 미리보기: 들어가기는 되고 기능은 잠금)
    doc15 = open(INDEX, encoding='utf-8').read()   # 앞선 실행 검사에서 html 이 조각으로 바뀌었을 수 있어 다시 읽습니다
    check('id="guest-btn"' in doc15 and 'enterGuestPreview()' in doc15,
          '로그인 화면에 👀 비회원 맛보기 버튼이 없습니다')
    check('👀 비회원 맛보기 (메뉴 미리보기)' in doc15,
          '비회원 맛보기 버튼 이름이 다릅니다')
    check('guestMode: false' in js, 'STATE.guestMode 가 없습니다')
    check("const GUEST_DEPT = '내과'" in js and 'GUEST_INTERNAL_RX_' in js,
          '비회원 공개 자료(내과)가 없습니다')
    check('내과 다처방 순위와 메뉴 구성을 둘러볼 수 있습니다' in js, '비회원 모드 안내 문구가 없습니다')
    check('🔒 승인된 회원 전용 기능입니다' in js, '잠긴 메뉴 안내 문구가 없습니다')
    check('🔒 비회원 미리보기 화면 — 실제 데이터·수수료율·입력·검색·저장 기능은 회원 가입 승인 후 이용 가능합니다' in js,
          '미리보기 상단 배너 문구가 요청과 다릅니다')
    check('🔒 회원 가입 승인 후 이용 가능합니다' in js, '미리보기 잠금 안내 문구가 없습니다')
    for need in ['enterGuestPreview', 'exitGuestPreview', 'renderGuestPreview',
                 'guestBannerHtml_', 'guestRankHtml_', 'guestNavHtml_',
                 'guestLockedNotice', 'guestGroups_', 'setGuestUi_',
                 'guestPreviewBannerHtml_', 'guestPreviewLocked', 'guestPreviewPageHtml_',
                 'guestPreviewBody_', 'renderGuestMenuPage', 'gpCard_']:
        check('function %s' % need in js, '비회원 맛보기에 %s 가 없습니다' % need)

    # 15-0) 메뉴마다 미리보기 분기가 있는지 (MASTER 전용은 잠금)
    menu_block = js[js.index('const APP_MENUS = ['):]
    menu_block = menu_block[:menu_block.index('\n   ];')]
    menu_entries = re.findall(r"\{\s*\n\s*id: '([a-z]+)',(.*?)\n     \}", menu_block, re.S)
    preview_body = extract_fn(js, 'guestPreviewBody_') or ''
    check(len(menu_entries) >= 11, 'APP_MENUS 를 읽지 못했습니다: %d' % len(menu_entries))
    for mid, entry in menu_entries:
        if 'masterOnly: true' in entry:
            continue
        check("menuId === '%s'" % mid in preview_body,
              '%s 메뉴의 비회원 미리보기 화면이 없습니다' % mid)

    # 15-a) 서버 호출 차단 · 잠긴 메뉴 차단이 함수 맨 앞에 있는지
    run_block = extract_fn(js, 'runServer') or ''
    check('STATE.guestMode' in run_block[:400] and 'Promise.reject' in run_block[:500],
          'runServer 에 비회원 모드 서버 호출 차단이 없습니다')
    switch_block = extract_fn(js, 'switchMenuCore_') or ''
    check('STATE.guestMode' in switch_block[:400] and switch_block.find('STATE.guestMode') < switch_block.find('menuById_'),
          'switchMenu 에 비회원 모드 분기가 없습니다')
    check('renderGuestMenuPage(guestMenu.id)' in switch_block,
          'switchMenu 가 비회원 모드에서 메뉴 미리보기를 열지 않습니다')
    check("!canUseMenu(guestMenu)" in switch_block,
          'switchMenu 가 비회원 모드에서 MASTER 전용 메뉴를 막지 않습니다')
    active_block = extract_fn(js, 'renderActiveMenu') or ''
    check('STATE.guestMode' in active_block and 'renderGuestPreview' in active_block,
          'renderActiveMenu 에 비회원 모드 차단이 없습니다')
    check('if (STATE.guestMode) return;' in (extract_fn(js, 'renderBirthdayBanner') or ''),
          '비회원 모드에서 생일 배너가 막히지 않았습니다')
    check('STATE.guestMode) { guestLockedNotice(); return; }' in (extract_fn(js, 'refreshBootstrap') or ''),
          '비회원 모드에서 데이터 새로고침이 막히지 않았습니다')
    check('STATE.guestMode = false;' in (extract_fn(js, 'clearLocalSession') or ''),
          '로그아웃·복귀 시 비회원 모드가 초기화되지 않습니다')

    # 15-b) 공개 자료는 내과 25성분 · 질환군/순위/성분명/대표제품만 (시트 사본과 대조)
    guest_m = re.search(r'/\* GUEST_RX_START \*/(.*?)/\* GUEST_RX_END \*/', js, re.S)
    check(bool(guest_m), '비회원 공개 자료 블록 표시가 없습니다')
    rows_js = []
    gblock = guest_m.group(1) if guest_m else ''
    if gblock:
        rows_js = re.findall(
            r"\{ 질환군: '([^']*)', 순위: (\d+), 성분명: '([^']*)', 대표제품: '([^']*)' \}", gblock)
        check(len(rows_js) == 25, '비회원 내과 성분 건수가 25건이 아닙니다: %d' % len(rows_js))
        for bad in ['수수료', '우리제품', '기준단가', '시장가', '처방포인트', '보험코드']:
            check(bad not in gblock, '비회원 공개 자료에 %s 가 들어 있습니다' % bad)
        try:
            import json as _json
            fx = _json.load(open(os.path.join(HERE, 'fixtures', 'sheets.json'), encoding='utf-8'))
            fx_rows = [[str(r[1]).strip(), str(r[2]).strip(), str(r[3]).strip(), str(r[5]).strip()]
                       for r in fx['진료과성분'][1:] if r and r[0] == '내과']
            js_rows = [[a.strip(), b.strip(), c.strip(), d.strip()] for a, b, c, d in rows_js]
            check(js_rows == fx_rows, '비회원 내과 성분이 시트(진료과성분)와 다릅니다')
        except (KeyError, ValueError, OSError) as e:  # noqa: BLE001
            check(False, '비회원 공개 자료를 시트 사본과 대조하지 못했습니다: %s' % e)

    # 15-c) 화면·메뉴 실행 검사 (QuickJS)
    try:
        import quickjs
        import json as _json

        def q15(v):
            return v.decode() if isinstance(v, bytes) else v

        def gp_open_controls(h):
            """미리보기 HTML 안에서 잠기지 않은 입력칸·버튼 (배너 🔑 로그인 버튼만 허용)."""
            bad = []
            for m in re.finditer(r'<(input|select|textarea)\b([^>]*)>', h):
                if 'disabled' not in m.group(2):
                    bad.append(m.group(0))
            for m in re.finditer(r'<button\b([^>]*)>', h):
                attrs = m.group(1)
                if 'disabled' in attrs:
                    continue
                if 'onclick="exitGuestPreview()"' in attrs:
                    continue
                if 'gt-pill' in attrs or 'gt-sub' in attrs:      # v1.47 대분류·중분류 이동 버튼
                    continue
                bad.append('<button' + attrs + '>')
            return bad

        guest_notice = ''
        nm = re.search(r"const GUEST_NOTICE = '([^']*)';", js)
        if nm:
            guest_notice = nm.group(1)
        guest_rows = [{'질환군': a, '순위': int(b), '성분명': c, '대표제품': d}
                      for a, b, c, d in rows_js]

        names15 = ['guestGroups_', 'guestBannerHtml_', 'guestRankHtml_', 'guestNavHtml_',
                   'guestLockedNotice', 'renderGuestPreview', 'setGuestUi_',
                   'enterGuestPreview', 'exitGuestPreview', 'clearLocalSession',
                   'buildNavMenus', 'canUseMenu', 'switchMenu', 'switchMenuCore_',
                   'syncHistoryToMenu_', 'removeStoredSession', 'renderActiveMenu', 'runServer',
                   'guestPreviewBannerHtml_', 'guestPreviewLocked', 'guestPreviewPageHtml_',
                   'guestPreviewBody_', 'renderGuestMenuPage', 'gpInput_', 'gpSelect_',
                   'gpArea_', 'gpBtn_', 'gpTable_', 'gpKpi_', 'gpForm_', 'gpCard_',
                   'menuById_', 'groupById_', 'canUseGroup_', 'tabLeaves_', 'tabMenus_',
                   'groupTabs_', 'groupsFor_', 'groupOfMenu_', 'tabOfMenu_', 'activeGroup_',
                   'rememberGroupLeaf_', 'groupHomeLeaf_', 'openGroup', 'switchMenuTab',
                   'resolveMenuId_', 'groupTabsHtml_', 'mountGroupTabs_']
        blocks15 = [extract_fn(js, n) for n in names15]
        missing15 = [n for n, b in zip(names15, blocks15) if b is None]
        check(not missing15, '비회원 맛보기 함수를 추출하지 못했습니다: %s' % missing15)

        # 메뉴 미리보기에서 확인할 메뉴 (MASTER 전용 docs 는 제외)
        guest_menu_ids = ['board', 'clients', 'clientinfo', 'perf', 'settle', 'guide', 'prescription',
                          'order', 'collection', 'drug', 'notice', 'injectset', 'price',
                          'turnover', 'ledger', 'proofs']
        guest_menu_labels = {
            'board': '공지 · 게시판', 'clients': '거래처 관리', 'clientinfo': '거래처 상세',
            'perf': '월별 실적', 'settle': '정산서 · 대조', 'guide': '경구 셋팅',
            'prescription': '처방 입력', 'order': '주사 주문', 'collection': '수금 등록',
            'drug': '약 검색 · 금기', 'notice': '고시 · 삭감 자료실', 'injectset': '주사 셋팅',
            'price': '단가 · 견적', 'turnover': '회전일', 'ledger': '거래원장',
            'proofs': '증빙 사진함'}

        if not missing15 and guest_rows:
            c = quickjs.Context()
            load_ing_ctx(c, js)
            c.eval("""
            var STATE = { guestMode: false, activeMenu: 'board', authToken: '', user: null,
              isMaster: false, clients: [], products: [], turnoverData: null, ledgerData: null,
              detailData: null, pastOrders: null, orderClientCode: '', collectionClientCode: '',
              collectionBalances: {}, mailLogs: [] };
            var __toasts = [], __els = {}, __fetch = 0, __loginShown = 0;
            function showToast(m) { __toasts.push(String(m)); }
            function showLoader() {}
            function serverError_(m) { return new Error(m); }
            function getServerUrl() { return 'https://example.invalid/exec'; }
            function fetch() { __fetch++; return Promise.resolve({}); }
            function destroyAutocompletes() {}
            function esc(s) { return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
              .replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;'); }
            function fmtNum(n) { return String(Math.round(Number(n || 0))); }
            function clsList() { return { _s: {}, add: function (c) { this._s[c] = 1; },
              remove: function (c) { delete this._s[c]; },
              contains: function (c) { return !!this._s[c]; },
              toggle: function (c, v) { if (v === undefined) v = !this._s[c];
                if (v) this._s[c] = 1; else delete this._s[c]; return !!this._s[c]; } }; }
            function mkEl(id) { return { id: id, _h: '', value: '', textContent: '', style: {},
              classList: clsList(), focus: function () {}, scrollIntoView: function () {},
              querySelector: function () { return null; },
              set innerHTML(v) { this._h = v; }, get innerHTML() { return this._h; } }; }
            var document = { title: '', body: { classList: clsList() },
              getElementById: function (id) { if (!__els[id]) __els[id] = mkEl(id); return __els[id]; } };
            var window = { scrollTo: function () {}, _pinUnlocked: false };
            var sessionStorage = { getItem: function () { return ''; }, setItem: function () {}, removeItem: function () {} };
            var __ls = {};
            var localStorage = { getItem: function (k) { return __ls[k] === undefined ? null : __ls[k]; },
              setItem: function (k, v) { __ls[k] = String(v); },
              removeItem: function (k) { delete __ls[k]; } };
            let _suppressHistoryPush = false;
            var APP_GROUPS = [
              { id: 'home', label: '홈 · 거래처', shortLabel: '홈', icon: '🏠',
                tabs: [ { id: 'board', label: '공지·게시판', icon: '📢' },
                        { id: 'clients', label: '거래처 관리', icon: '🏥' },
                        { id: 'clientinfo', label: '거래처 상세', icon: '👤' } ] },
              { id: 'oral', label: '경구 · 처방', shortLabel: '경구', icon: '💊',
                tabs: [ { id: 'guide', label: '경구 셋팅', icon: '🧭' },
                        { id: 'drug', label: '약 검색·고시', icon: '🔎', subs: ['drug', 'notice'] },
                        { id: 'prescription', label: '처방 입력', icon: '💊' },
                        { id: 'proofs', label: '증빙 사진함', icon: '📸' } ] },
              { id: 'inject', label: '주사 · 직납', shortLabel: '주사', icon: '💉',
                tabs: [ { id: 'injectset', label: '주사 셋팅', icon: '💉' },
                        { id: 'price', label: '단가·견적', icon: '📊' },
                        { id: 'order', label: '주사 주문', icon: '🛒' },
                        { id: 'collection', label: '수금 등록', icon: '💰' },
                        { id: 'turnover', label: '회전일', icon: '📅' } ] },
              { id: 'result', label: '실적 · 정산', shortLabel: '실적', icon: '📊',
                tabs: [ { id: 'perf', label: '월별 실적', icon: '📈' },
                        { id: 'settle', label: '정산서·대조', icon: '🧾' },
                        { id: 'ledger', label: '거래원장', icon: '📑' } ] },
              { id: 'setting', label: '설정', shortLabel: '설정', icon: '⚙️', masterOnly: true,
                tabs: [ { id: 'docs', label: '발송이력·설정', icon: '✉️' } ] }
            ];
            var APP_MENUS = [
              { id: 'board', label: '공지 · 게시판', shortLabel: '공지', icon: '📢' },
              { id: 'clients', label: '거래처 관리', shortLabel: '거래처', icon: '🏥' },
              { id: 'clientinfo', label: '거래처 상세', shortLabel: '상세', icon: '👤' },
              { id: 'perf', label: '월별 실적', shortLabel: '실적', icon: '📈' },
              { id: 'settle', label: '정산서 · 대조', shortLabel: '정산', icon: '🧾' },
              { id: 'guide', label: '경구 셋팅', shortLabel: '셋팅', icon: '🧭' },
              { id: 'drug', label: '약 검색 · 금기', shortLabel: '약검색', icon: '🔎' },
              { id: 'notice', label: '고시 · 삭감 자료실', shortLabel: '고시', icon: '📑' },
              { id: 'prescription', label: '처방 입력', shortLabel: '처방', icon: '💊' },
              { id: 'injectset', label: '주사 셋팅', shortLabel: '주사셋팅', icon: '💉' },
              { id: 'price', label: '단가 · 견적', shortLabel: '단가', icon: '📊' },
              { id: 'order', label: '주사 주문', shortLabel: '주문', icon: '🛒' },
              { id: 'collection', label: '수금 등록', shortLabel: '수금', icon: '💰' },
              { id: 'turnover', label: '회전일', shortLabel: '회전일', icon: '📅' },
              { id: 'ledger', label: '거래원장', shortLabel: '원장', icon: '📑' },
              { id: 'proofs', label: '증빙 사진함', shortLabel: '증빙', icon: '📸' },
              { id: 'docs', label: '발송이력 · 설정', shortLabel: '설정', icon: '✉️', masterOnly: true }
            ];
            """)
            c.eval("const GUEST_MENU_ID = 'guest';")
            c.eval("const GUEST_DEPT = '내과';")
            c.eval("const GUEST_NOTICE = " + _json.dumps(guest_notice, ensure_ascii=False) + ";")
            c.eval("const GUEST_LOCK_MSG = '🔒 승인된 회원 전용 기능입니다';")
            c.eval("const GUEST_PREVIEW_NOTICE = '🔒 비회원 미리보기 화면 — 실제 데이터·수수료율·입력·검색·저장 기능은 회원 가입 승인 후 이용 가능합니다';")
            c.eval("const GUEST_PREVIEW_LOCK_MSG = '🔒 회원 가입 승인 후 이용 가능합니다';")
            c.eval("const GUEST_MASTER_MSG = '🔒 MASTER 전용 메뉴입니다 — 마스터 계정에서만 열 수 있습니다';")
            c.eval("const GUEST_PREVIEW_ROW = '회원 가입 승인 후 실제 자료가 표시됩니다';")
            c.eval("const GUEST_INTERNAL_RX_ = " + _json.dumps(guest_rows, ensure_ascii=False) + ";")
            for b in blocks15:
                c.eval(b)
            c.eval("function showLoginScreen(m) { __loginShown++; document.getElementById('login-error').textContent = m || ''; "
                   "document.getElementById('login-overlay').classList.remove('hidden'); }")

            # (A) 진입 — 서버 호출 0, 배너 + 내과 순위
            check(c.eval('enterGuestPreview() ? 1 : 0') == 1, '비회원 맛보기 진입이 실패했습니다')
            check(c.eval('STATE.guestMode ? 1 : 0') == 1, 'STATE.guestMode 가 켜지지 않았습니다')
            check(int(c.eval('__fetch')) == 0, '비회원 진입에서 서버(fetch)를 호출했습니다')
            page = q15(c.eval("__els['main-content'].innerHTML"))
            for need in ['비회원 맛보기 모드', '내과 다처방 성분 순위', '고혈압·이상지질혈증', '당뇨병',
                         '소화기·위염', '간·담도', '통풍·골다공증', '암로디핀', '노바스크정', '메트포르민',
                         '로그인 / 회원가입', '25성분']:
                check(need in page, '비회원 화면에 %s 가 없습니다' % need)
            check(page.count('<input') == 0, '비회원 화면에 입력칸(검색창)이 있습니다')
            for bad in ['%', '담기', 'PDF', 'data-guide', 'onclick="guide',
                        'onclick="loadGuide', 'onclick="openInject', 'onclick="printGuide',
                        'data-board-no', '거래처코드']:
                check(bad not in page, '비회원 화면에 내부 기능/자료(%s)가 노출됩니다' % bad)

            # (B) 사이드바 · 모바일 하단 바 — 내과 순위 + 메뉴 미리보기(들어가기 가능) + MASTER 전용 잠금
            side = q15(c.eval("__els['sidebar-nav'].innerHTML"))
            mob = q15(c.eval("__els['mobile-nav'].innerHTML"))
            check('내과 다처방 순위' in side and '메뉴 미리보기' in side, '사이드바 미리보기 안내가 없습니다')
            for mid in guest_menu_ids:
                check("switchMenu('%s')" % mid in side, '사이드바에 %s 미리보기 메뉴가 없습니다' % mid)
            for gid in ['home', 'oral', 'inject', 'result']:
                check('data-group="%s"' % gid in mob, '폰 하단 바에 %s 대분류가 없습니다' % gid)
            check(len(re.findall(r'class="mnav-btn', mob)) == 5,
                  '비회원 폰 하단 바는 👀 순위 + 4대분류 = 5칸이어야 합니다: %d'
                  % len(re.findall(r'class="mnav-btn', mob)))
            check("switchMenu('docs')" not in side and 'data-group="setting"' not in mob,
                  'MASTER 전용(설정)이 미리보기 메뉴에 나옵니다')
            check('guest-locked' not in side and 'guest-locked' not in mob,
                  'MASTER 전용(설정)은 비회원 메뉴에 아예 나오지 않아야 합니다')
            check("switchMenu('guest')" in side, '사이드바 맛보기 메뉴 연결이 없습니다')

            # (C) 모든 메뉴를 눌러 미리보기 화면으로 이동 — 전환 후에도 서버 0건 · 자료·수수료율 없음 · 기능 잠금
            prev = q15(c.eval("__els['main-content'].innerHTML"))
            for mid in guest_menu_ids:
                c.eval("switchMenu('%s');" % mid)
                check(q15(c.eval('STATE.activeMenu')) == mid, '%s 메뉴로 화면 전환이 안 됩니다' % mid)
                p = q15(c.eval("__els['main-content'].innerHTML"))
                check(p != prev, '%s 메뉴를 눌러도 화면이 바뀌지 않습니다' % mid)
                check('비회원 미리보기 화면' in p, '%s 미리보기에 잠금 배너가 없습니다' % mid)
                check('로그인 / 회원가입' in p, '%s 미리보기에 🔑 로그인 버튼이 없습니다' % mid)
                check(guest_menu_labels[mid] in p, '%s 미리보기에 메뉴 이름이 없습니다' % mid)
                check('👀 미리보기' in p, '%s 미리보기에 미리보기 표시가 없습니다' % mid)
                check('🔒' in p, '%s 미리보기에 잠금 표시가 없습니다' % mid)
                open_ctl = gp_open_controls(p)
                check(not open_ctl, '%s 미리보기에 잠기지 않은 입력·버튼이 있습니다: %s' % (mid, open_ctl[:2]))
                handlers = set(re.findall(r'onclick="([^"]+)"', p))
                _allow = {'exitGuestPreview()', 'guestPreviewLocked()'}
                _bad_handlers = [h for h in handlers if h not in _allow and
                                 not re.match(r"switch(?:Menu|MenuTab)\('[a-z]+'\)$", h)]
                check(not _bad_handlers,
                      '%s 미리보기에 실제 기능 연결이 남아 있습니다: %s' % (mid, _bad_handlers))
                ptext = re.sub(r'<[^>]+>', ' ', p)   # 태그·style 은 빼고 화면에 보이는 글자만 검사
                check(not re.search(r'\d+(?:\.\d+)?\s*%', ptext),
                      '%s 미리보기에 수수료율(%%) 표시가 있습니다' % mid)
                check(not re.search(r'\d{1,3}(,\d{3})+', ptext), '%s 미리보기에 실제 금액으로 보이는 숫자가 있습니다' % mid)
                check(not re.search(r'S\d{3}', p), '%s 미리보기에 거래처코드로 보이는 값이 있습니다' % mid)
                prev = p
                nav_now = q15(c.eval("__els['sidebar-nav'].innerHTML"))
                check('guest-preview-nav active' in nav_now, '%s 메뉴가 사이드바에서 선택 표시되지 않습니다' % mid)
            check(int(c.eval('__fetch')) == 0, '메뉴 미리보기를 도는 동안 서버(fetch)를 호출했습니다')

            # (D) MASTER 전용 메뉴는 맛보기에서 열리지 않는다
            before = q15(c.eval("__els['main-content'].innerHTML"))
            c.eval("switchMenu('docs');")
            check(q15(c.eval('STATE.activeMenu')) != 'docs', 'MASTER 전용 메뉴가 비회원 모드에서 열렸습니다')
            check(q15(c.eval('__toasts[__toasts.length - 1]')).startswith('🔒 MASTER 전용'),
                  'MASTER 전용 메뉴 잠금 안내가 없습니다')
            check(q15(c.eval("__els['main-content'].innerHTML")) == before,
                  'MASTER 전용 메뉴가 화면을 바꿨습니다')

            # (E) 잠금 안내 · renderActiveMenu · 내과 순위 복귀
            c.eval("guestPreviewLocked();")
            check(q15(c.eval('__toasts[__toasts.length - 1]')) == '🔒 회원 가입 승인 후 이용 가능합니다',
                  '미리보기 잠금 안내 토스트가 다릅니다')
            c.eval("guestLockedNotice();")
            check(q15(c.eval('__toasts[__toasts.length - 1]')) == '🔒 승인된 회원 전용 기능입니다',
                  '잠금 안내 토스트가 다릅니다')
            c.eval("STATE.activeMenu = 'perf'; renderActiveMenu();")
            check('📈 월별 실적' in q15(c.eval("__els['main-content'].innerHTML")),
                  'renderActiveMenu 가 고른 메뉴 미리보기를 그리지 않습니다')
            c.eval("switchMenu('guest');")
            check('25성분' in q15(c.eval("__els['main-content'].innerHTML")),
                  '내과 다처방 순위로 돌아오지 못합니다')

            # (F) 비회원 모드에서는 서버 호출이 막힌다
            c.eval("runServer('getBootstrapData', []);")
            check(int(c.eval('__fetch')) == 0, '비회원 모드인데 runServer 가 서버를 호출했습니다')

            # (G) 🔑 로그인 / 회원가입 → 비회원 상태 초기화 + 로그인 화면 + 정상 메뉴 복구
            c.eval('exitGuestPreview();')
            check(c.eval('STATE.guestMode ? 1 : 0') == 0, '복귀 후 guestMode 가 남아 있습니다')
            check(int(c.eval('__loginShown')) == 1, '복귀 시 로그인 화면이 뜨지 않았습니다')
            check(int(c.eval('__els["main-content"].innerHTML.length')) == 0, '복귀 후 맛보기 화면이 남아 있습니다')
            side2 = q15(c.eval("__els['sidebar-nav'].innerHTML"))
            check('guest-locked' not in side2 and 'guest-preview-nav' not in side2 and '공지 · 게시판' in side2,
                  '복귀 후 정상 메뉴로 돌아오지 않았습니다')
            check(q15(c.eval("__els['guest-login-btn'].style.display")) == 'none',
                  '복귀 후 모바일 로그인 버튼이 남아 있습니다')
    except ImportError:
        print('(quickjs 없음 — 비회원 맛보기 실행 검사 생략: pip install quickjs)')

    # 15-d) v1.18 — 메뉴판 맨 위 브랜드 영역에서 담당자 개인 이름 빼기
    brand_block = extract_fn(js, 'updateUserUi') or ''
    check('담당자명' not in brand_block.split("brand-sub")[1].split(';')[0]
          if 'brand-sub' in brand_block else False,
          '메뉴판 맨 위 브랜드 부제에 담당자명이 남아 있습니다')
    try:
        import quickjs

        def q15b(v):
            return v.decode() if isinstance(v, bytes) else v

        names15b = ['updateUserUi', 'setGuestUi_']
        blocks15b = [extract_fn(js, n) for n in names15b]
        if all(blocks15b):
            c = quickjs.Context()
            load_ing_ctx(c, js)
            c.eval("""
            var APP_VERSION = 'v1.21';
            var STATE = { guestMode: false, isMaster: false,
              user: { 아이디: 'choi', 담당자명: '최충의' },
              settings: { 회사명: '수메디팜', 담당자명: '최충의' } };
            var __els = {};
            function esc(s) { return String(s == null ? '' : s); }
            function clsList() { return { _s: {}, toggle: function (c, v) { this._s[c] = v; } }; }
            function mkEl(id) { return { id: id, _h: '', value: '', textContent: '', style: {},
              classList: clsList(), set innerHTML(v) { this._h = v; }, get innerHTML() { return this._h; } }; }
            var document = { title: '', body: { classList: clsList() },
              getElementById: function (id) { if (!__els[id]) __els[id] = mkEl(id); return __els[id]; } };
            """)
            for b in blocks15b:
                c.eval(b)
            c.eval('updateUserUi();')
            sub = q15b(c.eval("__els['brand-sub'].textContent"))
            check(sub == '수메디팜 · v1.21', '메뉴판 브랜드 부제가 회사명·버전이 아닙니다: %s' % sub)
            check('최충의' not in sub, '메뉴판 맨 위에 개인 이름이 남아 있습니다: %s' % sub)
            check(q15b(c.eval("__els['m-user'].style.display")) == 'none',
                  '모바일 상단 바에 개인 이름 칩이 남아 있습니다')
            check(q15b(c.eval("__els['sidebar-user'].innerHTML")).find('최충의') != -1,
                  '사이드바 하단 계정 표시에서 사용자 이름이 사라졌습니다')
    except ImportError:
        print('(quickjs 없음 — 메뉴판 브랜드 이름 검사 생략: pip install quickjs)')

    # 16) v1.21 — 🛒 처방 셋팅 '담은 품목 목록' (검색 결과 바로 아래)
    check("'<div id=\"guide-picked\"></div>'" in js,
          '처방 셋팅에 담은 품목 목록 자리(#guide-picked)가 없습니다')
    oral_fn = extract_fn(js, 'renderGuideOralHtml_') or ''
    check(oral_fn != '', 'renderGuideOralHtml_ 를 찾지 못했습니다')
    if oral_fn:
        check(oral_fn.index('guideIngSearchCardHtml_()') < oral_fn.index('guide-picked')
              < oral_fn.index('guide-body'),
              '담은 품목 목록이 검색 결과와 추천 자리 사이에 있지 않습니다')
        check('guide-coverage' not in oral_fn and 'notice-coverage' not in oral_fn,
              'v1.36 — 처방 셋팅에 아직 급여·삭감 가이드 자리가 남아 있습니다')
    for need in ['guidePickedList_', 'guidePickedRow_', 'guidePickedCardHtml_', 'renderGuidePicked',
                 'guideRemovePicked', 'guideClearPicked', 'guideSendPickedToRx']:
        check('function %s' % need in js, 'v1.21 담은 품목 목록에 %s 가 없습니다' % need)
    for need in ['🛒 담은 품목 목록', '전체 비우기', '💊 처방전 입력으로 보내기',
                 '원장님 안내용 출력 / PDF', '✕ 빼기', '총 ']:
        check(need in js, 'v1.21 담은 품목 목록 카드에 %s 가 없습니다' % need)
    # 검색·담기·체크 어느 경로에서도 카드가 다시 그려지는지 (스크롤 유지를 위해 목록만 갱신)
    for fn_name, label in [('guideSyncPickUI_', '체크'), ('guideSyncPendingUI_', '담기'),
                           ('toggleGuideAll', '전체 선택')]:
        body = extract_fn(js, fn_name) or ''
        check('renderGuidePicked()' in body, '%s 시 담은 품목 목록이 갱신되지 않습니다' % label)
    check('renderGuidePicked()' in (extract_fn(js, 'renderGuidePage') or ''),
          '처방 셋팅 화면을 그릴 때 담은 품목 목록이 그려지지 않습니다')
    # 비회원 미리보기에는 담은 품목 목록을 내보내지 않습니다 (기능·수수료율 잠금 유지)
    gp_body16 = extract_fn(js, 'guestPreviewBody_') or ''
    check('guide-picked' not in gp_body16 and '담은 품목 목록' not in gp_body16,
          '비회원 미리보기에 담은 품목 목록이 노출됩니다')
    # 출력/PDF 도 담은 목록(체크 + 담기) 그대로
    gpr = extract_fn(js, 'guidePrintRows_') or ''
    check('guidePickedList_()' in gpr, '원장님 안내용 출력이 담은 품목 목록을 쓰지 않습니다')

    # 16-a) 담은 품목 목록 실행 검사 — 표시 · 빼기 · 전체 비우기 · 처방전 전송
    try:
        import quickjs
        import json as _json16

        def q16(v):
            return v.decode() if isinstance(v, bytes) else v

        names16 = ['guidePickedList_', 'guidePickedRow_', 'guidePickedCardHtml_', 'renderGuidePicked',
                   'guideRemovePicked', 'guideClearPicked', 'guideSendPickedToRx',
                   'guideToggleProduct', 'guideToggleIngredient', 'guideSyncPickUI_', 'guideSyncPendingUI_',
                   'guideAddSelected', 'guideAddItem', 'guideCacheProduct_', 'guideFindProduct_',
                   'guidePendingSet_', 'guidePendingCount_', 'guideSendBtnLabel_', 'guidePickCodes_',
                   'guidePickCount_', 'guideBulkAddLabel_', 'guideCodesOfIngredient_', 'applyGuidePending',
                   'rxCodeNorm_', 'rxCodeKey_', 'makerOf_', 'makerFromName_', 'rxDedupeRows_',
                   'kcdFmt_', 'kcdLabel_', 'kcdNormName_', 'kcdKoIndex_', 'kcdOfKey_', 'kcdKeyOfProduct_',
                   'kcdForKey_', 'kcdForProduct_', 'kcdChipsHtml_', 'kcdProductLineHtml_']
        blocks16 = [extract_fn(js, n) for n in names16]
        missing16 = [n for n, b in zip(names16, blocks16) if b is None]
        check(not missing16, 'v1.21 담은 품목 목록 함수를 추출하지 못했습니다: %s' % missing16)

        ATOR16 = {
            '성분키': 'atorvastatin', '성분명': '아토르바스타틴', '분류': '고지혈증치료제',
            '품목수': 2, '제약사수': 2, '최고수수료율': 57, '최저약가': 1254, '잘림': False,
            'items': [
                {'표': '경구', '보험코드': '621804250', '품목명': '아토브정10/10mg', '규격': '10정',
                 '제약사': '한국파비스제약', '약가': 1254, '수수료율': 57, '급여구분': '급여', '성분': '아토르바스타틴'},
                {'표': '경구', '보험코드': '640902490', '품목명': '아토타틴정10mg', '규격': '10정',
                 '제약사': '(주)일화', '약가': 1971, '수수료율': 34, '급여구분': '급여', '성분': '아토르바스타틴'},
            ],
        }
        ROSU16 = {
            '성분키': 'rosuvastatin', '성분명': '로수바스타틴', '분류': '고지혈증치료제',
            '품목수': 1, '제약사수': 1, '최고수수료율': 40, '최저약가': 500, '잘림': False,
            'items': [
                {'표': '경구', '보험코드': '641601230', '품목명': '로수정10mg', '규격': '10정',
                 '제약사': '한화제약㈜', '약가': 500, '수수료율': 40, '급여구분': '급여', '성분': '로수바스타틴'},
            ],
        }

        if not missing16:
            c = quickjs.Context()
            load_ing_ctx(c, js)
            c.eval("""
            var STATE = {
              guideIngQ: '아토르', guideIngKey: '', guideIngOpen: {}, guideIngLoading: false,
              guideIngData: null, guidePick: {}, guidePending: [], rxGuideCodes: [],
              rxClient: 'S001', rxRows: [], rxDirty: false,
              guideProductCache: {}, guideData: null, guideRec: null, guideSelected: {},
              products: [], rxFrequent: [], clients: [], guideDept: '', guideMode: 'maxrate',
              guideMaxMakers: 3, guideMaker: '', guideMakerQ: '', guideMakerData: null
            };
            var __toasts = [], __menus = [], __els = {}, __renders = 0, __sums = 0;
            function showToast(m) { __toasts.push(String(m)); }
            function esc(s) { return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
              .replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;'); }
            function fmtNum(n) { return String(Math.round(Number(n || 0))).replace(/\\B(?=(\\d{3})+(?!\\d))/g, ','); }
            function findClient(code) {
              if (String(code) === 'S001') return { 거래처코드: 'S001', 거래처명: '푸른정의원' };
              return null;
            }
            function switchMenu(id) { __menus.push(String(id)); }
            function renderActiveMenu() {}
            function renderRxRows() { __renders++; }
            function updateRxSummary() { __sums++; }
            function noticeAlertBadgeHtml_() { return ''; }   // v1.34 — 삭감·고시 배지는 별도 검사
            var document = { querySelectorAll: function () { return []; },
              getElementById: function (id) {
                if (!__els[id]) __els[id] = { _h: '', value: '', title: '', className: '', classList: { add: function () {}, remove: function () {} },
                  set innerHTML(v) { this._h = v; }, get innerHTML() { return this._h || ''; } };
                return __els[id];
              } };
            """)
            check(load_maker_ctx(c, js), '앱 내장 제약사 목록을 실행 문맥에 넣지 못했습니다')
            if m_kcd:
                c.eval(m_kcd.group(0))    # v1.50 — KCD 상수 블록
            c.eval('var KCD_KO_INDEX_ = null;')
            for b in blocks16:
                c.eval(b)

            def card():
                return q16(c.eval("(__els['guide-picked'] || {}).innerHTML || ''"))

            # (A) 성분을 펼쳐 체크 → 아래 담은 품목 목록에 성분·품목·제약사·보험코드·약가·요율이 산다
            c.eval('STATE.guideIngData = ' + _json16.dumps(
                {'q': '아토르', 'total성분': 1, 'total품목': 2, 'shown성분': 1, 'groups': [ATOR16]},
                ensure_ascii=False) + '; '
                # 실제 화면(loadGuideIngSearch)처럼 검색 결과를 보험코드로 기억해 둡니다
                'STATE.guideIngData.groups.forEach(function (g) { (g.items || []).forEach(guideCacheProduct_); });'
                'renderGuidePicked();')
            empty = card()
            check('🛒 담은 품목 목록' in empty and '총 0개' in empty,
                  '처음 화면에 담은 품목 목록(0개)이 없습니다: %s' % empty[:200])
            check('아직 담은 품목이 없습니다' in empty, '담은 품목이 없을 때 안내가 없습니다')
            c.eval("guideToggleProduct('621804250', true);")
            html1 = card()
            for need in ['아토르바스타틴', '아토브정10/10mg', '한국파비스제약', '621804250', '1,254원', '57%',
                         '총 1개', '✕ 빼기', 'guideRemovePicked', '전체 비우기',
                         '💊 처방전 입력으로 보내기 (1)', '🖨️ 원장님 안내용 출력 / PDF']:
                check(need in html1, '담은 목록에 %s 가 없습니다' % need)
            check('guideSendPickedToRx' in html1, '담은 목록에서 처방전 전송 버튼이 연결되지 않았습니다')
            check(int(c.eval('guidePickedList_().length')) == 1, '체크한 품목이 담은 목록에 들어가지 않았습니다')

            # (B) 다른 성분·다른 화면으로 옮겨 다녀도 담은 목록은 그대로
            c.eval("STATE.guideMaker = '한화제약'; STATE.guideMakerQ = '한화제약'; STATE.guideIngData = null; renderGuidePicked();")
            keep = card()
            check('아토브정10/10mg' in keep and '총 1개' in keep,
                  '제약사 필터로 옮기면 담은 목록이 사라집니다: %s' % keep[:200])
            c.eval('STATE.guideIngData = ' + _json16.dumps(
                {'q': '로수', 'total성분': 1, 'total품목': 1, 'shown성분': 1, 'groups': [ROSU16]},
                ensure_ascii=False) + "; STATE.guideMaker = ''; "
                "STATE.guideIngData.groups.forEach(function (g) { (g.items || []).forEach(guideCacheProduct_); });"
                "guideToggleProduct('641601230', true);")
            two = card()
            check('아토브정10/10mg' in two and '로수정10mg' in two and '총 2개' in two,
                  '검색을 옮겨 담아도 이전 품목이 남지 않습니다: %s' % two[:300])
            check('1,754원' in two, '담은 목록 약가 합계가 다릅니다: %s' % two[:300])
            c.eval('guideAddSelected();')
            check('총 2개' in card(), '선택 항목 담기 뒤 담은 목록이 중복으로 늘었습니다')
            check(int(c.eval('guidePickedList_().length')) == 2, '담은 목록 중복 제거가 안 됩니다')

            # (C) ✕ 빼기 — 담은 목록·체크에서 함께 빠지고 위 품목 표의 체크도 풀린다
            c.eval("guideRemovePicked('621804250');")
            removed = card()
            check('아토브정10/10mg' not in removed and '로수정10mg' in removed and '총 1개' in removed,
                  '✕ 빼기가 담은 목록에서 지우지 못했습니다: %s' % removed[:300])
            check(c.eval("STATE.guidePick['621804250'] ? 1 : 0") == 0, '✕ 빼기가 체크를 풀지 않았습니다')
            check(q16(c.eval('__toasts[__toasts.length - 1]')).find('뺐습니다') != -1, '✕ 빼기 안내가 없습니다')

            # (D) 전체 비우기
            c.eval('guideClearPicked();')
            cleared = card()
            check('총 0개' in cleared and '아직 담은 품목이 없습니다' in cleared,
                  '전체 비우기가 담은 목록을 비우지 못했습니다: %s' % cleared[:200])
            check(int(c.eval('STATE.guidePending.length')) == 0 and int(c.eval('guidePickCount_()')) == 0,
                  '전체 비우기 뒤에도 담은 품목·체크가 남아 있습니다 ')

            # (E) 💊 처방전 입력으로 보내기 — 담은 목록 그대로 처방전 화면으로
            c.eval("guideToggleProduct('640902490', true); guideToggleProduct('641601230', true);")
            c.eval('guideSendPickedToRx();')
            sent = _json16.loads(q16(c.eval("JSON.stringify([__menus[__menus.length - 1], STATE.guidePending.slice().sort(), STATE.rxGuideCodes.slice().sort()])")))
            check(sent == ['prescription', ['640902490', '641601230'], ['640902490', '641601230']],
                  '담은 목록이 처방전 화면으로 그대로 넘어가지 않았습니다: %s' % sent)
            check(q16(c.eval('__toasts[__toasts.length - 1]')).find('푸른정의원') != -1,
                  '담을 병원 안내가 없습니다: %s' % q16(c.eval('__toasts[__toasts.length - 1]')))
            c.eval('applyGuidePending();')
            got16 = q16(c.eval("STATE.rxRows.map(function (r) { return r.보험코드; }).sort().join(',')"))
            check(got16 == '640902490,641601230', '담은 목록이 처방전 목록에 들어가지 않았습니다: %s' % got16)

            # (F) 담은 것이 없으면 보내지 않고 안내만
            c.eval('STATE.guidePending = []; STATE.guidePick = {}; STATE.rxGuideCodes = [];')
            before_menus = int(c.eval('__menus.length'))
            c.eval('guideSendPickedToRx();')
            check(int(c.eval('__menus.length')) == before_menus, '담은 것이 없는데 화면을 옮겼습니다')
            check(q16(c.eval('__toasts[__toasts.length - 1]')).find('담은 품목이 없습니다') != -1,
                  '담은 것이 없을 때 안내가 없습니다')
    except ImportError:
        print('(quickjs 없음 — v1.21 담은 품목 목록 실행 검사 생략: pip install quickjs)')

    # 17) v1.21 — 🏭 제약사를 고르면 성분 칩은 기본 10개만 (너무 많다는 요청)
    check('const LIMIT = 10;' in js and 'const LIMIT = 60;' not in js,
          '제약사 성분 칩이 기본 10개로 줄지 않았습니다')
    check("'개 더 보기 ▼'" in js, '성분 더 보기 버튼 문구가 없습니다')

    try:
        import quickjs
        import json as _json17

        def q17(v):
            return v.decode() if isinstance(v, bytes) else v

        names17 = ['guideMakerResultHtml_', 'guideMakerTableHtml_', 'guideMakerKeyOf_', 'toggleGuideMakerMore',
                   'renderGuideMakerResult']
        blocks17 = [extract_fn(js, n) for n in names17]
        missing17 = [n for n, b in zip(names17, blocks17) if b is None]
        check(not missing17, '제약사 성분 칩 함수를 추출하지 못했습니다: %s' % missing17)
        if not missing17:
            c = quickjs.Context()
            load_ing_ctx(c, js)
            ings = [{'성분키': 'k%02d' % i, '성분명': '성분%02d' % i, '품목수': i + 1} for i in range(25)]
            c.eval("""
            var STATE = { guideMaker: '한화제약', guideMakerQ: '한화제약', guideMakerMore: false,
              guideMakerKey: '', guideMakerGroup: null, guideMakerIngLoading: false,
              guideMakerData: null };
            function esc(s) { return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
              .replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;'); }
            function fmtNum(n) { return String(Math.round(Number(n || 0))).replace(/\\B(?=(\\d{3})+(?!\\d))/g, ','); }
            var __els17 = {};
            var document = { getElementById: function (id) { return __els17[id] || null; } };
            """)
            for b in blocks17:
                c.eval(b)
            c.eval('STATE.guideMakerData = ' + _json17.dumps(
                {'maker': '한화제약', 'q': '', '성분목록': ings, 'total성분': 25, 'total품목': 325},
                ensure_ascii=False) + ';')
            folded17 = q17(c.eval('guideMakerResultHtml_()'))
            check(folded17.count('data-guide-maker-ing') == 10,
                  '제약사 성분 칩이 10개가 아닙니다: %d' % folded17.count('data-guide-maker-ing'))
            check('성분15' not in folded17 and '성분09' in folded17, '처음부터 10개를 넘겨 그립니다')
            check('15개 더 보기 ▼' in folded17, '남은 성분 더 보기 버튼이 없습니다: %s' % folded17[-300:])
            check('10개</b>만 먼저 보여 줍니다' in folded17, '성분 10개만 보인다는 안내가 없습니다')
            c.eval('toggleGuideMakerMore();')
            opened17 = q17(c.eval('guideMakerResultHtml_()'))
            check(opened17.count('data-guide-maker-ing') == 25,
                  '더 보기를 눌러도 전체 성분이 안 나옵니다: %d' % opened17.count('data-guide-maker-ing'))
            check('접기 ▲' in opened17, '더 보기 뒤 접기 버튼이 없습니다')
            # 성분이 10개 이하면 더 보기 버튼 없음
            c.eval('STATE.guideMakerMore = false; STATE.guideMakerData.성분목록 = STATE.guideMakerData.성분목록.slice(0, 4);')
            few17 = q17(c.eval('guideMakerResultHtml_()'))
            check(few17.count('data-guide-maker-ing') == 4 and '더 보기' not in few17,
                  '성분이 10개 이하일 때 더 보기 버튼이 뜹니다')
    except ImportError:
        print('(quickjs 없음 — 제약사 성분 칩 검사 생략: pip install quickjs)')

    # ================================================================ v1.34
    #  ① 스위칭 비교표  ② 삭감·고시 연결 배지·한 장 브리핑  ③ 부산·경남 신규 개원 레이더
    try:
        import quickjs

        # ---------- ① 삭감·고시 연결 규칙 (보험코드 · 품목명 어간 · 성분명) ----------
        c34 = quickjs.Context()
        load_ing_ctx(c34, js)
        c34.eval(r"""
        var NOTICE_ALERT = { loaded: true, busy: false, error: '', items: [
          { archiveId: 'A1', docKind: '삭감통보서', docKindKey: 'cut', analyzedAt: '2026-11-20 10:00',
            clientCode: 'S001', clientName: '테스트내과의원', itemName: '아모잘탄정',
            docNo: '641600330', effectiveDate: '2026-11-01', gist: '아모잘탄정 5/50mg 용량 초과 삭감',
            summary: '1일 1정 초과 처방분 삭감\n상병코드 확인 필요', draft: '', fileUrl: '' },
          { archiveId: 'A2', docKind: '고시·공지', docKindKey: 'notice', analyzedAt: '2026-11-18 09:00',
            clientCode: '', clientName: '', itemName: '',
            docNo: '제2026-123호', effectiveDate: '2026-12-01', gist: '당뇨병 약제 급여기준 변경',
            summary: 'HbA1c 7% 초과 시 병용 급여 인정', draft: '', fileUrl: '' }
        ] };
        function rxCodeNorm_(v) { return String(v == null ? '' : v).replace(/[^0-9]/g, ''); }
        function noticeArchiveKindKey_(name) {
          var s = String(name == null ? '' : name);
          if (s.indexOf('삭감') !== -1) return 'cut';
          if (s.indexOf('고시') !== -1 || s.indexOf('공지') !== -1) return 'notice';
          return '';
        }
        """)
        for _n in ['noticeAlertNorm_', 'noticeAlertStem_', 'noticeAlertRecordsFor_', 'noticeAlertCount_',
                   'noticePreventTips_', 'cutPreventionRecordsFor_']:
            _b = extract_fn(js, _n)
            check(_b is not None, 'v1.34 함수를 찾지 못했습니다: %s' % _n)
            if _b:
                c34.eval(_b)

        def _q34(v):
            return v.decode() if isinstance(v, bytes) else v

        check(_q34(c34.eval("noticeAlertStem_('아모잘탄정 5/50mg')")) == '아모잘탄',
              '품목명 어간(제형·함량 제거)이 다릅니다')
        check(_q34(c34.eval("noticeAlertStem_('아모잘탄정')")) == '아모잘탄', '정(제형)이 안 떨어졌습니다')
        check(int(_q34(c34.eval("noticeAlertCount_('641600330', '아모잘탄정', '')"))) == 1,
              '보험코드로 기록을 찾지 못합니다')
        check(int(_q34(c34.eval("noticeAlertCount_('', '아모잘탄정 5/50mg', '')"))) == 1,
              '품목명으로 기록을 찾지 못합니다')
        check(int(_q34(c34.eval("noticeAlertCount_('', '', '아모잘탄')"))) == 1,
              '성분명으로 기록을 찾지 못합니다')
        check(int(_q34(c34.eval("noticeAlertCount_('999999999', '다른약정', '다른성분')"))) == 0,
              '관계없는 품목에 배지가 붙습니다')
        _tips_cut = _q34(c34.eval("noticePreventTips_(NOTICE_ALERT.items[0]).join(' | ')"))
        check('용량' in _tips_cut and '90일' in _tips_cut, '삭감 예방 체크리스트가 부족합니다: %s' % _tips_cut)
        _tips_notice = _q34(c34.eval("noticePreventTips_(NOTICE_ALERT.items[1]).join(' | ')"))
        check('HbA1c' in _tips_notice or '검사' in _tips_notice, '고시 예방 체크리스트가 부족합니다: %s' % _tips_notice)
        check('시행일' in _tips_notice, '고시 적용일 안내가 없습니다: %s' % _tips_notice)
        check(int(_q34(c34.eval("cutPreventionRecordsFor_({거래처코드:'S001', 거래처명:'테스트내과의원'}).length"))) == 1,
              '거래처별 기록 묶기가 틀립니다')
        check(int(_q34(c34.eval("cutPreventionRecordsFor_({거래처코드:'S002', 거래처명:'다른의원'}).length"))) == 0,
              '다른 거래처 기록이 섞입니다')

        # ---------- ② 배지 HTML · 모달 · 거래처별 한 장 브리핑 인쇄 ----------
        c35 = quickjs.Context()
        load_ing_ctx(c35, js)
        c35.eval(r"""
        var NOTICE_ALERT = { loaded: true, busy: false, error: '', items: [
          { archiveId: 'A1', docKind: '삭감통보서', docKindKey: 'cut', analyzedAt: '2026-11-20 10:00',
            clientCode: 'S001', clientName: '테스트내과의원', itemName: '아모잘탄정',
            docNo: '641600330', effectiveDate: '2026-11-01', gist: '아모잘탄정 5/50mg 용량 초과 삭감',
            summary: '1일 1정 초과 처방분 삭감\n상병코드 확인 필요', draft: '', fileUrl: '', engine: 'Gemini' },
          { archiveId: 'A2', docKind: '고시·공지', docKindKey: 'notice', analyzedAt: '2026-11-18 09:00',
            clientCode: '', clientName: '', itemName: '',
            docNo: '제2026-123호', effectiveDate: '2026-12-01', gist: '당뇨병 약제 급여기준 변경',
            summary: 'HbA1c 7% 초과 시 병용 급여 인정', draft: '', fileUrl: '' }
        ] };
        var NOTICE_ALERT_UI = { seq: 0, byId: {} };
        var STATE = { settings: {회사명: '수메디팜', 담당자명: '최충의', 담당자연락처: '010-2227-8668'},
                      today: '2026-11-29', rxClient: 'S001', guideData: null, guideDept: '내과',
                      user: {담당자명: '최충의'}, guestMode: false };
        var __printed = '', __toast = '', __modal = '', __modalBody = '';
        var __els = {};
        function el_(id) {
          if (!__els[id]) __els[id] = { innerHTML: '', textContent: '', value: '',
            classList: { add: function () {}, remove: function () {} } };
          return __els[id];
        }
        var document = { getElementById: function (id) { return el_(id); },
                         querySelector: function () { return null; }, body: { appendChild: function () {} } };
        function showToast(m) { __toast = String(m); }
        function openModal(id) { __modal = String(id); }
        function closeModal(id) {}
        function printArea_(html) { __printed = String(html); }
        var __clients = {
          S001: { 거래처코드: 'S001', 거래처명: '테스트내과의원', 진료과: '내과' },
          S002: { 거래처코드: 'S002', 거래처명: '기록없는의원', 진료과: '내과' }
        };
        function findClient(code) { return __clients[String(code || '')] || null; }
        function rxCodeNorm_(v) { return String(v == null ? '' : v).replace(/[^0-9]/g, ''); }
        function noticeArchiveKindKey_(name) {
          var s = String(name == null ? '' : name);
          if (s.indexOf('삭감') !== -1) return 'cut';
          if (s.indexOf('고시') !== -1 || s.indexOf('공지') !== -1) return 'notice';
          return '';
        }
        function noticeArchiveClip_(t, max) {
          var s = String(t == null ? '' : t).replace(/\s+/g, ' ').trim();
          return s.length > max ? s.slice(0, Math.max(1, max - 1)) + '…' : s;
        }
        function ingLabel_(s) { return String(s == null ? '' : s); }
        function fmtNum(n) { var v = Math.round(Number(n || 0)); return String(v).replace(/\B(?=(\d{3})+(?!\d))/g, ','); }
        var NOTICE_ARCHIVE = { open: false, loaded: true, items: [] };
        """)
        for _n in ['noticeAlertNorm_', 'noticeAlertStem_', 'noticeAlertRecordsFor_', 'noticeAlertCount_',
                   'noticeAlertBadgeHtml_', 'noticeAlertTextBadge_', 'openNoticeAlertById', 'openNoticeAlert', 'noticeAlertRecordHtml_',
                   'noticePreventTips_', 'cutPreventionRecordsFor_', 'printCutPreventionBriefing',
                   'printStamp_', 'noticeArchiveKindKey_']:
            _b = extract_fn(js, _n)
            check(_b is not None, 'v1.34 함수를 찾지 못했습니다: %s' % _n)
            if _b:
                c35.eval(_b)

        _badge = _q34(c35.eval("noticeAlertBadgeHtml_('641600330', '아모잘탄정', '아모잘탄')"))
        check('⚠️ 삭감/고시 1건' in _badge, '배지 문구가 없습니다: %s' % _badge)
        check('openNoticeAlertById' in _badge and 'stopPropagation' in _badge,
              '배지를 눌렀을 때 기록을 열도록 연결되지 않았습니다')
        check(_q34(c35.eval("noticeAlertBadgeHtml_('999999999', '다른약정', '')")) == '',
              '관계없는 품목에 배지가 붙습니다')
        _regid = re.search(r"openNoticeAlertById\('(na\d+)'\)", _badge)
        check(bool(_regid), '배지 등록 ID가 없습니다')
        if _regid:
            check(_q34(c35.eval("NOTICE_ALERT_UI.byId['%s'].name" % _regid.group(1))) == '아모잘탄정',
                  '배지 등록부에 품목명이 없습니다')
            c35.eval("openNoticeAlertById('%s');" % _regid.group(1))
            check(_q34(c35.eval('__modal')) == 'notice-alert-modal', '배지를 눌러도 기록 모달이 열리지 않습니다')
            _body = _q34(c35.eval("__els['na-alert-body'].innerHTML"))
            for _need in ['삭감통보서', '아모잘탄정', '용량 초과', '예방 체크리스트', '90일', 'PDF 출력']:
                check(_need in _body, '모달에 %s 가 없습니다' % _need)

        # 거래처별 한 장 브리핑 — 기록이 있는 병원
        c35.eval("printCutPreventionBriefing('S001');")
        _brief = _q34(c35.eval('__printed'))
        for _need in ['삭감 예방 한 장 브리핑', '테스트내과의원', '최근 삭감·조정 이력',
                      '이번에 챙길 주의 포인트', '다음 처방부터 체크리스트', '100/100']:
            check(_need in _brief, '브리핑에 %s 가 없습니다' % _need)
        check('수수료' not in _brief, '브리핑에 내부 수수료 표기가 들어 있습니다')
        check('요율' not in _brief, '브리핑에 내부 요율 표기가 들어 있습니다')
        # 자료실이 비어 있는 병원 → 안내만
        c35.eval("var __keep = NOTICE_ALERT.items; NOTICE_ALERT.items = []; __printed = ''; __toast = ''; printCutPreventionBriefing('S002'); NOTICE_ALERT.items = __keep;")
        check(_q34(c35.eval('__printed')) == '', '기록이 없는데 브리핑을 인쇄합니다')
        check('삭감·고시 기록이 없습니다' in _q34(c35.eval('__toast')), '기록이 없을 때 안내가 없습니다')

        # ---------- ③ 스위칭 비교표 ----------
        c36 = quickjs.Context()
        load_ing_ctx(c36, js)
        c36.eval(r"""
        var STATE = { settings: {회사명: '수메디팜', 담당자명: '최충의', 담당자연락처: '010-2227-8668'},
                      today: '2026-11-29', rxClient: 'S001', guideData: null, guideDept: '내과',
                      user: {담당자명: '최충의'}, guestMode: false };
        var SWITCH_ORIG = { loaded: true, busy: false, error: '',
          byKey: { atorvastatin: '리피토정', rosuvastatin: '크레스토정' },
          byName: { '아토르바스타틴': '리피토정' }, items: [] };
        var __printed = '', __toast = '';
        function showToast(m) { __toast = String(m); }
        function printArea_(html) { __printed = String(html); }
        function ingLabel_(s) { return String(s == null ? '' : s); }
        function fmtNum(n) { var v = Math.round(Number(n || 0)); return String(v).replace(/\B(?=(\d{3})+(?!\d))/g, ','); }
        function findClient(code) { return { 거래처코드: 'S001', 거래처명: '테스트내과의원' }; }
        function noticeAlertTextBadge_(code, name, ing) { return code === '641600330' ? '<span class="na-print-badge">⚠️ 삭감/고시 1건</span>' : ''; }
        function guidePrintRows_() {
          return [
            { 품목명: '아토브정10/10mg', 성분: '아토르바스타틴', 성분키: 'atorvastatin', 제약사: '한국파비스제약',
              약가: 1254, 급여구분: '급여', 보험코드: '641600330', 규격: '10정', 생동여부: '생동' },
            { 품목명: '로수정10mg', 성분: '로수바스타틴', 성분키: 'rosuvastatin', 제약사: '한화제약',
              약가: 500, 급여구분: '급여', 보험코드: '641601230', 규격: '10정', 생동여부: '' },
            { 품목명: '이름없는정', 성분: '미등록성분', 성분키: '', 제약사: '어딘가제약',
              약가: 300, 급여구분: '비급여', 보험코드: '699999999', 규격: '30정', 생동여부: '' }
          ];
        }
        """)
        for _n in ['switchIngNorm_', 'switchOriginalOf_', 'switchGroupsFromRows_', 'printSwitchCompare',
                   'printDocHtml_', 'printStamp_']:
            _b = extract_fn(js, _n)
            check(_b is not None, 'v1.34 함수를 찾지 못했습니다: %s' % _n)
            if _b:
                c36.eval(_b)

        c36.eval("printSwitchCompare();")
        _sw = _q34(c36.eval('__printed'))
        for _need in ['스위칭 비교표', '대표 오리지널 제품', '수메디팜 취급 품목', '리피토정', '크레스토정',
                      '아토르바스타틴', '한국파비스제약', '1,254원', '급여', '테스트내과의원']:
            check(_need in _sw, '스위칭 비교표에 %s 가 없습니다' % _need)
        check('미등록성분' in _sw and '—' in _sw, '오리지널이 없는 성분이 — 로 표시되지 않습니다')
        check('수수료' not in _sw, '스위칭 비교표에 내부 수수료가 들어 있습니다')
        check('⚠️ 삭감/고시 1건' in _sw, '스위칭 비교표 비고에 삭감 경고가 없습니다')
        check('성분 / 품목' in _sw and '3성분' in _sw, '성분 묶음 수가 표시되지 않습니다')
        check('color-scheme' not in _sw, '인쇄용 HTML 이 아닙니다')
        # 품목이 없을 때 안내만
        c36.eval("guidePrintRows_ = function () { return []; }; __printed = ''; printSwitchCompare();")
        check(_q34(c36.eval('__printed')) == '' and '비교할 품목이 없습니다' in _q34(c36.eval('__toast')),
              '출력할 품목이 없을 때 안내가 없습니다')

        # ---------- ④ 부산·경남 신규 개원 레이더 ----------
        c37 = quickjs.Context()
        load_ing_ctx(c37, js)
        c37.eval(r"""
        var RADAR = { open: false, busy: false, region: '부산', months: 3, depts: [],
          deptChips: ['내과', '이비인후과', '피부과'], items: [], pageFrom: 1, scanned: 0, totalCount: 0,
          done: false, fromDate: '', message: '', warnings: [], keyGuide: null, error: '', loadedKey: false };
        var STATE = { clients: [], user: {담당자명: '최충의'}, guestMode: false, today: '2026-11-29' };
        var GUEST_LOCK_MSG = '🔒 승인된 회원 전용 기능입니다';
        var SERVER_REDEPLOY_HINT = '시트 서버(Code.gs)가 예전 버전입니다.';
        function isMissingFunctionError_(e) { return /허용되지 않은 함수|NOT_ALLOWED/.test(String((e && e.message) || e)); }
        function friendlyError_(e) { return String((e && e.message) || e); }
        function showToast(m) { __toast = String(m); }
        function esc(s) { return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;'); }
        function fmtNum(n) { var v = Math.round(Number(n || 0)); return String(v).replace(/\B(?=(\d{3})+(?!\d))/g, ','); }
        function safeHttpUrl_(u) { var s = String(u == null ? '' : u).trim(); return /^https?:\/\//i.test(s) ? s : ''; }
        var __toast = '', __modalOpened = 0, __els = {};
        function el_(id) { if (!__els[id]) __els[id] = { innerHTML: '', textContent: '', value: '',
          style: {}, setAttribute: function () {}, classList: { add: function () {}, remove: function () {} } }; return __els[id]; }
        var document = { getElementById: function (id) { return el_(id); }, querySelector: function () { return null; } };
        function openClientModal() { __modalOpened++; }
        """)
        for _n in ['radarSummary_', 'radarCardHtml_', 'radarBodyHtml_', 'renderRadarBody_',
                   'toggleRadarPanel', 'radarSetRegion', 'radarSetMonths', 'radarToggleDept',
                   'radarClearDepts', 'registerClinicFromRadar', 'loadNewClinics']:
            _b = extract_fn(js, _n)
            check(_b is not None, 'v1.34 함수를 찾지 못했습니다: %s' % _n)
            if _b:
                c37.eval(_b)

        _rcard = _q34(c37.eval('radarCardHtml_()'))
        check('🆕 부산·경남 신규 개원 의원' in _rcard, '레이더 카드 제목이 없습니다')
        check('id="radar-body" style="display:none;"' in _rcard, '레이더 카드가 기본 접힘이 아닙니다')
        check('id="radar-caret">펼치기 ▼' in _rcard, '레이더 카드 펼치기 버튼이 없습니다')
        _rbody = _q34(c37.eval('radarBodyHtml_()'))
        for _need in ['🔎 신규 개원 조회', '최근 3개월', '내과', '이비인후과', '아직 조회하지 않았습니다']:
            check(_need in _rbody, '레이더 화면에 %s 가 없습니다' % _need)

        c37.eval(r"""
        RADAR.loadedKey = true; RADAR.done = false; RADAR.scanned = 1200; RADAR.totalCount = 2600;
        RADAR.items = [
          { 요양기관명: '부산신내과의원', 요양기호: 'YKI1', 종별: '의원', 진료과목: '내과',
            전화번호: '051-700-1001', 주소: '부산광역시 동래구 명륜로 12', 개설일: '2026-11-10',
            시도: '부산', 시군구: '동래구', 등록여부: '', 거래처코드: '' },
          { 요양기관명: '해운대맑은이비인후과의원', 요양기호: 'YKI2', 종별: '의원', 진료과목: '이비인후과',
            전화번호: '051-700-1002', 주소: '부산광역시 해운대구 좌동로 88', 개설일: '2026-10-05',
            시도: '부산', 시군구: '해운대구', 등록여부: 'Y', 거래처코드: 'S050' }
        ];
        RADAR.message = '부산 2026-08-31 이후 개설 의원 2곳 (아직 다 훑지 않았습니다 — [더 찾기]를 누르면 이어서 찾습니다)';
        """)
        _rbody2 = _q34(c37.eval('radarBodyHtml_()'))
        for _need in ['부산신내과의원', '해운대맑은이비인후과의원', '➕ 거래처 등록', '등록됨 S050',
                      '2026-11-10', '051-700-1001', '➕ 더 찾기', '지금까지 1,200곳 확인']:
            check(_need in _rbody2, '레이더 결과 화면에 %s 가 없습니다' % _need)
        check('2곳' in _q34(c37.eval('radarSummary_()')), '레이더 요약이 건수를 보여 주지 않습니다')

        # ➕ 거래처 등록 → 기존 신규 거래처 모달에 자동 채우기
        c37.eval('registerClinicFromRadar(0);')
        check(int(_q34(c37.eval('__modalOpened'))) == 1, '거래처 등록 모달이 열리지 않습니다')
        for _fid, _val in [('c-name', '부산신내과의원'), ('c-dist', '의원'), ('c-dept', '내과'),
                           ('c-phone', '051-700-1001'), ('c-addr', '부산광역시 동래구 명륜로 12')]:
            check(_q34(c37.eval("__els['%s'].value" % _fid)) == _val,
                  '레이더 → 거래처 등록 칸(%s)이 채워지지 않았습니다' % _fid)
        check('신규 개설 2026-11-10' in _q34(c37.eval("__els['c-memo'].value")), '메모에 개설일이 없습니다')
        # 이미 등록된 곳은 모달을 열지 않고 알려만 줍니다
        c37.eval("__modalOpened = 0; __toast = ''; registerClinicFromRadar(1);")
        check(int(_q34(c37.eval('__modalOpened'))) == 0, '이미 등록된 병원인데 등록 모달을 엽니다')
        check('이미 등록된 거래처' in _q34(c37.eval('__toast')), '이미 등록된 병원 안내가 없습니다')

        # 서버가 v1.33 이하일 때 안내 (unknown action)
        check('getNewClinicsBusanGyeongnam' in js and "runServer('getNewClinicsBusanGyeongnam'" in js,
              '레이더가 서버 함수를 부르지 않습니다')
        check('SERVER_REDEPLOY_HINT + ' in js, '서버 재배포 안내 연결이 없습니다')
        check('허용되지 않은 함수' in js or 'isMissingFunctionError_' in js, 'unknown action 안내가 없습니다')

        # (정적) 메뉴·화면 연결
        check('radarCardHtml_() +' in js, '거래처 등록/관리 화면에 레이더 카드가 없습니다')
        check('printSwitchCompare' in js and '🔄 스위칭 비교표' in js, '스위칭 비교표 버튼이 없습니다')
        check('printCutPreventionBriefing' in js and '🖨️ 삭감 예방 브리핑' in js, '삭감 예방 브리핑 버튼이 없습니다')
        check('noticeAlertBadgeHtml_' in js and '⚠️ 삭감/고시 ' in js, '삭감·고시 배지가 없습니다')
        _page_html34 = open(os.path.join(PROJECT, 'index.html'), encoding='utf-8').read()
        check('id="notice-alert-modal"' in _page_html34, '삭감·고시 기록 모달이 없습니다')
        check('loadNoticeAlertIndex' in js and 'loadSwitchOriginals_' in js, '색인을 미리 받지 않습니다')
    except ImportError:
        print('(quickjs 없음 — v1.34 기능 실행 검사 생략: pip install quickjs)')

    # ================================================================ v1.35
    #  📑 고시 · 삭감 자료실 탭 분리 — 메뉴 순서(약 검색 → 새 탭 → 처방 셋팅) · 처방 셋팅 정리 · 배지 → 새 탭
    try:
        import quickjs

        # ---------- ① 메뉴 등록 · 순서 (사이드바·모바일 하단·비회원 미리보기가 모두 APP_MENUS 를 따름) ----------
        _menu35 = js[js.index('const APP_MENUS = ['):]
        _menu35 = _menu35[:_menu35.index('\n   ];')]
        _ids35 = re.findall(r"\n       id: '([a-z]+)',", _menu35)
        check(_ids35[:11] == ['board', 'clients', 'clientinfo', 'perf', 'settle', 'drug', 'notice', 'guide',
                              'prescription', 'switchboard', 'injectset'],
              '메뉴 순서(약 검색 → 고시·삭감 자료실 → 처방 셋팅)가 다릅니다: %s' % _ids35)
        _entry35 = re.search(r"\{\s*\n\s*id: 'notice',(.*?)\n     \}", _menu35, re.S)
        check(bool(_entry35), 'APP_MENUS 에 고시 · 삭감 자료실 메뉴가 없습니다')
        if _entry35:
            for _needle in ["label: '고시 · 삭감 자료실'", "shortLabel: '고시'", "icon: '📑'",
                            'render: renderNoticePage', 'onEnter: loadNoticeModule']:
                check(_needle in _entry35.group(1), '고시·삭감 자료실 메뉴에 %s 가 없습니다' % _needle)
            check('masterOnly' not in _entry35.group(1), '고시·삭감 자료실이 MASTER 전용으로 잠겨 있습니다')
        check('function renderNoticePage' in js and 'function loadNoticeModule' in js,
              '고시 · 삭감 자료실 화면 함수가 없습니다')
        check('groupsFor_()' in (extract_fn(js, 'buildNavMenus') or '') and
              'groupTabs_' in (extract_fn(js, 'buildNavMenus') or ''),
              '사이드바 메뉴가 대분류·중분류 묶음을 따르지 않습니다')
        check('groupsFor_()' in (extract_fn(js, 'guestNavHtml_') or ''),
              '비회원 미리보기 메뉴가 대분류·중분류 묶음을 따르지 않습니다')

        # ---------- ② 처방 셋팅에서는 두 카드 + 급여·삭감 가이드가 빠졌는지 (v1.36) ----------
        _oral35 = extract_fn(js, 'renderGuideOralHtml_') or ''
        check(_oral35 != '', '처방 셋팅 화면 함수를 찾지 못했습니다')
        check('noticeDocCardHtml_()' not in _oral35 and 'noticeArchiveCardHtml_()' not in _oral35,
              '처방 셋팅에 고시문 카드·자료실 아카이브가 남아 있습니다')
        check('guide-coverage' not in _oral35 and 'notice-coverage' not in _oral35,
              'v1.36 — 처방 셋팅에 심평원 급여·삭감 주의 가이드 카드가 남아 있습니다')
        check("id=\"guide-body\"" in _oral35, '처방 셋팅의 추천 자리가 빠졌습니다')
        check('noticeRestoreUi_()' not in (extract_fn(js, 'renderGuidePage') or ''),
              '처방 셋팅 화면이 아직 자료실 카드를 되살리려 합니다')
        check('급여·삭감 주의 가이드' in js and 'renderCoverageCard' in js,
              '자료실의 심평원 급여·삭감 주의 가이드가 사라졌습니다')
        _notice35 = extract_fn(js, 'renderNoticePage') or ''
        check('notice-coverage' in _notice35 and 'loadCoverageNotes()' in _notice35,
              'v1.36 — 고시·삭감 자료실이 급여·삭감 주의 가이드 카드를 그리지 않습니다')
        if 'notice-coverage' in _notice35:
            check(_notice35.index('notice-coverage') < _notice35.index('noticeDocCardHtml_()')
                  < _notice35.index('noticeArchiveCardHtml_()'),
                  'v1.36 — 자료실 화면 순서(급여·삭감 가이드 → 고시문 읽기 → 아카이브)가 다릅니다')

        # ---------- ③ 배지 모달의 [📚 자료실에서 보기] → 새 탭 ----------
        _open35 = extract_fn(js, 'openNoticeArchiveFor') or ''
        check("STATE.activeMenu !== 'notice'" in _open35 and "switchMenu('notice')" in _open35,
              '자료실에서 보기가 고시 · 삭감 자료실 탭으로 이동하지 않습니다')
        check("'guide'" not in _open35, '자료실에서 보기가 아직 처방 셋팅으로 갑니다')
        check('openNoticeArchiveFor' in (extract_fn(js, 'noticeAlertRecordHtml_') or ''),
              '배지 모달에 [📚 자료실에서 보기] 버튼이 없습니다')

        # ---------- ④ 화면 실행 — 새 탭이 두 카드를 그리고, 이전 상태를 되살리는지 ----------
        c40 = quickjs.Context()
        c40.eval(r"""
        var __toast = '', __menu = '', __rendered = 0, __restored = 0, __alertIdx = 0;
        var STATE = { settings: {}, clients: [{거래처코드: 'S001', 거래처명: '테스트내과의원'}],
                      products: [{제품명: '아모잘탄정'}], guestMode: false, activeMenu: 'guide',
                      isMaster: false, geminiConfigured: false, today: '2026-11-29' };
        function showToast(m) { __toast = String(m); }
        function switchMenu(id) { __menu = String(id); }
        function renderActiveMenu() { __rendered++; }
        function loadNoticeAlertIndex() { __alertIdx++; }
        function esc(s) { return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;'); }
        function noticeDocCardHtml_() { return '<div id="notice-card">📑 고시문 · 삭감통보서 자동 읽기</div>'; }
        function noticeArchiveCardHtml_() { return '<div id="notice-archive-card">📚 분석·교육 자료 아카이브</div>'; }
        function noticeRestoreUi_() { __restored++; }
        var __covLoads = 0;
        function loadCoverageNotes() { __covLoads++; }
        var __archiveLoads = 0;
        function loadNoticeArchive() { __archiveLoads++; }
        var document = { getElementById: function () { return null; }, querySelector: function () { return null; } };
        function setTimeout(fn, ms) {}
        var NOTICE_ARCHIVE = { open: false, loaded: true, busy: false, expanded: '', items: [] };
        """)
        for _n in ['renderNoticePage', 'loadNoticeModule', 'openNoticeArchiveFor']:
            _b = extract_fn(js, _n)
            check(_b is not None, 'v1.35 함수를 찾지 못했습니다: %s' % _n)
            if _b:
                c40.eval(_b)

        # 새 탭 화면 — 제목·설명 + ① 읽기 카드 ② 아카이브 카드 순서, 이전 선택 되살리기
        c40.eval("var __box = { innerHTML: '' }; renderNoticePage(__box);")
        _page35 = _q34(c40.eval('__box.innerHTML'))
        for _need in ['📑 고시 · 삭감 자료실', 'notice-coverage', 'notice-card', 'notice-archive-card',
                      '🧭 처방 셋팅으로 가기', 'switchMenu(\'guide\')']:
            check(_need in _page35, '고시·삭감 자료실 화면에 %s 가 없습니다' % _need)
        check(_page35.find('notice-coverage') < _page35.find('notice-card') < _page35.find('notice-archive-card'),
              'v1.36 — 고시·삭감 자료실의 카드 순서(급여·삭감 가이드 → 읽기 → 아카이브)가 다릅니다')
        check(int(_q34(c40.eval('__covLoads'))) >= 1, '자료실 화면이 급여·삭감 가이드를 불러오지 않습니다')
        check(int(_q34(c40.eval('__restored'))) == 1, '화면을 그린 뒤 이전 작업(파일·초안)을 되살리지 않습니다')

        # 메뉴 진입 — 화면을 그리고 배지 색인을 갱신
        c40.eval("STATE.activeMenu = 'notice'; loadNoticeModule();")
        check(int(_q34(c40.eval('__rendered'))) == 1 and int(_q34(c40.eval('__alertIdx'))) == 1,
              '고시·삭감 자료실 진입 시 화면·배지 색인을 준비하지 않습니다')

        # ⚠️ 배지 모달의 [📚 자료실에서 보기] → 새 탭으로 전환하며 그 기록을 펼치기
        c40.eval("STATE.activeMenu = 'guide'; __menu = ''; openNoticeArchiveFor('A1');")
        check(_q34(c40.eval('__menu')) == 'notice', '자료실에서 보기가 고시 · 삭감 자료실 탭을 열지 않습니다')
        check(bool(_q34(c40.eval('NOTICE_ARCHIVE.open'))) and _q34(c40.eval('NOTICE_ARCHIVE.expanded')) == 'A1',
              '자료실에서 보기가 아카이브·기록을 펼지지 않습니다')
        # 이미 새 탭이면 메뉴 전환 없이 그 화면만 다시 그림
        c40.eval("STATE.activeMenu = 'notice'; __menu = ''; __rendered = 0; openNoticeArchiveFor('A1');")
        check(_q34(c40.eval('__menu')) == '' and int(_q34(c40.eval('__rendered'))) == 1,
              '이미 자료실 탭인데 메뉴를 다시 전환합니다')

        # 비회원 미리보기에도 새 탭이 있어야 합니다 (입력·분석은 잠금)
        _gbody35 = extract_fn(js, 'guestPreviewBody_') or ''
        check("menuId === 'notice'" in _gbody35, '비회원 미리보기에 고시·삭감 자료실 화면이 없습니다')
        _g35 = re.search(r"menuId === 'notice'\)(.*?)if \(menuId ===", _gbody35, re.S)
        if _g35:
            for _need in ['🩺 심평원 급여·삭감 주의 가이드', '📑 고시문 · 삭감통보서 자동 읽기',
                          '📚 분석·교육 자료 아카이브', 'gpBtn_', 'gpTable_']:
                check(_need in _g35.group(1), '비회원 고시·삭감 자료실 미리보기에 %s 가 없습니다' % _need)
            check(_g35.group(1).find('🩺 심평원 급여·삭감 주의 가이드') < _g35.group(1).find('📑 고시문 · 삭감통보서 자동 읽기'),
                  'v1.36 — 비회원 미리보기의 급여·삭감 가이드가 맨 위에 있지 않습니다')
            for _bad in ['onclick="noticeAnalyze(', 'onclick="loadNoticeArchive(']:
                check(_bad not in _g35.group(1), '비회원 미리보기에 실제 기능(%s)이 열려 있습니다' % _bad)

    except ImportError:
        print('(quickjs 없음 — v1.35 기능 실행 검사 생략: pip install quickjs)')

    # ================================================================ v1.38
    #  🏥 등록 거래처 목록 카드 접기/펼치기 — 위의 신규 개원·원장님 검색 카드와 같은 모양
    check('clientsListOpen: false' in js,
          'STATE 에 거래처 목록 펼침 상태(clientsListOpen)가 없습니다')
    _render38 = extract_fn(js, 'renderClientsPage') or ''
    check('const clientsOpen = Boolean(STATE.clientsListOpen);' in _render38,
          '거래처 목록 카드가 STATE 의 펼침 상태를 읽지 않습니다')
    check('STATE.clientsListOpen =' not in _render38,
          '거래처 목록 카드가 화면을 그릴 때 펼침 상태를 초기화합니다(등록·수정 후 상태 유지 안 됨)')
    for _needle, _label in [
        ('<div class="collapse-head" id="cl-head"', '접기/펼치기 머리'),
        ("id=\"cl-caret\">' + (clientsOpen ? '접기 ▲' : '펼치기 ▼')", '펼치기 ▼ 버튼'),
        ('<div class="collapse-summary muted" id="cl-summary"', '접힌 요약 줄'),
        ("id=\"client-list\"' + (clientsOpen ? '' : ' style=\"display:none;\"')", '기본 접힘 본문'),
        ('🏥 등록 거래처 목록 (', '카드 제목'),
        ('client-count-card', '카드 제목 건수'),
    ]:
        check(_needle in _render38, '거래처 목록 카드에 %s 이 없습니다' % _label)
    check('onclick="toggleClientsList()"' in _render38, '거래처 목록 카드 머리에 접기/펼치기 연결이 없습니다')
    check('aria-expanded=' in _render38, '거래처 목록 카드 머리에 aria-expanded 가 없습니다')
    check(js.count('STATE.clientsListOpen =') == 2,
          '펼침 상태를 바꾸는 곳이 [펼치기]와 검색 입력 두 곳이 아닙니다(%d곳)' % js.count('STATE.clientsListOpen ='))
    _acf38 = extract_fn(js, 'applyClientFilter') or ''
    check('expandOnQuery' in _acf38 and 'STATE.clientsListOpen = true' in _acf38,
          '검색어를 입력해도 거래처 목록 카드가 자동으로 펼쳐지지 않습니다')
    check('oninput="applyClientFilter(true)"' in js,
          '거래처 검색 입력이 자동 펼침을 부르지 않습니다')
    for _n in ['clientsListSummary_', 'updateClientsListSummary_', 'applyClientsListState_', 'toggleClientsList']:
        check(('function %s(' % _n) in js, 'v1.38 함수가 없습니다: %s' % _n)
    try:
        import quickjs
        c38 = quickjs.Context()
        c38.eval(r"""
        var STATE = { clients: [{거래처명: '가'}, {거래처명: '나'}, {거래처명: '다'}], clientSearch: '',
                      clientsListOpen: false, clientDistFilter: '', clientShowInactive: false };
        var __els = {};
        function el_(id) {
          if (!__els[id]) __els[id] = { style: {}, textContent: '', value: '', _attr: {},
            setAttribute: function (k, v) { this._attr[k] = String(v); } };
          return __els[id];
        }
        function row_(q, dist) {
          return { style: { display: '' }, _q: q, _d: dist,
            getAttribute: function (k) { return k === 'data-q' ? this._q : (k === 'data-dist' ? this._d : 'Y'); } };
        }
        var __rows = [row_('가내과', '의원'), row_('나의원', '의원'), row_('다약국', '약국')];
        var __card = { querySelectorAll: function () { return __rows; } };
        var document = {
          getElementById: function (id) { return id === 'client-card' ? __card : el_(id); },
          querySelector: function () { return null; }
        };
        """)
        for _n in ['clientsListSummary_', 'updateClientsListSummary_', 'applyClientsListState_',
                   'toggleClientsList', 'applyClientFilter']:
            _b = extract_fn(js, _n)
            check(_b is not None, 'v1.38 함수를 찾지 못했습니다: %s' % _n)
            if _b:
                c38.eval(_b)

        # 기본은 접힘 — 표는 숨고 머리에 [펼치기 ▼] + 한 줄 요약
        c38.eval('applyClientsListState_();')
        check(_q34(c38.eval("el_('client-list').style.display")) == 'none',
              '거래처 목록 카드가 기본으로 펼쳐져 있습니다')
        check(_q34(c38.eval("el_('cl-caret').textContent")) == '펼치기 ▼', '접힌 카드에 펼치기 ▼ 가 없습니다')
        check(_q34(c38.eval("el_('cl-summary').style.display")) == '',
              '접힌 카드의 요약 줄이 숨겨져 있습니다')
        check(_q34(c38.eval("el_('cl-summary').textContent")) == '전체 3곳 · 클릭해서 펼치기',
              '접힌 카드 요약이 «전체 N곳 · 클릭해서 펼치기» 형식이 아닙니다: %s'
              % _q34(c38.eval("el_('cl-summary').textContent")))
        # [펼치기 ▼] → 표가 보이고 [접기 ▲] 로 바뀜
        c38.eval('toggleClientsList();')
        check(bool(_q34(c38.eval('STATE.clientsListOpen'))), '접기/펼치기가 STATE 를 바꾸지 않습니다')
        check(_q34(c38.eval("el_('client-list').style.display")) == '', '펼쳐도 거래처 목록이 보이지 않습니다')
        check(_q34(c38.eval("el_('cl-caret').textContent")) == '접기 ▲', '펼친 카드에 접기 ▲ 가 없습니다')
        check(_q34(c38.eval("el_('cl-summary').style.display")) == 'none', '펼친 카드에 요약 줄이 남아 있습니다')
        # 다시 [접기 ▲] → 접힘
        c38.eval('toggleClientsList();')
        check(not bool(_q34(c38.eval('STATE.clientsListOpen')))
              and _q34(c38.eval("el_('client-list').style.display")) == 'none',
              '접기 ▲ 를 눌러도 다시 접히지 않습니다')
        # 검색어를 입력하면 접혀 있어도 자동으로 펼쳐지고, 걸러진 건수가 머리에 보인다
        c38.eval("el_('client-search').value = '내과'; applyClientFilter(true);")
        check(bool(_q34(c38.eval('STATE.clientsListOpen'))), '검색어를 입력해도 거래처 목록 카드가 펼쳐지지 않습니다')
        check(_q34(c38.eval("el_('client-list').style.display")) == '', '검색 시 목록 본문이 보이지 않습니다')
        check(_q34(c38.eval("el_('client-count-card').textContent")) == '1',
              '검색 후 카드 제목 건수가 걸러진 건수로 바뀌지 않습니다')
        c38.eval("STATE.clientsListOpen = true; applyClientFilter();")
        check(_q34(c38.eval("el_('cl-summary').textContent")) == '검색 결과 1곳 / 전체 3곳 · 클릭해서 펼치기',
              '접힌 요약이 걸러진 건수를 보여 주지 않습니다: %s'
              % _q34(c38.eval("el_('cl-summary').textContent")))
        # 화면을 다시 그려도(등록·수정·비활성) 펼침 상태를 건드리지 않는다 — 필터·건수 갱신을 다시 돌려도 그대로
        c38.eval("STATE.clientsListOpen = true; el_('client-search').value = ''; applyClientFilter();")
        check(bool(_q34(c38.eval('STATE.clientsListOpen')))
              and _q34(c38.eval("el_('client-list').style.display")) == '',
              '필터를 다시 적용하면 펼침 상태가 풀립니다')
        check(_q34(c38.eval("el_('cl-caret').textContent")) == '접기 ▲', '펼친 카드 표시가 유지되지 않습니다')
    except ImportError:
        print('(quickjs 없음 — v1.38 기능 실행 검사 생략: pip install quickjs)')

    # ================================================================ v1.39
    #  🔄 구버전 시트 서버 응답 시 새 기본 주소(DEFAULT_SERVER_URL)로 자동 전환 + 1회 재시도
    #   PC PWA 의 localStorage 에 LEGACY_SERVER_IDS 에 없는 또 다른 예전 배포 주소가 남아 있어도,
    #   서버가 응답에 밝힌 appVersion 이 v1.34 미만이면 그 자리에서 새 기본 주소로 갈아끼웁니다.
    check("const REQUIRED_SERVER_VERSION = 'v1.34';" in js,
          'v1.39 최소 서버 버전(REQUIRED_SERVER_VERSION = v1.34) 선언이 없습니다')
    for _n in ['compareAppVer_', 'envelopeAppVersion_', 'isLegacyServerResponse_',
               'isDefaultServerUrl_', 'syncServerUrlOnBoot_']:
        check(('function %s(' % _n) in js, 'v1.39 함수가 없습니다: %s' % _n)
    _post39 = extract_fn(js, 'postToSheetServer') or ''
    check('envelopeAppVersion_(json)' in _post39, 'POST 응답이 서버 appVersion 을 돌려주지 않습니다')
    check('result:' in _post39 and 'appVersion:' in _post39,
          'POST 응답이 { result, appVersion } 봉투가 아닙니다')
    _jsonp39 = extract_fn(js, 'jsonpGet_') or ''
    check('finish(null, res || null)' in _jsonp39, 'JSONP 응답이 봉투(appVersion)를 버리고 result 만 넘깁니다')
    _run39 = extract_fn(js, 'runServer') or ''
    check('_retriedDefault' in _run39, 'runServer 에 1회 재시도 플래그(_retriedDefault)가 없습니다')
    check('isLegacyServerResponse_' in _run39 and 'setServerUrl(DEFAULT_SERVER_URL)' in _run39,
          'runServer 가 구버전 서버 감지 시 새 기본 주소로 전환하지 않습니다')
    check('isDefaultServerUrl_()' in _run39,
          'runServer 가 «이미 새 기본 주소면 전환하지 않음» 을 확인하지 않습니다(무한 루프 위험)')
    check('syncServerUrlOnBoot_();' in (extract_fn(js, 'initApp') or ''),
          '앱 시작(initApp) 때 백그라운드 서버 버전 확인을 부르지 않습니다')
    try:
        import quickjs as _qjs39

        def _drain39(ctx, flag='__settled39', limit=400):
            for _ in range(limit):
                if ctx.eval('%s !== null' % flag) is True:
                    return True
                try:
                    ctx.execute_pending_job()
                except Exception:
                    return False
            return False

        c39 = _qjs39.Context()
        c39.eval("""
        var STATE = { guestMode: false, authToken: 'tok' };
        var localStorage = { _v: null, getItem: function () { return localStorage._v; },
                             setItem: function (k, v) { localStorage._v = v; } };
        var SERVER_URL_KEY = 'crm_server_url';
        var DEFAULT_SERVER_URL = 'https://script.google.com/macros/s/NEW_DEFAULT_ID/exec';
        var REQUIRED_SERVER_VERSION = 'v1.34';
        var LEGACY_SERVER_IDS = [];
        var READONLY_FNS = ['login', 'getBootstrapData', 'getNewClinicsBusanGyeongnam'];
        var lastToast = '';
        function showLoader() {}
        function showToast(m) { lastToast = String(m); }
        function forceLogout() {}
        function showSetupOverlay() {}
        function normalizeMakerLabels_(v) { return v; }
        function setTransport() {}
        function getTransport() { return 'auto'; }
        function isAppsScriptHost() { return false; }
        function serverError_(m) { return new Error(m); }
        """)
        for _n in ['serverDeployId_', 'getServerUrl', 'setServerUrl', 'compareAppVer_',
                   'envelopeAppVersion_', 'isLegacyServerResponse_', 'isDefaultServerUrl_',
                   'postToSheetServer', 'jsonpToSheetServer', 'runServer', 'syncServerUrlOnBoot_',
                   'pingSheetServer']:
            _b39 = extract_fn(js, _n)
            check(_b39 is not None, 'v1.39 실행 검사를 위한 함수를 찾지 못했습니다: %s' % _n)
            if _b39:
                c39.eval(_b39)

        # ① 버전 비교는 숫자 크기 기준 ('v1.9' < 'v1.34', 'v1.8' < 'v1.19')
        c39.eval('var __cmp1 = compareAppVer_(\'v1.19\', \'v1.34\');')
        check(c39.eval('__cmp1') == -1, 'compareAppVer_(v1.19, v1.34) 가 음수가 아닙니다')
        c39.eval('var __cmp2 = compareAppVer_(\'v1.8\', \'v1.34\');')
        check(c39.eval('__cmp2') == -1, 'compareAppVer_(v1.8, v1.34) 가 음수가 아닙니다(문자열 비교 오류)')
        c39.eval('var __cmp3 = compareAppVer_(\'v1.34\', \'v1.34\');')
        check(c39.eval('__cmp3') == 0, 'compareAppVer_(v1.34, v1.34) 가 0 이 아닙니다')
        c39.eval('var __cmp4 = compareAppVer_(\'v1.38\', \'v1.34\');')
        check(c39.eval('__cmp4') == 1, 'compareAppVer_(v1.38, v1.34) 가 양수가 아닙니다')
        c39.eval('var __cmp5 = compareAppVer_(\'\', \'v1.34\');')
        check(c39.eval('__cmp5 === null'), '버전이 비었을 때 compareAppVer_ 가 null 을 돌려주지 않습니다')

        # ② 구버전 응답 판정 — appVersion / «허용되지 않은 함수» 오류 / 그 외 오류 구분
        for _expr, _want, _label in [
            ("isLegacyServerResponse_({ result: {}, appVersion: 'v1.19' }, null)", True, 'appVersion v1.19'),
            ("isLegacyServerResponse_({ result: { appVersion: 'v1.8' } }, null)", True, 'result 안의 v1.8'),
            ("isLegacyServerResponse_({ result: {}, appVersion: 'v1.34' }, null)", False, 'appVersion v1.34'),
            ("isLegacyServerResponse_({ result: {}, appVersion: 'v1.39' }, null)", False, 'appVersion v1.39'),
            ("isLegacyServerResponse_(null, new Error('허용되지 않은 함수: getOriginalExamples'))", True,
             '허용되지 않은 함수 오류'),
            ("isLegacyServerResponse_(null, new Error('스크립트 함수를 찾을 수 없습니다: getOriginalExamples'))", True,
             '스크립트 함수를 찾을 수 없습니다 오류'),
            ("isLegacyServerResponse_(null, new Error('로그인이 필요합니다.'))", False, '로그인 만료 오류'),
            ("isLegacyServerResponse_({ result: {} }, null)", False, '버전 없는 정상 응답'),
        ]:
            c39.eval('var __lg = %s;' % _expr)
            check(bool(c39.eval('__lg')) is _want, '구버전 응답 판정(%s)이 틀렸습니다' % _label)

        # ③ 임의의 예전 주소가 v1.19 로 응답 → DEFAULT_SERVER_URL 로 갈아끼우고 1회 자동 재시도
        c39.eval("""
        var OLD_URL = 'https://script.google.com/macros/s/ANOTHER_OLD_DEPLOY_ID/exec';
        var calls = [];
        postToSheetServer = function (fnName, fullArgs) {
          calls.push(localStorage._v);
          if (localStorage._v === DEFAULT_SERVER_URL) {
            return Promise.resolve({ result: { success: true, tag: 'NEW' }, appVersion: 'v1.39' });
          }
          return Promise.resolve({ result: { success: true, tag: 'OLD' }, appVersion: 'v1.19' });
        };
        jsonpToSheetServer = function () { return Promise.reject(new Error('no jsonp')); };
        var __settled39 = null;
        localStorage._v = OLD_URL;
        runServer('login', ['id', 'pw'], { silent: true })
          .then(function (r) { __settled39 = { ok: true, r: r }; },
                function (e) { __settled39 = { ok: false, e: String(e && e.message) }; });
        """)
        check(_drain39(c39), 'runServer 재시도가 완료되지 않았습니다(응답 없음)')
        check(bool(c39.eval('__settled39.ok')), '예전 서버 → 새 주소 재시도가 실패로 끝났습니다')
        check(c39.eval('JSON.stringify(__settled39.r)') == '{"success":true,"tag":"NEW"}',
              '자동 재시도가 새 서버의 결과를 돌려주지 않습니다: %s' % c39.eval('JSON.stringify(__settled39.r)'))
        check(c39.eval('calls.length') == 2, '자동 재시도가 정확히 1회가 아닙니다(%s회)' % c39.eval('calls.length'))
        check(c39.eval('calls[0]') == 'https://script.google.com/macros/s/ANOTHER_OLD_DEPLOY_ID/exec'
              and c39.eval('calls[1]') == 'https://script.google.com/macros/s/NEW_DEFAULT_ID/exec',
              '재시도가 새 기본 주소로 나가지 않았습니다: %s' % c39.eval('JSON.stringify(calls)'))
        check(c39.eval('localStorage._v') == 'https://script.google.com/macros/s/NEW_DEFAULT_ID/exec',
              '구버전 응답 뒤 localStorage 주소가 새 기본 주소로 바뀌지 않았습니다')

        # ④ «허용되지 않은 함수» 오류도 같은 방식으로 전환·1회 재시도
        c39.eval("""
        calls = [];
        postToSheetServer = function () {
          calls.push(localStorage._v);
          if (localStorage._v === DEFAULT_SERVER_URL) {
            return Promise.resolve({ result: { success: true, tag: 'NEW' }, appVersion: 'v1.39' });
          }
          var e = new Error('허용되지 않은 함수: getNewClinicsBusanGyeongnam');
          return Promise.reject(e);
        };
        __settled39 = null;
        localStorage._v = OLD_URL;
        runServer('getNewClinicsBusanGyeongnam', [], { silent: true })
          .then(function (r) { __settled39 = { ok: true, r: r }; },
                function (e) { __settled39 = { ok: false, e: String(e && e.message) }; });
        """)
        check(_drain39(c39), '허용되지 않은 함수 재시도가 완료되지 않았습니다')
        check(bool(c39.eval('__settled39.ok')) and c39.eval('calls.length') == 2,
              '허용되지 않은 함수 오류에서 새 주소로 1회 재시도하지 않았습니다(%s회)' % c39.eval('calls.length'))

        # ⑤ 이미 새 기본 주소면 재시도하지 않음(무한 루프 방지) — 구버전이어도 한 번만 부르고 끝
        c39.eval("""
        calls = [];
        postToSheetServer = function () {
          calls.push(localStorage._v);
          return Promise.resolve({ result: { success: true, tag: 'OLD' }, appVersion: 'v1.19' });
        };
        __settled39 = null;
        localStorage._v = DEFAULT_SERVER_URL;
        runServer('login', ['id', 'pw'], { silent: true })
          .then(function (r) { __settled39 = { ok: true, r: r }; },
                function (e) { __settled39 = { ok: false, e: String(e && e.message) }; });
        """)
        check(_drain39(c39), '기본 주소 호출이 끝나지 않았습니다')
        check(c39.eval('calls.length') == 1, '이미 새 기본 주소인데 재시도했습니다(%s회)' % c39.eval('calls.length'))

        # ⑥ 정상(새 버전) 응답은 주소를 건드리지 않음
        c39.eval("""
        calls = [];
        postToSheetServer = function () {
          calls.push(localStorage._v);
          return Promise.resolve({ result: { success: true, tag: 'OK' }, appVersion: 'v1.39' });
        };
        __settled39 = null;
        localStorage._v = OLD_URL;
        runServer('login', ['id', 'pw'], { silent: true })
          .then(function (r) { __settled39 = { ok: true, r: r }; },
                function (e) { __settled39 = { ok: false, e: String(e && e.message) }; });
        """)
        check(_drain39(c39), '정상 응답 호출이 끝나지 않았습니다')
        check(c39.eval('calls.length') == 1
              and c39.eval('localStorage._v') == 'https://script.google.com/macros/s/ANOTHER_OLD_DEPLOY_ID/exec',
              '정상 응답인데 주소를 바꾸거나 다시 호출했습니다')

        # ⑥-b 쓰기 함수(READONLY_FNS 밖)가 예전 서버에서 «성공»한 경우 — 이미 저장됐으므로 재전송하지 않는다
        c39.eval("""
        calls = [];
        postToSheetServer = function () {
          calls.push(localStorage._v);
          if (localStorage._v === DEFAULT_SERVER_URL) {
            return Promise.resolve({ result: { success: true, tag: 'NEW' }, appVersion: 'v1.39' });
          }
          return Promise.resolve({ result: { success: true, tag: 'OLD' }, appVersion: 'v1.19' });
        };
        __settled39 = null;
        localStorage._v = OLD_URL;
        runServer('addTransaction', [{ 금액: 1 }], { silent: true })
          .then(function (r) { __settled39 = { ok: true, r: r }; },
                function (e) { __settled39 = { ok: false, e: String(e && e.message) }; });
        """)
        check(_drain39(c39), '쓰기 함수 호출이 끝나지 않았습니다')
        check(c39.eval('calls.length') == 1,
              '예전 서버에 저장이 성공했는데 같은 저장을 새 주소로 다시 보냈습니다(중복 기록 위험)')
        check(c39.eval('JSON.stringify(__settled39.r)') == '{"success":true,"tag":"OLD"}',
              '쓰기 성공 응답을 그대로 쓰지 않았습니다: %s' % c39.eval('JSON.stringify(__settled39.r)'))
        check(c39.eval('localStorage._v') == 'https://script.google.com/macros/s/NEW_DEFAULT_ID/exec',
              '쓰기 성공 응답 뒤 주소는 새 기본 주소로 바꿔 두지 않았습니다')

        # ⑥-c 쓰기 함수가 예전 서버에서 «실패»하면 새 주소로 1회 재시도 (실패했으므로 중복 위험 없음)
        c39.eval("""
        calls = [];
        postToSheetServer = function () {
          calls.push(localStorage._v);
          if (localStorage._v === DEFAULT_SERVER_URL) {
            return Promise.resolve({ result: { success: true, tag: 'NEW' }, appVersion: 'v1.39' });
          }
          return Promise.reject(new Error('허용되지 않은 함수: addTransaction'));
        };
        __settled39 = null;
        localStorage._v = OLD_URL;
        runServer('addTransaction', [{ 금액: 1 }], { silent: true })
          .then(function (r) { __settled39 = { ok: true, r: r }; },
                function (e) { __settled39 = { ok: false, e: String(e && e.message) }; });
        """)
        check(_drain39(c39), '쓰기 함수 재시도가 완료되지 않았습니다')
        check(bool(c39.eval('__settled39.ok')) and c39.eval('calls.length') == 2
              and c39.eval('JSON.stringify(__settled39.r)') == '{"success":true,"tag":"NEW"}',
              '예전 서버가 실패한 쓰기 함수를 새 주소로 재시도하지 않았습니다')

        # ⑦ 부팅 백그라운드 ping — 구버전(v1.19)이면 즉시 새 기본 주소로 갈아끼움
        c39.eval("""
        pingSheetServer = function () { return Promise.resolve({ version: 'v1.19' }); };
        localStorage._v = OLD_URL;
        syncServerUrlOnBoot_();
        """)
        for _ in range(50):
            c39.execute_pending_job()
            if c39.eval("localStorage._v === 'https://script.google.com/macros/s/NEW_DEFAULT_ID/exec'"):
                break
        check(c39.eval('localStorage._v') == 'https://script.google.com/macros/s/NEW_DEFAULT_ID/exec',
              '부팅 ping 이 구버전(v1.19) 응답을 받고도 주소를 바꾸지 않았습니다')
        c39.eval("""
        pingSheetServer = function () { return Promise.resolve({ version: 'v1.39' }); };
        localStorage._v = OLD_URL;
        syncServerUrlOnBoot_();
        """)
        for _ in range(50):
            try:
                c39.execute_pending_job()
            except Exception:
                break
        check(c39.eval('localStorage._v') == 'https://script.google.com/macros/s/ANOTHER_OLD_DEPLOY_ID/exec',
              '부팅 ping 이 최신(v1.39) 응답인데도 주소를 바꿨습니다')
    except ImportError:
        print('(quickjs 없음 — v1.39 기능 실행 검사 생략: pip install quickjs)')

    # ================================================================ v1.42
    #  💰 타사단가표 탭 — 시트 '타사단가표' 전체 목록 + 동일 성분 우리 제품 가격 비교
    #   · 제품마스터 옆 서브탭, 탭을 열면 searchThirdPartyPrices('', 200) 로 전체를 받아 캐시
    #   · 비교는 낱개 단가 기준 · 더 저렴한 쪽 금액을 빨간색(.tp-cheap)으로
    check(r"switchTurnoverTab(\'tp\')" in js, '타사단가표 서브탭 버튼이 없습니다')
    check('>타사단가표' in js, '서브탭 이름(타사단가표)이 없습니다')
    check('제품마스터 (' in js and "sub === 'tp'" in js, '제품마스터 옆 타사단가표 탭 분기가 없습니다')
    check("runServer('searchThirdPartyPrices', ['', 200])" in js,
          "타사단가표 전체 로드 호출(searchThirdPartyPrices('', 200))이 없습니다")
    check("'searchThirdPartyPrices'" in js and 'READONLY_FNS' in js, '타사단가표 로드가 읽기전용 재시도 목록에 없습니다')
    for _n in ['switchTurnoverTab', 'loadTpModule', 'renderTpTab', 'applyTpFilter', 'setTpFilter',
               'tpPackQty_', 'tpUnitOf_', 'tpOurUnit_', 'tpCmpOf_', 'tpCmpText_', 'tpIngKey_',
               'tpDoseTokens_', 'tpPairScore_', 'tpProductList_', 'tpBuildGroups_', 'tpTierText_',
               'tpDiscount_', 'tpGroupName_',
               'tpCmpHtml_', 'tpGroupHtml_', 'tpGroupHay_']:
        check(('function %s(' % _n) in js or ('async function %s(' % _n) in js, 'v1.42 함수가 없습니다: %s' % _n)
    # 검색창 + 필터 칩 4종
    check('id="tp-search"' in js, '타사단가표 검색창이 없습니다')
    for _lab in ["chip('', '전체'", "chip('tp', '타사가 저렴'", "chip('our', '우리가 저렴'", "chip('matched', '동일성분 있음'"]:
        check(_lab in js, '타사단가표 필터 칩이 없습니다: %s' % _lab)
    # 데스크톱 표 · 폰 카드 (가로 스크롤 없이)
    check('class="table-wrap desktop-table tp-raw"><table class="tp-table"' in js,
          '타사단가표 목록이 데스크톱 전용 표(.desktop-table)로 감싸지지 않았습니다')
    check('class="mobile-cards tp-raw"' in js, '타사단가표 모바일 카드 목록이 없습니다')
    # 더 저렴한 금액 빨간색 — #dc2626 · 폰 다크모드 #ef4444 · 굵게
    _cheap42 = re.search(r'\n\s*\.tp-cheap \{([^}]*)\}', raw)
    check(bool(_cheap42), '빨간색 강조 스타일(.tp-cheap)이 없습니다')
    if _cheap42:
        check('color: #dc2626' in _cheap42.group(1), '빨간색 강조가 #dc2626 이 아닙니다: %s' % _cheap42.group(1).strip())
        check('font-weight: 700' in _cheap42.group(1), '빨간색 강조가 굵은 글씨(font-weight: 700)가 아닙니다')
    _cheapdark42 = re.search(r'@media \(prefers-color-scheme: dark\) \{ \.tp-cheap \{([^}]*)\}', raw)
    check(bool(_cheapdark42) and '#ef4444' in _cheapdark42.group(1), '다크모드용 빨간색(#ef4444)이 없습니다')
    check("cmp.cheaper === 'tp' ? ' tp-cheap' : ''" in js and "cmp.cheaper === 'our' ? ' tp-cheap' : ''" in js,
          '더 저렴한 쪽(타사/우리)에만 빨간색을 붙이는 분기가 없습니다')
    # 비회원 미리보기 — 안내/샘플 표
    check("gpCard_('💰 타사단가표'" in js, '비회원 미리보기에 타사단가표 안내 카드가 없습니다')
    check('동일 성분 우리 제품과의 가격 비교' in js, '비회원 미리보기 안내 문구가 없습니다')

    try:
        import quickjs as _qjs42

        def _v42(v):
            return v.decode() if isinstance(v, bytes) else v

        c42 = _qjs42.Context()
        check(load_ing_ctx(c42, js), 'v1.42 실행 검사용 공통 함수(esc·ingLabel_)를 넣지 못했습니다')
        _fn42 = extract_fn(js, 'fmtNum')
        check(_fn42 is not None, 'fmtNum 을 추출하지 못했습니다')
        if _fn42:
            c42.eval(_fn42)
        _salt42 = re.search(r'\n\s*const TP_SALT_WORDS_ = \{.*?\};', js, re.S)
        check(bool(_salt42), '업·수화물 꼬리표 표(TP_SALT_WORDS_)가 없습니다')
        if _salt42:
            c42.eval(_salt42.group(0))
        for _n in ['tpPackQty_', 'tpUnitOf_', 'tpOurUnit_', 'tpCmpOf_', 'tpCmpText_', 'tpIngKey_',
                   'tpDoseTokens_', 'tpPairScore_', 'tpProductList_', 'tpBuildGroups_', 'tpTierText_',
                   'tpDiscount_', 'tpGroupName_',
                   'tpCmpHtml_', 'tpGroupHtml_', 'tpGroupHay_']:
            _b42 = extract_fn(js, _n)
            check(_b42 is not None, 'v1.42 실행 검사를 위한 함수를 찾지 못했습니다: %s' % _n)
            if _b42:
                c42.eval(_b42)

        # (1) 규격 → 포장 낱개 수
        for spec, want in [('10V', 10), ('50A', 50), ('4PFS', 4), ('1EA', 1),
                           ('1백(1bx=50백)', 1), ('1병(1bx=20)', 1), ('2ml/50A[PP]', 50),
                           ('10ml*25amp', 25), ('5ml*20amp', 20), ('110ml*20bag', 20),
                           ('1vial', 1), ('5갑 적용', 5), ('박스', 1)]:
            got = _v42(c42.eval('tpPackQty_(%s)' % json.dumps(spec, ensure_ascii=False)))
            check(got == want, '규격 포장 수량 %r → %r (기대 %r)' % (spec, got, want))

        # (2) 낱개 단가 — 낱개가 우선 · 없으면 단가÷포장수량 · 펜/키트는 포장가 나누기
        def _unit42(row):
            return _v42(c42.eval('tpUnitOf_(%s)' % json.dumps(row, ensure_ascii=False)))
        check(_unit42({'규격': '2ml*50amp', '단가': 18150, '낱개가': 363}) == 363,
              '낱개가가 있으면 그 값을 쓰지 않았습니다')
        check(_unit42({'규격': '6ml*10amp', '단가': 18700, '낱개가': ''}) == 1870,
              '낱개가가 없을 때 단가÷포장수량을 쓰지 않았습니다')
        check(_unit42({'규격': '2.5mg/0.5ml 4PEN', '단가': 274000, '낱개가': 274000}) == 68500,
              '펜(4PEN)은 포장가를 낱개로 나눠야 합니다')
        check(_unit42({'규격': '100ml*10vial', '단가': 39600, '낱개가': 3960}) == 3960,
              '관행 자료(낱개가 < 단가)를 그대로 쓰지 않았습니다')
        check(_v42(c42.eval("tpOurUnit_({ 기준단가: 16500, 규격: '25A' })")) == 660,
              '우리 품목 낱개 단가(기준단가÷규격) 계산이 틀렸습니다')

        # (3) 차액·%·문장 — 타사가 싼 경우 / 우리가 싼 경우 / 같음
        _c = json.loads(_v42(c42.eval('JSON.stringify(tpCmpOf_(2500, 1760))')))
        check(_c['diff'] == 740 and _c['cheaper'] == 'tp', '타사가 싼 경우 계산이 틀렸습니다: %s' % _c)
        check(abs(_c['pct'] - 29.6) < 0.05, '저렴 비율이 틀렸습니다: %s' % _c['pct'])
        check(_v42(c42.eval('tpCmpText_(tpCmpOf_(2500, 1760))')) == '타사가 740원 저렴 (-29.6%)',
              '타사가 저렴 문장이 다릅니다: %s' % _v42(c42.eval('tpCmpText_(tpCmpOf_(2500, 1760))')))
        check(_v42(c42.eval('tpCmpText_(tpCmpOf_(660, 770))')) == '우리 제품이 110원 저렴 (-14.3%)',
              '우리가 저렴 문장이 다릅니다: %s' % _v42(c42.eval('tpCmpText_(tpCmpOf_(660, 770))')))
        check(_v42(c42.eval('tpCmpText_(tpCmpOf_(770, 770))')) == '같은 가격', '같은 가격 문장이 없습니다')

        # (4) 성분키 정규화·규격 짝 점수
        check(_v42(c42.eval("tpIngKey_({ 성분키: 'Fursultiamine' })")) == 'fursultiamine', '성분키 소문자 정리가 없습니다')
        check(_v42(c42.eval("tpIngKey_({ 성분명: 'Ceftriaxone Sodium Hydrate 1g' })")) == 'ceftriaxone',
              '성분명 정규화(업·수화물·함량 제거)가 틀렸습니다')
        _same = _v42(c42.eval("tpPairScore_({ 제품명: '마시주사10%/5ml/20A', 규격: '25A' }, { 제품명: '마시주사 10% 5ml(마그네슘)', 성분명: '마그네슘', 규격: '5ml*20amp' })"))
        check(float(_same) >= 0.5, '같은 규격(5ml) 짝 점수가 너무 낮습니다: %s' % _same)
        _diff = _v42(c42.eval("tpPairScore_({ 제품명: '마시주사10%/5ml/20A', 규격: '25A' }, { 제품명: '마시주사 10% 20ml(마그네슘)', 성분명: '마그네슘', 규격: '20ml*50btl' })"))
        check(float(_diff) < 0.5, '다른 규격(5ml vs 20ml)을 같은 짝으로 봅니다: %s' % _diff)

        # (5) 성분 묶음 → 우리 품목 비교 (타사 최저 조건 기준)
        c42.eval("""
        var STATE = {
          products: [
            { 제품명: '포비원주10ml/10A', 규격: '10A', 기준단가: 25000, 수수료율: 60, 급여구분: '비급여', 시장가: 25000, 성분명: 'Fursultiamine 100mg', 성분키: 'fursultiamine' },
            { 제품명: '마시주사10%/5ml/20A', 규격: '25A', 기준단가: 16500, 수수료율: 55, 급여구분: '급여', 시장가: 0, 성분명: 'Magnesium sulfate hydrate 500mg', 성분키: 'magnesium' }
          ],
          tpData: { products: [
            { 제약사: '휴온스', 제품명: '비타메스주(마늘주사)', 성분명: '푸르설티아민(비타민B1)', 성분키: 'fursultiamine', 규격: '10ml*25amp', tiers: [
              { 제약사: '휴온스', 구분: '자사 비급여', 제품명: '비타메스주(마늘주사)', 성분명: '푸르설티아민(비타민B1)', 성분키: 'fursultiamine', 규격: '10ml*25amp', 수량조건: '1감 이상', 할인율: '-', 단가: 110000, 낱개가: 4400 },
              { 제약사: '휴온스', 구분: '자사 비급여', 제품명: '비타메스주(마늘주사)', 성분명: '푸르설티아민(비타민B1)', 성분키: 'fursultiamine', 규격: '10ml*25amp', 수량조건: '100앰플 이상', 할인율: '60%', 단가: 44000, 낱개가: 1760 }
            ] },
            { 제약사: '휴온스', 제품명: '마시주사 10% 5ml(마그네슘)', 성분명: '마그네슘', 성분키: 'magnesium', 규격: '5ml*20amp', tiers: [
              { 제약사: '휴온스', 구분: '자사 비급여', 제품명: '마시주사 10% 5ml(마그네슘)', 성분명: '마그네슘', 성분키: 'magnesium', 규격: '5ml*20amp', 수량조건: '5감 이상', 할인율: '25%', 단가: 15400, 낱개가: 770 },
              { 제약사: '휴온스', 구분: '자사 비급여', 제품명: '마시주사 10% 5ml(마그네슘)', 성분명: '마그네슘', 성분키: 'magnesium', 규격: '5ml*20amp', 수량조건: '10감 이상', 할인율: '30%', 단가: 13200, 낱개가: 660 }
            ] },
            { 제약사: '녹십자웰빙', 제품명: '지씨아르기닌 25ml', 성분명: '아르기닌', 성분키: 'l-arginine', 규격: '25ml*10vial', tiers: [
              { 제약사: '녹십자웰빙', 구분: '타사', 제품명: '지씨아르기닌 25ml', 성분명: '아르기닌', 성분키: 'l-arginine', 규격: '25ml*10vial', 수량조건: '10vial 1통', 할인율: '', 단가: 198000, 낱개가: 19800 }
            ] }
          ] }
        };
        """)
        _groups = json.loads(_v42(c42.eval('JSON.stringify(tpBuildGroups_())')))
        check(len(_groups) == 3, '타사단가표 성분 묶음 수가 다릅니다: %d' % len(_groups))
        check(_groups[0]['matched'] is True and _groups[1]['matched'] is True, '동일성분 있는 성분이 먼저 오지 않습니다')
        _cm = _groups[0]['cmps'][0] if _groups[0]['cmps'] else {}
        check(_cm.get('ourUnit') == 2500, '우리 낱개 단가가 2,500 이 아닙니다: %s' % _cm.get('ourUnit'))
        check(_cm.get('tpUnit') == 1760, '타사 최저 낱개 단가가 1,760 이 아닙니다: %s' % _cm.get('tpUnit'))
        check(_cm.get('cmp', {}).get('cheaper') == 'tp', '타사가 더 싼 것으로 나오지 않았습니다')
        check(_cm.get('tier', {}).get('수량조건') == '100앰플 이상', '타사 최저 조건을 고르지 않았습니다')
        _cm2 = _groups[1]['cmps'][0] if _groups[1]['cmps'] else {}
        check(_cm2.get('cmp', {}).get('diff') == 0, '마그네슘 같은 값을 «같은 가격»으로 보지 않았습니다')

        # (6) 비교 카드 — 더 싼 쪽 금액만 빨갛게
        _html_tp = _v42(c42.eval('tpCmpHtml_(tpBuildGroups_()[0].cmps[0])'))
        check('tp-cheap' in _html_tp and '1,760원</span>' in _html_tp,
              '타사가 싼 경우 타사 금액(1,760원)이 빨간색으로 나오지 않습니다')
        check("class=\"tp-price tp-cheap\">1,760원" in _html_tp, '빨간색 강조가 낱개 금액에 붙지 않았습니다')
        check("class=\"tp-price\">2,500원" in _html_tp, '비싼 쪽(우리 2,500원)에 빨간색이 묻었습니다')
        check('타사가 740원 저렴 (-29.6%)' in _html_tp, '비교 문장이 카드에 없습니다')
        _html_our = _v42(c42.eval("tpCmpHtml_({ our: { 제품명: '에이치피셀비타란주/3ml', 규격: '3ml/10V', 기준단가: 96160 }, ourUnit: 9616, tp: { 제약사: '휴온스', 제품명: '리비탑렉스주(연어주사)', 규격: '3ml*10vial' }, tier: { 수량조건: '100감 이상', 할인율: '50%', 단가: 55000 }, tpUnit: 14580, cmp: tpCmpOf_(9616, 14580) })"))
        check('우리 제품이 4,964원 저렴 (-34.0%)' in _html_our, '우리가 싼 경우 문장이 다릅니다: %s' % _html_our[:260])
        check("class=\"tp-price tp-cheap\">9,616원" in _html_our, '우리가 싼 경우 우리 금액이 빨간색이 아닙니다')
        check("class=\"tp-price\">14,580원" in _html_our, '비싼 쪽(타사 14,580원)에 빨간색이 묻었습니다')
        _html_grp = _v42(c42.eval('tpGroupHtml_(tpBuildGroups_()[0])'))
        check('desktop-table' in _html_grp and 'tp-table' in _html_grp and 'mobile-cards' in _html_grp and 'tp-card' in _html_grp,
              '성분 묶음에 데스크톱 표·폰 카드가 함께 없습니다')
        check('data-cheaper=' in _html_grp and 'data-matched="1"' in _html_grp, '필터용 성분 묶음 표시가 없습니다')
        check(_v42(c42.eval('tpTierText_({ 수량조건: "1감 이상", 할인율: "25%", 단가: 15400, 낱개가: 770, 규격: "5ml*20amp" })')) == '1감 이상 25% 15,400원 (770원)',
              '수량조건 표기가 다릅니다: %s' % _v42(c42.eval('tpTierText_({ 수량조건: "1감 이상", 할인율: "25%", 단가: 15400, 낱개가: 770, 규격: "5ml*20amp" })')))
        # 할인율은 시트가 숫자(0.53)로 내려도 53% 로, 단가가 비어 있으면 «협의» 로
        check(_v42(c42.eval('tpDiscount_(0.53)')) == '53%', '할인율 0.53 이 53%% 로 바뀌지 않습니다: %s' % _v42(c42.eval('tpDiscount_(0.53)')))
        check(_v42(c42.eval('tpDiscount_("60%")')) == '60%', '이미 퍼센트인 할인율을 건드렸습니다')
        check(_v42(c42.eval('tpDiscount_("-")')) == '', '할인율 - 는 빈 값이어야 합니다')
        check(_v42(c42.eval('tpTierText_({ 수량조건: "20감 이상", 할인율: 0.53, 단가: 30800, 낱개가: 3080, 규격: "100ml*10vial" })')) == '20감 이상 53% 30,800원 (3,080원)',
              '숫자 할인율 표기가 다릅니다: %s' % _v42(c42.eval('tpTierText_({ 수량조건: "20감 이상", 할인율: 0.53, 단가: 30800, 낱개가: 3080, 규격: "100ml*10vial" })')))
        check(_v42(c42.eval('tpTierText_({ 수량조건: "200BOX", 할인율: "협의", 단가: 0, 낱개가: 0, 규격: "10vial*1box" })')) == '200BOX 협의',
              '가격 미정 조건이 «협의» 로 나오지 않습니다: %s' % _v42(c42.eval('tpTierText_({ 수량조건: "200BOX", 할인율: "협의", 단가: 0, 낱개가: 0, 규격: "10vial*1box" })')))
        # 영문 약어 성분은 한글 음차를 붙이지 않는다 (PDRN → «PDRN (으으으으)» 금지)
        check(_v42(c42.eval("tpGroupName_({ 성분명: 'PDRN', key: 'pdrn' })")) == 'PDRN',
              '영문 약어 성분에 이상한 한글 음차가 붙었습니다: %s' % _v42(c42.eval("tpGroupName_({ 성분명: 'PDRN', key: 'pdrn' })")))
    except ImportError:
        print('(quickjs 없음 — v1.42 기능 실행 검사 생략: pip install quickjs)')

    # ================================================================ v1.44
    #  📸 처방 사진 판독 · 자동 입력 · 드라이브 자동 저장 · 처방 증빙 사진함
    check('id="rx-photo-card"' in js or 'rxPhotoCardHtml_' in js, '처방전 화면의 사진 카드가 없습니다')
    _rxpage = extract_fn(js, 'renderPrescriptionPage') or ''
    check('rxPhotoCardHtml_()' in _rxpage, '처방전 화면이 사진 카드를 그리지 않습니다')
    check('rxPhotoRestoreUi_()' in _rxpage, '처방전 화면이 올려 둔 사진을 되살리지 않습니다')
    for _n in ['rxProofReady_', 'rxProofServerNoticeHtml_', 'rxPhotoCardHtml_', 'rxPhotoStateLabel_',
               'renderRxPhotoList', 'rxPhotoSetStatus_', 'rxPhotoRestoreUi_', 'rxPhotoPick', 'rxPhotoChosen',
               'rxPhotoRestoreRunButton_', 'rxPhotoRemove', 'rxPhotoBase64_', 'rxPhotoAnalyze',
               'rxApplyPhotoResult_', 'renderRxPhotoMiss', 'rxFindMiss', 'rxPhotoPayload_',
               'rxPhotoMarkSaved_', 'rxPhotoSaveOnly', 'renderProofPage', 'loadProofModule', 'loadProofData',
               'proofStatusBadge_', 'proofUploaderOptionsHtml_', 'renderProofBody', 'proofSetMonth',
               'proofSetClient', 'proofSetUploader', 'proofOnSearch', 'proofToggle', 'proofSelectAll',
               'proofSelectedIds_', 'proofDownloadSelected', 'proofDownloadMonth', 'proofRequestZip_',
               'proofOpenFolder', 'proofDelete']:
        check(('function %s(' % _n) in js or ('async function %s(' % _n) in js,
              'v1.44 함수가 없습니다: %s' % _n)

    # ① 사진 촬영·앨범 선택 (모바일 카메라 capture + 여러 장)
    _card = extract_fn(js, 'rxPhotoCardHtml_') or ''
    check('accept="image/*"' in _card, '사진 파일 입력에 accept="image/*" 가 없습니다')
    check('capture="environment"' in _card, '폰 카메라 촬영(capture="environment") 입력이 없습니다')
    check(re.search(r'id="rx-photo-file"[^>]*multiple', _card) is not None,
          '여러 장 선택(multiple)이 없습니다')
    check('rxPhotoPick' in _card and 'rxPhotoAnalyze()' in _card and 'rxPhotoSaveOnly()' in _card,
          '사진 카드에 찍기/판독/저장 버튼이 없습니다')

    # ② 판독 — 서버 analyzePrescriptionPhotos 호출 + 결과 반영
    _ana = extract_fn(js, 'rxPhotoAnalyze') or ''
    check("runServer('analyzePrescriptionPhotos'" in _ana, '사진 판독이 서버 analyzePrescriptionPhotos 를 부르지 않습니다')
    check('rxApplyPhotoResult_' in _ana, '판독 결과를 입력 표에 반영하지 않습니다')
    check('허용되지 않은 함수' in _ana and 'v1.44' in _ana,
          '서버가 구버전일 때 Code.gs v1.44 안내가 없습니다')
    _apply = extract_fn(js, 'rxApplyPhotoResult_') or ''
    check('STATE.rxRows.push' in _apply and 'rxPhotoMiss' in _apply,
          '판독 결과를 수량 표·확인 필요 목록에 넣지 않습니다')
    check('사진판독' in _apply, '판독한 줄에 사진 표시가 없습니다')
    _notice = extract_fn(js, 'rxProofServerNoticeHtml_') or ''
    check('v1.44' in _notice and 'Code.gs' in _notice,
          '시트 서버 v1.44 업데이트 안내 문구가 없습니다')
    _ready = extract_fn(js, 'rxProofReady_') or ''
    check("serverAtLeast_('v1.44')" in _ready, '서버 v1.44 확인이 없습니다')

    # ③ 저장 — 품목 저장 요청에 사진을 함께 (photos) + 실패해도 품목은 저장
    _save = extract_fn(js, 'saveRxRows') or ''
    check('photos: photos' in _save, '저장 요청에 사진(photos)이 실리지 않습니다')
    check("runServer('savePrescriptions'" in _save, '처방 저장 호출이 없습니다')
    check('res.proofs' in _save and 'res.proofError' in _save,
          '사진 저장 결과·실패(proofError) 안내가 없습니다')
    check('rxPhotoSaveOnly' in _save, '품목 없이 사진만 저장으로 넘기는 길이 없습니다')
    _only = extract_fn(js, 'rxPhotoSaveOnly') or ''
    check("runServer('savePrescriptionProofs'" in _only, '사진만 저장이 savePrescriptionProofs 를 부르지 않습니다')
    _payload = extract_fn(js, 'rxPhotoPayload_') or ''
    check('status === \'saved\'' in _payload or "status === 'saved'" in _payload,
          '이미 저장한 사진을 다시 보내지 않는 처리가 없습니다')

    # ④ 증빙 사진함 — 메뉴·목록·필터·다운로드(MASTER) / STAFF 본인만
    _menu44 = js[js.index('const APP_MENUS = ['):]
    _menu44 = _menu44[:_menu44.index('\n   ];')]
    _proofentry = re.search(r"\{\s*\n\s*id: 'proofs',(.*?)\n     \}", _menu44, re.S)
    check(bool(_proofentry), 'APP_MENUS 에 처방 증빙 사진함 메뉴가 없습니다')
    if _proofentry:
        for _needle in ["label: '증빙 사진함'", "shortLabel: '증빙'", "icon: '📸'",
                        'render: renderProofPage', 'onEnter: loadProofModule']:
            check(_needle in _proofentry.group(1), '증빙 사진함 메뉴에 %s 가 없습니다' % _needle)
        check('masterOnly' not in _proofentry.group(1), '증빙 사진함이 MASTER 전용으로 잠겨 있습니다(STAFF 본인 사진 확인 필요)')
    _load = extract_fn(js, 'loadProofData') or ''
    check("runServer('getPrescriptionProofs'" in _load, '사진함이 서버 목록을 부르지 않습니다')
    check('기준월' in _load and '거래처코드' in _load and '업로더' in _load,
          '사진함 필터(기준월·거래처·담당자)가 서버로 가지 않습니다')
    _body = extract_fn(js, 'renderProofBody') or ''
    check("STATE.isMaster && r.다운로드URL" in _body, 'STAFF 에게 다운로드 버튼이 보입니다(MASTER 전용이어야 함)')
    check('proofDownloadSelected' in _body and 'proofDownloadMonth' in _body,
          '선택/월 전체 ZIP 다운로드 버튼이 없습니다')
    check('본인이 올린 사진만' in _body, 'STAFF 화면의 안내가 없습니다')
    _zip = extract_fn(js, 'proofRequestZip_') or ''
    check("runServer('getPrescriptionProofZip'" in _zip, 'ZIP 다운로드가 서버를 부르지 않습니다')
    _del = extract_fn(js, 'proofDelete') or ''
    check("runServer('deletePrescriptionProof'" in _del, '사진 삭제가 서버를 부르지 않습니다')
    check('📸 처방 증빙 사진함' in js and '📸 처방 사진으로 자동 입력' in js,
          '사진 관련 화면 제목이 없습니다')

    # ⑤ 비회원 미리보기 — 새 메뉴·사진 카드도 잠금 안내만
    _gbody44 = extract_fn(js, 'guestPreviewBody_') or ''
    check("menuId === 'proofs'" in _gbody44, '비회원 미리보기에 처방 증빙 사진함이 없습니다')
    check('📸 처방 사진으로 자동 입력' in _gbody44, '비회원 미리보기에 사진 카드 구성이 없습니다')

    # ⑥ 폰(≤768px) — 사진함 카드가 2칸으로 접히고 가로 스크롤 없음
    check(re.search(r'@media \(max-width: 768px\) \{[\s\S]{0,300}?\.proof-grid \{ grid-template-columns: repeat\(2, minmax\(0, 1fr\)\);', raw) is not None,
          '폰에서 사진함 카드가 2칸으로 접히지 않습니다')

    # ⑦ 실행 검사 — 사진 상태 이름표·선택 목록·서버 안내
    try:
        import quickjs as _qjs44

        def _v44(v):
            return v.decode() if isinstance(v, bytes) else v

        c44 = _qjs44.Context()
        check(load_ing_ctx(c44, js), 'v1.44 실행 검사용 공통 함수(esc)를 넣지 못했습니다')
        for _n in ['rxPhotoStateLabel_', 'proofSelectedIds_']:
            _b44 = extract_fn(js, _n)
            check(_b44 is not None, 'v1.44 실행 검사를 위한 함수를 찾지 못했습니다: %s' % _n)
            if _b44:
                c44.eval(_b44)
        c44.eval("""
        var PROOF_STATE = { sel: { 'PF-1': true, 'PF-2': false, 'PF-3': true } };
        """)
        check(_v44(c44.eval("rxPhotoStateLabel_('saved').text")) == '저장됨', '저장됨 이름표')
        check(_v44(c44.eval("rxPhotoStateLabel_('read').text")) == '판독됨', '판독됨 이름표')
        check(_v44(c44.eval("rxPhotoStateLabel_('new').text")) == '대기', '대기 이름표')
        check(_v44(c44.eval("rxPhotoStateLabel_('saved').cls")) == 'saved', '저장됨 색 구분')
        check(_v44(c44.eval("JSON.stringify(proofSelectedIds_())")) == '["PF-1","PF-3"]',
              '선택한 사진만 골라내지 못합니다')
        c44.eval("PROOF_STATE.sel = {};")
        check(int(c44.eval("proofSelectedIds_().length")) == 0, '선택 없음')
    except ImportError:
        print('(quickjs 없음 — v1.44 실행 검사 생략: pip install quickjs)')

    # ================================================================ v1.43
    #  📋 거래처 «1장 브리핑 카드» — 기본정보 · 고시·삭감 이력 · 타사 대비 단가 이점 · 인쇄/PDF · 텍스트 복사
    #   · 진입: 거래처 상세정보 모달 · 거래처 등록/관리 목록 · 거래처 상세정보 페이지 목록
    check('id="client-brief-modal"' in raw, '1장 브리핑 모달이 없습니다')
    check('📋 1장 브리핑' in raw and 'id="cd-brief1-btn"' in raw,
          '거래처 상세정보의 [📋 1장 브리핑] 버튼이 없습니다')
    check(len(re.findall(r'openClientBriefing\(', js)) >= 4,
          '1장 브리핑 진입 버튼이 부족합니다(상세 모달·두 목록): %d' % len(re.findall(r'openClientBriefing\(', js)))
    check('📋 1장' in js, '거래처 목록의 📋 1장 버튼이 없습니다')
    check('🖨️ 1장 인쇄 / PDF' in raw and '📋 텍스트 복사' in raw,
          '1장 브리핑 모달의 인쇄·복사 버튼이 없습니다')
    for _n in ['openClientBriefing', 'briefLoadTpData_', 'briefBuildData_', 'briefClientItemKeys_',
               'briefItemKey_', 'briefIngText_', 'briefDealRows_', 'briefComparedCount_',
               'briefNoticeRow_', 'briefNoticeRows_', 'briefFallbackNotices_', 'briefPct_',
               'briefNoticeListHtml_', 'briefDealListHtml_', 'briefCardHtml_', 'renderClientBriefing_',
               'briefRetryTp', 'briefPrintHtml_', 'briefPrint', 'briefText_', 'briefCopyText']:
        check(('function %s(' % _n) in js or ('async function %s(' % _n) in js,
              'v1.43 함수가 없습니다: %s' % _n)
    # 기존 로직 재사용 — 새 서버 함수·시트 변경 없이 v1.42 타사단가표 비교와 고시삭감기록을 그대로
    check("runServer('getClientDetail', [key]" in js, '1장 브리핑이 거래처 상세(getClientDetail)를 쓰지 않습니다')
    check('tpGroupsView_()' in js, '1장 브리핑이 v1.42 타사단가표 비교(tpGroupsView_)를 재사용하지 않습니다')
    check("runServer('searchThirdPartyPrices', ['', 200]" in js, '1장 브리핑의 타사단가표 로드가 없습니다')
    check('loadNoticeAlertIndex()' in js and 'NOTICE_ALERT.items' in js,
          '1장 브리핑이 고시삭감기록(NOTICE_ALERT)을 쓰지 않습니다')
    check('printArea_(briefPrintHtml_(b))' in js, '1장 브리핑 인쇄(printArea_) 연결이 없습니다')
    check("copyText(briefText_(b)" in js, '1장 브리핑 텍스트 복사 연결이 없습니다')
    # 인쇄 — v1.34 다크모드 대응 규칙(#print-area color-scheme: light)을 그대로 쓰는지
    check('#print-area .bf-pbox > h2' in raw and '#print-area .bf-ptitle' in raw,
          '1장 브리핑 전용 인쇄 스타일이 없습니다')
    _bfcss = re.search(r'#print-area \.bf-ptitle \{([^}]*)\}', raw)
    check(bool(_bfcss) and '#111827' in _bfcss.group(1), '1장 브리핑 인쇄 제목색이 #111827 이 아닙니다')
    check('#print-area table.data td.bf-diff-our' in raw, '1장 브리핑 인쇄의 절감 강조 열이 없습니다')
    # 모바일(≤768px) — 통계 4칸 → 2칸, 정보 2열 → 1열(가로 스크롤 0)
    _bfmedia = re.search(r'@media \(max-width: 768px\) \{\s*\n\s*\.bf-stats \{([^}]*)\}', raw)
    check(bool(_bfmedia) and 'repeat(2' in _bfmedia.group(1), '폰에서 1장 브리핑 통계가 2칸으로 접히지 않습니다')
    check(re.search(r'@media \(max-width: 768px\) \{[\s\S]{0,400}?\.bf-kv \{ grid-template-columns: 1fr; \}', raw) is not None,
          '폰에서 1장 브리핑 기본정보가 1열로 접히지 않습니다(가로 스크롤 위험)')
    # v1.43 — 모바일 «당겨서 새로고침» 차단 + PWA 세로 고정
    check('html, body { overscroll-behavior-y: none; }' in raw, '모바일 당겨서 새로고침 차단(overscroll-behavior-y)이 없습니다')
    _mani = json.load(open(os.path.join(PROJECT, 'manifest.json'), encoding='utf-8'))
    check(_mani.get('orientation') == 'portrait', 'PWA 화면 방향이 세로 고정(portrait)이 아닙니다: %s' % _mani.get('orientation'))

    try:
        import quickjs as _qjs43

        def _v43(v):
            return v.decode() if isinstance(v, bytes) else v

        c43 = _qjs43.Context()
        check(load_ing_ctx(c43, js), 'v1.43 실행 검사용 공통 함수(esc·ingText_)를 넣지 못했습니다')
        for _n in ['fmtNum', 'rxCodeNorm_', 'noticeAlertNorm_', 'noticeAlertStem_', 'noticeArchiveKindKey_',
                   'noticeArchiveClip_', 'briefItemKey_', 'briefIngText_', 'briefDealRows_',
                   'briefComparedCount_', 'briefNoticeRow_', 'briefNoticeRows_', 'briefFallbackNotices_',
                   'briefPct_', 'briefNoticeListHtml_', 'briefDealListHtml_', 'briefText_',
                   'briefPrintHtml_', 'briefCardHtml_']:
            _b43 = extract_fn(js, _n)
            check(_b43 is not None, 'v1.43 실행 검사를 위한 함수를 찾지 못했습니다: %s' % _n)
            if _b43:
                c43.eval(_b43)

        c43.eval("""
        var STATE = { settings: { 회사명: '수메디팜', 담당자명: '홍길동', 담당자연락처: '010-0000-0000' }, today: '2026-11-30' };
        var NOTICE_ALERT = { loaded: true, error: '', items: [] };
        var CLIENT_BRIEF = { tpError: '' };
        var __groups = [
          { key: 'fursultiamine', 성분명: 'Fursultiamine 100mg', cmps: [
            { our: { 제품명: '포비원주10ml/10A', 보험코드: '642100120', 규격: '10A' },
              ourUnit: 2500, tp: { 제품명: '비타메스주', 제약사: '휴온스', 규격: '10ml*25amp' }, tpUnit: 3300,
              cmp: { our: 2500, tp: 3300, diff: -800, pct: 24.2, cheaper: 'our' } },
            { our: { 제품명: '비타원주', 보험코드: '642100999', 규격: '10A' },
              ourUnit: 3000, tp: { 제품명: '비타메스주', 제약사: '휴온스' }, tpUnit: 1760,
              cmp: { our: 3000, tp: 1760, diff: 1240, pct: 41.3, cheaper: 'tp' } },
            { our: { 제품명: '같은값주', 규격: '10A' }, ourUnit: 2000, tp: { 제품명: '엑스주' }, tpUnit: 2000,
              cmp: { our: 2000, tp: 2000, diff: 0, pct: 0, cheaper: '' } }
          ] },
          { key: 'magnesium', 성분명: 'Magnesium sulfate hydrate 500mg', cmps: [
            { our: { 제품명: '마시주사10%/5ml/20A', 보험코드: '642200100', 규격: '20A' },
              ourUnit: 660, tp: { 제품명: '마그네슘주', 제약사: '대웅' }, tpUnit: 990,
              cmp: { our: 660, tp: 990, diff: -330, pct: 33.3, cheaper: 'our' } }
          ] }
        ];
        var __notice = [
          { archiveId: 'A3', analyzedAt: '2026-11-20 10:00', docKind: '삭감통보서', docKindKey: 'cut',
            clientCode: 'C001', clientName: '테스트내과의원', itemName: '아모잘탄정', gist: '용량 초과 처방', summary: '요약' },
          { archiveId: 'A2', analyzedAt: '2026-11-18 09:00', docKind: '고시·공지', docKindKey: 'notice',
            clientCode: '', clientName: '', itemName: '', gist: '고시 요약', summary: '' },
          { archiveId: 'A1', analyzedAt: '2026-11-10 09:00', docKind: '삭감통보서', docKindKey: 'cut',
            clientCode: 'C002', clientName: '다른내과', itemName: '엑스정', gist: '', summary: '요약 텍스트' }
        ];
        """)

        # (1) 품목 키 — 보험코드(c:) · 이름 어간(n:)
        check(_v43(c43.eval("briefItemKey_('642100120')")) == 'c:642100120', '보험코드 품목 키가 틀렸습니다')
        check(_v43(c43.eval("briefItemKey_('포비원주10ml/10A')")) == _v43(c43.eval("briefItemKey_('포비원주 10ml/10A')")),
              '같은 품목명(공백 차이)의 키가 다릅니다')
        check(_v43(c43.eval("briefItemKey_('')")) == '', '빈 품목명 키가 빈 문자열이 아닙니다')

        # (2) 단가 이점 — «우리가 더 저렴한» 품목만, 거래처 취급 품목 먼저
        _deal_keys = _v43(c43.eval("JSON.stringify([briefItemKey_('포비원주10ml/10A')])"))
        c43.eval('var __keys = %s;' % _deal_keys)
        _rows = json.loads(_v43(c43.eval('JSON.stringify(briefDealRows_(__groups, __keys, 5))')))
        check(len(_rows) == 2, '단가 이점 품목 수가 다릅니다(우리가 저렴한 2건): %d' % len(_rows))
        check(all(r['제품명'] != '비타원주' for r in _rows), '타사가 더 저렴한 품목이 «이점» 목록에 들어갔습니다')
        check(all(r['제품명'] != '같은값주' for r in _rows), '같은 가격 품목이 «이점» 목록에 들어갔습니다')
        check(_rows[0]['제품명'] == '포비원주10ml/10A' and _rows[0]['거래처품목'] is True,
              '거래처가 취급하는 품목이 먼저 오지 않았습니다: %s' % _rows[0].get('제품명'))
        check(_rows[0]['절감'] == 800 and abs(_rows[0]['pct'] - 24.2) < 0.05,
              '절감액·절감률이 틀렸습니다: %s' % _rows[0])
        check(_rows[0]['ourUnit'] == 2500 and _rows[0]['tpUnit'] == 3300, '낱개 단가가 틀렸습니다: %s' % _rows[0])
        check(_rows[1]['제품명'] == '마시주사10%/5ml/20A' and _rows[1]['거래처품목'] is False,
              '절감률이 큰 두 번째 품목이 오지 않았습니다: %s' % _rows[1].get('제품명'))
        check(len(json.loads(_v43(c43.eval('JSON.stringify(briefDealRows_(__groups, __keys, 1))')))) == 1,
              '단가 이점 TOP 5(limit) 제한이 동작하지 않습니다')
        check(int(c43.eval('briefComparedCount_(__groups)')) == 4, '동일 성분 비교 건수 집계가 틀렸습니다')

        # (3) 고시·삭감 이력 — 거래처코드·거래처명 매칭, 없으면 최근 공통
        _mine = json.loads(_v43(c43.eval(
            "JSON.stringify(briefNoticeRows_({ 거래처코드: 'C001', 거래처명: '테스트내과의원' }, __notice, 5))")))
        check(len(_mine) == 1 and _mine[0]['id'] == 'A3', '거래처코드 매칭이 틀렸습니다: %s' % _mine)
        check(_mine[0]['종류'] == '삭감통보서' and _mine[0]['품목'] == '아모잘탄정' and '용량' in _mine[0]['취지'],
              '이력 줄(구분·품목·핵심취지)이 틀렸습니다: %s' % _mine)
        _byname = json.loads(_v43(c43.eval(
            "JSON.stringify(briefNoticeRows_({ 거래처코드: 'Z9', 거래처명: '테스트 내과의원' }, __notice, 5))")))
        check(len(_byname) == 1 and _byname[0]['id'] == 'A3', '거래처명(공백 무시) 매칭이 틀렸습니다: %s' % _byname)
        _none = json.loads(_v43(c43.eval(
            "JSON.stringify(briefNoticeRows_({ 거래처코드: 'C777', 거래처명: '없는의원' }, __notice, 5))")))
        check(_none == [], '기록이 없는 거래처에 이력이 나옵니다')
        _fb = json.loads(_v43(c43.eval('JSON.stringify(briefFallbackNotices_(__notice, [], 2))')))
        check(len(_fb) == 1 and _fb[0]['id'] == 'A2', '공통 고시 우선 선택이 틀렸습니다: %s' % _fb)
        _fb2 = json.loads(_v43(c43.eval("JSON.stringify(briefFallbackNotices_(__notice, ['A2'], 2))")))
        check(len(_fb2) == 2 and _fb2[0]['id'] == 'A3', '공통 자료 제외·최대 2건이 틀렸습니다: %s' % _fb2)
        check(_fb2[1]['취지'] == '요약 텍스트', '핵심취지가 없을 때 요약으로 채우지 않았습니다: %s' % _fb2[1])

        # (4) 카드·인쇄·텍스트 — 세 곳의 숫자가 같고, 내부 수수료는 없습니다
        c43.eval("""
        var __data = {
          client: { 거래처명: '테스트내과의원', 거래처코드: 'C001', 진료과: '내과', 유통구분: '의원', 사업유형: '개인',
                    담당자: '홍길동', 원장성함: '김원장', 취향: '커피' },
          summary: { 당월매출: 1234000, 당월수금: 500000, 현재잔고: 734000, 최근주문일: '2026-11-27',
                     누적매출: 10000000, 주문건수: 12 },
          clientKeys: __keys, notices: briefNoticeRows_({ 거래처코드: 'C001' }, __notice, 5), fallback: [],
          deals: briefDealRows_(__groups, __keys, 5), compared: briefComparedCount_(__groups),
          tpLoaded: true, detailError: '', date: '2026-11-30' };
        """)
        _card = _v43(c43.eval('briefCardHtml_(__data)'))
        for _need in ['테스트내과의원', 'C001', '① 기본 정보', '② 최근 고시·삭감 이력', '③ 타사 대비 우리 제품 단가 이점',
                      '1,234,000원', '734,000원', '아모잘탄정', '포비원주10ml/10A', '2,500원', '3,300원',
                      '절감 800원 (24.2%)', '이 거래처 취급']:
            check(_need in _card, '1장 브리핑 카드에 %s 가 없습니다' % _need)
        check('수수료' not in _card and '요율' not in _card, '1장 브리핑 카드에 내부 수수료·요율 표기가 있습니다')
        _print = _v43(c43.eval('briefPrintHtml_(__data)'))
        for _need in ['<h1>거래처 1장 브리핑</h1>', 'class="meta"', '① 최근 고시·삭감 이력',
                      '② 타사 대비 우리 제품 단가 이점', '아모잘탄정', '포비원주10ml/10A', 'bf-diff-our',
                      '수메디팜', '2026-11-30']:
            check(_need in _print, '1장 브리핑 인쇄물에 %s 가 없습니다' % _need)
        check('수수료' not in _print and '요율' not in _print, '1장 브리핑 인쇄물에 내부 수수료·요율 표기가 있습니다')
        _txt = _v43(c43.eval('briefText_(__data)'))
        for _need in ['테스트내과의원', '이번 달 매출 1,234,000원 · 수금 500,000원 · 미수 734,000원',
                      '아모잘탄정', '포비원주10ml/10A', '절감 800원 (24.2%)']:
            check(_need in _txt, '1장 브리핑 텍스트에 %s 가 없습니다' % _need)
        check('수수료' not in _txt and '요율' not in _txt, '1장 브리핑 텍스트에 내부 수수료·요율 표기가 있습니다')
        # 기록이 없고 타사단가도 아직이면 «안내» 로 — 빈 표를 그리지 않습니다
        _empty = _v43(c43.eval("briefCardHtml_({ client: { 거래처명: '빈의원', 거래처코드: 'C900' }, summary: {},"
                               " notices: [], fallback: [], deals: [], compared: 0, tpLoaded: false, date: '2026-11-30' })"))
        check('불러오는 중' in _empty, '타사단가표 로딩 안내가 없습니다')
        check('이 거래처에 등록된 삭감·고시 이력이 없습니다' in _empty, '이력 없음 안내가 없습니다')
    except ImportError:
        print('(quickjs 없음 — v1.43 기능 실행 검사 생략: pip install quickjs)')

    # ================================================================ v1.45
    #  🎯 첫 화면 '오늘 챙길 거래처' · 🧾 묶음 절감 견적서 · 🧾 이번 달 예상 정산서
    check('v1.45 — 🎯 오늘 챙길 거래처' in js, 'APP_VERSION 주석(v1.45)이 없습니다')
    for _n in ['loadTodayCare', 'careBuild_', 'todayCareAction_', 'todayCareInnerHtml_',
               'todayCareCardHtml_', 'refreshTodayCareSlot_', 'hideTodayCare', 'openCareAll',
               'goCareOrder', 'goCareCollect']:
        check(('function %s(' % _n) in js or ('async function %s(' % _n) in js,
              'v1.45 오늘 챙길 거래처 함수가 없습니다: %s' % _n)
    _board_html = extract_fn(js, 'boardPageHtml_') or ''
    check('todayCareCardHtml_()' in _board_html, '첫 화면(공지 위)에 오늘 챙길 거래처 카드가 없습니다')
    check(_board_html.index('todayCareCardHtml_') < _board_html.index('boardNoticeCardHtml_'),
          '오늘 챙길 거래처 카드가 공지사항보다 아래에 있습니다')
    _load_board = extract_fn(js, 'loadBoardModule') or ''
    check('loadTodayCare()' in _load_board, '첫 화면 진입에서 오늘 챙길 거래처를 부르지 않습니다')
    check("runServer('getTurnoverDashboard'" in (extract_fn(js, 'loadTodayCare') or ''),
          '오늘 챙길 거래처가 회전일 대시보드를 쓰지 않습니다')
    check('birthDday_' in (extract_fn(js, 'careBuild_') or ''),
          '오늘 챙길 거래처가 원장 생일(birthDday_)을 쓰지 않습니다')
    check("switchMenu('order')" in (extract_fn(js, 'goCareOrder') or '') and
          'selectOrderClient' in (extract_fn(js, 'goCareOrder') or ''),
          '회전일 항목 → 주문 화면 이동이 없습니다')
    check("switchMenu('collection')" in (extract_fn(js, 'goCareCollect') or '') and
          'selectCollectionClient' in (extract_fn(js, 'goCareCollect') or ''),
          '미수금 항목 → 수금 화면 이동이 없습니다')
    check(".care-item.rotate" in raw and ".care-item.unpaid" in raw and ".care-item.birthday" in raw,
          '오늘 챙길 거래처 카드 색 구분(CSS)이 없습니다')
    check(re.search(r'@media \(max-width: 768px\) \{\s*\.care-item \{ flex-wrap: wrap; \}', raw) is not None,
          '폰에서 오늘 챙길 거래처 카드가 접히지 않습니다')

    # 🧾 묶음 절감 견적서
    for _n in ['tpQuoteIngHtml_', 'tpQuoteKeyOf_', 'tpQuoteCandidates_', 'tpQuoteRows_', 'tpQuoteToggle', 'tpQuoteSetQty',
               'tpQuoteClear', 'tpQuoteTotals_', 'tpQuoteSumHtml_', 'tpQuoteAmtHtml_', 'setTpMode',
               'tpQuotePanelHtml_', 'tpQuotePrintHtml_', 'tpQuotePrint', 'tpQuoteToGuide', 'tpQuoteToOrder']:
        check(('function %s(' % _n) in js, 'v1.45 묶음 견적 함수가 없습니다: %s' % _n)
    _tprender = extract_fn(js, 'renderTpTab') or ''
    check("STATE.tpMode === 'quote'" in _tprender and 'tpQuotePanelHtml_()' in _tprender,
          '타사단가표 탭에 묶음 견적 모드가 없습니다')
    _tpq = extract_fn(js, 'tpQuotePanelHtml_') or ''
    check('tpQuotePrint()' in _tpq and 'tpQuoteToGuide()' in _tpq and 'tpQuoteToOrder()' in _tpq,
          '견적 화면에 인쇄·셋팅·주문 연결 버튼이 없습니다')
    check('tpMode' in extract_fn(js, 'setTpMode') or '', '견적 모드 전환이 없습니다')
    check('white-space:nowrap;' in _tpq, '폰에서 견적 제목이 단어 중간에서 끊기지 않게 하는 처리가 없습니다')
    check('class="card-title qt-head"' in _tpq, '견적 머리(제목+버튼) 묶음이 없습니다')
    check('.card-title.qt-head { flex-direction: column;' in raw,
          '폰에서 견적 버튼 줄이 아래로 내려가지 않습니다(가로 스크롤 위험)')
    _qtprint = extract_fn(js, 'tpQuotePrintHtml_') or ''
    check('printDocHtml_' in _qtprint, '견적서가 기존 A4 인쇄 틀(printDocHtml_)을 쓰지 않습니다')
    check('수수료' not in _qtprint, '견적 인쇄물에 수수료 표기가 들어 있습니다')
    check('qt-save' in _qtprint and 'qt-loss' in _qtprint, '견적 인쇄물의 절감·증가 색 구분이 없습니다')
    check('#print-area td.qt-save' in raw and '#print-area td.qt-loss' in raw,
          '견적 인쇄물의 다크모드 대응 색 규칙이 없습니다')
    check('#print-area .qt-print table.data { table-layout: fixed; }' in raw and
          '#print-area .qt-print table.data th:nth-child(8) { width: 11%; }' in raw,
          '견적 인쇄물의 칸 너비(1장에 맞춤) 규칙이 없습니다')
    check('class="qt-print"' in (extract_fn(js, 'tpQuotePrintHtml_') or ''),
          '견적 인쇄물이 .qt-print 로 감싸지지 않았습니다')
    check(re.search(r'@media \(max-width: 768px\) \{\s*\.qt-sum \{ grid-template-columns: repeat\(2,', raw) is not None,
          '폰에서 견적 합계 칸이 2칸으로 접히지 않습니다')
    check('guidePending' in (extract_fn(js, 'tpQuoteToGuide') or ''),
          '견적 → 처방 셋팅 담기 연결이 없습니다')
    check('pendingOrderProducts' in (extract_fn(js, 'tpQuoteToOrder') or ''),
          '견적 → 주문 담기 연결이 없습니다')

    # 🧾 이번 달 예상 정산서
    _menu45 = js[js.index('const APP_MENUS = ['):]
    _menu45 = _menu45[:_menu45.index('\n   ];')]
    _settle_entry = re.search(r"\{\s*\n\s*id: 'settle',(.*?)\n     \}", _menu45, re.S)
    check(bool(_settle_entry), 'APP_MENUS 에 이번 달 정산서 메뉴가 없습니다')
    if _settle_entry:
        for _needle in ["label: '정산서 · 대조'", "shortLabel: '정산'", "icon: '🧾'",
                        'render: renderSettlePage', 'onEnter: loadSettleModule']:
            check(_needle in _settle_entry.group(1), '정산서 메뉴에 %s 가 없습니다' % _needle)
    for _n in ['loadSettleModule', 'settleChangeMonth', 'settleChangeManager', 'settleToggleClient',
               'settleSetView', 'settleItemRows_', 'settleItemsTableHtml_', 'renderSettlePage',
               'settleClientCardHtml_', 'settleCsvText_', 'exportSettleCsv', 'settlePrintHtml_', 'settlePrint']:
        check(('function %s(' % _n) in js or ('async function %s(' % _n) in js,
              'v1.45 정산서 함수가 없습니다: %s' % _n)
    _setload = extract_fn(js, 'loadSettleModule') or ''
    check("runServer('getMonthlySettlement'" in _setload, '정산서가 서버 getMonthlySettlement 를 부르지 않습니다')
    _setconst = re.search(r"const SETTLE_SERVER_HINT = '([^']*)'", js)
    check('SETTLE_SERVER_HINT' in _setload and bool(_setconst) and 'v1.45' in _setconst.group(1)
          and 'Code.gs' in _setconst.group(1),
          '서버가 구버전일 때 Code.gs v1.45 안내가 없습니다')
    _setrender = extract_fn(js, 'renderSettlePage') or ''
    check('요율등급' not in _setrender and '요율등급' not in (extract_fn(js, 'settleCsvText_') or ''),
          '정산서 화면에 요율등급(내부값) 표기가 있습니다')
    check('rateNote' in _setrender and '직납기준' in _setrender,
          '정산서에 요율·직납 기준 안내가 없습니다')
    check('settleToggleClient' in _setrender and 'settleSetView' in _setrender,
          '정산서의 거래처 펼치기·품목별 전환이 없습니다')
    check('exportSettleCsv' in _setrender and 'settlePrint' in _setrender,
          '정산서의 CSV·인쇄 버튼이 없습니다')
    _setprint = extract_fn(js, 'settlePrintHtml_') or ''
    check('printDocHtml_' in _setprint, '정산서 인쇄가 기존 A4 인쇄 틀을 쓰지 않습니다')
    _gbody45 = extract_fn(js, 'guestPreviewBody_') or ''
    check("menuId === 'settle'" in _gbody45, '비회원 미리보기에 이번 달 정산서가 없습니다')

    # ---------- 실행 검사 ----------
    try:
        import quickjs as _qjs45

        def _v45(v):
            return v.decode() if isinstance(v, bytes) else v

        c45 = _qjs45.Context()
        check(load_ing_ctx(c45, js), 'v1.45 실행 검사용 공통 함수를 넣지 못했습니다')
        for _n in ['fmtNum', 'birthDday_', 'careBuild_', 'tpQuoteTotals_', 'tpQuoteAmtHtml_',
                   'printStamp_', 'printDocHtml_', 'tpQuotePrintHtml_', 'settleCsvText_',
                   'tpQuoteIngHtml_']:
            _b45 = extract_fn(js, _n)
            check(_b45 is not None, 'v1.45 실행 검사를 위한 함수를 찾지 못했습니다: %s' % _n)
            if _b45:
                c45.eval(_b45)
        c45.eval("""
        const CARE_SHOW_ = 5; const CARE_UNPAID_DAYS_ = 30; const CARE_BIRTH_DAYS_ = 7;
        var STATE = { settings: { 회사명: '수메디팜', 담당자명: '홍길동', 담당자연락처: '010-0000-0000' },
                      today: '2026-11-30', tpQuoteClient: '' };
        function findClient(code) { return null; }
        """)

        # (1) 오늘 챙길 거래처 — 세 갈래 + 중복 제거 + 5건 제한
        _today = '2026-11-30'
        _rows = [
            {'거래처코드': 'S001', '거래처명': '가내과', '당월매출': 0, '당월수금': 0, '현재잔고': 500000,
             '회전일': 999, '회전일경고기준': 100, '경고여부': True, '마지막매출일': '2026-09-20', '수금경과일': 71},
            {'거래처코드': 'S002', '거래처명': '나의원', '당월매출': 300000, '당월수금': 0, '현재잔고': 900000,
             '회전일': 90, '회전일경고기준': 100, '경고여부': False, '마지막매출일': '2026-11-05', '수금경과일': 45},
            {'거래처코드': 'S003', '거래처명': '다병원', '당월매출': 0, '당월수금': 100000, '현재잔고': 0,
             '회전일': 0, '회전일경고기준': 100, '경고여부': False, '마지막매출일': '2026-10-30', '수금경과일': 3},
        ]
        _clients = [
            {'거래처코드': 'S001', '거래처명': '가내과', '원장성함': '김가', '원장생일': '12-03', '취향': '커피'},
            {'거래처코드': 'S009', '거래처명': '라한의원', '원장성함': '이하', '원장생일': '12-02', '취향': ''},
            {'거래처코드': 'S010', '거래처명': '마요양병원', '원장성함': '박마', '원장생일': '12-20', '취향': ''},
        ]
        c45.eval('var __rows = %s; var __clients = %s;' % (
            json.dumps(_rows, ensure_ascii=False), json.dumps(_clients, ensure_ascii=False)))
        _built = json.loads(_v45(c45.eval('JSON.stringify(careBuild_(__rows, __clients, "%s", 5))' % _today)))
        _kinds = [it['kind'] for it in _built['items']]
        check(_built['counts']['rotate'] == 1, '회전일 도래(주문 없음) 집계가 틀렸습니다: %s' % _built['counts'])
        check(_built['counts']['unpaid'] == 2, '장기 미입금 집계가 틀렸습니다: %s' % _built['counts'])
        check(_built['counts']['birthday'] == 2, '생일(±7일) 집계가 틀렸습니다: %s' % _built['counts'])
        check(_kinds.count('rotate') == 1 and _kinds[0] == 'rotate', '회전일 항목이 맨 앞에 오지 않았습니다: %s' % _kinds)
        check(_kinds.count('unpaid') == 1, '미수금 항목이 중복 거래처와 함께 중복 표시됩니다: %s' % _kinds)
        check('birthday' in _kinds, '생일 항목이 없습니다: %s' % _kinds)
        _codes = [it['code'] for it in _built['items']]
        check(len(_codes) == len(set(_codes)), '한 거래처가 두 번 들어갔습니다: %s' % _codes)
        check(_codes[0] == 'S001' and _kinds[0] == 'rotate', '회전일(주문 없음)이 우선순위 1순위가 아닙니다')
        _birth = [it for it in _built['items'] if it['kind'] == 'birthday']
        check(len(_birth) == 1 and _birth[0]['code'] == 'S009' and _birth[0]['badge'] == '🎂 생일 D-2',
              '생일 D-day 표기·중복 제거가 틀렸습니다: %s' % _birth)
        check('12-20' not in json.dumps(_built, ensure_ascii=False), '8일 뒤 생일이 이번 주 알림에 들어갔습니다')
        check('미수 500,000원' in next(it for it in _built['items'] if it['code'] == 'S001')['sub'],
              '미수금 표기가 항목에 없습니다')
        _unpaid_sub = next(it for it in _built['items'] if it['code'] == 'S002')['sub']
        check('미수 900,000원' in _unpaid_sub and '45일 전' in _unpaid_sub,
              '장기 미입금 항목에 미수금·경과일이 함께 없습니다: %s' % _unpaid_sub)

        # 5건 제한 + 전체 건수
        c45.eval("""
        var __many = [];
        for (var i = 1; i <= 7; i++) {
          __many.push({ 거래처코드: 'X' + i, 거래처명: '병원' + i, 당월매출: 0, 당월수금: 1000, 현재잔고: 1000 * i,
                        회전일: 900 + i, 회전일경고기준: 100, 경고여부: true, 마지막매출일: '2026-09-01',
                        수금경과일: 5 });
        }
        """)
        _lim = json.loads(_v45(c45.eval('JSON.stringify(careBuild_(__many, [], "2026-11-30", 5))')))
        check(len(_lim['items']) == 5, '카드가 5건으로 제한되지 않았습니다: %d' % len(_lim['items']))
        check(_lim['counts']['rotate'] == 7 and _lim['total'] == 7, '전체 건수 집계가 틀렸습니다: %s' % _lim['counts'])
        check([it['code'] for it in _lim['items']] == ['X7', 'X6', 'X5', 'X4', 'X3'],
              '회전일이 큰 순서로 정렬되지 않았습니다: %s' % [it['code'] for it in _lim['items']])

        # (1-b) 성분 표기 — 영문 약어는 음차하지 않음
        check(_v45(c45.eval("tpQuoteIngHtml_('PDRN')")) == 'PDRN', '영문 약어 성분이 음차되었습니다')
        check('히알' in _v45(c45.eval("tpQuoteIngHtml_('Hyaluronic acid')")) or
              'hyaluronic' in _v45(c45.eval("tpQuoteIngHtml_('Hyaluronic acid')")).lower(),
              '일반 성분명이 표기되지 않았습니다')

        # (2) 묶음 견적 — 월 절감·증가·순절감 합산
        c45.eval("""
        var __q = [
          { key: 'a', our: { 보험코드: '1', 제품명: '우리주' }, tp: { 제품명: '타사주' }, ourUnit: 800, tpUnit: 1000, 수량: 30 },
          { key: 'b', our: { 보험코드: '2', 제품명: '우리정' }, tp: { 제품명: '타사정' }, ourUnit: 700, tpUnit: 500, 수량: 10 },
          { key: 'c', our: { 보험코드: '3', 제품명: '같은값' }, tp: { 제품명: '같은값타사' }, ourUnit: 300, tpUnit: 300, 수량: 5 }
        ];
        """)
        _t = json.loads(_v45(c45.eval('JSON.stringify(tpQuoteTotals_(__q))')))
        check(_t['품목수'] == 3 and _t['수량'] == 45, '견적 품목·수량 합계가 틀렸습니다: %s' % _t)
        check(_t['절감'] == 6000, '월 절감 합계가 틀렸습니다: %s' % _t['절감'])
        check(_t['증가'] == 2000, '우리가 더 비싼 금액이 틀렸습니다: %s' % _t['증가'])
        check(_t['순절감'] == 4000, '월 순절감이 틀렸습니다: %s' % _t['순절감'])
        check(_t['타사월합계'] == 36500 and _t['우리월합계'] == 32500,
              '월 총액(타사/우리)이 틀렸습니다: %s / %s' % (_t['타사월합계'], _t['우리월합계']))
        check(_t['절감품목'] == 1 and _t['증가품목'] == 1, '절감·증가 품목 수가 틀렸습니다')
        check('월 6,000원 절감' in _v45(c45.eval('tpQuoteAmtHtml_(__q[0])')), '줄별 절감 표기가 없습니다')
        check('더 비쌈' in _v45(c45.eval('tpQuoteAmtHtml_(__q[1])')), '줄별 증가 표기가 없습니다')
        check('차액 없음' in _v45(c45.eval('tpQuoteAmtHtml_(__q[2])')), '같은 가격 표기가 없습니다')

        # (3) 견적 인쇄물 — 1장 표 구성 · 수수료 없음 · 절감 열
        _pm = _v45(c45.eval('tpQuotePrintHtml_(__q, tpQuoteTotals_(__q))'))
        for _need in ['<h1>타사 → 당사 전환 월 절감 견적서</h1>', '성분', '현재 사용(타사)', '당사 제품',
                      '월 사용량', '월 차액', '합계 (3품목)', '-6,000원', '+2,000원', '수메디팜',
                      'qt-save', 'qt-loss', 'qt-pnote']:
            check(_need in _pm, '견적 인쇄물에 %s 가 없습니다' % _need)
        check('수수료' not in _pm and '요율' not in _pm, '견적 인쇄물에 수수료·요율 표기가 있습니다')

        # (4) 정산서 CSV — 품목 줄 + 합계 줄
        _csv = _v45(c45.eval("""settleCsvText_({
          targetMonth: '2026-11', clients: [
            { 거래처코드: 'S001', 거래처명: '가내과', 담당자: '최충의', 수수료합계: 9000,
              items: [ { 구분: '직납', 품목명: '세프트리악손주', 보험코드: '647202372', 규격: '10V', 수량: 10, 금액: 10000, 수수료율: 55, 수수료: 5500 },
                       { 구분: '처방', 품목명: '건피드정', 보험코드: '073001620', 규격: '', 수량: 10, 금액: 10000, 수수료율: 50, 수수료: 5000 } ] }
          ],
          totals: { 직납: { 금액: 10000 }, 처방: { 금액: 10000 }, 수수료합계: 9000 }
        })"""))
        _csv_lines = _csv.split('\r\n')
        check(_csv_lines[0].startswith('기준월,거래처코드,거래처명,담당자,구분,품목명'), 'CSV 머리글이 없습니다')
        check(len(_csv_lines) == 4, 'CSV 줄 수가 틀렸습니다(머리+2품목+합계): %d' % len(_csv_lines))
        check('"세프트리악손주"' in _csv_lines[1] and '"647202372"' in _csv_lines[1], 'CSV 품목 줄이 없습니다')
        check(_csv_lines[3].find('9000') != -1, 'CSV 합계 줄에 수수료 합계가 없습니다')
        check('""가내과""' in _csv or '"가내과"' in _csv, 'CSV 따옴표 처리가 틀렸습니다')
    except ImportError:
        print('(quickjs 없음 — v1.45 실행 검사 생략: pip install quickjs)')


    # ================================================================ v1.46
    #  🧾 정산서 자동 대조(MASTER 전용) · 💬 원장님 카톡 스위칭 카드
    check('v1.48 — 🎯 거래처별 스위칭 목표 보드' in js, 'APP_VERSION 주석(v1.48)이 없습니다')
    for _n in ['settleSetTab', 'settleTabsHtml_', 'renderReconPage', 'reconReadFile_', 'reconReadXlsx_',
               'rcZipOpen_', 'rcInflateRaw_', 'rcUtf8_', 'rcSharedStrings_', 'rcSheetRows_', 'rcXlsxSheets_',
               'reconParseCsv_', 'reconHeaderGuess_', 'reconDetectHeaderRow_', 'reconApplyMap_',
               'reconGuessMonth_', 'reconExtraRateNote_', 'reconClientKey_', 'reconCodeKey_', 'reconNameKey_', 'reconNameStem_',
               'reconNum_', 'reconRate_', 'reconCrmItems_', 'reconMatch_', 'reconSummary_',
               'reconTextReport_', 'reconCsvText_', 'reconUseFile_', 'reconRun_', 'reconCopyText',
               'reconExportCsv', 'reconSetMap', 'reconDropFile']:
        check(('function %s(' % _n) in js or ('async function %s(' % _n) in js,
              'v1.46 정산서 대조 함수가 없습니다: %s' % _n)
    _settab = extract_fn(js, 'settleSetTab') or ''
    check("if (tab === 'recon' && !STATE.isMaster) return;" in _settab,
          '정산서 대조 탭을 STAFF 에게 막는 처리가 없습니다')
    check("if (!STATE.isMaster) return '';" in (extract_fn(js, 'settleTabsHtml_') or ''),
          'MASTER 에게만 보이는 정산서 탭이 아닙니다')
    check("STATE.isMaster && STATE.settleTab === 'recon'" in (extract_fn(js, 'renderSettlePage') or ''),
          '예상 정산서 화면에서 대조 탭으로 갈라지는 분기가 없습니다')
    check("runServer('getPrescriptions'" in (extract_fn(js, 'reconRun_') or ''),
          '정산서 대조가 시트 처방내역(getPrescriptions)을 쓰지 않습니다')
    check("'\\uFEFF' + reconCsvText_" in (extract_fn(js, 'reconExportCsv') or ''),
          '대조 결과 CSV 에 BOM 이 없습니다')
    check('ondrop="reconDropFile(event)"' in raw and 'ondragover="reconDragOver(event)"' in raw,
          '정산서 끌어다 놓기(드래그&드롭)가 없습니다')
    check('accept=".xlsx,.xlsm,.xls,.csv,text/csv"' in raw, '엑셀·CSV 파일 고르기가 없습니다')
    check('rc-b-miss' in raw and 'rc-b-diff' in raw and 'rc-b-only' in raw and 'rc-b-ok' in raw,
          '대조 상태(누락·차이·정산서만·일치) 색 구분이 없습니다')
    _rpage = extract_fn(js, 'renderReconPage') or ''
    for _lab in ['🔴 누락', '🟠 차이', '🟣 정산서만', '🟢 일치', '이의신청용 요약 복사', '대조 결과 CSV',
                 '열 매핑']:
        check(_lab in _rpage, '대조 화면에 «%s» 가 없습니다' % _lab)
    for _field in ['거래처명', '품목명', '보험코드', '처방액/매출액', '수수료율', '지급액/정산액']:
        check('selectHtml(\'' in _rpage and _field in _rpage, '열 매핑에 «%s» 가 없습니다' % _field)

    # 💬 카톡 스위칭 카드
    for _n in ['kcOpenCard_', 'kcOpenFromTp', 'kcOpenFromDrug', 'kcOpenFromGuide', 'kcCandidatesFor_',
               'kcPriceCmp_', 'kcCardModel_', 'kcCardText_', 'kcDrawCard_', 'kcRenderCanvas_',
               'kcSaveImage', 'kcShareImage', 'kcCopyText', 'kcTogglePick', 'kcSearchBase_', 'kcPickBase',
               'kcOpenFromProduct',
               'kcRenderModalBody_', 'kcArgSafe_']:
        check(('function %s(' % _n) in js, 'v1.46 스위칭 카드 함수가 없습니다: %s' % _n)
    check('id="kc-modal"' in raw and 'id="kc-body"' in raw, '카톡 스위칭 카드 모달이 없습니다')
    check('kcOpenFromGuide()' in raw and 'kcOpenFromDrug(' in raw and 'kcOpenFromTp(' in raw
          and 'kcOpenFromProduct(' in raw,
          '처방 셋팅·약 검색·타사단가표·제품마스터에 카톡 카드 버튼이 없습니다')
    _kct = extract_fn(js, 'kcCardText_') or ''
    _kcm = extract_fn(js, 'kcCardModel_') or ''
    check('수수료' not in _kct and '실손' not in _kct, '카톡 글 빌더에 수수료·실손 표현이 있습니다')
    check('수수료' not in _kcm and '실손' not in _kcm, '카드 모델에 수수료·실손 항목이 있습니다')
    check('%' not in _kct, '카톡 글 빌더에 % 표기가 있습니다 (수수료율로 오해될 수 있음)')
    check('devicePixelRatio' in (extract_fn(js, 'kcRenderCanvas_') or ''),
          '카드 이미지 선명도(dpr) 처리가 없습니다')
    check('toBlob' in (extract_fn(js, 'kcSaveImage') or '') and 'image/png' in (extract_fn(js, 'kcSaveImage') or ''),
          '카드 PNG 저장이 없습니다')
    check('navigator.canShare' in (extract_fn(js, 'kcShareImage') or ''), '카드 공유(navigator.share)가 없습니다')

    # ---------- 실행 검사 (엑셀 해제·대조·카톡 글·카드 이미지) ----------
    try:
        import io as _io
        import zipfile as _zip
        import quickjs as _qjs46

        def _v46(v):
            return v.decode() if isinstance(v, bytes) else v

        def _make_xlsx(rows):
            """정산서 모양의 작은 .xlsx (deflate) — inflate 해제까지 검사"""
            def _esc(s):
                return str(s).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')

            def _col(i):
                s = ''
                i += 1
                while i:
                    i, r = divmod(i - 1, 26)
                    s = chr(65 + r) + s
                return s

            body = []
            for ri, row in enumerate(rows, start=1):
                cells = []
                for ci, v in enumerate(row):
                    ref = _col(ci) + str(ri)
                    if isinstance(v, (int, float)) and not isinstance(v, bool):
                        cells.append('<c r="%s"><v>%s</v></c>' % (ref, v))
                    elif v in (None, ''):
                        continue
                    else:
                        cells.append('<c r="%s" t="inlineStr"><is><t>%s</t></is></c>' % (ref, _esc(v)))
                body.append('<row r="%d">%s</row>' % (ri, ''.join(cells)))
            buf = _io.BytesIO()
            with _zip.ZipFile(buf, 'w', _zip.ZIP_DEFLATED) as z:
                z.writestr('[Content_Types].xml', '<?xml version="1.0"?><Types/>')
                z.writestr('xl/workbook.xml', '<?xml version="1.0"?><workbook xmlns:r="r"><sheets>'
                           '<sheet name="정산내역서" sheetId="1" r:id="rId1"/></sheets></workbook>')
                z.writestr('xl/_rels/workbook.xml.rels', '<?xml version="1.0"?><Relationships>'
                           '<Relationship Id="rId1" Type="worksheet" Target="worksheets/sheet1.xml"/>'
                           '</Relationships>')
                z.writestr('xl/worksheets/sheet1.xml', '<?xml version="1.0"?><worksheet><sheetData>%s'
                           '</sheetData></worksheet>' % ''.join(body))
            return buf.getvalue()

        c46 = _qjs46.Context()
        check(load_ing_ctx(c46, js), 'v1.46 실행 검사용 공통 함수를 넣지 못했습니다')
        for _n in ['fmtNum', 'rcUtf8_', 'rcXmlUnescape_', 'rcInflateRaw_', 'rcZipOpen_', 'rcColIndex_',
                   'rcSharedStrings_', 'rcSheetRows_', 'rcXlsxSheets_', 'reconReadXlsx_', 'reconParseCsv_',
                   'reconCleanHeader_', 'reconHeaderGuess_', 'reconDetectHeaderRow_', 'reconApplyMap_',
                   'reconGuessMonth_', 'reconExtraRateNote_', 'reconNum_', 'reconRate_', 'reconClientKey_', 'reconCodeKey_',
                   'reconNameKey_', 'reconNameStem_', 'reconCrmItems_', 'reconClientResolver_',
                   'reconCompareRow_', 'reconMatch_', 'reconSummary_', 'reconTextReport_', 'reconCsvText_',
                   'tpPackQty_', 'tpIngKey_', 'kcBaseOf_', 'kcCandidatesFor_', 'kcPriceCmp_',
                   'kcCardModel_', 'kcCardText_', 'kcKeyOf_', 'kcArgSafe_', 'kcAutoPick_', 'kcMakerKey_']:
            _b46 = extract_fn(js, _n)
            check(_b46 is not None, 'v1.46 실행 검사를 위한 함수를 찾지 못했습니다: %s' % _n)
            if _b46:
                c46.eval(_b46)
        for _c in ['RECON_FIELDS_', 'RECON_ORG_WORDS_', 'RECON_DEPT_WORDS_', 'TP_SALT_WORDS_']:
            _mm = re.search(r'\n   const %s = (\[[\s\S]*?\]|\{[\s\S]*?\});' % _c, js)
            check(_mm is not None, 'v1.46 실행 검사용 상수를 찾지 못했습니다: %s' % _c)
            if _mm:
                c46.eval('const %s = %s;' % (_c, _mm.group(1)))
        c46.eval("""
        var STATE = { settings: { 회사명: '수메디팜', 담당자명: '최충의', 담당자연락처: '010-2227-8668' },
                      today: '2026-11-30', products: [
          { 제품명: '세프티악손주 1g', 보험코드: '647202372', 규격: '10V', 기준단가: 45000, 급여구분: '급여', 성분명: 'Ceftriaxone', 성분키: 'ceftriaxone', 제약사: '대웅제약', 수수료율: 55 },
          { 제품명: '세프트리악손주 0.5g', 보험코드: '647202371', 규격: '10V', 기준단가: 25000, 급여구분: '급여', 성분명: 'Ceftriaxone', 성분키: 'ceftriaxone', 제약사: '대웅제약', 수수료율: 50 },
          { 제품명: '아모잘탄정 5/50mg', 보험코드: '642904830', 규격: '30T', 기준단가: 9000, 급여구분: '급여', 성분명: 'Amlodipine+Losartan', 성분키: 'amlodipine+losartan', 제약사: '한미약품', 수수료율: 40 },
          { 제품명: '루케마정 10mg', 보험코드: '642802120', 규격: '30T', 기준단가: 23220, 급여구분: '급여', 성분명: 'Montelukast sodium', 성분키: 'montelukast', 제약사: '고려제약', 수수료율: 55 },
          { 제품명: '로사르탄정 5/50mg', 보험코드: '641600123', 규격: '30정', 기준단가: 7200, 급여구분: '급여', 성분명: 'Amlodipine+Losartan potassium', 성분키: 'amlodipine+losartan', 제약사: '대웅제약', 수수료율: 38 }
        ] };
        function ingLabel_(s) { return String(s || ''); }
        """)

        # (1) 엑셀(xlsx) 해제 + 머리글 자동 매핑
        _rows46 = [
            ['', '2026-12', '정산내역서', '', '', '', '', '', '', ''],
            ['', '거래처명', '최충의', '', '', '', '', '', '', ''],
            ['', '처방월', '처방처명', '제약사명', '보험코드', '제품명', '수량', '수수료율', '처방금액', '정산금액'],
            ['', '2026-11', '김소아과의원', '(주)대웅제약', '647202372', '세프트리악손주 1g', 10, '55%', 45000, 24750],
            ['', '2026-11', '김소아과의원', '(주)고려제약', '642802120', '루케마정 10 밀리그램', 30, '50%', 23220, 11610],
            ['', '2026-11', '하우스이비인후과의원', '(주)셀트리온제약', '693901700', '몬테라정 10mg', 5, '0%', 3870, 0],
            ['', '2026-11', '하늘내과의원', '(주)바이넥스', '643105900', '씨투케어정 50mg', 100, '50%', 44700, 22350],
            ['', '2026-11', '서울내과의원', '(주)셀트리온제약', '693901360', '세페리손정 50mg', 30, '0%', 2940, 0],
        ]
        _bytes46 = _make_xlsx(_rows46)
        c46.eval('var __X46 = new Uint8Array(%s);' % json.dumps(list(_bytes46)))
        _parsed = json.loads(_v46(c46.eval(
            'JSON.stringify((function(){var r=reconReadXlsx_(__X46);return {name:r.name,n:r.rows.length};})())')))
        check(_parsed['n'] >= 5, '정산서 xlsx 의 줄을 읽지 못했습니다: %s' % _parsed)
        check(_parsed['name'] == '정산내역서', '시트 이름을 읽지 못했습니다: %s' % _parsed.get('name'))
        c46.eval('var __R46 = reconReadXlsx_(__X46); var __D46 = reconDetectHeaderRow_(__R46.rows);')
        _det46 = json.loads(_v46(c46.eval('JSON.stringify(__D46)')))
        check(_det46.get('index') == 2, '정산서 머리글 줄을 찾지 못했습니다: %s' % _det46)
        _map46 = _det46.get('map') or {}
        check(_map46.get('거래처명') == 2 and _map46.get('품목명') == 5 and _map46.get('보험코드') == 4
              and _map46.get('수수료율') == 7 and _map46.get('처방액') == 8 and _map46.get('지급액') == 9,
              '정산서 열 자동 매핑이 틀렸습니다: %s' % _map46)
        check(_v46(c46.eval('reconGuessMonth_(__R46.rows, __D46.index, __D46.map)')) == '2026-11',
              '정산서 처방월을 읽지 못했습니다')
        check(_v46(c46.eval('reconExtraRateNote_(__R46.rows, __D46.index)')) == '',
              '추가수수료율이 없는 정산서에 안내가 붙었습니다')
        _extra46 = json.loads(_v46(c46.eval("""JSON.stringify(reconExtraRateNote_([
          ['거래처명', '품목명', '수수료율', '추가수수료율'],
          ['가의원', '약정', '50%', '5%']], 0))""")))
        check(bool(_extra46), '추가수수료율이 있으면 기준 안내가 있어야 합니다')

        # (2) CRM 처방내역 ↔ 정산서 1:1 대조 (일치·차이·누락·정산서만·제외)
        c46.eval("""
        var __CRM46 = [
          { 거래처코드: 'S001', 거래처명: 'S001 김소아과의원', 품목명: '세프트리악손주 1g', 보험코드: '647202372',
            수량: 10, 처방금액: 45000, 수수료율: 55, 예상수수료: 24750 },
          { 거래처코드: 'S001', 거래처명: 'S001 김소아과의원', 품목명: '루케마정 10mg', 보험코드: '642802120',
            수량: 30, 처방금액: 23220, 수수료율: 55, 예상수수료: 12771 },
          { 거래처코드: 'S005', 거래처명: 'S005 하우스이비인후과의원', 품목명: '몬테라정 10mg', 보험코드: '693901700',
            수량: 5, 처방금액: 3870, 수수료율: 0, 예상수수료: 0 },
          { 거래처코드: 'S009', 거래처명: 'S009 한빛의원', 품목명: '아모잘탄정 5/50mg', 보험코드: '642904830',
            수량: 30, 처방금액: 9000, 수수료율: 40, 예상수수료: 3600 }
        ];
        """)
        _res46 = json.loads(_v46(c46.eval("""JSON.stringify((function(){
          var st = reconApplyMap_(__R46.rows, __D46.index, __D46.map);
          var items = reconMatch_(reconCrmItems_(__CRM46), st);
          return { summary: reconSummary_(items), items: items };
        })())""")))
        _s46 = _res46['summary']
        check(_s46['일치'] == 2, '일치 건수가 틀렸습니다: %s' % _s46)
        check(_s46['누락'] == 1, '누락(처방 O · 정산서 X) 건수가 틀렸습니다: %s' % _s46)
        check(_s46['차이'] == 1, '오류·금액 차이 건수가 틀렸습니다: %s' % _s46)
        check(_s46['정산서만'] == 1, '정산서만 있는 건수가 틀렸습니다: %s' % _s46)
        check(_s46['제외'] == 1, '요율 0%% 줄을 제외로 세지 않았습니다: %s' % _s46)
        check(_s46['누락액'] == 3600, '누락 예상액이 틀렸습니다: %s' % _s46)
        check(_s46['차이액'] == -1161, '차이 합계가 틀렸습니다: %s' % _s46)
        _miss46 = [x for x in _res46['items'] if x['status'] == 'miss']
        check(len(_miss46) == 1 and _miss46[0]['품목명'] == '아모잘탄정 5/50mg',
              '누락 항목이 틀렸습니다: %s' % _miss46)
        _diff46 = [x for x in _res46['items'] if x['status'] == 'diff']
        check(len(_diff46) == 1 and _diff46[0]['정산요율'] == 50 and _diff46[0]['요율'] == 55,
              '요율 차이 항목이 틀렸습니다: %s' % _diff46)
        # 품목명이 달라도 보험코드로 1:1 매칭 («루케마정 10mg» ↔ «루케마정 10 밀리그램»)
        check(any(x['보험코드'] == '642802120' and x['품목명'] == '루케마정 10mg' and x['품목명_정산서'] != x['품목명']
                  for x in _res46['items']),
              '보험코드 기준 매칭이 안 됐습니다: %s' % [x for x in _res46['items'] if x['보험코드'] == '642802120'])
        c46.eval('var __last46 = JSON.parse(%s);' % json.dumps(json.dumps(_res46, ensure_ascii=False)))
        _txt46 = _v46(c46.eval('reconTextReport_({ month: "2026-11", file: "t.xlsx", items: __last46.items, summary: __last46.summary })'))
        check('[수메디팜] 이엘파마 정산서 대조 결과 — 2026-11' in _txt46, '이의신청용 요약 제목이 없습니다')
        check('누락 예상액' in _txt46 and '김소아과의원' in _txt46, '이의신청용 요약에 누락 내용이 없습니다')
        _csv46 = _v46(c46.eval('reconCsvText_({ month: "2026-11", items: __last46.items, summary: __last46.summary })'))
        check(_csv46.split('\r\n')[0].startswith('"기준월","상태","거래처코드"'), '대조 CSV 머리글이 없습니다')
        check('"누락"' in _csv46 and '"일치"' in _csv46, '대조 CSV 에 상태 값이 없습니다')

        # (2-b) 추가수수료율·인센티브율이 붙은 줄은 비고에 남기기
        c46.eval("""
        var __st2 = reconApplyMap_([
          ['거래처명', '품목명', '수수료율', '추가수수료율', '인센티브율', '처방액', '지급액'],
          ['가의원', '약정 1mg', '50%', '5%', '10%', 10000, 6500]
        ], 0, { 거래처명: 0, 품목명: 1, 수수료율: 2, 처방액: 5, 지급액: 6 });
        var __m2 = reconMatch_([{ 거래처코드: 'S100', 거래처명: '가의원', 품목명: '약정 1mg', 보험코드: '',
          수량: 1, 처방금액: 10000, 수수료율: 50, 예상수수료: 5000 }], __st2);
        """)
        _note2 = json.loads(_v46(c46.eval("JSON.stringify(__m2.map(function (x) { return { s: x.status, b: x.비고 }; }))")))
        check(_note2 and '추가·인센티브' in (_note2[0]['b'] or ''),
              '추가수수료·인센티브 반영이 비고에 없습니다: %s' % _note2)

        # (3) CSV 올리기 (한글 헤더 줄 · 요율 0.55 표기)
        _csvin = ('거래처명,품목명,보험코드,수량,수수료율,매출액,지급액\n'
                  '김소아과의원,세프트리악손주 1g,647202372,10,0.55,45000,24750\n')
        c46.eval('var __C46 = reconParseCsv_(%s);' % json.dumps(_csvin))
        _cmap46 = json.loads(_v46(c46.eval('JSON.stringify(reconHeaderGuess_(__C46[0]))')))
        check(_cmap46.get('처방액') == 5 and _cmap46.get('지급액') == 6 and _cmap46.get('수수료율') == 4,
              'CSV 머리글 매핑이 틀렸습니다: %s' % _cmap46)
        check(float(c46.eval('reconRate_(__C46[1][4])')) == 55.0, '요율 0.55 를 55 로 읽지 못했습니다')

        # (4) 💬 카톡 글 — 수수료·%·실손 금지, 같은 성분 추천
        c46.eval("""
        var __base46 = kcBaseOf_({ 품목명: '세프트리아손주 1g', 제약사: '오리지널', 규격: '10V', 약가: 50000,
          보험코드: '647202370', 성분명: 'Ceftriaxone', 성분키: 'ceftriaxone' }, '처방 약', '약가');
        var __cands46 = kcCandidatesFor_(__base46, STATE.products);
        """)
        _cands46 = json.loads(_v46(c46.eval('JSON.stringify(__cands46)')))
        check(len(_cands46) >= 1, '같은 성분 우리 품목을 찾지 못했습니다: %s' % _cands46)
        check(all('세프' in (x.get('제품명') or '') for x in _cands46), '다른 성분 제품이 섞였습니다: %s' % _cands46)
        _text46 = _v46(c46.eval('kcCardText_(__base46, __cands46.slice(0, 2), {})'))
        check('수수료' not in _text46, '카톡 글에 수수료 표현이 들어 있습니다')
        check('실손' not in _text46, '카톡 글에 실손 표현이 들어 있습니다')
        check('%' not in _text46, '카톡 글에 % 기호가 들어 있습니다')
        check('세프티악손주 1g' in _text46 and '약가' in _text46, '카톡 글에 추천 품목·약가가 없습니다')
        check('저렴' in _text46, '카톡 글에 약가 차이(저렴) 표기가 없습니다')
        check('<span' not in _text46 and '&lt;' not in _text46, '카톡 글에 HTML 태그가 그대로 들어갔습니다')
        check('성분 ' in _text46, '카톡 글에 성분(한글 발음) 표기가 없습니다')
        _model46 = json.loads(_v46(c46.eval('JSON.stringify(kcCardModel_(__base46, __cands46.slice(0, 2), {}))')))
        check(_model46['base']['품목명'] == '세프트리아손주 1g' and len(_model46['rows']) == 2,
              '카드 모델이 비었습니다: %s' % _model46)
        check(_model46['totalSave'] > 0, '절감 합계가 없습니다: %s' % _model46['totalSave'])
        # 포장 수량이 같으면 «약가», 다르면 «낱개» 기준
        check(json.loads(_v46(c46.eval("JSON.stringify(kcPriceCmp_(__base46, __cands46[0]).basis)")))== '약가',
              '같은 포장은 약가 기준이어야 합니다')
        _per46 = json.loads(_v46(c46.eval("""JSON.stringify(kcPriceCmp_(
          { 약가: 30000, 규격: '30정' }, { 기준단가: 60000, 규격: '100정' }))""")))
        check(_per46['basis'] == '낱개' and _per46['diff'] == 400, '낱개 기준 비교가 틀렸습니다: %s' % _per46)
        # 기준 약과 «이름+제약사가 같은 같은 제품» 은 추천에서 빼기 (한미 «아모잘탄정» ↔ (주)한미약품 «아모잘탄정»)
        _dupe46 = json.loads(_v46(c46.eval("""JSON.stringify(kcCandidatesFor_(
          { 품목명: '아모잘탄정 5/50mg', 제약사: '(주)한미약품', 보험코드: '000000001',
            성분명: 'Amlodipine+Losartan potassium', 성분키: 'amlodipine+losartan' },
          STATE.products).map(function (x) { return x.제품명; }))""")))
        check('아모잘탄정 5/50mg' not in _dupe46 and '로사르탄정 5/50mg' in _dupe46,
              '기준 약과 같은 제품을 추천했습니다: %s' % _dupe46)
        # 인라인 핸들러용 인자 정리
        check(_v46(c46.eval("kcArgSafe_(\"a'b\\\"c\")")) == 'abc', '인라인 핸들러 인자 정리가 틀렸습니다')
    except ImportError:
        print('(quickjs 없음 — v1.46 실행 검사 생략: pip install quickjs)')

    # ================================================================ v1.47
    #  🏠 대분류 5 + 중분류 알약 탭 · 폰 하단 바 5칸(MASTER)/4칸(STAFF) 고정
    try:
        import quickjs as _q47
        _groups47 = js[js.index('const APP_GROUPS = ['):]
        _groups47 = _groups47[:_groups47.index('\n   ];')]
        _gids47 = re.findall(r"\n       id: '([a-z]+)', label: '([^']*)'", _groups47)
        check([g for g, _ in _gids47] == ['home', 'oral', 'inject', 'result', 'setting'],
              '대분류 5개(홈·경구·주사·실적·설정) 구성이 다릅니다: %s' % _gids47)
        check('masterOnly: true' in _groups47.split("id: 'setting'")[1][:200],
              '설정 대분류가 MASTER 전용이 아닙니다')
        for _need in ["label: '홈 · 거래처'", "label: '경구 · 처방'", "label: '주사 · 직납'",
                      "label: '실적 · 정산'", "label: '설정'"]:
            check(_need in _groups47, '대분류 이름 %s 가 없습니다' % _need)
        for _need in ["{ id: 'board', label: '공지·게시판'", "{ id: 'clients', label: '거래처 관리'",
                      "{ id: 'clientinfo', label: '거래처 상세'", "{ id: 'guide', label: '경구 셋팅'",
                      "{ id: 'drug', label: '약 검색·고시', icon: '🔎', subs: ['drug', 'notice'] }",
                      "{ id: 'prescription', label: '처방 입력'", "{ id: 'proofs', label: '증빙 사진함'",
                      "{ id: 'injectset', label: '주사 셋팅'", "{ id: 'price', label: '단가·견적'",
                      "{ id: 'order', label: '주사 주문'", "{ id: 'collection', label: '수금 등록'",
                      "{ id: 'turnover', label: '회전일'", "{ id: 'perf', label: '월별 실적'",
                      "{ id: 'settle', label: '정산서·대조'", "{ id: 'ledger', label: '거래원장'",
                      "{ id: 'docs', label: '발송이력·설정'"]:
            check(_need in _groups47, '중분류 탭 %s 가 없습니다' % _need)
        # 모든 화면이 대분류 탭 안에 정확히 한 번씩 들어 있어야 합니다
        _tabs47 = set(re.findall(r"\{ id: '([a-z]+)', label: '[^']*', icon: '[^']*'(?:, subs: \[[^\]]*\])? \}", _groups47))
        _leaves47 = re.findall(r"\n       id: '([a-z]+)',", js[js.index('const APP_MENUS = ['):js.index('const APP_MENUS = [') + 9000])
        _subs47 = set()
        for _m47 in re.finditer(r"subs: \[([^\]]*)\]", _groups47):
            _subs47 |= set(re.findall(r"'([a-z]+)'", _m47.group(1)))
        check(set(_leaves47) <= (set(_tabs47) | _subs47),
              '대분류 탭 어디에도 없는 화면이 있습니다: %s'
              % sorted(set(_leaves47) - (set(_tabs47) | _subs47)))
        check(len(_leaves47) == 18 and len(set(_tabs47)) == 17,
              '화면 18개 · 알약 탭 17개(약 검색·고시에 2개) 구성이 다릅니다: 화면 %d · 탭 %d'
              % (len(_leaves47), len(set(_tabs47))))
        for _fn in ['menuById_', 'groupById_', 'canUseGroup_', 'tabLeaves_', 'tabMenus_', 'groupTabs_',
                    'groupsFor_', 'groupOfMenu_', 'tabOfMenu_', 'activeGroup_', 'rememberGroupLeaf_',
                    'groupHomeLeaf_', 'openGroup', 'switchMenuTab', 'resolveMenuId_',
                    'groupTabsHtml_', 'mountGroupTabs_', 'renderInjectSetPage', 'renderPricePage']:
            check('function %s' % _fn in js, 'v1.47 %s 함수가 없습니다' % _fn)
        _bm47 = extract_fn(js, 'buildNavMenus') or ''
        check('groupsFor_()' in _bm47 and 'mnav-btn' in _bm47 and 'nav-group-head' in _bm47,
              '하단 바·사이드바가 대분류 묶음으로 그려지지 않습니다')
        check('scrollIntoView' not in _bm47, '가로 스크롤이 없는데 스크롤 맞춤 코드가 남아 있습니다')
        _act47 = extract_fn(js, 'renderActiveMenu') or ''
        check('mountGroupTabs_' in _act47, '화면을 그릴 때 중분류 탭을 붙이지 않습니다')
        _open47 = extract_fn(js, 'openNoticeArchiveFor') or ''
        check("switchMenu('notice')" in _open47, '자료실에서 보기가 고시·삭감 자료실로 가지 않습니다')

        # 실행 — 예전 호출 호환 · 중분류 탭 구성 · STAFF 에게 설정 숨김
        _gi47 = js.index('const APP_GROUPS = [')
        _groups_src47 = 'var APP_GROUPS = [' + js[_gi47:].split('const APP_GROUPS = [', 1)[1].split('\n   ];', 1)[0] + '\n   ];'
        _mi47 = js.index('const APP_MENUS = [')
        _menus_src47 = 'var APP_MENUS = [' + js[_mi47:].split('const APP_MENUS = [', 1)[1].split('\n   ];', 1)[0] + '\n   ];'
        # 화면 렌더 함수는 이 검사에서 쓰지 않으므로 이름 대신 null 로 둡니다
        _menus_src47 = re.sub(r'(render|onEnter):\s*function\s*\(\)\s*\{[^}]*\}', r'\1: null', _menus_src47)
        _menus_src47 = re.sub(r'(render|onEnter):\s*[A-Za-z_$][\w$]*', r'\1: null', _menus_src47)
        c47 = _q47.Context()
        c47.eval('''
          var STATE = { isMaster: true, guestMode: false, activeMenu: 'board', orderTab: 'entry',
                        turnoverSubtab: 'dashboard', groupLeaf: {}, turnoverOnlyWarn: false,
                        clients: [], products: [] };
          var __toasts = [];
          function showToast(m) { __toasts.push(String(m)); }
          function esc(s) { return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
            .replace(/>/g, '&gt;').replace(/"/g, '&quot;'); }
          function switchMenu(id) { STATE.activeMenu = id; }
          var GUEST_MASTER_MSG = '🔒 MASTER 전용 메뉴입니다 — 마스터 계정에서만 열 수 있습니다';
        ''')
        c47.eval(_groups_src47)
        c47.eval(_menus_src47)
        for _n in ['menuById_', 'groupById_', 'canUseMenu', 'canUseGroup_', 'tabLeaves_', 'tabMenus_',
                   'groupTabs_', 'groupsFor_', 'groupOfMenu_', 'tabOfMenu_', 'activeGroup_',
                   'rememberGroupLeaf_', 'groupHomeLeaf_', 'openGroup', 'switchMenuTab', 'resolveMenuId_',
                   'groupTabsHtml_']:
            c47.eval(extract_fn(js, _n))
        check(json.loads(c47.eval("JSON.stringify(groupsFor_().map(function (g) { return g.id; }))")) ==
              ['home', 'oral', 'inject', 'result', 'setting'],
              'MASTER 대분류 목록이 다릅니다')
        c47.eval("STATE.isMaster = false;")
        check(json.loads(c47.eval("JSON.stringify(groupsFor_().map(function (g) { return g.id; }))")) ==
              ['home', 'oral', 'inject', 'result'],
              'STAFF 에게 설정 대분류가 보입니다')
        c47.eval("openGroup('setting');")
        check(c47.eval("STATE.activeMenu") == 'board', 'STAFF 가 설정 대분류를 열 수 있습니다')
        check('MASTER' in c47.eval("__toasts[__toasts.length - 1]"), '설정 잠금 안내가 없습니다')
        c47.eval("STATE.isMaster = true; STATE.groupLeaf = {}; openGroup('inject');")
        check(c47.eval("STATE.activeMenu") == 'injectset', '주사 대분류 첫 화면이 주사 셋팅이 아닙니다')
        c47.eval("STATE.activeMenu = 'collection'; rememberGroupLeaf_('collection'); openGroup('inject');")
        check(c47.eval("STATE.activeMenu") == 'collection', '대분류를 다시 열면 마지막 화면으로 가야 합니다')
        c47.eval("STATE.orderJump = 'injectset'; STATE.activeMenu = 'guide';")
        check(c47.eval("resolveMenuId_('order')") == 'injectset',
              "openInjectSetting 의 switchMenu('order') 가 주사 셋팅으로 가지 않습니다")
        c47.eval("STATE.orderJump = '';")
        check(c47.eval("resolveMenuId_('order')") == 'order', "switchMenu('order') 가 주사 주문으로 가지 않습니다")
        # 알약 탭 → 그 탭의 첫 화면이 APP_MENUS 에 실제로 있어야 합니다
        _leaf_ids47 = set(re.findall(r"\n       id: '([a-z]+)',", js[js.index('const APP_MENUS = ['):][:9000]))
        check(set(_leaf_ids47) <= (set(_tabs47) | _subs47) and len(_leaf_ids47) == 18,
              '알약 탭과 화면 목록이 맞지 않습니다 (탭 %d · 화면 %d)'
              % (len(_tabs47), len(_leaf_ids47)))
        check(c47.eval("groupOfMenu_('notice').id") == 'oral' and c47.eval("tabOfMenu_('notice').id") == 'drug',
              '고시·삭감 자료실이 약 검색·고시 탭 안에 있지 않습니다')
        check(c47.eval("tabLeaves_(tabOfMenu_('drug')).join(',')") == 'drug,notice',
              '약 검색·고시 탭의 서브 토글이 약 검색 + 고시 두 개가 아닙니다')
        # 알약 탭 HTML — 활성 표시 · 서브 토글
        c47.eval("var __t = {}; function document_getElementById(){ return null; }")
        _pill47 = c47.eval("(function(){ STATE.activeMenu = 'notice'; return groupTabsHtml_(); })()")
        _pill47 = _pill47.decode() if isinstance(_pill47, bytes) else _pill47
        check('gt-pill' in _pill47 and 'gt-sub' in _pill47, '알약 탭·서브 토글이 그려지지 않습니다')
        check('약 검색·고시' in _pill47, '약 검색·고시 알약이 없습니다')
        check(_pill47.count('gt-sub active') == 1 and '고시 · 삭감 자료실' in _pill47,
              '지금 화면의 서브 토글이 선택 표시되지 않습니다')
        check("switchMenuTab('injectset')" in (extract_fn(js, 'groupTabsHtml_') or '') or
              "switchMenuTab('" in _pill47, '알약 탭이 화면 전환을 부르지 않습니다')
    except ImportError:
        print('(quickjs 없음 — v1.47 메뉴 검사 생략: pip install quickjs)')

    # ================================================================ v1.48
    #  🎯 거래처별 스위칭 목표 보드 — 메뉴 · 저장소 · 자동 달성 판정 · 직원별 집계
    _swb_entry = re.search(r"\{\s*\n\s*id: 'switchboard',(.*?)\n     \}", js, re.S)
    check(bool(_swb_entry), 'APP_MENUS 에 🎯 스위칭 목표 메뉴가 없습니다')
    if _swb_entry:
        for _needle in ["label: '스위칭 목표'", "shortLabel: '스위칭'", "icon: '🎯'",
                        'render: renderSwitchBoardPage', 'onEnter: loadSwitchBoardModule']:
            check(_needle in _swb_entry.group(1), '스위칭 목표 메뉴에 %s 가 없습니다' % _needle)
        check('masterOnly' not in _swb_entry.group(1), '스위칭 목표가 MASTER 전용으로 잠겨 있습니다')
    _oral48 = re.search(r"id: 'oral'.*?\n     \},", js[js.index('const APP_GROUPS = ['):], re.S)
    check(bool(_oral48) and "{ id: 'switchboard', label: '스위칭 목표', icon: '🎯' }" in _oral48.group(0),
          '💊 경구·처방 대분류 안에 스위칭 목표 중분류 탭이 없습니다')
    for _fn in ['renderSwitchBoardPage', 'loadSwitchBoardModule', 'swbGoalJudge_', 'swbBoardCompute_',
                'swbGoalFromForm_', 'swbGoalsClean_', 'swbGoalsRead_', 'swbGoalsWrite_', 'swbGoalsParse_',
                'swbFilterGoals_', 'swbVisibleGoals_', 'swbMonthGoals_', 'swbJsonParse_', 'swbMonthNorm_',
                'swbMonthShift_', 'swbGoalSame_', 'swbAddGoal', 'swbDeleteGoal', 'swbGoPrescription',
                'swbOpenKakao', 'swbCopyJson', 'swbOpenImport', 'swbImportJson', 'swbProductSearch',
                'swbPickProduct', 'swbRenderList_', 'swbSetFilter', 'swbChangeMonth', 'swbShiftMonth']:
        check('function %s' % _fn in js, 'v1.48 스위칭 목표 함수가 없습니다: %s' % _fn)
    check("const SWB_KEY = 'soomedipharm_switch_goals_v1'" in js,
          '스위칭 목표 localStorage 키가 없습니다')
    check('localStorage.setItem(SWB_KEY' in js and 'localStorage.getItem(SWB_KEY' in js,
          '스위칭 목표가 localStorage 에 저장·복원되지 않습니다')
    check('MENU_ALIASES' in js and "switch: 'switchboard'" in js,
          '스위칭 목표 메뉴 별칭(MENU_ALIASES) 호환이 없습니다')
    check("menuId === 'switchboard'" in (extract_fn(js, 'guestPreviewBody_') or ''),
          '스위칭 목표의 비회원 미리보기 화면이 없습니다')
    _doc48 = open(INDEX, encoding='utf-8').read()
    check('id="swb-json-modal"' in _doc48 and 'id="swb-json-text"' in _doc48,
          '스위칭 목표 JSON 붙여넣기 창이 없습니다')
    check("runServer('getPrescriptions', [month, '']" in (extract_fn(js, 'loadSwitchBoardModule') or ''),
          '스위칭 목표가 기준월 처방내역(getPrescriptions)을 조회하지 않습니다')
    _swb_go = extract_fn(js, 'swbGoPrescription') or ''
    check("switchMenu('prescription')" in _swb_go and 'STATE.rxClient' in _swb_go,
          '스위칭 목표의 [처방 입력]이 거래처를 골라 처방 화면으로 가지 않습니다')
    _swb_kc = extract_fn(js, 'swbOpenKakao') or ''
    check('kcOpenFromProduct' in _swb_kc and 'kcOpenCard_' in _swb_kc,
          '스위칭 목표의 [카톡 카드]가 스위칭 카드를 열지 않습니다')

    try:
        import quickjs as _q48
        c48 = _q48.Context()
        c48.eval('''
          var STATE = { currentMonth: '2026-12', today: '2026-12-01', settings: {}, user: null, isMaster: false };
          var SWB_FILTERS = ['all', 'doing', 'done'];
          var SWB = { prodTimer: null };
          function showToast(m) {}
          function esc(s) { return String(s == null ? '' : s); }
          function fmtNum(n) { return String(Number(n) || 0); }
          var MENU_ALIASES = { switch: 'switchboard', switching: 'switchboard', goal: 'switchboard', goals: 'switchboard' };
        ''')
        for _n in ['rxCodeNorm_', 'rxCodeKey_', 'reconCodeKey_', 'reconNameKey_',
                   'swbMonthNow_', 'swbMonthNorm_', 'swbMonthShift_', 'swbNewId_', 'swbGoalsClean_',
                   'swbGoalsParse_', 'swbGoalFromForm_', 'swbGoalSame_', 'swbGoalJudge_',
                   'swbBoardCompute_', 'swbVisibleGoals_', 'swbMonthGoals_', 'swbFilterGoals_',
                   'swbJsonParse_', 'resolveMenuId_']:
            _src = extract_fn(js, _n)
            check(_src is not None, 'v1.48 실행 검사용 함수를 찾지 못했습니다: %s' % _n)
            if _src:
                c48.eval(_src)

        # 메뉴 별칭 — switchMenu('switch') 가 스위칭 목표로
        c48.eval("STATE.orderJump = '';")
        check(c48.eval("resolveMenuId_('switch')") == 'switchboard', "resolveMenuId_('switch') 가 스위칭 목표가 아닙니다")
        check(c48.eval("resolveMenuId_('goals')") == 'switchboard', "resolveMenuId_('goals') 가 스위칭 목표가 아닙니다")
        check(c48.eval("resolveMenuId_('order')") == 'order', '기존 switchMenu(order) 호환이 깨졌습니다')
        c48.eval("STATE.orderJump = 'injectset';")
        check(c48.eval("resolveMenuId_('order')") == 'injectset', '주사 셋팅 이동(orderJump) 호환이 깨졌습니다')
        c48.eval("STATE.orderJump = '';")

        # 기준월 정리 · ◀▶
        check(c48.eval("swbMonthNorm_('202610')") == '2026-10', "swbMonthNorm_('202610') 이 2026-10 이 아닙니다")
        check(c48.eval("swbMonthNorm_('2026-1')") == '2026-01', "swbMonthNorm_('2026-1') 이 2026-01 이 아닙니다")
        check(c48.eval("swbMonthShift_('2026-01', -1)") == '2025-12', '이전 달 넘김이 틀렸습니다')
        check(c48.eval("swbMonthShift_('2026-12', 1)") == '2027-01', '다음 달 넘김이 틀렸습니다')

        # 목표 등록 — 폼 값 → 목표 객체 (거래처명·담당자 자동 채움, 보험코드 정규화)
        c48.eval("""
          var CLIENTS48 = [{ 거래처코드: 'S096', 거래처명: '위드유이비인후과의원', 담당자: '최충의' },
                           { 거래처코드: 'S094', 거래처명: '하우스이비인후과의원', 담당자: '최지웅' }];
        """)
        _goal48 = json.loads(c48.eval(
            "JSON.stringify(swbGoalFromForm_({ month: '202610', clientCode: 'S096', code: '73001620',"
            " name: '아모잘탄정 5/50mg', maker: '한미약품', note: '오리지널 → 스위칭',"
            " amount: '300000', memo: '10월 미팅' }, '2026-12-01', CLIENTS48))"))
        check(_goal48['기준월'] == '2026-10', '목표 등록 시 기준월이 다릅니다: %s' % _goal48['기준월'])
        check(_goal48['거래처명'] == '위드유이비인후과의원', '목표 등록 시 거래처명이 채워지지 않았습니다')
        check(_goal48['담당자'] == '최충의', '목표 등록 시 담당자가 채워지지 않았습니다')
        check(_goal48['보험코드'] == '073001620', '목표 등록 시 보험코드가 정규화되지 않았습니다: %s' % _goal48['보험코드'])
        check(_goal48['목표금액'] == 300000, '목표 처방금액이 숫자로 저장되지 않았습니다: %s' % _goal48['목표금액'])
        check(_goal48['기존약메모'] == '오리지널 → 스위칭' and _goal48['등록일'] == '2026-12-01',
              '목표의 기존 약 메모·등록일이 저장되지 않았습니다')
        _same48 = c48.eval(
            "swbGoalSame_(swbGoalFromForm_({ month: '2026-10', clientCode: 'S096', code: '073001620',"
            " name: '아모잘탄정' }, '2026-12-01', CLIENTS48),"
            " swbGoalFromForm_({ month: '202610', clientCode: 'S096', code: '73001620',"
            " name: '아모잘탄정 5/50mg' }, '2026-12-02', CLIENTS48)) ? 1 : 0")
        check(_same48 == 1, '같은 목표(보험코드 표기만 다른)를 중복으로 걸러내지 못합니다')

        # 자동 달성 판정 — 실데이터 모양(처방내역 rows)
        c48.eval("""
          var RX48 = [
            { 거래처코드: 'S096', 거래처명: '위드유이비인후과의원', 보험코드: '073001620',
              품목명: '아모잘탄정 5/50mg', 수량: 12, 처방금액: 120000, 수수료율: 10, 예상수수료: 12000 },
            { 거래처코드: 'S096', 거래처명: '위드유이비인후과의원', 보험코드: '073001630',
              품목명: '아모잘탄정 10/50mg', 수량: 4, 처방금액: 60000, 수수료율: 10 },
            { 거래처코드: 'S094', 거래처명: '하우스이비인후과의원', 보험코드: '642100120',
              품목명: '루케마정10밀리그램', 수량: 3, 처방금액: 30000, 수수료율: 8, 예상수수료: 2400 }
          ];
          var G1 = { id: 'a', 기준월: '2026-10', 거래처코드: 'S096', 거래처명: '위드유이비인후과의원',
                     보험코드: '73001620', 품목명: '아모잘탄정', 담당자: '최충의', 목표금액: 0 };
          var G2 = { id: 'b', 기준월: '2026-10', 거래처코드: 'S096', 거래처명: '위드유이비인후과의원',
                     보험코드: '073001630', 품목명: '아모잘탄정', 담당자: '최충의', 목표금액: 100000 };
          var G3 = { id: 'c', 기준월: '2026-10', 거래처코드: 'S094', 거래처명: '하우스이비인후과의원',
                     품목명: '루케마정', 담당자: '최지웅', 목표금액: 0 };
          var G4 = { id: 'd', 기준월: '2026-10', 거래처코드: 'S096', 거래처명: '위드유이비인후과의원',
                     품목명: '없는약정', 담당자: '최충의', 목표금액: 0 };
        """)
        _j1 = json.loads(c48.eval('JSON.stringify(swbGoalJudge_(G1, RX48))'))
        check(_j1['달성'] is True and _j1['수량'] == 12 and _j1['처방금액'] == 120000 and _j1['예상수수료'] == 12000,
              '목표금액 없음 — 보험코드 일치 처방 1건 이상이면 달성이어야 합니다: %s' % _j1)
        check(_j1['달성률'] == 100, '목표금액이 없을 때 달성률이 100 이 아닙니다: %s' % _j1['달성률'])
        _j2 = json.loads(c48.eval('JSON.stringify(swbGoalJudge_(G2, RX48))'))
        check(_j2['달성'] is False and _j2['처방금액'] == 60000 and _j2['예상수수료'] == 6000,
              '목표금액 미달인데 달성으로 나오거나 수수료 계산이 틀립니다: %s' % _j2)
        check(_j2['달성률'] == 60, '목표금액 미달 달성률이 60 이 아닙니다: %s' % _j2['달성률'])
        _j3 = json.loads(c48.eval('JSON.stringify(swbGoalJudge_(G3, RX48))'))
        check(_j3['달성'] is True and _j3['수량'] == 3 and _j3['예상수수료'] == 2400,
              '보험코드 없이 품목명(루케마정 ↔ 루케마정10밀리그램)으로 달성을 판정하지 못합니다: %s' % _j3)
        _j4 = json.loads(c48.eval('JSON.stringify(swbGoalJudge_(G4, RX48))'))
        check(_j4['달성'] is False and _j4['수량'] == 0, '관계없는 품목을 달성으로 판정했습니다: %s' % _j4)
        _j5 = json.loads(c48.eval(
            "JSON.stringify(swbGoalJudge_(G1, [{ 거래처코드: 'S094', 거래처명: '하우스이비인후과의원',"
            " 보험코드: '073001620', 품목명: '아모잘탄정 5/50mg', 수량: 9, 처방금액: 90000 }]))"))
        check(_j5['달성'] is False, '다른 거래처의 처방을 이 거래처 목표로 셈했습니다: %s' % _j5)
        _j6 = json.loads(c48.eval('JSON.stringify(swbGoalJudge_(G1, []))'))
        check(_j6['달성'] is False and _j6['수량'] == 0, '처방이 없는데 달성으로 나옵니다: %s' % _j6)

        # 직원별 집계 · KPI
        c48.eval('var GOALS48 = [G1, G2, G3, G4];')
        _b48 = json.loads(c48.eval('JSON.stringify(swbBoardCompute_(GOALS48, RX48))'))
        check(_b48['kpi']['전체'] == 4 and _b48['kpi']['달성'] == 2 and _b48['kpi']['진행중'] == 2,
              '상단 KPI(전체·달성·진행중)가 틀렸습니다: %s' % _b48['kpi'])
        check(_b48['kpi']['달성률'] == 50 and _b48['kpi']['달성금액'] == 150000,
              '달성률·달성 처방금액 합계가 틀렸습니다: %s' % _b48['kpi'])
        _m48 = {m['담당자']: m for m in _b48['managers']}
        check(len(_b48['managers']) == 2, '담당자별 집계가 2명이 아닙니다: %s' % _b48['managers'])
        check(_m48['최충의']['목표'] == 3 and _m48['최충의']['달성'] == 1 and _m48['최충의']['달성률'] == 33,
              '최충의 담당 집계가 틀렸습니다: %s' % _m48.get('최충의'))
        check(_m48['최지웅']['목표'] == 1 and _m48['최지웅']['달성'] == 1 and _m48['최지웅']['달성률'] == 100,
              '최지웅 담당 집계가 틀렸습니다: %s' % _m48.get('최지웅'))

        # 상태·검색 필터
        check(c48.eval("swbFilterGoals_(swbBoardCompute_(GOALS48, RX48).items, 'doing', '').length") == 2,
              '진행중 필터가 틀렸습니다')
        check(c48.eval("swbFilterGoals_(swbBoardCompute_(GOALS48, RX48).items, 'done', '').length") == 2,
              '달성 필터가 틀렸습니다')
        check(c48.eval("swbFilterGoals_(swbBoardCompute_(GOALS48, RX48).items, 'all', '하우스').length") == 1,
              '거래처명 검색이 틀렸습니다')
        check(c48.eval("swbFilterGoals_(swbBoardCompute_(GOALS48, RX48).items, 'all', '최지웅').length") == 1,
              '담당자 검색이 틀렸습니다')

        # STAFF 는 본인 담당분만
        check(c48.eval("swbVisibleGoals_(GOALS48, { 담당자명: '최충의' }, false).length") == 3,
              'STAFF 에게 본인 담당 목표 3건만 보여야 합니다')
        check(c48.eval("swbVisibleGoals_(GOALS48, { 담당자명: '최충의' }, true).length") == 4,
              'MASTER 에게 전체 목표가 보이지 않습니다')
        check(c48.eval("swbMonthGoals_(GOALS48, '2026-10').length") == 4 and
              c48.eval("swbMonthGoals_(GOALS48, '2026-11').length") == 0,
              '기준월로 목표를 거르지 못합니다')

        # JSON 내보내기 · 붙여넣기 복원
        c48.eval("var EXP48 = JSON.stringify({ kind: 'soomedipharm_switch_goals', ver: 1, goals: GOALS48 });")
        _p48 = json.loads(c48.eval('JSON.stringify(swbJsonParse_(EXP48))'))
        check(_p48['ok'] is True and len(_p48['goals']) == 4,
              'JSON 붙여넣기로 목표 4건을 읽지 못했습니다: %s' % _p48)
        check(_p48['goals'][0]['기준월'] == '2026-10' and _p48['goals'][0]['목표금액'] == 0,
              'JSON 복원 시 기준월·목표금액이 틀어졌습니다')
        _p48b = json.loads(c48.eval("JSON.stringify(swbJsonParse_('not json'))"))
        check(_p48b['ok'] is False and _p48b['message'], '깨진 JSON 을 통과시켰습니다')
        _p48c = json.loads(c48.eval("JSON.stringify(swbJsonParse_('[{\"품목명\":\"아모잘탄정\"}]'))"))
        check(_p48c['ok'] is True and _p48c['goals'][0]['품목명'] == '아모잘탄정',
              '배열만 붙여넣은 JSON 을 읽지 못합니다')
    except ImportError:
        print('(quickjs 없음 — v1.48 스위칭 목표 실행 검사 생략: pip install quickjs)')

    print('=' * 62)
    if fails:
        print('클라이언트 검사: %d개 중 %d개 실패' % (checks, len(fails)))
        for f in fails:
            print('  ✗ %s' % f)
    else:
        print('클라이언트 검사: %d개 모두 통과' % checks)
    print('=' * 62)
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
