#pragma once
#include "flow_policy.h"
#include "motion_policy.h"

typedef struct {
    BMState state;
    int level;
    bool ac, full;
} BMLive;

// IOPS says who supplies the Mac. A connected cable alone does not mean AC input.
static inline BMLive BMRead(int level, bool ac, bool charging, bool charged,
                            bool cable, int milliamps) {
    if (level < 0 || level > 100) return (BMLive){BMUnknown, -1, false, false};
    bool drain = !ac || (!charging && milliamps < -100);
    BMState state = BMClassify(level, ac || cable, ac && charging, drain);
    return (BMLive){state, level, ac, state == BMPlug && (charged || level == 100)};
}

typedef struct {
    BFRoute route;
    double load, input, battery;
} BFDisplay;

// Never use a previous supply's watts to decide the new direction. Do not
// manufacture a wattage when the adapter and battery registers disagree.
static inline BFDisplay BFResolve(BMLive live, double load, double input, double battery, bool cut) {
    BFRoute measured = BFClassify(load,input,battery,false);
    BFRoute route = BFUnknown;
    switch (live.state) {
        case BMUnknown: break;
        case BMBattery: case BMLow: route = BFBattery; break;
        case BMCharging: route = BFCharging; break;
        case BMPlug: route = BFExternal; break;
        case BMDrain:
            if (cut) route = BFForced;
            else if (live.ac && measured == BFCombined) route = BFCombined;
            else if (live.ac && measured != BFBattery) route = BFExternal;
            else route = BFBattery;
            break;
    }
    if (route == BFUnknown) return (BFDisplay){route,NAN,NAN,NAN};
    if (route == BFBattery || route == BFForced) {
        if (measured == BFBattery && input == 0) return (BFDisplay){route,load,0,battery};
        return (BFDisplay){route,NAN,0,NAN};
    }
    if (route != measured) return (BFDisplay){route,NAN,NAN,NAN};
    return (BFDisplay){route,load,input,battery};
}
