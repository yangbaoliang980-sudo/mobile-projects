async function launch(){
  try{
    fm=FileManager.local();
    home=fm.joinPath(fm.libraryDirectory(),'Zhijing-Mobile-v1');
    if(!fm.fileExists(home))fm.createDirectory(home,true);
    await fullView();
  }catch(e){
    const result=await ask('知径 · 未能打开完整版',String(e.message||e).slice(0,190),['重试完整版','本机恢复工具'],[],'退出');
    if(result.action===0){
      try{await fullView();return;}
      catch(retry){await note('无法启动',String(retry.message||retry).slice(0,180));}
    }
    if(result.action>=0)await run();
  }
}
await launch();
Script.complete();
