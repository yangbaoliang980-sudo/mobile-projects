using System;
using System.Collections;
using System.IO;
using Newtonsoft.Json;
using UnityEngine;

public partial class Brigade {
 bool menuDragQA;
 int menuDragStep,menuDragControlAfterEscape;
 bool menuDragOpened;
 IEnumerator RunMenuDragQA(){
  if(!qaDemoSource||session!=null){Application.Quit(5);yield break;}
  InitBattlePresentation();camp=desk=false;
  yield return Perform("start",PlazaStage,0);
  if(Environment.GetEnvironmentVariable("YL_MENU_SELECTED_QA")=="1"){
   picked=session.hand[0];yield return Perform("front",null,0);
  }
  bool manual=Environment.GetEnvironmentVariable("YL_MENU_MANUAL_QA")=="1";
  menuDragQA=true;float deadline=Now+5;
  while(menuDragStep<(manual?1:3)&&Now<deadline)yield return null;
  menuDragQA=false;
  if(manual){
   CapturePresentation(0,"menu-await-click");
   deadline=Now+120;
   while(battleMenu&&Now<deadline)yield return null;
  }
  File.WriteAllText(Path.Combine(qaCaptureDirectory,"menu-drag.json"),JsonConvert.SerializeObject(new{
   steps=menuDragStep,opened=menuDragOpened,controlAfterEscape=menuDragControlAfterEscape,
   menuStillOpen=battleMenu,dragging=dragging!=null,notice
  }));
  CapturePresentation(0,"menu-after-continue");yield return new WaitForSecondsRealtime(.3f);
  Application.Quit();
 }
 void ProbeMenuDrag(){
  if(!menuDragQA||menuDragStep>=3||Event.current.type!=EventType.Repaint)return;
  var original=new Event(Event.current);
  if(menuDragStep==0){
   dragging=selected==null?session.hand[0]:null;
   GUIUtility.hotControl=selected==null?4781:431;
   Event.current=new Event{type=EventType.KeyDown,keyCode=KeyCode.Escape};
   DrawMenuEvent();menuDragOpened=battleMenu;menuDragControlAfterEscape=GUIUtility.hotControl;
  }else{
   Event.current=new Event{type=menuDragStep==1?EventType.MouseDown:EventType.MouseUp,button=0,mousePosition=new Vector2(600,319)};
   DrawMenuEvent();
  }
  Event.current=original;menuDragStep++;
 }
}
