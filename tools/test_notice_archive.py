#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
v1.33 — 고시문·삭감통보서 분석 자료 자동 아카이브(Code.gs) QuickJS 테스트
--------------------------------------------------------------------
구글 Apps Script 없이 실제 Code.gs 를 QuickJS 위에서 돌려 아래를 확인합니다.

  1) analyzeNoticeOrCutDoc 성공 시
     · 드라이브 «수메디팜_고시삭감_자료실» 폴더에 원본 파일 저장(파일명 규칙)
     · «고시삭감기록» 시트에 15칸 한 줄 누적(작성자·분석엔진·요약·초안·URL)
     · 응답에 archiveId · fileUrl · archiveFileName
  2) Gemini 분석 성공 시에도 기록 + 분석엔진 'Gemini (모델명)'
  3) payload.skipArchive === true → 저장·기록 없음(archiveSkipped)
  4) 원본 저장 실패 → 분석 결과는 정상, archiveError 안내, 시트 기록은 남음
  5) 시트 기록 실패 → 분석 결과는 정상, fileUrl 은 살아 있음
  6) 요약도 읽은 글자도 없으면 기록하지 않음(OCR 실패 경로)
  7) getNoticeArchive — 최신순, cut/notice 필터, 병원·품목·문서번호·핵심취지·요약 검색, 최대 50건, 로그인 필수
  8) deleteNoticeArchive — 마스터 삭제 + 드라이브 휴지통, 남의 기록은 거부, 작성자 본인 삭제 허용, 로그인 필수
  9) apiFunctions_ 등록 · SHEET_NAMES/SHEET_HEADERS 스키마

사용: python3 tools/test_notice_archive.py [--codegs 경로]
필요: pip install quickjs
"""
import argparse
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from test_bizcert_ocr import MOCK_JS  # noqa: E402  (모의 Apps Script 환경 재사용)

# Code.gs 를 읽은 뒤 덮어쓰는 모의 (설정·시트·드라이브·잠금)
STUB_JS = r"""
// ---- 날짜 서식 (실제와 같은 모양으로) --------------------------------------
function __pad2(n) { return (n < 10 ? '0' : '') + n; }
Utilities.formatDate = function (d, tz, fmt) {
  var x = d || new Date();
  var y = x.getFullYear(), mo = __pad2(x.getMonth() + 1), da = __pad2(x.getDate());
  var hh = __pad2(x.getHours()), mi = __pad2(x.getMinutes()), ss = __pad2(x.getSeconds());
  var f = String(fmt || 'yyyy-MM-dd');
  return f.replace(/yyyy/g, y).replace(/MM/g, mo).replace(/dd/g, da)
          .replace(/HH/g, hh).replace(/mm/g, mi).replace(/ss/g, ss);
};

// ---- 시트 모의: 이름 → FakeSheet -------------------------------------------
var __DB = {};
function __sheet(name) { return __DB[name] || null; }
initializeSheets = function () { return { success: true, message: 'test' }; };
SpreadsheetApp = {
  getActiveSpreadsheet: function () {
    return {
      getId: function () { return __SS_ID; },
      getName: function () { return '테스트시트'; },
      getSheetByName: function (n) { return __DB[n] || null; },
      insertSheet: function (n) { var sh = new FakeSheet([]); __DB[n] = sh; return sh; }
    };
  }
};
FakeSheet.prototype.deleteRow = function (i) { this.rows.splice(i - 1, 1); };
FakeSheet.prototype.setFrozenRows = function () { return this; };

// ---- 잠금 모의 --------------------------------------------------------------
var LockService = {
  getScriptLock: function () { return { waitLock: function () {}, releaseLock: function () {} }; }
};

// ---- 분석 경로 모의 ---------------------------------------------------------
var __OCR = { text: '', mode: 'ok' };
bizCertOcrText_ = function (bytes, mime, name) {
  if (__OCR.mode === 'throw') throw new Error('드라이브 문서 변환 실패 (HTTP 500)');
  return __OCR.text;
};
var __GEMINI = { on: false, reply: null };
geminiKey_ = function () { return __GEMINI.on ? 'test-key' : ''; };
geminiModelChain_ = function () { return [{ id: 'gemini-4-neon', label: 'Gemini 4 Neon' }]; };
geminiAnalyzeNotice_ = function () {
  if (__GEMINI.reply) return __GEMINI.reply;
  return { docKind: '삭감통보서', summaryLines: ['삭감 요약 A'], codes: ['조정코드 0231'], dates: ['통보일 2026-11-20'], reasonNote: 'AI 사유', appealDraft: '' };
};

