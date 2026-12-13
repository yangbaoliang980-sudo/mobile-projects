"""One exclusive Collection session. Native scheduler is the only writer of reviews."""
import random
import base64,hashlib,json,mimetypes,os,re,site,sys,time
from pathlib import Path
from html import escape,unescape
from html.parser import HTMLParser
from urllib.parse import unquote
site.addsitedir(os.environ['YL_ANKI_PACKAGES'])
sys.path.insert(0,str(Path(__file__).resolve().parent))
from battle_gloss import card_display,lines,auto_fields,DEMO_PITCH,CIRCLED
from anki.collection import Collection
from anki.lang import set_lang
from anki.scheduler_pb2 import CardAnswer
set_lang('en_US')
class QuestionText(HTMLParser):
    breaks={'br','p','div','li','tr','td','th','hr','h1','h2','h3','section'}
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts=[]
        self.image_labels=[]
        self.hidden=0

    def handle_starttag(self,tag,attrs):
        if tag in ('style','script'):self.hidden+=1
        if tag in self.breaks:self.parts.append(' ')
        if tag=='img' and not self.hidden:
            alt=dict(attrs).get('alt')
            if alt:self.image_labels.append(alt)

    def handle_endtag(self,tag):
        if tag in ('style','script'):self.hidden=max(0,self.hidden-1)
        if tag in self.breaks:self.parts.append(' ')

    def handle_data(self,data):
        if not self.hidden:self.parts.append(data)

def question_summary(question):
    parser=QuestionText()
    parser.feed(question)
    parser.close()
    text=''.join(parser.parts).strip() or ' '.join(parser.image_labels)
    return ' '.join(text.split())[:100] or '图像或媒体卡'

# Match whole attributes inside a start tag already recognized by HTMLParser.
ATTRIBUTE=re.compile(r"""([^\s=/>]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+)))?""")
MEDIA_TYPES={'img':('image/',),'audio':('audio/',),'video':('video/',),'source':('image/','audio/','video/')}
class CardMedia(HTMLParser):
    def __init__(self,markup,directory):
        super().__init__(convert_charrefs=False)
        self.directory=Path(directory).resolve()
        self.cache={}
        self.edits=[]
        self.raw_text=None
        self.lines=[0]+[m.end() for m in re.finditer('\n',markup)]

    def uri(self,value,allowed):
        for name in dict.fromkeys((value,unquote(value))):
            name=name.removeprefix('./')
            if not name or name in ('.','..') or any(c in name for c in ('/','\\',':','\0')):continue
            mime=mimetypes.guess_type(name)[0] or ''
            if not mime.startswith(allowed):continue
            if name not in self.cache:
                self.cache[name]=None
                try:
                    f=(self.directory/name).resolve()
                    if f.parent==self.directory and f.is_file() and f.stat().st_size<=6000000:
                        self.cache[name]='data:'+mime+';base64,'+base64.b64encode(f.read_bytes()).decode()
                except (ValueError,OSError):pass
            if self.cache[name]:return self.cache[name]
        return value

    def srcset(self,value):
        # Leave opaque or nonstandard sets intact, including commas inside data URIs.
        if 'data:' in value.lower():return value
        candidates=[]
        for part in value.split(','):
            pieces=part.split()
            if not pieces or len(pieces)>2:return value
            if len(pieces)==2 and not re.fullmatch(r'(?:\d+w|(?:\d+(?:\.\d+)?|\.\d+)x)',pieces[1]):return value
            pieces[0]=self.uri(pieces[0],('image/',))
            candidates.append(' '.join(pieces))
        return ', '.join(candidates)

    def handle_starttag(self,tag,attrs):
        if self.raw_text:return
        if tag in ('textarea','title'):
            self.raw_text=tag
            return
        if tag not in MEDIA_TYPES and tag not in ('image','input'):return
        raw=self.get_starttag_text()
        line,column=self.getpos()
        offset=self.lines[line-1]+column
        for match in ATTRIBUTE.finditer(raw,1+len(tag)):
            name=match[1].lower()
            group=match.lastindex
            if group==1:continue
            value=unescape(match[group])
            if name=='srcset' and tag in ('source','img'):updated=self.srcset(value)
            elif name=='poster' and tag=='video' or name in ('href','xlink:href') and tag=='image':
                updated=self.uri(value,('image/',))
            elif name=='src' and tag in MEDIA_TYPES:updated=self.uri(value,MEDIA_TYPES[tag])
            elif name=='src' and tag=='input' and str(dict(attrs).get('type','')).lower()=='image':
                updated=self.uri(value,('image/',))
            else:continue
            if updated!=value:
                start,end=match.span(group)
                replacement=escape(updated,quote=True)
                if group==4:replacement='"'+replacement+'"'
                self.edits.append((offset+start,offset+end,replacement))

    def handle_endtag(self,tag):
        if tag==self.raw_text:self.raw_text=None

def embed_media(markup,directory):
    parser=CardMedia(markup,directory);parser.feed(markup);parser.close()
    chunks=[];start=0
    for left,right,value in parser.edits:
        chunks.extend((markup[start:left],value));start=right
    chunks.append(markup[start:])
    return ''.join(chunks)

