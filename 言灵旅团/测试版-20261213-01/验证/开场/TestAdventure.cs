using System;
using S=Brigade.Stage;
class TestAdventure {
    static int checks;
    static void Is(bool ok) { checks++; if (!ok) throw new Exception("failed check "+checks); }
    static void Main(){
        string[] voice={"one","two","three","four"};
        var empty=new S[0];
        Is(AdventureGuide.Next(-1,null)==-1);
        Is(AdventureGuide.Next(-1,empty)==-1);
        Is(AdventureGuide.Destination("old",empty)=="old");
        Is(AdventureGuide.ReadPage(new[]{"first"},0)=="first");
        Is(AdventureGuide.ReadPage(new string[5],5).Contains("城门"));
        for(int i=0;i<=2;i++){
            var s=new S[3+i];
            for(int k=0;k<s.Length;k++) s[k]=new S{stage_id=k<i?"CONTENT_STAGE_A"+k:"MOCK_P07_STAGE_00"+(k-i+1),unlocked=k<=i};
            Is(AdventureGuide.Lesson(0,s)==0);
            Is(AdventureGuide.Lesson(s.Length+1,s)==0);
            for(int k=0;k<s.Length;k++)Is(AdventureGuide.Lesson(k+1,s)==(k<i?0:k-i+1));
            Is(AdventureGuide.Next(0,s)==i);
            Is(AdventureGuide.Destination("old",s).Contains("中央广场"));
            Is(AdventureGuide.Greeting("old",s,2,1,false,voice)==voice[2]);
            s[i].valid_confirmed_clear=true;
            Is(AdventureGuide.Next(-1,s)==-1);
            s[i+1].unlocked=true;
            Is(AdventureGuide.Next(i==0?1:0,s)==i+1);
            Is(AdventureGuide.Destination("old",s).Contains("观测塔"));
            for(int h=0;h<4;h++) Is(AdventureGuide.Greeting("old",s,h,1,false,voice).Contains("观测塔"));
            Is(AdventureGuide.Greeting("resume",s,2,1,true,voice)=="resume");
            Is(AdventureGuide.Greeting("empty",s,2,0,false,voice)=="empty");
            s[i+1].valid_confirmed_clear=true;
            s[i+2].unlocked=true;
            Is(AdventureGuide.Next(0,s)==i+2);
            Is(AdventureGuide.Destination("old",s).Contains("回廊"));
            s[i+2].valid_confirmed_clear=true;
            Is(AdventureGuide.Next(i>0?0:-1,s)==(i>0?0:-1));
        }
        Console.WriteLine("PASS "+checks+" guide and story checks");
        checks=0;
        var u=new Brigade.Unit{side="PLAYER",hp=10,unit_id="p"};
        var a=new Brigade.VolleyAction{actor="p",id="1",ratings=new int[0]};
        var t=new Brigade.Session{mode="volley-v3",action=a,frame=new Brigade.Frame{outcome="ONGOING"}};
        for(int n=1;n<=4;n++){
            a.required=n;
            for(int k=0;k<=n;k++){
                a.ratings=new int[k];
                Is(ChargeTracker.Observe(t,u,false)==(k==n?0:n));
            }
        }
        a.required=0; a.ratings=new[]{1,3};
        Is(ChargeTracker.Observe(t,u,false)==4);
        Is(ChargeTracker.Observe(t,u,true)==0);
        u.hp=0; Is(ChargeTracker.Observe(t,u,false)==0);
        u.hp=10; a.actor="ally";Is(ChargeTracker.Observe(t,u,false)==0);
        a.actor="p";t.frame.outcome="WIN";Is(ChargeTracker.Observe(t,u,false)==0);
        t.frame.outcome="ONGOING"; t.closed=true;Is(ChargeTracker.Observe(t,u,false)==0);
        Is(ChargeTracker.Pulse("a",1,1,false)==0);
        Is(ChargeTracker.Pulse("a",2,2,false)==1);
        Is(ChargeTracker.Pulse("a",2,2.2f,false)<1);
        Is(ChargeTracker.Pulse("a",2,3,false)==0);
        Is(ChargeTracker.Pulse("a",1,3.1f,false)==0);
        Is(ChargeTracker.Pulse("a",2,3.2f,true)==0);
        Is(ChargeTracker.Pulse("b",3,4,false)==0);
        Console.WriteLine("PASS "+checks+" action cue checks");
    }
}
