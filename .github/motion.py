"""Reapply batt's menu bar customization after localization. Fail on API drift."""
from pathlib import Path
import subprocess
import tempfile

gui = Path('pkg/gui')
policy = r'''#pragma once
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
'''
tests = r'''#include "motion_policy.h"
#include <assert.h>
int main(void) {
    assert(BMClassify(-1,1,1,0)==BMUnknown);
    assert(BMClassify(101,0,0,0)==BMUnknown);
    assert(BMClassify(10,1,1,0)==BMCharging);
    assert(BMClassify(80,1,0,0)==BMPlug);
    assert(BMClassify(100,1,0,0)==BMPlug);
    assert(BMClassify(61,1,0,1)==BMDrain);
    assert(BMClassify(20,0,0,1)==BMLow);
    assert(BMClassify(21,0,0,1)==BMBattery);
    assert(BMAnimate(BMSmart,0,BMCharging,1));
    assert(!BMAnimate(BMSmart,0,BMCharging,0));
    assert(BMAnimate(BMFlow,0,BMCharging,0));
    assert(!BMAnimate(BMFlow,0,BMPlug,0));
    assert(!BMAnimate(BMStatic,0,BMPlug,1));
    assert(!BMAnimate(BMFlow,1,BMCharging,1));
    return 0;
}
'''
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    (root/'motion_policy.h').write_text(policy)
    (root/'test.c').write_text(tests)
    subprocess.run(['cc','-std=c11','-Wall','-Werror', 'test.c','-o','test'], cwd=root, check=True)
    subprocess.run(['./test'], cwd=root, check=True)
print('Motion policy tests passed')

