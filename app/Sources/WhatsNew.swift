// Offline release notes, also available from Help.
enum WhatsNew {
    static let version="1.7.2"
    static let announcement="We have been banned on r/macgaming! Crossover mods hates us for giving this away for free while their $100/y bloatware can't shoot without lag. Share with your friends"
    static let items:[(symbol:String, title:String, detail:String)]=[
        ("display.trianglebadge.exclamationmark","Deadlock black screen & notched MacBook pointer fix",
         "Stops macOS Retina displays from switching to low-res 1x Mode 72 and capturing displays when Deadlock launches at 1920x1200, hardens native fullscreen window levels and Metal view lifecycle, aligns winemetal.so main-thread ordering, and anchors logical canvas coordinates to the monitor origin so clicks land directly under the pointer on notched MacBooks across all resolutions."),
        ("network.badge.shield.half.filled","Steam startup error 0x3008 fix",
         "Fixes Wine's GetExtendedTcpTable(AF_INET) loopback PID reporting in wineserver and nsiproxy.sys (refreshing live socket endpoints, mapping IPv4-mapped IPv6 addresses, and fixing VPN/utun NULL interface crashes) so Steam's CWebUITransport loopback verification succeeds cleanly."),
        ("bolt.shield.fill","Late-game Deadlock freeze & GPU fault fix",
         "Eliminates 2–8 s fullscreen click-drag freezes in winemac.drv, disables buggy macOS 27 MTLResidencySet commits (cutting 512k+ IOGPU kernel faults/match to 0), raises the Metal shader archive cap to 256 MB, and restores normal-priority shader compilation on >8-core, >12 GB Macs."),
        ("memorychip.fill","8 GB & 16 GB RAM overhaul & 6v6 audio fix",
         "Includes v1.7's unified-memory overhaul (-63% DXMT buffer overhead, 8 GB/16 GB VRAM & PSO tiers), Deadlock 6v6 teamfight CoreAudio/MMCSS audio fix, Steam Overlay SwapDeviceContextState crash fix, clean Cmd+Q shutdown, and v1.6's Fraunces UI and APFS free-space fix."),
    ]
}
