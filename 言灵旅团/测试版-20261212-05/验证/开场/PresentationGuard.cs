// The original presentation clock is used unless it jumps outside elapsed real
// time or falls substantially below zero. No wall-clock time enters game state.
public static class PresentationGuard {
    static double previous, elapsed;
    static float last;
    static bool fallback, initialized;
    public static void Tick(bool paused, double seconds) {
        if (!initialized) { previous = seconds; initialized=true; }
        double dt = seconds - previous;
        previous = seconds;
        if (fallback && !paused && dt > 0) elapsed += dt;
    }
    public static float Safe(float raw) {
        if (!initialized) return raw;
        if (!fallback && (float.IsNaN(raw) || float.IsInfinity(raw) ||
                         raw < -0.5f || raw > previous + 5.0 || raw < last - 1.0f)) {
            fallback = true;
            elapsed = last;
        }
        last = fallback ? (float)elapsed : raw;
        return last;
    }
}