header = r'''#import <Cocoa/Cocoa.h>
@interface BattMotion : NSObject
- (instancetype)initWithItem:(NSStatusItem *)item menu:(NSMenu *)menu;
- (void)refresh;
- (void)stop;
@property(nonatomic, copy) NSString *warning;
@end
'''
source = r'''#import "batt_motion.h"
#import "motion_policy.h"
#import <IOKit/IOKitLib.h>
#import <IOKit/ps/IOPowerSources.h>
#import <IOKit/ps/IOPSKeys.h>
#include <math.h>

static NSString *const BMModeKey = @"BattMotionMode";
static NSString *const BMPercentKey = @"BattMotionPercentage";

// IOPS reports the user-facing percentage. RawExternalConnected can remain
// true while firmware cuts adapter input for forced discharge.
static BMState BMSample(int *level) {
    *level = -1;
    CFTypeRef info = IOPSCopyPowerSourcesInfo();
    if (!info) return BMUnknown;
    CFArrayRef list = IOPSCopyPowerSourcesList(info);
    BMState state = BMUnknown;
    for (CFIndex i = 0; list && i < CFArrayGetCount(list); i++) {
        NSDictionary *d = (NSDictionary *)IOPSGetPowerSourceDescription(info, CFArrayGetValueAtIndex(list, i));
        if (![d[@"Type"] isEqual:@"InternalBattery"] && ![d[@"Transport Type"] isEqual:@"Internal"]) continue;
        NSNumber *current = d[@"Current Capacity"], *maxCap = d[@"Max Capacity"];
        NSString *supply = d[@"Power Source State"];
        if (!current || !supply || maxCap.intValue <= 0 || current.intValue < 0 ||
            current.intValue > maxCap.intValue) break;
        int percent = (int)lround(current.doubleValue * 100 / maxCap.doubleValue);
        BOOL ac = [supply isEqual:@"AC Power"];
        BOOL charging = [d[@"Is Charging"] boolValue];
        BOOL plugged = ac;
        BOOL draining = NO;
        io_service_t bat = IOServiceGetMatchingService(MACH_PORT_NULL, IOServiceMatching("AppleSmartBattery"));
        if (bat) {
            CFTypeRef raw = IORegistryEntryCreateCFProperty(bat, CFSTR("RawExternalConnected"), NULL, 0);
            CFTypeRef ext = IORegistryEntryCreateCFProperty(bat, CFSTR("ExternalConnected"), NULL, 0);
            CFTypeRef amps = IORegistryEntryCreateCFProperty(bat, CFSTR("InstantAmperage"), NULL, 0);
            plugged = ac || [(NSNumber *)raw boolValue] || [(NSNumber *)ext boolValue];
            draining = plugged && (!ac || [(NSNumber *)amps intValue] < -100);
            if (raw) CFRelease(raw);
            if (ext) CFRelease(ext);
            if (amps) CFRelease(amps);
            IOObjectRelease(bat);
        }
        *level = percent;
        state = BMClassify(percent, plugged, ac && charging, draining);
        break;
    }
    if (list) CFRelease(list);
    CFRelease(info);
    return state;
}

static NSBezierPath *BMShape(BMState state) {
    NSBezierPath *p = [NSBezierPath bezierPath];
    if (state == BMPlug) {
        [p appendBezierPathWithRoundedRect:NSMakeRect(8,4,7,5) xRadius:2 yRadius:2];
        [p appendBezierPathWithRect:NSMakeRect(8,7,7,2)];
        [p appendBezierPathWithRect:NSMakeRect(9,8,1.5,3.8)];
        [p appendBezierPathWithRect:NSMakeRect(12.5,8,1.5,3.8)];
        [p appendBezierPathWithRect:NSMakeRect(10.7,2,1.6,3)];
    } else if (state == BMUnknown) {
        [p appendBezierPathWithRect:NSMakeRect(10.6,5.5,1.8,6)];
        [p appendBezierPathWithOvalInRect:NSMakeRect(10.5,2,2,2)];
    } else if (state == BMCharging || state == BMDrain) {
        NSPoint bolt[] = {{13,12},{7.5,6.2},{11,6.2},{10,2},{15.5,8},{12,8}};
        NSPoint down[] = {{10.5,11.5},{12.5,11.5},{12.5,6},{14.5,8},{16,6.5},{11.5,2},{7,6.5},{8.5,8},{10.5,6}};
        NSPoint *points = state == BMCharging ? bolt : down;
        [p moveToPoint:points[0]];
        for (int i=1; i<(state == BMCharging ? 6 : 9); i++) [p lineToPoint:points[i]];
        [p closePath];
    }
    return p;
}

static NSImage *BMDraw(BMState state, int level, double phase) {
    BOOL mono = state == BMPlug || state == BMBattery || state == BMUnknown;
    NSColor *ink = [NSColor blackColor];
    if (state == BMCharging) ink = [NSColor colorWithSRGBRed:0.20 green:0.83 blue:0.41 alpha:1];
    if (state == BMDrain) ink = [NSColor systemOrangeColor];
    if (state == BMLow) ink = [NSColor systemRedColor];
    NSImage *image = [[[NSImage alloc] initWithSize:NSMakeSize(25,14)] autorelease];
    [image lockFocus];
    CGContextRef ctx = NSGraphicsContext.currentContext.CGContext;
    [ink set];
    NSBezierPath *body = [NSBezierPath bezierPathWithRoundedRect:NSMakeRect(.75,.75,21.5,12.5) xRadius:3 yRadius:3];
    body.lineWidth = 1.35;
    [body stroke];
    [[NSBezierPath bezierPathWithRoundedRect:NSMakeRect(23.4,5,1.5,4) xRadius:.75 yRadius:.75] fill];
    NSBezierPath *mark = BMShape(state);
    if (level > 0) {
        CGContextSaveGState(ctx);
        CGFloat width = 18.0 * level / 100;
        [[NSBezierPath bezierPathWithRoundedRect:NSMakeRect(2.5,2.5,width,9) xRadius:MIN(1.3,width/2) yRadius:1.3] addClip];
        [[ink colorWithAlphaComponent:mark.isEmpty ? .96 : .46] setFill];
        NSRectFill(NSMakeRect(2,2,19,10));
        if (phase < 1) {
            CGFloat x = -5 + (width+10)*phase;
            [[(mono ? ink : [NSColor whiteColor]) colorWithAlphaComponent:.72*sin(M_PI*phase)] setFill];
            NSBezierPath *shine = [NSBezierPath bezierPath];
            [shine moveToPoint:NSMakePoint(x,2)];
            [shine lineToPoint:NSMakePoint(x+4,2)];
            [shine lineToPoint:NSMakePoint(x+8,12)];
            [shine lineToPoint:NSMakePoint(x+4,12)];
            [shine closePath]; [shine fill];
        }
        CGContextRestoreGState(ctx);
    }
    if (!mark.isEmpty) {
        CGContextSaveGState(ctx);
        CGContextTranslateCTM(ctx,11.5,7);
        double scale = 1 - .25*pow(1-phase,3) + .07*sin(phase*M_PI);
        if (state == BMDrain || state == BMPlug) CGContextTranslateCTM(ctx,0,1.4*(1-phase));
        CGContextScaleCTM(ctx,scale,scale);
        CGContextTranslateCTM(ctx,-11.5,-7);
        mark.lineWidth = 1.8;
        mark.lineJoinStyle = (NSLineJoinStyle)kCGLineJoinRound;
        CGContextSetBlendMode(ctx,kCGBlendModeClear);
        [mark stroke]; [mark fill];
        CGContextSetBlendMode(ctx,kCGBlendModeNormal);
        [ink setFill]; [mark fill];
        CGContextRestoreGState(ctx);
    }
    [image unlockFocus];
    image.template = mono;
    return image;
}

static void BMChanged(void *context) {
    @autoreleasepool { [(BattMotion *)context refresh]; }
}

@implementation BattMotion {
    NSStatusBarButton *_button;
    NSMenu *_settings;
    CFRunLoopSourceRef _source;
    NSTimer *_poll, *_frame, *_cycle;
    NSTimeInterval _start;
    int _level;
    BMState _state;
    NSInteger _mode;
    BOOL _percent, _reduced;
}
@synthesize warning = _warning;

- (instancetype)initWithItem:(NSStatusItem *)item menu:(NSMenu *)menu {
    if ((self = [super init])) {
        _button = item.button;
        _level = -2;
        NSUserDefaults *prefs = NSUserDefaults.standardUserDefaults;
        _mode = [prefs integerForKey:BMModeKey];
        if (_mode < 0 || _mode > BMStatic) _mode = BMSmart;
        _percent = [prefs boolForKey:BMPercentKey];
        NSMenuItem *parent = [menu insertItemWithTitle:@"菜单栏图标" action:NULL keyEquivalent:@"" atIndex:MAX(0,menu.numberOfItems-1)];
        parent.enabled = YES;
        _settings = [[[NSMenu alloc] initWithTitle:parent.title] autorelease];
        parent.submenu = _settings;
        _settings.autoenablesItems = NO;
        NSArray *names = @[@"智能动效", @"持续流光", @"静态模式", @"显示电量百分比"];
        for (NSInteger i=0; i<4; i++) {
            if (i==3) [_settings addItem:NSMenuItem.separatorItem];
            NSMenuItem *option = [_settings addItemWithTitle:names[i] action:@selector(choose:) keyEquivalent:@""];
            option.tag = 100+i;
            option.target = self;
            option.enabled = YES;
        }
        [self checks];
        _source = IOPSNotificationCreateRunLoopSource(BMChanged, self);
        if (_source) CFRunLoopAddSource(CFRunLoopGetMain(), _source, kCFRunLoopCommonModes);
        NSNotificationCenter *nc = NSWorkspace.sharedWorkspace.notificationCenter;
        [nc addObserver:self selector:@selector(changed:) name:NSWorkspaceDidWakeNotification object:nil];
        [nc addObserver:self selector:@selector(changed:) name:NSWorkspaceAccessibilityDisplayOptionsDidChangeNotification object:nil];
        _poll = [self timer:15 selector:@selector(changed:) repeat:YES];
        _poll.tolerance = 2;
        [self refresh];
    }
    return self;
}
- (NSTimer *)timer:(double)period selector:(SEL)action repeat:(BOOL)repeat {
    NSTimer *timer = [NSTimer timerWithTimeInterval:period target:self selector:action userInfo:nil repeats:repeat];
    [[NSRunLoop mainRunLoop] addTimer:timer forMode:NSRunLoopCommonModes];
    return timer;
}
- (void)stop {
    [NSWorkspace.sharedWorkspace.notificationCenter removeObserver:self];
    if (_source) {
        CFRunLoopSourceInvalidate(_source);
        CFRelease(_source);
        _source = NULL;
    }
    [_poll invalidate]; _poll = nil;
    [_frame invalidate]; _frame = nil;
    [_cycle invalidate]; _cycle = nil;
}
- (void)dealloc {
    [_warning release];
    [super dealloc];
}
- (void)checks {
    for (NSMenuItem *item in _settings.itemArray) {
        if (!item.isSeparatorItem) item.state = (item.tag == 103 ? _percent : item.tag == 100+_mode) ? NSControlStateValueOn : NSControlStateValueOff;
    }
}
- (void)choose:(NSMenuItem *)item {
    NSUserDefaults *prefs = NSUserDefaults.standardUserDefaults;
    if (item.tag == 103) {
        _percent = !_percent;
        [prefs setBool:_percent forKey:BMPercentKey];
    } else {
        _mode = item.tag-100;
        [prefs setInteger:_mode forKey:BMModeKey];
    }
    [self checks];
    [self label];
    [self transition:item.tag != 103];
}
- (void)label {
    NSString *names[] = {@"电池状态未知", @"正在充电", _level == 100 ? @"已接电源，已充满" : @"已接电源，未充电", @"正在使用电池", @"已接电源，正在放电", @"电量偏低"};
    NSString *value = _level < 0 ? @"" : [NSString stringWithFormat:@"%d%%", _level];
    NSString *tip = [NSString stringWithFormat:@"batt %@ · %@",value,names[_state]];
    if (_warning.length) tip = [tip stringByAppendingFormat:@"\n%@",_warning];
    _button.imagePosition = _percent && _level >= 0 ? NSImageLeft : NSImageOnly;
    _button.title = _percent ? value : @"";
    _button.toolTip = tip;
    [_button setAccessibilityLabel:tip];
}
- (void)changed:(id)sender { [self refresh]; }
- (void)refresh {
    int level;
    BMState next = BMSample(&level);
    BOOL changed = next != _state;
    BOOL reduced = NSWorkspace.sharedWorkspace.accessibilityDisplayShouldReduceMotion;
    BOOL reset = changed || reduced != _reduced || _level == -2;
    BOOL redraw = level != _level;
    _state = next; _level = level; _reduced = reduced;
    [self label];
    if (reset) [self transition:changed];
    else if (redraw && !_frame) _button.image = BMDraw(_state,_level,1);
}
- (void)transition:(BOOL)changed {
    [_cycle invalidate]; _cycle = nil;
    [_frame invalidate]; _frame = nil;
    _button.image = BMDraw(_state,_level,1);
    if (!BMAnimate((int)_mode,_reduced,_state,changed)) return;
    [self begin:nil];
    if (_mode == BMFlow && _state == BMCharging) {
        _cycle = [self timer:4 selector:@selector(begin:) repeat:YES];
        _cycle.tolerance = .4;
    }
}
- (void)begin:(NSTimer *)timer {
    [_frame invalidate];
    _start = NSProcessInfo.processInfo.systemUptime;
    _frame = [self timer:1.0/24 selector:@selector(drawFrame:) repeat:YES];
}
- (void)drawFrame:(NSTimer *)timer {
    double phase = MIN(1.0,(NSProcessInfo.processInfo.systemUptime - _start)/.66);
    _button.image = BMDraw(_state,_level,phase);
    if (phase >= 1) { [timer invalidate]; _frame = nil; }
}
@end
'''

