#import <Cocoa/Cocoa.h>
@interface BattMotion : NSObject
- (instancetype)initWithItem:(NSStatusItem *)item menu:(NSMenu *)menu;
- (void)refresh;
@property(nonatomic, readonly) int flowLevel;
@property(nonatomic, readonly) int flowState;
- (void)stop;
@property(nonatomic, copy) NSString *warning;
@end
