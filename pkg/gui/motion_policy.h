#pragma once
#include <stdbool.h>
typedef enum { BMUnknown, BMCharging, BMPlug, BMBattery, BMDrain, BMLow } BMState;
typedef enum { BMSmart, BMFlow, BMStatic } BMMode;
static inline BMState BMClassify(int percent, bool plugged, bool charging, bool draining) {
    if (percent < 0 || percent > 100) return BMUnknown;
    if (plugged && charging) return BMCharging;
    if (plugged) return draining ? BMDrain : BMPlug;
    return percent <= 20 ? BMLow : BMBattery;
}
static inline bool BMAnimate(int mode, bool reduced, BMState state, bool changed) {
    return !reduced && mode != BMStatic && state != BMUnknown &&
           (changed || (mode == BMFlow && state == BMCharging));
}
