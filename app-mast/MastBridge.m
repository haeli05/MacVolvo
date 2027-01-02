#import "MastBridge.h"
#import <mast/mast.h>
#include <libproc.h>
#include <signal.h>
#include <sys/stat.h>
#include <sys/sysctl.h>
#include <unistd.h>

static NSError *mastError(NSInteger code, NSString *message) {
    return [NSError errorWithDomain:@"app.macvolvo.mast"
                               code:code
                           userInfo:@{NSLocalizedDescriptionKey: message ?: @"Unknown Mast error"}];
}

static NSString *macVolvoSteamDirectory(void) {
    NSString *appSupport = NSSearchPathForDirectoriesInDomains(NSApplicationSupportDirectory, NSUserDomainMask, YES).firstObject;
    return [appSupport stringByAppendingPathComponent:@"MacVolvo/environment/drive_c/Program Files (x86)/Steam"];
}

static NSString *macVolvoMastRoot(void) {
    NSString *appSupport = NSSearchPathForDirectoriesInDomains(NSApplicationSupportDirectory, NSUserDomainMask, YES).firstObject;
    return [appSupport stringByAppendingPathComponent:@"MacVolvo Mast"];
}

static NSDictionary<NSString *, NSString *> *scanMacVolvoAppManifests(NSString *steamDir, NSMutableDictionary<NSString *, NSString *> * _Nullable outNames) {
    NSFileManager *fm = NSFileManager.defaultManager;
    NSString *steamapps = [steamDir stringByAppendingPathComponent:@"steamapps"];
    NSArray<NSString *> *items = [fm contentsOfDirectoryAtPath:steamapps error:nil];
    NSMutableDictionary<NSString *, NSString *> *apps = [NSMutableDictionary dictionary];
    NSRegularExpression *sizeRe = [NSRegularExpression regularExpressionWithPattern:@"\"SizeOnDisk\"\\s+\"([0-9]+)\"" options:0 error:nil];
    NSRegularExpression *nameRe = [NSRegularExpression regularExpressionWithPattern:@"\"name\"\\s+\"([^\"]+)\"" options:0 error:nil];

    for (NSString *name in items) {
        if (![name hasPrefix:@"appmanifest_"] || ![name hasSuffix:@".acf"]) continue;
        NSString *inner = [[name substringFromIndex:@"appmanifest_".length] stringByDeletingPathExtension];
        if (!inner.length) continue;
        NSString *fullPath = [steamapps stringByAppendingPathComponent:name];
        NSString *text = [NSString stringWithContentsOfFile:fullPath encoding:NSUTF8StringEncoding error:nil];
        NSString *sizeStr = @"0";
        if (text.length) {
            NSTextCheckingResult *m = [sizeRe firstMatchInString:text options:0 range:NSMakeRange(0, text.length)];
            if (m && m.numberOfRanges > 1) {
                sizeStr = [text substringWithRange:[m rangeAtIndex:1]];
            }
            if (outNames && ![inner isEqualToString:@"228980"]) {
                NSTextCheckingResult *nm = [nameRe firstMatchInString:text options:0 range:NSMakeRange(0, text.length)];
                if (nm && nm.numberOfRanges > 1) {
                    NSString *title = [text substringWithRange:[nm rangeAtIndex:1]];
                    if (title.length) outNames[inner] = title;
                }
            }
        }
        apps[inner] = sizeStr;
    }
    return apps;
}

static NSString *escapeVDFPath(NSString *path) {
    return [path stringByReplacingOccurrencesOfString:@"\\" withString:@"\\\\"];
}

