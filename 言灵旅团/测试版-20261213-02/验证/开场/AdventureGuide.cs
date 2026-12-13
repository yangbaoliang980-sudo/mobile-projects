public static class AdventureGuide {
    // Only redirect when an inserted, optional encounter hides the next open
    // main story node. Never unlock a node or change the actual stage list.
    public static int Next(int fallback, Brigade.Stage[] stages) {
        if (stages==null || fallback<0 || fallback>=stages.Length) return fallback;
        for (int i=0; i<stages.Length; i++) {
            var st=stages[i];
            if (st!=null && st.unlocked && !st.valid_confirmed_clear &&
                st.stage_id!=null && st.stage_id.StartsWith("MOCK_P07_STAGE_",System.StringComparison.Ordinal))
                return i;
        }
        return fallback;
    }
    public static string Greeting(string previous, Brigade.Stage[] stages, int hero, int count, bool active, string[] lines) {
        if (active || count<=0 || lines==null || hero<0 || hero>=lines.Length) return previous;
        if (!JournalRules.Map(stages,0)) return lines[hero];
        if (!JournalRules.TowerVisible(stages,0)) {
            if (hero==0) return "广场的面包店又开门啦！\n带上两份去观测塔吧。";
            if (hero==1) return "广场的那页纸，我收好了。\n下一站是观测塔。";
            if (hero==2) return "看，纸上有一道箭头！\n把它带到观测塔试试吧？";
            return "还记得广场的箭头吗？\n它指着那座观测塔。";
        }
        int n=Next(0,stages);
        if (n<stages.Length && stages[n]!=null && stages[n].unlocked && !stages[n].valid_confirmed_clear && stages[n].stage_id=="MOCK_P07_STAGE_003")
            return "听，指针又响了！\n声音从回廊那边传来。";
        if(n<stages.Length && stages[n]!=null && stages[n].unlocked && !stages[n].valid_confirmed_clear && stages[n].stage_id=="MOCK_P07_STAGE_004")
            return "别出声，听见了吗？\n书库里有人在翻页。";
        return lines[hero];
    }
    public static string Destination(string original,Brigade.Stage[] stages) {
        int n=Next(0,stages);
        if (stages==null || n>=stages.Length || stages[n]==null || !stages[n].unlocked || stages[n].valid_confirmed_clear) return original;
        string id=stages[n].stage_id;
        if (id=="MOCK_P07_STAGE_001") return "前往中央广场";
        if (id=="MOCK_P07_STAGE_002") return "追着箭头去观测塔";
        if (id=="MOCK_P07_STAGE_003") return "循着钟声去回廊";
        if(id=="MOCK_P07_STAGE_004") return "推开封印书库的门";
        return original;
    }
    public static string ReadPage(string[] pages,int region) {
        if(pages!=null && region>=0 && region<pages.Length) return FieldNotes.Insert(pages[region],region);
        return "旅团走到了最后一座城门。风吹动书页，中央广场拾到的那张纸从手记里滑了出来。纸上那枚浅浅的箭头，如今指向了回家的路。";
    }
    public static string BurstHint(string gauge,string state) {
        if(state!="已预约" && state!="UB 发动")return gauge;
        if(string.IsNullOrEmpty(gauge))return state;
        if(gauge.StartsWith("UB 就绪",System.StringComparison.Ordinal))return state+gauge.Substring(5);
        return gauge.StartsWith("UB ",System.StringComparison.Ordinal)?state+" · "+gauge.Substring(3):state;
    }
    public static string SpeedLabel(string original,string motion,bool busy) {
        if(motion=="none")return "演出关闭 · 速度锁定";
        if(motion=="reduced")return "减弱演出 · 速度锁定";
        return busy?"演出中 · 暂不可切换":original;
    }
    public static int Advance(int page,Brigade.Stage[] stages) {
        return page>=0 && page<3 && JournalRules.Unlocked(stages,page+1)?page+1:0;
    }
    public static string TextFor(string original,int region,int page,Brigade.Stage[] stages) {
        if(region!=0 || !JournalRules.Unlocked(stages,page))return original;
        if(page==1)return FieldNotes.WithLine(original,1);
        if(page==2)return FieldNotes.WithLine(
            "回廊尽头，指针冲着一扇没有锁孔的门响个不停。\n「嘘。」凯露把耳朵贴上门板。里面有人在翻书，一页、两页，第三页却怎么也翻不过去。\n可可萝轻轻敲了三下。门开了一条缝，一张空白书签飘了出来。",2);
        if(page==3)return "那本翻不到第三页的书，竟是一本空白的旅行日记。\n佩可莉姆在第一页画了三个歪歪扭扭的饭团。凯露嫌画得丑，偷偷添上了三个笑脸。\n「这下就能翻页了吧？」可可萝把书签递给你。第三页还空着，正好写下明天的约定。";
        return original;
    }
    public static string TitleFor(string original,int region,int page,Brigade.Stage[] stages) {
        if(region!=0 || !JournalRules.Unlocked(stages,page))return original;
        return page==2?"回廊的敲门声":page==3?"书库里的第三页":original;
    }
    public static string LinkFor(string original,int region,int page,Brigade.Stage[] stages) {
        if(region!=0)return original;
        int next=Advance(page,stages);
        return next==2?"读后续 · 回廊哨站":next==3?"读后续 · 封印书库":next==0?"回到中央广场":original;
    }
    // The three tutorial estimates belong to authored IDs, not the current
    // sort order. Zero retains the dynamic hint used for all other stages.
    public static int Lesson(int number,Brigade.Stage[] stages) {
        if (number<=0 || stages==null || number>stages.Length || stages[number-1]==null) return 0;
        string id=stages[number-1].stage_id;
        if (id=="MOCK_P07_STAGE_001") return 1;
        if (id=="MOCK_P07_STAGE_002") return 2;
        if (id=="MOCK_P07_STAGE_003") return 3;
        return 0;
    }
}
