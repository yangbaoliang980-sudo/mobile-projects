import {newQuickJSWASMModuleFromVariant} from 'quickjs-emscripten-core'
import variant from '@jitl/quickjs-singlefile-cjs-release-sync'
import clean from 'dompurify'
let engine
window.ZJRuntime={clean,get:()=>engine ||=newQuickJSWASMModuleFromVariant(variant)}
