#import <Cocoa/Cocoa.h>
#import "live_power.h"
extern NSString *const BMLiveDidChange;
@interface BattMotion : NSObject
- (instancetype)initWithItem:(NSStatusItem *)item menu:(NSMenu *)menu;
- (void)refresh;
@property(nonatomic, readonly) BMLive live;
- (void)setMenuOpen:(BOOL)open;
- (void)stop;
@property(nonatomic, copy) NSString *warning;
@end
