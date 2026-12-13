using UnityEngine;

// Attach a short step and a constellation to the currently preparing ally.
// The three textures are generated once. No disk, audio, network or input.
public static class ChargeDisplay {
    static Texture2D star,disc,halo;
    static Texture2D Shape(int kind) {
        const int N=64;
        var t=new Texture2D(N,N,TextureFormat.RGBA32,false);
        t.wrapMode=TextureWrapMode.Clamp;
        for (int i=0;i<N;i++) for (int j=0;j<N;j++) {
            float x=Mathf.Abs((i-31.5f)/32),y=Mathf.Abs((j-31.5f)/32);
            float d=Mathf.Sqrt(x*x+y*y);
            float a=kind==0?(1-Mathf.Sqrt(x*.9f)-Mathf.Sqrt(y*.9f))*12:
                    kind==1?(1-d)*24:(.94f-d)*.38f+Mathf.Exp(-Mathf.Abs(d-.86f)*34);
            t.SetPixel(i,j,new Color(1,1,1,Mathf.Clamp01(a)));
        }
        t.Apply(false,true);
        return t;
    }
    static void Mark(Texture2D tex,float x,float y,float w,float h,Color color) {
        GUI.color=color;
        GUI.DrawTexture(new Rect(x-w*.5f,y-h*.5f,w,h),tex);
    }
    public static Vector2 Draw(Vector2 foot,Brigade.Unit u,Brigade.Session session,object effect,object playing,string motion) {
        if (Event.current.type!=EventType.Repaint) return foot;
        int n=ChargeTracker.Observe(session,u,effect!=null || playing!=null);
        if (n==0) return foot;
        var a=session.action;
        int k=a.ratings.Length;
        float pulse=ChargeTracker.Pulse(a.id,k,Time.realtimeSinceStartup,motion=="reduced"||motion=="none");
        if (!star) star=Shape(0);
        if (!disc) disc=Shape(1);
        if (!halo) halo=Shape(2);
        var saved=GUI.color;
        try {
            float x=foot.x,y=foot.y;
            var gold=new Color(1,.80f,.34f);
            var dark=new Color(.10f,.15f,.35f,.96f);
            Mark(halo,x,y,122+20*pulse,29+7*pulse,new Color(1,.76f,.27f,.68f+.28f*pulse));
            for(int j=0;j<n;j++){
                float m=j-(n-1)*.5f,px=x+m*20,py=y+20-Mathf.Abs(m)*2;
                bool lit=j<k;
                float size=lit&&j==k-1?pulse*9:0;
                Mark(disc,px,py,20+size,20+size,lit?gold:new Color(.96f,.91f,.84f));
                Mark(disc,px,py,17+size,17+size,dark);
                if(lit) {
                    Mark(star,px,py,18+size,18+size,gold);
                    Mark(star,px,py,10,10,Color.white);
                } else Mark(disc,px,py,5,5,new Color(.68f,.75f,.88f));
            }
            if(pulse>0){
                for(int i=0;i<4;i++) {
                    float px=x+(i%2==0?-1:1)*(42+14*(1-pulse)+i*3),py=y-10-(1-pulse)*(55+i*16);
                    Mark(star,px,py,14+4*i,14+4*i,new Color(1,.74f,.10f,pulse));
                    Mark(star,px,py,10,10,new Color(1,1,1,pulse));
                }
                foot.x+=Mathf.Sin(Mathf.PI*pulse)*pulse*10;
            }
        } finally {GUI.color=saved;}
        return foot;
    }
}
