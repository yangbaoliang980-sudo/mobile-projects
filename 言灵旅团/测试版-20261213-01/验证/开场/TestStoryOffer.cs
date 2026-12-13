using System;
using S=Brigade.Stage;
class TestStoryOffer {
    static void Main(){
        var s=new S[5]; int count=0;
        for(int i=0;i<5;i++) s[i]=new S{stage_id="MOCK_P07_STAGE_00"+i,valid_confirmed_clear=true};
        for(int i=1;i<5;i++){
            Console.WriteLine("stage "+i+" offer "+JournalRules.Offer(s,i)+" page "+JournalRules.Page(s,i));
            if(JournalRules.Offer(s,i) && JournalRules.Page(s,i)==i-1)count++;
        }
        Console.WriteLine(count+"/4 hand-book entries");
        Environment.ExitCode=count==4?0:1;
    }
}
