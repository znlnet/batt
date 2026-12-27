#import <Cocoa/Cocoa.h>
#import "batt_motion.h"
@interface BattFlowView : NSView
- (void)updateLoad:(double)load input:(double)input battery:(double)battery
               cut:(BOOL)cut motion:(BattMotion *)motion;
- (void)startWithMotion:(BattMotion *)motion status:(NSMenuItem *)status;
- (void)stop;
@end
