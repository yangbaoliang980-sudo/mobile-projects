"""One saved configuration and one resumable expedition per game save."""
import copy,hashlib,json,os,random,sqlite3,subprocess,sys,time,uuid
from pathlib import Path
from contextlib import closing
from portable_runtime import native_runtime
from native_worker import NativeWorker
import study_volley
ROOT=Path(__file__).resolve().parent
ACTIONS=('attack','shield','heal')
def recent_volley_accuracy(session):
    """Keep the four-review window, excluding undos, drafts and cardless UBs."""
    if (session or {}).get('single_strike'):
        ratings=[]
        for entry in reversed(session.get('action_log') or []):
            action=entry.get('action') or {}
            if action.get('kind')!='normal' or len(action.get('ratings') or [])!=1:continue
            ratings.append(action['ratings'][0])
            if len(ratings)==4:return ratings.count(3)/4.0
        return 0.0
    for entry in reversed((session or {}).get('action_log') or []):
        ratings=(entry.get('action') or {}).get('ratings') or []
        if len(ratings)==4:return sum(r==3 for r in ratings)/4.0
    return 0.0


def latest_boss_turn(session):
    """Present the committed enemy turn even when a later effect restores HP."""
    turns = session.get('turn_log') or []
    if not turns or not session['frame'].get('phases'):
        return None
    turn = turns[-1]
    before, after = turn['before'], turn['after']
    sides = {unit['unit_id']: unit['side'] for frame in (before, after) for unit in frame['units']}
    hits = {}
    seen = set()
    for event in turn['events']:
        if event['event_type'] != 'DAMAGE_APPLIED' or event['seq'] in seen:
            continue
        seen.add(event['seq'])
        data = event['data']
        target = data['target_unit_id']
        if sides.get(data['source_unit_id']) != 'ENEMY' or sides.get(target) != 'PLAYER':
            continue
        damage = hits.setdefault(target, dict(target_id=target, hp_loss=0, absorbed=0))
        damage['hp_loss'] += data['hp_loss']
        damage['absorbed'] += data['absorbed']
    intent = before.get('intent') or {}
    return dict(turn=before['turn'], action_kind=intent.get('action_kind'),
                skill_id=intent.get('skill_id'), hits=list(hits.values()))

DEFAULT=dict(decks=['旅团示例'],children=True,fields={'旅团学习卡':'分类'},rules=[dict(op='tag',value='防御',action='shield')]+[dict(op='eq',value=k,action=v) for k,v in zip(('动词','名词','形容词'),ACTIONS)],fallback='skip',draw=4,limit=100,hide=True,variety=False)
def battle_contributions(session):
    totals={u['unit_id']:dict(damage=0,received=0,healing=0,shielding=0,absorbed=0,fractures=0)
            for u in session['frame']['units']}
    seen=set()
    rows=[row for log in ('action_log','turn_log') for row in session.get(log,[])]
    for row in rows:
        effect_sources={}
        actor=(row.get('action') or {}).get('actor')
        for event in row.get('events',[]):
            if event['seq'] in seen:continue
            seen.add(event['seq'])
            kind,data=event['event_type'],event['data']
            source=totals.get(data.get('source_unit_id'))
            target=totals.get(data.get('target_unit_id'))
            if kind=='EFFECT_STARTED':
                for target_id in data.get('target_unit_ids',[]):
                    effect_sources[target_id]=data.get('source_unit_id')
            elif kind=='DAMAGE_APPLIED':
                if source is not None:source['damage']+=data['hp_loss']
                if target is not None:
                    target['received']+=data['hp_loss']
                    target['absorbed']+=data.get('absorbed',0)
            elif kind=='HEAL_APPLIED' and source is not None:
                source['healing']+=data['amount']
            elif kind=='SHIELD_CHANGED' and data.get('delta',0)>0:
                guardian=totals.get(effect_sources.get(data.get('target_unit_id'),actor))
                if guardian is not None:guardian['shielding']+=data['delta']
            elif kind=='BOSS_PHASE_PROPOSED' and actor in totals:
                totals[actor]['fractures']+=1
    # The engine applies the off-field skill on a friendly action. In the
    # report, attribute only that recorded grant to the companion.
    lantern=session['frame'].get('companion') or {}
    owner=totals.get(lantern.get('actor'))
    grant=lantern.get('amount',0)
    if owner and grant>0 and owner['shielding']>=grant:
        owner['shielding']-=grant
        totals['companion.yandeng']=dict(damage=0,received=0,healing=0,shielding=grant,absorbed=0,fractures=0)
    return totals

def final_damage(session):
    return {unit:[row['damage'],row['received']] for unit,row in battle_contributions(session).items()}

def study_action_details(session):
    actions=[]
    for row in session.get('action_log', []):
        action=row.get('action') or {}
        ratings=action.get('ratings') or []
        if not ratings:
            continue
        results=[]
        for event in row.get('events', []):
            data=event['data']
            kind=event['event_type']
            target=data.get('target_unit_id')
            if kind=='DAMAGE_APPLIED' and target:
                results.append(dict(target=target,kind='damage',amount=data['hp_loss'],absorbed=data.get('absorbed',0)))
            elif kind=='HEAL_APPLIED' and target and data.get('amount',0)>0:
                results.append(dict(target=target,kind='heal',amount=data['amount']))
            elif kind=='SHIELD_CHANGED' and target and data.get('delta',0)>0:
                results.append(dict(target=target,kind='shield',amount=data['delta']))
        actions.append(dict(id=action.get('id'),turn=row['before']['turn'],
                            actor=action.get('actor'),
                            skill=action.get('skill_name') or ('UB' if action.get('kind')=='ub' else '普通攻击'),
                            good=ratings.count(3),forgotten=ratings.count(1),results=results))
    return actions

