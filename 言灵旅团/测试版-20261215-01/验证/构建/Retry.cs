using System;
using System.Linq;
using System.IO;
using System.Security.Cryptography;
using Mono.Cecil;
using Mono.Cecil.Cil;

// For the exact Windows build named below. Keep Unity control IDs and drag release intact.
class Retry {
    static void Main(string[] args) {
        using(var hash=SHA256.Create())
            if(BitConverter.ToString(hash.ComputeHash(File.ReadAllBytes(args[0]))).Replace("-","").ToLowerInvariant()!="65a3ef221635394d4fbfedc77a8d56d04a516318f0bafe8838644495654e5670")
                throw new Exception("Unexpected baseline");
        var module=ModuleDefinition.ReadModule(args[0]);
        var type=module.GetType("Brigade");
        var method=type.Methods.Single(x=>x.Name=="HandleDuelBoardInput");
        var code=method.Body.Instructions.ToArray();
        var draw=type.Methods.Single(x=>x.Name=="DrawCardDuel").Body.Instructions;
        var error=type.Methods.Single(x=>x.Name=="DrawDuelError").Body.Instructions;
        var start=code[8];
        if(code[7].OpCode!=OpCodes.Stloc_0 || ((MethodReference)draw[57].Operand).Name!="DrawDuelError")
            throw new Exception("Unexpected layout");
        var ctor=(MethodReference)draw[56].Operand;
        var rect=new VariableDefinition(ctor.DeclaringType);
        method.Body.Variables.Add(rect);
        var il=method.Body.GetILProcessor();
        Action<Instruction> emit=x=>il.InsertBefore(start,x);
        // On MouseDown inside the visible error strip, let the subsequent GUI.Button
        // own this event. No Use(), hotControl or held-hand write on this path.
        emit(il.Create(OpCodes.Ldarg_1));
        emit(il.Create(OpCodes.Callvirt,(MethodReference)code[9].Operand));
        emit(il.Create(OpCodes.Brtrue,start));
        emit(il.Create(OpCodes.Ldarg_0));
        emit(il.Create(OpCodes.Ldfld,(FieldReference)error[1].Operand));
        emit(il.Create(OpCodes.Ldstr,""));
        emit(il.Create(OpCodes.Call,(MethodReference)error[3].Operand));
        emit(il.Create(OpCodes.Brtrue,start));
        foreach(var n in draw.Skip(52).Take(4))emit(il.Create(OpCodes.Ldc_R4,(float)n.Operand));
        emit(il.Create(OpCodes.Newobj,ctor));
        emit(il.Create(OpCodes.Stloc,rect));
        emit(il.Create(OpCodes.Ldloca,rect));
        emit(il.Create(OpCodes.Ldarg_1));
        emit(il.Create(OpCodes.Callvirt,(MethodReference)code[21].Operand));
        emit(il.Create(OpCodes.Call,(MethodReference)code[22].Operand));
        emit(il.Create(OpCodes.Brfalse,start));
        emit(il.Create(OpCodes.Ret));
        module.Write(args[1]);
    }
}
