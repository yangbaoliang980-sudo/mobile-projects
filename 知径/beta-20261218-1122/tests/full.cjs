'use strict';
const {create,stored,db}=require('./native.cjs');
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),{webkit}=require('playwright');
const dir=process.argv[2];
const Timer={schedule(ms,repeat,run){let timer=setTimeout(()=>run(),ms);return {invalidate(){clearTimeout(timer);}};}};
(async()=>{
  const browser=await webkit.launch({executablePath:process.env.WK_PATH});
  try{
    stored.set('/page.html',fs.readFileSync(path.join(dir,'ios.html'),'utf8'));
    await create([['新建笔记'],['保存',['手机','保留笔记']],['好'],['退出']]);
    for(let n=0;n<2;n++){
      const page=await browser.newPage({isMobile:true,hasTouch:true,viewport:{width:390,height:844}});
      page.setDefaultTimeout(9000);
      const errors=[];
      page.on('pageerror',e=>errors.push(e.message));
      let close;
      class WebView {
        async loadHTML(text){await page.setContent(text);}
        present(){return new Promise(resolve=>close=resolve);}
        evaluateJavaScript(code){return page.evaluate(code);}
      }
      const DocumentPicker={openFile:async()=>{assert.equal(n,0);return '/page.html';}};
      const queue=[['打开完整版']];
      if(!n)queue.push(['选择知径页面.html']);
      queue.push(['退出']);
      const task=create(queue,{Timer,WebView,DocumentPicker});
      await Promise.race([page.waitForFunction(()=>window.ZJStarted&&document.querySelector('#zjWait').style.display==='none'),task]);
      assert.equal(await page.textContent('#navCount'),String(1+n));
      assert(await page.isVisible('#phoneTop'));
      if(!n){
        await page.click('#jotTop');
        await page.fill('#jotBody','完整版测试');
        await page.click('#jotAppend');
        await page.waitForFunction(()=>document.querySelector('#navCount').textContent==='2');
        assert(stored.get(db).includes('完整版测试'));
        stored.delete('/page.html');
      }
      assert.deepEqual(errors,[]);
      close();await task;await page.close();
    }
    console.log('Full UI WebKit: native → full → saved note → native → cached reopen OK');
  }finally{await browser.close();}
})().catch(e=>{console.error(String(e.stack).split('\n').map(s=>s.slice(0,190)).slice(-10).join('\n'));process.exit(1);});
