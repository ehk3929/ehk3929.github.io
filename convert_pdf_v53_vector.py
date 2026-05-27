"""v5.3 PDF — vector mode (page.pdf) with links, footer URL, per-page active nav.

목적:
  - vector PDF: 텍스트 selectable, 유튜브 링크 클릭 가능
  - footer 우측 하단: https://ehk3929.github.io/
  - 페이지 분할: page-break-inside:avoid
  - 사이드바: nav active 별로 PNG 8장 캡처 → 페이지마다 body background swap
    └ trade-off: 사이드바 텍스트 selectable 불가, 시각 일관성 + 페이지별 active nav 동시 충족
  - convert_pdf_v5_vector.py, convert_pdf_v5.py 등은 보존
"""
import os, base64, tempfile
from pathlib import Path

BASE = os.path.dirname(os.path.abspath(__file__))
HTML = os.path.join(BASE, 'html', 'portfolio_김의현_v5.3.html')
PDF_OUT = os.path.join(BASE, 'pdf', 'portfolio_김의현_v5.3.pdf')
os.makedirs(os.path.dirname(PDF_OUT), exist_ok=True)

PAGE_W = 1280
PAGE_H = 1810
FOOTER_URL = 'https://ehk3929.github.io/'

# v5.3 nav 항목과 매칭되는 섹션 ID (HTML L1100~1107 확인)
SECTIONS = [
    {'nav_idx': 0, 'sec_id': 'position'},  # 01 Positioning
    {'nav_idx': 1, 'sec_id': 'summary'},   # 02 Executive Summary
    {'nav_idx': 2, 'sec_id': 'fit'},       # 03 What I Can Build
    {'nav_idx': 3, 'sec_id': 'track'},     # 04 Track Record
    {'nav_idx': 4, 'sec_id': 'sales'},     # 05 Sales Track
    {'nav_idx': 5, 'sec_id': 'stack'},     # 06 AI Operating Stack
    {'nav_idx': 6, 'sec_id': 'work'},      # 07 Proof
    {'nav_idx': 7, 'sec_id': 'commit'},    # 08 Commitment
]
NAV_LABELS = [
    '01 Positioning', '02 Executive Summary', '03 What I Can Build',
    '04 Track Record', '05 Sales Track', '06 AI Operating Stack',
    '07 Proof', '08 Commitment'
]

