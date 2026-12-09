using System.Collections;
using System.Linq;
using UnityEngine;
public partial class Brigade {
 bool watchingBattle,stopReplay,replayPaused,replayFinished;
 int replayStep,replayCount;
 Frame replayFrame;
 PresentationStep[] replayTimeline;
 bool replayTimelineOpen;
 int replayFilter;
 Vector2 replayTimelineScroll;
 IEnumerator WatchLastBattle(){
  if(busy||watchingBattle||session==null||session.frame.outcome=="ONGOING")yield break;
  var id=session.id;
  busy=true;notice="";
  PresentationStep[] steps=null;
  var request=Op("battleReplay");request["battle"]=id;
  yield return Fetch("studyAdventure",request,j=>steps=j["steps"].ToObject<PresentationStep[]>());
  if(steps==null||steps.Length==0||id!=session.id){busy=false;yield break;}
  watchingBattle=true;stopReplay=replayPaused=replayFinished=replayTimelineOpen=false;replayCount=steps.Length;
  replayTimeline=steps;replayTimelineScroll=Vector2.zero;replayFilter=0;
  try{
   for(int i=0;i<steps.Length&&!stopReplay;i++){
    var step=steps[i];replayStep=i+1;replayFrame=step.before;
    yield return AnimateAction(step.before,step.after,new Cmd{op="recover",animationAction=step.action});
    if(stopReplay)break;
    replayFrame=step.after;if(i==0)CapturePresentation(0,"watched-replay");float resume=Now+.15f;while(!stopReplay&&Now<resume)yield return null;
   }
   replayFinished=!stopReplay;
   while(!stopReplay)yield return null;
  }finally{watchingBattle=stopReplay=replayPaused=replayFinished=replayTimelineOpen=false;busy=false;replayFrame=null;replayTimeline=null;}
 }
 void DrawReplayTheatre(){
  DrawBattleSceneActors(fxAfter??replayFrame);DrawBattleOverlay();
  StudyBackdrop(new Rect(0,528,1200,272));
  Type(new Rect(140,544,920,56),"战斗回放    "+replayStep+" / "+replayCount,26,gold);
  Type(new Rect(140,610,920,56),replayFinished?"回放已结束 · 保留末帧":caption,20,Color.white);
  var e=Event.current;
  if(e.type==EventType.KeyDown&&BackShortcut(e)){stopReplay=true;e.Use();return;}
  if(replayTimelineOpen){DrawReplayTimeline();return;}
  if(HudButton(new Rect(151,700,280,56),replayPaused?"继续回放":"暂停回放",!replayFinished))replayPaused=!replayPaused;
  if(HudButton(new Rect(460,700,280,56),"回合事件")){replayTimelineOpen=replayPaused=true;}
  var close=new Rect(770,700,280,56);
  // Replay owns busy; its exit control must remain available during playback.
  bool hovered=GUI.enabled&&close.Contains(Event.current.mousePosition);
  bool pressed=hovered&&Input.GetMouseButton(0);
  var tint=GUI.color;
  GUI.color=tint*(GUI.enabled?(pressed?new Color(.78f,.86f,.96f):Color.white):new Color(.70f,.72f,.76f,.82f));
  Slice(close,"common_btn_middle_sub");
  if(hovered&&!pressed)Fill(new Rect(close.x+6,close.y+6,close.width-12,close.height-12),new Color(1,1,1,.16f));
  Type(close,"结束回放",22,navy);
  GUI.color=tint;
  if(UiButton(close,GUIContent.none,GUIStyle.none))stopReplay=true;
 }
 string ReplayTarget(Frame frame,string id){
  var unit=frame.units.FirstOrDefault(u=>u.unit_id==id);
  if(unit==null)return "战场";
  return unit.side=="PLAYER"?CharacterTitle(unit):frame.enemy_profiles?.FirstOrDefault(enemy=>enemy.id==id)?.name??"敌 "+(unit.slot+1);
 }
 void DrawReplayTimeline(){
  Fill(new Rect(0,0,1200,800),new Color(.03f,.06f,.12f,.72f));
  HudPlate(new Rect(160,65,880,675),gold);
  Type(new Rect(183,77,834,46),"回合事件",27,navy);
  string[] filters={"全部","我方","敌方","学习"};
  for(int i=0;i<filters.Length;i++)if(HudButton(new Rect(187+i*208,130,196,43),i==replayFilter?"✓ "+filters[i]:filters[i])){replayFilter=i;replayTimelineScroll=Vector2.zero;}
  var lines=replayTimeline.SelectMany(step=>{
   var action=step.action;
   string title=action==null?step.before.intent?.label??"敌方行动":ReplayTarget(step.before,action.actor)+" · "+(action.kind=="ub"?"UB":action.skill_name??"普通攻击");
   var reviews=step.reviews??System.Array.Empty<ReplayReview>();
   if(replayFilter==3)return reviews.Select(review=>"第 "+step.before.turn+" 回合 · "+title+" · "+(review.word??"词面未记录")+" · "+JournalRating(review.rating)).ToArray();
   if((replayFilter==1&&action==null)||(replayFilter==2&&action!=null))return System.Array.Empty<string>();
   var pressure=step.before.boss_pressure;
   if(pressure?.fracture_bonus>0)title+=" · 裂解承伤 +"+pressure.fracture_bonus+"%";
   else if(pressure?.armour>0)title+=" · 护层减伤 "+pressure.armour+"%";
   var entries=new System.Collections.Generic.List<string>{"第 "+step.before.turn+" 回合 · "+title};
   foreach(var effect in step.events??System.Array.Empty<ReplayEvent>()){
    string amounts=effect.kind=="伤害"?" · 结算伤害 "+effect.raw+" · 生命 -"+effect.amount+(effect.shield>0?" · 护盾吸收 "+effect.shield:""):effect.amount>0?" +"+effect.amount:"";
    entries.Add("　"+ReplayTarget(step.before,effect.target)+" · "+effect.kind+amounts);
   }
   foreach(var kind in (step.after.relic_triggers??System.Array.Empty<RelicTrigger>()).GroupBy(x=>new{x.effect,x.source})){
    string targets=string.Join("、",kind.Select(x=>x.unit_id).Distinct().Select(id=>ReplayTarget(step.after,id)));
    entries.Add("　遗物 "+RelicEffectTitle(kind.Key.effect)+" · 触发 1 次 · "+targets);
   }
   return entries.ToArray();
  }).ToArray();
  replayTimelineScroll=GUI.BeginScrollView(new Rect(183,185,834,459),replayTimelineScroll,new Rect(0,0,808,Mathf.Max(457,lines.Length*34)));
  inRecordList=true;
  for(int i=0;i<lines.Length;i++){if(i%2==0)Fill(new Rect(0,i*34,808,32),new Color(.91f,.94f,.98f));Type(new Rect(8,i*34,793,32),lines[i],16,navy,TextAnchor.MiddleLeft);}
  if(lines.Length==0)Type(new Rect(12,20,780,45),"此筛选下没有已记录的动作",20,sky);
  inRecordList=false;GUI.EndScrollView();
  if(HudButton(new Rect(451,667,298,46),"返回回放"))replayTimelineOpen=false;
 }
}
