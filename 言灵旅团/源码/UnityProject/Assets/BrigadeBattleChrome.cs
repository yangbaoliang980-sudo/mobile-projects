using System;
using Newtonsoft.Json.Linq;
using UnityEngine;

using System.Linq;

public partial class Brigade {
 bool battleMenu, doubleSpeed, confirmLeaveBattle, battleSettings,relicPanel;
 readonly Color hudPaper=new Color(.98f,.97f,.92f,.97f),hudEdge=new Color(.44f,.39f,.48f);
 static readonly Rect[] faceCrops={
  new Rect(.27f,.60f,.50f,.33f),new Rect(.12f,.55f,.55f,.268f),new Rect(.27f,.64f,.48f,.358f)
 };
 void HudPlate(Rect r,Color edge){
  Fill(r,edge);Fill(new Rect(r.x+2,r.y+2,r.width-4,r.height-4),hudPaper);
 }
 bool HudButton(Rect r,string text,bool available=true,int size=17){
  using(var studioGroup=UiGroup(r,text)){
   if(studioGroup!=null&&!studioGroup.visible)return false;
  available=available&&GUI.enabled;
  bool hovered=available&&r.Contains(Event.current.mousePosition);
  bool pressed=hovered&&Input.GetMouseButton(0);
  var tint=GUI.color;
  GUI.color=tint*(available?(pressed?new Color(.78f,.86f,.96f):Color.white):new Color(.70f,.72f,.76f,.82f));
  Slice(r,"battle_btn_menu");
  if(hovered&&!pressed)Fill(new Rect(r.x+5,r.y+5,r.width-10,r.height-10),new Color(1,1,1,.16f));
  Type(r,text,size,available?navy:Color.gray);
  GUI.color=tint;
  return available&&UiButton(r,GUIContent.none,GUIStyle.none);
  }
 }
 GUIStyle intentMeasure;
 readonly System.Collections.Generic.Dictionary<(string,int,int),float> battleTextHeights=new System.Collections.Generic.Dictionary<(string,int,int),float>();
 Vector2Int battleTextViewport;
 float BattleTextHeight(string text,int width,int size){
  var viewport=new Vector2Int(Screen.width,Screen.height);
  if(battleTextViewport!=viewport){battleTextHeights.Clear();battleTextViewport=viewport;}
  var key=(text,width,size);
  if(battleTextHeights.TryGetValue(key,out var height))return height;
  if(intentMeasure==null)intentMeasure=new GUIStyle(label){wordWrap=true,richText=false};
  float sx=Screen.width/1200f,sy=Screen.height/800f;
  intentMeasure.fontSize=Mathf.RoundToInt(size*sy);
  height=Mathf.Ceil(intentMeasure.CalcHeight(new GUIContent(text),Mathf.Floor(width*sx))/sy)+8;
  battleTextHeights[key]=height;
  return height;
 }
 string measuredIntent;
 Vector2 intentScroll;
 Vector2Int intentViewport;
 float intentHeight,intentLayoutWidth;
 void DrawEnemyIntent(string text,Rect layout){
  if(string.IsNullOrEmpty(text))return;
  var viewport=new Vector2Int(Screen.width,Screen.height);
  if(text!=measuredIntent||intentViewport!=viewport||!Mathf.Approximately(intentLayoutWidth,layout.width)){
   if(intentMeasure==null)intentMeasure=new GUIStyle(label){wordWrap=true,richText=false};
   float sx=Screen.width/1200f,sy=Screen.height/800f;
   intentMeasure.fontSize=Mathf.RoundToInt(16*sy);
   intentMeasure.font=UiFontFor(text);
   intentMeasure.alignment=TextAnchor.UpperLeft;
   intentMeasure.normal.textColor=navy;
   intentHeight=Mathf.Max(32,Mathf.Ceil(intentMeasure.CalcHeight(new GUIContent(text),Mathf.Floor(Mathf.Max(1,layout.width-36)*sx))/sy)+8);
   if(text!=measuredIntent)intentScroll=Vector2.zero;
   measuredIntent=text;intentViewport=viewport;intentLayoutWidth=layout.width;
  }
  // Keep the menu row clear; long multi-enemy intentions scroll within the upper HUD.
  var rect=new Rect(layout.x,layout.y,layout.width,Mathf.Min(layout.height,intentHeight));HudPlate(rect,hudEdge);
  // Draw the complete scroll view in physical pixels. Changing GUI.matrix only
  // for its child label shifts Unity's clip origin at non-1200x800 sizes.
  var matrix=GUI.matrix;
  float scaleX=Screen.width/1200f,scaleY=Screen.height/800f;
  GUI.matrix=Matrix4x4.identity;
  var viewportRect=new Rect((rect.x+4)*scaleX,(rect.y+3)*scaleY,Mathf.Max(1,rect.width-8)*scaleX,(rect.height-6)*scaleY);
  var contentRect=new Rect(0,0,Mathf.Max(1,rect.width-30)*scaleX,Mathf.Max(rect.height-6,intentHeight-8)*scaleY);
  intentScroll=GUI.BeginScrollView(viewportRect,intentScroll,contentRect);
  GUI.Label(new Rect(2*scaleX,0,Mathf.Max(1,rect.width-36)*scaleX,(intentHeight-8)*scaleY),text,intentMeasure);
  GUI.EndScrollView();
  GUI.matrix=matrix;
 }
 void BattleChrome(Frame frame){
  templateBattleFrame=frame;
  try{DrawAuthoredTemplate("battle.hud",BattleHudTemplateData(frame));}
  finally{templateBattleFrame=null;}
 }
 void BattleMenuPanel(){
  if(battleSettings&&!confirmLeaveBattle){battleSettings=false;OpenSettingsHub();return;}
  bool outer=GUI.enabled;GUI.enabled=outer&&!confirmLeaveBattle;
  DrawAuthoredTemplate("battle.menu",BattleMenuTemplateData());
  GUI.enabled=outer;
  if(confirmLeaveBattle)DrawAuthoredTemplate("battle.leave-confirm",BattleLeaveTemplateData());
 }
 void SaveBattleToCamp(bool cards){
  battleMenu=battleSettings=confirmLeaveBattle=relicPanel=false;
  ClearFace();dragging=picked=null;
  if(cards){camp=true;OpenStudyScope(HasExpedition());}
  else Visit("主页");
 }
 System.Collections.IEnumerator ExitBattleToMap(){
  int target=System.Array.FindIndex(stages,s=>s.stage_id==ActiveStageId);
  yield return Perform("close",null,0);
  if(notice!="")yield break;
  if(!string.IsNullOrEmpty(session?.labyrinth)){yield return ReturnMazeResult();yield break;}
  battleSettings=false;Visit("冒险");questPage=1;
  if(target>=0){chosenStage=target;mapRegion=target/5;}
 }
 bool DrawMenuEvent(){
  var e=Event.current;
  if(studyCardExpanded)return false;
  if(session?.frame?.outcome!="ONGOING"&&fxBefore==null){if(e.type==EventType.KeyDown&&BackShortcut(e)&&reportBattle!=null){reportBattle=null;e.Use();return true;}return false;}
  if(e.type==EventType.KeyDown&&BackShortcut(e)&&(!busy||undoWindow||fxBefore!=null)&&!artCredits&&
     !(e.keyCode==KeyCode.Escape&&(relicPanel||battleMenu&&!battleSettings))){if(battleSettings)battleSettings=false;else if(confirmLeaveBattle)confirmLeaveBattle=false;else if(relicPanel)relicPanel=false;else battleMenu=!battleMenu;dragging=null;e.Use();}
  if(relicPanel){DrawRelicPanel();return true;}
  if(!battleMenu)return false;
  if(e.isMouse||e.isKey||e.type==EventType.ScrollWheel){BattleMenuPanel();return true;}
  return false;
 }