// ---- 사용자 ------------------------------------------------------------------
var __USER = { 아이디: 'master', 담당자명: '마스터', 권한: 'MASTER' };
requireUser_ = function (token) {
  if (!token) throw new Error('로그인이 필요합니다. 다시 로그인해 주세요.');
  return __USER;
};
isMaster_ = function (u) { return String((u && u.권한) || '').toUpperCase() === 'MASTER'; };
"""

CASES_JS = r"""
var __RESULT = { passed: 0, failed: 0, cases: [] };
function __t(name, fn) {
  try { fn(); __RESULT.passed++; __RESULT.cases.push({ name: name, ok: true }); }
  catch (e) { __RESULT.failed++; __RESULT.cases.push({ name: name, ok: false, err: String((e && e.message) || e) }); }
}
function __eq(actual, expected, msg) {
  if (String(actual) !== String(expected)) throw new Error((msg || '') + ' 기대=' + expected + ' 실제=' + actual);
}
function __ok(cond, msg) { if (!cond) throw new Error(msg || '조건이 거짓'); }

const ARCHIVE_HEADERS = ['기록ID', '분석일시', '문서종류', '거래처코드', '거래처명', '품목명', '문서번호코드',
  '시행적용일', '핵심취지', '요약', '초안', '원본파일URL', '파일명', '분석엔진', '작성자'];

const CUT_TEXT =
  '건강보험심사평가원\n' +
  '심사결과통보서 (요양기관용)\n' +
  '\n' +
  '요양기관명: 서울연세내과의원\n' +
  '접수번호: 2026-11-12345\n' +
  '통보일: 2026.11.20\n' +
  '\n' +
  '1. 삭감(조정) 내역\n' +
  '   - 조정코드: 0231 / 삭감사유: 약제 투여 기준(1일 1회)을 초과하여 처방된 건으로 확인되어 1회분을 삭감 조정함.\n' +
  '   - 대상 품목: 케토롤락 트로메타민 주 30mg (보험코드 645001230)\n' +
  '2. 조정 사유 요약\n' +
  '   - 요양급여의 적용기준 및 방법에 관한 세부사항(보건복지부 고시)에 따라 1일 1회만 인정됨.\n' +
  '3. 이의신청은 통보일로부터 90일 이내에 가능합니다.';

const GOSI_TEXT =
  '보건복지부 고시 제2026-312호\n' +
  '요양급여의 적용기준 및 방법에 관한 세부사항 일부개정\n' +
  '1. 개정 사유\n' +
  '  약제급여목록 및 급여상한금액표 개정에 따라 약제의 급여 기준을 정비하고자 함.\n' +
  '2. 주요 내용\n' +
  '  가. 리투아민 성분 주사제는 다음 상병에 한하여 급여를 인정함: [상병코드 기재]\n' +
  '3. 시행일: 2026.12.1부터 시행';

function __reset() {
  __DB['고시삭감기록'] = new FakeSheet([ARCHIVE_HEADERS.slice()]);
  __DRIVE_CALLS.created = [];
  __DRIVE_CALLS.folders = [];
  __DRIVE_CALLS.deleted = [];
  __OCR.text = CUT_TEXT;
  __OCR.mode = 'ok';
  __GEMINI.on = false;
  __GEMINI.reply = null;
  __USER = { 아이디: 'master', 담당자명: '마스터', 권한: 'MASTER' };
}
function __rows() { return (__DB['고시삭감기록'] || new FakeSheet([])).rows; }
function __rowCount() { var r = __rows(); return r.length > 1 ? r.length - 1 : 0; }
function __lastRow() { var r = __rows(); return r[r.length - 1] || []; }
function __col(row, name) { return String(row[ARCHIVE_HEADERS.indexOf(name)] === undefined ? '' : row[ARCHIVE_HEADERS.indexOf(name)]); }
function __base64() { return 'aGVsbG8='; }   // 'hello'

// ---------------------------------------------------------------- 0) 스키마
__t('스키마: SHEET_NAMES.NOTICE_ARCHIVE · 15칸 헤더', function () {
  __eq(SHEET_NAMES.NOTICE_ARCHIVE, '고시삭감기록');
  var h = SHEET_HEADERS['고시삭감기록'];
  __ok(Array.isArray(h), '헤더 배열');
  __eq(h.length, 15);
  __eq(h.join('|'), ARCHIVE_HEADERS.join('|'));
});