static BOOL writeSharedLibraryFoldersVDF(NSString *mastSteamDir, NSString *sharedWindowsDrive, NSDictionary<NSString *, NSString *> *apps, NSError **error) {
    NSFileManager *fm = NSFileManager.defaultManager;
    NSString *steamappsDir = [mastSteamDir stringByAppendingPathComponent:@"steamapps"];
    NSString *configDir = [mastSteamDir stringByAppendingPathComponent:@"config"];
    if (![fm createDirectoryAtPath:steamappsDir withIntermediateDirectories:YES attributes:nil error:error]) return NO;
    if (![fm createDirectoryAtPath:configDir withIntermediateDirectories:YES attributes:nil error:error]) return NO;

    NSString *drivePath = sharedWindowsDrive;
    if (![drivePath hasSuffix:@"\\"]) {
        drivePath = [drivePath stringByAppendingString:@"\\"];
    }

    NSMutableString *vdf = [NSMutableString string];
    [vdf appendString:@"\"libraryfolders\"\n{\n"];
    [vdf appendString:@"\t\"0\"\n\t{\n"];
    [vdf appendString:@"\t\t\"path\"\t\t\"C:\\\\Program Files (x86)\\\\Steam\"\n"];
    [vdf appendString:@"\t\t\"label\"\t\t\"\"\n"];
    [vdf appendString:@"\t\t\"contentid\"\t\t\"5872208440913899109\"\n"];
    [vdf appendString:@"\t\t\"totalsize\"\t\t\"0\"\n"];
    [vdf appendString:@"\t\t\"apps\"\n\t\t{\n\t\t}\n"];
    [vdf appendString:@"\t}\n"];
    [vdf appendString:@"\t\"1\"\n\t{\n"];
    [vdf appendFormat:@"\t\t\"path\"\t\t\"%@\"\n", escapeVDFPath(drivePath)];
    [vdf appendString:@"\t\t\"label\"\t\t\"MacVolvo Shared\"\n"];
    [vdf appendString:@"\t\t\"contentid\"\t\t\"5872208440913899110\"\n"];
    [vdf appendString:@"\t\t\"totalsize\"\t\t\"0\"\n"];
    [vdf appendString:@"\t\t\"apps\"\n\t\t{\n"];
    NSArray<NSString *> *sortedKeys = [[apps allKeys] sortedArrayUsingSelector:@selector(compare:)];
    for (NSString *appID in sortedKeys) {
        [vdf appendFormat:@"\t\t\t\"%@\"\t\t\"%@\"\n", appID, apps[appID]];
    }
    [vdf appendString:@"\t\t}\n"];
    [vdf appendString:@"\t}\n}\n"];

    NSString *vdf1 = [steamappsDir stringByAppendingPathComponent:@"libraryfolders.vdf"];
    NSString *vdf2 = [configDir stringByAppendingPathComponent:@"libraryfolders.vdf"];
    if (![vdf writeToFile:vdf1 atomically:YES encoding:NSUTF8StringEncoding error:error]) return NO;
    if (![vdf writeToFile:vdf2 atomically:YES encoding:NSUTF8StringEncoding error:error]) return NO;
    return YES;
}

static BOOL cloneEntryAPFS(NSString *src, NSString *dst, NSError **error) {
    NSTask *task = [[NSTask alloc] init];
    task.executableURL = [NSURL fileURLWithPath:@"/bin/cp"];
    task.arguments = @[@"-cR", src, dst];
    NSPipe *errPipe = [NSPipe pipe];
    task.standardError = errPipe;
    if (![task launchAndReturnError:error]) return NO;
    [task waitUntilExit];
    if (task.terminationStatus == 0) return YES;

    // Fallback to regular copy if APFS clone fails (e.g. cross-volume).
    NSTask *fallback = [[NSTask alloc] init];
    fallback.executableURL = [NSURL fileURLWithPath:@"/bin/cp"];
    fallback.arguments = @[@"-R", src, dst];
    if (![fallback launchAndReturnError:error]) return NO;
    [fallback waitUntilExit];
    if (fallback.terminationStatus != 0) {
        NSData *errData = [errPipe.fileHandleForReading readDataToEndOfFile];
        NSString *msg = [[NSString alloc] initWithData:errData encoding:NSUTF8StringEncoding] ?: @"Copy failed";
        if (error) *error = mastError(10, [NSString stringWithFormat:@"Failed copying %@: %@", src.lastPathComponent, msg]);
        return NO;
    }
    return YES;
}

@implementation MastCapabilitiesInfo
@end

