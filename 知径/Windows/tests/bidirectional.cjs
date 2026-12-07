'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs/promises');
const os=require('node:os');
const path=require('node:path');
const test=require('node:test');
const P=require('../src/sync/protocol.js');
const {start}=require('../src/sync/server.cjs');

test('本机网页版隔离、网卡配对、双向存储确认和两部手机各自接收',async t=>{
  const wifi = { family: 'IPv4', address: '192.168.3.42' };
  const usb = { family: 'IPv4', address: '192.168.42.10' };
  const interfaces = { WLAN: [wifi], 'USB Ethernet': [usb] };
  t.mock.method(os, 'networkInterfaces', () => interfaces);
  const temp=await fs.realpath(os.tmpdir());
  const folder=await fs.mkdtemp(path.join(temp,'zhijing-bidi-'));
  const directory=path.join(folder,'receiver');
  const appFile=path.join(folder,'index.html');
  await fs.writeFile(appFile,'<!doctype html><meta charset="UTF-8"><title>知径测试页面</title>');
  let relay;
  const ts='2026-11-29 17:20:00 +08:00';
  const fromPC={id:'desk-book',title:'电脑本地随记',timestamp:ts,body:'此随记来自电脑。'};
  const fromPhone={id:'mobile-book',title:'手机本地随记',timestamp:ts,body:'此随记来自手机。'};
  async function startup(){relay=await start({directory,port:0,host:'127.0.0.1',appFile});}
  async function stop(){await new Promise(resolve=>relay.server.close(resolve));}
  const url=()=>`http://127.0.0.1:${relay.port}`;
  let pair;
  async function post(kind,data,origin){
    const packet=P.seal(kind,data,pair.key);
    const headers={'Content-Type':'application/json'};
    if(origin)headers.Origin=origin;
    const answer=await fetch(url()+'/v1/'+kind,{method:'POST',headers,body:JSON.stringify(packet)});
    assert.equal(answer.status,200);
    return P.open(await answer.json(),kind+'-reply',pair.key,packet.nonce);
  }
  const fromDesktop=(data,origin=url())=>post('desktop',{delivered:[],organized:[],...data},origin);
  const fromMobile=(device,data={})=>post('phone',{device,entries:[],ids:[],pull:true,...data});
  try{
    await startup();
    pair=P.parsePair(relay.codeFor('192.168.3.42'));
    const page=await fetch(url()+'/app');
    assert.match(await page.text(),/知径测试页面/);
    assert.equal(page.headers.get('x-frame-options'),'DENY');
    assert.equal((await fetch(url()+'/v1/local-setup')).status,403);
    const localHeaders={'Sec-Fetch-Site':'same-origin',Origin:url()};
    const local=await fetch(url()+'/v1/local-setup',{headers:localHeaders});
    const {code,adapters}=await local.json();
    assert.equal(P.parsePair(code).host,wifi.address);
    assert.deepEqual(adapters,[{name:'WLAN',address:wifi.address},{name:'USB Ethernet',address:usb.address}]);
    const usbSetup=url()+'/v1/local-setup?address='+usb.address;
    const response=await fetch(usbSetup,{headers:localHeaders});
    const usbPair=P.parsePair((await response.json()).code);
    assert.equal(usbPair.host,usb.address);
    assert.equal(usbPair.server,pair.server);
    delete interfaces['USB Ethernet'];
    assert.equal((await fetch(usbSetup,{headers:localHeaders})).status,400);
    assert.equal((await fetch(url()+'/v1/local-setup',{headers:{'Sec-Fetch-Site':'same-origin',Origin:'http://example.com'}})).status,403);
    assert.equal((await fetch(url()+'/v1/local-usb',{method:'POST'})).status,403);
    assert.equal((await fetch(url()+'/v1/local-usb',{method:'POST',headers:{...localHeaders,Origin:'http://example.com'}})).status,403);
    const old=await fromDesktop({},'null');
    assert.match(old.error,/电脑版同步入口/);

    const sent=await fromDesktop({outbox:[fromPC],outboxIds:[fromPC.id]});
    assert.deepEqual(sent.desktopStatuses,[[fromPC.id,P.STATUS.SENT]]);
    const mobile=await fromMobile('phone-android',{entries:[fromPhone],ids:[fromPhone.id]});
    assert.deepEqual(mobile.statuses,[[fromPhone.id,P.STATUS.SENT]]);
    assert.deepEqual(mobile.desktopArrivals,[{...fromPC,id:'d_'+fromPC.id}]);
    const retried=await fromMobile('phone-android');
    assert.equal(retried.desktopArrivals.length,1,'应在手机写入确认前反复提供');
    await fromMobile('phone-android',{received:['d_'+fromPC.id]});
    const downgraded=await fromMobile('phone-legacy',{pull:undefined});
    assert.equal(downgraded.desktopArrivals,undefined,'旧客户端仍可继续上传');
    assert.equal((await fromMobile('phone-iphone')).desktopArrivals.length,1,'另一部手机各自确认');
    const peek=await fromDesktop({outbox:[fromPC],outboxIds:[fromPC.id]});
    assert.deepEqual(peek.desktopStatuses,[[fromPC.id,P.STATUS.DELIVERED]]);
    assert.equal(peek.arrivals.length,1);
    const mobileID=peek.arrivals[0].id;
    assert.equal(peek.arrivals[0].body,fromPhone.body);
    await fromDesktop({delivered:[mobileID],organized:[mobileID]});
    await stop();
    await startup();
    pair=P.parsePair(relay.codeFor('192.168.3.42'));
    const confirmed=await fromMobile('phone-android',{ids:[fromPhone.id]});
    assert.deepEqual(confirmed.statuses,[[fromPhone.id,P.STATUS.ORGANIZED]]);
    assert.equal(confirmed.desktopArrivals.length,0);
    assert.equal((await fromMobile('phone-iphone')).desktopArrivals.length,1);

    const android='phone-android';
    const desk='direction-desktop';
    const controlPhone=request=>fromMobile(android,{control:{device:android,...request}});
    const controlDesk=request=>fromDesktop({control:{device:desk,...request}});
    async function file(role,op,fields={}){
      const sender=role==='phone'?android:desk;
      const payload={library:{device:sender,op,...fields}};
      const reply=await (role==='phone'?fromMobile(sender,payload):fromDesktop(payload));
      assert.equal(reply.error,undefined);
      return reply.library;
    }
    function fixture(text){
      const data=Buffer.from(text),key=P.digest(Buffer.from('file:'+text)),rev=P.digest(data);
      return {key,rev,size:data.length,offset:0,data:P.encode(data)};
    }
    const pcFile=fixture('desktop data'),mobileFile=fixture('phone data');
    const phoneOnly=await controlPhone({direction:P.DIRECTION.PHONE,repair:true});
    assert.equal(phoneOnly.control.repair,null,'仅接收设备核对缺失');
    const pcRepair=(await controlDesk({})).control.repair;
    assert(P.isId(pcRepair));
    assert.equal((await fromMobile(android,{repairPull:true,existing:[]})).desktopArrivals,undefined);
    assert.deepEqual(await file('desktop','offer',pcFile),{paused:true});
    assert.equal((await file('phone','write',mobileFile)).complete,true);
    assert.deepEqual((await file('desktop','catalog')).files.map(item=>item.key),[mobileFile.key]);
    assert.equal((await file('desktop','pull',mobileFile)).data,mobileFile.data);
    assert.equal((await controlDesk({done:pcRepair})).control.repair,null);
    const blockedPC={...fromPC,id:'blocked-desktop'};
    assert.deepEqual((await fromDesktop({outbox:[blockedPC],outboxIds:[blockedPC.id]})).desktopStatuses,[]);
    const allowedPhone={...fromPhone,id:'allowed-phone'};
    assert.deepEqual((await fromMobile(android,{entries:[allowedPhone],ids:[allowedPhone.id]})).statuses,[[allowedPhone.id,P.STATUS.SENT]]);
    assert.equal((await fromDesktop({})).arrivals.length,1);

    assert.equal((await controlDesk({direction:P.DIRECTION.DESKTOP,repair:true})).control.direction,P.DIRECTION.DESKTOP);
    assert.equal((await fromDesktop({})).arrivals.length,0,'已排队的反向数据也暂缓');
    const androidRepair=(await controlPhone({})).control.repair;
    assert(P.isId(androidRepair));
    await stop();
    await startup();
    pair=P.parsePair(relay.codeFor('192.168.3.42'));
    assert.deepEqual((await controlPhone({})).control,{direction:P.DIRECTION.DESKTOP,repair:androidRepair});
    assert.deepEqual(await file('phone','offer',fixture('phone blocked')),{paused:true});
    assert.equal((await file('desktop','write',pcFile)).complete,true);
    assert.deepEqual(await file('desktop','pull',mobileFile),{paused:true});
    assert.deepEqual((await file('phone','catalog')).files.filter(item=>!item.own).map(item=>item.key),[pcFile.key]);
    const pcArrivals=(await fromMobile(android,{repairPull:true,existing:[]})).desktopArrivals;
    assert.equal(pcArrivals[0].id,'d_'+fromPC.id,'接收端缺失时旧随记可按需补回');
    assert.equal((await fromMobile(android,{repairPull:true,existing:pcArrivals.map(item=>item.id)})).desktopArrivals.length,0);
    const blockedPhone={...fromPhone,id:'blocked-phone'};
    assert.deepEqual((await fromMobile(android,{entries:[blockedPhone],ids:[blockedPhone.id]})).statuses,[]);
    assert.equal((await controlPhone({done:androidRepair})).control.repair,null);
    const both=(await controlDesk({direction:P.DIRECTION.BOTH,repair:true})).control;
    assert.equal((await controlPhone({})).control.repair,both.repair);
    await controlDesk({done:both.repair});
    assert.equal((await controlPhone({})).control.repair,both.repair,'每端单独确认实际落库');
    assert.equal((await fromDesktop({})).arrivals.length,1,'恢复双向后可以继续取原有队列');

    const full=(await controlPhone({direction:P.DIRECTION.PHONE,full:true})).control.full;
    assert.equal(full.count,null);
    assert.equal((await fromMobile('phone-iphone',{control:{device:'phone-iphone'}})).control.full,undefined);
    const fullFields={full:full.id};
    const altered=fixture('not in manifest');
    const item={key:mobileFile.key,rev:mobileFile.rev};
    assert.match((await fromDesktop({library:{device:desk,op:'catalog',...fullFields}})).error,/仍在等/);
    assert.match((await fromMobile(android,{library:{device:android,op:'publish',...fullFields,items:[item]}})).error,/仍有/);
    assert((await file('phone','write',{...fullFields,...mobileFile})).complete);
    assert((await file('phone','write',{...fullFields,...altered})).complete);
    assert.equal((await file('phone','publish',{...fullFields,items:[item]})).count,1);
    await stop();
    await startup();
    pair=P.parsePair(relay.codeFor('192.168.3.42'));
    assert.equal((await controlDesk({})).control.full.count,1);
    assert.equal((await file('desktop','catalog',fullFields)).files.length,1);
    assert.match((await fromDesktop({library:{device:desk,op:'finish',...fullFields}})).error,/等待本机写入/);
    assert.match((await fromDesktop({library:{device:desk,op:'pull',...altered,...fullFields}})).error,/未知/);
    assert.equal((await file('desktop','pull',{...fullFields,...mobileFile})).data,mobileFile.data);
    const comparison={kind:'exact',name:'同一篇.md',localName:'同一篇.md'};
    await file('desktop','ack',{...fullFields,items:[{...item,comparison}]});
    assert.equal((await file('desktop','finish',fullFields)).done,true);
    assert((await controlPhone({})).control.full.done);
    assert.deepEqual(await file('phone','report',fullFields),{exact:1,different:0,sameContent:0,rows:[comparison]});
    assert.notEqual((await controlPhone({full:true})).control.full.id,full.id,'重建可绕过上轮旧回执');

    await controlPhone({oneClick:true,platform:'Android'});
    await fromMobile('phone-iphone',{control:{device:'phone-iphone',oneClick:true,platform:'iPhone'}});
    assert.match((await controlDesk({direction:P.DIRECTION.PHONE,full:true,oneClick:true})).error,/选择要同步的手机/);
    const single=(await controlDesk({direction:P.DIRECTION.PHONE,full:true,oneClick:true,peer:'phone-iphone'})).control;
    assert.deepEqual(single.phones.map(item=>item.label),['Android','iPhone']);
    assert.equal(single.full.send,false);
    assert.equal((await controlPhone({oneClick:true})).control.full,undefined,'另一台已配对手机不会领取任务');
    const selected=await fromMobile('phone-iphone',{control:{device:'phone-iphone',oneClick:true}});
    assert.equal(selected.control.full.send,true,'被选中的手机只需自动轮询');
    const reverse=(await controlPhone({direction:P.DIRECTION.DESKTOP,full:true,oneClick:true})).control;
    assert.equal(reverse.full.send,false,'手机也能点一次请求电脑出库');
    assert.equal((await controlDesk({oneClick:true})).control.full.send,true);
  }finally{
    if(relay?.server.listening)await stop();
    const resolved=await fs.realpath(folder);
    assert.equal(path.dirname(resolved),temp);
    assert(path.basename(resolved).startsWith('zhijing-bidi-'));
    await fs.rm(resolved,{recursive:true,force:true});
  }
});
