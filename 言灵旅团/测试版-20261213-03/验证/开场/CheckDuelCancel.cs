using System;
using System.Linq;
using Mono.Cecil;

// Inspect the actual Windows assembly. Check the input gate, the one-shot dispatch,
// and the hand prompt independently of the backend's order tests.
class CheckDuelCancel {
    static int Main(string[] args) {
        var m=ModuleDefinition.ReadModule(args[0]);
        Func<string,string,string,bool> calls=(type,fn,name)=>m.Types.Single(t=>t.Name==type).Methods.Single(x=>x.Name==fn)
            .Body.Instructions.Any(i=>i.Operand is MethodReference && ((MethodReference)i.Operand).Name==name);
        bool queue=calls("Brigade","HandleDuelStudyGesture","MayCancelFlip");
        bool take=calls("Brigade","DrawDuelWord","ConsumeCancel") && calls("Brigade","DrawDuelWord","DuelSend");
        bool tray=calls("Brigade","DrawDuelHandTray","TargetLine");
        bool motion=calls("StarOpening","Draw","AwaitingMotion");
        Console.WriteLine("can queue Escape {0}, validate dispatch {1}, targeted hand cue {2}, await motion {3}",queue,take,tray,motion);
        return queue && take && tray && motion ? 0 : 1;
    }
}
