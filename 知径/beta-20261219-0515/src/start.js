// The page is a build-time resource, never a user-selected document.
function packagedHTML(){
  const module={exports:{}},exports=module.exports;
  __INFLATE__
  const data=[
__PACKED__
  ].join('');
  const bytes=unpack64(data);
  return module.exports.ungzip(bytes,{to:'string'});
}

function pageFile(){
  const folder=fm.joinPath(home,'view-__VERSION__');
  const path=fm.joinPath(folder,'index.html');
  const verified=text=>text&&digest(text)==='__SHA__';
  if(!fm.fileExists(path)||!verified(fm.readString(path))){
    const html=packagedHTML();
    if(!verified(html))throw Error('脚本内的页面不完整，请重新导入「知径直达版」。');
    if(!fm.fileExists(folder))fm.createDirectory(folder,true);
    fm.writeString(path,html);
    if(!verified(fm.readString(path)))throw Error('无法保存离线界面，请检查本机存储空间。');
  }
  return {path,url:'file://'+path.split('/').map(encodeURIComponent).join('/')};
}

async function openPage(){
  const file=pageFile();
  const token=UUID.string();
  const handshake='window.ZJScriptable && window.ZhijingMobileShell ? (window.ZJSession='+JSON.stringify(token)+') : ""';
  // Only retry before either view can access notes. Discard failed WebViews.
  for(const memory of [false,true]){
    try{
      const web=new WebView();
      const load=memory?web.loadHTML(fm.readString(file.path)):web.loadFile(file.url);
      await bounded(load,6000,memory?'打开内置页面':'载入离线界面');
      const origin=memory?'about:blank':file.url;
      web.shouldAllowRequest=r=>{
        const target=String(r.url||'');
        return target.startsWith(origin+'#')||/^(blob:|data:image\/)/.test(target);
      };
      const stamp=await bounded(web.evaluateJavaScript(handshake),4000,'连接离线界面');
      if(stamp!==token)throw Error('当前 Scriptable 未能运行页面脚本，请更新 Scriptable。');
      return {web,token};
    }catch(e){if(memory)throw e;console.warn('本地文件启动失败，切换到内置页面：'+String(e.message||e).slice(0,100));}
  }
}
