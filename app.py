import io, re, zipfile, uuid, datetime
from xml.sax.saxutils import escape
from PIL import Image, ImageOps
import numpy as np
import streamlit as st
W,H=1072,1448
Image.MAX_IMAGE_PIXELS=60_000_000

def natural(s): return [int(x) if x.isdigit() else x.lower() for x in re.split(r'(\d+)',s)]
def pages(files,smart,trim):
    for f in files:
        with Image.open(io.BytesIO(f.getvalue())) as src:
            im=ImageOps.exif_transpose(src).convert('RGBA'); bg=Image.new('RGBA',im.size,'white'); bg.alpha_composite(im); im=bg.convert('RGB')
        if trim:
            box=ImageOps.invert(im.convert('L')).point(lambda x:255 if x>12 else 0).getbbox()
            if box: im=im.crop(box)
        im=im.resize((W,max(1,round(im.height*W/im.width))),Image.Resampling.LANCZOS)
        y=0; gray=np.asarray(im.convert('L')) if smart else None
        while y<im.height:
            end=min(y+H,im.height)
            if smart and end<im.height:
                lo=y+int(H*.72); hi=end
                score=(gray[lo:hi]>=245).mean(axis=1)
                candidates=np.flatnonzero(score>=.98)
                if len(candidates): end=lo+int(candidates[-1])+1
            p=Image.new('RGB',(W,H),'white'); p.paste(im.crop((0,y,W,end)),(0,0)); b=io.BytesIO(); p.save(b,'JPEG',quality=90,optimize=True); yield b.getvalue(); y=end

