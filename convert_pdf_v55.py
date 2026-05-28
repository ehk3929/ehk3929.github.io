"""v5.3 PDF — vector mode (page.pdf) with links, footer URL, per-page active nav.

목적:
  - vector PDF: 텍스트 selectable, 유튜브 링크 클릭 가능
  - footer 우측 하단: https://ehk3929.github.io/
  - 페이지 분할: page-break-inside:avoid
  - 사이드바: nav active 별로 PNG 8장 캡처 → <img> absolute로 페이지마다 배치
    └ background-image swap은 Chromium paint 캐싱으로 작동 안 함 검증 후 변경
    └ trade-off: 사이드바 텍스트 selectable 불가, 시각 일관성 + 페이지별 active nav 동시 충족
  - .mini b 줄바꿈: inline style setProperty important 강제 (HTML CSS nowrap 무효화 회피)
"""
import os, base64, tempfile
from pathlib import Path

BASE = os.path.dirname(os.path.abspath(__file__))
HTML = os.path.join(BASE, 'html', 'portfolio_김의현_v5.5.0.html')
PDF_OUT = os.path.join(BASE, 'pdf', 'portfolio_김의현_v5.5.0.pdf')
os.makedirs(os.path.dirname(PDF_OUT), exist_ok=True)

PAGE_W = 1280
PAGE_H = 1810
FOOTER_URL = 'https://ehk3929.github.io/'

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
NAV_LABELS = [
    '01 Positioning', '02 Executive Summary', '03 What I Can Build',
    '04 Track Record', '05 Sales Track', '06 AI Operating Stack',
    '07 Proof', '08 Commitment'
]

