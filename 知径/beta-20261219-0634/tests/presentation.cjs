'use strict';
// Simulate document loss during presentation, after the preflight already passed.
const {webkit}=require('playwright'),{create,stored,db}=require('./native.cjs');
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const out=process.argv[2];
const Timer={schedule(ms,repeat,run){const t=setTimeout(run,ms);return {invalidate(){clearTimeout(t);}};}};
const card=f=>JSON.parse(fs.readFileSync(f,'utf8')).script;
const initial=JSON.stringify({library:{format:'zhijing-backup',version:1,documents:[{id:'note-1',name:'保留.md',content:'### 专用测试\n\n不能覆盖',demo:false}],preferences:{}},undo:null});
async function test(browser,mode){
  stored.clear();stored.set(db,initial);
  const page=await browser.newPage({isMobile:true,viewport:{width:390,height:844},hasTouch:true,offline:true});
  const compat=mode==='compact',old=mode==='old';
  const script=card(old?path.join(__dirname,'../../beta-20261219-0612/知径互传版.scriptable'):path.join(out,compat?'知径兼容启动.scriptable':'知径直开修复版.scriptable'));
  let close,loads=0,show,after,notified=false;
  const opening=new Promise(resolve=>show=resolve);
  async function render(text){
    ++loads;
    if(loads>1)await page.goto('about:blank');
    await page.setContent(text);
  }
  class WebView{
    async loadFile(url){
      if(!old){assert(compat);assert(this.shouldAllowRequest({url}));}
      await render(stored.get(new URL(url).pathname));
    }
    async loadHTML(html){
      assert(this.shouldAllowRequest({url:'about:blank'}));
      assert(!this.shouldAllowRequest({url:'https://other.invalid/'}));
      assert(!this.shouldAllowRequest({url:'file:///tmp/notes.json'}));
      await render(html);
    }
    present(full){
      assert.equal(full,!compat);
      after=(async()=>{
        assert(await page.evaluate(()=>!!window.ZJStarted));
        if(mode==='old'||mode==='reset')await page.goto('about:blank');
        if(mode==='invisible')await page.evaluate(()=>document.body.style.display='none');
        show();
      })();
      return new Promise(resolve=>close=resolve);
    }
    async evaluateJavaScript(code){
      await after;
      if(code.includes('alert('))notified=true;
      return page.evaluate(code);
    }
  }
  const job=create(old?[['退出']]:[],{WebView,Timer},script);
  await Promise.race([job,opening]);
  if(old){
    await page.waitForTimeout(550);
    assert.equal(loads,1);assert(!await page.isVisible('#query'));assert(notified);
  }else{
    await page.waitForFunction(()=>window.ZJStarted&&window.ZJWatch?.painted&&document.getElementById('query')?.offsetWidth>0,null,{timeout:9000});
    assert.equal(loads,compat||mode==='editing'?1:2);
    assert.equal(await page.textContent('#navCount'),'1');
    if(mode==='editing'){
      await page.click('#jotTop');
      await page.fill('#jotBody','这段内容尚未保存');
      await page.evaluate(()=>document.querySelector('.app-shell').style.display='none');
      await page.waitForTimeout(3600);
      assert.equal(await page.inputValue('#jotBody'),'这段内容尚未保存');
      assert.equal(loads,1);
    }
    if(mode==='reset')await page.screenshot({path:path.join(out,'restored.png')});
  }
  close();await job;await page.close();
  assert.equal(stored.get(db),initial);
  console.log(mode,old?'blank reproduced':'passed',loads,'load(s), original library intact');
}
(async()=>{
  const browser=await webkit.launch({executablePath:process.env.WK_PATH});
  try{for(const mode of ['old','reset','invisible','editing','compact'])await test(browser,mode);}
  finally{await browser.close();}
})().catch(e=>{console.error(e.stack.split('\n').map(s=>s.slice(0,160)).slice(0,9).join('\n'));process.exit(1);});