@implementation MastPreparedSteam
@end

@interface MastBridge () {
    mast_process *_process;
    mast_container *_container;
}
@property (nonatomic, copy, nullable) NSString *activeContainerPath;
@property (nonatomic, copy, nullable) MastEventHandler eventHandler;
@property (nonatomic, assign, readwrite) BOOL isRunning;
- (void)handleEventKind:(NSString *)kind exitCode:(int32_t)exitCode detail:(nullable NSString *)detail;
@end

static NSArray<NSNumber *> *findMastHostPIDsForContainer(NSString *containerPath) {
    if (!containerPath.length) return @[];
    const char *needle = containerPath.fileSystemRepresentation;
    size_t needleLen = strlen(needle);
    if (!needleLen) return @[];

    int count = proc_listallpids(NULL, 0);
    if (count <= 0) return @[];
    pid_t *pids = calloc((size_t)count + 128, sizeof(pid_t));
    if (!pids) return @[];
    int filled = proc_listallpids(pids, (int)((count + 128) * sizeof(pid_t)));
    int n = filled > 0 ? filled / (int)sizeof(pid_t) : 0;

    pid_t selfPid = getpid();
    NSMutableArray<NSNumber *> *matches = [NSMutableArray array];
    int argmax = 0;
    size_t argmaxSize = sizeof(argmax);
    int mibMax[2] = {CTL_KERN, KERN_ARGMAX};
    if (sysctl(mibMax, 2, &argmax, &argmaxSize, NULL, 0) != 0 || argmax <= 0 || argmax > 1024 * 1024) {
        argmax = 262144;
    }
    char *buf = malloc((size_t)argmax);
    if (!buf) {
        free(pids);
        return @[];
    }

    for (int i = 0; i < n; i++) {
        pid_t pid = pids[i];
        if (pid <= 1 || pid == selfPid) continue;
        int mib[3] = {CTL_KERN, KERN_PROCARGS2, pid};
        size_t len = (size_t)argmax;
        if (sysctl(mib, 3, buf, &len, NULL, 0) != 0 || len < sizeof(int) + 2) continue;

        int argc = 0;
        memcpy(&argc, buf, sizeof(int));
        if (argc <= 0) continue;

        char *p = buf + sizeof(int);
        char *end = buf + len;
        // Skip exec_path
        char *execPath = p;
        while (p < end && *p != '\0') p++;
        if (p >= end) continue;
        // Verify this is a mast-host process
        if (!strstr(execPath, "mast-host")) continue;
        // Skip trailing NULs after exec_path
        while (p < end && *p == '\0') p++;

        BOOL matched = NO;
        for (int a = 0; a < argc && p < end; a++) {
            char *arg = p;
            while (p < end && *p != '\0') p++;
            if (strstr(arg, needle) != NULL) {
                matched = YES;
                break;
            }
            p++;
        }
        if (matched) {
            [matches addObject:@(pid)];
        }
    }

    free(buf);
    free(pids);
    return matches;
}

static void mastBridgeEventCB(mast_process *process, const mast_event *event, void *ctx) {
    (void)process;
    if (!event || !ctx) return;
    MastBridge *bridge = (__bridge MastBridge *)ctx;
    NSString *kind = @"unknown";
    if (event->kind == MAST_EVENT_EXIT) kind = @"exit";
    else if (event->kind == MAST_EVENT_CRASH) kind = @"crash";
    else if (event->kind == MAST_EVENT_MISSING_EXPORT) kind = @"missing_export";
    else if (event->kind == MAST_EVENT_MISSING_DLL) kind = @"missing_dll";
    int32_t code = event->exit_code;
    NSString *detail = event->detail ? [NSString stringWithUTF8String:event->detail] : nil;

    dispatch_async(dispatch_get_main_queue(), ^{
        [bridge handleEventKind:kind exitCode:code detail:detail];
    });
}

@implementation MastBridge

- (void)dealloc {
    if (_process) {
        mast_release(_process);
        _process = NULL;
    }
    if (_container) {
        mast_container_free(_container);
        _container = NULL;
    }
}

