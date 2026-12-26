"""Privileged local broker. Only a trusted gateway UID may use this protocol.
The gateway is a trusted consent enforcement component, not an adversarial
sandbox. No raw operator commands, arbitrary files or shell; public image URL input is bounded and acquired through C005.
"""
import base64
import binascii
import json
import os
from pathlib import Path
import re
import signal
import stat
import subprocess as sp

from .gateway_contract import AttachmentVault,Principal,plan,valid_crop,admitted_visual,public_image_url
from .gateway_dispatch import backend_request
from .gateway_wire import MAX_REPLY
from .attachments import MAX_INPUT
from .visual_normalize import MODES

ROOT=Path("/opt/tethys-search")
OPERATOR=ROOT/"scripts/c006_c007.py"
RECOVERY=ROOT/"scripts/backend_idle.py"
FAULT=Path("/run/tethys-c008-backend-fault")
REVISION=re.compile(r"[0-9a-f]{40}\Z")
DEADLINE=330
VISUAL_DEADLINE=210
VISUAL_ATTACHMENT_DEADLINE=160
FAULT_REASONS=frozenset(("operator_failed","c005_object_missing","worker_runtime_failed",
    "upload_process_remains_guard_retained","stale_guard_review","standard_core_changed",
    "network_preflight","profile_upload_cleanup_failed","visual_namespace_mismatch",
    "stale_profile_job","profile_uid_busy","operator_protocol","operator_timeout","operator_io",
    "fault_marker_busy","operator_inflight_or_review_required"))
ENV={"PATH":"/usr/sbin:/usr/bin:/sbin:/bin","LANG":"C.UTF-8","HOME":"/root",
     "PYTHONDONTWRITEBYTECODE":"1"}

def require(ok):
    if not ok:
        raise ValueError("backend_request_denied")

