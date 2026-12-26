"""Apply the compact power view after localization and menu bar customization."""
from pathlib import Path
import subprocess
import tempfile

gui = Path('pkg/gui')
policy = r'''#pragma once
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
    return watts > 33 ? 32 : 6 + watts * 0.78;
}
'''
tests = r'''#include "flow_policy.h"
#include <assert.h>
int main(void) {
    assert(BFClassify(42,30,-12,false) == BFCombined);
    assert(BFClassify(16,42,26,false) == BFCharging);
    assert(BFClassify(16,16,0,false) == BFExternal);
    assert(BFClassify(16.2,16,-.2,false) == BFExternal);
    assert(BFClassify(12,0,-12,false) == BFBattery);
    assert(BFClassify(12,0,-12,true) == BFForced);
    assert(BFClassify(42,30,-12,true) == BFUnknown);
    assert(BFClassify(0,0,0,false) == BFUnknown);
    assert(BFClassify(16,0,5,false) == BFUnknown);
    assert(BFClassify(42,NAN,-12,false) == BFUnknown);
    assert(BFClassify(16,INFINITY,0,false) == BFUnknown);
    assert(BFWidth(30) > BFWidth(12) && BFWidth(90) <= 32);
    return 0;
}
'''
header = r'''#import <Cocoa/Cocoa.h>
#import "batt_motion.h"
@interface BattFlowView : NSView
- (void)updateLoad:(double)load input:(double)input battery:(double)battery
               cut:(BOOL)cut motion:(BattMotion *)motion;
- (void)start;
- (void)stop;
@end
'''
source = r'''#import "batt_flow.h"
#import "flow_policy.h"
#import "motion_policy.h"

typedef struct { NSPoint a, b, c, d; } BFPath;
static NSPoint BFPoint(BFPath p, double t, double *angle) {
    double u = 1-t;
    double x = u*u*(p.b.x-p.a.x)+2*u*t*(p.c.x-p.b.x)+t*t*(p.d.x-p.c.x);
    double y = u*u*(p.b.y-p.a.y)+2*u*t*(p.c.y-p.b.y)+t*t*(p.d.y-p.c.y);
    *angle = atan2(y,x);
    return NSMakePoint(u*u*u*p.a.x+3*u*u*t*p.b.x+3*u*t*t*p.c.x+t*t*t*p.d.x,
                       u*u*u*p.a.y+3*u*u*t*p.b.y+3*u*t*t*p.c.y+t*t*t*p.d.y);
}

// Stroke the same cubic used for positioning the chevrons, including the charging return bend.
static void BFStream(BFPath p, double width, NSColor *from, NSColor *to, double phase) {
    NSBezierPath *track = [NSBezierPath bezierPath];
    [track moveToPoint:p.a];
    [track curveToPoint:p.d controlPoint1:p.b controlPoint2:p.c];
    track.lineWidth = width;
    [[from colorWithAlphaComponent:.86] setStroke];
    [track stroke];
    CGContextRef ctx = NSGraphicsContext.currentContext.CGContext;
    CGContextSaveGState(ctx);
    CGContextBeginPath(ctx);
    CGContextMoveToPoint(ctx,p.a.x,p.a.y);
    CGContextAddCurveToPoint(ctx,p.b.x,p.b.y,p.c.x,p.c.y,p.d.x,p.d.y);
    CGContextSetLineWidth(ctx,width);
    CGContextReplacePathWithStrokedPath(ctx);
    CGContextClip(ctx);
    NSGradient *fade = [[[NSGradient alloc] initWithStartingColor:[to colorWithAlphaComponent:0]
                                                   endingColor:[to colorWithAlphaComponent:.76]] autorelease];
    [fade drawFromPoint:p.a toPoint:p.d options:NSGradientDrawsBeforeStartingLocation | NSGradientDrawsAfterEndingLocation];
    for (int i=0; i<(phase<0 ? 1 : 2); ++i) {
        double t = phase<0 ? .5 : fmod(phase + .5*i,1.0), angle;
        NSPoint pos = BFPoint(p,t,&angle);
        CGContextSaveGState(ctx);
        CGContextTranslateCTM(ctx,pos.x,pos.y);
        CGContextRotateCTM(ctx,angle);
        if (phase >= 0) {
            CGContextSetAlpha(ctx,MIN(1.0,MIN(t,1-t)*10));
            NSGradient *shine = [[[NSGradient alloc] initWithStartingColor:[NSColor.whiteColor colorWithAlphaComponent:0]
                                                             endingColor:[NSColor.whiteColor colorWithAlphaComponent:.35]] autorelease];
            [shine drawFromPoint:NSMakePoint(-18,0) toPoint:NSMakePoint(1,0) options:0];
        }
        CGFloat h = MIN(3.6,width*.22);
        NSBezierPath *arrow = [NSBezierPath bezierPath];
        [arrow moveToPoint:NSMakePoint(-h*.6,-h)];
        [arrow lineToPoint:NSMakePoint(h*.5,0)];
        [arrow lineToPoint:NSMakePoint(-h*.6,h)];
        arrow.lineWidth = 1.8;
        arrow.lineJoinStyle = (NSLineJoinStyle)kCGLineJoinRound;
        arrow.lineCapStyle = (NSLineCapStyle)kCGLineCapRound;
        [NSColor.whiteColor setStroke]; [arrow stroke];
        CGContextRestoreGState(ctx);
    }
    CGContextRestoreGState(ctx);
}

static void BFBox(NSRect rect, CGFloat radius, NSColor *color) {
    [color setFill];
    [[NSBezierPath bezierPathWithRoundedRect:rect xRadius:radius yRadius:radius] fill];
}
static void BFCard(NSRect rect) {
    BFBox(rect,11,[NSColor.labelColor colorWithAlphaComponent:.06]);
    NSBezierPath *border = [NSBezierPath bezierPathWithRoundedRect:rect xRadius:11 yRadius:11];
    border.lineWidth = .7;
    [[NSColor.labelColor colorWithAlphaComponent:.12] setStroke]; [border stroke];
}
static NSString *BFWatts(double value) {
    return isfinite(value) ? [NSString stringWithFormat:@"%.1f W",fabs(value)] : @"—";
}
static void BFText(NSString *s, CGFloat x, CGFloat y, CGFloat size, NSColor *color) {
    NSDictionary *attrs = @{NSFontAttributeName:[NSFont monospacedDigitSystemFontOfSize:size weight:NSFontWeightSemibold],
                            NSForegroundColorAttributeName:color};
    NSSize extent = [s sizeWithAttributes:attrs];
    [s drawAtPoint:NSMakePoint(round(x-extent.width/2),round(y-extent.height/2)) withAttributes:attrs];
}

@implementation BattFlowView {
    BFRoute _route;
    BOOL _open, _plugged;
    int _level, _mode;
    double _load, _input, _battery, _start;
    NSTimer *_frame;
}
- (BOOL)isFlipped { return YES; }
- (NSString *)headline {
    switch (_route) {
        case BFExternal: return @"外接电源供电";
        case BFCharging: return @"供电并充电";
        case BFCombined: return @"共同供电";
        case BFForced: return @"强制放电";
        case BFBattery: return _level >= 0 && _level <= 20 ? @"低电量 · 电池供电" : @"电池供电";
        default: return @"供电状态待确认";
    }
}
- (void)cancelFrames {
    [_frame invalidate]; _frame = nil;
    self.needsDisplay = YES;
}
- (void)stop {
    _open = NO;
    [self cancelFrames];
}
- (void)tick:(NSTimer *)sender {
    if (!_open || NSWorkspace.sharedWorkspace.accessibilityDisplayShouldReduceMotion ||
        (_mode != BMFlow && NSProcessInfo.processInfo.systemUptime-_start >= 1.6)) {
        [self cancelFrames]; return;
    }
    self.needsDisplay = YES;
}
- (void)start {
    [self cancelFrames];
    _open = YES;
    _mode = (int)[NSUserDefaults.standardUserDefaults integerForKey:@"BattMotionMode"];
    if (_mode == BMStatic || _route == BFUnknown || NSWorkspace.sharedWorkspace.accessibilityDisplayShouldReduceMotion) return;
    _start = NSProcessInfo.processInfo.systemUptime;
    _frame = [NSTimer timerWithTimeInterval:1.0/25 target:self selector:@selector(tick:) userInfo:nil repeats:YES];
    [[NSRunLoop mainRunLoop] addTimer:_frame forMode:NSRunLoopCommonModes];
}
- (void)updateLoad:(double)load input:(double)input battery:(double)battery
               cut:(BOOL)cut motion:(BattMotion *)motion {
    [motion refresh];
    _level = motion.flowLevel;
    BMState state = (BMState)motion.flowState;
    _plugged = state == BMCharging || state == BMPlug || state == BMDrain;
    BFRoute next = BFClassify(load,input,battery,cut);
    BOOL changed = next != _route;
    _route = next;
    _input = next == BFUnknown ? NAN : input;
    _battery = next == BFUnknown ? NAN : battery;
    _load = next == BFUnknown ? NAN : load;
    if (_open && (changed || (!_frame && _mode == BMFlow))) [self start];
    NSString *description = [NSString stringWithFormat:@"%@，电池 %@，电源 %@，Mac %@",[self headline],BFWatts(_battery),BFWatts(_input),BFWatts(_load)];
    [self setAccessibilityElement:YES];
    [self setAccessibilityRole:NSAccessibilityImageRole];
    [self setAccessibilityLabel:description];
    self.needsDisplay = YES;
}
- (void)drawRect:(NSRect)dirty {
    [NSGraphicsContext saveGraphicsState];
    NSAffineTransform *offset = [NSAffineTransform transform];
    [offset translateXBy:round((self.bounds.size.width-266)/2) yBy:0]; [offset concat];
    NSColor *ink=NSColor.labelColor, *sub=NSColor.secondaryLabelColor;
    NSColor *blue=NSColor.systemBlueColor, *amber=NSColor.systemOrangeColor, *green=NSColor.systemGreenColor;
    BOOL charging=_route==BFCharging, both=_route==BFCombined;
    BOOL ac=charging || both || _route==BFExternal;
    BOOL battery=charging || both || _route==BFForced || _route==BFBattery;
    NSColor *bcolor=!battery ? sub : charging ? green : (_level>=0 && _level<=20 ? NSColor.systemRedColor : amber);
    NSColor *acolor=ac ? blue : sub;
    NSString *level=_level<0 ? @"电量未知" : [NSString stringWithFormat:@"电量 %d%%",_level];
    [[self headline] drawAtPoint:NSMakePoint(16,8) withAttributes:@{NSFontAttributeName:[NSFont boldSystemFontOfSize:15], NSForegroundColorAttributeName:ink}];
    BFText(level,219,18,12,sub);
    BFCard(NSMakeRect(12,36,61,54)); BFCard(NSMakeRect(12,98,61,54)); BFCard(NSMakeRect(173,48,81,94));
    double phase=_frame ? (NSProcessInfo.processInfo.systemUptime-_start)/1.6 : -1;
    CGFloat w=BFWidth(fabs(_battery)), v=BFWidth(charging?_load:_input);
    if (charging && w+v>49) { CGFloat ratio=49/(w+v); w*=ratio; v*=ratio; }
    CGFloat join=95+(w-v)/4.0;
    if (charging) {
        CGFloat top=125-(v+3)/2;
        BFStream((BFPath){{73,top},{118,top},{118,63},{73,63}},w,NSColor.systemTealColor,green,phase);
    } else if (battery) {
        CGFloat end=both ? join-(w+3)/2 : 95;
        BFStream((BFPath){{73,63},{122,63},{119,end},{173,end}},w,amber,NSColor.systemYellowColor,phase);
    }
    if (ac) {
        CGFloat start=charging ? 125+(w+3)/2 : 125, end=both ? join+(v+3)/2 : 95;
        BFStream((BFPath){{73,start},{charging?146:128,start},{121,end},{173,end}},v,blue,NSColor.systemCyanColor,phase);
    }
    NSBezierPath *cell=[NSBezierPath bezierPathWithRoundedRect:NSMakeRect(29,47,26,14) xRadius:3.6 yRadius:3.6];
    cell.lineWidth=1.7; [bcolor setStroke]; [cell stroke];
    BFBox(NSMakeRect(57,51,2,6),1,bcolor);
    if (_level>0) BFBox(NSMakeRect(31.5,49.5,.21*_level,9),1.5,bcolor);
    BFText(BFWatts(_battery),42.5,76,12,bcolor);
    BFBox(NSMakeRect(37.5,105,2.5,7),1,acolor); BFBox(NSMakeRect(45,105,2.5,7),1,acolor);
    BFBox(NSMakeRect(35,110,15,12),5,acolor); BFBox(NSMakeRect(34,110,17,3),1,acolor);
    BFBox(NSMakeRect(41,120,3,6),1,acolor);
    NSString *input=BFWatts(_input);
    if (!ac && _route!=BFUnknown && _input==0) {
        input=_plugged ? @"已接入 0 W" : _route==BFForced ? @"已停用" : @"未接入";
    }
    BFText(input,42.5,140,input.length>7 ? 10.5 : 12,acolor);
    BFBox(NSMakeRect(191,67,45,30),3.5,sub);
    BFBox(NSMakeRect(192,68,43,28),3,NSColor.blackColor);
    NSGradient *screen=[[[NSGradient alloc] initWithStartingColor:[NSColor colorWithSRGBRed:.20 green:.75 blue:1 alpha:1]
                                                  endingColor:[NSColor colorWithSRGBRed:.33 green:.15 blue:.76 alpha:1]] autorelease];
    [screen drawInRect:NSMakeRect(193.5,69.5,40,25) angle:55];
    NSBezierPath *wave=[NSBezierPath bezierPath];
    [wave moveToPoint:NSMakePoint(193.5,94.5)];
    [wave curveToPoint:NSMakePoint(233.5,79) controlPoint1:NSMakePoint(209,64) controlPoint2:NSMakePoint(217,102)];
    [wave lineToPoint:NSMakePoint(233.5,94.5)]; [wave closePath];
    [[NSColor colorWithSRGBRed:.36 green:.25 blue:.89 alpha:.9] setFill]; [wave fill];
    BFBox(NSMakeRect(209.5,69,8,2),.7,NSColor.blackColor);
    BFBox(NSMakeRect(186.5,97,54,3),1.5,sub);
    BFText(BFWatts(_load),213.5,119,15,ink);
    BFBox(NSMakeRect(14,163,238,1),0,NSColor.separatorColor);
    [NSGraphicsContext restoreGraphicsState];
}
@end
'''

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    (root/'flow_policy.h').write_text(policy)
    (root/'test.c').write_text(tests)
    subprocess.run(['cc','-std=c11','-Wall','-Werror','test.c','-o','test','-lm'], cwd=root,check=True)
    subprocess.run(['./test'],cwd=root,check=True)
