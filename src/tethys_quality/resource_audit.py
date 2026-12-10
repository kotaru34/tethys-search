"""Bounded aggregate guest resource telemetry; no identifiers or raw logs."""
import os
import shutil
from pathlib import Path

def memory_mib(raw):
    wanted={"MemTotal","MemAvailable","SwapTotal","SwapFree"}
    out={}
    for line in raw.splitlines():
        key,_,value=line.partition(":")
        fields=value.split()
        if key in wanted and len(fields)==2 and fields[0].isdigit() and fields[1]=="kB":
            out[key]=int(fields[0])//1024
    return out

def pressure(raw):
    out={}
    for line in raw.splitlines():
        bits=line.split()
        if not bits or bits[0] not in ("some","full"):
            continue
        row={}
        for field in bits[1:]:
            key,_,value=field.partition("=")
            if key not in ("avg10","avg60","avg300"):
                continue
            try:
                n=float(value)
            except ValueError:
                continue
            if 0<=n<=100:
                row[key]=round(n,2)
        out[bits[0]]=row
    return out

def snapshot():
    return {"memory_mib":memory_mib(Path("/proc/meminfo").read_text()),
            "disk_free_mib":shutil.disk_usage("/").free//(1024*1024),
            "load_average":[round(n,2) for n in os.getloadavg()],
            "logical_cpus":os.cpu_count(),
            "pressure":{k:pressure(Path("/proc/pressure",k).read_text())
                for k in ("cpu","memory","io") if Path("/proc/pressure",k).exists()}}
