// Offline release notes, also available from Help.
enum WhatsNew {
    static let version="1.3"
    static let items:[(symbol:String, title:String, detail:String)]=[
        ("bolt.circle.fill","CS2 & Deadlock combat frame-pacing & DXMT speedups",
         "Adds Mode 3 gunfight fast backoff, 16/64 KB buffer suballocation slabs, single-parse shader IR with background Compute/PS prep, 1,024-entry pipeline cache, L1 PSO caches, bound-slot dirty tracking, and winemetal UseResource batching."),
        ("mic.fill","Deadlock audio flicker fix & reliable voice chat",
         "Fixes the 512-vs-480-frame WASAPI catch-up wakeup drift causing Deadlock audio flickering, raises audio timing to QOS_CLASS_USER_INTERACTIVE, and fixes four winecoreaudio microphone capture bugs (20 ms silent capture deadlock, startup race, capture wakeups, and ring wraparound)."),
        ("display.and.arrow.down","Deadlock UI click alignment & 4:3 / 720p modes",
         "Refcounts shared Metal views across replacement swapchains, syncs Win32 client rects on fullscreen resize so Panorama clicks stay aligned, fixes Fullscreen to Borderless top-left-quarter bounds, and adds 720p/900p and 4:3 canvas modes."),
        ("hare.fill","Reboot-persistent shader caches & zero background polling",
         "Preserves per-game MTLBinaryArchive caches across macOS reboots and upgrades, scales shaderCompilerThreads per CPU core count for CS2 and Deadlock, and stops launcher background polling during gameplay."),
    ]
}
