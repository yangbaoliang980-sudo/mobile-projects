using System;
using S=Brigade.Stage;
class TestChapter {
    static int total;
    static void Check(bool b){
        if(!b)throw new Exception("chapter "+total);
        total++;
    }
    static void Main(){
        for(int bits=0;bits<16;bits++){
            var s=new S[6];
            s[0]=new S{stage_id="optional",valid_confirmed_clear=true};
            s[5]=new S{stage_id="other",valid_confirmed_clear=true};
            for(int i=1;i<=4;i++)s[i]=new S{stage_id="MOCK_P07_STAGE_00"+i,valid_confirmed_clear=(bits&(1<<(i-1)))!=0};
            for(int n=0;n<4;n++){
                int mask=(2<<n)-1;
                bool seen=(bits&mask)==mask;
                Check(JournalRules.Unlocked(s,n)==seen);
                Check(JournalRules.CanRead(false,s,n+1)==seen);
                Check(JournalRules.CanRead(true,s,n+1));
                if(seen)Check(JournalRules.Page(s,n+1)==n);
                int next=AdventureGuide.Advance(n,s);
                Check(next==(n<3 && (bits&((4<<n)-1))==((4<<n)-1)?n+1:0));
                Check(AdventureGuide.LinkFor("-",2,n,s)=="-");
                Check(AdventureGuide.TitleFor("-",2,n,s)=="-");
                Check(AdventureGuide.TextFor("-",2,n,s)=="-");
                if(n>=2){
                    Check((AdventureGuide.TitleFor("-",0,n,s)!="-")==seen);
                    Check((AdventureGuide.TextFor("-",0,n,s)!="-")==seen);
                }
            }
            Check(!JournalRules.CanRead(false,s,0));
            Check(!JournalRules.CanRead(false,s,5));
            Check(!JournalRules.CanRead(false,s,-1));
            Check(!JournalRules.CanRead(false,s,6));
            Check(!JournalRules.CanRead(false,null,1));
            Check(JournalRules.Offer(s,5));
            if(bits==7){
                s[4].unlocked=true;
                Check(AdventureGuide.Destination("-",s).Contains("书库"));
                Check(AdventureGuide.Greeting("old",s,0,2,false,new[]{"x"}).Contains("书库"));
                Check(AdventureGuide.Greeting("old",s,0,0,false,new[]{"x"})=="old");
                Check(AdventureGuide.Greeting("old",s,0,2,true,new[]{"x"})=="old");
            }
        }
        var w=new Brigade.Session{admission=new Brigade.Admission(),frame=new Brigade.Frame{outcome="WIN"}};
        for(int i=1;i<=3;i++){
            w.admission.stage_id="MOCK_P07_STAGE_00"+i;w.journey_line="note"+i;FieldNotes.Remember(w);
        }
        Check(FieldNotes.Insert("p",0)=="p\n\nnote1");
        Check(FieldNotes.WithLine("t",1)=="t\nnote2");
        Check(FieldNotes.WithLine("c",2)=="c\nnote3");
        Check(FieldNotes.WithLine("a",3)=="a");
        w.frame.outcome="LOSS";w.journey_line=null;FieldNotes.Remember(w);
        Check(FieldNotes.WithLine("c",2)=="c\nnote3");
        w.frame.outcome="WIN";FieldNotes.Remember(w);
        Check(FieldNotes.WithLine("c",2)=="c");
        Check(AdventureGuide.SpeedLabel("2x","full",false)=="2x");
        Check(AdventureGuide.SpeedLabel("2x","full",true).Contains("暂不可"));
        foreach(string mode in new[]{"reduced","none"})Check(AdventureGuide.SpeedLabel("2x",mode,false).Contains("锁定"));
        Check(AdventureGuide.BurstHint("UB 就绪","已预约")=="已预约");
        Check(AdventureGuide.BurstHint("UB 就绪 · 余 2","已预约")=="已预约 · 余 2");
        Check(AdventureGuide.BurstHint("UB 3/10","UB 发动")=="UB 发动 · 3/10");
        Check(AdventureGuide.BurstHint("UB 就绪","UB 发动")=="UB 发动");
        Check(AdventureGuide.BurstHint("UB 5/10","行动中")=="UB 5/10");
        Check(AdventureGuide.BurstHint("UB 就绪","UB 就绪")=="UB 就绪");
        Console.WriteLine("PASS "+total+" chapter, note, destination and speed checks");
    }
}
