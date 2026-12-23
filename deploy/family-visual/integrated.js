"use strict";
const MAX_RESPONSE=262144;
function publicLink(value){
  if(typeof value!=="string"||value.length>4096)return null;
  try{const u=new URL(value);return (u.protocol==="https:"||u.protocol==="http:")&&!u.username&&!u.password?u.href:null;}catch{return null;}
}
function cropValue(values){
  if(!Array.isArray(values)||values.length!==4||values.some(v=>!Number.isInteger(v)||v<0||v>1000)||values[0]>=values[2]||values[1]>=values[3])throw new Error("Select a nonempty area of the image.");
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
(() => {
  const form=document.querySelector('form#search'), input=form?.querySelector('#q'), box=form?.querySelector('.search_box');
  if(!form || !input || !box || document.querySelector('#tethys-controls')) return;
  const $=(tag,cls,txt)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(txt!==undefined)n.textContent=txt;return n;};
  const icons={
    camera:'<rect x="3" y="6" width="18" height="14" rx="3"/><path d="M8 6l2-3h4l2 3"/><circle cx="12" cy="13" r="3.5"/>',
    globe:'<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a15 15 0 010 18 15 15 0 010-18Z"/>',
    shield:'<path d="M12 3l8 3v6c0 5-4 8-8 9-4-1-8-4-8-9V6l8-3Z"/><path d="m9 12 2 2 4-4"/>',
    tor:'<circle cx="12" cy="12" r="9"/><path d="M12 3v18M12 6a6 6 0 010 12M12 9a3 3 0 010 6"/>',
    layers:'<path d="m3 8 9-5 9 5-9 5-9-5Zm0 5 9 5 9-5M3 17l9 5 9-5"/>',
    chevron:'<path d="m7 10 5 5 5-5"/>',
    close:'<path d="m6 6 12 12M18 6 6 18"/>',
    upload:'<path d="M12 16V4m-5 5 5-5 5 5M4 16v4h16v-4"/>',
    link:'<path d="M10 13a4 4 0 006 0l3-3a4 4 0 00-6-6l-2 2M14 11a4 4 0 00-6 0l-3 3a4 4 0 006 6l2-2"/>',
    image:'<rect x="3" y="3" width="18" height="18" rx="3"/><circle cx="8" cy="8" r="1.5"/><path d="m3 17 5-5 4 4 4-6 5 7"/>',
    video:'<rect x="3" y="5" width="18" height="14" rx="3"/><path d="m10 9 5 3-5 3Z"/>',
    news:'<rect x="4" y="4" width="16" height="16" rx="2"/><path d="M8 8h8M8 12h8M8 16h5"/>',
    code:'<path d="m8 6-6 6 6 6m8-12 6 6-6 6m-2-15-4 18"/>',
    tech:'<rect x="3" y="4" width="18" height="13" rx="2"/><path d="M8 21h8m-4-4v4"/>',
    science:'<path d="M9 3h6m-5 0v7l-6 9a1 1 0 001 2h14a1 1 0 001-2l-6-9V3M8 15h8"/>',
    community:'<circle cx="9" cy="8" r="3"/><path d="M3 20v-3a6 6 0 0112 0v3M16 5a3 3 0 010 6m1 3a5 5 0 014 5"/>',
    package:'<path d="m3 7 9-4 9 4v10l-9 4-9-4V7Zm0 0 9 5 9-5M12 12v9m-4-16 9 5"/>',
    search:'<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 4 4"/>'
  };
  function icon(name){
    if(!icons[name])return $('span','ts-brand ts-brand-'+name,name==='google'?'G':name==='yandex'?'Y':name==='duckduckgo'?'D':name==='bing'?'b':name==='brave'?'B':name==='yahoo'?'Y!':name==='seznam'?'S':name==='iqdb'?'I':name==='trace'?'T':'W');
    const el=$('span','ts-icon');el.innerHTML='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+icons[name]+'</svg>';return el;
  }
  function button(label,cls='ts-button',glyph){
    const b=$('button',cls);b.type='button';b.setAttribute('aria-label',label);
    if(glyph)b.append(icon(glyph));return b;
  }
  function storage(key,value){try{if(value===undefined)return sessionStorage.getItem('tethys.'+key);sessionStorage.setItem('tethys.'+key,value);}catch{}return null;}
  const profiles=[['standard','Standard','globe'],['private','Private','shield'],['tor','Tor','tor']];
  let profile=storage('profile')||'standard';if(!profiles.some(x=>x[0]===profile))profile='standard';
  let engine=storage('engine')||'all', source=null, visualMode='visual_similarity:yandex_cbir',busy=false,objectURL=null;
  const nativeCategories={standard:'general',image:'images',video:'videos',wiki:'wiki',news:'news',git:'repos',tech:'it',science:'science',community:'community',packages:'packages'};
  function nativeCategory(){const el=form.querySelector('button.category_button.selected,button.category.selected,[name^="category_"]:checked,input[type=hidden][name^="category_"]');return el?.name?.slice(9)||'general';}
  let privateCategory=Object.keys(nativeCategories).find(k=>nativeCategories[k]===nativeCategory())||'standard';
  const categories=[['standard','Web','globe'],['image','Images','image'],['video','Videos','video'],['wiki','Wiki','wiki'],['news','News','news'],['git','Code','code'],['tech','IT','tech'],['science','Science','science'],['community','Community','community'],['packages','Packages','package'],['onion','Onion','tor']];
  const standardEngines=[['all','All engines','layers'],['google cse','Google','google'],['duckduckgo','DuckDuckGo','duckduckgo'],['seznam','Seznam','seznam'],['yahoo','Yahoo','yahoo'],['bing','Bing','bing'],['brave','Brave','brave']];
  const restrictedEngines=[['all','All engines','layers'],['duckduckgo','DuckDuckGo','duckduckgo'],['bing','Bing','bing'],['brave','Brave','brave'],['wikipedia','Wikipedia','wiki']];
  const imageEngines=[['all','All engines','layers'],['bing images','Bing Images','bing'],['google cse images','Google Images','google']];
  const visualEngines=[['visual_similarity:yandex_cbir','Yandex','yandex'],['duplicate:yandex_cbir','Yandex · Sources','yandex'],['product:yandex_cbir','Yandex · Products','yandex'],['visual_similarity:iqdb','IQDB','iqdb'],['anime_scene:trace.moe','trace.moe','trace']];
  function chooser(label,options,onChange){
    const root=$('details','ts-select'),summary=$('summary','ts-chip'),list=$('div','ts-options');summary.setAttribute('aria-label',label);root.append(summary,list);
    function set(value,items){
      const chosen=items.find(r=>r[0]===value)||items[0];
      summary.replaceChildren(icon(chosen[2]),$('span','ts-chip-label',chosen[1]),icon('chevron'));
      list.replaceChildren();
      for(const row of items){const b=button(row[1],'ts-option',row[2]);b.append($('span','',row[1]));b.setAttribute('aria-pressed',String(row[0]===chosen[0]));
        b.addEventListener('click',()=>{root.open=false;onChange(row[0]);summary.focus();});list.append(b);}
      return chosen[0];
    }
    root.addEventListener('toggle',()=>{if(root.open)document.querySelectorAll('.ts-select[open]').forEach(x=>{if(x!==root)x.open=false;});});
    set(options[0][0],options);return {root,set,summary};
  }
  const controls=$('div','ts-controls');controls.id='tethys-controls';
  const profilePicker=chooser('Privacy profile',profiles,v=>{if(busy)return;if(source?.url&&v!==profile){releaseSource(source);source=null;clearObjectURL();}profile=v;storage('profile',v);if(privateCategory==='onion'&&v!=='tor')privateCategory='standard';engine='all';storage('engine','all');clearOutput();refresh();});
  const enginePicker=chooser('Search engine',standardEngines,v=>{if(busy)return;if(source)visualMode=v;else{engine=v;storage('engine',v);}refresh();});
  const categoryPicker=chooser('Search category',categories,v=>{if(busy)return;privateCategory=v;engine='all';storage('engine','all');refresh();});
  controls.append(profilePicker.root,enginePicker.root,categoryPicker.root);
  const view=form.querySelector('#search_view')||box.parentElement;box.after(controls);
  // Remove legacy entry points from earlier local UI patches.
  box.querySelectorAll('a,button').forEach(el=>{
    if(el.getAttribute('href')==='/reverse-image'||/^(search by image|reverse image search)$/i.test((el.textContent||el.getAttribute('aria-label')||el.title||'').trim()))el.remove();
  });
  const camera=button('Search by image','ts-camera','camera');camera.title='Search by image';
  const send=box.querySelector('#send_search');box.insertBefore(camera,send||null);
  const pill=$('div','ts-attachment');pill.hidden=true;box.insertBefore(pill,input);
  const remove=button('Remove image','ts-remove','close');
  remove.addEventListener('click',()=>{if(busy)return;releaseSource(source);source=null;clearObjectURL();clearOutput();refresh();input.focus();});
  const output=$('section','ts-output');output.id='tethys-output';output.hidden=true;
  const status=$('div','ts-status');status.setAttribute('role','status');status.setAttribute('aria-live','polite');
  const results=$('div','ts-results');output.append(status,results);form.after(output);
  const nativeResults=document.querySelector('#results'), nativeQuery=input.value;
  function activeEngines(){
    if(source)return visualEngines;
    if(profile==='standard')return privateCategory==='image'?imageEngines: privateCategory==='standard'?standardEngines:[standardEngines[0]];
    if(privateCategory==='standard')return restrictedEngines;
    if(privateCategory==='image')return [['all','All engines','layers'],['bing images','Bing Images','bing'],['wikicommons.images','Wikimedia','wiki']];
    if(privateCategory==='video')return [['all','All engines','layers'],['bing videos','Bing Videos','bing'],['youtube','YouTube','layers'],['sepiasearch','PeerTube','layers']];
    return [standardEngines[0]];
  }
  const hidden=$('input');hidden.type='hidden';hidden.name='engines';hidden.disabled=true;form.append(hidden);
  function clearOutput(){output.hidden=true;results.replaceChildren();status.textContent='';}
  function clearObjectURL(){if(objectURL){URL.revokeObjectURL(objectURL);objectURL=null;}}
  function refresh(){
    profilePicker.set(profile,profiles);
    if(source)visualMode=enginePicker.set(visualMode,activeEngines());else engine=enginePicker.set(engine,activeEngines());
    if(privateCategory==='onion'&&profile!=='tor')privateCategory='standard';
    categoryPicker.set(privateCategory,categories.filter(x=>x[0]!=='onion'||profile==='tor'));
    const custom=Boolean(source)||profile!=='standard';
    // Never submit a restricted query to the Standard native form.
    if(custom){form.removeAttribute('action');}else form.setAttribute('action','/search');
    document.body.classList.toggle('ts-special',custom);document.body.classList.toggle('ts-has-output',!output.hidden);
    categoryPicker.root.hidden=Boolean(source);
    if(nativeResults)nativeResults.hidden=custom||!output.hidden||input.value!==nativeQuery;
    input.placeholder=source?'Add a description (optional)':'Search the web';
    hidden.disabled=custom||engine==='all';hidden.value=engine;
    camera.classList.toggle('is-attached',Boolean(source));camera.setAttribute('aria-pressed',String(Boolean(source)));
    pill.hidden=!source;pill.replaceChildren();
    if(source){
      if(objectURL){const img=$('img','ts-thumb');img.src=objectURL;img.alt='Selected image';pill.append(img);}else pill.append(icon('link'));
      pill.append(remove);
    }
    // Preserve selected native engine when navigating native result pages.
    document.querySelectorAll('#pagination form').forEach(p=>{let e=p.querySelector('input[name=engines]');if(!e){e=$('input');e.type='hidden';e.name='engines';p.append(e);}e.value=engine;e.disabled=custom||engine==='all';});
  }
  // Existing footer entry is redundant once camera control exists.
  document.querySelectorAll('footer a[href="/reverse-image"]').forEach(a=>{if(a.previousSibling?.nodeType===3)a.previousSibling.textContent=a.previousSibling.textContent.replace(/\s*\|\s*$/,'');a.remove();});
  const title=document.querySelector('.index .title');if(title){const h=title.querySelector('h1');if(h){h.replaceChildren($('span','ts-wordmark','tethys'),$('span','ts-wordmark-sub','search'));}}
  const dialog=$('dialog','ts-dialog');dialog.setAttribute('aria-labelledby','ts-dialog-title');
  const dialogHead=$('div','ts-dialog-head'),dt=$('h2','','Search by image');dt.id='ts-dialog-title';
  const close=button('Close','ts-close','close');close.addEventListener('click',()=>dialog.close());
  dialogHead.append(dt,close);
  const drop=$('label','ts-drop');const file=$('input');file.type='file';file.accept='image/jpeg,image/png,image/webp';file.className='ts-file';
  const dropTitle=$('strong','','Drop an image or choose a file');drop.append(icon('upload'),dropTitle,$('small','','JPG, PNG or WebP · up to 8 MB'),file);
  const divider=$('div','ts-separator','or');
  const urlRow=$('div','ts-url-row'),url=$('input','ts-url');url.type='url';url.placeholder='Paste an image URL';url.setAttribute('aria-label','Image URL');url.maxLength=2048;
  const attach=button('Load image URL','ts-primary');attach.textContent='Preview';urlRow.append(icon('link'),url,attach);
  const notice=$('p','ts-notice','Your image is sent to the selected visual provider only when you search.');
  const dialogError=$('p','ts-error');dialogError.setAttribute('role','alert');
  const picker=$('div','ts-source-picker');picker.append(drop,divider,urlRow);
  const editor=$('div','ts-editor');editor.hidden=true;
  const canvas=$('div','ts-preview-canvas'),stage=$('div','ts-preview-stage'),preview=$('img','ts-preview');
  preview.alt='Image to search';preview.draggable=false;
  const selection=$('div','ts-selection');selection.hidden=true;
  for(const corner of ['nw','ne','sw','se']){const handle=$('span','ts-handle ts-'+corner);handle.dataset.corner=corner;selection.append(handle);}
  stage.append(preview,selection);canvas.append(stage);
  const editorTools=$('div','ts-editor-tools'),change=button('Change image','ts-secondary'),reset=button('Use full image','ts-secondary'),confirm=button('Attach image','ts-primary');
  change.textContent='Change image';reset.textContent='Use full image';confirm.textContent='Attach image';
  editorTools.append(change,reset,confirm);
  editor.append(canvas,$('p','ts-crop-help','Drag to select an area, move or resize it. Leave unselected to search the whole image.'),editorTools);
  dialog.append(dialogHead,picker,editor,notice,dialogError);document.body.append(dialog);
  let candidate=null,rect=null,drag=null,loadToken=0;
  function releaseSource(item){
    if(item?.attachmentId)call('/reverse-image/consent',item.session,'attachment_remove',{profile:item.profile,attachment_id:item.attachmentId}).catch(()=>{});
  }
  function discardCandidate(){
    if(candidate&&candidate!==source){releaseSource(candidate);URL.revokeObjectURL(candidate.objectURL);}
    candidate=null;rect=null;drag=null;
  }
  function setRect(value){
    rect=value;selection.hidden=!value;reset.disabled=!value;
    if(value){const [x,y,X,Y]=value;Object.assign(selection.style,{left:x/10+'%',top:y/10+'%',width:(X-x)/10+'%',height:(Y-y)/10+'%'});}
  }
  const clamp=(v,min=0,max=1000)=>Math.max(min,Math.min(max,v));
  function point(e){const r=stage.getBoundingClientRect();return [clamp(Math.round((e.clientX-r.left)*1000/r.width)),clamp(Math.round((e.clientY-r.top)*1000/r.height))];}
  stage.addEventListener('pointerdown',e=>{
    if(!candidate||!preview.complete||e.button!==0)return;e.preventDefault();
    const [x,y]=point(e),corner=e.target.dataset.corner;
    drag={id:e.pointerId,x,y,initial:rect?.slice(),mode:corner|| (rect&&selection.contains(e.target)?'move':'draw')};
    stage.setPointerCapture(e.pointerId);
  });
  stage.addEventListener('pointermove',e=>{
    if(!drag||drag.id!==e.pointerId)return;const [x,y]=point(e),old=drag.initial;
    if(drag.mode==='draw'){setRect([Math.min(x,drag.x),Math.min(y,drag.y),Math.max(x,drag.x),Math.max(y,drag.y)]);return;}
    if(!old)return;
    let [l,t,r,b]=old;
    if(drag.mode==='move'){const dx=clamp(x-drag.x,-l,1000-r),dy=clamp(y-drag.y,-t,1000-b);setRect([l+dx,t+dy,r+dx,b+dy]);return;}
    if(drag.mode.includes('w'))l=clamp(x,0,r-10);else r=clamp(x,l+10,1000);
    if(drag.mode.includes('n'))t=clamp(y,0,b-10);else b=clamp(y,t+10,1000);
    setRect([l,t,r,b]);
  });
  function endDrag(e){if(!drag||drag.id!==e.pointerId)return;if(rect&&(rect[2]-rect[0]<10||rect[3]-rect[1]<10))setRect(drag.initial||null);drag=null;}
  stage.addEventListener('pointerup',endDrag);stage.addEventListener('pointercancel',endDrag);
  reset.addEventListener('click',()=>setRect(null));
  function edit(item){
    discardCandidate();candidate=item;picker.hidden=true;editor.hidden=false;dialog.classList.add('ts-editing');
    confirm.disabled=true;preview.onload=()=>{confirm.disabled=false;};preview.onerror=()=>{dialogError.textContent='Unable to display this image.';confirm.disabled=true;};
    preview.src=item.objectURL;setRect(item.crop||null);
    if(preview.complete&&preview.naturalWidth)confirm.disabled=false;
  }
  function showPicker(){discardCandidate();picker.hidden=false;editor.hidden=true;dialog.classList.remove('ts-editing');dialogError.textContent='';file.value='';}
  change.addEventListener('click',showPicker);
  confirm.addEventListener('click',()=>{
    if(!candidate||confirm.disabled)return;
    if(source&&source!==candidate){releaseSource(source);clearObjectURL();}
    candidate.crop=rect?cropValue(rect):null;source=candidate;objectURL=source.objectURL;candidate=null;
    clearOutput();dialog.close();refresh();input.focus();
  });
  function chooseFile(f){
    if(!f||!['image/jpeg','image/png','image/webp'].includes(f.type)||!f.size||f.size>8*1024*1024){dialogError.textContent='Choose a JPG, PNG or WebP image up to 8 MB.';return;}
    dialogError.textContent='';++loadToken;edit({file:f,objectURL:URL.createObjectURL(f)});
  }
  async function chooseURL(){
    const raw=url.value.trim();try{const u=new URL(raw);if(u.protocol!=='https:'||u.username||u.password||u.search||u.hash)throw new Error();}catch{dialogError.textContent='Enter a direct HTTPS image URL without a query or credentials.';return;}
    const token=++loadToken,selectedProfile=profile,session=sessionID();attach.disabled=true;dialogError.textContent='Loading image through '+selectedProfile+'…';
    try{
      const data=await call('/reverse-image/consent',session,'image_preview',{profile:selectedProfile,url:raw});
      if(data.status!=='ok'||typeof data.attachment_id!=='string'||typeof data.preview_b64!=='string')throw new Error('Image unavailable: '+(data.error||data.status));
      const item={url:raw,profile:selectedProfile,session,attachmentId:data.attachment_id,expiresAt:Date.now()+1000*(data.ttl_seconds||600)};
      if(token!==loadToken||!dialog.open){releaseSource(item);return;}
      item.objectURL=URL.createObjectURL(new Blob([Uint8Array.from(atob(data.preview_b64),c=>c.charCodeAt(0))],{type:'image/jpeg'}));
      dialogError.textContent='';edit(item);
    }catch(error){if(token===loadToken)dialogError.textContent=error.message||'Unable to load image.';}
    finally{attach.disabled=false;}
  }
  camera.addEventListener('click',()=>{if(busy)return;dialogError.textContent='';file.value='';url.value=source?.url||'';dialog.showModal();if(source)edit(source);else showPicker();});
  dialog.addEventListener('close',()=>{++loadToken;discardCandidate();});
  file.addEventListener('change',()=>chooseFile(file.files[0]));
  drop.addEventListener('dragover',e=>{e.preventDefault();drop.classList.add('ts-drag');});drop.addEventListener('dragleave',()=>drop.classList.remove('ts-drag'));drop.addEventListener('drop',e=>{e.preventDefault();drop.classList.remove('ts-drag');chooseFile(e.dataTransfer?.files[0]);});
  attach.addEventListener('click',chooseURL);url.addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();chooseURL();}});
  dialog.addEventListener('click',e=>{if(e.target===dialog)dialog.close();});
  document.addEventListener('click',e=>document.querySelectorAll('.ts-select[open]').forEach(n=>{if(!n.contains(e.target))n.open=false;}));
  document.addEventListener('keydown',e=>{if(e.key==='Escape')document.querySelectorAll('.ts-select[open]').forEach(n=>n.open=false);});
  function sessionID(){return Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,'0')).join('');}
  async function call(path,session,action,request){
    const res=await fetch(path,{method:'POST',credentials:'same-origin',cache:'no-store',redirect:'error',headers:{'Content-Type':'application/json'},body:JSON.stringify({session,action,request})});
    return boundedJSON(res);
  }
  const encoded=f=>new Promise((resolve,reject)=>{const r=new FileReader();r.onerror=()=>reject(new Error('Cannot read image'));r.onload=()=>resolve(String(r.result).split(',',2)[1]);r.readAsDataURL(f);});
  function showMessage(message){output.hidden=false;status.textContent=message;refresh();}
  function display(data,visual){
    results.replaceChildren();let count=0;const seen=new Set();
    const groups=visual?[['matches','Visual matches'],['contextual_leads','Contextual leads (title only)'],['source_evidence','Sources'],['image_hints','Other hints']]:[['results','']];
    for(const [key,heading] of groups){
      const group=$('div','ts-group');if(heading)group.append($('h2','',heading));let groupCount=0;
      for(const row of Array.isArray(data[key])?data[key]:[]){
        if(!row||typeof row!=='object')continue;
        const href=publicLink(row.source_url||row.url),id=referenceKey(row,key);
        if(seen.has(id)||count>=30)continue;seen.add(id);count++;groupCount++;
        const item=$('article','ts-result');const title=$('a','ts-result-title',String(row.title||'Source reference').slice(0,320));
        if(href){title.href=href;title.rel='noopener noreferrer';title.referrerPolicy='no-referrer';title.target='_blank';}
        let domain='';try{domain=new URL(href).hostname;}catch{}
        if(domain)item.append($('div','ts-result-domain',domain));item.append(title);
        if(visual)item.append($('small','ts-result-note',referenceDetail(row,key)));
        else {const snippet=row.content||row.snippet||row.text;if(typeof snippet==='string')item.append($('p','',snippet.slice(0,1000)));if(Array.isArray(row.engines))item.append($('small','ts-result-note',row.engines.join(' · ')));}
        group.append(item);
      }
      if(groupCount)results.append(group);
    }
    const label=profiles.find(r=>r[0]===profile)[1];
    showMessage(label+' · '+(count?count+' '+(visual?'references':'results'):'No results')+(data.status!=='ok'?' · '+data.status:'')+(data.error?' · '+String(data.error).slice(0,120):'')+(data.fault_reason?' ('+String(data.fault_reason).slice(0,100)+')':''));
  }
  async function search(){
    if(busy)return;
    const hint=input.value.trim(),selectedProfile=profile;
    if(!source&&!hint){input.focus();return;}
    busy=true;form.classList.add('ts-busy');input.readOnly=true;if(send)send.disabled=true;results.replaceChildren();showMessage(source?'Searching by image…':'Searching '+profile+'…');
    const session=source?.session||sessionID();let aid=null;
    try{
      if(!source){
        const req={operation:'search',profile:selectedProfile,query:hint,category:privateCategory,max_results:20};
        if(engine!=='all')req.engine=engine;
        display(await call('/reverse-image/search',session,'execute',req),false);return;
      }
      const [mode,provider]=visualMode.split(':');let crop=null;
      if(source.crop&&mode==='anime_scene')throw new Error('trace.moe needs the full image. Open the camera and select Use full image.');
      if(source.crop)crop=cropValue(source.crop);
      let imageSource;
      if(source.file){
        const added=await call('/reverse-image/consent',session,'attachment_add',{profile:selectedProfile,mime:source.file.type,data_b64:await encoded(source.file)});
        if(added.status!=='ok'||typeof added.attachment_id!=='string'){display(added,true);return;}
        aid=added.attachment_id;imageSource={attachment_id:aid};
      }else{if(Date.now()>=source.expiresAt)throw new Error('Image preview expired. Reopen the camera and load the URL again.');imageSource={attachment_id:source.attachmentId};}
      const req={profile:selectedProfile,...imageSource,mode,providers:[provider],...(crop?{crop}:{})};
      const grant=await call('/reverse-image/consent',session,'attachment_grant',req);
      if(grant.status!=='ok'||typeof grant.consent_id!=='string'){display(grant,true);return;}
      display(await call('/reverse-image/search',session,'execute',{operation:'reverse_image',...req,consent_id:grant.consent_id,hint:hint.slice(0,500),max_results:12}),true);
    }catch(error){showMessage(error instanceof Error?error.message:'Search unavailable.');}
    finally{
      if(aid)try{await call('/reverse-image/consent',session,'attachment_remove',{profile:selectedProfile,attachment_id:aid});}catch{}
      busy=false;input.readOnly=false;form.classList.remove('ts-busy');if(send)send.disabled=false;refresh();
    }
  }
  function exactEngine(e){
    if(source||profile!=='standard')return;
    // SearXNG adds category engines to an explicit engine list unless the
    // category fields are omitted. Preserve the selected engine exactly.
    for(const k of Array.from(e.formData.keys()))if(k==='categories'||k.startsWith('category_'))e.formData.delete(k);
    if(engine==='all'){e.formData.delete('engines');e.formData.set('categories',nativeCategories[privateCategory]||'general');}else e.formData.set('engines',engine);
  }
  form.addEventListener('formdata',exactEngine);
  document.querySelectorAll('#pagination form').forEach(p=>p.addEventListener('formdata',exactEngine));
  form.addEventListener('submit',e=>{
    if(source||profile!=='standard'){e.preventDefault();e.stopImmediatePropagation();search();return;}
    // For ordinary searches retain the real SearXNG form and categories.
    clearOutput();refresh();
  },true);
  // Guard native JS shortcuts using form.submit() (which skips submit events).
  const nativeSubmit=HTMLFormElement.prototype.submit;
  form.submit=function(){if(source||profile!=='standard'){search();}else{refresh();nativeSubmit.call(form);}};
  form.addEventListener('change',e=>{if(e.target.name?.startsWith('category_'))refresh();});
  form.querySelector('#categories')?.addEventListener('click',e=>{
    if(source||profile!=='standard'){e.preventDefault();e.stopImmediatePropagation();return;}
    const b=e.target.closest('button[name^=category_]');if(b&&b.name.slice(9)!==nativeCategory()){engine='all';hidden.disabled=true;storage('engine','all');}
  },true);
  form.addEventListener('reset',e=>{if(busy){e.preventDefault();return;}if(source){releaseSource(source);source=null;clearObjectURL();clearOutput();refresh();}});
  // Avoid stale private results being mistaken for results from a new profile.
  refresh();if(location.hash==='#image')camera.click();
})();
