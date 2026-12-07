using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 JObject managedContent;
 static Brigade contentClient;
 static Texture2D ContentTexture(string resource,Texture2D original=null){
  if(contentClient!=null){
   var replacement=contentClient.ManagedTexture((string)contentClient.managedContent?["resource_overrides"]?[resource]);
   if(replacement)return PageStudioSource(replacement,"content:"+(string)contentClient.managedContent["resource_overrides"][resource],resource);
  }
  return PageStudioSource(original?original:Resources.Load<Texture2D>(resource),resource);
 }
 static AudioClip ContentAudio(string resource){
  string id=(string)contentClient?.managedContent?["resource_overrides"]?[resource];
  var clip=contentClient?.ManagedAudio(id);
  return clip?clip:Resources.Load<AudioClip>(resource);
 }
 AudioClip ManagedAudio(string id,string pinned=null,string bundle=null){
  string filename=pinned??(string)managedContent?["assets"]?[id??""]?["file"];
  if(!string.IsNullOrEmpty(filename)&&filename.EndsWith(".wav",StringComparison.Ordinal)&&Path.GetFileName(filename)==filename){
   try{
    byte[] wav=File.ReadAllBytes(Path.Combine(bundle??Path.GetDirectoryName(managedPack),"blobs",filename));
    // Audio imports are normalized to a standard 44-byte PCM16 WAV header.
    int channels=BitConverter.ToInt16(wav,22),rate=BitConverter.ToInt32(wav,24),length=BitConverter.ToInt32(wav,40)/2;
    if(channels<1||channels>2||length<1||length>(wav.Length-44)/2)return null;
    var samples=new float[length];
    for(int i=0;i<length;i++)samples[i]=BitConverter.ToInt16(wav,44+2*i)/32768f;
    var clip=AudioClip.Create(id,length/channels,channels,rate,false);
    clip.SetData(samples,0);
    return clip;
   }catch(IOException){}
  }
  return null;
 }
 string managedPack,managedPreview,managedFrame;
 DateTime managedWritten;
 readonly Dictionary<string,Texture2D> managedImages=new Dictionary<string,Texture2D>();
 Texture2D managedStamp;
 string managedStampKey;
 bool managedHomeDrawn;

 void InitializeManagedContent(){
  contentClient=this;
  managedPack=managedPack??Environment.GetEnvironmentVariable("YL_CONTENT_PACK");
  managedPreview=Environment.GetEnvironmentVariable("YL_CONTENT_LIVE");
  managedFrame=Environment.GetEnvironmentVariable("YL_CONTENT_FRAME");
  RefreshManagedContent();
  RegisterManagedCharacters();
  if(!string.IsNullOrEmpty(managedPreview)&&!string.IsNullOrEmpty(managedFrame)){
   Application.runInBackground=true;
   StartCoroutine(ManagedPreviewFrames());
  }
 }

 void RefreshManagedContent(){
  string path=string.IsNullOrEmpty(managedPreview)?managedPack:managedPreview;
  if(string.IsNullOrEmpty(path)||!File.Exists(path))return;
  try{
   var stamp=File.GetLastWriteTimeUtc(path);
   if(managedContent!=null&&stamp==managedWritten)return;
   var next=JObject.Parse(File.ReadAllText(path));
   if((int?)next["schema"]!=1)return;
   if(pageStudioDirectory!=null&&managedContent!=null&&
      JToken.DeepEquals(managedContent["assets"],next["assets"])&&
      JToken.DeepEquals(managedContent["resource_overrides"],next["resource_overrides"])&&
      JToken.DeepEquals(managedContent["home"],next["home"])&&
      JToken.DeepEquals(managedContent["builtin"],next["builtin"])){
    managedContent["ui_edits"]=next["ui_edits"]?.DeepClone();
    managedWritten=stamp;
    return;
   }
   bool refresh=managedContent!=null&&!string.IsNullOrEmpty(managedPreview);
   foreach(var texture in managedImages.Values){if(texture)Destroy(texture);}
   managedImages.Clear();
   managedContent=next;
   managedWritten=stamp;
   buildDetails=null;
   if(refresh&&studioPreview?["ubSequence"]==null){
    homeGradient=null;
    homeIcons.Clear();
    foreach(var target in enlargedIcons.Values){if(target){target.Release();Destroy(target);}}
    enlargedIcons.Clear();
    Array.Clear(homeMotion,0,homeMotion.Length);
    LoadHomePortrait();
    LoadContentHeroTextures();
   }
  }catch(IOException){}catch(Newtonsoft.Json.JsonException){}
 }

 IEnumerator ManagedPreviewFrames(){
  DateTime captured=DateTime.MinValue;
  Vector2Int capturedSize=Vector2Int.zero;
  while(true){
   yield return new WaitForSecondsRealtime(.32f);
   RefreshManagedContent();
   if(!managedHomeDrawn||busy||Screen.width<32||Screen.height<32)continue;
   var size=new Vector2Int(Screen.width,Screen.height);
   if(captured==managedWritten&&capturedSize==size&&File.Exists(managedFrame))continue;
   yield return new WaitForEndOfFrame();
   var screenshot=new Texture2D(size.x,size.y,TextureFormat.RGB24,false);
   var previous=RenderTexture.active;
   try{
    // Read the completed GUI frame only on an edit or resize, avoiding native
    // ScreenCapture swapchain capture while the background preview is occluded.
    RenderTexture.active=null;
    screenshot.ReadPixels(new Rect(0,0,size.x,size.y),0,0,false);
    screenshot.Apply(false,false);
    var tmp=managedFrame+".tmp";
    File.WriteAllBytes(tmp,screenshot.EncodeToPNG());
    if(File.Exists(managedFrame))File.Replace(tmp,managedFrame,null);
    else File.Move(tmp,managedFrame);
    captured=managedWritten;
    capturedSize=size;
   }catch(IOException){}
   finally{RenderTexture.active=previous;Destroy(screenshot);}
  }
 }

 Texture2D ManagedTexture(string id){
  if(string.IsNullOrEmpty(id)||managedContent==null)return null;
  string filename=(string)managedContent["assets"]?[id]?["file"];
  if(string.IsNullOrEmpty(filename)||Path.GetFileName(filename)!=filename)return null;
  if(managedImages.TryGetValue(id,out var cached))return cached;
  try{
   string path=Path.Combine(Path.GetDirectoryName(string.IsNullOrEmpty(managedPreview)?managedPack:managedPreview),"blobs",filename);
   var texture=new Texture2D(2,2,TextureFormat.RGBA32,false);
   if(!texture.LoadImage(File.ReadAllBytes(path),true)){Destroy(texture);return null;}
   texture.wrapMode=TextureWrapMode.Clamp;
   managedImages[id]=texture;
   return PageStudioSource(texture,"content:"+id);
  }catch(IOException){return null;}
 }

 JObject ManagedCharacter(string id){
  return ManagedCharacters().FirstOrDefault(row=>"CONTENT_CHAR_"+((string)row["id"]).ToUpperInvariant()==id);
 }

 IEnumerable<JObject> ManagedCharacters(){
  return (managedContent?["characters"] as JArray??new JArray()).OfType<JObject>()
   .Concat((managedContent?["compatibility"]?["characters"] as JArray??new JArray()).OfType<JObject>());
 }

 void RegisterManagedCharacters(){
  foreach(var skin in Skins.Take(7)){
   var edits=managedContent?["builtin"]?["characters"]?[skin.member];
   skin.name=(string)edits?["name"]??skin.name;
  }
  var rows=ManagedCharacters().ToArray();
  if(rows.Length==0){heroNames=Skins.Select(s=>s.name).ToArray();return;}
  var managed=rows.Select(row=>{
   string id="CONTENT_CHAR_"+((string)row["id"]).ToUpperInvariant();
   return new Skin(id,id,(string)row["name"],null,"content:"+id){managedPosition=(string)row["position"],managedAffinity=(string)row["affinity"]};
  });
  Skins=Skins.Take(7).Concat(managed).Concat(Skins.Skip(Skins.Length-1)).ToArray();
  heroNames=Skins.Select(s=>s.name).ToArray();
  roles=Skins.Select((s,i)=>i<7?rosterRoles[RoleIndex(i)+1]:i==Skins.Length-1?"未配置":
   (string)ManagedCharacter(s.member)?["position"]=="front"?"突击":(string)ManagedCharacter(s.member)?["position"]=="back"?"治疗":"守护").ToArray();
 }

 Texture2D ManagedMemberArt(int actor,string role){
  if(actor<0||actor>=Skins.Length-1)return null;
  if(actor<7)return ManagedTexture((string)managedContent?["builtin"]?["characters"]?[Skins[actor].member]?[role]);
  return ManagedTexture((string)ManagedCharacter(Skins[actor].member)?[role]);
 }

 void LoadContentHeroTextures(){
  heroes=Skins.Select((skin,index)=>{
   var portrait=ManagedMemberArt(index,"portrait");
   return portrait?portrait:skin.resource==null?null:ContentTexture(skin.resource);
  }).ToArray();
 }

 bool HasManagedHome=>(bool?)managedContent?["home_override"]==true;
 bool ManagedDockHere=>HasManagedHome&&!desk&&!labyrinthOpen&&!equipmentOpen&&formationReturnStage<0;
 string ManagedRevision=>(string)managedContent?["revision"]??"内置内容";

 void WithHomeRect(Rect source,Rect target,Action render){
  var saved=GUI.matrix;
  GUI.matrix=saved*Matrix4x4.Translate(new Vector3(target.x,target.y,0))
   *Matrix4x4.Scale(new Vector3(target.width/source.width,target.height/source.height,1))
   *Matrix4x4.Translate(new Vector3(-source.x,-source.y,0));
  try{render();}finally{GUI.matrix=saved;}
 }

 void DrawManagedHome(){
  managedHomeDrawn=true;
  var saved=GUI.matrix;GUI.matrix=HomeMatrix();
  try{
   foreach(var item in ((JArray)managedContent["home"]).Where(row=>(bool?)row["visible"]==true).OrderBy(row=>(int)row["z"])){
    var v=item["rect"];
    var r=new Rect((int)v[0],(int)v[1],(int)v[2],(int)v[3]);
    string kind=(string)item["kind"],caption=(string)item["label"],action=(string)item["action"];
    string icon=((string)item["resource"]??"").Replace("HomeDock/","");
    var texture=ManagedTexture((string)item["asset"]);
    switch(kind){
     case "background":
      if(!texture)texture=ContentTexture("ArtV1/bg-home-v1");
      if(texture)UiTexture(r,texture,ScaleMode.ScaleAndCrop);
      break;
     case "portrait":
      if(!texture){
       var row=ManagedCharacter(Skins[homeHero].member);
       if(row!=null)texture=ManagedTexture((string)row["portrait"]);
      }
      if(texture)UiTexture(r,texture,ScaleMode.ScaleToFit);
      else WithHomeRect(new Rect(260,110,740,550),r,()=>{
       float ease=Mathf.Clamp01((Now-heroChanged)/.23f);
       if(ease<1)DrawHomeStanding(previousHero,1-ease,-24*ease);
       DrawHomeStanding(homeHero,ease,24*(1-ease));
      });
      if(HomeHit(r,caption))ManagedHomeAction(action);
      break;
     case "stats":
      WithHomeRect(new Rect(14,16,419,87),r,HomeStats);
      break;
     case "review":
      Sheet(r,paper);
      bool resume=HasExpedition();
      Type(new Rect(r.x,r.y,r.width,r.height*.48f),resume?"继续已保存的战斗":caption,18,navy);
      Type(new Rect(r.x,r.y+r.height*.49f,r.width,r.height*.45f),resume?ActiveStageLabel():quickReviewInfo,12,sky);
      if(HomeHit(r,caption))ManagedHomeAction(action);
      break;
     case "member":
      if(texture)UiTexture(r,texture,ScaleMode.ScaleToFit);
      else DrawCultureCard(r,homeHero,true);
      var plate=new Rect(r.x,r.yMax-27,r.width,27);
      Fill(plate,new Color(.09f,.13f,.21f,.8f));Caption(plate,caption,16);
      if(HomeHit(r,caption))ManagedHomeAction(action);
      break;
     case "banner":
      DrawManagedBanner(r,texture,action);
      break;
     case "dock":
      WithHomeRect(new Rect(24,609,1232,111),r,DrawDockContents);
      break;
     case "image":
      if(texture)UiTexture(r,texture,ScaleMode.ScaleToFit);
      if(!string.IsNullOrEmpty(action)&&HomeHit(r,caption))ManagedHomeAction(action);
      break;
     case "text":
      Type(r,caption,Mathf.Clamp((int)r.height/2,12,42),Color.white);
      if(!string.IsNullOrEmpty(action)&&HomeHit(r,caption))ManagedHomeAction(action);
      break;
     default:
      DrawManagedButton(r,caption,action,icon,texture,(string)item["id"]);
      break;
    }
   }
   DrawHomeGreeting();DrawPlayerProfile();
  }finally{GUI.matrix=saved;}
 }

 void DrawManagedBanner(Rect r,Texture2D art,string action){
  int page=homeBannerPage%3;
  string heading=page==0?"主线地图":page==1?"记忆召唤":"学习记录";
  if(!art&&page==0)art=homeAdventure;
  var image=new Rect(r.x,r.y,r.width,r.height*.68f);
  if(art)UiTexture(image,art,ScaleMode.ScaleToFit);
  else Stamp(image,page==1?"strength":"book");
  var titleArea=new Rect(r.x,r.y+r.height*.71f,r.width,r.height*.27f);
  Fill(titleArea,new Color(.10f,.17f,.29f,.91f));Type(titleArea,heading,22,Color.white);
  if(HomeHit(titleArea,heading)||HomeHit(new Rect(r.x,r.y,r.width,r.height*.52f),heading))
   ManagedHomeAction(page==0?action:page==1?"gacha":"records");
  for(int i=0;i<3;i++){
   var dot=new Rect(r.x+r.width*(.30f+i*.17f),r.y+r.height*.57f,r.width*.12f,r.height*.12f);
   DrawCircle(dot,i==page?Color.white:sky);
   if(HomeHit(dot,"推荐第 "+(i+1)+" 页"))homeBannerPage=i;
  }
 }

 void DrawManagedButton(Rect r,string caption,string action,string icon,Texture2D art,string id){
  bool clicked;
  if(string.IsNullOrEmpty(icon)&&!art)clicked=HudButton(r,caption);
  else{
   managedStamp=art;managedStampKey=string.IsNullOrEmpty(icon)?"content-custom":icon;
   try{
    if(r.width>120){
     Sheet(r,paper);
     var size=Mathf.Min(r.height-4,r.width*.4f);
     Stamp(new Rect(r.x+3,r.y+2,size,size),managedStampKey);
     Type(new Rect(r.x+size+6,r.y,r.width-size-6,r.height),caption,21,navy);
     clicked=HomeHit(r,caption);
    }else{
     bool selected=false;
     WithHomeRect(new Rect(0,0,70,76),r,()=>{selected=Medallion(new Rect(0,0,70,76),managedStampKey,caption,action!="inspect");});
     clicked=selected;
    }
   }finally{managedStamp=null;managedStampKey=null;}
  }
  if(id=="gacha")RedDot(new Rect(r.xMax-25,r.y,24,19),HomeCounter("gacha_tickets"),true);
  if(id=="missions")RedDot(new Rect(r.xMax-25,r.y,24,19),HomeCounter("missions_claimable"),true);
  if(id=="growth")RedDot(new Rect(r.xMax-15,r.y,12,12),HomeCounter("growth_ready"));
  if(clicked)ManagedHomeAction(action);
 }

 void ManagedHomeAction(string action){
  switch(action){
   case "home":Visit("主页");break;
   case "settings":OpenSettingsHub();break;
   case "characters":Visit("角色");break;
   case "party":Visit("角色");rosterOpen=false;culturePage=2;break;
   case "adventure":Visit("冒险");break;
   case "dawn":OpenLabyrinth();break;
   case "study":Visit("词卡");break;
   case "records":Visit("学习报告");break;
   case "journal":Visit("手记");break;
   case "gacha":OpenEquipmentInventory(4);break;
   case "calendar":OpenHomePanel(HomePanel.Calendar);break;
   case "materials":OpenHomePanel(HomePanel.Resources);break;
   case "board":OpenHomePanel(HomePanel.Display);break;
   case "greet":GreetHome();break;
   case "previous":ChangeHomeHero(-1);break;
   case "next":ChangeHomeHero(1);break;
   case "inspect":viewingHome=true;break;
   case "review":
    if(HasExpedition())ResumeExpedition();
    else if(quickReviewNotes==0)OpenStudyScope(false);
    else StartCoroutine(StartHomeReview());
    break;
  }
 }

 int managedAdventureIndex,managedAdventureArea;
 Vector2 managedAdventureScroll;
 void DrawManagedAdventure(){
  var routes=managedContent?["adventure"] as JArray;
  if(routes==null||routes.Count==0){questPage=0;return;}
  managedAdventureIndex=Mathf.Clamp(managedAdventureIndex,0,routes.Count-1);
  var route=routes[managedAdventureIndex];
  if(Tile(new Rect(19,23,138,51),"返回冒险")){questPage=0;return;}
  Type(new Rect(172,20,723,53),"冒险路线 · "+(string)route["name"],27,Color.white);
  if(routes.Count>1&&Tile(new Rect(962,22,215,52),"下一条路线")){
   managedAdventureIndex=(managedAdventureIndex+1)%routes.Count;managedAdventureArea=0;managedAdventureScroll=Vector2.zero;
  }
  var all=route["nodes"].ToArray();
  int maxArea=all.Max(n=>(int?)n["area"]??0);
  for(int area=0;area<=maxArea;area++)
   if(Tile(new Rect(28+area*145,87,130,42),"区域 "+(area+1),managedAdventureArea==area)){
    managedAdventureArea=area;managedAdventureScroll=Vector2.zero;
   }
  var art=ManagedTexture((string)route["art"]);
  if(art)UiTexture(new Rect(19,145,1162,518),art,ScaleMode.ScaleAndCrop);
  else Fill(new Rect(19,145,1162,518),new Color(.10f,.19f,.31f));
  var nodes=all.Where(n=>((int?)n["area"]??0)==managedAdventureArea).ToArray();
  float w=Mathf.Max(1140,230+nodes.Max(n=>(int)n["column"])*196);
  float h=Mathf.Max(500,120+nodes.Max(n=>(int)n["row"])*87);
  managedAdventureScroll=GUI.BeginScrollView(new Rect(26,148,1148,510),managedAdventureScroll,new Rect(0,0,w,h));
  Func<JToken,Vector2> point=n=>new Vector2(115+(int)n["column"]*196,61+(int)n["row"]*87);
  foreach(var n in nodes)foreach(var target in n["next"]){
   var destination=nodes.FirstOrDefault(o=>(string)o["id"]==(string)target);
   if(destination!=null)Stroke(point(n),point(destination),4,new Color(.48f,.74f,.97f));
  }
  foreach(var n in nodes){
   string sid="CONTENT_STAGE_"+((string)route["id"]).ToUpperInvariant()+"."+((string)n["id"]).ToUpperInvariant();
   int index=stages==null?-1:Array.FindIndex(stages,stage=>stage.stage_id==sid);
   var pos=point(n);bool unlocked=index>=0&&stages[index].unlocked;
   if(Tile(new Rect(pos.x-82,pos.y-28,164,56),(string)n["name"],unlocked,unlocked))OpenStageDetails(index);
  }
  GUI.EndScrollView();
 }
}