+ (MastCapabilitiesInfo *)queryCapabilities {
    MastCapabilitiesInfo *info = [[MastCapabilitiesInfo alloc] init];
    const char *ver = mast_version();
    info.version = ver ? [NSString stringWithUTF8String:ver] : @"unknown";
    mast_caps caps = {0};
    caps.struct_size = sizeof(caps);
    if (mast_capabilities(&caps) == MAST_OK) {
        info.pages4K = caps.pages_4k != 0;
        info.x86Ordering = caps.x86_ordering != 0;
        info.addressSpace = caps.address_space != 0;
    }
    return info;
}

+ (nullable MastPreparedSteam *)prepareSharedSteamWithError:(NSError **)error {
    NSFileManager *fm = NSFileManager.defaultManager;
    NSString *srcSteam = macVolvoSteamDirectory();
    NSString *srcSteamExe = [srcSteam stringByAppendingPathComponent:@"steam.exe"];
    BOOL hasLegacyMacVolvoSteam = [fm fileExistsAtPath:srcSteamExe];

    // Keep the dedicated MacVolvo Mast anchor path so existing Mast containers stay intact.
    NSString *mastRoot = macVolvoMastRoot();
    if (![fm createDirectoryAtPath:mastRoot withIntermediateDirectories:YES attributes:nil error:error]) {
        return nil;
    }
    NSString *anchorPath = [mastRoot stringByAppendingPathComponent:@"steam-anchor.exe"];
    if (hasLegacyMacVolvoSteam && ![fm fileExistsAtPath:anchorPath]) {
        if (!cloneEntryAPFS(srcSteamExe, anchorPath, error)) return nil;
    }

    // Fresh v2.0 install with no legacy v1.x Steam and no Mast container anchor yet.
    if (![fm fileExistsAtPath:anchorPath]) {
        MastPreparedSteam *fresh = [[MastPreparedSteam alloc] init];
        fresh.containerID = @"";
        fresh.containerPath = mastRoot;
        fresh.steamExePath = @"";
        fresh.sharedDrivePath = nil;
        fresh.macVolvoSteamPath = nil;
        fresh.steamInstalled = NO;
        fresh.detectedAppIDs = @[];
        fresh.detectedAppNames = @{};
        return fresh;
    }

    mast_container *container = NULL;
    mast_status st = mast_container_for(anchorPath.fileSystemRepresentation, &container);
    if (st != MAST_OK || !container) {
        if (error) {
            *error = mastError(st, [NSString stringWithFormat:@"mast_container_for failed: %s", mast_strerror(st)]);
        }
        return nil;
    }

    const char *cid = mast_container_id(container);
    const char *cpath = mast_container_path(container);
    NSString *containerID = cid ? [NSString stringWithUTF8String:cid] : @"";
    NSString *containerPath = cpath ? [NSString stringWithUTF8String:cpath] : @"";

    NSString *sharedDrive = nil;
    if (hasLegacyMacVolvoSteam) {
        // Grant Mast's container read-write access to MacVolvo v1.x's Steam folder as F:\ (or next free drive).
        char grantedWinPath[512] = {0};
        st = mast_container_grant(container, srcSteam.fileSystemRepresentation, MAST_ACCESS_READ_WRITE, grantedWinPath, sizeof(grantedWinPath));
        if (st != MAST_OK) {
            mast_container_free(container);
            if (error) {
                *error = mastError(st, [NSString stringWithFormat:@"mast_container_grant failed: %s", mast_strerror(st)]);
            }
            return nil;
        }
        sharedDrive = [NSString stringWithUTF8String:grantedWinPath];
    }
    mast_container_free(container);
    container = NULL;

    NSString *mastSteamDir = [containerPath stringByAppendingPathComponent:@"Program Files (x86)/Steam"];
    NSString *mastSteamExe = [mastSteamDir stringByAppendingPathComponent:@"steam.exe"];

    if (hasLegacyMacVolvoSteam && ![fm fileExistsAtPath:mastSteamExe]) {
        if (![fm createDirectoryAtPath:mastSteamDir withIntermediateDirectories:YES attributes:nil error:error]) {
            return nil;
        }
        NSArray<NSString *> *entries = [fm contentsOfDirectoryAtPath:srcSteam error:error];
        if (!entries) return nil;
        for (NSString *entry in entries) {
            // Never copy the 108 GB steamapps directory; it is mounted live via F:\.
            if ([entry.lowercaseString isEqualToString:@"steamapps"]) continue;
            if ([entry.lowercaseString isEqualToString:@"logs"]) continue;
            if ([entry.lowercaseString isEqualToString:@"dumps"]) continue;
            NSString *s = [srcSteam stringByAppendingPathComponent:entry];
            NSString *d = [mastSteamDir stringByAppendingPathComponent:entry];
            if ([fm fileExistsAtPath:d]) continue;
            if (!cloneEntryAPFS(s, d, error)) return nil;
        }
    }

    // Restore stock steamwebhelper_real.exe -> steamwebhelper.exe in Mast's cloned Steam so
    // Mast does not run MacVolvo v1.x's Wine-specific webhelper wrapper.
    NSString *cefDir = [mastSteamDir stringByAppendingPathComponent:@"bin/cef/cef.win64"];
    NSString *realHelper = [cefDir stringByAppendingPathComponent:@"steamwebhelper_real.exe"];
    NSString *helper = [cefDir stringByAppendingPathComponent:@"steamwebhelper.exe"];
    if ([fm fileExistsAtPath:realHelper]) {
        NSDictionary *helperAttr = [fm attributesOfItemAtPath:helper error:nil];
        unsigned long long helperSize = [helperAttr fileSize];
        // MacVolvo's Wine wrapper is < 512 KB; stock steamwebhelper is ~10 MB.
        if (helperSize < 512 * 1024) {
            [fm removeItemAtPath:helper error:nil];
            if (!cloneEntryAPFS(realHelper, helper, error)) return nil;
        }
    }

    BOOL steamInstalled = [fm fileExistsAtPath:mastSteamExe];
    NSMutableDictionary<NSString *, NSString *> *apps = [NSMutableDictionary dictionary];
    NSMutableDictionary<NSString *, NSString *> *appNames = [NSMutableDictionary dictionary];
    if (steamInstalled) {
        [apps addEntriesFromDictionary:scanMacVolvoAppManifests(mastSteamDir, appNames)];
    }
    if (hasLegacyMacVolvoSteam && sharedDrive.length) {
        NSDictionary<NSString *, NSString *> *sharedApps = scanMacVolvoAppManifests(srcSteam, appNames);
        [apps addEntriesFromDictionary:sharedApps];
        if (steamInstalled && !writeSharedLibraryFoldersVDF(mastSteamDir, sharedDrive, sharedApps, error)) {
            return nil;
        }
    }

    NSMutableArray<NSNumber *> *appIDs = [NSMutableArray array];
    for (NSString *key in [[apps allKeys] sortedArrayUsingSelector:@selector(compare:)]) {
        NSInteger val = key.integerValue;
        if (val > 0) [appIDs addObject:@(val)];
    }

    MastPreparedSteam *result = [[MastPreparedSteam alloc] init];
    result.containerID = containerID;
    result.containerPath = containerPath;
    result.steamExePath = mastSteamExe;
    result.sharedDrivePath = sharedDrive;
    result.macVolvoSteamPath = hasLegacyMacVolvoSteam ? srcSteam : nil;
    result.steamInstalled = steamInstalled;
    result.detectedAppIDs = appIDs;
    result.detectedAppNames = appNames;
    return result;
}

