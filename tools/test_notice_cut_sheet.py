#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
v1.31 — 삭감통보서 PDF(심평원 제출용 이의신청 사유서) 회귀 테스트
--------------------------------------------------------------------
index.html 의 v1.31 블록(noticeCutCsoTokens_ … noticeDocHtml_)을 QuickJS 위에서
작은 모의 환경(STATE / NOTICE_DOC / esc / findClient / document)과 함께 실행합니다.

확인 항목
  · cut 모드 출력에 CSO(수메디팜·담당자명·연락처) 표기가 한 줄도 없다
  · 공식 양식 요소(제목·상단 표 5행·1~3항·첨부 체크박스 4종·서명란)가 모두 있다
  · 초안의 머리 항목(청구기관·대상 품목·첨부서류·작성일·※ 안내)은 2항 본문에서 빠진다
  · 병원·품목·통보번호·조정코드·금액이 있으면 표에 채워지고, 없으면 빈칸(&nbsp;)
  · notice(고시·공지) 모드는 기존 요약 PDF 그대로(회사명 표기 유지)

사용: python3 tools/test_notice_cut_sheet.py
준비물: pip install quickjs
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)

START = '/* ---------------- v1.31 — 삭감통보서'
END = '/** 🖨️ PDF 저장 / 인쇄'


def extract_block(html):
    i = html.find(START)
    j = html.find(END, i)
    if i < 0 or j < 0:
        sys.exit('index.html 에서 v1.31 블록을 찾지 못했습니다')
    return html[i:j]


PRELUDE = r"""
var STATE = { settings: { '회사명': '수메디팜', '담당자명': '최충의', '담당자연락처': '010-2227-8668' },
              clients: [ { 거래처코드: 'S001', 거래처명: '김가정의원' } ] };
var NOTICE_DOC = { meta: { clientCode: '', itemName: '' } };
var DRAFT_VALUE = '';
function document_stub() { return { getElementById: function () { return DRAFT_VALUE ? { value: DRAFT_VALUE } : null; } }; }
var document = document_stub();
function esc(str) {
  return String(str == null ? '' : str)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}
function findClient(code) {
  return STATE.clients.filter(function (c) { return c.거래처코드 === code; })[0] || null;
}
var __out = [];
function __ok(cond, msg) { __out.push((cond ? 'PASS' : 'FAIL') + ' — ' + msg); }
function __eq(a, b, msg) { __ok(String(a) === String(b), msg + ' [' + a + ' / ' + b + ']'); }
"""