def demo_note(col,model,deck,word,reading,meaning,category,back,tag=None):
    note=col.new_note(model)
    for name,value in {'表记':word,'释义':back,'分类':category,'单词':word,'中文释义':meaning,
                       '声调':'／'.join(CIRCLED[n] for n in DEMO_PITCH.get(word+'|'+reading,[])),
                       '片假名':''.join(chr(ord(c)+96) if 'ぁ'<=c<='ゖ' else c for c in reading)}.items():
        if name in note:note[name]=value
    if tag:note.tags.append(tag)
    col.add_note(note,deck)

def demo(col):
    preset=col.decks.config_dict_for_deck_id(1);preset['new']['perDay']=40;col.decks.update_config(preset)
    model=col.models.new('旅团学习卡')
    for field in ('表记','释义','分类','单词','中文释义','声调','片假名'):col.models.add_field(model,col.models.new_field(field))
    t=col.models.new_template('语词');t.update(qfmt='{{表记}}',afmt='{{FrontSide}}<hr id=answer>{{释义}}');col.models.add_template(model,t);col.models.add(model)
    for deck,category,words in [('行路','动词',[('守る','まもる · 保护、守护'),('読む','よむ · 读'),('走る','はしる · 跑')]),('山川','名词',[('山','やま · 山'),('川','かわ · 河'),('道','みち · 道路')]),('光影','形容词',[('明るい','あかるい · 明亮'),('青い','あおい · 蓝色'),('長い','ながい · 长')])]:
        if category=='动词':
            words+=list(zip('書く 聞く 話す 見る 食べる 飲む 待つ 買う 歩く 行く 来る 帰る 立つ 座る 開ける 閉める 起きる 寝る 泳ぐ 作る 持つ 送る 呼ぶ 選ぶ'.split(),'かく·写 きく·听 はなす·说 みる·看 たべる·吃 のむ·喝 まつ·等 かう·买 あるく·步行 いく·去 くる·来 かえる·回去 たつ·站 すわる·坐 あける·打开 しめる·关 おきる·起床 ねる·睡觉 およぐ·游泳 つくる·制作 もつ·拿 おくる·送 よぶ·呼唤 えらぶ·选择'.split()))
        did=col.decks.id('旅团示例::'+deck)
        for front,back in words:
            reading,meaning=(v.strip() for v in back.split('·',1))
            demo_note(col,model,did,front,reading,meaning,category,back)
def upgrade_demo_content(col):
    rows=json.loads(Path(__file__).with_name('demo_content.json').read_text(encoding='utf8'))
    by_word={r['word']:r for r in rows}
    for nid in col.find_notes('note:旅团学习卡 deck:旅团示例'):
        note=col.get_note(nid);row=by_word.get(note['表记'])
        if not row or note['释义']!=row['old']:continue
        note['表记']=row['front'];note['释义']=row['back']
        note.tags.append('yl-content-'+row['id']);col.update_note(note)

def extend_demo_volley(col):
    """Fixed vocabulary for multi-round desktop trials, only in our demo collection."""
    model=col.models.by_name('旅团学习卡')
    if not model:return
    did=col.decks.id('旅团示例::日常')
    config=col.decks.config_dict_for_deck_id(did)
    if config['new']['perDay']!=100:
        config['new']['perDay']=100
        col.decks.update_config(config)
    if col.find_notes('tag:yl-volley-demo-v3'):return
    vocabulary='''空|そら|天空;海|うみ|大海;雨|あめ|雨;雪|ゆき|雪;風|かぜ|风;花|はな|花;木|き|树;森|もり|森林;水|みず|水;火|ひ|火;月|つき|月亮;星|ほし|星星;朝|あさ|早晨;昼|ひる|白天;夜|よる|夜晚;春|はる|春天;夏|なつ|夏天;秋|あき|秋天;冬|ふゆ|冬天;家|いえ|家;学校|がっこう|学校;駅|えき|车站;町|まち|城镇;店|みせ|商店;本|ほん|书;紙|かみ|纸;手|て|手;足|あし|脚;目|め|眼睛;耳|みみ|耳朵;声|こえ|声音;心|こころ|心;友達|ともだち|朋友;先生|せんせい|老师;学生|がくせい|学生;時間|じかん|时间;今日|きょう|今天;明日|あした|明天;昨日|きのう|昨天;名前|なまえ|名字;大きい|おおきい|大的;小さい|ちいさい|小的;新しい|あたらしい|新的;古い|ふるい|旧的;高い|たかい|高的;低い|ひくい|低的;広い|ひろい|宽广的;狭い|せまい|狭窄的;強い|つよい|强的;弱い|よわい|弱的;早い|はやい|早的;遅い|おそい|迟的;白い|しろい|白色的;黒い|くろい|黑色的;赤い|あかい|红色的;楽しい|たのしい|快乐的;美しい|うつくしい|美丽的;優しい|やさしい|温柔的;近い|ちかい|近的;遠い|とおい|远的'''
    for entry in vocabulary.split(';'):
        word,reading,meaning=entry.split('|')
        demo_note(col,model,did,word,reading,meaning,'形容词' if word.endswith('い') else '名词',reading+' · '+meaning,'yl-volley-demo-v3')

