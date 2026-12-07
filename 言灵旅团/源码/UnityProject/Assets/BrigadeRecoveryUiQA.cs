using System;
using System.Collections;
using System.IO;
using UnityEngine;
public partial class Brigade {
 IEnumerator RecoveryUiQA(){
  if(!qaDemoSource||session!=null){Application.Quit(2);yield break;}
  InitBattlePresentation();yield return Perform("start",PlazaStage,0);
  var pending=session.pending_action;
  session.pending_action=new Marker{command_id="presentation-only"};
  foreach(var size in new[]{new Vector2Int(2080,1300),new Vector2Int(1024,768)}){
   Screen.SetResolution(size.x,size.y,false);yield return new WaitForSecondsRealtime(.6f);
   busy=true;yield return new WaitForSecondsRealtime(.2f);CapturePresentation(size.x,"pending-busy");yield return new WaitForSecondsRealtime(.3f);
   busy=false;notice="连接中断，请核对战况后继续";yield return new WaitForSecondsRealtime(.2f);CapturePresentation(size.x,"pending-stopped");yield return new WaitForSecondsRealtime(.3f);notice="";
  }
  session.pending_action=pending;yield return Perform("close",null,0);
  File.WriteAllText(Path.Combine(qaCaptureDirectory,"pages-ok.txt"),notice);
  Application.Quit();
 }
}
