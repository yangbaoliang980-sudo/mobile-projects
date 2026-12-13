// The published content pack may insert authored encounters ahead of the
// normal stages. Bind the first four chapters to their actual campaign IDs.
public static class JournalRules {
    const string Plaza = "MOCK_P07_STAGE_001";
    const string Tower = "MOCK_P07_STAGE_002";
    const string Hall = "MOCK_P07_STAGE_003";
    const string Archive = "MOCK_P07_STAGE_004";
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
        return region==0 && Map(stages,0) && Cleared(stages,Tower);
    }
    public static bool Offer(Brigade.Stage[] stages, int index) {
        if (stages==null || index<0 || index>=stages.Length || stages[index]==null) return false;
        string id=stages[index].stage_id;
        if(index<5 && (id==Hall || id==Archive)) return Unlocked(stages,id==Hall?2:3);
        return id==Plaza || id==Tower || (index>=5 && index%5==0);
    }
    public static int Page(Brigade.Stage[] stages, int index) {
        if(!Offer(stages,index))return 0;
        string id=stages[index].stage_id;
        return id==Tower?1:index>=5?0:id==Hall?2:id==Archive?3:0;
    }
    public static bool Unlocked(Brigade.Stage[] stages,int page) {
        if(page<0 || page>3 || !Map(stages,0))return false;
        if(page>=1 && !Cleared(stages,Tower))return false;
        if(page>=2 && !Cleared(stages,Hall))return false;
        return page<3 || Cleared(stages,Archive);
    }
    // Replays only. Keep the authored first-clear gates, equipment exclusion
    // and receipt title. Don't infer a campaign stage from its array index.
    public static bool CanRead(bool first,Brigade.Stage[] stages,int i) {
        if(first)return true;
        return i>=0 && i<5 && Offer(stages,i) && Unlocked(stages,Page(stages,i));
    }
}