def front_word(card,cfg,demo,*,note=None,model=None):
    if note is None:note=card.note()
    if model is None:model=note.note_type()['name']
    key=cfg.get('word_fields',{}).get(model) or ('VocabKanji' if 'VocabKanji' in note else '')
    text=question_summary(note[key] if key and key in note else card.question())
    if demo:
        match=re.search('请回想「([^」]+)」',text)
        if match:text=match[1]
    return text

def deck_catalog(col,decks):
    stats={name:dict(direct=0,total=0,models=[],children=[]) for name in decks}
    ids={did:name for name,did in decks.items()}
    model_names={m['id']:m['name'] for m in col.models.all()}
    for did,mid,count in col.db.all('select c.did,n.mid,count(*) from cards c join notes n on n.id=c.nid group by c.did,n.mid'):
        if did not in ids:continue
        name=ids[did];stats[name]['direct']+=count
        while name:
            item=stats.setdefault(name,dict(direct=0,total=0,models=[],children=[]))
            item['total']+=count
            if model_names[mid] not in item['models']:item['models'].append(model_names[mid])
            name=name.rpartition('::')[0]
    for name in list(stats):
        child=name
        while '::' in child:
            parent=child.rpartition('::')[0]
            children=stats.setdefault(parent,dict(direct=0,total=0,models=[],children=[]))['children']
            if child not in children:children.append(child)
            child=parent
    for item in stats.values():
        item['children'].sort();item['models'].sort()
    def add_due(node):
        name=ids.get(node.deck_id)
        if name in stats:
            stats[name].update(learning=node.learn_count,review=node.review_count)
        for child in node.children:add_due(child)
    add_due(col.sched.deck_due_tree())
    return stats

def display_preview(col,decks,models,req):
    model=req['model'];deck=req.get('deck')
    if model not in models or deck and deck not in decks:raise ValueError('牌组或笔记类型已经变化，请刷新词卡设置。')
    mid=col.models.by_name(model)['id']
    ids=[did for name,did in decks.items() if not deck or name==deck or name.startswith(deck+'::')]
    if not ids:return {}
    where=','.join('?' for _ in ids)
    cfg=req['cfg']
    example_id=None
    query=cfg.get('battle_search','').strip()
    if req.get('example_fields') and query:
        # Respect the workshop filter without selecting a deck or invoking
        # the scheduler. An exhausted deck can still supply a preview.
        allowed=set(ids)
        for candidate in col.find_cards(query):
            sample=col.get_card(candidate)
            if sample.did in allowed and sample.note().mid==mid:
                example_id=candidate
                break
    if example_id is None:
        row=col.db.first(f'select c.id from cards c join notes n on n.id=c.nid where n.mid=? and c.did in ({where}) order by c.id limit 1',mid,*ids)
        if not row:return {}
        example_id=row[0]
    card=col.get_card(example_id);word=front_word(card,cfg,req['demo'])
    note=card.note()
    result=dict(word=word,card_id=card.id,note_id=card.nid,**card_display(note,cfg,model,word,req['demo']))
    if req.get('example_fields'):
        result['field_values']={name:'\n'.join(lines(note[name])) for name in note.keys()}
    return result

def deck_card_page(col,decks,req):
    deck=req['deck']
    if deck not in decks:raise ValueError('牌组已变化，请刷新。')
    ids=[did for name,did in decks.items() if name==deck or name.startswith(deck+'::')]
    placeholders=','.join('?' for _ in ids)
    rows=col.db.list(f'select id from cards where did in ({placeholders}) and id>? order by id limit 9',*ids,req['after'])
    result=[]
    for cid in rows[:8]:
        card=col.get_card(cid);note=card.note();model=note.note_type()['name']
        word=front_word(card,req['cfg'],req['demo'])
        result.append(dict(id=cid,word=word,deck=col.decks.name(card.did),model=model,**card_display(note,req['cfg'],model,word,req['demo'])))
    return dict(cards=result,next=rows[7] if len(rows)>8 else None)

def queue_roots(decks,cfg):
    whole=cfg.get('search_whole_collection',False)
    selected=list(decks) if whole else cfg['decks']
    descendants=whole or cfg['children']
    selected_set=set(selected)
    def has_selected_parent(name):
        while '::' in name:
            name=name.rpartition('::')[0]
            if name in selected_set:return True
        return False
    for root in decks:
        if root not in selected_set or descendants and has_selected_parent(root):continue
        allowed={did:name for name,did in decks.items() if name==root or descendants and name.startswith(root+'::')}
        yield root,allowed

