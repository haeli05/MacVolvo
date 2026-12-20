// Offline release notes, also available from Help.
enum WhatsNew {
    static let version="1.7.1"
    static let announcement="We have been banned on r/macgaming! Crossover mods hates us for giving this away for free while their $100/y bloatware can't shoot without lag. Share with your friends"
    static let items:[(symbol:String, title:String, detail:String)]=[
        ("memorychip.fill","8 GB & 16 GB RAM overhaul (-63% buffer overhead)",
         "Fixes post-v1.3 memory bloat so CS2 runs cleanly on 8 GB and 16 GB Macs: gives 8 GB Macs a safe 2.5 GB VRAM budget (down from 6 GB), restores 16–64 KB per-buffer rename slabs (down from 256 KB), drains idle dynamic/staging pools, trims map-load upload blocks in 4 frames, compresses DynamicTextures, and caps Steam webhelper memory."),
        ("waveform.badge.checkmark","Deadlock 6v6 teamfight audio crackling fix",
         "Aligns CoreAudio's shared WASAPI engine period with SDL3's native 1024-frame mix buffer (eliminating 480-vs-512 frame underruns), enables real MMCSS Pro Audio Mach real-time thread scheduling via avrt.dll and wineserver, and runs lock-free CoreAudio DSP with 128-frame crossfades."),
        ("power.circle.fill","Clean Wine & Steam shutdown on Quit",
         "Quitting MacVolvo (Cmd+Q or menu Quit) now cleanly stops background Wine, Steam, and wineserver processes before exiting so nothing lingers in the Dock or Activity Monitor, while retaining v1.6's Fraunces redesign, flat icon, and APFS free-space fix."),
        ("checkmark.shield.fill","Steam Overlay crash fix (build 1797451042+)",
         "Implements ID3D11DeviceContext1::SwapDeviceContextState in DXMT so Deadlock and CS2 boot cleanly under Steam Client build 1797451042+ instead of aborting on frame 1 when Steam's overlay swaps device context state."),
        ("bolt.shield.fill","Late-game Deadlock freeze & GPU fault fix",
         "Eliminates 2–8 s fullscreen click-drag freezes in winemac.drv, disables buggy macOS 27 MTLResidencySet commits (cutting 512k+ IOGPU kernel faults/match to 0), raises the Metal shader archive cap to 256 MB, and restores normal-priority shader compilation on >8-core, >12 GB Macs."),
    ]
}
