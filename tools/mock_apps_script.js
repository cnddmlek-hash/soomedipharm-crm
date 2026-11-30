/* ============================================================================
   Apps Script 모의 환경 (테스트용)
   · 구글 시트/메일/속성/캐시/트리거/UrlFetch 를 메모리 객체로 흉내냅니다.
   · 실제 Code.gs 를 그대로 불러 실행하므로, 함수 로직을 그대로 검증합니다.
   ========================================================================== */
var __SHEETS = JSON.parse(__FIXTURES_JSON);
var __MAILS = [];
var __TRIGGERS = [];
var __PROPS = {};
var __CACHE = {};
var __KPIC = JSON.parse(__KPIC_JSON || '{}');
var __HIRA_JSON = (typeof __HIRA_JSON === 'undefined') ? '{}' : __HIRA_JSON;
var __UI_ALERTS = [];

// v1.4에서 추가된 열이 테스트 데이터에 없으면 헤더에 붙여 줍니다.
(function ensureHeaders() {
  var add = {
    '거래처': ['원장성함', '원장생일', '취향/특이사항'],
    '제품마스터': ['성분명', '성분키'],
    '사용자': ['이메일', '요율등급']
  };
  Object.keys(add).forEach(function (name) {
    var t = __SHEETS[name];
    if (!t || !t.length) return;
    var head = t[0];
    add[name].forEach(function (h) {
      if (head.indexOf(h) === -1) {
        head.push(h);
        for (var i = 1; i < t.length; i++) while (t[i].length < head.length) t[i].push('');
      }
    });
  });
})();

function __padRow(row, n) { while (row.length < n) row.push(''); return row; }

/* --------------------------------------------------------------------------
   실제 구글 시트처럼 "입력한 대로" 해석(USER_ENTERED)하는 규칙을 흉내냅니다.
   · 텍스트 서식('@')이 아닌 칸에 '073001620' 을 쓰면 숫자 73001620 이 되고,
     '2026-11' 은 날짜(2026-11-01)가 됩니다. — 현장에서 난 두 가지 버그의 원인
   · setNumberFormat('@') 로 잡아 둔 칸은 문자열 그대로 남습니다.
   -------------------------------------------------------------------------- */
function __userEntered_(v, fmt) {
  if (typeof v !== 'string') return v;
  if (fmt === '@') return v;
  var s = v.trim();
  if (s === '') return '';
  if (/^[-+]?\d+$/.test(s)) return Number(s);                       // 앞자리 0 소실
  var m = /^(\d{4})-(\d{1,2})(?:-(\d{1,2}))?$/.exec(s);
  if (m) return new Date(Date.UTC(+m[1], +m[2] - 1, +(m[3] || 1)));   // '2026-11' → 2026-11-01
  return v;
}

function __cellFormat_(sheet, row, col) {
  return (sheet.formats && sheet.formats[row + ':' + col]) || '';
}

