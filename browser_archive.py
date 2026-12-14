"""Browser capture of explicitly licensed, operator-approved comic pages."""
import io, os, shutil, plistlib
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright
from PIL import Image
from webarchive_reader import read_archive

# Intentionally limited to a known open-license comic source. No WEBTOON
# fallback or access-control circumvention.
HOSTS = {"www.peppercarrot.com", "peppercarrot.com"}
MAX_BYTES = 100 * 1024 * 1024
MAX_IMAGE = 12 * 1024 * 1024

def permitted(url):
    try:
        u = urlsplit(url)
        return u.scheme == "https" and u.hostname in HOSTS and u.port in (None,443) and not u.username and not u.password
    except ValueError:
        return False

def capture(url):
    if not permitted(url):
        raise ValueError("Playwright modu şu anda yalnızca Pepper&Carrot açık lisanslı kaynaklarını destekler.")
    with sync_playwright() as p:
        executable = shutil.which("chromium") or shutil.which("chromium-browser")
        browser = p.chromium.launch(headless=True, **({"executable_path":executable} if executable else {}))
        try:
            context = browser.new_context(service_workers="block", accept_downloads=False)
            context.route("**/*", lambda route: route.continue_() if permitted(route.request.url) and route.request.method == "GET" else route.abort())
            page = context.new_page()
            denied = []
            def check(response):
                if response.status in (401,403,429) and response.request.resource_type in ("document","image"):
                    denied.append(response.status)
            page.on("response",check)
            response = page.goto(url,wait_until="domcontentloaded",timeout=30000)
            if not response or response.status != 200 or not permitted(page.url) or denied:
                raise ValueError("Kaynak erişimi reddedildi veya sayfa yüklenemedi.")
            # Normal browser rendering only; no login, stealth, retries or proxy.
            page.wait_for_load_state("load",timeout=20000)
            nodes = page.locator("img")
            if nodes.count()>500: raise ValueError("Sayfa görsel sınırını aşıyor.")
            resources = []
            html_parts = []
            total = 0
            from xml.sax.saxutils import quoteattr
            for i in range(nodes.count()):
                node=nodes.nth(i)
                if not node.is_visible(): continue
                node.scroll_into_view_if_needed(timeout=5000)
                src=node.evaluate("(el) => el.currentSrc || el.src")
                if not permitted(src): continue
                # Retain only visible comic-sized images; user reviews output.
                size=node.evaluate("(el) => [el.naturalWidth, el.naturalHeight]")
                if size[0]<400 or size[1]<200: continue
                if denied: raise ValueError("Kaynak görsel erişimini reddetti.")
                # Capture the already-rendered element without another download.
                raw=node.screenshot(type="png",timeout=10000)
                total+=len(raw)
                if len(raw)>MAX_IMAGE or total>MAX_BYTES: raise ValueError("Arşiv boyutu sınırı aşıldı.")
                with Image.open(io.BytesIO(raw)) as im:
                    if im.width*im.height>40_000_000: raise ValueError("Görsel piksel sınırı aşıldı.")
                    im.verify()
                key=f"https://www.peppercarrot.com/archive-panel-{i}.png"
                resources.append({"WebResourceURL":key,"WebResourceMIMEType":"image/png","WebResourceData":raw})
                html_parts.append("<img src="+quoteattr(key)+">")
            if denied: raise ValueError("Kaynak erişimi reddedildi.")
            if not resources: raise ValueError("Uygun görünür görsel bulunamadı.")
            html=("<html><body><main data-comic-panels>"+ "".join(html_parts)+"</main></body></html>").encode()
            archive=plistlib.dumps({"WebMainResource":{"WebResourceURL":page.url,"WebResourceMIMEType":"text/html","WebResourceData":html},"WebSubresources":resources},fmt=plistlib.FMT_BINARY)
            _,_,files=read_archive(archive)
            return archive,files
        finally:
            browser.close()
