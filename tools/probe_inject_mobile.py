#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""💉 주사 셋팅 폰390 가로 넘침 계측 (v1.57 작업 전/후 확인용)

로컬 index.html 을 열고 injData 를 채운 뒤
  1) 문서 가로 스크롤(doc vs win)
  2) 화면 밖으로 나간 요소(.table-wrap 안쪽 포함) 목록
  3) 주사 셋팅 안의 표/카드 폭
을 찍습니다.  사용: python3 tools/probe_inject_mobile.py [--shots]
"""
import functools
import http.server
import pathlib
import socketserver
import sys
import threading

from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).resolve().parent
PROJECT = HERE.parent
SHOTS = PROJECT.parent.parent / 'downloads'

PICKS = """
[
 {보험코드:'647202372', 품목명:'코러스세프트리악손나트륨주/1g', 규격:'10V', 약가:78000, 수수료율:72, 급여구분:'급여', 카테고리:'항생제', 성분:'Ceftriaxone Sodium Hydrate 1g', 수수료액:56160},
 {보험코드:'678901282', 품목명:'프리브로펜주208ml(백)', 규격:'1백(1bx=20백)', 약가:25000, 수수료율:71, 급여구분:'비급여', 카테고리:'전통·소염', 성분:'Ibuprofen 400mg', 수수료액:17750},
 {보험코드:'690300460', 품목명:'본큐어주/3ml/10A', 규격:'3ml', 약가:33000, 수수료율:68, 급여구분:'비급여', 카테고리:'골다공증·근골격', 성분:'Ibandronate Sodium', 수수료액:22440},
 {보험코드:'690305011', 품목명:'삼성레보플록사신주/100ml', 규격:'100ml(1bx=10)', 약가:18000, 수수료율:66, 급여구분:'급여', 카테고리:'항생제', 성분:'Levofloxacin Hydrate', 수수료액:11880},
 {보험코드:'647203501', 품목명:'코러스세포탁심주/1g/10V', 규격:'10V', 약가:22000, 수수료율:65, 급여구분:'급여', 카테고리:'항생제', 성분:'Cefotaxime Sodium', 수수료액:14300},
 {보험코드:'647203999', 품목명:'비엠아이헤파린나트륨주사액(5000IU/ml)', 규격:'1ml 10A', 약가:9600, 수수료율:60, 급여구분:'급여', 카테고리:'기타', 성분:'Heparin Sodium', 수수료액:5760},
 {보험코드:'640000001', 품목명:'글루타치온주600mg(백옥주사)', 규격:'1V', 약가:44000, 수수료율:75, 급여구분:'비급여', 카테고리:'백옥·미용', 성분:'Glutathione', 수수료액:33000},
 {보험코드:'640000002', 품목명:'리마프로주100ml(라임증)', 규격:'100ml', 약가:29000, 수수료율:70, 급여구분:'비급여', 카테고리:'피로·숙취·항산화', 성분:'Thioctic Acid', 수수료액:20300},
 {보험코드:'640000003', 품목명:'푸르설타민주사100mg/2ml', 규격:'2ml 10A', 약가:12000, 수수료율:62, 급여구분:'급여', 카테고리:'영양·회복', 성분:'Fursultiamine', 수수료액:7440},
 {보험코드:'640000004', 품목명:'메코발라민주500mcg', 규격:'1ml 10A', 약가:8800, 수수료율:58, 급여구분:'급여', 카테고리:'영양·회복', 성분:'Mecobalamin', 수수료액:5104}
]
"""

INJ_DATA = """
{ mode:'maxrate',
  summary:{추천품목수:10, 카테고리수:6, 평균수수료율:67, 수수료액합계:203114, 후보수:255, 급여수:14, 비급여수:5, 평균약가:85209},
  picks: %s,
  items:[
    {성분명:'Ceftriaxone Sodium Hydrate 1g', 카테고리:'항생제', 최고수수료율:72,
     제품:[{보험코드:'647202372', 품목명:'코러스세프트리악손나트륨주/1g', 규격:'10V', 약가:78000, 수수료율:72, 급여구분:'급여'},
           {보험코드:'647202373', 품목명:'코러스세프트리악손나트륨주/2g', 규격:'10V', 약가:96000, 수수료율:72, 급여구분:'급여'},
           {보험코드:'647202374', 품목명:'세프트리악손나트륨주(타사)', 규격:'10V', 약가:52000, 수수료율:66, 급여구분:'급여'},
           {보험코드:'647202375', 품목명:'세프트리악손나트륨주(수입)', 규격:'10V', 약가:48000, 수수료율:64, 급여구분:'급여'},
           {보험코드:'647202376', 품목명:'세프트리악손나트륨주(제네릭)', 규격:'10V', 약가:45000, 수수료율:61, 급여구분:'급여'}]},
    {성분명:'Ibuprofen 400mg', 카테고리:'전통·소염', 최고수수료율:71,
     제품:[{보험코드:'678901282', 품목명:'프리브로펜주208ml(백)', 규격:'1백(1bx=20백)', 약가:25000, 수수료율:71, 급여구분:'비급여'}]}
  ],
  itemsTotal: 255,
  categories:[{카테고리:'항생제', 개수:44}],
  filters:{} }
