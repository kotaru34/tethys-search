import io
import unittest
from unittest.mock import patch
from PIL import Image
from pypdf import PdfWriter
from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject
from tethys_evidence.lookup import lookup,canonical
from tethys_evidence.attachments import sanitize_image,pdf_text,AttachmentError
from tethys_evidence.reverse import PublicImageGrant,trace_request,trace_results

def row(url,text,profile="standard",title=""):
    return {"url":url,"text":text,"profile":profile,"title":title}

class LookupTests(unittest.TestCase):
    def test_extracts_not_generates(self):
        passage="The Tesla V100 has 32 GB of HBM2 memory."
        r=lookup("Tesla V100 HBM2 memory",[
            row("https://a.example.com/a","Unrelated weather forecast."),
            row("https://b.example.com/b",passage)])
        self.assertEqual(r["status"],"ok")
        self.assertEqual(r["evidence"][0]["excerpt"],passage)
        self.assertEqual(len(r["evidence"]),1)
    def test_dedup(self):
        p="The Debian package contains the Chromium web browser."
        r=lookup("Debian Chromium",[
            row("https://example.com/a?utm_source=x",p),
            row("https://example.com/a",p),
            row("https://example.org/a",p)])
        self.assertEqual(len(r["evidence"]),1)
    def test_meaningful_query_preserved(self):
        self.assertEqual(canonical("https://example.com/?id=2&utm_source=x","standard"),
                         "https://example.com/?id=2")
    def test_profile_binding(self):
        with self.assertRaisesRegex(ValueError,"source_profile_mismatch"):
            lookup("test", [row("https://example.com/","test","private")])
    def test_irrelevant(self):
        self.assertEqual(lookup("GPU", [row("https://example.com/","Dogs and cats.")])["status"],"insufficient")
    def test_deterministic(self):
        rows=[row("https://example.com/a","GPU memory capacity."),row("https://example.org/b","GPU memory bandwidth.")]
        self.assertEqual(lookup("GPU memory",rows),lookup("GPU memory",list(reversed(rows))))
    def test_numeric_disagreement(self):
        r=lookup("Tesla GPU memory capacity",[
            row("https://example.com/a","Tesla GPU memory capacity equals 16 GB in this report."),
            row("https://example.org/b","Tesla GPU memory capacity equals 32 GB in this report.")])
        # Exact or near duplicate differing in numeric evidence is not discarded.
        self.assertTrue(r["possible_numeric_disagreement"])
    def test_budget(self):
        r=lookup("GPU", [row("https://example.com/","GPU "+"word "*200)],max_chars=300)
        self.assertLessEqual(r["evidence_chars"],300)
    def test_late_passage(self):
        text="\n\n".join(["Unrelated introduction."]*40+["Tesla V100 HBM2 capacity is 32 GB."])
        result=lookup("Tesla V100 HBM2",[row("https://example.com/",text)])
        self.assertIn("32 GB",result["evidence"][0]["excerpt"])
    def test_duplicate_order_independent(self):
        rows=[row("https://example.com/a?utm_source=x","GPU memory."),row("https://example.com/a","GPU memory capacity is 32 GB.")]
        self.assertEqual(lookup("GPU memory",rows),lookup("GPU memory",list(reversed(rows))))
    def test_ukrainian(self):
        r=lookup("мережевий тунель", [row("https://example.com/","Мережевий тунель працює.")])
        self.assertEqual(r["status"],"ok")

def jpeg():
    buf=io.BytesIO()
    exif=Image.Exif()
    exif[0x010F]="private camera"
    Image.new("RGB",(32,24),"red").save(buf,"JPEG",exif=exif)
    return buf.getvalue()

def pdf():
    writer=PdfWriter()
    page=writer.add_blank_page(width=200,height=200)
    font=DictionaryObject({NameObject("/Type"):NameObject("/Font"),
                           NameObject("/Subtype"):NameObject("/Type1"),
                           NameObject("/BaseFont"):NameObject("/Helvetica")})
    page[NameObject("/Resources")]=DictionaryObject({
        NameObject("/Font"):DictionaryObject({NameObject("/F1"):writer._add_object(font)})})
    stream=DecodedStreamObject()
    stream.set_data(b"BT /F1 12 Tf 10 100 Td (Tethys offline PDF) Tj ET")
    page[NameObject("/Contents")]=writer._add_object(stream)
    buf=io.BytesIO()
    writer.write(buf)
    return buf.getvalue()

