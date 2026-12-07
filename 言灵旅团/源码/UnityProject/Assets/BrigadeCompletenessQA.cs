using System;
using System.IO;
using System.Collections;
using System.Collections.Generic;
using Newtonsoft.Json;
using UnityEngine;
public partial class Brigade {
 readonly List<string> auditPages=new List<string>();
 IEnumerator AuditShot(string page){
  while(busy||growthHubLoading)yield return null;
  yield return new WaitForSecondsRealtime(.7f);
  string dir=Environment.GetEnvironmentVariable("YL_PRESENTATION_CAPTURE");
  Directory.CreateDirectory(dir);ScreenCapture.CaptureScreenshot(Path.Combine(dir,page+".png"));
  auditPages.Add(page);yield return new WaitForEndOfFrame();
 }
 // Explicit navigation/render coverage only. This does not certify purchases or learning.
 IEnumerator RunCompletenessQA(){
  yield return AuditShot("01-home");
  Visit("角色");yield return AuditShot("02-roster");
  OpenGrowthHub(true);yield return AuditShot("03-growth-top");
  growthHubScroll=new Vector2(0,10000);yield return AuditShot("04-growth-last");growthHubOpen=false;
  Visit("冒险");yield return AuditShot("05-adventure");
  questPage=1;yield return AuditShot("06-map");
  OpenStageDetails(0);yield return AuditShot("07-stage");stageDetails=false;
  Visit("角色");while(busy)yield return null;OpenMember(0);culturePage=2;yield return AuditShot("08-formation");
  OpenEquipmentInventory(0);yield return AuditShot("09-equipment");
  equipmentGrowthPage=true;yield return AuditShot("10-rank-skills");
  equipmentGrowthPage=false;equipmentBlossomPage=true;yield return AuditShot("11-unique");
  equipmentBlossomPage=false;equipmentActivityPage=true;yield return AuditShot("12-activities");equipmentActivityPage=false;equipmentOpen=false;
  Visit("词卡");while(busy)yield return null;
  for(int i=0;i<4;i++){configPage=i;deskScroll=Vector2.zero;yield return AuditShot("13-cards-"+i);}
  OpenGrowthHub(false);yield return AuditShot("14-study-hub");studyHubOpen=false;
  Visit("手记");yield return AuditShot("15-history");
  Visit("学习报告");yield return AuditShot("16-report");
  Visit("存档");yield return AuditShot("17-save");
  Visit("主页");while(busy)yield return null;OpenLabyrinth();while(busy)yield return null;yield return AuditShot("18-labyrinth");labyrinthOpen=false;
  string dir=Environment.GetEnvironmentVariable("YL_PRESENTATION_CAPTURE");
  File.WriteAllText(Path.Combine(dir,"coverage.json"),JsonConvert.SerializeObject(new{build_guid=Application.buildGUID,width=Screen.width,height=Screen.height,pages=auditPages,classification="navigation/render only; no transaction acceptance",notice},Formatting.Indented));
  Debug.Log("COMPLETENESS_QA_COMPLETE");Application.Quit();
 }
}
