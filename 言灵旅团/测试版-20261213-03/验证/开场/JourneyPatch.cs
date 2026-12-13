using System;
using System.Linq;
using Mono.Cecil;
using Mono.Cecil.Cil;
public static class JourneyPatch {
    public static void Apply(ModuleDefinition m,TypeDefinition b) {
        Func<string,MethodDefinition> fn=name=>b.Methods.Single(a=>a.Name==name);
        var jt=m.Types.Single(t=>t.Name=="JourneyUI");
        var pitch=jt.Methods.Single(a=>a.Name=="Pitch");
        // Convert at the boundary to the layout engine, before line measurement.
        foreach(var name in new[]{"DrawStudyFace","DrawSidebarContent","PaginateDuelStudy"}) {
            var method=fn(name);
            var il=method.Body.GetILProcessor();
            var at=method.Body.Instructions[0];
            foreach(var p in method.Parameters.Where(k=>k.ParameterType.FullName=="System.String")){
                il.InsertBefore(at,il.Create(OpCodes.Ldarg,p));
                il.InsertBefore(at,il.Create(OpCodes.Call,pitch));
                il.InsertBefore(at,il.Create(OpCodes.Starg,p));
            }
        }
        var view=fn("DrawTemplateStudy").Body;
        foreach(string key in new[]{"templateStudyPlain","templateStudyRich"}){
            var f=b.Fields.Single(a=>a.Name==key);
            var store=view.Instructions.Single(i=>i.OpCode==OpCodes.Stfld&&i.Operand==f);
            // A branch can point directly at the store.
            store.OpCode=OpCodes.Call;store.Operand=pitch;
            view.GetILProcessor().InsertAfter(store,Instruction.Create(OpCodes.Stfld,f));
        }
        var row=fn("DrawDuelTurnControls").Body.Instructions;
        foreach(int start in new[]{205,260}){
            if(!row[start].Operand.ToString().Contains("get_yMax") ||
               row[start+7].OpCode!=OpCodes.Ldc_I4_S || row[start+12].OpCode!=OpCodes.Ldc_R4)
                throw new Exception("unexpected turn control");
            int size=start==205?227:275;
            if(row[size].OpCode!=OpCodes.Ldc_I4_S)throw new Exception("unexpected size");
            row[start+7].Operand=(sbyte)40;
            row[start+12].Operand=32f;
            row[size].Operand=(sbyte)16;
        }
        if(!object.Equals(row[309].Operand,.48f))throw new Exception("title");
        row[309].Operand=.42f;
        // The decorative UB card shatter may begin a frame AFTER the first WIN.
        // Keep the settled win visible during it. Leave timeline, FX, recovery,
        // and all non-winning and mid-battle paths under the original guards.
        var arena=fn("DrawArena").Body;
        var test=arena.Instructions.First(i=>i.OpCode==OpCodes.Ldstr && (string)i.Operand=="ONGOING");
        var shatter=arena.Instructions.First(i=>i.OpCode==OpCodes.Ldfld &&
            ((FieldReference)i.Operand).Name=="shattering");
        var branch=shatter.Next;
        if(test.Previous.Previous.OpCode!=OpCodes.Ldloc_0 ||
           ((FieldReference)test.Previous.Operand).Name!="outcome" ||
           ((MethodReference)test.Next.Operand).Name!="op_Inequality" ||
           branch.OpCode!=OpCodes.Brtrue_S || branch.Operand!=test.Next.Next.Operand)
            throw new Exception("unknown victory render gate");
        var renderer=arena.GetILProcessor();
        foreach(var i in new[]{renderer.Create(OpCodes.Ldloc_0),
            renderer.Create(OpCodes.Ldfld,(FieldReference)test.Previous.Operand),
            renderer.Create(OpCodes.Ldstr,"WIN"),
            renderer.Create(OpCodes.Call,(MethodReference)test.Next.Operand),renderer.Create(OpCodes.And)})
            renderer.InsertBefore(branch,i);
        var reward=fn("DrawRewardReceipt").Body;
        var marker=reward.Instructions.Single(i=>i.OpCode==OpCodes.Ldstr&&i.Operand.ToString()=="WIN!");
        var first=marker.Previous.Previous.Previous.Previous.Previous.Previous;
        var end=reward.Instructions.SkipWhile(i=>i!=marker).First(i=>i.Operand==fn("Type")).Next;
        if(first.OpCode!=OpCodes.Ldarg_0 || end.OpCode!=OpCodes.Ldarg_0)throw new Exception("receipt shape");
        var proc=reward.GetILProcessor();
        var session=b.Fields.Single(f=>f.Name=="session");
        var line=b.NestedTypes.Single(t=>t.Name=="Session").Fields.Single(f=>f.Name=="journey_line");
        foreach(var ins in new[]{proc.Create(OpCodes.Ldarg_0),proc.Create(OpCodes.Ldfld,session),
            proc.Create(OpCodes.Ldarg_0),proc.Create(OpCodes.Ldarg_0),proc.Create(OpCodes.Ldfld,session),
            proc.Create(OpCodes.Ldfld,line),proc.Create(OpCodes.Call,fn("UiFontFor")),
            proc.Create(OpCodes.Call,jt.Methods.Single(x=>x.Name=="Receipt")),proc.Create(OpCodes.Brtrue,end)})
            proc.InsertBefore(first,ins);
    }
}
