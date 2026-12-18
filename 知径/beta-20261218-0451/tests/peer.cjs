'use strict';
const assert = require('node:assert/strict');
const {test} = require('node:test');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const P = require('../../Windows/src/sync/protocol.js');
const dir = process.env.ZJ_BUILD || '/tmp/zjbuild';
const pages = ['android','ios'].map(name => {
  const page = fs.readFileSync(path.join(dir,name+'.html'),'utf8');
  const scripts = [...page.matchAll(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/g)].map(m=>m[1]);
  const ctx=vm.createContext({ZhijingLanProtocol:P,TextEncoder,TextDecoder});
  for(const needle of ['else root.ZhijingImports=api;', 'root.ZhijingPeers=Object.freeze']) {
    const script=scripts.find(s=>s.includes(needle)&&!s.includes('window.ZHIJING_WORKER_SOURCE'));
    assert.ok(script);
    vm.runInContext(script,ctx);
  }
  return ctx.ZhijingPeers;
});
function device(docs,core) {
  return {docs,core,history:core.memory(),snapshot(){return this.docs;},
    accept:async()=>true,
    async commit(view,change){assert.equal(view,this.docs);if(change.changed)this.docs=change.next;},
    async save(value){this.history=value;},progress(){},fail(){},complete(report){this.report=report;}};
}
const note=(name,content)=>({id:name,name:name+'.md',content});
const names=d=>Array.from(d.docs,doc=>doc.name).sort();
const content=(d,name)=>d.docs.find(doc=>doc.name===name+'.md').content;
const pair=()=>pages[0].parse(pages[0].invite('192.168.1.22',17643));
async function connect(host,client,intercept) {
  const secret=pair();
  const handle=host.core.host(secret,host);
  return client.core.join(secret,client,intercept?packet=>intercept(packet,handle,secret):handle);
}

test('双向新增、长文本分块、附件、随记、空操作、反向更新及不传播删除', async()=>{
  const img={mime:'image/png',data:'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO3ZxWQAAAAASUVORK5CYII='};
  const a=device([{...note('图','![图](图.png)'),attachments:{'图.png':img}},note('示例','demo')],pages[0]);
  a.docs[1].demo=true;
  const b=device([note('苹果随记','# 苹果随记\n<!-- zhijing-jot:v1 -->\n'+'大段😀'.repeat(96000))],pages[1]);
  await connect(a,b);
  assert.equal(content(a,'苹果随记'),content(b,'苹果随记'));
  assert.equal(b.docs.find(d=>d.name==='图.md').attachments['图.png'].data,img.data);
  assert.ok(!names(b).includes('示例.md'));
  await connect(a,b);
  assert.equal(a.report.changed+b.report.changed,0);
  b.docs.find(d=>d.name==='图.md').content='iPhone 的更新';
  a.docs.find(d=>d.name==='苹果随记.md').content+='安卓更新';
  await connect(a,b);
  assert.equal(content(a,'图'),'iPhone 的更新');
  assert.equal(content(b,'苹果随记'),content(a,'苹果随记'));
  a.docs=a.docs.filter(d=>d.name!=='图.md');
  await connect(a,b);
  assert.equal(content(a,'图'),'iPhone 的更新');
});

test('双方改同一份笔记保留两份，再同步不增加副本',async()=>{
  const a=device([note('甲','原稿')],pages[0]),b=device([],pages[1]);
  await connect(a,b);
  a.docs[0].content='安卓内容';
  b.docs[0].content='苹果内容';
  await connect(a,b);
  assert.equal(a.report.conflicts,1);
  await connect(a,b);
  assert.deepEqual(names(a),names(b));
  for(const dev of [a,b])assert.deepEqual(Array.from(dev.docs,d=>d.content).sort(),['安卓内容','苹果内容']);
});

test('传输中断、拒绝和重试',async()=>{
  const a=device([note('甲','原稿')],pages[0]),b=device([note('乙','内容')],pages[1]);
  a.accept=async()=>false;
  await assert.rejects(connect(a,b),/取消/);
  a.accept=async()=>true;
  const x=device([note('甲','原稿')],pages[0]),y=device([note('乙','内容')],pages[1]);
  await assert.rejects(connect(x,y,(p,handle,key)=>{
    if(P.open(p,'peer-v1',key.key).op==='get')throw Error('中断');
    return handle(p);
  }),/中断/);
  assert.equal(x.docs.length+y.docs.length,2);
  await connect(x,y);
  assert.equal(x.docs.length+y.docs.length,4);
});

test('伪造、重放、地址限制与单次配对',async()=>{
  for(const value of ['ZJM1@127.0.0.1:1025','ZJM1@8.8.8.8:9000','ZJM1@192.168.1.1:80'])
    assert.throws(()=>pages[1].parse(value+'/'+P.randomId()+'.'+P.randomId()));
  const a=device([note('甲','原稿')],pages[0]),secret=pair(),handle=a.core.host(secret,a);
  const packet=P.seal('peer-v1',{op:'hello',n:1,device:P.randomId(),rows:[]},secret.key);
  await assert.rejects(handle({...packet,data:'ZZZ'+packet.data.slice(3)}));
  await handle(packet);
  await assert.rejects(handle(packet),/使用/);
  assert.equal(a.docs.length,1);
});

test('首次同名冲突、目录区分、安卓互传与提交确认丢失',async()=>{
  const a=device([note('甲','版本一'),note('目录/甲','其他')],pages[0]),b=device([note('甲','版本二')],pages[0]);
  await assert.rejects(connect(a,b,async(p,handle,key)=>{
    const reply=await handle(p);
    if (P.open(p,'peer-v1',key.key).op==='commit') throw Error('丢包');
    return reply;
  }),/丢包/);
  await connect(a,b);
  assert.deepEqual(names(a),names(b));
  assert.equal(a.docs.length,3);
});