class AttachmentTests(unittest.TestCase):
    def test_image_metadata_removed(self):
        r=sanitize_image(jpeg())
        with Image.open(io.BytesIO(r.content)) as im:
            self.assertEqual(im.format,"JPEG")
            self.assertFalse(im.getexif())
        self.assertEqual((r.width,r.height),(32,24))
        self.assertEqual(len(r.sha256),64)
        self.assertEqual(len(r.dhash),16)
    def test_object_crop(self):
        buf=io.BytesIO()
        Image.new("RGB",(100,80),"red").save(buf,"JPEG")
        result=sanitize_image(buf.getvalue(),[100,250,600,750])
        self.assertEqual((result.width,result.height),(50,40))
        for bad in ([0,0,10,10],[100,0,50,1000],[0,0,1001,1000],[0,False,1000,1000]):
            with self.assertRaisesRegex(AttachmentError,"invalid_crop"):
                sanitize_image(buf.getvalue(),bad)
    def test_invalid_image(self):
        with self.assertRaises(AttachmentError):
            sanitize_image(b"not an image")
    def test_animation_rejected(self):
        buf=io.BytesIO()
        Image.new("RGB",(10,10)).save(buf,"GIF")
        with self.assertRaises(AttachmentError):
            sanitize_image(buf.getvalue())
    def test_pixel_limit(self):
        with patch("tethys_evidence.attachments.MAX_PIXELS",10):
            with self.assertRaises(AttachmentError):
                sanitize_image(jpeg())
    def test_pdf_text(self):
        r=pdf_text(pdf())
        self.assertEqual(r["status"],"ok")
        self.assertIn("Tethys offline PDF",r["pages"][0]["text"])
        self.assertEqual(r["pages"][0]["page"],1)
        self.assertFalse(r["ocr_performed"])
    def test_pdf_encrypted(self):
        writer=PdfWriter()
        writer.add_blank_page(width=100,height=100)
        writer.encrypt("secret")
        buf=io.BytesIO()
        writer.write(buf)
        with self.assertRaisesRegex(AttachmentError,"pdf_encrypted"):
            pdf_text(buf.getvalue())
    def test_pdf_blank_not_fabricated(self):
        writer=PdfWriter()
        writer.add_blank_page(width=100,height=100)
        buf=io.BytesIO()
        writer.write(buf)
        self.assertEqual(pdf_text(buf.getvalue())["status"],"insufficient")
    def test_invalid_pdf(self):
        with self.assertRaises(AttachmentError):
            pdf_text(b"not a pdf")

class ReverseTests(unittest.TestCase):
    def test_trace_plan(self):
        r=trace_request(PublicImageGrant("standard","https://example.com/frame.jpg","trace.moe",True,True))
        self.assertTrue(r["url"].startswith("https://api.trace.moe/search?"))
        self.assertIn("url=https%3A%2F%2Fexample.com%2Fframe.jpg",r["url"])
        self.assertFalse(r["follow_redirects"])
    def test_consent_and_validation(self):
        for consent,valid in ((False,True),(True,False)):
            with self.assertRaises(ValueError):
                trace_request(PublicImageGrant("standard","https://example.com/frame.jpg","trace.moe",consent,valid))
    def test_no_private_disclosure(self):
        for profile in ("private","tor"):
            with self.assertRaises(ValueError):
                trace_request(PublicImageGrant(profile,"https://example.com/frame.jpg","trace.moe",True,True))
    def test_no_signed_url(self):
        with self.assertRaises(ValueError):
            trace_request(PublicImageGrant("standard","https://example.com/frame.jpg?token=secret","trace.moe",True,True))
    def test_result_normalization(self):
        r=trace_results({"error":"","result":[{"anilist":{"id":123,"title":{"romaji":"Example"}},"similarity":0.95,
                          "episode":1,"from":1.1,"to":2.2,"video":"https://untrusted.example.com"}]})
        self.assertEqual(r["matches"][0]["source_url"],"https://anilist.co/anime/123")
        self.assertNotIn("video",r["matches"][0])
    def test_provider_error(self):
        with self.assertRaises(ValueError):
            trace_results({"error":"rate limit","result":[]})

if __name__=="__main__":
    unittest.main()
