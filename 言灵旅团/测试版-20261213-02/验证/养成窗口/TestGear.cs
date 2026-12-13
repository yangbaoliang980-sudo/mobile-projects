using System;
using Newtonsoft.Json.Linq;
public class TestGear {
    static int passed;
    static void Check(bool cond,string name) {
        if(!cond)throw new Exception(name);
        Console.WriteLine("PASS "+name);
        passed++;
    }
    static void Main(){
        var plan=JArray.Parse("[{auto_shards:0},{auto_shards:10, auto_craft:true}]");
        Check(GearUI.Sections().Length==GearUI.Tabs().Length&&GearUI.Sections()[1]==1&&GearUI.Sections()[4]==2&&GearUI.Sections()[7]==-2,"eight tabs");
        Check(GearUI.Allowed(0,true,"碎片×10")&&!GearUI.Allowed(0,false,"还差 1")&&!GearUI.Allowed(0,true,null)&&GearUI.Allowed(1,false,null),"cost required, stock first");
        Check(GearUI.Inventory("换装返回",true,"旅途短剑×2、碎片×10",true).Contains("装备碎片×10\n换装返回"),"mixed ingredients and returned item");
        Check(!GearUI.Inventory("使用库存",true,"碎片×10",false).Contains("使用库存"),"no fictitious stock");
        Check(GearUI.FillButton(plan).Contains("10")&&GearUI.FillSummary(plan,15).Contains("余 5")&&GearUI.FillSummary(plan,15).Contains("2 个空槽"),"partial empty slots, 10 spent");
        var p=JObject.Parse("{after_rank:2,can_execute:false,skill_cap:5,after_skill_cap:10,rows:[{label:'生命',delta:2},{label:'攻击',delta:1},{label:'防御',delta:1}]}");
        var g=JObject.Parse("{rank:1,star:1,star_max:6,blossom_cost:20}");
        var r=GearUI.Rank(new JObject(),g,p,5,null);
        Check((bool)r["canConfirm"]==false&&r["confirmLabel"].ToString().Contains("1")&&r["status"].ToString().Contains("5 → 10"),"rank shortage and cap");
        var s=GearUI.Blossom(new JObject(),g,p,19);
        Check((bool)s["canConfirm"]==false&&s["confirmLabel"].ToString().Contains("1")&&s["title"].ToString().Contains("★1 → ★2"),"star shortage");
        var snapshot=GearUI.Capture(g.DeepClone(),new JObject{["unit"]=new JObject{["equipmentRankUp"]=p}},"unit");
        Check(g["equipmentRankUp"]==null,"live growth unchanged");
        Check(GearUI.Receipt("safe","equipmentRankUp",snapshot,JObject.Parse("{rank:2}"),6).Contains("攻击 +1"),"visible rank outcome");
        Check(GearUI.Receipt("safe","equipmentRankUp",snapshot,JObject.Parse("{rank:3}"),6)=="safe","stale preview fallback");
        Check(GearUI.Ribbon("才能开花确认")=="升星确认"&&GearUI.Ribbon("RANK 提升确认")=="Rank 晋升确认"&&GearUI.Ribbon("专武")=="专武","growth dialog titles");
        var confirm=GearUI.Confirm(new JObject(),"blossom",JObject.Parse("{star:1,after_star:2,cost:{'角色记忆碎片':20},effect_text:'生命+20 攻击+3 防御+2，永久生效'}"),20);
        var note=(string)confirm["summary"];
        Check(note.IndexOf("永久生效")>=0&&note.IndexOf("永久生效")==note.LastIndexOf("永久生效")&&(string)confirm["after"]=="升至 ★2","one permanent effect and correct target star");
        g["rank"]=4;g["star"]=6;
        Check((bool)GearUI.Blossom(new JObject(),g,null,80)["canConfirm"]==false&&GearUI.Rank(new JObject(),g,null,1,null)["title"].ToString().Contains("已满"),"maximum rank and star");
        Console.WriteLine(passed+" checks");
    }
}
