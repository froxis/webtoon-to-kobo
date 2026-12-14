"""Public series/episode metadata only; no reader-image extraction."""
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlsplit, parse_qs, urlencode

BASE = "https://www.webtoons.com"
def fetch(path, params=None):
    url = urljoin(BASE, path)
    if urlsplit(url).hostname != "www.webtoons.com" or urlsplit(url).scheme != "https":
        raise ValueError("Yalnızca resmi WEBTOON adresleri desteklenir.")
    r = requests.get(url, params=params, timeout=15, allow_redirects=False)
    r.raise_for_status()
    if r.is_redirect:
        raise ValueError("WEBTOON yönlendirme yaptı. Resmi siteden açın.")
    return BeautifulSoup(r.text, "html.parser")

def search(query):
    soup = fetch("/en/search", {"keyword": query})
    found = {}
    for a in soup.select("a[href]"):
        url = urljoin(BASE, a["href"])
        u = urlsplit(url)
        if u.hostname != "www.webtoons.com" or not u.path.endswith("/list"): continue
        tid = parse_qs(u.query).get("title_no", [""])[0]
        if not tid.isdigit(): continue
        title = a.select_one(".subj, .title, .card_title, strong")
        img = a.select_one("img")
        name = title.get_text(" ", strip=True) if title else (img.get("alt", "") if img else "")
        if not name: name = u.path.split("/")[-2].replace("-", " ").title()
        cover = (img.get("data-src") or img.get("src") or "") if img else ""
        cover = urljoin(BASE, cover) if cover else ""
        if urlsplit(cover).scheme != "https": cover = ""
        found[tid] = {"title": name, "url": url, "cover": cover}
    return list(found.values())[:60]

def episodes(url, page):
    u = urlsplit(url)
    if u.hostname != "www.webtoons.com" or not u.path.endswith("/list"):
        raise ValueError("Geçersiz seri adresi.")
    tid = parse_qs(u.query).get("title_no", [""])[0]
    if not tid.isdigit(): raise ValueError("Geçersiz seri numarası.")
    soup = fetch(u.path, {"title_no": tid, "page": page})
    found = {}
    for a in soup.select("a[href]"):
        link = urljoin(BASE, a["href"])
        p = urlsplit(link)
        q = parse_qs(p.query)
        ep = q.get("episode_no", [""])[0]
        if p.hostname != "www.webtoons.com" or not p.path.endswith("/viewer") or q.get("title_no", [""])[0] != tid or not ep.isdigit(): continue
        label = a.select_one(".subj, .title")
        found[int(ep)] = {"number": int(ep), "title": label.get_text(" ", strip=True) if label else f"Bölüm {ep}", "url": link}
    return sorted(found.values(), key=lambda x:x["number"], reverse=True)
