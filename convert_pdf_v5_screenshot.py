"""v5 PDF via per-page screenshot + snap-to-card page breaks.

Strategy:
  - viewport = 1280 x 1810
  - Measure all card/header elements' top/bottom
  - Compute page break positions so no card crosses page boundary:
    for each page, fill cards until next card would overflow, then start next page at next card's top
  - Page N scrollY = first card top of page N (clamped to actual coords)
  - Screenshot each page at its scrollY with 1810px clip
  - Stitch into PDF
"""
import os, tempfile, math
from pathlib import Path

BASE = os.path.dirname(os.path.abspath(__file__))
HTML = os.path.join(BASE, 'html', 'portfolio_김의현_v5.0.0.html')
PDF_OUT = os.path.join(BASE, 'pdf', 'portfolio_김의현_v5.0.0.pdf')
os.makedirs(os.path.dirname(PDF_OUT), exist_ok=True)

PAGE_W = 1280
PAGE_H = 1810

SECTIONS = [
    {'nav_idx': 0, 'sec_id': 'position'},
    {'nav_idx': 1, 'sec_id': 'summary'},
    {'nav_idx': 2, 'sec_id': 'fit'},
    {'nav_idx': 3, 'sec_id': 'track'},
    {'nav_idx': 4, 'sec_id': 'sales'},
    {'nav_idx': 5, 'sec_id': 'stack'},
    {'nav_idx': 6, 'sec_id': 'work'},
    {'nav_idx': 7, 'sec_id': 'commit'},
]
NAV_LABELS = ['01 Positioning', '02 Exec Summary', '03 What I Can Build',
              '04 Track Record', '05 Sales Track', '06 AI Op Stack',
              '07 Proof', '08 Commitment']

# 페이지 분할 시 보호할 카드/헤더 단위 (이들 중 어느 것도 페이지 경계 못 가로지름)
CARD_SELECTORS = ', '.join([
    '.section-head',
    '.timeline .row', '.sales-row', '.stack .box', '.kpi', '.fit-item',
    '.vc', '.vc-card', '.video-card', '.image-card', '.proof-card',
    '.work-item', '.p-row', '.promise', '.promise-card',
    '.client-list', '.closing', '.closing-final', '.signature',
    '.hero-grid', '.kpis', '.hero-episode',
])

