"""Native Anki + journal integration; exclusively a newly created demo save."""
import copy
import json
import sqlite3
import sys
from pathlib import Path
from launch import App
from study_adventure import handle
from study_battle import run
from volley_tactics import damage_amount


def main(directory):
    directory=Path(directory)
    if (directory/'study-adventure/session.sqlite').exists():raise ValueError('Fresh directory required')
    assert [damage_amount(100,n) for n in range(5)]==[70,110,120,130,140]
    assert [damage_amount(100,n,'ub') for n in range(5)]==[140,220,240,260,280]
    app=App(directory)
    s=handle(app,{'op':'start'})['session']
    for m in s['admission']['party']['members']:m['stats']['attack']=1
    dbpath=directory/'study-adventure/session.sqlite'
    with sqlite3.connect(dbpath) as db:db.execute('update items set v=? where k=?',(json.dumps(s),'active'))
    suspended=None;ub_count=0;resumed=0;recoveries=0;normal_actors=[]
    while s['frame']['outcome']=='ONGOING' or s.get('overlay_exit'):
        if s.get('overlay_exit'):
            assert suspended is not None
            app=App(directory)
            s=handle(app,dict(op='recover',battle=s['id']))['session']
            if s['frame']['outcome']=='ONGOING':
                assert s['action']['id']==suspended['action']['id']
                assert s['action']['ratings']==suspended['action']['ratings']
                assert s['hand']==suspended['hand']
                assert s['selected']==suspended['selected']
                assert not s.get('suspended');resumed+=1
            suspended=None
            continue
        if s.get('pending_action'):
            a=copy.deepcopy(s['action']);count=len(s['action_log'])
            # Journal committed, session cursor not saved: replay the receipt.
            run(dict(admission=s['admission'],directory=str(directory/'study-adventure'/s['id']),command=s['pending_action']))
            app=App(directory);recoveries+=1
            s=handle(app,dict(op='recover',battle=s['id']))['session']
            assert len(s['action_log'])==count+1
            raw=[e['data']['raw'] for e in s['action_log'][-1]['events'] if e['event_type']=='DAMAGE_APPLIED' and e['data']['source_unit_id']==a['actor']]
            assert raw==[3 if a['kind']=='ub' else 1],raw
            if a['kind']=='ub':ub_count+=1;assert s.get('overlay_exit')
            else:normal_actors.append(a['actor'])
            continue
        if s.get('pending_end'):
            s=handle(app,dict(op='recover',battle=s['id']))['session'];continue
        a=s['action'];actor=a['actor']
        if a['kind']=='normal' and s['charge'][actor]>=10 and len(a['ratings'])==2:
            assert a['can_ub'] and not s.get('suspended')
            # The filled gauge itself did not replace or fire the normal action.
            suspended=copy.deepcopy(s)
            charge=s['charge'][actor]
            b=dict(op='ub',battle=s['id'],actor=actor,request='test.'+a['id'])
            s=handle(app,b)['session'];s=handle(app,b)['session']
            assert s['charge'][actor]==charge and s['action']['kind']=='normal'
            app=App(directory)
            s=handle(app,dict(op='recover',battle=s['id']))['session']
            assert s['action']['kind']=='ub' and s['charge'][actor]==charge-10
            assert s['suspended']['hand']==suspended['hand'] and len(s['hand'])==4
            assert not {c['id'] for c in s['hand']} & {c['id'] for c in suspended['hand']}
            duplicate=handle(app,b)['session'];assert duplicate['charge']==s['charge']
            a=s['action'];actor=a['actor']
        assert s['hand'],s.get('draw_issue')
        card=s['hand'][0];revision=s['frame']['revision'];charge=s['charge'][actor]
        b=dict(battle=s['id'],revision=revision,token=card['token'],target='enemy1',rating=3)
        b['request']=handle(app,dict(b,op='front'))['selected']['request']
        assert handle(app,dict(b,op='back'))['html']
        count=len(s['log']);app=App(directory)
        s=handle(app,dict(b,op='rate'))['session']
        duplicate=handle(app,dict(b,op='rate'))['session']
        assert len(duplicate['log'])==count+1 and duplicate['charge'][actor]==charge+1
        assert s['frame']['revision']==revision
        assert len(s['action']['ratings'])<=4
        print('review',len(s['log']),'round',s['frame']['turn'],s['action']['kind'],'charge',s['charge'][actor],flush=True)
        assert len(s['log'])<=100
    assert s['frame']['outcome']=='WIN' and ub_count>=3 and resumed>=3
    actors=[u['unit_id'] for u in sorted(s['frame']['units'],key=lambda u:u['slot']) if u['side']=='PLAYER']
    assert normal_actors==[actors[i%3] for i in range(len(normal_actors))]
    audit=handle(app,{'op':'audit','id':s['id']})
    assert len(audit)==len(s['log']) and all(v=='已核对' for v in audit.values())
    report=dict(outcome=s['frame']['outcome'],reviews=len(s['log']),ub_actions=ub_count,resumed=resumed,crash_recoveries=recoveries,enemy_turns=len(s['turn_log']),anki_receipts=len(audit),settlement='non-chapter fixture; no reward',multipliers='PASS',normal_order='PASS',duplicate_ub='PASS',duplicate_review='PASS',preserved_cards='PASS')
    (directory/'verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(report,ensure_ascii=False),flush=True)

if __name__=='__main__':main(sys.argv[1])
