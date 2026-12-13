using System;
using UnityEngine;
namespace UnityEngine { public struct Vector2 {public float x,y;} }
public class TestFormation {
 static int checkedCount;
 static void Check(bool ok) { if(!ok)throw new Exception("failed "+checkedCount); checkedCount++; }
 public static void Main() {
   foreach(int n in new int[]{3,4,5})foreach(int x in new int[]{160,210,390,400}){
     for(int t=0;t<=100;t++){
       float p=t/100f;
       float a=FormationArc.Height(p,x,n,false);
       Check(a>=0&&a<=91&&Math.Abs(a-FormationArc.Height(1-p,x,n,false))<.001);
       Check((a>0)==(p>0&&p<1&&x<=390&&n>=4));
       Check(FormationArc.Height(p,x,n,true)==0);
     }
   }
   var u=new Brigade.Unit{side="PLAYER",hp=1};
   var other=new Brigade.Unit{side="PLAYER",hp=1};
   var f=new Brigade.Frame{units=new[]{u,u,u,other}};
   var home=new Vector2{x=180,y=300};var foot=new Vector2{x=400,y=300};
   Check(FormationArc.Pass(foot,u,home,f,.5f,"full").y==209);
   Check(FormationArc.Pass(foot,u,home,f,.5f,"reduced").y==300);
   Check(FormationArc.Pass(foot,u,home,f,.5f,"none").y==300);
   other.hp=0;
   Check(FormationArc.Pass(foot,u,home,f,.5f,"full").y==300);
   Check(FieldNotes.Insert("page",0)=="page");
   var s=new Brigade.Session{frame=f,journey_line="sample",admission=new Brigade.Admission{stage_id="MOCK_P07_STAGE_001"}};
   FieldNotes.Remember(s);Check(FieldNotes.Insert("page",0)=="page");
   f.outcome="WIN";FieldNotes.Remember(s);
   Check(FieldNotes.Insert("page",0)=="page\n\nsample"&&FieldNotes.Insert("next",1)=="next");
   Console.WriteLine("Arc + session notes: "+checkedCount+" checks passed.");
 }
}
