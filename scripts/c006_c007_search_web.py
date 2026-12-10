#!/usr/bin/env python3
"""Run the existing search_web API from a trusted harness or operator shell.
No installation, new daemon, sudo, account or additional authentication layer.
"""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from tethys_remote.search_web import SearchWeb
from tethys_remote.client import MAX_INPUT

def read_limited(path,limit):
    with open(path,"rb") as f:
        data=f.read(limit+1)
    if not 1<=len(data)<=limit:
        raise ValueError("input_size")
    return data

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--config",required=True,type=Path,help="JSON host, ca, model_secret and optional consent_secret file paths")
    parser.add_argument("--user",required=True)
    parser.add_argument("--chat",required=True)
    parser.add_argument("--attachment",type=Path,help="attachment selected by harness, not a model JSON path")
    parser.add_argument("--mime")
    parser.add_argument("--allow-upload",action="store_true",help="user/harness permits external visual search upload")
    args=parser.parse_args()
    try:
        config=json.loads(read_limited(args.config,8192))
        if not isinstance(config,dict) or not {"host","ca","model_secret"}<=set(config)<={"host","ca","model_secret","consent_secret"}:
            raise ValueError("invalid_config")
        # Resolve file paths relative to the operator's config directory.
        for key in ("ca","model_secret","consent_secret"):
            if key in config:
                config[key]=str(args.config.parent/Path(config[key]))
        raw=sys.stdin.buffer.read(65537)
        if len(raw)>65536:
            raise ValueError("input_size")
        request=json.loads(raw)
        if not isinstance(request,dict):
            raise ValueError("invalid_request")
        client=SearchWeb.from_files(**config)
        result=client.execute(request,user=args.user,chat=args.chat,
            attachment=read_limited(args.attachment,MAX_INPUT) if args.attachment else None,
            mime=args.mime,allow_upload=args.allow_upload)
    except (OSError,ValueError,TypeError,KeyError,RecursionError):
        result={"status":"invalid_request","error":"client_configuration_or_input"}
    print(json.dumps(result,ensure_ascii=False,allow_nan=False),flush=True)
    return 0 if result.get("status") in ("ok","partial","no_results","insufficient") else 1

if __name__=="__main__":
    sys.exit(main())