def build(title,chapters,smart=True,trim=True,fmt='KEPUB'):
    out=io.BytesIO(); manifest=[]; spine=[]; nav=[]; n=0; ident=str(uuid.uuid4()); t=escape(title)
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        if fmt!='CBZ':
            z.writestr('mimetype','application/epub+zip',compress_type=zipfile.ZIP_STORED)
            z.writestr('META-INF/container.xml','<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
        for ch,files in chapters:
            first=n+1
            for jpg in pages(files,smart,trim):
                n+=1; name=f'p{n:05d}'
                if fmt=='CBZ': z.writestr(name+'.jpg',jpg); continue
                z.writestr('OEBPS/'+name+'.jpg',jpg)
                span=f'<span class="koboSpan" id="kobo.1.1"><img src="{name}.jpg" alt="Page {n}"/></span>' if fmt=='KEPUB' else f'<img src="{name}.jpg" alt="Page {n}"/>'
                z.writestr('OEBPS/'+name+'.xhtml',f'''<?xml version="1.0" encoding="UTF-8"?><html xmlns="http://www.w3.org/1999/xhtml"><head><title>Page {n}</title><meta name="viewport" content="width={W},height={H}"/><style>html,body{{margin:0;padding:0;width:{W}px;height:{H}px;}} img{{display:block;width:{W}px;height:{H}px;}}</style></head><body>{span}</body></html>''')
                manifest.extend([f'<item id="i{n}" href="{name}.jpg" media-type="image/jpeg"'+(' properties="cover-image"' if n==1 else '')+'/>',f'<item id="p{n}" href="{name}.xhtml" media-type="application/xhtml+xml"/>']); spine.append(f'<itemref idref="p{n}"/>')
            if n>=first: nav.append(f'<li><a href="p{first:05d}.xhtml">Bölüm {ch}</a></li>')
        if not n: raise ValueError('Görsel bulunamadı.')
        if fmt!='CBZ':
            z.writestr('OEBPS/nav.xhtml','<?xml version="1.0" encoding="UTF-8"?><html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops"><head><title>İçindekiler</title></head><body><nav epub:type="toc"><h1>İçindekiler</h1><ol>'+''.join(nav)+'</ol></nav></body></html>')
            modified=datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
            z.writestr('OEBPS/content.opf',f'''<?xml version="1.0" encoding="UTF-8"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="uid" prefix="rendition: http://www.idpf.org/vocab/rendition/#"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="uid">urn:uuid:{ident}</dc:identifier><dc:title>{t}</dc:title><dc:language>en</dc:language><meta property="dcterms:modified">{modified}</meta><meta property="rendition:layout">pre-paginated</meta><meta property="rendition:spread">none</meta><meta property="rendition:orientation">portrait</meta></metadata><manifest><item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>{''.join(manifest)}</manifest><spine page-progression-direction="ltr">{''.join(spine)}</spine></package>''')
    return out.getvalue(),n

def catalog_ui():
    import catalog
    st.subheader("WEBTOON kitap ara")
    with st.form("search_form"):
        query=st.text_input("Kitap veya seri adı",placeholder="Örn. unOrdinary")
        submitted=st.form_submit_button("Ara",use_container_width=True)
    if submitted and query.strip():
        st.session_state.pop("series",None)
        st.session_state.pop("catalog_results",None)
        try:
            with st.spinner("Seriler aranıyor…"):
                st.session_state["catalog_results"]=catalog.search(query.strip())
            if not st.session_state["catalog_results"]: st.warning("Sonuç bulunamadı veya kaynak erişimi sınırlı.")
        except Exception as e: st.warning(f"Arama yapılamadı: {e}")
    results=st.session_state.get("catalog_results",[])
    if results:
        for i,item in enumerate(results):
            a,b=st.columns([1,3])
            if item["cover"]: a.image(item["cover"],use_container_width=True)
            b.write(item["title"])
            if b.button("Seriyi seç",key=f"series_{i}"):
                st.session_state["series"]=item
                st.session_state.pop("episode_results",None)
                st.session_state["episode_page"]=1
    series=st.session_state.get("series")
    if not series: return None
    st.subheader(series["title"])
    st.link_button("Resmi seri sayfası",series["url"])
    page=st.number_input("Bölüm listesi sayfası (en yeni bölümler ilk sayfada)",1,1000,key="episode_page")
    key=(series["url"],page)
    if st.session_state.get("episode_key")!=key:
        st.session_state["episode_key"]=key
        st.session_state["episode_results"]=[]
        try:
            with st.spinner("Bölümler listeleniyor…"):
                st.session_state["episode_results"]=catalog.episodes(series["url"],page)
        except Exception as e: st.warning(f"Bölüm listesi alınamadı: {e}")
    eps=st.session_state.get("episode_results",[])
    if not eps: st.caption("Bu sayfada bölüm bulunamadı.")
    selections=st.session_state.setdefault("selected_episodes",{})
    chosen=selections.setdefault(series["url"],{})
    prefix=f'pick_{series["url"]}_'
    if st.button("Bu sayfadaki tüm bölümleri seç",key="select_page"):
        for ep in eps:
            chosen[ep["number"]]=ep
            st.session_state[prefix+str(ep["number"])]=True
    if st.button("Tüm seçimi kaldır",key="clear_selection"):
        chosen.clear()
        for k in list(st.session_state.keys()):
            if k.startswith(prefix): st.session_state[k]=False
    for ep in eps:
        a,b=st.columns([4,1])
        n=ep["number"]
        if a.checkbox(f'{n} · {ep["title"]}',value=n in chosen,key=prefix+str(n)): chosen[n]=ep
        else: chosen.pop(n,None)
        b.link_button("Oku",ep["url"])
    st.caption(f"{len(chosen)} bölüm seçildi. Seçimler sayfalar arasında korunur.")
    return series["title"], [chosen[n] for n in sorted(chosen)]

def main():
    st.set_page_config(page_title='Webtoon to Kobo',page_icon='📚',layout='centered')
    st.title('Webtoon to Kobo'); st.caption('Clara Colour · 1072 × 1448 · Mobil dönüştürücü')
    st.info('WEBTOON kataloğundan seri ve bölüm seçin. İndirme izni olan açık bölümleri otomatik dönüştürün veya kendi izinli dosyalarınızı yükleyin.')
    selection=catalog_ui()
    selected_title,selected_episodes=selection or (None,[])
    selected_numbers=[ep['number'] for ep in selected_episodes]
    st.divider()
    st.subheader('Kobo için dönüştür')
    mode=st.radio('Kaynak',['Otomatik indir ve dönüştür','Playwright (açık lisanslı kaynak)','Safari Web Archive (.webarchive)','İzinli bölüm arşivi (ZIP)','Manuel görsel yükleme'],horizontal=False)
    title=st.text_input('Kitap adı',selected_title or 'Webtoon',key='book_'+(selected_title or 'manual'))
    numbers=selected_numbers
    browser_mode=mode=='Playwright (açık lisanslı kaynak)'
    if mode=='Otomatik indir ve dönüştür' and not selected_title:
        st.info('Önce yukarıdan seri arayın ve seçin.'); return
    if not selected_title and mode!='Safari Web Archive (.webarchive)' and not browser_mode:
        a,b=st.columns(2); start=a.number_input('İlk bölüm',1,999,1); end=b.number_input('Son bölüm',1,999,10)
        numbers=list(range(start,end+1)) if start<=end and end-start<30 else []
    if not numbers and mode!='Safari Web Archive (.webarchive)' and not browser_mode: st.info('Önce bölüm seçin.'); return
    if len(numbers)>30 and not browser_mode: st.warning('Bir işlemde en fazla 30 bölüm seçin.'); return
    fmt=st.radio('Format',['KEPUB','EPUB','CBZ'],horizontal=True); smart=st.checkbox('Akıllı panel bölme',True); trim=st.checkbox('Kenar boşluklarını kırp',True); merge=st.checkbox('Tek kitapta birleştir',True)
    chapters=[]
    if browser_mode:
        st.caption('Bu mod yalnızca açık lisanslı Pepper&Carrot sayfalarını destekler. WEBTOON erişim reddi için alternatif indirme yolu değildir. Her satıra bir bölüm bağlantısı, okuma sırasına göre girin.')
        urls=[u.strip() for u in st.text_area('İzinli bölüm bağlantıları',placeholder='https://www.peppercarrot.com/...').splitlines() if u.strip()]
        if len(urls)>3: st.warning('Tarayıcı modunda bir işlemde en fazla 3 bölüm.')
    elif mode=='Safari Web Archive (.webarchive)':
        st.caption('Yalnızca dışa aktarma izniniz olan arşivleri yükleyin. Dosyalar çevrimdışı ayrıştırılır; eksik görseller internetten tamamlanmaz. Arşiv kişisel sayfa verileri içerebilir; yüklemeden önce kontrol edin.')
        archives=st.file_uploader('Safari arşivleri',type=['webarchive'],accept_multiple_files=True)
        if archives:
            try:
                from webarchive_reader import read_archive
                if len(archives)>30 or sum(f.size for f in archives)>100*1024*1024: raise ValueError('Toplam sınır: 30 arşiv / 100 MB.')
                parsed=[]
                for f in sorted(archives,key=lambda f:natural(f.name)):
                    ep,label,fs=read_archive(f.getvalue())
                    parsed.append((f,ep,label,fs))
                known=[ep for _,ep,_,_ in parsed if ep is not None]
                if len(known)!=len(set(known)): raise ValueError('Aynı bölüm numarasına ait birden fazla arşiv var.')
                used=set(known)
                for i,(f,ep,label,fs) in enumerate(parsed):
                    if ep is None:
                        ep=next(j for j in range(1,1000) if j not in used)
                        ep=st.number_input(f'{f.name} — bölüm numarası',1,9999999,ep,key=f'archive_num_{i}_{f.name}')
                        if ep in used: raise ValueError('Bölüm numaraları benzersiz olmalı.')
                        used.add(ep)
                    if not selected_numbers or ep in selected_numbers:
                        chapters.append((ep,fs))
                        st.write(f'Bölüm {ep} · {len(fs)} görsel · {f.name}')
                        st.image(fs[0].getvalue(),caption='İlk görsel — sıra ve içeriği kontrol edin',width=180)
                chapters.sort(key=lambda c:c[0])
                numbers=selected_numbers or [ep for ep,_ in chapters]
                missing=set(numbers)-{ep for ep,_ in chapters}
                if missing: st.warning('Eksik bölümler: '+', '.join(map(str,sorted(missing))))
            except Exception as e:
                st.error(f'Arşiv okunamadı: {e}'); chapters=[]
    elif mode=='Otomatik indir ve dönüştür':
        st.caption('Yalnızca hak sahibinin indirmeye ve dönüştürmeye izin verdiği, herkese açık bölümler. Ücretsiz okuma tek başına indirme izni değildir. En fazla 10 bölüm / 100 MB kaynak veri.')
    elif mode=='İzinli bölüm arşivi (ZIP)':
        st.caption('Yayıncının veya hak sahibinin sağladığı ZIP arşivini yükleyin. Klasörler bölüm numarası olmalı (örn. 1/001.jpg, 2/001.jpg). Seçilen bölümler otomatik ayrılır.')
        archive=st.file_uploader('İzinli ZIP arşivi',type=['zip'])
        if archive:
            try:
                with zipfile.ZipFile(archive) as z:
                    infos=[i for i in z.infolist() if not i.is_dir() and i.filename.lower().endswith(('.jpg','.jpeg','.png','.webp'))]
                    if len(infos)>3000 or sum(i.file_size for i in infos)>200*1024*1024: raise ValueError('Arşiv sınırı: 3000 görsel / 200 MB.')
                    for ch in numbers:
                        matched=[i for i in infos if len(i.filename.split('/'))>=2 and i.filename.split('/')[-2].isdigit() and int(i.filename.split('/')[-2])==ch]
                        fs=[io.BytesIO(z.read(i)) for i in sorted(matched,key=lambda i:natural(i.filename))]
                        if fs: chapters.append((ch,fs))
                missing=set(numbers)-{ch for ch,_ in chapters}
                if missing: st.warning('Arşivde bulunamayan bölümler: '+', '.join(map(str,sorted(missing))))
            except Exception as e: st.error(f'Arşiv okunamadı: {e}'); chapters=[]
    else:
        for ch in numbers:
            fs=st.file_uploader(f'Bölüm {ch} — görseller',type=['jpg','jpeg','png','webp'],accept_multiple_files=True,key=f'ch{ch}')
            if fs: chapters.append((ch,sorted(fs,key=lambda f:natural(f.name))))
    allowed=st.checkbox('Hak sahibinin bu içerikleri indirmeme ve dönüştürmeme izin verdiğini onaylıyorum.')
    if st.button('Kobo için dönüştür',disabled=not(allowed and (0<len(urls)<=3 if browser_mode else bool(selected_episodes) and len(selected_episodes)<=10 if mode=='Otomatik indir ve dönüştür' else bool(chapters) and len(chapters)==len(numbers))),type='primary',use_container_width=True):
        try:
            st.session_state.pop('results',None)
            if browser_mode:
                from browser_archive import capture
                chapters=[]; saved=[]
                st.session_state.pop('browser_archives',None)
                bar=st.progress(0,text='İzinli sayfalar arşivleniyor…')
                for i,url in enumerate(urls,1):
                    archive,files=capture(url)
                    chapters.append((i,files))
                    saved.append((f'episode_{i}.webarchive',archive))
                    if sum(len(data) for _,data in saved)>100*1024*1024:
                        raise ValueError('Toplam arşiv sınırı 100 MB.')
                    bar.progress(i/len(urls))
                st.session_state['browser_archives']=saved
                bar.empty()
            elif mode=='Otomatik indir ve dönüştür':
                from public_reader import download_episodes
                bar=st.progress(0,text='Bölümler alınıyor…')
                chapters=download_episodes(selected_episodes,allowed,lambda done,total:bar.progress(done/total,text=f'{done}/{total} bölüm alındı'))
                bar.empty()
            with st.spinner('Sayfalar hazırlanıyor…'):
                groups=[chapters] if merge else [[c] for c in chapters]; results=[]
                for group in groups:
                    name=title if merge else f'{title} - {group[0][0]}'
                    data,n=build(name,group,smart,trim,fmt); safe=re.sub(r'[^\w .-]','_',name).strip(' .') or 'webtoon'; ext={'KEPUB':'.fxl.kepub.epub','EPUB':'.epub','CBZ':'.cbz'}[fmt]; results.append((safe+ext,data,n))
                st.session_state['results']=results
        except Exception as e: st.error(f'Dönüştürme başarısız: {e}')
    if browser_mode:
        for name,data in st.session_state.get('browser_archives',[]):
            st.download_button('Arşivi indir: '+name,data,name,mime='application/octet-stream')
    for name,data,n in st.session_state.get('results',[]):
        st.download_button(f'İndir: {name} ({n} sayfa)',data,name,mime='application/octet-stream')
    st.subheader('Wi-Fi ile Kobo’ya aktar'); st.markdown('1. Kobo: Daha Fazla → Beta Özellikleri → Web Tarayıcısı.\n2. Kobo ve telefonda [send.djazz.se](https://send.djazz.se/) açın.\n3. Kobo kodunu telefona girin ve indirdiğiniz dosyayı yükleyin.\n4. Kobo’da indirmeyi onaylayın. KEPUB zaten oluşturulduğundan ek dönüştürme seçeneğini kapatın (varsa).')
if __name__=='__main__': main()