from playwright.sync_api import sync_playwright
from pypdf import PdfReader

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

    # ★ Fix #1: .mini b + .metric-box b 줄바꿈 차단
    #   - HTML 진단: 페이지 5 "2,990"은 .metric-board > .metric-box (.mini 아님)
    #   - 양쪽 컴포넌트 모두 nowrap + word-break keep-all 강제
    page.evaluate("""() => {
        const stat_b = document.querySelectorAll('.mini b, .metric-box b');
        stat_b.forEach(el => {
            el.style.setProperty('white-space', 'nowrap', 'important');
            el.style.setProperty('word-break', 'keep-all', 'important');
            el.style.setProperty('overflow-wrap', 'normal', 'important');
            el.style.setProperty('line-break', 'strict', 'important');
        });
        // 그리드 셀이 최소 너비를 깎지 않도록 (4자리 콤마 숫자 공간 확보)
        document.querySelectorAll('.mini-kpis').forEach(el => {
            el.style.setProperty('grid-template-columns', 'repeat(4, minmax(0, 1fr))', 'important');
        });
        document.querySelectorAll('.metric-board').forEach(el => {
            el.style.setProperty('grid-template-columns', 'repeat(4, minmax(0, 1fr))', 'important');
        });
        document.querySelectorAll('.mini, .metric-box').forEach(el => {
            el.style.setProperty('min-width', '0', 'important');
            el.style.setProperty('overflow', 'visible', 'important');
        });
    }""")

    # HTML에 footer 직접 추가
    page.evaluate(f"""() => {{
        const footer = document.createElement('a');
        footer.href = '{FOOTER_URL}';
        footer.textContent = '{FOOTER_URL}';
        footer.style.cssText = 'position:fixed;bottom:8px;right:24px;font-size:9px;color:#888;text-decoration:none;letter-spacing:0.04em;font-family:sans-serif;z-index:9999;';
        document.body.appendChild(footer);
    }}""")

    # ★ 사이드바 active별 PNG 8장 캡처 (페이지별 swap용)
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

    # 페이지 분할 보호 CSS 주입 (사이드바 background는 사용 안 함 - img 방식으로 대체)
    page.evaluate(r"""() => {
        const s = document.createElement('style');
        s.id = 'pdf-layout-css';
        s.textContent = `
            body {
                margin: 0 !important;
                padding: 0 !important;
                position: relative !important;
                orphans: 5;
                widows: 5;
                background-color: var(--bg, #ffffff) !important;
            }
            main, .main {
                margin-left: 280px !important;
                padding: 32px 56px 64px !important;
            }
            /* 원본 사이드바 숨김 (img 클론으로 대체) */
            aside.sidebar, .sidebar {
                visibility: hidden !important;
                pointer-events: none !important;
            }
            /* 사이드바 클론 img - 각 페이지마다 absolute 배치 */
            img.pdf-sidebar-clone {
                display: block !important;
                margin: 0 !important;
                padding: 0 !important;
                border: 0 !important;
            }
            /* 카드/박스 페이지 경계 보호 — 작은 자식 카드만, 큰 부모 컨테이너 제외 */
            .vc, .vc-card, .video-card, .image-card, .proof-card,
            .kpi, .fit-item, .sales-row, .stack .box, .timeline .row,
            .p-row, .promise-card,
            .closing-final, .signature, .client-list,
            .hero-grid, .kpis,
            .mi-block, .mi-grid-3, .mi-grid-4, .mi-grid-5, .mi-pattern,
            .info-card, .info-grid-3,
            .capability-tile,
            .criteria-item,
            .exec-step,
            .panel, .panel-soft,
            .mini-kpis {
                page-break-inside: avoid !important;
                break-inside: avoid !important;
            }
            /* 큰 부모 컨테이너는 break 허용 (.work-item .promise .timeline 등) */
            .work-item, .promise, .timeline, .sales-track,
            .capability-grid, .criteria-list, .exec-flow, .exec-map {
                page-break-inside: auto !important;
                break-inside: auto !important;
            }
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
    }""")
    page.wait_for_timeout(300)

    # 섹션 Y 위치 측정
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

    # body min-height 확보
    est_pages = max(1, -(-total_h // PAGE_H))
    page.evaluate(
        """(args) => { document.body.style.minHeight = (args.n * args.pageH) + 'px'; }""",
        {'n': est_pages, 'pageH': PAGE_H}
    )
    page.wait_for_timeout(200)

    # probe PDF로 Chromium 실제 페이지 수 + 페이지별 텍스트 추출
    probe_dir = tempfile.mkdtemp()
    probe_pdf = os.path.join(probe_dir, 'probe.pdf')
    page.pdf(
        path=probe_pdf,
        width=f'{PAGE_W}px', height=f'{PAGE_H}px',
        print_background=True, prefer_css_page_size=False,
        display_header_footer=False,
        margin={'top':'0','bottom':'0','left':'0','right':'0'},
    )
    probe_reader = PdfReader(probe_pdf)
    total_pages = len(probe_reader.pages)

    if total_pages > est_pages:
        page.evaluate(
            """(args) => { document.body.style.minHeight = (args.n * args.pageH) + 'px'; }""",
            {'n': total_pages, 'pageH': PAGE_H}
        )
        page.wait_for_timeout(200)
        probe_pdf = os.path.join(probe_dir, 'probe2.pdf')
        page.pdf(
            path=probe_pdf,
            width=f'{PAGE_W}px', height=f'{PAGE_H}px',
            print_background=True, prefer_css_page_size=False,
            display_header_footer=False,
            margin={'top':'0','bottom':'0','left':'0','right':'0'},
        )
        probe_reader = PdfReader(probe_pdf)
        total_pages = len(probe_reader.pages)

    # ★ 페이지별 active nav 결정 — probe PDF text extract에서 영문 section title 검출
    #   text-transform:uppercase + letter-spacing으로 인해 "02 " prefix는 PDF에서 분리됨
    #   영문 제목 키워드만 매칭 (대문자 정확 일치)
    section_markers = [
        (1, 'EXECUTIVE SUMMARY'),
        (2, 'WHAT I CAN BUILD'),
        (3, 'TRACK RECORD'),
        (4, 'SALES TRACK'),
        (5, 'AI OPERATING STACK'),
        (6, '— PROOF'),
        (7, '— COMMITMENT'),
    ]
    page_to_nav = []
    current_nav = 0
    for pg in range(total_pages):
        try:
            text = probe_reader.pages[pg].extract_text() or ''
        except Exception:
            text = ''
        # 페이지 상단 첫 매칭 마커가 새 active. 페이지 안 마커 없으면 이전 유지.
        # 페이지 1은 "EXECUTIVE PORTFOLIO" 가 헤더에 있는데 "EXECUTIVE SUMMARY"와 다름 → 정확 매칭.
        new_nav = None
        for nav_idx, marker in section_markers:
            if marker in text:
                new_nav = nav_idx  # 마지막 매칭(페이지 후반)이 그 페이지 종료 시점 active
        if new_nav is not None:
            current_nav = new_nav
        page_to_nav.append(current_nav)

    # cleanup probe_dir
    try:
        import shutil
        shutil.rmtree(probe_dir, ignore_errors=True)
    except Exception:
        pass

    print(f"[probe] document height: {total_h}px → Chromium 실제 {total_pages}쪽")
    for i, idx in enumerate(page_to_nav, 1):
        print(f"  p{i}: nav[{idx}] = {NAV_LABELS[idx]}")

    # ★ Fix #2: 페이지마다 사이드바 PNG <img>를 absolute로 배치 (background swap 폐기)
    page.evaluate("""(args) => {
        const { pages, urls, pageMap, pageH } = args;
        // 기존 클론 제거 (재실행 안전)
        document.querySelectorAll('img.pdf-sidebar-clone').forEach(e => e.remove());
        for (let i = 0; i < pages; i++) {
            const navIdx = pageMap[i];
            const img = document.createElement('img');
            img.src = urls[navIdx];
            img.className = 'pdf-sidebar-clone';
            // inline + setProperty important: 외부 CSS specificity 모두 override
            img.style.setProperty('position', 'absolute', 'important');
            img.style.setProperty('top', (i * pageH) + 'px', 'important');
            img.style.setProperty('left', '0', 'important');
            img.style.setProperty('width', '280px', 'important');
            img.style.setProperty('height', pageH + 'px', 'important');
            img.style.setProperty('z-index', '50', 'important');
            img.style.setProperty('pointer-events', 'none', 'important');
            img.style.setProperty('visibility', 'visible', 'important');
            img.style.setProperty('display', 'block', 'important');
            document.body.appendChild(img);
        }
    }""", {'pages': total_pages, 'urls': sidebar_data_urls, 'pageMap': page_to_nav, 'pageH': PAGE_H})
    page.wait_for_timeout(300)

    # 최종 PDF 생성 (단일 호출)
    page.pdf(
        path=PDF_OUT,
        width=f'{PAGE_W}px', height=f'{PAGE_H}px',
        print_background=True, prefer_css_page_size=False,
        display_header_footer=False,
        margin={'top':'0','bottom':'0','left':'0','right':'0'},
    )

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