def patch(name, before, after):
    path = gui/name
    text = path.read_text()
    if after in text:
        return
    if text.count(before) != 1:
        raise RuntimeError(f'Upstream GUI changed in {name}. Review the motion integration before publishing.')
    path.write_text(text.replace(before, after))

patch('native.go', '#cgo LDFLAGS: -framework Cocoa', '#cgo LDFLAGS: -framework IOKit -framework Cocoa')
patch('native_internal.h', '#import <Cocoa/Cocoa.h>', '#import <Cocoa/Cocoa.h>\n#import "batt_motion.h"')
patch('native_internal.h', '@property(nonatomic, assign) uintptr_t handle;', '@property(nonatomic, retain) BattMotion *motion;\n@property(nonatomic, assign) uintptr_t handle;')
patch('native_menu.m', '_statusItem.menu = _menu;', '_statusItem.menu = _menu;\n        _motion = [[BattMotion alloc] initWithItem:_statusItem menu:_menu];')
patch('native_menu.m', '- (void)dealloc {', '- (void)dealloc {\n    [_motion stop];\n    [_motion release];')
patch('native_menu.m', 'battMenuWillOpen(_handle);', 'battMenuWillOpen(_handle);\n    [_motion refresh];')
patch('native_menu.m', 'battMenuAction(_handle, identifier, sender.state == NSControlStateValueOn);', 'battMenuAction(_handle, identifier, sender.state == NSControlStateValueOn);\n    [_motion refresh];')
patch('native_menu.m', 'NSString *symbol = @"minus.plus.batteryblock";', '''if (_motion) {
        _motion.warning = !installed ? @"守护进程未安装或不可用" : !capable ? @"本机不支持充电控制" : needsUpgrade ? @"守护进程需要升级" : nil;
        [_motion refresh];
        return;
    }
    NSString *symbol = @"minus.plus.batteryblock";''')
