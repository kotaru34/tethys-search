"""Trusted application client. No redirect, retry, proxy or model credentials."""
import base64
import http.client
import ipaddress
import json
import re
import ssl
import time
import threading

from tethys_evidence.gateway_wire import unique_pairs,bad_constant

_CLIENT_DEADLINE=threading.local()
MAX_REPLY=256*1024
MAX_INPUT=8*1024*1024
ROLE={"model":("c008-model","/v1/tool",65536,("execute",)),
      "consent":("c008-consent","/v1/consent",12*1024*1024,
                 ("attachment_add","attachment_grant","attachment_remove","url_grant"))}
PRIVATE=tuple(ipaddress.IPv4Network(x) for x in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16"))

class RequestPacer:
    """Small in-process bucket shared by model/attachment calls.
    Existing ingress admits 12 requests/minute with a small burst.
    Not a global scheduler: other processes still receive explicit 429s.
    """
    def __init__(self,clock=time.monotonic,sleep=time.sleep):
        self.clock=clock
        self.sleep=sleep
        self.lock=threading.Lock()
        self.tokens=2.0
        self.last=clock()

    def acquire(self):
        with self.lock:
            now=self.clock()
            self.tokens=min(2.0,self.tokens+max(0.0,now-self.last)/5.1)
            self.last=now
            if self.tokens<1:
                self.sleep((1-self.tokens)*5.1)
                self.last=self.clock()
                self.tokens=0.0
            else:
                self.tokens-=1

class RemoteClient:
    def __init__(self,host,ca_file,role,password,*,pacer=None):
        ip=ipaddress.IPv4Address(host)
        if not any(ip in net for net in PRIVATE) or role not in ROLE:
            raise ValueError("remote_endpoint_denied")
        if not isinstance(password,str) or not re.fullmatch(r"[A-Za-z0-9_-]{32,128}",password):
            raise ValueError("credential_format")
        self.host=str(ip)
        self.role=role
        self.pacer=pacer
        self._authorization="Basic "+base64.b64encode((ROLE[role][0]+":"+password).encode("ascii")).decode("ascii")
        self.context=ssl.create_default_context(cafile=str(ca_file))
        self.context.minimum_version=ssl.TLSVersion.TLSv1_2
        if not self.context.check_hostname or self.context.verify_mode!=ssl.CERT_REQUIRED:
            raise ValueError("tls_verification_required")

    def request(self,user,chat,action,request):
        _,path,limit,actions=ROLE[self.role]
        if action not in actions or not isinstance(request,dict):
            raise ValueError("role_denied")
        for value in (user,chat):
            if not isinstance(value,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}",value):
                raise ValueError("invalid_identity")
        body=json.dumps({"action":action,"user":user,"chat":chat,"request":request},
                        ensure_ascii=True,allow_nan=False,separators=(",",":")).encode("ascii")
        if not 1<=len(body)<=limit:
            raise ValueError("request_budget")
        measure=action=="execute" and request.get("operation")=="quick_lookup"
        began=time.monotonic()
        if self.pacer is not None:
            self.pacer.acquire()
        dispatched=time.monotonic()
        def timing(result):
            if measure:
                result["client_queue_ms"]=round((dispatched-began)*1000)
                result["client_transport_ms"]=round((time.monotonic()-dispatched)*1000)
            return result
        end=min(time.monotonic()+ (15 if action!="execute" else 395),
                getattr(_CLIENT_DEADLINE,"end",float("inf")))
        if end<=time.monotonic():
            return timing({"status":"unavailable","error":"timeout_budget"})
        conn=http.client.HTTPSConnection(self.host,18444,timeout=min(10,end-time.monotonic()),context=self.context)
        try:
            conn.connect()
            conn.sock.settimeout(max(0.001,end-time.monotonic()))
            conn.request("POST",path,body=body,headers={"Authorization":self._authorization,
                         "Content-Type":"application/json","Accept-Encoding":"identity","Connection":"close"})
            tls_sock=conn.sock
            tls_sock.settimeout(max(0.001,end-time.monotonic()))
            response=conn.getresponse()
            if response.status!=200:
                return timing({"status":"rate_limited" if response.status==429 else "blocked" if response.status in (401,403) else "unavailable",
                        "error":"remote_http_status","http_status":response.status})
            headers=response.headers
            for key in ("Content-Type","Content-Length","Transfer-Encoding","Content-Encoding"):
                if len(headers.get_all(key,[]))>1:
                    raise ValueError("ambiguous_response")
            if response.getheader("Content-Type","").lower()!="application/json" or response.getheader("Content-Encoding","identity").lower()!="identity":
                raise ValueError("response_content_type")
            length=response.getheader("Content-Length","")
            if response.getheader("Transfer-Encoding") is not None or not re.fullmatch(r"[0-9]{1,8}",length) or not 1<=int(length)<=MAX_REPLY:
                raise ValueError("response_budget")
            # http.client may detach the socket from the connection on
            # Connection: close; use the response's buffered socket.
            data=bytearray()
            while len(data)<int(length):
                left=end-time.monotonic()
                if left<=0:
                    raise TimeoutError("response_deadline")
                tls_sock.settimeout(left)
                part=response.read1(min(65536,int(length)-len(data)))
                if not part:
                    raise ValueError("short_response")
                data.extend(part)
            result=json.loads(data.decode("utf-8"),object_pairs_hook=unique_pairs,parse_constant=bad_constant)
            if not isinstance(result,dict) or not isinstance(result.get("status"),str):
                raise ValueError("response_schema")
            return timing(result)
        except TimeoutError:
            return timing({"status":"unavailable","error":"remote_timeout"})
        except ssl.SSLError:
            return timing({"status":"unavailable","error":"remote_tls_failed"})
        except (OSError,ValueError,TypeError,AttributeError,RecursionError,http.client.HTTPException):
            return timing({"status":"unavailable","error":"remote_transport_failed"})
        finally:
            conn.close()

    def search_web(self,user,chat,arguments):
        return self.request(user,chat,"execute",arguments)

    def add_attachment(self,user,chat,mime,data,profile="standard"):
        if type(data) is not bytes or not 1<=len(data)<=MAX_INPUT:
            raise ValueError("attachment_size")
        return self.request(user,chat,"attachment_add",{"profile":profile,"mime":mime,
                            "data_b64":base64.b64encode(data).decode("ascii")})

    def grant_visual(self,user,chat,attachment_id,mode,providers,crop=None,profile="standard"):
        request={"profile":profile,"attachment_id":attachment_id,"mode":mode,"providers":providers}
        if crop is not None:
            request["crop"]=crop
        return self.request(user,chat,"attachment_grant",request)

    def grant_url(self,user,chat,url,mode,providers,crop=None,profile="standard"):
        request={"profile":profile,"url":url,"mode":mode,"providers":providers}
        if crop is not None:
            request["crop"]=crop
        return self.request(user,chat,"url_grant",request)

    def remove_attachment(self,user,chat,attachment_id,profile="standard"):
        return self.request(user,chat,"attachment_remove",{"profile":profile,"attachment_id":attachment_id})

