using System;

class TestGuard {
    static void Near(float value, float expected) {
        if (Math.Abs(value-expected)>.001 || float.IsNaN(value)) throw new Exception(value.ToString());
    }
    public static void Main() {
        PresentationGuard.Tick(false,10.0);
        Near(PresentationGuard.Safe(9),9);
        PresentationGuard.Tick(false,10.5);
        Near(PresentationGuard.Safe(9.5f),9.5f);
        // Discontinuity, then paused and resumed frames.
        PresentationGuard.Tick(false,10.6);
        Near(PresentationGuard.Safe(-40000000),9.5f);
        PresentationGuard.Tick(false,11.1);
        Near(PresentationGuard.Safe(-40000000),10);
        PresentationGuard.Tick(true,15.1);
        Near(PresentationGuard.Safe(-40000000),10);
        PresentationGuard.Tick(false,16.1);
        Near(PresentationGuard.Safe(-40000000),11);
        Near(PresentationGuard.Safe(float.NaN),11);
        Console.WriteLine("PASS normal, negative jump, stalled raw time, pause, resume, invalid sample");
    }
}
