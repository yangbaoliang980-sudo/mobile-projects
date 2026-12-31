const {webkit,chromium}=require('playwright'),fs=require('fs'),assert=require('assert').strict
const dir=process.argv[2],browsers=[]
;(async()=>{
const pages=[],packs=[]
for(const platform of ['ios','android','windows']){
 const b=platform==='ios'?await webkit.launch({executablePath:process.env.WK_PATH}):await chromium.launch({executablePath:'/usr/bin/chromium',args:['--no-sandbox']})
 browsers.push(b)
 const p=await b.newPage()
 await p.setContent(fs.readFileSync(platform==='windows'?'../Windows/知径-电脑离线版-恢复版.html':dir+'/'+platform+'.html','utf8'))
 pages.push(p)
 const pack=await p.evaluate(async()=>{
 const e=window.ZhijingNotebookExport
 const blob=await e.zip([{path:'资料/中文.md',content:'随记问题与回答'.repeat(500)},{path:'图片/一.png',data:'AQIDBA=='},{path:'空.txt',content:''}])
 return e.toBase64(new Uint8Array(await blob.arrayBuffer()))
 })
 console.log(platform,pack.length)
 packs.push(pack)
}
for(const p of pages){
 for(const pack of packs){
 assert.deepEqual(await p.evaluate(async b=>{
 const a=ZhijingArchive
 const {files}=await a.extract(a.base64(b),'测试.ZIP')
 return [files[0].name,new TextDecoder().decode(files[0].bytes),files[1].name,...files[1].bytes,files[2].bytes.length]
 },pack),['资料/中文.md','随记问题与回答'.repeat(500),'图片/一.png',1,2,3,4,0])
 }
 if(process.argv[3])console.log(await p.evaluate(async b=>{
 const r=await ZhijingArchive.extract(ZhijingArchive.base64(b),'原包.zip')
 return [r.files.length,r.errors.length]
 },fs.readFileSync(process.argv[3],'base64')))
 await p.evaluate(async b=>{let a=ZhijingArchive,v=a.base64(b);v[v.length-23]^=1;try{await a.extract(v,'bad.zip')}catch{return}throw Error('corrupt accepted')},packs[0])
}
console.log('9/9')
})().catch(e=>{console.error(e.message.slice(0,420));process.exitCode=1}).finally(()=>Promise.all(browsers.map(b=>b.close())))