def next_demo_review(col, decks, cfg, req):
    # An absolute scheduler date stays meaningful when a battle is reopened.
    # The hint is never consulted for drawing, rating or eligibility.
    if (os.environ.get('YL_CANDIDATE_DEMO_ONLY')!='1' or req.get('demo') is not True
            or not cfg.get('due_only') or (cfg.get('battle_search') or '').strip()
            or req.get('excluded_cards') or req.get('excluded_notes')):
        return None
    from datetime import date, timedelta
    from anki.utils import ids2str
    ids={did for _,allowed in queue_roots(decks,cfg) for did in allowed}
    if not ids:return None
    # Only queue 2 has a plain day-based review date without other states.
    row=col.db.first('select min(queue),max(queue),min(due) from cards where did in '+ids2str(list(ids)))
    if not row or row[0]!=2 or row[1]!=2 or type(row[2]) is not int:return None
    try:
        # Fetch both fields together to avoid reading across Anki's day boundary.
        # Use local calendar days from its next cutoff, not 24-hour intervals.
        timing=col._backend.sched_timing_today()
        days=row[2]-timing.days_elapsed
        if days<1 or timing.next_day_at<=0:return None
        return (date.fromtimestamp(timing.next_day_at)+timedelta(days=days-1)).isoformat()
    except (AttributeError,OverflowError,ValueError,TypeError,OSError):
        return None

def empty_queue_reason(col, decks, cfg, req):
    # Use Anki's notion of "due" (including learning cards and its day cutoff).
    # Searching does not draw a card, schedule a review or change a deck limit.
    from anki.utils import ids2str
    prefix = '没有可用词卡。'
    due = col.find_cards("is:due -is:suspended -is:buried")
    rows = col.db.all("select id,nid,did,queue from cards where id in " + ids2str(due)) if due else []
    normal_decks = set(decks.values())
    rows = [row for row in rows if row[2] in normal_decks]
    if not rows:
        upcoming=next_demo_review(col,decks,cfg,req)
        if upcoming:return prefix + f'下一批预计 {upcoming} 到期，届时可刷新。'
        return prefix + '当前牌组没有到期词卡。可等下次到期后刷新并续战。'

    roots = list(queue_roots(decks, cfg))
    allowed_ids = {did for _, allowed in roots for did in allowed}
    query = cfg.get('battle_search', '').strip()
    matches = set(col.find_cards(query)) if query else None
    selected = [row for row in rows if row[2] in allowed_ids and (matches is None or row[0] in matches)]
    if not selected:
        return prefix + '还有到期词卡，但在当前牌组或筛选条件之外。可调整牌组或搜索条件后刷新。'

    held_cards = set(req.get('excluded_cards', ()))
    held_notes = set(req.get('excluded_notes', ()))
    eligible = [row for row in selected if row[0] not in held_cards and row[1] not in held_notes]
    if not eligible:
        return prefix + '当前范围的到期词卡已被本场其他行动占用。可在行动结束后刷新。'

    nodes = {}
    def visit(node):
        nodes[node.deck_id] = node
        for child in node.children:
            visit(child)
    visit(col.sched.deck_due_tree())
    review_decks = {did for _, _, did, queue in eligible if queue == 2}
    for root, allowed in roots:
        if review_decks.isdisjoint(allowed):
            continue
        inherit_above_root = col._backend.get_deck_configs_for_update(decks[root]).apply_all_parent_limits
        for did in review_decks.intersection(allowed):
            name = allowed[did]
            while True:
                node = nodes.get(decks[name])
                # An empty parent has zero direct uncapped reviews even when its
                # limit clips every review in its descendants.
                if node and node.review_count == 0 and (node.review_uncapped > 0 or name != allowed[did]):
                    return prefix + 'Anki 今日复习上限已到，当前范围仍有到期卡。可等次日额度恢复，或调整牌组每日上限后刷新。'
                if '::' not in name or (name == root and not inherit_above_root):
                    break
                name = name.rpartition('::')[0]
    return prefix + '当前范围仍有到期词卡，Anki 暂未将其排入可复习队列。可在 Anki 中检查调度和牌组限额后刷新。'

def queue_candidates(col,decks,cfg,compact=False,target_id=None):
    query=cfg.get('battle_search','').strip()
    matches=set(col.find_cards(query)) if query else None
    for root,allowed in queue_roots(decks,cfg):
        col.decks.select(decks[root])
        sizes=col.sched.get_queued_cards(fetch_limit=1)
        limit=max(1,sizes.learning_count+sizes.review_count+sizes.new_count)
        if compact:
            from mobile_queue import queued_cards
            entries=queued_cards(col,limit,target_id=target_id)
        else:
            entries=col.sched.get_queued_cards(fetch_limit=limit).cards
        for entry in entries:
            card=entry.card
            if card.deck_id not in allowed or matches is not None and card.id not in matches:continue
            if card.queue not in (0,1,2,3) or cfg.get('due_only') and card.queue==0:continue
            yield allowed[card.deck_id],entry

def add_duel_demo(col):
    tag='yl-card-duel-sample'
    model=col.models.by_name('旅团学习卡')
    if not model or col.find_notes('tag:'+tag):
        return
    did=col.decks.id('旅团示例::对决')
    entries=[
        ('風が止んだ。','短句','风停了。'),
        ('鍵は机の上にある。','短句','钥匙在桌上。'),
        ('駅まで一緒に歩こう。','短句','一起走到车站吧。'),
        ('もう一度読んでください。','短句','请再读一遍。'),
        ('〜ながら','语法','一边……一边……，主语通常相同。'),
        ('〜までに','语法','表示必须完成某事的最迟时间。'),
        ('〜ておく','语法','为后续需要事先做某件事。'),
        ('〜かもしれない','语法','表示有可能发生或是某种情况。'),
    ]
    for text,category,meaning in entries:
        demo_note(col,model,did,text,'',meaning,category,meaning,tag)
    col.sched.set_due_date(col.find_cards('tag:'+tag+' is:new'),'0')

