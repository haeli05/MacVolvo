// Offline release notes, also available from Help.
enum WhatsNew {
    static let version="1.2"
    static let items:[(symbol:String, title:String, detail:String)]=[
        ("bolt.circle.fill","DXMT constant-buffer suballocation (#204)",
         "Suballocates small DEFAULT constant-buffer updates from a shared page via direct memcpy instead of creating a new Metal buffer per rename (opt-out via DXMT_DEFAULT_CB_SUBALLOC=0)."),
        ("speaker.wave.3.fill","48 kHz & 96 kHz audio crackling fix",
         "Sizes shared CoreAudio render buffers to at least 3× the hardware IO buffer and phase-locks Wine's WASAPI timer to CoreAudio's render callback, fixing static on 48 kHz headphones and 96 kHz outputs."),
        ("display.trianglebadge.exclamationmark","Deadlock black-screen fix & 2,000 Hz mouse aim",
         "Fixes remaining winemac display-lock self-deadlocks during fullscreen launch, unlocks raw mouse event posting to avoid SetCursorPos contention, raises raw delivery to 2,000 Hz, and clears stale sub-pixel aim remainders."),
        ("hare.fill","Faster launches & per-game shader caches",
         "51× faster Steam VDF sync, native in-process session checks, skipped redundant Wine registry cold-starts, parallel mmap runtime verification, 250 ms readiness polling, and separate CS2/Deadlock pipeline caches."),
    ]
}
