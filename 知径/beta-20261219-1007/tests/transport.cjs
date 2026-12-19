'use strict';
// Real mobile UI and MQTT client. The broker is private to this test. No message leaves the process.
const {webkit,chromium}=require('playwright'), assert=require('node:assert/strict');
const path=require('node:path'),fs=require('node:fs'),{Duplex}=require('node:stream');
const dir=process.argv[2],mqtt=require('aedes')();
let packets=[],connections=0;
mqtt.on('publish',(p,c)=>{if(c)assert(p.payload.length<=65536);if(c)packets.push([p.topic,p.payload.toString(),p.retain]);});
async function setup(browser,os){
  const page=await browser.newPage({viewport:{width:390,height:844},isMobile:true,hasTouch:true});
  page.setDefaultTimeout(9500);
  page.on('pageerror',e=>console.error('pageerror',e.message.slice(0,145)));
  page.on('console',e=>{if(e.type()==='error')console.error('page',os,e.text().slice(0,150));});
  await page.routeWebSocket('wss://broker.emqx.io:8084/mqtt',ws=>{});
  await page.routeWebSocket('wss://public.cloud.shiftr.io/',ws=>{
    connections++;
    const stream=new Duplex({read(){},write(d,_,cb){ws.send(d);cb();}});
    stream.on('error',()=>{});
    ws.onMessage(data=>stream.push(Buffer.from(data)));
    ws.onClose(()=>{stream.push(null);stream.destroy();});
    mqtt.handle(stream);
  });
  await page.addInitScript(os=>{
    const doc={id:os,name:os+'.md',content:'### '+os+'\n'+('双向测试'+os+'🧪').repeat(36000),demo:false};
    window.notes=JSON.stringify({library:{format:'zhijing-backup',version:1,documents:[doc],preferences:{}},undo:null});
    let history={};
    if(os==='android')window.ZhijingPeer={addresses:()=>'[]',stop(){},load:()=>JSON.stringify(history),store:s=>{history=JSON.parse(s);return true;}};
    const platform={postMessage(text){
      const {id,method,params}=JSON.parse(text);let value=true;
      if(method==='library.read')value=window.notes;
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
  await page.route('https://zhijing.invalid/**',r=>r.fulfill({contentType:'text/html; charset=utf-8',body:fs.readFileSync(path.join(dir,os+'.html'))}));
  await page.goto('https://zhijing.invalid/');
  await page.waitForFunction(()=>document.getElementById('navCount')?.textContent==='1');
  await page.click(await page.isVisible('#qPhone')?'#qPhone':'#phoneTop');
  assert.equal(await page.inputValue('#phoneMode'),'lan');
  return page;
}
async function count(page,n){await page.waitForFunction(n=>JSON.parse(window.notes).library.documents.length===n,n);}
async function send(from,to,damaged){
  await from.click('#transferMake');
  await from.waitForSelector('#transferSent:visible');
  const code=await from.inputValue('#transferKey'),body=await from.evaluate(()=>window.outbox);
  assert(code.startsWith('ZJF1@')&&!body.includes(code)&&!body.includes('双向测试')&&!body.includes('.md'));
  if(damaged){
    const edited=JSON.parse(body);assert(edited.parts.length>1);edited.parts.reverse();
    await to.evaluate(text=>window.inbox=text,JSON.stringify(edited));
    await to.fill('#receiveKey',code);await to.click('#transferPick');
    await to.waitForFunction(()=>document.querySelector('#phoneMessage').textContent.includes('损坏'));
    await count(to,1);
  }
  await to.evaluate(text=>window.inbox=text,body);
  await to.fill('#receiveKey',code);await to.click('#transferPick');
  await to.waitForSelector('#transferReview:visible');
  await count(to,1);
  await to.click('#transferSave');await count(to,2);
  await to.fill('#receiveKey',code);await to.click('#transferPick');
  await to.waitForFunction(()=>document.querySelector('#phoneMessage').textContent.includes('无需重复'));
}
(async()=>{
  const ca=await chromium.launch({executablePath:process.env.CHROME_PATH||'/usr/bin/chromium',args:['--no-sandbox']});
  const wb=await webkit.launch({executablePath:process.env.WK_PATH});
  let a,b;
  try{
    a=await setup(ca,'android');b=await setup(wb,'ios');
    for(const page of [a,b])await page.selectOption('#phoneMode','file');
    await send(a,b,true);await send(b,a,false);
    assert.equal(connections,0);
    console.log('Offline encrypted roundtrip OK, rejects tamper, no duplicates, no relay');
    for(const page of [a,b]){await page.reload();await page.waitForFunction(()=>document.getElementById('navCount')?.textContent==='1');await page.click(await page.isVisible('#qPhone')?'#qPhone':'#phoneTop');await page.selectOption('#phoneMode','relay');}
    await a.click('#phoneStart');assert.equal(connections,0);
    await a.check('#relayConsent');await a.click('#phoneStart');
    await a.waitForSelector('#phoneShare:visible');
    const code=await a.inputValue('#phoneCode');assert(code.startsWith('ZJR1@'));
    await b.fill('#phoneInput',code);await b.click('#phoneConnect');
    assert.equal(connections,1);
    await b.check('#relayConsent');await b.click('#phoneConnect');
    await a.click('#phoneAccept');
    for(const page of [a,b]){
      await page.waitForSelector('#phoneDone:visible');
      assert.match(await page.textContent('#phoneMessage'),/双向同步完成/);
      await count(page,2);
    }
    assert(packets.length>10);
    assert(!JSON.stringify(packets).includes(code.slice(5)));
    for(const [topic,wire,retain] of packets){
      assert(!retain&&topic.startsWith('zhijing/v1/'));
      assert.deepEqual(Object.keys(JSON.parse(wire)).sort(),['data','nonce']);
    }
    console.log('Isolated MQTT broker: bidirectional, both opt-ins, no Wi-Fi address, no retained messages, encrypted frames',packets.length);
  }catch(e){
    for(const p of [a,b])if(p)console.error((await p.textContent('#phoneMessage')).slice(0,155));
    throw e;
  }finally{await ca.close();await wb.close();mqtt.close();}
})().catch(e=>{console.error(String(e.stack).split('\n').slice(-11).map(l=>l.slice(0,160)).join('\n'));process.exit(1);});
