function digest(text) {
  const module={exports:{}};
  const window={JS_SHA256_NO_NODE_JS:true};
  __HASHER__
  return module.exports(text);
}
async function readPage() {
  const expected='__CHECKSUM__';
  const key='zhijing-ui-__BUILD__.html';
  const cached=read(key);
  if (cached && digest(cached)===expected) return cached;
  const alert=new Alert();
  alert.title='首次启动知径';
  alert.message='请从解压后的文件夹选取「知径页面.html」。只需选择一次，不用选择任何笔记。';
  alert.addAction('选择知径页面.html');
  alert.addCancelAction('取消');
  if(await alert.presentAlert()!==0)return null;
  const file=await DocumentPicker.openFile();
  if(!file)return null;
  await fm.downloadFileFromiCloud(file);
  if(fm.fileSize(file)>5200)throw Error('请选择同一压缩包里的「知径页面.html」。');
  const html=fm.readString(file);
  if(!html || digest(html)!==expected)throw Error('文件与此版本不匹配，请重新选择同一压缩包里的「知径页面.html」。');
  write(key,html);
  return html;
}
