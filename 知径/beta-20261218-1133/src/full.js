function deadline(promise,ms,stage) {
  let timer;
  const guard=new Promise((resolve,reject)=>{
    timer=Timer.schedule(ms,false,()=>reject(Error(stage+'超时，请点「完成」返回本机菜单。')));
  });
  return Promise.race([promise,guard]).finally(()=>timer.invalidate());
}
function marker(){return fm.joinPath(home,'starting-1133');}
function clearMarker(){if(fm.fileExists(marker()))fm.remove(marker());}

async function fullView(){
  fm.writeString(marker(),'1');
  try{return await showPage();}finally{clearMarker();}
}

async function showPage(){
  const html=bootHTML();
  const web=new WebView();
  await deadline(web.loadHTML(html),12000,'加载离线页');
  let closed=false,buffer='',cancel;
  // Present before waiting for messages. No completion() callbacks while the app is booting.
  const presented=web.present(false).then(()=>{closed=true;if(cancel)cancel('');});
  const quote=s=>JSON.stringify(s).replace(/\u2028/g,'\\u2028').replace(/\u2029/g,'\\u2029');
  const evaluate=async code=>{
    if(closed)return '';
    const dismissed=new Promise(resolve=>{cancel=resolve;});
    try{return await deadline(Promise.race([dismissed,web.evaluateJavaScript(code)]),10000,'连接页面');}
    finally{cancel=null;}
  };
  const token=UUID.string();
  let ready=false,gate='';
  try {
    // Reject navigation and never send saved notes to a new document.
    web.shouldAllowRequest=r=>/^(about:blank(?:#.*)?$|blob:|data:image\/)/.test(String(r.url||''));
    const stamp=await evaluate('window.zjReceive ? (window.ZJSession='+quote(token)+') : ""');
    if(closed)return ready;
    if(stamp!==token)throw Error('当前页面无法运行，请升级 iOS 和 Scriptable。');
    gate='window.ZJSession==='+quote(token)+' && ';
    async function send(parts,extra){
      for(let i=0;i<parts.length&&!closed;i++){
        const result=await evaluate(gate+'window.zjReceive('+quote(parts[i])+','+i+','+parts.length+','+extra+')');
        if(!closed&&result!==true)throw Error('载入离线组件失败：'+result);
      }
    }
    await send(pageParts(),false);
    const start=Date.now();
    while(!closed){
      const raw=await evaluate(gate+'JSON.stringify({ready:!!window.ZJStarted,err:window.ZJError,line:window.ZJScriptable&&window.ZJScriptable.poll()})');
      if(closed)return ready;
      if(!raw)throw Error('本地页面已关闭。');
      const state=JSON.parse(raw);
      if(!state.ready&&state.err)throw Error(state.err);
      if(!ready&&state.ready){
        if(!await evaluate(gate+'window.zjBootDone()'))return false;
        ready=true;
        clearMarker();
        try{await send(optionalParts(),true);}
        catch(e){console.warn('公式和扫码组件未就绪：'+e.message);}
      }
      if(!ready&&Date.now()-start>18000)throw Error('打开笔记库超时。');
      if(!state.line){
        await new Promise(resolve=>Timer.schedule(ready?180:45,false,resolve));
        continue;
      }
      const chunk=JSON.parse(state.line);
      buffer+=chunk.text;
      if(!chunk.last)continue;
      const req=JSON.parse(buffer);
      buffer='';
      if(!Number.isSafeInteger(req.id))continue;
      let reply;
      try{reply={ok:true,value:await dispatch(req)};}
      catch(e){reply={ok:false,error:e.message||'本地操作失败。'};}
      const data=JSON.stringify(reply);
      for(let at=0;at<data.length&&!closed;){
        let end=Math.min(at+96000,data.length);
        if(end<data.length&&/[\ud800-\udbff]/.test(data[end-1]))end--;
        await evaluate(gate+'(window.ZhijingMobileShell.chunk('+req.id+','+quote(data.slice(at,end))+','+(end===data.length)+'),true)');
        at=end;
      }
    }
    return ready;
  }catch(e){
    if(!closed) {
      const why=String(e.message||e).slice(0,140);
      try{await evaluate(gate+'window.zjBootFail && window.zjBootFail('+quote(why)+')');}catch(_){}
      await presented;
      throw Error(why);
    }
  }
}

async function boot(){
  try {
    fm=FileManager.local();
    home=fm.joinPath(fm.libraryDirectory(),'Zhijing-Mobile-v1');
    if(!fm.fileExists(home))fm.createDirectory(home,true);
    // A previous launch was killed before the library could be opened.
    if(fm.fileExists(marker()))clearMarker();
    else if(await fullView())return;
  } catch(e){
    await note('知径 · 完整版未能打开',String(e.message||e).slice(0,200)+'\n可先用本机菜单查看或导出笔记。');
  }
  await main();
}
await boot();
Script.complete();
