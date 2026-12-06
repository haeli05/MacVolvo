// Offline release notes, also available from Help.
enum WhatsNew {
    static let version="1.4"
    static let items:[(symbol:String, title:String, detail:String)]=[
        ("bolt.circle.fill","Apple Silicon unified-memory & Metal encoder overhaul",
         "Switches DXMT staging and managed buffers to unified StorageModeShared with direct memcpy, raises upload queue depth to 32 chunks, fuses render/compute/blit submission into single Wine-to-Metal thunks with direct Obj-C IMP and state caching, devirtualizes CommandList dispatch, batches multi-slot D3D11 bindings, enlarges L1 PSO caches (512/128), and eliminates redundant TBDR stores before full clears."),
        ("mic.fill","Deadlock microphone & voice capture fix",
         "Fixes CoreAudio microphone capture and network/audio stability in winecoreaudio.so alongside low-water wakeups, soft-knee peak limiting, and underrun de-click ramps."),
        ("sparkles","Launch intro & Help updates",
         "Adds the launch intro screen with audio playback and smooth fade-in, updates Help & FAQ with other-Steam-games guidance, and updates the MacVolvo license terms."),
        ("display.and.arrow.down","Includes all v1.3.1 Deadlock & CS2 fixes",
         "Keeps Deadlock's uncapped present pacing, 2,048-entry pipeline cache (1,536 prewarm), 256 KB dynamic slabs, replacement-swapchain Metal view fixes, 4:3/720p modes, and reboot-persistent shader caches."),
    ]
}