def duel_token(scope,card):
    return hashlib.sha256(str((scope,card.id,card.queue,card.reps,card.due,card.lapses,card.mod)).encode()).hexdigest()

def duel_queue(col,decks,cfg,req,scope):
    excluded_notes=set(req.get('excluded_notes',[]))
    eligible=[(name,entry.card.id) for name,entry in queue_candidates(col,decks,dict(cfg,due_only=True),
                                                                     compact=req.get('text_only',False))
              if entry.card.note_id not in excluded_notes]
    if req['op']=='duelPoolCount':
        return dict(availableCards=len({identifier for _, identifier in eligible}))
    if not eligible:
        return dict(scope=scope)
    # Never serve a stored front. The native scheduler and other active modes retain
    # first refusal. A token also binds collection identity and the current review step.
    preferred=req.get('prefer_card')
    card=None
    if type(preferred) is int and req.get('prefer_token'):
        for name,identifier in eligible:
            if identifier==preferred:
                candidate=col.get_card(identifier)
                if duel_token(scope,candidate)==req['prefer_token']:
                    card=candidate
                break
    if card is None:
        name,identifier=random.SystemRandom().choice(eligible)
        card=col.get_card(identifier)
    note=card.note()
    model=note.note_type()['name']
    summary=front_word(card,cfg,req['demo'],note=note,model=model)
    fields=card_display(note,cfg,model,summary,req['demo'])
    token=duel_token(scope,card)
    return dict(scope=scope,card=dict(id=card.id,note_id=card.nid,deck=name,summary=summary,token=token,
                                     front_display=fields['front_display'],front_rich=fields['front_rich']))

_undo_review = None
_issued_faces = {}

def face_markup(c,op):
    markup=c.answer() if op=='back' else c.question()
    markup=re.sub(r'\[sound:([^\]]+)\]',r'<audio controls src="\1"></audio>',markup)
    tags=c.answer_av_tags() if op=='back' else c.question_av_tags()
    for i,tag in enumerate(tags):
        if hasattr(tag,'filename'):
            markup=re.sub(r'\[anki:play:[qa]:'+str(i)+r'\]',lambda _: '<audio controls src="'+escape(tag.filename,quote=True)+'"></audio>',markup)
    return markup

def render_face(col,c,cfg,demo,op,summary,text_only=False):
    model=c.note().note_type()['name']
    if text_only:
        return card_display(c.note(),cfg,model,summary,demo) if op=='back' else {}
    result={'html':embed_media(face_markup(c,op),col.media.dir())}
    if op=='back':result.update(card_display(c.note(),cfg,model,summary,demo))
    return result

class HistoryMedia(HTMLParser):
    """Resolve only local Anki media that the desktop player can decode."""
    types={'img':('image/png','image/jpeg'),
           'audio':('audio/wav','audio/x-wav','audio/mpeg','audio/ogg','application/ogg'),
           'source':('audio/wav','audio/x-wav','audio/mpeg','audio/ogg','application/ogg')}

    def __init__(self,directory):
        super().__init__()
        self.reader=CardMedia('',directory)
        self.files=[]
        self.seen=set()
        self.bytes=0
        self.unavailable=False

    def handle_starttag(self,tag,attrs):
        source=dict(attrs).get('src')
        if tag not in self.types or not source or source in self.seen:return
        self.seen.add(source)
        if len(self.files)>=8:
            self.unavailable=True
            return
        uri=self.reader.uri(source,self.types[tag])
        if uri==source:
            self.unavailable=True
            return
        header,data=uri.split(',',1)
        mime=header[5:].split(';',1)[0]
        if mime not in self.types[tag] or self.bytes+len(data)>8000000:
            self.unavailable=True
            return
        self.bytes+=len(data)
        self.files.append(dict(mime=mime,data=data,face=self.face))

def history_media(col,card):
    parser=HistoryMedia(col.media.dir())
    for face in ('front','back'):
        parser.face=face
        parser.feed(face_markup(card,face))
        parser.close()
        parser.reset()
    return dict(media=parser.files,media_unavailable=parser.unavailable)

