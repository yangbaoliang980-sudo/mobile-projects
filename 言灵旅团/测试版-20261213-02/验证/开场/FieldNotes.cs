// Only fixed, authored demo lines are eligible. Nothing is persisted by this class.
public static class FieldNotes {
    static string plaza,tower,hall;
    public static void Remember(Brigade.Session s) {
        if(s==null||s.admission==null||
           s.frame==null||s.frame.outcome!="WIN")return;
        string id=s.admission.stage_id;
        if(id=="MOCK_P07_STAGE_001")plaza=s.journey_line;
        if(id=="MOCK_P07_STAGE_002")tower=s.journey_line;
        if(id=="MOCK_P07_STAGE_003")hall=s.journey_line;
    }
    public static string WithLine(string original,int page) {
        string line=page==1?tower:page==2?hall:null;
        return string.IsNullOrEmpty(line)?original:original+"\n"+line;
    }
    public static string Insert(string original, int area) {
        if(area!=0 || string.IsNullOrEmpty(plaza))return original;
        return original+"\n\n"+plaza;
    }
}
