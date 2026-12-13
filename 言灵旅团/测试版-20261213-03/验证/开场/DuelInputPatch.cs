using System;
using System.Linq;
using Mono.Cecil;
using Mono.Cecil.Cil;

public static class DuelInputPatch {
    static void Insert(MethodDefinition fn,Instruction anchor,params Instruction[] steps) {
        var il=fn.Body.GetILProcessor();
        foreach(var step in steps)il.InsertBefore(anchor,step);
    }
    public static void Apply(ModuleDefinition m,TypeDefinition b) {
        Func<string,MethodDefinition> method=n=>b.Methods.Single(f=>f.Name==n);
        Func<string,FieldDefinition> field=n=>b.Fields.Single(f=>f.Name==n);
        var helper=m.Types.Single(t=>t.Name=="DuelCompass");
        Func<string,MethodDefinition> hook=n=>helper.Methods.Single(f=>f.Name==n);
        var slot=new FieldDefinition("cancelAfterFlip",FieldAttributes.Private,field("duelRetry").FieldType);
        b.Fields.Add(slot);

        var gesture=method("HandleDuelStudyGesture");
        var code=gesture.Body.Instructions;
        var begin=code[0];
        var op=gesture.Body.GetILProcessor();
        var eventType=(MethodReference)code[3].Operand;
        var use=(MethodReference)code[13].Operand;
        if(eventType.Name!="get_type" || use.Name!="Use" || code[17].Operand!=method("BackShortcut"))
            throw new InvalidOperationException("Unexpected duel event dispatch");
        // Only intercept the mapped Back key while an ungraded flip request is in flight.
        Insert(gesture,begin,
            op.Create(OpCodes.Ldarg_0),op.Create(OpCodes.Ldfld,field("duelLoading")),op.Create(OpCodes.Brfalse,begin),
            op.Create(OpCodes.Ldarg_1),op.Create(OpCodes.Callvirt,eventType),op.Create(OpCodes.Ldc_I4_4),op.Create(OpCodes.Bne_Un,begin),
            op.Create(OpCodes.Ldarg_0),op.Create(OpCodes.Call,method("get_DuelSyncLocked")),op.Create(OpCodes.Brtrue,begin),
            op.Create(OpCodes.Ldarg_0),op.Create(OpCodes.Ldarg_1),op.Create(OpCodes.Call,method("BackShortcut")),op.Create(OpCodes.Brfalse,begin),
            op.Create(OpCodes.Ldarg_0),op.Create(OpCodes.Ldfld,field("duelRetry")),
            op.Create(OpCodes.Ldarg_0),op.Create(OpCodes.Call,method("get_DuelOrder")),
            op.Create(OpCodes.Call,hook("MayCancelFlip")),op.Create(OpCodes.Brfalse,begin),
            op.Create(OpCodes.Ldarg_0),op.Create(OpCodes.Ldarg_0),op.Create(OpCodes.Ldfld,field("duelRetry")),op.Create(OpCodes.Stfld,slot),
            op.Create(OpCodes.Ldarg_1),op.Create(OpCodes.Callvirt,use),op.Create(OpCodes.Ret));

        var draw=method("DrawDuelWord");
        begin=draw.Body.Instructions[0];
        op=draw.Body.GetILProcessor();
        var send=method("DuelSend");
        if(send.Parameters.Count!=3)throw new InvalidOperationException("DuelSend signature");
        // Return to the original dispatcher before automatic swipe settlement can begin.
        Insert(draw,begin,
            op.Create(OpCodes.Ldarg_0),op.Create(OpCodes.Ldfld,slot),op.Create(OpCodes.Brfalse,begin),
            op.Create(OpCodes.Ldarg_0),op.Create(OpCodes.Ldfld,field("duelLoading")),op.Create(OpCodes.Brtrue,begin),
            op.Create(OpCodes.Ldarg_0),op.Create(OpCodes.Ldflda,slot),
            op.Create(OpCodes.Ldarg_0),op.Create(OpCodes.Ldfld,field("duelRetry")),
            op.Create(OpCodes.Ldarg_0),op.Create(OpCodes.Call,method("get_DuelOrder")),
            op.Create(OpCodes.Ldarg_0),op.Create(OpCodes.Ldfld,field("duelError")),
            op.Create(OpCodes.Ldarg_0),op.Create(OpCodes.Call,method("get_DuelSyncLocked")),
            op.Create(OpCodes.Call,hook("ConsumeCancel")),op.Create(OpCodes.Brfalse,begin),
            op.Create(OpCodes.Ldarg_0),op.Create(OpCodes.Ldstr,"cancel"),
            op.Create(OpCodes.Ldnull),op.Create(OpCodes.Ldnull),op.Create(OpCodes.Call,send),op.Create(OpCodes.Ret));

        var actions=method("DrawDuelStudyActions");
        var label=actions.Body.Instructions.Single(i=>i.OpCode==OpCodes.Ldstr && (string)i.Operand=="取消出牌");
        op=actions.Body.GetILProcessor();
        Insert(actions,label.Next,
            op.Create(OpCodes.Ldarg_0),op.Create(OpCodes.Ldfld,slot),
            op.Create(OpCodes.Ldarg_0),op.Create(OpCodes.Ldfld,field("duelRetry")),
            op.Create(OpCodes.Ldarg_0),op.Create(OpCodes.Ldfld,field("duelLoading")),
            op.Create(OpCodes.Call,hook("CancelLabel")));

        var hand=method("DrawDuelHandTray");
        var title=hand.Body.Instructions.Single(i=>i.Offset==0xb3);
        if(((MethodReference)title.Operand).Name!="Concat")throw new InvalidOperationException("Tray title");
        hand.Body.Instructions.Single(i=>i.OpCode==OpCodes.Ldc_I4 && (int)i.Operand==191).Operand=238;
        op=hand.Body.GetILProcessor();
        Insert(hand,title.Next,
            op.Create(OpCodes.Ldarg_0),op.Create(OpCodes.Ldfld,field("duelPick")),
            op.Create(OpCodes.Ldarg_0),op.Create(OpCodes.Ldfld,field("duelState")),
            op.Create(OpCodes.Call,hook("TargetLine")));
    }
}