def sync_account_collection(collection,auth,sync_media,validate_endpoint):
    from anki.sync import SyncStatus

    try:
        status=collection.sync_status(auth)
        if status.new_endpoint:
            auth.endpoint=validate_endpoint(status.new_endpoint)
        if status.required==SyncStatus.FULL_SYNC:
            return dict(state='full')
        state='current'
        if status.required!=SyncStatus.NO_CHANGES:
            backup_dir=Path(collection.path).parent/'backups'
            backup_dir.mkdir(exist_ok=True)
            collection.create_backup(backup_folder=str(backup_dir),force=False,wait_for_completion=True)
            result=collection.sync_collection(auth,False)
            if result.required!=result.NO_CHANGES:
                return dict(state='full')
            if result.new_endpoint:
                auth.endpoint=validate_endpoint(result.new_endpoint)
            state='synced'
    except Exception as exc:
        raise ValueError('牌组与评分同步未确认。请检查网络或桌面 Anki 的登录状态，再重试同步。') from exc

    if not sync_media:
        return dict(state=state,media='disabled')
    try:
        # Media can change while the collection reports NO_CHANGES. Start its
        # separate task in both cases, and surface any error reported on joining it.
        collection.sync_media(auth)
        deadline=time.monotonic()+720
        while collection.media_sync_status().active:
            if time.monotonic()>=deadline:
                collection.abort_media_sync()
                return dict(state=state,media='pending')
            time.sleep(.25)
    except Exception:
        return dict(state=state,media='pending')
    return dict(state=state,media='synced')

def release_review():
    global _undo_review
    if _undo_review is not None:
        held=_undo_review;_undo_review=None
        held['col'].close()

