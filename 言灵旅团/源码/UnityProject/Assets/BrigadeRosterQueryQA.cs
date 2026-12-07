using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.IO;
using UnityEngine;
using Newtonsoft.Json.Linq;

public partial class Brigade {
 IEnumerator RunQueryQA(){
  if(!qaDemoSource||session!=null){Application.Quit(2);yield break;}
  InitBattlePresentation();Directory.CreateDirectory(qaCaptureDirectory);
  Visit("角色");while(busy)yield return null;
  rosterOpen=true;roleFilter=0;rosterSlot=0;
  var rows=(JArray)view["party"]["members"];
  var checks=new List<string>();
  System.Action<int,bool> check=(i,ok)=>checks.Add(i+" "+(ok?"PASS":"FAIL"));
  foreach(var key in new[]{OrderKey.Health,OrderKey.Attack,OrderKey.Defense,OrderKey.Support,OrderKey.Name,OrderKey.Experience}){
   orderKey=key;highFirst=false;var asc=QueryResults(rows).ToArray();
   highFirst=true;var desc=QueryResults(rows).ToArray();
   bool sorted=key==OrderKey.Name?asc.SequenceEqual(desc.Reverse()):desc.Select(m=>QueryNumber(m,key)).SequenceEqual(asc.Reverse().Select(m=>QueryNumber(m,key)));
   check((int)key,sorted&&asc.Length==3);
  }
  check(1,orderKey==OrderKey.Experience&&highFirst);
  check(8,rows.All(m=>EligibleForTraining(m,1)==((bool)view["nav"]["upgrades"][(string)m["character_id"]]["eligible"] && view["learning_view"]["previews"][(string)m["character_id"]]["after"].Type!=JTokenType.Null && (int)view["economy"]["balance"]>=(int)view["nav"]["upgrades"][(string)m["character_id"]]["amount"])));
  orderKey=OrderKey.Health;check(9,rows.All(m=>OrderValue(m).EndsWith(m["stats"]["max_hp"].ToString())));
  OpenQuery(RosterPanel.Sort);editOrder=OrderKey.Support;queryPanel=RosterPanel.None;bool canceled=orderKey==OrderKey.Health;
  OpenQuery(RosterPanel.Sort);editOrder=OrderKey.Defense;ApplyQuery();check(10,canceled&&orderKey==OrderKey.Defense);
  OpenQuery(RosterPanel.Filter);draft.reach=2;check(11,HeroIndex(rows.Single(m=>QueryMatch(m,draft)))==2);
  draft.reach=0;draft.weapons=5;check(12,rows.Count(m=>QueryMatch(m,draft))==2);
  draft.weapons=0;draft.actions=8;check(13,HeroIndex(rows.Single(m=>QueryMatch(m,draft)))==1);
  draft.actions=4|8;bool none=!rows.Any(m=>QueryMatch(m,draft));draft.any=true;check(14,none&&rows.Count(m=>QueryMatch(m,draft))==2);
  draft.weapons=1;skillPage=true;skillPage=false;check(15,draft.weapons==1&&draft.actions==12);
  queryPanel=RosterPanel.None;bool old=QueryResults(rows).Count()==3;OpenQuery(RosterPanel.Filter);draft.actions=8;int count=rows.Count(m=>QueryMatch(m,draft));ApplyQuery();check(16,old&&QueryResults(rows).Count()==1);check(17,count==1&&count==QueryResults(rows).Count());
  OpenQuery(RosterPanel.Filter);draft=new QueryFilter();queryPanel=RosterPanel.None;check(18,QueryResults(rows).Count()==1);
  var member=rows.First;var body=new JObject{["member"]=(string)member["character_id"],["marked"]=true};
  yield return SaveDesk("rosterPin",body);yield return SaveDesk("rosterPin",body);check(19,notice==""&&IsPinned(member)&&((JArray)view["roster_pins"]).Count==1);
  applied=new QueryFilter{favorites=1};bool sole=QueryResults(rows).Count()==1;applied.favorites=2;bool others=QueryResults(rows).Count()==2;
  applied.favorites=1;body["marked"]=false;yield return SaveDesk("rosterPin",body);check(20,sole&&others&&!QueryResults(rows).Any());applied=new QueryFilter();
  foreach(var size in new[]{new Vector2Int(1280,720),new Vector2Int(1024,768)}){
   Screen.SetResolution(size.x,size.y,false);yield return new WaitForSecondsRealtime(.5f);
   string prefix=Screen.width+"x"+Screen.height;
   OpenQuery(RosterPanel.Sort);yield return CultureCapture(1,prefix+"-sort");
   OpenQuery(RosterPanel.Filter);yield return CultureCapture(2,prefix+"-basic");
   skillPage=true;draft.actions=8;yield return CultureCapture(3,prefix+"-actions");ApplyQuery();yield return CultureCapture(4,prefix+"-result");applied=new QueryFilter();
  }
  File.WriteAllLines(Path.Combine(qaCaptureDirectory,"checks.txt"),checks);
  Application.Quit(checks.Any(s=>s.EndsWith("FAIL"))?3:0);
 }
}
