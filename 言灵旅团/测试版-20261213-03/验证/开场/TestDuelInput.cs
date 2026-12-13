using System;
using Newtonsoft.Json.Linq;

class TestDuelInput {
    static int n=0;
    static void Is(bool ok) {n++; if(!ok)throw new Exception("failed case "+n);}
    static void Main() {
        var req=JObject.Parse("{action:'flip',request:'A'}");
        var order=JObject.Parse("{id:'A',rating:null,face:{}}");
        var queued=req;
        Is(DuelCompass.MayCancelFlip(req,order));
        Is(!DuelCompass.MayCancelFlip(req,null));
        Is(!DuelCompass.MayCancelFlip(null,order));
        Is(DuelCompass.CancelLabel("x",queued,req,true)=="正在取消");
        Is(DuelCompass.ConsumeCancel(ref queued,req,order,"",false));
        Is(queued==null);
        Is(!DuelCompass.ConsumeCancel(ref queued,req,order,"",false));
        queued=req;
        Is(!DuelCompass.ConsumeCancel(ref queued,(JObject)req.DeepClone(),order,"",false));
        queued=req;
        Is(!DuelCompass.ConsumeCancel(ref queued,req,order,"error",false));
        queued=req;
        Is(!DuelCompass.ConsumeCancel(ref queued,req,order,"",true));
        order["id"]="B"; queued=req;
        Is(!DuelCompass.ConsumeCancel(ref queued,req,order,"",false));
        order["id"]="A";
        foreach(var rating in new int[]{1,3}){
            order["rating"]=rating;
            Is(!DuelCompass.MayCancelFlip(req,order));
            queued=req;
            Is(!DuelCompass.ConsumeCancel(ref queued,req,order,"",false) && queued==null);
        }
        order.Remove("rating");order.Remove("face");queued=req;
        Is(!DuelCompass.ConsumeCancel(ref queued,req,order,"",false));
        foreach(var a in new[]{"rate","open","play","cancel","undoFlip"}) {
            req["action"]=a;
            Is(!DuelCompass.MayCancelFlip(req,order));
        }
        var s=JObject.Parse("{legalPlay:[[null],['leader'],['u1'],['u2'],['leader','u2'],[]],match:{sides:{player:{board:[{id:'u1'}]}}}}");
        Is(DuelCompass.TargetLine("t",1,s).Contains("敌方主战者"));
        Is(DuelCompass.TargetLine("t",2,s).Contains("己方随从"));
        Is(DuelCompass.TargetLine("t",3,s).Contains("敌方随从"));
        Is(DuelCompass.TargetLine("t",4,s).Contains("或主战者"));
        foreach(var i in new[]{-1,0,5,6}) Is(DuelCompass.TargetLine("t",i,s)=="t");
        s["purchase"]=order;
        Is(DuelCompass.TargetLine("t",2,s)=="t");
        Console.WriteLine("PASS "+n+" checks for Escape, retries, stale replies, ratings and legal target cues");
    }
}
