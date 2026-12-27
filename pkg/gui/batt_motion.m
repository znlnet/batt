#import "batt_motion.h"
#import "motion_policy.h"
#import <IOKit/IOKitLib.h>
#import <IOKit/ps/IOPowerSources.h>
#import <IOKit/ps/IOPSKeys.h>
#include <math.h>

static NSString *const BMModeKey = @"BattMotionMode";
static NSString *const BMPercentKey = @"BattMotionPercentage";

// IOPS reports the user-facing percentage. RawExternalConnected can remain
// true while firmware cuts adapter input for forced discharge.
NSString *const BMLiveDidChange = @"BattLivePowerDidChange";
static BMLive BMSample(void) {
    BMLive sample = BMRead(-1,0,0,0,0,0);
    CFTypeRef info = IOPSCopyPowerSourcesInfo();
    if (!info) return sample;
    CFArrayRef list = IOPSCopyPowerSourcesList(info);
    for (CFIndex i = 0; list && i < CFArrayGetCount(list); i++) {
        NSDictionary *d = (NSDictionary *)IOPSGetPowerSourceDescription(info, CFArrayGetValueAtIndex(list, i));
        if (![d[@"Type"] isEqual:@"InternalBattery"] && ![d[@"Transport Type"] isEqual:@"Internal"]) continue;
        NSNumber *current = d[@"Current Capacity"], *maxCap = d[@"Max Capacity"];
        NSString *supply = d[@"Power Source State"];
        if (!current || !supply || maxCap.intValue <= 0 || current.intValue < 0 ||
            current.intValue > maxCap.intValue) break;
        int percent = (int)lround(current.doubleValue * 100 / maxCap.doubleValue);
        BOOL ac = [supply isEqual:@"AC Power"];
        if (!ac && ![supply isEqual:@"Battery Power"]) break;
        BOOL charging = [d[@"Is Charging"] boolValue];
        BOOL plugged = ac;
        int milliamps = 0;
        io_service_t bat = IOServiceGetMatchingService(MACH_PORT_NULL, IOServiceMatching("AppleSmartBattery"));
        if (bat) {
            CFTypeRef raw = IORegistryEntryCreateCFProperty(bat, CFSTR("RawExternalConnected"), NULL, 0);
            CFTypeRef ext = IORegistryEntryCreateCFProperty(bat, CFSTR("ExternalConnected"), NULL, 0);
            CFTypeRef amps = IORegistryEntryCreateCFProperty(bat, CFSTR("InstantAmperage"), NULL, 0);
            plugged = ac || [(NSNumber *)raw boolValue] || [(NSNumber *)ext boolValue];
            if (!amps) amps = IORegistryEntryCreateCFProperty(bat, CFSTR("Amperage"), NULL, 0);
            milliamps = [(NSNumber *)amps intValue];
            if (raw) CFRelease(raw);
            if (ext) CFRelease(ext);
            if (amps) CFRelease(amps);
            IOObjectRelease(bat);
        }
        sample = BMRead(percent, ac, charging, [d[@"Is Charged"] boolValue], plugged, milliamps);
        break;
    }
    if (list) CFRelease(list);
    CFRelease(info);
    return sample;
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

@interface BattMotion ()
- (void)powerEvent;
@end

static void BMChanged(void *context) {
    @autoreleasepool { [(BattMotion *)context powerEvent]; }
}

@implementation BattMotion {
    NSStatusBarButton *_button;
    NSMenu *_settings;
    CFRunLoopSourceRef _source;
    NSTimer *_poll, *_frame, *_cycle, *_settle, *_tracking;
    BMLive _live;
    NSTimeInterval _start;
    int _level;
    BMState _state;
    NSInteger _mode;
    BOOL _percent, _reduced;
}
@synthesize warning = _warning;
- (BMLive)live { return _live; }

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
        if (_source) {
            CFRunLoopAddSource(CFRunLoopGetMain(), _source, kCFRunLoopCommonModes);
            CFRunLoopAddSource(CFRunLoopGetMain(), _source, (CFStringRef)NSEventTrackingRunLoopMode);
        }
        NSNotificationCenter *nc = NSWorkspace.sharedWorkspace.notificationCenter;
        [nc addObserver:self selector:@selector(changed:) name:NSWorkspaceDidWakeNotification object:nil];
        [nc addObserver:self selector:@selector(changed:) name:NSWorkspaceAccessibilityDisplayOptionsDidChangeNotification object:nil];
        _poll = [self timer:5 selector:@selector(changed:) repeat:YES];
        _poll.tolerance = .5;
        [self refresh];
    }
    return self;
}
- (NSTimer *)timer:(double)period selector:(SEL)action repeat:(BOOL)repeat {
    NSTimer *timer = [NSTimer timerWithTimeInterval:period target:self selector:action userInfo:nil repeats:repeat];
    [[NSRunLoop mainRunLoop] addTimer:timer forMode:NSRunLoopCommonModes];
    [[NSRunLoop mainRunLoop] addTimer:timer forMode:NSEventTrackingRunLoopMode];
    return timer;
}
- (void)setMenuOpen:(BOOL)open {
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
    [_settle invalidate]; _settle = nil;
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
- (void)setWarning:(NSString *)warning {
    if (_warning == warning || [_warning isEqualToString:warning]) return;
    [_warning release]; _warning = [warning copy];
    [self label];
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
    NSString *names[] = {@"电池状态未知", @"正在充电", _live.full ? @"已接电源，已充满" : @"已接电源，未充电", @"正在使用电池", @"已接电源，正在放电", @"电量偏低"};
    NSString *value = _level < 0 ? @"" : [NSString stringWithFormat:@"%d%%", _level];
    NSString *tip = [NSString stringWithFormat:@"batt %@ · %@",value,names[_state]];
    if (_warning.length) tip = [tip stringByAppendingFormat:@"\n%@",_warning];
    _button.imagePosition = _percent && _level >= 0 ? NSImageLeft : NSImageOnly;
    _button.title = _percent ? value : @"";
    _button.toolTip = tip;
    [_button setAccessibilityLabel:tip];
}
- (void)changed:(id)sender {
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
    BOOL reduced = NSWorkspace.sharedWorkspace.accessibilityDisplayShouldReduceMotion;
    BOOL reset = changed || reduced != _reduced || _level == -2;
    BOOL redraw = level != _level;
    _state = next; _level = level; _reduced = reduced;
    if (reset || redraw || _button.toolTip == nil) [self label];
    if (reset) [self transition:changed];
    else if (redraw && !_frame) _button.image = BMDraw(_state,_level,1);
    if (reset || redraw) {
        [NSNotificationCenter.defaultCenter postNotificationName:BMLiveDidChange object:self];
    }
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
