"""Isolated automated fixture tests, never human-review or iPhone acceptance."""
import copy, hashlib, json, os, socket, sqlite3, subprocess, sys, time, uuid
from pathlib import Path

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,os.environ['YL_ANKI_PACKAGES'])
from mobile_runtime import MobileRuntime

def main(chapter=False):
    directory=ROOT/'mobile-tests'/('fixture-'+uuid.uuid4().hex)
    directory.mkdir(parents=True)
    attempts=[]
    def forbidden(*a,**kw):
        attempts.append(repr(a)[:200]);raise AssertionError('Network/subprocess forbidden in offline fixture')
    subprocess.Popen=forbidden
    socket.socket.connect=forbidden
    socket.create_connection=forbidden
    runtime=MobileRuntime(directory)
    def op(name,**body):return runtime.dispatch('studyAdventure',dict(op=name,**body))
    results={}
    try:
        residence=runtime.dispatch('state')
        assert residence['learning']['transport']['wire']=='EMBEDDED_PINNED_SYNTHETIC'
        assert runtime.dispatch('partyView')['roster']
        results['offline_home_and_party_without_loopback']=True
        state=op('start',**({'stage':'MOCK_P07_STAGE_001','request':uuid.uuid4().hex} if chapter else {}))['session'];bid=state['id']
        initial_revision=state['frame']['revision']
        results['native_queue']=len(state['hand'])==4
        assert results['native_queue']
        def answer(state,rating=3):
            card=state['hand'][0]
            target=next(u['unit_id'] for u in sorted(state['frame']['units'],key=lambda u:u['slot']) if u['side']=='ENEMY' and u['hp']>0)
            args=dict(battle=bid,revision=state['frame']['revision'],token=card['token'],target=target,rating=rating)
            face=op('front',**args);assert face['html']
            args['request']=face['selected']['request']
            assert op('back',**args)['html']
            updated=op('rate',**args)['session']
            again=op('rate',**args)['session']
            assert len(again['log'])==len(updated['log'])
            return updated,args
        state,args=answer(state)
        proof=state['log'][-1]['review']
        state=op('undoReview',battle=bid,request=args['request'])['session']
        assert not state['log'] and len(state['hand'])==4
        duplicate=op('undoReview',battle=bid,request=args['request'])['session']
        assert duplicate['log']==[]
        results['native_undo_and_duplicate_undo']=True
        state,args=answer(state,1)
        results['again_rating']=state['log'][-1]['rating']==1
        # Close/reopen between cards: native scheduler persists, tokens remain valid.
        runtime.close();runtime=MobileRuntime(directory)
        state=op('status')['session']
        assert len(state['log'])==1
        for _ in range(3):state,args=answer(state)
        assert state['pending_action'] and len(state['action']['ratings'])==4
        assert state['frame']['revision']==initial_revision
        # Commit battle journal, drop the game cursor update, then reopen/recover.
        cmd=copy.deepcopy(state['pending_action'])
        runtime.app.embedded_workers.battle(dict(admission=state['admission'],directory=str(directory/'study-adventure'/bid),command=cmd))
        runtime.close();runtime=MobileRuntime(directory)
        state=op('recover',battle=bid)['session']
        assert len(state['action_log'])==1
        repeat=op('recover',battle=bid)['session']
        assert len(repeat['action_log'])==1
        results['four_card_action_and_interrupted_combat_recovery']=True
        # Continue a bounded real-engine fixture to the unmodified battle outcome.
        for _ in range(120):
            if state['frame']['outcome']!='ONGOING':break
            if state.get('pending_action') or state.get('pending_end'):
                state=op('recover',battle=bid)['session']
            else:state,args=answer(state)
        assert state['frame']['outcome']!='ONGOING'
        reviews=len(state['log'])
        audit=op('audit',id=bid)
        assert len(audit)==reviews and all(v=='已核对' for v in audit.values())
        results['native_receipts_match_game']=reviews
        results['outcome']=state['frame']['outcome']
        if chapter:
            settled=op('settle',battle=bid)['session']
            assert settled.get('settlement')
            meta=copy.deepcopy(runtime.app.eco.store.snapshot().records['meta'].value)
            again=op('settle',battle=bid)['session']
            assert again['settlement']==settled['settlement']
            assert runtime.app.eco.store.snapshot().records['meta'].value==meta
            runtime.close();runtime=MobileRuntime(directory)
            assert op('settle',battle=bid)['session']['settlement']==settled['settlement']
            assert runtime.app.eco.store.snapshot().records['meta'].value==meta
            results['chapter_settlement_duplicate_and_restart']=settled['settlement']
        runtime.close();runtime=MobileRuntime(directory)
        restored=op('status')['session']
        assert restored['log']==state['log']
        results['restart_preserves_reviews']=True
        results['network_or_subprocess_attempts']=attempts
        assert not attempts
        report={'environment':'Windows CPython + Anki 26.9.3 native Rust backend',
                'evidence_kind':'automated isolated fixture; NOT real user reviews, simulator, or device acceptance',
                'directory':str(directory),'results':results}
        (directory/'verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
        print(json.dumps(report,ensure_ascii=False,indent=2))
    finally:runtime.close()

if __name__=='__main__':main('--chapter' in sys.argv)
