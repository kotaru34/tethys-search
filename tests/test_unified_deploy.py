"""Small offline regression for checkout consolidation and rollback."""
import contextlib
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import replace_search as deploy

class UnifiedDeployTests(unittest.TestCase):
    def exercise(self, *, fail=False, preserve=False, existing_dev=False):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            base=root/"production"; legacy=(root/"evidence",root/"transport")
            old_dev=root/"q"; dev=root/"dev"; source=root/"source"; backups=root/"backups"
            for p in (base,*legacy,old_dev,source,backups):
                p.mkdir(); (p/"marker").write_text(p.name)
            if existing_dev:
                dev.mkdir(); (dev/"marker").write_text("existing work")
            local=root/"local.json"; lm=root/"local-installed.json"
            rm=root/"remote-installed.json"; nginx=root/"nginx.conf"; unit=root/"backend.service"
            files=(local,lm,rm,nginx)
            local.write_text('{"revision":"old"}')
            lm.write_text('{"revision":"old","units":{"backend.service":"old"}}')
            rm.write_text('{"revision":"old"}')
            nginx.write_text('# Tethys integrated search\nalias /opt/tethys-search-transport/deploy/family-visual/integrated.js;\n')
            unit.write_text('Environment=PYTHONPATH=/opt/tethys-search-evidence/src\n')
            originals={p:p.read_bytes() for p in (*files,unit)}
            c=SimpleNamespace(C004_SERVICE="c004",installed=lambda:{},accepted_runtime=lambda _:None,
                              c004_state=lambda:None,lock=contextlib.nullcontext)
            def git(path,*args):
                if args[0]=="rev-parse":return "a"*40
                if args[0]=="remote":return "https://example.org/repo.git"
                return ""
            def stage(*args,dev=False):
                path=root/("new-dev" if dev else "new-prod")
                path.mkdir();(path/"marker").write_text(path.name)
                return path
            def write(path,data,metadata):path.write_bytes(data)
            def socket_check():
                if fail:raise RuntimeError("local smoke failed")
            with patch.dict(sys.modules,{"c005":c}), patch.multiple(deploy,
                SOURCE=source,BASE=base,DEV=dev,OLD_DEV=old_dev,LEGACY=legacy,
                LOCAL=local,LM=lm,RM=rm,NGINX=nginx,FILES=files,FAULT=root/"fault",
                BACKUP_ROOT=backups,service_paths=lambda:({"backend.service":unit},{unit}),
                trusted_file=lambda p:p.stat(),git=git,stage_clone=stage,
                needs_preservation=lambda *_:preserve,verify_idle=lambda _:None,
                cmd=lambda *a,**kw:None,system=lambda *a:None,write=write,
                local_preflight=lambda:None,local_socket_check=socket_check), patch.object(
                    deploy.sp,"run",return_value=SimpleNamespace(returncode=0)):
                if fail:
                    with self.assertRaisesRegex(RuntimeError,"local smoke failed"):
                        deploy.replacement()
                else:deploy.replacement()
            if fail:
                for p in (base,*legacy,old_dev):self.assertEqual((p/"marker").read_text(),p.name)
                self.assertEqual({p:p.read_bytes() for p in originals},originals)
                self.assertFalse(dev.exists())
            else:
                self.assertEqual((base/"marker").read_text(),"new-prod")
                self.assertEqual((dev/"marker").read_text(),"existing work" if existing_dev else "q" if preserve else "new-dev")
                self.assertTrue(all(not p.exists() for p in (*legacy,old_dev)))
                self.assertIn(str(base)+"/src",unit.read_text())
                self.assertIn(str(base)+"/deploy/family-visual",nginx.read_text())
                self.assertEqual(json.loads(lm.read_bytes())["units"]["backend.service"],deploy.digest(unit.read_bytes()))
                self.assertEqual(json.loads(local.read_bytes())["revision"],"a"*40)
    def test_consolidation(self):self.exercise()
    def test_preserve_work(self):self.exercise(preserve=True)
    def test_existing_dev(self):self.exercise(existing_dev=True)
    def test_rollback(self):self.exercise(fail=True,preserve=True)

if __name__=="__main__":unittest.main()
