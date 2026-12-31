const zj={};
/* INP v1 interpreter adapted from the existing InteractNote 0.3 runtime. */
(function(root){
'use strict';
const own=(o,k)=>Object.prototype.hasOwnProperty.call(o,k), isObj=x=>x!==null&&typeof x==='object'&&!Array.isArray(x), num=x=>typeof x==='number'&&Number.isFinite(x)&&Math.abs(x)<=1e12, scalar=x=>typeof x==='boolean'||num(x)||typeof x==='string'&&x.length<=4096;
const badKeys=new Set(['__proto__','constructor','prototype']);
const fail=s=>{throw Error(s)}, check=(b,s)=>{if(!b)fail(s)}, bytes=s=>new TextEncoder().encode(s).length;
function strictJSON(s,max=131072,depthLimit=40){check(bytes(s)<=max,'内容超过大小限制');let i=0,nodes=0;const numberToken=/(?:true|false|null|-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?)/y;const ws=()=>{while(/[\x20\t\r\n]/.test(s[i]||'!'))i++};function str(){check(s[i]==='"','期待字符串，位置 '+i);const st=i++;while(i<s.length){const c=s[i++];if(c==='\\'){i++;continue}if(c==='"'){return JSON.parse(s.slice(st,i))}}fail('字符串未结束')}
function read(d){ws();check(d<=depthLimit&&++nodes<=150000,'JSON 嵌套或节点超限');const c=s[i];if(c==='"')return str();if(c==='{'){i++;const o=Object.create(null);ws();if(s[i]==='}'){i++;return o}while(true){ws();const k=str();check(!badKeys.has(k)&&!own(o,k),'危险或重复键：'+k);ws();check(s[i++]===':','缺少冒号');o[k]=read(d+1);ws();const a=s[i++];if(a==='}')return o;check(a===',','期待逗号或右花括号')}}if(c==='['){i++;const a=[];ws();if(s[i]===']'){i++;return a}while(true){a.push(read(d+1));ws();const t=s[i++];if(t===']')return a;check(t===',','期待逗号或右方括号')}}numberToken.lastIndex=i;const m=numberToken.exec(s);check(m,'无效 JSON，位置 '+i);i=numberToken.lastIndex;const v=JSON.parse(m[0]);check(typeof v!=='number'||Number.isFinite(v),'非有限数值');return v}const out=read(0);ws();check(i===s.length,'JSON 尾部存在多余内容');return out}
const nameOk=s=>typeof s==='string'&&/^[A-Za-z][A-Za-z0-9_]{0,47}$/.test(s)&&!badKeys.has(s), idOk=s=>typeof s==='string'&&/^[A-Za-z0-9_-]{1,80}$/.test(s)&&!badKeys.has(s), strOk=(s,l=4096)=>typeof s==='string'&&s.length<=l;
function fields(o,allowed,required=[]){check(isObj(o),'期待对象');for(const k of Object.keys(o))check(allowed.includes(k),'不支持字段：'+k);for(const k of required)check(own(o,k),'缺少字段：'+k)}
const typeOf=x=>typeof x;
const ops={eq:[2,2],ne:[2,2],lt:[2,2],lte:[2,2],gt:[2,2],gte:[2,2],and:[2,32],or:[2,32],not:[1,1],add:[2,32],sub:[2,2],mul:[2,32],div:[2,2],min:[1,32],max:[1,32],abs:[1,1],round:[1,1],floor:[1,1],mod:[2,2],sin:[1,1],cos:[1,1],sqrt:[1,1],pow:[2,2],if:[3,3],concat:[1,32],format:[2,2]};
function exprType(e,defs,d=0){check(d<=16,'表达式深度超过 16');if(scalar(e))return typeof e;check(isObj(e),'非法表达式');if(own(e,'var')){fields(e,['var'],['var']);check(typeof e.var==='string'&&own(defs,e.var),'未知变量：'+e.var);const v=defs[e.var];return v.type==='enum'?typeof v.choices[0]:v.type}fields(e,['op','args'],['op','args']);check(typeof e.op==='string'&&own(ops,e.op),'不支持运算符：'+e.op);const [lo,hi]=ops[e.op];check(Array.isArray(e.args)&&e.args.length>=lo&&e.args.length<=hi,'参数数量错误：'+e.op);const t=e.args.map(a=>exprType(a,defs,d+1)), all=x=>t.every(v=>v===x);switch(e.op){case 'eq':case 'ne':check(t[0]===t[1],'比较两侧类型不一致');return 'boolean';case 'lt':case 'lte':case 'gt':case 'gte':check(all('number'),'比较需要数字');return 'boolean';case 'and':case 'or':case 'not':check(all('boolean'),'逻辑运算需要布尔值');return 'boolean';case 'if':check(t[0]==='boolean'&&t[1]===t[2],'if 条件/分支类型错误');return t[1];case 'concat':return 'string';case 'format':check(all('number'),'format 需要数字');return 'string';default:check(all('number'),'数值运算需要数字');return 'number'}}
function evaluate(e,s,budget={left:RENDER_BUDGET},d=0){check(--budget.left>=0&&d<=16,'计算预算超限');if(scalar(e))return e;if(own(e,'var'))return s[e.var];const get=i=>evaluate(e.args[i],s,budget,d+1);if(e.op==='if')return get(0)?get(1):get(2);if(e.op==='and')return e.args.every((_,i)=>get(i));if(e.op==='or')return e.args.some((_,i)=>get(i));const a=e.args.map((_,i)=>get(i));let r;switch(e.op){case'eq':r=a[0]===a[1];break;case'ne':r=a[0]!==a[1];break;case'lt':r=a[0]<a[1];break;case'lte':r=a[0]<=a[1];break;case'gt':r=a[0]>a[1];break;case'gte':r=a[0]>=a[1];break;case'not':r=!a[0];break;case'add':r=a.reduce((x,y)=>x+y,0);break;case'sub':r=a[0]-a[1];break;case'mul':r=a.reduce((x,y)=>x*y,1);break;case'div':check(a[1]!==0,'除零');r=a[0]/a[1];break;case'min':r=Math.min(...a);break;case'max':r=Math.max(...a);break;case'abs':r=Math.abs(a[0]);break;case'round':r=Math.round(a[0]);break;case'floor':r=Math.floor(a[0]);break;case'mod':check(a[1]!==0,'除零');r=a[0]%a[1];break;case'sin':r=Math.sin(a[0]);break;case'cos':r=Math.cos(a[0]);break;case'sqrt':r=Math.sqrt(a[0]);break;case'pow':r=Math.pow(a[0],a[1]);break;case'concat':r=a.map(String).join('');break;case'format':check(Number.isInteger(a[1])&&a[1]>=0&&a[1]<=6,'小数位必须为 0–6');r=a[0].toFixed(a[1]);break;default:fail('未知运算')}check(scalar(r),'计算结果超限');return r}
function validValue(def,v){switch(def.type){case'boolean':return typeof v==='boolean';case'number':return num(v)&&(def.min===undefined||v>=def.min)&&(def.max===undefined||v<=def.max)&&(!def.step||Math.abs((v-(def.min??0))/def.step-Math.round((v-(def.min??0))/def.step))<1e-7);case'string':return strOk(v,def.maxLength??4096);case'enum':return def.choices.includes(v);default:return false}}
const svgSpecific={line:['x1','y1','x2','y2'],rect:['x','y','width','height','rx','ry'],circle:['cx','cy','r'],path:['d'],text:['x','y','value','fontSize','fontWeight','textAnchor'],g:['children'],polyline:['points'],polygon:['points']}, commonAttrs=['fill','stroke','strokeWidth','opacity','fillOpacity','strokeOpacity','strokeLinecap','strokeLinejoin','visible','translateX','translateY','rotation','scale','pivotX','pivotY','transform'];
const svgNumbers=new Set(['x','y','x1','x2','y1','y2','cx','cy','r','width','height','rx','ry','strokeWidth','opacity','fillOpacity','strokeOpacity','fontSize','translateX','translateY','rotation','scale','pivotX','pivotY']);
const transformArgs = new Map([['translate',[1,2]],['rotate',[1,3]],['scale',[1,2]],['skewX',[1]],['skewY',[1]],['matrix',[6]]]);
function svgTransform(value) {
  check(typeof value === 'string' && value.length <= 640,'SVG transform 格式无效');
  if (value.trim() === 'none' || !value.trim()) return '';
  const items = [];
  const command = /(translate|rotate|scale|skewX|skewY|matrix)\s*\(([^()]*)\)/y;
  const numeric = /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?$/i;
  let rest = value.trim();
  while (rest.length) {
    command.lastIndex = 0;
    const match = command.exec(rest);
    check(match && items.length < 12,'SVG transform 仅接受有限的平移、旋转、缩放、倾斜和矩阵');
    const [, name, raw] = match;
    const args = raw.trim().split(/(?:\s*,\s*|\s+)/);
    check(transformArgs.get(name).includes(args.length) && args.every(arg => numeric.test(arg) && Math.abs(Number(arg)) <= 10000),'SVG transform 数值或参数个数无效');
    items.push(name+'('+args.map(Number).join(' ')+')');
    const tail = rest.slice(match[0].length);
    check(!tail || /^[\s,]/.test(tail),'SVG transform 缺少分隔');
    rest = tail.trim().replace(/^,\s*/,'');
  }
  return items.join(' ');
}
const colors=new Set(['none','black','white','red','green','blue','gray','grey','yellow','orange','purple','transparent','currentColor','navy','teal','pink','brown','silver','lime','aqua']);
function svgVal(k,v){if(k==='transform')return svgTransform(v);if(svgNumbers.has(k)){check(num(v)&&Math.abs(v)<=10000,'SVG '+k+' 坐标/数值越界');if(k.toLowerCase().includes('opacity'))check(v>=0&&v<=1,'透明度越界');if(['r','width','height','rx','ry','strokeWidth','fontSize'].includes(k))check(v>=0,'SVG 尺寸为负');return String(v)}if(k==='fill'||k==='stroke'){check(typeof v==='string'&&(colors.has(v)||/^#(?:[0-9a-f]{3}|[0-9a-f]{4}|[0-9a-f]{6}|[0-9a-f]{8})$/i.test(v)),'不安全的颜色');return v}if(k==='d'){check(strOk(v,8192)&&/^[MmZzLlHhVvCcSsQqTtAa0-9eE.,+\-\s]*$/.test(v),'SVG path 非法');return v}if(k==='points'){check(strOk(v,8192)&&/^[0-9eE.,+\-\s]*$/.test(v),'SVG points 非法');return v}if(k==='fontWeight'){check(['normal','bold','400','500','600','700',400,500,600,700].includes(v),'fontWeight 非法');return String(v)}if(k==='textAnchor'){check(['start','middle','end'].includes(v),'textAnchor 非法');return v}if(k==='strokeLinecap'){check(['butt','round','square'].includes(v),'strokeLinecap 非法');return v}if(k==='strokeLinejoin'){check(['miter','round','bevel'].includes(v),'strokeLinejoin 非法');return v}if(k==='value'){check(scalar(v),'文字非法');return String(v)}fail('SVG 属性非法：'+k)}

const CONTROL_TYPES=Object.freeze({
  toggle:'boolean', switch:'boolean', checkbox:'boolean', select:'enum',
  radio:'enum', segmented:'enum', tabs:'enum', slider:'number',
  number:'number', textInput:'string'
});
const CHARTS=['line','bar','pie','scatter','wave'];
const TIMER_TICKS=1200;
const RENDER_BUDGET=20000;

function validateActions(actions, defs, typ) {
  check(Array.isArray(actions)&&actions.length>0&&actions.length<=32,'动作超限或为空');
  for(const a of actions){
    check(isObj(a),'动作无效');
    if(a.type==='reset'){
      fields(a,['type','var','vars'],['type']);
      check(!(own(a,'var')&&own(a,'vars')),'reset 变量字段冲突');
      if(own(a,'var'))check(typeof a.var==='string'&&own(defs,a.var),'reset 未知变量');
      if(own(a,'vars'))check(Array.isArray(a.vars)&&a.vars.length<=64&&a.vars.every(k=>typeof k==='string'&&own(defs,k)),'reset 未知变量');
      continue;
    }
    check(a.type==='set'||a.type==='toggle','未知动作：'+a.type);
    const keys=a.type==='set'?['type','var','value']:['type','var'];
    fields(a,keys,keys);
    check(typeof a.var==='string'&&own(defs,a.var),'动作引用未知变量：'+a.var);
    if(a.type==='set')typ(a.value,defs[a.var].type==='enum'?typeof defs[a.var].choices[0]:defs[a.var].type);
    else check(defs[a.var].type==='boolean','toggle 需布尔值');
  }
}

function validateSeries(view, typ) {
  check(CHARTS.includes(view.kind),'未知图表类型');
  check(Array.isArray(view.points)&&view.points.length>=1&&view.points.length<=96,'图表需要 1–96 个点');
  check(!own(view,'label')||strOk(view.label,200),'图表标题无效');
  for(const point of view.points){
    fields(point,['x','y','label','color'],['y']);
    typ(point.y,'number');
    if(own(point,'x'))typ(point.x,'number');
    if(own(point,'label'))typ(point.label,'string');
    if(own(point,'color')){
      typ(point.color,'string');
      if(scalar(point.color))svgVal('fill',point.color);
    }
  }
}

function validateSpec(raw){const p=strictJSON(raw);fields(p,['version','id','title','description','state','controls','view','fallback','remember','timer','tags'],['version','id','title','state','controls','view','fallback']);check(p.version===1,'UNSUPPORTED_VERSION：仅支持 INP v1');check(idOk(p.id)&&strOk(p.title,200)&&p.title.length>0&&strOk(p.fallback),'id、title 或 fallback 无效');check(!own(p,'description')||strOk(p.description),'description 无效');check(isObj(p.state)&&Object.keys(p.state).length<=64,'状态变量超过 64 或格式错误');const defs=p.state;for(const [k,v] of Object.entries(defs)){check(nameOk(k)&&isObj(v),'状态名称无效：'+k);const t=v.type;const opt=t==='number'?['min','max','step']:t==='enum'?['choices']:t==='string'?['maxLength']:[];check(['boolean','number','enum','string'].includes(t),'未知状态类型');fields(v,['type','initial',...opt],['type','initial',...(t==='enum'?['choices']:[])]);if(t==='number'){for(const q of opt)if(own(v,q))check(num(v[q]),q+' 非法');check((v.min??-1e12)<=(v.max??1e12)&&(!own(v,'step')||v.step>0),'数值边界非法')}if(t==='string'&&own(v,'maxLength'))check(Number.isInteger(v.maxLength)&&v.maxLength>=0&&v.maxLength<=4096,'maxLength 非法');if(t==='enum'){check(Array.isArray(v.choices)&&v.choices.length>0&&v.choices.length<=64&&v.choices.every(x=>scalar(x)&&typeof x===typeof v.choices[0])&&new Set(v.choices).size===v.choices.length,'enum choices 无效')}check(validValue(v,v.initial),'初始值非法：'+k)}
const typ=(e,w)=>{const t=exprType(e,defs);check(!w||t===w,'表达式类型应为 '+w);return t};

check(!own(p,'remember')||typeof p.remember==='boolean','remember 必须是布尔值');
check(!own(p,'tags')||Array.isArray(p.tags)&&p.tags.length<=16&&p.tags.every(x=>strOk(x,80)),'标签格式错误');
if(p.timer!==undefined){
  fields(p.timer,['interval','actions','while'],['interval','actions']);
  check(Number.isInteger(p.timer.interval)&&p.timer.interval>=80&&p.timer.interval<=10000,'播放间隔为 80–10000 毫秒');
  validateActions(p.timer.actions,defs,typ);
  if(own(p.timer,'while'))typ(p.timer.while,'boolean');
}
check(Array.isArray(p.controls)&&p.controls.length<=64,'控件超过 64');
let choiceCount=0;
for(const c of p.controls){
  check(isObj(c)&&strOk(c.label,200),'控件格式无效');
  if(own(c,'visible'))typ(c.visible,'boolean');
  if(c.type==='button'){
    fields(c,['type','label','actions','visible'],['type','label','actions']);
    validateActions(c.actions,defs,typ);
    continue;
  }
  check(typeof c.type==='string'&&own(CONTROL_TYPES,c.type),'不支持控件：'+c.type);
  fields(c,['type','label','bind','visible'],['type','label','bind']);
  check(typeof c.bind==='string'&&own(defs,c.bind),'控件绑定不存在：'+c.bind);
  check(defs[c.bind].type===CONTROL_TYPES[c.type],'控件与变量类型不匹配');
  if(defs[c.bind].type==='enum'){
    choiceCount+=defs[c.bind].choices.length;
    check(choiceCount<=256,'组件中的选项总数超过 256');
  }
  if(c.type==='slider')check(own(defs[c.bind],'min')&&own(defs[c.bind],'max'),'slider 需要 min/max');
}
let count=0;function walk(v,svg=false,d=0){check(++count<=512&&d<=16&&isObj(v),'视图超限或格式错误');if(own(v,'visible'))typ(v.visible,'boolean');if(svg){check(typeof v.type==='string'&&own(svgSpecific,v.type),'UNSUPPORTED_NODE：SVG '+v.type);fields(v,['type',...svgSpecific[v.type],...commonAttrs],['type']);for(const [k,x] of Object.entries(v)){if(['type','visible','children'].includes(k))continue;typ(x,svgNumbers.has(k)?'number':['fill','stroke','d','points','strokeLinecap','strokeLinejoin','textAnchor','transform'].includes(k)?'string':null);if(scalar(x))svgVal(k,x)}if(v.type==='g'){check(Array.isArray(v.children),'g 缺少 children');v.children.forEach(c=>walk(c,true,d+1))}if(v.type==='text')check(own(v,'value'),'SVG text 缺少 value');return}const base=['type','visible'];switch(v.type){
case 'formula':
  fields(v,[...base,'value'],['type','value']); typ(v.value,'string'); break;
case 'progress':
  fields(v,[...base,'label','value','max'],['type','label','value']);
  check(strOk(v.label,200),'进度条标题无效'); typ(v.value,'number');
  if(own(v,'max'))typ(v.max,'number'); break;
case 'light':
  fields(v,[...base,'label','value','color'],['type','label','value']);
  check(strOk(v.label,200),'指示灯标题无效');typ(v.value,'boolean');
  if(own(v,'color')) {typ(v.color,'string');if(scalar(v.color))svgVal('fill',v.color);}
  break;
case 'table':
  fields(v,[...base,'headers','rows'],['type','headers','rows']);
  check(Array.isArray(v.headers)&&v.headers.length>0&&v.headers.length<=12&&v.headers.every(text=>strOk(text,200)),'表头需有 1–12 列');
  check(Array.isArray(v.rows)&&v.rows.length<=64,'表格最多有 64 行');
  count+=(v.rows.length+1)*v.headers.length;
  check(count<=512,'视图超限');
  for(const row of v.rows){check(Array.isArray(row)&&row.length===v.headers.length,'表格列数不一致');row.forEach(cell=>typ(cell));}
  break;
case 'details':
  fields(v,[...base,'label','children','open'],['type','label','children']);
  check(strOk(v.label,200)&&Array.isArray(v.children)&&(!own(v,'open')||typeof v.open==='boolean'),'折叠区格式无效');
  v.children.forEach(child=>walk(child,false,d+1));break;
case 'chart':
  fields(v,[...base,'kind','label','points'],['type','kind','points']);
  validateSeries(v,typ);
  count+=v.points.length;
  check(count<=512,'视图超限');
  break;
case'text':fields(v,[...base,'value'],['type','value']);typ(v.value);break;case'metric':case'status':fields(v,[...base,'label','value',...(v.type==='metric'?['unit']:[])],['type','label','value']);check(strOk(v.label,200)&&(!own(v,'unit')||strOk(v.unit,40)),'label/unit 无效');typ(v.value);break;case'stack':fields(v,[...base,'direction','children'],['type','direction','children']);check(['horizontal','vertical'].includes(v.direction)&&Array.isArray(v.children),'stack 格式错误');v.children.forEach(x=>walk(x,false,d+1));break;case'svg':fields(v,[...base,'viewBox','children'],['type','viewBox','children']);check(Array.isArray(v.viewBox)&&v.viewBox.length===4&&v.viewBox.every(x=>num(x)&&Math.abs(x)<=10000)&&v.viewBox[2]>0&&v.viewBox[3]>0&&Array.isArray(v.children),'SVG viewBox/children 无效');v.children.forEach(x=>walk(x,true,d+1));break;case'spacer':fields(v,base,['type']);break;default:fail('UNSUPPORTED_NODE：'+v.type)}}check(Array.isArray(p.view),'view 需数组');p.view.forEach(x=>walk(x));return p}
const initial=p=>Object.assign(Object.create(null),Object.fromEntries(Object.entries(p.state).map(([k,v])=>[k,v.initial])));
function applyActions(p,state,actions){const s=Object.assign(Object.create(null),state),b={left:RENDER_BUDGET};for(const a of actions){if(a.type==='reset'){for(const k of (a.var?[a.var]:a.vars??Object.keys(p.state)))s[k]=p.state[k].initial}else{const v=a.type==='toggle'?!s[a.var]:evaluate(a.value,s,b);check(validValue(p.state[a.var],v),'非法动作值：'+a.var);s[a.var]=v}}return s}

  const api=Object.freeze({validateSpec,strictJSON,initial,evaluate,applyActions,validValue,svgVal,CONTROL_TYPES,CHARTS,TIMER_TICKS,RENDER_BUDGET});
  
  root.ZhijingINP=api;
})(zj);

(function (root) {
  'use strict';
  const INP = root.ZhijingINP || (typeof require === 'function' ? require('./inp-runtime.js') : null);
  const LANGUAGES = Object.freeze(['interactive', 'inp', 'interactive-html']);
  const EMPTY = Object.freeze({ titles: [], descriptions: [], controls: [], variables: [], svg: [], tags: [] });
  const MAX_BLOCKS = 24;

  // Keep offsets in Markdown lines. Only root-level fences use the protocol.
  function scanFences(markdown) {
    const lines = String(markdown).replace(/\r\n?/g, '\n').split('\n');
    lines[0] = lines[0].replace(/^\uFEFF/, '');
    const blocks = [];
    let open;
    let inFormula = false;
    const yaml = lines[0].trim() === '---'
      ? lines.findIndex((line, i) => i > 0 && /^(?:---|\.\.\.)\s*$/.test(line)) : -1;
    for (let i = yaml + 1; i < lines.length; i++) {
      const line = lines[i];
      if (open) {
        const end = /^ {0,3}(\x60+|~+)[ \t]*$/.exec(line);
        if (!end || end[1][0] !== open.marker[0] || end[1].length < open.marker.length) continue;
        if (LANGUAGES.includes(open.language)) {
          blocks.push({ ...open, end: i + 1, raw: lines.slice(open.start + 1, i).join('\n'), closed: true });
        }
        open = undefined;
        continue;
      }
      if (/^ {0,3}\$\$\s*$/.test(line)) { inFormula = !inFormula; continue; }
      if (inFormula) continue;
      const match = /^ {0,3}(\x60{3,}|~{3,})[ \t]*(.*)$/.exec(line);
      if (match) open = { start: i, marker: match[1], language: match[2].trim().split(/\s+/)[0].toLowerCase() };
    }
    if (open && LANGUAGES.includes(open.language)) {
      blocks.push({ ...open, end: lines.length, raw: lines.slice(open.start + 1).join('\n'), closed: false });
    }
    return { lines, blocks };
  }

  function metadata(spec) {
    const titles = [spec.title], descriptions = [spec.description, spec.fallback].filter(Boolean);
    const controls = spec.controls.map(control => control.label);
    const variables = Object.keys(spec.state), svg = [], tags = spec.tags || [];
    function staticParts(expression, target) {
      if (typeof expression === 'string') target.push(expression);
      else if (expression?.op === 'if') expression.args.slice(1).forEach(part => staticParts(part, target));
      else if (expression?.op === 'concat') expression.args.forEach(part => staticParts(part, target));
    }
    function walk(view, inSVG = false) {
      if (view.type === 'text') staticParts(view.value, inSVG ? svg : descriptions);
      if (typeof view.label === 'string') controls.push(view.label);
      if (view.headers) descriptions.push(...view.headers);
      if (view.rows) view.rows.forEach(row => row.forEach(cell => staticParts(cell, descriptions)));
      if (view.points) view.points.forEach(point => staticParts(point.label, descriptions));
      view.children?.forEach(child => walk(child, inSVG || view.type === 'svg'));
    }
    spec.view.forEach(view => walk(view));
    return { titles, descriptions, controls, variables, svg, tags };
  }

  function inspect(block) {
    if (block.language === 'interactive-html') {
      return { error: '此版本以源码形式保留 interactive-html。当前环境无法验证任意脚本的隔离和强制停止。' };
    }
    if (!block.closed) return { error: '缺少结束围栏。' };
    try { return { spec: INP.validateSpec(block.raw) }; }
    catch (error) {
      const offset = /位置 (\d+)/.exec(error.message);
      const relative = offset ? block.raw.slice(0, Number(offset[1])).split('\n').length : 0;
      return { error: error.message, relative };
    }
  }

  function project(markdown) {
    const { lines, blocks } = scanFences(markdown);
    if (!blocks.length) return { markdown, has: false, raw: '', ...EMPTY };
    const fields = Object.fromEntries(Object.keys(EMPTY).map(key => [key, []]));
    const raw = [];
    for (const [i, block] of blocks.entries()) {
      // Mask every interactive fence even if invalid. Only the explicit source field receives code.
      for (let line = block.start; line < block.end; line++) lines[line] = '';
      raw.push(block.raw);
      if (i >= MAX_BLOCKS) continue;
      const { spec } = inspect(block);
      if (!spec) continue;
      const values = metadata(spec);
      for (const key of Object.keys(fields)) fields[key].push(values[key].join('\n'));
    }
    return { markdown: lines.join('\n'), has: true, raw: raw.join('\n'), ...fields };
  }

  function fieldsOf(documentName, markdown) {
    const parts = String(documentName || '').replace(/\\/g, '/').split('/');
    const title = parts.pop()?.replace(/\.(?:markdown|md|txt)$/i, '') || '';
    const yaml = /^\uFEFF?---\s*\n([\s\S]{0,4096}?)\n(?:---|\.\.\.)\s*(?:\n|$)/.exec(String(markdown));
    const front = yaml?.[1] || '';
    const tagLine = /^tags:[ \t]*([^\n]*)/im.exec(front)?.[1] || '';
    const tagList = /^tags:[ \t]*\n((?:[ \t]+-[^\n]*\n?)+)/im.exec(front)?.[1]?.replace(/^[ \t]+-[ \t]*/gm, '') || '';
    const noteTitle = /^title:[ \t]*(.+)$/im.exec(front)?.[1]?.trim().replace(/^["']|["']$/g, '') || '';
    return { title: [title, noteTitle].filter(Boolean).join('\n'), folder: parts.join('/'), tags: (tagLine + '\n' + tagList).replace(/[\[\]",']/g, ' ').trim() };
  }

  const api = Object.freeze({ LANGUAGES, MAX_BLOCKS, scanFences, inspect, metadata, project, fieldsOf });
  
  root.ZhijingINPIndex = api;
})(zj);
(function (root) {
  'use strict';
  const INP = root.ZhijingINP;
  const Index = root.ZhijingINPIndex;
  const NS = 'http://www.w3.org/2000/svg';
  const glyph = ['#397eb7', '#aa4b68', '#458668', '#975a19', '#765eae', '#247a8a'];
  let groupSequence = 0;

  function node(tag, className, value) {
    const el = document.createElement(tag);
    if (className) el.className = className;
    if (value !== undefined) el.textContent = String(value);
    return el;
  }

  function button(label, handler) {
    const el = node('button', 'inp-button', label);
    el.type = 'button';
    el.addEventListener('click', handler);
    return el;
  }

  function svg(name, attributes = {}) {
    const el = document.createElementNS(NS, name);
    for (const [key, value] of Object.entries(attributes)) el.setAttribute(key, String(value));
    return el;
  }

  function svgRoot(viewBox, label) {
    return svg('svg', { viewBox: viewBox.join(' '), role: 'img', 'aria-label': label });
  }

  const ATTRS = Object.freeze({
    strokeWidth: 'stroke-width', fillOpacity: 'fill-opacity', strokeOpacity: 'stroke-opacity',
    strokeLinecap: 'stroke-linecap', strokeLinejoin: 'stroke-linejoin', fontSize: 'font-size',
    fontWeight: 'font-weight', textAnchor: 'text-anchor',
  });
  const MOTION = ['translateX', 'translateY', 'rotation', 'scale', 'pivotX', 'pivotY'];

  function drawShape(shape, valueOf) {
    if (shape.visible !== undefined && !valueOf(shape.visible)) return null;
    const el = svg(shape.type);
    const motion = Object.create(null);
    for (const [key, expr] of Object.entries(shape)) {
      if (['type', 'children', 'visible'].includes(key)) continue;
      const value = INP.svgVal(key, valueOf(expr));
      if (key === 'value') el.textContent = value;
      else if (MOTION.includes(key)) motion[key] = value;
      else el.setAttribute(ATTRS[key] || key, value);
    }
    if (Object.keys(motion).length) {
      const { translateX = 0, translateY = 0, rotation = 0, scale = 1, pivotX = 0, pivotY = 0 } = motion;
      const explicit = el.getAttribute('transform');
      el.setAttribute('transform', (explicit ? explicit + ' ' : '') + 'translate(' + translateX + ' ' + translateY + ') rotate(' + rotation + ' ' + pivotX + ' ' + pivotY + ') scale(' + scale + ')');
    }
    if (shape.type === 'text') {
      if (shape.fill === undefined) el.setAttribute('fill', 'currentColor');
      if (shape.fontSize === undefined) el.setAttribute('font-size', '12');
    }
    for (const child of shape.children || []) {
      const drawn = drawShape(child, valueOf);
      if (drawn) el.append(drawn);
    }
    return el;
  }

  function drawChart(view, valueOf) {
    const chart = svgRoot([0, 0, 360, 200], view.label || '动态图表');
    const points = view.points.map((point, i) => ({
      x: point.x === undefined ? i : valueOf(point.x), y: valueOf(point.y),
      label: point.label === undefined ? String(i + 1) : valueOf(point.label),
      color: point.color === undefined ? glyph[view.kind === 'pie' ? i % glyph.length : 0] : INP.svgVal('fill', valueOf(point.color)),
    }));
    const add = (shape, point) => {
      const title = svg('title');
      title.textContent = point.label + ' · ' + point.y;
      shape.append(title);
      chart.append(shape);
    };
    if (view.kind === 'pie') {
      const total = points.reduce((sum, point) => sum + Math.max(0, point.y), 0);
      if (!total) throw Error('饼图至少需要一个正值');
      const radius = 75, cx = 180, cy = 100;
      let theta = -Math.PI / 2;
      for (const point of points.filter(item => item.y > 0)) {
        const part = point.y / total;
        const next = theta + part * Math.PI * 2;
        if (part >= 1 - Number.EPSILON) {
          add(svg('circle', { cx, cy, r: radius, fill: point.color }), point);
        } else {
          const xy = angle => [cx + Math.cos(angle) * radius, cy + Math.sin(angle) * radius].join(' ');
          const path = 'M ' + cx + ' ' + cy + ' L ' + xy(theta) + ' A ' + radius + ' ' + radius + ' 0 ' + Number(part > 0.5) + ' 1 ' + xy(next) + ' Z';
          add(svg('path', { d: path, fill: point.color }), point);
        }
        theta = next;
      }
      return chart;
    }
    const xs = points.map(point => point.x);
    const ys = points.map(point => point.y);
    const xMin = Math.min(...xs), xMax = Math.max(...xs);
    const yMin = Math.min(0, ...ys), yMax = Math.max(0, ...ys);
    const px = x => 35 + (x - xMin) / (xMax - xMin || 1) * 290;
    const py = y => 170 - (y - yMin) / (yMax - yMin || 1) * 140;
    chart.append(svg('path', { d: 'M 25 20 V 170 H 342 M 25 ' + py(0) + ' H 342', fill: 'none', stroke: 'currentColor', opacity: '.32' }));
    if (view.kind === 'line' || view.kind === 'wave') {
      chart.append(svg('polyline', { points: points.map(point => [px(point.x), py(point.y)].join(',')).join(' '), fill: 'none', stroke: glyph[0], 'stroke-width': 2.5 }));
    }
    for (const [i, point] of points.entries()) {
      if (view.kind === 'bar') {
        const w = 290 / points.length;
        add(svg('rect', { x: 35 + i * w, y: Math.min(py(point.y), py(0)), width: w * 0.78, height: Math.abs(py(point.y) - py(0)), fill: point.color }), point);
      } else if (view.kind !== 'wave') {
        add(svg('circle', { cx: px(point.x), cy: py(point.y), r: 3.5, fill: point.color }), point);
      }
    }
    return chart;
  }

  function renderView(view, valueOf, openDetails) {
    if (view.visible !== undefined && !valueOf(view.visible)) return null;
    if (view.type === 'svg') {
      const figure = svgRoot(view.viewBox, '交互图形');
      for (const shape of view.children) {
        const result = drawShape(shape, valueOf);
        if (result) figure.append(result);
      }
      return figure;
    }
    if (view.type === 'chart') {
      const figure = node('figure', 'inp-chart');
      if (view.label) figure.append(node('figcaption', null, view.label));
      figure.append(drawChart(view, valueOf));
      return figure;
    }
    if (view.type === 'stack' || view.type === 'details') {
      const detail = view.type === 'details';
      const el = node(detail ? 'details' : 'div', detail ? 'inp-details' : 'inp-stack ' + view.direction);
      if (detail) {
        el.open = openDetails.get(view) ?? Boolean(view.open);
        el.append(node('summary', null, view.label));
        el.addEventListener('toggle', () => { if (el.isConnected) openDetails.set(view, el.open); });
      }
      for (const child of view.children) {
        const result = renderView(child, valueOf, openDetails);
        if (result) el.append(result);
      }
      return el;
    }
    if (view.type === 'table') {
      const outer = node('div', 'markdown-table-wrap');
      const table = node('table'), headings = node('thead'), header = node('tr'), body = node('tbody');
      for (const cell of view.headers) header.append(node('th', null, cell));
      headings.append(header);
      for (const row of view.rows) {
        const cells = node('tr');
        for (const cell of row) cells.append(node('td', null, valueOf(cell)));
        body.append(cells);
      }
      table.append(headings, body);
      outer.append(table);
      return outer;
    }
    if (view.type === 'spacer') return node('div', 'inp-spacer');
    const value = valueOf(view.value);
    if (view.type === 'text') return node('p', 'inp-text', value);
    if (view.type === 'formula') {
      const formula = node('div', 'inp-formula');
      if (root.katex) root.katex.render(value, formula, { displayMode: true, trust: false, throwOnError: false, maxExpand: 120, maxSize: 16 });
      else formula.textContent = value;
      return formula;
    }
    const result = node('div', 'inp-metric inp-' + view.type);
    result.append(node('span', 'inp-label', view.label));
    if (view.type === 'progress') {
      const max = view.max === undefined ? 100 : valueOf(view.max);
      if (!(max > 0)) throw Error('进度条 max 必须大于 0');
      const progress = node('progress');
      progress.max = max;
      progress.value = value;
      progress.setAttribute('aria-label', view.label);
      result.append(progress, node('span', null, value + ' / ' + max));
    } else if (view.type === 'light') {
      const dot = node('span', 'inp-light-dot');
      dot.setAttribute('aria-hidden', 'true');
      if (value) dot.style.backgroundColor = view.color === undefined ? '#31826a' : INP.svgVal('fill', valueOf(view.color));
      result.append(dot, node('strong', null, value ? '亮' : '灭'));
    } else {
      result.append(node('strong', null, String(value) + (view.unit ? ' ' + view.unit : '')));
    }
    return result;
  }

  function bindControl(control, spec, set, transact) {
    const wrap = node('div', 'inp-control');
    if (control.type === 'button') {
      wrap.append(button(control.label, () => transact(state => INP.applyActions(spec, state, control.actions))));
      return { wrap, update() {} };
    }
    const key = control.bind, def = spec.state[key];
    if (control.type === 'toggle' || control.type === 'switch') {
      let checked = def.initial;
      const toggle = button(control.label, () => set(key, !checked));
      if (control.type === 'switch') toggle.setAttribute('role', 'switch');
      const label = node('span', 'inp-toggle-value');
      toggle.append(label);
      wrap.append(toggle);
      return { wrap, update(state) {
        checked = state[key];
        toggle.setAttribute(control.type === 'switch' ? 'aria-checked' : 'aria-pressed', String(checked));
        label.textContent = checked ? ' 开' : ' 关';
      } };
    }
    if (['radio', 'tabs', 'segmented'].includes(control.type)) {
      const group = node('fieldset', 'inp-options inp-choice-' + control.type);
      group.append(node('legend', null, control.label));
      const name = 'zj-inp-choice-' + (++groupSequence);
      const options = def.choices.map(value => {
        const label = node('label', 'inp-option'), input = node('input');
        input.type = 'radio';
        input.name = name;
        input.addEventListener('change', () => { if (input.checked) set(key, value); });
        label.append(input, node('span', null, value));
        group.append(label);
        return { label, input, value };
      });
      wrap.append(group);
      return { wrap, update(state) {
        for (const option of options) {
          option.input.checked = state[key] === option.value;
          option.label.classList.toggle('selected', option.input.checked);
        }
      } };
    }
    const label = node('label', 'inp-field'), caption = node('span', 'inp-label', control.label);
    const slider = control.type === 'slider';
    const input = node(control.type === 'select' ? 'select' : 'input');
    let output;
    label.append(caption);
    if (slider) {
      input.id = 'zj-inp-slider-' + (++groupSequence);
      label.htmlFor = input.id;
      output = node('output', 'inp-label');
      output.htmlFor.add(input.id);
      const range = node('div', 'inp-range-field');
      range.append(input, output);
      wrap.append(label, range);
    } else {
      label.append(input);
      wrap.append(label);
    }
    if (control.type === 'select') {
      def.choices.forEach((value, i) => {
        const option = node('option', null, value);
        option.value = String(i);
        input.append(option);
      });
      input.onchange = () => set(key, def.choices[Number(input.value)]);
    } else if (control.type === 'checkbox') {
      input.type = 'checkbox';
      input.onchange = () => set(key, input.checked);
    } else if (control.type === 'textInput') {
      input.type = 'text';
      input.maxLength = def.maxLength ?? 4096;
      input.oninput = () => set(key, input.value);
    } else {
      input.type = slider ? 'range' : 'number';
      if (def.min !== undefined) input.min = String(def.min);
      if (def.max !== undefined) input.max = String(def.max);
      input.step = def.step === undefined ? 'any' : String(def.step);
      const change = () => set(key, input.valueAsNumber);
      if (slider) input.oninput = change;
      else input.onchange = change;
    }
    input.setAttribute('aria-label', control.label);
    return { wrap, update(state) {
      const value = state[key];
      if (control.type === 'checkbox') input.checked = value;
      else if (control.type === 'select') input.value = String(def.choices.indexOf(value));
      else if ((control.type !== 'textInput' || document.activeElement !== input) && input.value !== String(value)) input.value = String(value);
      if (output && output.value !== String(value)) output.value = String(value);
    } };
  }

  function stateFrom(spec, saved) {
    const value = INP.initial(spec);
    for (const [key, def] of Object.entries(spec.state)) {
      if (saved && Object.hasOwn(saved, key) && INP.validValue(def, saved[key])) value[key] = saved[key];
    }
    return value;
  }

  function mintSource(block) {
    const marker = block.marker || '\x60\x60\x60';
    return marker + block.language + '\n' + block.raw + '\n' + (block.closed ? marker : '');
  }

  function createBlock(block, options) {
    const { spec, error } = block;
    const box = node('section', 'inp-block');
    if (spec) box.dataset.inpId = spec.id;
    const title = node('h4', 'inp-title', spec?.title || (block.language === 'interactive-html' ? 'HTML 交互源码' : '交互组件无法运行'));
    const header = node('div', 'inp-head');
    header.append(title);
    box.append(header);
    if (spec?.description) box.append(node('p', 'inp-description', spec.description));
    let fallback = spec?.fallback || '';
    if (!spec && block.language !== 'interactive-html') {
      try { const candidate = INP.strictJSON(block.raw).fallback; if (typeof candidate === 'string' && candidate.length <= 4096) fallback = candidate; } catch {}
    }
    const source = node('details', 'inp-source');
    const code = node('pre');
    code.append(node('code', null, block.raw));
    const officialSource = () => mintSource(block);
    const copied = text => () => Promise.resolve().then(() => options.copy(text)).catch(reason => options.toast(reason.message));
    const copySource = button('复制源码', copied(officialSource()));
    const exportSource = button('导出交互块', () => options.download(officialSource(), (spec?.id || '交互源码') + '.md'));
    source.append(node('summary', null, '查看源码'), copySource, exportSource, code);
    const foot = node('div', 'inp-foot');
    if (fallback) foot.append(node('p', 'inp-fallback', fallback), button('复制静态说明', copied(fallback)));
    foot.append(source);
    const diagnostics = node('p', 'inp-error');
    diagnostics.setAttribute('role', 'status');
    if (error || !spec) {
      diagnostics.textContent = '第 ' + block.line + ' 行 · ' + (error || '无法识别协议');
      box.append(diagnostics, foot);
      return { box, stop() {} };
    }
    diagnostics.hidden = true;
    const view = node('div', 'inp-visual'), controls = node('div', 'inp-controls');
    const actions = node('div', 'inp-tools');
    header.append(actions);
    const openDetails = new WeakMap();
    let state = stateFrom(spec, options.saved), enabled = true, timer, frame, ticks = 0, expanded = false;
    const bindings = spec.controls.map(control => bindControl(control, spec, set, transact));
    bindings.forEach(binding => controls.append(binding.wrap));
    const play = button('播放', start);
    const pause = button('暂停', stop);
    const step = button('单步', () => { stop(); tick(); });
    function updatePlayback() {
      play.disabled = !enabled || Boolean(timer);
      pause.disabled = !timer;
      step.disabled = !enabled;
    }
    function stop() {
      clearInterval(timer);
      timer = undefined;
      updatePlayback();
    }
    function tick() {
      try {
        if (spec.timer.while !== undefined && !INP.evaluate(spec.timer.while, state)) { stop(); return; }
        transact(previous => INP.applyActions(spec, previous, spec.timer.actions));
      } catch (error) { diagnose(error); stop(); }
    }
    function start() {
      if (!enabled || timer) return;
      ticks = 0;
      timer = setInterval(() => {
        if (!box.isConnected || document.hidden || ++ticks > INP.TIMER_TICKS) {
          if (ticks > INP.TIMER_TICKS) diagnose(Error('本轮播放已达到步数上限'));
          stop();
        } else tick();
      }, spec.timer.interval);
      updatePlayback();
    }
    function paint() {
      frame = undefined;
      try {
        const budget = { left: INP.RENDER_BUDGET };
        const valueOf = expression => INP.evaluate(expression, state, budget);
        const fragment = document.createDocumentFragment();
        if (enabled) for (const item of spec.view) {
          const element = renderView(item, valueOf, openDetails);
          if (element) fragment.append(element);
        }
        if (!enabled) fragment.append(node('p', 'inp-fallback', fallback));
        for (const [i, binding] of bindings.entries()) {
          const when = spec.controls[i].visible;
          binding.wrap.hidden = when !== undefined && !valueOf(when);
          binding.update(state);
        }
        view.replaceChildren(fragment);
        diagnostics.hidden = true;
      } catch (error) {
        view.replaceChildren(node('p', 'inp-fallback', fallback));
        diagnose(error);
        stop();
      }
    }
    function diagnose(error) {
      diagnostics.textContent = '第 ' + block.line + ' 行 · ' + error.message;
      diagnostics.hidden = false;
    }
    function transact(action) {
      if (!enabled) return;
      try {
        state = action(state);
        if (spec.remember) options.save?.(state);
        if (frame === undefined) frame = requestAnimationFrame(paint);
      } catch (error) {
        if (frame !== undefined) cancelAnimationFrame(frame);
        frame = undefined;
        for (const binding of bindings) binding.update(state);
        diagnose(error);
        stop();
      }
    }
    function set(key, value) {
      transact(previous => {
        if (!INP.validValue(spec.state[key], value)) throw Error('不符合变量范围 ' + key);
        return Object.assign(Object.create(null), previous, { [key]: value });
      });
    }
    const reset = () => { stop(); transact(() => INP.initial(spec)); };
    const enable = button('停用交互', () => {
      enabled = !enabled;
      enable.textContent = enabled ? '停用交互' : '启用交互';
      controls.hidden = !enabled;
      resetButton.disabled = !enabled;
      rerun.disabled = !enabled;
      stop();
      if (frame !== undefined) cancelAnimationFrame(frame);
      paint();
    });
    const resetButton = button('重置状态', reset), rerun = button('重新运行', reset);
    const fullscreen = button('全屏', () => setExpanded(!expanded));
    function setExpanded(value) {
      expanded = value;
      box.classList.toggle('inp-expanded', expanded);
      fullscreen.textContent = expanded ? '退出全屏' : '全屏';
      fullscreen.focus();
    }
    box.addEventListener('keydown', event => {
      if (event.key === 'Escape' && expanded) { event.preventDefault(); event.stopPropagation(); setExpanded(false); }
    });
    const menu = node('details', 'inp-menu');
    menu.append(node('summary', null, '组件操作'), resetButton, rerun, fullscreen, enable);
    actions.append(menu);
    if (spec.timer) actions.prepend(play, pause, step);
    box.append(controls, diagnostics, view, foot);
    updatePlayback();
    paint();
    return { box, stop() { stop(); if (frame !== undefined) cancelAnimationFrame(frame); } };
  }

  function duplicateIds(markdown) {
    const seen = new Set(), duplicates = new Set();
    for (const block of Index.scanFences(markdown).blocks.slice(0, Index.MAX_BLOCKS)) {
      const id = Index.inspect(block).spec?.id;
      if (!id) continue;
      if (seen.has(id)) duplicates.add(id);
      seen.add(id);
    }
    return duplicates;
  }

  function fingerprint(text) {
    let hash = 2166136261;
    for (let i = 0; i < text.length; i++) hash = Math.imul(hash ^ text.charCodeAt(i), 16777619);
    return (hash >>> 0).toString(36);
  }

  root.ZhijingINPView = Object.freeze({ createBlock, duplicateIds, fingerprint });
})(zj);
const css=".zj-host{font:15px/1.6 system-ui;text-align:left;white-space:normal;color:#21354c;background:white;--reader-text:#21354c;--reader-soft:#476078;--reader-link:#1259ad;--reader-border:#cbd8e6;--reader-paper:white;--fantasy-tint:#f4f8fd;--fantasy-card:white;--fantasy-gold-soft:#cbd8e6;--fantasy-selected:#e0edff;--purple:#275bad;--fantasy-error-bg:#ffeded;--fantasy-error-ink:#912222}\n.zj-host button,.zj-host input,.zj-host select{color:#21354c;background:white;pointer-events:auto}\n.zj-host .inp-menu,.zj-host .inp-source{display:none}\n.inp-block{color:var(--reader-text);background:var(--fantasy-tint);border:1px solid var(--fantasy-gold-soft);border-radius:14px;margin:16px 0;padding:15px;min-width:0}\n.inp-head{display:flex;align-items:flex-start;justify-content:space-between;flex-wrap:wrap;gap:8px}\n.inp-block .inp-title{font-size:16px!important;line-height:1.45;margin:4px 0;flex:1;min-width:120px}\n.inp-description,.inp-fallback,.inp-label,.inp-foot{color:var(--reader-soft);font-size:13px;overflow-wrap:anywhere}\n.inp-button{min-height:38px;padding:5px 10px;font-size:12px;cursor:pointer;background:var(--fantasy-card);color:var(--reader-link);border:1px solid var(--fantasy-gold-soft);border-radius:8px}\n.inp-button:hover:not(:disabled),.inp-button[aria-pressed=\"true\"],.inp-button[aria-checked=\"true\"],.inp-option.selected{background:var(--fantasy-selected);border-color:var(--purple)}\n.inp-controls{display:flex;align-items:flex-end;gap:8px;flex-wrap:wrap;margin:10px 0}\n.inp-control{max-width:100%;min-width:0}\n/* The reader disables pointer input on ordinary Markdown task boxes. */\n.markdown-body .inp-control input{pointer-events:auto}\n.inp-field,.inp-options{display:flex;align-items:center;gap:6px;flex-wrap:wrap}\n.inp-field input:not([type=checkbox]),.inp-field select{max-width:min(100%,220px);padding:6px;min-height:38px;border:1px solid var(--reader-border);border-radius:8px;background:var(--reader-paper);color:var(--reader-text);font:inherit}\n.inp-range-field{display:flex;align-items:center;gap:8px;min-width:0}\n.inp-range-field input[type=range]{margin:0;width:145px;max-width:65vw;min-height:44px;touch-action:pan-y;accent-color:var(--purple)}\n.inp-range-field output{min-width:0;font-variant-numeric:tabular-nums}\n.inp-options{padding:3px 6px;border:1px solid var(--reader-border);border-radius:8px;margin:0;min-width:0}\n.inp-options legend{font-size:12px;padding:0 3px;color:var(--reader-soft)}\n.inp-option{display:flex;align-items:center;gap:4px;border:1px solid transparent;border-radius:6px;padding:2px 5px;min-height:34px}\n.inp-option input{margin:0}\n.inp-toggle-value{font-size:11px;color:var(--reader-soft);margin-left:3px}\n.inp-visual{display:grid;gap:8px;min-width:0;background:var(--reader-paper);border:1px solid var(--reader-border);border-radius:10px;padding:10px}\n.inp-visual svg{width:100%;height:auto;max-height:400px;overflow:hidden;stroke:inherit;stroke-width:unset;fill:unset}\n.inp-chart{margin:0;min-width:0}\n.inp-stack{display:flex;gap:8px;flex-wrap:wrap;min-width:0}\n.inp-stack.vertical{flex-direction:column}\n.inp-stack.horizontal>*{flex:1;min-width:90px}\n.inp-metric{display:flex;align-items:center;gap:8px;flex-wrap:wrap;padding:6px 10px;border-radius:6px;background:var(--fantasy-tint);min-width:0;overflow-wrap:anywhere}\n.inp-progress progress{width:min(140px,100%);accent-color:var(--purple)}\n.inp-light-dot{width:12px;height:12px;display:inline-block;border-radius:50%;background:var(--reader-border)}\n.inp-foot{border-top:1px solid var(--reader-border);margin-top:10px;padding-top:6px}\n.inp-source{margin-top:5px}\n.inp-source summary,.inp-menu summary,.inp-details summary{cursor:pointer;color:var(--reader-link)}\n.inp-source pre{max-height:330px;overflow:auto}\n.inp-menu{align-self:flex-start}\n.inp-menu[open]{border:1px solid var(--reader-border);border-radius:8px;padding:4px;background:var(--reader-paper)}\n.inp-menu .inp-button,.inp-source .inp-button{margin:4px 4px 0 0}\n.inp-error{color:var(--fantasy-error-ink);border-radius:8px;background:var(--fantasy-error-bg);padding:8px}\n.zj-host .inp-panes{display:block}.zj-host svg{max-width:100%}.zj-host .inp-visual{overflow:auto}";
function mount(el,raw,language){
 const host=document.createElement("div")
 host.className="zj-host"
 host.contentEditable="false"
 const block={language,raw,closed:true}
 Object.assign(block,zj.ZhijingINPIndex.inspect(block))
 const ui=zj.ZhijingINPView.createBlock(block,{copy:async()=>{},download(){},toast(){}})
 ui.box.querySelectorAll(".inp-menu,.inp-source").forEach(n=>n.remove())
 host.append(ui.box)
 el.replaceChildren(host)
 return ui
}

class ZhijingPlugin extends BasePlugin {
 process(){
  const style=document.createElement("style")
  style.textContent=css
  document.head.append(style)
  for(const lang of ["interactive","inp"]){
   const live=new Map()
   const cancelFunc=cid=>{live.get(cid)?.stop();live.delete(cid)}
   this.utils.diagramParser.register({
    lang,mappingLang:"json",interactiveMode:true,destroyWhenUpdate:true,
    renderFunc:async(cid,raw,pre)=>{
     cancelFunc(cid)
     const preview=pre.find(".md-diagram-panel-preview")[0]
     live.set(cid,mount(preview,raw,lang))
    },
    cancelFunc,destroyAllFunc:()=>{for(const id of live.keys())cancelFunc(id)}
   })
  }
 }
}
module.exports={plugin:ZhijingPlugin}
