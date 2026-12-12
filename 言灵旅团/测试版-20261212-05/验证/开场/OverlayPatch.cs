// Link-time modification for the pinned Windows player. No runtime dependency on Cecil.
using System;
using System.Linq;
using Mono.Cecil;
using Mono.Cecil.Cil;

public static class OverlayPatch {
    static bool FloatAt(Instruction i, float n) {
        return i.OpCode==OpCodes.Ldc_R4 && (float)i.Operand==n;
    }
    static void Before(ILProcessor il, Instruction at, params Instruction[] block) {
        foreach(var ins in block) il.InsertBefore(at,ins);
    }
    public static void Apply(ModuleDefinition m, TypeDefinition b) {
        // Follow the actual left edge of the study card, including custom column counts.
        // Keep the entire hover panel above the skip control during playback.
        var p=b.Methods.Single(a=>a.Name=="PortraitButton");
        var code=p.Body.Instructions;
        var il=p.Body.GetILProcessor();
        var width=code.Single(i=>FloatAt(i,252));
        var bound=code.Single(i=>FloatAt(i,936));
        if(width.Previous.OpCode!=OpCodes.Sub||!FloatAt(bound.Previous,12)||
           !bound.Next.Operand.ToString().Contains("Mathf::Clamp"))
            throw new InvalidOperationException("Changed portrait tooltip");
        var layout=b.Methods.Single(a=>a.Name=="get_StudyLayoutRect");
        var xpos=code.Select(i=>i.Operand).OfType<MethodReference>()
           .First(fn=>fn.DeclaringType.FullName=="UnityEngine.Rect"&&fn.Name=="get_x");
        var card=new VariableDefinition(layout.ReturnType);
        p.Body.Variables.Add(card);
        Before(il,bound,il.Create(OpCodes.Ldarg_0),il.Create(OpCodes.Call,layout),
            il.Create(OpCodes.Stloc,card),il.Create(OpCodes.Ldloca,card),
            il.Create(OpCodes.Call,xpos),il.Create(OpCodes.Ldc_R4,264f));
        bound.OpCode=OpCodes.Sub;bound.Operand=null;
        Before(il,width,il.Create(OpCodes.Ldarg_0),
            il.Create(OpCodes.Ldfld,b.Fields.Single(f=>f.Name=="fxBefore")),
            il.Create(OpCodes.Brfalse,width),il.Create(OpCodes.Ldc_R4,42f),il.Create(OpCodes.Sub));

        // The player party's supports used to start at foot.y - 160.
        // Use a shared lane below the boss panel while keeping the recipient's X.
        // Leave the enemy rectangle, effects, labels and simulation untouched.
        var q=b.Methods.Single(a=>a.Name=="DrawRoleEffects");
        il=q.Body.GetILProcessor();
        var amount=q.Body.Instructions.Single(i=>FloatAt(i,95)&&i.Next.OpCode==OpCodes.Sub&&i.Next.Next.OpCode==OpCodes.Ldloc_3);
        var start=amount;
        for(int j=0;j<6;j++)start=start.Previous;
        var ctor=amount;
        while(ctor!=null&&ctor.OpCode!=OpCodes.Newobj)ctor=ctor.Next;
        var actor=q.Body.Variables[14];
        if(actor.VariableType.FullName!="Brigade/Unit"||start.OpCode!=OpCodes.Ldloc_S||
           !start.Next.Operand.ToString().EndsWith("Vector2::x")||!FloatAt(start.Next.Next,90)||
           !FloatAt(ctor.Previous,40)||!FloatAt(ctor.Previous.Previous,180)||
           !ctor.Operand.ToString().Contains("UnityEngine.Rect::.ctor")||
           q.Body.Variables[3].VariableType.MetadataType!=MetadataType.Single)
            throw new InvalidOperationException("Changed role feedback");
        var side=b.NestedTypes.Single(t=>t.Name=="Unit").Fields.Single(f=>f.Name=="side");
        var equality=b.Methods.Where(fn=>fn.HasBody).SelectMany(fn=>fn.Body.Instructions)
            .Select(i=>i.Operand).OfType<MethodReference>()
            .First(fn=>fn.DeclaringType.FullName=="System.String"&&fn.Name=="op_Equality");
        var ally=new VariableDefinition(m.TypeSystem.Boolean);
        q.Body.Variables.Add(ally);
        Before(il,start,
            il.Create(OpCodes.Ldloc,actor),il.Create(OpCodes.Ldfld,side),
            il.Create(OpCodes.Ldstr,"PLAYER"),il.Create(OpCodes.Call,equality),
            il.Create(OpCodes.Dup),il.Create(OpCodes.Stloc,ally),il.Create(OpCodes.Brfalse,start),
            il.Create(OpCodes.Ldloc,(VariableDefinition)start.Operand),
            il.Create(OpCodes.Ldfld,(FieldReference)start.Next.Operand),
            il.Create(OpCodes.Ldc_R4,55f),il.Create(OpCodes.Sub),
            il.Create(OpCodes.Ldc_R4,194f),il.Create(OpCodes.Ldloc_3),
            il.Create(OpCodes.Ldc_R4,8f),il.Create(OpCodes.Mul),il.Create(OpCodes.Sub),
            il.Create(OpCodes.Ldc_R4,110f),il.Create(OpCodes.Ldc_R4,32f),il.Create(OpCodes.Br,ctor));
        var size=q.Body.Instructions.Single(i=>i.OpCode==OpCodes.Ldc_I4_S&&(sbyte)i.Operand==26&&FloatAt(i.Next,.45f));
        // Preserve the built-in contrast rim at size 24. Keep 26 for enemy feedback.
        var color=size.Next;
        Before(il,color,il.Create(OpCodes.Ldloc,ally),il.Create(OpCodes.Brfalse,color),
            il.Create(OpCodes.Pop),il.Create(OpCodes.Ldc_I4_S,(sbyte)24));
        Console.WriteLine("W32   PortraitButton tip bound/lift, DrawRoleEffects player label lane");
    }
}
