using System;
public class TestBattleFlow {
    static void Check(bool value) { if(!value)throw new Exception("study/UB"); }
    public static void Main() {
        var a=new Brigade.VolleyAction{required=1,kind="normal",ratings=new int[0],skill_name="风之守护"};
        var s=new Brigade.Session{action=a,single_strike=true,review_rules="manual-v1"};
        const string title="伙伴 · 翻面 0/1  评分 0/1";
        Check(!BattleFlow.Burst(null) && !BattleFlow.Burst(s));
        Check(BattleFlow.Header(title,s)=="伙伴 · 风之守护 · 评分后出手");
        s.sentry_alert=true;Check(BattleFlow.Header(title,s).StartsWith("哨兵蓄力"));
        s.sentry_alert=false;
        Check(BattleFlow.Header("伙伴 · 等待可用卡",s)=="伙伴 · 等待可用卡");
        a.kind="ub";a.required=0;
        Check(BattleFlow.Burst(s));s.single_strike=false;Check(BattleFlow.Burst(s));
        a.required=4;Check(!BattleFlow.Burst(s));Check(BattleFlow.Header(title,s)==title);
        a.required=0;a.ratings=new[]{3};Check(!BattleFlow.Burst(s));
        Check(BattleFlow.Amount(3)=="0 张" && BattleFlow.Metric(3)=="必杀用卡");
        string standard="生命降至60%和30%时转阶段，取消当前蓄势。每转一阶段，每段攻击增加6。";
        Check(BattleFlow.Tactic(standard+"可留到冰锥释放前压过阶段血线。").StartsWith("冰锥"));
        Check(BattleFlow.Tactic(standard+"裂解期间用 UB").StartsWith("裂解"));
        Check(BattleFlow.Tactic(standard).Contains("打断"));
        Check(BattleFlow.Tactic("新地图")=="新地图");
        Console.WriteLine("Pass: single action, sentry warning, empty hand, free UB, old UB in progress and skill page");
    }
}
