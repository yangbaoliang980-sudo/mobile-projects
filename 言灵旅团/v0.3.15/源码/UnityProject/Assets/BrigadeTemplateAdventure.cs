using System;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 JObject AdventureResourcesTemplateData(){
  int level=(int?)playerProfile?["player_level"]??1,xp=(int?)playerProfile?["exp"]??0,need=(int?)playerProfile?["exp_to_next"]??100;
  return new JObject{
   ["progress"]="玩家 Lv."+level+"  EXP "+xp+" / "+need,["xp"]=Mathf.Clamp01((float)xp/Mathf.Max(1,need)),
   ["coins"]="代币 "+(residenceState?["economy"]?["balance"]?.ToString()??"—"),["gacha"]="扭蛋机会 "+HomeCounter("gacha_tickets")+" ›"
  };
 }
 int NextQuestStage(){
  if(stages==null)return -1;
  int stage=Array.FindIndex(stages,item=>item.unlocked&&!item.valid_confirmed_clear);
  return stage>=0?stage:Array.FindLastIndex(stages,item=>item.unlocked);
 }
 JObject AdventureHubTemplateData(bool sample=false){
  var data=AdventureResourcesTemplateData();
  int next=NextQuestStage();
  bool resume=HasExpedition(),has=next>=0;
  int cleared=stages?.Count(stage=>stage.valid_confirmed_clear)??0;
  data["stageArt"]=has?stages[next].stage_id:sample?PlazaStage:"";
  data["chapterTitle"]=resume?"继续当前冒险":"主线冒险";
  data["chapterRegion"]=resume?"战斗进度已保存":has?(next/5+1)+". "+RegionName(next/5):"正在读取关卡进度";
  data["chapterDetails"]=resume?"返回后继续原战斗进度":has?"下一关 1-"+(next+1)+" "+StageName(next)+" · 已首通 "+cleared+"/"+stages.Length:"暂无已开放关卡";
  data["chapterAction"]=resume?"返回战斗  ›":has?"进入当前区域  ›":"暂无可进入关卡";
  data["canChapter"]=(resume||has)&&!busy;
  data["hasManagedRoutes"]=(managedContent?["adventure"] as JArray)?.Count>0;
  var state=equipmentActivities?["missions"];
  var missions=state?["missions"] as JArray;
  var reward=state?["reward"];
  int claimable=(int?)state?["claimable"]??0;
  bool enabled=(bool?)state?["enabled"]==true&&pendingEquipmentCommand==null&&!busy;
  data["missionsTitle"]="冒险任务   ·   "+claimable+" 项可领取";
  data["canClaim"]=enabled&&claimable>0;
  data["missionsReward"]="每项：记忆 +"+((int?)reward?["shards"]??0)+" · 原石 +"+((int?)reward?["stones"]??0)+" · 晶石 +"+((int?)reward?["crystals"]??0);
  data["missionsReady"]=missions!=null;
  data["missionError"]=busy?"正在读取任务进度…":"任务进度暂未读取";
  data["canReload"]=missions==null&&!busy;
  data["missionRows"]=new JArray((missions??new JArray()).Select(row=>{
   bool done=(bool?)row["done"]==true,claimed=(bool?)row["claimed"]==true;
   return new JObject{["id"]=row["id"],["missionId"]=row["id"],["label"]=row["name"],
    ["line"]="进度 "+((int?)row["current"]??0)+" / "+((int?)row["target"]??1)+(claimed?" · 奖励已到账":""),
    ["button"]=claimed?"已领取":done?"领取奖励":"进行中",["claimable"]=enabled&&done&&!claimed};
  }));
  var now=DateTimeOffset.UtcNow;
  var reset=new DateTimeOffset(now.Year,now.Month,now.Day,3,0,0,TimeSpan.Zero);
  if(reset<=now)reset=reset.AddDays(1);
  var remaining=reset-now;
  data["missionFooter"]=missionClaimMessage??("任务日 "+state?["day"]+" · 北京 11:00 重置 · "+(int)remaining.TotalHours+" 小时 "+remaining.Minutes+" 分");
  data["pendingMissions"]=(string)pendingEquipmentCommand?["op"]=="claimMission";
  data["canRetry"]=!busy;
  return data;
 }
 JObject AdventureRegionsTemplateData(bool sample=false){
  var data=AdventureResourcesTemplateData();var list=new JArray();
  int total=stages?.Length??0,next=total>0?Array.FindIndex(stages,s=>s.unlocked&&!s.valid_confirmed_clear):-1;
  for(int i=0;i<(total+4)/5;i++){
   var slice=stages.Skip(i*5).Take(5).ToArray();
   int clear=slice.Count(stage=>stage.valid_confirmed_clear),open=slice.Count(stage=>stage.unlocked);
   list.Add(new JObject{
    ["id"]=i.ToString(),["region"]=i,["unlocked"]=open>0,
    ["label"]=(i+1)+". "+RegionName(i)+(next>=0&&next/5==i?"  · 当前":""),
    ["summary"]="关卡 1-"+(i*5+1)+" — 1-"+(i*5+slice.Length)+"    首通 "+clear+" / "+slice.Length,
    ["completion"]=clear/(float)slice.Length,["access"]=open>0?"已开放 "+open+" / "+slice.Length:"通关前一区域后开放",
    ["button"]=open>0?"进入区域":"尚未开放"
   });
  }
  if(sample&&list.Count==0)list.Add(new JObject{["id"]="0",["region"]=0,["unlocked"]=true,["label"]="1. 字隙边境",
   ["summary"]="关卡 1-1 — 1-5    首通 1 / 5",["completion"]=.2f,["access"]="已开放 2 / 5",["button"]="进入区域"});
  data["regions"]=list;data["empty"]=list.Count==0;return data;
 }
 bool AdventureHubTemplateAction(string action,JObject data){
  if(busy)return false;
  int choice=data["argument"]?.Type==JTokenType.Integer?(int)data["argument"]:0;
  switch(action){
   case "adventure.chapter":
    if(HasExpedition()){ResumeExpedition();return true;}
    int next=NextQuestStage();
    if(next<0)return false;
    if(stages[next].route_id!=null)questPage=5;else OpenRegionMap(next/5,false);
    return true;
   case "adventure.regions":regionScroll=Vector2.zero;questPage=3;return true;
   case "adventure.enter-region":
    int region=(int?)data["region"]??-1;
    if(region<0||stages==null||!stages.Skip(region*5).Take(5).Any(stage=>stage.unlocked))return false;
    OpenRegionMap(region,true);return true;
   case "adventure.board":
    if(choice==2)OpenLabyrinth();else{adventureCategory=choice;adventureListScroll=Vector2.zero;questPage=2;}
    return true;
   case "adventure.prep":
    if(choice==1)OpenStudyScope(false,true);
    else if(choice<3){Visit("词卡");configPage=choice==2?1:0;deskScroll=Vector2.zero;}
    else{Visit("角色");OpenMember(homeHero);culturePage=1;}
    return true;
   case "adventure.authored":questPage=5;return true;
   case "adventure.reload-missions":StartCoroutine(LoadEquipmentInventory());return true;
   case "adventure.retry-missions":
    if((string)pendingEquipmentCommand?["op"]!="claimMission")return false;
    StartCoroutine(SendEquipmentCommand());return true;
   case "adventure.claim":return ClaimAdventureTemplateMission(data);
   default:return false;
  }
 }
 bool ClaimAdventureTemplateMission(JObject data){
  var state=equipmentActivities?["missions"];
  if((bool?)state?["enabled"]!=true||pendingEquipmentCommand!=null)return false;
  var reward=state?["reward"];
  if((string)data["argument"]=="all"){
   int count=(int?)state?["claimable"]??0;
   if(count<=0)return false;
   AskEquipment("领取 "+count+" 项已完成的冒险任务\n记忆 +"+(count*((int?)reward?["shards"]??0))+
    " · 原石 +"+(count*((int?)reward?["stones"]??0))+" · 晶石 +"+(count*((int?)reward?["crystals"]??0)),"claimMission","all");
  }else{
   string id=(string)data["missionId"];
   var row=state?["missions"]?.FirstOrDefault(item=>(string)item["id"]==id);
   if((bool?)row?["done"]!=true||(bool?)row?["claimed"]==true)return false;
   AskEquipment("领取冒险任务「"+(string)row["name"]+"」\n记忆碎片 +"+reward?["shards"]+
    " / 属性原石 +"+reward?["stones"]+" / 强化晶石 +"+reward?["crystals"],"claimMission",id);
  }
  return true;
 }
}