__t('apiFunctions_ 에 조회·삭제가 등록됨', function () {
  var fns = apiFunctions_();
  __ok(typeof fns.getNoticeArchive === 'function', 'getNoticeArchive');
  __ok(typeof fns.deleteNoticeArchive === 'function', 'deleteNoticeArchive');
});

// ---------------------------------------------------------------- 1) OCR 성공 → 아카이브
__t('OCR 분석 성공 → 원본 저장 + 시트 한 줄 + archiveId/fileUrl', function () {
  __reset();
  var r = analyzeNoticeOrCutDoc({
    fileName: 'cut-notice.jpg', mimeType: 'image/jpeg', base64: __base64(),
    docType: 'auto', clientCode: 'S001', clientName: '서울연세내과의원', itemName: '케토롤락 주'
  }, 'tok');

  __ok(r.success, 'success');
  __eq(r.archiveSkipped, undefined);
  __ok(/^NR-\d{8}-\d{6}-\d{4}$/.test(r.archiveId), '기록ID 형식: ' + r.archiveId);
  __ok(/^https:\/\/drive\.google\.com\//.test(r.fileUrl), 'fileUrl: ' + r.fileUrl);
  __eq(__DRIVE_CALLS.created.length, 1);
  __ok(/^고시삭감_\d{8}_\d{6}_cut-notice\.jpg$/.test(__DRIVE_CALLS.created[0].name), '파일명: ' + __DRIVE_CALLS.created[0].name);
  __ok(__DRIVE_CALLS.folders.some(function (f) { return f.name === '수메디팜_고시삭감_자료실'; }), '자료실 폴더');
  __eq(__rowCount(), 1);

  var row = __lastRow();
  __eq(__col(row, '기록ID'), r.archiveId);
  __ok(/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$/.test(__col(row, '분석일시')), '분석일시: ' + __col(row, '분석일시'));
  __eq(__col(row, '문서종류'), '삭감통보서');
  __eq(__col(row, '거래처코드'), 'S001');
  __eq(__col(row, '거래처명'), '서울연세내과의원');
  __eq(__col(row, '품목명'), '케토롤락 주');
  __ok(__col(row, '문서번호코드').indexOf('조정코드 0231') !== -1, '문서번호코드: ' + __col(row, '문서번호코드'));
  __ok(__col(row, '시행적용일').indexOf('2026-11-20') !== -1, '시행적용일: ' + __col(row, '시행적용일'));
  __ok(__col(row, '핵심취지').length > 0, '핵심취지: ' + __col(row, '핵심취지'));
  __ok(__col(row, '요약').indexOf('\n') !== -1, '요약 여러 줄');
  __ok(__col(row, '초안').indexOf('이의신청') !== -1, '초안');
  __eq(__col(row, '원본파일URL'), r.fileUrl);
  __eq(__col(row, '파일명'), r.archiveFileName);
  __eq(__col(row, '분석엔진'), '무료 OCR');
  __eq(__col(row, '작성자'), '마스터');
});

__t('자료실 폴더는 두 번째부터 새로 만들지 않음', function () {
  __reset();
  analyzeNoticeOrCutDoc({ fileName: 'a.jpg', base64: __base64(), docType: 'cut' }, 'tok');
  analyzeNoticeOrCutDoc({ fileName: 'b.jpg', base64: __base64(), docType: 'cut' }, 'tok');
  var made = __DRIVE_CALLS.folders.filter(function (f) { return f.name === '수메디팜_고시삭감_자료실'; });
  __eq(made.length, 1);
  __eq(__rowCount(), 2);
});

__t('고시·공지도 기록되고 문서종류·엔진이 그대로', function () {
  __reset();
  __OCR.text = GOSI_TEXT;
  var r = analyzeNoticeOrCutDoc({ fileName: 'gosi.pdf', mimeType: 'application/pdf', base64: __base64(), docType: 'notice' }, 'tok');
  __eq(__rowCount(), 1);
  __eq(__col(__lastRow(), '문서종류'), '고시·공지');
  __eq(__col(__lastRow(), '분석엔진'), '무료 OCR');
  __ok(/\.pdf$/.test(r.archiveFileName), 'PDF 확장자: ' + r.archiveFileName);
});

// ---------------------------------------------------------------- 2) Gemini 경로
__t('Gemini 분석 성공도 기록 — 분석엔진에 모델명', function () {
  __reset();
  __GEMINI.on = true;
  __GEMINI.reply = { docKind: '삭감통보서', summaryLines: ['AI 요약 1', 'AI 요약 2'], codes: ['조정코드 0231'],
    dates: ['통보일 2026-11-20'], reasonNote: 'AI 사유', appealDraft: 'AI 초안 [환자 상병/진료내역 기재]' };
  var r = analyzeNoticeOrCutDoc({ fileName: 'ai.jpg', base64: __base64(), docType: 'auto', clientName: '마포튼튼약국' }, 'tok');
  __eq(r.analysisEngine, 'gemini');
  __ok(/^NR-/.test(r.archiveId), 'archiveId');
  __eq(__col(__lastRow(), '분석엔진'), 'Gemini (gemini-4-neon)');
  __eq(__col(__lastRow(), '요약'), 'AI 요약 1\nAI 요약 2');
  __eq(__col(__lastRow(), '거래처명'), '마포튼튼약국');
});

// ---------------------------------------------------------------- 3) skipArchive
__t('skipArchive:true → 저장·기록 없음', function () {
  __reset();
  var r = analyzeNoticeOrCutDoc({ fileName: 'skip.jpg', base64: __base64(), docType: 'cut', skipArchive: true }, 'tok');
  __eq(r.archiveSkipped, true);
  __eq(r.archiveId, '');
  __eq(r.fileUrl, '');
  __eq(__DRIVE_CALLS.created.length, 0);
  __eq(__rowCount(), 0);
});

// ---------------------------------------------------------------- 4) 원본 저장 실패
__t('원본 저장 실패해도 분석·시트 기록은 계속', function () {
  __reset();
  var origFolder = noticeArchiveFolder_;
  noticeArchiveFolder_ = function () { throw new Error('드라이브 폴더 권한 없음(테스트)'); };
  var r = analyzeNoticeOrCutDoc({ fileName: 'fail.jpg', base64: __base64(), docType: 'cut' }, 'tok');
  noticeArchiveFolder_ = origFolder;
  __ok(r.success, 'success');
  __ok(r.ocrOk, 'ocrOk');
  __ok(/원본 파일 저장 실패/.test(r.archiveError), 'archiveError: ' + r.archiveError);
  __eq(r.fileUrl, '');
  __eq(__rowCount(), 1);
  __ok(/^NR-/.test(__col(__lastRow(), '기록ID')), '기록ID 는 남음');
  __eq(__col(__lastRow(), '원본파일URL'), '');
});

// ---------------------------------------------------------------- 5) 시트 기록 실패
__t('시트 기록 실패해도 분석 결과·fileUrl 은 정상', function () {
  __reset();
  var origGet = getSheet_;
  getSheet_ = function (name) { if (name === SHEET_NAMES.NOTICE_ARCHIVE) throw new Error('시트를 찾지 못했습니다(테스트)'); return origGet(name); };
  var r = analyzeNoticeOrCutDoc({ fileName: 'sheetfail.jpg', base64: __base64(), docType: 'cut' }, 'tok');
  getSheet_ = origGet;
  __ok(r.success, 'success');
  __ok(/^https:\/\/drive\.google\.com\//.test(r.fileUrl), 'fileUrl 은 살아 있음');
  __ok(/시트 기록 실패/.test(r.archiveError), 'archiveError: ' + r.archiveError);
  __eq(r.archiveId, '');
});

// ---------------------------------------------------------------- 6) 기록 대상 아님
__t('요약·읽은 글자가 모두 없으면 기록하지 않음(OCR 실패)', function () {
  __reset();
  __OCR.mode = 'throw';
  var r = analyzeNoticeOrCutDoc({ fileName: 'blur.jpg', base64: __base64(), docType: 'cut' }, 'tok');
  __ok(/글자를 읽지 못했습니다/.test(r.message), '안내: ' + r.message);
  __eq(__rowCount(), 0);
  __eq(__DRIVE_CALLS.created.length, 0);
});

// ---------------------------------------------------------------- 7) 조회
function __seed() {
  __reset();
  var sheet = __DB['고시삭감기록'];
  function add(id, at, kind, clinic, item, docNo, gist, summary, draft, url, author, engine) {
    writeRowByHeaders_(sheet, {
      '기록ID': id, '분석일시': at, '문서종류': kind, '거래처코드': '', '거래처명': clinic, '품목명': item,
      '문서번호코드': docNo, '시행적용일': '', '핵심취지': gist, '요약': summary, '초안': draft || '',
      '원본파일URL': url || '', '파일명': '', '분석엔진': engine || '무료 OCR', '작성자': author || '마스터'
    }, null, { textCols: ['분석일시'] });
  }
  add('NR-20261120-101500-1001', '2026-11-20 10:15:00', '삭감통보서', '서울연세내과의원', '케토롤락 주', '조정코드 0231', '투여 기준 초과', '1회분 삭감', '초안A', 'https://drive.google.com/file/d/AAA111AAA111/view', '마스터');
  add('NR-20261121-090000-1002', '2026-11-21 09:00:00', '삭감통보서', '부산정형외과', '리투아민 주', '조정코드 0455', '상병 기준 미충족', '삭감 처리', '초안B', 'https://drive.google.com/file/d/BBB222BBB222/view', '최충의');
  add('NR-20261122-113000-1003', '2026-11-22 11:30:00', '고시·공지', '', '', '제2026-312호', '약제 급여 기준 개정', '리투아민 급여 인정', '초안C', '', '마스터');
}

__t('조회: 최신순 정렬 · 필드 매핑', function () {
  __seed();
  var all = getNoticeArchive('', 'all', 'tok');
  __eq(all.length, 3);
  __eq(all[0].archiveId, 'NR-20261122-113000-1003');
  __eq(all[2].archiveId, 'NR-20261120-101500-1001');
  __eq(all[2].docKindKey, 'cut');
  __eq(all[0].docKindKey, 'notice');
  __eq(all[2].clientName, '서울연세내과의원');
  __eq(all[2].docNo, '조정코드 0231');
  __eq(all[2].gist, '투여 기준 초과');
  __eq(all[2].draft, '초안A');
  __eq(all[2].engine, '무료 OCR');
  __eq(all[2].author, '마스터');
});

__t('조회: 종류 필터 (cut / notice)', function () {
  __seed();
  var cuts = getNoticeArchive('', 'cut', 'tok');
  __eq(cuts.length, 2);
  __ok(cuts.every(function (x) { return x.docKindKey === 'cut'; }), 'cut 만');
  var notices = getNoticeArchive('', 'notice', 'tok');
  __eq(notices.length, 1);
  __eq(notices[0].archiveId, 'NR-20261122-113000-1003');
});

__t('조회: 병원·품목·문서번호·핵심취지·요약 검색', function () {
  __seed();
  __eq(getNoticeArchive('부산', 'all', 'tok').length, 1);
  __eq(getNoticeArchive('케토롤락', 'all', 'tok')[0].archiveId, 'NR-20261120-101500-1001');
  __eq(getNoticeArchive('0455', 'all', 'tok')[0].archiveId, 'NR-20261121-090000-1002');
  __eq(getNoticeArchive('상병 기준', 'all', 'tok')[0].archiveId, 'NR-20261121-090000-1002');
  __eq(getNoticeArchive('급여 인정', 'all', 'tok')[0].archiveId, 'NR-20261122-113000-1003');
  __eq(getNoticeArchive('없는말', 'all', 'tok').length, 0);
  __eq(getNoticeArchive('부산', 'notice', 'tok').length, 0);
});

__t('조회: 최대 50건', function () {
  __reset();
  var sheet = __DB['고시삭감기록'];
  for (var i = 0; i < 55; i++) {
    writeRowByHeaders_(sheet, {
      '기록ID': 'NR-20261101-0000' + i + '-1000', '분석일시': '2026-11-01 00:00:0' + (i % 10),
      '문서종류': '삭감통보서', '요약': '요약' + i, '작성자': '마스터'
    }, null, { textCols: ['분석일시'] });
  }
  __eq(getNoticeArchive('', 'all', 'tok').length, 50);
});

__t('조회: 로그인 토큰 없으면 거부', function () {
  __seed();
  var threw = '';
  try { getNoticeArchive('', 'all', ''); } catch (e) { threw = String(e.message || e); }
  __ok(/로그인이 필요합니다/.test(threw), '안내: ' + threw);
});

// ---------------------------------------------------------------- 8) 삭제
__t('삭제: 마스터 → 행 삭제 + 원본 휴지통', function () {
  __seed();
  var r = deleteNoticeArchive('NR-20261120-101500-1001', 'tok');
  __eq(r.success, true);
  __eq(__rowCount(), 2);
  var ids = __rows().slice(1).map(function (row) { return __col(row, '기록ID'); });
  __ok(ids.indexOf('NR-20261120-101500-1001') === -1, '행 삭제됨');
  __ok(__DRIVE_CALLS.deleted.indexOf('AAA111AAA111') !== -1, '드라이브 휴지통: ' + __DRIVE_CALLS.deleted.join(','));
});

__t('삭제: 남의 기록은 STAFF 가 지울 수 없음 / 내 기록은 가능', function () {
  __seed();
  __USER = { 아이디: 'choi', 담당자명: '최충의', 권한: 'STAFF' };
  var threw = '';
  try { deleteNoticeArchive('NR-20261120-101500-1001', 'tok'); } catch (e) { threw = String(e.message || e); }
  __ok(/마스터만|내가 올린/.test(threw), '거부 안내: ' + threw);
  var ok = deleteNoticeArchive('NR-20261121-090000-1002', 'tok');
  __eq(ok.success, true);
  __eq(__rowCount(), 2);
});

__t('삭제: 없는 기록·빈 ID·로그인 없음', function () {
  __seed();
  var t1 = '';
  try { deleteNoticeArchive('NR-없는-기록', 'tok'); } catch (e) { t1 = String(e.message || e); }
  __ok(/찾을 수 없는/.test(t1), '안내: ' + t1);
  var t2 = '';
  try { deleteNoticeArchive('', 'tok'); } catch (e) { t2 = String(e.message || e); }
  __ok(/삭제할 기록/.test(t2), '안내: ' + t2);
  var t3 = '';
  try { deleteNoticeArchive('NR-20261120-101500-1001', ''); } catch (e) { t3 = String(e.message || e); }
  __ok(/로그인이 필요합니다/.test(t3), '안내: ' + t3);
  __eq(__rowCount(), 3);
});

__t('삭제: 원본 URL 이 없거나 휴지통 실패해도 행은 지워짐', function () {
  __seed();
  var origGet = DriveApp.getFileById;
  DriveApp.getFileById = function () { throw new Error('권한 없음(테스트)'); };
  var r = deleteNoticeArchive('NR-20261120-101500-1001', 'tok');
  DriveApp.getFileById = origGet;
  __eq(r.success, true);
  __eq(__rowCount(), 2);
});

// ---------------------------------------------------------------- 9) 분석 → 조회 → 삭제 흐름
__t('분석 직후 조회에 바로 나오고 삭제까지 이어짐', function () {
  __reset();
  var r = analyzeNoticeOrCutDoc({ fileName: 'flow.jpg', base64: __base64(), docType: 'cut', clientName: '흐름의원', itemName: '흐름약' }, 'tok');
  var list = getNoticeArchive('흐름', 'cut', 'tok');
  __eq(list.length, 1);
  __eq(list[0].archiveId, r.archiveId);
  __eq(list[0].fileUrl, r.fileUrl);
  __eq(list[0].clientName, '흐름의원');
  var del = deleteNoticeArchive(r.archiveId, 'tok');
  __eq(del.success, true);
  __eq(getNoticeArchive('흐름', 'cut', 'tok').length, 0);
});

JSON.stringify(__RESULT);
"""


def find_codegs(explicit):
    cands = [explicit] if explicit else [
        os.path.join(PROJECT, '..', '..', 'downloads', 'Code.gs_v1.19_보안수정.txt'),
        os.path.join(PROJECT, '..', '..', 'downloads', 'Code.gs'),
        os.path.join(HERE, 'Code.gs'),
    ]
    for p in cands:
        if p and os.path.exists(p):
            return os.path.abspath(p)
    sys.exit('Code.gs 를 찾지 못했습니다. --codegs 경로를 지정해 주세요.')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--codegs', default=None)
    args = ap.parse_args()

    try:
        import quickjs  # type: ignore
    except ImportError:
        sys.exit('quickjs 가 필요합니다: pip install quickjs')

    path = find_codegs(args.codegs)
    src = io.open(path, encoding='utf-8-sig').read()
    ctx = quickjs.Context()

    try:
        ctx.eval('(function(){' + src + '\n})')
    except Exception as e:  # noqa: BLE001
        sys.exit('문법 오류: %s' % e)
    print('✔ 문법 검사 통과 — %s' % os.path.basename(path))

    ctx.eval(MOCK_JS)
    ctx.eval(src)
    ctx.eval(STUB_JS)
    result = json.loads(ctx.eval(CASES_JS))

    for c in result['cases']:
        mark = '✔' if c['ok'] else '✘'
        print('%s %s%s' % (mark, c['name'], '' if c['ok'] else '  → ' + c.get('err', '')))
    print('\n통과 %d / 실패 %d' % (result['passed'], result['failed']))
    sys.exit(0 if result['failed'] == 0 else 1)


if __name__ == '__main__':
    main()
