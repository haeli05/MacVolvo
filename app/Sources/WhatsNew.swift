// Offline release notes, also available from Help.
enum WhatsNew {
    static let version="1.6"
    static let announcement="We have been banned on r/macgaming! Crossover mods hates us for giving this away for free while their $100/y bloatware can't shoot without lag. Share with your friends"
    static let items:[(symbol:String, title:String, detail:String)]=[
        ("paintbrush.pointed.fill","Fraunces occult-noir redesign & new app icon",
         "Complete launcher redesign with Fraunces display typography (SIL OFL 1.1), elevated obsidian & burnished brass surfaces, a compact top utility bar, side-by-side CS2 & Deadlock hero cards with embedded display controls, and a new obsidian-and-brass MacVolvo app icon."),
        ("externaldrive.fill.badge.checkmark","APFS purgeable free-space fix for Steam installs",
         "Patches Wine ntdll volume size queries on macOS to report APFS important-usage available space (kCFURLVolumeAvailableCapacityForImportantUsageKey), fixing Steam showing too little free space to install CS2 or Deadlock when macOS Finder shows plenty."),
        ("bolt.fill","Includes all v1.5 CS2 M5/16 GB, memory & FPS boosts",
         "Retains GPU-completion waitable swapchains, 3-sweep DXMT unified-memory reclamation (ring, dynamic, staging, and map-load ResourceInitializer pools), E-core background shader compilation, zero-holdoff GCMouse input, Pass 4 TBDR pass merging, and GameMode.app."),
    ]
}
