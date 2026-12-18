'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const path=require('node:path').posix;
const fs=require('node:fs');
const vm=require('node:vm');
function runtime(files) {
  const source=fs.readFileSync(path.join(__dirname,'../ios/shell.js'),'utf8').split('await runPage(__PAGE__)')[0];
  const fm={
    libraryDirectory:()=>'/',joinPath:path.join,fileExists:p=>files.has(p),
    fileSize:p=>Buffer.byteLength(files.get(p))/1024,fileName:p=>path.basename(p),
    createDirectory:p=>files.set(p,null),isDirectory:p=>files.get(p)===null,
    listContents:p=>[...files.keys()].filter(k=>path.dirname(k)===p).map(k=>path.basename(k)),
    readString:p=>files.get(p),writeString:(p,v)=>files.set(p,v),remove:p=>files.delete(p),
    move:(a,b)=>{files.set(b,files.get(a));files.delete(a);},
    downloadFileFromiCloud:async()=>{},
    read:p=>({toBase64String:()=>Buffer.from(files.get(p)).toString('base64')})
  };
  const picker={openFolder:async()=>'/学习',open:async()=>['/学习/记录.md'],
    exportString:async(str,name)=>{files.set(name,str);return [name];}};
  const ctx=vm.createContext({FileManager:{local:()=>fm},DocumentPicker:picker});
  vm.runInContext(source,ctx);
  return (method,params={})=>ctx.dispatch({method,params});
}
test('iPhone 首次写入、重开、备份恢复和并发写入保护',async()=>{
  const files=new Map(), a=runtime(files);
  assert.equal(await a('library.read'),null);
  await a('library.write',{content:'第一稿'});
  const b=runtime(files);
  assert.equal(await b('library.read'),'第一稿');
  await b('library.write',{content:'第二稿'});
  await assert.rejects(a('library.write',{content:'第三稿'}),/另一窗口/);
  assert.equal(await runtime(files)('library.read'),'第二稿');
  files.delete('/Zhijing-Mobile-v1/notes.json');
  assert.equal(await runtime(files)('library.read'),'第一稿');
});
test('iPhone 文件、文件夹、附件和导出路径校验',async()=>{
  const files=new Map([['/学习',null],['/学习/记录.md','记录'],['/学习/图.png','png']]);
  const call=runtime(files);
  const one=await call('files.pick');
  assert.equal(one.files[0].name,'记录.md');
  assert.equal(one.files[0].size,6);
  const all=await call('files.pick',{folder:true});
  assert.equal(all.files[0].name,'学习/记录.md');
  assert.equal(all.assets['学习/图.png'].mime,'image/png');
  assert.equal((await call('files.export',{name:'整理.md',content:'学习'})).cancelled,false);
  assert.equal(files.get('整理.md'),'学习');
  await assert.rejects(call('files.export',{name:'../笔记',content:'失效'}),/无效/);
});