from playwright.sync_api import sync_playwright
from pypdf import PdfReader, PdfWriter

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
    # scroll for lazy-load
    page.evaluate("""async () => {
        const total = document.documentElement.scrollHeight;
        for (let y=0; y<total; y+=window.innerHeight) {
            window.scrollTo(0, y);
            await new Promise(r => setTimeout(r, 80));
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

    # @page A4 + @media print 규칙 동적 제거
    page.evaluate("""() => {
        for (const sheet of Array.from(document.styleSheets)) {
            try {
                const rules = sheet.cssRules || sheet.rules;
                if (!rules) continue;
                for (let i = rules.length - 1; i >= 0; i--) {
                    const r = rules[i];
                    if (r.type === CSSRule.PAGE_RULE) {
                        sheet.deleteRule(i);
                    } else if (r.type === CSSRule.MEDIA_RULE && r.media && r.media.mediaText.includes('print')) {
                        sheet.deleteRule(i);
                    }
                }
            } catch (e) {}
        }
    }""")

    # HTML에 footer 직접 추가
    page.evaluate(f"""() => {{
        const footer = document.createElement('a');
        footer.href = '{FOOTER_URL}';
        footer.textContent = '{FOOTER_URL}';
        footer.style.cssText = 'position:fixed;bottom:8px;right:24px;font-size:9px;color:#888;text-decoration:none;letter-spacing:0.04em;font-family:sans-serif;z-index:9999;';
        document.body.appendChild(footer);
    }}""")

    # ★ nav active 별로 사이드바 PNG 8장 캡처 (페이지별 swap용)
    set_active_js = """(idx) => {
        document.querySelectorAll('.sb-nav a').forEach((a, i) => {
            if (i === idx) a.classList.add('active');
            else a.classList.remove('active');
        });
    }"""
    sidebar_data_urls = []
    sidebar_locator = page.locator('aside.sidebar').first
    for idx in range(len(SECTIONS)):
        page.evaluate(set_active_js, idx)
        page.wait_for_timeout(50)
        png_bytes = sidebar_locator.screenshot(omit_background=False)
        b64 = base64.b64encode(png_bytes).decode('ascii')
        sidebar_data_urls.append(f'data:image/png;base64,{b64}')
    print(f"[sidebar] captured {len(sidebar_data_urls)} PNGs (one per nav active state)")

    # 측정용 기본 사이드바 (idx=0)로 초기 background 설정 + 페이지 분할 보호 CSS
    page.evaluate(r"""(args) => {
        const s = document.createElement('style');
        s.id = 'pdf-layout-css';
        s.textContent = `
            body {
                margin: 0 !important;
                padding: 0 !important;
                position: relative !important;
                orphans: 5;
                widows: 5;
                background-image: url('${args.sidebarUrl}') !important;
                background-repeat: repeat-y !important;
                background-size: 280px ${args.pageH}px !important;
                background-position: 0 0 !important;
                background-color: var(--bg, #ffffff) !important;
            }
            main, .main {
                margin-left: 280px !important;
                padding: 32px 56px 64px !important;
            }
            /* 원본 사이드바 숨김 (background로 대체) */
            aside.sidebar, .sidebar {
                visibility: hidden !important;
                pointer-events: none !important;
            }
            /* 카드/박스 페이지 경계 보호 — v5.0 공통 + v5.3 신규 컴포넌트 */
            .vc, .vc-card, .video-card, .image-card, .proof-card,
            .kpi, .fit-item, .sales-row, .stack .box, .timeline .row,
            .work-item, .p-row, .promise, .promise-card,
            .closing-final, .signature, .client-list,
            .hero-grid, .kpis,
            .mi-block, .mi-grid-3, .mi-grid-4, .mi-grid-5, .mi-pattern,
            /* v5.3 신규 */
            .info-card, .info-grid-3,
            .capability-tile, .capability-grid,
            .criteria-item, .criteria-list,
            .exec-step, .exec-flow, .exec-map,
            .panel, .panel-soft,
            .timeline,
            .sales-track {
                page-break-inside: avoid !important;
                break-inside: avoid !important;
            }
            /* 섹션·인포그래픽 헤더 → 다음 본문과 같은 페이지에 머무름 */
            .section-head, .section-no, .section-num, .section-title, .work-top,
            h2, .sub, .mi-block .mi-label, .mi-block .mi-title,
            .muted-mini, .cap-no, .sales-head {
                page-break-after: avoid !important;
                break-after: avoid !important;
            }
            section > .section-head {
                page-break-inside: avoid !important;
                break-inside: avoid !important;
            }
            .section-head + *, h2 + *, .mi-block + *,
            .muted-mini + *, .cap-no + * {
                page-break-before: avoid !important;
                break-before: avoid !important;
            }
        `;
        document.head.appendChild(s);
    }""", {'sidebarUrl': sidebar_data_urls[0], 'pageH': PAGE_H})
    page.wait_for_timeout(300)

    # 섹션 Y 위치 + 높이 측정
    measure_js = """(sections) => {
        const total_h = document.documentElement.scrollHeight;
        const positions = sections.map(s => {
            if (!s.sec_id) return { nav_idx: s.nav_idx, y: null, h: 0 };
            const el = document.getElementById(s.sec_id);
            if (!el) return { nav_idx: s.nav_idx, y: null, h: 0 };
            const r = el.getBoundingClientRect();
            return {
                nav_idx: s.nav_idx,
                y: Math.round(window.scrollY + r.top),
                h: Math.round(r.height)
            };
        });
        return { positions, total_h };
    }"""
    info = page.evaluate(measure_js, SECTIONS)
    positions = info['positions']
    total_h = info['total_h']

    # body min-height 확보 후 probe PDF로 Chromium 실제 페이지 수 결정
    est_pages = max(1, -(-total_h // PAGE_H))
    page.evaluate(
        """(args) => { document.body.style.minHeight = (args.n * args.pageH) + 'px'; }""",
        {'n': est_pages, 'pageH': PAGE_H}
    )
    page.wait_for_timeout(200)

    with tempfile.TemporaryDirectory() as probe_dir:
        probe_pdf = os.path.join(probe_dir, 'probe.pdf')
        page.pdf(
            path=probe_pdf,
            width=f'{PAGE_W}px', height=f'{PAGE_H}px',
            print_background=True, prefer_css_page_size=False,
            display_header_footer=False,
            margin={'top':'0','bottom':'0','left':'0','right':'0'},
        )
        total_pages = len(PdfReader(probe_pdf).pages)

    # 실제 페이지 수 > 추정이면 body 더 늘림
    if total_pages > est_pages:
        page.evaluate(
            """(args) => { document.body.style.minHeight = (args.n * args.pageH) + 'px'; }""",
            {'n': total_pages, 'pageH': PAGE_H}
        )
        page.wait_for_timeout(200)
        # 재측정 1회
        with tempfile.TemporaryDirectory() as probe_dir:
            probe_pdf = os.path.join(probe_dir, 'probe2.pdf')
            page.pdf(
                path=probe_pdf,
                width=f'{PAGE_W}px', height=f'{PAGE_H}px',
                print_background=True, prefer_css_page_size=False,
                display_header_footer=False,
                margin={'top':'0','bottom':'0','left':'0','right':'0'},
            )
            total_pages = len(PdfReader(probe_pdf).pages)

    # 페이지별 active nav 결정 — "페이지 내 픽셀 점유 최대 섹션"
    page_to_nav = []
    for pg in range(total_pages):
        page_start = pg * PAGE_H
        page_end   = page_start + PAGE_H
        best_nav, best_overlap, fallback_nav = 0, -1, 0
        for sp in positions:
            if sp['y'] is None:
                continue
            sec_y, sec_end = sp['y'], sp['y'] + max(sp.get('h', 0), 1)
            overlap = max(0, min(sec_end, page_end) - max(sec_y, page_start))
            if sec_y <= page_start:
                fallback_nav = sp['nav_idx']
            if overlap > best_overlap:
                best_overlap = overlap
                best_nav = sp['nav_idx']
        if best_overlap <= 0:
            best_nav = fallback_nav
        page_to_nav.append(best_nav)

    print(f"[probe] document height: {total_h}px → Chromium 실제 {total_pages}쪽")
    for i, idx in enumerate(page_to_nav, 1):
        print(f"  p{i}: nav[{idx}] = {NAV_LABELS[idx]}")

    # 페이지별로 background 사이드바 swap → 해당 1쪽만 PDF 추출 → 병합
    swap_bg_js = """(url) => {
        document.body.style.backgroundImage = `url('${url}')`;
    }"""

    pdf_files = []
    with tempfile.TemporaryDirectory() as tmpdir:
        for pg, nav_idx in enumerate(page_to_nav):
            page.evaluate(swap_bg_js, sidebar_data_urls[nav_idx])
            page.wait_for_timeout(50)
            tmp_pdf = os.path.join(tmpdir, f'page_{pg+1}.pdf')
            page.pdf(
                path=tmp_pdf,
                width=f'{PAGE_W}px', height=f'{PAGE_H}px',
                print_background=True, prefer_css_page_size=False,
                display_header_footer=False,
                margin={'top':'0','bottom':'0','left':'0','right':'0'},
                page_ranges=str(pg + 1),
            )
            pdf_files.append(tmp_pdf)

        writer = PdfWriter()
        for f in pdf_files:
            for src_page in PdfReader(f).pages:
                writer.add_page(src_page)
        with open(PDF_OUT, 'wb') as out:
            writer.write(out)

    browser.close()

# 검증: 페이지 수, 링크 개수
reader = PdfReader(PDF_OUT)
n_pages = len(reader.pages)
sz = os.path.getsize(PDF_OUT) // 1024
total_annots = 0
youtube_links = 0
for i, p in enumerate(reader.pages):
    annots = p.get('/Annots')
    if annots:
        try:
            annot_list = annots if isinstance(annots, list) else annots.get_object()
        except Exception:
            annot_list = []
        for a in annot_list:
            try:
                obj = a.get_object()
                if obj.get('/Subtype') == '/Link':
                    total_annots += 1
                    action = obj.get('/A')
                    if action:
                        uri = action.get_object().get('/URI', '')
                        if isinstance(uri, str) and ('youtube' in uri or 'youtu.be' in uri):
                            youtube_links += 1
            except Exception:
                pass

print(f'PDF: {PDF_OUT}')
print(f'  pages: {n_pages}')
print(f'  size: {sz} KB ({sz/1024:.2f} MB)')
print(f'  total link annotations: {total_annots}')
print(f'  youtube links: {youtube_links}')
