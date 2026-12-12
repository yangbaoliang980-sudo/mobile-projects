// The published content pack may insert authored encounters ahead of the
// normal stages. Bind the first two chapters to their actual campaign IDs.
public static class JournalRules {
    const string Plaza = "MOCK_P07_STAGE_001";
    const string Tower = "MOCK_P07_STAGE_002";
    static bool Cleared(Brigade.Stage[] stages, string id) {
        if (stages == null) return false;
        for (int i=0; i<stages.Length; i++)
            if (stages[i]!=null && stages[i].stage_id==id) return stages[i].valid_confirmed_clear;
        return false;
    }
    public static bool Map(Brigade.Stage[] stages, int first) {
        if (first==0) return Cleared(stages,Plaza);
        return stages!=null && first>=0 && first<stages.Length && stages[first]!=null && stages[first].valid_confirmed_clear;
    }
    public static bool TowerVisible(Brigade.Stage[] stages,int region) {
        return region==0 && Cleared(stages,Tower);
    }
    public static bool Offer(Brigade.Stage[] stages, int index) {
        if (stages==null || index<0 || index>=stages.Length || stages[index]==null) return false;
        string id=stages[index].stage_id;
        return id==Plaza || id==Tower || (index>=5 && index%5==0);
    }
    public static int Page(Brigade.Stage[] stages, int index) {
        return Offer(stages,index) && stages[index].stage_id==Tower ? 1 : 0;
    }
}
