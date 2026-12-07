using System;
using System.Collections;
using System.IO;
using System.Linq;
using UnityEngine;
using Newtonsoft.Json;

public partial class Brigade {
 IEnumerator CultureCapture(int i,string key){
  yield return new WaitForSecondsRealtime(.32f);CapturePresentation(i,key);yield return new WaitForSecondsRealtime(.32f);
 }
 IEnumerator RunCultureQA(){
  if(!qaDemoSource||session!=null){Application.Quit(2);yield break;}
  InitBattlePresentation();Directory.CreateDirectory(qaCaptureDirectory);
  Visit("角色");while(busy)yield return null;
  if(Party().Length!=3||notice!=""){Application.Quit(3);yield break;}
  var originalSize=new Vector2Int(Screen.width,Screen.height);var originalMode=Screen.fullScreenMode;
  foreach(var size in new[]{new Vector2Int(1280,720),new Vector2Int(1024,768)}){
   Screen.SetResolution(size.x,size.y,false);yield return new WaitForSecondsRealtime(.5f);
   string prefix=Screen.width+"x"+Screen.height+"-";rosterOpen=true;roleFilter=0;sortByLevel=false;lastRoster=-1;
   yield return CultureCapture(0,prefix+"roster");OpenMember(2);
   yield return CultureCapture(1,prefix+"detail");showPainting=true;yield return CultureCapture(2,prefix+"portrait");showPainting=false;
   statDetails=true;yield return CultureCapture(3,prefix+"sheet");CultureBack();
   if(statDetails||rosterOpen) {Application.Quit(4);yield break;}
   culturePage=1;yield return CultureCapture(4,prefix+"level");
   culturePage=2;yield return CultureCapture(5,prefix+"formation");
   CultureBack();roleFilter=3;sortByLevel=true;OpenMember(2);CultureBack();
   if(!rosterOpen||roleFilter!=3||!sortByLevel||lastRoster!=2){Application.Quit(5);yield break;}
   yield return CultureCapture(6,prefix+"returned");
   foreach(int k in new[]{0,1,2}){OpenMember(k);yield return CultureCapture(7+k,prefix+"idle-"+k);}
  }
  var rigs=Skins.Take(3).ToDictionary(s=>s.name,s=>observedFrames[s.rig+"/idle"].Count);
  File.WriteAllText(Path.Combine(qaCaptureDirectory,"idle.json"),JsonConvert.SerializeObject(rigs));
  for(int frame=0;frame<3;frame++)yield return CultureCapture(frame,"motion");
  Screen.SetResolution(originalSize.x,originalSize.y,originalMode);yield return new WaitForSecondsRealtime(.5f);
  Application.Quit(rigs.Values.All(n=>n>=2)?0:6);
 }
}
