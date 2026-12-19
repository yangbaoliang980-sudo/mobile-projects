'use strict';
const {create,db,stored}=require('./local.cjs'),fs=require('node:fs'),path=require('node:path');
const {webkit}=require('playwright'),assert=require('node:assert/strict');
const dir=process.argv[2];
const body=JSON.parse(fs.readFileSync(path.join(dir,'知径随记新版.scriptable'),'utf8')).script;
const Timer={schedule(ms,repeat,f){let id=setTimeout(f,ms);return {invalidate(){clearTimeout(id);}};}};
async function exercise(browser,mode) {
  const page=await browser.newPage({isMobile:true,hasTouch:true,viewport:{width:390,height:844},offline:true});
  page.setDefaultTimeout(15000);
  let close,calls=0,opened=false;
  class WebView{
    constructor(){if(mode==='disabled')throw Error('disabled');}
    async loadHTML(html){
      calls++;
      if(calls===1)assert(html.includes('id="zj-launch"'));
      else if(calls===2){
        assert(opened);
        assert.equal(html,fs.readFileSync(path.join(dir,'ios.html'),'utf8'));
        if(mode==='lost')html='<body></body>';
      }
      if(calls>1)await page.goto('about:blank');
      await page.setContent(html);
    }
    present(fullscreen){assert(fullscreen);opened=true;return new Promise(resolve=>close=resolve);}
    async evaluateJavaScript(script,callback){
      const value=await page.evaluate(callback?'new Promise(completion=>'+script+')':script);
      if(callback&&mode==='normal'&&JSON.parse(value).ready&&!this.paused){
        this.paused=true;
        await new Promise(resolve=>setTimeout(resolve,7000));
      }
      return value;
    }
  }
  const menu=mode!=='normal';
  const task=create(menu?[['退出']]:[],{Timer,WebView},body);
  if(mode!=='disabled'){
    if(mode==='lost')await Promise.race([task,page.waitForFunction(()=>document.body.innerText.includes('请点左上角的叉进入本机菜单'))]);
    else{
      await Promise.race([task,page.waitForFunction(()=>window.ZJStarted===true)]);
      assert(await page.isVisible('#qPhone'));
      assert(await page.isVisible('#qQuestion'));
      assert.equal(await page.textContent('#navCount'),'1');
      if(mode==='normal'){
        await page.screenshot({path:path.join(dir,'app.png')});
        await page.fill('#qQuestion','新写的随记');
        await page.click('#qSave');
        await page.waitForFunction(()=>document.querySelector('#navCount').textContent==='2');
        assert(stored.get(db).includes('新写的随记'));
      }
    }
    close();
  }
  await task;
  await page.close();
  console.log(mode,menu?'native fallback reached':'full view saved');
}
(async()=>{
  const browser=await webkit.launch({executablePath:process.env.WK_PATH});
  try{
    await create([['新建笔记'],['保存',['原笔记','原来内容']],['好'],['退出']]);
    const original=stored.get(db);
    for(const mode of ['disabled','lost','close','normal']){
      await exercise(browser,mode);
      if(mode!=='normal')assert.equal(stored.get(db),original);
    }
    assert(stored.get(db).includes('原来内容'));
  }finally{await browser.close();}
})().catch(e=>{console.error(e.stack.split('\n').slice(0,9).map(x=>x.slice(0,180)).join('\n'));process.exit(1);});
