using UnityEngine;
// Preserve authored strike pins and all frame timings. A runner in a crowded
// back line takes the upper lane between the two fixed endpoints.
public static class FormationArc {
    public static float Height(float phase,float startX,int allies,bool reduced) {
        if(reduced || allies<4 || startX>390 || phase<=0 || phase>=1) return 0;
        float p=phase*(1-phase)*4;
        return (startX<210?91:72)*p*p;
    }
    public static Vector2 Pass(Vector2 foot, Brigade.Unit u, Vector2 home,
                              Brigade.Frame frame,float phase,string motion) {
        if(frame==null||frame.units==null||u==null||u.side!="PLAYER"||
           foot.x<=home.x+1||home.x>390)return foot;
        int allies=0;
        foreach(var member in frame.units)
            if(member!=null&&member.hp>0&&member.side=="PLAYER") allies++;
        foot.y-=Height(phase,home.x,allies,motion=="none"||motion=="reduced");
        return foot;
    }
}