+ (BOOL)resyncLibraryManifestsForPrepared:(MastPreparedSteam *)prepared error:(NSError **)error {
    if (!prepared.macVolvoSteamPath.length || !prepared.sharedDrivePath.length) {
        return YES;
    }
    NSDictionary<NSString *, NSString *> *apps = scanMacVolvoAppManifests(prepared.macVolvoSteamPath, nil);
    NSString *mastSteamDir = [prepared.steamExePath stringByDeletingLastPathComponent];
    return writeSharedLibraryFoldersVDF(mastSteamDir, prepared.sharedDrivePath, apps, error);
}

- (BOOL)launchSteamInstallerAtPath:(NSString *)installerPath
                      eventHandler:(nullable MastEventHandler)eventHandler
                             error:(NSError **)error {
    if (_process) {
        if (error) *error = mastError(2, @"A Mast session is already running.");
        return NO;
    }
    NSFileManager *fm = NSFileManager.defaultManager;
    NSString *mastRoot = macVolvoMastRoot();
    if (![fm createDirectoryAtPath:mastRoot withIntermediateDirectories:YES attributes:nil error:error]) {
        return NO;
    }
    NSString *anchorPath = [mastRoot stringByAppendingPathComponent:@"steam-anchor.exe"];
    if (![fm fileExistsAtPath:anchorPath]) {
        if (!cloneEntryAPFS(installerPath, anchorPath, error)) return NO;
    }

    mast_container *container = NULL;
    mast_status st = mast_container_for(anchorPath.fileSystemRepresentation, &container);
    if (st != MAST_OK || !container) {
        if (error) {
            *error = mastError(st, [NSString stringWithFormat:@"mast_container_for failed: %s", mast_strerror(st)]);
        }
        return NO;
    }
    const char *cpath = mast_container_path(container);
    NSString *containerPath = cpath ? [NSString stringWithUTF8String:cpath] : mastRoot;

    self.eventHandler = eventHandler;
    mast_options opts = {0};
    opts.struct_size = sizeof(opts);
    opts.container = container;
    opts.stdio = MAST_STDIO_NULL;
    opts.window_host.kind = MAST_WINDOWS_OWN;
    opts.on_event = mastBridgeEventCB;
    opts.ctx = (__bridge void *)self;

    mast_process *proc = NULL;
    st = mast_launch(installerPath.fileSystemRepresentation, NULL, &opts, &proc);
    if (st != MAST_OK || !proc) {
        mast_container_free(container);
        self.eventHandler = nil;
        if (error) {
            *error = mastError(st, [NSString stringWithFormat:@"mast_launch SteamSetup failed: %s", mast_strerror(st)]);
        }
        return NO;
    }

    _container = container;
    _process = proc;
    self.activeContainerPath = containerPath;
    self.isRunning = YES;
    return YES;
}

