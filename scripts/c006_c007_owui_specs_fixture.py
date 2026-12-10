#!/usr/bin/env python3
"""Actual v0.13.4 schema conversion, isolated from the application DB."""
import ast
import copy
import inspect
import json
from pathlib import Path
import re
import sys
import types
from typing import Any,Callable,get_type_hints
from pydantic import BaseModel,Field,create_model
from langchain_core.utils.function_calling import convert_to_openai_function as convert_pydantic_model_to_openai_function_spec
from build_owui_tool import build

def main():
    src=Path(sys.argv[1])/"backend/open_webui/utils/tools.py"
    tree=ast.parse(src.read_text())
    names={"parse_description","parse_docstring","convert_function_to_pydantic_model","clean_properties","clean_openai_tool_schema","get_functions_from_tool","get_tool_specs"}
    nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names]
    assert len(nodes)==len(names)
    scope=dict(globals())
    exec(compile(ast.Module(body=nodes,type_ignores=[]),"<pinned OWUI schema functions>","exec"),scope)
    code,raw=build()
    mod=types.ModuleType("fixture_owui_tool")
    sys.modules[mod.__name__]=mod
    exec(compile(code,"tethys_search.py","exec"),mod.__dict__)
    specs=scope["get_tool_specs"](mod.Tools())
    assert len(specs)==1 and specs[0]["name"]=="search_web"
    params=specs[0]["parameters"]
    # Same reserved-argument filtering as actual get_tools().
    props={k:v for k,v in params["properties"].items() if not k.startswith("__")}
    assert set(props)=={"operation","profile","query","category","language","market","url","mode","hint","crop","max_results","max_chars","fetch_top","attachment_index","offset","section","refresh","video_scope"}
    assert set(props["operation"]["enum"])==set(mod.OPERATIONS)
    assert set(props["profile"]["enum"])==set(mod.PROFILES)
    assert params["required"]==["operation"]
    assert props["crop"]["type"]=="array"
    from importlib.util import spec_from_file_location,module_from_spec
    s=spec_from_file_location("native_update",Path(__file__).resolve().parents[1]/"deploy/open-webui/native_update.py")
    update=module_from_spec(s);s.loader.exec_module(update)
    assert update.exact_schema(specs)
    assert props["max_results"]["type"]=="integer"
    assert json.loads(raw)[0]["content"]==code
    print(json.dumps({"status":"passed","scope":"actual Open WebUI v0.13.4 pure schema conversion","function_count":1,"model_fields":len(props)}))
if __name__=="__main__":
    main()
