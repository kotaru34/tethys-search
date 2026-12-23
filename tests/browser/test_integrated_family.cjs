const assert = require('node:assert/strict');
const fs = require('node:fs');
const { chromium } = require('playwright');
// Markup matches the pinned Simple theme's home and results form.
const html = `<!doctype html><html class="theme-black"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><style>body{background:#141414;color:#eee;font:16px system-ui}.index{width:min(640px,95vw);margin:18vh auto}.search_box{display:flex}#q{width:100%}#search_view{width:100%}</style><link rel="stylesheet" href="/tethys-search.css"><script defer src="/tethys-search.js"></script></head><body><main><div class="index"><div class="title"><h1>SearXNG</h1></div><form id="search" method="POST" action="/search"><div id="search_header"><div id="search_view"><div class="search_box"><input name="q" id="q"><button id="clear_search" type="reset">×</button><button type="submit" id="send_search">⌕</button></div></div></div><input type="hidden" name="category_general" value="1"></form></div></main><footer><a href="/reverse-image">Reverse image search</a></footer></body></html>`;
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROMIUM || undefined,headless:true,args:['--no-sandbox']});
 try{
  const page=await browser.newPage({viewport:{width:1100,height:760}});
  let calls=[],native=[];
  page.on('pageerror',e=>{throw e});
  await page.route('https://search.test/**',async route=>{
   const req=route.request(),p=new URL(req.url()).pathname;
   if(p==='/tethys-search.js'||p==='/tethys-search.css')return route.fulfill({contentType:p.endsWith('js')?'application/javascript':'text/css',body:fs.readFileSync('deploy/family-visual/integrated.'+(p.endsWith('js')?'js':'css'))});
   if(p==='/reverse-image/search'||p==='/reverse-image/consent'){
    const row=req.postDataJSON();calls.push(row);
    let response={status:'ok',profile:row.request.profile};
    if(row.action==='attachment_add')response.attachment_id='img_'+'a'.repeat(32);
    if(row.action.endsWith('_grant'))response.consent_id='grant_'+'b'.repeat(32);
    if(row.action==='execute')response[row.request.operation==='search'?'results':'matches']=[{title:'Test reference',url:'https://example.org/',provider:'yandex_cbir',profile:row.request.profile}];
    return route.fulfill({json:response});
   }
   if(p==='/search'){native.push(req.postData());}
   return route.fulfill({contentType:'text/html',body:html});
  });
  await page.goto('https://search.test/');
  await page.getByRole('button',{name:'Search by image'}).waitFor();
  await page.screenshot({path:'/tmp/tethys-home.png'});
  await page.getByRole('button',{name:'Search by image'}).click();
  await page.getByRole('dialog').waitFor();
  await page.screenshot({path:'/tmp/tethys-modal.png'});
  await page.getByRole('textbox',{name:'Image URL'}).fill('https://example.org/image.jpg');
  await page.getByRole('button',{name:'Attach image'}).click();
  await page.locator('#q').fill('monitor');
  await page.locator('#send_search').click();
  await page.getByText('Test reference').waitFor();
  assert.equal(calls[0].action,'url_grant');assert.equal(calls[1].request.hint,'monitor');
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
  await page.locator('input[type=file]').setInputFiles({name:'image.png',mimeType:'image/png',buffer:Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jf2YAAAAASUVORK5CYII=','base64')});
  await page.locator('#q').fill('fixture');
  await page.locator('#send_search').click();
  await page.getByText('Test reference').waitFor();
  await page.waitForFunction(()=>!document.querySelector('#send_search').disabled);
  assert.deepEqual(calls.slice(-4).map(r=>r.action),['attachment_add','attachment_grant','execute','attachment_remove']);
  assert(calls.slice(-4).every(r=>r.request.profile==='tor'));
  await page.getByRole('button',{name:'Remove image'}).click();
  await page.locator('summary[aria-label="Privacy profile"]').click();
  await page.getByRole('button',{name:'Standard',exact:true}).click();
  await page.locator('summary[aria-label="Search engine"]').click();
  await page.getByRole('button',{name:'Google',exact:true}).click();
  await page.locator('#q').fill('native test');
  await Promise.all([page.waitForNavigation(),page.locator('#send_search').click()]);
  assert.match(native[0],/q=native\+test/);assert.match(native[0],/engines=google\+cse/);assert.doesNotMatch(native[0],/category_/);
  await page.setViewportSize({width:390,height:844});
  await page.getByRole('button',{name:'Search by image'}).click();await page.screenshot({path:'/tmp/tethys-mobile.png'});
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
  console.log('PASS native search, URL/file attachments, profile routing, provider selection and mobile layout');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exit(1)});
