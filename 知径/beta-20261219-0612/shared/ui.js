(function(root) {
  'use strict';
  const core=root.ZhijingPeers, bridge=root.ZhijingPeer;
  function install({$,state,Native,libraryWrite,persistDocuments,setLibrary,showDialog,closeDialog,refresh}) {
    const dialog=$('phoneDialog'), message=$('phoneMessage');
    const isIOS=!!root.ZJScriptable;
    let session, pending, request=0;
    function status(text,error=false) {
      message.textContent=text;
      message.classList.toggle('jot-failed',error);
    }
    function visible(...ids) {
      for (const name of ['Host','Share','Join','Consent','Done']) $('phone'+name).hidden=!ids.includes(name);
    }
    /* FILE_UI */
    function finish(s,text,error=false) {
      if (s!==session || s.ended) return;
      s.ended=true;
      clearTimeout(s.timer);
      clearTimeout(s.slow);
      s.answer?.(false);
      if(s.relay&&!s.host)s.relay.stop();
      clearTimeout(s.idle);
      clearTimeout(s.consent);
      visible('Done');
      $('phoneCode').value=$('phoneInput').value='';
      $('phoneQr').replaceChildren();
      status(text,error);
      if (s.host) {
        // Let the last HTTP reply drain before the Done button can close its socket.
        $('phoneDone').disabled=$('phoneClose').disabled=true;
        s.draining=true;
        setTimeout(()=>{
          if (s!==session) return;
          if(s.relay)s.relay.stop();else bridge.stop();
          s.draining=false;
          $('phoneDone').disabled=$('phoneClose').disabled=false;
        }, 500);
      }
    }
    function reset() {
      if (session) {
        clearTimeout(session.timer);
        clearTimeout(session.slow);
        session.relay?.stop();
        clearTimeout(session.idle);
        clearTimeout(session.consent);
        session.answer?.(false);
      }
      if (bridge) bridge.stop();
      files.forget();
      session=null;
      $('phoneDone').disabled=$('phoneClose').disabled=false;
      $('phoneCode').value=$('phoneInput').value='';
      $('phoneQr').replaceChildren();
    }
    function close() {
      if (session?.draining || files.locked()) return;
      if (session && !session.ended && session.active) return status('正在互传，请先等双方保存完成。');
      reset();
      closeDialog('phoneDialog');
    }
    dialog.addEventListener('cancel',e=>{ e.preventDefault();close(); });
    dialog.addEventListener('close',reset);
    $('phoneClose').onclick=$('phoneDone').onclick=close;
    document.addEventListener('visibilitychange',()=>{
      if(document.hidden && session?.host && session.active && !session.ended) {
        bridge.stop();
        session.answer?.(false);
        finish(session,'安卓端切到了后台。请保持亮屏，重新创建配对码。',true);
      }
    });

    function open() {
      reset();
      $('phoneMode').value='lan';
      mode();
      $('phoneModeLabel').hidden=state.readOnly||!state.initialized||!Native;
      $('phoneHelp').hidden=false;
      $('offlineTransfer').hidden=true;
      if (!Native || (!isIOS && !bridge)) {
        visible('Done');
        status('请从知径测试版安装包打开手机互传。',true);
      } else if (state.readOnly || !state.initialized) {
        visible('Done');
        status('笔记库尚未就绪或处于只读状态。',true);
      } else {
        visible(...(isIOS?['Join']:['Host','Join']));
        $('phoneHelp').textContent=isIOS
          ? '两台手机连同一 Wi-Fi。拍摄安卓显示的二维码或粘贴配对码。请允许 Scriptable 访问本地网络。VPN 需允许局域网访问。'
          : '两台手机连同一 Wi-Fi。由一台安卓创建配对码，另一台 iPhone 或安卓加入。两端请保持亮屏，VPN 需允许局域网访问。';
        if (bridge) {
          const list=JSON.parse(bridge.addresses());
          $('phoneAddress').replaceChildren(...list.map(ip=>new Option(ip,ip)));
          $('phoneAddressLabel').hidden=list.length<2;
          $('phoneStart').disabled=!list.length;
          if (!list.length) status('没有找到局域网地址，请连接 Wi-Fi 后重新打开。',true);
          else status('本机有 '+state.documents.filter(d=>!d.demo).length+' 份笔记。');
        } else status('本机有 '+state.documents.filter(d=>!d.demo).length+' 份笔记。');
      }
      showDialog('phoneDialog');
    }
    $('phoneTop').onclick=open;
    $('phoneFromLan').onclick=()=>{closeDialog('lanSyncDialog');open();};
    if (isIOS) {
      const photo=$('phonePhoto');
      $('phoneScan').hidden=false;
      $('phoneScan').onclick=()=>photo.click();
      photo.onchange=async()=>{
        const file=photo.files[0];
        photo.value='';
        if(!file) return;
        $('phoneInput').value='';
        $('phoneScan').disabled=true;
        status('正在本机识别二维码…');
        try {
          const code=await root.readZhijingCode(file);
          if (!session && dialog.open) {
            $('phoneInput').value=code;
            status('已识别。请点「开始双向同步」。');
          }
        } catch (e) {status(e.message,true);}
        finally { $('phoneScan').disabled=false; }
      };
    }
    $('phonePaste').onclick=async()=>{
      try { $('phoneInput').value=await Native.request('notes.paste') || ''; }
      catch { status('请长按输入框粘贴配对码。'); }
    };
    $('phoneCopy').onclick=async()=>{
      try { await Native.request('notes.copy',{text:$('phoneCode').value});status('已复制。配对码仅发给自己的设备。'); }
      catch { $('phoneCode').select();status('请手动复制选中的配对码。'); }
    };

    function begin(host) {
      const via=$('phoneMode').value==='relay';
      if(via&&!$('relayConsent').checked){status('请先阅读并勾选本次中转授权。',true);return null;}
      const s={host,active:!host,via};
      $('relayInfo').hidden=true;
      session=s;
      $('phoneModeLabel').hidden=true;
      visible();
      s.timer=setTimeout(()=>{
        s.answer?.(false);
        if (host) bridge.stop();
        finish(s,'配对已超时。请重新创建配对码再同步。',true);
      },600000);
      return s;
    }
    async function adapter(s) {
      const history=core.memory(isIOS ? await Native.request('peer.load') : JSON.parse(bridge.load()));
      function live() { if (session!==s || s.ended) throw Error('本次配对已结束。'); }
      function watch() {
        if(!s.host || !s.active) return;
        clearTimeout(s.idle);
        s.idle=setTimeout(()=>finish(s,'对方长时间没有响应，请核对笔记后重新配对。',true),75000);
      }
      live();
      return {
        history,
        snapshot(){ live();return state.documents; },
        progress(text){ live();watch();status(text); },
        async accept(their,ours){
          live();
          if (document.hidden) return false;
          visible('Consent');
          $('phoneCounts').textContent='对方有 '+their+' 份笔记，本机有 '+ours+' 份。请确认是你刚刚连接的设备。';
          status('请在 40 秒内确认。');
          return new Promise(resolve=>{
            s.answer=ok=>{
              clearTimeout(s.consent);
              s.answer=null;
              if (s===session && !s.ended) {s.active=ok;watch();visible();status(ok?'正在核对两边的笔记…':'已取消。');}
              resolve(ok);
            };
            $('phoneAccept').onclick=()=>s.answer?.(true);
            $('phoneReject').onclick=()=>s.answer?.(false);
            s.consent=setTimeout(()=>s.answer?.(false),40000);
          });
        },
        async commit(before,{changed,next}){
          live();
          return libraryWrite(async()=>{
            live();
            if (state.readOnly || state.documents!==before) throw Error('互传期间本机笔记发生变化，请重新同步。');
            if (!changed) return;
            await persistDocuments(next,{importUpdate:true});
            state.undoAvailable=true;
            setLibrary(next);
            refresh();
          });
        },
        async save(value) {
          live();
          if(isIOS) await Native.request('peer.save',{value});
          else if(!bridge.store(JSON.stringify(value))) throw Error('同步记录保存失败，请核对笔记。');
        },
        complete({changed,other,conflicts}) {
          finish(s,'双向同步完成 · 本机新增或更新 '+changed+' 份，对方 '+other+' 份。'+
            (conflicts?'另存冲突副本 '+conflicts+' 份，请搜索「冲突副本」。':''));
        },
        fail(text){finish(s,text,true);}
      };
    }

    $('phoneStart').onclick=async()=>{
      const s=begin(true);
      if(!s)return;
      try {
        const api=await adapter(s);
        let code;
        if(s.via){
          code=core.relayInvite();
          const pair=core.parse(code);
          s.handle=core.host(pair,api);
          status('正在连接加密中转…');
          s.relay=root.ZhijingRelay.connect(pair,true,s.handle,why=>finish(s,why,true));
          await s.relay.ready;
          if(session!==s||s.ended)return;
        }else{
          const ip=$('phoneAddress').value;
          const port=bridge.start(ip);
          if(!port) throw Error('无法开启连接，请检查 Wi-Fi，重新打开手机互传。');
          code=core.invite(ip,port);
          s.handle=core.host(core.parse(code),api);
        }
        $('phoneCode').value=code;
        const qr=root.qrcode(0,'M');
        qr.addData(code);
        qr.make();
        $('phoneQr').innerHTML=qr.createSvgTag({cellSize:4, margin:16, scalable:true});
        visible('Share');
        status(s.via?'中转已就绪。请让另一台同样选择「加密中转」。':'等待对方加入。若 VPN 阻止连接，请双方改选「加密中转」。');
      } catch(e) {finish(s,e.message,true);}
    };
    root.zjIncoming=async id=>{
      const s=session;
      let reply='';
      try {
        if (!s?.handle || s.ended) return;
        reply=JSON.stringify(await s.handle(JSON.parse(bridge.take(id))));
      } catch { if(s && !s.ended && !s.active) status('无法验证对方的配对码。请确认使用的是本次配对码。'); }
      finally { bridge.reply(id,reply); }
    };
    root.zjReceived=id=>{
      if (pending?.id!==id) return;
      const item=pending; pending=null;
      clearTimeout(item.timer);
      try { item.resolve(JSON.parse(bridge.response())); }
      catch { item.reject(Error('连接中断。请检查两台手机的网络并重新配对。')); }
    };
    function post(pair,packet) {
      if(isIOS) return Native.request('peer.post',{host:pair.host,port:pair.port,packet});
      return new Promise((resolve,reject)=>{
        const id=++request;
        if (!bridge.send(id,pair.host,pair.port,JSON.stringify(packet))) return reject(Error('上一轮连接仍在结束，请稍后重试。'));
        pending={id,resolve,reject,timer:setTimeout(()=>{pending=null;reject(Error('等待另一台手机超时。'));},75000)};
      });
    }
    $('phoneConnect').onclick=async()=>{
      let pair;
      try { pair=core.parse($('phoneInput').value); }
      catch (e) { status(e.message,true);return; }
      if(!!pair.relay!==($('phoneMode').value==='relay')){
        status('配对码和方式不匹配。请双方选择'+(pair.relay?'「加密中转」':'「同一 Wi-Fi 直连」')+'后重新扫码。',true);return;
      }
      const s=begin(false);
      if(!s)return;
      try {
        if(s.via){
          status('正在连接加密中转…');
          s.relay=root.ZhijingRelay.connect(pair,false,null,why=>finish(s,why,true));
          await s.relay.ready;
        }
        const api=await adapter(s);
        let first=true;
        await core.join(pair,api,async packet=>{
          if(s.via)return s.relay.post(packet);
          if(first){
            status('正在连接安卓，请在收到提示后确认…');
            s.slow=setTimeout(()=>{if(session===s&&!s.ended)status('若安卓没有确认提示，请检查 VPN 是否允许局域网，或改用加密中转。');},6500);
          }
          try{return await post(pair,packet);}
          catch(e){if(first)throw Error('未收到安卓响应。确认同一 Wi-Fi 和本地网络权限。VPN 阻断时请双方选「加密中转」或「离线加密包」。');throw e;}
          finally{first=false;clearTimeout(s.slow);}
        });
      } catch(e) { finish(s,e.message+' 请核对双方笔记，必要时重新互传。',true); }
    };
  }
  root.ZhijingPeerUI={install};
})(globalThis);
