"""Keep immediate power transitions and their regression tests across upstream syncs."""
from pathlib import Path
import subprocess
import sys
import tempfile

GUI = Path('pkg/gui')

policy = r'''#pragma once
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
'''


def patch():
    def replace(name, old, new):
        path = GUI/name if name != 'README.md' else Path(name)
        text = path.read_text()
        if text.count(old) != 1:
            raise RuntimeError('Review live power integration in '+name+' at '+old[:60])
        path.write_text(text.replace(old, new))

    def block(name, start, end, new):
        text = (GUI/name).read_text()
        i = text.index(start)
        replace(name, text[i:text.index(end, i)], new)

    header = GUI/'live_power.h'
    if header.exists():
        raise RuntimeError('Unexpected live_power.h in upstream')
    header.write_text(policy)
    replace('batt_motion.h', '@interface BattMotion', '''#import "live_power.h"
extern NSString *const BMLiveDidChange;
@interface BattMotion''')
    block('batt_motion.h', '@property(nonatomic, readonly) int flowLevel;', '- (void)stop;', '''@property(nonatomic, readonly) BMLive live;
- (void)setMenuOpen:(BOOL)open;
''')
    m = 'batt_motion.m'
    replace(m, 'static BMState BMSample(int *level) {\n    *level = -1;', '''NSString *const BMLiveDidChange = @"BattLivePowerDidChange";
static BMLive BMSample(void) {
    BMLive sample = BMRead(-1,0,0,0,0,0);''')
    replace(m, 'if (!info) return BMUnknown;', 'if (!info) return sample;')
    replace(m, '    BMState state = BMUnknown;\n', '')
    replace(m, '        BOOL charging =', '''        if (!ac && ![supply isEqual:@"Battery Power"]) break;
        BOOL charging =''')
    replace(m, '        BOOL draining = NO;', '        int milliamps = 0;')
    replace(m, '            draining = plugged && (!ac || [(NSNumber *)amps intValue] < -100);', '''            if (!amps) amps = IORegistryEntryCreateCFProperty(bat, CFSTR("Amperage"), NULL, 0);
            milliamps = [(NSNumber *)amps intValue];''')
    block(m, '        *level = percent;', '        break;', '''        sample = BMRead(percent, ac, charging, [d[@"Is Charged"] boolValue], plugged, milliamps);
''')
    replace(m, '    return state;', '    return sample;')
    replace(m, 'static void BMChanged(void *context) {', '''@interface BattMotion ()
- (void)powerEvent;
@end

static void BMChanged(void *context) {''')
    replace(m, '[(BattMotion *)context refresh]', '[(BattMotion *)context powerEvent]')
    replace(m, '    NSTimer *_poll, *_frame, *_cycle;', '''    NSTimer *_poll, *_frame, *_cycle, *_settle, *_tracking;
    BMLive _live;''')
    block(m, '- (int)flowLevel', '- (instancetype)initWithItem:', '''- (BMLive)live { return _live; }

''')
    replace(m, '        if (_source) CFRunLoopAddSource(CFRunLoopGetMain(), _source, kCFRunLoopCommonModes);', '''        if (_source) {
            CFRunLoopAddSource(CFRunLoopGetMain(), _source, kCFRunLoopCommonModes);
            CFRunLoopAddSource(CFRunLoopGetMain(), _source, (CFStringRef)NSEventTrackingRunLoopMode);
        }''')
    replace(m, 'timer:15 selector:', 'timer:5 selector:')
    replace(m, '_poll.tolerance = 2;', '_poll.tolerance = .5;')
    replace(m, '    return timer;', '''    [[NSRunLoop mainRunLoop] addTimer:timer forMode:NSEventTrackingRunLoopMode];
    return timer;''')
    replace(m, '- (void)stop {', '''- (void)setMenuOpen:(BOOL)open {
    [_tracking invalidate]; _tracking = nil;
    if (open) _tracking = [self timer:.5 selector:@selector(changed:) repeat:YES];
}
- (void)settled:(NSTimer *)sender {
    _settle = nil;
    [self refresh];
}
- (void)powerEvent {
    [self refresh];
    // Some notifications precede the registry update. Coalesce quick changes
    // and re-read the current source, never replay a captured state.
    [_settle invalidate];
    _settle = [self timer:.4 selector:@selector(settled:) repeat:NO];
}
- (void)stop {
    [self setMenuOpen:NO];
    [_settle invalidate]; _settle = nil;''')
    replace(m, '_level == 100 ?', '_live.full ?')
    block(m, '- (void)changed:(id)sender', '    BOOL reduced =', '''- (void)changed:(id)sender {
    if ([sender isKindOfClass:NSNotification.class]) [self powerEvent];
    else [self refresh];
}
- (BMLive)readPower { return BMSample(); }
- (void)refresh {
    BMLive sample = [self readPower];
    BMState next = sample.state;
    int level = sample.level;
    BOOL changed = next != _state || sample.full != _live.full || sample.ac != _live.ac;
    _live = sample;
''')
    replace(m, '    [self label];\n    if (reset)', '''    if (reset || redraw || _button.toolTip == nil) [self label];
    if (reset)''')
    replace(m, '    else if (redraw && !_frame) _button.image = BMDraw(_state,_level,1);', '''    else if (redraw && !_frame) _button.image = BMDraw(_state,_level,1);
    if (reset || redraw) {
        [NSNotificationCenter.defaultCenter postNotificationName:BMLiveDidChange object:self];
    }''')
    replace(m, '- (void)checks {', '''- (void)setWarning:(NSString *)warning {
    if (_warning == warning || [_warning isEqualToString:warning]) return;
    [_warning release]; _warning = [warning copy];
    [self label];
}
- (void)checks {''')

    f = 'batt_flow.m'
    replace('batt_flow.h', '- (void)start;', '- (void)startWithMotion:(BattMotion *)motion status:(NSMenuItem *)status;')
    replace(f, '    BOOL _open, _plugged;', '''    BOOL _open, _plugged, _cut;
    BMLive _last;
    NSMenuItem *_status;
    BattMotion *_motion;''')
    replace(f, 'case BFExternal: return @"外接电源供电";', 'case BFExternal: return _last.full ? @"已充满 · 电源供电" : @"外接电源供电";')
    replace(f, '    _open = NO;', '''    _open = NO;
    [NSNotificationCenter.defaultCenter removeObserver:self name:BMLiveDidChange object:_motion];
    [_motion setMenuOpen:NO];
    _motion = nil; _status = nil;''')
    replace(f, '- (void)start {', '- (void)restartFrames {')
    replace(f, '    _open = YES;\n', '')
    replace(f, '    [[NSRunLoop mainRunLoop] addTimer:_frame forMode:NSRunLoopCommonModes];', '''    [[NSRunLoop mainRunLoop] addTimer:_frame forMode:NSRunLoopCommonModes];
    [[NSRunLoop mainRunLoop] addTimer:_frame forMode:NSEventTrackingRunLoopMode];''')
    block(f, '- (void)updateLoad:', '    NSString *description =', '''- (void)render:(BMLive)live load:(double)load input:(double)input battery:(double)battery cut:(BOOL)cut {
    BFDisplay d = BFResolve(live,load,input,battery,cut);
    BOOL changed = d.route != _route || live.full != _last.full || live.state != _last.state || live.ac != _last.ac;
    _last = live;
    _level = live.level;
    _plugged = live.state == BMCharging || live.state == BMPlug || live.state == BMDrain;
    _cut = cut && live.state == BMDrain;
    _route = d.route;
    _input = d.input; _battery = d.battery; _load = d.load;
    if (_open && (changed || (!_frame && _mode == BMFlow))) [self restartFrames];
''')
    replace(f, '- (void)drawRect:(NSRect)dirty {', '''- (void)syncStatus {
    if ([_status.title isEqualToString:@"状态：错误"]) return;
    NSString *names[] = {@"待确认", @"充电中", _last.full ? @"已充满" : @"未充电", @"放电中", @"放电中", @"放电中"};
    _status.title = [@"状态：" stringByAppendingString:names[_last.state]];
}
- (void)powerChanged:(NSNotification *)note {
    BMLive live = _motion.live;
    BOOL sourceChanged = live.state != _last.state || live.ac != _last.ac || live.full != _last.full;
    BOOL sameBattery = (live.state == BMBattery || live.state == BMLow) &&
                       (_last.state == BMBattery || _last.state == BMLow);
    if (sourceChanged && !sameBattery) {
        [self render:live load:NAN input:NAN battery:NAN cut:NO];
    } else {
        [self render:live load:_load input:_input battery:_battery cut:_cut];
    }
    if (sourceChanged) [self syncStatus];
    if (NSWorkspace.sharedWorkspace.accessibilityDisplayShouldReduceMotion) [self cancelFrames];
    [self displayIfNeeded];
}
- (void)startWithMotion:(BattMotion *)motion status:(NSMenuItem *)status {
    if (_open) [self stop];
    _motion = motion; _status = status;
    [NSNotificationCenter.defaultCenter addObserver:self selector:@selector(powerChanged:)
                                              name:BMLiveDidChange object:motion];
    [_motion setMenuOpen:YES];
    [_motion refresh];
    if (!([_status.title isEqualToString:@"状态：即将充电"] && _last.state == BMPlug && !_last.full)) [self syncStatus];
    _open = YES;
    [self restartFrames];
}
- (void)updateLoad:(double)load input:(double)input battery:(double)battery
               cut:(BOOL)cut motion:(BattMotion *)motion {
    [motion refresh];
    [self render:motion.live load:load input:input battery:battery cut:cut];
}
- (void)drawRect:(NSRect)dirty {''')
    replace(f, 'input=_plugged ? @"已接入 0 W" : _route==BFForced ? @"已停用" : @"未接入";', 'input=_route==BFForced ? @"已停用" : _plugged ? @"已接入" : @"未接入";')
    replace('flow_policy.h', '    return watts > 33', '    if (!isfinite(watts)) return 10;\n    return watts > 33')
    replace('native_menu.m', '    [[self flowView] start];\n    [_motion refresh];', '''    [[self flowView] startWithMotion:_motion status:[self item:BattItemState]];''')
    replace('README.md', '数据在打开菜单时读取，此后约每 3 秒刷新，关闭菜单即停止刷新功率和播放流带动画。',
            '菜单栏图标和功率流共用 macOS 电源状态。接到系统通知后立即核对供电方向，约 0.4 秒后复查。菜单展开期间每 0.5 秒再检查一次，关闭后停止快速检查和流带动画。瓦数约每 3 秒更新一次。')
    replace('README.md', '为避免方向频繁跳变，0.5 W 以内的微小功率不单独显示流带。读数不可用或矛盾时显示「供电状态待确认」。',
            '充电和充满状态以系统报告为准。共同供电需要电池放电和外接输入两路功率均超过 0.5 W。切换时若瓦数滞后或矛盾，先更新方向，暂用「—」显示待确认的数值。系统电源状态不可用时显示「供电状态待确认」。')


