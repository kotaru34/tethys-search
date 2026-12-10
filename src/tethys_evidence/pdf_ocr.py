"""Optional offline OCR. Called only by the existing isolated PDF worker.
Fixed executables, bounded pages/pixels/time, no network or disk payload cache.
"""
import os
import subprocess as sp
import time

POPPLER="/usr/bin/pdftoppm"
TESSERACT="/usr/bin/tesseract"
MAX_OCR_PAGES=2
MAX_OCR_IMAGE=5*1024*1024
ENV={"PATH":"/usr/bin:/bin","LANG":"C.UTF-8","OMP_THREAD_LIMIT":"1"}

def run(args,data,deadline,limit):
    left=deadline-time.monotonic()
    if left<=0:
        raise TimeoutError("ocr_deadline")
    p=sp.run(args,input=data,stdout=sp.PIPE,stderr=sp.DEVNULL,
             timeout=min(left,8),env=ENV)
    if p.returncode or len(p.stdout)>limit:
        raise ValueError("ocr_process_failed")
    return p.stdout

def available_languages(deadline):
    if not os.access(POPPLER,os.X_OK) or not os.access(TESSERACT,os.X_OK):
        return []
    raw=run([TESSERACT,"--list-langs"],b"",deadline,16384)
    installed=set(raw.decode("utf-8",errors="replace").splitlines())
    return [x for x in ("eng","deu","ukr","jpn") if x in installed]

def recognize(data,pages,deadline,max_chars):
    """Return only extracted text and page metadata; no image retained.
    A blank/failed page is never silently treated as a successful OCR.
    """
    result={"ocr_status":"unavailable","ocr_attempted_pages":[],"ocr_pages":[],
            "ocr_pending_pages":list(pages),"ocr_languages":[]}
    texts=[]
    if not pages:
        result["ocr_status"]="not_required"
        return texts,result
    if max_chars<=0:
        result["ocr_status"]="text_budget"
        return texts,result
    try:
        langs=available_languages(deadline)
    except (OSError,ValueError,TimeoutError,sp.TimeoutExpired):
        return texts,result
    if not langs:
        return texts,result
    result["ocr_languages"]=langs
    for page in pages[:MAX_OCR_PAGES]:
        if max_chars<=0 or deadline-time.monotonic()<1:
            break
        try:
            image=run([POPPLER,"-f",str(page),"-l",str(page),"-singlefile",
                       "-scale-to","1800","-gray","-png","-"],data,deadline,MAX_OCR_IMAGE)
            if not image.startswith(b"\x89PNG\r\n\x1a\n"):
                raise ValueError("ocr_render_format")
            result["ocr_attempted_pages"].append(page)
            raw=run([TESSERACT,"stdin","stdout","-l","+".join(langs),"--psm","3"],
                    image,deadline,256*1024)
            text=raw.decode("utf-8",errors="replace").strip()
            if text:
                text=text[:max_chars].rstrip()
                if text:
                    texts.append({"page":page,"text":text,"method":"ocr"})
                    result["ocr_pages"].append(page)
                    max_chars-=len(text)
        except (OSError,ValueError,TimeoutError,sp.TimeoutExpired):
            continue
    result["ocr_pending_pages"]=[n for n in pages if n not in result["ocr_pages"]]
    result["ocr_status"]=("complete" if not result["ocr_pending_pages"] else
                          "partial" if texts else "no_text_recognized" if result["ocr_attempted_pages"] else "failed_or_deadline")
    return texts,result