from playwright.sync_api import sync_playwright
from PIL import Image, ImageDraw
SIDEBAR_W = 280

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={'width': PAGE_W, 'height': PAGE_H})
    page.add_init_script("""
        document.addEventListener('DOMContentLoaded', () => {
            document.querySelectorAll('.kpi-num').forEach(el => el.dataset.animated='true');
            document.querySelectorAll('.count-up').forEach(el => {
                const t = parseInt(el.dataset.target, 10);
                if (!isNaN(t)) { el.textContent = t.toLocaleString('en-US'); el.dataset.animated='true'; }
            });
        });
    """)
    page.goto(Path(HTML).as_uri(), wait_until='networkidle', timeout=20000)
    page.emulate_media(media='screen')
    # ★ scroll-behavior:smooth 무력화 (scrollTo 즉시 도달)
    page.add_style_tag(content='html, body { scroll-behavior: auto !important; }')
    page.evaluate("""() => {
        document.querySelectorAll('.kpi-num').forEach(el => el.dataset.animated='true');
        document.querySelectorAll('.count-up').forEach(el => {
            const t = parseInt(el.dataset.target, 10);
            if (!isNaN(t)) { el.textContent = t.toLocaleString('en-US'); el.dataset.animated='true'; }
        });
        document.querySelectorAll('img[loading="lazy"]').forEach(i => i.loading='eager');
        document.querySelectorAll('.reveal').forEach(el => el.classList.add('revealed'));
    }""")
    # scroll to trigger lazy load
    page.evaluate("""async () => {
        const total = document.documentElement.scrollHeight;
        for (let y=0; y<total; y+=window.innerHeight) {
            window.scrollTo(0, y);
            await new Promise(r => setTimeout(r, 100));
        }
        window.scrollTo(0, 0);
    }""")
    page.evaluate("""() => Promise.all(
        Array.from(document.images).filter(i => !i.complete).map(i =>
            Promise.race([
                new Promise(r => { i.onload = i.onerror = r; }),
                new Promise(r => setTimeout(r, 5000))
            ])
        )
    )""")
    page.wait_for_timeout(1500)

    # ★ body 끝에 filler 추가 — 마지막 페이지 scrollTo가 clamp 안 되게
    page.evaluate(f"""() => {{
        const filler = document.createElement('div');
        filler.style.cssText = `display:block;width:1px;height:${{2 * {PAGE_H}}}px;background:transparent;`;
        filler.dataset.pdfFiller = '1';
        document.body.appendChild(filler);
    }}""")
    page.wait_for_timeout(300)

    # Measure all card boxes (after layout settles)
    measure_js = f"""() => {{
        const sel = `{CARD_SELECTORS}`;
        const els = Array.from(document.querySelectorAll(sel));
        const boxes = els.map(el => {{
            const r = el.getBoundingClientRect();
            return {{
                top: Math.round(r.top + window.scrollY),
                bottom: Math.round(r.top + window.scrollY + r.height),
                h: Math.round(r.height),
                cls: (el.className || '').toString().split(' ')[0] || el.tagName.toLowerCase(),
            }};
        }}).filter(b => b.h > 0);
        // sort by top
        boxes.sort((a,b) => a.top - b.top);
        return {{
            boxes,
            total_h: document.documentElement.scrollHeight,
        }};
    }}"""
    info = page.evaluate(measure_js)
    boxes = info['boxes']
    total_h = info['total_h']
    print(f'[measure] total_h={total_h}, cards={len(boxes)}')

    # closing 먼저 측정 (페이지 분할 한계로 사용)
    closing_y_pre = page.evaluate("""() => {
        const tails = document.querySelectorAll('.signature, .closing-final, .closing');
        let maxB = 0;
        tails.forEach(el => {
            const r = el.getBoundingClientRect();
            const b = window.scrollY + r.top + r.height;
            if (b > maxB) maxB = b;
        });
        return Math.round(maxB);
    }""")
    effective_h = max(total_h - PAGE_H * 2, closing_y_pre + 100)  # filler 빼고 closing까지

    # snap-to-card 페이지 분할 — 페이지 경계 가로지르는 카드 검사 후 그 top으로 snap
    SNAP_BACK = 6  # 카드 top 위 약간의 여유
    page_starts = [0]
    cur_start = 0
    iter_count = 0
    while True:
        iter_count += 1
        if iter_count > 50:
            print('[warn] too many iterations')
            break
        ideal_end = cur_start + PAGE_H
        if ideal_end >= effective_h:
            break  # 마지막 페이지
        # 이 ideal_end에 걸친 카드(top<ideal_end<bottom, top>cur_start) 찾기
        crossing = None
        for b in boxes:
            if b['top'] <= cur_start:
                continue  # 현재 페이지 시작 위 (이전 페이지에 처리됨)
            if b['top'] >= ideal_end:
                continue  # 다음 페이지에 시작
            if b['bottom'] > ideal_end:
                # 페이지 경계 가로지름
                if crossing is None or b['top'] < crossing['top']:
                    crossing = b
        if crossing:
            # 가장 일찍 가로지르는 카드의 top을 next page 시작으로
            next_start = max(cur_start + 1, crossing['top'] - SNAP_BACK)
        else:
            next_start = ideal_end
        if next_start <= cur_start:
            next_start = cur_start + PAGE_H
        cur_start = next_start
        page_starts.append(cur_start)

    # 마지막 페이지에 closing이 들어가는지 검사 (closing_y는 위에서 측정)
    closing_y = closing_y_pre
    while page_starts[-1] + PAGE_H < closing_y + 40:
        page_starts.append(page_starts[-1] + PAGE_H)

    total_pages = len(page_starts)
    print(f'[snap] total_pages={total_pages}, closing_y={closing_y}')
    for i, s in enumerate(page_starts):
        print(f'  p{i+1}: scrollY={s}')

    # nav per page: 페이지 중심에 있는 섹션 = nav active
    sec_positions = page.evaluate(f"""(sections) => sections.map(s => {{
        const el = document.getElementById(s.sec_id);
        if (!el) return {{nav_idx: s.nav_idx, y: null, h: 0}};
        const r = el.getBoundingClientRect();
        return {{nav_idx: s.nav_idx, y: Math.round(window.scrollY + r.top), h: Math.round(r.height)}};
    }})""", SECTIONS)

    page_to_nav = []
    for i in range(total_pages):
        ps, pe = page_starts[i], page_starts[i] + PAGE_H
        best, best_ov, fallback = 0, -1, 0
        for sp in sec_positions:
            if sp['y'] is None: continue
            sy, se = sp['y'], sp['y'] + max(sp['h'], 1)
            ov = max(0, min(se, pe) - max(sy, ps))
            if sy <= ps:
                fallback = sp['nav_idx']
            if ov > best_ov:
                best_ov, best = ov, sp['nav_idx']
        if best_ov <= 0:
            best = fallback
        page_to_nav.append(best)
        print(f'  p{i+1}: nav[{best}] = {NAV_LABELS[best]}')

    set_active_js = """(idx) => {
        document.querySelectorAll('.sb-nav a').forEach((a, i) => {
            a.classList.toggle('active', i === idx);
        });
    }"""

    # screenshot each page at its scrollY
    images = []
    with tempfile.TemporaryDirectory() as tmp:
        for pg, (sy, nav_idx) in enumerate(zip(page_starts, page_to_nav)):
            page.evaluate(set_active_js, nav_idx)
            actual = page.evaluate(f"""() => {{
                window.scrollTo({{top: {sy}, left: 0, behavior: 'instant'}});
                return window.scrollY;
            }}""")
            page.wait_for_timeout(300)
            png = os.path.join(tmp, f'p{pg+1}.png')
            page.screenshot(path=png, clip={'x': 0, 'y': 0, 'width': PAGE_W, 'height': PAGE_H}, full_page=False)
            img = Image.open(png).convert('RGB')
            # ★ carrying 카드 영역 흰 박스로 완전 가림 (사이드바 보존)
            # next page는 carrying.top - SNAP_BACK 부터 시작 → carrying.top = next_sy + SNAP_BACK
            if pg + 1 < len(page_starts):
                next_sy = page_starts[pg + 1]
                # carrying 카드 시작 (절대 좌표) ≈ next_sy + SNAP_BACK (6)
                carrying_abs_top = next_sy + 6
                # viewport 안에 들어오면 가림
                if carrying_abs_top < actual + PAGE_H:
                    mask_y0 = max(0, carrying_abs_top - actual)
                    if mask_y0 < PAGE_H:
                        draw = ImageDraw.Draw(img)
                        draw.rectangle([SIDEBAR_W, mask_y0, PAGE_W, PAGE_H], fill=(255, 255, 255))
            print(f'  p{pg+1}: target_sy={sy}, actual={actual}')
            images.append(img)
        images[0].save(PDF_OUT, save_all=True, append_images=images[1:], format='PDF', resolution=96)
    browser.close()

sz = os.path.getsize(PDF_OUT) // 1024
print(f'\nPDF: {PDF_OUT}  ({sz} KB / {sz/1024:.2f} MB)')
