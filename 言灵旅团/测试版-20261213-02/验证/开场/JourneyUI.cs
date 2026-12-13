using UnityEngine;

// The receipt already has a reserved 1200 x 150 header. Reuse that space on
// demo victories only, without hiding the five actions or blocking clicks.
public static class JourneyUI {
    public static string Pitch(string text) {
        return text==null || text.IndexOf('\u24ea')<0 ? text : text.Replace("⓪","(0)");
    }
    static Texture2D border;
    static GUIStyle type;
    static readonly Color Ink=new Color(.073f,.133f,.265f,1f);
    static readonly Color Sky=new Color(.15f,.286f,.463f,1f);
    static readonly Color Honey=new Color(1f,.849f,.53f,1f);
    static readonly Color Paper=new Color(1f,.974f,.892f,1f);
    static void Band() {
        border=new Texture2D(1024,128,TextureFormat.RGBA32,false);
        border.wrapMode=TextureWrapMode.Clamp;
        var pixels=new Color32[1024*128];
        for(int y=0;y<128;y++)for(int x=0;x<1024;x++){
            int dy=Mathf.Min(y,127-y), dx=Mathf.Min(x,1023-x);
            float distance=Mathf.Min(dy,dx+dy*.27f-16);
            Color c=Color.Lerp(Ink,Sky,Mathf.Clamp01((y+10)/214f+Mathf.Abs(x-512)*.00036f));
            if(distance<0)c=Color.clear;
            else if(distance<2)c=Honey;
            else if(distance<4)c=Ink;
            else if(distance<5)c=Color.Lerp(Sky,Honey,.48f);
            else {
                int u=Mathf.Abs(dx-63), v=Mathf.Abs(y-64);
                if(u+v==29 || u+v==30)c=Color.Lerp(Sky,Honey,.76f);
                if(Mathf.Sqrt(u/13f)+Mathf.Sqrt(v/23f)<1)c=Honey;
                if(dx>=80&&dx<=307 && y==89)c=Color.Lerp(Sky,Honey,.68f);
                if(Mathf.Abs(dx-307)+Mathf.Abs(y-89)<5)c=Honey;
            }
            pixels[y*1024+x]=c;
        }
        border.SetPixels32(pixels);
        border.Apply(false,true);
    }
    static void Text(Rect box,string text,Color color,int size,Font f) {
        if(type==null)type=new GUIStyle(GUI.skin.label);
        type.font=f;type.fontSize=size;type.alignment=TextAnchor.MiddleCenter;
        type.richText=false;type.wordWrap=false;type.fontStyle=FontStyle.Normal;
        type.clipping=TextClipping.Clip;
        type.normal.textColor=color;
        GUI.Label(box,text,type);
    }
    public static bool Receipt(Brigade.Session s,Font font) {
        if(s==null||s.frame==null||s.frame.outcome!="WIN"||s.admission==null||
           string.IsNullOrEmpty(s.journey_line)||s.journey_line.Length>52)return false;
        string stage=s.admission.stage_id;
        string heading=stage=="MOCK_P07_STAGE_001"?"中央广场   ·   拾到的纸页":
                       stage=="MOCK_P07_STAGE_002"?"观测塔   ·   镜架的秘密":
                       stage=="MOCK_P07_STAGE_003"?"回廊哨站   ·   钟声的方向":null;
        if(heading==null)return false;
        if(Event.current.type!=EventType.Repaint)return true;
        var before=GUI.color;
        try {
            if(!border)Band();
            GUI.color=Color.white;
            GUI.DrawTexture(new Rect(60,9,1080,128),border);
            Text(new Rect(276,23,648,41),heading,Honey,24,font);
            int size=Mathf.Min(23,Mathf.FloorToInt(854f/s.journey_line.Length));
            Text(new Rect(151,61,898,53),s.journey_line,Paper,size,font);
        } finally { GUI.color=before; }
        return true;
    }
}
