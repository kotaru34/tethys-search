"""Bounded aggregate guest resource telemetry; no identifiers or raw logs."""
import os
import shutil
import threading
import time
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


def cpu_ticks(raw):
    """Linux aggregate counters; guest/guest_nice already included in user/nice."""
    line=next((line for line in raw.splitlines() if line.startswith("cpu ")), "")
    fields=line.split()[1:9]
    if len(fields)!=8 or not all(v.isdecimal() for v in fields):
        return None
    return tuple(map(int,fields))


def cpu_interval(previous,current):
    if previous is None or current is None or any(b<a for a,b in zip(previous,current)):
        return None
    delta=[b-a for a,b in zip(previous,current)]
    total=sum(delta)
    if total<=0:
        return None
    return {"busy_pct":round(100*(total-delta[3]-delta[4])/total,2),
            "iowait_pct":round(100*delta[4]/total,2),"ticks":total,
            "busy_ticks":total-delta[3]-delta[4],"iowait_ticks":delta[4]}


class ResourceAggregate:
    """Constant-memory aggregate; do not retain individual samples."""
    def __init__(self):
        self.samples=0
        self.previous_cpu=None
        self.cpu_total=self.cpu_busy=self.cpu_iowait=0
        self.cpu_intervals=0
        self.peak_busy=self.peak_iowait=None
        self.minimum={}
        self.maximum={}

    def observe(self,row,ticks):
        self.samples+=1
        for key in ("MemAvailable","SwapFree"):
            value=row.get("memory_mib",{}).get(key)
            if type(value) is int and value>=0:
                self.minimum[key]=min(value,self.minimum.get(key,value))
        value=row.get("disk_free_mib")
        if type(value) is int and value>=0:
            self.minimum["disk_free_mib"]=min(value,self.minimum.get("disk_free_mib",value))
        for resource,levels in row.get("pressure",{}).items():
            for level,values in levels.items():
                value=values.get("avg10")
                if resource in ("cpu","memory","io") and level in ("some","full") and type(value) in (int,float) and 0<=value<=100:
                    key=resource+"_"+level+"_avg10_pct"
                    self.maximum[key]=max(value,self.maximum.get(key,value))
        interval=cpu_interval(self.previous_cpu,ticks)
        self.previous_cpu=ticks
        if interval is not None:
            self.cpu_intervals+=1
            self.cpu_total+=interval["ticks"]
            self.cpu_busy+=interval["busy_ticks"]
            self.cpu_iowait+=interval["iowait_ticks"]
            busy,wait=interval["busy_pct"],interval["iowait_pct"]
            self.peak_busy=max(busy,self.peak_busy if self.peak_busy is not None else busy)
            self.peak_iowait=max(wait,self.peak_iowait if self.peak_iowait is not None else wait)

    def report(self):
        cpu={"intervals":self.cpu_intervals}
        if self.cpu_total:
            cpu.update(mean_busy_pct=round(100*self.cpu_busy/self.cpu_total,2),
                       mean_iowait_pct=round(100*self.cpu_iowait/self.cpu_total,2),
                       peak_sample_busy_pct=self.peak_busy,peak_sample_iowait_pct=self.peak_iowait)
        return {"samples":self.samples,"minimum_mib":dict(self.minimum),
                "metrics_observed":{"memory_available":"MemAvailable" in self.minimum,"swap_free":"SwapFree" in self.minimum,
                                    "disk_free":"disk_free_mib" in self.minimum,"cpu_intervals":self.cpu_intervals>0,
                                    "psi":bool(self.maximum)},
                "maximum_pressure_avg10_pct":dict(self.maximum),"cpu":cpu}


class ResourceSampler:
    """One bounded local sampling thread during a synchronous acceptance call."""
    def __init__(self,interval=0.5,max_samples=800,*,reader=snapshot,tick_reader=None):
        if not 0.1<=interval<=10 or type(max_samples) is not int or not 2<=max_samples<=1000:
            raise ValueError("sampling_budget")
        self.interval=interval
        self.max_samples=max_samples
        self.reader=reader
        self.tick_reader=tick_reader or (lambda:cpu_ticks(Path("/proc/stat").read_text()))
        self.aggregate=ResourceAggregate()
        self.stop=threading.Event()
        self.failures=0
        self.capped=False
        self.thread=None
        self.started=None
        self.result=None

    def _sample(self):
        try:
            self.aggregate.observe(self.reader(),self.tick_reader())
        except (OSError,ValueError,TypeError):
            self.failures+=1

    def _run(self):
        # Reserve one sample for the final synchronous observation.
        for _ in range(self.max_samples-2):
            if self.stop.wait(self.interval):
                return
            self._sample()
        # The two-sample configuration is intentionally initial/final only.
        self.capped=self.max_samples>2 and not self.stop.is_set()

    def __enter__(self):
        if self.thread is not None:
            raise RuntimeError("sampler_reuse")
        self.started=time.monotonic()
        self._sample()
        self.thread=threading.Thread(target=self._run,name="tethys-resource-sampler",daemon=True)
        self.thread.start()
        return self

    def __exit__(self,*_):
        self.stop.set()
        self.thread.join(timeout=3)
        if self.thread.is_alive():
            # Never race a still-running reader or report partial data as complete.
            self.result={"complete":False,"error":"sampler_join_timeout"}
            return
        self._sample()
        self.result=self.aggregate.report()|{"complete":self.failures==0 and not self.capped and self.aggregate.samples>=2,
            "failed_samples":self.failures,"sample_cap_reached":self.capped,
            "interval_ms":round(self.interval*1000),"elapsed_ms":round((time.monotonic()-self.started)*1000),
            "scope":"sampled_guest_aggregate_not_per_service_or_instantaneous_peak"}
