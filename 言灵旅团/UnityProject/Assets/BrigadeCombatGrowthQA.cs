using System;
using System.Collections;
using System.IO;
using UnityEngine;
public partial class Brigade {
 bool combatGrowthRenderQA;
 IEnumerator RunCombatGrowthRenderQA(){
  string dir=Environment.GetEnvironmentVariable("YL_PRESENTATION_CAPTURE");
  if(string.IsNullOrEmpty(dir)){Application.Quit(2);yield break;}
  Directory.CreateDirectory(dir);combatGrowthRenderQA=true;
  session=new Session{id="isolated-reward-layout",frame=new Frame{outcome="WIN",turn=4,units=new Unit[0]},settlement=new Marker{decision="QA_ONLY",credited=3,drops=new EquipmentDrop[17]}};
  for(int i=0;i<17;i++)session.settlement.drops[i]=new EquipmentDrop{item_id="qa-"+i,name="样例材料 "+(i+1),glyph="晶",amount=i+1,owned=100+i,rank=1};
  yield return new WaitForSecondsRealtime(1);
  ScreenCapture.CaptureScreenshot(Path.Combine(dir,"rewards-top.png"));yield return new WaitForSecondsRealtime(.4f);
  rewardScroll=new Vector2(0,600);yield return new WaitForSecondsRealtime(.4f);
  ScreenCapture.CaptureScreenshot(Path.Combine(dir,"rewards-bottom.png"));yield return new WaitForSecondsRealtime(.4f);
  session.settlement.drops=new EquipmentDrop[0];rewardScroll=Vector2.zero;
  yield return new WaitForSecondsRealtime(.4f);ScreenCapture.CaptureScreenshot(Path.Combine(dir,"rewards-empty.png"));
  yield return new WaitForSecondsRealtime(.4f);Debug.Log("COMBAT_GROWTH_RENDER_PASS: offline layout fixture only");Application.Quit();
 }
}