def main(req, retain_review=False, collection_scope=None, expected_crt=None):
    global _undo_review
    path=Path(req['file']);fresh=not path.exists()
    if req['op']=='undoReview':
        proof=Path(req['proof']);marker=proof.with_suffix('.undone');intent=proof.with_suffix('.undoing')
        expected=json.loads(proof.read_text(encoding='utf8'))['review']
        if marker.exists():return json.loads(marker.read_text(encoding='utf8'))
        held=_undo_review
        if intent.exists() and held is None:
            recovery=Collection(str(path))
            try:
                if not recovery.db.scalar('select count(*) from revlog where id=?',expected[0]):
                    result={'undone':expected};marker.write_text(json.dumps(result),encoding='utf8');return result
            finally:recovery.close()
        if held is None or held['path']!=str(path.resolve()) or held['proof']!=str(proof.resolve()) or held['review']!=expected:
            raise ValueError('原生撤回窗口已结束：只能在本次会话中、打开下一张卡之前撤回最近评分。')
        col=held['col']
        exists=col.db.scalar('select count(*) from revlog where id=?',expected[0])
        if exists and list(col.db.first('select id,cid,ease from revlog order by id desc limit 1') or [])!=expected:
            raise ValueError('Anki已有更新的评分，未撤回任何记录。')
        if exists:
            intent.write_text(json.dumps(expected),encoding='utf8')
            col.undo()
        elif not intent.exists():raise ValueError('评分记录已变化，未撤回任何记录。')
        if col.db.scalar('select count(*) from revlog where id=?',expected[0]):
            raise ValueError('原生撤回未移除目标评分，保留游戏进度等待核对。')
        result={'undone':expected}
        tmp=marker.with_suffix('.undone.tmp');tmp.write_text(json.dumps(result),encoding='utf8');os.replace(tmp,marker)
        release_review()
        return result
    # A new native operation ends the previous answer's single-step undo window.
    release_review()
    if req['op']=='releaseReview':return {}
    if fresh and not req['demo']:raise ValueError('所选资料库不存在')
    if req.get('profile') and req['op']!='accountSync':
        from desktop_profile import validate_source
        validate_source(req)
    if req['op']=='accountSync':
        if not req.get('profile'):raise ValueError('请先选择已登录的 Anki 档案')
        from desktop_profile import ankiweb_endpoint,session_settings
        src={k:req[k] for k in ('profile','file','account_id','demo')}
        key,endpoint,sync_media=session_settings(src)
        from anki.sync import SyncAuth
        auth=SyncAuth(hkey=key,io_timeout_secs=60)
        if endpoint:auth.endpoint=endpoint
        collection=Collection(str(path))
        try:
            return sync_account_collection(collection,auth,sync_media,ankiweb_endpoint)
        finally:collection.close()

    path.parent.mkdir(parents=True,exist_ok=True);col=Collection(str(path));old=col.decks.current()['id']
    try:
        if fresh:demo(col)
        if req['demo']:
            upgrade_demo_content(col)
            extend_demo_volley(col)
            if fresh:
                # Seed only a newly created sample, never a personal collection.
                col.sched.set_due_date(col.find_cards('deck:旅团示例 is:new'), '0')
            if req['op'] in ('duelPool','duelPoolCount'):
                add_duel_demo(col)
        if expected_crt is not None and col.crt!=expected_crt:raise ValueError('导入资料库身份已变化，请重新核对迁移包')
        identity=(str(path.resolve()),path.stat().st_ino,col.crt)
        studio_collection=req.get('studio_collection')
        if req['demo'] and isinstance(studio_collection,str) and re.fullmatch(r'[a-f0-9]{32}',studio_collection):
            identity=('studio-demo',studio_collection,col.crt)
        scope=collection_scope or hashlib.sha256(str(identity).encode()).hexdigest()
        if req.get('scope',scope)!=scope:raise ValueError('资料库身份已变化，请重新出发')
        if req['op']=='identity':return dict(scope=scope)
        if req['op']=='undoStatus':
            # This read follows the usual collection identity check. Never undo or
            # resubmit a review when recovering a lost reply from the native worker.
            expected=req['review']
            row=col.db.first('select id,cid,ease from revlog where id=?',expected[0])
            if row and list(row)!=expected:raise ValueError('撤回记录不一致，请保留原进度并核对评分。')
            return dict(state='present' if row else 'removed',review=expected)
        if req['op']=='audit':
            return {str(rid):('已核对' if tuple(col.db.first('select cid,ease from revlog where id=?',rid) or ())==(cid,ease) else '当前库未找到相符评分，保留原战果待核对') for rid,cid,ease in req['reviews']}
        if req['op']=='check':
            proof=Path(req['proof']);plan=proof.with_suffix('.intent')
            if not plan.exists():raise ValueError('尚无原生提交凭据；请保留记录，勿重复评分')
            rid,cid,ease=json.loads(plan.read_text(encoding='utf8'))
            row=col.db.first('select id,cid,ease from revlog where id=?',rid)
            if not row or tuple(row)!=(rid,cid,ease):raise ValueError('原生记录与回执尚无法精确对应，请保留待核对状态')
            result=dict(review=row,queue=col.get_card(cid).queue)
            tmp=proof.with_suffix('.tmp');tmp.write_text(json.dumps(result),encoding='utf8');os.replace(tmp,proof);return result
        decks={d.name:d.id for d in col.decks.all_names_and_ids() if not col.decks.is_filtered(d.id)}
        if req['op'] in ('duelPool','duelPoolCount'):
            return duel_queue(col,decks,req['cfg'],req,scope)
        models={m['name']:[f['name'] for f in m['flds']] for m in col.models.all()}
        if req['op']=='info':return dict(scope=scope,decks=list(decks),models=models,auto_fields={m:auto_fields(names) for m,names in models.items()},catalog=deck_catalog(col,decks))
        if req['op']=='deckCards':return deck_card_page(col,decks,req)
        if req['op']=='displayPreview':return display_preview(col,decks,models,req)
        cfg=req['cfg'];selected=[n for n in decks if any(n==v or cfg['children'] and n.startswith(v+'::') for v in cfg['decks'])]
        if req['op']=='historyFace':
            identifier=req['card_id']
            if not col.db.scalar('select count(*) from cards where id=?',identifier):
                raise ValueError('当前牌组找不到这张历史词卡')
            card=col.get_card(identifier)
            display=render_face(col,card,cfg,req['demo'],'back',front_word(card,cfg,req['demo']),True)
            if req.get('with_media'):display.update(history_media(col,card))
            return display
        face_config=hashlib.sha256(json.dumps(cfg,sort_keys=True).encode()).hexdigest()
        face_key=(scope,req.get('token'),face_config)
        if req['op'] in ('front','back') and face_key in _issued_faces:
            known=_issued_faces[face_key];card=col.get_card(known['id'])
            actual=hashlib.sha256(str((scope,card.id,card.queue,card.reps,card.due,card.lapses,card.mod)).encode()).hexdigest()
            if actual==req['token'] and decks.get(known['deck'])==card.did:
                return render_face(col,card,cfg,req['demo'],req['op'],front_word(card,cfg,req['demo']),req.get('text_only',False))
        def mapping(c):
            n=c.note();model=n.note_type()['name'];field=cfg['fields'].get(model,'');value=n[field] if field in n else None
            rule=next((i for i,r in enumerate(cfg['rules']) if (r['value'] in n.tags if r['op']=='tag' else value is not None and (value==r['value'] if r['op']=='eq' else r['value'] in value))),None)
            action=cfg['fallback'] if rule is None else cfg['rules'][rule]['action']
            if cfg.get('combat_mode')=='volley-v3':action='attack'
            return model,field,value,rule,action
        cards=[];states={};total=0
        counts=dict(attack=0,shield=0,heal=0,skip=0,unmatched=0)
        known=_issued_faces.get(face_key) if req['op']=='rate' else None
        candidates=queue_candidates(col,decks,cfg,compact=retain_review,
                                    target_id=known['id'] if known else None)
        if req['op']=='pool' and (req.get('excluded_notes') or req.get('excluded_cards')):
            excluded_notes=set(req.get('excluded_notes',[]));excluded_cards=set(req.get('excluded_cards',[]))
            candidates=((d,x) for d,x in candidates if x.card.note_id not in excluded_notes and x.card.id not in excluded_cards)
        if req['op']=='searchCount':
            learning=review=0;ready_notes=set();new_notes=set()
            excluded=set(req.get('excluded_notes',[]))
            for _,x in candidates:
                if x.card.note_id in excluded:continue
                if x.card.queue==2:review+=1
                else:learning+=1
                (new_notes if x.card.queue==0 else ready_notes).add(x.card.note_id)
            new_limit=req.get('new_limit',len(new_notes))
            notes=len(ready_notes)+min(new_limit,len(new_notes-ready_notes))
            return dict(learning=learning,review=review,notes=notes,
                        empty_reason=empty_queue_reason(col,decks,cfg,req) if not notes and cfg.get('due_only') else '')
        if req['op']=='pool' and cfg.get('sample_hand'):
            # UB can reserve at most four notes. A uniform sample of eight
            # distinct notes leaves four even if all four held notes occur.
            notes={};siblings={};rng=random.SystemRandom()
            for d,x in candidates:
                nid=x.card.note_id;siblings[nid]=siblings.get(nid,0)+1
                if siblings[nid]==1 or rng.randrange(siblings[nid])==0:notes[nid]=(d,x)
            candidates=rng.sample(list(notes.values()),min(len(notes),8))
        elif req['op']=='pool':
            for d in selected:total+=col.db.scalar('select count(*) from cards where did=? and type=0',decks[d])
        for d,x in candidates:
            queued=x.card
            token=hashlib.sha256(str((scope,queued.id,queued.queue,queued.reps,queued.due,queued.lapses,queued.mtime_secs)).encode()).hexdigest()
            if req['op']!='pool' and token!=req.get('token'):continue
            if req['op']=='rate':
                # Queue membership and native scheduling states are already verified.
                # Rating does not need to render the note or inspect remaining cards.
                states[queued.id]=x.states
                cards.append(dict(id=queued.id,token=token))
                break
            c=col.get_card(queued.id)
            model,field,value,rule,action=mapping(c)
            summary=front_word(c,cfg,req['demo'])
            display=card_display(c.note(),cfg,model,summary,req['demo']);front=display['front_display']
            cards.append(dict(front_display=front,front_rich=display['front_rich'],id=c.id,note_id=c.nid,deck=d,model=model,field=field,value=value,rule=rule,action=action,new=c.queue==0,token=token,summary=summary))
            _issued_faces[(scope,token,face_config)]={'id':c.id,'deck':d}
            if len(_issued_faces)>512:_issued_faces.pop(next(iter(_issued_faces)))
            if c.queue==0:counts[action]+=1;counts['unmatched']+=int(rule is None)
        if req['op']=='pool':
            playable={action:0 for action in ('attack','shield','heal')}
            for card in cards:
                if card['action'] in playable:playable[card['action']]+=1
            return dict(cards=cards,total=total,available=sum(c['new'] for c in cards),counts=counts,playableCounts=playable,
                        empty_reason=empty_queue_reason(col,decks,cfg,req) if not cards and cfg.get('due_only') else '')
        h=next((v for v in cards if v['token']==req['token']),None)
        if not h:raise ValueError('该卡或学习步骤已不在当前调度队列，请结束回合重新抽取')
        c=col.get_card(h['id'])
        if req['op'] in ('front','back'):
            return render_face(col,c,cfg,req['demo'],req['op'],h['summary'],req.get('text_only',False))
        # Build the answer from the exact native states returned for the chosen card.
        # A queue-owning reviewer would only accept its top card. Use an exclusive
        # collection session with no active reviewer queue to commit this answer.
        original=(c.queue,c.reps,c.due,c.lapses,c.mod)
        col.decks.select(old);col.close();col=None
        col=Collection(str(path));c=col.get_card(h['id'])
        if original!=(c.queue,c.reps,c.due,c.lapses,c.mod):raise ValueError('卡片已变化，未提交评分')
        rating=req['rating'];c.start_timer()
        native_rating=[CardAnswer.AGAIN,CardAnswer.HARD,CardAnswer.GOOD,CardAnswer.EASY][rating-1]
        for _ in range(32):
            answer=col.sched.build_answer(card=c,states=states[c.id],rating=native_rating)
            rid=answer.answered_at_millis
            if not col.db.scalar('select count(*) from revlog where id=?',rid):
                break
            time.sleep(.002)
        else:
            raise ValueError('评分时间标记冲突，请重试。')
        answer.milliseconds_taken=int(min(c.time_limit(),max(0,time.time()*1000-req['started'])))
        proof=Path(req['proof']);plan=proof.with_suffix('.intent')
        with plan.open('x',encoding='utf8') as f:
            json.dump([rid,c.id,rating],f);f.flush();os.fsync(f.fileno())
        col.sched.answer_card(answer)
        row=col.db.first('select id,cid,ease from revlog where cid=? order by id desc limit 1',c.id)
        if not row or tuple(row[1:])!=(c.id,rating):raise ValueError('评分回执待核对')
        result=dict(review=row,queue=col.get_card(c.id).queue)
        proof=Path(req['proof']);tmp=proof.with_suffix('.tmp');tmp.write_text(json.dumps(result),encoding='utf8');os.replace(tmp,proof)
        if retain_review or '--serve' in sys.argv:
            _undo_review=dict(col=col,path=str(path.resolve()),proof=str(proof.resolve()),review=list(row))
            col=None
        return result
    finally:
        if col is not None:col.decks.select(old);col.close()
if __name__=='__main__':
    if '--serve' in sys.argv:
        for line in sys.stdin:
            try:result=main(json.loads(line))
            except Exception as e:result={'error':str(e)}
            print('YL_NATIVE_RESULT '+json.dumps(result,ensure_ascii=True),flush=True)
        release_review()
    else:
        try:print(json.dumps(main(json.load(sys.stdin)),ensure_ascii=True))
        except Exception as e:print(json.dumps({'error':str(e)}))


