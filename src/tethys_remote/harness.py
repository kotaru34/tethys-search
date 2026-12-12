"""Small OpenAI-compatible native tool adapter. No UI-specific dependencies."""
from dataclasses import dataclass
import hashlib
import json
from .search_web import TOOL,prepare,error,argument_profile
from .client import MAX_INPUT
from tethys_evidence.gateway_wire import unique_pairs,bad_constant

def identity(kind,value):
    if not isinstance(value,str) or not 1<=len(value)<=512:
        raise ValueError("invalid_context")
    # Stable per-user/per-chat, no real UI identifier in transport envelopes.
    return kind+"_"+hashlib.sha256((kind+"\0"+value).encode("utf-8")).hexdigest()

@dataclass(frozen=True)
class Attachment:
    mime:str
    content:bytes

@dataclass(frozen=True)
class Context:
    user:str
    chat:str
    attachments:tuple=()
    allow_upload:bool=False

    def ids(self):
        return identity("user",self.user),identity("chat",self.chat)

def invoke(client,args,context):
    """Trusted harness supplies current attachments, never a model path."""
    if not isinstance(context,Context):
        return error("missing_context",profile=argument_profile(args))
    try:
        user,chat=context.ids()
        request=prepare(args)
    except (ValueError,TypeError,UnicodeError):
        return error("invalid_request_or_context",profile=argument_profile(args))
    if request["profile"]!="standard" and request["operation"] not in ("search","quick_lookup","fetch","reverse_image"):
        return error("profile_not_admitted","blocked",request["profile"])
    op=request["operation"]
    if op not in ("pdf","reverse_image"):
        return client.execute(request,user=user,chat=chat)
    if op=="reverse_image" and "url" in request:
        return client.execute(request,user=user,chat=chat,allow_upload=context.allow_upload is True)
    if not isinstance(context.attachments,tuple) or len(context.attachments)>16:
        return error("invalid_attachment_context",profile=request["profile"])
    allowed=("application/pdf",) if op=="pdf" else ("image/jpeg","image/png","image/webp")
    matches=[a for a in context.attachments if isinstance(a,Attachment) and a.mime in allowed]
    if len(matches)!=1:
        return error("attachment_required" if not matches else "select_one_attachment","invalid_request" if not matches else "ambiguous",profile=request["profile"])
    a=matches[0]
    if type(a.content) is not bytes or not 1<=len(a.content)<=MAX_INPUT:
        return error("attachment_size",profile=request["profile"])
    return client.execute(request,user=user,chat=chat,attachment=a.content,mime=a.mime,allow_upload=context.allow_upload is True)

def tool_message(client,call,context):
    """Consume one OpenAI tool_call, emit one tool-role message with same ID.
    The chat loop, model and history remain owned by the existing harness.
    """
    if not isinstance(call,dict) or not isinstance(call.get("id"),str) or not 1<=len(call["id"])<=256:
        raise ValueError("invalid_tool_call_id")
    try:
        f=call["function"]
        if call.get("type","function")!="function" or f["name"]!="search_web":
            raise ValueError("invalid_tool_call")
        raw=f["arguments"]
        if not isinstance(raw,str) or len(raw.encode("utf-8"))>65536:
            raise ValueError("invalid_tool_arguments")
        args=json.loads(raw,object_pairs_hook=unique_pairs,parse_constant=bad_constant)
        result=invoke(client,args,context)
    except (ValueError,KeyError,TypeError,UnicodeError,RecursionError):
        result=error("invalid_tool_call")
    return {"role":"tool","tool_call_id":call["id"],"content":json.dumps(result,ensure_ascii=False,allow_nan=False,separators=(",",":"))}
