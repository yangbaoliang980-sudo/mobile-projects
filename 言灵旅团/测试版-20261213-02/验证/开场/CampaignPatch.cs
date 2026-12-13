using System;
using System.IO;
using System.Linq;
using Mono.Cecil;
using Mono.Cecil.Cil;

// Run after the original 05 story and reward edits, before writing the module.
static class CampaignPatch {
    public static void Apply(TypeDefinition b,Func<string,MethodDefinition> guide,Func<string,MethodDefinition> rules){
        Func<string,MethodDefinition> method=name=>b.Methods.Single(x=>x.Name==name);
        Func<string,FieldDefinition> field=name=>b.Fields.Single(x=>x.Name==name);
        var story=method("DrawRouteStory").Body;
        var il=story.GetILProcessor();
        var ri=method("DrawRewardReceipt").Body;
        var node=ri.Instructions[151];
        if(node.Previous.OpCode!=OpCodes.Ldloc_1 || node.OpCode!=OpCodes.Brfalse_S)throw new InvalidDataException("receipt selector");
        foreach(var i in new[]{il.Create(OpCodes.Ldarg_0),il.Create(OpCodes.Ldfld,field("stages")),il.Create(OpCodes.Ldloc_2),
                               il.Create(OpCodes.Call,rules("CanRead"))})ri.GetILProcessor().InsertBefore(node,i);
        var s=story.Instructions.ToArray();
        if(s[46].OpCode!=OpCodes.Stloc_1 || s[66].OpCode!=OpCodes.Call || s[122].OpCode!=OpCodes.Ldc_I4_0 ||
           s[128].OpCode!=OpCodes.Ldc_I4_1 || s[131].OpCode!=OpCodes.Sub)throw new InvalidDataException("story");
        // Keep old jump destinations at the start of the new operation.
        foreach(int n in new[]{46,66,122}){
            var before=s[n+1];
            var original=n==66?il.Create(OpCodes.Call,(MethodReference)s[n].Operand):il.Create(s[n].OpCode);
            s[n].OpCode=OpCodes.Ldarg_0;s[n].Operand=null;
            foreach(var i in new[]{il.Create(OpCodes.Ldfld,field("mapRegion")),il.Create(OpCodes.Ldarg_0),
                il.Create(OpCodes.Ldfld,field("routeStoryPage")),il.Create(OpCodes.Ldarg_0),il.Create(OpCodes.Ldfld,field("stages")),
                il.Create(OpCodes.Call,guide(n==46?"TextFor":n==66?"TitleFor":"LinkFor")),original})il.InsertBefore(before,i);
        }
        s[128].OpCode=OpCodes.Nop;
        s[131].OpCode=OpCodes.Ldarg_0;
        il.InsertBefore(s[132],il.Create(OpCodes.Ldfld,field("stages")));
        il.InsertBefore(s[132],il.Create(OpCodes.Call,guide("Advance")));

        // The coroutine also runs its finally block on errors. Only refresh
        // the greeting after a successful transition away from the loading view.
        var boot=b.NestedTypes.Single(t=>t.Name.StartsWith("<ConnectResidence>") && t.Methods.Any(u=>u.Name=="MoveNext"));
        var done=boot.Methods.Single(u=>u.Name.Contains("Finally") && u.Body.Instructions.Any(i=>i.OpCode==OpCodes.Stfld && i.Operand==field("startupConnecting"))).Body;
        var after=done.Instructions.Single(i=>i.OpCode==OpCodes.Stfld && i.Operand==field("startupConnecting")).Next;
        var owner=boot.Fields.Single(f=>f.FieldType==b);
        foreach(var i in new[]{il.Create(OpCodes.Ldarg_0),il.Create(OpCodes.Ldfld,owner),il.Create(OpCodes.Ldfld,field("startupVisible")),
            il.Create(OpCodes.Brtrue,after),il.Create(OpCodes.Ldarg_0),il.Create(OpCodes.Ldfld,owner),il.Create(OpCodes.Call,method("GreetHome"))})
            done.GetILProcessor().InsertBefore(after,i);

        // Use the same active/queued priority as the label below the portrait.
        var portrait=method("PortraitButton").Body;
        var text=portrait.Instructions.Single(i=>i.Offset==0x8f7);
        if(text.OpCode!=OpCodes.Ldloc_S || text.Operand!=portrait.Variables[20] || text.Next.OpCode!=OpCodes.Stelem_Ref ||
            portrait.Variables[13].VariableType.FullName!="System.String" ||
            portrait.Instructions.Single(i=>i.Offset==0x614).Operand!=portrait.Variables[13])
            throw new InvalidDataException("UB hint");
        var slot=text.Next;
        portrait.GetILProcessor().InsertBefore(slot,il.Create(OpCodes.Ldloc_S,portrait.Variables[13]));
        portrait.GetILProcessor().InsertBefore(slot,il.Create(OpCodes.Call,guide("BurstHint")));

        // Route the menu to the existing HUD speed handler, including its
        // busy and reduced-motion checks. No writes to the user's settings.
        var act=method("BattleTemplateAction").Body.Instructions;
        Func<string,Instruction> branch=name=>act.Single(i=>i.OpCode==OpCodes.Ldstr && (string)i.Operand==name).Next.Next;
        var hud=branch("battle-hud.speed");
        var menu=branch("battle-menu.speed");
        if(hud.OpCode!=OpCodes.Brtrue || menu.OpCode!=OpCodes.Brtrue ||
           ((Instruction)hud.Operand).Offset!=0x25d || ((Instruction)menu.Operand).Offset!=0x29c)throw new InvalidDataException("speed");
        menu.Operand=hud.Operand;
        var data=method("BattleMenuTemplateData").Body;
        foreach(var i in data.Instructions.Where(x=>x.OpCode==OpCodes.Ldstr && ((string)x.Operand).StartsWith("演出速度 · ")).ToArray()){
            var next=i.Next;
            foreach(var ins in new[]{il.Create(OpCodes.Ldarg_0),il.Create(OpCodes.Ldfld,field("presentationMotion")),
                il.Create(OpCodes.Ldarg_0),il.Create(OpCodes.Ldfld,field("busy")),il.Create(OpCodes.Call,guide("SpeedLabel"))})
                data.GetILProcessor().InsertBefore(next,ins);
        }
    }
}
