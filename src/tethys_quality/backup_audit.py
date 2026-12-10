"""Read-only integrity check and isolated scratch restore of migration state."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat

def need(ok,code):
    if not ok:
        raise ValueError(code)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def private_dir(path,owner):
    s=path.lstat()
    need(stat.S_ISDIR(s.st_mode) and s.st_uid==owner and stat.S_IMODE(s.st_mode)==0o700,"backup_directory")

def private_file(path,owner):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as stream:
        s=os.fstat(stream.fileno())
        need(stat.S_ISREG(s.st_mode) and s.st_uid==owner and stat.S_IMODE(s.st_mode)==0o600 and s.st_size<=1048576,"backup_file")
        data=stream.read(1048577)
    need(len(data)<=1048576,"backup_budget")
    return data

def verify_bundle(root,old,new,*,legacy=False,settings=False,owner=0,expected_pins=None):
    private_dir(root,owner)
    metadata=private_file(root/"metadata.json",owner)
    meta=json.loads(metadata)
    pins=("local_old","local_new") if legacy else ("old","new")
    need(meta[pins[0]]==old and meta[pins[1]]==new,"backup_revision")
    if expected_pins is not None:
        need(all(meta.get(k)==v for k,v in expected_pins.items()),"backup_auxiliary_revision")
    expected={"owner","c005_manifest","receipt","gateway_config","gateway_manifest"} if legacy else {"config","manifest"}|({"settings"} if settings else set())
    hashes=meta["files" if legacy else "hashes"]
    need(set(hashes)==expected,"backup_inventory")
    # A restored bundle must include the manifest that defines how it
    # can be verified; copying payload files alone is not a restore test.
    out={"metadata.json":metadata}
    for name in sorted(expected):
        value=private_file(root/(name+".before"),owner)
        need(sha(value)==hashes[name],"backup_hash")
        out[name+".before"]=value
    if legacy:
        modules=meta["modules"]
        need(isinstance(modules,dict) and 1<=len(modules)<=64 and all(re.fullmatch(r"[a-zA-Z0-9_]+\.py",n) for n in modules),"backup_module_inventory")
        private_dir(root/"modules",owner)
        need({p.name for p in (root/"modules").iterdir()}==set(modules),"backup_module_inventory")
        for name,digest in modules.items():
            value=private_file(root/"modules"/name,owner)
            need(sha(value)==digest,"backup_module_hash")
            out["modules/"+name]=value
    return out

def scratch_restore(root,data,owner=0):
    private_dir(root,owner)
    # Exact restore into a NEW private scratch directory only; never to live
    # service paths or repo. No exported hashes, content, identifiers.
    for rel,value in data.items():
        path=Path(rel)
        need(not path.is_absolute() and ".." not in path.parts and len(path.parts)<=2,"restore_path")
        target=root/path
        if not target.parent.exists():
            target.parent.mkdir(mode=0o700)
        private_dir(target.parent,owner)
        fd=os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,"wb") as stream:
            stream.write(value)
            stream.flush()
            os.fsync(stream.fileno())
        need(private_file(target,owner)==value,"scratch_restore_hash")
    return len(data)

def rehearse_bundle(source,target,old,new,*,legacy=False,settings=False,owner=0,expected_pins=None):
    """Restore a self-contained bundle, then reopen it with the same verifier."""
    options={"legacy":legacy,"settings":settings,"owner":owner,"expected_pins":expected_pins}
    original=verify_bundle(source,old,new,**options)
    count=scratch_restore(target,original,owner)
    restored=verify_bundle(target,old,new,**options)
    need(restored==original,"restored_bundle_mismatch")
    return count
