#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
v1.50 🏷️ 경구 성분별 추천 상병코드 — 데이터 빌드/검증
--------------------------------------------------------
초안(`kcd_draft_v150.py`)의 코드를 심평원 상병마스터(KCD-9)와 대조해
공식 상병명을 붙이고, index.html 에 넣을 JS 블록을 만듭니다.

  · 원본: downloads/배포용 상병마스터_251216.xlsx (건강보험심사평가원, KCD-9 · 2026-01-01 시행)
  · 코드가 상병마스터에 없거나 삭제코드면 실패합니다 (지어낸 코드 금지)
  · `진료과성분` 시트의 모든 경구 성분이 매핑(또는 비급여)을 갖는지 확인합니다

사용:
  python3 tools/build_kcd_v150.py            # 검증 + tools/kcd_map_v150.json · JS 블록 생성
  python3 tools/build_kcd_v150.py --xlsx P   # 상병마스터 경로 지정
"""
import json
import pathlib
import pickle
import sys

import openpyxl

HERE = pathlib.Path(__file__).resolve().parent
PROJECT = HERE.parent
ROOT = PROJECT.parent.parent
MASTER = ROOT / 'downloads' / '배포용 상병마스터_251216.xlsx'
SHEET = ROOT / 'downloads' / 'CSO_미니CRM.xlsx'
OUT_JSON = HERE / 'kcd_map_v150.json'
OUT_JS = HERE / 'kcd_work' / 'kcd_block_v150.js'

sys.path.insert(0, str(HERE))
import kcd_draft_v150 as DRAFT          # noqa: E402


def load_master(path):
    wb = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
    rows = []
    started = False
    for r in wb['상병분류기호(전체)'].iter_rows(values_only=True):
        if r[1] == '상병기호':
            started = True
            continue
        if not started or not r[1]:
            continue
        rows.append([str(r[1]).strip(), str(r[2] or '').strip()])
    deleted = {}
    started = False
    for r in wb['삭제코드'].iter_rows(values_only=True):
        if r[1] == '상병기호':
            started = True
            continue
        if started and r[1]:
            deleted[str(r[1]).strip()] = str(r[2] or '').strip()
    return rows, deleted


def fmt(code):
    c = str(code).replace('.', '').upper()
    return c[:3] + '.' + c[3:] if len(c) > 3 else c


def main():
    master_path = MASTER
    if '--xlsx' in sys.argv:
        master_path = pathlib.Path(sys.argv[sys.argv.index('--xlsx') + 1])
    rows, deleted = load_master(master_path)
    name_of = {}
    for code, ko in rows:
        if code not in name_of and ko:
            name_of[code] = ko

    # ── 검증: 쓰인 모든 코드가 상병마스터에 있고, 삭제코드가 아닌지
    used = set()
    for codes in DRAFT.MAP.values():
        used.update(codes)
    for m in DRAFT.DEPT_OVERRIDE.values():
        for codes in m.values():
            used.update(codes)
    bad = sorted(c for c in used if c not in name_of)
    dead = sorted(c for c in used if c in deleted)
    if bad:
        print('[실패] 상병마스터에 없는 코드:', bad)
    if dead:
        print('[실패] KCD-9 삭제코드:', [(c, deleted[c]) for c in dead])
    if bad or dead:
        return 1

    # ── 검증: 진료과성분의 모든 성분이 매핑을 갖는지
    wb = openpyxl.load_workbook(str(SHEET), data_only=True)
    keys = []
    for r in wb['진료과성분'].iter_rows(min_row=2, values_only=True):
        if r[4] and r[4] not in keys:
            keys.append(r[4])
    mapped = set(DRAFT.MAP) | set(DRAFT.NON_BENEFIT)
    missing = [k for k in keys if k not in mapped]
    extra = sorted(mapped - set(keys))
    print('상병마스터 코드 %d개 · 사용 코드 %d개 · 성분 %d개' % (len(name_of), len(used), len(keys)))
    if missing:
        print('[실패] 매핑 없는 성분 %d개: %s' % (len(missing), missing))
        return 1
    if extra:
        print('[참고] 시트에 없는 성분 매핑(지워도 됨): %s' % extra)

    names = {c: name_of[c] for c in sorted(used)}
    data = {
        'meta': {
            'source': '건강보험심사평가원 배포용 상병마스터_251216 (KCD-9, 2026-01-01 시행)',
            'built': '2026-12-03',
            'codes': len(used),
            'ingredients': len(DRAFT.MAP),
            'nonBenefit': len(DRAFT.NON_BENEFIT),
        },
        'names': names,
        'map': DRAFT.MAP,
        'dept': DRAFT.DEPT_OVERRIDE,
        'nonBenefit': DRAFT.NON_BENEFIT,
    }
    OUT_JSON.write_text(json.dumps(data, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')

    def js(obj):
        return json.dumps(obj, ensure_ascii=False, separators=(',', ':'))

    lines = []
    lines.append('  /* KCD_START — v1.50 🏷️ 성분별 추천 상병코드')
    lines.append('     근거: 건강보험심사평가원 「배포용 상병마스터_251216」(KCD-9, 2026-01-01 시행)')
    lines.append('     코드는 점을 뺀 상병기호 그대로 저장하고, 화면에서는 I10.9 처럼 점을 찍어 보여 줍니다.')
    lines.append('     서버(`진료과성분`)가 `상병코드` 필드를 내려 주면 그쪽을 먼저 씁니다. */')
    lines.append("  const KCD_SRC_ = 'KCD-9 · 심평원 상병마스터 2025-12-16';")
    lines.append('  const KCD_NAME_ = ' + js(names) + ';')
    lines.append('  const KCD_MAP_ = ' + js(DRAFT.MAP) + ';')
    lines.append('  const KCD_DEPT_ = ' + js(DRAFT.DEPT_OVERRIDE) + ';')
    lines.append('  const KCD_NONBENEFIT_ = ' + js(DRAFT.NON_BENEFIT) + ';')
    lines.append('  /* KCD_END */')
    OUT_JS.parent.mkdir(parents=True, exist_ok=True)
    OUT_JS.write_text('\n'.join(lines) + '\n', encoding='utf-8')

    # ── 오프라인 검증용 fixture (verify_kcd_v150.py 가 씁니다)
    fx = HERE / 'fixtures'
    fx.mkdir(parents=True, exist_ok=True)
    dept_keys = {}
    for r in wb['진료과성분'].iter_rows(min_row=2, values_only=True):
        if r[4]:
            dept_keys.setdefault(r[0], [])
            if r[4] not in dept_keys[r[0]]:
                dept_keys[r[0]].append(r[4])
    (fx / 'kcd_ingredients_v150.json').write_text(json.dumps({
        'source': 'downloads/CSO_미니CRM.xlsx › 진료과성분',
        'keys': keys, 'dept_keys': dept_keys,
    }, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    (fx / 'kcd9_codes_used.json').write_text(json.dumps({
        'source': '건강보험심사평가원 배포용 상병마스터_251216 (KCD-9)',
        'codes': names,
    }, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print('저장: %s (%d bytes) · JS 블록: %s' % (OUT_JSON.name, OUT_JSON.stat().st_size, OUT_JS))

    # ── 사람이 읽는 대조표 (뽑아 보기)
    for k in keys:
        if k in DRAFT.MAP:
            print('%-70s %s' % (k, ' / '.join('%s %s' % (fmt(c), name_of[c]) for c in DRAFT.MAP[k])))
        else:
            print('%-70s (비급여 — 상병코드 미적용)' % k)
    return 0


if __name__ == '__main__':
    sys.exit(main())
