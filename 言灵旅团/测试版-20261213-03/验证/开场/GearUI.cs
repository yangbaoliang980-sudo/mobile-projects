using System;
using Newtonsoft.Json.Linq;

// All decisions about ingredients, resource balances and the operation itself
// remain in the Windows backend. This class formats its read-only projections.
public static class GearUI {
    public static string[] Tabs() {
        return new[]{"装备","Rank","等级","技能","升星","专武","SP","更多"};
    }
    public static int[] Sections() {
        var a=new int[8];
        a[1]=1; a[2]=6; a[3]=5; a[4]=2; a[5]=3; a[6]=4; a[7]=-2;
        return a;
    }
    public static string RankButton(int rank,int slots) {
        return slots>=6?"晋升 Rank "+(rank+1):"Rank 进度 "+slots+"/6";
    }
    public static string FillButton(JArray plan) {
        int cost=0;
        if(plan!=null)foreach(var row in plan)cost+=(int?)row["auto_shards"]??0;
        return cost>0?"一键装备 · "+cost+"碎片":"一键装备";
    }
    public static string FillRow(string name,JToken row) {
        return name+((bool?)row["auto_craft"]==true?"  · 合成":"  · 库存");
    }
    public static string FillSummary(JArray plan,int owned) {
        int crafted=0,cost=0;
        foreach(var row in plan) {
            if((bool?)row["auto_craft"]==true)crafted++;
            cost+=(int?)row["auto_shards"]??0;
        }
        string use=cost>0?"装备碎片 −"+cost+"（余 "+(owned-cost)+"）":"不消耗装备碎片";
        return "库存 "+(plan.Count-crafted)+" 件  ·  合成 "+crafted+" 件  ·  "+use+
            "\n只填上表 "+plan.Count+" 个空槽，已穿戴装备保留";
    }
    public static bool Allowed(int available,bool craft,string note) {
        return available>0 || (craft && !String.IsNullOrEmpty(note));
    }
    public static string Detail(string note,bool craft) {
        return String.IsNullOrEmpty(note)?"暂无空闲装备，查看入手方法":craft?"消耗 "+note:note;
    }
    public static string EquipButton(bool craft) {return craft?"合成并装备":"装备";}
    public static string PickerName(string name,bool craft) {return craft?name+"  · 可合成并装备":name;}
    public static string ListStatus(string old,bool craft) {return craft?"可合成并装备":old;}
    public static string Inventory(string old,bool craft,string note,bool replacement) {
        if(!craft)return old;
        return "自动合成消耗\n"+note.Replace("碎片×","装备碎片×")+
            (replacement?"\n"+old:"");
    }
    public static string Held(string caption,string op,int owned) {
        return op=="equipmentEquip"?"持有装备合成碎片 "+owned+"  ·  取消不消耗材料":caption;
    }
    public static string RecipeHelp(string current,string note) {
        return "仅制作  ·  "+current+"     /     合成并装备  ·  "+note;
    }
    public static JObject Rank(JObject data,JObject g,JObject preview,int slots,string notice) {
        if(g==null)return data;
        bool capped=(int?)g["rank"]>=4;
        if(capped){
            data["slotCount"]="最高阶  ·  可继续穿戴与强化装备";
            data["title"]="Rank 已满";
        }else{
            data["title"]="Rank 晋升  ·  装备属性永久保留";
            data["slotCount"]="已装备 "+slots+"/6   ·   "+(slots==6?"六件齐备，可晋升":"还差 "+(6-slots)+" 件，点空槽补齐");
            if(slots<6)data["confirmLabel"]="还差 "+(6-slots)+" 件装备";
        }
        if(String.IsNullOrEmpty(notice)){
            if(preview!=null && preview["after_skill_cap"]!=null){
                data["status"]="技能上限 Lv."+preview["skill_cap"]+" → "+preview["after_skill_cap"]+"  ·  晋升后清空六槽";
            }else if(g["rank_note"]!=null)data["status"]=(string)g["rank_note"];
        }
        if((bool?)preview?["can_execute"]==false)data["canConfirm"]=false;
        return data;
    }
    public static JObject Blossom(JObject data,JObject g,JObject preview,int owned) {
        if(g==null)return data;
        int star=(int?)g["star"]??1;
        int cap=(int?)g["star_max"]??6;
        string name=((string)data["title"]??"").Replace(" · 才能开花","");
        if(star>=cap){
            data["title"]=name+"  ·  ★"+star+" 已满星";
            data["canConfirm"]=false;
        }else{
            int need=(int?)g["blossom_cost"]??0;
            int next=(int?)preview?["after_star"]??star+1;
            data["title"]=name+"  ·  升星   ★"+star+" → ★"+next;
            data["costLabel"]="记忆碎片  "+owned+" / "+need;
            data["confirmLabel"]=owned<need?"还差 "+(need-owned)+" 碎片":"升至 ★"+next;
            if(preview==null) data["confirmLabel"]="暂无预览";
        }
        if(g["blossom_note"]!=null)data["status"]=(string)g["blossom_note"];
        if((bool?)preview?["can_execute"]==false)data["canConfirm"]=false;
        return data;
    }
    public static string Ribbon(string title) {
        return title=="才能开花确认"?"升星确认":title=="RANK 提升确认"?"Rank 晋升确认":title;
    }
    public static JObject Confirm(JObject data,string op,JObject preview,int owned) {
        if(preview==null || (op!="blossom"&&op!="equipmentRankUp"))return data;
        if((bool?)preview["can_execute"]==false)data["canApply"]=false;
        if(op=="blossom"){
            int? cost=(int?)preview["cost"]?["角色记忆碎片"];
            if(cost.HasValue)data["cost"]="记忆碎片  "+owned+" → "+(owned-cost.Value)+"   ·   消耗 "+cost.Value;
            data["summary"]="保留当前装备和 Rank。\n"+(string)preview["effect_text"]+"\n下场战斗使用新属性。";
            data["before"]="当前 ★"+preview["star"];
            data["after"]="升至 ★"+((int?)preview["after_star"]??((int?)preview["star"]??1)+1);
        }else if(preview["after_skill_cap"]!=null){
            data["cost"]="消耗 6 件装备  ·  技能上限 Lv."+preview["skill_cap"]+" → "+preview["after_skill_cap"];
        }
        return data;
    }
    // 'before' is already the client's DeepClone, never the live growth data.
    public static JToken Capture(JToken before,JObject previews,string cid) {
        var plans=previews?[cid] as JObject;
        if(before is JObject && plans!=null) {
            foreach(var op in new[]{"equipmentRankUp","blossom"}){
                var preview=plans[op] as JObject;
                if(preview!=null)before[op]=preview.DeepClone();
            }
        }
        return before;
    }
    public static string Receipt(string old,string op,JToken before,JToken after,int slots) {
        bool rank=op=="equipmentRankUp";
        if(!rank && op!="blossom")return old;
        var p=before?[op] as JObject;
        if(p==null || after==null || (int?)after[rank?"rank":"star"]!=(int?)p[rank?"after_rank":"after_star"])return old;
        var rows=p["rows"] as JArray;
        if(rows==null || rows.Count!=3)return old;
        string bonus="";
        foreach(var row in rows)bonus+=(bonus==""?"":"  ")+(string)row["label"]+" +"+row["delta"];
        if(rank)return bonus+"\n技能上限 Lv."+p["skill_cap"]+" → "+p["after_skill_cap"]+
            "\n已消耗 "+slots+" 件，装备属性永久保留";
        return bonus+"\n"+old;
    }
}
