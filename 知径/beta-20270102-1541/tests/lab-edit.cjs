'use strict';
// Exercise both rendered mobile interfaces with private, in-memory fixtures.
const {webkit,chromium}=require('playwright'), assert=require('node:assert/strict');
const path=require('node:path'),fs=require('node:fs');
const dir=process.argv[2];
async function setup(browser,os,filename=os){
  const page=await browser.newPage({viewport:{width:390,height:844},isMobile:true,hasTouch:true});
  page.setDefaultTimeout(18000);
  page.on('pageerror',e=>console.error('pageerror',e.message.slice(0,145)));
  page.on('console',e=>{if(e.type()==='error')console.error('page',os,e.text().slice(0,150));});

  await page.addInitScript(os=>{
    const doc={id:os,name:os+'.md',content:'### '+os+'\n'+'正式文件\n\n#### 节点\n\n旧文字\n\n### 后续章节\n\n内容',demo:false};
    window.notes=localStorage.getItem('book')||JSON.stringify({library:{format:'zhijing-backup',version:1,documents:[doc],preferences:{}},undo:null});
    let history={};
    if(os==='android')window.ZhijingPeer={addresses:()=>'[]',stop(){},load:()=>JSON.stringify(history),store:s=>{history=JSON.parse(s);return true;}};
    const platform={postMessage(text){
      const {id,method,params}=JSON.parse(text);let value=true;
      if(method==='notes.paste')value=window.clip;
      else if(method==='library.read')value=window.notes;
      else if(method==='library.write'){window.notes=params.content;localStorage.setItem('book',window.notes);}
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
  return page;
}
async function test(browser,os){
  const page=await setup(browser,os);
  try{
    const shot=type=>page.screenshot({path:path.join(dir,os+type+'.png')});
    const checks=await page.evaluate(()=>{
      const core=window.ZhijingPeers;
      const doc={id:'a',name:'test.md',content:'# A\nbody\n'};
      function sync(content){
        const packet=core.packFile([{...doc,id:'b',content}]);
        const r=core.readFile(packet.content,packet.code,[doc]);
        return [r.conflicts,r.next.length];
      }
      return [sync(doc.content),sync('\uFEFF# A\r\nbody'),sync('# A\nother')];
    });
    assert.deepEqual(checks,[[0,1],[0,1],[1,2]]);
    await page.click('#qLookup');await page.fill('#query',os);await page.click('#searchForm button[type=submit]');
    await page.locator('.edit-hit').first().click();
    const src=await page.inputValue('#inpSourceText');
    assert(src.includes('正式文件')&&!src.includes('节点'));
    await page.fill('#inpSourceText',src.replace('正式文件','修改正文'));
    const sample=fs.readFileSync(process.argv[3]||'tests/demo.html','utf8')
    await page.evaluate(t=>window.clip=t,os==='ios'?sample:'```html\n'+sample+'\n```')
    await page.click('#inpPasteAnswer')
    await page.waitForTimeout(200)
    const pasted=await page.inputValue('#inpSourceText')
    console.log(os,pasted.slice(0,60),await page.textContent('#inpEditorStatus'))
    assert(pasted.includes('interactive-html'))
    await page.click('[data-inp-mode="preview"]')
    await page.waitForSelector('#inpPreview #rpr')
    await page.click('#inpPreview #rpback')
    assert((await page.textContent('#inpPreview #rpinfo')).endsWith('5.00V'))
    await page.click('#inpSave');
    await page.waitForFunction(()=>window.notes.includes('修改正文'));
    const doc=await page.evaluate(()=>JSON.parse(window.notes).library.documents[0]);
    assert(doc.content.includes('#### 节点')&&doc.content.includes('### 后续章节'));
    await page.waitForTimeout(300)
    console.log(os,(await page.textContent('#markdownBody')).slice(0,90))
    await page.waitForSelector('#markdownBody #rpr')
    await page.click('#markdownBody #rpback')
    assert((await page.textContent('#markdownBody #rpinfo')).endsWith('5.00V'))
    await page.locator('.zj-edit-here').last().click()
    console.log(os,'inline', (await page.inputValue('#inpSourceText')).slice(0,45))
    console.log(os,'section editing and conflict comparisons passed');
  }catch(e){
    await page.screenshot({path:path.join(dir,os+'-error.png')});
    console.log(os,await page.evaluate(()=>['qFeedback','qError'].map(id=>document.getElementById(id)?.textContent)));
    throw e;
  }
}
(async()=>{
 const a=await chromium.launch({executablePath:'/usr/bin/chromium',args:['--no-sandbox']});
 const b=await webkit.launch({executablePath:process.env.WK_PATH});
 try{for(const r of await Promise.allSettled([test(a,'android'),test(b,'ios')]))if(r.status==='rejected'){console.error(r.reason.stack.slice(0,540));process.exitCode=1;}}
 finally{await a.close();await b.close();}
})().catch(e=>{console.log(String(e).slice(0,160));process.exit(1);});
