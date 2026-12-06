#!/usr/bin/env python3
"""Exercise real systemd readiness attribution and post-stop on a disposable unit."""
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import time

import c004_runtime as rt

def run_fixture():
    assert os.geteuid()==0
    with tempfile.TemporaryDirectory(prefix="c004-notify-") as directory:
        root=Path(directory)
        unit=root.name+".service"
        child=root/"child.py"
        parent=root/"parent.py"
        child.write_text("import os,socket,sys,time\nassert 'NOTIFY_SOCKET' not in os.environ\na=sys.argv[1]; a='\\0'+a[1:] if a.startswith('@') else a\ns=socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM); s.connect(a); s.sendall(('READY=1\\nMAINPID='+str(os.getpid())).encode()); time.sleep(20)\n")
        parent.write_text("import os,sys,time,subprocess,pathlib\nimport c004_runtime as rt\nr=pathlib.Path(sys.argv[1]); addr=rt.take_notify_socket(); assert addr\np=subprocess.Popen([sys.executable,str(r/'child.py'),addr]); time.sleep(3)\n(r/'ready').write_text(str(os.getpid())); rt.notify_ready(addr); time.sleep(60)\n")
        try:
            rt.call("systemd-run","--unit="+unit,"--property=Type=notify","--property=NotifyAccess=main",
                    "--property=TimeoutStartSec=20","--property=ExecStopPost=/usr/bin/touch "+str(root/"stopped"),
                    "--setenv=PYTHONPATH="+str(Path(__file__).resolve().parent),
                    sys.executable,str(parent),str(root),timeout=30)
            assert (root/"ready").is_file(), "child notification accepted before parent"
            assert rt.out("systemctl","show",unit,"-p","MainPID","--value")== (root/"ready").read_text()
            rt.call("systemctl","kill","--kill-whom=main","--signal=SIGKILL",unit)
            deadline=time.monotonic()+15
            while not (root/"stopped").exists() and time.monotonic()<deadline:
                time.sleep(.1)
            assert (root/"stopped").is_file(), "ExecStopPost not invoked after SIGKILL"
            print('{"status":"passed","child_ready_rejected":true,"main_pid_preserved":true,"sigkill_post_stop":true}')
        finally:
            rt.call("systemctl","stop",unit,check=False)
            rt.call("systemctl","reset-failed",unit,check=False)

if __name__=="__main__":
    run_fixture()
