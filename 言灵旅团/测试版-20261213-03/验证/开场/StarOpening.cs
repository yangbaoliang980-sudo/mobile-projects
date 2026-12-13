using System;
using System.IO;
using UnityEngine;

// Windows test build. No background tasks, timers that delay entry, or save access.
public static class StarOpening {
    static Texture2D art, star, gradient, paper;
    static GUIStyle label;
    static bool unavailable;
    static float began;
    // Do not assume the normal preset while status is still loading.
    public static bool AwaitingMotion(string phase) {
        return phase!="正在读取旅团记录";
    }

    static void Prepare(Font font) {
        art = new Texture2D(2, 2, TextureFormat.RGBA32, false);
        byte[] bytes = File.ReadAllBytes(Path.Combine(Application.streamingAssetsPath, "starlight.png"));
        if (!ImageConversion.LoadImage(art, bytes, true)) throw new IOException("Opening illustration unavailable");
        art.wrapMode = TextureWrapMode.Clamp;
        star = new Texture2D(64,64,TextureFormat.RGBA32,false);
        for (int y=0;y<64;y++) for (int x=0;x<64;x++) {
            float u=Mathf.Abs((x-31.5f)/32f), v=Mathf.Abs((y-31.5f)/32f);
            float core=Mathf.Clamp01((1-Mathf.Sqrt(u)-Mathf.Sqrt(v))*12);
            float bloom=Mathf.Exp(-6*(u*u+v*v))*.36f;
            star.SetPixel(x,y,new Color(1,1,1,Mathf.Max(core,bloom)));
        }
        star.Apply(false,true);
        gradient = new Texture2D(128,2,TextureFormat.RGBA32,false);
        for(int i=0;i<128;i++) for(int j=0;j<2;j++)
            gradient.SetPixel(i,j,new Color(.02f,.045f,.15f, .52f*(1-Mathf.SmoothStep(0,1,i/72f))));
        gradient.wrapMode=TextureWrapMode.Clamp;
        gradient.Apply(false,true);
        paper=MakeSheet();
        label = new GUIStyle();
        label.alignment = TextAnchor.MiddleCenter;
        label.font = font;
        label.wordWrap=false;
        label.richText=false;
        began=Time.realtimeSinceStartup;
    }
    // One reusable sheet for the whole opening. The cut ribbon and gilding
    // stay sharp at the reference size without any additional asset loads.
    static Texture2D MakeSheet() {
        const int width=400, height=148;
        var page=new Texture2D(width,height,TextureFormat.RGBA32,false);
        var pixels=new Color32[width*height];
        for(int y=0;y<height;y++) for(int x=0;x<width;x++) {
            int dx=Math.Min(x,width-1-x), dy=Math.Min(y,height-1-y);
            int u=Math.Max(0,11-dx), v=Math.Max(0,11-dy);
            int d=u*u+v*v;
            if(d>121) continue;
            int edge=Math.Min(dx,dy);
            int tint=dy<18?(18-dy)/2:0;
            var ink=new Color32(255,(byte)(247-tint),(byte)(225-tint),255);
            if(edge==0 || d>100) ink=new Color32(151,95,53,255);
            else if(edge==1 || edge==6 || d>81 || (dx+dy==19 && edge>6))
                ink=new Color32(218,166,89,255);
            // A crimson swallowtail bookmark sewn over the top edge.
            int r=Math.Abs(x-37);
            if(r<=15 && y<=41+2*r/3) {
                ink=r==13 ? new Color32(248,189,104,255) :
                    new Color32((byte)(173-2*r),54,81,255);
            }
            pixels[(height-1-y)*width+x]=ink;
        }
        page.SetPixels32(pixels);
        page.wrapMode=TextureWrapMode.Clamp;
        page.Apply(false,true);
        return page;
    }

