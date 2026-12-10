"use strict";
const byId=id=>document.getElementById(id);
const form=byId("visual"), statusLine=byId("status"), list=byId("results"), submit=byId("submit");
function sessionId(){return Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,"0")).join("");}
function publicLink(value){
  try{const u=new URL(value);return (u.protocol==="https:"||u.protocol==="http:")&&!u.username&&!u.password?u.href:null;}catch{return null;}
}
async function call(path,session,action,request){
  const res=await fetch(path,{method:"POST",credentials:"same-origin",cache:"no-store",redirect:"error",headers:{"Content-Type":"application/json"},body:JSON.stringify({session,action,request})});
  if(!res.ok)throw new Error(res.status===429?"Rate limited. Wait before a new search.":"Request unavailable (HTTP "+res.status+").");
  const content=res.headers.get("content-type")||"";
  if(!content.startsWith("application/json"))throw new Error("Unexpected response.");
  const text=await res.text();
  if(text.length>262144)throw new Error("Response too large.");
  const data=JSON.parse(text);
  if(!data||typeof data.status!=="string")throw new Error("Unexpected response.");
  return data;
}
function encoded(file){
  return new Promise((resolve,reject)=>{
    const reader=new FileReader();
    reader.onerror=()=>reject(new Error("Cannot read selected file."));
    reader.onload=()=>resolve(String(reader.result).split(",",2)[1]);
    reader.readAsDataURL(file);
  });
}
function display(result){
  let count=0;const seen=new Set();
  for(const key of ["matches","source_evidence","image_hints"]){
    for(const row of Array.isArray(result[key])?result[key].slice(0,20):[]){
      if(!row||typeof row!=="object")continue;
      const title=typeof row.title==="string"&&row.title?row.title.slice(0,300):"Source reference";
      const href=publicLink(row.source_url||row.url);
      const identity=href||title;
      if(seen.has(identity)||count>=30)continue;
      seen.add(identity);count++;
      const item=document.createElement("li"), label=document.createElement(href?"a":"span");
      label.textContent=title;
      if(href){label.href=href;label.target="_blank";label.rel="noopener noreferrer";label.referrerPolicy="no-referrer";}
      item.append(label);
      const detail=document.createElement("small");
      detail.textContent=String(row.provider||"Provider").slice(0,40)+" · "+String(row.match_type||"reference").slice(0,40)+" · unverified";
      item.append(detail);list.append(item);
    }
  }
  statusLine.textContent="Status: "+result.status+(count?" · "+count+" references":" · No usable reference")+(result.error?" · "+String(result.error).slice(0,120):"");
}
form.addEventListener("submit",async event=>{
  event.preventDefault();if(submit.disabled)return;
  list.replaceChildren();const file=byId("file").files[0],rawUrl=byId("url").value.trim();
  if(Boolean(file)===Boolean(rawUrl)){statusLine.textContent="Choose exactly one image source.";return;}
  if(file&&(!["image/jpeg","image/png","image/webp"].includes(file.type)||file.size<1||file.size>8*1024*1024)){statusLine.textContent="Select a valid image up to 8 MiB.";return;}
  if(rawUrl){try{const u=new URL(rawUrl);if(u.protocol!=="https:"||u.username||u.password||u.search||u.hash)throw new Error();}catch{statusLine.textContent="Use a direct public HTTPS image URL without credentials, query or fragment.";return;}}
  const [mode,provider]=byId("mode").value.split(":");
  const session=sessionId(),profile="standard";let aid=null;
  submit.disabled=true;statusLine.textContent="Preparing image…";
  try{
    let source;
    if(file){const added=await call("/reverse-image/consent",session,"attachment_add",{profile,mime:file.type,data_b64:await encoded(file)});
      if(added.status!=="ok"||typeof added.attachment_id!=="string"){display(added);return;}
      aid=added.attachment_id;source={attachment_id:aid};
    }else{source={url:rawUrl};}
    const request={profile,...source,mode,providers:[provider]};
    const grant=await call("/reverse-image/consent",session,file?"attachment_grant":"url_grant",request);
    if(grant.status!=="ok"||typeof grant.consent_id!=="string"){display(grant);return;}
    statusLine.textContent="Searching "+provider+"…";
    const result=await call("/reverse-image/search",session,"execute",{operation:"reverse_image",...request,consent_id:grant.consent_id,hint:byId("hint").value,max_results:12});
    display(result);
  }catch(error){statusLine.textContent=error instanceof Error?error.message:"Search unavailable.";}
  finally{
    if(aid){try{const removed=await call("/reverse-image/consent",session,"attachment_remove",{profile,attachment_id:aid});if(removed.status!=="ok")throw new Error();}catch{statusLine.textContent+=" · Temporary attachment expires automatically.";}}
    submit.disabled=false;
  }
});
