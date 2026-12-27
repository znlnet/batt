#pragma once
#include <math.h>
#include <stdbool.h>

typedef enum { BFUnknown, BFExternal, BFCharging, BFBattery, BFCombined, BFForced } BFRoute;
// Adapter watts are measured input. Battery watts are signed, positive into the pack.
static inline BFRoute BFClassify(double load, double input, double battery, bool cut) {
    const double noise = 0.5;
    if (!isfinite(load) || !isfinite(input) || !isfinite(battery) || load <= 0 || input < 0 ||
        fabs(load - (input - battery)) > noise) return BFUnknown;
    if (cut) return battery < -noise && input <= noise ? BFForced : BFUnknown;
    if (battery < -noise) return input > noise ? BFCombined : BFBattery;
    if (input <= noise) return BFUnknown;
    return battery > noise ? BFCharging : BFExternal;
}
static inline double BFWidth(double watts) {
    if (!isfinite(watts)) return 10;
    return watts > 33 ? 32 : 6 + watts * 0.78;
}
