"""Read the captured tables. No game, upload, Save or user data is needed."""
from pathlib import Path
from ast import literal_eval

BASE=Path(__file__).parent
def read(name):
    data=(BASE/(name+'.txt')).read_text(encoding='utf-8').splitlines()
    assert data[-1].startswith('PASS '),name
    rows={}
    attacks=0
    for line in data:
        if line.startswith('full HP/'):attacks=0
        if line.startswith('hit slot'):attacks+=1
        if line.startswith('totals '):
            ledger=literal_eval(line[7:])
        if line.startswith(('r4 ','r2 ','r4plus ','zero ')):
            team,stage,style,atk,hp,remain,turns,normals,ubs,turn_hits,phases,peak,alive,left,full,outcome=line.split()
            assert ledger['hp_loss']-ledger['healed']==int(full)-int(left)
            rows[team,stage,style]=dict(
                normals=int(normals),ub=int(ubs),enemy_turns=int(turn_hits),phases=int(phases),
                damage_hits=attacks,turns=int(turns),boss_hp=int(hp),remaining=int(remain),
                missing=int(full)-int(left),outcome=outcome,**ledger)
    assert len(rows)==int(data[-1].split()[1])
    return rows

def main():
    before=read('02-trigger')
    after=read('03-trigger')
    open_only=read('03-counterplay')
    early=read('first-trigger')
    print('Dawn ready | normals, UB, attack turns, damage hits, prevented by shield, lost, healed, missing')
    for version,rows in (('02',before),('initial',early),('03',after),('crack',open_only)):
        for (team,stage,style),r in sorted(rows.items(),key=lambda pair:int(pair[0][1][1:])):
            print(version,stage,*(r[k] for k in ('normals','ub','enemy_turns','damage_hits','absorbed','hp_loss','healed','missing')))
    for i,d in enumerate(('D7','D8','D9','D10')):
        old=before['r4plus',d,'ready'];new=after['r4plus',d,'ready'];safe=open_only['r4plus',d,'crack']
        assert new['missing']==[32,77,110,154][i] and old['missing']==safe['missing']==0
        assert old['normals']==new['normals']==safe['normals']
        assert old['boss_hp']==new['boss_hp']
        assert new['damage_hits']-old['damage_hits']==[1,2,3,3][i]
        assert new['phases']==old['phases']==safe['phases']==3
    for key in ('weak','medium','dot'):
        a,b=read('02-'+key),read('03-'+key)
        assert a==b,(key,a,b)
        print('identical outcomes and health ledger for',key,len(a),'pairs')
    for key in ('finale','story'):
        a,b=read('02-'+key),read('03-'+key)
        for sample,v in a.items():
            w=b[sample]
            print(sample,'normals',v['normals'],'->',w['normals'],'UB',v['ub'],'->',w['ub'],'turns',v['turns'],'->',w['turns'])
            assert v['boss_hp']==w['boss_hp'] and v['outcome']==w['outcome']=='WIN'
            if sample[0]=='r4plus':assert v==w
            else:assert w['normals']<v['normals']
    assert read('02-finale')['r4','A25','ready']['normals']==88
    assert read('03-finale')['r4','A25','ready']['normals']==72
    for stem,checks in [('02-native',('team HP 10207','receipts 18','UB 5')),('03-native',('receipts 18','UB 5')),('03-native-crack',('team HP 10207','receipts 17','UB 4'))]:
        proof=(BASE/(stem+'.txt')).read_text(encoding='utf-8')
        assert 'PASS WIN' in proof and all(needle in proof for needle in checks)
    print('PASS 26 paired encounters, 4 fracture-only comparisons, 3 Anki sessions')
if __name__=='__main__':main()
