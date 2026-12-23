const assert = require('node:assert/strict');
const fs = require('node:fs');
const { chromium } = require('playwright');
// Markup matches the pinned Simple theme's home and results form.
const html = `<!doctype html><html class="theme-black"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><style>body{background:#242529;color:#eee;font:16px system-ui;margin:0;min-height:100vh;display:flex;flex-direction:column}#main_index{margin-top:26vh;flex:1}.index{text-align:center}.index .title{min-height:4rem;margin:4rem auto}.index h1{visibility:hidden;font-size:4em}.index #search,.index #search_header{margin:0 auto;display:block;padding:0}#search_view{padding:.5rem 1rem 0}.search_box{width:100%;max-width:48rem;display:inline-flex;white-space:nowrap}#q{width:100%}#clear_search,#send_search{margin:0}footer{text-align:center;padding:1rem}@media(max-width:600px){#search_view:focus-within{position:absolute;top:0;width:100%;height:100%;z-index:2000}}</style><link rel="stylesheet" href="/tethys-search.css"><script defer src="/tethys-search.js"></script></head><body><main id="main_index"><div class="index"><div class="title"><h1>SearXNG</h1></div><form id="search" method="POST" action="/search"><div id="search_header"><div id="search_view"><div class="search_box"><input name="q" id="q"><button id="clear_search" type="reset">×</button><button type="submit" id="send_search">⌕</button><a href="/reverse-image">Search by image</a></div></div></div><input type="hidden" name="category_general" value="1"></form></div></main><footer><a href="/reverse-image">Reverse image search</a></footer></body></html>`;
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROMIUM || undefined,headless:true,args:['--no-sandbox']});
 try{
  const page=await browser.newPage({viewport:{width:1100,height:760}});
  let calls=[],native=[],jpeg;
  page.on('pageerror',e=>{throw e});
  await page.route('https://search.test/**',async route=>{
   const req=route.request(),p=new URL(req.url()).pathname;
   if(p==='/tethys-search.js'||p==='/tethys-search.css')return route.fulfill({contentType:p.endsWith('js')?'application/javascript':'text/css',body:fs.readFileSync('deploy/family-visual/integrated.'+(p.endsWith('js')?'js':'css'))});
   if(p==='/reverse-image/search'||p==='/reverse-image/consent'){
    const row=req.postDataJSON();calls.push(row);
    let response={status:'ok',profile:row.request.profile};
    if(row.action==='attachment_add'||row.action==='image_preview')response.attachment_id='img_'+'a'.repeat(32);
    if(row.action==='image_preview'){response.preview_b64=jpeg;response.ttl_seconds=600;}
    if(row.action.endsWith('_grant'))response.consent_id='grant_'+'b'.repeat(32);
    if(row.action==='execute')response[row.request.operation==='search'?'results':'matches']=[{title:'Test reference',url:'https://example.org/',provider:'yandex_cbir',profile:row.request.profile}];
    return route.fulfill({json:response});
   }
   if(p==='/search'){native.push(req.postData());}
   return route.fulfill({contentType:'text/html',body:html});
  });
  await page.goto('https://search.test/');
  await page.getByRole('button',{name:'Search by image'}).waitFor();
  jpeg=await page.evaluate(()=>{const c=document.createElement('canvas');c.width=320;c.height=200;const x=c.getContext('2d');x.fillStyle='#3876ac';x.fillRect(0,0,320,200);x.fillStyle='#f7a145';x.fillRect(70,50,180,100);return c.toDataURL('image/jpeg').split(',')[1]});
  assert.equal(await page.locator('.search_box a[href="/reverse-image"]').count(),0);
  assert.equal(await page.locator('.title h1').evaluate(e=>getComputedStyle(e).visibility),'visible');
  const box=await page.locator('.search_box').boundingBox();assert(Math.abs(box.x+box.width/2-550)<2);
  assert(await page.locator('summary[aria-label="Search category"]').isVisible());
  await page.screenshot({path:'/tmp/tethys-home.png'});
  await page.getByRole('button',{name:'Search by image'}).click();
  await page.getByRole('dialog').waitFor();
  await page.screenshot({path:'/tmp/tethys-modal.png'});
  await page.getByRole('textbox',{name:'Image URL'}).fill('https://example.org/image.jpg');
  await page.getByRole('button',{name:'Load image URL'}).click();
  await page.getByRole('button',{name:'Attach image'}).waitFor();
  await page.waitForFunction(()=>!document.querySelector('.ts-editor .ts-primary').disabled);
  const crop=await page.locator('.ts-preview-stage').boundingBox();
  await page.mouse.move(crop.x+crop.width*.2,crop.y+crop.height*.2);await page.mouse.down();
  await page.mouse.move(crop.x+crop.width*.8,crop.y+crop.height*.75,{steps:8});await page.mouse.up();
  assert(await page.locator('.ts-selection').isVisible());
  assert.equal(await page.locator('.ts-dialog input[type=number]').count(),0);
  await page.screenshot({path:'/tmp/tethys-crop.png'});
  await page.getByRole('button',{name:'Attach image'}).click();
  await page.locator('#q').fill('monitor');
  await page.locator('#send_search').click();
  await page.getByText('Test reference').waitFor();
  assert.deepEqual(calls.slice(0,3).map(r=>r.action),['image_preview','attachment_grant','execute']);
  assert.equal(calls[2].request.hint,'monitor');
  assert.equal(calls[2].request.attachment_id,calls[1].request.attachment_id);
  assert.equal(calls[0].session,calls[2].session);
  assert.deepEqual(calls[2].request.crop,calls[1].request.crop);
  for(const [actual,expected] of calls[2].request.crop.map((x,i)=>[x,[200,200,800,750][i]]))assert(Math.abs(actual-expected)<10);
  assert.equal(native.length,0);
  await page.getByRole('button',{name:'Remove image'}).click();
  await page.locator('summary[aria-label="Privacy profile"]').click();
  await page.getByRole('button',{name:'Tor',exact:true}).click();
  await page.locator('summary[aria-label="Search engine"]').click();
  await page.getByRole('button',{name:'Bing',exact:true}).click();
  await page.locator('#q').fill('private test');
  await page.locator('#send_search').click();
  await page.getByText('Test reference').waitFor();
  assert.equal(calls.at(-1).request.profile,'tor');
  assert.equal(calls.at(-1).request.engine,'bing');
  assert.equal(native.length,0);
  await page.getByRole('button',{name:'Search by image'}).click();
  await page.locator('input[type=file]').setInputFiles({name:'image.jpg',mimeType:'image/jpeg',buffer:Buffer.from(jpeg,'base64')});
  await page.getByRole('button',{name:'Attach image'}).click();
  await page.locator('#q').fill('fixture');
  await page.locator('#send_search').click();
  await page.getByText('Test reference').waitFor();
  await page.waitForFunction(()=>!document.querySelector('#send_search').disabled);
  assert.deepEqual(calls.slice(-4).map(r=>r.action),['attachment_add','attachment_grant','execute','attachment_remove']);
  assert(calls.slice(-4).every(r=>r.request.profile==='tor'));
  await page.getByRole('button',{name:'Remove image'}).click();
  await page.locator('summary[aria-label="Privacy profile"]').click();
  await page.getByRole('button',{name:'Standard',exact:true}).click();
  await page.locator('summary[aria-label="Search category"]').click();
  await page.getByRole('button',{name:'Images',exact:true}).click();
  await page.locator('#q').fill('image category');
  await Promise.all([page.waitForNavigation(),page.locator('#send_search').click()]);
  assert.match(native[0],/categories=images/);assert.doesNotMatch(native[0],/category_/);
  await page.locator('summary[aria-label="Search engine"]').click();
  await page.getByRole('button',{name:'Google',exact:true}).click();
  await page.locator('#q').fill('native test');
  await Promise.all([page.waitForNavigation(),page.locator('#send_search').click()]);
  assert.match(native[1],/q=native\+test/);assert.match(native[1],/engines=google\+cse/);assert.doesNotMatch(native[1],/category_/);
  await page.setViewportSize({width:390,height:844});
  await page.getByRole('button',{name:'Search by image'}).click();await page.screenshot({path:'/tmp/tethys-mobile.png'});
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
  console.log('PASS native search, URL/file attachments, profile routing, provider selection and mobile layout');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exit(1)});