    static void Sheet(float x,float y,float s,float angle,Color tint) {
        GUI.color=tint;
        var original=GUI.matrix;
        if(angle!=0) GUIUtility.RotateAroundPivot(angle,new Vector2(x,y));
        GUI.DrawTexture(new Rect(x-200*s,y-74*s,400*s,148*s),paper);
        GUI.matrix=original;
    }

    static void Story(float x,float y,float s,float t,bool reduced) {
        // A short arrival can skip pages. Entry never depends on this clock.
        int page=reduced || t<3.4f ? 0 : t<6.8f ? 1 : 2;
        float turn=reduced || page==2 ? 0 : Mathf.SmoothStep(0,1,(t-page*3.4f-3f)/.4f);
        string word=page==0?"約束   やくそく":page==1?"風   かぜ":"星   ほし";
        string first=page==0?"「要一起去看星星哦。」":page==1?"「哎呀，风卷走了书签！」":"「追到啦！你看，满天星星！」";
        string last=page==0?"「来，拉钩！」":page==1?"「快追！它往钟楼飞了！」":"「我们的约定，算数吧？」";
        Sheet(x+4*s,y+10*s,s,2.4f,new Color(.09f,.05f,.16f,.58f));
        Sheet(x+4*s,y+5*s,s,2.4f,new Color(.86f,.72f,.68f,1));
        Sheet(x-4*s,y+3*s,s,-1.8f,new Color(.97f,.88f,.80f,1));
        Sheet(x,y,s,0,Color.white);
        if(turn>0) Sheet(x-17*turn*s,y-10*turn*s,s,-2*turn,new Color(1,1,1,1-turn));
        // Fade one inscription before revealing the next, never overlap text.
        float alpha=(page==0 ? 1 : Mathf.SmoothStep(0,1,(t-page*3.4f)/.16f))*(1-turn);
        x-=17*turn*s; y-=10*turn*s;
        var brass=new Color(.67f,.40f,.16f,alpha);
        var ink=new Color(.18f,.13f,.26f,alpha);
        Spark(x-163*s,y-50*s,14*s,new Color(1,.91f,.61f,alpha));
        Line(x-115*s,y-19*s,107*s,Mathf.Max(1,s),brass);
        Line(x+8*s,y-19*s,107*s,Mathf.Max(1,s),brass);
        Spark(x,y-19*s,8*s,brass);
        Text(x,y-43*s,296*s,Mathf.Max(1,Mathf.RoundToInt(26*s)),word,new Color(.46f,.14f,.24f,alpha),true,false);
        int size=Mathf.Max(1,Mathf.RoundToInt(22*s));
        Text(x,y+6*s,368*s,size,first,ink,false,false);
        Text(x,y+39*s,368*s,size,last,ink,false,false);
    }