function Range_(sheet, row, col, numRows, numCols) {
  this.sheet = sheet;
  this.row = row; this.col = col;
  this.numRows = numRows === undefined ? 1 : numRows;
  this.numCols = numCols === undefined ? 1 : numCols;
}
Range_.prototype.getValues = function () {
  var out = [];
  for (var r = 0; r < this.numRows; r++) {
    var line = [];
    for (var c = 0; c < this.numCols; c++) {
      var src = this.sheet.values[this.row - 1 + r];
      line.push(src ? (src[this.col - 1 + c] === undefined ? '' : src[this.col - 1 + c]) : '');
    }
    out.push(line);
  }
  return out;
};
Range_.prototype.getValue = function () { return this.getValues()[0][0]; };
Range_.prototype.setValue = function (v) {
  for (var r = 0; r < this.numRows; r++) {
    var idx = this.row - 1 + r;
    __padRow(this.sheet.values[idx] = this.sheet.values[idx] || [], this.col);
    this.sheet.values[idx][this.col - 1] = __userEntered_(v, __cellFormat_(this.sheet, this.row + r, this.col));
  }
  return this;
};
Range_.prototype.setValues = function (vals) {
  for (var r = 0; r < vals.length; r++) {
    var idx = this.row - 1 + r;
    var target = this.sheet.values[idx] = this.sheet.values[idx] || [];
    for (var c = 0; c < vals[r].length; c++) {
      target[this.col - 1 + c] = __userEntered_(vals[r][c], __cellFormat_(this.sheet, this.row + r, this.col + c));
    }
  }
  return this;
};
Range_.prototype.setNumberFormat = function (fmt) {
  this.sheet.formats = this.sheet.formats || {};
  for (var r = 0; r < this.numRows; r++) {
    for (var c = 0; c < this.numCols; c++) {
      this.sheet.formats[(this.row + r) + ':' + (this.col + c)] = String(fmt || '');
    }
  }
  return this;
};
Range_.prototype.setBackground = function () { return this; };
Range_.prototype.setFontWeight = function () { return this; };
Range_.prototype.setFontColor = function () { return this; };
Range_.prototype.setFontSize = function () { return this; };
Range_.prototype.setHorizontalAlignment = function () { return this; };

function Sheet_(name, values) {
  this.name = name;
  this.values = values || [];
  this.formats = {};
}
Sheet_.prototype.getName = function () { return this.name; };
Sheet_.prototype.getLastRow = function () {
  var n = 0;
  for (var i = 0; i < this.values.length; i++) {
    var row = this.values[i] || [];
    for (var j = 0; j < row.length; j++) { if (String(row[j]) !== '') { n = i + 1; break; } }
  }
  return n;
};
Sheet_.prototype.getLastColumn = function () {
  var m = 0;
  for (var i = 0; i < this.values.length; i++) m = Math.max(m, (this.values[i] || []).length);
  return m;
};
Sheet_.prototype.getRange = function (row, col, numRows, numCols) {
  return new Range_(this, row, col, numRows, numCols);
};
Sheet_.prototype.appendRow = function (arr) {
  var idx = this.values.length;
  var row = [];
  for (var c = 0; c < arr.length; c++) row.push(__userEntered_(arr[c], __cellFormat_(this, idx + 1, c + 1)));
  this.values.push(row);
};
Sheet_.prototype.deleteRow = function (i) { this.values.splice(i - 1, 1); };
Sheet_.prototype.setFrozenRows = function () { return this; };
Sheet_.prototype.getDataRange = function () {
  return new Range_(this, 1, 1, Math.max(1, this.getLastRow()), Math.max(1, this.getLastColumn()));
};

var __SHEET_OBJS = {};
Object.keys(__SHEETS).forEach(function (name) { __SHEET_OBJS[name] = new Sheet_(name, __SHEETS[name]); });

var SpreadsheetApp = {
  getActiveSpreadsheet: function () {
    return {
      getName: function () { return 'TEST_CRM'; },
      getSheetByName: function (n) { return __SHEET_OBJS[n] || null; },
      getSheets: function () { return Object.keys(__SHEET_OBJS).map(function (k) { return __SHEET_OBJS[k]; }); },
      insertSheet: function (n) { __SHEET_OBJS[n] = new Sheet_(n, []); return __SHEET_OBJS[n]; }
    };
  },
  getUi: function () {
    var menu = {
      addItem: function () { return menu; },
      addSeparator: function () { return menu; },
      addToUi: function () { return menu; }
    };
    return {
      createMenu: function () { return menu; },
      alert: function (msg) { __UI_ALERTS.push(String(msg)); }
    };
  }
};

var Session = {
  getScriptTimeZone: function () { return 'Asia/Seoul'; },
  getActiveUser: function () { return { getEmail: function () { return 'tester@example.com'; } }; }
};

function pad2_(n) { return (n < 10 ? '0' : '') + n; }

