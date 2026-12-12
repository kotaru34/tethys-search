const test=require("node:test");
const assert=require("node:assert/strict");
const {publicLink,cropValue,referenceKey,referenceDetail,boundedJSON}=require("../../deploy/family-visual/app.js");
test("crop is integral, bounded and nonempty",()=>{
  assert.deepEqual(cropValue([0,10,1000,900]),[0,10,1000,900]);
  for(const value of [[0,0,0,1],[0,0,1001,1],[0,0,1.2,1],["0",0,1,1],[0,0,1]])assert.throws(()=>cropValue(value));
});
test("source links never accept active content or credentials",()=>{
  assert.equal(publicLink("https://example.org/ref"),"https://example.org/ref");
  for(const value of ["javascript:alert(1)","data:text/html,test","https://u:p@example.org/","/relative",null])assert.equal(publicLink(value),null);
});
test("separate scenes in same anime retain time and provider similarity",()=>{
  const a={provider:"trace.moe",source_url:"https://anilist.co/anime/1",anilist_id:1,episode:2,from_seconds:65,to_seconds:66,similarity:0.91};
  assert.notEqual(referenceKey(a,"matches"),referenceKey({...a,from_seconds:80},"matches"));
  assert.match(referenceDetail(a,"matches"),/episode 2.*1:05–1:06.*91.0% provider similarity.*unverified/);
  assert.match(referenceDetail({evidence:[{provider:"iqdb"}],match_type:"visual_similarity"},"matches"),/iqdb/);
});
test("bounded response streaming rejects excess body and malformed JSON",async()=>{
  assert.deepEqual(await boundedJSON(new Response('{"status":"ok"}',{headers:{"Content-Type":"application/json"}})),{status:"ok"});
  await assert.rejects(boundedJSON(new Response("x".repeat(262145),{headers:{"Content-Type":"application/json"}})),/too large/);
  await assert.rejects(boundedJSON(new Response('{"status":"ok"}',{headers:{"Content-Type":"application/json","Content-Length":"300000"}})),/too large/);
  await assert.rejects(boundedJSON(new Response("{}",{headers:{"Content-Type":"application/json"}})),/Unexpected response/);
  await assert.rejects(boundedJSON(new Response("",{status:429})),/Rate limited/);
});

test("title-only associations cannot appear as verified visual matches",()=>{
  const row={provider:"yandex_cbir",match_type:"visual_similarity",association_quality:"title_only_association"};
  assert.match(referenceDetail(row,"matches"),/title association only.*not a verified visual match/);
  assert.match(referenceDetail({...row,association_quality:"image_url_association"},"matches"),/linked image URL association.*unverified/);
  assert.match(referenceDetail(row,"contextual_leads"),/title association only/);
});
