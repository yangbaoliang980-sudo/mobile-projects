using System;
using System.Collections;
using System.IO;
using System.Linq;
using Newtonsoft.Json;
using UnityEngine;

public partial class Brigade {
 IEnumerator RunStageQA(){
  if(!qaDemoSource||session!=null){Application.Quit(2);yield break;}
  InitBattlePresentation();Directory.CreateDirectory(qaCaptureDirectory);
  bool cross=Environment.GetEnvironmentVariable("YL_CROSS_QA")=="1";
  if(cross){
   yield return CultureCapture(0,"home-normal");
   viewingHome=true;yield return CultureCapture(0,"home-view");viewingHome=false;
   OpenHomePanel(HomePanel.Display);yield return CultureCapture(0,"home-selector");yield return ChooseHomeMember(1);
   if(homeHero!=1||(string)residenceState["home_member"]!=Skins[1].member){Application.Quit(12);yield break;}
   OpenHomePanel(HomePanel.Wallet);while(busy)yield return null;yield return CultureCapture(0,"wallet");homePanelKind=HomePanel.None;
   OpenHomePanel(HomePanel.Missions);while(busy)yield return null;
   if(todayReport==null||(int)todayReport["attempts"]!=0){Application.Quit(13);yield break;}
   yield return CultureCapture(0,"missions");homePanelKind=HomePanel.None;
   OpenHomePanel(HomePanel.Calendar);yield return CultureCapture(0,"calendar");var previous=StudyToday.AddDays(-1);OpenDay(previous);while(busy)yield return null;
   if(view==null||(string)view["day"]!=previous.ToString("yyyy-MM-dd")){Application.Quit(14);yield break;}
   yield return CultureCapture(0,"calendar-report");
   Visit("角色");ScreenCapture.CaptureScreenshot(Path.Combine(qaCaptureDirectory,"connecting.png"));
   while(busy)yield return null;
   partyLibrary=true;yield return CultureCapture(0,"my-parties");
   RegisterPreset(1);while(busy)yield return null;
   if(view["party_presets"]?["1"]==null){Application.Quit(5);yield break;}
   yield return CultureCapture(1,"registered");
   replacePreset=1;yield return CultureCapture(2,"replace");replacePreset=0;partyLibrary=false;
   OpenMember(1);culturePage=3;yield return CultureCapture(0,"skills");skillDetail=0;yield return CultureCapture(1,"skill-detail");skillDetail=-1;memberGuide=0;yield return CultureCapture(0,"play-guide");memberGuide=2;yield return CultureCapture(1,"guide-topic");memberGuide=-1;
   culturePage=2;yield return CultureCapture(0,"team-total");
   culturePage=1;memberGuide=5;yield return CultureCapture(0,"training-source");memberGuide=-1;
  }
  camp=desk=true;tab="冒险";questPage=0;stageDetails=false;
  yield return new WaitForSecondsRealtime(.5f);CapturePresentation(0,"quest-hub");
  yield return new WaitForSecondsRealtime(.3f);
  if(Environment.GetEnvironmentVariable("YL_HUB_CAPTURE_ONLY")=="1"){Application.Quit();yield break;}
  foreach(var size in new[]{new Vector2Int(1280,720),new Vector2Int(1024,768)}){
   Screen.SetResolution(size.x,size.y,false);yield return new WaitForSecondsRealtime(.6f);
   questPage=1;stageDetails=false;yield return new WaitForSecondsRealtime(.2f);
   string prefix=Screen.width+"x"+Screen.height;
   CapturePresentation(0,prefix+"-map");yield return new WaitForSecondsRealtime(.35f);
   OpenStageDetails(0);yield return new WaitForSecondsRealtime(.2f);
   CapturePresentation(1,prefix+"-open");yield return new WaitForSecondsRealtime(.35f);
   stagePanel=StagePanel.Party;yield return new WaitForSecondsRealtime(.2f);
   CapturePresentation(2,prefix+"-party");yield return new WaitForSecondsRealtime(.35f);
   CloseQuestLayer();if(!stageDetails||stagePanel!=StagePanel.Main){Application.Quit(3);yield break;}
   OpenStageDetails(1);yield return new WaitForSecondsRealtime(.2f);
   CapturePresentation(3,prefix+"-locked");yield return new WaitForSecondsRealtime(.35f);
   stagePanel=StagePanel.Guide;yield return new WaitForSecondsRealtime(.2f);
   CapturePresentation(4,prefix+"-guide");yield return new WaitForSecondsRealtime(.35f);
   CloseQuestLayer();CloseQuestLayer();
   if(stageDetails||questPage!=1){Application.Quit(4);yield break;}
  }
  foreach(var id in new[]{PlazaStage,TowerStage}){
   var index=Array.FindIndex(stages,s=>s.stage_id==id);
   if(index<0||!stages[index].unlocked){notice="QA stage locked: "+id;break;}
   camp=desk=true;tab="冒险";questPage=1;chosenStage=index;stageDetails=true;
   yield return new WaitForSecondsRealtime(.4f);CapturePresentation(index,"detail");
   yield return new WaitForSecondsRealtime(.3f);
   if(cross){
    stagePanel=StagePanel.Enemy;yield return CultureCapture(index,"enemy-inspection");CloseQuestLayer();
   }
   EnterStage(stages[index]);while(busy)yield return null;
   if(ActiveStageId!=id||!StageView(id)){notice="Stage admission or artwork missing: "+id;break;}
   yield return new WaitForSecondsRealtime(.5f);CapturePresentation(index,"field");
   yield return new WaitForSecondsRealtime(.3f);
   if(cross&&index==0){
    // Presentation-only fixture. Restore before any rating or battle command.
    var actor=session.frame.units.First(u=>u.side=="PLAYER");int shield=actor.shield;
    actor.shield=7;yield return CultureCapture(0,"shield-fixture");actor.shield=shield;
   }
   string previousId=session.id;
   picked=session.hand[0];yield return Perform("front",null,0);yield return Perform("back",null,3);
   if(notice!="")break;
   yield return Perform("close",null,0);
   if(notice!=""||!camp||!session.closed){notice="Retreat did not close chapter";break;}
   EnterStage(stages[index]);while(busy)yield return null;
   if(session.id==previousId||ActiveStageId!=id||camp||session.action.ratings.Length!=0||session.hand.Length!=4||session.charge.Values.Any(v=>v!=0)){notice="Stage failed to restart";break;}
   if(cross){
    battleMenu=confirmLeaveBattle=true;
    yield return CultureCapture(index,"suspend-confirm");
    confirmLeaveBattle=battleMenu=false;
   }
   bool verifyRoute=cross&&Environment.GetEnvironmentVariable("YL_ROUTE_UB_QA")=="1"&&index==1;
   bool burstUsed=false,ordinaryRestored=false;
   string heldAction=null;string[] heldCards=null;
   int reviews=0;
   while(notice==""&&session.frame.outcome=="ONGOING"&&reviews<96){
    if(verifyRoute&&!burstUsed&&session.action.kind=="normal"&&session.action.ratings.Length==2&&session.action.charge>=10){
     heldAction=session.action.id;heldCards=session.hand.Select(card=>card.token).ToArray();
     QueueUb(session.action.actor);while(busy)yield return null;
     if(!HasOverlay||session.action.kind!="ub"){notice="Manual UB did not enter";break;}
     burstUsed=true;yield return CultureCapture(index,"route-ub");
    }
    if(burstUsed&&!HasOverlay&&!ordinaryRestored){
     ordinaryRestored=session.action.id==heldAction&&session.hand.Select(card=>card.token).SequenceEqual(heldCards);
     if(!ordinaryRestored){notice="Interrupted hand changed";break;}
     yield return CultureCapture(index,"route-restored");
    }
    if(session.hand.Length==0){notice="Demo cards exhausted";break;}
    picked=session.hand[0];yield return Perform("front",null,0);if(notice!="")break;
    yield return Perform("back",null,3);reviews++;
   }
   if(cross&&notice==""){
    yield return CultureCapture(index,"terminal");
    if(session.final_damage==null || session.final_damage.Values.Sum(pair=>pair[0])<=0){Application.Quit(6);yield break;}
    reportBattle=session.id;yield return CultureCapture(index,"damage-report");reportBattle=null;
   }
   if(notice==""&&session.frame.outcome=="WIN")yield return Perform("settle",null,0);
   if(cross&&notice==""){
    yield return CultureCapture(index,"settled");
    if(Environment.GetEnvironmentVariable("YL_RESULT_BUTTON_QA")=="1"){
     int oldWidth=Screen.width,oldHeight=Screen.height;bool oldFull=Screen.fullScreen;
     foreach(var size in new[]{new Vector2Int(2560,1600),new Vector2Int(1024,768)}){
      Screen.SetResolution(size.x,size.y,size.x==2560);yield return new WaitForSecondsRealtime(.7f);
      yield return CultureCapture(size.x,"result-"+index);
      reportBattle=session.id;yield return CultureCapture(size.x,"report-"+index);reportBattle=null;
     }
     Screen.SetResolution(oldWidth,oldHeight,oldFull);yield return new WaitForSecondsRealtime(.7f);
    }
    int beforeRevision=session.frame.revision;
    yield return WatchLastBattle();
    if(session.frame.revision!=beforeRevision||replayCount<1){Application.Quit(7);yield break;}
    if(index==0){
     progressFrom=ActiveStageId;LeaveResult();while(busy)yield return null;
     if(!stageDetails||chosenStage!=1){Application.Quit(8);yield break;}
     yield return CultureCapture(index,"next-stage");
    }
    camp=desk=true;tab="冒险";OpenStageDetails(index);stagePanel=StagePanel.Cleared;
    if(stages[index].clear_party?.Length!=3){Application.Quit(9);yield break;}
    yield return CultureCapture(index,"clear-party");
   }
   camp=desk=true;tab="冒险";questPage=1;stageDetails=false;
   yield return new WaitForSecondsRealtime(.3f);CapturePresentation(index,"cleared-map");
   yield return new WaitForSecondsRealtime(.3f);
   File.WriteAllText(Path.Combine(qaCaptureDirectory,id+".json"),JsonConvert.SerializeObject(new{stage=ActiveStageId,resource=StageView(id).name,reviews,session.frame.outcome,settlement=session.settlement?.decision,error=notice,feet=session.frame.units.Select(u=>new{u.unit_id,position=Foot(u).ToString()})}));
   if(verifyRoute && notice==""){
    if(!burstUsed||!ordinaryRestored){notice="UB path was not covered";break;}
    camp=desk=false;stageDetails=false;progressFrom=null;LeaveResult();while(busy)yield return null;
    if(!camp||desk){notice="Return to camp failed";break;}
    yield return CultureCapture(index,"route-home");
   }
   if(notice!=""||session.frame.outcome!="WIN")break;
  }
  File.WriteAllText(Path.Combine(qaCaptureDirectory,"end.txt"),notice);
  Application.Quit();
 }
}

