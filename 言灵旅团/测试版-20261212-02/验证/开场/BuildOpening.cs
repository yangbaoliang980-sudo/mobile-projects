using System;
using System.IO;
using System.Linq;
using Mono.Cecil;
using Mono.Cecil.Cil;

// Link the two source classes, preserving the original startup on service or art failure.
class BuildOpening {
    static void Main(string[] args) {
        var resolver=new DefaultAssemblyResolver();
        resolver.AddSearchDirectory(args[0]);
        var opts=new ReaderParameters{ AssemblyResolver=resolver };
        var m=ModuleDefinition.ReadModule(args[1],opts);
        var b=m.Types.Single(t=>t.Name=="Brigade");
        var source=ModuleDefinition.ReadModule(args[2],new ReaderParameters{AssemblyResolver=resolver,ReadingMode=ReadingMode.Immediate});
        foreach(var ty in source.Types) foreach(var fn in ty.Methods) if(fn.HasBody) System.GC.KeepAlive(fn.Body.Instructions.Count);
        var stage=b.NestedTypes.Single(ty=>ty.Name=="Stage");
        foreach(var t in source.Types.Where(c=>c.Name=="StarOpening" || c.Name=="PresentationGuard" || c.Name=="JournalRules").ToArray()){
            source.Types.Remove(t);
            m.Types.Add(t);
            t.BaseType=m.ImportReference(t.BaseType);
            foreach(var f in t.Fields) f.FieldType=m.ImportReference(f.FieldType);
            foreach(var a in t.Methods){
                a.ReturnType=m.ImportReference(a.ReturnType);
                foreach(var p in a.Parameters) p.ParameterType=p.ParameterType.FullName=="Brigade/Stage[]"? new ArrayType(stage):m.ImportReference(p.ParameterType);
                foreach(var v in a.Body.Variables) v.VariableType=m.ImportReference(v.VariableType);
                foreach(var h in a.Body.ExceptionHandlers) if(h.CatchType!=null) h.CatchType=m.ImportReference(h.CatchType);
                foreach(var i in a.Body.Instructions) {
                    if(i.Operand is MethodReference) i.Operand=m.ImportReference((MethodReference)i.Operand);
                    else if(i.Operand is FieldReference) {
                        var attr=(FieldReference)i.Operand;
                        i.Operand=attr.DeclaringType.FullName=="Brigade/Stage"? stage.Fields.Single(z=>z.Name==attr.Name):m.ImportReference(attr);
                    }
                    else if(i.Operand is TypeReference) i.Operand=m.ImportReference((TypeReference)i.Operand);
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
            il.Create(OpCodes.Ldarg_0),il.Create(OpCodes.Ldstr,"星绊物语晨曦的约定図書館約束读作やくそく。说好了，明天也一起去冒险！点亮图书馆的灯联络营地展开冒险地图清点伙伴的行囊…「」"),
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
                if(s.StartsWith("别光盯着我看")) i.Operand="说好要一起去的，\n可别把我落在营地呀！";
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
        // Restore the original outer FIRST_CLEAR, region bounds and equipment gates.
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
        m.Write(args[3],new WriterParameters{Timestamp=0});
        var check=ModuleDefinition.ReadModule(args[3],opts);
        if(check.AssemblyReferences.Any(r=>r.Name=="StarOpening"))throw new Exception("Unmerged startup dependency");
        var t2=check.Types.Single(v=>v.Name=="Brigade");
        foreach(var name in new[]{"DrawStartup","DrawHomeMotion","DrawFinalParty","DrawRewardReceipt","Update","get_Now","DrawQuest","DrawRouteStory"}){
            var a=t2.Methods.Single(v=>v.Name==name);
            Console.WriteLine(name+"  "+String.Join(" | ", a.Body.Instructions.Where(i=>i.OpCode==OpCodes.Rem_Un || (i.OpCode==OpCodes.Call && (i.Operand.ToString().Contains("get_realtimeSinceStartup") || i.Operand.ToString().Contains("PresentationGuard") || i.Operand.ToString().Contains("StarOpening") || i.Operand.ToString().Contains("JournalRules")))).Select(i=>i.ToString())));
        }
    }
}
