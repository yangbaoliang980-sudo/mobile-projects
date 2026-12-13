using System;

// The wire session is authoritative. Never infer card counts from the animation,
// and leave the meter on any already dealt legacy hand unchanged.
public static class BattleFlow {
    public static bool Burst(Brigade.Session s) {
        var a=s==null?null:s.action;
        return a!=null && a.kind=="ub" && a.required==0 && a.ratings!=null && a.ratings.Length==0 &&
               (s.single_strike || s.review_rules=="manual-v1");
    }
    public static string Header(string previous,Brigade.Session s) {
        if(s==null||s.action==null||string.IsNullOrEmpty(previous))return previous;
        int pos=previous.IndexOf(" · 翻面 ",StringComparison.Ordinal);
        if(pos<0)return previous;
        var a=s.action;
        if(Burst(s))return previous.Substring(0,pos)+" · 必杀发动";
        if(!s.single_strike||a.kind!="normal"||a.required!=1)return previous;
        if(s.sentry_alert)return "哨兵蓄力 · 先点亮起的头像打断或守护";
        string move=string.IsNullOrEmpty(a.skill_name) || a.skill_name.Length>7?"普通行动":a.skill_name;
        return previous.Substring(0,pos)+" · "+move+" · "+(a.ratings!=null && a.ratings.Length==1?"已蓄力":"评分后出手");
    }
    // The encounter details keep all rule text. The thin field banner
    // gets one actionable instruction for the recognized built-in traits.
    public static string Tactic(string notes) {
        if(string.IsNullOrEmpty(notes) || notes.Length<=26)return notes;
        if(notes.Contains("逆鳞"))return "强力 UB 会触发反震，裂解时可免";
        bool phase=notes.Contains("生命降至60%和30%时转阶段");
        if(phase && notes.Contains("冰锥释放前"))return "冰锥蓄势时，压过 60% 或 30% 打断";
        if(notes.Contains("裂解期间用 UB"))return "裂解时放 UB，直击衰减门槛翻倍";
        if(phase && notes.Contains("取消当前蓄势"))return "压过 60% 或 30% 血线可打断蓄势";
        return notes;
    }
    public static string Metric(int index) {
        return index==0?"普通行动":index==1?"行动蓄力":index==2?"释放消耗":index==3?"必杀用卡":"必杀基础";
    }
    public static string Amount(int index) {
        return index==0?"1 张":index==1?"+4":index==2?"10":index==3?"0 张":"200%";
    }
}
