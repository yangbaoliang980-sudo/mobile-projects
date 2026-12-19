'use strict';
// Real mobile UI and MQTT client. The broker is private to this test. No message leaves the process.
const {webkit,chromium}=require('playwright'), assert=require('node:assert/strict');
const path=require('node:path'),fs=require('node:fs'),{Duplex}=require('node:stream');
const dir=process.argv[2],mqtt=require('aedes')();
const backup=require('aedes')();
let packets=[],connections=0;
const mode=process.env.TEST_ROUTE||'both';
backup.on('publish',(p,c)=>{if(c){assert(p.payload.length<=65536);packets.push([p.topic,p.payload.toString(),p.retain]);}});
mqtt.on('publish',(p,c)=>{if(c)packets.push([p.topic,p.payload.toString(),p.retain]);});
async function setup(browser,os,filename=os){
  const page=await browser.newPage({viewport:{width:390,height:844},isMobile:true,hasTouch:true});
  page.setDefaultTimeout(20000);
  page.on('pageerror',e=>console.error('pageerror',e.message.slice(0,145)));
  page.on('console',e=>{if(e.type()==='error')console.error('page',os,e.text().slice(0,150));});
  await mockBroker(page,os);
  await page.addInitScript(os=>{
    const doc={id:os,name:os+'.md',content:'### '+os+'\n'+('双向测试'+os+'🧪').repeat(1600),demo:false};
    window.notes=JSON.stringify({library:{format:'zhijing-backup',version:1,documents:[doc],preferences:{}},undo:null});
    let history={};
    if(os==='android')window.ZhijingPeer={addresses:()=>'[]',stop(){},load:()=>JSON.stringify(history),store:s=>{history=JSON.parse(s);return true;}};
    const platform={postMessage(text){
      const {id,method,params}=JSON.parse(text);let value=true;
      if(method==='notes.paste')value=window.clip;
      else if(method==='library.read')value=window.notes;
      else if(method==='library.write')window.notes=params.content;
      else if(method==='sync.load')value={};
      else if(method==='peer.load')value=history;
      else if(method==='peer.save')history=params.value;
      else if(method==='files.export'){window.outbox=params.content;value={cancelled:false};}
      else if(method==='files.pick')value={files:[{name:'transfer.json',content:window.inbox}],errors:[]};
      else if(method==='peer.post')throw Error('unexpected LAN request');
      queueMicrotask(()=>window.ZhijingMobileShell.deliver(id,{ok:true,value}));
    }};
    Object.defineProperty(window,'ZhijingPlatform',{get:()=>platform,set(){}});
  },os);
  await page.route('https://zhijing.invalid/**',r=>r.fulfill({contentType:'text/html; charset=utf-8',body:fs.readFileSync(path.join(dir,filename+'.html'))}));
  await page.goto('https://zhijing.invalid/');
  await page.waitForFunction(()=>document.getElementById('navCount')?.textContent==='1');
  await page.click(await page.isVisible('#qPhone')?'#qPhone':'#phoneTop');
  assert.equal(await page.isChecked('#relayConsent'),false);
  assert.equal(await page.inputValue('#phoneMode'),'lan');
  return page;
}
async function count(page,n){await page.waitForFunction(n=>JSON.parse(window.notes).library.documents.length===n,n);}
async function mockBroker(page,os='ios'){
  for(const url of ['wss://public.cloud.shiftr.io/','wss://broker.emqx.io:8084/mqtt']){
    const alt=url.includes('shiftr');
    const blocked=mode==='neither'||(mode==='split'&&alt===(os==='ios'))||(alt&&mode==='8084')||(!alt&&['443',os].includes(mode));

  let attempts=0;
  await page.routeWebSocket(url,ws=>{
    connections++;attempts++;
    if(blocked||(mode==='flaky'&&os==='ios'&&attempts===1))return;
    const stream=new Duplex({read(){},write(d,_,cb){ws.send(d);cb();}});
    stream.on('error',()=>{});
    ws.onMessage(data=>stream.push(Buffer.from(data)));
    ws.onClose(()=>{stream.push(null);stream.destroy();});
    (alt?backup:mqtt).handle(stream);
  });
  }
}
async function host(page){
  await page.selectOption('#phoneMode','relay');
  await page.check('#relayConsent');
  await page.click('#phoneStart');
  await page.waitForSelector('#phoneQr svg');
  const code=await page.inputValue('#phoneCode');
  assert(code.startsWith('ZJR1@'));
  return code;
}
async function both(page){
  await page.waitForSelector('#phoneDone:visible');
  assert.match(await page.textContent('#phoneMessage'),/双向同步完成/);
  await count(page,2);
  assert.deepEqual(await page.evaluate(()=>JSON.parse(window.notes).library.documents.map(d=>d.name).sort()),['android.md','ios.md']);
}
async function pair(ca,wb,method){
  const a=await setup(ca,'android',method==='legacy'?'old-android':'android');
  const b=await setup(wb,'ios');
  const [from,to]=method==='reverse'?[b,a]:[a,b];
  const before=connections;
  const code=await host(from);
  const issued=connections;
  if(method==='qr'||method==='legacy'){
    await to.setInputFiles('#phonePhoto',{name:'qr.png',mimeType:'image/png',buffer:await from.locator('#phoneQr').screenshot()});
  }else if(method==='paste'){
    await to.evaluate(c=>window.clip=c,code);
    await to.click('#phonePaste');
  }else if(method==='reverse'){
    await to.fill('#phoneInput',code);
  }else{
    await to.selectOption('#phoneMode','relay');
    const lan=await a.evaluate(()=>window.ZhijingPeers.invite('192.168.1.12',18656));
    await to.fill('#phoneInput',lan);
    await to.check('#relayConsent');await to.click('#phoneConnect');
    assert.match(await to.textContent('#phoneMessage'),/ZJM1.*ZJR1/);
    assert.equal(await to.inputValue('#phoneMode'),'relay');
    await to.selectOption('#phoneMode','lan');
    assert((await to.inputValue('#phoneInput'))===lan);
    await to.fill('#phoneInput','ZJR1@short');await to.click('#phoneConnect');
    assert.equal(await to.inputValue('#phoneMode'),'lan');
    await to.evaluate(c=>document.getElementById('phoneInput').value=c,code);
    await to.click('#phoneConnect');
  }
  await to.waitForFunction(()=>document.getElementById('phoneMode').value==='relay');
  assert((await to.inputValue('#phoneInput'))===code);
  assert(!await to.isChecked('#relayConsent'));
  assert(!await to.isVisible('#phoneHost'));
  await to.click('#phoneConnect');assert.equal(connections,issued);
  await to.check('#relayConsent');await to.click('#phoneConnect');
  await from.click('#phoneAccept');
  for(const page of [from,to])await both(page);
  assert(connections>=before+2);
  await a.close();await b.close();
  console.log(method,'two-way transfer passed, explicit relay consent');
}
async function native(ca,wb){
  const a=await setup(ca,'android');
  const code=await host(a),before=connections;
  const {create,stored,db}=require('./local.cjs');
  stored.clear();
  await create([['新建笔记'],['保存',['ios','来自本机菜单']],['好'],['退出']]);
  const join=[['手机互传'],['开始双向同步',[code]]];
  await create([...join,['返回'],['退出']]);
  assert.equal(connections,before);
  const page=await wb.newPage();
  // Register Playwright WebSocket routing in the document before loading the worker.
  await page.route("https://worker.invalid/**",route=>route.fulfill({body:"<html></html>",contentType:"text/html"}));
  await mockBroker(page);
  let shows=0;
  class WebView{
    async loadHTML(html){await page.goto('https://worker.invalid/');await page.setContent(html);}
    async evaluateJavaScript(script,callback){
      if(!callback)return page.evaluate(script);
      return page.evaluate('new Promise(completion=>{'+script+'})');
    }
    present(){shows++;throw Error('unexpected visible WebView');}
  }
  const Timer={schedule(ms,repeat,f){const id=setTimeout(f,ms);return {invalidate(){clearTimeout(id);}};}};
  const job=create([...join,['同意并开始中转'],['好',[],'本机更新 1 份'],['退出']],{WebView,Timer});
  await Promise.race([job,a.click('#phoneAccept')]);
  await job;await both(a);
  assert.equal(shows,0);
  assert.equal(JSON.parse(stored.get(db)).library.documents.length,2);
  assert(connections>=before+1);
  await page.close();await a.close();
  console.log('Native menu relay: cancel, grant, send, receive, no displayed WebView');
}
async function journal(ca,wb){
  const a=await setup(ca,'android'),b=await setup(wb,'ios');
  for(const p of [a,b]){
    await p.click('#phoneClose');
    await p.fill('#qQuestion',p===a?'安卓随记问题':'苹果随记问题');
    if(p===b)await p.fill('#qAnswer','苹果的理解');
    await p.click('#qSave');
    await p.click('#qList button');
    if(p===a){await p.click('#qPolish');await p.click('#qPolish');}
    else{await p.click('#qTrash');await p.click('#qYes');}
    await p.waitForSelector('#qDetail',{state:'hidden'});
  }
  const texts=async p=>p.locator('#qList button').allTextContents();
  const expected=[...(await texts(a)),...(await texts(b))];
  for(const [i,from,to] of [[1,a,b],[2,b,a],[3,a,b]]){
    for(const page of [a,b])await page.click('#qPhone');
    const code=await host(from);
    await to.fill('#phoneInput',code);await to.check('#relayConsent');await to.click('#phoneConnect');
    await from.click('#phoneAccept');
    for(const page of [a,b]){
      await page.waitForSelector('#phoneDone:visible');
      assert.match(await page.textContent('#phoneMessage'),/双向同步完成/);
      if(i===3)assert.match(await page.textContent('#phoneMessage'),/本机新增或更新 0 份，对方 0 份/);
      await page.click('#phoneDone');
      await count(page,4);
      assert.deepEqual((await texts(page)).sort(),expected.slice().sort());
    }
    if(i===1){
      await b.locator('#qList button').last().click();await b.click('#qTrash');
      await b.waitForSelector('#qDetail',{state:'hidden'});
      expected[1]=(await texts(b)).find(s=>s.includes('苹果随记问题'));
      assert.match(expected[1],/未润色/);
    }
  }
  assert(!packets.some(([,body])=>body.includes('苹果的理解')||body.includes('安卓随记问题')));
  await a.close();await b.close();
  console.log('Journal: both directions, three sessions, status, restore, timestamps and deduplication OK');
}
async function split(ca,wb){
  const a=await setup(ca,'android'),b=await setup(wb,'ios');
  const code=await host(a);
  await b.fill('#phoneInput',code);await b.check('#relayConsent');await b.click('#phoneConnect');
  await b.waitForSelector('#phoneConnect:visible',{timeout:30000});
  assert.match(await b.textContent('#phoneMessage'),/8084.*未回应/);
  assert.match(await a.textContent('#phoneMessage'),/443/);
  assert(!await a.isVisible('#phoneAccept'));
  for(const p of [a,b]){await count(p,1);await p.close();}
  console.log('Disjoint routes: no false confirmation, both libraries intact');
}
// Run the installed Scriptable entry with a real about:blank page, WebKit's
// completion callback, and no separate peer.load reply. Only local fixtures.
async function scriptable(ca,wb){
  const {create,stored,db}=require('./local.cjs');
  const script=JSON.parse(fs.readFileSync(path.join(dir,'知径随记新版.scriptable'),'utf8')).script;
  const record='/Zhijing-Mobile-v1/peers.json';
  stored.clear();
  await create([['新建笔记'],['保存',['ios','苹果测试正文']],['好'],['退出']]);
  const a=await setup(ca,'android');
  const b=await wb.newPage({viewport:{width:390,height:844},isMobile:true,hasTouch:true});
  await mockBroker(b);
  b.setDefaultTimeout(32000);
  let close,reads=0;
  class WebView {
    async loadHTML(html){await b.goto('about:blank');await b.setContent(html);}
    present(){return new Promise(resolve=>close=resolve);}
    async evaluateJavaScript(code,callback){
      const value=await b.evaluate(callback?'new Promise(completion=>'+code+')':code);
      if(callback&&value&&JSON.parse(value).line?.includes('peer.load')){
        reads++;
        return JSON.stringify({ready:true,used:true,line:''});
      }
      return value;
    }
  }
  const Timer={schedule(ms,repeat,f){const id=setTimeout(f,ms);return {invalidate(){clearTimeout(id);}};}};
  const task=create([],{WebView,Timer},script);
  try{
    await Promise.race([task,b.waitForFunction(()=>window.ZJStarted)]);
    assert(await b.evaluate(()=>Object.hasOwn(window.ZJScriptable,'peerHistory')));
    assert.equal(connections,0);
    for(const round of [1,2]){
      if(round===2)await a.click('#qPhone');
      await b.click('#qPhone');
      const from=round===1?a:b,to=round===1?b:a;
      const code=await host(from);
      if(round===1){
        await to.setInputFiles('#phonePhoto',{name:'qr.png',mimeType:'image/png',buffer:await from.locator('#phoneQr').screenshot()});
        await to.waitForFunction(()=>document.querySelector('#phoneMode').value==='relay');
      }else await to.fill('#phoneInput',code);
      await to.check('#relayConsent');await to.click('#phoneConnect');
      await from.locator('#phoneAccept').click({timeout:32000});
      for(const p of [a,b]){
        await p.waitForSelector('#phoneDone:visible');
        assert.match(await p.textContent('#phoneMessage'),round===1?/双向同步完成.*本机新增或更新 1 份，对方 1 份/:/本机新增或更新 0 份，对方 0 份/);
        await p.click('#phoneDone');
      }
      const expected=['android.md','ios.md'];
      assert.deepEqual(JSON.parse(stored.get(db)).library.documents.map(d=>d.name).sort(),expected);
      await bothLibrary(a,expected);
      assert.equal(JSON.parse(stored.get(record)).id,await b.evaluate(()=>window.ZJScriptable.peerHistory.id));
    }
    assert.equal(reads,0);
    if(mode==='flaky')assert(connections>8,'should reconnect after both initial iPhone sockets stall');
    console.log('Scriptable WebKit + Android Chromium: QR and reverse pairing, no peer.load, persisted history, no duplicates, route mode',mode);
  }finally{
    if(close)close();
    await task;await a.close();await b.close();
  }
}
async function bothLibrary(p,names){
  assert.deepEqual(await p.evaluate(()=>JSON.parse(window.notes).library.documents.map(d=>d.name).sort()),names);
}
async function retry(wb){
  const b=await setup(wb,'ios');
  const code=await b.evaluate(()=>window.ZhijingPeers.relayInvite());
  await b.fill('#phoneInput',code);
  assert.equal(connections,0);
  await b.check('#relayConsent');await b.click('#phoneConnect');
  await b.waitForSelector('#relayBack:visible');
  await b.click('#relayBack');
  assert((await b.inputValue('#phoneInput'))===code);
  assert(!await b.isChecked('#relayConsent'));
  await b.check('#relayConsent');await b.click('#phoneConnect');
  await b.waitForSelector('#relayBack:visible');
  await b.waitForSelector('#phoneConnect:visible',{timeout:30000});
  assert((await b.inputValue('#phoneInput'))===code);
  assert(!await b.isChecked('#relayConsent'));
  assert.match(await b.textContent('#phoneMessage'),/未连通|超时/);
  await count(b,1);await b.close();
  console.log('Both endpoints stalled, cancellation and timeout restored form and kept library intact');
}
(async()=>{
  const ca=await chromium.launch({executablePath:process.env.CHROME_PATH||'/usr/bin/chromium',args:['--no-sandbox']});
  const wb=await webkit.launch({executablePath:process.env.WK_PATH});
  try{
    for(const method of process.argv.slice(3).length?process.argv.slice(3):['qr','paste','reverse','mismatch','legacy','menu']){
      if(method==='scriptable')await scriptable(ca,wb);else if(method==='journal')await journal(ca,wb);else if(method==='split')await split(ca,wb);else if(method==='retry')await retry(wb);else if(method==='menu')await native(ca,wb);else await pair(ca,wb,method);
    }
    assert(!packets.some(([,body,retain])=>retain||body.includes('ZJR1@')||body.includes('双向测试')));
  }finally{await ca.close();await wb.close();mqtt.close();backup.close();}
})().catch(e=>{console.error(String(e.stack).split('\n').slice(-10).map(line=>line.slice(0,145)).join('\n'));process.exit(1);});