- (void)handleEventKind:(NSString *)kind exitCode:(int32_t)exitCode detail:(nullable NSString *)detail {
    if ([kind isEqualToString:@"exit"]) {
        self.isRunning = NO;
        if (_process) {
            mast_release(_process);
            _process = NULL;
        }
        if (_container) {
            mast_container_free(_container);
            _container = NULL;
        }
    }
    if (self.eventHandler) {
        self.eventHandler(kind, exitCode, detail);
    }
}

- (NSArray<NSString *> *)applyEnvironmentForBridge:(nullable NSString *)bridge
                                          metalHUD:(BOOL)metalHUD
                                            fastGS:(BOOL)fastGS
                                       fastMullion:(BOOL)fastMullion {
    static NSArray<NSString *> *managedHostVars = nil;
    static dispatch_once_t onceToken;
    dispatch_once(&onceToken, ^{
        managedHostVars = @[
            @"MAST_BRIDGES",
            @"MAST_INTEL_GS",
            @"MTL_HUD_ENABLED",
            @"MULLION_COMPILER_THREADS",
            @"MULLION_COMPILER_PRIORITY",
            @"MULLION_ASYNC_PSO",
            @"MULLION_PREWARM",
            @"MULLION_METAL_CACHE_LIMIT",
            @"MULLION_CONFIG",
            @"MULLION_RESIDENCY_HEARTBEAT",
            @"MULLION_LOSSY_TEXTURES",
            @"MULLION_BUDGET_FACTOR",
        ];
    });
    for (NSString *k in managedHostVars) {
        unsetenv(k.UTF8String);
    }

    NSMutableDictionary<NSString *, NSString *> *hostEnv = [NSMutableDictionary dictionary];
    if (bridge.length && ![bridge isEqualToString:@"auto"]) {
        hostEnv[@"MAST_BRIDGES"] = bridge;
    }
    if (metalHUD) {
        hostEnv[@"MTL_HUD_ENABLED"] = @"1";
    }
    if (fastGS) {
        hostEnv[@"MAST_INTEL_GS"] = @"shared";
    }
    if (fastMullion) {
        unsigned long long ramGB = NSProcessInfo.processInfo.physicalMemory / (1024ULL * 1024ULL * 1024ULL);
        NSUInteger cores = NSProcessInfo.processInfo.activeProcessorCount;
        NSUInteger compilerThreads = (cores >= 10 && ramGB >= 16) ? 4 : 3;
        hostEnv[@"MULLION_COMPILER_THREADS"] = [NSString stringWithFormat:@"%lu", (unsigned long)compilerThreads];
        hostEnv[@"MULLION_COMPILER_PRIORITY"] = @"normal";
        hostEnv[@"MULLION_ASYNC_PSO"] = @"1";
        hostEnv[@"MULLION_PREWARM"] = @"1";
        hostEnv[@"MULLION_METAL_CACHE_LIMIT"] = @"512";
        hostEnv[@"MULLION_CONFIG"] = @"d3d11.preferredMaxFrameRate=0";
        if (ramGB < 24) {
            hostEnv[@"MULLION_LOSSY_TEXTURES"] = @"1";
            hostEnv[@"MULLION_BUDGET_FACTOR"] = @"0.75";
        }
    }

    NSMutableArray<NSString *> *envList = [NSMutableArray array];
    for (NSString *k in hostEnv) {
        NSString *v = hostEnv[k];
        setenv(k.UTF8String, v.UTF8String, 1);
        [envList addObject:[NSString stringWithFormat:@"%@=%@", k, v]];
    }
    return envList;
}

