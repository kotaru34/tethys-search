import unittest

class OCRTests(unittest.TestCase):
    def test_real_image_only_pdf(self):
        import io
        import os
        from PIL import Image,ImageDraw,ImageFont
        from tethys_evidence.attachments import pdf_text
        if not (os.access("/usr/bin/pdftoppm",os.X_OK) and os.access("/usr/bin/tesseract",os.X_OK)):
            if os.environ.get("GITHUB_ACTIONS")=="true":
                self.fail("CI OCR dependencies missing")
            self.skipTest("OCR packages not installed")
        im=Image.new("RGB",(800,300),"white")
        ImageDraw.Draw(im).text((50,80),"TETHYS DOCUMENT TEST",fill="black",
            font=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",48))
        buf=io.BytesIO()
        im.save(buf,format="PDF")
        raw=buf.getvalue()
        before=pdf_text(raw)
        self.assertEqual(before["text_layer"],"none")
        self.assertEqual(before["status"],"insufficient")
        self.assertTrue(before["ocr_required"])
        after=pdf_text(raw,ocr=True)
        self.assertEqual(after["status"],"ok")
        self.assertTrue(after["ocr_performed"])
        self.assertEqual(after["ocr_pages"],[1])
        self.assertEqual(after["ocr_pending_pages"],[])
        self.assertIn("TETHYS DOCUMENT TEST",after["pages"][0]["text"].upper())
