'use strict';
const vm=require('node:vm'),assert=require('node:assert/strict'),fs=require('node:fs'),crypto=require('node:crypto'),path=require('node:path');
const dir=process.argv[2];
const script=JSON.parse(fs.readFileSync(path.join(dir,'知径融阅备用.scriptable'),'utf8')).script;
const stored=new Map();
const db='/Zhijing-Mobile-v1/notes.json';
const fm={
  joinPath:path.posix.join,libraryDirectory:()=>'/',
  fileExists:p=>stored.has(p),fileSize:p=>Buffer.byteLength(stored.get(p))/1024,
  createDirectory:p=>stored.set(p,null),readString:p=>stored.get(p),writeString:(p,x)=>stored.set(p,x),
  move:(p,q)=>{stored.set(q,stored.get(p));stored.delete(p);},remove:p=>stored.delete(p),downloadFileFromiCloud:async()=>{}
};
const wrap=b=>({getBytes:()=>Array.from(b),toRawString:()=>b.toString('utf8'),toBase64String:()=>b.toString('base64')});
const Data={fromString:s=>wrap(Buffer.from(s)),fromBytes:b=>wrap(Buffer.from(b)),fromBase64String:s=>wrap(Buffer.from(s,'base64'))};
function create(queue,extras={},body=script){

  if(body===script&&!['退出','保存','查看随记'].includes(queue[0]?.[0]))queue.unshift(['更多功能']);
  let started=false,done=false,usedWeb=false;
  class Alert{
    constructor(){this.buttons=[];this.values=[];}
    addAction(label){this.buttons.push(label);}
    addCancelAction(label){this.cancel=label;}
    addTextField(){}
    textFieldValue(n){return this.values[n]||'';}
    async presentAlert(){
      if(!started){assert(this.title.startsWith('知径'));started=true;}
      if(this.title.includes('操作未完成')&&!queue[0]?.[2])throw Error(this.message);
      if(!queue.length)throw Error(this.title+' '+this.message);
      const [name,fields,content]=queue.shift()||[];
      if(this.cancel&&name===this.cancel)return -1;
      const index=this.buttons.indexOf(name);
      assert(index>=0,'missing '+name+' in '+this.title+': '+this.buttons.join(','));
      if(content)assert(this.message.includes(content),this.title+' missing expected text');
      this.values=fields||[];
      return index;
    }
  }
  class Color {static dynamic(a,b){return a;}}
  class UITableRow {
    addText(text){if(!this.label)this.label=text;return {};}
    addImage(){return {};}
  }
  class UITable {
    constructor(){this.rows=[];}
    addRow(row){this.rows.push(row);}
    async present(){
      assert.equal(this.rows[0].label,'知径');
      assert(this.rows.some(row=>row.label==='章节检索'));
      started=true;
      const [name]=queue.shift()||[];
      if(name==='退出')return;
      const row=this.rows.find(r=>r.label===name);
      assert(row&&row.dismissOnSelect,'Missing action '+name);
      row.onSelect();
    }
  }
  const globals={console:{warn(){}},UITable,UITableRow,Color,SFSymbol:{named(){return {image:{}};}},
    Font:{boldSystemFont(){},semiboldSystemFont(){},systemFont(){}},Alert,Data,UUID:{string:()=>crypto.randomUUID()},Script:{complete(){done=true;}},
    WebView:class{constructor(){usedWeb=true;throw Error('WebView disabled');}},
    FileManager:{local(){return fm;}},...extras};
  const task=vm.runInNewContext('(async()=>{'+body+'\n})()',globals);
  return task.then(()=>{assert(done);assert(!usedWeb);assert.equal(queue.length,0);});
}
module.exports={create,stored,db};
if(require.main===module)(async()=>{
  await create([['退出']]);
  assert(!stored.has(db));
  await create([['退出']],{UITable:undefined});
  await create([['保存',['第一条','回答一']],['好'],['退出']]);
  await create([['随记'],['保存',['第二条']],['好'],['退出']]);
  assert(stored.get(db).includes('第一条')&&stored.get(db).includes('第二条'));
  assert(stored.get(db).includes('回答一')&&stored.get(db).includes('未润色'));
  await create([['查看随记'],['🟡 第一条'],['废弃'],['确认废弃'],['好'],['退出']]);
  assert(stored.get(db).includes('已废弃'));
  stored.clear();
  await create([['新建笔记'],['保存',['苹果','正文🍎']],['好'],['退出']]);
  await create([['我的笔记'],['苹果.md'],['追加子标题',[],'正文🍎'],['查询',['苹果','3']],
    ['H3 · 1行 · 苹果'],['追加',['测试标题','测试正文','测试分组']],['好'],['退出']]);
  let read;
  await create([['章节检索'],['标题和正文',['测试正文','H5']],['苹果.md · 苹果 / 测试分组 / 测试标题 · 7行'],['阅读本节'],['返回'],['退出']],
    {QuickLook:{async present(text){read=text;}}});
  assert(read.includes('测试正文'));
  await create([['章节检索'],['只查标题',['测试分组','H4']],['苹果.md · 苹果 / 测试分组 · 5行'],['追加子标题'],['追加',['再追加','追加内容','']],['好'],['退出']]);
  const a=JSON.parse(stored.get(db));
  assert(a.library.documents[0].content.includes('#### 测试分组\n\n##### 测试标题\n\n测试正文'));
  assert(!a.undo.documents[0].content.includes('再追加'));assert(a.library.documents[0].content.includes('##### 再追加'));
  console.log('WebView disabled: initial menu, write, reopen, H3 → H4 → H5 and undo snapshot passed');
  const P=require('../../Windows/src/sync/protocol.js');
  const android=fs.readFileSync(path.join(dir,'android.html'),'utf8');
  const scripts=[...android.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m=>m[1]);
  const ctx=vm.createContext({ZhijingLanProtocol:P,TextEncoder,TextDecoder});
  for(const needle of ['else root.ZhijingImports=api;', 'root.ZhijingPeers=Object.freeze'])
    vm.runInContext(scripts.find(s=>s.includes(needle)&&!s.includes('window.ZHIJING_WORKER_SOURCE')),ctx);
  const core=ctx.ZhijingPeers;
  const host={history:core.memory(),docs:[{id:'android',name:'安卓.md',content:'安卓笔记'.repeat(38000)}],
    snapshot(){return this.docs;},accept:async()=>true,async commit(v,c){if(c.changed)this.docs=c.next;},
    async save(data){this.history=data;},progress(){},fail(s){throw Error(s);},complete(){}};
  for(const [text,count] of [['原文',1],['\uFEFF原文\r\n',1],['不同',2]]){
    const phone=content=>({...host,history:core.memory(),docs:[{id:'sample',name:'同名.txt',content}],complete(report){this.report=report;}});
    const a=phone('原文'),b=phone(text);
    for(let round=0;round<2;round++){
      const pair=core.parse(core.relayInvite());
      await core.join(pair,b,core.host(pair,a));
      for(const endpoint of [a,b]){
        assert.equal(endpoint.docs.length,count);
        assert.equal(endpoint.report.conflicts,round?0:count-1);
      }
    }
  }
  console.log('Same file, BOM/CRLF, different text and repeat transfer OK');
  for(let n=0;n<2;n++){
    const code=core.invite('192.168.1.12',18656);
    const handler=core.host(core.parse(code),host);
    class Request {
      constructor(url){assert.equal(url,'http://192.168.1.12:18656/zhijing/peer/v1');}
      async loadString(){
        assert(!this.body.includes('苹果'));
        const result=await handler(JSON.parse(this.body));this.response={statusCode:200};return JSON.stringify(result);
      }
    }
    await create([['手机互传'],['开始双向同步',[code]],['好',[],'本机更新 '+(1-n)+' 份'],['退出']],{Request});
    assert(host.docs.find(d=>d.name==='苹果.md').content.includes('测试分组'));
    assert.equal(JSON.parse(stored.get(db)).library.documents.find(d=>d.name==='安卓.md').content,'安卓笔记'.repeat(38000));
  }
  console.log('WebView disabled: Android encrypted two-way join, chunking and repeat passed');
})().catch(e=>{console.error(String(e.stack).split('\n').map(s=>s.slice(0,190)).slice(-10).join('\n'));process.exitCode=1;});
