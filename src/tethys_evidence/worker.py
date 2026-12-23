"""One-shot offline JSON worker; not a public API or authorization boundary."""
import base64
import binascii
import json
import os
import socket
import sys
from .attachments import MAX_INPUT,AttachmentError,sanitize_image,pdf_text
from .lookup import lookup
from tethys_search.fetch_policy import FetchError

MAX_REQUEST=4*((MAX_INPUT+2)//3)+4096
MAX_REPLY=6*1024*1024

def assert_offline():
    if os.geteuid()==0 or {n for _,n in socket.if_nameindex()}!={"lo"}:
        raise ValueError("offline_namespace_required")

def handle(row):
    if not isinstance(row,dict):
        raise ValueError("invalid_request")
    op=row.get("operation")
    if op in ("sanitize_image","pdf_text","thumbnail_raster","preview_raster"):
        allowed=({"operation","data_b64"},{"operation","data_b64","crop"}) if op=="sanitize_image" else ({"operation","data_b64"},)
        if set(row) not in allowed or not isinstance(row["data_b64"],str):
            raise ValueError("invalid_attachment_request")
        if len(row["data_b64"])>4*((MAX_INPUT+2)//3):
            raise AttachmentError("attachment_size")
        try:
            raw=base64.b64decode(row["data_b64"],validate=True)
        except (ValueError,binascii.Error):
            raise ValueError("invalid_base64") from None
        if op=="pdf_text":
            return pdf_text(raw,ocr=True)
        if op in ("thumbnail_raster","preview_raster"):
            from .thumbnail import thumbnail_raster,preview_raster
            data=(preview_raster if op=="preview_raster" else thumbnail_raster)(raw)
            return {"status":"ok","mime":"image/jpeg","data_b64":base64.b64encode(data).decode("ascii")}
        image=sanitize_image(raw,row.get("crop"))
        return {"status":"ok","mime":image.mime,"width":image.width,"height":image.height,
                "sha256":image.sha256,"dhash":image.dhash,
                "data_b64":base64.b64encode(image.content).decode("ascii")}
    if op=="merge_visual":
        if set(row)!={"operation","results","mode","hint","max_results"}:
            raise ValueError("invalid_visual_request")
        from .visual_normalize import merge_visual
        return merge_visual(row["results"],row["mode"],row["hint"],row["max_results"])
    if op=="quick_lookup":
        if set(row)-{"operation","query","sources","profile","max_chars"} or not {"query","sources","profile"}<=set(row):
            raise ValueError("invalid_lookup_request")
        return lookup(row["query"],row["sources"],row["profile"],row.get("max_chars",2400))
    raise ValueError("invalid_operation")

def main():
    try:
        assert_offline()
        data=sys.stdin.buffer.read(MAX_REQUEST+1)
        if len(data)>MAX_REQUEST:
            raise ValueError("request_budget")
        result=handle(json.loads(data))
        encoded=json.dumps(result,ensure_ascii=True,separators=(",",":")).encode()
        if len(encoded)>MAX_REPLY:
            raise ValueError("reply_budget")
    except (ValueError,TypeError,KeyError,FetchError,RecursionError) as exc:
        # Never echo exception strings or arbitrary request fields: parser
        # errors may contain private payload fragments.
        code=str(exc)
        safe={"offline_namespace_required","invalid_request","invalid_attachment_request",
              "attachment_size","invalid_base64","invalid_lookup_request","invalid_operation",
              "request_budget","reply_budget","image_format_or_animation","image_pixels",
              "image_output_budget","invalid_crop","invalid_image","invalid_pdf","pdf_encrypted","pdf_page_budget",
              "pdf_output_budget","pdf_parse_failed","invalid_query","invalid_budget","invalid_sources",
              "empty_query_terms","invalid_visual_request","visual_limits","visual_provider","source_profile_mismatch","invalid_source_text","invalid_source_kind"}
        encoded=json.dumps({"status":"rejected","error":code if code in safe else "invalid_payload"}).encode()
    except Exception:
        encoded=b'{"status":"unavailable","error":"worker_failed"}'
    sys.stdout.buffer.write(encoded+b"\n")
    return 0

if __name__=="__main__":
    sys.exit(main())
