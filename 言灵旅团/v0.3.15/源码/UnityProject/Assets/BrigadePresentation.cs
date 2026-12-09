using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.IO;
using UnityEngine;

public partial class Brigade {
 Frame fxAfter;VolleyAction fxAction;bool fxUB;float fxDuration;Unit[] fxUnits;
 EnemyHit[] fxBossHits;
 readonly Dictionary<string,Unit> fxOld=new Dictionary<string,Unit>();
 AudioSource battleSound;AudioClip attackSound,burstSound;float presentationVolume=.5f;string presentationMotion="normal";
 AudioSource swipeSound;AudioClip swipeGoodClip,swipeForgetClip;
 AudioClip turnCardClip, dangerClip, rewardClip;
 string ubPresentationBattle;
 bool shortUbPresentation;
 readonly HashSet<string> shownUbActors=new HashSet<string>();
 AudioSource bgmSource;AudioClip bgmClip;
 string qaCaptureDirectory;int presentationSerial;
 float fxClock,fxClockAt;
 float FxTime {get{
  float now=Now;fxClock+=Mathf.Max(0,now-fxClockAt)*(doubleSpeed?2f:presentationMotion=="fast"?1.5f:1)*(shortUbPresentation?1.6f:1);fxClockAt=now;
  float raw=fxClock;
  if(fxBefore==null||miss||presentationMotion=="none"||presentationMotion=="reduced")return raw;
  float impact=BattleTiming.Impact(fxUB),hold=(fxUB?.09f:.035f)*BattleTiming.Scale;
  return raw<impact?raw:impact+Mathf.Max(0,raw-impact-hold);
 }}
 // 玩家可调：战斗演出速度倍率（0.15~1.5，默认 0.55 ≈ 普通出手 0.58 秒、UB 2 秒）
 public static float MotionSpeed => Mathf.Clamp(PlayerPrefs.GetFloat("BattleMotionSpeed",0.55f),0.15f,1.5f);
 public static void ApplyMotionSpeed(){BattleTiming.Speed=MotionSpeed;}
 void SkipSettlementNow(){
  skipSettlement=true;
  if(fxBefore!=null)fxDuration=FxTime; // 让演出协程下一帧结束
 }
 void InitBattlePresentation(){
  ApplyMotionSpeed();
  attackSound=ContentAudio("BattleAudio/attack");burstSound=ContentAudio("BattleAudio/phase");
  battleSound=gameObject.AddComponent<AudioSource>();battleSound.playOnAwake=false;battleSound.spatialBlend=0;battleSound.volume=.32f;
  // 上滑 / 下滑分别加载独立音效，找不到文件时静默降级，不打断游戏。
  swipeGoodClip=ContentAudio("BattleAudio/swipe_good");
  swipeForgetClip=ContentAudio("BattleAudio/swipe_forget");
  turnCardClip=BuildCue("card-turn",.08f,450,610);
  dangerClip=BuildCue("danger",.17f,310,185);
  rewardClip=BuildCue("reward",.24f,540,810);
  if(!swipeSound){swipeSound=gameObject.AddComponent<AudioSource>();swipeSound.playOnAwake=false;swipeSound.spatialBlend=0;swipeSound.volume=.55f;}
  qaCaptureDirectory=Environment.GetEnvironmentVariable("YL_PRESENTATION_CAPTURE");
  InitBgm();
 }
 void InitBgm(){
  if(bgmSource)return;
  // 依次尝试 flac / ogg / mp3 / wav；找不到文件时记一条提示，不影响战斗。
  bgmClip=ContentAudio("BGM/saiai_no_hana");
  bgmSource=gameObject.AddComponent<AudioSource>();bgmSource.playOnAwake=false;bgmSource.spatialBlend=0;bgmSource.loop=true;
  bgmSource.volume=BgmEnabled?BgmVolume:0f;
  if(bgmClip){bgmSource.clip=bgmClip;bgmSource.Play();}
  else Debug.Log("BGM 未配置：请将《最喜爱的花》放到 Assets/Resources/BGM/saiai_no_hana.flac（或 .ogg/.mp3/.wav）后重启。");
 }
 // 场景是空场景（只有 Brigade 脚本，没有 Camera），Unity 不会自动生成 AudioListener，
 // 缺了它 AudioSource 一律不出声。启动时补一个，战斗音效与 BGM 才能真正播出来。
 void EnsureAudioListener(){
  if(UnityEngine.Object.FindAnyObjectByType<AudioListener>()!=null)return;
  gameObject.AddComponent<AudioListener>();
  Debug.Log("AUDIO_LISTENER_ADDED: 场景缺少 AudioListener，已补建（否则全静音）。");
 }
 IEnumerator AudioDiagnostics(){
  yield return new WaitForSecondsRealtime(3);
  string clipInfo=bgmClip==null?"NULL":("len="+bgmClip.length.ToString("0.0")+"s,load="+bgmClip.loadState+",ch="+bgmClip.channels+",rate="+bgmClip.frequency);
  string srcInfo=bgmSource==null?"NULL":("playing="+bgmSource.isPlaying+",vol="+bgmSource.volume+",mute="+bgmSource.mute+",clip="+(bgmSource.clip!=null)+",spatial="+bgmSource.spatialBlend);
  int listeners=0;foreach(var l in UnityEngine.Object.FindObjectsByType<AudioListener>(FindObjectsSortMode.None))listeners++;
  Debug.Log("AUDIO_DIAG: bgm["+clipInfo+"] src["+srcInfo+"] listener[count="+listeners+",vol="+AudioListener.volume+",pause="+AudioListener.pause+"] speakerMode="+AudioSettings.speakerMode+" dsp="+AudioSettings.dspTime+" rate="+AudioSettings.outputSampleRate+" focused="+Application.isFocused);
  if(bgmClip!=null&&bgmSource!=null&&!bgmSource.isPlaying&&!bgmSource.mute&&bgmSource.volume>0){
   // 流式音频首次 Play 可能因尚未加载完成而未启动，补一次播放。
   bgmSource.Play();
   Debug.Log("AUDIO_DIAG: 首次播放未启动，已重播一次。");
  }
 }
 public void SetBgmEnabled(bool on){
  PlayerPrefs.SetFloat("BgmEnabled",on?1f:0f);PlayerPrefs.Save();
  if(!bgmSource)return;
  if(on){bgmSource.volume=BgmVolume;if(bgmClip&&!bgmSource.isPlaying)bgmSource.Play();}
  else bgmSource.volume=0f;
 }
 public bool BgmEnabled => PlayerPrefs.GetFloat("BgmEnabled",1f)>0;
 bool BattleSoundEnabled => PlayerPrefs.GetInt("BattleSoundEnabled",1)!=0;
 float BgmVolume => Mathf.Clamp01(PlayerPrefs.GetFloat("BgmVolume",.35f));
 float EffectsVolume => Mathf.Clamp01(PlayerPrefs.GetFloat("EffectsVolume",1f));
 void ToggleBattleSound(){PlayerPrefs.SetInt("BattleSoundEnabled",BattleSoundEnabled?0:1);PlayerPrefs.Save();}
 AudioClip BuildCue(string name,float seconds,float start,float end){
  const int rate=22050;
  var samples=new float[Mathf.CeilToInt(seconds*rate)];
  float phase=0;
  for(int i=0;i<samples.Length;i++){
   float u=i/(float)(samples.Length-1);
   phase+=Mathf.Lerp(start,end,u)*Mathf.PI*2/rate;
   samples[i]=Mathf.Sin(phase)*Mathf.Sin(u*Mathf.PI)*.34f;
  }
  var clip=AudioClip.Create(name,samples.Length,1,rate,false);
  clip.SetData(samples,0);return clip;
 }
 void PlayStudyCue(AudioClip clip,float volume=.55f){
  if(!swipeSound||!clip||!BattleSoundEnabled||presentationVolume<=0||!Application.isFocused)return;
  swipeSound.PlayOneShot(clip,volume*EffectsVolume);
 }
 void PlaySwipeFeedback(int rating){
  PlayStudyCue(rating>=2?swipeGoodClip:swipeForgetClip);
 }
 IEnumerator PlayBattlePresentation(Frame before,Frame after,Cmd cmd){
  if(!battleSound)InitBattlePresentation();
  fxBefore=before;fxAfter=after;fxAction=cmd.animationAction;fxUB=fxAction?.kind=="ub";
  if(ubPresentationBattle!=session?.id){ubPresentationBattle=session?.id;shownUbActors.Clear();}
  shortUbPresentation=fxUB&&!watchingBattle&&!shownUbActors.Add(fxAction.actor);
  BattleTiming.BeginAction();fxClock=0;fxClockAt=Now;
  fxDuration=miss?.48f*BattleTiming.Scale:BattleTiming.Duration(fxUB);fxStart=Now;
  fxOld.Clear();foreach(var u in before.units)fxOld[u.unit_id]=u;
  fxUnits=after.units.OrderBy(u=>Foot(u).y).ToArray();
  if(presentationMotion=="none"){fxBefore=null;fxAfter=null;fxAction=null;fxUnits=null;fxBossHits=null;fxOld.Clear();BattleTiming.EndAction();yield break;}
  fxBossHits=enemyStrike&&after.boss_turn?.turn==before.turn?after.boss_turn.hits:null;
  bool damage=after.units.Any(u=>BattleHit(u).HasDamage);
  if(enemyStrike&&!damage){miss=true;caption="敌方整备 · "+before.intent?.label;fxDuration=.55f;}
  if(enemyStrike&&damage){var changed=after.units.FirstOrDefault(u=>u.side=="PLAYER"&&BattleHit(u).HasDamage);if(changed!=null)targetIdFx=changed.unit_id;}
  if(enemyStrike&&damage)PlayStudyCue(dangerClip,.48f);
  bool sounded=false,capturedStart=false,capturedHit=false,capturedCutin=false;int number=++presentationSerial;
  WriteNativeComparison("start",0);
  float priorFx=0,minStep=0,wallStart=Now;
  while(!battleSyncRequested&&FxTime<fxDuration&&!(watchingBattle&&stopReplay)){
   float currentFx=FxTime;minStep=Mathf.Min(minStep,currentFx-priorFx);priorFx=currentFx;
   if(qaTogglePlayback&&fxUB){
    if(qaToggleStage==0&&currentFx>fxDuration*.25f){doubleSpeed=true;BattleTiming.Speed=1.5f;qaToggleStage=1;}
    else if(qaToggleStage==1&&currentFx>fxDuration*.55f){doubleSpeed=false;qaToggleStage=2;}
   }
   if(!capturedStart&&FxTime>.04f*BattleTiming.Scale){capturedStart=true;CapturePresentation(number,"windup");}
   if(fxUB&&!capturedCutin&&FxTime>.24f*BattleTiming.Scale){capturedCutin=true;CapturePresentation(number,"cutin");}
   if(!sounded&&!miss&&BattleTiming.Contact(FxTime,fxUB)){
    sounded=true;bool played=false;
    if(BattleSoundEnabled&&presentationVolume>0&&Application.isFocused){battleSound.volume=.64f*presentationVolume*EffectsVolume;var clip=fxUB?burstSound:attackSound;if(clip){battleSound.PlayOneShot(clip);played=true;}}
    WriteNativeComparison("contact",FxTime,played);
   }
   if(!capturedHit&&FxTime>BattleTiming.Impact(fxUB)+.035f*BattleTiming.Scale){capturedHit=true;CapturePresentation(number,"impact");}
   yield return null;
  }
  if(battleSyncRequested||(watchingBattle&&stopReplay)){if(battleSound)battleSound.Stop();}
  else CapturePresentation(number,"return");
  WriteNativeComparison("return",FxTime);
  if(!string.IsNullOrEmpty(qaCaptureDirectory)){
   var record=new {revision=after.revision,actor=sourceIdFx,target=targetIdFx,ub=fxUB,damage,seconds=FxTime,wall_seconds=Now-wallStart,scale=BattleTiming.Scale,min_time_step=minStep,hit=capturedHit,next_actor_visible_during_animation=session?.action?.actor};
   File.AppendAllText(Path.Combine(qaCaptureDirectory,"presentation.jsonl"),Newtonsoft.Json.JsonConvert.SerializeObject(record)+"\n");
  }
  fxBefore=null;fxAfter=null;fxAction=null;fxUnits=null;fxBossHits=null;fxOld.Clear();BattleTiming.EndAction();
 }
 (int Loss,int Absorbed,bool HasDamage) BattleHit(Unit unit){
  if(fxBossHits!=null&&unit.side=="PLAYER"){
   var hit=Array.Find(fxBossHits,item=>item.target_id==unit.unit_id);
   return hit==null?(0,0,false):(hit.hp_loss,hit.absorbed,hit.hp_loss>0||hit.absorbed>0);
  }
  if(!fxOld.TryGetValue(unit.unit_id,out var old))return (0,0,false);
  int loss=old.hp-unit.hp,absorbed=old.shield-unit.shield;
  return (loss,absorbed,loss>0||absorbed>0);
 }
 string[] qaCapturePhases;
 void CapturePresentation(int number,string phase){
  if(string.IsNullOrEmpty(qaCaptureDirectory))return;
  if(qaCapturePhases==null)qaCapturePhases=(Environment.GetEnvironmentVariable("YL_CAPTURE_PHASES")??"").Split(new[]{','},StringSplitOptions.RemoveEmptyEntries);
  if(qaCapturePhases.Length!=0&&Array.IndexOf(qaCapturePhases,phase)<0)return;
  Directory.CreateDirectory(qaCaptureDirectory);
  ScreenCapture.CaptureScreenshot(Path.Combine(qaCaptureDirectory,number.ToString("D2")+"-"+phase+".png"));
 }
 Texture2D ActorTexture(Unit u){return u.side=="ENEMY"?(u.definition_id.EndsWith("003")?boss:foe):heroes[IdentityIndex(u.definition_id)];}
 void DrawBattleActors(Frame f){
  float t=FxTime, hitAt=BattleTiming.Impact(fxUB), hitAge=(t-hitAt)/BattleTiming.Scale;
  bool contact=fxBefore!=null&&!miss&&BattleTiming.Contact(t,fxUB);
  var units=fxUnits??f.units;
  foreach(var u in units.OrderBy(v=>Foot(v).y)){
   fxOld.TryGetValue(u.unit_id,out var old);
   bool hit=contact&&BattleHit(u).HasDamage;
   bool actor=fxBefore!=null&&u.unit_id==sourceIdFx;
   Vector2 home=Foot(u),foot=RigApproach(u,home,f);float lean=0;
   var target=fxBefore==null?null:Array.Find(f.units,v=>v.unit_id==targetIdFx);
   if(actor&&!miss&&target!=null&&presentationMotion!="reduced"){
    float direction=Mathf.Sign(Foot(target).x-home.x);
    float clearance=(BattleActorHeight(u)+BattleActorHeight(target))*.48f;
    float distance=Mathf.Max(0,Mathf.Abs(Foot(target).x-home.x)-clearance);
    if(u.side=="PLAYER" && IsCaster(u.definition_id))distance=0;
    float travel=BattleTiming.Travel(t,fxUB);
    foot.x+=direction*distance*travel;
    foot.y+=Mathf.Clamp(Foot(target).y-home.y,-22,22)*Mathf.Clamp01(distance/160f)*travel;lean=direction*(contact?-5:8)*Mathf.Sin(Mathf.PI*Mathf.Clamp01(t/fxDuration));
   }
   if(hit&&hitAge<.26f&&presentationMotion!="reduced"){
    foot.x+=Mathf.Sign(home.x-Foot(f.units.First(v=>v.unit_id==sourceIdFx)).x)*(fxUB?15:7)*Mathf.Sin(Mathf.PI*hitAge/.26f);
    lean=Mathf.Sin(hitAge*35)*(fxUB?5:2)*(1-hitAge/.26f);
   }
   int hp=old!=null&&!contact?old.hp:u.hp;int shield=old!=null&&!contact?old.shield:u.shield;
   bool studioHit=StudioReaction(u);
   float death=hp<=0?(studioHit?Mathf.Clamp01((Now-studioReactionAt)/.26f):
    old!=null&&old.hp>0?Mathf.Clamp01(hitAge/.35f):1):0;
   bool enemy=u.side=="ENEMY";
   if(enemy&&death>=1)continue;
   float shadowWidth=BattleActorHeight(u)*(enemy?.28f:.23f)*Screen.height/800f/(Screen.width/1200f);
   for(int row=0;row<8;row++){float span=shadowWidth*Mathf.Sqrt(1-Mathf.Pow((row-3.5f)/4,2));Fill(new Rect(foot.x-span,foot.y-4+row,span*2,1),new Color(.04f,.06f,.10f,.23f*(1-death)));}
   if(actor&&fxUB&&!shortUbPresentation&&cultureSigil&&presentationMotion!="none"){
    var saved=GUI.color;float pulse=Mathf.Sin(Mathf.PI*Mathf.Clamp01(t/fxDuration));
    GUI.color=new Color(.87f,.81f,1,pulse*.8f);
    float width=118+42*pulse;UiTexture(new Rect(foot.x-width*.5f,foot.y-12,width,28),cultureSigil);
    GUI.color=saved;
   }
   var matrix=GUI.matrix;
   var tint=GUI.color;GUI.color=death>0?new Color(.5f,.55f,.65f,enemy?1-death:1-.65f*death):hit&&hitAge<.09f?new Color(1,.65f,.60f):Color.white;
   GUIUtility.RotateAroundPivot(lean,foot);
   if(studioHit&&Now-studioReactionAt<.09f)GUI.color=new Color(1,.67f,.64f);
   int poseHp=studioHit&&Now-studioReactionAt<.12f?Mathf.Max(1,hp):hp;
   bool stride=actor&&!miss&&target!=null&&(!IsCaster(u.definition_id)||u.side=="ENEMY")&&BattleTiming.Travel(t,fxUB)>0;
   if(u.unit_id!=fieldHandoffHiddenActor)
    DrawAnimatedActor(u,foot,actor,hit||studioHit,poseHp,studioHit||old!=null&&old.hp>0,studioHit?Now-studioReactionAt:hitAge,stride);
   GUI.color=tint;GUI.matrix=matrix;
   float displayHp=old!=null&&contact?Mathf.Lerp(old.hp,u.hp,Mathf.Clamp01(hitAge/.18f)):hp;
   float barWidth=enemy?(BossField(ActiveStageId)?146:108):79;
   var hpBar=new Rect(foot.x-barWidth*.5f,foot.y-BattleActorHeight(u)-12,barWidth,9);
   float hpFraction=Mathf.Clamp01(displayHp/Mathf.Max(1,u.max_hp));
   float recent=hit&&old!=null?Mathf.Lerp(old.hp/(float)Mathf.Max(1,u.max_hp),hpFraction,Mathf.Clamp01((hitAge-.12f)/.28f)):hpFraction;
   if(enemy||hp<u.max_hp||actor)LifeGauge(hpBar,hpFraction,recent,enemy,enemy&&BossField(ActiveStageId));
   if(shield>0){
    var status=new Rect(hpBar.xMax+3,hpBar.y-9,51,27);
    Fill(status,new Color(.12f,.35f,.56f,.95f));Type(status,"盾 "+shield,14,Color.white);
   }
   if(actor&&!miss&&t<BattleTiming.Impact(fxUB)){
    string move=enemy?(fxBefore.intent?.label??"敌方攻击"):fxUB?BurstTitle(u):fxAction?.skill_name??(IsCaster(u.definition_id)?"魔法攻击":"普通攻击");
    float speechHeight=Mathf.Max(28,BattleTextHeight(move,228,15));
    var speech=new Rect(Mathf.Clamp(foot.x-120,12,948),Mathf.Max(74,hpBar.y-30-speechHeight),240,speechHeight);
    HudPlate(speech,hudEdge);
    Type(new Rect(speech.x+6,speech.y+4,228,speech.height-8),move,15,navy);
   }
   // The JP field carries no name plates: identity lives on the portrait cards below,
   // so the old floating badge above the acting unit is gone.
  }
  if(fxBefore!=null&&!miss&&t<hitAt&&t>=hitAt-.19f*BattleTiming.Scale){
   var caster=Array.Find(f.units,v=>v.unit_id==sourceIdFx);
   var aim=Array.Find(f.units,v=>v.unit_id==targetIdFx);
   if(caster!=null&&aim!=null&&IsCaster(caster.definition_id)){
    float castOffset=0;
    Vector2 start=Foot(caster)+new Vector2(76+castOffset,-85),end=Foot(aim)+new Vector2(0,-70);
    float phase=Mathf.Clamp01((t-hitAt)/(.19f*BattleTiming.Scale)+1);
    var head=Vector2.Lerp(start,end,phase);
    Stroke(Vector2.Lerp(start,end,Mathf.Max(0,phase-.18f)),head,fxUB?8:4,new Color(.88f,.60f,1));
    Flare(head,fxUB?52:34,new Color(.87f,.55f,1),"spark");
   }
  }
  // Draw numbers last so no later actor sprite can cover the hit receipt.
  if(contact)foreach(var u in units){
   var hit=BattleHit(u);
   if(!hit.HasDamage)continue;
   var home=Foot(u);
    float p=Mathf.Clamp01(hitAge/.75f);int loss=hit.Loss,blocked=hit.Absorbed;
    string value=loss>0?"−"+loss:blocked>0?"格挡 "+blocked:"";
    Color color=loss>0?rose:mint;color.a=1-.55f*p;
    if(presentationMotion!="none"&&!fxUB)DrawWeaponContact(f.units.First(v=>v.unit_id==sourceIdFx),home+new Vector2(0,-80),hitAge,fxUB);
    // The JP receipt is read at a glance: about a tenth of the screen height, punched
    // in on impact and drifting up while it fades, with a heavy dark rim.
    float pop=Mathf.Clamp01(hitAge/.10f);
    float lift=Mathf.Max(70f,home.y-BattleActorHeight(u)-58-p*46);
    var number=new Rect(home.x-160,lift,320,104);
    int size=Mathf.RoundToInt((fxUB?68:48)*(1.22f-.22f*pop));
    var outline=new Color(.09f,.05f,.09f,color.a*.95f);
    int edge=fxUB?4:3;
    for(int dx=-1;dx<=1;dx++)for(int dy=-1;dy<=1;dy++)if(dx!=0||dy!=0)
     Type(new Rect(number.x+dx*edge,number.y+dy*edge,number.width,number.height),value,size,outline);
    Type(number,value,size,fxUB?new Color(1,.84f,.36f,color.a):new Color(1,.98f,.88f,color.a));
    if(fxUB){
     // Lighter core reads as the JP gold gradient without a second sprite.
     Type(new Rect(number.x,number.y-3,number.width,number.height),value,Mathf.Max(1,size-6),new Color(1,.99f,.84f,color.a*.55f));
     Type(new Rect(number.x,number.y-26,number.width,30),"UNION BURST",22,new Color(1,.91f,.55f,color.a));
    }
    if(loss>0&&blocked>0)Type(new Rect(home.x-90,number.yMax,180,24),"盾挡 "+blocked,16,mint);
  }
 }
 void DrawContact(Vector2 center,float p,bool ub){
  Color c=accent;c.a=1-p;float radius=(ub?100:62)*p;
  // Bounded strokes: no per-frame particle spawning or generated textures.
  for(int i=0;i<(ub?12:7);i++){float a=i*2.39996f;Vector2 d=new Vector2(Mathf.Cos(a),Mathf.Sin(a));Stroke(center+d*(12+radius*.5f),center+d*(28+radius),ub?4:2,c);}
  Stroke(center+new Vector2(-48,-58)*(1+p*.4f),center+new Vector2(48,58)*(1+p*.4f),ub?9:5,c);
  if(ub)Stroke(center+new Vector2(-58,38),center+new Vector2(58,-38),5,c);
 }
 void DrawBattleOverlay(){
  if(fxBefore==null)return;
  float t=FxTime;
  DrawNativeBurst();
  Type(new Rect(290,78,390,34),miss?"整备":BattleTiming.Phase(t,fxUB),18,accent,TextAnchor.MiddleCenter);
  // 说明：真实伤害飘字由 BrigadeNativeBurst.cs:40-46 统一绘制（按 before/after 帧 hp 差，
  // 含治疗/护盾与上浮动画）。此处不重复绘制，避免出现两份相同数字。
 }
}