var Utilities = {
  formatDate: function (d, tz, fmt) {
    var date = (d instanceof Date) ? d : new Date(d);
    // Asia/Seoul 고정 오프셋(+9h)으로 변환
    var t = new Date(date.getTime() + 9 * 3600 * 1000);
    return String(fmt)
      .replace(/yyyy/g, String(t.getUTCFullYear()))
      .replace(/MM/g, pad2_(t.getUTCMonth() + 1))
      .replace(/dd/g, pad2_(t.getUTCDate()))
      .replace(/HH/g, pad2_(t.getUTCHours()))
      .replace(/mm/g, pad2_(t.getUTCMinutes()))
      .replace(/ss/g, pad2_(t.getUTCSeconds()));
  },
  getUuid: function () { return 'uuid-' + Math.random().toString(16).slice(2); },
  base64Encode: function (s) { return String(s).replace(/[^A-Za-z0-9]/g, '_').slice(0, 80); },
  newBlob: function (a, b) { return { a: a, b: b }; },
  // v1.34 테스트 보수 — 비밀번호 해시(computeDigest) 모의 구현
  //  · 실제 SHA-256 은 아니고, 같은 입력이면 같은 32바이트 배열을 돌려주는 결정적 해시입니다.
  //  · 테스트는 '값이 매번 같고 다른 비밀번호면 달라진다'만 확인하므로 이 정도면 충분합니다.
  DigestAlgorithm: { MD5: 'MD5', SHA_256: 'SHA_256' },
  Charset: { UTF_8: 'UTF_8' },
  computeDigest: function (alg, value) {
    var s = String(value == null ? '' : value);
    var out = [];
    var h1 = 5381, h2 = 52711;
    for (var i = 0; i < s.length; i++) {
      h1 = ((h1 * 33) ^ s.charCodeAt(i)) >>> 0;
      h2 = ((h2 * 31) + s.charCodeAt(i)) >>> 0;
    }
    for (var j = 0; j < 32; j++) {
      h1 = ((h1 * 1103515245) + 12345) >>> 0;
      h2 = ((h2 ^ (h1 >>> 7)) * 2654435761) >>> 0;
      out.push((h1 ^ h2) & 0xff);
    }
    return out;
  }
};

var PropertiesService = {
  getScriptProperties: function () {
    return {
      getProperty: function (k) { return __PROPS[k] === undefined ? null : __PROPS[k]; },
      setProperty: function (k, v) { __PROPS[k] = String(v); },
      deleteProperty: function (k) { delete __PROPS[k]; },
      getProperties: function () { return JSON.parse(JSON.stringify(__PROPS)); }
    };
  }
};

var CacheService = {
  getScriptCache: function () {
    return {
      get: function (k) { return __CACHE[k] === undefined ? null : __CACHE[k]; },
      put: function (k, v) { __CACHE[k] = String(v); },
      remove: function (k) { delete __CACHE[k]; }
    };
  }
};

var MailApp = {
  sendEmail: function (opt) {
    if (!opt || !opt.to) throw new Error('수신자 없음');
    __MAILS.push({ to: opt.to, subject: opt.subject, body: opt.body, name: opt.name });
    return {};
  }
};

var ScriptApp = {
  getProjectTriggers: function () { return __TRIGGERS.slice(); },
  newTrigger: function (fn) {
    var t = {
      fn: fn,
      getHandlerFunction: function () { return fn; },
      timeBased: function () { return t; },
      atHour: function () { return t; },
      everyDays: function () { return t; },
      create: function () { __TRIGGERS.push(t); return t; }
    };
    return t;
  },
  deleteTrigger: function (t) {
    var i = __TRIGGERS.indexOf(t);
    if (i >= 0) __TRIGGERS.splice(i, 1);
    else {
      for (var k = __TRIGGERS.length - 1; k >= 0; k--) {
        if (__TRIGGERS[k] === t || (t && __TRIGGERS[k].fn === t.fn)) { __TRIGGERS.splice(k, 1); break; }
      }
    }
  }
};

