from pathlib import Path
def apply(h):
 d=Path(__file__).parent/'shared'
 def section(a,b,src):
  nonlocal h
  i=h.index(a)
  h=h[:i]+(d/src).read_text()+'\n'+h[h.index(b,i):]
 section('(function(){\nconst prelude=String.raw','</script>','lab.js')
 section(' function normalize(text,unwrap=false){',' function insert(input,text){','detect.js')
 h=h.replace("if(!text||!/[{]|interactive|<script/i.test(text))return;", "if(!text||!/[{]|interactive|<script|<button|data-toggle|&lt;/i.test(text))return;")
 h=h.replace(r'if(t&&/\{|interactive|<script/i.test(t))',r'if(t&&/\{|interactive|<script|<button|data-toggle|&lt;/i.test(t))')
 h=h.replace('      const components = [];\n      for (const slot', r'''      for(const code of container.querySelectorAll('pre code')){
        if(!/<script\b|data-toggle|on(?:click|input)=|querySelector\(|getElementById\(|"controls"\s*:/i.test(code.textContent))continue;
        const pre=code.closest('pre');
        if(pre.previousElementSibling?.textContent.includes('交互提示'))continue;
        const tip=document.createElement('p');
        tip.textContent='交互提示：这段代码未能独立运行。请检查是否漏了 HTML、脚本或代码块边界。';
        pre.before(tip);
      }
      const components = [];
      for (const slot''')
 return h