""" % PICKS

MOCK = """
() => {
  window.runServer = function () { return Promise.resolve([]); };
  STATE.user = { 아이디: 'master', 담당자명: '최충의', 권한: 'MASTER' };
  STATE.isMaster = %s; STATE.authToken = 't'; STATE.guestMode = false;
  STATE.settings = { '회사명': '수메디팜', '담당자명': '최충의', '부가세율': '10' };
  STATE.clients = []; STATE.products = [];
  document.getElementById('login-overlay').classList.add('hidden');
  document.getElementById('setup-overlay').classList.add('hidden');
  updateUserUi(); buildNavMenus();
  document.getElementById('main-content').innerHTML = renderInjectPanelHtml_();
  STATE.injData = %s;
  STATE.injSelected = {}; STATE.injMode = 'maxrate'; STATE.injLimit = 20;
  renderInjectRecommend(); renderInjectBody();
}
"""

MEASURE = """() => {
  const win = window.innerWidth;
  const vis = (el) => el && el.offsetParent !== null;
  const bad = [];
  document.querySelectorAll('body *').forEach(function (c) {
    if (!vis(c)) return;
    const r = c.getBoundingClientRect();
    if (r.width === 0 && r.height === 0) return;
    if (r.right > win + 1) {
      bad.push({ tag: c.tagName.toLowerCase(), cls: c.className || '', right: Math.round(r.right), w: Math.round(r.width),
                 txt: (c.innerText || '').trim().replace(/\\s+/g, ' ').slice(0, 30) });
    }
  });
  const tbl = document.querySelector('#inj-recommend .table-wrap');
  return { win: win,
           doc: Math.max(document.documentElement.scrollWidth, document.body.scrollWidth),
           badCount: bad.length, bad: bad.slice(0, 12),
           tableScroll: tbl ? tbl.scrollWidth : 0, tableClient: tbl ? tbl.clientWidth : 0,
           cards: document.querySelectorAll('#inj-recommend .inj-card, #inj-recommend .mi').length,
           desktopTableVisible: tbl ? tbl.offsetParent !== null : null };
}"""


def serve():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(PROJECT))
    httpd = socketserver.TCPServer(('127.0.0.1', 0), handler)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, 'http://127.0.0.1:%d/index.html' % port


def main():
    shots = '--shots' in sys.argv
    httpd, base = serve()
    try:
        with sync_playwright() as p:
            br = p.chromium.launch()
            for w, h, tag, dsf in ((390, 844, '폰390', 2), (360, 800, '폰360', 2), (1280, 900, 'PC1280', 1)):
                pg = br.new_page(viewport={'width': w, 'height': h}, device_scale_factor=dsf)
                errs = []
                pg.on('pageerror', lambda e: errs.append(str(e)))
                pg.goto(base, wait_until='load')
                pg.wait_for_timeout(1000)
                pg.evaluate(MOCK % ('true', INJ_DATA))
                pg.wait_for_timeout(500)
                m = pg.evaluate(MEASURE)
                print('==', tag, 'win', m['win'], 'doc', m['doc'], 'bad', m['badCount'],
                      'table', m['tableScroll'], '/', m['tableClient'], 'cards', m['cards'],
                      'desktopTable', m['desktopTableVisible'])
                for b in m['bad']:
                    print('   넘침:', b)
                if errs:
                    print('   오류:', errs[:3])
                if shots:
                    pg.screenshot(path=str(SHOTS / ('probe-inject-' + tag + '.png')), full_page=True)
                pg.close()
            br.close()
    finally:
        httpd.shutdown()


if __name__ == '__main__':
    main()
