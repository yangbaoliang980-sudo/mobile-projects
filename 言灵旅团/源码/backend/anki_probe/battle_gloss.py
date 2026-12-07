"""Compact card backs for Unity. Never infer a pitch number from kana."""
import json,re,unicodedata
from pathlib import Path
from html.parser import HTMLParser

CIRCLED = '⓪①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳'
MEANING = ('vocabdefsc','释义','釋義','中文释义','中文','意味','meaning','definition','gloss','translation','释意')
PITCH = ('vocabpitch','声调','聲調','音调','重音','アクセント','音高','pitch accent','pitch','pitchaccent','pitch-accent')
# Exact spelling/reading pairs for the bundled demo only; see demo_pitch.SOURCES.md.
DEMO_PITCH=json.loads(Path(__file__).with_name('demo_pitch.json').read_text(encoding='utf8'))

class Lines(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts=[];self.hidden=0
    def handle_starttag(self,tag,attrs):
        if tag in ('style','script','audio'):self.hidden+=1
        if tag in ('br','p','div','li','hr'):self.parts.append('\n')
    def handle_endtag(self,tag):
        if tag in ('style','script','audio'):self.hidden=max(0,self.hidden-1)
        if tag in ('p','div','li'):self.parts.append('\n')
    def handle_data(self,data):
        if not self.hidden:self.parts.append(data)

def lines(raw):
    parser=Lines();parser.feed(str(raw));parser.close()
    return [v.strip() for v in re.sub(r'\[sound:[^\]]*\]','',''.join(parser.parts)).splitlines() if v.strip()]


DEFAULT_SIDES={'front':('@pitch','@word'),'back':('@word','@kana','@meaning')}
BINDINGS={
    '@word':('word_fields',('vocabkanji','单词','單詞','単語','word','表记','表記','expression','front')),
    '@meaning':('meaning_fields',('vocabdefsc','中文释义',*MEANING)),
    '@pitch':('pitch_fields',PITCH),
    '@kana':('reading_fields',('片假名','カタカナ','vocabkana','vocabfurigana','vocabyomi','假名','仮名','読み方','読み','reading','kana','furigana')),
}

def auto_fields(names):
    by_name={name.casefold().strip():name for name in names}
    return {key:next((by_name[a] for a in aliases if a in by_name),'') for key,(_,aliases) in BINDINGS.items()}

def card_display(note,cfg,model,word,demo):
    auto=auto_fields(note.keys())
    def content(name):
        text='\n'.join(lines(note[name])) if name and name in note else ''
        rule=cfg.get('field_limits',{}).get(model,{}).get(name)
        if rule and sum(not c.isspace() for c in text)>rule['max']:
            return rule.get('replacement','[空]')
        return text
    values={key:content(cfg.get(setting,{}).get(model) or auto[key]) for key,(setting,_) in BINDINGS.items()}
    layout=cfg.get('card_layout',{}).get(model,{})
    def render(side,rich=False):
        highlights=cfg.get('field_highlights',{}).get(model,{}).get(side,[])
        items=[]
        for key in layout.get(side,DEFAULT_SIDES[side]):
            value=values.get(key,'') if key.startswith('@') else content(key[6:])
            if not value:continue
            if rich:
                value=value.replace('<','<\u200b')
                if key in highlights:value='<color=#A04B12><b>'+value+'</b></color>'
            items.append(value)
        return '\n'.join(items)
    return dict(meaning=values['@meaning'],pitch=values['@pitch'],front_display=render('front'),back_display=render('back'),front_rich=render('front',True),back_rich=render('back',True))
