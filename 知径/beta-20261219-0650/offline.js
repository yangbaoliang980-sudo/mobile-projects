async function offlineSync(){
  const selected=await ask('离线加密包','加密包可以和安卓 0612 或更新版互传。请把文件和口令分开保管。',['导出加密包','导入加密包']);
  if(selected.action<0)return;
  const before=loadBook(),core=engine().ZhijingPeers;
  if(selected.action===0){
    const pack=core.packFile(before.book.documents);
    const saved=await DocumentPicker.exportString(pack.content,'Zhijing-'+Date.now()+'.json');
    if(Array.isArray(saved)&&!saved.length)return;
    const answer=await ask('保存文件口令','共 '+pack.count+' 份。离开后无法再次查看，请单独保存口令。\n\n'+pack.code,['复制口令'],[],'已记下');
    if(answer.action===0)Pasteboard.copyString(pack.code);
    return;
  }
  const input=await ask('导入加密包','输入 ZJF1 口令后选择对应的 JSON 文件。',['选择文件'],['ZJF1 口令']);
  if(input.action<0)return;
  const path=await DocumentPicker.openFile();
  if(!path)return;
  await fm.downloadFileFromiCloud(path);
  if(fm.fileSize(path)>155*1024)throw Error('文件超过 155 MB。');
  const plan=core.readFile(fm.readString(path),input.values[0],before.book.documents);
  if(!plan.changed)return note('笔记未改变','这些内容已经存在。');
  const confirm=await ask('确认合并','共 '+plan.total+' 份，将新增 '+plan.changed+' 份。同名不同内容会保留副本。',['确认合并']);
  if(confirm.action!==0)return;
  saveBook(before,plan.next);
  await note('合并完成','新增 '+plan.changed+' 份。需要双向同步时，再导出加密包传回对方。');
}