CASES = r"""
// ---------------------------------------------------------------- 1) cut : 값이 다 있는 경우
var CUT = {
  docKind: '삭감통보서', docKindKey: 'cut',
  summaryLines: [
    '케토롤락 트로메타민 주 30mg 1회분이 투여 기준(1일 1회) 초과로 삭감 조정되었습니다.',
    '조정코드 0231, 불인정 금액 12,340원입니다.',
    '이의신청은 통보일로부터 90일 이내에 가능합니다.'
  ],
  codes: ['조정코드 0231', '보험코드 645001230'],
  dates: ['통보일 2026-11-20'],
  reasonNote: '투여 기준(1일 1회) 초과 처방으로 1회분이 삭감 조정되었습니다.',
  appealDraft: '[이의신청 / 재심사조정청구 사유서 초안]\n\n■ 청구기관: 김가정의원\n■ 대상 품목: 케토롤락 트로메타민 주 30mg\n' +
    '■ 관련 고시·문서번호: 조정코드 0231\n■ 시행일·적용일: 통보일 2026-11-20\n\n■ 통보(조정) 내용 요지\n' +
    ' - 요양급여의 적용기준 및 방법에 관한 세부사항에 따라 1일 1회만 인정되는 약제를 2회 투여분으로 청구하여 1회분이 삭감되었습니다.\n\n' +
    '■ 이의신청 사유\n 1. 해당 약제는 관련 고시에서 정한 산정 기준에 따라 실제 진료기록상 처방·투여 내역이 확인됩니다.\n' +
    ' 2. [환자 상병/진료내역 기재] — 상병명, 처방일자, 투여량·기간을 적어 주세요.\n' +
    ' 3. 따라서 해당 삭감(조정) 처분은 재검토되어 주시기를 요청드립니다.\n\n' +
    '■ 첨부서류: 진료기록부 사본, 처방전·투약기록, 관련 고시문 사본\n■ 작성일: 2026-11-29\n\n' +
    '※ 이 초안은 올린 문서에서 읽은 내용으로 만든 참고자료입니다. 상병·진료내역·첨부서류는 원장님이 확인해 채워 주세요.\n' +
    '※ 작성: 수메디팜 최충의 (010-2227-8668)',
  ocrOk: true
};
NOTICE_DOC.meta = { clientCode: 'S001', itemName: '케토롤락 트로메타민 주 30mg' };
NOTICE_DOC.last = CUT;
DRAFT_VALUE = CUT.appealDraft;
var html = noticeDocHtml_();

__ok(html.indexOf('수메디팜') === -1, 'cut 출력에 수메디팜 없음');
__ok(html.indexOf('최충의') === -1, 'cut 출력에 담당자명 없음');
__ok(html.indexOf('010-2227-8668') === -1, 'cut 출력에 담당자연락처 없음');
__ok(html.indexOf('print-brand-line') === -1, 'cut 출력에 작성자 머리줄(print-brand-line) 없음');
__ok(html.indexOf('요양급여비용 재심사조정청구 사유서') !== -1, '제목: 요양급여비용 재심사조정청구 사유서');
__ok(html.indexOf('(이의신청 소견서)') !== -1, '부제: (이의신청 소견서)');
['요양기관명', '요양기관기호', '수신', '건강보험심사평가원 귀중', '작성일자', '진료년월',
 '통보서(접수) 번호', '환자 성명 / 생년월일', '주상병(상병기호)', '청구(대상) 품목', '조정 코드 · 금액'].forEach(function (k) {
  __ok(html.indexOf(k) !== -1, '상단 표 항목: ' + k);
});
__ok(html.indexOf('김가정의원') !== -1, '요양기관명 = 선택된 거래처명');
__ok(/20[0-9]{2}년/.test(html) && html.indexOf('년&nbsp;&nbsp;&nbsp;월') !== -1 && html.indexOf('월&nbsp;&nbsp;&nbsp;일') !== -1,
  '작성일자 = 연도 + 월·일 빈칸');
__ok(html.indexOf('케토롤락 트로메타민 주 30mg (보험코드 645001230)') !== -1, '품목 + 보험코드');
__ok(html.indexOf('조정코드 0231 · 12,340원') !== -1, '조정 코드 · 금액');
__ok(html.indexOf('1. 심사조정(삭감) 통보 내용 요지') !== -1, '1항 제목');
__ok(html.indexOf('투여 기준(1일 1회) 초과') !== -1, '1항: reasonNote');
__ok(html.indexOf('불인정 금액 12,340원입니다.') !== -1, '1항: summaryLines');
__ok(html.indexOf('2. 재심사조정청구(이의신청) 사유 및 의학적 소견') !== -1, '2항 제목');
__ok(html.indexOf('[환자 임상경과·검사수치 추가 기재란]') !== -1, '2항: 추가 기재란');
__ok(html.indexOf('실제 진료기록상 처방·투여 내역이 확인됩니다.') !== -1, '2항: 초안 사유 본문');
__ok(html.indexOf('재검토되어 주시기를 요청드립니다.') !== -1, '2항: 초안 3번 항목');
__ok(html.indexOf('■ 청구기관') === -1 && html.indexOf('■ 대상 품목') === -1, '2항에 표와 겹치는 머리 항목 없음');
__ok(html.indexOf('통보(조정) 내용 요지</div>') === -1 && html.indexOf('1일 1회만 인정되는 약제를 2회') === -1,
  '2항에 1항과 겹치는 통보 요지 없음');
__ok(html.indexOf('■ 첨부서류') === -1 && html.indexOf('■ 작성일') === -1, '2항에 첨부서류·작성일 줄 없음');
__ok(html.indexOf('이 초안은 올린 문서에서') === -1, '2항에 참고 안내(※) 없음');
__ok(html.indexOf('3. 첨부 서류') !== -1, '3항 제목');
__ok(html.indexOf('□ 진료기록부 사본') !== -1 && html.indexOf('□ 검사결과지 (HbA1c, 지질·영상검사 등)') !== -1 &&
     html.indexOf('□ 처방전 및 투약기록') !== -1 && html.indexOf('□ 관련 요양급여 기준 고시 사본') !== -1,
  '첨부 체크박스 4종');
__ok(html.indexOf('위와 같이 관련 자료를 첨부하여 요양급여비용 재심사조정청구(이의신청)를 제출합니다.') !== -1, '서명란 안내문');
__ok(html.indexOf('담당의사(원장)') !== -1 && html.indexOf('(서명 또는 인)') !== -1, '서명란: 담당의사(원장)·(서명 또는 인)');

// ---------------------------------------------------------------- 2) 값이 비어 있는 경우
NOTICE_DOC.meta = { clientCode: '', itemName: '' };
NOTICE_DOC.last = { docKind: '삭감통보서', docKindKey: 'cut', summaryLines: [], codes: [], dates: [], reasonNote: '', appealDraft: '', ocrOk: false };
DRAFT_VALUE = '';
var empty = noticeDocHtml_();
__ok(empty.indexOf('[병원명 기재]') === -1 && empty.indexOf('[품목명 기재]') === -1, '빈 값은 안내문 대신 빈칸');
__ok(empty.indexOf('[통보서의 심사조정(삭감) 내용을 적어 주세요]') !== -1, '1항 비었을 때 기재 안내');
__ok(empty.indexOf('[재심사조정청구 사유와 의학적 소견을 적어 주세요]') !== -1, '2항 비었을 때 기재 안내');
__ok(/요양기관명 : <span class="line">&nbsp;<\/span>/.test(empty), '서명란 요양기관명 빈칸');
__ok(empty.indexOf('수메디팜') === -1, '빈 결과에서도 CSO 표기 없음');

// ---------------------------------------------------------------- 3) 초안 정제 함수
var dirty = '[이의신청 / 재심자조정청구 사유서 초안]\n■ 청구기관: 김가정의원\n수메디팜 담당 최충의\n■ 이의신청 사유\n 1. 사유 본문입니다.';
var cleaned = noticeCutCleanDraft_(dirty);
__ok(cleaned.indexOf('수메디팜') === -1 && cleaned.indexOf('최충의') === -1, '초안 정제: CSO 줄 삭제');
__ok(cleaned.indexOf('[요양급여비용 재심사조정청구 사유서 (이의신청 소견서)]') === 0, '초안 첫 제목을 공식 제목으로');
var secs = noticeCutDraftSections_('[이의신청 / 재심사조정청구 사유서 초안]\n■ 청구기관: 김가정의원\n■ 이의신청 사유\n 1. 본문 A\n 2. 본문 B');
__eq(secs.join('|'), ' 1. 본문 A| 2. 본문 B', '사유 항목만 추출');

// ---------------------------------------------------------------- 4) 이스케이프
NOTICE_DOC.meta = { clientCode: 'S001', itemName: '<script>alert(1)</script>' };
NOTICE_DOC.last = { docKindKey: 'cut', summaryLines: ['<b>x</b>'], codes: [], reasonNote: '', appealDraft: '' };
var escHtml = noticeDocHtml_();
__ok(escHtml.indexOf('<script>') === -1 && escHtml.indexOf('&lt;script&gt;') !== -1, '품목명 HTML 이스케이프');
__ok(escHtml.indexOf('<b>x</b>') === -1, '요약줄 HTML 이스케이프');

// ---------------------------------------------------------------- 5) notice 모드는 그대로
NOTICE_DOC.meta = { clientCode: 'S001', itemName: '아토르바스타틴' };
NOTICE_DOC.last = { docKind: '고시·공지', docKindKey: 'notice', summaryLines: ['고시 요지'], codes: ['제2026-312호'], dates: [], reasonNote: '', appealDraft: '' };
var noticeHtml = noticeDocHtml_();
__ok(noticeHtml.indexOf('print-brand-line') !== -1 && noticeHtml.indexOf('수메디팜') !== -1, 'notice 모드는 기존 요약 PDF(회사명 표기 유지)');
__ok(noticeHtml.indexOf('1. 심사조정(삭감) 통보 내용 요지') === -1, 'notice 모드에는 이의신청 양식이 붙지 않음');
"""


def main():
    import quickjs  # type: ignore

    html = open(os.path.join(PROJECT, 'index.html'), encoding='utf-8').read()
    block = extract_block(html)
    ctx = quickjs.Context()
    ctx.eval(PRELUDE + '\n' + block + '\n' + CASES + '\n')
    import json
    lines = json.loads(ctx.eval('JSON.stringify(__out)'))
    fails = 0
    for l in lines:
        if str(l).startswith('FAIL'):
            fails += 1
            print(l)
    total = len(lines)
    print('—' * 60)
    print(('실패 %d건 / 전체 %d건' % (fails, total)) if fails else ('모두 통과 · 전체 %d건' % total))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
