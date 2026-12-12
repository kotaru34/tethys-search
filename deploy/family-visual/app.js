"use strict";
const MAX_RESPONSE=262144;
function publicLink(value){
  if(typeof value!=="string"||value.length>4096)return null;
  try{const u=new URL(value);return (u.protocol==="https:"||u.protocol==="http:")&&!u.username&&!u.password?u.href:null;}catch{return null;}
}
function cropValue(values){
  if(!Array.isArray(values)||values.length!==4||values.some(v=>!Number.isInteger(v)||v<0||v>1000)||values[0]>=values[2]||values[1]>=values[3])throw new Error("Choose a nonempty crop within 0–1000.");
  return values;
}
function referenceKey(row,channel){
  const href=publicLink(row.source_url||row.url);
  // One anime can contain several distinct candidate scenes. Keep them.
  if(row.provider==="trace.moe")return JSON.stringify([channel,href,row.anilist_id,row.episode,row.from_seconds,row.to_seconds]);
  return href||channel+":"+String(row.title||"").slice(0,300);
}
function displaySeconds(value){
  if(typeof value!=="number"||!Number.isFinite(value)||value<0||value>86400)return null;
  const secs=Math.floor(value);return Math.floor(secs/60)+":"+String(secs%60).padStart(2,"0");
}
function referenceDetail(row,channel){
  const engines=Array.isArray(row.evidence)?row.evidence.slice(0,4).map(e=>e&&e.provider).filter(v=>typeof v==="string"):[];
  const provider=typeof row.provider==="string"?row.provider:engines.join(", ")||"Provider";
  if(row.provider==="trace.moe"){
    const details=["trace.moe"];
    if(typeof row.episode==="string"||typeof row.episode==="number")details.push("episode "+String(row.episode).slice(0,32));
    const start=displaySeconds(row.from_seconds),end=displaySeconds(row.to_seconds);
    if(start!==null)details.push(start+(end!==null&&end!==start?"–"+end:""));
    if(typeof row.similarity==="number"&&row.similarity>=0&&row.similarity<=1)details.push((row.similarity*100).toFixed(1)+"% provider similarity");
    details.push("unverified");return details.join(" · ");
  }
  if(channel==="contextual_leads"||row.association_quality==="title_only_association")return provider.slice(0,120)+" · title association only · not a verified visual match";
  if(row.association_quality==="image_url_association")return provider.slice(0,120)+" · linked image URL association · unverified";
  return provider.slice(0,120)+" · "+(typeof row.match_type==="string"?row.match_type.slice(0,40):channel==="image_hints"?"hint":"reference")+" · unverified";
}
async function boundedJSON(res){
  if(!res.ok)throw new Error(res.status===429?"Rate limited. Wait before a new search.":"Request unavailable (HTTP "+res.status+").");
  const content=res.headers.get("content-type")||"";
  if(!content.startsWith("application/json")||!res.body)throw new Error("Unexpected response.");
  const length=res.headers.get("content-length");
  if(length!==null&&(!/^\d+$/.test(length)||Number(length)>MAX_RESPONSE))throw new Error("Response too large.");
  const reader=res.body.getReader(),decoder=new TextDecoder("utf-8",{fatal:true});let text="",size=0;
  try{
    while(true){
      const {done,value}=await reader.read();
      if(done)break;
      size+=value.byteLength;
      if(size>MAX_RESPONSE){await reader.cancel();throw new Error("Response too large.");}
      text+=decoder.decode(value,{stream:true});
    }
    text+=decoder.decode();
  }finally{reader.releaseLock();}
  const data=JSON.parse(text);
  if(!data||typeof data.status!=="string")throw new Error("Unexpected response.");
  return data;
}
if(typeof module!=="undefined"&&module.exports)module.exports={publicLink,cropValue,referenceKey,referenceDetail,boundedJSON};
if(typeof document!=="undefined"){
const byId=id=>document.getElementById(id);
const form=byId("visual"), statusLine=byId("status"), list=byId("results"), submit=byId("submit");
const cropInputs=["crop-left","crop-top","crop-right","crop-bottom"].map(byId);
const preview=byId("local-preview"),previewNote=byId("preview-note");
let localBitmap=null,previewGeneration=0;
function sessionId(){return Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,"0")).join("");}
function crop(){return byId("use-crop").checked?cropValue(cropInputs.map(i=>i.valueAsNumber)):null;}
function cropMode(){
  const disabled=byId("mode").value.startsWith("anime_scene:");
  byId("crop-box").disabled=disabled;
  for(const input of cropInputs)input.disabled=disabled||!byId("use-crop").checked;
  if(disabled)byId("use-crop").checked=false;
  drawPreview();
}
function drawPreview(){
  if(!localBitmap)return;
  const ctx=preview.getContext("2d");
  if(!ctx)return;
  const w=preview.width,h=preview.height;ctx.clearRect(0,0,w,h);ctx.drawImage(localBitmap,0,0,w,h);
  try{
    const c=crop();if(!c)return;
    const [x,y,r,b]=[c[0]*w/1000,c[1]*h/1000,c[2]*w/1000,c[3]*h/1000];
    ctx.fillStyle="rgba(0,0,0,.45)";
    ctx.fillRect(0,0,w,y);ctx.fillRect(0,b,w,h-b);ctx.fillRect(0,y,x,b-y);ctx.fillRect(r,y,w-r,b-y);
    ctx.strokeStyle="#9abfff";ctx.lineWidth=2;ctx.strokeRect(x,y,r-x,b-y);
  }catch{/* An invalid crop is reported on submission. */}
}
async function loadPreview(){
  const generation=++previewGeneration;
  if(localBitmap){localBitmap.close();localBitmap=null;}
  preview.hidden=true;
  const file=byId("file").files[0];
  if(!file)return;
  if(!["image/jpeg","image/png","image/webp"].includes(file.type)||file.size<1||file.size>8*1024*1024||typeof createImageBitmap!=="function")return;
  try{
    const bitmap=await createImageBitmap(file,{imageOrientation:"from-image"});
    if(generation!==previewGeneration||bitmap.width*bitmap.height>16000000){bitmap.close();return;}
    const scale=Math.min(1,640/bitmap.width,480/bitmap.height);
    preview.width=Math.max(1,Math.round(bitmap.width*scale));preview.height=Math.max(1,Math.round(bitmap.height*scale));
    localBitmap=bitmap;preview.hidden=false;drawPreview();
    previewNote.textContent="Local preview only. The selected crop is sent to Tethys Search when you submit.";
  }catch{previewNote.textContent="Preview unavailable. The server will validate the selected file.";}
}
byId("file").addEventListener("change",loadPreview);
byId("mode").addEventListener("change",cropMode);
byId("use-crop").addEventListener("change",cropMode);
for(const i of cropInputs)i.addEventListener("input",drawPreview);
cropMode();
async function call(path,session,action,request){
  const res=await fetch(path,{method:"POST",credentials:"same-origin",cache:"no-store",redirect:"error",headers:{"Content-Type":"application/json"},body:JSON.stringify({session,action,request})});
  return boundedJSON(res);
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
  const weakOnly=Array.isArray(result.matches)&&result.matches.length>0&&result.matches.every(row=>row&&row.association_quality==="title_only_association");
  for(const [key,heading] of [["matches",weakOnly?"Contextual page leads (title only)":"Visual matches"],["contextual_leads","Contextual page leads (title only)"],["source_evidence","Source references"],["image_hints","Other unverified hints"]]){
    const rows=document.createElement("ol");
    for(const row of Array.isArray(result[key])?result[key].slice(0,20):[]){
      if(!row||typeof row!=="object")continue;
      const title=typeof row.title==="string"&&row.title?row.title.slice(0,300):"Source reference";
      const href=publicLink(row.source_url||row.url),identity=referenceKey(row,key);
      if(seen.has(identity)||count>=30)continue;
      seen.add(identity);count++;
      const item=document.createElement("li"),label=document.createElement(href?"a":"span");
      label.textContent=title;
      if(href){label.href=href;label.target="_blank";label.rel="noopener noreferrer";label.referrerPolicy="no-referrer";}
      item.append(label);
      const detail=document.createElement("small");detail.textContent=referenceDetail(row,key);
      item.append(detail);rows.append(item);
    }
    if(rows.childElementCount){const title=document.createElement("h2");title.textContent=heading;list.append(title,rows);}
  }
  for(const row of Array.isArray(result.providers)?result.providers.slice(0,3):[]){
    if(!row||typeof row.provider!=="string"||typeof row.status!=="string")continue;
    const note=document.createElement("p");note.className="provider-status";
    note.textContent=row.provider.slice(0,40)+": "+row.status.slice(0,40)+(typeof row.error==="string"?" · "+row.error.slice(0,100):"");
    list.append(note);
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
  let box;
  try{box=mode==="anime_scene"?null:crop();}catch(error){statusLine.textContent=error.message;return;}
  const session=sessionId(),profile="standard";let aid=null;
  submit.disabled=true;statusLine.textContent="Preparing image…";
  try{
    let source;
    if(file){const added=await call("/reverse-image/consent",session,"attachment_add",{profile,mime:file.type,data_b64:await encoded(file)});
      if(added.status!=="ok"||typeof added.attachment_id!=="string"){display(added);return;}
      aid=added.attachment_id;source={attachment_id:aid};
    }else{source={url:rawUrl};}
    const request={profile,...source,mode,providers:[provider],...(box?{crop:box}:{})};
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
}
