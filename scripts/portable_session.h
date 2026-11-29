/* Exact engine/prefix process membership. No command lines or environments.
 * The accepted Python closer's identity checks, ported to native Foundation. */
static NSString *capture(NSString *exe, NSArray *args) {
    NSTask *p=[NSTask new];p.executableURL=[NSURL fileURLWithPath:exe];p.arguments=args;
    p.environment=@{@"PATH":@"/usr/bin:/bin:/usr/sbin:/sbin",@"LC_ALL":@"C"};
    p.currentDirectoryURL=[NSURL fileURLWithPath:root];
    NSPipe *pipe=[NSPipe pipe];p.standardOutput=pipe;p.standardError=[NSFileHandle fileHandleWithNullDevice];
    if(![p launchAndReturnError:nil])fail(@"process_launch_failed");
    NSFileHandle *reader=pipe.fileHandleForReading;
    __block NSMutableData *buffer=[NSMutableData data];__block BOOL overflow=NO;
    dispatch_semaphore_t readDone=dispatch_semaphore_create(0);
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^{
        @autoreleasepool {
            while(YES) {
                NSData *chunk=[reader availableData];
                if(!chunk.length)break;
                if(buffer.length+chunk.length>(4ULL<<20)) {overflow=YES;continue;}
                [buffer appendData:chunk];
            }
            dispatch_semaphore_signal(readDone);
        }
    });
    int code=waitTask(p,5);
    dispatch_semaphore_wait(readDone,dispatch_time(DISPATCH_TIME_NOW,(int64_t)(2*NSEC_PER_SEC)));
    [reader closeFile];
    if(code || overflow)return nil;
    return [[NSString alloc] initWithData:buffer encoding:NSUTF8StringEncoding];
}
static NSMutableDictionary *membershipCache;
#ifdef MV_NATIVE_SESSION_PROBE
static BOOL mvMaybeWineOrGame(const char *comm) {
    if (!comm || !comm[0]) return YES;
    return strcasestr(comm, "wine") != NULL || strcasestr(comm, ".exe") != NULL ||
           strcasestr(comm, "steam") != NULL || strcasestr(comm, "cs2") != NULL ||
           strcasestr(comm, "deadlock") != NULL;
}
static NSString *mvNativeProcessComm(pid_t pid, const char *fallback) {
    int mib[3] = {CTL_KERN, KERN_PROCARGS2, pid};
    char buf[4096];
    size_t size = sizeof(buf);
    if (sysctl(mib, 3, buf, &size, NULL, 0) == 0 && size > sizeof(int)) {
        size_t pos = sizeof(int);
        while (pos < size && buf[pos] != '\0') pos++;
        while (pos < size && buf[pos] == '\0') pos++;
        if (pos < size) {
            size_t end = pos;
            while (end < size && buf[end] != '\0') end++;
            if (end > pos)
                return [[NSString alloc] initWithBytes:buf + pos length:end - pos encoding:NSUTF8StringEncoding];
        }
    }
    return (fallback && fallback[0]) ? [NSString stringWithUTF8String:fallback] : @"";
}
static BOOL mvNativeProcessMatches(pid_t pid, NSString *engine, NSString *prefix) {
    BOOL hasEngine = NO, hasPrefix = NO;
    uint64_t addr = 0;
    for (unsigned iter = 0; iter < 65536; iter++) {
        struct proc_regionwithpathinfo ri;
        int ret = proc_pidinfo(pid, PROC_PIDREGIONPATHINFO, addr, &ri, (int)sizeof(ri));
        if (ret <= 0) break;
        if (ri.prp_vip.vip_path[0]) {
            NSString *raw = [NSString stringWithUTF8String:ri.prp_vip.vip_path];
            if (raw) {
                hasEngine |= [raw hasPrefix:engine];
                hasPrefix |= [raw hasPrefix:prefix];
                if (!hasEngine || !hasPrefix) {
                    NSString *resolved = [raw stringByResolvingSymlinksInPath];
                    hasEngine |= [resolved hasPrefix:engine];
                    hasPrefix |= [resolved hasPrefix:prefix];
                }
                if (hasEngine && hasPrefix) return YES;
            }
        }
        uint64_t next = ri.prp_prinfo.pri_address + ri.prp_prinfo.pri_size;
        if (next <= addr) break;
        addr = next;
    }
    return NO;
}
#endif
static NSArray *sessionProcesses(void) {
    if(!membershipCache)membershipCache=[NSMutableDictionary dictionary];
    if(membershipCache.count>256)[membershipCache removeAllObjects];
    NSString *engine=[runtime() stringByAppendingString:@"/"],*prefix=[join(root,@"environment") stringByAppendingString:@"/"];
#ifdef MV_NATIVE_SESSION_PROBE
    int mib[4] = {CTL_KERN, KERN_PROC, KERN_PROC_UID, (int)getuid()};
    size_t bytes = 0;
    if (sysctl(mib, 4, NULL, &bytes, NULL, 0) == 0 && bytes > 0) {
        size_t alloc = bytes + bytes / 4 + sizeof(struct kinfo_proc) * 16;
        struct kinfo_proc *procs = malloc(alloc);
        if (procs) {
            size_t actual = alloc;
            if (sysctl(mib, 4, procs, &actual, NULL, 0) == 0) {
                size_t count = actual / sizeof(struct kinfo_proc);
                NSMutableArray *found = [NSMutableArray array];
                for (size_t i = 0; i < count; i++) {
                    pid_t pid = procs[i].kp_proc.p_pid;
                    if (pid <= 0) continue;
                    const char *comm = procs[i].kp_proc.p_comm;
                    if (!mvMaybeWineOrGame(comm)) continue;
                    NSString *name = mvNativeProcessComm(pid, comm);
                    BOOL game = isGameProcess(name), client = [mvProcessName(name) isEqual:@"steam.exe"];
                    if (!game && !client) continue;
                    NSString *start = [NSString stringWithFormat:@"%ld.%06d",
                        (long)procs[i].kp_proc.p_starttime.tv_sec, (int)procs[i].kp_proc.p_starttime.tv_usec];
                    NSString *identity = [NSString stringWithFormat:@"%d|%@", (int)pid, start];
                    NSNumber *cached = membershipCache[identity];
                    BOOL owned = cached ? cached.boolValue : mvNativeProcessMatches(pid, engine, prefix);
                    if (!cached) membershipCache[identity] = @(owned);
                    if (owned) [found addObject:@{@"pid":@(pid), @"identity":start, @"kind":game ? @"game" : @"client"}];
                }
                free(procs);
                return found;
            }
            free(procs);
        }
    }
#endif
    NSString *table=capture(@"/bin/ps",@[@"-axo",@"pid=,lstart=,comm="]);
    if(!table)fail(@"session_check_failed");
    static NSRegularExpression *rx;
    static dispatch_once_t rxOnce;
    dispatch_once(&rxOnce, ^{
        rx=[NSRegularExpression regularExpressionWithPattern:@"^\\s*(\\d+)\\s+(\\S+\\s+\\S+\\s+\\d+\\s+\\S+\\s+\\d+)\\s+(.+)$" options:0 error:nil];
    });
    NSMutableArray *found=[NSMutableArray array];
    for(NSString *line in [table componentsSeparatedByString:@"\n"]) {
        NSTextCheckingResult *m=[rx firstMatchInString:line options:0 range:NSMakeRange(0,line.length)];if(!m)continue;
        NSString *name=[line substringWithRange:[m rangeAtIndex:3]];
        BOOL game=isGameProcess(name),client=[mvProcessName(name) isEqual:@"steam.exe"];
        if(!game && !client)continue;
        NSString *pid=[line substringWithRange:[m rangeAtIndex:1]],*start=[line substringWithRange:[m rangeAtIndex:2]];
        NSString *identity=[NSString stringWithFormat:@"%@|%@",pid,start];
        if(membershipCache[identity]) { if([membershipCache[identity] boolValue])[found addObject:@{@"pid":@(pid.intValue),@"identity":start,@"kind":game?@"game":@"client"}];continue; }
        NSString *mapped=capture(@"/usr/sbin/lsof",@[@"-a",@"-p",pid,@"-d",@"txt",@"-Fn"]);
        if(!mapped) { if(kill(pid.intValue,0)==0)fail(@"session_membership_unknown");continue; }
        BOOL hasEngine=NO,hasPrefix=NO;
        for(NSString *file in [mapped componentsSeparatedByString:@"\n"]) {
            if(![file hasPrefix:@"n"])continue;
            // lsof escapes literal backslashes even in field output. Decode
            // them before resolving /var versus /private/var aliases.
            NSString *decoded=[[file substringFromIndex:1] stringByReplacingOccurrencesOfString:@"\\\\" withString:@"\\"];
            NSString *mappedPath=[decoded stringByResolvingSymlinksInPath];
            hasEngine|=[mappedPath hasPrefix:engine];
            hasPrefix|=[mappedPath hasPrefix:prefix];
        }
        membershipCache[identity]=@(hasEngine && hasPrefix);
        if(hasEngine && hasPrefix)[found addObject:@{@"pid":@([pid intValue]),@"identity":start,@"kind":game?@"game":@"client"}];
    }
    return found;
}
static BOOL focusSession(NSArray *processes) {
    for(NSString *kind in @[@"game",@"client"])for(NSDictionary *p in processes)if([p[@"kind"] isEqual:kind]) {
        NSRunningApplication *app=[NSRunningApplication runningApplicationWithProcessIdentifier:[p[@"pid"] intValue]];
        BOOL activated=app && [app activateWithOptions:0];
        event(@"session_existing",@{@"kind":kind,@"activated":@(activated)});return YES;
    }
    return NO;
}
static void watchClient(void) {
    // Compatibility with workers/apps that still invoke "watch". Steam supplies
    // online services and owns its browser while a game runs; the old Battle.net
    // policy of terminating the client after 25 seconds must never apply here.
    event(@"client_monitor_finished",@{@"client_kept_running":@YES});
}
/* The displays as Wine takes them in when its session starts: each online display, which
 * one is main, where it sits, its size in points and pixels, and what it mirrors. Wine
 * keeps that layout for the whole session, and Battle.net's update Agent can keep a
 * session alive long after the client closes. After the owner unplugged an external main
 * display (QA, 2026-10-01), Overwatch started in such a session found "No usable outputs"
 * and said "No compatible graphics hardware was found". nil if the displays can't be read. */
static NSString *displaySignature(void) {
    CGDirectDisplayID ids[16];uint32_t count=0;
    if(CGGetOnlineDisplayList(16,ids,&count)!=kCGErrorSuccess || !count)return nil;
    NSMutableArray *parts=[NSMutableArray array];
    for(uint32_t i=0;i<count;i++) {
        CGRect bounds=CGDisplayBounds(ids[i]);size_t pixelWidth=0,pixelHeight=0;
        CGDisplayModeRef mode=CGDisplayCopyDisplayMode(ids[i]);
        if(mode){pixelWidth=CGDisplayModeGetPixelWidth(mode);pixelHeight=CGDisplayModeGetPixelHeight(mode);CGDisplayModeRelease(mode);}
        [parts addObject:[NSString stringWithFormat:@"%u%@ %.0f,%.0f %.0fx%.0f %zux%zu m%u",ids[i],CGDisplayIsMain(ids[i])?@" main":@"",
            bounds.origin.x,bounds.origin.y,bounds.size.width,bounds.size.height,pixelWidth,pixelHeight,CGDisplayMirrorsDisplay(ids[i])]];
    }
    [parts sortUsingSelector:@selector(compare:)];
    return [parts componentsJoinedByString:@"; "];
}
