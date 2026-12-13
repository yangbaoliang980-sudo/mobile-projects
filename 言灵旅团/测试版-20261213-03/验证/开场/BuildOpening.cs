using System;
using System.IO;
using System.Linq;
using Mono.Cecil;
using Mono.Cecil.Cil;

// Link the tested source classes, preserving the original startup on service or art failure.
class BuildOpening {
    static void Main(string[] args) {
        var resolver=new DefaultAssemblyResolver();
        resolver.AddSearchDirectory(args[0]);
        var opts=new ReaderParameters{ AssemblyResolver=resolver };
        var m=ModuleDefinition.ReadModule(args[1],opts);
        var b=m.Types.Single(t=>t.Name=="Brigade");
        var source=ModuleDefinition.ReadModule(args[2],new ReaderParameters{AssemblyResolver=resolver,ReadingMode=ReadingMode.Immediate});
        foreach(var ty in source.Types) foreach(var fn in ty.Methods) if(fn.HasBody) System.GC.KeepAlive(fn.Body.Instructions.Count);
        b.NestedTypes.Single(t=>t.Name=="Session").Fields.Add(new FieldDefinition("journey_line",FieldAttributes.Public,m.TypeSystem.String));
        b.NestedTypes.Single(t=>t.Name=="Session").Fields.Add(new FieldDefinition("single_strike",FieldAttributes.Public,m.TypeSystem.Boolean));
        b.NestedTypes.Single(t=>t.Name=="Session").Fields.Add(new FieldDefinition("sentry_alert",FieldAttributes.Public,m.TypeSystem.Boolean));
        var linked=source.Types.Where(t=>new[]{"StarOpening","PresentationGuard","JournalRules","AdventureGuide","ChargeTracker","ChargeDisplay","DuelCompass","JourneyUI","FormationArc","FieldNotes","GearUI","BattleFlow"}.Contains(t.Name)).ToArray();
        foreach(var t in linked){source.Types.Remove(t);m.Types.Add(t);}
        var resolve=new Func<TypeReference,TypeReference>(ty=>{
            if(ty.FullName=="Brigade/Stage[]") return new ArrayType(b.NestedTypes.Single(c=>c.Name=="Stage"));
            if(ty.FullName=="Brigade/Unit[]") return new ArrayType(b.NestedTypes.Single(c=>c.Name=="Unit"));
            if(ty.FullName.StartsWith("Brigade/")) return b.NestedTypes.Single(c=>c.Name==ty.Name);
            return m.ImportReference(ty);
        });
        foreach(var t in linked){
            t.BaseType=resolve(t.BaseType);
            foreach(var f in t.Fields) f.FieldType=resolve(f.FieldType);
            foreach(var a in t.Methods){
                a.ReturnType=resolve(a.ReturnType);
                foreach(var p in a.Parameters) p.ParameterType=resolve(p.ParameterType);
                foreach(var v in a.Body.Variables) v.VariableType=resolve(v.VariableType);
                foreach(var h in a.Body.ExceptionHandlers) if(h.CatchType!=null) h.CatchType=resolve(h.CatchType);
                foreach(var i in a.Body.Instructions) {
                    if(i.Operand is MethodReference) i.Operand=m.ImportReference((MethodReference)i.Operand);
                    else if(i.Operand is FieldReference) {
                        var attr=(FieldReference)i.Operand;
                        if(attr.DeclaringType.FullName.StartsWith("Brigade/")){
                            var owner=b.NestedTypes.Single(z=>z.FullName==attr.DeclaringType.FullName);
                            i.Operand=owner.Fields.Single(z=>z.Name==attr.Name && z.FieldType.FullName==attr.FieldType.FullName);
                        } else i.Operand=m.ImportReference(attr);
                    } else if(i.Operand is TypeReference) i.Operand=resolve((TypeReference)i.Operand);
                }
            }
        }
        var opening=m.Types.Single(t=>t.Name=="StarOpening");
        var guard=m.Types.Single(t=>t.Name=="PresentationGuard");
        var a1=b.Methods.Single(a=>a.Name=="DrawStartup");
        var il=a1.Body.GetILProcessor();
        var first=a1.Body.Instructions.First();
        var field=new Func<string,FieldDefinition>(name=>b.Fields.Single(f=>f.Name==name));
        var method=new Func<string,MethodDefinition>(name=>b.Methods.Single(f=>f.Name==name));
        var intro=new []{
            il.Create(OpCodes.Ldarg_0),il.Create(OpCodes.Ldfld,field("startupFailure")),il.Create(OpCodes.Brtrue,first),
            il.Create(OpCodes.Ldarg_0),il.Create(OpCodes.Call,method("LobbyArt")),
            il.Create(OpCodes.Ldarg_0),il.Create(OpCodes.Ldfld,field("startupPhase")),
            il.Create(OpCodes.Ldarg_0),il.Create(OpCodes.Ldfld,field("presentationMotion")),
            il.Create(OpCodes.Ldarg_0),il.Create(OpCodes.Ldstr,"星绊物语晨曦的约定図書館約束读作やくそく。说好了，明天也一起去冒险！点亮图书馆的灯联络营地展开冒险地图清点伙伴的行囊…「」約束やくそく風かぜ星ほし要一起去看星星哦。来，拉钩！哎呀，风卷走了书签！快追！它往钟楼飞了！追到啦！你看，满天星星！我们的约定，算数吧？"),
            il.Create(OpCodes.Call,method("UiFontFor")),
            il.Create(OpCodes.Call,opening.Methods.Single(v=>v.Name=="Draw")),
            il.Create(OpCodes.Brfalse,first), il.Create(OpCodes.Ret)
        };
        foreach(var i in intro)il.InsertBefore(first,i);
        foreach(var a in b.Methods.Where(a=>a.HasBody)) foreach(var i in a.Body.Instructions.Where(i=>i.OpCode==OpCodes.Ldstr)){
            var s=(string)i.Operand;
            if (a.Name=="DrawHomeGreeting") {
                if(s.StartsWith("吃饱了才有精神")) i.Operand="面包还热着呢！\n咱们边走边吃，好不好？";
                if(s.StartsWith("主人，准备好了吗")) i.Operand="您的行囊已经收拾好了。\n今天想先去哪儿呢？";
                if(s.StartsWith("别光盯着我看")) i.Operand="说好要一起去的，\n广场的钟怎么不响了？";
                if(s.StartsWith("今天也要精神满满")) i.Operand="快看，那道光！\n我们去追上它吧！";
                if(s.StartsWith("一点一点来就好")) i.Operand="昨晚我又看了遍星图。\n这次，让我来带路吧？";
                if(s.StartsWith("准备好了就出发")) i.Operand="外面起风了。\n跟紧我，别走散。";
                if(s.StartsWith("欢迎回来。")) i.Operand="欢迎回来，茶刚泡好。\n给我讲讲路上的事吧。";
            }
            if (a.Name=="DrawStartup" && s=="言灵旅团") i.Operand="星绊物语";
            if (a.Name=="DrawStartup" && s=="学习成长体验版") i.Operand="晨曦的约定";
            if (a.Name=="DrawStartup" && s=="正在准备你的角色、冒险进度与学习记录…") i.Operand="星图已经摊开，就等你来选下一站。";
            if (a.Name=="DrawResidenceBusy" && s=="正在读取旅团记录…") i.Operand="伙伴们正在集合…";
            if (a.Name=="DrawConnecting" && s=="正在读取旅团记录，请稍候") i.Operand="旅团正在集合，请稍候";
            if ((a.Name=="HomeTemplateData" || a.Name=="DrawHomeLinks") && s=="开始第一次冒险") i.Operand="和伙伴一起出发";
        }
        var update=method("Update");
        var paused=update.Body.Instructions.Single(i=>i.Operand==method("get_LearningPaused"));
        var from=paused.Next;
        var realtime=m.GetMemberReferences().OfType<MethodReference>().First(r=>r.Name=="get_realtimeSinceStartupAsDouble");
        var tick=update.Body.GetILProcessor();
        tick.InsertBefore(from,tick.Create(OpCodes.Dup));
        tick.InsertBefore(from,tick.Create(OpCodes.Call,realtime));
        tick.InsertBefore(from,tick.Create(OpCodes.Call,guard.Methods.Single(v=>v.Name=="Tick")));
        var now=method("get_Now");
        var clk=now.Body.GetILProcessor();
        clk.InsertBefore(now.Body.Instructions.Single(i=>i.OpCode==OpCodes.Ret),clk.Create(OpCodes.Call,guard.Methods.Single(v=>v.Name=="Safe")));
        // These instruction ranges belong to the SHA-pinned Windows build.
        // Preserve region and equipment gates. CampaignPatch adds confirmed replays.
        var rules=m.Types.Single(t=>t.Name=="JournalRules");
        var journal=new Func<string,MethodDefinition>(name=>rules.Methods.Single(fn=>fn.Name==name));
        var reward=method("DrawRewardReceipt").Body;
        var ri=reward.Instructions;
        if(ri[158].Offset!=0x20a || ri[221].Offset!=0x2b3)throw new InvalidDataException();
        var fail=ri[173];
        for(int n=158;n<165;n++){ri[n].OpCode=OpCodes.Nop;ri[n].Operand=null;}
        ri[158].OpCode=OpCodes.Ldarg_0;
        ri[159].OpCode=OpCodes.Ldfld; ri[159].Operand=field("stages");
        ri[160].OpCode=OpCodes.Ldloc_2;
        ri[161].OpCode=OpCodes.Call; ri[161].Operand=journal("Offer");
        ri[162].OpCode=OpCodes.Brfalse_S;ri[162].Operand=fail;
        ri[220].OpCode=OpCodes.Ldarg_0;
        ri[221].OpCode=OpCodes.Ldfld;ri[221].Operand=field("stages");
        ri[222].OpCode=OpCodes.Call;ri[222].Operand=journal("Page");
        reward.GetILProcessor().InsertBefore(ri[222],Instruction.Create(OpCodes.Ldloc_2));
        var quest=method("DrawQuest").Body.Instructions;
        if(quest[203].Offset!=0x224)throw new InvalidDataException();
        quest[202].OpCode=OpCodes.Nop;
        quest[203].OpCode=OpCodes.Call;quest[203].Operand=journal("Map");
        quest[213].Operand="通关本区前篇后开放";
        var story=method("DrawRouteStory").Body.Instructions;
        if(story[33].Offset!=0x57)throw new InvalidDataException();
        for(int n=11;n<33;n++){story[n].OpCode=OpCodes.Nop;story[n].Operand=null;}
        story[11].OpCode=OpCodes.Ldarg_0;
        story[12].OpCode=OpCodes.Ldfld;story[12].Operand=field("stages");
        story[13].OpCode=OpCodes.Ldarg_0;
        story[14].OpCode=OpCodes.Ldfld;story[14].Operand=field("mapRegion");
        story[15].OpCode=OpCodes.Call;story[15].Operand=journal("TowerVisible");
        var guide=m.Types.Single(t=>t.Name=="AdventureGuide");
        var g=new Func<string,MethodDefinition>(s=>guide.Methods.Single(j=>j.Name==s));
        // Keep the old fallback index on the stack. Only override it with
        // another playable, unfinished story node from the same list.
        foreach(var name in new[]{"DrawQuest","NextQuestStage","AdventureRegionsTemplateData"}){
            var body=method(name).Body;
            var loc=body.Instructions.Single(i=>i.OpCode==OpCodes.Call && ((MethodReference)i.Operand).Name=="FindIndex").Next;
            var code=body.GetILProcessor();
            code.InsertBefore(loc,il.Create(OpCodes.Ldarg_0));
            code.InsertBefore(loc,il.Create(OpCodes.Ldfld,field("stages")));
            code.InsertBefore(loc,il.Create(OpCodes.Call,g("Next")));
        }
        foreach(var name in new[]{"HomeTemplateData","DrawHomeLinks"}){
            var body=method(name).Body;
            var flag=body.Instructions.Single(i=>i.OpCode==OpCodes.Ldfld && ((FieldReference)i.Operand).Name=="valid_confirmed_clear");
            if(flag.Previous.OpCode!=OpCodes.Ldelem_Ref || flag.Previous.Previous.OpCode!=OpCodes.Ldc_I4_0)throw new InvalidDataException(name);
            flag.Previous.OpCode=OpCodes.Nop;
            flag.OpCode=OpCodes.Call; flag.Operand=journal("Map");
            foreach(var i in body.Instructions.Where(i=>i.OpCode==OpCodes.Ldstr && (string)i.Operand=="开始复习 · 短战")) i.Operand="重游中央广场";
            if(name=="HomeTemplateData"){
                var loc=body.Instructions.Single(i=>i.OpCode==OpCodes.Ldstr&&(string)i.Operand=="浏览区域与通关进度").Next;
                var code=body.GetILProcessor();
                code.InsertBefore(loc,il.Create(OpCodes.Ldarg_0));
                code.InsertBefore(loc,il.Create(OpCodes.Ldfld,field("stages")));
                code.InsertBefore(loc,il.Create(OpCodes.Call,g("Destination")));
            }
        }
        var greet=method("DrawHomeGreeting").Body;
        var at=greet.Instructions.Last(i=>i.OpCode==OpCodes.Ldloc_2).Next;
        if (at.Previous.OpCode!=OpCodes.Ldloc_2) throw new InvalidDataException("greeting");
        var talk=greet.GetILProcessor();
        foreach(var name in new[]{"stages","homeHero","quickReviewNotes"}){
            talk.InsertBefore(at,il.Create(OpCodes.Ldarg_0));
            talk.InsertBefore(at,il.Create(OpCodes.Ldfld,field(name)));
        }
        talk.InsertBefore(at,il.Create(OpCodes.Ldarg_0));
        talk.InsertBefore(at,il.Create(OpCodes.Call,method("HasExpedition")));
        talk.InsertBefore(at,il.Create(OpCodes.Ldloc_1));
        talk.InsertBefore(at,il.Create(OpCodes.Call,g("Greeting")));
        var actors=method("DrawBattleActors").Body;
        var render=actors.GetILProcessor();
        var store=actors.Instructions.Single(i=>i.Operand==method("RigApproach")).Next;
        if (store.Offset!=0xf2 || actors.Variables[6].VariableType.FullName!="Brigade/Unit")throw new InvalidDataException("pose");
        render.InsertBefore(store,il.Create(OpCodes.Ldloc,actors.Variables[6]));
        foreach(var name in new[]{"session","fxBefore","studioPlaying","presentationMotion"}){
            render.InsertBefore(store,il.Create(OpCodes.Ldarg_0));
            render.InsertBefore(store,il.Create(OpCodes.Ldfld,field(name)));
        }
        render.InsertBefore(store,il.Create(OpCodes.Call,m.Types.Single(t=>t.Name=="ChargeDisplay").Methods.Single(fn=>fn.Name=="Draw")));
        // Use the complete list rather than truncating it at 25. Preserve the
        // five positions per page and the bounds check on each stage's lock.
        foreach(int slot in new[]{165,190}){
            if((sbyte)quest[slot].Operand!=25 || ((MethodReference)quest[slot+1].Operand).Name!="Min")throw new InvalidDataException("stage count");
            for(int j=slot;j<=slot+1;j++){quest[j].OpCode=OpCodes.Nop;quest[j].Operand=null;}
        }
        if(story[43].OpCode!=OpCodes.Ldelem_Ref)throw new InvalidDataException("route book");
        story[43].OpCode=OpCodes.Call;story[43].Operand=g("ReadPage");
        CampaignPatch.Apply(b,g,journal);
        var region=method("RegionName").Body;
        var entry=region.Instructions.First();
        var regionIl=region.GetILProcessor();
        foreach(var i in new[]{il.Create(OpCodes.Ldarg_1),il.Create(OpCodes.Ldc_I4_5),il.Create(OpCodes.Bne_Un,entry),il.Create(OpCodes.Ldstr,"天穹尽头"),il.Create(OpCodes.Ret)})regionIl.InsertBefore(entry,i);
        // LoadEntryStudyHint stores the stage number as a field on its
        // coroutine. Its optional argument is zero for labyrinth requests.
        var hint=method("LoadEntryStudyHint").Body;
        var estimate=hint.Instructions.Single(i=>i.OpCode==OpCodes.Stfld && ((FieldReference)i.Operand).Name=="stageNumber");
        if(estimate.Previous.OpCode!=OpCodes.Ldarg_2)throw new InvalidDataException("entry stage");
        var budget=hint.GetILProcessor();
        budget.InsertBefore(estimate,il.Create(OpCodes.Ldarg_0));
        budget.InsertBefore(estimate,il.Create(OpCodes.Ldfld,field("stages")));
        budget.InsertBefore(estimate,il.Create(OpCodes.Call,g("Lesson")));
        // Pair every duel timestamp with the same advancing real clock,
        // preserving player focus checks, per-frame bounds and all action gates.
        var seconds=m.GetMemberReferences().OfType<MethodReference>().First(x=>x.DeclaringType.FullName=="UnityEngine.Time" && x.Name=="get_realtimeSinceStartup");
        int timers=0;
        foreach(var fn in b.Methods.Where(x=>x.HasBody && x.Name.Contains("Duel"))){
            foreach(var ins in fn.Body.Instructions){
                var r=ins.Operand as MethodReference;
                if(ins.OpCode==OpCodes.Call && r!=null && r.DeclaringType.FullName=="UnityEngine.Time" && r.Name=="get_unscaledTime"){
                    ins.Operand=seconds;
                    timers++;
                }
            }
        }
        if(timers!=20)throw new InvalidDataException("Duel timers "+timers);

        // 04. Keep UI-only changes outside the authoritative command handlers.
        var compass=m.Types.Single(t=>t.Name=="DuelCompass");
        var nav=new Func<string,MethodDefinition>(n=>compass.Methods.Single(fn=>fn.Name==n));
        var op=method("Op").Body;
        op.GetILProcessor().InsertBefore(op.Instructions.Last(),il.Create(OpCodes.Call,nav("Ask")));
        var openingBody=method("DrawDuelOpening").Body;
        var slots=openingBody.Instructions.ToArray();
        if(slots[86].OpCode!=OpCodes.Stloc_2 || (string)slots[195].Operand!="保留此牌" ||
           slots[162].Offset!=0x229)throw new InvalidDataException("hand");
        var handIl=openingBody.GetILProcessor();
        Action<Instruction,Instruction[]> insert=(where,items)=>{foreach(var ins in items)handIl.InsertBefore(where,ins);};
        // A branch can jump straight to the store. Edit after the merge.
        insert(slots[87],new[]{il.Create(OpCodes.Ldloc_2),il.Create(OpCodes.Ldarg_0),
            il.Create(OpCodes.Ldfld,field("duelState")),il.Create(OpCodes.Ldarg_0),
            il.Create(OpCodes.Ldfld,field("duelOpeningSelection")),il.Create(OpCodes.Call,nav("Guide")),il.Create(OpCodes.Stloc_2)});
        foreach(int index in new[]{162,196}){
            insert(slots[index],new[]{il.Create(OpCodes.Ldarg_0),il.Create(OpCodes.Ldfld,field("duelState")),
                il.Create(OpCodes.Ldloc,openingBody.Variables[4]),il.Create(OpCodes.Call,nav(index==162?"Value":"Mark"))});
        }
        slots[51].Operand="点牌重抽。下方标记按首回合双方空场、单张使用来估算。";
        slots[198].Operand=(sbyte)14;
        // Tactical summary on the unused left edge. Use existing fonts and frame style.
        var table=method("DrawDuelBattle").Body;
        var tableIl=table.GetILProcessor();
        var clock=table.Instructions.Single(i=>i.Operand==method("UpdateDuelClock"));
        var anchor=clock.Previous.Previous;
        if(anchor.Offset!=0x121||table.Variables[5].VariableType.FullName!="System.Boolean")
            throw new InvalidDataException("toggle");
        var rect=(MethodReference)slots[92].Operand;
        var seq=new System.Collections.Generic.List<Instruction>();
        seq.Add(il.Create(OpCodes.Ldloc,table.Variables[5]));
        seq.Add(il.Create(OpCodes.Brfalse,anchor));
        seq.Add(il.Create(OpCodes.Ldarg_0));seq.Add(il.Create(OpCodes.Ldfld,field("duelState")));
        seq.Add(il.Create(OpCodes.Ldstr,"turnCounts"));
        seq.Add(il.Create(OpCodes.Callvirt,(MethodReference)slots[29].Operand));
        seq.Add(il.Create(OpCodes.Brfalse,anchor));
        for(int row=0;row<3;row++){
            seq.Add(il.Create(OpCodes.Ldarg_0));
            foreach(float value in new float[]{24f,row==0?106f:row==1?109f:135f,195f,row==0?58f:26f})seq.Add(il.Create(OpCodes.Ldc_R4,value));
            seq.Add(il.Create(OpCodes.Newobj,rect));
            if(row==0){
                seq.Add(il.Create(OpCodes.Ldsfld,field("DuelGlass")));seq.Add(il.Create(OpCodes.Ldc_R4,8f));
                seq.Add(il.Create(OpCodes.Call,method("DuelRounded")));
            }else{
                seq.Add(il.Create(OpCodes.Ldarg_0));seq.Add(il.Create(OpCodes.Ldfld,field("duelState")));
                seq.Add(il.Create(OpCodes.Ldc_I4_1));seq.Add(il.Create(row==2?OpCodes.Ldc_I4_1:OpCodes.Ldc_I4_0));
                seq.Add(il.Create(OpCodes.Call,nav("Row")));
                seq.Add(il.Create(OpCodes.Ldc_I4,row==1?16:14));
                seq.Add(il.Create(OpCodes.Ldsfld,field(row==1?"DuelTeal":"DuelGold")));
                seq.Add(il.Create(OpCodes.Ldc_I4_4));seq.Add(il.Create(OpCodes.Call,method("DuelLabel")));
            }
        }
        foreach(var ins in seq)tableIl.InsertBefore(anchor,ins);
        foreach(var ins in method("DrawDuelGuide").Body.Instructions.Where(i=>i.OpCode==OpCodes.Ldstr)){
            if(((string)ins.Operand).StartsWith("自己的回合开始时 PP 上限"))
                ins.Operand="每个己方回合补满 PP，上限逐回合增加，常规最多 10。后手能临时加 1 PP。前五回合已用过，才会在第六回合再获得一次机会。次数不能叠存。\n\n新对局可收回未用的额外 PP。读词卡期间暂停本回合计时。";
        }
        var chip=method("DrawDuelEvolutionChip").Body.Instructions;
        if((string)chip[196].Operand!=" 回开启"||(float)chip[177].Operand!=13f)throw new InvalidDataException("chip");
        chip[149].Operand=-1f;chip[155].Operand=20f;chip[173].Operand=19f;chip[177].Operand=20f;
        chip[188].Operand="点数";chip[190].Operand="选随从";chip[192].Operand="取消";chip[196].Operand="回开";chip[198].Operand=(sbyte)12;
        var err=method("DrawDuelWord").Body.Instructions;
        if(err[293].Operand!=method("DrawDuelError"))throw new InvalidDataException("error");
        err[288].Operand=140f;err[289].Operand=682f;err[290].Operand=920f;err[291].Operand=106f;
        // The receipt carries one prewritten demo scene. A new session can never
        // export an arbitrary card front or a player's note into this slot.
        var notes=m.Types.Single(t=>t.Name=="FieldNotes");
        var capture=notes.Methods.Single(fn=>fn.Name=="Remember");
        var startReward=reward.Instructions.First();
        foreach(var ins in new[]{il.Create(OpCodes.Ldarg_0),il.Create(OpCodes.Ldfld,field("session")),il.Create(OpCodes.Call,capture)})
            reward.GetILProcessor().InsertBefore(startReward,ins);
        var approach=method("RigApproach").Body;
        var arc=m.Types.Single(t=>t.Name=="FormationArc").Methods.Single(fn=>fn.Name=="Pass");
        var arrivals=approach.Instructions.Where(i=>i.OpCode==OpCodes.Ret&&i.Offset>0x200).ToArray();
        if(arrivals.Length!=2||approach.Variables[5].VariableType.FullName!="System.Single")throw new InvalidDataException("approach");
        foreach(var ret in arrivals){
            foreach(var ins in new[]{il.Create(OpCodes.Ldarg_1),il.Create(OpCodes.Ldarg_2),il.Create(OpCodes.Ldarg_3),
                il.Create(OpCodes.Ldloc,approach.Variables[5]),il.Create(OpCodes.Ldarg_0),
                il.Create(OpCodes.Ldfld,field("presentationMotion")),il.Create(OpCodes.Call,arc)})
                approach.GetILProcessor().InsertBefore(ret,ins);
        }

        JourneyPatch.Apply(m,b);
        OverlayPatch.Apply(m,b);
        GearPatch.Apply(m,b);
        FlowPatch.Apply(m,b);
        DuelInputPatch.Apply(m,b);
        m.Write(args[3],new WriterParameters{Timestamp=0});
        var check=ModuleDefinition.ReadModule(args[3],opts);
        if(check.AssemblyReferences.Any(r=>r.Name=="StarOpening"))throw new Exception("Unmerged startup dependency");
        var t2=check.Types.Single(v=>v.Name=="Brigade");
        foreach(var name in new[]{"DrawStartup","DrawHomeMotion","DrawFinalParty","DrawRewardReceipt","Update","get_Now","DrawQuest","DrawRouteStory","NextQuestStage","AdventureRegionsTemplateData","DrawHomeGreeting","HomeTemplateData","DrawHomeLinks","DrawBattleActors","LoadEntryStudyHint","DrawDuelOpening","DrawDuelBattle","DrawDuelWord","DrawDuelGuide","DrawDuelEvolutionChip","Op","RigApproach","DrawDuelTurnControls","DrawStudyFace","DrawSidebarContent","PaginateDuelStudy","DrawTemplateStudy","PortraitButton","DrawRoleEffects"}){
            var a=t2.Methods.Single(v=>v.Name==name);
            Console.WriteLine(name+"  "+String.Join(" | ", a.Body.Instructions.Where(i=>i.OpCode==OpCodes.Rem_Un || (i.OpCode==OpCodes.Call && (i.Operand.ToString().Contains("get_realtimeSinceStartup") || i.Operand.ToString().Contains("PresentationGuard") || i.Operand.ToString().Contains("StarOpening") || i.Operand.ToString().Contains("JournalRules") || i.Operand.ToString().Contains("AdventureGuide") || i.Operand.ToString().Contains("ChargeDisplay") || i.Operand.ToString().Contains("DuelCompass") || i.Operand.ToString().Contains("FieldNotes") || i.Operand.ToString().Contains("FormationArc") || i.Operand.ToString().Contains("JourneyUI")))).Select(i=>i.ToString())));
        }
    }
}
