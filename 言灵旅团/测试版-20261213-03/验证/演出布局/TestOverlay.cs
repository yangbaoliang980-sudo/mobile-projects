// Inspect a Windows Assembly-CSharp.dll. Only reads IL, does not run the game.
// An old build must fail the three geometry checks even though its branches are valid.
using System;
using System.Linq;
using Mono.Cecil;
using Mono.Cecil.Cil;
class TestOverlay {
    static bool Single(Instruction i,float value) {
        return i.OpCode==OpCodes.Ldc_R4 && (float)i.Operand==value;
    }
    // Interpret the small Rect expression from the installed IL. Stand in for the
    // mouse hit, vector coordinates and layout inputs without loading Unity.
    // Unsupported instructions in this pinned fragment must fail closed.
    static float[] RectAt(Instruction start,float x,float y,float cardLeft,float fraction,
                          bool playing,bool maze,bool ally) {
        var stack=new System.Collections.Generic.Stack<object>();
        object[] local=new object[48];
        local[4]="portrait";local[18]="effect";local[14]=maze?1:0;
        var pc=start;
        for(int step=0;step<100;step++) {
            var i=pc;pc=i.Next;
            switch(i.OpCode.Code) {
                case Code.Ldarg_0:stack.Push("this");break;
                case Code.Ldloc_S:case Code.Ldloc:case Code.Ldloca_S:case Code.Ldloca:
                    stack.Push(local[((VariableDefinition)i.Operand).Index]);break;
                case Code.Stloc:local[((VariableDefinition)i.Operand).Index]=stack.Pop();break;
                case Code.Ldloc_3:stack.Push(fraction);break;
                case Code.Ldc_I4_S:stack.Push((float)(sbyte)i.Operand);break;
                case Code.Ldc_R4:case Code.Ldstr:stack.Push(i.Operand);break;
                case Code.Dup:stack.Push(stack.Peek());break;
                case Code.Conv_R4:break;
                case Code.Sub:{float b=(float)stack.Pop();stack.Push((float)stack.Pop()-b);break;}
                case Code.Mul:{float b=(float)stack.Pop();stack.Push((float)stack.Pop()*b);break;}
                case Code.Br:case Code.Br_S:pc=(Instruction)i.Operand;break;
                case Code.Brfalse:case Code.Brfalse_S:if((int)stack.Pop()==0)pc=(Instruction)i.Operand;break;
                case Code.Ldfld:
                    stack.Pop();
                    switch(((FieldReference)i.Operand).Name){
                        case "x":stack.Push(x);break;
                        case "y":stack.Push(y);break;
                        case "side":stack.Push(ally?"PLAYER":"ENEMY");break;
                        case "fxBefore":stack.Push(playing?1:0);break;
                        default:throw new Exception(i.ToString());
                    }
                    break;
                case Code.Newobj:case Code.Call:
                    var method=(MethodReference)i.Operand;
                    switch(method.Name){
                        case "get_center":stack.Pop();stack.Push("center");break;
                        case "get_StudyLayoutRect":stack.Pop();stack.Push("study");break;
                        case "get_x":if((string)stack.Pop()!="study")throw new Exception();stack.Push(cardLeft);break;
                        case "get_y":if((string)stack.Pop()!="portrait")throw new Exception();stack.Push(y);break;
                        case "op_Equality":stack.Push((string)stack.Pop()==(string)stack.Pop()?1:0);break;
                        case "Clamp":{
                            float hi=(float)stack.Pop(),lo=(float)stack.Pop(),val=(float)stack.Pop();
                            stack.Push(Math.Min(hi,Math.Max(lo,val)));break;
                        }
                        case ".ctor":
                            if(method.DeclaringType.Name!="Rect"||stack.Count!=4)throw new Exception(i.ToString());
                            return stack.Reverse().Cast<float>().ToArray();
                        default:throw new Exception(i.ToString());
                    }
                    break;
                default:throw new Exception(i.ToString());
            }
        }
        throw new Exception("Rect constructor not reached");
    }
    static int Main(string[] args) {
        var m=ModuleDefinition.ReadModule(args.Single());
        var b=m.Types.Single(t=>t.Name=="Brigade");
        var p=b.Methods.Single(x=>x.Name=="PortraitButton").Body.Instructions;
        var q=b.Methods.Single(x=>x.Name=="DrawRoleEffects").Body.Instructions;
        foreach (var list in new[]{p,q})foreach(var i in list) {
            var target=i.Operand as Instruction;
            if(target!=null&&!list.Contains(target))throw new Exception("bad target");
        }
        var tip=p.Single(i=>Single(i,252));
        bool lifted=Single(tip.Previous.Previous,42)&&tip.Previous.OpCode==OpCodes.Sub &&
            tip.Previous.Previous.Previous.Operand==tip &&
            ((FieldReference)tip.Previous.Previous.Previous.Previous.Operand).Name=="fxBefore";
        bool bound=p.Any(i=>Single(i,264)&&i.Next.OpCode==OpCodes.Sub &&
            i.Previous.Operand.ToString().Contains("Rect::get_x") &&
            i.Next.Next.Operand.ToString().Contains("Mathf::Clamp")) &&
            p.Any(i=>i.Operand is MethodReference&&((MethodReference)i.Operand).Name=="get_StudyLayoutRect");
        bool lane=q.Any(i=>Single(i,194)&&i.Next.OpCode==OpCodes.Ldloc_3 && Single(i.Next.Next,8) &&
           i.Next.Next.Next.OpCode==OpCodes.Mul && i.Next.Next.Next.Next.OpCode==OpCodes.Sub &&
           Single(i.Next.Next.Next.Next.Next,110) && Single(i.Next.Next.Next.Next.Next.Next,32));
        var tipStart=p.Single(i=>Single(i,126)).Previous.Previous.Previous;
        var roleStart=q.Single(i=>i.OpCode==OpCodes.Ldstr&&(string)i.Operand=="护盾 +");
        while(roleStart.OpCode!=OpCodes.Ldarg_0)roleStart=roleStart.Previous;
        roleStart=roleStart.Next;
        int cases=0,skip=0,cards=0,shield=0;
        foreach(int team in Enumerable.Range(1,5))
        foreach(int slot in Enumerable.Range(0,team))
        foreach(int columns in Enumerable.Range(12,15))
        foreach(int rows in Enumerable.Range(2,9))
        foreach(bool fx in new[]{true,false})
        foreach(bool maze in new[]{true,false}){
            float shell=1176-(columns*21+78),top=767-(rows*26+127);
            float center=24+(shell-40)*(slot+.5f)/team;
            float[] rect=RectAt(tipStart,center,584,shell,0,fx,maze,true);
            if(rect[2]!=252||rect[3]!=(maze?66:43)||rect[0]<12||rect[1]<450)throw new Exception("tip geometry");
            float x=rect[0],y=rect[1],end=y+rect[3];
            cases++;
            if(fx&&x<370&&x+252>230&&y<564&&end>530)skip++;
            if(x+252>shell&&end>top)cards++;
        }
        // Ally columns are 112 apart. The tower boss bar ends at 176.
        // 232 is the top of the reserved status band in the reference fixture.
        for(int col=0;col<5;col++)for(int frame=0;frame<=100;frame++) {
            float f=frame/100f,foot=col%2==0?468:428;
            float x=568-112*col;
            var text=RectAt(roleStart,x,foot-65,0,f,true,false,true);
            var enemy=RectAt(roleStart,930,395,0,f,true,false,false);
            if(enemy[0]!=840||enemy[2]!=180||enemy[3]!=40||Math.Abs(enemy[1]-(300-25*f))>.001f)
                throw new Exception("enemy changed");
            if(text[0]+text[2]*.5f!=x)throw new Exception("not centered on recipient");
            float y=text[1],end=y+text[3];
            if(y-6<176||end+2>232||text[2]>112)shield++;
        }
        Console.WriteLine("Tip geometry: {0} combinations, skip overlaps {1}, card overlaps {2}",cases,skip,cards);
        Console.WriteLine("Ally label in reference corridor: {0} / 505 outside",shield);
        Console.WriteLine("Assembly hook checks (lift, clamp, lane): {0}, {1}, {2}",lifted,bound,lane);
        if(skip+cards+shield!=0||!lifted||!bound||!lane)return 1;
        if(!q.Any(i=>i.OpCode==OpCodes.Ldstr&&(string)i.Operand=="PLAYER")||
            !q.Any(i=>Single(i,95))||!q.Any(i=>Single(i,180))||
            !q.Any(i=>i.OpCode==OpCodes.Ldstr&&(string)i.Operand=="护盾 +"))return 2;
        return 0;
    }
}
