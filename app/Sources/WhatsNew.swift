// Offline release notes, also available from Help.
enum WhatsNew {
    static let version="1.3.1"
    static let items:[(symbol:String, title:String, detail:String)]=[
        ("bolt.circle.fill","Deadlock lag spikes & DXMT pipeline cache fix",
         "Disables DXMT presentPacing for Deadlock (removing 8–9 ms per-frame pacing sleeps), raises the pipeline cache to 2,048 entries with a 1,536 prewarm limit to eliminate mid-match shader evictions, and expands the DynamicBuffer suballocation slab to 256 KB."),
        ("waveform.path.ecg","Deadlock audio cracking & low-water timing fix",
         "Uses low-water catch-up wakeups in winecoreaudio.so to stop WASAPI wakeup storms, adds a transparent IEEE_FLOAT soft-knee peak limiter (bit-exact below 0.85, capped at ±0.95), and adds 32-frame underrun de-click ramps (opt-out via WINECOREAUDIO_NO_LIMITER=1)."),
        ("mic.fill","Deadlock audio flicker fix & reliable voice chat",
         "Includes the 512-vs-480-frame WASAPI catch-up wakeup fix, QOS_CLASS_USER_INTERACTIVE audio timing, and all four winecoreaudio microphone capture fixes."),
        ("display.and.arrow.down","Deadlock UI click alignment, 4:3/720p & shader caches",
         "Includes replacement-swapchain Metal view refcounting, synced Win32 client rects, Fullscreen to Borderless bounds fixes, 4:3/720p canvas modes, reboot-persistent shader caches, and zero background polling."),
    ]
}