print('Power flow policy tests passed')
for name, body in [('flow_policy.h',policy), ('batt_flow.h',header), ('batt_flow.m',source)]:
    path = gui/name
    if path.exists() and path.read_text() != body:
        raise RuntimeError('Power view filename collision: '+name)
    path.write_text(body)

def change(name, old, new):
    path = gui/name
    s = path.read_text()
    if new and new in s:
        return
    if s.count(old) != 1:
        raise RuntimeError(f'Upstream GUI changed: {name}: {old[:64]}')
    path.write_text(s.replace(old,new))

def block(name, first, last, marker, replacement):
    s = (gui/name).read_text()
    if replacement in s:
        return
    start = s.index(first)
    end = s.index(last,start)
    if marker not in s[start:end]:
        raise RuntimeError('Power flow integration changed in '+name)
    change(name,s[start:end],replacement)

change('batt_motion.h','- (void)refresh;', '''- (void)refresh;
@property(nonatomic, readonly) int flowLevel;
@property(nonatomic, readonly) int flowState;''')
change('batt_motion.m','@synthesize warning = _warning;', '''@synthesize warning = _warning;
- (int)flowLevel { return _level; }
- (int)flowState { return (int)_state; }''')
change('native_internal.h','#import "batt_motion.h"','#import "batt_motion.h"\n#import "batt_flow.h"')
change('native_internal.h','- (void)setPowerItem:(BattMenuItem)item label:(NSString *)label value:(double)value;', '- (BattFlowView *)flowView;')
change('native_menu.m','BattMenuUpdateInterval = 60.0;', 'BattMenuUpdateInterval = 3.0;')
change('native_menu.m','    [_motion stop];','    [[self flowView] stop];\n    [_motion stop];')
change('native_menu.m','    battMenuWillOpen(_handle);','    battMenuWillOpen(_handle);\n    [[self flowView] start];')
change('native_menu.m','    [self.timer invalidate];','    [[self flowView] stop];\n    [self.timer invalidate];')
block('native_menu.m','- (void)setPowerItem:', '\n@end','attributedTitle', '''- (BattFlowView *)flowView {
    return (BattFlowView *)[self item:BattItemPowerFlow].view;
}
''')
block('native_menu.m','    NSMenu *power = AddSubmenu(', '\n    [root addItem:ActionItem(controller, @"升级守护进程', 'BattItemPowerBattery', '''    NSMenuItem *power = DisplayItem(controller, @"功率流", BattItemPowerFlow, NO);
    power.view = [[[BattFlowView alloc] initWithFrame:NSMakeRect(0,0,266,168)] autorelease];
    [root addItem:power];
''')
change('native_tooltips.m','电量流向数据每 60 秒更新一次。','蓝色为外接供电，橙色为电池供电，绿色为充电。功率约每 3 秒刷新。')
old = 'void batt_menu_set_power(BattMenuRef menu, int item, const char *label, double value)'
new = 'void batt_menu_set_power(BattMenuRef menu, double load, double input, double battery, bool cut)'
change('native.h',old+';',new+';')
block('native_bridge.m',old,'\n}', 'setPowerItem:',new+''' {
    @autoreleasepool {
        BattMenuController *controller = BattController(menu);
        [[controller flowView] updateLoad:load input:input battery:battery cut:cut motion:controller.motion];
    }''')
