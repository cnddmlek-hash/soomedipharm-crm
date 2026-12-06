#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v1.54 세부 질환군 패널 — 카드 위쪽만 찍는 스크린샷 도우미."""
import json
import pathlib
import sys

from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import verify_guide_v154 as V  # noqa: E402

INDEX = V.INDEX
SHOTS = V.SHOTS


def prep(pg, payload):
    pg.goto(INDEX.as_uri())
    pg.wait_for_timeout(300)
    pg.evaluate(payload)
    pg.evaluate(V.GO_JS)


def shoot(pg, dept, name):
    pg.evaluate("(d) => loadGuideDept(d)", dept)
    pg.wait_for_timeout(500)
    pg.evaluate("""() => {
      const el = document.querySelector('.gcc-sub-row') || document.querySelector('#guide-depts');
      const card = el.closest('.card') || el;
      card.scrollIntoView({ block: 'start' });
      window.scrollBy(0, -70);
    }""")
    pg.wait_for_timeout(300)
    pg.screenshot(path=str(SHOTS / name), full_page=False)


def main():
    payload = V.MOCK_JS % (json.dumps(V.GUIDE_DATA, ensure_ascii=False), json.dumps(V.DEPTS, ensure_ascii=False))
    with sync_playwright() as p:
        b = p.chromium.launch()
        pc = b.new_page(viewport={'width': 1280, 'height': 900})
        prep(pc, payload)
        shoot(pc, '정형외과', 'CRM-v1.54-카드-세부분류-PC.png')
        shoot(pc, '마취통증의학과', 'CRM-v1.54-카드-세부분류-PC-마취.png')
        pc.close()

        ph = b.new_page(viewport={'width': 390, 'height': 844}, device_scale_factor=2)
        prep(ph, payload)
        shoot(ph, '이비인후과', 'CRM-v1.54-카드-세부분류-폰.png')
        ph.close()
        b.close()
    print('saved')


if __name__ == '__main__':
    main()
