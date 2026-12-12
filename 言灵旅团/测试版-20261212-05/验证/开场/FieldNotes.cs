// Only fixed, authored demo lines are eligible. Nothing is persisted by this class.
public static class FieldNotes {
    static string plaza;
    public static void Remember(Brigade.Session s) {
        if(s==null||s.admission==null||s.admission.stage_id!="MOCK_P07_STAGE_001"||
           s.frame==null||s.frame.outcome!="WIN")return;
        plaza=s.journey_line;
    }
    public static string Insert(string original, int area) {
        if(area!=0 || string.IsNullOrEmpty(plaza))return original;
        return original+"\n\n"+plaza;
    }
}