block('native.go','func (m *nativeMenu) setPower(', '\n}', 'C.batt_menu_set_power', '''func (m *nativeMenu) setPower(load, input, battery float64, cut bool) {
\tC.batt_menu_set_power(m.ref, C.double(load), C.double(input), C.double(battery), C.bool(cut))''')
change('controller.go','type menuController struct {','type menuController struct {\n\tnextScheduleRefresh time.Time')
block('controller.go','func (c *menuController) onWillOpen()', 'func (c *menuController) refreshCompatibility()', 'refreshDisableSchedules()', '''func (c *menuController) onWillOpen() {
\tc.refreshOnOpen()
\tc.nextScheduleRefresh = time.Now().Add(time.Minute)
\tc.updateTelemetry(true)
}

func (c *menuController) onTimerTick() {
\tfull := !time.Now().Before(c.nextScheduleRefresh)
\tif full {
\t\tc.refreshDisableSchedules()
\t\tc.nextScheduleRefresh = time.Now().Add(time.Minute)
\t}
\tc.updateTelemetry(full)
}

''')
block('controller.go','func (c *menuController) updateTelemetry()', '\tif telemetry.Calibration != nil {', 'calculations.BatteryPower', '''func (c *menuController) updateTelemetry(full bool) {
\ttelemetry, err := c.api.GetTelemetry(true, full)
\tif err != nil || telemetry == nil {
\t\tc.menu.setPower(0, 0, 0, false)
\t\treturn
\t}
\tif telemetry.Power == nil {
\t\tc.menu.setPower(0, 0, 0, false)
\t} else {
\t\tp := telemetry.Power.Calculations
\t\tcut := false
\t\tif c.capabilities.AdapterControl && p.BatteryPower < -0.5 {
\t\t\tenabled, err := c.api.GetAdapter()
\t\t\tcut = err == nil && !enabled
\t\t}
\t\tc.menu.setPower(p.SystemPower, p.ACPower, p.BatteryPower, cut)
\t}
''')

