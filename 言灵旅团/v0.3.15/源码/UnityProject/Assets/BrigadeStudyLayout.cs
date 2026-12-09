using Newtonsoft.Json.Linq;
using System;
using System.IO;
using System.Linq;
using UnityEngine;
public partial class Brigade {
 [Serializable] class StudyLayoutOptions { public int rows=4,columns=22,font=21,padding=10; }
 StudyLayoutOptions studyLayout,studyLayoutDraft;
 bool studyLayoutPreview;
 bool studyPreviewBack;
 int studyPreviewParty=5;
 string studyLayoutError="";
 string StudyAcceptanceDirectory {
  get {var capture=Environment.GetEnvironmentVariable("YL_PRESENTATION_CAPTURE");return string.IsNullOrEmpty(capture)?null:Path.GetDirectoryName(capture);}
 }
 string StudyLayoutPath=>Path.Combine(templateTrialDirectory??pageStudioDirectory??StudyAcceptanceDirectory??Application.persistentDataPath,"study-layout.json");
 StudyLayoutOptions StudyLayout {
  get { if(studyLayout==null){studyLayout=new StudyLayoutOptions();try{if(File.Exists(StudyLayoutPath))JsonUtility.FromJsonOverwrite(File.ReadAllText(StudyLayoutPath),studyLayout);}catch(Exception e){Debug.LogWarning("学习框设置读取失败："+e.Message);}ClampStudyLayout(studyLayout);}return studyLayout; }
 }
 void ClampStudyLayout(StudyLayoutOptions o){o.rows=Mathf.Clamp(o.rows,2,10);o.columns=Mathf.Clamp(o.columns,Application.platform==RuntimePlatform.Android?19:12,26);o.font=Mathf.Clamp(o.font,16,26);o.padding=Mathf.Clamp(o.padding,6,18);}
 Rect StudyRect(StudyLayoutOptions o){float w=o.columns*21+78,h=o.rows*26+127;return new Rect(1176-w,767-h,w,h);}
 Rect StudyCardBody(Rect shell)=>new Rect(shell.x+18,shell.y+46,shell.width-36,shell.height-115);
 Rect StudyCardContent(Rect body,StudyLayoutOptions options)=>new Rect(body.x+options.padding,body.y+options.padding*.5f,body.width-2*options.padding,body.height-options.padding);
 Rect StudyLayoutRect=>StudyRect(StudyLayout);
 float PortraitLayoutCenter(int index,int count,Rect card){float left=24,right=card.x-16;return left+(right-left)*(index+.5f)/Mathf.Max(1,count);}
 float StudyPortraitCenter(Unit unit){var team=(session?.frame?.units??new Unit[0]).Where(u=>u.side=="PLAYER").OrderByDescending(u=>BattleSlot(u)).ToArray();int index=Array.FindIndex(team,u=>u.unit_id==unit.unit_id);return PortraitLayoutCenter(Mathf.Max(0,index),team.Length,StudyLayoutRect);}
 void OpenStudyLayoutPreview(){var o=StudyLayout;studyLayoutDraft=new StudyLayoutOptions{rows=o.rows,columns=o.columns,font=o.font,padding=o.padding};studyLayoutPreview=true;studyLayoutError="";templateValues.Remove("settings.study-layout/sample");}
 void DrawStudyLayoutPreview(){LobbyArt();DrawAuthoredTemplate("settings.study-layout",StudyLayoutTemplateData());}
}
