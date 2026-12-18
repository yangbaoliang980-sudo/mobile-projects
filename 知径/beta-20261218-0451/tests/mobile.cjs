'use strict';
// Real page logic, Scriptable payload and LAN server. Substitute only the device APIs.
const {chromium,webkit}=require('playwright');
const {spawn}=require('node:child_process');
const {createInterface}=require('node:readline');
const fs=require('node:fs'), os=require('node:os'), path=require('node:path');
const vm=require('node:vm'), assert=require('node:assert/strict');
const {start}=require('../../Windows/src/sync/server.cjs');
const P=require('../../Windows/src/sync/protocol.js');
const build=process.argv[2];
function initial(name,content) {
  return JSON.stringify({library:{format:'zhijing-backup',version:1,documents:[{id:'book-1',name,content,demo:false}],preferences:{}},undo:null});
}
async function load(page,html){
  await page.route('https://zhijing.invalid/**',r=>r.fulfill({contentType:'text/html; charset=utf-8',body:html}));
  await page.goto('https://zhijing.invalid/');
}
async function presentApple(page) {
  const script=JSON.parse(fs.readFileSync(path.join(build,fs.readdirSync(build).find(n=>n.endsWith('.scriptable'))),'utf8')).script;
  const storage=new Map([['/Zhijing-Mobile-v1/notes.json',initial('苹果.md','### 分类\n#### 详情\n'+'🍎'.repeat(93000))]]);
  const fm={
    libraryDirectory:()=>'/',joinPath:path.join,fileExists:p=>storage.has(p),fileSize:p=>Buffer.byteLength(storage.get(p))/1024,
    createDirectory(){},readString:p=>storage.get(p),writeString:(p,s)=>storage.set(p,s),remove:p=>storage.delete(p),
    move:(p,to)=>{storage.set(to,storage.get(p));storage.delete(p);}
  };
  let dismiss,started;
  const loaded=new Promise(r=>started=r);
  class WebView {
    async loadHTML(html){await load(page,html);}
    present(){started();return new Promise(r=>dismiss=r);}
    evaluateJavaScript(code,cb){return page.evaluate(cb?'new Promise(completion=>'+code+')':code);}
  }
  class Request {
    constructor(url){this.url=url;}
    async loadString(){
      const r=await fetch(this.url,{method:this.method,body:this.body,headers:this.headers});
      this.response={statusCode:r.status};
      if(r.status!==200)console.error('HTTP',r.status,new URL(this.url).pathname);
      return r.text();
    }
  }
  const task=vm.runInNewContext('(async()=>{'+script+'\n})()', {FileManager:{local:()=>fm},WebView,Request,Script:{complete(){}}});
  task.catch(e=>console.error(String(e).slice(-300)));
  await Promise.race([task,loaded]);
  return {read:name=>storage.get('/Zhijing-Mobile-v1/'+name+'.json'),end:()=>{dismiss();return task;}};
}
async function main(){
  const temp=fs.mkdtempSync(path.join(os.tmpdir(),'zhijing-mobile-'));
  const server=spawn('java',['-cp',build,'app.zhijing.offline.WireTest'],{stdio:['pipe','pipe','inherit']});
  process.once('exit',()=>server.kill());
  const lines=createInterface({input:server.stdout})[Symbol.asyncIterator]();
  const browser=await chromium.launch({executablePath:process.env.CHROME_PATH||'/usr/bin/chromium',args:['--no-sandbox']});
  const options={viewport:{width:390,height:844},isMobile:true,hasTouch:true};
  const appleBrowser=process.env.ZJ_WEBKIT?await webkit.launch({executablePath:process.env.WK_PATH}):browser;
  const a=await browser.newPage(options), b=await appleBrowser.newPage(options);
  const errors=[];
  for(const page of [a,b]){
    page.setDefaultTimeout(6500);
    page.on('pageerror',e=>{errors.push(e.message);console.error('Page error',e.message.slice(0,150));});
  }
  let apple,relay;
  try{
    const [ip,port]=(await lines.next()).value.split(':');
    await a.exposeFunction('sendBack',answer=>{server.stdin.write(answer+'\n');});
    await a.addInitScript(({ip,port,notes})=>{
      window.notes=notes;
      let history='{}';
      window.ZhijingPeer={addresses:()=>JSON.stringify([ip]),start:()=>+port,
        load:()=>history,store:j=>{history=j;return true;},stop(){},take:()=>window.received,reply:(_,data)=>window.sendBack(data)};
      window.ZhijingPlatform={postMessage(body){
        const {id,method,params}=JSON.parse(body);
        let value=true;
        if (method==='library.read') value=window.notes;
        else if (method==='library.write') window.notes=params.content;
        else if(method==='sync.load') value={};
        queueMicrotask(()=>window.ZhijingMobileShell.deliver(id,{ok:true,value}));
      }};
    },{ip,port,notes:initial('安卓.md','### 菜谱\n#### 茶\n'+ '龙井'.repeat(90000))});
    (async()=>{
      let seq=0;
      for await(const packet of lines){
        assert(!packet.includes('菜谱')&&!packet.includes('详情'));
        await a.evaluate(({packet,id})=>{window.received=packet;return window.zjIncoming(id);},{packet,id:++seq});
      }
    })().catch(e=>errors.push(e.message));
    await load(a,fs.readFileSync(path.join(build,'android.html'),'utf8'));
    apple=await presentApple(b);
    for(const page of [a,b]) await page.waitForFunction(()=>document.querySelector('#navCount')?.textContent==='1');
    for(let round=1;round<=3;round++){
      if(round===3) {
        for (const [page,name] of [[a,'安卓'],[b,'苹果']]) {
          await page.click('#libraryTab');
          const row=page.locator('.library-doc').filter({hasText:name+'.md'});
          if (process.env.ZJ_SCREENSHOTS && name==='苹果') await page.screenshot({path:path.join(build,'library.png')});
          await row.locator('[data-doc-branch]').click();
          await page.selectOption('#branchLevel','3');
          await page.fill('#branchSearch',name==='苹果'?'分类':'菜谱');
          await page.selectOption('#branchMode','group');
          await page.fill('#branchGroup',name+'分组');
          await page.fill('#branchTitle','新分支');
          await page.fill('#branchBody',name+'新增正文');
          await page.click('#branchSave');
          await page.waitForSelector('#branchDialog',{state:'hidden'});
          await page.click('#backToResults');
        }
      }

      if (round===1 && process.env.ZJ_SCREENSHOTS) await a.screenshot({path:path.join(build,'home.png')});
      await a.click('#phoneTop');
      await a.click('#phoneStart');
      await a.waitForSelector('#phoneQr svg');
      const code=await a.inputValue('#phoneCode');
      await b.click('#phoneTop');
      if (round===1) {
        if(process.env.ZJ_SCREENSHOTS) {
          await b.screenshot({path:path.join(build,'apple.png')});
          await a.screenshot({path:path.join(build,'android.png'),mask:[a.locator('#phoneQr'),a.locator('#phoneCode')]});
        }
        assert(await b.isVisible('#phoneScan'));
        const buffer=await a.locator('#phoneQr').screenshot();
        await b.setInputFiles('#phonePhoto',{name:'qr.png',mimeType:'image/png',buffer});
        await b.waitForFunction(()=>document.querySelector('#phoneInput').value.startsWith('ZJM1@'));
        assert((await b.inputValue('#phoneInput'))===code);
        console.log('二维码识别通过');
      } else await b.fill('#phoneInput',code);
      await b.click('#phoneConnect');
      await a.click('#phoneAccept');
      for(const page of [a,b]){
        await page.waitForSelector('#phoneDone:visible');
        const msg=await page.textContent('#phoneMessage');
        assert.match(msg,/双向同步完成/);
        if(round===2)assert.match(msg,/本机新增或更新 0/);
        else assert.match(msg,/本机新增或更新 1/);
        console.log(msg);
        await page.click('#phoneDone');
      }
      for(const saved of [await a.evaluate(()=>window.notes),apple.read('notes')]){
        const {library,undo}=JSON.parse(saved);
        assert.equal(undo.documents.length,round===3?2:1);
        assert.equal(library.documents.length,2);
        if (round===3) for (const name of ['安卓','苹果']) {
          const doc=library.documents.find(d=>d.name===name+'.md');
          assert(doc.content.includes('#### '+name+'分组\n\n##### 新分支\n\n'+name+'新增正文'));
        }
        assert(library.documents.find(d=>d.name==='苹果.md').content.includes('🍎'.repeat(93000)));
        assert(library.documents.find(d=>d.name==='安卓.md').content.includes('龙井'.repeat(90000)));
      }
    }
    await b.click('#jotTop');
    assert.equal(await b.textContent('#jotDestination'),'苹果随记.md');
    await b.fill('#jotHeading','苹果录入的随记');
    await b.fill('#jotBody','苹果传给电脑');
    await b.click('#jotAppend');
    await b.waitForFunction(()=>document.querySelector('#navCount').textContent==='3');
    await b.click('#jotClose');
    relay=await start({directory:path.join(temp,'receiver'),port:0});
    const code=relay.codeFor(ip),pair=P.parsePair(code);
    const item={id:'desk-test',title:'电脑本地随记',timestamp:'2026-11-29 17:20:00 +08:00',body:'电脑传给苹果'};
    async function desktop(){
      const packet=P.seal('desktop',{delivered:[],organized:[],outbox:[item],outboxIds:[item.id]},pair.key);
      const r=await fetch('http://127.0.0.1:'+relay.port+'/v1/desktop',{method:'POST',headers:{'Content-Type':'application/json',Origin:'http://127.0.0.1:'+relay.port},body:JSON.stringify(packet)});
      assert.equal(r.status,200);
      return P.open(await r.json(),'desktop-reply',pair.key,packet.nonce);
    }
    assert.deepEqual((await desktop()).desktopStatuses,[[item.id,P.STATUS.SENT]]);
    await b.click('#lanSyncTop');
    await b.evaluate(code=>{
      document.querySelector('#lanSyncCode').value=code;
      document.querySelector('#lanSyncForm').requestSubmit();
    },code);
    for(let i=0;i<50 && !apple.read('notes').includes(item.body);i++) await new Promise(r=>setTimeout(r,100));
    assert(apple.read('notes').includes(item.body),'Windows note missing on Apple');
    for(let i=0;i<50 && (await desktop()).desktopStatuses[0][1]!==P.STATUS.DELIVERED;i++)await new Promise(r=>setTimeout(r,100));
    assert.deepEqual((await desktop()).desktopStatuses,[[item.id,P.STATUS.DELIVERED]]);
    assert((await desktop()).arrivals.some(e=>e.body==='苹果传给电脑'),'iPhone note missing on Windows');
    console.log('Windows ↔ iPhone 配对、双向随记与回执通过');
    assert.deepEqual(errors,[]);
  }catch(e){
    for(const page of [a,b])console.error(await page.evaluate(()=>['navCount','phoneMessage','lanSyncStatus','lanSyncPairFeedback'].map(k=>document.getElementById(k)?.innerText?.slice(0,160))).catch(()=>null));
    throw e;
  }finally{
    server.kill();
    if(relay)relay.server.close();
    if(apple)await apple.end().catch(()=>{});
    if(appleBrowser!==browser)await appleBrowser.close();
    await browser.close();
    fs.rmSync(temp,{recursive:true,force:true});
  }
}
main().catch(e=>{console.error(String(e.stack).split('\n').map(s=>s.slice(0,220)).slice(-12).join('\n'));process.exit(1);});