var UrlFetchApp = {
  fetch: function (url) {
    var body = '';
    var u = String(url);
    if (u.indexOf('api/searchDrug') !== -1) body = JSON.stringify(__kpicSearchResponse_(u));
    else if (u.indexOf('ajax_result_drug2') !== -1) body = JSON.stringify(__kpicDetailResponse_(u));
    else if (u.indexOf('/B551182/') !== -1) {
      var hira = __hiraResponse_(u);
      return { getResponseCode: function () { return hira.code; }, getContentText: function () { return hira.body; } };
    }
    else return { getResponseCode: function () { return 404; }, getContentText: function () { return ''; } };
    return { getResponseCode: function () { return 200; }, getContentText: function () { return body; } };
  }
};

/* --------------------------------------------------------------------------
   심평원(HIRA) 공공데이터포털 모의 응답
   · fixtures/hira.json 의 병원·진료과목·비급여·평가 자료를 실제 API 응답 모양으로 돌려줍니다.
   · ServiceKey 가 fixture key 와 다르면 실제처럼 403 + OpenAPI_ServiceResponse 를 냅니다.
   -------------------------------------------------------------------------- */
var __HIRA = JSON.parse(__HIRA_JSON || '{}');
var __HIRA_CALLS = [];

function __hiraParam_(url, name) {
  var m = new RegExp('[?&]' + name + '=([^&]*)').exec(String(url));
  return m ? decodeURIComponent(m[1]) : '';
}

function __hiraJson_(items, total) {
  return JSON.stringify({
    response: {
      header: { resultCode: items.length ? '00' : '03', resultMsg: items.length ? 'NORMAL SERVICE.' : 'NODATA_ERROR' },
      body: { numOfRows: items.length, pageNo: 1, totalCount: total === undefined ? items.length : total, items: { item: items } }
    }
  });
}

