#import <Foundation/Foundation.h>

NS_ASSUME_NONNULL_BEGIN

@interface MastCapabilitiesInfo : NSObject
@property (nonatomic, copy) NSString *version;
@property (nonatomic, assign) BOOL pages4K;
@property (nonatomic, assign) BOOL x86Ordering;
@property (nonatomic, assign) BOOL addressSpace;
@end

@interface MastPreparedSteam : NSObject
@property (nonatomic, copy) NSString *containerID;
@property (nonatomic, copy) NSString *containerPath;
@property (nonatomic, copy) NSString *steamExePath;
@property (nonatomic, copy, nullable) NSString *sharedDrivePath;
@property (nonatomic, copy, nullable) NSString *macVolvoSteamPath;
@property (nonatomic, assign) BOOL steamInstalled;
@property (nonatomic, copy) NSArray<NSNumber *> *detectedAppIDs;
@property (nonatomic, copy) NSDictionary<NSString *, NSString *> *detectedAppNames;
@end

typedef void (^MastEventHandler)(NSString *kind, int32_t exitCode, NSString * _Nullable detail);

@interface MastBridge : NSObject

+ (MastCapabilitiesInfo *)queryCapabilities;
+ (nullable MastPreparedSteam *)prepareSharedSteamWithError:(NSError * _Nullable * _Nullable)error;
+ (BOOL)resyncLibraryManifestsForPrepared:(MastPreparedSteam *)prepared error:(NSError * _Nullable * _Nullable)error;

- (BOOL)launchSteamInstallerAtPath:(NSString *)installerPath
                      eventHandler:(nullable MastEventHandler)eventHandler
                             error:(NSError * _Nullable * _Nullable)error;

- (BOOL)launchExecutableAtPath:(NSString *)exePath
                        bridge:(nullable NSString *)bridge
                      metalHUD:(BOOL)metalHUD
                        fastGS:(BOOL)fastGS
                   fastMullion:(BOOL)fastMullion
                  eventHandler:(nullable MastEventHandler)eventHandler
                         error:(NSError * _Nullable * _Nullable)error;

- (BOOL)launchPrepared:(MastPreparedSteam *)prepared
                 appID:(nullable NSString *)appID
                bridge:(nullable NSString *)bridge
              metalHUD:(BOOL)metalHUD
                fastGS:(BOOL)fastGS
           fastMullion:(BOOL)fastMullion
          eventHandler:(nullable MastEventHandler)eventHandler
                 error:(NSError * _Nullable * _Nullable)error;

- (void)terminateRunning;
+ (void)terminateContainerProcessesAtPath:(NSString *)containerPath;
@property (nonatomic, readonly) BOOL isRunning;

@end

NS_ASSUME_NONNULL_END