    static void Text(float cx,float y,float w,int size,string text, Color tint, bool bold, bool shadow=true) {
        label.fontSize=size;
        label.fontStyle=bold?FontStyle.Bold:FontStyle.Normal;
        GUI.color=Color.white;
        var box=new Rect(Mathf.Round(cx-w/2),Mathf.Round(y-size*.85f),Mathf.Round(w),Mathf.Round(size*1.7f));
        label.normal.textColor=new Color(.05f,.035f,.19f,tint.a*.9f);
        if(shadow) GUI.Label(new Rect(box.x+1,box.y+2,box.width,box.height),text,label);
        label.normal.textColor=tint;
        GUI.Label(box,text,label);
    }
    static void Line(float x,float y,float w,float h,Color c) {
        GUI.color=c;
        GUI.DrawTexture(new Rect(x,y,w,h),Texture2D.whiteTexture);
    }
    static void Spark(float x,float y,float r,Color c) {
        GUI.color=c;
        GUI.DrawTexture(new Rect(x-r,y-r,2*r,2*r),star);
    }
    public static bool Draw(string phase, string motion, Font font) {
        if(unavailable) return false;
        if(Event.current.type!=EventType.Repaint) return true;
        Color savedColor=GUI.color;
        Matrix4x4 savedMatrix=GUI.matrix;
        try {
            if (!art) Prepare(font);
            GUI.matrix=Matrix4x4.identity;
            GUI.color=Color.white;
            float w=Screen.width,h=Screen.height;
            if(w<1 || h<1) return true;
            float scale=Mathf.Max(w/art.width,h/art.height);
            float aw=art.width*scale,ah=art.height*scale;
            float left=(w-aw)*.62f,top=(h-ah)*.30f;
            GUI.DrawTexture(new Rect(left,top,aw,ah),art);
            GUI.DrawTexture(new Rect(0,0,w,h),gradient);
            bool waiting=AwaitingMotion(phase);
            if(waiting)began=Time.realtimeSinceStartup;
            bool reduced = waiting || motion=="reduced" || motion=="none";
            float t=reduced?1:Time.realtimeSinceStartup-began;
            float s=Mathf.Min(w/1360f,h/790f);
            float x=w*.208f;
            Color gold=new Color(1,.83f,.52f,1);
            Color cream=new Color(1,.97f,.87f,1);
            if(!reduced) {
                for(int i=0;i<28;i++) {
                    float px=Mathf.Repeat(.69f+i*.618034f,1)*w+10*s*Mathf.Sin(t*.5f+i);
                    float py=h*Mathf.Repeat(i*.381f-t*(.011f+.004f*(i%4)),1);
                    float glint=.5f+.5f*Mathf.Cos(t*(.61f+i%3*.27f)+i*1.56f);
                    float alpha=Mathf.Sin(py/h*Mathf.PI)*glint;
                    Spark(px,py,s*(2+i%5+glint*3),new Color(1,.9f,.61f,alpha*.8f));
                }
                float arc=Mathf.Repeat(t*.22f,1);
                float glow=Mathf.Sin(arc*Mathf.PI);
                Spark(left+aw*(.802f-.185f*arc),top+ah*(.402f+.40f*arc-.16f*glow),
                      s*(6+glow*10),new Color(1,.94f,.63f,glow*glow));
                Spark(left+aw*.615f,top+ah*.181f,s*(9+6*Mathf.Sin(t*2)),cream);
            }
            float crest=h*.242f;
            Line(x-100*s,crest,72*s,1,gold);
            Line(x+28*s,crest,72*s,1,gold);
            Spark(x,crest,23*s,gold);
            Spark(x-108*s,crest,5*s,gold); Spark(x+108*s,crest,5*s,gold);
            Text(x,h*.337f,w*.40f,Mathf.RoundToInt(74*s),"星绊物语",cream,true);
            Text(x,h*.424f,w*.39f,Mathf.RoundToInt(25*s),"晨  曦  的  约  定",gold,false);
            Story(x,h*.608f,s,t,reduced);
            // Highlight actual service milestones, never an invented percentage.
            int stage=phase=="正在读取旅团记录"?3:phase=="正在读取冒险进度"?2:phase=="正在连接旅团"?1:0;
            string caption=stage==3?"清点伙伴的行囊":stage==2?"展开冒险地图":stage==1?"联络营地":"点亮图书馆的灯";
            float row=h*.805f;
            for (int i=0;i<4;i++) {
                float u=x+(i-1.5f)*59*s;
                if(i!=3) Line(u+11*s,row,37*s,1,new Color(1,.86f,.56f,i<stage?.84f:.3f));
                float size=(i==stage?13+2.5f*Mathf.Sin(t*3):7)*s;
                Spark(u,row,size,i<=stage?gold:new Color(.84f,.89f,1,.55f));
            }
            Text(x,h*.858f,w*.4f,Mathf.RoundToInt(18*s),caption+"…",cream,false);
            return true;
        } catch(Exception e) {
            unavailable=true;
            Debug.LogWarning("Opening fallback: "+e.GetType().Name);
            return false;
        } finally {
            GUI.matrix=savedMatrix;
            GUI.color=savedColor;
        }
    }
}
