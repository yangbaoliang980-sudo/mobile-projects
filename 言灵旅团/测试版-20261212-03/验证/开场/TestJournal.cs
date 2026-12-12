using System;
using S=Brigade.Stage;
class TestJournal {
    static int checks;
    static void Check(bool condition) {
        checks++;
        if (!condition) throw new Exception("Journal check "+checks);
    }
    static void Main(){
        for(int start=0;start<=2;start++) {
            S[] data=new S[8];
            for(int i=0;i<data.Length;i++)data[i]=new S{stage_id="optional-"+i};
            data[start].stage_id="MOCK_P07_STAGE_001";
            data[start+1].stage_id="MOCK_P07_STAGE_002";
            Check(!JournalRules.Map(data,0));
            Check(!JournalRules.TowerVisible(data,0));
            Check(JournalRules.Offer(data,start));
            Check(JournalRules.Page(data,start)==0);
            data[start].valid_confirmed_clear=true;
            Check(JournalRules.Map(data,0));
            Check(!JournalRules.TowerVisible(data,0));
            Check(JournalRules.Offer(data,start+1));
            Check(JournalRules.Page(data,start+1)==1);
            data[start+1].valid_confirmed_clear=true;
            Check(JournalRules.TowerVisible(data,0));
            Check(!JournalRules.TowerVisible(data,1));
            Check(!JournalRules.Map(data,5));
            data[5].valid_confirmed_clear=true;
            Check(JournalRules.Map(data,5));
            Check(JournalRules.Offer(data,5));
            if(start>0)Check(!JournalRules.Offer(data,0));
        }
        Check(!JournalRules.TowerVisible(null,0));
        Check(!JournalRules.Map(new S[0],0));
        Check(!JournalRules.Offer(new S[1],0));
        Console.WriteLine("PASS "+checks+" journal checks: 0, 1 and 2 authored insertions, other regions, empty data");
    }
}
