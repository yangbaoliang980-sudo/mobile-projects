using System;
using System.Collections;
using System.IO;
using System.Linq;
using UnityEngine;
public partial class Brigade {
 IEnumerator HudArtQA(){
  if(!qaDemoSource||session!=null){Application.Quit(2);yield break;}
  InitBattlePresentation();yield return Perform("start",PlazaStage,0);
  var members=session.frame.units.Where(u=>u.side=="PLAYER").OrderBy(BattleSlot).ToArray();
  int[] hp=members.Select(u=>u.hp).ToArray();
  foreach(var size in new[]{new Vector2Int(2080,1300),new Vector2Int(1024,768)}){
   Screen.SetResolution(size.x,size.y,false);yield return new WaitForSecondsRealtime(.6f);
   for(int i=0;i<3;i++){members[i].hp=hp[i];session.charge[members[i].unit_id]=0;}
   yield return CultureCapture(size.x,"hud-empty");
   members[0].hp=hp[0]/2;session.charge[members[0].unit_id]=5;
   members[1].hp=1;session.charge[members[1].unit_id]=1;
   session.charge[members[2].unit_id]=10;
   yield return CultureCapture(size.x,"hud-partial-ready");
   members[1].hp=0;session.charge[members[1].unit_id]=0;
   yield return CultureCapture(size.x,"hud-dead");
  }
  // Render-only fixtures never submit their synthetic HP/charge to the service.
  for(int i=0;i<3;i++){members[i].hp=hp[i];session.charge[members[i].unit_id]=0;}
  yield return Perform("close",null,0);
  File.WriteAllText(Path.Combine(qaCaptureDirectory,"pages-ok.txt"),notice);
  Application.Quit();
 }
}
