"""v5 PDF — vector mode (page.pdf) with links, footer URL, page-break protection.

목적:
  - vector PDF: 텍스트 selectable, 유튜브 링크 클릭 가능
  - footer 우측 하단: https://ehk3929.github.io/
  - 페이지 분할: page-break-inside:avoid + 사이드바 fixed
  - convert_pdf_v5_screenshot.py 는 백업으로 보존
"""
import os, tempfile
from pathlib import Path

BASE = os.path.dirname(os.path.abspath(__file__))
HTML = os.path.join(BASE, 'html', 'portfolio_김의현_v5.0.0.html')
PDF_OUT = os.path.join(BASE, 'pdf', 'portfolio_김의현_v5.0.0.pdf')
os.makedirs(os.path.dirname(PDF_OUT), exist_ok=True)

PAGE_W = 1280
PAGE_H = 1810
FOOTER_URL = 'https://ehk3929.github.io/'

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

    # ★ @page A4 + @media print 규칙 동적 제거 (페이지 콘텐츠 영역 좁힘 원인)
    page.evaluate("""() => {
        for (const sheet of Array.from(document.styleSheets)) {
            try {
                const rules = sheet.cssRules || sheet.rules;
                if (!rules) continue;
                // 뒤에서부터 제거 (인덱스 안 깨짐)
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

    # ★ HTML에 footer 직접 추가 (page.pdf의 header/footer margin 회피)
    page.evaluate(f"""() => {{
        const footer = document.createElement('a');
        footer.href = '{FOOTER_URL}';
        footer.textContent = '{FOOTER_URL}';
        footer.style.cssText = 'position:fixed;bottom:8px;right:24px;font-size:9px;color:#888;text-decoration:none;letter-spacing:0.04em;font-family:sans-serif;z-index:9999;';
        document.body.appendChild(footer);
    }}""")

    # PDF 전용 CSS 주입 — 사이드바 absolute + body 전체 stretch
    page.evaluate(f"""() => {{
        const s = document.createElement('style');
        s.textContent = `
            body {{
                margin: 0 !important;
                padding: 0 !important;
                position: relative !important;
            }}
            .sidebar, aside.sidebar {{
                position: absolute !important;
                top: 0 !important; left: 0 !important;
                width: 260px !important;
                height: 100% !important;
                min-height: 100vh !important;
            }}
            /* 사이드바 안 콘텐츠를 sticky로 — 각 페이지마다 viewport에 따라옴 */
            .sidebar > div:first-child {{
                position: sticky !important;
                top: 0 !important;
                padding-top: 52px !important;
            }}
            .sidebar > .sb-foot {{
                position: sticky !important;
                bottom: 0 !important;
                padding-bottom: 24px !important;
            }}
            main, .main {{
                margin-left: 260px !important;
                padding: 32px 56px 64px !important;
            }}
            /* 카드/박스 페이지 경계 보호 */
            .vc, .vc-card, .video-card, .image-card, .proof-card,
            .kpi, .fit-item, .sales-row, .stack .box, .timeline .row,
            .work-item, .p-row, .promise, .promise-card,
            .closing-final, .signature, .client-list,
            .hero-grid, .kpis {{
                page-break-inside: avoid !important;
                break-inside: avoid !important;
            }}
            /* 섹션 헤더와 본문 분리 방지 */
            .section-head, .section-no, .section-num, .section-title, .work-top {{
                page-break-after: avoid !important;
                break-after: avoid !important;
            }}
            section > .section-head {{
                page-break-inside: avoid !important;
                break-inside: avoid !important;
            }}
        `;
        document.head.appendChild(s);
    }}""")
    page.wait_for_timeout(500)

    # PDF 생성 — vector, header/footer 영역 제거 (margin 모두 0)
    page.pdf(
        path=PDF_OUT,
        width=f'{PAGE_W}px',
        height=f'{PAGE_H}px',
        print_background=True,
        prefer_css_page_size=False,
        display_header_footer=False,
        margin={'top':'0', 'bottom':'0', 'left':'0', 'right':'0'},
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
        # resolve indirect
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
