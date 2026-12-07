using System;
using System.Collections;
using System.Linq;
using UnityEngine;
using Newtonsoft.Json;

public partial class Brigade {
 readonly Color ink=new Color(.045f,.085f,.13f,.94f),gold=new Color(.88f,.72f,.44f),mint=new Color(.43f,.89f,.80f),rose=new Color(1,.54f,.48f);
 Card dragging;Vector2 pressed,mouse;int shownTurn=-1;string shownBattle,shownAction,sourceIdFx,targetIdFx,caption;float dealt,fxStart;Frame fxBefore;
 Color accent;bool enemyStrike,miss;
 readonly System.Collections.Generic.Dictionary<(int,TextAnchor,bool),GUIStyle> typeStyles=new System.Collections.Generic.Dictionary<(int,TextAnchor,bool),GUIStyle>();
 float pausedPresentationTime;
 bool LearningPaused => workshopPaused||watchingBattle&&(replayPaused||!Application.isFocused)||
  !camp&&!desk&&(settingsHubOpen||settingsCredits||shortcutsOpen||battleMenu||artCredits||studyCardExpanded||!Application.isFocused||MobileReadingPaused);
 float Now {get{return Time.unscaledTime-pausedPresentationTime;}}
 void Fill(Rect r,Color color,[System.Runtime.CompilerServices.CallerFilePath]string file="",[System.Runtime.CompilerServices.CallerLineNumber]int line=0){
  Texture surface=Texture2D.whiteTexture;string text=null;
  if(!PageStudioEdit("fill","image",ref r,ref text,ref surface,null,file,line,out _))return;
  Color old=GUI.color;GUI.color=surface==Texture2D.whiteTexture?color:old;
  GUI.DrawTexture(r,surface);GUI.color=old;
 }
 void Panel(Rect r,Color edge){Fill(r,edge);Fill(new Rect(r.x+2,r.y+2,r.width-4,r.height-4),ink);}
 void Type(Rect r,string text,int size,Color color,TextAnchor anchor=TextAnchor.MiddleCenter,bool literal=false,bool rich=false,bool accentText=false,
    [System.Runtime.CompilerServices.CallerFilePath]string file="",[System.Runtime.CompilerServices.CallerLineNumber]int line=0){
  Texture surface=null;
  if(!PageStudioEdit("label","text",ref r,ref text,ref surface,null,file,line,out _))return;
  var matrix=GUI.matrix;
  float sx=matrix.MultiplyVector(Vector3.right).magnitude, sy=matrix.MultiplyVector(Vector3.up).magnitude;
  if(sx<=0||sy<=0)return;
  // Preserve the scroll view origin when drawing labels inside a records list.
  if(inRecordList||inRosterList||inFormationList)sx=sy=1;
  int pixelSize=Mathf.Max(1,Mathf.RoundToInt(size*sy));
  var key=(pixelSize,anchor,literal);
  if(!typeStyles.TryGetValue(key,out var style)){style=new GUIStyle(label){fontSize=pixelSize,richText=!literal&&label.richText,alignment=anchor,clipping=TextClipping.Clip};typeStyles[key]=style;}
  style.richText=rich||(!literal&&label.richText);style.normal.textColor=color;
  style.font=UiFontFor(text);style.fontStyle=!literal&&(accentText||size>=20)?FontStyle.Bold:FontStyle.Normal;
  GUI.matrix=matrix*Matrix4x4.Scale(new Vector3(1/sx,1/sy,1));
  var pixels=new Rect(Mathf.Round(r.x*sx),Mathf.Round(r.y*sy),Mathf.Round(r.xMax*sx)-Mathf.Round(r.x*sx),Mathf.Round(r.yMax*sy)-Mathf.Round(r.y*sy));
  if(!literal&&(accentText||size>=24)&&!string.IsNullOrEmpty(text)&&text.IndexOf('\n')<0){
   // A narrow final-pixel rim, never a scaled low-resolution text layer.
   style.normal.textColor=color.grayscale>.65f?new Color(.19f,.23f,.31f,color.a*.85f):new Color(1,.99f,.95f,color.a*.9f);
   float edge=Mathf.Clamp(Mathf.Round(sy*.65f),1,2);
   GUI.Label(new Rect(pixels.x-edge,pixels.y,pixels.width,pixels.height),text,style);
   GUI.Label(new Rect(pixels.x+edge,pixels.y,pixels.width,pixels.height),text,style);
   GUI.Label(new Rect(pixels.x,pixels.y-edge,pixels.width,pixels.height),text,style);
   GUI.Label(new Rect(pixels.x,pixels.y+edge,pixels.width,pixels.height),text,style);
   style.normal.textColor=color;
  }
  GUI.Label(pixels,text,style);
  GUI.matrix=matrix;
 }
 void Stroke(Vector2 a,Vector2 b,float w,Color color){
  Matrix4x4 save=GUI.matrix;Vector2 d=b-a;
  GUI.matrix=save*Matrix4x4.TRS(new Vector3(a.x,a.y,0),Quaternion.Euler(0,0,Mathf.Atan2(d.y,d.x)*Mathf.Rad2Deg),Vector3.one);
  Fill(new Rect(0,-w/2,d.magnitude,w),color);GUI.matrix=save;
 }
 bool Command(Rect r,string text){
  var enabled=GUI.enabled;bool available=enabled&&!busy;GUI.enabled=available;
  bool hovered=available&&r.Contains(Event.current.mousePosition);
  bool pressed=hovered&&Input.GetMouseButton(0);
  Panel(r,available?(hovered?mint:gold):new Color(.38f,.46f,.53f));
  if(pressed)Fill(new Rect(r.x+2,r.y+2,Mathf.Max(0,r.width-4),Mathf.Max(0,r.height-4)),new Color(.025f,.05f,.085f,.98f));
  Type(r,text,18,available?Color.white:new Color(.70f,.76f,.81f));
  bool clicked=UiButton(r,GUIContent.none,GUIStyle.none);GUI.enabled=enabled;return clicked&&enabled&&!busy;
 }

