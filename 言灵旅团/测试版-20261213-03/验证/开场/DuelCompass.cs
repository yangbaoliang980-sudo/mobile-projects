using System.Collections.Generic;
using Newtonsoft.Json.Linq;

// Client capability. Leave legacy consumers and the actual match untouched.
public static class DuelCompass {
    public static JObject Ask(JObject req) {
        if(req!=null && (string)req["op"]=="cardDuel") req["tacticsV1"]=true;
        return req;
    }
    public static string Guide(string old, JObject state, HashSet<int> redraw) {
        var curve=state?["openingCurve"] as JArray;
        if(curve==null || redraw==null || curve.Count!=4) return old;
        int normal=0, extra=0, keep=0;
        for(int i=0;i<4;i++) {
            if(redraw.Contains(i))continue;
            keep++;
            if((int)curve[i]==1)normal++;
            else if((int)curve[i]==2)extra++;
        }
        bool second=(string)state["match"]?["first"]=="ai";
        if(keep==0)return "全部重抽 · 首回合 1 PP"+(second?"，后手可另加 1 PP":"");
        if(normal+extra==0)return "留牌空场均不能直接打出 · 留意费用和目标条件";
        return "留牌 · 空场可选 "+normal+" 张"+(second?"    用额外 PP 后共 "+(extra+normal)+" 张":"    先手第 5 回合可进化");
    }
    public static string Mark(string old, JObject state, int index) {
        var curve=state?["openingCurve"] as JArray;
        if(curve==null||index<0||index>=curve.Count)return old;
        int n=(int)curve[index];
        return n==1?"留 · 首回可出":n==2?"留 · 需额外 PP":"保留此牌";
    }
    public static int Value(int legacy,JObject state,int index) {
        var curve=state?["openingCurve"] as JArray;
        if(curve==null||index<0||index>=curve.Count)return legacy;
        return (int)curve[index]==1?1:3;
    }
    public static string Row(JObject state, bool live, bool advice) {
        if(!live || state==null) return "";
        return (string)state[advice?"turnAdvice":"turnCounts"]??"";
    }

    // The single flip callback can arrive after Escape. Remember the request
    // object on this window only. Never modify the in-flight payload or order.
    public static bool MayCancelFlip(JObject req, JObject order) {
        if (req==null || order==null || (string)req["action"]!="flip") return false;
        string id=(string)order["id"];
        return !string.IsNullOrEmpty(id) && id==(string)req["request"]
            && (order["rating"]==null || order["rating"].Type==JTokenType.Null);
    }
    public static bool ConsumeCancel(ref JObject queued, JObject current, JObject order, string error, bool locked) {
        var request=queued;
        queued=null;
        return request!=null && object.ReferenceEquals(request,current) && !locked &&
            string.IsNullOrEmpty(error) && MayCancelFlip(current,order) && order["face"] is JObject;
    }
    public static string CancelLabel(string label, JObject queued, JObject current, bool busy) {
        return busy && current!=null && (object.ReferenceEquals(current,queued) || (string)current["action"]=="cancel")
            ? "正在取消" : label;
    }
    // Draw beside the PP decisions, using the public legal-target list only.
    public static string TargetLine(string old, int picked, JObject state) {
        var sets=state?["legalPlay"] as JArray;
        if(picked<0 || sets==null || picked>=sets.Count || state["purchase"] is JObject) return old;
        var targets=sets[picked] as JArray;
        if (targets==null || targets.Count==0 || targets[0].Type==JTokenType.Null) return old;
        var mine=state["match"]?["sides"]?["player"]?["board"] as JArray;
        bool leader=false, ally=false;
        for(int i=0;i<targets.Count;i++) {
            var id=(string)targets[i];
            if(id=="leader")leader=true;
            if(mine!=null)for(int j=0;j<mine.Count;j++) if(id==(string)mine[j]["id"])ally=true;
        }
        string pick=leader?(targets.Count==1?"敌方主战者":"敌方随从或主战者"):ally?"己方随从":"敌方随从";
        return "选中手牌  ·  请点"+pick;
    }
}
