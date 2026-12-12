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
}
