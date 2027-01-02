(function(){
const prelude=String.raw`
const __cache=new Map(),__listeners=new Map();
function el(n){
 if(!n)return null;
 if(__cache.has(n))return __cache.get(n);
 const call=(op,...a)=>JSON.parse(__dom(JSON.stringify([n,op,...a])))
 const obj={
 querySelector:s=>el(call('find',s)),querySelectorAll:s=>call('all',s).map(el),
 addEventListener:(t,f)=>{const k=n+':'+t;__listeners.set(k,[...(__listeners.get(k)||[]),f]);call('listen',t)},
 setAttribute:(k,v)=>call('attr',k,String(v)),getAttribute:k=>call('get',k),
 classList:{add:k=>call('class','add',k),remove:k=>call('class','remove',k),toggle:(...a)=>call('class','toggle',...a),contains:k=>call('class','contains',k)},
 style:new Proxy({},{set(_,k,v){call('style',k,v);return true}})
 };
 for(const k of ['innerHTML','textContent','className','value','checked','disabled','id','min','max','hidden','innerText'])Object.defineProperty(obj,k,{get:()=>call('read',k),set:v=>call('write',k,v)});
 for(const t of ['click','input','change'])Object.defineProperty(obj,'on'+t,{set:f=>{__listeners.set(n+':'+t,[f]);call('listen',t)}});
 __cache.set(n,obj);return obj;
}
const document={getElementById:id=>el(JSON.parse(__dom(JSON.stringify([0,'id',id])))),querySelector:s=>el(1).querySelector(s),querySelectorAll:s=>el(1).querySelectorAll(s),body:el(1),addEventListener:(k,f)=>{if(k==='DOMContentLoaded')__listeners.set('ready',[f])}};
const window=globalThis,console={log(){},warn(){},error(){}};
function __fire(n,t){for(const fn of __listeners.get(n+':'+t)||[])fn.call(el(n),{type:t,target:el(n),currentTarget:el(n),preventDefault(){}})}
`
const safe=(s,svg=false)=>{
 const config={SANITIZE_NAMED_PROPS:true,ALLOWED_TAGS:'div section main article p h1 h2 h3 h4 h5 span label input button small strong em b i u br hr table tr th td tbody thead select option output svg g line polyline polygon path rect circle ellipse text tspan defs marker linearGradient stop'.split(' '),ALLOWED_ATTR:'id class type min max step value disabled checked selected title style width height viewBox d x y x1 x2 y1 y2 dx dy r cx cy rx ry fill stroke stroke-width stroke-linecap stroke-linejoin stroke-dasharray text-anchor font-size font-weight points transform opacity'.split(' '),ALLOW_DATA_ATTR:false,FORBID_TAGS:['a','script','style','iframe','form','object','embed','base','meta','link','foreignObject','animate','set','use','image','img','audio','video','source','inputscript'],FORBID_ATTR:['href','xlink:href','src','srcset','action','formaction','target','autofocus','name','is']}
 if(/(?:url|image|src)\s*\(|@import|\\|\/\*/i.test(s))throw Error('仅支持本地绘图')
 const data=window.ZJRuntime.clean.sanitize(svg?'<svg>'+s+'</svg>':s,config)
 return svg?data.replace(/^<svg[^>]*>|<\/svg>$/g,''):data
}
window.ZJLab=function(raw,auto){
 const box=document.createElement('section'),toggle=document.createElement('button'),msg=document.createElement('small')
 box.className='inp-block z-lab';toggle.type='button';toggle.className='inp-button';toggle.textContent='运行 HTML 实验'
 const source=document.createElement('details'),title=document.createElement('summary'),code=document.createElement('pre')
 title.textContent='实验操作与源码';code.textContent=raw;source.append(title,toggle,code);box.append(msg,source)
 let frame,vm,observer,epoch=0
 function stop(){
  epoch++;observer?.disconnect();frame?.remove();frame=null
  if(vm?.alive)vm.dispose()
  vm=null;toggle.textContent='运行 HTML 实验';box.prepend(toggle)
 }
 function fail(e){stop();msg.textContent=' 无法运行该实验 · '+String(e.message||e).slice(0,130)}
 async function start(){
  observer?.disconnect();const token=++epoch
  if(raw.length>180000)throw Error('单个实验不能超过 18 万字符')
  msg.textContent=' 正在加载…';toggle.textContent='停止实验'
  const Q=await window.ZJRuntime.get()
  if(token!==epoch)return
  const f=frame=document.createElement('div')
  f.style.cssText='display:block;contain:content;isolation:isolate;overflow:auto;max-height:85vh;background:white;color:#20374e;white-space:normal'
  box.insertBefore(f,source)
  const doc=f.attachShadow({mode:'open'}),body=document.createElement('div')
  doc.append(body)
  for(const type of ['click','input','change','keydown'])f.addEventListener(type,e=>e.stopPropagation())
  try{
    let js='',css=''
    const markup=raw.replace(/<script\b[^>]*>([\s\S]*?)<\/script\s*>/gi,(_,s)=>{js+=s+'\n;\n';return ''}).replace(/<style\b[^>]*>([\s\S]*?)<\/style\s*>/gi,(_,s)=>{css+=s+'\n';return ''})
    css=css.replace(/\/\*[\s\S]*?\*\//g,'')
    if(/:host|::slotted|@(?:import|font-face|namespace)|(?:url|image|src|image-set)\s*\(|\\|\/\*/i.test(css))throw Error('仅支持本地样式')
    const sheet=document.createElement('style');sheet.textContent='body{margin:0;font:15px system-ui;overflow-wrap:anywhere}*{box-sizing:border-box}svg{max-width:100%}'+css;doc.prepend(sheet)
    // DOMPurify protects its parsing document with user-content- IDs.
    // Restore local IDs only after insertion into this lab's isolated shadow tree.
    function fill(node,text){
      node.innerHTML=safe(text,node.namespaceURI==='http://www.w3.org/2000/svg')
      for(const el of node.querySelectorAll('[id^="user-content-"]'))el.id=el.id.slice(13)
    }
    fill(body,markup)
    let missing=''
    function lookup(el,key){
      if(!el)missing=String(key).slice(0,90)
      return id(el)
    }
    const nodes=[null,body],events=new Set()
    function id(node){if(!node)return 0;if(nodes.length>2000)throw Error('节点过多');const old=nodes.indexOf(node);return old<0?nodes.push(node)-1:old}
    let deadline,budget
    vm=Q.newContext()
    vm.runtime.setMemoryLimit(16*1024*1024);vm.runtime.setMaxStackSize(512*1024)
    vm.runtime.setInterruptHandler(()=>performance.now()>deadline)
    function run(s){
     missing='';deadline=performance.now()+350;budget=500000
     const r=vm.evalCode(s)
     if(r.error){const e=vm.getProp(r.error,'message');const detail=vm.typeof(e)==='string'?vm.getString(e):'运行中断';e.dispose();r.error.dispose();if(missing&&/null|undefined/.test(detail))throw Error('找不到元素 '+missing+'，请核对 HTML 与脚本中的名称是否一致、代码是否完整。');throw Error(detail||'请检查脚本语法和支持的接口')}
     r.value.dispose()
    }
    function dispatch(n,op,a,b,c){
     if(!Number.isInteger(n)||performance.now()>deadline)throw Error('超时')
     const node=nodes[n]
     if(op==='id')return lookup(doc.getElementById(a),'#'+a)
     if(!node)throw Error('节点不存在')
     const props=['innerHTML','textContent','className','value','checked','disabled','id','min','max','hidden','innerText']
     if(op==='find')return lookup(node.querySelector(a),a)
     if(op==='all')return Array.from(node.querySelectorAll(a),id)
     if(op==='read'&&props.includes(a))return node[a]
     if(op==='write'&&props.includes(a)){
      if(a==='innerHTML')fill(node,String(b))
      else node[a]=b
     }
     if((op==='attr'||op==='style')&&/(?:url|image|src)\s*\(|\\|\/\*/i.test(String(b)))throw Error('不支持外部地址')
     if(op==='attr'&&/^(?:x|y|cx|cy|r|width|height|fill|stroke|stroke-width|transform|d|points|class|viewBox|opacity|value)$/i.test(a))node.setAttribute(a,b)
     if(op==='get')return node.getAttribute(a)
     if(op==='class'&&['add','remove','toggle','contains'].includes(a))return c===undefined?node.classList[a](b):node.classList[a](b,c)
     if(op==='style'&&typeof a==='string'&&/^[a-zA-Z]+$/.test(a))node.style.setProperty(a.replace(/[A-Z]/g,m=>'-'+m.toLowerCase()),String(b))
     if(op==='listen'&&['input','click','change'].includes(a)&&!events.has(n+a)){
      events.add(n+a)
      node.addEventListener(a,()=>{if(token===epoch)try{run('__fire('+n+',"'+a+'")')}catch(e){fail(e)}})
     }
     return null
    }
    const bridge=vm.newFunction('__dom',arg=>{
     const str=vm.typeof(arg)==='string'?vm.getString(arg):'[]'
     if((budget-=str.length+100)<0)throw Error('更新过多')
     return vm.newString(JSON.stringify(dispatch(...JSON.parse(str))??null))
    })
    vm.setProp(vm.global,'__dom',bridge);bridge.dispose()
    run(prelude+'\n'+js+'\n;for(const f of __listeners.get("ready")||[])f();if(typeof window.onload==="function")window.onload();')
    msg.textContent='';source.insertBefore(toggle,code);source.open=false
   }catch(e){fail(e)}
 }
 toggle.onclick=()=>{if(toggle.textContent==='停止实验'){stop();msg.textContent=''}else start().catch(fail)}
 box.prepend(toggle)
 if(auto)queueMicrotask(()=>{if(box.isConnected)start().catch(fail)})
 else if(typeof IntersectionObserver==='function'){
  observer=new IntersectionObserver(entries=>{
   if(entries.some(e=>e.isIntersecting)&&!vm&&box.isConnected){
    observer.disconnect();start().catch(fail)
   }
  },{rootMargin:'180px'})
  observer.observe(box)
 }
 return {box,stop}
}
})()