for name, contents in [('motion_policy.h',policy), ('batt_motion.h',header), ('batt_motion.m',source)]:
    path = gui/name
    if path.exists() and path.read_text() != contents:
        raise RuntimeError(f'Upstream filename collision: {name}')
    path.write_text(contents)
readme = Path('README.md')
section = '''## 菜单栏图标

**绿色闪电表示正在充电，插头表示已接电源但没有充电。** 例如，充电上限设为 80% 时，电量达到上限后，闪电会变成插头。拔掉电源后，图标只显示电池和剩余电量。

![菜单栏动效预览：智能动效、持续流光和静态模式并排演示充电、接电待机、电池供电、接电放电、低电量和状态异常](.github/batt-motion.svg)

**看区别时，先留意绿色闪电。** 开始充电时，左侧「智能动效」和中间「持续流光」各播放一次动画。4 秒后，只有中间再次扫过流光。右侧「静态模式」始终直接切换图标。

*预览每 20 秒循环一次，底部短线标出当前模拟状态。开启「减弱动态效果」时可通过底部图例查看全部六种状态。可在 [动效试用版](https://github.com/znlnet/batt/releases/tag/v0.10.0-zh-CN-motion.1) 中体验。*

### 图标状态

| 图标 | 状态 | 含义 |
| --- | --- | --- |
| 绿色闪电 | 正在充电 | 电池正在充电，即使电量较低也优先显示闪电。 |
| 插头 | 接电未充电 | 已连接电源，电池可能已达到充电上限、暂停充电或已充满。 |
| 普通电池 | 电池供电 | 未检测到外接电源，填充比例表示剩余电量。 |
| 橙色向下箭头 | 接电放电 | 检测到外接电源，但电池仍在放电，例如开启了强制放电。 |
| 红色电池 | 低电量 | 未接电源且电量不超过 20%。 |
| 感叹号 | 状态未知 | 暂时无法读取电池信息，图标会隐藏电量和百分比。 |

插头和普通电池会随菜单栏背景自动切换黑白。将指针停在图标上可查看电量、供电状态和守护进程提示。强制放电时，如果 macOS 没有报告外接电源，图标会按电池供电状态显示。

### 切换动效和电量百分比

点击 Mac 顶部的 batt 图标，打开 **「菜单栏图标」** 子菜单。

- **智能动效（默认）**　状态切换时播放约 0.66 秒的短动画，随后保持静止。
- **持续流光**　保留切换动画，充电期间每 4 秒播放一次流光，停止充电后不再循环。
- **静态模式**　关闭动画，图标、颜色和电量仍会随状态更新。

勾选 **「显示电量百分比」** 即可在图标旁显示数字。此选项默认关闭，可与任一模式搭配。设置会保存在本机。开启 macOS 的「减弱动态效果」后，所有模式都会暂停动画。

'''
text = readme.read_text()
anchor = '## 安装与升级'
heading = '## 菜单栏图标'
if text.count(anchor) != 1 or text.count(heading) > 1:
    raise RuntimeError('Unexpected Chinese README structure')
start = text.index(heading) if heading in text else text.index(anchor)
if start > text.index(anchor):
    raise RuntimeError('Unexpected Chinese README section order')
readme.write_text(text[:start] + section + text[text.index(anchor):])

import runpy
runpy.run_path(".github/power_flow.py")
