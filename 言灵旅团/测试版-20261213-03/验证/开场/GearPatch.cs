using System;
using System.Linq;
using Mono.Cecil;
using Mono.Cecil.Cil;

// These offsets are checked against the pinned Unity build. Keep the existing
// request, revision, confirmation, failure and replay paths for every entry.
public static class GearPatch {
    static void Before(MethodBody body,Instruction anchor,params Instruction[] code) {
        var il=body.GetILProcessor();
        foreach(var i in code)il.InsertBefore(anchor,i);
    }
    static void Expect(Instruction i,object operand) {
        if(!object.Equals(i.Operand,operand))throw new Exception("gear anchor: "+i);
    }
    static void Clear(Instruction[] row,int from,int end) {
        for(int i=from;i<end;i++){row[i].OpCode=OpCodes.Nop; row[i].Operand=null;}
    }
    static void Widen(MethodBody body) {
        foreach(var i in body.Instructions.Where(i=>i.OpCode.OperandType==OperandType.ShortInlineBrTarget)) {
            string name=i.OpCode.Code.ToString();
            if(!name.EndsWith("_S"))throw new Exception(name);
            i.OpCode=(OpCode)typeof(OpCodes).GetField(name.Substring(0,name.Length-2)).GetValue(null);
        }
    }
    public static void Apply(ModuleDefinition m,TypeDefinition b) {
        Func<string,MethodDefinition> fn=name=>b.Methods.Single(it=>it.Name==name);
        Func<string,FieldDefinition> fld=name=>b.Fields.Single(it=>it.Name==name);
        var ui=m.Types.Single(t=>t.Name=="GearUI");
        Func<string,MethodDefinition> label=name=>ui.Methods.Single(it=>it.Name==name);
        var item=b.NestedTypes.Single(t=>t.Name=="EquipmentDrop");
        var craft=new FieldDefinition("auto_craft",FieldAttributes.Public,m.TypeSystem.Boolean);
        var note=new FieldDefinition("auto_note",FieldAttributes.Public,m.TypeSystem.String);
        item.Fields.Add(craft);item.Fields.Add(note);
        var eq=fn("DrawEquipmentPage").Body;
        var p=eq.Instructions.ToArray();
        Expect(p[375],"开花"); Expect(p[387],"更多"); Expect(p[402],(sbyte)83); Expect(p[407],84f);
        if(p[421].OpCode!=OpCodes.Ldc_I4_6||p[390].OpCode!=OpCodes.Ldc_I4_7)throw new Exception("growth tabs");
        Clear(p,359,389); p[359].OpCode=OpCodes.Call; p[359].Operand=label("Tabs");
        Clear(p,390,395); p[390].OpCode=OpCodes.Call; p[390].Operand=label("Sections");
        p[402].Operand=(sbyte)73; p[407].Operand=74f; p[421].OpCode=OpCodes.Ldc_I4_7;
        // Share the available height. Both 21px labels clear the gilt borders.
        Expect(p[795],58f);Expect(p[839],247f);Expect(p[840],530f);Expect(p[841],184f);Expect(p[842],28f);
        p[795].Operand=43f;
        p[839].Operand=244f; p[840].Operand=516f; p[841].Operand=190f; p[842].Operand=42f;
        Expect(p[800],"Rank 提升");
        p[800].OpCode=OpCodes.Ldloc_3; p[800].Operand=null;
        Before(eq,p[801],Instruction.Create(OpCodes.Ldloc,eq.Variables[25]),Instruction.Create(OpCodes.Call,label("RankButton")));
        Expect(p[854],"一键装备");
        p[854].OpCode=OpCodes.Ldloc;p[854].Operand=eq.Variables[26];
        Before(eq,p[855],Instruction.Create(OpCodes.Call,label("FillButton")));
        p[867].Operand="仅填预览中的空槽，优先使用库存。";
        Widen(eq);

        var detail=fn("DrawEquipmentPageDetail").Body;
        var d=detail.Instructions.ToArray();
        Expect(d[366],"没有空闲装备，请查看入手方法。");
        d[366].OpCode=OpCodes.Ldloc_1; d[366].Operand=null;
        Before(detail,d[367],Instruction.Create(OpCodes.Ldfld,note),Instruction.Create(OpCodes.Ldloc_1),
            Instruction.Create(OpCodes.Ldfld,craft),Instruction.Create(OpCodes.Call,label("Detail")));
        foreach(int i in new[]{405,450}){
            Expect(d[i],item.Fields.Single(it=>it.Name=="available"));
            Before(detail,d[i+1],Instruction.Create(OpCodes.Ldloc_1),Instruction.Create(OpCodes.Ldfld,craft),
                Instruction.Create(OpCodes.Ldloc_1),Instruction.Create(OpCodes.Ldfld,note),Instruction.Create(OpCodes.Call,label("Allowed")));
        }
        Expect(d[441],"装备");
        d[441].OpCode=OpCodes.Ldloc_1;d[441].Operand=null;
        Before(detail,d[442],Instruction.Create(OpCodes.Ldfld,craft),Instruction.Create(OpCodes.Call,label("EquipButton")));
        Widen(detail);

        var overlay=fn("DrawEquipmentPageOverlay").Body;
        var o=overlay.Instructions.ToArray();
        Expect(o[174],"选择只切换详情，确认装备后才会消耗库存。");
        o[174].Operand="点选查看详情，材料足够可直接合成并装备。确认后才扣除材料。";
        Expect(o[318],"空闲 ");
        Before(overlay,o[327],Instruction.Create(OpCodes.Ldloc,overlay.Variables[5]),
            Instruction.Create(OpCodes.Ldfld,craft),Instruction.Create(OpCodes.Call,label("ListStatus")));
        Widen(overlay);

        var ask=fn("AskEquipmentPageEquip").Body;
        var a=ask.Instructions.ToArray();
        Expect(a[168],"equipmentEquip");
        Before(ask,a[162],Instruction.Create(OpCodes.Ldarg_1),Instruction.Create(OpCodes.Ldfld,craft),
            Instruction.Create(OpCodes.Ldarg_1),Instruction.Create(OpCodes.Ldfld,note),Instruction.Create(OpCodes.Ldarg_3),
            Instruction.Create(OpCodes.Ldnull),Instruction.Create(OpCodes.Cgt_Un),Instruction.Create(OpCodes.Call,label("Inventory")));
        var dialog=fn("DrawEquipmentConfirmBody").Body;
        var body=dialog.Instructions.ToArray();
        Expect(body[268],"当前持有：记忆碎片 ");
        Before(dialog,body[303],Instruction.Create(OpCodes.Ldarg_0),Instruction.Create(OpCodes.Ldfld,fld("equipmentConfirmOp")),
            Instruction.Create(OpCodes.Ldarg_0),Instruction.Create(OpCodes.Ldstr,"装备合成碎片"),
            Instruction.Create(OpCodes.Call,fn("MaterialCount")),Instruction.Create(OpCodes.Call,label("Held")));
        Widen(dialog);

        var bill=fn("DrawEquipmentFillBill").Body;
        var f=bill.Instructions.ToArray();
        Expect(f[144],"name"); Expect(f[264]," 件 · 使用仓库空闲装备 · 已穿装备保留");
        Before(bill,f[153],Instruction.Create(OpCodes.Ldloc_1),Instruction.Create(OpCodes.Call,label("FillRow")));
        f[153].Operand=(sbyte)16;
        Clear(f,258,266);
        Before(bill,f[266],Instruction.Create(OpCodes.Ldarg_1),Instruction.Create(OpCodes.Ldarg_0),
            Instruction.Create(OpCodes.Ldstr,"装备合成碎片"),Instruction.Create(OpCodes.Call,fn("MaterialCount")),
            Instruction.Create(OpCodes.Call,label("FillSummary")));
        Widen(bill);

        // Recipe root also offers the shortcut. The old "craft into inventory"
        // option, nested recipes, item already worn and unique unlock are untouched.
        var recipe=fn("DrawEquipmentRecipe").Body;
        var r=recipe.Instructions.ToArray();
        Expect(r[1522],fld("recipeCreatedItem")); Expect(r[1699],"制作");
        Expect(r[1616],fn("AskEquipmentPageEquip"));
        r[1699].Operand="仅制作入库";
        var enter=r[1521];
        var current=(FieldReference)r[1524].Operand;
        if(current.FieldType!=item || r[1591].OpCode!=OpCodes.Newobj)throw new Exception("recipe slot");
        Before(recipe,enter,
            Instruction.Create(OpCodes.Ldloc_0),Instruction.Create(OpCodes.Ldfld,current),Instruction.Create(OpCodes.Ldfld,craft),
            Instruction.Create(OpCodes.Brfalse,enter),
            Instruction.Create(OpCodes.Ldloc_0),Instruction.Create(OpCodes.Ldfld,current),Instruction.Create(OpCodes.Ldfld,note),
            Instruction.Create(OpCodes.Brfalse,enter),
            Instruction.Create(OpCodes.Ldarg_0),Instruction.Create(OpCodes.Ldfld,fld("equipmentItems")),
            Instruction.Create(OpCodes.Ldarg_0),Instruction.Create(OpCodes.Ldfld,fld("equipmentSelection")),
            Instruction.Create(OpCodes.Ldelem_Ref),Instruction.Create(OpCodes.Ldloc_0),Instruction.Create(OpCodes.Ldfld,current),
            Instruction.Create(OpCodes.Bne_Un,enter),
            Instruction.Create(OpCodes.Ldarg_0),Instruction.Create(OpCodes.Ldfld,fld("equipmentLoadouts")),
            Instruction.Create(OpCodes.Ldloc_0),Instruction.Create(OpCodes.Ldftn,(MethodReference)r[1536].Operand),
            Instruction.Create(OpCodes.Newobj,(MethodReference)r[1537].Operand),Instruction.Create(OpCodes.Call,(MethodReference)r[1538].Operand),
            Instruction.Create(OpCodes.Brtrue,enter),
            Instruction.Create(OpCodes.Ldloc,recipe.Variables[15]),Instruction.Create(OpCodes.Ldloc_0),Instruction.Create(OpCodes.Ldfld,current),
            Instruction.Create(OpCodes.Ldfld,note),Instruction.Create(OpCodes.Call,label("RecipeHelp")),Instruction.Create(OpCodes.Stloc,recipe.Variables[15]),
            Instruction.Create(OpCodes.Ldarg_0),Instruction.Create(OpCodes.Ldc_R4,460f),Instruction.Create(OpCodes.Ldc_R4,662f),
            Instruction.Create(OpCodes.Ldc_R4,250f),Instruction.Create(OpCodes.Ldc_R4,55f),Instruction.Create(OpCodes.Newobj,(MethodReference)r[1584].Operand),
            Instruction.Create(OpCodes.Ldstr,"合成并装备"),Instruction.Create(OpCodes.Ldc_I4_1),Instruction.Create(OpCodes.Ldarg_1),
            Instruction.Create(OpCodes.Ldc_I4_0),Instruction.Create(OpCodes.Call,fn("Tile")),Instruction.Create(OpCodes.Brfalse,enter),
            Instruction.Create(OpCodes.Ldarg_0),Instruction.Create(OpCodes.Ldc_I4_0),Instruction.Create(OpCodes.Stfld,fld("equipmentPageOverlay")),
            Instruction.Create(OpCodes.Br,r[1591]));
        Widen(recipe);

        // The roster has its own picker. Reuse the exact same equipment dialog,
        // including the ingredient bill and the previous item returned to storage.
        var filter=b.NestedTypes.SelectMany(t=>t.Methods).Single(t=>t.Name=="<DrawEquipmentSlotPicker>b__2").Body;
        var avail=filter.Instructions.Single(i=>i.Operand==item.Fields.Single(x=>x.Name=="available"));
        Before(filter,avail.Next,Instruction.Create(OpCodes.Ldarg_1),Instruction.Create(OpCodes.Ldfld,craft),
            Instruction.Create(OpCodes.Ldarg_1),Instruction.Create(OpCodes.Ldfld,note),Instruction.Create(OpCodes.Call,label("Allowed")));
        var picker=fn("DrawEquipmentSlotPicker").Body;
        var q=picker.Instructions.ToArray();
        Expect(q[125],"点击装备装入该槽 · 不可卸下，可换装"); Expect(q[442],"equipmentEquip");
        q[125].Operand="点选预览消耗与属性，材料足够可直接合成并装备";
        q[153].Operand="暂无可用装备，去冒险收集装备和碎片吧";
        var old=(FieldReference)q[341].Operand;
        var slot=(FieldReference)q[36].Operand;
        Before(picker,q[286],Instruction.Create(OpCodes.Ldloc,picker.Variables[5]),Instruction.Create(OpCodes.Ldfld,craft),
            Instruction.Create(OpCodes.Ldloc,picker.Variables[7]),Instruction.Create(OpCodes.Ldc_I4_0),Instruction.Create(OpCodes.Ceq),
            Instruction.Create(OpCodes.And),Instruction.Create(OpCodes.Call,label("PickerName")));
        Clear(q,340,448);
        Before(picker,q[448],Instruction.Create(OpCodes.Ldarg_0),Instruction.Create(OpCodes.Ldloc,picker.Variables[5]),
            Instruction.Create(OpCodes.Ldloc_0),Instruction.Create(OpCodes.Ldfld,slot),Instruction.Create(OpCodes.Ldloc_0),
            Instruction.Create(OpCodes.Ldfld,old),Instruction.Create(OpCodes.Call,fn("AskEquipmentPageEquip")));
        // All skipped rows branch to q[448] and therefore do not enter this call.
        Widen(picker);

        var rank=fn("RankTrainingData").Body;
        Before(rank,rank.Instructions.Last(),Instruction.Create(OpCodes.Ldarg_2),Instruction.Create(OpCodes.Ldloc,rank.Variables[4]),
            Instruction.Create(OpCodes.Ldloc,rank.Variables[2]),Instruction.Create(OpCodes.Ldarg_0),Instruction.Create(OpCodes.Ldfld,fld("notice")),
            Instruction.Create(OpCodes.Call,label("Rank")));
        var star=fn("BlossomTrainingData").Body;
        Before(star,star.Instructions.Last(),Instruction.Create(OpCodes.Ldarg_2),Instruction.Create(OpCodes.Ldloc,star.Variables[6]),
            Instruction.Create(OpCodes.Ldarg_0),Instruction.Create(OpCodes.Ldfld,fld("equipmentMemoryShards")),Instruction.Create(OpCodes.Call,label("Blossom")));
        // The stat dialog title comes from the authored template, not its data.
        var ribbon=fn("DrawMigratedTemplateNative").Body;
        var title=ribbon.Instructions.Single(i=>i.Operand==fn("EquipmentRibbon"));
        var text=title.Next.Next.Next.Next.Next;
        if(text.OpCode!=OpCodes.Ldfld||((FieldReference)text.Operand).Name!="text")throw new Exception("growth ribbon");
        Before(ribbon,text.Next,Instruction.Create(OpCodes.Call,label("Ribbon")));
        Widen(ribbon);
        var confirm=fn("GrowthConfirmTemplateData").Body;
        Before(confirm,confirm.Instructions.Last(),Instruction.Create(OpCodes.Ldarg_1),Instruction.Create(OpCodes.Ldarg,fn("GrowthConfirmTemplateData").Parameters[3]),
            Instruction.Create(OpCodes.Ldarg_0),Instruction.Create(OpCodes.Ldfld,fld("equipmentMemoryShards")),Instruction.Create(OpCodes.Call,label("Confirm")));
        var arm=fn("ArmGrowthReceipt").Body;
        var clone=arm.Instructions.Single(i=>i.Operand==fld("pendingGrowthBefore"));
        Before(arm,clone,Instruction.Create(OpCodes.Ldarg_0),Instruction.Create(OpCodes.Ldfld,fld("equipmentPreviews")),
            Instruction.Create(OpCodes.Ldarg_1),Instruction.Create(OpCodes.Call,label("Capture")));
        var receipt=fn("CommitGrowthReceipt").Body;
        var win=receipt.Instructions.Single(i=>i.Operand==fld("growthReceiptAt")).Next;
        Before(receipt,win,Instruction.Create(OpCodes.Ldarg_0),Instruction.Create(OpCodes.Ldarg_0),
            Instruction.Create(OpCodes.Ldfld,fld("growthReceiptBalance")),Instruction.Create(OpCodes.Ldarg_1),
            Instruction.Create(OpCodes.Ldarg_0),Instruction.Create(OpCodes.Ldfld,fld("pendingGrowthBefore")),Instruction.Create(OpCodes.Ldloc_0),
            Instruction.Create(OpCodes.Ldarg_0),Instruction.Create(OpCodes.Ldfld,fld("pendingGrowthSlots")),
            Instruction.Create(OpCodes.Call,label("Receipt")),Instruction.Create(OpCodes.Stfld,fld("growthReceiptBalance")));
        receipt.Instructions.Single(i=>object.Equals(i.Operand,"才能开花完成")).Operand="升星成功 · 才能开花";
        foreach(string name in new[]{"DrawEquipmentInventory","DrawEquipmentSlots"}){
            var oldFill=fn(name).Body.Instructions.Single(i=>object.Equals(i.Operand,"一键装备（填满空槽）"));
            oldFill.Operand="一键装备 · 预览";
        }
    }
}