def worker(python,script,request,env=None):
    r=subprocess.run([python,'-B','-X','utf8',str(ROOT/script)],input=json.dumps(request),encoding='utf8',capture_output=True,env=env,timeout=900 if request.get('op')=='accountSync' else 45,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if r.returncode:raise ValueError(r.stderr[-700:])
    value=json.loads(r.stdout.strip().splitlines()[-1])
    if 'error' in value:raise ValueError(value['error'])
    return value
def reused_worker(app,name,python,script,request,env):
    script=ROOT/script
    process=getattr(app,name,None)
    if process is None or not process.available(python,script,env):
        if process is not None:process.close()
        process=NativeWorker(python,script,env)
        setattr(app,name,process)
    return process.call(request)
class StudySelectionConflict(ValueError):
    """The displayed learning action no longer matches the saved selection."""

def valid_rule(rule):
    return (isinstance(rule,dict) and rule.get('op') in ('eq','has','tag')
            and isinstance(rule.get('value'),str) and bool(rule['value'])
            and rule.get('action') in ACTIONS)

def valid_field_limit(rule):
    return (isinstance(rule,dict) and type(rule.get('max')) is int and 0<=rule['max']<=2147483647
            and isinstance(rule.get('replacement','[空]'),str))

def checked(c,allow_empty_decks=False):
    if not isinstance(c,dict):raise ValueError('学习设置必须是一个对象')
    for key,maximum in (('draw',12),('limit',100)):
        if type(c.get(key)) is not int or not 1<=c[key]<=maximum:
            raise ValueError('请将每回合候选设为 1–12 的整数，将本场最多评分的新卡数设为 1–100 的整数，再重新核对配置')
    if c.get('fallback') not in (*ACTIONS,'skip'):raise ValueError('未匹配行动无效')
    if type(c.get('back_seconds',2)) is not int or c.get('back_seconds',2) not in (1,2,4,8):raise ValueError('卡背显示时间请选择 1、2、4 或 8 秒')
    decks=c.get('decks')
    if not isinstance(decks,list) or not all(isinstance(d,str) and d for d in decks):
        raise ValueError('牌组必须是名称列表')
    if type(c.get('search_whole_collection',False)) is not bool or not isinstance(c.get('battle_search',''),str) or len(c.get('battle_search',''))>2048:raise ValueError('搜索式最多支持 2048 个字符')
    if not decks and not allow_empty_decks and not c.get('search_whole_collection'):raise ValueError('请检查规则和牌组：至少选一个牌组')
    if any(type(c.get(k)) is not bool for k in ('children','variety','hide')):
        raise ValueError('子牌组、类别覆盖和隐藏类别必须是布尔开关')
    fields=c.get('fields')
    if not isinstance(fields,dict) or not all(isinstance(v,str) for v in fields.values()):
        raise ValueError('分类字段必须按笔记类型映射到字段名')
    for key in ('meaning_fields','pitch_fields','reading_fields'):
        if not isinstance(c.get(key,{}),dict) or not all(isinstance(v,str) for v in c.get(key,{}).values()):
            raise ValueError('卡背字段映射无效')
    if not isinstance(c.get('word_fields',{}),dict) or not all(isinstance(v,str) for v in c.get('word_fields',{}).values()):
        raise ValueError('单词正面字段无效')
    limits=c.get('field_limits',{})
    if not isinstance(limits,dict) or any(not isinstance(fields,dict) or any(not valid_field_limit(rule) for rule in fields.values()) for fields in limits.values()):
        raise ValueError('字段字数上限必须是非负整数')
    highlights=c.get('field_highlights',{})
    if not isinstance(highlights,dict) or any(not isinstance(sides,dict) or any(side not in ('front','back') or not isinstance(keys,list) or not all(isinstance(k,str) for k in keys) for side,keys in sides.items()) for sides in highlights.values()):
        raise ValueError('字段高光设置无效')
    layout=c.get('card_layout',{})
    if not isinstance(layout,dict):raise ValueError('正反面显示设置无效')
    for sides in layout.values():
        if not isinstance(sides,dict):raise ValueError('笔记类型的显示设置无效')
        for side,rows in sides.items():
            if side not in ('front','back') or not isinstance(rows,list) or not all(isinstance(k,str) and (k in ('@pitch','@word','@meaning','@kana') or k.startswith('field:') and k[6:]) for k in rows):raise ValueError('正反面项目无效')
    if not isinstance(c.get('rules'),list) or not all(valid_rule(r) for r in c['rules']):
        raise ValueError('映射规则不完整。请填写各条规则的匹配内容并选择行动，或删除无用规则，再保存设置')
    return c

def repair_draft(stored,demo):
    """Suggest an editable copy. Reading old settings never writes this draft."""
    c=stored if isinstance(stored,dict) else {}
    draft=copy.deepcopy(DEFAULT)
    decks=c.get('decks',draft['decks'] if demo else [])
    if isinstance(decks,str):decks=[decks]
    draft['decks']=[d for d in decks if isinstance(d,str) and d] if isinstance(decks,list) else []
    fields=c.get('fields',{})
    draft['fields']={k:v for k,v in fields.items() if isinstance(v,str)} if isinstance(fields,dict) else {}
    for key in ('word_fields','meaning_fields','pitch_fields','reading_fields'):
        if isinstance(c.get(key),dict):draft[key]={k:v for k,v in c[key].items() if isinstance(v,str)}
    rules=c.get('rules',[])
    draft['rules']=[r for r in rules if valid_rule(r)] if isinstance(rules,list) else []
    limits=c.get('field_limits')
    if isinstance(limits,dict):
        draft['field_limits']={model:{name:r for name,r in fields.items() if valid_field_limit(r)} for model,fields in limits.items() if isinstance(fields,dict)}
    highlights=c.get('field_highlights')
    if isinstance(highlights,dict):
        draft['field_highlights']={m:{side:[k for k in keys if isinstance(k,str)] for side,keys in sides.items() if side in ('front','back') and isinstance(keys,list)} for m,sides in highlights.items() if isinstance(sides,dict)}
    layout=c.get('card_layout')
    if isinstance(layout,dict):
        draft['card_layout']={m:{side:list(rows) for side,rows in sides.items()
                                if side in ('front','back') and isinstance(rows,list)
                                and all(isinstance(v,str) and (v in ('@pitch','@word','@meaning','@kana') or v.startswith('field:') and v[6:]) for v in rows)}
                              for m,sides in layout.items() if isinstance(sides,dict)}
    if type(c.get('back_seconds')) is int and c['back_seconds'] in (1,2,4,8):draft['back_seconds']=c['back_seconds']
    if isinstance(c.get('battle_search'),str):draft['battle_search']=c['battle_search'][:2048]
    if type(c.get('search_whole_collection')) is bool:draft['search_whole_collection']=c['search_whole_collection']
    for k in ('children','variety','hide'):
        if type(c.get(k)) is bool:draft[k]=c[k]
        elif c.get(k) in ('true','false'):draft[k]=c[k]=='true'
    for k,maximum in (('draw',12),('limit',100)):
        if type(c.get(k)) is int and 1<=c[k]<=maximum:draft[k]=c[k]
    if c.get('fallback') in (*ACTIONS,'skip'):draft['fallback']=c['fallback']
    return draft

def handle(app,b):
    from p21_persistence.fs import file_lock
    root=app.directory/'study-adventure';root.mkdir(exist_ok=True)
    with file_lock(root/'session.lock',timeout=0):
        return locked(app,b)

# Keep unreadable archives in place while projecting the remaining sessions.
ARCHIVED_SESSIONS = """from items where k like 'history.%' and case when json_valid(v) then
    json_type(v,'$.id') = 'text' and json_type(v,'$.log') = 'array' and
    json_type(v,'$.frame') = 'object' end"""

# Fixed v3 demo vocabulary only. Use the first eligible, committed log entry.
# Nothing from the hand, arbitrary fields or the player's deck is interpolated.
PLAZA_SCENES = {
    word: line for group, line in (
        ('守る', '凯露嘴上说不用人护送，过弯时却伸手替我挡住了低垂的树枝。'),
        ('読む 書く 本 紙', '凯露把纸页举向太阳。透过纸背，我们读出了箭头旁的小字。'),
        ('走る 歩く 足 道', '我在岔口停住脚。凯露已经走出好远，又跑回来牵住了我的手。'),
        ('山 川 森', '远处山谷传来水声。凯露在地图上添了一条穿过松林的小河。'),
        ('明るい 青い 空', '云散开时，天空蓝得透亮。塔顶有面小镜子正朝我们闪光。'),
        ('長い 近い 遠い', '凯露用手指比了比塔尖。她说不远，我们却走到面包都吃完了。'),
        ('聞く 話す 声 耳 呼ぶ', '我听见有人在叫我的名字。凯露竖起耳朵，指向石墙后的窄巷。'),
        ('見る 目 美しい', '凯露让我闭上眼。再睁开时，整座城的灯都亮了。'),
        ('食べる 飲む 買う 店', '面包店重新开张了。凯露买了两份，把更热的那份塞给了我。'),
        ('待つ 時間 遅い 早い', '钟楼还没响，凯露就到了。她说只等了一小会，茶却已经凉透。'),
        ('行く 来る 帰る 家', '凯露把归途也画上了。她说，出门冒险的人总得知道怎么回家。'),
        ('立つ 座る 駅', '我们在旧车站的长椅上歇脚。哨声一响，凯露第一个站了起来。'),
        ('開ける 閉める', '凯露轻轻推开木门。门合上前，一只小鸟从缝里钻了出来。'),
        ('起きる 寝る 朝', '凯露还困得睁不开眼，听见要出发，耳朵倒是先醒了。'),
        ('泳ぐ 海 水', '石桥下的小鱼游成一支箭。凯露趴在栏杆上，猜河水会流向哪片海。'),
        ('作る 持つ 手', '凯露捡起一截细绳，做成了手环。她说这样就不会弄丢那张纸了。'),
        ('送る 友達 優しい 心', '凯露在纸角画了一只猫，说是送给朋友的。翻过来，是我的名字。'),
        ('選ぶ 町', '镇口有两条路。我们选了有脚印的那条，结果遇到一群偷跑的羊。'),
        ('雨', '雨水晕开了墨迹。凯露赶忙把手记藏进披风里，自己的耳尖却淋湿了。'),
        ('雪 冬 白い', '远山的积雪白得发亮。凯露在纸上画了个雪人，还给它添了猫耳。'),
        ('風 花 木 春', '风吹得花瓣打着转。凯露拣了一片，夹在地图标着观测塔的那一页。'),
        ('火 赤い', '石阶边还留着一点火星。凯露吹亮了灯芯，红光映出了第二排脚印。'),
        ('月 星 夜 黒い', '夜色落下，凯露把小灯熄了。原来箭头指的地方，正有一颗星升起。'),
        ('昼 夏', '正午的石板晒得发烫。凯露挪了挪遮阳伞，分给我一小片阴凉。'),
        ('秋 昨日', '凯露从昨天那页抖出一片枫叶。叶脉和塔上的纹路竟然一模一样。'),
        ('学校 先生 学生', '路过学校时，孩子们喊凯露老师。她红着脸，在黑板上教大家认星座。'),
        ('今日 明日', '我把今天的日期写在纸边。凯露在下面补了一行，明天还要一起出发。'),
        ('名前', '凯露把我们俩的名字写在纸背。她说，捡到的人就知道该还给谁了。'),
        ('大きい 小さい', '那么大的钟楼，钥匙却比指甲还小。凯露把它系在了铃铛旁。'),
        ('新しい 古い', '旧地图上的道路消失了。凯露抽出铅笔，决定和我一起画一条新的。'),
        ('高い 低い', '凯露踮起脚去够高处的路牌。我低下身，让她踩着我的肩膀。'),
        ('広い 狭い', '穿过只能侧身走的窄巷，一片开阔的草地忽然出现在眼前。'),
        ('強い 弱い', '风越来越强，灯光却越来越弱。我们一人护一边，终于保住了火苗。'),
        ('楽しい', '凯露笑出了声。说好只看一眼的街头戏法，我们一连看了三场。'),
    ) for word in group.split()
}

# The second and third stops revisit the same motifs at two different landmarks.
# No deck text is used to construct a scene unless the static demo key matched.
CLOCK_SCENES = {key: (tower, gallery) for keys,tower,gallery in (
    ('守る', '凯露抱紧那张纸。落下的碎玻璃，被我撑起的书挡住了。', '这回轮到她守夜。我的披风不知什么时候又多了一层。'),
    ('読む 書く 本 紙', '灯一熄，纸背竟浮出一封信。我们轮流读了两遍，才认出那是字迹倒映的回信。', '长廊尽头有张书桌。信还没写完，墨迹已经一路跑进墙里。'),
    ('走る 歩く 足 道', '我数着台阶走到塔顶。身后明明只有一个人，却多出了一串脚步声。', '脚步一停，回声还在往前跑。我们跟着它，找到了藏在壁毯后的路。'),
    ('山 川 森', '从镜架望出去，山林间的小河正好拐成那枚箭头的形状。', '墙上的松林簌簌作响。风从画里吹来，带着河水的凉意。'),
    ('明るい 青い 空', '塔顶的小镜子接住一片蓝天。转动镜架，光落在一枚缺了角的字上。', '明明是室内，脚下却有一片晴空。凯露牵着我试探着迈出第一步。'),
    ('長い 近い 遠い', '塔外看着很远的屋顶，透过镜片却近得能看清上面的猫爪印。', '走廊长得像没有尽头。我们背过身走了三步，门竟在眼前。'),
    ('聞く 話す 声 耳 呼ぶ', '又是那一声呼唤。凯露把耳朵贴上镜架，听见一枚指针在墙里跳动。', '我在回廊里轻声应了一句。这一次，墙后有人笑了。'),
    ('見る 目 美しい', '凯露让我透过镜片看她。镜子里的她眨了两次眼，悄悄指向身后。', '她举起指针，眼前的壁画便一幅接一幅地亮了起来。'),
    ('食べる 飲む 買う 店', '从广场带来的面包只剩一块。我们掰开它，里面藏着一枚小小的纸星。', '壁画里的小店亮起灯。窗台上有两杯热茶，其中一杯多放了糖。'),
    ('待つ 時間 遅い 早い', '钟楼的分针慢了一格。我们等它追上来时，镜架轻轻响了一声。', '回廊里所有的钟都停了。只有我们手里的指针，还在替谁数着时间。'),
    ('行く 来る 帰る 家', '从这里能望见营地。凯露在玻璃上画了一条回家的路。', '我们沿路系好丝带。回来时，第一条丝带下面多了一盏灯。'),
    ('立つ 座る 駅', '站在塔顶，能看见旧车站的长椅。昨天坐过的地方又放了一本书。', '我们在长椅上坐下时，远处响起一声列车的汽笛。'),
    ('開ける 閉める', '对齐最后一笔，镜架里传来咔嗒一声。凯露笑着说，门这才算开了。', '我们轻轻合上身后的门。对面的墙随即打开一扇窗。'),
    ('起きる 寝る 朝', '塔里的钟醒了。凯露揉着眼睛，悄悄打了今天第三个哈欠。', '晨光照进回廊时，我发现她一直替我举着灯。'),
    ('泳ぐ 海 水', '镜片上浮出一圈水纹。有一条小鱼，在倒映的云里游来游去。', '脚边的水纹游到第三根柱子就停了。柱子上刻着海浪。'),
    ('作る 持つ 手', '我托住镜片，凯露腾出手补上缺笔。两个人的影子正好拼成一把钥匙。', '我们用丝线做了个绳结，套住指针。现在它可以自己指出方向了。'),
    ('送る 友達 優しい 心', '凯露把那颗纸星塞给我。她说，这是结伴登顶才有的礼物。', '有封没有署名的信等在窗边。里面只写了四个字，一路小心。'),
    ('選ぶ 町', '小镇的灯一盏盏亮起。我们选了最暖的一盏，转动镜片对准它。', '三条岔路通往同一个镇子。我们选了传来歌声的那条。'),
    ('雨', '一滴雨落在镜架上。水沿着刻痕流动，替那张纸补好了最后一笔。', '雨落在长廊的玻璃顶上。仔细听，竟和那枚指针敲着同一段节拍。'),
    ('雪 冬 白い', '纸上落了一片雪。凯露伸手去接，镜子里却映着去年冬天的广场。', '白色的脚印从墙角一路走来，最后停在我们脚边。'),
    ('風 花 木 春', '风把一朵小花吹进塔窗。花瓣停在镜架上，恰好盖住了一道裂缝。', '木窗被风推开，一朵蓝花落进手记。凯露按住书页，替它画上了花茎。'),
    ('火 赤い', '塔窗外最后一抹红光熄灭前，我们点亮镜架下的小灯。', '一簇红色火苗跳上指针尖。每逢岔路，它就歪向左边。'),
    ('月 星 夜 黒い', '夜色落进镜子。凯露数了两遍，发现镜中比天上多了一颗星。', '昨晚多出的星星跟来了。此刻它正躲在指针背后，忽明忽暗。'),
    ('昼 夏', '午后的阳光太烫。我们把纸举过头顶，正好看见透过来的箭头。', '廊下有一块被晒暖的地砖。凯露在那里多站了一会儿。'),
    ('秋 昨日', '昨天夹在书里的秋叶被风卷走，贴在镜片上，露出一行细字。', '走廊里铺满金色落叶。昨天那片叶子还在，上面写着我们的名字。'),
    ('学校 先生 学生', '塔窗正对学校。下课钟一响，镜子里的刻度也跟着动了一格。', '墙上挂着一排旧校铃。凯露轻轻碰了碰最小的那一只。'),
    ('今日 明日', '我们约好明天再上塔看日出。今天先沿着钟声去找那扇门。', '日历翻过一页。明天那一栏，已经有人写好了见面的地点。'),
    ('名前', '擦去镜架上的灰才发现，我们的名字旁边还留着一个空位。', '我把空白的名牌翻过来。背面写着，谢谢你们来找我。'),
    ('大きい 小さい', '巨大的钟里藏着一枚小得能躺在掌心的指针。它在轻轻发热。', '最小的那扇窗，竟能看见整座城。凯露给我让出了位置。'),
    ('新しい 古い', '旧镜架上的新刻痕还泛着光。看来有人比我们早来一步。', '我们推开旧木门。新铺好的地毯上，一行小脚印仍在延伸。'),
    ('高い 低い', '站得越高，钟声反而越低。最后一声仿佛从我们的鞋底传来。', '高低不同的钟声一问一答。我们照着节拍叩了叩门。'),
    ('広い 狭い', '穿过窄窄的旋梯，天忽然变得好宽。她把手搭在眉间，替我找路。', '宽阔的回廊越走越窄。尽头只够两个人并肩站着。'),
    ('強い 弱い', '风太大了。我和凯露一起扶住镜架，直到微弱的光稳稳落在纸上。', '钟声渐渐弱了下去。我们屏住呼吸，终于听见细小的求救声。'),
    ('楽しい', '我们争着学钟声。凯露明明笑出了声，还坚持说那也是回音。', '她又学了一声钟响。没想到，走廊那头真的有人应了一声。')
) for key in keys.split()}

def plaza_line(s):
    if ((s or {}).get('admission') or {}).get('stage_id')=='MOCK_P07_STAGE_001':
        return journey_line(s)
    return None


def journey_line(s):
    stage=((s or {}).get('admission') or {}).get('stage_id')
    route=('MOCK_P07_STAGE_001','MOCK_P07_STAGE_002','MOCK_P07_STAGE_003')
    if (not s or s.get('mode')!='volley-v3' or (s.get('source') or {}).get('demo') is not True
            or stage not in route
            or (s.get('frame') or {}).get('outcome')!='WIN'):
        return None
    for entry in s.get('log') or ():
        card=entry.get('card') or {}
        key=card.get('summary')
        if (entry.get('rating') in (1,3) and isinstance(key,str) and key in PLAZA_SCENES
                and card.get('deck') in ('旅团示例::行路','旅团示例::山川','旅团示例::光影','旅团示例::日常')):
            line=PLAZA_SCENES[key] if stage==route[0] else CLOCK_SCENES[key][route.index(stage)-1]
            return '「'+key+'」  '+line
    return None


def sentry_alert(s):
    # New single strikes already pause for the next review. This is a UI
    # hint only, not the old automatic follow-up's sentry_wait command.
    f=s['frame'];sentry=f.get('sentry') or {};a=s.get('action') or {}
    return bool(s.get('single_strike') and f.get('turn')==1 and f['outcome']=='ONGOING'
                and a.get('kind')=='normal' and not a.get('ratings')
                and not (s.get('selected') or {}).get('flipped')
                and not any(s.get(k) for k in ('closed','pending','pending_action','pending_end','overlay_exit','timeline'))
                and not sentry.get('resolution') and sentry.get('completed')==sentry.get('trigger',0)-1)


def saved_draw_hint(session,reason):
    # Old saves cache the queue's general advice verbatim. A saved manual
    # battle keeps its original filter even after the player edits settings.
    if (session and study_volley.flexible(session) and
        reason=='没有可用词卡。还有到期词卡，但在当前牌组或筛选条件之外。可调整牌组或搜索条件后刷新。'):
        return '没有可用词卡。到期卡在本场范围外。可保存回营，等原范围有卡到期后刷新。换牌组或筛选条件从下一场生效。'
    return reason

def locked(app,b):
    op=b['op']
    allowed_duel=op=='cardDuel'
    if not allowed_duel and op not in ('autoGrowthPreview','autoGrowthExecute','labyrinth','equipmentFillEmpty','equipmentForge','equipmentRankUp','equipmentSkillUp','equipmentEquip','equipmentUnequip','equipmentCraft','equipmentInventory','blossom','unlockUnique','upgradeUnique','upgradeUniqueSP','equipmentUpgrade','equipmentBatchUpgrade','claimMission','tenPull','singlePull','overview','battleReplay','status','learningReport','reviewDesk','reviewFace','history','historyPage','historyDetail','profiles','searchCount','deckCards','displayPreview','accountSync','source','audit','info','preview','preflight','config','start','rate','recover','timelineStep','settle','close','refreshEmpty','end','resumeCard','checkpoint','aim','cancel','front','back','undoBack','undoReview','swipe','ub','shortFinish','companion'):
        raise ValueError('未知学习操作')
    root=app.directory/'study-adventure';root.mkdir(exist_ok=True)
    with closing(sqlite3.connect(root/'session.sqlite')) as db, db:
        db.execute("create table if not exists items(k text primary key,v text not null)")
        def get(k,default=None):
            row=db.execute('select v from items where k=?',(k,)).fetchone();return json.loads(row[0]) if row else default
        def put(k,v):
            db.execute('insert or replace into items values(?,?)',(k,json.dumps(v)));db.commit()
        source=get('source',{'file':str(root/'demo'/'collection.anki2'),'demo':True});cfg=get('config',copy.deepcopy(DEFAULT));s=get('active')
        demo_only=os.getenv('YL_CANDIDATE_DEMO_ONLY')=='1'
        if demo_only and (op=='accountSync' or op=='source' and b.get('demo') is not True):
            raise ValueError('隔离候选版使用示例牌组，个人 Anki 和同步请在正式版中操作。')
        if op=='companion':
            if 'enabled' in b:
                if type(b['enabled']) is not bool:raise ValueError('未识别的协战设置')
                put('companion.yandeng',b['enabled'])
            return dict(enabled=get('companion.yandeng',False))
        if op in ('autoGrowthPreview','autoGrowthExecute'):
            import auto_growth
            return auto_growth.preview(app,b) if op=='autoGrowthPreview' else auto_growth.execute(app,b)
        if op=='labyrinth':
            import labyrinth
            roster=app.eco.roster();state=get(labyrinth.KEY,labyrinth.fresh())
            migrated=labyrinth.migrate(state)
            if migrated is not state:
                backup_dir=root/'backups';backup_dir.mkdir(exist_ok=True)
                backup=backup_dir/('before-labyrinth-v2-'+uuid.uuid4().hex+'.sqlite')
                db.commit()
                with closing(sqlite3.connect(backup)) as destination:
                    db.backup(destination)
                # Persist only after a complete SQLite backup; put commits this
                # upgrade atomically, leaving the active battle untouched.
                put(labyrinth.KEY,migrated);state=migrated
            updated=labyrinth.dispatch(state,b,roster,s)
            if updated is not state:put(labyrinth.KEY,updated)
            from equipment_system import sync_expedition, pending_sync, view as equipment_view
            pending=pending_sync(app.ui_db,updated)
            sync_expedition(app.ui_db,updated)
            # 099: read-only facts for the in-game version/save page. The build
            # manifest is whatever the release script last wrote; a missing or
            # unreadable file is reported as absent instead of guessed.
            build=None
            try:
                manifest=ROOT/('mobile-release.json' if getattr(app,'embedded_workers',None) is not None else 'unity-build.json')
                if manifest.exists():build=json.loads(manifest.read_text(encoding='utf-8-sig'))
            except (OSError,ValueError):build=None
            environment=dict(save_dir=str(app.directory),study_dir=str(root),save_version=updated['version'],
                rules_version=(updated.get('run') or {}).get('rules_version','learning-labyrinth-2'),
                demo=bool(source.get('demo')),build=build,release=(build or {}).get('player'),
                sync=dict(synced=not bool(pending),pending=sum(pending.values())))
            return labyrinth.view(updated,roster,equipment_view(app.ui_db,[m['character_id'] for m in roster]),environment)
        if op=='battleReplay':
            battle_id=b.get('battle')
            if not isinstance(battle_id,str):raise ValueError('需要远征编号')
            record=s if s and s['id']==battle_id else get('history.'+battle_id)
            if not record or not study_volley.enabled(record) or record['frame']['outcome']=='ONGOING':
                raise ValueError('此战尚无完整回放')
            def events(row):
                values=[]
                for event in row.get('events',[]):
                    data=event['data'];kind=event['event_type']
                    if kind=='DAMAGE_APPLIED':
                        values.append(dict(kind='伤害',target=data['target_unit_id'],amount=data['hp_loss'],shield=data['absorbed'],raw=data['raw']))
                    elif kind in ('HEAL_APPLIED','SHIELD_CHANGED'):
                        amount=data.get('amount',data.get('delta',0))
                        if amount>0:values.append(dict(kind='治疗' if kind=='HEAL_APPLIED' else '护盾',target=data['target_unit_id'],amount=amount))
                    elif kind=='BOSS_PHASE_PROPOSED':
                        values.append(dict(kind='封印破裂',target=data.get('unit_id')))
                return values
            steps=[dict(before=row['before'],after=row['after'],action=row.get('action'),events=events(row))
                   for key in ('action_log','turn_log') for row in record.get(key,[])]
            reviews={}
            for row in record.get('log',[]):
                reviews.setdefault(row.get('action_id'),[]).append(dict(
                    rating=row['rating'],word=row.get('card',{}).get('summary')))
            for step in steps:
                if step['action']:step['reviews']=reviews.get(step['action']['id'],[])
            steps.sort(key=lambda step:step['after']['revision'])
            return dict(steps=steps)
        if op=='profiles':
            if demo_only:return dict(profiles=[])
            from anki_probe.desktop_profile import profiles
            return dict(profiles=profiles())
        def native(operation,**values):
            embedded=getattr(app,'embedded_workers',None)
            if embedded is not None:
                src=values.pop('source',source)
                if operation=='check' and s and (s.get('pending') or {}).get('started') is not None:
                    pending=s['pending']
                    expected=root/s['id']/(pending['request']+'.json')
                    if str(expected)==values.get('proof'):
                        embedded.prepare_review({**src,'op':'rate','text_only':b.get('unity_view') is True,
                            'scope':s['scope'],'cfg':s['cfg'],'token':pending['card']['token'],
                            'rating':pending['rating'],'started':pending['started'],'proof':str(expected)},recovery=True)
                return embedded.review({**src,'op':operation,'text_only':b.get('unity_view') is True,**values})
            python,packages,error=native_runtime(collection_only=True)
            if error:raise ValueError(error)
            src=values.pop('source',source)
            if demo_only and (not src['demo'] or Path(src['file']).resolve()!=root/'demo'/'collection.anki2'):
                raise ValueError('隔离候选版只能读取本存档内的示例牌组。')
            if demo_only:
                marker=root/'demo'/'.studio-collection.json'
                if marker.is_file():
                    values['studio_collection']=json.loads(marker.read_text(encoding='utf-8'))['id']
            if not src['demo'] and operation != 'releaseReview':
                from windows_processes import is_running
                if is_running('anki.exe'):raise ValueError('资料库正由桌面 Anki 使用。请正常退出 Anki，然后重试原操作。')
            env=dict(os.environ,YL_ANKI_PACKAGES=str(packages))
            try:
                # Each new collection operation ends the worker's previous
                # one-step undo window. Never infer a live session from a save.
                worker=getattr(app,'native_worker',None)
                if worker is not None and operation!='undoReview':worker.undo_proof=None
                result=reused_worker(app,'native_worker',python,'anki_probe/study_queue.py',
                                     {**src,'op':operation,'text_only':b.get('unity_view') is True,**values},env)
                worker=getattr(app,'native_worker',None)
                if worker is not None:
                    worker.undo_proof=values.get('proof') if operation=='rate' else None
                return result
            except ValueError as exc:
                detail=str(exc).lower()
                if 'anki already open' in detail or 'media currently syncing' in detail:
                    raise ValueError('Anki 资料库正在被其他进程占用。请检查是否还开着另一个「言灵旅团」窗口（包括旧版本），或 Anki 正在运行/同步。正常退出多余窗口后，在词卡页重新读取即可；不需要重新关联账号，也不要删除资料库。') from exc
                raise
        def run_duel(command, *, checkpoint=False):
            from card_duel_study import dispatch
            from study_review_desk import held_notes
            other=get('reviewDesk.active') or {}
            if checkpoint or command.get('action') in ('open','play','flip','rate'):
                unsettled=bool(s and any(s.get(key) for key in ('pending','pending_action','pending_end')))
                if other.get('pending') or unsettled and not checkpoint:
                    raise ValueError('请先回原学习模式核对已提交的评分。')
            reserved=held_notes(s,s['scope']) if s and s.get('scope') and (s.get('source') or {}).get('file')==source['file'] else set()
            if other.get('card') and not other.get('ended') and other.get('source',{}).get('file')==source['file']:
                reserved.add(other['card']['note_id'])
            return dispatch(app.directory,command,native,checked(cfg,allow_empty_decks=True),source,reserved,
                            sync_checkpoint=checkpoint)
        if allowed_duel:
            return run_duel(b)
        def battle(cmd=None,terminal=False,retire=False):
            directory=root/s['id'];directory.mkdir(exist_ok=True)
            args=dict(admission=s['admission'],directory=str(directory),terminal=terminal,retire=retire)
            if cmd:args['command']=cmd
            embedded=getattr(app,'embedded_workers',None)
            if embedded is not None:return embedded.battle(args)
            if cmd and op=='timelineStep' and b.get('compactTimeline') is True:
                short=dict(directory=str(directory),command=cmd,admissionRef=s['admission']['battle_id'])
                result=reused_worker(app,'study_worker',sys.executable,'study_battle.py',short,dict(os.environ))
                if not result.get('needAdmission'):return result
            return reused_worker(app,'study_worker',sys.executable,'study_battle.py',args,dict(os.environ))
        if op in ('close','settle') and (getattr(app,'native_worker',None) is not None or getattr(app,'embedded_workers',None) is not None):
            native('releaseReview',source=(s or {}).get('source',source))
        def draw(pool=None):
            empty_reason=''
            if pool is None:
                result=native('pool',source=s['source'],scope=s['scope'],cfg=s['cfg'])
                pool=result['cards']
                empty_reason=result.get('empty_reason','')
            if study_volley.enabled(s):
                study_volley.set_hand(s,study_volley.choose_hand(s,pool),empty_reason)
                return
            pool=[c for c in pool if c['action'] in ACTIONS and (not c['new'] or s['used']<s['cfg']['limit'])]
            rng=random.SystemRandom();rng.shuffle(pool)
            size=s['cfg']['draw']
            if s['cfg'].get('variety'):
                first={}
                for card in pool:first.setdefault(card['action'],card)
                leaders=list(first.values());rng.shuffle(leaders)
                pool=leaders+[card for card in pool if card not in leaders]
            s['hand']=pool[:size]
        def save():put('active',s)
        def refresh_sync_hand():
            # Each sync attempt can change the collection, even if media later
            # reports a failure. Keep this marker until fresh tokens are saved.
            try:
                scope=native('identity',source=s['source'])['scope']
                pool=native('pool',source=s['source'],scope=scope,cfg=s['cfg'])['cards'] if s['frame']['outcome']=='ONGOING' else []
                study_volley.redraw_after_sync(s,pool)
                s['scope']=scope
                s.pop('sync_redraw',None)
            except (ValueError,OSError) as exc:
                s['draw_issue']='更新词卡未完成，可检查到期词卡或重试同步。'+str(exc)
            save()
        def source_id():
            identity=os.path.normcase(str(Path(source['file']).resolve())) + (':'+source['account_id'] if source.get('account_id') else '')
            return hashlib.sha256(os.fsencode(identity)).hexdigest()
        def sync_receipt():
            record=get('sync.'+source_id())
            return record if isinstance(record,dict) else {'finished':record}
        if b.get('source_id') is not None and b['source_id']!=source_id():
            raise ValueError('资料库已在另一窗口切换，请刷新后继续')
        def reconcile(session):
            if session and session.get('chapter'):
                proof=app.campaign.committed(session['id'])
                if proof:
                    meta=app.eco.store.snapshot().records['meta'].value
                    state=app.eco.store.snapshot().records['stage'].value
                    terminal=next(a['terminal'] for a in state['attempts'] if a['battle_id']==session['id'])
                    entry=next((e for e in meta['entitlements'] if e['grant']['grant_ref']==terminal['grant_ref']),None)
                    credited=sum(r['amount'] for r in entry['grant']['resources'] if r['resource_id']==app.eco.status()['resource_id']) if entry else None
                    session['settlement']=dict(transaction=proof['transaction_id'],decision=proof['decision'],credited=credited)
            return session
        if op in ('equipmentInventory','equipmentEquip','equipmentUnequip','equipmentCraft','equipmentFillEmpty','equipmentForge','equipmentRankUp','equipmentSkillUp','equipmentUpgrade','equipmentBatchUpgrade','blossom','unlockUnique','upgradeUnique','upgradeUniqueSP','claimMission','tenPull','singlePull'):
            from equipment_system import view as equipment_view,mutate,sync_expedition
            import labyrinth
            sync_expedition(app.ui_db,get(labyrinth.KEY,labyrinth.fresh()))
            roster=app.eco.roster()
            if op in ('tenPull','singlePull'):
                # 正确率由后端权威计算，取用户本人已结算的最近四次评分，不代办评分。
                b['accuracy']=recent_volley_accuracy(s)
                b['session_id']=(s or {}).get('id') or ''
            # roster_stats：后端 roster 派生的真实基础属性，供只读养成预览计算 before/after。
            # 取不到时传 None，后端返回空 previews，前端保留原占位文案并标注「暂无描述」。
            roster_stats={m['character_id']:m.get('stats') for m in roster if m.get('stats')}
            result=equipment_view(app.ui_db,{m['character_id'] for m in roster},roster_stats) if op=='equipmentInventory' else mutate(app.ui_db,b,{m['character_id'] for m in roster})
            if op!='equipmentInventory':
                # Keep the next growth preview current after a successful mutation or
                # idempotent retry, while retaining this command's recruit receipt.
                refreshed=equipment_view(app.ui_db,{m['character_id'] for m in roster},roster_stats)
                result['profile']=refreshed['profile']
                result['affinity']=refreshed['affinity']
                result['previews']=refreshed['previews']
                result['fill_previews']=refreshed['fill_previews']
                result['upgrade_previews']=refreshed.get('upgrade_previews',{})
            # Android 0.3.15 displays each planned row's name in its cost dialog.
            for rows in result['fill_previews'].values():
                for row in rows:
                    if row.get('auto_craft'):
                        row['name']+='（碎片−'+str(row['auto_shards'])+'）'
            from character_skills import PROFILES
            # T4：技能真实数据。skill_names 为 PROFILES 的前两个技能名；
            # skill_effect 为 PROFILES 的效果类型代号，skill_steps 为其回合序列（元素是技能索引）。
            # 这三项全部是后端既有真实字段，前端只做展示，不生成任何技能文案或数值。
            result['characters']=[dict(character_id=m['character_id'],stats=m['stats'],
                skill_names=list(PROFILES.get(m.get('p03_link',{}).get('character_id'),('技能 1','技能 2'))[:2]),
                skill_effect=(PROFILES.get(m.get('p03_link',{}).get('character_id')) or ('','','',()))[2],
                skill_steps=list((PROFILES.get(m.get('p03_link',{}).get('character_id')) or ('','','',()))[3]))
                for m in roster]
            result['active_battle_pinned']=bool(s and not s.get('closed') and not s.get('settlement'))
            from equipment_system import RECRUIT_P_BASE
            accuracy=recent_volley_accuracy(s);rate=RECRUIT_P_BASE
            result['activities']['recruit'].update(accuracy=accuracy,single_rate=rate,ten_rate=1-(1-rate)**10)
            from equipment_system import character_projection
            for character in result['characters']:
                character.update(character_projection(result,character))
            from equipment_system import player_snapshot
            result['player']=player_snapshot(app.ui_db)
            return result
        if study_volley.enabled(s):
            study_volley.recover_undo(s,root,native,battle,save)
        s=reconcile(s)
        if op=='settle' and s and b.get('battle')!=s['id']:
            archived=reconcile(get('history.'+str(b.get('battle'))))
            if archived and archived.get('settlement'):
                return dict(source_id=source_id(),stages=app.campaign.status()['stages'],config=cfg,source=Path(source['file']).parent.name,demo=source['demo'],session=s,duplicate=True,settlement_receipt=archived['settlement'])
        def stage_views():
            stages=app.campaign.status()['stages']
            records=app.eco.store.snapshot().records['stage'].value
            clears={}
            for attempt in reversed(records['attempts']):
                terminal=attempt.get('terminal')
                if not terminal or terminal['decision'] not in ('FIRST_CLEAR','REPEAT_DISABLED','REPEAT_CLEAR') or terminal['result'].get('outcome')!='WIN':
                    continue
                admission=attempt['admission'];stage_id=admission['stage_id'];battle_id=attempt['battle_id']
                snapshots=clears.setdefault(stage_id,[])
                if len(snapshots)>=4:continue
                members=sorted(admission['party_snapshot']['members'],key=lambda m:m['slot'])
                ids=[member['character_id'] for member in members]
                if any(row['members']==ids for row in snapshots):continue
                saved=s if s and s['id']==battle_id else get('history.'+battle_id)
                saved=saved or {}
                pinned=saved.get('admission',{}).get('party',{})
                growth=pinned.get('equipment_growth',{})
                frame=saved.get('frame',{})
                log=saved.get('log') or []
                date=saved.get('settled_at')
                if date is None and log:
                    from datetime import datetime
                    from learning_report import LOCAL
                    proof=log[-1].get('review',{}).get('review') or []
                    if proof and isinstance(proof[0],int):date=datetime.fromtimestamp(proof[0]/1000,LOCAL).isoformat()
                snapshots.append(dict(members=ids,stars=[growth.get(cid,{}).get('star',0) for cid in ids],
                                      slots=[member['slot']+1 for member in members],turn=frame.get('turn'),date=date,
                                      reviews=len(log) if saved else None,
                                      mode='手动词卡' if saved.get('review_rules')=='manual-v1' else None,
                                      rating_ceiling=(saved.get('cfg') or {}).get('limit')))
            return [dict(stage,clear_teams=clears.get(stage['stage_id'],[]),
                         clear_party=clears[stage['stage_id']][0]['members'] if stage['stage_id'] in clears else [])
                    for stage in stages]
        def public():
            timeline=(s or {}).get('timeline')
            if op=='timelineStep' and b.get('compactTimeline') is True and timeline:
                return {'timelineAck':dict(battle=s['id'],cast=timeline['cast'],cursor=timeline['frame'],frame=s['frame'],
                        damageTotals=timeline.get('damageTotals',{}),impactProof=timeline.get('impactProof',[]),
                        roleProof=timeline.get('roleProof',[]),charge=s.get('charge',{}),forms=s.get('studio_forms',{}))}
            cinema=((timeline or {}).get('scene') or {}).get('cinema') or {}
            clock=(timeline or {}).get('clock') or cinema.get('clock')
            if op in ('status','recover') and b.get('unity_view') is True and clock=='authored60' and not getattr(app,'study_worker',None):
                # Reopen its existing journal before the resumed film starts. No command means no state change.
                battle()
            from equipment_system import player_snapshot
            if op=='status':
                from equipment_system import repair_archived_study_counts
                repair_archived_study_counts(app.ui_db,db)
            from equipment_system import sync_session_learning
            sync_session_learning(app.ui_db,s)
            if s and s.get('settlement') and not s.get('labyrinth'):
                from equipment_drops import award, player_experience_receipt
                s['settlement']['drops']=award(app.ui_db,s)
                if s['settlement']['drops']:
                    s['settlement']['player_exp']=player_experience_receipt(app.ui_db,s['id'])
            if study_volley.enabled(s):
                import study_burst
                study_burst.sync(s)
                candidate=study_volley.undo_candidate(s)
                if candidate:
                    proof=root/s['id']/(candidate+'.json')
                    worker=getattr(app,'native_worker',None)
                    live=(getattr(worker,'undo_proof',None)==str(proof) and worker.process.poll() is None)
                    embedded=getattr(app,'embedded_workers',None)
                    if embedded is not None:
                        held=getattr(embedded.scheduler,'_undo_review',None) or {}
                        live=held.get('proof')==str(proof.resolve())
                    # Keep a partially completed undo reachable after a restart.
                    if not live and not any(proof.with_suffix(ext).is_file() for ext in ('.undoing','.undone')):
                        candidate=None
                s['undo_review']=candidate
                s['undo_card']=s['log'][-1]['card']['summary'] if s['undo_review'] else None
            presented={k:v for k,v in s.items() if k!="timeline_work"} if s else s
            if presented and presented.get('draw_issue'):
                presented['draw_issue']=saved_draw_hint(s,presented['draw_issue'])
            if study_volley.enabled(s) and s.get('log'):
                presented=dict(presented,last_rating_request=s['log'][-1]['request'])
            if s and s.get('labyrinth') and not s.get('last_relic_trigger'):
                for action in reversed(s.get('action_log',[])):
                    triggers=action['after'].get('relic_triggers')
                    if triggers:
                        presented=dict(presented,last_relic_trigger=dict(round=action['before']['turn'],actor=action['action']['actor'],triggers=triggers))
                        break
            if study_volley.enabled(s) and s['frame']['outcome']!='ONGOING':
                contributions=battle_contributions(s)
                presented=dict(presented,battle_contributions=contributions,
                               final_damage={unit:[row['damage'],row['received']] for unit,row in contributions.items()})
            if presented and b.get('unity_view') is True:
                # Histories remain durable on disk and available through their own
                # endpoints. The live player never consumes them on every flip.
                presented={k:v for k,v in presented.items() if k not in
                           ('log','action_log','turn_log','undone_reviews','source','scope')}
                boss_turn = latest_boss_turn(s)
                if boss_turn is not None:
                    presented['frame'] = dict(presented['frame'], boss_turn=boss_turn)
                if source.get('demo') and (scene:=journey_line(s)):
                    presented['journey_line']=scene
                presented['short_finish_available']=study_volley.enabled(s) and study_volley.can_short_finish(s)
                if sentry_alert(s):presented['sentry_alert']=True
            sync=sync_receipt()
            return dict(source_id=source_id(),stages=stage_views() if op in ('status','settle') else (None if b.get('unity_view') is True and op in ('accountSync','rate','swipe','recover','timelineStep','front','back','undoBack','undoReview') else app.campaign.status()['stages']),
                        config=cfg,source=Path(source['file']).parent.name,linked_profile=source.get('profile'),
                        cloud_linked=bool(source.get('account_id')),last_sync=sync.get('finished'),
                        sync_media_pending=bool(sync.get('media_pending')),demo=source['demo'],session=presented,
                        player=player_snapshot(app.ui_db))
        if op=='overview':
            if not s:return {'session':None}
            f=s['frame']
            players=[{k:u[k] for k in ('definition_id','hp','max_hp','shield')}
                     for u in f['units'] if u['side']=='PLAYER']
            return {'session':dict(id=s['id'],boss=bool(f['phases']),turn=f['turn'],outcome=f['outcome'],
                                   closed=bool(s.get('closed')),chapter=bool(s.get('chapter')),
                                   settled=bool(s.get('settlement')),pending=bool(s.get('pending') or s.get('pending_end')),
                                   actions=len(s['log']),players=players)}
        if op=='status':
            if s and s.get('sync_redraw') and not s.get('closed'):
                refresh_sync_hand()
            result=public()
            with closing(sqlite3.connect(app.ui_db)) as nav:
                result['motion'],result['volume']=nav.execute('select motion,volume from prefs where id=1').fetchone()
            try:checked(cfg,allow_empty_decks=True)
            except ValueError as exc:
                result.update(config_issue=str(exc),config_draft=repair_draft(cfg,source['demo']))
            return result
        if op=='learningReport':
            from learning_report import duel_sessions, report
            sessions={r['id']:r for (v,) in db.execute("select v "+ARCHIVED_SESSIONS) for r in [json.loads(v)]}
            if s:sessions[s['id']]=s
            if not b.get('adventure_only'):
                for (value,) in db.execute("select v from items where k='reviewDesk.active' or k like 'reviewDesk.history.%'"):
                    run=json.loads(value);sessions[run['id']]=run
                for run in duel_sessions(app.directory,source):
                    sessions[run['id']]=run
            return dict(report(list(sessions.values()),b.get('day')),demo=source['demo'])
        if op=='reviewDesk':
            from study_review_desk import dispatch
            return dispatch(b,root,get,put,native,checked(cfg,allow_empty_decks=True),source,s)
        if op=='reviewFace':
            # This lookup must not close the active battle's native undo window.
            if s and not (s.get('settlement') or s.get('closed')):
                return dict(reason='完成当前战斗后可从牌组读取未存快照的词卡')
            identifier=b.get('card_id')
            scope=b.get('scope')
            if type(identifier) is not int or not isinstance(scope,str) or not scope:
                return dict(reason='这条记录没有可辨认的词卡编号')
            try:
                return native('historyFace',scope=scope,card_id=identifier,with_media=b.get('with_media') is True,
                              cfg=checked(cfg,allow_empty_decks=True))
            except (ValueError,OSError) as exc:
                return dict(reason=str(exc))
        if op=='history':
            return [dict(id=r['id'],frame=r['frame'],log=r['log'],turn_log=r.get('turn_log',[])) for (v,) in db.execute("select v "+ARCHIVED_SESSIONS+" order by rowid desc limit 12") for r in [json.loads(v)]]
        if op=='historyPage':
            cursor=b.get('before')
            if cursor is not None and (type(cursor) is not int or cursor<1):
                raise ValueError('手记页码无效，请重新打开')
            query="""select rowid, json_extract(v,'$.id'), json_extract(v,'$.frame.outcome'),
                     coalesce(json_array_length(v,'$.frame.phases'),0), json_array_length(v,'$.log'), json_extract(v,'$.admission.stage_id'),
                     json_extract(v,'$.labyrinth_label'), coalesce(json_extract(v,'$.closed'),0)
                     """+ARCHIVED_SESSIONS
            params=()
            if cursor is not None:
                query+=' and rowid < ?'
                params=(cursor,)
            rows=db.execute(query+' order by rowid desc limit 13',params).fetchall()
            return dict(rows=[dict(id=sid,outcome=outcome,boss=bool(phases),cards=count,stage_id=stage,label=label,closed=bool(closed))
                              for _,sid,outcome,phases,count,stage,label,closed in rows[:12]],
                        before=rows[11][0] if len(rows)>12 else None)
        if op=='historyDetail':
            archived=reconcile(s if s and s['id']==b['id'] else get('history.'+b['id']))
            if not archived:raise ValueError('这场远征的归档不存在')
            return dict(id=archived['id'],frame=archived['frame'],log=archived['log'],scope=archived.get('scope'),
                        study_actions=study_action_details(archived),demo=bool((archived.get('source') or {}).get('demo',source['demo'])),
                        label=archived.get('labyrinth_label'),closed=bool(archived.get('closed')),
                        turn_log=archived.get('turn_log',[]))
        if op=='accountSync':
            if not source.get('profile'):raise ValueError('请先关联 AnkiWeb 档案')
            if b.get('battle') and (not s or b['battle']!=s['id'] or s['source']!=source):
                raise StudySelectionConflict('当前战斗使用的资料库已变化，请核对账户后重试。')
            active=bool(s and s['source']['file']==source['file'] and not (s.get('settlement') or s.get('closed')))
            embedded=getattr(app,'embedded_workers',None) is not None
            if active and (not embedded or not study_volley.enabled(s)):
                raise ValueError('请先完成并结算当前真实牌组战斗，再同步到 AnkiWeb。')
            if active and b.get('direction')=='download' and (s['log'] or s.get('pending') or (s.get('selected') or {}).get('swipe')):
                raise ValueError('全量下载可能覆盖本场已保存的评分，请保留本机记录。')
            duel_sync = b.get('duel') is True and embedded
            if active:
                if s.get('pending'):
                    study_volley.handle(s,{'op':'recover'},root,native,battle,save,public)
                elif (s.get('selected') or {}).get('swipe'):
                    selection=s['selected']
                    review={k:selection[k] for k in ('request','token','target')}
                    study_volley.handle(s,dict(review,op='rate',rating=selection['swipe']),root,native,battle,save,public)
                # Persist invalidation before touching Anki so reopening after
                # an interrupted sync cannot show pre-sync card tokens.
                for layer in (s,s.get('suspended')):
                    if layer is not None:layer.update(hand=[],selected=None)
                s.update(sync_redraw=True,undo_available_request=None)
                save()
            duel = run_duel(b, checkpoint=True) if duel_sync else None
            try:
                result=native('accountSync',direction=b.get('direction'),confirmation=b.get('confirmation'))
            except Exception as exc:
                if not active and not duel_sync:raise
                message=str(exc) if isinstance(exc,ValueError) else '同步未完成，请稍后右滑重试。'
                result=dict(state='error',message=message)
            if active:
                refresh_sync_hand()
                if result['state']=='full' and s['log']:
                    result['directions']=[value for value in result['directions'] if value!='download']
                    result['message']='全量下载可能覆盖本场已保存的评分。可继续学习，或在允许上传时确认以上传为准。'
                result=dict(public(),**result)
            if duel_sync:
                if result['state']=='full' and duel['protected']:
                    result['directions']=[value for value in result['directions'] if value!='download']
                    result['message']='全量下载可能覆盖本场已保存的评分。可返回对局，或在允许上传时确认上传。'
                command=dict(action='open',compact=b.get('compact') is True)
                if duel['replay']:
                    try:
                        result['duel']=run_duel(dict(command,**duel['replay'])|{'action':'play'})
                    except ValueError:
                        result['duel']=run_duel(command)
                else:
                    result['duel']=run_duel(command)
                if duel.get('studyCommit'):
                    result['duel']['studyCommit']=duel['studyCommit']
            if result['state']=='full':
                if embedded:return result
                raise ValueError('AnkiWeb 要求全量同步。请在桌面 Anki 中核对上传或下载方向，完成后退出 Anki，再回游戏刷新。')
            if result['state']=='error':return result
            pending=result.get('media')=='pending'
            finished=sync_receipt().get('finished') if pending else time.strftime('%Y-%m-%d %H:%M')
            put('sync.'+source_id(),dict(finished=finished,media_pending=pending))
            return result
        if op=='source':
            if type(b.get('demo')) is not bool:raise ValueError('请选择明确的资料库类型')
            if b['demo']:selected_source={'file':str(root/'demo'/'collection.anki2'),'demo':True}
            elif b.get('profile'):
                from anki_probe.desktop_profile import profile_source
                selected_source=profile_source(b['profile'])
            else:
                # A native file dialog owned by an HTTP handler thread can never be raised
                # above the game window, so the request would block forever. Resolve the
                # desktop Anki profile list here instead of opening any dialog.
                from anki_probe.desktop_profile import profiles,profile_source
                names=[item['name'] for item in profiles()]
                if len(names)==1:selected_source=profile_source(names[0])
                elif not names:raise ValueError('未检测到桌面 Anki 档案。请先打开一次桌面 Anki 后完全退出，再回到词卡页重试。')
                else:raise ValueError('检测到多个桌面 Anki 档案（'+'、'.join(names)+'），请在词卡页选择要使用的档案后重试。')
            def profile_key(src):
                return 'profile.'+os.path.normcase(str(Path(src['file']).resolve()))+(':'+src['account_id'] if src.get('account_id') else '')
            old_key=profile_key(source)
            new_key=profile_key(selected_source)
            if source==selected_source:
                return dict(**public(),source_changed=False)
            native('info',source=selected_source)
            if selected_source['file']==source['file']:
                initial=cfg
            else:
                initial=DEFAULT if selected_source['demo'] else dict(DEFAULT,decks=[],fields={},rules=[])
            next_cfg=get(new_key,initial)
            changes=((old_key,cfg),('source',selected_source),('config',next_cfg))
            db.executemany('insert or replace into items(k,v) values(?,?)',
                           [(key,json.dumps(value)) for key,value in changes])
            db.commit()
            source,cfg=selected_source,next_cfg
            return dict(**public(),source_changed=True)
        if op=='audit':
            sid=b['id']
            archived=s if s and s['id']==sid else get('history.'+sid)
            if not archived:raise ValueError('找不到这场学习记录')
            return native('audit',source=archived['source'],scope=archived['scope'],reviews=[r['review']['review'] for r in archived['log']])
        if op=='info':return native('info')
        if op=='searchCount':
            config=checked(b['cfg'],allow_empty_decks=True)
            return native('searchCount',cfg=dict(config,due_only=True))
        if op=='deckCards':
            after=b.get('after',0)
            if type(after) is not int or after<0:raise ValueError('无效的牌组页码')
            return native('deckCards',deck=b.get('deck'),after=after,cfg=checked(b['cfg'],allow_empty_decks=True))
        if op=='displayPreview':return native('displayPreview',example_fields=b.get('example_fields') is True,model=b.get('model'),deck=b.get('deck'),cfg=checked(b['cfg'],allow_empty_decks=True))
        if op=='preflight':
            pinned=b.get('battle')
            if pinned and (not s or s['id']!=pinned or s.get('closed')):
                raise ValueError('已保存的战斗已变化，请返回营地刷新')
            config=checked(s['cfg'] if pinned else cfg,allow_empty_decks=True)
            remaining=max(0,config['limit']-(s['used'] if pinned else 0))
            options=dict(source=s['source'],scope=s['scope']) if pinned else {}
            counts=native('searchCount',cfg=dict(config,due_only=True),new_limit=remaining,**options)
            reason=counts.get('empty_reason','')
            single=s.get('single_strike') if pinned else b.get('unity_view') is True
            return dict(notes=counts['notes'],cards=counts['learning']+counts['review'],
                        empty_reason=saved_draw_hint(s,reason) if pinned else reason,
                        first_group=min(1 if single else 4,counts['notes']),decks=config['decks'],new_limit=remaining,
                        whole=config.get('search_whole_collection',False),children=config['children'],
                        search=config.get('battle_search',''),round=s['frame']['turn'] if pinned else None)
        if op in ('preview','config'):
            config=checked(b['cfg'],allow_empty_decks=op=='config')
            query_cfg=dict(config,combat_mode=study_volley.MODE,due_only=True)
            if op=='config' and b.get('counts_only'):
                pool=native('searchCount',cfg=query_cfg)
            else:
                pool=native('pool',cfg=query_cfg) if config['decks'] or config.get('search_whole_collection') or config.get('battle_search') else dict(cards=[],total=0,available=0,playableCounts={})
            if op=='config':
                put('config',config)
                if study_volley.enabled(s) and s['source']==source and config['limit']>s['cfg']['limit']:
                    s['cfg']['limit']=config['limit'];save()
            return pool
        def settle_finished():
            from datetime import datetime
            from learning_report import LOCAL
            t=battle(terminal=True);res=app.campaign.settle(s['id'],t['snapshot'],t['result'])
            s.setdefault('settled_at',datetime.now(LOCAL).isoformat())
            with closing(sqlite3.connect(app.ui_db)) as nav, nav:
                recap=dict(t['recap'],settled_at=s['settled_at'])
                nav.execute('insert or ignore into recaps values(?,?,?)',(s['id'],t['result']['final_snapshot_sha256'],json.dumps(recap)))
            from flow_service import navigation
            credited=navigation(app)['completed'][s['id']]['credited']
            s['settlement']=dict(transaction=res['transaction_id'],decision=res['decision'],credited=credited)
            encoded=json.dumps(s)
            db.executemany('insert or replace into items values(?,?)',[(key,encoded) for key in ('active','history.'+s['id'])])
            db.commit()
        def retire_current():
            if not s or s.get('closed') or s.get('settlement'):return
            # Finish verified writes first, including a hit committed before the UI updated.
            while study_volley.enabled(s) and any(s.get(k) for k in ('pending','pending_action','pending_end')):
                study_volley.handle(s,{'op':'recover'},root,native,battle,save,public)
            if s.get('pending'):raise ValueError('需先核对旧版评分回执才能退出。')
            if s['frame']['outcome'] in ('WIN','LOSS','DRAW') and s.get('chapter'):
                settle_finished();return
            result=battle(retire=True)
            if s.get('chapter'):app.campaign.retire_study(s['id'],result['snapshot'])
            s['frame']=result['frame'];s['closed']=True;s['selected']=None;s['hand']=[]
            db.executemany('insert or replace into items values(?,?)',[(k,json.dumps(s)) for k in ('active','history.'+s['id'])]);db.commit()
        if op=='start':
            ticket=b.get('request')
            if ticket and s and ticket==s.get('start_request'):
                if b.get('labyrinth')!=s.get('labyrinth'):raise StudySelectionConflict('进场请求对应了不同远征')
                if b.get('stage') and b['stage']!=s['admission']['stage_id']:raise StudySelectionConflict('同一个进场请求对应了不同关卡')
                return public()
            if (b.get('unity_view') is True and s and not s.get('closed') and
                not s.get('settlement') and s['frame']['outcome']=='ONGOING'):
                raise ValueError('已有保存的战斗，请继续原战斗，或从战斗菜单结束本场后再挑战。')
            if s and s.get('labyrinth') and not s.get('closed'):
                raise ValueError('请先结束当前黎明界战斗并领取战果')
            maze_party=maze_teams=maze_state=None
            if b.get('labyrinth'):
                import labyrinth
                maze_state=get(labyrinth.KEY,labyrinth.fresh())
                maze_party,maze_teams=labyrinth.prepare(maze_state,b,app.eco.roster(),app.eco.party())
                if b.get('stage'):raise ValueError('远征战斗不能同时指定主线关卡')
            if 'battle' in b and b['battle'] and (not s or b['battle']!=s['id']):raise StudySelectionConflict('关卡已变化，请刷新后再挑战。')
            stage=b.get('stage')
            if 'stage' in b and (not isinstance(stage,str) or not stage.strip()):
                raise ValueError('章节出发必须指定有效关卡')
            if stage and not any(r['stage_id']==stage and r['unlocked'] for r in app.campaign.status()['stages']):
                raise ValueError('请先领取前置关首通')
            flexible=b.get('unity_view') is True
            initial_cfg=dict(checked(cfg,allow_empty_decks=True),combat_mode=study_volley.MODE,draw=1 if flexible else 4,due_only=True,sample_hand=True)
            scope=native('identity' if getattr(app,'embedded_workers',None) is not None else 'info')['scope']
            opening_pool=native('pool',source=source,scope=scope,cfg=initial_cfg)
            first_pool=opening_pool['cards']
            opening=dict(cfg=initial_cfg,used=0,single_strike=flexible,review_rules='manual-v1' if flexible else None)
            if not study_volley.choose_hand(opening,first_pool):
                if flexible:raise ValueError(opening_pool.get('empty_reason') or '当前筛选范围没有可用词卡。请查看复习安排，或更换牌组后再挑战。')
                raise ValueError('当前范围不足四条不同笔记的到期词卡。')
            retire_current()
            try:stage_no=int(str(stage or '').rsplit('_',1)[-1])
            except (ValueError,IndexError):stage_no=0
            boss=stage_no in (2,4,5) or (stage_no>=6 and stage_no%5 in (0,4))
            if (maze_party and not maze_state['run'].get('practice')) or boss:
                from equipment_system import spend_stamina
                spend_stamina(app.ui_db,3 if maze_party else 2,ticket or b.get('request_id') or '')
            previous=s
            bid=uuid.uuid4().hex;party=maze_party or app.eco.party();party.update(study_mode=study_volley.MODE,ub_percent=200,chapter_tactics='chapter-one-v1',normal_pressure='opening-v1')
            s=dict(id=bid,admission=dict(battle_id='study.'+bid,stage_id='MOCK_P07_STAGE_001',enemy_id='MOCK_P06_ENEMY_001',profile_scope='study.local',party=party,seed=random.randrange(1,2**30)),scope=scope,source=source,cfg=initial_cfg,used=0,log=[],pending=None,selected=None)
            s['start_request']=ticket
            # Pin the cadence only at admission. Existing saves retain their
            # exact hand, review requirement, command and recovery protocol.
            if flexible:s.update(review_rules='manual-v1',single_strike=True)
            if maze_party:
                from equipment_system import pin
                pin(app.ui_db,party)
                s['labyrinth']=b['labyrinth']
                s['labyrinth_label']='黎明界 · 区域 '+str(maze_state['run']['area']+1)+' · '+labyrinth.KINDS[labyrinth.battle_kind(maze_state['run'])]
                # Reuse the existing encounter contract, keeping the maze identity separate.
                if labyrinth.current(maze_state['run'])['kind']=='boss':
                    s['admission']['stage_id']='MOCK_P07_STAGE_002'
                    s['admission']['enemy_id']='MOCK_P06_ENEMY_003'
            if stage:
                admission=app.campaign.admit(stage,study=True,manual_study=flexible,companion=get('companion.yandeng',False))
                s.update(admission=admission,id=admission['battle_id'],chapter=True)
            if not study_volley.enabled(s):s['cfg']=copy.deepcopy(cfg)
            s['frame']=battle()
            if study_volley.enabled(s):study_volley.initialize(s)
            draw(first_pool)
            changes=[('active',s)]
            if maze_party:changes.append((labyrinth.KEY,labyrinth.entered(maze_state,s,maze_teams)))
            if previous:changes.append(('history.'+previous['id'],previous))
            db.executemany('insert or replace into items values(?,?)',[(k,json.dumps(v)) for k,v in changes]);db.commit();return public()
        if not s:raise ValueError('请先出发')
        if b.get('battle')!=s['id']:raise StudySelectionConflict('来源为旧场战斗，请读取当前战况')
        if op=='close' and s.get('chapter'):
            if not s.get('closed') and b.get('revision')!=s['frame']['revision']:raise StudySelectionConflict('战况已变化，请刷新后退出。')
            retire_current();return public()
        if s.get('closed') and op not in ('close','settle'):raise ValueError('本场已结束，请重新挑战关卡。')
        if s.get('sync_redraw') and op not in ('close','settle'):
            refresh_sync_hand()
            if s.get('sync_redraw') or op=='refreshEmpty':return public()
        if study_volley.enabled(s) and op not in ('settle','close'):
            return study_volley.handle(s,b,root,native,battle,save,public)
        if op in ('front','end','close') and type(b.get('revision')) is not int:
            raise ValueError('战况版本必须是整数')
        def complete(live=None):
            pending=s['pending'];proof=root/s['id']/(pending['request']+'.json')
            rated=study_volley.verified_review(pending,proof,s,native,live)
            result=battle(pending['command']);s['frame']=result['frame']
            s['log'].append(dict(request=pending['request'],card=pending['card'],rating=pending['rating'],target=pending['target'],review=rated,receipt=result['receipt'],before=pending['before'],after=s['frame']))
            s['used']+=int(pending['card']['new']);s['hand']=[c for c in s['hand'] if c['token']!=pending['card']['token'] and (not c['new'] or s['used']<s['cfg']['limit'])];s['pending']=s['selected']=None
            if pending.get('swipe') and not s['frame']['energy'] and s['frame']['outcome']=='ONGOING':
                revision=s['frame']['revision']
                s['pending_end']=dict(command_id='end.'+str(revision),kind='END_TURN',expected_revision=revision,payload={})
            save()
            if s.get('pending_end'):return public()
            if s['hand'] and s['frame']['outcome']=='ONGOING':
                try:
                    eligible={c['token'] for c in native('pool',source=s['source'],scope=s['scope'],cfg=s['cfg'])['cards']}
                except (ValueError,OSError,subprocess.SubprocessError):
                    return public()  # Next selection must independently confirm eligibility.
                s['hand']=[c for c in s['hand'] if c['token'] in eligible];save()
            return public()
        if op=='rate':
            rating=b.get('rating')
            if type(rating) is not int or rating not in (1,2,3,4):
                raise ValueError('评分必须是 1–4 的整数')
            prior=next((r for r in s['log'] if r['request']==b.get('request')),None)
            if prior:
                if (prior['rating'],prior['target'],prior['card']['token'])!=(rating,b.get('target'),b.get('token')):
                    raise StudySelectionConflict('这次请求已按原卡片、目标和评分提交，请读取当前战况。')
                return public()
        def finish_turn():
            command=s['pending_end'];before=s['frame'];result=battle(command)
            turns=s.setdefault('turn_log',[])
            if not any(t['command_id']==command['command_id'] for t in turns):
                turns.append(dict(command_id=command['command_id'],before=before,after=result['frame'],receipt=result['receipt'],events=result['events']))
            s['frame']=result['frame'];s['selected']=None;s['hand']=[]
            if s['frame']['outcome']=='ONGOING':draw()
            s.pop('pending_end');save();return public()
        if op=='recover':
            if s.get('pending_end'):
                if type(s['pending_end'].get('expected_revision')) is not int:
                    if battle()['revision']!=s['frame']['revision']:
                        raise ValueError('旧回合请求与战场版本不一致，已保留记录')
                    s.pop('pending_end');save();return public()
                return finish_turn()
            return complete() if s['pending'] else public()
        if s.get('pending_end'):raise ValueError('请先恢复回合结算')
        if s['pending']:raise ValueError('请先核对上次评分')
        if op=='settle':
            if s.get('settlement'):return public()
            if s.get('labyrinth'):
                import labyrinth
                state=labyrinth.settled(get(labyrinth.KEY,labyrinth.fresh()),s,app.eco.roster())
                s.update(closed=True,selected=None,hand=[],settlement=dict(decision='LABYRINTH',credited=0))
                db.executemany('insert or replace into items values(?,?)',[(k,json.dumps(v)) for k,v in ((labyrinth.KEY,state),('active',s),('history.'+s['id'],s))]);db.commit()
                return public()
            if not s.get('chapter') or s['frame']['outcome']=='ONGOING':raise ValueError('没有可领取的章节结算')
            settle_finished();return public()
        if op=='close':
            if s.get('labyrinth') and not s.get('closed'):
                if b.get('revision')!=s['frame']['revision']:raise StudySelectionConflict('战况已变化，请刷新')
                import labyrinth
                result=battle(retire=True);s['frame']=result['frame']
                state=labyrinth.settled(get(labyrinth.KEY,labyrinth.fresh()),s,app.eco.roster(),retired=True)
                s.update(closed=True,selected=None,hand=[],settlement=dict(decision='LABYRINTH',credited=0))
                db.executemany('insert or replace into items values(?,?)',[(k,json.dumps(v)) for k,v in ((labyrinth.KEY,state),('active',s),('history.'+s['id'],s))]);db.commit()
                return public()
            if s.get('closed'):return public()
            if b.get('revision',s['frame']['revision'])!=s['frame']['revision']:
                raise StudySelectionConflict('战况已变化，请刷新后再结束。')
            if s.get('chapter'):
                retire_current();return public()
            if s['selected']:raise StudySelectionConflict('有词卡正在回忆，请先完成评分或取消选牌。')
            s['closed']=True
            db.executemany('insert or replace into items values(?,?)',[(key,json.dumps(s)) for key in ('active','history.'+s['id'])])
            db.commit();return public()
        if s.get('closed') or s['frame']['outcome']!='ONGOING':raise ValueError('本场已经结束')
        if op=='refreshEmpty':
            if not s['hand']:draw();save()
            return public()
        if op=='end':
            if b['revision']>s['frame']['revision']:raise StudySelectionConflict('此回合版本尚未出现，请读取当前战况。')
            if b['revision']<s['frame']['revision']:return public()
            if s['selected']:
                raise StudySelectionConflict('当前有正在回忆的词卡，请完成评分或取消选牌后再结束回合。')
            cmd=dict(command_id='end.'+str(b['revision']),kind='END_TURN',expected_revision=b['revision'],payload={})
            s['pending_end']=cmd;save();return finish_turn()
        if op=='resumeCard':
            sel=s['selected']
            if not sel or ('request' in b and b['request']!=sel['request']):
                raise StudySelectionConflict('选牌已变化，请读取当前战况。')
            face=native('back' if sel['flipped'] else 'front',source=s['source'],scope=s['scope'],cfg=s['cfg'],token=sel['token'])
            return dict(**face,selected=sel)
        if op=='checkpoint':
            sel=s['selected']
            if not sel or sel['request']!=b.get('request'):raise StudySelectionConflict('回忆已变化，请读取当前战况')
            elapsed=b.get('elapsed',0);note=b.get('note','')
            if type(elapsed) not in (int,float) or not 0<=elapsed<=86400000 or not isinstance(note,str) or len(note)>20000:raise ValueError('草稿内容无效')
            revision=b.get('draft_revision',0)
            if type(revision) is not int or revision<0:raise ValueError('草稿版本无效')
            sel['elapsed']=max(sel.get('elapsed',0),elapsed)
            if revision>=sel.get('draft_revision',0):
                sel['note']=note;sel['draft_revision']=revision;sel['paused']=bool(b.get('paused',True))
            save();return sel
        if op=='aim':
            sel=s['selected']
            if not sel or not sel['flipped'] or sel['request']!=b.get('request'):raise StudySelectionConflict('本次回忆已变化，请读取当前选牌。')
            c=next(c for c in s['hand'] if c['token']==sel['token'])
            if not any(u['unit_id']==b['target'] and u['hp'] and u['side']==('ENEMY' if c['action']=='attack' else 'PLAYER') for u in s['frame']['units']):raise ValueError('目标无效')
            sel['target']=b['target'];save();return sel
        if op=='cancel':
            selected=s['selected']
            if selected is None:return public()
            if b.get('request')!=selected['request']:
                raise StudySelectionConflict('这次回忆已经结束，新的选牌仍然保留。')
            s['selected']=None
            save()
            return public()
        if op=='front' and (s['selected'] or b.get('revision',s['frame']['revision'])!=s['frame']['revision']):
            raise StudySelectionConflict('战况或选牌已变化，请读取正在进行的学习行动。')
        card=next((c for c in s['hand'] if c['token']==b['token']),None)
        if not card or not s['frame']['energy']:raise ValueError('当前卡或行动额度不可用')
        units=s['frame']['units'];side='ENEMY' if card['action']=='attack' else 'PLAYER'
        target=next((u for u in units if u['unit_id']==b['target'] and u['side']==side and u['hp']>0),None)
        if not target:raise ValueError('请选择仍存活的合法目标')
        args=dict(source=s['source'],scope=s['scope'],cfg=s['cfg'],token=card['token'])
        if op=='front':
            front=native('front',**args);s['selected']=dict(token=card['token'],target=b['target'],started=time.time()*1000,request=uuid.uuid4().hex,flipped=False);save();return dict(**front,selected=s['selected'])
        sel=s['selected']
        if not sel or (sel['token'],sel['target'],sel['request'])!=(card['token'],b['target'],b['request']):raise StudySelectionConflict('选牌状态已变化，请读取当前战况。')
        if op=='back':
            rating=b.get('rating')
            if rating is not None:
                if rating not in (1,3) or sel.get('swipe',rating)!=rating:raise StudySelectionConflict('滑动评分已变化，请读取当前战况')
            back=native('back',**args)
            if rating is not None:sel['swipe']=rating
            sel['flipped']=True;save();return back
        if op!='rate' or not sel['flipped']:raise ValueError('请先显示答案再评分')
        # Validate the queue before entering the durable, non-retriable native write.
        if battle()['revision']!=s['frame']['revision']:raise ValueError('战斗版本不一致，未提交评分')
        native('back',**args)
        actor=next(u for u in units if u['side']=='PLAYER' and u['hp']>0)
        if sel.get('swipe',rating)!=rating:raise StudySelectionConflict('请按已选择的滑动方向提交评分')
        action_key=('miss.' if rating==1 else '')+card['action']
        cmd=dict(command_id='review.'+sel['request'],kind='PLAY_CARD',expected_revision=s['frame']['revision'],payload=dict(actor_id=actor['unit_id'],target_ids=[target['unit_id']],card_instance_id='study.'+sel['request']+'.'+action_key))
        s['pending']=dict(intent_required=True,swipe=bool(sel.get('swipe')),command=cmd,card=card,request=sel['request'],rating=b['rating'],target=b['target'],before=s['frame']);save()
        live=native('rate',**args,rating=b['rating'],started=sel['started'] if sel.get('swipe') else time.time()*1000-sel.get('elapsed',0),proof=str(root/s['id']/(sel['request']+'.json')))
        return complete(live)



