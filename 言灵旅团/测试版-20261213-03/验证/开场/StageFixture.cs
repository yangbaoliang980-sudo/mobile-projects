// Stand-ins for offline compilation and tests. The linker binds the fields
// to their actual types in the verified Windows client and rejects mismatches.
public class Brigade {
    public class Stage { public string stage_id; public bool unlocked,valid_confirmed_clear; }
    public class Unit { public string unit_id,side; public int hp; }
    public class VolleyAction { public string actor,id,kind,skill_name; public int charge; public int required; public int[] ratings; }
    public class Frame { public Unit[] units; public string outcome; }
    public class Admission { public string stage_id; }
    public class Session { public Admission admission; public string journey_line; public string mode,review_rules; public VolleyAction action; public Frame frame; public bool closed,single_strike,sentry_alert; }
}
