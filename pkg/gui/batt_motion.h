#import <Cocoa/Cocoa.h>
@interface BattMotion : NSObject
- (instancetype)initWithItem:(NSStatusItem *)item menu:(NSMenu *)menu;
- (void)refresh;
- (void)stop;
@property(nonatomic, copy) NSString *warning;
@end
