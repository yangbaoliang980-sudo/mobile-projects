using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Newtonsoft.Json;
using UnityEngine;

public partial class Brigade {
 bool qaDemoSource;
 IEnumerator RunNativePresentationQA(){
  if(Environment.GetEnvironmentVariable("YL_FORMATION_REFERENCE_QA")=="1"){yield return RunFormationReferenceQA();yield break;}
  if(Environment.GetEnvironmentVariable("YL_HUD_ART_QA")=="1"){yield return HudArtQA();yield break;}
  if(Environment.GetEnvironmentVariable("YL_RECOVERY_UI_QA")=="1"){yield return RecoveryUiQA();yield break;}
  if(Environment.GetEnvironmentVariable("YL_MENU_DRAG_QA")=="1"){yield return RunMenuDragQA();yield break;}
  if(Environment.GetEnvironmentVariable("YL_PORTRAIT_VITALS_QA")=="1"){yield return PortraitVitalsQA();yield break;}
  if(Environment.GetEnvironmentVariable("YL_PARTY_TIMING_QA")=="1"){yield return PartyTimingQA();yield break;}
  if(Environment.GetEnvironmentVariable("YL_REPLAY_EXIT_QA")=="1"){yield return ReplayExitQA();yield break;}
  if(Environment.GetEnvironmentVariable("YL_INPUT_FENCE_QA")=="1"){yield return InputFenceQA();yield break;}
  if(Environment.GetEnvironmentVariable("YL_QUERY_QA")=="1"){yield return RunQueryQA();yield break;}
  if(Environment.GetEnvironmentVariable("YL_CULTURE_QA")=="1"){yield return RunCultureQA();yield break;}
  if(Environment.GetEnvironmentVariable("YL_HOME_QA")=="1"){yield return RunHomeQA();yield break;}
  if(Environment.GetEnvironmentVariable("YL_STAGE_QA")=="1"){yield return RunStageQA();yield break;}
  if(Environment.GetEnvironmentVariable("YL_OVERLAY_QA")=="1"){yield return RunOverlayQA();yield break;}
  if(Environment.GetEnvironmentVariable("YL_BOSS_HUD_QA")=="1"){yield return RunBossHudQA();yield break;}
  // Refuse existing sessions and personal collections even if the opt-in is set.
  if(!qaDemoSource||session!=null){notice="QA requires a fresh demo save";yield break;}
  InitBattlePresentation();
  if(string.IsNullOrEmpty(qaCaptureDirectory)){notice="QA capture directory required";yield break;}
  Directory.CreateDirectory(qaCaptureDirectory);
  yield return Perform("start","MOCK_P07_STAGE_001",0);
  ScreenCapture.CaptureScreenshot(Path.Combine(qaCaptureDirectory,"dealt.png"));
  int reviews=0;
  while(notice==""&&session?.frame.outcome=="ONGOING"&&reviews<80){
   if(session.hand.Length==0){notice="QA missing cards";break;}
   picked=session.hand[0];yield return Perform("front",null,0);
   if(notice!="")break;
   yield return Perform("back",null,reviews<12?1:3);reviews++;
  }
  if(notice==""&&session?.frame.outcome=="WIN")yield return Perform("settle",null,0);
  ScreenCapture.CaptureScreenshot(Path.Combine(qaCaptureDirectory,"complete.png"));
  File.WriteAllText(Path.Combine(qaCaptureDirectory,"native-complete.json"),JsonConvert.SerializeObject(new{reviews,outcome=session?.frame.outcome,settlement=session?.settlement?.decision,error=notice}));
 }
 // 首领战战斗 HUD 专项：真实三阶段首领关才能显示 WAVE n/3。
 // 先打完 STAGE_001（首通后 STAGE_002 才解锁），再开首领战截图。
 IEnumerator RunBossHudQA(){
  // 会话由隔离 demo 存档预先准备（打完 STAGE_001 → 首通 → 开 STAGE_002 首领战），
  // 这里只负责把首领战 HUD 真实截图落盘，不再重复推进战斗。
  if(session==null||session.frame==null){notice="QA requires a prepared boss session";yield break;}
  // qaCaptureDirectory 在 InitBattlePresentation() 里才读取，所以必须先初始化再判空。
  InitBattlePresentation();
  if(string.IsNullOrEmpty(qaCaptureDirectory)){notice="QA capture directory required";yield break;}
  Directory.CreateDirectory(qaCaptureDirectory);camp=desk=false;
  yield return new WaitForSecondsRealtime(1.5f);
  ScreenCapture.CaptureScreenshot(Path.Combine(qaCaptureDirectory,"boss-hud-wave.png"));
  File.WriteAllText(Path.Combine(qaCaptureDirectory,"boss-hud-wave.json"),JsonConvert.SerializeObject(new{
   turn=session?.frame?.turn,wave=session?.frame?.wave,wave_total=session?.frame?.wave_total,
   stage=session?.admission?.stage_id,outcome=session?.frame?.outcome,notice}));
  yield return new WaitForSecondsRealtime(.3f);Application.Quit();
 }
 bool portraitVitalsQA;
 IEnumerator PortraitVitalsQA(){
  if(!qaDemoSource||session!=null){Application.Quit(5);yield break;}
  InitBattlePresentation();camp=desk=false;
  yield return Perform("start",PlazaStage,0);
  portraitVitalsQA=true;
  foreach(var size in new[]{new Vector2Int(1280,800),new Vector2Int(1024,768)}){
   Screen.SetResolution(size.x,size.y,false);yield return new WaitForSecondsRealtime(.5f);
   CapturePresentation(size.x,"hover");yield return new WaitForSecondsRealtime(.3f);
  }
  var front=session.frame.units.First(u=>u.side=="PLAYER"&&BattleSlot(u)==0);
  System.IO.File.WriteAllText(System.IO.Path.Combine(qaCaptureDirectory,"vitals.json"),JsonConvert.SerializeObject(new{front.unit_id,front.hp,front.max_hp,charge=session.charge[front.unit_id],notice}));
  portraitVitalsQA=false;yield return Perform("close",null,0);
  CapturePresentation(0,"home");yield return new WaitForSecondsRealtime(.3f);Application.Quit();
 }
 bool partyTimingActive;
 float partyTimingStart,partyTimingFeedback;
 IEnumerator PartyTimingQA(){
  if(!qaDemoSource||session!=null){Application.Quit(5);yield break;}
  InitBattlePresentation();
  var samples=new List<object>();
  for(int i=0;i<3;i++){
   partyTimingStart=Now;partyTimingFeedback=-1;partyTimingActive=true;
   Visit("角色");while(busy)yield return null;
   float ready=Now;
   if(notice!=""||Party().Length!=3){Application.Quit(6);yield break;}
   float enteredIn=ready-partyTimingStart;
   float? feedback=partyTimingFeedback<0?(float?)null:partyTimingFeedback-partyTimingStart;
   partyTimingActive=false;OpenMember(1);culturePage=2;
   yield return CultureCapture(i,"party");
   float homeStart=Now;
   Visit("主页");while(busy)yield return null;
   samples.Add(new{attempt=i,feedback,ready=enteredIn,home_ready=Now-homeStart});
   yield return new WaitForSecondsRealtime(.2f);
  }
  System.IO.File.WriteAllText(System.IO.Path.Combine(qaCaptureDirectory,"timings.json"),JsonConvert.SerializeObject(samples));
  CapturePresentation(0,"home-return");yield return new WaitForSecondsRealtime(.3f);Application.Quit();
 }
 IEnumerator ReplayExitQA(){
  if(!qaDemoSource||session!=null){Application.Quit(5);yield break;}
  InitBattlePresentation();camp=desk=false;yield return Perform("start",PlazaStage,0);
  for(int n=0;n<48&&notice==""&&session.frame.outcome=="ONGOING";n++){
   picked=session.hand[0];yield return Perform("front",null,0);
   if(notice=="")yield return Perform("back",null,3);
  }
  if(notice!=""||session.frame.outcome!="WIN"){Application.Quit(6);yield break;}
  yield return Perform("settle",null,0);int revision=session.frame.revision;
  StartCoroutine(WatchLastBattle());float deadline=Now+10;
  while((!watchingBattle||fxBefore==null||FxTime<.08f)&&Now<deadline)yield return null;
  if(!watchingBattle||fxBefore==null){Application.Quit(7);yield break;}
  float at=Now,phase=FxTime;stopReplay=true;
  while(watchingBattle&&Now<deadline)yield return null;
  float elapsed=Now-at;
  System.IO.File.WriteAllText(System.IO.Path.Combine(qaCaptureDirectory,"exit.json"),JsonConvert.SerializeObject(new{elapsed,phase,watchingBattle,busy,revision,after=session.frame.revision,notice}));
  CapturePresentation(0,"returned");yield return new WaitForSecondsRealtime(.3f);Application.Quit();
 }
 int fenceClicks,fenceRequests,fenceFrame;
 bool fenceArmed,fencePendingCaptured;
 float fenceStarted;
 IEnumerator InputFenceQA(){
  if(!qaDemoSource||session!=null){Application.Quit(5);yield break;}
  InitBattlePresentation();
  Debug.Log("FENCE_QA_CAPTURE="+qaCaptureDirectory);camp=desk=false;
  yield return Perform("start",PlazaStage,0);
  if(session?.hand?.Length!=4){Application.Quit(6);yield break;}
  fenceArmed=true;float until=Now+8;
  while(fenceClicks<2&&Now<until)yield return null;
  while(busy&&Now<until)yield return null;
  float frontReadySeconds=Now-fenceStarted;
  yield return new WaitForSecondsRealtime(3);
  CapturePresentation(0,"double-tap");
  System.IO.File.WriteAllText(System.IO.Path.Combine(qaCaptureDirectory,"double-tap.json"),JsonConvert.SerializeObject(new{fenceClicks,fenceRequests,fencePendingCaptured,frontReadySeconds,notice,selected=selected?.token,hand=session.hand.Length}));
  yield return Perform("back",null,3);
  System.IO.File.WriteAllText(System.IO.Path.Combine(qaCaptureDirectory,"after-rating.json"),JsonConvert.SerializeObject(new{notice,loadingCardFront,hand=session.hand.Length,ratings=session.action.ratings.Length}));
  CapturePresentation(1,"after-rating");
  yield return new WaitForSecondsRealtime(.3f);Application.Quit();
 }
 void ProbeRapidCardInput(){
  // Exercise the same input guard and selection coroutine as a released hand card,
  // on two separate paint frames while the native front is loading.
  if(!fenceArmed||fenceClicks>=2||Event.current.type!=EventType.Repaint||Time.frameCount==fenceFrame)return;
  fenceFrame=Time.frameCount;fenceClicks++;
  if(fenceClicks==2&&busy&&selected==null){fencePendingCaptured=true;CapturePresentation(0,"front-pending");}
  if(!busy&&selected==null){fenceRequests++;fenceStarted=Now;StartCoroutine(CommitDrag(session.hand[0],0));}
 }
 IEnumerator RunOverlayQA(){
  if(!qaDemoSource||session?.qa_fixture!="UB-overlay-isolated-v1"||session.action.ratings.Length!=0||session.hand.Length!=4||session.charge.Values.Sum()!=8){notice="Overlay QA requires the isolated initial fixture";yield break;}
  InitBattlePresentation();if(string.IsNullOrEmpty(qaCaptureDirectory))yield break;
  if(float.TryParse(Environment.GetEnvironmentVariable("YL_QA_MOTION_SCALE"),System.Globalization.NumberStyles.Float,System.Globalization.CultureInfo.InvariantCulture,out var qaScale))BattleTiming.Speed=Mathf.Clamp(qaScale,.15f,1.5f);
  Directory.CreateDirectory(qaCaptureDirectory);camp=desk=false;
  if(Environment.GetEnvironmentVariable("YL_IDENTITY_QA")=="1"){
   camp=desk=true;tab="队伍";yield return LoadDesk();rosterOpen=true;
   yield return new WaitForSecondsRealtime(.4f);CapturePresentation(0,"roster");yield return new WaitForSecondsRealtime(.2f);
   var team=Party();foreach(var m in team){featured=HeroIndex(m);rosterOpen=false;culturePage=0;
    yield return new WaitForSecondsRealtime(.2f);CapturePresentation(0,"portrait-"+featured);yield return new WaitForSecondsRealtime(.2f);}
   featured=HeroIndex(team[0]);culturePage=2;yield return new WaitForSecondsRealtime(.2f);CapturePresentation(0,"formation");yield return new WaitForSecondsRealtime(.2f);
   var ordered=session.frame.units.Where(u=>u.side=="PLAYER").OrderBy(u=>u.slot).ToArray();
   if(ordered.Length!=team.Length||team.Where((m,i)=>HeroIndex(m)!=IdentityIndex(ordered[i].definition_id)||ActorTexture(ordered[i])!=heroes[HeroIndex(m)]).Any()){notice="Formation identity mismatch";yield break;}
   File.WriteAllText(Path.Combine(qaCaptureDirectory,"identities.json"),JsonConvert.SerializeObject(ordered.Select((u,i)=>new{u.slot,u.unit_id,u.definition_id,name=CharacterTitle(u),member=team[i]["character_id"],texture=ActorTexture(u).name})));
   camp=desk=false;
  }
  if(Environment.GetEnvironmentVariable("YL_TRAY_GESTURE_QA")=="1"){
   yield return new WaitForSecondsRealtime(.6f);CapturePresentation(0,"hand-ready");
   File.WriteAllText(Path.Combine(qaCaptureDirectory,"input-ready.txt"),"two gestures");
   float timeout=Now+160;
   while((session.action.ratings.Length<2||busy)&&Now<timeout)yield return null;
   File.WriteAllText(Path.Combine(qaCaptureDirectory,"grades.json"),JsonConvert.SerializeObject(session.action.ratings));
   Application.Quit(session.action.ratings.Length==2?0:3);yield break;
  }
  int reviews=0;bool inserted=false,restored=false;string originalAction=null;string[] originalCards=null;
  yield return new WaitForSecondsRealtime(1);CapturePresentation(0,"dealt");
  while(notice==""&&session.frame.outcome=="ONGOING"&&reviews<80){
   if(!inserted&&session.action.kind=="normal"&&session.action.ratings.Length==2&&session.action.charge>=10){
    originalAction=session.action.id;originalCards=session.hand.Select(c=>c.token).ToArray();
    CapturePresentation(0,"ready-mid-action");yield return new WaitForSecondsRealtime(.5f);
    if(Environment.GetEnvironmentVariable("YL_HUD_INPUT_QA")=="1"){
     File.WriteAllText(Path.Combine(qaCaptureDirectory,"input-ready.txt"),session.action.actor);
     float deadline=Now+180;
     while(!HasOverlay && Now<deadline){
      if(battleMenu && !File.Exists(Path.Combine(qaCaptureDirectory,"menu-open.txt"))){
       File.WriteAllText(Path.Combine(qaCaptureDirectory,"menu-open.txt"),"open");CapturePresentation(0,"menu");
      }
      yield return null;
     }
     if(!doubleSpeed || battleMenu || !HasOverlay){notice="Menu, speed or portrait input incomplete";break;}
    }else QueueUb(session.action.actor);
    while(busy)yield return null;
    if(!HasOverlay||session.action.kind!="ub"){notice="Overlay QA insertion failed";break;}
    inserted=true;yield return new WaitForSecondsRealtime(.5f);CapturePresentation(0,"ub-four-cards");
   }
   if(inserted&&!restored&&!HasOverlay){
    restored=session.action.id==originalAction&&session.action.ratings.Length==2&&session.hand.Select(c=>c.token).SequenceEqual(originalCards);
    if(!restored){notice="Overlay QA original cards changed";break;}
    yield return new WaitForSecondsRealtime(.5f);CapturePresentation(0,"restored-two-cards");
   }
   if(session.hand.Length==0){notice="Overlay QA missing cards";break;}
   picked=session.hand[0];yield return Perform("front",null,0);
   if(notice!="")break;
   int grade=reviews==11&&Environment.GetEnvironmentVariable("YL_TRAY_MIXED_QA")=="1"?1:3;
   yield return Perform("back",null,grade);reviews++;
  }
  if(notice==""&&session.frame.outcome=="WIN"&&Environment.GetEnvironmentVariable("YL_RESULT_INTERACTION_QA")=="1"){
   CapturePresentation(0,"victory-before-settlement");Debug.Log("RESULT_INTERACTION_READY: isolated demo battle; settlement not submitted");yield break;
  }
  if(notice==""&&session.frame.outcome=="WIN")yield return Perform("settle",null,0);
  CapturePresentation(0,"complete");
  WriteAnimationEvidence();
  yield return new WaitForSecondsRealtime(.3f);artCredits=true;yield return new WaitForSecondsRealtime(.3f);CapturePresentation(0,"credits");yield return new WaitForSecondsRealtime(.2f);artCredits=false;
  File.WriteAllText(Path.Combine(qaCaptureDirectory,"native-complete.json"),JsonConvert.SerializeObject(new{reviews,inserted,restored,outcome=session.frame.outcome,settlement=session.settlement?.decision,error=notice}));
  if(Environment.GetEnvironmentVariable("YL_QA_EXIT_ON_COMPLETE")=="1")Application.Quit();
 }
 [Serializable] class ReplayEvent {public string kind,target;public int amount,shield,raw;}
 [Serializable] class ReplayReview {public int rating;public string word;}
 [Serializable] class PresentationStep {public Frame before,after;public VolleyAction action;public ReplayEvent[] events;public ReplayReview[] reviews;}
 [Serializable] class PresentationReplay {public Session session;public PresentationStep[] steps;}
 // Explicit opt-in, offline evidence replay. Never contacts Anki or changes saves.
 IEnumerator RunPresentationReplay(string path){
  var replay=JsonConvert.DeserializeObject<PresentationReplay>(File.ReadAllText(path));
  session=replay.session;camp=false;busy=true;InitBattlePresentation();
  foreach(var key in session.charge.Keys.ToArray())session.charge[key]=0;
  yield return new WaitForSecondsRealtime(1);
  var frameTimes=new List<float>();
  foreach(var step in replay.steps){
   session.frame=step.before;session.action=step.action;session.hand=new Card[0];
   if(step.action!=null)session.charge[step.action.actor]=step.action.charge;
   var cmd=new Cmd{op="recover",animationAction=step.action};
   float start=Now;
   yield return AnimateAction(step.before,step.after,cmd);
   frameTimes.Add(Now-start);
   session.frame=step.after;
   yield return new WaitForSecondsRealtime(.25f);
  }
  session.action=null;
  if(!string.IsNullOrEmpty(qaCaptureDirectory)){
   ScreenCapture.CaptureScreenshot(Path.Combine(qaCaptureDirectory,"complete.png"));
   File.WriteAllText(Path.Combine(qaCaptureDirectory,"complete.json"),JsonConvert.SerializeObject(new{steps=replay.steps.Length,outcome=session.frame.outcome,animation_wall_seconds=frameTimes}));
  }
  notice="隔离回执演出核验完成";
 }
}





