'use strict';
const {create,stored,db}=require('./native.cjs');
const path=require('node:path'),assert=require('node:assert/strict'),{webkit}=require('playwright');
const dir=process.argv[2];
const Timer={schedule(ms,repeat,run){const id=setTimeout(run,ms);return {invalidate(){clearTimeout(id);}};}};
(async()=>{
  const browser=await webkit.launch({executablePath:process.env.WK_PATH});
  try{
    for(const [width,height] of [[390,844],[320,568],[430,932]]){
      const page=await browser.newPage({isMobile:true,hasTouch:true,viewport:{width,height}});
      page.setDefaultTimeout(4500);
      const errors=[];
      page.on('pageerror',e=>errors.push(e.message));
      let close;
      class WebView{
        async loadFile(url){await page.goto(require('node:url').pathToFileURL(path.join(dir,'ios.html')).href);}
        present(fullscreen){assert.equal(fullscreen,true);return new Promise(resolve=>close=resolve);}
        evaluateJavaScript(code){return page.evaluate(code);}
      }
      const job=create([],{Timer,WebView});
      await Promise.race([page.waitForFunction(()=>!!window.ZJStarted),job]);
      for(let i=0;!close&&i<100;i++)await new Promise(r=>setTimeout(r,15));
      assert(close);
      const screenshot=type=>page.screenshot({path:path.join(dir,type+width+'.png')});
      await screenshot('start');
      async function tabs(){
        const stats=await page.evaluate(()=>{
          const tabs=document.querySelector('.ios-tabs');
          return {width:document.documentElement.scrollWidth,buttons:tabs.querySelectorAll('button').length,
            bottom:tabs.getBoundingClientRect().bottom,top:tabs.getBoundingClientRect().top,
            icons:document.querySelectorAll('.inp-top-tools button svg').length};
        });
        assert.equal(stats.buttons,4);assert.equal(stats.icons,6);
        assert.equal(stats.width,width);assert.equal(stats.bottom,height);
        return stats.top;
      }
      const initialTop=await tabs();
      await page.evaluate(()=>window.scrollTo(0,document.documentElement.scrollHeight));
      assert.equal(await tabs(),initialTop);
      for(const [button,id,exit] of [['libraryTab','libraryDialog','[data-close=libraryDialog]'],['phoneTop','phoneDialog','#phoneClose'],['jotTop','jotDialog','#jotClose']]){
        await page.click('#'+button);
        const modal=page.locator('#'+id);
        await modal.waitFor({state:'visible'});
        const rect=await modal.boundingBox();
        await screenshot(id);
        assert(Math.abs(rect.height-height)<1,id+' height');
        assert(Math.abs(rect.width-width)<1,id+' width');
        const overflow=await modal.evaluate(el=>el.scrollWidth-el.clientWidth);
        assert(overflow<=1,id+' horizontal overflow '+overflow);
        await modal.locator(exit).first().click();
        await modal.waitFor({state:'hidden'});
      }
      await page.setViewportSize({width:height,height:width});
      await page.waitForFunction(()=>document.querySelector('.sidebar #libraryTab')&&!document.querySelector('.ios-tabs'));
      await page.setViewportSize({width,height});
      await page.waitForFunction(()=>!!document.querySelector('.ios-tabs'));
      await tabs();
      await page.click('#searchTab');
      await page.waitForFunction(()=>document.activeElement===document.getElementById('query'));
      assert.deepEqual(errors,[]);
      close();await job;await page.close();
      console.log('OK',width,height);
    }
  }finally{await browser.close();}
})().catch(e=>{console.error(String(e.stack).split('\n').map(s=>s.slice(0,190)).slice(-13).join('\n'));process.exit(1);});