readme = Path('README.md')
section = '''### 功率流

打开主菜单即可查看供电方向。左上是电池，左下是外接电源，右侧是 Mac。白色箭头指示方向，流带越粗，表示功率越大。数据在打开菜单时读取，此后约每 3 秒刷新，关闭菜单即停止刷新功率和播放流带动画。

![功率流动画，依次展示共同供电、外接供电、供电并充电、电池供电和强制放电](.github/batt-power.svg)

**共同供电**时，蓝色电源和橙色电池两路同时流向 Mac。上图第一组模拟数据中，电源提供 30 W，电池补充 12 W，Mac 共使用 42 W。**供电并充电**时，电源分出绿色流带给电池充电。强制放电时，即使电源线还插着，也可能只有电池供电。

功率取自守护进程，Mac 功耗为外接输入减去电池净充电功率。为避免方向频繁跳变，0.5 W 以内的微小功率不单独显示流带。读数不可用或矛盾时显示「供电状态待确认」。

图中的动效沿用「菜单栏图标」设置。智能动效在打开菜单和供电方式改变时播放一次，持续流光在菜单展开时循环，静态模式或系统「减弱动态效果」保留方向箭头。可下载[功率流试用版](https://github.com/znlnet/batt/releases/tag/v0.10.0-zh-CN-flow.1)体验。

'''
s = readme.read_text()
anchor = '## 安装与升级'
if s.count(anchor)!=1 or not Path('.github/batt-power.svg').is_file():
    raise RuntimeError('Missing README anchor or power animation')
if section not in s:
    readme.write_text(s.replace(anchor,section+anchor))