 IEnumerator AnimateAction(Frame before,Frame after,Cmd cmd){
  if(battleSyncRequested)yield break;
  if(Volley&&cmd.animationAction!=null&&after.enemy_sequence?.Length>0&&after.enemy_sequence[0].units_before!=null){
   var middle=JsonConvert.DeserializeObject<Frame>(JsonConvert.SerializeObject(after));
   middle.enemy_sequence=null;middle.units=after.enemy_sequence[0].units_before;middle.outcome="ONGOING";
   yield return AnimateAction(before,middle,cmd);
   yield return AnimateAction(middle,after,new Cmd{op="recover"});yield break;
  }
  if(Volley&&cmd.animationAction==null&&cmd.op!="rate"&&after.enemy_sequence!=null&&after.enemy_sequence.Length>0){
   var basis=before;
   for(int i=0;i<after.enemy_sequence.Length;i++){
    var step=after.enemy_sequence[i];
    var next=JsonConvert.DeserializeObject<Frame>(JsonConvert.SerializeObject(i==after.enemy_sequence.Length-1?after:basis));
    next.units=i==after.enemy_sequence.Length-1?after.units:step.units;next.enemy_sequence=null;
    var start=JsonConvert.DeserializeObject<Frame>(JsonConvert.SerializeObject(basis));
    start.intent=new Intent{actor_id=step.actor_id,target_ids=step.target_ids,label=step.label};
    yield return AnimateAction(start,next,cmd);basis=next;
   }
   yield break;
  }
  enemyStrike=cmd.animationAction==null&&cmd.op!="rate";miss=!Volley&&!enemyStrike&&cmd.rating==1;fxBefore=before;
  var allies=before.units.Where(u=>u.side=="PLAYER"&&u.hp>0).ToArray();
  var enemy=before.units.Where(u=>u.side=="ENEMY"&&u.hp>0).OrderBy(u=>u.slot).FirstOrDefault()
      ??before.units.First(u=>u.side=="ENEMY");
  if(enemyStrike&&!string.IsNullOrEmpty(before.intent?.actor_id))enemy=before.units.FirstOrDefault(u=>u.unit_id==before.intent.actor_id&&u.hp>0)??enemy;
  sourceIdFx=enemyStrike?enemy.unit_id:cmd.animationAction?.actor??allies.First().unit_id;
  targetIdFx=enemyStrike?before.intent?.target_ids?.FirstOrDefault():Volley?cmd.animationAction?.target??enemy.unit_id:cmd.target;
  var effect=picked?.action;
  accent=enemyStrike?rose:miss?Color.gray:effect=="heal"?mint:effect=="shield"?new Color(.55f,.79f,1):gold;
  caption=enemyStrike?"敌方行动  ·  "+before.intent?.label:miss?"忘记  ·  消耗 1 点费用":effect=="heal"?"词术  ·  治疗":effect=="shield"?"词术  ·  守护":"词术  ·  斩击";
  if(cmd.animationAction!=null){var a=cmd.animationAction;accent=a.kind=="ub"?mint:gold;caption=(a.kind=="ub"?"UNION BURST":a.skill_name??"普通攻击")+" · 复习 "+a.ratings.Length+"/"+a.Required+" · 力度 "+new[]{70,110,120,130,140}[a.power??a.correct]+"%";}
  if(!enemyStrike&&(before.intents??Array.Empty<Intent>()).Any(intent=>!string.IsNullOrEmpty(intent.actor_id)&&after.units.Any(u=>u.unit_id==intent.actor_id&&u.hp==0)&&before.units.Any(u=>u.unit_id==intent.actor_id&&u.hp>0)))caption+=" · 阻止敌方行动";
  if(!Volley){fxAfter=after;fxStart=Now;yield return new WaitForSecondsRealtime((miss?.48f:.88f)*BattleTiming.Speed);fxBefore=null;fxAfter=null;}
  else yield return PlayBattlePresentation(before,after,cmd);
 }
 void Fighters(Frame f){
  float t=Mathf.Clamp01((Now-fxStart)/Mathf.Max(.01f,.88f*BattleTiming.Speed));bool impact=fxBefore!=null&&!miss&&t>.32f;
  foreach(var u in f.units.OrderBy(u=>Foot(u).y)){
   var foot=Foot(u);var old=fxBefore?.units.FirstOrDefault(v=>v.unit_id==u.unit_id);
   bool hit=impact&&old!=null&&(u.hp<old.hp||u.shield<old.shield);
   var aim=f.units.FirstOrDefault(v=>v.unit_id==targetIdFx);
   if(fxBefore!=null&&!miss&&u.unit_id==sourceIdFx&&aim!=null){
    float lunge=Mathf.Sin(Mathf.PI*Mathf.Clamp01(t/.72f));foot.x+=Mathf.Clamp(Foot(aim).x-foot.x,-420,420)*lunge*.65f;foot.y-=18*lunge;
   }
   if(hit)foot.x+=Mathf.Sin(t*48)*12*(1-t);
   bool isEnemy=u.side=="ENEMY";float size=isEnemy?274:235;
   int k=IdentityIndex(u.definition_id);
   var tex=isEnemy?(u.definition_id.EndsWith("002")?boss:foe):heroes[k];
   Fill(new Rect(foot.x-53,foot.y-4,106,6),new Color(0,0,0,.45f));
   var tint=GUI.color;GUI.color=u.hp==0?Color.gray:hit?Color.Lerp(Color.white,rose,Mathf.PingPong(t*8,1)):Color.white;
   if(tex)UiTexture(new Rect(foot.x-size*.5f,foot.y-size+3*Mathf.Sin(Now*2+u.slot),size,size),tex,ScaleMode.ScaleToFit);GUI.color=tint;
   int hp=old!=null&&t<.32f?old.hp:u.hp;
   var plate=new Rect(foot.x-78,foot.y+2,156,44);Fill(plate,ink);Type(new Rect(plate.x,plate.y,156,24),isEnemy?"敌方":CharacterTitle(u),16,gold);
   Fill(new Rect(plate.x+6,plate.y+28,144,10),Color.black);Fill(new Rect(plate.x+6,plate.y+28,144*hp/(float)Mathf.Max(1,u.max_hp),10),isEnemy?rose:mint);
   Type(new Rect(plate.x,plate.y+22,156,20),hp+"/"+u.max_hp+(u.shield>0?"   盾 "+u.shield:""),13,Color.white);
   if(Volley&&!isEnemy){int charge=session.charge!=null&&session.charge.ContainsKey(u.unit_id)?session.charge[u.unit_id]:0;bool active=session.action?.actor==u.unit_id;
    Fill(new Rect(plate.x,plate.yMax+2,156,22),active?new Color(.17f,.36f,.40f,.96f):ink);Type(new Rect(plate.x,plate.yMax+2,156,22),(active?"行动中  ·  ":"")+"UB "+charge+"/10",13,charge>=10?gold:mint);
   }
   if(impact&&old!=null){int delta=u.hp-old.hp,shield=u.shield-old.shield;string n=delta!=0?(delta>0?"+":"")+delta:shield!=0?"盾 "+(shield>0?"+":"")+shield:"";
    Type(new Rect(foot.x-85,foot.y-180-t*55,170,50),n,34,hit?rose:accent);
   }
   if(impact&&u.unit_id==targetIdFx&&t<.73f){var center=foot+new Vector2(0,-98);for(int j=0;j<8;j++){float a=j*Mathf.PI/4;Vector2 dir=new Vector2(Mathf.Cos(a),Mathf.Sin(a));Stroke(center+dir*(12+t*25),center+dir*(38+t*56),3,accent);}}
  }
 }
 IEnumerator CommitDrag(Card card,int rating){
  ratingGestureInFlight=rating!=0;
  try{
   picked=card;yield return Perform("front",null,0);
   if(notice==""&&selected?.token==card.token&&rating!=0)yield return Perform("back",null,rating);
  }finally{ratingGestureInFlight=false;}
 }
 string hoveredCardToken;
 void DrawHandCard(int i,int count,bool raised){
  var card=session.hand[i];if(dragging==card)return;
  var r=HandRect(i,count);
  bool reading=loadingCardFront&&picked?.token==card.token;
  float deal=Mathf.Clamp01((Now-dealt-i*.055f)/.28f);
  r.y+=(1-deal)*16-(reading?14:raised?18:0);
  // Only the raised card carries the rich front; a flat fan card must stay a short label,
  // otherwise the sentence wraps past the 88px rim and paints over its neighbours.
  CardFace(r,card.Face,FanAngle(i,count),raised||reading,true,(raised||reading)?card.front_rich:null);
 }
 void Hand(){
  if(fenceArmed)ProbeRapidCardInput();
  var hand=session.hand;var e=Event.current;mouse=e.mousePosition;
  int hovered=-1;
  if(!busy&&dragging==null){
   // Keep the raised card hittable, including its newly exposed upper edge.
   int previous=Array.FindIndex(hand,c=>c.token==hoveredCardToken);
   if(previous>=0){var lifted=HandRect(previous,hand.Length);lifted.y-=18;
    if(FanContains(mouse,lifted,FanAngle(previous,hand.Length)))hovered=previous;
   }
   if(hovered<0)for(int i=hand.Length-1;i>=0;i--)
    if(FanContains(mouse,HandRect(i,hand.Length),FanAngle(i,hand.Length))){hovered=i;break;}
  }
  hoveredCardToken=hovered>=0?hand[hovered].token:null;
  int top=hovered;
  if(loadingCardFront)top=Array.FindIndex(hand,c=>c.token==picked?.token);
  for(int i=0;i<hand.Length;i++)if(i!=top)DrawHandCard(i,hand.Length,false);
  if(top>=0)DrawHandCard(top,hand.Length,top==hovered);
  if(!busy&&e.type==EventType.MouseDown&&e.button==0&&hovered>=0){dragging=hand[hovered];pressed=mouse;GUIUtility.hotControl=4781;e.Use();}
  if(dragging==null)return;
  float dy=mouse.y-pressed.y;int rating=Mathf.Abs(dy)>40&&Mathf.Abs(dy)>Mathf.Abs(mouse.x-pressed.x)?(dy<0?3:1):0;
  CardFace(new Rect(Mathf.Clamp(mouse.x-56,0,1088),Mathf.Clamp(mouse.y-65,8,666),112,134),dragging.Face,0,true,true,null);
  Type(new Rect(mouse.x-135,mouse.y-138,270,42),rating==3?"松手 · 良好":rating==1?"松手 · 忘记":"↑ 良好     ↓ 忘记",20,rating==1?rose:mint);
  if(e.type==EventType.MouseUp){var card=dragging;dragging=null;GUIUtility.hotControl=0;e.Use();if(rating!=0||(mouse-pressed).magnitude<18)StartCoroutine(CommitDrag(card,rating));}
 }
 bool battleStudyOpen;
 Intent[] BattleIntents(Frame frame)=>frame?.intents??(frame?.intent==null?Array.Empty<Intent>():new[]{frame.intent});
 bool IsMarkedBattleTarget(Frame frame,Unit unit){
  return BattleIntents(frame).Any(intent=>!intent.IsArea&&intent.target_ids?.Length==1&&intent.target_ids[0]==unit.unit_id);
 }
 bool BattleStudyExpanded => false;
 void DrawArena(){
  var f=studioVisibleFrame??fxAfter??session.frame;var e=Event.current;
  if(shownBattle!=session.id)battleStudyOpen=false;
  if(shownBattle!=session.id||shownTurn!=f.turn||shownAction!=session.action?.id){shownTurn=f.turn;shownBattle=session.id;shownAction=session.action?.id;dealt=Now;}
  bool showCinemaResult=studioSummary!=null&&studioSummary.Count>0&&studioSummaryUntil>=Now;
  if(f.outcome!="ONGOING"&&fxBefore==null&&!shattering&&studioPlaying==null&&!showCinemaResult){DrawFinalParty(f);return;}
  if(StudioHideStudy&&presentationMotion!="none"&&presentationMotion!="reduced"){
   var track=studioPlaying;
   float opacity=UbPresentationOpacity(track.scene,studioTick);
   var handoff=Volley?ActiveFieldHandoff(track.scene,studioTick):null;
   RestartFieldGuard(track);
   if(opacity>0){
    if(opacity<1){
     // Preserve the live arena during entry and exit blends; avoid drawing the cinematic twice.
     if(handoff!=null)fieldHandoffHiddenActor=track.actor;
     studioPlaying=null;
     try{BattleChrome(fxBefore??f);DrawTemplateBattleStage(f);}
     finally{studioPlaying=track;fieldHandoffHiddenActor=null;}
    }
    var screenMatrix=GUI.matrix;
    float center=(800-UbHeight)/2;
    try{
     GUI.matrix=screenMatrix*Matrix4x4.Translate(new Vector3(0,center,0));
     DrawUbSequence(track.scene,studioTick,track.stage_frame??f,track.actor,track.target,
      track.bundle,false,opacity,StudioShowHits&&Now<=studioFeedbackUntil?studioHitText:null,
      new Rect(0,-center,UbWidth,800),handoff,center);
    }finally{GUI.matrix=screenMatrix;}
    return;
   }
  }
  BattleChrome(fxBefore??f);
  DrawTemplateBattleStage(f);
  if(f.outcome!="ONGOING")StudyBackdrop(new Rect(0,528,1200,272));
  if(f.outcome=="ONGOING"||studioPlaying!=null||showCinemaResult){if(!StudioHideStudy&&f.outcome=="ONGOING")DrawBattleStudySidebar(f);return;}
  if(!BattleStudyExpanded&&f.outcome=="ONGOING"){
   var a=fxAction??session.action;
   string who=a==null?"当前队伍":CharacterTitle(f.units.First(u=>u.unit_id==a.actor));
   string state=fxBefore!=null?caption:notice!=""?notice:busy?"正在核对行动…":who+(a?.kind=="ub"?" · 完成四张词卡后释放 UB":" · 完成四张词卡后行动");
   StudyPlate(new Rect(280,535,640,40),mint);
   Type(new Rect(290,539,620,32),state,19,Color.white);
   if(!busy&&fxBefore==null&&HudButton(new Rect(960,660,220,66),selected?.request!=null?"继续当前词卡":"开始学习  "+(a?.ratings?.Length??0)+" / 4"))battleStudyOpen=true;
   return;
  }
  if(BattleStudyExpanded&&HudButton(new Rect(20,547,180,36),"收起学习区",!busy)){battleStudyOpen=false;dragging=null;}
  DrawReviewUndo();
  string prompt=fxBefore!=null?caption:notice!=""?notice:answer!=""?"核对词卡背面":loadingCardFront?"正在读取词卡…":busy?(lastCardGrace?"四张已完成 · 正在出手":"正在结算…"):selected?.request!=null?"上滑良好，下滑忘记":"按住词卡上滑良好、下滑忘记，也可以点选";
  // The final-party panel owns settlement status; a battle hint here is clipped by it.
  if((!HasOverlay||shattering)&&(f.outcome=="ONGOING"||fxBefore!=null||notice!="")){
   var promptRect=new Rect(420,546,360,Mathf.Max(28,BattleTextHeight(prompt,336,15)));
   StudyPlate(promptRect,fxBefore!=null?accent:mint);
   Type(new Rect(promptRect.x+14,promptRect.y+4,332,promptRect.height-8),prompt,15,fxBefore!=null?accent:Color.white);
   // 结算/演出期间的手动跳过：立即推进到下一步，不必等演出走完。
   if(busy||fxBefore!=null){
    var skip=new Rect(promptRect.xMax+8,promptRect.y,96,promptRect.height);
    bool hover=skip.Contains(Event.current.mousePosition);
    Fill(skip,hover?new Color(.28f,.46f,.72f,.95f):new Color(.12f,.20f,.38f,.92f));
    Fill(new Rect(skip.x,skip.y,skip.width,2),gold);
    Type(skip,"跳过 ›",15,Color.white);
    if(UiButton(skip,GUIContent.none,GUIStyle.none))SkipSettlementNow();
   }
  }
  DrawUbCardLayer();
  if(Volley){var a=fxAction??session.action;if(a!=null){
   string who=CharacterTitle(f.units.First(u=>u.unit_id==a.actor));
   StudyPlate(new Rect(963,550,219,124),gold);Type(new Rect(965,552,215,27),who+" · "+(a.kind=="ub"?"UB":a.skill_name??"普通攻击"),20,gold);
   Type(new Rect(965,579,215,24),"已翻 "+a.ratings.Length+"/4 · 正确 "+a.correct,18,Color.white);
   Type(new Rect(965,602,215,24),"UB 蓄积 "+a.charge+" / 10",18,mint);
   if(fxBefore!=null)Type(new Rect(965,628,215,44),BattleTiming.Phase(FxTime,fxUB)+"\n归位后切换角色",18,mint);
   else if(a.kind=="ub")Type(new Rect(965,628,215,44),"基础伤害 200%\n四张后释放",18,mint);
   else if(a.can_ub)Type(new Rect(965,628,215,44),"点击队员头像释放 UB\n普通卡进度会保留",16,mint);
   else Type(new Rect(965,628,215,44),"完成四张词卡后行动",16,Color.white);
  }}else Type(new Rect(960,542,210,56),"费用  "+f.energy,30,mint);
  if(Volley && selected?.request!=null){
   var current=session.hand.FirstOrDefault(c=>c.token==selected.token);
   if(current!=null){
    var badge=new Rect(963,680,219,65);StudyPlate(badge,mint);
    Type(new Rect(965,682,214,26),current.deck??"当前牌组",14,Color.white);
    string status=string.IsNullOrEmpty(answer)?"上滑良好 · 下滑忘记":undoWindow?(selected.swipe==1?"忘记 · "+ShortcutText(8)+" 撤回":"良好 · "+ShortcutText(8)+" 撤回"):"正在提交评分";
    Type(new Rect(965,710,214,30),status,15,mint);
   }
  }
  if(!string.IsNullOrEmpty(session.ub_notice))Type(new Rect(962,714,222,76),session.ub_notice,14,rose);
  if(fxBefore!=null||shattering)return;
  if(f.outcome!="ONGOING"){DrawFinalParty(f);return;}
  if(session.pending?.request!=null||session.pending_end?.command_id!=null||session.pending_action?.command_id!=null){if(!busy&&Command(new Rect(460,640,280,60),"核对战况 · 继续行动"))Act("recover");return;}
  if(selected?.request!=null){var word=session.hand.FirstOrDefault(x=>x.token==selected.token)?.Face??"词卡";
   if(answer!=""){DrawCardBack();}
   else{var pad=DrawRaisedFront(word);if(!busy&&e.type==EventType.MouseDown&&pad.Contains(e.mousePosition)){origin=e.mousePosition.y;GUIUtility.hotControl=431;e.Use();}
    if(e.type==EventType.MouseUp&&GUIUtility.hotControl==431){GUIUtility.hotControl=0;float d=e.mousePosition.y-origin;if(Mathf.Abs(d)>32&&(selected.swipe==0||selected.swipe==(d<0?3:1)))Act("back",null,d<0?3:1);e.Use();}
    if(selected.swipe!=1&&Command(new Rect(24,734,103,36),"↑ 良好"))Act("back",null,3);if(selected.swipe!=3&&Command(new Rect(133,734,103,36),"↓ 忘记"))Act("back",null,1);}
  }else{Hand();if(!Volley&&Command(new Rect(968,660,190,62),"结束回合"))Act("end");if(session.hand.Length==0){Type(new Rect(90,535,810,75),session.draw_issue??"等待可用词卡",18,Color.white);if(Command(new Rect(360,650,300,60),"检查新到期词卡"))Act("refreshEmpty");}}
  if(notice!=""&&!busy&&Command(new Rect(968,730,190,45),"刷新战况"))Act("status");
 }
 string reportBattle;
 string studyReceiptBattle;
 Newtonsoft.Json.Linq.JToken studyReceiptScope;
 Newtonsoft.Json.Linq.JArray studyReceiptRows;
 Newtonsoft.Json.Linq.JArray studyReceiptActions;
 Newtonsoft.Json.Linq.JToken studyReceiptCard;
 bool studyReceiptForgotten,studyReceiptShowActions,studyReceiptDemo;
 string StudyActionUnit(string id){
  var unit=session?.frame?.units?.FirstOrDefault(row=>row.unit_id==id);
  if(unit==null)return "战场单位";
  return unit.side=="ENEMY"?BattleMonster(unit)?.name??stages?.FirstOrDefault(row=>row.stage_id==ActiveStageId)?.enemy??"敌方":CharacterTitle(unit);
 }
 Vector2 studyReceiptScroll;
 IEnumerator OpenBattleStudyReceipt(){
  if(busy)yield break;
  busy=true;notice="";
  var id=session.id;var query=Op("historyDetail");query["id"]=id;
  yield return Fetch("studyAdventure",query,j=>{
   studyReceiptRows=j["log"] as Newtonsoft.Json.Linq.JArray;
   studyReceiptActions=j["study_actions"] as Newtonsoft.Json.Linq.JArray;
   studyReceiptScope=j["scope"];
   studyReceiptDemo=(bool?)j["demo"]==true;
   if(studyReceiptRows!=null){studyReceiptBattle=id;studyReceiptScroll=Vector2.zero;studyReceiptForgotten=studyReceiptShowActions=false;studyReceiptCard=null;}
  });
  busy=false;
 }
 bool DrawBattleStudyReceipt(){
  if(studyReceiptBattle==null||studyReceiptBattle!=session?.id)return false;
  var e=Event.current;
  if(e.type==EventType.KeyDown&&BackShortcut(e)){
   if(studyReceiptCard!=null){studyReceiptCard=null;CloseHistoryMedia();}else studyReceiptBattle=null;
   e.Use();return true;
  }
  Fill(new Rect(0,0,1200,800),new Color(.02f,.03f,.06f,.74f));
  HudPlate(new Rect(230,93,740,611),gold);
  Type(new Rect(254,112,692,50),"本场学习记录 · "+studyReceiptRows.Count+" 次有效评分",26,navy);
  Type(new Rect(257,158,686,36),studyReceiptDemo?"旅团示例牌组 · 评分记录在本次试玩":"评分已按本场学习回执汇入研习记录",17,navy);
  bool outer=GUI.enabled;
  GUI.enabled=outer&&studyReceiptCard==null;
  if(ResultButton(new Rect(265,198,201,36),studyReceiptForgotten?"显示全部词卡":"只看忘记",studyReceiptForgotten)){
   studyReceiptForgotten=!studyReceiptForgotten;studyReceiptShowActions=false;studyReceiptScroll=Vector2.zero;
  }
  if(ResultButton(new Rect(724,198,209,36),studyReceiptShowActions?"查看评分":"查看行动明细",studyReceiptShowActions)){
   studyReceiptShowActions=!studyReceiptShowActions;studyReceiptScroll=Vector2.zero;
  }
  var rows=(studyReceiptShowActions?studyReceiptActions:studyReceiptRows)?.Where(row=>
   studyReceiptShowActions||!studyReceiptForgotten||(int?)row["rating"]==1).ToArray()??Array.Empty<Newtonsoft.Json.Linq.JToken>();
  int line=studyReceiptShowActions?110:42;
  studyReceiptScroll=GUI.BeginScrollView(new Rect(260,243,680,355),studyReceiptScroll,new Rect(0,0,652,Mathf.Max(354,rows.Length*line)));
  inRecordList=true;
  if(rows.Length==0)Type(new Rect(12,12,620,44),studyReceiptShowActions?"本场暂无可用行动明细":"没有符合条件的评分",18,sky);
  for(int i=0;i<rows.Length;i++){
   var row=rows[i];float y=i*line;
   if(i%2==0)Fill(new Rect(0,y,652,line-3),new Color(.91f,.95f,.99f));
   if(studyReceiptShowActions){
    Type(new Rect(12,y,626,32),"第 "+row["turn"]+" 回合 · "+StudyActionUnit((string)row["actor"])+" · "+row["skill"],18,navy,TextAnchor.MiddleLeft);
    Type(new Rect(12,y+31,626,26),row["good"]+" 良好 / "+row["forgotten"]+" 忘记",16,sky,TextAnchor.MiddleLeft);
    string results=string.Join(" · ",row["results"].Select(effect=>
     StudyActionUnit((string)effect["target"])+((string)effect["kind"]=="damage"?" 失去生命 ":
      (string)effect["kind"]=="heal"?" 恢复生命 ":" 获得护盾 ")+effect["amount"]+
      ((int?)effect["absorbed"]>0?"（护盾承伤 "+effect["absorbed"]+"）":"")));
    Type(new Rect(12,y+58,626,46),results==""?"本次没有生命或护盾变化":results,16,navy,TextAnchor.UpperLeft);
   }else{
    Type(new Rect(12,y,151,39),"第 "+(row["before"]?["turn"]?.ToString()??"—")+" 回合",16,sky,TextAnchor.MiddleLeft);
    Type(new Rect(168,y,315,39),row["card"]?["summary"]?.ToString()??"词面未记录",18,navy,TextAnchor.MiddleLeft);
    Type(new Rect(489,y,146,39),JournalRating((int?)row["rating"])+" · 回顾 ›",16,sky);
    if(UiButton(new Rect(0,y,652,39),new GUIContent("","查看词卡正反面"),GUIStyle.none)){
     studyReceiptCard=row;OpenHistoryMedia(row["card"]?["id"],studyReceiptScope);
    }
   }
  }
  inRecordList=false;GUI.EndScrollView();
  if(ResultButton(new Rect(470,617,260,53),"返回结算"))studyReceiptBattle=null;
  GUI.enabled=outer;
  if(studyReceiptCard!=null)DrawStudyRecordFaces(
   (string)(studyReceiptCard["card"]?["front_display"]??studyReceiptCard["card"]?["summary"]),
   (string)studyReceiptCard["back_display"],()=>studyReceiptCard=null);
  return true;
 }
 Vector2 damageReportScroll;
 bool ResultButton(Rect rect,string caption,bool primary=false){
  using(var studioGroup=UiGroup(rect,caption)){
   if(studioGroup!=null&&!studioGroup.visible)return false;
  bool enabled=GUI.enabled;GUI.enabled=enabled&&!busy;
  bool clicked=StageButton(rect,caption,primary);
  GUI.enabled=enabled;return clicked&&enabled&&!busy;
  }
 }
 string victoryBattle;float victoryAt;
 void OpenCombatReport(){damageReportScroll=Vector2.zero;reportBattle=session.id;}
 void DrawCombatReport(Frame frame){
  Fill(new Rect(0,0,1200,800),new Color(.02f,.03f,.06f,.74f));Sheet(new Rect(142,77,916,646),paper);
  var totals=session.battle_contributions;
  bool support=totals!=null;
  Type(new Rect(165,96,870,48),"战斗贡献",30,navy);
  string[] heads=support?new[]{"造成伤害","生命损失","有效治疗","施加护盾","护盾承伤","破层"}:new[]{"造成伤害","生命损失"};
  float width=626f/heads.Length;
  for(int i=0;i<heads.Length;i++)Type(new Rect(390+i*width,150,width,40),heads[i],17,sky);
  var reported=frame.units.Where(u=>session.final_damage.ContainsKey(u.unit_id)).OrderBy(u=>u.side=="ENEMY"?1:0).ToArray();
  CombatContribution companion=null;
  if(support)totals.TryGetValue("companion.yandeng",out companion);
  int rowCount=reported.Length+(companion==null?0:1);
  damageReportScroll=GUI.BeginScrollView(new Rect(164,194,872,370),damageReportScroll,new Rect(0,0,850,Mathf.Max(366,rowCount*62)));
  inRecordList=true;
  int enemyIndex=Array.FindIndex(reported,unit=>unit.side=="ENEMY");
  int companionIndex=companion==null?-1:enemyIndex<0?reported.Length:enemyIndex;
  for(int i=0;i<rowCount;i++){
   bool offField=i==companionIndex;
   var unit=offField?null:reported[companionIndex>=0&&i>companionIndex?i-1:i];
   var values=offField?Array.Empty<int>():session.final_damage[unit.unit_id];
   CombatContribution row=offField?companion:null;
   if(support&&!offField)totals.TryGetValue(unit.unit_id,out row);
   int[] columns={values.ElementAtOrDefault(0),values.ElementAtOrDefault(1),row?.healing??0,row?.shielding??0,row?.absorbed??0,row?.fractures??0};
   float y=i*62;Fill(new Rect(0,y,850,58),i%2==0?new Color(.91f,.95f,.99f):new Color(.98f,.98f,.96f));
   Type(new Rect(12,y,207,28),offField?"砚灯":CharacterTitle(unit),18,navy,TextAnchor.MiddleLeft);
   string detail=offField?"协战 · 纸灯护符":
    (unit.side=="ENEMY"?"敌方":"我方 · 第 "+(BattleSlot(unit)+1)+" 位")+"  HP "+unit.hp+"/"+unit.max_hp;
   Type(new Rect(12,y+26,207,25),detail,13,sky,TextAnchor.MiddleLeft);
   for(int col=0;col<heads.Length;col++)
    Type(new Rect(226+col*width,y,width,55),columns[col]==0?"—":columns[col].ToString("N0"),19,columns[col]==0?sky:navy);
  }
  inRecordList=false;GUI.EndScrollView();
  if(support)Type(new Rect(170,575,860,38),"施加护盾记给施放者，实际挡下的伤害记在受保护者的「护盾承伤」。",17,sky);
  if(ResultButton(new Rect(450,631,300,54),"关闭报告"))reportBattle=null;
 }
 void DrawFinalParty(Frame f){
  if(DrawBattleStudyReceipt())return;
  if(victoryBattle!=session.id){victoryBattle=session.id;victoryAt=Now;}
  float celebration=presentationMotion=="none"||presentationMotion=="reduced"?5:Now-victoryAt;
  if(reportBattle==session.id&&session.final_damage!=null){
   DrawCombatReport(f);
   return;
  }
  bool dawnResult=!string.IsNullOrEmpty(session.labyrinth);
  if(f.outcome=="WIN"&&session.settlement?.decision!=null&&!dawnResult){DrawRewardReceipt();return;}
  var scene=GUI.matrix;float zoom=1+.12f*Mathf.SmoothStep(0,1,celebration/1.2f);
  GUI.matrix=scene*Matrix4x4.Translate(new Vector3(600,400,0))*Matrix4x4.Scale(new Vector3(zoom,zoom,1))*Matrix4x4.Translate(new Vector3(-600,-400,0));
  DrawStageView(new Rect(0,0,1200,800),ActiveStageId);GUI.matrix=scene;
  Fill(new Rect(0,0,1200,800),new Color(.06f,.14f,.27f,.30f));
  var allies=f.units.Where(u=>u.side!="ENEMY").OrderBy(u=>BattleSlot(u)).ToArray();
  string ending=f.outcome=="WIN"?"WIN!":f.outcome=="LOSS"?"队伍无法继续":f.outcome=="DRAW"?"达到回合上限":"已结束本场";
  Type(new Rect(150,30,900,108),ending,52,f.outcome=="WIN"?gold:Color.white);
  Type(new Rect(150,205,900,38),ActiveStageLabel()+" · 生还 "+allies.Count(u=>u.hp>0)+" / "+allies.Length,23,Color.white);
  // D05：三星评价与伤害合计，全部由真实 frame / final_damage 判定，不编造数值。
  if(f.outcome=="WIN"){
   bool allAlive=allies.All(u=>u.hp>0);
   int stars=1+(allAlive?1:0)+(f.turn<=10?1:0);
   Type(new Rect(350,135,500,60),new string('★',stars)+new string('☆',3-stars),42,gold,TextAnchor.MiddleCenter);
   string summary="评价依据：通关 · 全员生还 · 10 回合内";
   if(session.final_damage!=null){
    int total=f.units.Where(u=>u.side!="ENEMY"&&session.final_damage.ContainsKey(u.unit_id)).Sum(u=>session.final_damage[u.unit_id].Length>0?session.final_damage[u.unit_id][0]:0);
    summary+="　｜　造成伤害 "+total.ToString("N0");
   }
   Type(new Rect(220,237,760,26),summary,16,Color.white);
  }
  for(int i=0;i<allies.Length;i++){
   Unit u=allies[i];float x=600+(i-(allies.Length-1)/2f)*207;
   var rig=Rig(u);if(rig!=null){
    float arrival=Mathf.Clamp01((celebration-i*.13f)/.85f);string state=u.hp<=0?"death":arrival<1?"run":"idle";
    var clip=rig.lookup[state];float frame=u.hp<=0?clip.count-1:(Now*(state=="run"?24:12))%clip.count;
    if(u.hp>0&&arrival>=1&&rig.lookup.TryGetValue("ub",out var pose)){
     state="ub";float poseTime=Mathf.Clamp01((celebration-.85f-i*.13f)/.85f);
     frame=Mathf.Lerp(0,IdentityIndex(u.definition_id)==5?0:Mathf.Max(1,pose.peak*.32f),Mathf.SmoothStep(0,1,poseTime));
    }
    float px=Mathf.Lerp(-180-i*100,x,Mathf.SmoothStep(0,1,arrival));
    float hop=u.hp>0?Mathf.Sin(Mathf.Clamp01((celebration-1-i*.13f)/.6f)*Mathf.PI)*22:0;
    if(arrival>=1&&state=="ub"){
     var tex=rig.lookup[state].frames[Mathf.Clamp(Mathf.FloorToInt(frame),0,rig.lookup[state].count-1)];
     float comp=Screen.height/800f/(Screen.width/1200f),scale=Mathf.Min(210f/tex.height,180f/(tex.width*comp));
     float w=tex.width*scale*comp,h=tex.height*scale;bool flip=!rig.right;
     UiTextureUV(new Rect(x-w/2,470-hop-h,w,h),tex,new Rect(flip?1:0,0,flip?-1:1,1));
    }else DrawRigFrame(rig,state,frame,new Vector2(px,470-hop),210,true);
   }
   if(celebration<1.8f)continue;
   Sheet(new Rect(x-90,480,180,124),paper);
   Type(new Rect(x-84,486,168,39),CharacterTitle(u),21,navy);
   Meter(new Rect(x-72,536,144,10),u.hp/(float)Mathf.Max(1,u.max_hp),mint);
   // #98：结算卡补真实角色等级（从 roster 按 definition_id 映射，取不到则不显示，不编造）。
   var rv=Roster().FirstOrDefault(v=>IdentityIndex((string)v["character_id"])==IdentityIndex(u.definition_id));
   int lv=(int?)rv?["level"]??0;
   Type(new Rect(x-84,555,168,32),(lv>0?"Lv."+lv+"   ":"")+u.hp+" / "+u.max_hp,16,navy);
  }
  if(celebration<1.8f)return;
  if(notice!="")Type(new Rect(160,599,880,42),"结算未完成，请重试；战果与奖励回执会保留。",19,rose);
  else Type(new Rect(160,599,880,42),busy?"正在核对战果与奖励…":f.outcome=="WIN"?"下一步查看本场获得的奖励":"已提交的学习记录保留",19,Color.white);
  if(Volley&&ResultButton(new Rect(60,680,230,62),"战斗回放"))StartCoroutine(WatchLastBattle());
  if(session.final_damage!=null&&ResultButton(new Rect(314,680,230,62),"战斗贡献"))OpenCombatReport();
  if(ResultButton(new Rect(860,680,280,62),busy?"正在结算…":session.settlement?.decision!=null?
   (dawnResult?"查看远征战利品":"返回关卡"):notice!=""?"重试结算":"确认战果",true)){
   if(session.settlement?.decision!=null)LeaveResult();else Act("settle");
  }
 }

 bool CanAdvanceResult(){
  if(stages==null||session?.frame==null)return false;
  int index=Array.FindIndex(stages,stage=>stage.stage_id==ActiveStageId);
  return session.frame.outcome=="WIN"&&index>=0&&index+1<stages.Length&&stages[index+1].unlocked;
 }
 void LeaveResult(){OpenResultDestination(progressFrom==ActiveStageId&&CanAdvanceResult()?1:-1);}
 void OpenResultDestination(int direction){
  if(!string.IsNullOrEmpty(session?.labyrinth)){StartCoroutine(ReturnMazeResult());return;}
  int index=stages==null?-1:Array.FindIndex(stages,stage=>stage.stage_id==ActiveStageId);
  int target=direction==1&&CanAdvanceResult()?index+1:index;
  progressFrom=null;
  Visit("冒险");questPage=1;
  if(target>=0){mapRegion=target/5;chosenStage=target;if(direction>=0)OpenStageDetails(target);}
 }
 string CharacterTitle(Unit u){return u.side=="ENEMY"?BattleMonster(u)?.name??"敌方":Skins[IdentityIndex(u.definition_id)].name;}
}


