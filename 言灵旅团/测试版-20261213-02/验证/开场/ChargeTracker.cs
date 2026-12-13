// Counts committed cards only. A repeated frame, a resumed partial hand, and
// an undo set the meter without firing a fresh pulse.
public static class ChargeTracker {
    static string action;
    static int seen;
    static float started;
    public static int Observe(Brigade.Session s,Brigade.Unit u,bool occupied) {
        if (occupied || s==null || u==null || u.side!="PLAYER" || u.hp<=0 ||
            s.closed || s.frame==null || s.frame.outcome!="ONGOING" || s.mode!="volley-v3") return 0;
        var a=s.action;
        if (a==null || (a.kind=="ub" && a.required==0 && s.single_strike) || a.actor!=u.unit_id || string.IsNullOrEmpty(a.id) || a.ratings==null) return 0;
        int required=a.required>0?a.required:4;
        return required<=4 && (a.ratings.Length<required || (s.single_strike && a.ratings.Length==1 && required==1)) ? required : 0;
    }
    public static float Pulse(string id,int count,float time,bool reduced) {
        if (id!=action || count<seen || reduced) started=-100;
        else if (count>seen) started=time;
        seen=count;
        action=id;
        float age=time-started;
        return age>=0 && age<.65f ? 1-age/.65f : 0;
    }
}
