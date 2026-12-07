using System;
using System.Collections.Generic;
using System.IO;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 const int DuelMedallionWidth=248,DuelMedallionHeight=304,DuelMedallionCacheLimit=64;
 static readonly Dictionary<string,Texture2D> duelPrintArt=new Dictionary<string,Texture2D>();
 static byte[] duelMedallionAlpha;
 static Texture2D duelMedallionBody,duelMedallionRim;
 static readonly Dictionary<(Texture2D Source,int School),Texture2D> duelMedallionArt=
  new Dictionary<(Texture2D,int),Texture2D>();
 static readonly Queue<(Texture2D Source,int School)> duelMedallionOrder=
  new Queue<(Texture2D,int)>();

 static Texture2D DuelArtworkTexture(string name){
  if(string.IsNullOrEmpty(name))return null;
  if(!duelPrintArt.TryGetValue(name,out var portrait)){
   portrait=Resources.Load<Texture2D>("CardDuel/PrintEdition/"+name);
#if UNITY_STANDALONE_WIN
   if(!portrait&&Path.GetFileName(name)==name){
    // A small Windows update can ship these same portraits alongside the existing Unity resources.
    string path=Path.Combine(Application.streamingAssetsPath,"DuelArtwork",name+".png");
    if(File.Exists(path)){
     var image=new Texture2D(2,2,TextureFormat.RGBA32,true){name=name,wrapMode=TextureWrapMode.Clamp,
      filterMode=FilterMode.Trilinear,hideFlags=HideFlags.HideAndDontSave};
     try{
      if(image.LoadImage(File.ReadAllBytes(path),false)){
       image.Apply(true,true);portrait=image;
      }
     }catch(IOException error){Debug.LogWarning("Could not load duel artwork: "+error.Message);}
     if(!portrait)Destroy(image);
    }
   }
#endif
   duelPrintArt[name]=portrait;
  }
  return ContentTexture("CardDuel/"+name,portrait);
 }

 void DrawDuelArtwork(Rect rect,JObject card,bool full=false){
  var artwork=DuelArtworkTexture((string)card["art"]);
  if(artwork){
   if(full){
    var size=GUI.matrix.MultiplyVector(Vector3.right).magnitude/GUI.matrix.MultiplyVector(Vector3.up).magnitude;
    var fit=rect;
    float width=rect.height*artwork.width/(artwork.height*size);
    if(width>rect.width)fit.height=rect.width*size*artwork.height/artwork.width;
    else fit.width=width;
    fit.center=rect.center;
    GUI.DrawTexture(fit,artwork,ScaleMode.StretchToFill,true);
   }else DrawDuelArtCrop(rect,artwork,0,1,.66f);
   return;
  }
  var atlas=ContentTexture("CardDuel/word-schools");
  int category=Math.Max(0,Array.IndexOf(DuelKinds,(string)card["category"]));
  if(!atlas){
   Fill(rect,DuelInk);
   DuelLabel(rect,DuelKinds[category],20,DuelPips[category],TextAnchor.MiddleCenter);
   return;
  }
  float panel=1f/DuelKinds.Length;
  DrawDuelArtCrop(rect,atlas,category*panel,panel,category==4?.52f:.83f);
 }

 void DrawDuelArtCrop(Rect rect,Texture2D texture,float start,float panel,float verticalFocus){
  var matrix=GUI.matrix;
  float aspect=rect.width*matrix.MultiplyVector(Vector3.right).magnitude/
   (rect.height*matrix.MultiplyVector(Vector3.up).magnitude);
  float width=Mathf.Min(panel,texture.height*aspect/texture.width);
  float height=Mathf.Min(1,texture.width*panel/aspect/texture.height);
  GUI.DrawTextureWithTexCoords(rect,texture,new Rect(start+(panel-width)/2,(1-height)*verticalFocus,width,height));
 }

 void DrawDuelCardFrame(Rect rect,JObject card,bool field,Color edge){
  if(Event.current.type!=EventType.Repaint)return;
  if(!field){
   float fine=DuelViewWidth(1.4f),inset=DuelViewWidth(3.5f);
   DuelRounded(new Rect(rect.x+fine,rect.y+3,rect.width,rect.height),new Color(.012f,.018f,.033f,.72f),8);
   DuelRounded(rect,Color.Lerp(DuelGlass,edge,.86f),8);
   DuelRounded(new Rect(rect.x+fine,rect.y+1.4f,rect.width-2*fine,rect.height-2.8f),
    new Color(.025f,.051f,.073f,.99f),6.6f);
   DrawDuelArtwork(new Rect(rect.x+inset,rect.y+4.5f,rect.width-2*inset,rect.height-39),card);
   var glint=Color.Lerp(DuelGlass,DuelGold,.71f);
   Fill(new Rect(rect.xMax-inset-DuelViewWidth(9),rect.y+2.7f,DuelViewWidth(8),.9f),glint);
   Fill(new Rect(rect.x+inset,rect.yMax-2.9f,DuelViewWidth(8),.9f),glint);
   return;
  }

  PrepareDuelMedallionMasks();
  var art=DuelMedallionArtwork(card);
  DrawDuelMedallionTexture(new Rect(rect.x,rect.y+4,rect.width,rect.height),duelMedallionBody,
   new Color(.008f,.016f,.036f,.66f));
  DrawDuelMedallionTexture(rect,duelMedallionBody,new Color(.044f,.079f,.126f,.99f));
  if(art){
   float inset=DuelViewWidth(3.2f);
   var portrait=new Rect(rect.x+inset,rect.y+3.4f,rect.width-2*inset,rect.height-6.8f);
   DrawDuelMedallionTexture(portrait,art,Color.white);
  }else{
   int school=Math.Max(0,Array.IndexOf(DuelKinds,(string)card["category"]));
   DuelLabel(rect,DuelKinds[school],17,DuelPips[school],TextAnchor.MiddleCenter);
  }
  DrawDuelMedallionTexture(rect,duelMedallionRim,Color.Lerp(edge,DuelGold,.22f));
 }

 void DrawDuelFieldStatToken(Rect rect,bool health){
  var accent=health?new Color(1f,.61f,.51f):new Color(.53f,.81f,1f);
  var face=health?new Color(.34f,.057f,.12f):new Color(.06f,.19f,.37f);
  float round=rect.height*.5f,fine=DuelViewWidth(1.8f);
  DuelRounded(new Rect(rect.x,rect.y+2,rect.width,rect.height),new Color(.009f,.019f,.034f,.91f),round);
  DuelRounded(rect,accent,round);
  DuelRounded(new Rect(rect.x+fine,rect.y+1.8f,rect.width-2*fine,rect.height-3.6f),face,round-1.8f);
 }

 static void DrawDuelMedallionTexture(Rect rect,Texture2D texture,Color tint){
  var previous=GUI.color;
  GUI.color=previous*tint;
  GUI.DrawTexture(rect,texture,ScaleMode.StretchToFill,true);
  GUI.color=previous;
 }

 static void PrepareDuelMedallionMasks(){
  if(duelMedallionBody&&duelMedallionRim)return;
  const int width=DuelMedallionWidth,height=DuelMedallionHeight;
  duelMedallionAlpha=new byte[width*height];
  var silhouette=new Color32[duelMedallionAlpha.Length];
  var rim=new Color32[duelMedallionAlpha.Length];
  for(int y=0;y<height;y++){
   float top=1-(y+.5f)/height;
   float wing=.5f;
   if(top<.27f){
    float arc=1-top/.27f;
    wing*=Mathf.Sqrt(Mathf.Max(0,1-arc*arc));
   }else if(top>.70f){
    float taper=Mathf.InverseLerp(.70f,1,top);
    wing=Mathf.Lerp(.5f,.014f,taper*taper);
   }
   for(int x=0;x<width;x++){
    float distance=(wing-Mathf.Abs((x+.5f)/width-.5f))*width;
    byte alpha=(byte)Mathf.RoundToInt(255*Mathf.Clamp01(distance*.5f));
    duelMedallionAlpha[y*width+x]=alpha;
    silhouette[y*width+x]=new Color32(255,255,255,alpha);
   }
  }
  for(int y=0;y<height;y++)
   for(int x=0;x<width;x++){
    int p=y*width+x;
    int inner=Math.Min(Math.Min(DuelMedallionAlphaAt(x-4,y),DuelMedallionAlphaAt(x+4,y)),
     Math.Min(DuelMedallionAlphaAt(x,y-4),DuelMedallionAlphaAt(x,y+4)));
    rim[p]=new Color32(255,255,255,(byte)Math.Max(0,duelMedallionAlpha[p]-inner));
   }
  duelMedallionBody=DuelMedallionMask("Duel medallion silhouette",silhouette);
  duelMedallionRim=DuelMedallionMask("Duel medallion rim",rim);
 }

 static int DuelMedallionAlphaAt(int x,int y){
  return x>=0&&x<DuelMedallionWidth&&y>=0&&y<DuelMedallionHeight?duelMedallionAlpha[y*DuelMedallionWidth+x]:0;
 }

 static Texture2D DuelMedallionMask(string name,Color32[] pixels){
  var texture=new Texture2D(DuelMedallionWidth,DuelMedallionHeight,TextureFormat.RGBA32,false){
   name=name,wrapMode=TextureWrapMode.Clamp,filterMode=FilterMode.Bilinear,hideFlags=HideFlags.HideAndDontSave
  };
  texture.SetPixels32(pixels);
  texture.Apply(false,true);
  return texture;
 }

 static Texture2D DuelMedallionArtwork(JObject card){
  string art=(string)card["art"];
  var source=DuelArtworkTexture(art);
  int school=-1;
  if(!source){
   source=ContentTexture("CardDuel/word-schools");
   school=Math.Max(0,Array.IndexOf(DuelKinds,(string)card["category"]));
  }
  if(!source)return null;
  var key=(Source:source,School:school);
  if(duelMedallionArt.TryGetValue(key,out var cached))return cached;

  // The crop is shared by every unit using this source, regardless of its position or state.
  const int width=DuelMedallionWidth,height=DuelMedallionHeight;
  float span=school<0?1:1f/DuelKinds.Length;
  float start=school<0?0:school*span;
  float focus=school<0?.66f:school==4?.52f:.83f;
  float aspect=width/(float)height;
  float uvWidth=Mathf.Min(span,source.height*aspect/source.width);
  float uvHeight=Mathf.Min(1,source.width*span/aspect/source.height);
  var target=RenderTexture.GetTemporary(width,height,0,RenderTextureFormat.ARGB32);
  var previous=RenderTexture.active;
  var masked=new Texture2D(width,height,TextureFormat.RGBA32,true){
   name="Masked duel card portrait",wrapMode=TextureWrapMode.Clamp,filterMode=FilterMode.Trilinear,
   hideFlags=HideFlags.HideAndDontSave
  };
  try{
   Graphics.Blit(source,target,new Vector2(uvWidth,uvHeight),new Vector2(start+(span-uvWidth)*.5f,(1-uvHeight)*focus));
   RenderTexture.active=target;
   masked.ReadPixels(new Rect(0,0,width,height),0,0,false);
   var pixels=masked.GetPixels32();
   for(int y=0;y<height;y++){
    float opacity=Mathf.Lerp(.57f,1,Mathf.SmoothStep(0,1,y/(height*.32f)));
    for(int x=0;x<width;x++){
     int p=y*width+x;
     pixels[p].a=(byte)Mathf.RoundToInt(pixels[p].a*(duelMedallionAlpha[p]/255f)*opacity);
    }
   }
   masked.SetPixels32(pixels);
   masked.Apply(true,true);
  }catch(UnityException error){
   Destroy(masked);
   masked=null;
   Debug.LogWarning("Could not mask duel portrait: "+error.Message);
  }finally{
   RenderTexture.active=previous;
   RenderTexture.ReleaseTemporary(target);
  }
  if(duelMedallionOrder.Count>=DuelMedallionCacheLimit){
   var oldest=duelMedallionOrder.Dequeue();
   if(duelMedallionArt[oldest])Destroy(duelMedallionArt[oldest]);
   duelMedallionArt.Remove(oldest);
  }
  duelMedallionArt.Add(key,masked);
  duelMedallionOrder.Enqueue(key);
  return masked;
 }
}
