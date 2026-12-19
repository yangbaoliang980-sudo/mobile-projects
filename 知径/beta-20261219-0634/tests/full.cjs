'use strict';
const {create,stored,db}=require('./native.cjs');
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),{webkit}=require('playwright');
const dir=process.argv[2];
const Timer={schedule(ms,repeat,run){let timer=setTimeout(()=>run(),ms);return {invalidate(){clearTimeout(timer);}};}};
(async()=>{
  const browser=await webkit.launch({executablePath:process.env.WK_PATH});
  try{
    const content=fs.readFileSync(path.join(dir,'ios.html'),'utf8');
    const key='/Zhijing-Mobile-v1/view-20261219-0634/index.html';
    let pickerCalls=0,networkCalls=0;
    const DocumentPicker={openFile:()=>{pickerCalls++;throw Error('unexpected file picker');}};
    class Request{ constructor(){networkCalls++;throw Error('unexpected network');} }
    const fastTimer={schedule:(_,repeat,run)=>Timer.schedule(20,repeat,run)};
    const never=()=>new Promise(()=>{});
    const stuck=[['退出',[],'超时']];
    await create(stuck,{Timer:fastTimer,WebView:class{loadFile(){return never();}loadHTML(){return never();}}});
    assert.equal(stored.get(key),content);
    assert(!stored.has(db));
    stored.clear();
    console.log('Offline startup with no prompts, first install, cache repair, warm launch, file API unavailable');
    for(let n=-1;n<3;n++){
      if(n===0){
        await create([['新建笔记'],['保存',['手机','保留笔记']],['好'],['退出']]);
        stored.set(key,'<script>throw new Error("damaged cache")</script>');
      }
      const page=await browser.newPage({isMobile:true,hasTouch:true,viewport:{width:390,height:844}});
      page.setDefaultTimeout(9000);
      const errors=[];
      if(n===2)await page.context().setOffline(true);
      await page.route(/^https?:/i,route=>route.abort());
      page.on('request',r=>{if(/^https?:/.test(r.url()))errors.push('Unexpected request');});
      page.on('pageerror',e=>errors.push(e.message));
      let close;
      class WebView {
        async loadFile(url){
          if(n===2)throw Error('file URL unavailable');
          assert.equal(url,'file://'+key);
          assert.equal(stored.get(key),content);
          await page.goto(require('node:url').pathToFileURL(path.join(dir,'ios.html')).href);
        }
        async loadHTML(text){
          if(n!==2)throw Error('force file fallback');
          assert.equal(text,content);
          await page.setContent(text);
        }
        present(fullscreen){assert.equal(fullscreen,true);return new Promise(resolve=>close=resolve);}
        evaluateJavaScript(code){return page.evaluate(code);}
      }
      const task=create([],{Timer,WebView,Request,DocumentPicker});
      await Promise.race([page.waitForFunction(()=>!!window.ZJStarted),task]);
      await page.waitForFunction(()=>!!(window.jsQR && window.katex));
      for(let i=0;!close&&i<100;i++)await new Promise(r=>setTimeout(r,15));
      assert(close);
      assert.equal(networkCalls+pickerCalls,0);
      if(n===-1)await page.screenshot({path:path.join(dir,'home.png')});
      assert.equal(await page.textContent('#navCount'),String(Math.min(2,1+n)));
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
        // The reading screen should not be obscured by the app tab bar.
        assert(!await page.isVisible('.ios-tabs'));
        const panel=await page.locator('#reader').boundingBox();
        assert(Math.abs(panel.height-844)<1&&Math.abs(panel.width-390)<1);
        await page.screenshot({path:path.join(dir,'reader.png')});
      }
      assert.deepEqual(errors,[]);
      close();await task;await page.close();
    }
    console.log('Full UI WebKit: load failure recovery → native → full → saved note → offline reopen OK');
  }finally{await browser.close();}
})().catch(e=>{console.error(String(e.stack).split('\n').map(s=>s.slice(0,190)).slice(-10).join('\n'));process.exit(1);});
