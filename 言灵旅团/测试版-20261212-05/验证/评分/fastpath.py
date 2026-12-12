"""Exercise the freshly returned native result path for two types of battle. No game files changed."""
from pathlib import Path
import sys,json,tempfile
sys.path[:0]=sys.argv[1:]
from study_volley import verified_review
def run(d):
    proof=d/'request.json'
    intent=proof.with_suffix('.intent')
    session=dict(source={},scope='sim')
    row=[21,7,3]
    pending=dict(card=dict(id=7),rating=3,intent_required=True)
    mirror={'review':row,'queue':2}
    checks=[]
    def native(operation,**kw):
        assert operation=='check'
        checks.append(operation)
        proof.write_text(json.dumps(mirror))
        return mirror
    def test(plan,data,live,expected):
        checks.clear()
        if intent.exists():intent.unlink()
        if plan is not None:intent.write_text(json.dumps(plan))
        proof.write_text(json.dumps(dict(review=data)))
        try:out=verified_review(pending,proof,session,native,{'review':live})
        except ValueError:assert expected==-1 and not checks
        else:assert out.get('review')==row and len(checks)==expected
    test(row,row,row,0)
    test(row,row,None,1)
    test(row,[21,8,3],row,1)
    test(row,row,[21,7,1],1)
    test(None,row,row,-1)
    test([21,8,3],row,row,-1)
    test([True,7,3],row,row,-1)
    print('PASS 7 immediate acknowledgements, no resubmission')
with tempfile.TemporaryDirectory() as name:run(Path(name))