def attachment_data(value):
    require(isinstance(value,str) and 1<=len(value)<=4*((MAX_INPUT+2)//3))
    try:
        data=base64.b64decode(value,validate=True)
    except (ValueError,binascii.Error):
        raise ValueError("backend_request_denied") from None
    require(1<=len(data)<=MAX_INPUT)

def validate_backend(row,*,profile_search=(),profile_fetch=(),profile_visual=()):
    require(isinstance(row,dict))
    op=row.get("operation")
    if op in ("profile_search_live","profile_lookup_live"):
        from tethys_quality.profile_search import compile_search,compile_lookup
        require(row.get("profile") in profile_search)
        if op=="profile_search_live":
            compile_search(dict(row,operation="search"))
        else:
            compile_lookup(dict(row,operation="quick_lookup"))
            require(not row.get("fetch_top",0) or row.get("profile") in profile_fetch)
    elif op=="profile_fetch_live":
        profile=row.get("profile")
        require(profile in ("private","tor") and profile in profile_fetch and profile in profile_search)
        p=plan(dict(row,operation="fetch"),Principal("local","local",("standard",profile)),AttachmentVault(),internal_fetch=True,profile_fetch=True)
        require(backend_request(p)==row)
    elif op in ("search_live","quick_lookup_live","fetch_live"):
        original={"search_live":"search","quick_lookup_live":"quick_lookup","fetch_live":"fetch"}[op]
        p=plan(dict(row,operation=original),Principal("local","local"),AttachmentVault(),internal_fetch=op=="fetch_live")
        require(backend_request(p)==row)
    elif op=="image_preview_live":
        require(set(row)=={"operation","profile","url"} and (row["profile"]=="standard" or row["profile"] in profile_visual)
                and public_image_url(row["url"])==row["url"])
    elif op=="thumbnail_live":
        require(set(row)=={"operation","profile","url"} and row["profile"]=="standard"
                and public_image_url(row["url"])==row["url"])
    elif op=="pdf_text":
        require(set(row)=={"operation","data_b64"})
        attachment_data(row["data_b64"])
    elif op=="reverse_image":
        source="url" if "url" in row else "data_b64"
        require(set(row)=={"operation","profile","provider","api_key","consent",source}
                and (row["profile"]=="standard" or row["profile"] in ("private","tor") and row["profile"] in profile_visual) and row["provider"]=="trace.moe"
                and row["api_key"] is None and row["consent"] is True)
        if source=="url":
            require(public_image_url(row["url"])==row["url"])
        else:
            attachment_data(row["data_b64"])
    elif op=="visual_search":
        source="url" if "url" in row else "data_b64"
        require(set(row)=={"operation","profile","providers","consent","mode",source,"crop","hint","max_results"}
                and (row["profile"]=="standard" or row["profile"] in ("private","tor") and row["profile"] in profile_visual) and admitted_visual(row["mode"],row["providers"])
                and row["consent"] is True and row["mode"] in MODES
                and isinstance(row["hint"],str) and len(row["hint"])<=500
                and type(row["max_results"]) is int and 1<=row["max_results"]<=20)
        valid_crop(row["crop"])
        if source=="url":
            require(public_image_url(row["url"])==row["url"])
        else:
            attachment_data(row["data_b64"])
    else:
        require(False)
    return row

def trusted(path,directory=False):
    st=path.lstat()
    require(st.st_uid==0 and not st.st_mode&0o022 and
            (stat.S_ISDIR(st.st_mode) if directory else stat.S_ISREG(st.st_mode)))

class OperatorBackend:
    def __init__(self,revision,*,fault=FAULT,deadline=DEADLINE,profile_search=(),profile_fetch=(),profile_visual=()):
        require(isinstance(revision,str) and REVISION.fullmatch(revision))
        self.revision=revision
        self.profile_search=profile_search
        self.profile_fetch=profile_fetch
        require(isinstance(profile_visual,tuple) and len(set(profile_visual))==len(profile_visual) and all(x in profile_fetch for x in profile_visual))
        self.profile_visual=profile_visual
        self.fault=fault
        self.deadline=deadline
        self.failed=False

    def begin(self):
        # Create BEFORE spawning: unexpected service death retains the marker.
        # No automatic clearing on daemon restart or operator timeout.
        fd=os.open(self.fault,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,"w") as f:
            f.write("operator_inflight_or_review_required\n")
    def latch(self,reason="operator_inflight_or_review_required"):
        self.failed=True
        if reason not in FAULT_REASONS:
            reason="operator_protocol"
        # Persist only a known internal code, never queries, paths or traces.
        try:
            fd=os.open(self.fault,os.O_WRONLY|os.O_TRUNC|os.O_NOFOLLOW)
            with os.fdopen(fd,"w") as f:
                f.write(reason+"\n")
        except OSError:
            pass

    def fault_reply(self):
        try:
            reason=self.fault.read_text()[:100].strip()
        except OSError:
            reason="operator_inflight_or_review_required"
        if reason not in FAULT_REASONS:
            reason="operator_inflight_or_review_required"
        return {"status":"unavailable","error":"operator_review_required","fault_reason":reason}
    def finish(self):
        self.fault.unlink()

    def recover_idle(self):
        # Automatic recovery is limited to a demonstrably idle worker.
        # The existing nft/namespace checks still run before any real job.
        try:
            trusted(RECOVERY)
            probe=sp.run(["/usr/bin/python3","-I","-B",str(RECOVERY)],
                         env=ENV,cwd="/",timeout=30,stdout=sp.DEVNULL,stderr=sp.DEVNULL)
            if probe.returncode!=0:
                return False
            self.fault.unlink(missing_ok=True)
            self.failed=False
            return True
        except (OSError,ValueError,sp.SubprocessError):
            return False

    def check_revision(self):
        if os.geteuid()!=0:
            raise ValueError("backend_uid_denied")
        for p,code in ((ROOT,"checkout_root_denied"),(ROOT/".git","git_dir_denied"),
                       (ROOT/"scripts","scripts_dir_denied"),(OPERATOR,"operator_file_denied")):
            try:
                trusted(p,p!=OPERATOR)
            except (OSError,ValueError):
                raise ValueError(code) from None
        try:
            rev=sp.check_output(["/usr/bin/git","-C",str(ROOT),"rev-parse","HEAD"],
                                env=ENV,cwd="/",timeout=10,text=True,stderr=sp.DEVNULL).strip()
        except (OSError,sp.SubprocessError):
            raise ValueError("git_revision_unavailable") from None
        if rev!=self.revision:
            raise ValueError("git_revision_mismatch")

    def __call__(self,row):
        try:
            validate_backend(row,profile_search=self.profile_search,profile_fetch=self.profile_fetch,profile_visual=self.profile_visual)
        except (ValueError,TypeError,KeyError):
            return {"status":"invalid_request","error":"backend_request_denied"}
        try:
            self.check_revision()
        except (ValueError,OSError,sp.SubprocessError):
            return {"status":"unavailable","error":"backend_revision_denied"}
        if (self.failed or os.path.lexists(self.fault)) and not self.recover_idle():
            return self.fault_reply()
        # Trusted, revision-pinned operator already bounds worker replies.
        # communicate() captures only that bounded output, not raw network bodies.
        process=None
        try:
            self.begin()
        except OSError:
            self.failed=True
            return self.fault_reply()
        try:
            process=sp.Popen(["/usr/bin/python3","-I","-B",str(OPERATOR)],cwd="/",env=ENV,
                             stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.DEVNULL,start_new_session=True)
            out,_=process.communicate(json.dumps(row,ensure_ascii=True,separators=(",",":")).encode("ascii"),
                                      timeout=min(self.deadline,VISUAL_DEADLINE if "url" in row else VISUAL_ATTACHMENT_DEADLINE) if row["operation"] in ("reverse_image","visual_search") else self.deadline)
            if process.returncode not in (0,1) or not 1<=len(out)<=MAX_REPLY:
                raise ValueError("operator_protocol")
            result=json.loads(out)
            if not isinstance(result,dict) or not isinstance(result.get("status"),str):
                raise ValueError("operator_protocol")
            if result.get("error") in ("operator_failed","c005_object_missing","worker_runtime_failed","upload_process_remains_guard_retained",
                                       "stale_guard_review","standard_core_changed","network_preflight","profile_upload_cleanup_failed","visual_namespace_mismatch","stale_profile_job","profile_uid_busy"):
                self.latch(result["error"])
                return self.fault_reply()
            self.finish()
            return result
        except (OSError,ValueError,TypeError,RecursionError,sp.SubprocessError) as exc:
            # A killed operator may leave a transient systemd job/guard.
            # Do NOT clear guard or retry; require manual review before reuse.
            self.latch("operator_timeout" if isinstance(exc,sp.TimeoutExpired) else "operator_io" if isinstance(exc,OSError) else "operator_protocol")
            if process is not None and process.poll() is None:
                try:
                    os.killpg(process.pid,signal.SIGKILL)
                except ProcessLookupError:
                    pass
                try:
                    process.communicate(timeout=5)
                except (OSError,sp.SubprocessError):
                    pass
            return self.fault_reply()

