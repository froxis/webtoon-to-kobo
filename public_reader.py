"""Download publicly rendered panels only with explicit authorization."""
import io
from urllib.parse import urlsplit, urljoin, parse_qs
import requests
from bs4 import BeautifulSoup
from PIL import Image

HOSTS={"webtoon-phinf.pstatic.net","swebtoon-phinf.pstatic.net","webtoon-phinf.pstatic.net"}
MAX_TOTAL=100*1024*1024
MAX_IMAGE=12*1024*1024

def checked(url,hosts):
    u=urlsplit(url)
    if u.scheme!="https" or u.hostname not in hosts or u.username or u.password or u.port not in (None,443):
        raise ValueError("Desteklenmeyen kaynak adresi.")
    return u

def response(session,url,hosts,limit):
    checked(url,hosts)
    with session.get(url,timeout=(8,25),stream=True,allow_redirects=False) as r:
        if r.status_code != 200:
            raise ValueError(f"Kaynak erişimine izin vermedi veya yanıt alınamadı (HTTP {r.status_code}).")
        chunks=bytearray()
        for chunk in r.iter_content(65536):
            chunks.extend(chunk)
            if len(chunks)>limit: raise ValueError("Dosya boyutu sınırı aşıldı.")
        return bytes(chunks),r.headers.get("Content-Type","")

def download_episodes(episodes,authorized,progress=lambda done,total:None):
    if not authorized: raise ValueError("İndirme ve dönüştürme yetkisi gerekli.")
    if not episodes or len(episodes)>10: raise ValueError("Otomatik işlemde 1–10 bölüm seçin.")
    result=[]; total=0; count=0
    with requests.Session() as session:
        for index,ep in enumerate(sorted(episodes,key=lambda e:e["number"])):
            url=ep["url"]; u=checked(url,{"www.webtoons.com"})
            if not u.path.endswith("/viewer") or parse_qs(u.query).get("episode_no",[""])[0]!=str(ep["number"]):
                raise ValueError("Geçersiz bölüm adresi.")
            html,_=response(session,url,{"www.webtoons.com"},4*1024*1024)
            soup=BeautifulSoup(html,"html.parser")
            nodes=soup.select("#_imageList img[data-url]")
            if not nodes: raise ValueError(f'Bölüm {ep["number"]}: açık okuyucu görselleri bulunamadı; giriş, ücret veya site değişikliği nedeniyle erişim sınırlı olabilir.')
            files=[]
            for node in nodes:
                link=urljoin(url,node["data-url"])
                count+=1
                if count>500: raise ValueError("500 görsel sınırı aşıldı; daha az bölüm seçin.")
                remaining=MAX_TOTAL-total
                if remaining<=0: raise ValueError("100 MB sınırı aşıldı.")
                data,kind=response(session,link,HOSTS,min(MAX_IMAGE,remaining))
                if not kind.lower().startswith("image/"): raise ValueError("Kaynak görsel döndürmedi.")
                with Image.open(io.BytesIO(data)) as im:
                    if im.width*im.height>40_000_000: raise ValueError("Görsel piksel sınırı aşıldı.")
                    im.verify()
                files.append(io.BytesIO(data)); total+=len(data)
            result.append((ep["number"],files))
            progress(index+1,len(episodes))
    return result
