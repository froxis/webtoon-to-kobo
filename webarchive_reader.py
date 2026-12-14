"""Convert authorized, locally supplied Safari archives without network requests."""
import io
import plistlib
from urllib.parse import urljoin, urldefrag, urlsplit, parse_qs
from bs4 import BeautifulSoup
from PIL import Image

MAX_BYTES=100*1024*1024
MAX_PIXELS=40_000_000

def read_archive(data):
    if len(data)>MAX_BYTES: raise ValueError("Arşiv 100 MB sınırını aşıyor.")
    root=plistlib.loads(data)
    main=root["WebMainResource"]
    base=main.get("WebResourceURL","")
    html=main["WebResourceData"]
    soup=BeautifulSoup(html,"html.parser")
    resources={}
    for item in root.get("WebSubresources",[]):
        if str(item.get("WebResourceMIMEType","")).lower().startswith("image/"):
            url=urldefrag(urljoin(base,item.get("WebResourceURL","")))[0]
            resources[url]=item["WebResourceData"]
    # Prefer explicit comic containers; generic archives require manual review.
    nodes=soup.select("#_imageList img, [data-comic-panels] img")
    if not nodes: nodes=soup.select("main img, article img")
    if not nodes: raise ValueError("HTML içinde çizgi roman görselleri bulunamadı.")
    if len(nodes)>500: raise ValueError("500 görsel sınırı aşıldı.")
    files=[]; missing=0; seen=set()
    for node in nodes:
        candidates=[urldefrag(urljoin(base,node.get(k,"")))[0] for k in ("data-url","data-src","src") if node.get(k)]
        match=next((u for u in candidates if u in resources),None)
        if match is None: missing+=1; continue
        if match in seen: continue
        seen.add(match)
        raw=resources[match]
        with Image.open(io.BytesIO(raw)) as im:
            w,h=im.size
            if w*h>MAX_PIXELS: raise ValueError("Görsel piksel sınırı aşıldı.")
            if w<200 or h<100: continue
            im.verify()
        files.append(io.BytesIO(raw))
    if not files: raise ValueError("Arşivde kullanılabilir gömülü görsel yok.")
    if missing: raise ValueError(f"{missing} görsel arşivde eksik; eksik kitap oluşturulmadı.")
    ep=parse_qs(urlsplit(base).query).get("episode_no",[""])[0]
    title=soup.title.get_text(" ",strip=True) if soup.title else ""
    return (int(ep) if ep.isdigit() and len(ep)<8 and int(ep)>0 else None), title, files
