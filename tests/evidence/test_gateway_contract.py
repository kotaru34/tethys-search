import unittest
from tethys_evidence.gateway_contract import Principal,AttachmentVault,ContractError,plan

class GatewayTests(unittest.TestCase):
    def setUp(self):
        self.now=100
        self.v=AttachmentVault(clock=lambda:self.now)
        self.p=Principal("yuki_user","chat_1",("standard","private","tor"))
        self.other=Principal("yuki_user","chat_2",("standard",))
        self.img=self.v.add(self.p,"standard","image/jpeg",b"fixture image")
    def grant(self,providers=None,mode="product",crop=None):
        return self.v.grant(self.p,self.img,"standard",mode,providers or ["yandex_cbir"],crop)
    def row(self,g,**changes):
        return {"operation":"reverse_image","profile":"standard","attachment_id":self.img,
                "mode":"product","providers":["yandex_cbir"],"consent_id":g}|changes
    def test_scoped_one_shot(self):
        g=self.grant()
        result=plan(self.row(g),self.p,self.v)
        self.assertEqual(result["operation"],"visual_search")
        self.assertEqual(result["data"],b"fixture image")
        with self.assertRaisesRegex(ContractError,"consent_required"):
            plan(self.row(g),self.p,self.v)
    def test_chat_binding(self):
        with self.assertRaisesRegex(ContractError,"attachment_unavailable"):
            plan(self.row(self.grant()),self.other,self.v)
    def test_expired_consent(self):
        g=self.grant()
        self.now+=121
        with self.assertRaisesRegex(ContractError,"consent_required"):
            plan(self.row(g),self.p,self.v)
    def test_attachment_expired(self):
        self.now+=601
        with self.assertRaisesRegex(ContractError,"attachment_unavailable"):
            self.grant()
    def test_provider_escalation(self):
        g=self.grant()
        with self.assertRaisesRegex(ContractError,"consent_required"):
            plan(self.row(g,providers=["yandex_cbir","bing_visual"]),self.p,self.v)
        self.assertEqual(plan(self.row(g),self.p,self.v)["providers"],["yandex_cbir"])
    def test_crop_bound(self):
        g=self.grant(crop=[0,0,500,500])
        with self.assertRaisesRegex(ContractError,"consent_required"):
            plan(self.row(g),self.p,self.v)
        self.assertEqual(plan(self.row(g,crop=[0,0,500,500]),self.p,self.v)["crop"],[0,0,500,500])
    def test_profile_never_downgraded(self):
        for profile in ("private","tor"):
            with self.assertRaisesRegex(ContractError,"profile_not_admitted"):
                plan({"operation":"search","profile":profile,"query":"example"},self.p,self.v)
    def test_model_cannot_supply_identity_or_consent_flag(self):
        g=self.grant()
        for change in ({"consent":True},{"user":"another"},{"data_b64":"raw"},{"api_key":"secret"}):
            with self.assertRaisesRegex(ContractError,"invalid_fields"):
                plan(self.row(g,**change),self.p,self.v)
    def test_pdf_owner_and_type(self):
        a=self.v.add(self.p,"standard","application/pdf",b"%PDF-fixture")
        row={"operation":"pdf","profile":"standard","attachment_id":a}
        self.assertEqual(plan(row,self.p,self.v)["data"],b"%PDF-fixture")
        with self.assertRaisesRegex(ContractError,"attachment_unavailable"):
            plan(row,self.other,self.v)
        with self.assertRaisesRegex(ContractError,"attachment_type"):
            plan(row|{"attachment_id":self.img},self.p,self.v)
    def test_search_categories_and_fetch(self):
        for cat in ("standard","wiki","git","tech","image","video"):
            r=plan({"operation":"search","profile":"standard","query":"FreeBSD","category":cat},self.p,self.v)
            self.assertEqual(r["category"],cat)
        with self.assertRaisesRegex(ContractError,"invalid_category"):
            plan({"operation":"search","profile":"standard","query":"x","category":"other"},self.p,self.v)
        with self.assertRaisesRegex(ContractError,"invalid_url"):
            plan({"operation":"fetch","profile":"standard","url":"http://127.0.0.1/"},self.p,self.v)
    def test_remove_revokes_grants(self):
        g=self.grant()
        self.v.remove(self.p,self.img,"standard")
        with self.assertRaisesRegex(ContractError,"attachment_unavailable"):
            plan(self.row(g),self.p,self.v)
    def test_paid_and_unknown_denied(self):
        for provider in ("tineye","google_lens","unknown"):
            with self.assertRaisesRegex(ContractError,"invalid_providers"):
                self.grant([provider])
