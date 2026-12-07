using System;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;
public partial class Brigade {
 Vector2 rewardScroll;
 string rewardShownBattle;
 float rewardShownAt;
 EquipmentDrop rewardGear;
 string rewardGrowthBattle;
 Vector2 rewardTargetsScroll;
 string fieldHandoffHiddenActor, fieldHandoffGuardCast;
 void RestartFieldGuard(StudioTimeline action){
  if(!Volley||UbGuardFrames(action.scene)<=0||studioTick<UbFieldAt(action.scene["cinema"])||
     fieldHandoffGuardCast==action.cast)return;
  fieldHandoffGuardCast=action.cast;
  rigGuardRestart[action.actor]=Now;
 }
 Matrix4x4 BattleSceneMatrix(){
  if(fxBefore==null||miss||presentationMotion=="none"||presentationMotion=="reduced")return Matrix4x4.identity;
  float t=FxTime,age=t-BattleTiming.Impact(fxUB);
  float zoom=fxUB?.045f*Mathf.Sin(Mathf.PI*Mathf.Clamp01(t/fxDuration)):0;
  float kick=age>=0&&age<.20f?(fxUB?4:1.2f)*(1-age/.20f):0;
  var shift=new Vector3(Mathf.Sin(age*90)*kick,Mathf.Sin(age*67)*kick*.35f,0);
  return Matrix4x4.Translate(new Vector3(600,280,0)+shift)*Matrix4x4.Scale(new Vector3(1+zoom,1+zoom,1))*Matrix4x4.Translate(new Vector3(-600,-280,0));
 }
 void DrawBattleSceneActors(Frame frame){
  if(studioPlaying?.scene!=null&&presentationMotion!="none"&&presentationMotion!="reduced"){
   float opacity=UbPresentationOpacity(studioPlaying.scene,studioTick);
   var handoff=ActiveFieldHandoff(studioPlaying.scene,studioTick);
   HashSet<string> feedbackInScene=null;
   if(opacity<1){
    var action=studioPlaying;
    if(Volley&&handoff!=null&&opacity>0)fieldHandoffHiddenActor=action.actor;
    RestartFieldGuard(action);
    studioPlaying=null;
    try{DrawStageActors(frame);}finally{studioPlaying=action;fieldHandoffHiddenActor=null;}
   }
   if(opacity>0){
    GUI.BeginGroup(new Rect(0,87,UbWidth,UbHeight));
    feedbackInScene=DrawUbSequence(studioPlaying.scene,studioTick,studioPlaying.stage_frame??frame,
     studioPlaying.actor,studioPlaying.target,studioPlaying.bundle,false,opacity,
     StudioShowHits&&Now<=studioFeedbackUntil&&studioHitText.Count>0?studioHitText:null,
     fieldHandoff:Volley?handoff:null,fieldOriginY:87);
    GUI.EndGroup();
   }
   DrawStudioTimelineEffects(frame,feedbackInScene);
   return;
  }
  DrawStageActors(frame,true);
 }
 void DrawStageActors(Frame frame,bool includeTimelineEffects=false){
  var matrix=GUI.matrix;GUI.matrix=matrix*BattleSceneMatrix();
  if(Volley)DrawBattleActors(frame);else Fighters(frame);
  DrawRoleEffects(frame);
  if(includeTimelineEffects)DrawStudioTimelineEffects(frame);
  GUI.matrix=matrix;
 }
 void DrawReceiptItem(Rect rect,EquipmentDrop drop){
  if(drop.name=="属性原石"||drop.name=="远征强化晶石"||drop.name=="装备合成碎片"||drop.name=="角色记忆碎片"){
   EquipmentItemSurface(rect,1,false);
   var art=new Rect(rect.x+8,rect.y+8,rect.width-16,rect.height-23);
   if(drop.name=="角色记忆碎片"){
    float size=Mathf.Min(art.width,art.height)*.78f;
    var orb=new Rect(art.center.x-size/2,art.center.y-size/2,size,size);
    DrawCircle(orb,new Color(.42f,.28f,.67f));orb=Inset(orb,size*.10f);
    DrawCircle(orb,new Color(.74f,.55f,.91f));
    DrawCircle(new Rect(orb.x+size*.20f,orb.y+size*.14f,size*.22f,size*.22f),new Color(.95f,.86f,1));
   }
   else GrowthItemArt(art,drop.name=="属性原石"?7:drop.name=="远征强化晶石"?8:9);
  }else EquipmentPageIcon(rect,drop,0);
  Type(new Rect(rect.x+10,rect.yMax-31,rect.width-14,28),"×"+drop.amount,22,navy,TextAnchor.MiddleRight);
  Type(new Rect(rect.x-15,rect.yMax+5,rect.width+30,26),drop.name,15,navy);
 }
 Rect Inset(Rect r,float amount)=>new Rect(r.x+amount,r.y+amount,r.width-2*amount,r.height-2*amount);
 void DrawRewardReceipt(){
  if(rewardShownBattle!=session.id){
   rewardShownBattle=session.id;rewardShownAt=Now;rewardScroll=Vector2.zero;rewardGear=null;rewardGrowthBattle=null;
   PlayStudyCue(rewardClip);
  }
  if(rewardGear!=null&&Event.current.type==EventType.KeyDown&&BackShortcut(Event.current)){
   rewardGear=null;Event.current.Use();return;
  }
  bool outer=GUI.enabled;GUI.enabled=outer&&rewardGear==null;
  Fill(new Rect(0,87,1200,713),new Color(.06f,.14f,.27f,.84f));
  Type(new Rect(150,22,900,100),"WIN!",64,gold);
  Sheet(new Rect(130,196,940,459),paper);
  Fill(new Rect(380,153,440,62),new Color(.65f,.21f,.12f));Type(new Rect(380,153,440,62),"获得奖励",30,Color.white);
  bool first=session.settlement?.decision=="FIRST_CLEAR";
  int stageIndex=Array.FindIndex(stages??Array.Empty<Stage>(),stage=>stage.stage_id==ActiveStageId);
  bool unlockedStory=first&&!EquipmentHuntResult&&stageIndex>=0&&(stageIndex==1||stageIndex%5==0)&&stageIndex/5<routeStories.Length;
  Type(new Rect(150,220,900,34),(first?"首次通关":"关卡完成")+" · "+ActiveStageLabel(),24,navy);
  if(unlockedStory&&ResultButton(new Rect(150,151,205,42),"阅读旅团手记")){
   Visit("冒险");mapRegion=stageIndex/5;routeStoryPage=stageIndex==1?1:0;questPage=4;return;
  }
  if(ResultButton(new Rect(845,151,205,42),"本场学习记录"))StartCoroutine(OpenBattleStudyReceipt());

  Type(new Rect(160,255,206,38),"本场战利品",23,sky,TextAnchor.MiddleLeft);
  int credit=session.settlement?.credited??0;
  var drops=session.settlement?.drops;
  int tickets=drops?.FirstOrDefault(item=>item.item_id=="material:冒险扭蛋券")?.amount??0;
  string experience=session.settlement?.player_exp is int xp?"玩家经验 +"+xp+" · ":"";
  Type(new Rect(369,255,671,38),experience+"训练代币 +"+credit+" · 扭蛋机会 +"+tickets+" · 已到账",19,sky,TextAnchor.MiddleRight);
  // Two full rows stay visible; larger receipts scroll without dropping entries.
  int count=drops?.Length??0;
  rewardScroll=GUI.BeginScrollView(new Rect(150,300,900,310),rewardScroll,new Rect(0,0,874,Mathf.Max(304,Mathf.CeilToInt(count/5f)*158-6)));
  inRecordList=true;
  for(int i=0;i<count;i++){
   float age=Now-rewardShownAt-Mathf.Min(i,9)*.055f;
   float alpha=presentationMotion=="none"||presentationMotion=="reduced"?1:Mathf.Clamp01(age/.16f);
   var tint=GUI.color;GUI.color=tint*new Color(1,1,1,alpha);
   var rect=new Rect(15+i%5*174,i/5*158+(1-alpha)*10,120,120);
   var drop=drops[i];
   DrawReceiptItem(rect,drop);GUI.color=tint;
   if(!string.IsNullOrEmpty(drop.item_id)&&!drop.item_id.StartsWith("material:",StringComparison.Ordinal)){
    Type(new Rect(rect.x,rect.yMax+21,rect.width,17),"适用角色 ›",13,sky);
    if(!busy&&UiButton(new Rect(rect.x,rect.y,rect.width,rect.height+38),new GUIContent("","查看适用角色与装备空槽"),GUIStyle.none)){
     rewardGear=drop;rewardTargetsScroll=Vector2.zero;StartCoroutine(LoadEquipmentInventory());
    }
   }
  }
  if(count==0)Type(new Rect(0,30,870,80),"本场没有额外物品掉落\n训练代币以本场到账回执为准",20,sky);
  inRecordList=false;GUI.EndScrollView();
  Type(new Rect(150,617,900,28),EquipmentHuntResult?HuntResultText():first?"首通奖励已保存 · 后续关卡已开放":"物品 "+count+" 项 · 奖励已保存",18,sky);
  if(session.final_damage!=null&&ResultButton(new Rect(132,665,176,52),"战斗贡献"))OpenCombatReport();
  if(ResultButton(new Rect(322,665,176,52),EquipmentHuntResult?"返回原装备槽":"角色培养")){
   if(!EquipmentHuntResult||!ReturnFromEquipmentHunt()){camp=true;desk=false;OpenEquipmentInventory(0);}
  }
  if(EquipmentHuntResult){
   if(ResultButton(new Rect(810,665,257,52),"返回地图",true))OpenResultDestination(-1);
  }else{
   if(ResultButton(new Rect(512,665,176,52),"返回地图"))OpenResultDestination(-1);
   if(stageIndex>=0&&ResultButton(new Rect(702,665,176,52),"再挑战"))OpenResultDestination(0);
   if(CanAdvanceResult()&&ResultButton(new Rect(892,665,176,52),"下一关 · "+StageName(stageIndex+1),true))OpenResultDestination(1);
  }
  GUI.enabled=outer;
  if(rewardGear!=null)DrawRewardGearTargets();
 }
 void DrawRewardGearTargets(){
  Fill(new Rect(0,0,1200,800),new Color(.02f,.04f,.09f,.76f));
  Sheet(new Rect(190,105,820,590),paper);
  Type(new Rect(219,126,762,50),rewardGear.name+" · 适用角色与装备空槽",26,navy);
  string itemId=rewardGear.item_id;
  int itemIndex=Array.FindIndex(equipmentItems??Array.Empty<EquipmentDrop>(),row=>row.item_id==itemId);
  var item=itemIndex<0?null:equipmentItems[itemIndex];
  if(item!=null&&equipmentCharacters!=null&&!busy){
   var loadouts=equipmentLoadouts??Array.Empty<EquipmentLoadout>();
   Type(new Rect(222,183,756,40),"空闲库存 "+item.available+" 件 · 请选择要查看的角色和槽位",19,sky);
   rewardTargetsScroll=GUI.BeginScrollView(new Rect(225,230,751,350),rewardTargetsScroll,
    new Rect(0,0,724,Mathf.Max(345,equipmentCharacters.Length*53)));
   inRecordList=true;
   for(int index=0;index<equipmentCharacters.Length;index++){
    var character=equipmentCharacters[index];
    string id=character.character_id;
    float y=index*53;
    Type(new Rect(12,y,200,48),Skins[IdentityIndex(id)].name,18,navy,TextAnchor.MiddleLeft);
    for(int slot=0;slot<EquipmentSlotKeys.Length;slot++){
     string key=EquipmentSlotKeys[slot];
     if(key.TrimEnd('2')!=item.slot)continue;
     var worn=loadouts.FirstOrDefault(row=>row.character_id==id&&row.slot==key);
     int position=key.EndsWith("2",StringComparison.Ordinal)?2:1;
     string state=worn==null?"空槽":worn.item_id==itemId?"已穿本件":"已装备";
     if(Tile(new Rect(221+(position-1)*247,y+3,228,42),EquipmentSlotName(key)+" "+position+" · "+state)){
      rewardGrowthBattle=session.id;rewardGear=null;camp=desk=true;tab="队伍";
      OpenCharacterGrowth(IdentityIndex(id));
      equipmentPageOwner=equipmentCharacter;SelectEquipmentPageSlot(slot);equipmentSelection=itemIndex;
     }
    }
   }
   inRecordList=false;GUI.EndScrollView();
  }else Type(new Rect(230,257,740,120),busy?"正在读取仓库与角色装备…":
   notice!=""?notice:"仓库暂未读取到这件装备。",19,sky);
  if(Tile(new Rect(456,607,288,54),"返回结算",true,!busy))rewardGear=null;
 }
}