function __hiraXmlEscape_(s) {
  return String(s === undefined || s === null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

function __hiraXml_(items, total) {
  var rows = items.map(function (it) {
    var inner = Object.keys(it).map(function (k) {
      return '<' + k + '>' + __hiraXmlEscape_(it[k]) + '</' + k + '>';
    }).join('');
    return '<item>' + inner + '</item>';
  }).join('');
  return '<?xml version="1.0" encoding="UTF-8"?>' +
    '<response><header><resultCode>' + (items.length ? '00' : '03') + '</resultCode>' +
    '<resultMsg>' + (items.length ? 'NORMAL SERVICE.' : 'NODATA_ERROR') + '</resultMsg></header>' +
    '<body><numOfRows>' + items.length + '</numOfRows><pageNo>1</pageNo>' +
    '<totalCount>' + (total === undefined ? items.length : total) + '</totalCount>' +
    '<items>' + rows + '</items></body></response>';
}

function __hiraErrorBody_(xml) {
  if (xml) {
    return '<?xml version="1.0" encoding="UTF-8"?><OpenAPI_ServiceResponse>' +
      '<cmmMsgHeader><errMsg>SERVICE_KEY_IS_NOT_REGISTERED_ERROR</errMsg>' +
      '<returnAuthMsg>등록되지 않은 서비스키</returnAuthMsg>' +
      '<returnReasonCode>30</returnReasonCode></cmmMsgHeader></OpenAPI_ServiceResponse>';
  }
  return JSON.stringify({
    OpenAPI_ServiceResponse: {
      cmmMsgHeader: {
        errMsg: 'SERVICE_KEY_IS_NOT_REGISTERED_ERROR',
        returnAuthMsg: '등록되지 않은 서비스키',
        returnReasonCode: '30'
      }
    }
  });
}

function __hiraResponse_(url) {
  var u = String(url);
  var key = __hiraParam_(u, 'ServiceKey');
  var wantJson = __hiraParam_(u, '_type') === 'json';
  var isNonPay = u.indexOf('getNonPaymentItemHospDtlList') !== -1;
  __HIRA_CALLS.push(u);

  if (__HIRA.key && key !== __HIRA.key) {
    return { code: 403, body: __hiraErrorBody_(!wantJson || isNonPay) };
  }

  var ykiho = __hiraParam_(u, 'ykiho');
  var yadmNm = __hiraParam_(u, 'yadmNm');

  if (u.indexOf('getHospBasisList') !== -1) {
    // v1.40 — 실제 API 처럼 dgsbjtCd(진료과목코드)로 걸러 줍니다 (페이지는 무시)
    var dgsbjtCd = __hiraParam_(u, 'dgsbjtCd');
    var all = (__HIRA.hospitals || []);
    var hit = all.filter(function (h) {
      if (yadmNm && String(h.yadmNm).indexOf(yadmNm) === -1) return false;
      if (dgsbjtCd && String(h.dgsbjtCd || '') !== dgsbjtCd) return false;
      return true;
    });
    return { code: 200, body: wantJson ? __hiraJson_(hit, hit.length) : __hiraXml_(hit, hit.length) };
  }
  if (u.indexOf('getDgsbjtInfo2.8') !== -1) {
    var dg = ((__HIRA.dgsbjt || {})[ykiho]) || [];
    return { code: 200, body: wantJson ? __hiraJson_(dg, dg.length) : __hiraXml_(dg, dg.length) };
  }
  if (u.indexOf('getSpcSbjtSdrInfo2.8') !== -1) {
    var sd = ((__HIRA.sdr || {})[ykiho]) || [];
    return { code: 200, body: wantJson ? __hiraJson_(sd, sd.length) : __hiraXml_(sd, sd.length) };
  }
  if (isNonPay) {
    var np = ((__HIRA.nonpay || {})[ykiho]) || [];
    return { code: 200, body: __hiraXml_(np, np.length) };   // 이 서비스는 XML 만 응답
  }
  if (u.indexOf('getHospAsmInfo1') !== -1) {
    var asm = ((__HIRA.asm || {})[ykiho]) || [];
    return { code: 200, body: wantJson ? __hiraJson_(asm, asm.length) : __hiraXml_(asm, asm.length) };
  }
  return { code: 404, body: '' };
}

/* --------------------------------------------------------------------------
   XmlService 모의 구현 — parseHiraXml_ 이 쓰는 만큼만 지원
   -------------------------------------------------------------------------- */
function __XmlEl_(name, children, text) {
  this._name = name;
  this._children = children || [];
  this._text = text || '';
}
__XmlEl_.prototype.getName = function () { return this._name; };
__XmlEl_.prototype.getText = function () { return this._text; };
__XmlEl_.prototype.getChild = function (name) {
  for (var i = 0; i < this._children.length; i++) {
    if (this._children[i]._name === name) return this._children[i];
  }
  return null;
};
__XmlEl_.prototype.getChildren = function (name) {
  if (name === undefined) return this._children.slice();
  return this._children.filter(function (c) { return c._name === name; });
};

function __parseXml_(source) {
  var s = String(source || '').replace(/<\?[\s\S]*?\?>/g, '').replace(/<!--[\s\S]*?-->/g, '');
  var i = 0;
  function parseEl() {
    var m = /^<([A-Za-z0-9_:.\-]+)[^>]*>/.exec(s.slice(i));
    if (!m) return null;
    i += m[0].length;
    var name = m[1];
    var children = [];
    var text = '';
    while (i < s.length) {
      if (s.slice(i, i + 2) === '</') {
        var end = s.indexOf('>', i);
        i = end === -1 ? s.length : end + 1;
        return new __XmlEl_(name, children, text.trim());
      }
      if (s[i] === '<') {
        var child = parseEl();
        if (!child) break;
        children.push(child);
        continue;
      }
      var next = s.indexOf('<', i);
      text += (next === -1) ? s.slice(i) : s.slice(i, next);
      i = next === -1 ? s.length : next;
    }
    return new __XmlEl_(name, children, text.trim());
  }
  while (i < s.length && s[i] !== '<') i++;
  return parseEl();
}

var XmlService = {
  parse: function (source) {
    var root = __parseXml_(source);
    return { getRootElement: function () { return root; } };
  }
};

/** 약학정보원 검색 모의 응답 — drugName 파라미터로 실제 검색처럼 걸러 줍니다 */
function __kpicSearchResponse_(url) {
  var all = (__KPIC.search && __KPIC.search.items) || [];
  var m = /[?&]drugName=([^&]*)/.exec(String(url));
  var q = m ? decodeURIComponent(m[1]).replace(/\s+/g, '') : '';
  if (!q) return { items: all, total: all.length };
  var hit = all.filter(function (it) {
    var n = String(it.drug_name || '').replace(/\s+/g, '');
    var ing = String(it.list_sunb_name || '').replace(/\s+/g, '').toLowerCase();
    return n.indexOf(q) !== -1 || (q.length >= 3 && ing.indexOf(q.toLowerCase()) !== -1);
  });
  if (!hit.length) return { items: all, total: (__KPIC.search && __KPIC.search.total) || all.length };
  return { items: hit, total: hit.length };
}

/** 약학정보원 상세 모의 응답 — drug_cd 로 골라 줍니다 */
function __kpicDetailResponse_(url) {
  var all = (__KPIC.detail && __KPIC.detail.length !== undefined) ? __KPIC.detail : (__KPIC.detail ? [__KPIC.detail] : []);
  var m = /[?&]drug_cd=([^&]*)/.exec(String(url));
  var code = m ? decodeURIComponent(m[1]) : '';
  if (!code) return all;
  var hit = all.filter(function (d) { return String(d.drug_code) === code; });
  return hit.length ? hit : all;
}

var ContentService = {
  MimeType: { JSON: 'json', JAVASCRIPT: 'js' },
  createTextOutput: function (s) {
    return { setMimeType: function () { return { getContent: function () { return s; } }; }, _s: s };
  }
};

var HtmlService = {
  XFrameOptionsMode: { ALLOWALL: 'ALLOWALL' },
  createHtmlOutputFromFile: function () {
    return {
      setTitle: function () { return this; },
      addMetaTag: function () { return this; },
      setXFrameOptionsMode: function () { return this; }
    };
  }
};

var LockService = {
  getScriptLock: function () {
    return { tryLock: function () { return true; }, releaseLock: function () {}, waitLock: function () {} };
  },
  getDocumentLock: function () { return this.getScriptLock(); }
};


/* --------------------------------------------------------------------------
   v1.44 — 드라이브 모의 구현 (처방 증빙 사진 저장 테스트용)
   · 폴더·파일을 메모리에 두고, 이름으로 찾기/만들기·createFile·getFileById·setTrashed 를 흉내냅니다.
   · 테스트는 __DRIVE.files / __DRIVE.folders 를 직접 들여다볼 수 있습니다.
   -------------------------------------------------------------------------- */
var __DRIVE = { seq: 0, files: [], folders: [] };

function __driveIter_(arr) {
  var i = 0;
  return { hasNext: function () { return i < arr.length; }, next: function () { return arr[i++]; } };
}

function __makeBlob_(data, mime, name) {
  var bytes = [];
  if (Object.prototype.toString.call(data) === '[object Array]') bytes = data.slice();
  else if (typeof data === 'string') {
    for (var i = 0; i < data.length; i++) bytes.push(data.charCodeAt(i) & 0xff);
  }
  return {
    _bytes: bytes,
    mimeType: mime || '',
    name: name || '',
    getBytes: function () { return this._bytes.slice(); },
    getDataAsString: function () {
      var s = '';
      for (var i = 0; i < this._bytes.length; i++) s += String.fromCharCode(this._bytes[i]);
      return s;
    },
    setName: function (n) { this.name = String(n); return this; },
    getName: function () { return this.name; },
    getMimeType: function () { return this.mimeType; }
  };
}
Utilities.newBlob = function (a, b, c) { return __makeBlob_(a, b, c); };

/** base64 → 바이트 배열 (테스트용 실제 디코더) */
Utilities.base64Decode = function (s) {
  var chars = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/';
  var str = String(s == null ? '' : s).replace(/[^A-Za-z0-9+/=]/g, '');
  var out = [], buf = 0, bits = 0;
  for (var i = 0; i < str.length; i++) {
    var ch = str.charAt(i);
    if (ch === '=') break;
    var v = chars.indexOf(ch);
    if (v < 0) continue;
    buf = (buf << 6) | v;
    bits += 6;
    if (bits >= 8) {
      bits -= 8;
      out.push((buf >> bits) & 0xff);
    }
  }
  return out;
};

/** 여러 Blob 을 ZIP 하나로 (바이트만 이어 붙인 가짜 zip) */
Utilities.zip = function (blobs, name) {
  var all = [];
  (blobs || []).forEach(function (b) {
    var bytes = (b && b.getBytes) ? b.getBytes() : [];
    for (var i = 0; i < bytes.length; i++) all.push(bytes[i]);
  });
  return __makeBlob_(all, 'application/zip', name || 'archive.zip');
};

function __driveFileObj_(f) {
  return {
    _f: f,
    getId: function () { return f.id; },
    getName: function () { return f.name; },
    getUrl: function () { return 'https://drive.google.com/file/d/' + f.id + '/view'; },
    getBlob: function () { return f.blob; },
    getSize: function () { return (f.blob && f.blob.getBytes) ? f.blob.getBytes().length : 0; },
    setTrashed: function (v) { f.trashed = v === undefined ? true : !!v; },
    isTrashed: function () { return !!f.trashed; },
    getParents: function () { return __driveIter_([]); }
  };
}

function __driveFolderObj_(d) {
  return {
    _d: d,
    getId: function () { return d.id; },
    getName: function () { return d.name; },
    getUrl: function () { return 'https://drive.google.com/drive/folders/' + d.id; },
    getFoldersByName: function (n) {
      return __driveIter_(__DRIVE.folders.filter(function (x) { return x.parentId === d.id && x.name === String(n); }).map(__driveFolderObj_));
    },
    createFolder: function (n) { return __driveNewFolder_(String(n), d.id); },
    createFile: function (blob) { return __driveNewFile_(blob, d.id); }
  };
}

function __driveNewFolder_(name, parentId) {
  __DRIVE.seq++;
  var d = { id: 'folder-' + __DRIVE.seq, name: String(name), parentId: parentId || '' };
  __DRIVE.folders.push(d);
  return __driveFolderObj_(d);
}

function __driveNewFile_(blob, folderId) {
  __DRIVE.seq++;
  var f = {
    id: 'file-' + __DRIVE.seq,
    name: (blob && blob.getName) ? blob.getName() : (blob && blob.name) || 'file',
    folderId: folderId || '',
    blob: blob,
    trashed: false
  };
  __DRIVE.files.push(f);
  return __driveFileObj_(f);
}

var DriveApp = {
  getFoldersByName: function (n) {
    return __driveIter_(__DRIVE.folders.filter(function (x) { return !x.parentId && x.name === String(n); }).map(__driveFolderObj_));
  },
  createFolder: function (n) { return __driveNewFolder_(String(n), ''); },
  getFileById: function (id) {
    var f = null;
    for (var i = 0; i < __DRIVE.files.length; i++) {
      if (__DRIVE.files[i].id === id || __DRIVE.files[i].name === id) { f = __DRIVE.files[i]; break; }
    }
    if (!f) throw new Error('드라이브 파일을 찾을 수 없습니다: ' + id);
    return __driveFileObj_(f);
  },
  getFolderById: function (id) {
    for (var i = 0; i < __DRIVE.folders.length; i++) {
      if (__DRIVE.folders[i].id === id) return __driveFolderObj_(__DRIVE.folders[i]);
    }
    throw new Error('드라이브 폴더를 찾을 수 없습니다: ' + id);
  }
};

var Logger = { log: function () {} };
