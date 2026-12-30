// Offline release notes, also available from Help.
enum WhatsNew {
    static let version="1.7.5"
    static let announcement="Heads up: MacVolvo v2 is transitioning to Mast. Also, if our Apple Developer account expires in February, future packages won't be Apple-signed and updates will continue to ship directly on GitHub Releases."
    static let items:[(symbol:String, title:String, detail:String)]=[
        ("arrow.triangle.2.circlepath.circle","Roadmap: Transitioning to Mast for v2 & February signing notice",
         "We are transitioning MacVolvo's runtime to Mast for v2. If our Apple Developer account expires in February, we won't be able to Developer ID–sign or notarize packages afterward; updates will continue to ship on GitHub Releases."),
        ("speedometer","Source 2 D3D11 deferred-context & state-reset optimizations",
         "Brings bound-slot MarkDynamicBufferDirty, zero-Rc Map/Unmap/UpdateSubresource1 fast paths, and an O(1)-clear GenerationPtrMap to MTLD3D11DeferredContext, plus O(bound) bitmask clearState() and D3D11ContextState::reset() so command-list teardown stops wiping ~96 KB of empty slots."),
        ("cpu","SRWLOCK shared PSO cache & per-encoder Metal useResources coalescing",
         "Upgrades PipelineCache locks to native Win32 SRWLOCK-backed dxmt::shared_mutex for concurrent deferred-context L2 PSO hits without condition-variable stalls, deduplicates dummy_cbuffer_ residency per encoder, and coalesces Metal useResources calls across intervening buffer binds in winemetal.so."),
        ("bolt.shield.fill","Includes all v1.7.4–v1.7 fixes",
         "Includes v1.7.4's CS2 top menu bar click fix, v1.7.3's Deadlock in-game menu alignment fix, Steam 0x3008 loopback PID fix, Deadlock black-screen fix, late-game 5–8 s freeze and 512k+ IOGPU fault fixes, 8/16 GB unified-memory overhaul (-63% DXMT buffer overhead), Deadlock 6v6 audio fix, Steam Overlay fix, and clean Cmd+Q shutdown."),
    ]
}
