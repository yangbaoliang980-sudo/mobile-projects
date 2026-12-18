'use strict';
const {create,stored,db}=require('./native.cjs');
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),{webkit}=require('playwright');
const dir=process.argv[2];
const Timer={schedule(ms,repeat,run){let timer=setTimeout(()=>run(),ms);return {invalidate(){clearTimeout(timer);}};}};
(async()=>{
  const browser=await webkit.launch({executablePath:process.env.WK_PATH});
  try{
    await create([['好',[],'测试故障'],['退出']],{Timer,WebView:class{async loadHTML(){throw Error('测试故障');}}});
    // A loadHTML promise that never settles must still lead to the working native menu.
    const fastTimer={schedule:(_,repeat,run)=>Timer.schedule(10,repeat,run)};
    await create([['好',[],'超时'],['退出']],{Timer:fastTimer,WebView:class{loadHTML(){return new Promise(()=>{});}}});
    await create([['退出']],{Timer,WebView:class{
      async loadHTML(){}
      present(){return Promise.resolve();}
      evaluateJavaScript(){return new Promise(()=>{});}
    }});
    stored.clear();
    for(let n=-1;n<2;n++){
      if(n===0)await create([['新建笔记'],['保存',['手机','保留笔记']],['好'],['退出']]);
      const page=await browser.newPage({isMobile:true,hasTouch:true,viewport:{width:390,height:844}});
      page.setDefaultTimeout(9000);
      const errors=[];
      page.on('request',r=>{if(/^https?:/.test(r.url()))errors.push('Unexpected request');});
      page.on('pageerror',e=>errors.push(e.message));
      let close;
      class WebView {
        async loadHTML(text){
          assert(text.length<45000);
          await page.setContent(text);
          assert(await page.isVisible('#zjWait'));
          assert(!await page.evaluate(()=>!!window.ZJScriptable));
        }
        present(){return new Promise(resolve=>close=resolve);}
        evaluateJavaScript(code){return page.evaluate(code);}
      }
      const task=create([],{Timer,WebView});
      try{await Promise.race([page.waitForFunction(()=>window.ZJStarted&&document.querySelector('#zjWait').style.display==='none'),task]);}catch(e){console.error(errors,await page.textContent('#zjWait'));throw e;}
      await page.waitForFunction(()=>!!(window.jsQR && window.katex));
      if(!n)await page.screenshot({path:path.join(dir,'home.png')});
      assert.equal(await page.textContent('#navCount'),String(1+n));
      assert(await page.isVisible('#phoneTop'));
      if(!n){
        await page.click('#jotTop');
        await page.fill('#jotBody','完整版测试');
        await page.click('#jotAppend');
        await page.waitForFunction(()=>document.querySelector('#navCount').textContent==='2');
        assert(stored.get(db).includes('完整版测试'));
      }else if(n===1){
        await page.fill('#query','保留笔记');
        await page.click('#searchForm button[type=submit]');
        await page.click('#resultList [data-result]');
        await page.waitForFunction(()=>document.getElementById('markdownBody').textContent.includes('保留笔记'));
      }
      assert.deepEqual(errors,[]);
      close();await task;await page.close();
    }
    console.log('Full UI WebKit: load failure recovery → native → full → saved note → offline reopen OK');
  }finally{await browser.close();}
})().catch(e=>{console.error(String(e.stack).split('\n').map(s=>s.slice(0,190)).slice(-10).join('\n'));process.exit(1);});
