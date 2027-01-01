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
    const cards=page.locator('#qList button');
    const add=async(title,body='')=>{
      const n=await cards.count();
      await page.fill('#qQuestion',title);await page.fill('#qAnswer',body);await page.click('#qSave');
      await page.waitForFunction(n=>document.querySelectorAll('#qList button').length===n+1,n);
    };
    await shot('empty');
    await add('如何理解间隔重复？');
    assert.equal(await cards.first().locator('.q-preview').count(),0);
    await add('间隔重复有什么用？','在快忘记时回忆，更能加深印象。');
    await cards.first().click();await page.fill('#qBody','根据遗忘速度安排复习时间。');
    await page.click('#qPolish');
    await page.selectOption('#qParent','0');await page.fill('#qGroup','知识卡片');
    await shot('edit');
    await page.click('#qPolish');
    await page.waitForSelector('#qDetail',{state:'hidden'});
    assert.equal(await cards.first().locator('.q-badge').textContent(),'已润色');
    const text=await page.evaluate(()=>JSON.parse(window.notes).library.documents[0].content);
    assert(text.includes('#### 知识卡片\n\n##### 间隔重复有什么用？')&&text.includes('根据遗忘速度')&&text.indexOf('知识卡片')<text.indexOf('后续章节'));
    await add('间隔重复的旧想法','以前的回答');
    await cards.first().click();await page.click('#qTrash');await page.click('#qYes');
    await page.waitForSelector('#qDetail',{state:'hidden'});
    await page.reload();await page.waitForSelector('#qList button');
    assert.deepEqual(await cards.locator('.q-badge').allTextContents(),['已润色','未润色','已废弃']);
    await shot('cards');
    const sample=await page.evaluate(()=>JSON.parse(window.notes).library.documents.find(d=>d.content.includes('<!-- zhijing-jot:v1')).content);
    fs.writeFileSync(path.join(dir,os+'-sample.md'),sample);
    await page.fill('#qSearch','间隔重复');
    assert.equal(await cards.count(),3);
    await page.click('#qLookup');await page.fill('#query','间隔重复');await page.click('#searchForm button[type=submit]');
    await page.waitForSelector('#resultList .q-badge');
    const badges=await page.locator('#resultList .q-badge').allTextContents();
    assert.equal(badges.at(-1),'已废弃');
    await shot('search');
    for(const [width,height] of [[390,844],[360,315],[320,620],[412,915],[390,844]]){
      await page.setViewportSize({width,height});
      await page.evaluate(()=>window.scrollTo(0,document.body.scrollHeight));
      const dock=page.locator('.ios-tabs');
      await dock.waitFor({state:'visible'});
      const rect=await dock.boundingBox();
      assert(Math.abs(rect.y+rect.height-height)<2,'dock stays at the bottom');
      const ids=await dock.locator('button').evaluateAll(items=>items.map(b=>b.id));
      assert.deepEqual(ids,['searchTab','jotTop','phoneTop','libraryTab']);
      assert(await dock.locator('#jotTop').isVisible());
    }
    await page.click('.ios-tabs #jotTop');
    await page.fill('#qQuestion','回来继续写');
    await page.click('#qLookup');await page.click('.ios-tabs #jotTop');
    assert.equal(await page.inputValue('#qQuestion'),'回来继续写');
    await page.click('#qLookup');
    assert.match(await page.locator('#resultList .q-dates').first().textContent(),/添加 \d{4}-/);
    await page.locator('#resultList .result-title-row').last().locator('[data-notebook-actions]').click();
    assert.equal(await page.textContent('#qLabel'),'已废弃的随记');
    await page.click('#qClose');
    await page.click('#jotTop');await cards.last().click();await page.click('#qTrash');
    await page.waitForSelector('#qDetail',{state:'hidden'});
    assert.equal(await cards.first().locator('.q-badge').textContent(),'未润色');
    await cards.first().click();await page.click('#qPolish');await page.selectOption('#qFile','-1');await page.fill('#qNewName','新笔记');await page.click('#qPolish');
    await page.waitForSelector('#qDetail',{state:'hidden'});
    assert.equal(await cards.first().locator('.q-badge').textContent(),'已润色');
    await page.click('#qLibrary');
    await page.waitForSelector('#libraryDialog:visible');
    assert.match(await page.textContent('#libraryList'),/添加 \d{4}-/);
    console.log(os,'title only, optional answer, grouped append, restore, new file, reload, global search and ordering OK');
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
