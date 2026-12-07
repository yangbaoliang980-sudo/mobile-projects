using System;
using System.Collections;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using UnityEngine;
using Newtonsoft.Json.Linq;

public partial class Brigade {
 IEnumerator RoleWorkflowBattleQA(string directory){
  if(!qaDemoSource||!Directory.Exists(directory)){Application.Quit(2);yield break;}
  string id="CONTENT_CHAR_QINGYUAN-DEMO";
  int index=IdentityIndex(id);
  var spec=JObject.Parse(Environment.GetEnvironmentVariable("YL_CONTENT_TEST")??"{}");
  string stage=(string)spec["stage"];
  bool reopen=File.Exists(Path.Combine(directory,"reopen"));
  if(index>=Skins.Length-1||string.IsNullOrEmpty(stage)){Application.Quit(3);yield break;}
  InitBattlePresentation();qaCaptureDirectory=directory;
  ubCinemaQaDirectory=directory;
  var samples=new List<object>();
  JObject growth=null;
  if(!reopen){
   Visit("角色");while(busy)yield return null;
   rosterOpen=true;roleFilter=0;sortByLevel=false;
   yield return CultureCapture(1,"roster");
   int formerHome=homeHero;
   equipmentOpen=false;
   Visit("主页");while(busy)yield return null;
   homeHero=index;viewingHome=true;
   yield return CultureCapture(2,"portrait");
   homeHero=formerHome;viewingHome=false;
   Visit("角色");while(busy)yield return null;
   OpenCharacterGrowth(index,6);while(busy)yield return null;
   yield return CultureCapture(4,"growth-level");
   if((Environment.GetEnvironmentVariable("YL_DEMO_LABEL")??"").StartsWith("正式进度副本",StringComparison.Ordinal)){
    yield return LoadExperiencePlan(id,"stored",1);
    if((bool?)levelUsePlan?["can_use"]!=true)yield return LoadExperiencePlan(id,"large",1);
    var plan=levelUsePlan;
    if(plan==null||!TrainingConfirmationTemplateAction("experience.apply",new JObject())){
     File.WriteAllText(Path.Combine(directory,"full-battle.json"),
      Newtonsoft.Json.JsonConvert.SerializeObject(new{notice="Experience plan did not apply",plan}));
     Application.Quit();yield break;
    }
    while(busy)yield return null;
    int? actualLevel=(int?)Roster().FirstOrDefault(row=>(string)row["character_id"]==id)?["level"];
    growth=new JObject{["before"]=plan["from_level"],["after"]=actualLevel,["cost"]=plan["cost"]};
    yield return CultureCapture(8,"growth-trained");
    equipmentInfo=null;
   }
   SetEquipmentSection(5);
   yield return CultureCapture(9,"growth-skills");
   CloseCharacterGrowth();
   JObject configuration=null;
   yield return Fetch("studyAdventure",Op("status"),data=>configuration=(JObject)data["config"].DeepClone());
   if(configuration==null){
    File.WriteAllText(Path.Combine(directory,"full-battle.json"),"{\"notice\":\"Study configuration missing\"}");
    Application.Quit(5);yield break;
   }
   configuration["limit"]=88;configuration["back_seconds"]=1;
   cfg=configuration;
   var update=Op("config");update["cfg"]=configuration;
   yield return Fetch("studyAdventure",update,_=>{});
   if(notice==""){
    Visit("冒险");while(busy)yield return null;
    int stageIndex=Array.FindIndex(stages,row=>row.stage_id==stage);
    if(stageIndex<0)notice="Trial stage not found";
    else {
     OpenStageDetails(stageIndex);OpenStageFormation();while(busy)yield return null;
     if(entryPhase!=EntryPhase.Ready)notice=entryError??"Formation failed to load";
     else {
      EnsureFormationDraft();
      if(!Roster().Any(row=>(string)row["character_id"]==id))notice="Role missing from formation";
      else {
       formationDraft=new List<string>{id};
       yield return CultureCapture(3,"formation");
       yield return CommitFormationAndChallenge();
       if(entryPhase==EntryPhase.Failed)notice=entryError??"Formation did not start battle";
      }
     }
    }
   }
   if(notice=="")yield return CultureCapture(5,"battle-start");
   int ratings=0;bool requested=false;
   while(notice==""&&session?.frame?.outcome=="ONGOING"&&ratings<84){
    if(!requested&&session.action?.can_ub==true){
     QueueUb(session.action.actor);
     while(busy)yield return null;
     requested=HasOverlay;
     if(!requested){notice="UB failed to enter";break;}
    }
    if(session.hand==null||session.hand.Length==0){notice="No remaining demo cards";break;}
    picked=session.hand[0];
    yield return Perform("front",null,0);
    if(notice!="")break;
    yield return Perform("back",null,3);
    ratings++;
    string actor=session?.frame?.units?.FirstOrDefault(u=>u.side=="PLAYER")?.unit_id;
    var forms=session?.studio_forms;
    samples.Add(new{ratings,actor, form=forms!=null&&actor!=null&&forms.TryGetValue(actor,out int remaining)?remaining:0,
     charge=session?.charge!=null&&actor!=null&&session.charge.TryGetValue(actor,out int meter)?meter:0,
     action=session?.action?.kind,round=session?.frame?.turn});
   }
   if(notice==""&&session?.frame?.outcome=="WIN")yield return Perform("settle",null,0);
   yield return CultureCapture(6,"reward");
  } else if(session?.frame?.outcome=="WIN"){
   camp=desk=false;
   yield return Fetch("partyView",new JObject(),data=>{
    var member=(data["roster"] as JArray)?.FirstOrDefault(row=>(string)row["character_id"]==id);
    if(member!=null)growth=new JObject{["after"]=member["level"]};
   });
   yield return CultureCapture(7,"restored-reward");
  }
  var source=session?.admission?.party?.members?.Select(m=>m.character_id).ToArray();
  var data=new {reopen,stage,source,session=session?.id,outcome=session?.frame?.outcome,settlement=session?.settlement?.decision,
    revision=session?.frame?.revision,tag=Skins[index].name,portrait=ManagedMemberArt(index,"portrait")!=null,
    icon=ManagedMemberArt(index,"icon")!=null,skillIcon=ManagedMemberArt(index,"skill_icon")!=null,notice,samples,growth};
  File.WriteAllText(Path.Combine(directory,reopen?"reopened.json":"full-battle.json"),Newtonsoft.Json.JsonConvert.SerializeObject(data));
  yield return new WaitForSecondsRealtime(.4f);
  Application.Quit();
 }
}