tests = r'''#include "live_power.h"
#include <assert.h>
#include <stdio.h>
int main(void) {
    BMLive unplug = BMRead(67,0,1,0,0,500);
    BMLive low = BMRead(20,0,0,0,0,-400);
    BMLive idle = BMRead(80,1,0,0,1,0);
    BMLive full = BMRead(100,1,0,0,1,0);
    BMLive charging = BMRead(75,1,1,0,1,-200);
    BMLive drain = BMRead(55,1,0,0,1,-500);
    BMLive cable = BMRead(40,0,0,0,1,-900);
    BMLive bad = BMRead(-1,0,0,0,0,0);
    assert(unplug.state == BMBattery && !unplug.ac);
    assert(low.state == BMLow && BMRead(21,0,0,0,0,0).state == BMBattery);
    assert(BMRead(0,0,0,0,0,0).state == BMLow);
    assert(idle.state == BMPlug && !idle.full);
    assert(full.state == BMPlug && full.full && BMRead(99,1,0,1,1,0).full);
    assert(!BMRead(100,0,0,1,0,0).full && !BMRead(100,1,1,1,1,0).full);
    assert(charging.state == BMCharging && cable.state == BMDrain && drain.state == BMDrain);
    assert(BMRead(101,1,1,1,1,1).state == BMUnknown);
    assert(BMRead(67,1,0,0,1,-100).state == BMPlug);
    BFDisplay v = BFResolve(unplug,20,30,10,0);
    assert(v.route == BFBattery && v.input == 0 && isnan(v.battery) && isnan(v.load));
    assert(BFResolve(unplug,20,12,-8,1).route == BFBattery);
    assert(BFResolve(unplug,20,0,-20,0).load == 20);
    assert(BFResolve(low,20,0,-20,0).route == BFBattery);
    assert(BFResolve(cable,20,12,-8,0).route == BFBattery);
    assert(BFResolve(cable,20,0,-20,1).route == BFForced);
    assert(BFResolve(drain,20,12,-8,0).route == BFCombined);
    assert(BFResolve(drain,20,0,-20,0).route == BFBattery);
    assert(BFResolve(drain,20,.5,-19.5,0).route != BFCombined);
    assert(BFResolve(drain,20,19.5,-.5,0).route != BFCombined);
    assert(BFResolve(idle,20,0,-20,0).route == BFExternal);
    assert(BFResolve(idle,20,20,0,0).load == 20);
    assert(BFResolve(full,20,40,20,0).route == BFExternal);
    assert(BFResolve(charging,20,0,-20,0).route == BFCharging);
    assert(BFResolve(charging,20,20.1,.1,0).route == BFCharging);
    assert(BFResolve(charging,20,35,15,0).battery == 15);
    assert(BFResolve(bad,20,35,15,0).route == BFUnknown);
    assert(isnan(BFResolve(charging,0,0,0,0).load));
    assert(isnan(BFResolve(charging,15,30,8,0).load));
    assert(isnan(BFResolve(idle,INFINITY,-1,NAN,0).load));
    assert(isfinite(BFWidth(NAN)));
    puts("PASS: battery, stale plug/unplug, combined, forced, pause, full, charging, thresholds, invalid samples");
}
'''

