using System;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 JObject AdventureListTemplateData(bool sample=false){
  var rows=new JArray();
  if(stages!=null)for(int i=0;i<stages.Length;i++){
   var item=stages[i];
   if(!item.unlocked||!(adventureCategory==0?BossField(item.stage_id):item.valid_confirmed_clear))continue;
   rows.Add(new JObject{["id"]=i.ToString(),["stageIndex"]=i,["label"]="1-"+(i+1)+"  "+StageName(i),
    ["subtitle"]=item.valid_confirmed_clear?"已首通 · 可再次挑战":"已开放 · 尚未首通"});
  }
  if(sample&&rows.Count==0)rows.Add(new JObject{["id"]="1",["stageIndex"]=1,["label"]="1-2  观测塔",["subtitle"]="已开放 · 尚未首通"});
  int level=(int?)playerProfile?["player_level"]??1,xp=(int?)playerProfile?["exp"]??0,need=(int?)playerProfile?["exp_to_next"]??100;
  return new JObject{
   ["title"]=adventureCategory==0?"首领挑战":"通关重战",["progress"]="玩家 Lv."+level+"  EXP "+xp+" / "+need,
   ["xp"]=Mathf.Clamp01((float)xp/Mathf.Max(1,need)),["coins"]="代币 "+(residenceState?["economy"]?["balance"]?.ToString()??"—"),
   ["gacha"]="扭蛋机会 "+HomeCounter("gacha_tickets")+" ›",["stages"]=rows,["empty"]=rows.Count==0,
   ["emptyText"]=adventureCategory==0?"尚无已开放的首领关卡，请先推进主线。":"尚无已首通关卡，请先完成一次冒险。"
  };
 }
 bool AdventureTemplateAction(string action,JObject data){
  switch(action){
   case "adventure.back":if(busy)return false;CloseQuestLayer();return true;
   case "adventure.gacha":if(busy)return false;OpenEquipmentInventory(4);return true;
   case "adventure.inspect-stage":
    int i=(int?)data["stageIndex"]??-1;
    if(busy||stages==null||i<0||i>=stages.Length||!stages[i].unlocked)return false;
    OpenStageDetails(i);return true;
   default:return AdventureHubTemplateAction(action,data);
  }
 }
 JObject GrowthDetailsTemplateData(bool sample=false){
  var c=equipmentCharacters?.ElementAtOrDefault(equipmentCharacter);
  string id=c?.character_id??Skins[0].member;
  int identity=IdentityIndex(id);
  var member=sample?null:Roster().FirstOrDefault(x=>(string)x["character_id"]==id);
  var growth=equipmentGrowth?[id];var profile=equipmentProfile?[id];
  int star=Mathf.Clamp((int?)growth?["star"]??1,1,6),rank=(int?)growth?["rank"]??1;
  var stats=c?.combat_stats??c?.stats;
  var up=view?["nav"]?["upgrades"]?[id];
  bool capped=up?["amount"]==null||up["amount"].Type==JTokenType.Null;
  int remaining=Mathf.Max(0,((int?)up?["requires_xp_total"]??0)-((int?)up?["xp_total"]??0));
  string attack=c?.attack_kind=="magic"?"魔法":"物理";
  string[] labels={"战力","生命上限",attack+"攻击","防御","支援","星级","等级 ›","累计 EXP","下级所需","羁绊","UB 等级 ›","技能1 ›","技能2 ›","EX 等级 ›"};
  string[] values={c?.power.ToString("N0")??"—",stats?.max_hp.ToString()??"—",stats?.attack.ToString()??"—",stats?.defense.ToString()??"—",
   member?["stats"]?["support"]?.ToString()??"—",star.ToString(),"Lv."+(member?["level"]?.ToString()??"1"),up?["xp_total"]?.ToString()??"—",
   capped?"MAX":remaining.ToString(),"未开放",growth?["skills"]?["ub"]?.ToString()??"—",growth?["skills"]?["skill1"]?.ToString()??"—",
   growth?["skills"]?["skill2"]?.ToString()??"—",growth?["skills"]?["ex"]?.ToString()??"—"};
  string[] tabs={"属性","Rank 详情","资料"};
  return new JObject{
   ["character"]=Skins[identity].name,["portrait"]=id,["role"]=roles[identity]+" · "+attack,["rank"]="RANK "+rank,["rankValue"]=rank,
   ["level"]="Lv."+((int?)member?["level"]??1)+"  "+new string('★',star),
   ["selectedTab"]=characterDetailTab,
   ["tabs"]=new JArray(tabs.Select((label,index)=>new JObject{["id"]=index.ToString(),["index"]=index,["label"]=label,["selected"]=characterDetailTab==index})),
   ["summary"]="【"+attack+" · "+roles[identity]+"】"+(c==null?"":SkillEffectLabel(c.skill_effect))+
    "\n行动技能："+string.Join("、",c?.skill_names??Array.Empty<string>()),
   ["stats"]=new JArray(labels.Select((label,index)=>new JObject{["id"]=index.ToString(),["label"]=label,["value"]=values[index],["level"]=index==6,["skill"]=index>=10})),
   ["storyTitle"]=(string)profile?["title"]??"角色资料",["storyLine"]="「"+((string)profile?["line"]??"暂无角色台词")+"」",
   ["storyTip"]=(string)profile?["tip"]??"暂无角色说明"
  };
 }
 bool GrowthDetailsTemplateAction(string action,JObject data){
  if(busy)return false;
  switch(action){
   case "growth.details-tab":
    int index=(int?)data["index"]??-1;if(index<0||index>2)return false;characterDetailTab=index;return true;
   case "growth.details-close":equipmentPageOverlay=0;return true;
   case "growth.open-level":DetailToGrowth(6);return true;
   case "growth.open-skills":DetailToGrowth(5);return true;
   case "growth.open-blossom":DetailToGrowth(2);return true;
   default:return false;
  }
 }
 bool DawnMenuTemplateAction(string action){
  switch(action){
   case "dawn-menu.position":dawnRouteReset++;dawnMenuOpen=false;if(MazePhase!="map")mazePage="route_preview";return true;
   case "dawn-menu.log":dawnMenuOpen=false;mazeInfo=MazeDecisionText(MazeRun);return true;
   case "dawn-menu.guide":dawnMenuOpen=false;dawnGuideOpen=true;return true;
   case "dawn-menu.scope":dawnMenuOpen=false;OpenStudyScope(false,true);return true;
   case "dawn-menu.close":dawnMenuOpen=false;return true;
   default:return false;
  }
 }
 Frame templateBattleFrame;
 void DrawTemplateBattleStage(Frame frame){
  templateBattleFrame=frame;
  try{DrawAuthoredTemplate("battle.stage",new JObject{
   ["markTargets"]=frame.outcome=="ONGOING"&&fxBefore==null,["fxShade"]=fxBefore!=null&&fxUB
  });}finally{templateBattleFrame=null;}
 }
 void DrawTemplateBattleMarkers(Frame frame){
  if(!string.IsNullOrEmpty(session?.labyrinth)){
   var enemies=frame.units.Where(u=>u.side=="ENEMY"&&u.hp>0).OrderBy(u=>u.slot).ToArray();
   if(enemies.Length>1){
    var rear=enemies[enemies.Length-1];
    var caster=frame.units.FirstOrDefault(u=>u.side=="PLAYER"&&u.hp>0&&u.definition_id=="MOCK_P03_CHAR_C");
    bool charged=caster!=null&&session.charge!=null&&session.charge.TryGetValue(caster.unit_id,out int energy)&&energy>=10;
    string hint=caster==null?"后排 · 先破前排":charged?"后排 · 可点凯露 UB":"后排 · 蓄满凯露 UB";
    var foot=Foot(rear);
    var tag=new Rect(Mathf.Clamp(foot.x-92,12,1004),foot.y+3,184,25);
    Fill(tag,new Color(.06f,.10f,.18f,.94f));Type(tag,hint,15,charged?gold:Color.white);
   }
  }
  foreach(var target in frame.units.Where(unit=>unit.side=="PLAYER"&&unit.hp>0&&IsMarkedBattleTarget(frame,unit))){
   var foot=Foot(target);var mark=new Rect(foot.x-32,foot.y-BattleActorHeight(target)-28,64,21);
   Fill(mark,new Color(.62f,.16f,.13f,.9f));Type(mark,"点名",14,Color.white);
  }
 }
 bool DrawMigratedTemplateNative(string component,Rect rect,string text){
  switch(component){
   case "dawn-actor":
    if(int.TryParse(text,out int hero)&&hero>=0&&hero<Skins.Length)DawnActor(hero,new Vector2(rect.center.x,rect.yMax),rect.height);
    return true;
   case "study-layout-party":DrawStudyLayoutTemplateParty(rect);return true;
   case "study-layout-sample":DrawStudyLayoutTemplateSample(rect);return true;
   case "study-layout-slider":DrawStudyLayoutTemplateSlider(rect,text);return true;
   case "adventure-valley":WithHomeRect(new Rect(0,0,1200,739.56f),rect,DrawQuestValley);return true;
   case "adventure-chapter-art":if(text=="")Sheet(rect,paper);else DrawStageView(rect,text);return true;
   case "adventure-background":if(chapter)UiTexture(rect,chapter,ScaleMode.ScaleAndCrop);return true;
   case "adventure-token":DrawTrainingToken(rect);return true;
   case "growth-surface":EquipmentSurface(rect,paper);return true;
   case "growth-ribbon":EquipmentRibbon(rect);Type(rect,text,28,Color.white);return true;
   case "growth-profile-art":DrawCultureCard(rect,IdentityIndex(text));return true;
   case "growth-profile-fade":if(profileFade)UiTextureUV(rect,profileFade,new Rect(.25f,0,.5f,1));return true;
   case "growth-future-ranks":
    if(equipmentCharacters!=null&&int.TryParse(text,out int rank))
     WithHomeRect(new Rect(610,247,520,374),rect,()=>DrawFutureRanks(rank));
    return true;
   case "battle-background":
    var matrix=GUI.matrix;GUI.matrix=matrix*BattleSceneMatrix();
    try{WithHomeRect(new Rect(0,0,1200,800),rect,()=>DrawStageView(new Rect(0,0,1200,800),text));}
    finally{GUI.matrix=matrix;}
    return true;
   case "battle-actors":case "battle-effects":case "battle-markers":case "battle-portraits":
    if(templateBattleFrame==null)return true;
    WithHomeRect(new Rect(0,0,1200,800),rect,()=>{
     if(component=="battle-actors")DrawBattleSceneActors(templateBattleFrame);
     else if(component=="battle-markers")DrawTemplateBattleMarkers(templateBattleFrame);
     else if(component=="battle-effects")DrawBattleOverlay();
     else DrawUbButtons(templateBattleFrame);
    });
    return true;
   default:return DrawHomeTemplateNative(component,rect,text);
  }
 }
}