- (BOOL)launchExecutableAtPath:(NSString *)exePath
                        bridge:(nullable NSString *)bridge
                      metalHUD:(BOOL)metalHUD
                        fastGS:(BOOL)fastGS
                   fastMullion:(BOOL)fastMullion
                  eventHandler:(nullable MastEventHandler)eventHandler
                         error:(NSError **)error {
    if (_process) {
        if (error) *error = mastError(2, @"A Mast session is already running.");
        return NO;
    }
    if (![NSFileManager.defaultManager fileExistsAtPath:exePath]) {
        if (error) *error = mastError(4, [NSString stringWithFormat:@"Executable not found: %@", exePath]);
        return NO;
    }

    mast_container *container = NULL;
    mast_status st = mast_folder_container(exePath.fileSystemRepresentation, &container);
    if (st != MAST_OK || !container) {
        st = mast_container_for(exePath.fileSystemRepresentation, &container);
    }
    if (st != MAST_OK || !container) {
        if (error) {
            *error = mastError(st, [NSString stringWithFormat:@"mast_container_for failed: %s", mast_strerror(st)]);
        }
        return NO;
    }
    const char *cpath = mast_container_path(container);
    NSString *containerPath = cpath ? [NSString stringWithUTF8String:cpath] : @"";

    NSArray<NSString *> *envList = [self applyEnvironmentForBridge:bridge metalHUD:metalHUD fastGS:fastGS fastMullion:fastMullion];
    const char **envp = calloc(envList.count + 1, sizeof(const char *));
    for (NSUInteger i = 0; i < envList.count; i++) envp[i] = envList[i].UTF8String;
    envp[envList.count] = NULL;

    self.eventHandler = eventHandler;
    mast_options opts = {0};
    opts.struct_size = sizeof(opts);
    opts.container = container;
    opts.env = envList.count ? envp : NULL;
    opts.stdio = MAST_STDIO_NULL;
    opts.window_host.kind = MAST_WINDOWS_OWN;
    opts.on_event = mastBridgeEventCB;
    opts.ctx = (__bridge void *)self;

    mast_process *proc = NULL;
    st = mast_launch(exePath.fileSystemRepresentation, NULL, &opts, &proc);
    free(envp);

    if (st != MAST_OK || !proc) {
        mast_container_free(container);
        self.eventHandler = nil;
        if (error) {
            *error = mastError(st, [NSString stringWithFormat:@"mast_launch failed: %s", mast_strerror(st)]);
        }
        return NO;
    }

    _container = container;
    _process = proc;
    self.activeContainerPath = containerPath;
    self.isRunning = YES;
    return YES;
}

