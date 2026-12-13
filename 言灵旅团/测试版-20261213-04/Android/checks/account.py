"""Offline account route with fresh, synthetic user data and native Anki; no network."""
import json,sys,sqlite3,uuid,os
from types import SimpleNamespace
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from mobile_runtime import MobileRuntime
import mobile_account
from anki.collection import Collection
import anki_probe.desktop_profile
assert os.getenv('YL_CANDIDATE_DEMO_ONLY')!='1'
class FakeVault:
    @staticmethod
    def readSecret():return json.dumps({'name':'fixture@example.invalid'})
with TemporaryDirectory() as tmp:
    base=Path(tmp)
    runtime=MobileRuntime(base)
    account=mobile_account.initialize(base,FakeVault)
    path=Path(account.source('fixture@example.invalid')['file'])
    path.parent.mkdir(parents=True)
    col=Collection(str(path))
    deck=col.decks.id('Astronomy')
    note=col.new_note(col.models.current())
    note.fields[0:2]=['Luna','Moon']
    col.add_note(note,deck)
    cid=note.card_ids()[0]
    col.sched.set_due_date([cid],'0')
    col.close()
    def op(k,**kw):
        # Emulate just the platform selector in desktop_profile, retaining
        # the Linux protobuf reader for the Android Java bridge.
        android=SimpleNamespace(getandroidapilevel=lambda:34)
        real_import=__import__
        def hook(name,*args,**kwargs):
            if name=='sys' and not args:return android
            return real_import(name,*args,**kwargs)
        import desktop_profile
        with patch.object(anki_probe.desktop_profile,'__import__',hook,create=True),patch.object(desktop_profile,'__import__',hook,create=True):
            return runtime.dispatch('studyAdventure',dict(op=k,unity_view=True,**kw))
    try:
        profile=op('profiles')['profiles'][0]['name']
        body=op('source',demo=False,profile=profile)
        assert body['cloud_linked'] and not body['demo']
        config=body['config']
        config['decks']=['Astronomy']
        op('config',cfg=config)
        print(op('preflight'));assert op('preflight')['first_group']==1
        s=op('start',stage='MOCK_P07_STAGE_001',request=uuid.uuid4().hex)['session']
        assert len(s['hand'])==1 and s['hand'][0]['id']==cid
        args=dict(battle=s['id'],revision=s['frame']['revision'],token=s['hand'][0]['token'],target='enemy1',rating=3)
        args['request']=op('front',**args)['selected']['request']
        op('back',**args)
        for _ in range(2):assert op('rate',**args)['session']['pending_action']
        try:op('accountSync',battle=s['id'],direction='download')
        except ValueError as exc:assert '全量下载可能覆盖' in str(exc)
        else:raise AssertionError('missing overwrite guard')
        runtime.close()
        runtime=MobileRuntime(base)
        status=op('status')
        assert status['cloud_linked'] and not status['demo']
        with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
            assert db.execute('select cid,ease from revlog where ease>0').fetchall()==[(cid,3)]
        print('PASS offline non-demo 1-note deck, repeated rating = 1 native review, full-download guard, reopen')
    finally:runtime.close()
