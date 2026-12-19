function bounded(promise,delay,stage){
  let timer;
  const timeout=new Promise((_,reject)=>{
    timer=Timer.schedule(delay,false,()=>reject(Error(stage+'超时。仍可用本机首页检索、保存和同步。')));
  });
  return Promise.race([promise,timeout]).finally(()=>timer.invalidate());
}

async function verifiedPage(){
  // Isolate WebView's read directory from the notes database and credentials.
  const folder=fm.joinPath(home,'view-__BUILD__');
  const path=fm.joinPath(folder,'index.html');
  const valid=text=>text&&digest(text)==='__HASH__';
  if(!fm.fileExists(path)||!valid(fm.readString(path))){
    const prompt=await ask('首次打开安卓风格界面','从解压后的安装包选「知径界面.html」，或从 GitHub 下载界面。只需一次，不会上传笔记。',['选择知径界面.html','从 GitHub 获取']);
    if(prompt.action<0)return null;
    let text;
    if(prompt.action===1){
      const req=new Request('https://raw.githubusercontent.com/yangbaoliang980-sudo/mobile-projects/refs/tags/zhijing-beta-__BUILD__/%E7%9F%A5%E5%BE%84/beta-__BUILD__/ios.html');
      req.timeoutInterval=12;
      req.onRedirect=()=>null;
      try{
        text=await bounded(req.loadString(),14000,'下载界面');
        if(req.response.statusCode!==200)throw Error('HTTP');
      }catch(_){throw Error('无法获取界面，请下载本版 ZIP，解压后选择知径界面.html。');}
    }else{
      const file=await DocumentPicker.openFile();
      if(!file)return null;
      await bounded(fm.downloadFileFromiCloud(file),15000,'读取所选文件');
      if(fm.fileSize(file)>3000)throw Error('请选同一版本的知径界面.html。');
      text=fm.readString(file);
    }
    if(!valid(text))throw Error('文件不匹配，请选本版 ZIP 中的知径界面.html。');
    if(!fm.fileExists(folder))fm.createDirectory(folder,true);
    fm.writeString(path,text);
    if(!valid(fm.readString(path)))throw Error('页面写入失败，请检查剩余空间。');
  }
  return 'file://'+path.split('/').map(encodeURIComponent).join('/');
}

async function fullView(){
  const url=await verifiedPage();
  if(!url)return;
  const web=new WebView();
  await bounded(web.loadFile(url),10000,'打开本地界面');
  web.shouldAllowRequest=r=>{
    const target=String(r.url||'');
    return target.startsWith(url+'#')||/^(blob:|data:image\/)/.test(target);
  };
  const quote=s=>JSON.stringify(s).replace(/\u2028/g,'\\u2028').replace(/\u2029/g,'\\u2029');
  const token=UUID.string();
  let closed=false,cancel,presented,buffer='';
  async function evaluate(code){
    if(closed)return '';
    const stop=new Promise(resolve=>{cancel=resolve;});
    try{return await bounded(Promise.race([stop,web.evaluateJavaScript(code)]),6500,'连接本地界面');}
    finally{cancel=null;}
  }
  const stamp=await evaluate('window.ZJScriptable && window.ZhijingMobileShell ? (window.ZJSession='+quote(token)+') : ""');
  if(stamp!==token)throw Error('界面脚本未启动，请升级 Scriptable 或使用本机首页。');
  const gate='window.ZJSession==='+quote(token)+' && ';
  const started=Date.now();
  try{
    while(!closed){
      if(!presented&&Date.now()-started>12000)throw Error('初始化笔记库超时。');
      const raw=await evaluate(gate+'JSON.stringify({ready:!!window.ZJStarted,err:window.ZJError,line:window.ZJScriptable.poll()})');
      if(closed)return;
      if(!raw)throw Error('本机页面已变更。');
      const state=JSON.parse(raw);
      if(!state.ready&&state.err)throw Error(state.err);
      if(!presented&&state.ready){
        // Before this line there is no window waiting to be dismissed on failure.
        const finish=()=>{closed=true;if(cancel)cancel('');};
        presented=web.present(false).then(finish,e=>{finish();return e;});
      }
      if(!state.line){
        await new Promise(resolve=>Timer.schedule(presented?160:35,false,resolve));
        continue;
      }
      const part=JSON.parse(state.line);
      buffer+=part.text;
      if(!part.last)continue;
      const req=JSON.parse(buffer);
      buffer='';
      if(!Number.isSafeInteger(req.id))throw Error('本机请求无效。');
      let reply;
      try{reply={ok:true,value:await dispatch(req)};}
      catch(e){reply={ok:false,error:e.message||'操作失败。'};}
      const data=JSON.stringify(reply);
      for(let at=0;at<data.length&&!closed;){
        let end=Math.min(at+48000,data.length);
        if(end<data.length&&/[\ud800-\udbff]/.test(data[end-1]))end--;
        await evaluate(gate+'(window.ZhijingMobileShell.chunk('+req.id+','+quote(data.slice(at,end))+','+(end===data.length)+'),true)');
        at=end;
      }
    }
    if(presented){const error=await presented;if(error)throw error;}
  }catch(e){
    if(presented&&!closed){
      try{await evaluate(gate+'alert("与笔记库连接中断，请点完成返回本机首页。")');}catch(_){}
      await presented;
    }
    throw e;
  }
}
