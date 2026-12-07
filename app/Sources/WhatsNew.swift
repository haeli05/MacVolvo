// Offline release notes, also available from Help.
enum WhatsNew {
    static let version="1.5"
    static let announcement="We have been banned on r/macgaming! Crossover mods hates us for giving this away for free while their $100/y bloatware can't shoot without lag. Share with your friends"
    static let items:[(symbol:String, title:String, detail:String)]=[
        ("bolt.fill","CS2 M5 & 16 GB lag, memory & input-latency overhaul",
         "Signals DXGI waitable swapchains on actual Metal GPU completion with strict 1-frame latency clamping, switches DXMT ring, dynamic, and staging allocators to MRU reuse with idle burst eviction so excess buffers free back to macOS, bounds prepared shader handover (512 global) and skips 1 Hz idle cache summaries, sets proportional 16/18/24 GB unified-memory VRAM budgets, moves live shader compilation onto Apple Silicon E-cores, delivers raw mouse reports with zero timer holdoff, and limits background Steam CEF renderers."),
        ("gauge.with.dots.needle.67percent","Pass 4 DXMT TBDR & Wine FPS engine boosts",
         "Disables artificial render-thread sleep/spin pacing in CS2, merges cross-argument-buffer render passes on Apple Silicon tile memory, removes D3D11 QueryInterface refcount churn, uses XNU mach_wait_until for Sleep(), and elevates Source 2 render threads to interactive Tier-0 QoS."),
        ("square.and.arrow.up.fill","Share MacVolvo with friends",
         "Adds a prominent Share button in the launcher and release notes to share the GitHub repo across X, Reddit, WhatsApp, Telegram, Discord, and macOS Share."),
        ("checkmark.seal.fill","Includes all v1.4 unified-memory & Deadlock fixes",
         "Retains StorageModeShared unified-memory uploads, fused single-thunk Metal pass submission, queue-level MTLResidencySet, and Deadlock CoreAudio voice chat fixes."),
    ]
}
