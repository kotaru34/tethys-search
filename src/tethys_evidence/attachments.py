"""C006 offline attachment core. Run only inside a bounded offline worker.
No file-path ingestion, networking, upload or persistent payload storage."""
from dataclasses import dataclass
import hashlib
import io
import time
import warnings

MAX_INPUT=8*1024*1024
MAX_PIXELS=16_000_000
MAX_EDGE=2048
MAX_IMAGE_OUT=4*1024*1024
MAX_PDF_PAGES=40
MAX_PDF_CHARS=48000

class AttachmentError(ValueError):
    pass

@dataclass(frozen=True)
class SanitizedImage:
    content:bytes
    mime:str
    width:int
    height:int
    sha256:str
    dhash:str

def bounded(data):
    if type(data) is not bytes or not 1<=len(data)<=MAX_INPUT:
        raise AttachmentError("attachment_size")

def sanitize_image(data,crop=None):
    from PIL import Image,ImageOps,UnidentifiedImageError
    bounded(data)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error",Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as original:
                if original.format not in ("JPEG","PNG","WEBP") or getattr(original,"n_frames",1)!=1:
                    raise AttachmentError("image_format_or_animation")
                if original.width*original.height>MAX_PIXELS:
                    raise AttachmentError("image_pixels")
                original.load()
                oriented=ImageOps.exif_transpose(original)
                if crop is not None:
                    # Normalized integer coordinates in thousandths, after EXIF orientation.
                    if not isinstance(crop,list) or len(crop)!=4 or any(type(v) is not int for v in crop):
                        raise AttachmentError("invalid_crop")
                    x1,y1,x2,y2=crop
                    if not (0<=x1<x2<=1000 and 0<=y1<y2<=1000):
                        raise AttachmentError("invalid_crop")
                    w,h=oriented.size
                    box=(w*x1//1000,h*y1//1000,(w*x2+999)//1000,(h*y2+999)//1000)
                    if box[2]-box[0]<16 or box[3]-box[1]<16:
                        raise AttachmentError("invalid_crop")
                    oriented=oriented.crop(box)
                oriented.thumbnail((MAX_EDGE,MAX_EDGE),Image.Resampling.LANCZOS)
                rgba=oriented.convert("RGBA")
                image=Image.new("RGB",rgba.size,"white")
                image.paste(rgba,mask=rgba.getchannel("A"))
                # Fresh canvas and re-encode: discard source EXIF/GPS, XMP,
                # ICC, comments, filenames and ancillary data.
                buf=io.BytesIO()
                image.save(buf,format="JPEG",quality=88,optimize=True)
                payload=buf.getvalue()
                if len(payload)>MAX_IMAGE_OUT:
                    raise AttachmentError("image_output_budget")
                tiny=image.convert("L").resize((9,8),Image.Resampling.LANCZOS)
                bits=0
                for y in range(8):
                    for x in range(8):
                        bits=(bits<<1)|int(tiny.getpixel((x,y))>tiny.getpixel((x+1,y)))
                return SanitizedImage(payload,"image/jpeg",image.width,image.height,
                                      hashlib.sha256(payload).hexdigest(),f"{bits:016x}")
    except AttachmentError:
        raise
    except (UnidentifiedImageError,OSError,ValueError,Image.DecompressionBombError,Image.DecompressionBombWarning):
        raise AttachmentError("invalid_image") from None

def pdf_text(data,max_chars=MAX_PDF_CHARS,*,ocr=False):
    from pypdf import PdfReader
    bounded(data)
    if not data.startswith(b"%PDF-"):
        raise AttachmentError("invalid_pdf")
    if type(max_chars) is not int or not 1000<=max_chars<=MAX_PDF_CHARS:
        raise AttachmentError("pdf_output_budget")
    started=time.monotonic()
    try:
        reader=PdfReader(io.BytesIO(data),strict=True)
        if reader.is_encrypted:
            raise AttachmentError("pdf_encrypted")
        total=len(reader.pages)
        if total>MAX_PDF_PAGES:
            raise AttachmentError("pdf_page_budget")
        pages=[]
        remaining=max_chars
        truncated=False
        empty=[]
        candidates=[]
        examined=0
        for i,page in enumerate(reader.pages,1):
            if remaining<=0:
                truncated=True
                break
            text=(page.extract_text() or "").strip()
            examined+=1
            if not text:
                empty.append(i)
                if page.get('/Contents') is not None:
                    candidates.append(i)
            if len(text)>remaining:
                text=text[:remaining].rstrip()
                truncated=True
            if text:
                pages.append({"page":i,"text":text})
                remaining-=len(text)
            if truncated:
                break
        native_pages=len(pages)
        text_layer="none" if not native_pages and examined==total else "mixed" if empty else "present" if examined==total else "unknown_remaining"
        info={"ocr_status":"disabled" if candidates else "not_required",
              "ocr_attempted_pages":[],"ocr_pages":[],"ocr_pending_pages":candidates,"ocr_languages":[]}
        if ocr and candidates and remaining>0:
            from .pdf_ocr import recognize
            extra,info=recognize(data,candidates,started+17,remaining)
            for item in extra:
                pages.append(item)
                remaining-=len(item["text"])
            pages.sort(key=lambda item:item["page"])
            if remaining<=0:
                truncated=True
        return {"status":("partial" if pages and info["ocr_pending_pages"] else "ok" if pages else "insufficient"),
                "pages":pages,"page_count":total,"chars":max_chars-remaining,"text_chars":max_chars-remaining,
                "truncated":truncated,"ocr_performed":bool(info["ocr_attempted_pages"]),
                "ocr_required":bool(info["ocr_pending_pages"]),"text_layer":text_layer,
                "empty_text_pages":empty,"pages_examined":examined,**info}
    except AttachmentError:
        raise
    except Exception:
        raise AttachmentError("pdf_parse_failed") from None
