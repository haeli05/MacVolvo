// Offline release notes, also available from Help.
enum WhatsNew {
    static let version="1.7.4"
    static let announcement="We have been banned on r/macgaming! Crossover mods hates us for giving this away for free while their $100/y bloatware can't shoot without lag. Share with your friends"
    static let items:[(symbol:String, title:String, detail:String)]=[
        ("menubar.rectangle","CS2 top menu bar click & hover fix",
         "Stops winemac.drv from stripping a 54-pixel Win32 caption inset off win->visible_rect on custom-WM_NCCALCSIZE SDL_app and active fullscreen canvas windows, restoring clicks and hovers across Counter-Strike 2's entire top navigation bar while preserving v1.7.3's Deadlock menu alignment and decorated windowed apps."),
        ("cursorarrow.click.2","Deadlock in-game menu click offset fix",
         "Aligns v1 fullscreen canvas frames to the Win32 client rect instead of the titlebar-inset visible rect in winemac.drv (window_rect_from_client), eliminating the ~24 px downward click offset in Deadlock's in-game menus across all resolutions and DPI scales."),
        ("display.trianglebadge.exclamationmark","Deadlock black screen & notched MacBook pointer fix",
         "Includes v1.7.2's Retina-to-1x Mode 72 display-capture fix, native fullscreen window-level and Metal view hardening, winemetal.so main-thread ordering, and monitor-origin canvas anchoring on notched MacBooks."),
        ("bolt.shield.fill","Steam 0x3008, late-game freezes, 8/16 GB RAM & 6v6 audio fixes",
         "Includes v1.7.2–v1.7: Steam startup error 0x3008 loopback PID fix, late-game Deadlock freeze and 512k+ IOGPU fault fix, 256 MB Metal shader archive cap, unified-memory overhaul (-63% DXMT buffer overhead), Deadlock 6v6 teamfight audio fix, Steam Overlay SwapDeviceContextState fix, clean Cmd+Q shutdown, and v1.6's Fraunces UI and APFS free-space fix."),
    ]
}