- (BOOL)launchPrepared:(MastPreparedSteam *)prepared
                 appID:(nullable NSString *)appID
                bridge:(nullable NSString *)bridge
              metalHUD:(BOOL)metalHUD
                fastGS:(BOOL)fastGS
           fastMullion:(BOOL)fastMullion
          eventHandler:(nullable MastEventHandler)eventHandler
                 error:(NSError **)error {
    if (_process) {
        if (error) *error = mastError(2, @"A Mast session is already running.");
        return NO;
    }

    mast_container *container = NULL;
    mast_status st = mast_container_open(prepared.containerID.UTF8String, &container);
    if (st != MAST_OK || !container) {
        if (error) {
            *error = mastError(st, [NSString stringWithFormat:@"mast_container_open failed: %s", mast_strerror(st)]);
        }
        return NO;
    }

    NSMutableArray<NSString *> *args = [NSMutableArray array];
    if (appID.length) {
        [args addObject:@"-applaunch"];
        [args addObject:appID];
    }

    NSArray<NSString *> *envList = [self applyEnvironmentForBridge:bridge metalHUD:metalHUD fastGS:fastGS fastMullion:fastMullion];

    const char **argv = calloc(args.count + 1, sizeof(const char *));
    for (NSUInteger i = 0; i < args.count; i++) argv[i] = args[i].UTF8String;
    argv[args.count] = NULL;

    const char **envp = calloc(envList.count + 1, sizeof(const char *));
    for (NSUInteger i = 0; i < envList.count; i++) envp[i] = envList[i].UTF8String;
    envp[envList.count] = NULL;

    self.eventHandler = eventHandler;

    mast_options opts = {0};
    opts.struct_size = sizeof(opts);
    opts.container = container;
    opts.env = envList.count ? envp : NULL;
    opts.stdio = MAST_STDIO_NULL;
    opts.window_host.kind = MAST_WINDOWS_OWN;
    opts.on_event = mastBridgeEventCB;
    opts.ctx = (__bridge void *)self;

    mast_process *proc = NULL;
    st = mast_launch(prepared.steamExePath.fileSystemRepresentation, args.count ? argv : NULL, &opts, &proc);
    free(argv);
    free(envp);

    if (st != MAST_OK || !proc) {
        mast_container_free(container);
        self.eventHandler = nil;
        if (error) {
            *error = mastError(st, [NSString stringWithFormat:@"mast_launch failed: %s", mast_strerror(st)]);
        }
        return NO;
    }

    _container = container;
    _process = proc;
    self.activeContainerPath = prepared.containerPath;
    self.isRunning = YES;
    return YES;
}

+ (void)terminateContainerProcessesAtPath:(NSString *)containerPath {
    NSArray<NSNumber *> *pids = findMastHostPIDsForContainer(containerPath);
    if (!pids.count) return;
    for (NSNumber *n in pids) {
        kill((pid_t)n.intValue, SIGTERM);
    }
    // Wait up to 1.5s for graceful exit, then force-kill any stragglers.
    for (int i = 0; i < 30; i++) {
        usleep(50000);
        pids = findMastHostPIDsForContainer(containerPath);
        if (!pids.count) return;
    }
    for (NSNumber *n in pids) {
        kill((pid_t)n.intValue, SIGKILL);
    }
}

- (void)terminateRunning {
    if (_process) {
        mast_terminate(_process);
    }
    if (self.activeContainerPath.length) {
        [MastBridge terminateContainerProcessesAtPath:self.activeContainerPath];
    }
}

@end
