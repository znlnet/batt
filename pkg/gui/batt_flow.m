#import "batt_flow.h"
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
    BOOL _open, _plugged, _cut;
    BMLive _last;
    NSMenuItem *_status;
    BattMotion *_motion;
    int _level, _mode;
    double _load, _input, _battery, _start;
    NSTimer *_frame;
}
- (BOOL)isFlipped { return YES; }
- (NSString *)headline {
    switch (_route) {
        case BFExternal: return _last.full ? @"已充满 · 电源供电" : @"外接电源供电";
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
    [NSNotificationCenter.defaultCenter removeObserver:self name:BMLiveDidChange object:_motion];
    [_motion setMenuOpen:NO];
    _motion = nil; _status = nil;
    [self cancelFrames];
}
- (void)tick:(NSTimer *)sender {
    if (!_open || NSWorkspace.sharedWorkspace.accessibilityDisplayShouldReduceMotion ||
        (_mode != BMFlow && NSProcessInfo.processInfo.systemUptime-_start >= 1.6)) {
        [self cancelFrames]; return;
    }
    self.needsDisplay = YES;
}
- (void)restartFrames {
    [self cancelFrames];
    _mode = (int)[NSUserDefaults.standardUserDefaults integerForKey:@"BattMotionMode"];
    if (_mode == BMStatic || _route == BFUnknown || NSWorkspace.sharedWorkspace.accessibilityDisplayShouldReduceMotion) return;
    _start = NSProcessInfo.processInfo.systemUptime;
    _frame = [NSTimer timerWithTimeInterval:1.0/25 target:self selector:@selector(tick:) userInfo:nil repeats:YES];
    [[NSRunLoop mainRunLoop] addTimer:_frame forMode:NSRunLoopCommonModes];
    [[NSRunLoop mainRunLoop] addTimer:_frame forMode:NSEventTrackingRunLoopMode];
}
- (void)render:(BMLive)live load:(double)load input:(double)input battery:(double)battery cut:(BOOL)cut {
    BFDisplay d = BFResolve(live,load,input,battery,cut);
    BOOL changed = d.route != _route || live.full != _last.full || live.state != _last.state || live.ac != _last.ac;
    _last = live;
    _level = live.level;
    _plugged = live.state == BMCharging || live.state == BMPlug || live.state == BMDrain;
    _cut = cut && live.state == BMDrain;
    _route = d.route;
    _input = d.input; _battery = d.battery; _load = d.load;
    if (_open && (changed || (!_frame && _mode == BMFlow))) [self restartFrames];
    NSString *description = [NSString stringWithFormat:@"%@，电池 %@，电源 %@，Mac %@",[self headline],BFWatts(_battery),BFWatts(_input),BFWatts(_load)];
    [self setAccessibilityElement:YES];
    [self setAccessibilityRole:NSAccessibilityImageRole];
    [self setAccessibilityLabel:description];
    self.needsDisplay = YES;
}
- (void)syncStatus {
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
        input=_route==BFForced ? @"已停用" : _plugged ? @"已接入" : @"未接入";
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
