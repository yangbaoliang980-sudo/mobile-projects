using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 const float UbWidth=1200, UbHeight=415;
 string ubEditorDirectory, ubLastStamp;
 JObject ubEditorCommand;
 float ubPanelTick,ubPanelTime,ubPanelLastCue=-1;
 bool ubPanelPaused,ubUseOriginal;
 Texture2D ubTrail;
 readonly Dictionary<string,AudioClip> ubAudio=new Dictionary<string,AudioClip>();

 void StartUbSequencePreview(){
  if(studioPreview?["ubSequence"]==null)return;
  ubPanelTime=Time.realtimeSinceStartup;
  ubEditorDirectory=Environment.GetEnvironmentVariable("YL_UB_DIRECTORY");
  if(!string.IsNullOrEmpty(ubEditorDirectory))StartCoroutine(WatchUbEditor());
 }

 static float UbNumber(JToken item,string key,float fallback=0)=>(float?)item?[key]??fallback;
 static float UbPresentationOpacity(JToken sequence,int frame){
  if(frame>=UbNumber(sequence,"duration",1))return 0;
  if(sequence?["cinema"]!=null&&frame>=UbNumber(sequence["cinema"],"returnAt"))return 0;
  if(sequence?["cinema"]?["fieldAt"]!=null&&frame>=UbNumber(sequence["cinema"],"fieldAt"))return 0;
  var transitions=UbRows(sequence,"tracks").FirstOrDefault(track=>(string)track["kind"]=="transition");
  if(transitions!=null)return UbTransitionOpacity(transitions,frame);
  float entering=UbNumber(sequence,"fadeIn"),leaving=UbNumber(sequence,"fadeOut");
  float start=entering>0?Mathf.SmoothStep(0,1,frame/entering):1;
  float end=leaving>0?Mathf.SmoothStep(0,1,(UbNumber(sequence,"duration",1)-1-frame)/leaving):1;
  return Mathf.Min(start,end);
 }
 static float UbTransitionOpacity(JToken track,int frame){
  var clip=UbActive(track,frame);
  return clip==null?1:Mathf.Clamp01(UbChannel(clip,"opacity",frame-UbNumber(clip,"start"),100)/100);
 }
 static IEnumerable<JToken> UbRows(JToken item,string key)=>item?[key] as JArray??new JArray();
 static JToken UbActive(JToken track,int frame)=>UbRows(track,"clips").FirstOrDefault(
     clip=>(bool?)clip["muted"]!=true&&frame>=UbNumber(clip,"start")&&frame<UbNumber(clip,"end"));

 static int UbGuardFrames(JToken scene)=>(int?)scene?["cinema"]?["fieldGuardFrames"]??0;
 static int UbFieldAt(JToken cinema)=>(int?)cinema?["fieldAt"]??(int?)cinema?["returnAt"]??0;
 static float UbPartsScale(JToken clip)=>clip?["sourceCanvas"]==null?1f:250f/UbNumber(clip,"sourceCanvas",320);
 static JToken ActiveFieldHandoff(JToken scene,int frame){
  var track=UbRows(scene,"tracks").FirstOrDefault(t=>(string)t["id"]=="workbench-field-handoff"&&
   (string)t["binding"]?["role"]=="caster");
  if(UbGuardFrames(scene)<=0&&(bool?)track?["replacesCaster"]!=true)return null;
  return UbActive(track,frame);
 }

 static float UbChannel(JToken clip,string field,float at,float fallback=0){
  JToken before=null;
  foreach(var key in UbRows(clip,"keys")){
   if(key[field]==null)continue;
   float moment=UbNumber(key,"at");
   if(moment>at){
    float previous=(float?)before?[field]??fallback;
    if(before==null||((string)before["ease"])=="hold")return previous;
    float p=Mathf.InverseLerp(UbNumber(before,"at"),moment,at);
    if((string)before["ease"]=="smooth")p=Mathf.SmoothStep(0,1,p);
    return Mathf.Lerp(previous,UbNumber(key,field),p);
   }
   before=key;
  }
  return (float?)before?[field]??fallback;
 }

 Texture2D UbTexture(JToken data,string bundle,bool original){
  var source=(string)data?["source"];
  var texture=MotionTexture((string)data?["asset"],(string)data?["file"],bundle);
  return texture?texture:string.IsNullOrEmpty(source)?null:original?Resources.Load<Texture2D>(source):ContentTexture(source);
 }

 Unit UbBound(JToken binding,Frame frame,Unit caster,string mainTarget){
  if(binding==null||caster==null||frame?.units==null)return null;
  var units=frame.units.Where(unit=>unit.hp>0);
  switch((string)binding["role"]){
   case "caster":return caster;
   case "specific":return units.FirstOrDefault(unit=>unit.unit_id==(string)binding["unit"]||
    unit.definition_id==(string)binding["unit"]||unit.studio_identity==(string)binding["unit"]);
   case "target":
    return string.IsNullOrEmpty(mainTarget)?units.OrderBy(unit=>unit.slot).FirstOrDefault(unit=>unit.side!=caster.side):
     frame.units.FirstOrDefault(unit=>unit.unit_id==mainTarget);
   case "enemy":return units.Where(unit=>unit.side!=caster.side).OrderBy(unit=>unit.slot)
    .Skip((int)UbNumber(binding,"index",1)-1).FirstOrDefault();
   case "ally":return units.Where(unit=>unit.side==caster.side&&unit.unit_id!=caster.unit_id).OrderBy(unit=>unit.slot)
    .Skip((int)UbNumber(binding,"index",1)-1).FirstOrDefault();
   default:return null;
  }
 }

 void DrawUbParts(JToken clip,float time,string bundle,bool original){
  var matrices=new Dictionary<string,Matrix4x4>();
  var tints=new Dictionary<string,float>();
  var baseMatrix=GUI.matrix;
  var originalTint=GUI.color;
  foreach(var part in UbRows(clip,"parts")){
   var parent=(string)part["parent"]??"";
   var root=matrices.TryGetValue(parent,out var previous)?previous:baseMatrix;
   var point=new Vector3(UbChannel(part,"x",time),UbChannel(part,"y",time),0);
   var rest=UbRows(clip,"restParts").FirstOrDefault(row=>(string)row["id"]==(string)part["id"]);
   if(rest!=null){
    float canvas=UbNumber(clip,"sourceCanvas");
    float x=canvas*UbNumber(rest,"pivotX")/100,y=canvas*UbNumber(rest,"pivotY")/100;
    point+=new Vector3(x-Mathf.Round(x),y-Mathf.Round(y),0);
   }
   var zoom=UbChannel(part,"scale",time,100)/100;
   GUI.matrix=root*Matrix4x4.TRS(point,Quaternion.Euler(0,0,UbChannel(part,"angle",time)),new Vector3(zoom,zoom,1));
   float alpha=UbChannel(part,"opacity",time,100)/100*(tints.TryGetValue(parent,out var a)?a:1);
   matrices[(string)part["id"]]=GUI.matrix;tints[(string)part["id"]]=alpha;
  }
  foreach(var part in UbRows(clip,"parts").OrderBy(part=>(int?)part["z"]??0)){
   var id=(string)part["id"];
   var texture=UbTexture(part,bundle,original);
   if(texture){
    GUI.color=originalTint*new Color(1,1,1,tints[id]);
    float x=texture.width*UbNumber(part,"pivotX",50)/100,y=texture.height*UbNumber(part,"pivotY",50)/100;
    // IMGUI clips a DrawTexture rectangle against the active group before it is transformed.
    // Keep its local rect inside the stage and put the pivot offset in the bone transform.
    const float drawX=400,drawY=100;
    GUI.matrix=matrices[id]*Matrix4x4.Translate(new Vector3(-x-drawX,-y-drawY,0));
    UiTexture(new Rect(drawX,drawY,texture.width,texture.height),texture);
   }
  }
  GUI.color=originalTint;GUI.matrix=baseMatrix;
 }

 static bool UbUnchangedCutouts(JToken clip,float time,JToken[] parts){
  var original=UbRows(clip,"restParts").ToArray();
  if(original.Length==0||original.Length!=parts.Length)return false;
  int canvas=(int)UbNumber(clip,"sourceCanvas");
  for(int i=0;i<parts.Length;i++){
   var part=parts[i];var rest=original[i];
   if(!string.IsNullOrEmpty((string)part["parent"])||(string)part["id"]!=(string)rest["id"]||
      (string)part["asset"]!=(string)rest["asset"]||UbNumber(part,"z")!=UbNumber(rest,"z")||
      UbNumber(part,"pivotX",50)!=UbNumber(rest,"pivotX")||UbNumber(part,"pivotY",50)!=UbNumber(rest,"pivotY")||
      UbChannel(part,"angle",time)!=0||UbChannel(part,"scale",time,100)!=100||UbChannel(part,"opacity",time,100)!=100)
    return false;
   float x=Mathf.Round(canvas*UbNumber(rest,"pivotX")/100)-canvas/2;
   float y=Mathf.Round(canvas*UbNumber(rest,"pivotY")/100)-canvas;
   if(UbChannel(part,"x",time)!=x||UbChannel(part,"y",time)!=y)return false;
  }
  return true;
 }

 readonly Dictionary<string,int> ubPoseProofFrame=new Dictionary<string,int>();

 bool DrawBoundCinemaPose(Unit actor,string pose,float at,Vector2 point,float height,bool mirror){
  var owners=session?.admission?.party?.studio_motion;
  if(owners==null||!owners.TryGetValue(actor.unit_id,out var owner)||(string)owner.rig2d?["contactClock"]!="receipt-v3")return false;
  if(owner.clips==null||!owner.clips.TryGetValue(StudioPoseSlot(owner,actor,pose),out var action)||action.frames==null||action.frames.Length==0)return false;
  int duration=Math.Max(1,action.frames.Sum(f=>f.ticks));
  int tick=Math.Max(0,Mathf.FloorToInt(at));
  tick=pose=="idle"||pose=="run"?tick%duration:Math.Min(tick,duration-1);
  if(!DrawMotionSprite(action.frames,tick,point,height,owner.bundle,mirror))return false;
  if(ubCinemaQaDirectory!=null&&Event.current.type==EventType.Repaint&&
     (!ubPoseProofFrame.TryGetValue(actor.unit_id,out var last)||last!=Time.frameCount)){
   ubPoseProofFrame[actor.unit_id]=Time.frameCount;
   var drawn=MotionFrameAt(action.frames,tick);
   var receipt=new JObject{["owner"]=owner.owner,["unit"]=actor.unit_id,["pose"]=pose,["file"]=drawn.file,
    ["poseFrame"]=tick,["tick"]=studioTick,["unityFrame"]=Time.frameCount,["mirror"]=mirror};
   File.AppendAllText(Path.Combine(ubCinemaQaDirectory,"ub-rendered-poses.jsonl"),receipt.ToString(Newtonsoft.Json.Formatting.None)+Environment.NewLine);
  }
  return true;
 }

 void DrawUbActor(JToken clip,Unit actor,Frame frame,float at,Vector2 point,float scale,string bundle,bool original,bool mirrorBound=false,bool preserveFieldFacing=false){
  var parts=UbRows(clip,"parts").ToArray();
  if(parts.Length>0&&!UbUnchangedCutouts(clip,at,parts)){
   var matrix=GUI.matrix;
   float fitted=scale*UbPartsScale(clip);
   GUI.matrix=matrix*Matrix4x4.Translate(point)*Matrix4x4.Scale(new Vector3(fitted,fitted,1));
   DrawUbParts(clip,at,bundle,original);
   GUI.matrix=matrix;return;
  }
  var image=UbRows(clip,"images").LastOrDefault(key=>UbNumber(key,"at")<=at);
  var imported=UbTexture(image??clip,bundle,original);
  var monster=frame.enemy_profiles?.FirstOrDefault(row=>row.id==actor.unit_id);
  string pose=(string)clip["pose"]??"idle";
  float height=250*scale;
  if(!imported&&DrawBoundCinemaPose(actor,pose,at,point,height,mirrorBound))return;
  // Native portraits, monster tiles and legacy rigs already face their field opponent.
  // Cancel the mirrored shot at the foot so that the position follows it, but the field-facing pose does not.
  if(!imported&&preserveFieldFacing){
   var pivot=new Vector3(point.x,point.y,0);
   GUI.matrix=GUI.matrix*Matrix4x4.Translate(pivot)*Matrix4x4.Scale(new Vector3(-1,1,1))*Matrix4x4.Translate(-pivot);
  }
  var authored=imported?imported:monster!=null?ManagedTexture(SummonAppearance(monster,pose)):
    ManagedMemberArt(IdentityIndex(actor.definition_id),"idle");
  if(authored){
   var rect=new Rect(point.x-height*.85f,point.y-height,height*1.7f,height);
   if((string)clip["layer"]=="effect")rect=new Rect(point.x-height/2,point.y-height/2,height,height);
   UiTexture(rect,authored,ScaleMode.ScaleToFit);return;
  }
  if(monster!=null){DrawDawnMonster(monster.art,point,height,pose=="death",pose=="hurt");return;}
  var rig=Rig(actor);
  if(rig==null){
   if(heroes!=null)DrawIdentityPortrait(actor,point,height);
   return;
  }
  if(!rig.lookup.TryGetValue(pose,out var sequence)){
   pose=pose=="ub"?"attack":"idle";sequence=rig.lookup[pose];
  }
  float number=UbRows(clip,"keys").Any(key=>key["poseFrame"]!=null)?UbChannel(clip,"poseFrame",at):
   pose=="idle"?at/5%sequence.count:at/Mathf.Max(1,UbNumber(clip,"end")-UbNumber(clip,"start")-1)*(sequence.count-1);
  DrawRigFrame(rig,pose,number,point,height,actor.side=="PLAYER");
 }

 Texture2D UbTrail(){
  if(ubTrail)return ubTrail;
  ubTrail=new Texture2D(128,128,TextureFormat.RGBA32,false);
  var pixels=new Color32[128*128];
  for(int y=0;y<128;y++)for(int x=0;x<128;x++){
   float n=x/127f,h=y/127f;
   float arc=.12f+.66f*Mathf.Sin(n*Mathf.PI*.88f);
   float alpha=Mathf.Clamp01(1-Mathf.Abs(h-arc)*18)*Mathf.Sin(n*Mathf.PI);
   pixels[y*128+x]=new Color(1,.90f,.58f,alpha);
  }
  ubTrail.SetPixels32(pixels);ubTrail.Apply();
  return ubTrail;
 }

 Rect UbEffectUv(string kind,float progress){
  if(kind=="trail")return new Rect(0,0,1,1);
  int frame=Mathf.Clamp(3+Mathf.FloorToInt(progress*61),3,63);
  return new Rect(frame%8/8f,1-(frame/8+1)/8f,1/8f,1/8f);
 }

 static bool TryUbAnchor(JToken mount,JToken[] tracks,int frame,out Vector2 point){
  point=Vector2.zero;
  var parentTrack=tracks.FirstOrDefault(t=>(string)t["id"]==(string)mount["track"]&&(string)t["kind"]=="actor");
  var pose=UbActive(parentTrack,frame);
  if(pose==null)return false;
  float t=frame-UbNumber(pose,"start"),zoom=UbChannel(pose,"scale",t,100)/100;
  var matrix=Matrix4x4.TRS(new Vector3(UbChannel(pose,"x",t,600),UbChannel(pose,"y",t,208)),
   Quaternion.Euler(0,0,UbChannel(pose,"angle",t)),new Vector3((bool?)pose["flipX"]==true?-zoom:zoom,zoom,1));
  string bone=(string)mount["part"];
  if(!string.IsNullOrEmpty(bone)){
   float fitted=UbPartsScale(pose);
   matrix*=Matrix4x4.Scale(new Vector3(fitted,fitted,1));
   var poses=new Dictionary<string,Matrix4x4>();
   foreach(var part in UbRows(pose,"parts")){
    var parent=poses.TryGetValue((string)part["parent"]??"",out var prior)?prior:matrix;
    float size=UbChannel(part,"scale",t,100)/100;
    poses[(string)part["id"]]=parent*Matrix4x4.TRS(new Vector2(UbChannel(part,"x",t),UbChannel(part,"y",t)),
     Quaternion.Euler(0,0,UbChannel(part,"angle",t)),new Vector3(size,size,1));
   }
   if(!poses.TryGetValue(bone,out matrix))return false;
  }
  point=matrix.MultiplyPoint3x4(new Vector2(UbNumber(mount,"x"),UbNumber(mount,"y")));
  return true;
 }

 HashSet<string> DrawUbSequence(JToken sequence,int frame,Frame battlefield,string sourceUnit,string targetUnit,
   string bundle,bool original,float opacity=1,IReadOnlyDictionary<string,string> feedback=null,
   Rect? backgroundArea=null,JToken fieldHandoff=null,float fieldOriginY=0){
  var tracks=UbRows(sequence,"tracks").ToArray();
  var caster=battlefield?.units?.FirstOrDefault(u=>u.unit_id==sourceUnit);
  var baseMatrix=GUI.matrix;
  var previousTint=GUI.color;
  var baseTint=previousTint*new Color(1,1,1,opacity);
  var backdrop=backgroundArea??new Rect(0,0,UbWidth,UbHeight);
  Fill(backdrop,new Color(.026f,.037f,.08f,opacity));
  var camera=tracks.Where(track=>(string)track["kind"]=="camera").Select(track=>UbActive(track,frame)).LastOrDefault(c=>c!=null);
  var lens=Matrix4x4.identity;
  bool mirrored=(string)sequence["cinema"]?["facing"]=="caster-side"&&caster?.side=="ENEMY";
  if(camera!=null){
   float time=frame-UbNumber(camera,"start");
   bool reduceShake=(string)sequence["cinema"]?["clock"]=="authored60" && (presentationMotion=="reduced"||presentationMotion=="none");
   float power=reduceShake?0:UbChannel(camera,"strength",time)*.07f;
   var shift=new Vector3(Mathf.Sin(frame*1.5f)*power,Mathf.Sin(frame*1.12f)*power*.45f,0);
   float zoom=UbChannel(camera,"scale",time,100)/100;
   lens=Matrix4x4.Translate(new Vector3(600,207.5f,0)+shift)
    *Matrix4x4.Scale(new Vector3(zoom,zoom,1))
    *Matrix4x4.Translate(new Vector3(-UbChannel(camera,"x",time,600),-UbChannel(camera,"y",time,208),0));
  }
  var direction=mirrored?Matrix4x4.Translate(new Vector3(UbWidth,0,0))*Matrix4x4.Scale(new Vector3(-1,1,1)):Matrix4x4.identity;
  var cameraMatrix=baseMatrix*direction*lens;
  var anchors=feedback==null?null:new Dictionary<string,Vector2>();
  var contactLayers=tracks.FirstOrDefault(t=>(string)t["id"]=="workbench-contact-layers"&&
   (string)t["kind"]=="actor"&&(string)t["binding"]?["role"]=="caster");
  var contactCutout=UbActive(contactLayers,frame);
  try{
   foreach(var track in tracks.OrderBy(row=>(string)row["kind"]=="background"?0:1)){
    string kind=(string)track["kind"];
    var clip=UbActive(track,frame);
    if(clip==null||kind=="camera"||kind=="transition"||kind=="video")continue;
    bool bridge=ReferenceEquals(clip,fieldHandoff);
    var casterOverride=fieldHandoff??contactCutout;
    if(casterOverride!=null&&!ReferenceEquals(clip,casterOverride)&&kind=="actor"&&
       (string)track["binding"]?["role"]=="caster")continue;
    if(UbReturns(sequence,(string)clip["contact"])&&kind=="effect")continue;
    if(UbReturns(sequence,(string)clip["contact"])&&kind=="actor"&&(string)clip["pose"]=="hurt"){
     var idle=(JObject)clip.DeepClone();
     idle["pose"]="idle";
     clip=idle;
    }
    float time=frame-UbNumber(clip,"start");
    float length=UbNumber(clip,"end")-UbNumber(clip,"start");
    var point=new Vector2(UbChannel(clip,"x",time,600),UbChannel(clip,"y",time,208));
    if(clip["anchor"] is JObject mount){
     var parent=tracks.FirstOrDefault(t=>(string)t["id"]==(string)mount["track"]);
     if(parent==null||(UbBound(parent["binding"],battlefield,caster,targetUnit)??UbBound(parent["fallback"],battlefield,caster,targetUnit))==null)continue;
     if(!TryUbAnchor(mount,tracks,frame,out var anchorPoint))continue;
     point=anchorPoint+new Vector2(UbChannel(clip,"x",time),UbChannel(clip,"y",time));
    }
    float scale=UbChannel(clip,"scale",time,100)/100;
    float layerOpacity=UbChannel(clip,"opacity",time,100)/100;
    GUI.matrix=kind=="caption"?baseMatrix:cameraMatrix;
    GUI.color=(bridge?previousTint:baseTint)*new Color(1,1,1,layerOpacity);
    try{
     if(UbChannel(clip,"angle",time)!=0)GUIUtility.RotateAroundPivot(UbChannel(clip,"angle",time),point);
     if(kind=="actor"){
      var actor=UbBound(track["binding"],battlefield,caster,targetUnit)??UbBound(track["fallback"],battlefield,caster,targetUnit);
      if(actor!=null){
       if((bool?)clip["flipX"]==true){
        var pivot=new Vector3(point.x,point.y,0);
        GUI.matrix=GUI.matrix*Matrix4x4.Translate(pivot)*Matrix4x4.Scale(new Vector3(-1,1,1))*Matrix4x4.Translate(-pivot);
       }
       if(StudioReaction(actor))GUI.color*=new Color(1,.70f,.67f);
       var casterTrack=tracks.FirstOrDefault(t=>(string)t["kind"]=="actor"&&(string)t["binding"]?["role"]=="caster");
       var casterPose=UbActive(casterTrack,frame);
       bool faceLeft=actor.unit_id!=sourceUnit&&clip["flipX"]==null&&casterPose!=null&&
        point.x>UbChannel(casterPose,"x",frame-UbNumber(casterPose,"start"),600);
       bool usesGuard=false;
       if(bridge&&UbGuardFrames(sequence)>0&&frame>=UbFieldAt(sequence["cinema"])-UbGuardFrames(sequence)){
        var fieldPoint=Foot(actor)-new Vector2(0,fieldOriginY);
        GUI.matrix=baseMatrix;
        usesGuard=DrawBoundCinemaPose(actor,"idle",0,fieldPoint,BattleActorHeight(actor),actor.side=="ENEMY");
        GUI.matrix=cameraMatrix;
       }
       if(!usesGuard)DrawUbActor(clip,actor,battlefield,time,point,scale,bundle,original,faceLeft,
        mirrored&&actor.unit_id!=sourceUnit&&clip["flipX"]==null);
       if(bridge&&ubCinemaQaDirectory!=null&&Event.current.type==EventType.Repaint){
        var mark=new JObject{["actor"]=actor.unit_id,["tick"]=frame,["unityFrame"]=Time.frameCount,
         ["fieldHidden"]=opacity<1,["stageOpacity"]=opacity,["boundGuard"]=usesGuard};
        System.IO.File.AppendAllText(System.IO.Path.Combine(ubCinemaQaDirectory,"handoff-visibility.jsonl"),
         mark.ToString(Newtonsoft.Json.Formatting.None)+Environment.NewLine);
       }
       if(anchors!=null&&feedback.ContainsKey(actor.unit_id))
        anchors[actor.unit_id]=point-new Vector2(0,Mathf.Clamp(155*scale,70,265));
      }
     }else if(kind=="background"){
      var rect=backdrop;
      var texture=UbTexture(clip,bundle,original);
      if(texture)UiTexture(rect,texture,ScaleMode.ScaleAndCrop);
      else if((string)clip["program"]=="native-dark"){
       Fill(rect,new Color(.025f,.035f,.075f,.98f*opacity*layerOpacity));Art2Radial(rect,.32f*opacity*layerOpacity);
      }else if(studioPlaying!=null&&ActiveStageId!=null){
       GUI.matrix=baseMatrix*lens;
       DrawCurrentBattleBackground(rect,ActiveStageId,true);
      }
      else if(field)UiTexture(rect,field,ScaleMode.ScaleAndCrop);
     }else if(kind=="effect"){
      var sprite=UbRows(clip,"images").LastOrDefault(key=>UbNumber(key,"at")<=time);
      var drawn=UbTexture(sprite??clip,bundle,original);
      string effect=(string)clip["program"];
      float size=250*scale;
      var rect=new Rect(point.x-size/2,point.y-size/2,size,size);
      if(drawn)UiTexture(rect,drawn,ScaleMode.ScaleToFit);
      else if(effect=="radial")Art2Radial(rect,UbChannel(clip,"strength",time,100)/100);
      else if(effect=="flash"||effect=="trail"){
       var texture=effect=="trail"?UbTrail():burstAtlas;
       float strength=Mathf.Clamp01(UbChannel(clip,"strength",time,100)/100);
       if(effect=="trail")strength*=1-time/length;
       GUI.color=GUI.color*new Color(1,1,1,strength);
       if(texture)UiTextureUV(rect,texture,UbEffectUv(effect,time/length));
      }
     }else{
      var drawn=UbTexture(clip,bundle,original);
      float w=(kind=="portrait"?690:470)*scale,h=(kind=="portrait"?407:55)*scale;
      var rect=new Rect(point.x-w/2,point.y-h/2,w,h);
      if(drawn)UiTexture(rect,drawn,ScaleMode.ScaleToFit);
      var text=(string)clip["text"];
      if(kind=="caption"&&!string.IsNullOrEmpty(text))Type(rect,text,(int)(30*scale),gold);
     }
    }finally{GUI.matrix=cameraMatrix;GUI.color=baseTint;}
   }
   GUI.matrix=baseMatrix;GUI.color=baseTint;
   UbCinemaVideo(sequence,frame,bundle,backgroundArea);
   if(anchors!=null){
    GUI.matrix=mirrored?baseMatrix:cameraMatrix;
    GUI.color=baseTint;
    foreach(var item in anchors){
     var receipt=feedback[item.Key];
     var color=receipt.StartsWith("+")?new Color(.58f,1,.62f):gold;
     var point=mirrored?(Vector2)(direction*lens).MultiplyPoint3x4(item.Value):item.Value;
     Type(new Rect(point.x-115,point.y-22,230,44),receipt,30,color);
    }
   }
  }finally{GUI.matrix=baseMatrix;GUI.color=previousTint;}
  return anchors==null?null:new HashSet<string>(anchors.Keys);
 }

 Frame UbPreviewRoster(JToken actor,JToken roster){
  var units=new List<Unit>();
  var monsters=new List<DawnEnemyProfile>();
  bool enemy=((string)actor["id"]).StartsWith("bosses/");
  void Add(JToken entry,string id,string side,int slot){
   var definition=(string)entry["battle"];
   if(string.IsNullOrEmpty(definition)){
    string address=(string)entry["id"];
    definition=address.StartsWith("characters/")?"CONTENT_CHAR_"+address.Split('/')[1].ToUpperInvariant():"MOCK_P06_ENEMY_003";
   }
   units.Add(new Unit{unit_id=id, side=side,slot=slot,definition_id=definition,studio_identity=(string)entry["id"],hp=100,max_hp=100});
   if((int?)entry["tile"]>=0)monsters.Add(new DawnEnemyProfile{id=id,art=(int)entry["tile"]});
  }
  Add(actor,"studio-caster",enemy?"ENEMY":"PLAYER",0);
  foreach(var team in new[]{"allies","enemies"}){
   bool allied=team=="allies";
   string side=allied!=enemy?"PLAYER":"ENEMY";
   int slot=allied?1:0;
   foreach(var member in UbRows(roster,team))Add(member,team+"-"+slot,side,slot++);
  }
  if(roster==null||roster["enemies"]==null){
   units.Add(new Unit{unit_id="studio-target",side=enemy?"PLAYER":"ENEMY",slot=0,
    definition_id=enemy?Skins[0].member:"MOCK_P06_ENEMY_001",hp=100,max_hp=100});
  }
  return new Frame{units=units.ToArray(),enemy_profiles=monsters.ToArray()};
 }

 int UbEventFrame(JToken sequence,JToken item){
  if((string)item["timing"]=="return"||UbReturns(sequence,(string)item["contact"]))
   return (int)UbNumber(sequence["cinema"],"returnAt");
  string bound=(string)item["clip"];
  var anchor=string.IsNullOrEmpty(bound)?null:UbRows(sequence,"tracks").SelectMany(track=>UbRows(track,"clips"))
   .FirstOrDefault(clip=>(string)clip["id"]==bound);
  return (int)(UbNumber(item,"frame")+UbNumber(anchor,"start"));
 }
 static bool UbReturns(JToken sequence,string contact)=>!string.IsNullOrEmpty(contact)&&sequence?["cinema"]!=null&&
  UbRows(sequence,"events").Any(item=>(string)item["id"]==contact&&(string)item["timing"]=="return");

 bool PlayUbSound(JToken item,string bundle=null){
  if((bool?)item["muted"]==true||!BattleSoundEnabled||!battleSound)return false;
  string source=(string)item["source"],id=(string)item["asset"],file=(string)item["file"];
  string key=(bundle??"")+"|"+(file??id??source);
  if(!ubAudio.TryGetValue(key,out var clip)){
   clip=string.IsNullOrEmpty(source)?ManagedAudio(id,file,bundle):ContentAudio(source);
   ubAudio[key]=clip;
  }
  if(!clip)return false;
  battleSound.PlayOneShot(clip,presentationVolume*EffectsVolume);
  return true;
 }

 void DrawUbPreview(){
  var live=ubEditorCommand;
  var sequence=live?["sequence"]??studioPreview[ubUseOriginal?"originalSequence":"ubSequence"];
  var actor=live?["actor"]??studioPreview["actor"];
  var roster=live?["roster"]??studioPreview["roster"];
  float duration=UbNumber(sequence,"duration",1);
  bool editing=!string.IsNullOrEmpty(ubEditorDirectory);
  Fill(new Rect(0,0,1200,800),new Color(.045f,.075f,.13f));
  if(editing)ubPanelTick=UbNumber(live,"frame");
  if(!editing&&Event.current.type==EventType.Repaint){
   float now=Time.realtimeSinceStartup, before=ubPanelLastCue;
   if(!ubPanelPaused&&UbVideoReady(sequence,(int)ubPanelTick,null)){
    ubPanelTick=Mathf.Min(duration-1,ubPanelTick+(now-ubPanelTime)*60);
    foreach(var item in UbRows(sequence,"events").Where(row=>(string)row["kind"]=="sound")){
     int at=UbEventFrame(sequence,item);
     if(at>before&&at<=ubPanelTick)PlayUbSound(item);
    }
    ubPanelLastCue=ubPanelTick;
   }
   ubPanelTime=now;
   ubVideoPaused=ubPanelPaused;
  }
  float y=editing?0:140;
  GUI.BeginGroup(new Rect(0,y,UbWidth,UbHeight));
  var cast=UbPreviewRoster(actor,roster);
  int previewFrame=(int)ubPanelTick;
  float opacity=UbPresentationOpacity(sequence,previewFrame);
  var handoff=ActiveFieldHandoff(sequence,previewFrame);
  if(opacity<1&&sequence?["cinema"]!=null){
   if(field)UiTexture(new Rect(0,0,UbWidth,UbHeight),field,ScaleMode.ScaleAndCrop);
   foreach(var unit in cast.units){
    if(handoff!=null&&opacity>0&&unit.unit_id=="studio-caster")continue;
    bool ownField=(string)sequence?["cinema"]?["facing"]=="caster-side";
    var foot=new Vector2((ownField?unit.side=="PLAYER":unit.unit_id=="studio-caster")?416:868,361);
    DrawUbActor(new JObject{["pose"]="idle",["start"]=0,["end"]=60},unit,cast,0,foot,.72f,null,false);
   }
  }
  if(opacity>0)DrawUbSequence(sequence,previewFrame,cast,"studio-caster",null,null,ubUseOriginal,opacity,fieldHandoff:handoff);
  else StopUbVideo();
  GUI.EndGroup();
  if(editing)return;
  Type(new Rect(0,47,1200,62),(string)sequence["title"]+(ubUseOriginal?" · 原版拆轨":" · 草稿演出"),32,gold);
  ubPanelTick=GUI.HorizontalSlider(new Rect(110,634,980,32),ubPanelTick,0,duration-1);
  if(UiButton(new Rect(173,697,152,44),"上一帧")){ubPanelPaused=true;ubPanelTick=Mathf.Max(0,Mathf.Floor(ubPanelTick)-1);}
  if(UiButton(new Rect(339,697,152,44),ubPanelPaused?"继续":"暂停"))ubPanelPaused=!ubPanelPaused;
  if(UiButton(new Rect(505,697,152,44),"下一帧")){ubPanelPaused=true;ubPanelTick=Mathf.Min(duration-1,Mathf.Floor(ubPanelTick)+1);}
  if(UiButton(new Rect(671,697,152,44),"从头播放")){ubPanelTick=0;ubPanelLastCue=-1;ubPanelPaused=false;}
  if(UiButton(new Rect(837,697,170,44),ubUseOriginal?"切回草稿":"同帧对照原版")){
   ubUseOriginal=!ubUseOriginal;ubPanelPaused=true;
   ubPanelTick=Mathf.Clamp(ubPanelTick,0,UbNumber(studioPreview[ubUseOriginal?"originalSequence":"ubSequence"],"duration",1)-1);
   ubPanelLastCue=ubPanelTick;
  }
  Type(new Rect(0,745,1200,38),((int)ubPanelTick)+" / "+(int)(duration-1)+" 帧",20,Color.white);
 }

 IEnumerator WatchUbEditor(){
  float last=Time.realtimeSinceStartup;
  string command=Path.Combine(ubEditorDirectory,"command.json");
  while(true){
   yield return new WaitForSecondsRealtime(.025f);
   JObject request=null;
   try{if(File.Exists(command))request=JObject.Parse(File.ReadAllText(command));}
   catch(IOException){}catch(Newtonsoft.Json.JsonException){}
   string stamp=(string)request?["stamp"];
   if(stamp==null||stamp==ubLastStamp){
    if(Time.realtimeSinceStartup-last>240){Application.Quit();yield break;}
    continue;
   }
   last=Time.realtimeSinceStartup;
   ubEditorCommand=request;ubLastStamp=stamp;
   RefreshManagedContent();
   var until=Time.realtimeSinceStartup+3f;
   while(!UbVideoReady(request["sequence"],(int)UbNumber(request,"frame"),null,true)&&Time.realtimeSinceStartup<until)
    yield return null;
   yield return new WaitForEndOfFrame();
   int width=Screen.width,height=Mathf.RoundToInt(Screen.height*UbHeight/800);
   if(width<=0||height<=0)continue;
   var image=new Texture2D(width,height,TextureFormat.RGB24,false);
   try{
    image.ReadPixels(new Rect(0,Screen.height-height,width,height),0,0);image.Apply();
    var data=image.EncodeToJPG(87);
    string target=Path.Combine(ubEditorDirectory,"ub-frame.jpg"),temporary=target+".tmp";
    File.WriteAllBytes(temporary,Encoding.ASCII.GetBytes(stamp).Concat(data).ToArray());
    if(File.Exists(target))File.Replace(temporary,target,null);else File.Move(temporary,target);
   }catch(IOException){}finally{Destroy(image);}
   if(request["bake"]!=null)yield return BakeUbFrames(request["bake"],stamp);
  }
 }

 IEnumerator BakeUbFrames(JToken clip,string stamp){
  string folder=Path.Combine(ubEditorDirectory,"bake-"+stamp);
  Directory.CreateDirectory(folder);
  string kind=(string)clip["program"];
  int count=(int)(UbNumber(clip,"end")-UbNumber(clip,"start"));
  var texture=kind=="trail"?UbTrail():burstAtlas;
  if(!texture)yield break;
  var target=RenderTexture.GetTemporary(128,128,0,RenderTextureFormat.ARGB32);
  var image=new Texture2D(128,128,TextureFormat.RGBA32,false);
  try{
   for(int index=0;index<count;index++){
    var uv=UbEffectUv(kind,index/(float)count);
    var previous=RenderTexture.active;
    try{
     Graphics.Blit(texture,target,uv.size,uv.position);RenderTexture.active=target;
     image.ReadPixels(new Rect(0,0,128,128),0,0);
     var pixels=image.GetPixels32();
     float strength=Mathf.Clamp01(UbChannel(clip,"strength",index,100)/100);
     if(kind=="trail")strength*=1-index/(float)count;
     for(int p=0;p<pixels.Length;p++)pixels[p].a=(byte)Mathf.RoundToInt(pixels[p].a*strength);
     image.SetPixels32(pixels);image.Apply();
     File.WriteAllBytes(Path.Combine(folder,index.ToString("D3")+".png"),image.EncodeToPNG());
    }finally{RenderTexture.active=previous;}
    if(index%3==2)yield return null;
   }
   File.WriteAllText(Path.Combine(folder,"ready.json"),new JObject{["frames"]=count}.ToString(Newtonsoft.Json.Formatting.None));
  }finally{Destroy(image);RenderTexture.ReleaseTemporary(target);}
 }
}