 int relicDetailTab;
 string RelicEffectTitle(string effect){
  switch(effect){
   case "shield":return "行动护盾";
   case "lifesteal":return "行动吸血";
   case "additional_damage":return "会心追加伤害";
   case "poison":return "中毒";
   case "curse":return "诅咒";
   case "black_flame":return "黑焰";
   case "critical":return "会心增伤";
   case "acceleration_echo":return "加速追击";
   default:return effect;
  }
 }
 JObject BattleRelicTemplateData(bool sample=false){
  var trigger=session?.last_relic_trigger;
  var frame=session?.frame;
  var feedback=frame?.relic_feedback;var triggers=trigger?.triggers??frame?.relic_triggers;
  var acting=trigger==null?null:frame?.units?.FirstOrDefault(unit=>unit.unit_id==trigger.actor);
  string owner=trigger==null?"":"第 "+trigger.round+" 回合 · "+(acting==null?"出战队伍":CharacterTitle(acting))+"\n";
  var lines=relicDetailTab==0?(feedback==null?Array.Empty<string>():feedback.Select(item=>"["+item.source+"] "+item.name+"\n"+item.note).ToArray()):
   (triggers==null?Array.Empty<string>():triggers.GroupBy(item=>new{item.effect,item.source}).Select(group=>{
   var names=group.GroupBy(item=>item.unit_id).Select(target=>{
    var unit=frame?.units?.FirstOrDefault(u=>u.unit_id==target.Key);
    return (unit==null?"战场":CharacterTitle(unit))+" "+target.Sum(item=>item.amount)+(group.Key.effect=="critical"?"%":"");
   });
   string source=group.Key.source=="series"?"系列加成":group.Key.source=="weakness"?"弱体系":"遗物效果";
   return owner+RelicEffectTitle(group.Key.effect)+" · 触发 1 次 · "+source+"\n"+string.Join("　",names);
  }).ToArray());
  if(sample&&lines.Length==0)lines=new[]{"[系列加成] 远征守备\n行动后可为队伍提供护盾。"};
  float y=0;
  var rows=new JArray();
  for(int i=0;i<lines.Length;i++){
   float height=Mathf.Max(2,lines[i].Split('\n').Sum(part=>Mathf.Max(1,Mathf.CeilToInt(part.Length/35f))))*25+24;
   rows.Add(new JObject{
    ["id"]=i.ToString(),["line"]=lines[i],["position"]=new JArray(0,y,1,1),
    ["plate"]=new JArray(0,0,747,height-8),["lineRect"]=new JArray(14,6,718,height-17)
   });y+=height;
  }
  return new JObject{["lines"]=rows,["height"]=y,["empty"]=lines.Length==0,
   ["emptyText"]=relicDetailTab==0?"本局没有生效加成。":"本场还没有遗物触发记录。"};
 }
 void DrawRelicPanel(){DrawAuthoredTemplate("battle.relics",BattleRelicTemplateData());}
 void Meter(Rect r,float amount,Color tone){
  Fill(r,hudEdge);Fill(new Rect(r.x+1,r.y+1,r.width-2,r.height-2),ink);
  float inset=r.height<=6?1:2;
  var fill=new Rect(r.x+inset,r.y+inset,Mathf.Max(0,r.width-inset*2)*Mathf.Clamp01(amount),Mathf.Max(0,r.height-inset*2));
  if(fill.width<=0||fill.height<=0)return;
  Fill(fill,tone);
  if(fill.height>=4){
   Fill(new Rect(fill.x,fill.y,fill.width,1),Color.Lerp(tone,Color.white,.24f));
   Fill(new Rect(fill.x,fill.yMax-1,fill.width,1),Color.Lerp(tone,ink,.18f));
  }
 }
 void PortraitButton(Frame frame,Unit unit,int charge,bool queued,bool active,bool ready){
  Vector2 pointer=portraitVitalsQA?new Vector2(750,450):Event.current.mousePosition;
  // Physical aspect is preserved: the width compensates for the 1200x800 design box
  // being stretched to the real client area, the height is authored directly.
  float comp=Screen.height/800f/(Screen.width/1200f);
  float width=Mathf.Round((BattleStudyExpanded?100f:136f)*comp),height=BattleStudyExpanded?88f:124f;
  var r=new Rect(Mathf.Round(StudyPortraitCenter(unit)-width*.5f),BattleStudyExpanded?396:584,width,height);
  var original=GUI.color;
  bool hovered=GUI.enabled&&!battleMenu&&r.Contains(pointer);
  bool pressed=hovered&&ready&&Input.GetMouseButton(0);
  bool takingTurn=(fxAction??session.action)?.actor==unit.unit_id&&!enemyStrike;
  if(pressed)GUI.color=original*new Color(.80f,.88f,.98f);
  Fill(new Rect(r.x+2,r.y+4,r.width,r.height),new Color(.02f,.05f,.10f,.32f));
  Slice(r,"common_iframe_bg");
  var inner=new Rect(r.x+3,r.y+3,r.width-6,r.height-6);
  var pic=ActorTexture(unit);int idx=IdentityIndex(unit.definition_id);
  var portrait=MemberFace(idx);
  if(portrait)UiTexture(inner,portrait,ScaleMode.ScaleAndCrop,true,0,Color.white,0,5);
  else if(pic&&idx<faceCrops.Length)UiTextureUV(inner,pic,faceCrops[idx]);
  GUI.color=original;
  // Bottom scrim keeps the caption readable over bright portraits.
  Fill(new Rect(inner.x,inner.yMax-18,inner.width,18),new Color(.02f,.06f,.12f,.50f));
  if(hovered){
   var edge=pressed?new Color(.85f,.65f,.28f,.95f):new Color(1,.88f,.58f,.9f);
   edge*=original;
   Fill(new Rect(r.x+1,r.y+1,r.width-2,2),edge);
   Fill(new Rect(r.x+1,r.yMax-3,r.width-2,2),edge);
   Fill(new Rect(r.x+1,r.y+3,2,r.height-6),edge);
   Fill(new Rect(r.xMax-3,r.y+3,2,r.height-6),edge);
  }
  if(unit.hp<=0){Fill(r,new Color(.06f,.07f,.12f,.72f));Type(r,"倒下",17,Color.white);}
  if(fxBefore==null&&unit.hp>0&&IsMarkedBattleTarget(frame,unit)){
   var mark=new Rect(r.x+3,r.y+4,Mathf.Min(56,r.width-6),20);
   Fill(mark,new Color(.62f,.16f,.13f,.96f));Type(mark,"点名",13,Color.white);
  }
  // JP order under the card: green HP first, then the cyan burst gauge. The bars are
  // 13px tall so the 3px slice inset still leaves a readable core.
  PortraitGauge(new Rect(r.x,r.yMax+3,r.width,13),unit.hp/(float)Mathf.Max(1,unit.max_hp),"battle_gauge_bar_hp");
  PortraitGauge(new Rect(r.x,r.yMax+18,r.width,13),charge/10f,"battle_gauge_bar_energy");
  var cap=new Rect(r.x-7,r.yMax+34,r.width+14,17);
  Fill(cap,new Color(.03f,.08f,.14f,.72f));
  string state=active?"UB 发动":queued?"已预约":ready?"UB 就绪":takingTurn?"行动中":"";
  Type(cap,state.Length==0?CharacterTitle(unit):state+" · "+CharacterTitle(unit),10,ready?gold:state.Length==0?new Color(.90f,.95f,1):mint);
  MazeBattleStatus mazeStatus=null;
  session?.frame?.labyrinth_status?.TryGetValue(unit.unit_id,out mazeStatus);
  if(mazeStatus!=null&&mazeStatus.spirit>0){
   var badge=new Rect(r.x+3,r.y+3,Mathf.Min(62,r.width-6),19);Fill(badge,new Color(.17f,.34f,.22f,.94f));
   Type(badge,"斗志 "+mazeStatus.spirit,12,Color.white);
  }
  if(r.Contains(pointer)&&!battleMenu){
   var tip=new Rect(Mathf.Clamp(r.center.x-126,12,936),r.y-(mazeStatus==null?62:85),252,mazeStatus==null?43:66);
   Fill(tip,new Color(.04f,.07f,.12f,.94f));
   Type(new Rect(tip.x+6,tip.y+2,tip.width-12,19),CharacterTitle(unit),15,Color.white);
   string burst=charge<10?"UB "+charge+"/10":charge==10?"UB 就绪":"UB 就绪 · 余 "+(charge-10);
   Type(new Rect(tip.x+6,tip.y+21,tip.width-12,20),"生命 "+unit.hp+"/"+unit.max_hp+" · "+burst,14,Color.white);
   if(mazeStatus!=null)Type(new Rect(tip.x+6,tip.y+43,tip.width-12,20),"斗志 "+mazeStatus.spirit+" · 增伤 "+mazeStatus.spirit*3+"%"+(mazeStatus.recovery_available?" · 守备恢复可用":""),12,Color.white);
  }
  string burstAction=HasOverlay||busy||session.selected?.flipped==true?"预约 UB":"释放 UB";
  if(ready&&UiButton(r,new GUIContent("",CharacterTitle(unit)+" · "+burstAction),GUIStyle.none))QueueUb(unit.unit_id);
 }
}