# Run the production notification callback, model, menu view and tracking-mode
# timers on macOS. Only the hardware reader is replaced with a scripted input.
appkit = r'''#import "batt_motion.m"
#import "batt_flow.m"
#include <assert.h>
#include <stdio.h>

@interface SimMotion : BattMotion
@property(nonatomic) BMLive sample;
@end
@implementation SimMotion
- (BMLive)readPower { return self.sample; }
@end

static void expect(BattFlowView *view, NSMenuItem *status, NSString *headline, NSString *text) {
    assert([[view headline] isEqualToString:headline]);
    assert([status.title isEqualToString:[@"状态：" stringByAppendingString:text]]);
    assert([view.accessibilityLabel hasPrefix:headline]);
    NSImage *image = [[[NSImage alloc] initWithSize:view.bounds.size] autorelease];
    [image lockFocus]; [view drawRect:view.bounds]; [image unlockFocus];
}
static void exercise(int mode) {
    [NSUserDefaults.standardUserDefaults setInteger:mode forKey:@"BattMotionMode"];
    SimMotion *m = [[SimMotion alloc] init];
    [m setValue:@(mode) forKey:@"mode"];
    BattFlowView *v = [[BattFlowView alloc] initWithFrame:NSMakeRect(0,0,266,168)];
    NSMenuItem *s = [[NSMenuItem alloc] initWithTitle:@"" action:NULL keyEquivalent:@""];
    BMLive battery = BMRead(60,0,0,0,0,-800), charge = BMRead(60,1,1,0,1,1200);
    m.sample = charge;
    [v updateLoad:20 input:35 battery:15 cut:NO motion:m];
    [v startWithMotion:m status:s];
    expect(v,s,@"供电并充电",@"充电中");
    m.sample = battery;
    double start = NSProcessInfo.processInfo.systemUptime;
    BMChanged(m);
    double elapsed = NSProcessInfo.processInfo.systemUptime-start;
    expect(v,s,@"电池供电",@"放电中");
    assert(![v.accessibilityLabel containsString:@"35.0"]);
    assert(elapsed < .5);
    if (mode == BMStatic || NSWorkspace.sharedWorkspace.accessibilityDisplayShouldReduceMotion)
        assert(![v valueForKey:@"_frame"]);
    else assert([v valueForKey:@"_frame"]);
    [v updateLoad:20 input:35 battery:15 cut:NO motion:m];
    expect(v,s,@"电池供电",@"放电中");
    m.sample = BMRead(60,1,0,0,1,0); BMChanged(m);
    expect(v,s,@"外接电源供电",@"未充电");
    [v updateLoad:20 input:0 battery:-20 cut:NO motion:m];
    expect(v,s,@"外接电源供电",@"未充电");
    m.sample = charge; BMChanged(m);
    expect(v,s,@"供电并充电",@"充电中");
    m.sample = BMRead(100,1,0,1,1,0); BMChanged(m);
    expect(v,s,@"已充满 · 电源供电",@"已充满");
    m.sample = BMRead(100,0,0,1,0,-300); BMChanged(m);
    expect(v,s,@"电池供电",@"放电中");
    m.sample = BMRead(20,0,0,0,0,-500); BMChanged(m);
    expect(v,s,@"低电量 · 电池供电",@"放电中");
    m.sample = BMRead(50,1,0,0,1,-800);
    [v updateLoad:30 input:20 battery:-10 cut:NO motion:m];
    expect(v,s,@"共同供电",@"放电中");
    m.sample = BMRead(50,0,0,0,1,-800);
    [v updateLoad:30 input:0 battery:-30 cut:YES motion:m];
    expect(v,s,@"强制放电",@"放电中");
    m.sample = BMRead(-1,0,0,0,0,0); BMChanged(m);
    expect(v,s,@"供电状态待确认",@"待确认");
    for (int i=0; i<10; i++) {
        m.sample = charge; BMChanged(m);
        assert([[v headline] isEqualToString:@"供电并充电"]);
        m.sample = battery; BMChanged(m);
        assert([[v headline] isEqualToString:@"电池供电"]);
    }
    [v stop];
    assert(![m valueForKey:@"tracking"] && ![v valueForKey:@"_frame"]);
    m.sample = charge; BMChanged(m);
    assert([[v headline] isEqualToString:@"电池供电"]);
    [v updateLoad:20 input:35 battery:15 cut:NO motion:m];
    [v startWithMotion:m status:s];
    expect(v,s,@"供电并充电",@"充电中");
    // Expire the follow-up before simulating a missed notification.
    NSDate *until = [NSDate dateWithTimeIntervalSinceNow:.65];
    while (until.timeIntervalSinceNow > 0)
        [NSRunLoop.mainRunLoop runMode:NSEventTrackingRunLoopMode beforeDate:until];
    m.sample = battery;
    start = NSProcessInfo.processInfo.systemUptime;
    until = [NSDate dateWithTimeIntervalSinceNow:1.25];
    while (until.timeIntervalSinceNow > 0 && ![[v headline] isEqualToString:@"电池供电"])
        [NSRunLoop.mainRunLoop runMode:NSEventTrackingRunLoopMode beforeDate:until];
    double fallback = NSProcessInfo.processInfo.systemUptime-start;
    expect(v,s,@"电池供电",@"放电中");
    assert(fallback < 1.2);
    m.sample = charge; [m changed:[NSNotification notificationWithName:NSWorkspaceDidWakeNotification object:nil]];
    expect(v,s,@"供电并充电",@"充电中");
    printf("PASS simulated AppKit mode %d, callback to view model %.2f ms, tracking fallback %.2f ms\n",mode,elapsed*1000,fallback*1000);
    [v stop]; [m stop]; [v release]; [m release]; [s release];
}
int main(void) {
    @autoreleasepool {
        [NSApplication sharedApplication];
        for (int i=BMSmart; i<=BMStatic; ++i) exercise(i);
    }
}
'''


def verify():
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        def run(source, name, flags):
            (root/name).write_text(source)
            subprocess.run(['cc','-Wall','-I',str(GUI.resolve()),name,'-o','check',*flags], cwd=root,check=True)
            subprocess.run(['./check'],cwd=root,check=True,timeout=40)
        run(tests, 'policy.c', ['-std=c11','-Werror','-lm'])
        if sys.platform == 'darwin':
            run(appkit, 'appkit.m', ['-framework','Cocoa','-framework','IOKit','-framework','CoreGraphics'])


if sys.argv[1:] != ['--test']:
    patch()
verify()
