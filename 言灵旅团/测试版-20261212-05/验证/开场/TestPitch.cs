using System;
class TestPitch {
    static void Main(){
        string[] inputs={null,"","⓪","①","②","⓪／③","⓪／②","0", "⓪\n時間", "<b>⓪</b>\n森", "①／⓪／③"};
        string[] exp={null,"","(0)","①","②","(0)／③","(0)／②","0","(0)\n時間", "<b>(0)</b>\n森","①／(0)／③"};
        for(int i=0;i<inputs.Length;i++){
            string a=JourneyUI.Pitch(inputs[i]);
            if(a!=exp[i] || JourneyUI.Pitch(a)!=a)throw new Exception("pitch "+i);
        }
        Console.WriteLine("PASS 11 pitch cases, including mixed and rich text, null, plain 0 and idempotence");
    }
}
