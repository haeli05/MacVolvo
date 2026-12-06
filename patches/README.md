# Integration patches

## DXMT

These apply to commit `c5dc3a0dfe9108e667da43de871324bd298c9c02` of
[NerRobDog/dxmt](https://github.com/NerRobDog/dxmt), in this order.

`dxmt-v1-private.patch` is the complete DXMT integration patch: the fullscreen
canvas, presentation and shader/pipeline caching tuned for Overwatch.

`dxmt-v1-performance.patch` is the 1.0 performance work:
- Render targets that Overwatch marks as writable by compute shaders but never
  uses that way keep Apple's lossless compression; the first real use moves the
  texture to a writable copy. Each frame takes about a fifth less GPU time.
- CPU and GPU waits wake exactly when the work is done instead of polling.
- Frame pacing: after the frame-latency wait, the game thread sleeps for most
  of the time the GPU still needs, so the next frame samples input later at
  the same GPU load. It is on only when the renderer profile enables it
  (`dxgi.presentPacing`; the app's profile uses mode 3 with a 1 ms margin).
- Shader variants are prepared when the game creates its shaders
  (`DXMT_PREPARE_SHADERS=1`), and variants that translate to the same code share
  one cache entry.
- Developer diagnostics that stay off unless their environment variable is set:
  a frame log, a call recorder for off-screen replay, and replay tools.

`dxmt-portable-metal.patch` makes both Metal build steps run through
`scripts/portable_metal.py`, which keeps the build machine's paths out of the
compiled shaders.

`dxmt-metalfx-upscaling.patch` is MetalFX upscaling (1.3): with Recall's
MetalFX upscaling setting on, Overwatch offers NVIDIA DLSS, which runs on
Apple's MetalFX temporal upscaler.
- The adapter and NVAPI report one NVIDIA GeForce RTX 4090, so the game offers
  DLSS. This happens only when `DXMT_ENABLE_NVEXT=1`; the stand-ins refuse to
  load otherwise.
- DXMT's DLSS stand-in (`nvngx.dll`) gains Direct3D 12 entry points that report
  "not supported" and NVIDIA's own failure codes. A `d3d12.dll` stand-in answers
  the setup questions of NVIDIA Streamline (shipped with the game), which builds
  a Direct3D 12 helper even in Direct3D 11 games; it creates nothing and refuses
  feature level 12_2, so the game stays on Direct3D 11.
- The DLSS output is made shader-writable before MetalFX writes it (see the
  compression change in `dxmt-v1-performance.patch`).
- Jittered motion vectors, which MetalFX cannot cancel, lose the change in
  jitter since the last frame in a small compute pass, as AMD FSR 2 does.
- The DLSS mode the player chooses is the lowest render size the stand-in
  offers.
- Optional sharpening after MetalFX (`d3d11.metalfxSharpness`, 0 to 1), with
  the method of AMD FidelityFX RCAS on tone-mapped values.
- Both compute passes are compiled by macOS at run time, so DXMT's precompiled
  shaders are unchanged.

`build_portable_dxmt.py` signs the built `nvngx.dll` (Authenticode, SHA-256)
with `scripts/sign_pe.py`: NVIDIA's loader, part of the game, loads only a
signed core DLL.

`dxmt-default-cb-suballoc.patch` implements upstream DXMT issue #204: for
non-output `D3D11_USAGE_DEFAULT` constant buffers, the `DynamicBuffer` rename
allocator clears `GpuManaged` and enables `SuballocateFromOnePage` (plus
`CpuWriteCombined` when untraced), so repeated `UpdateSubresource` calls carve
slices from a shared page via direct `memcpy` instead of allocating a new
`GpuManaged` Metal buffer per rename. Set `DXMT_DEFAULT_CB_SUBALLOC=0` to
disable for A/B comparisons.

`dxmt-cs2-combat-optimizations.patch` addresses CS2 gunfight lag spikes:
- Frame-pacing mode 3 (`PacingFromSlack`) immediately drops artificial sleep and
  flushes stale corridor slack when a frame arrives after the GPU fence
  (`slack < 0`), preventing 9 consecutive frames of up to 8 ms forced sleep when
  CPU time spikes in a gunfight, and bounds recovery ramp to +0.5 ms/frame
  (`DXMT_PACING_FAST_BACKOFF=0` disables).
- Defers `ir_release_if_idle()` until after `Add*Shader` queues `prepare()` tasks
  so DXBC shaders are parsed by `SM50Initialize` once instead of twice; pre-translates
  Compute Shaders (`ShaderVariantDefault`) and single-RT 8-bit UNORM Pixel Shaders
  on `prepare_scheduler_`; hands prepared AIR bitcode directly to foreground
  `get_shader()` in memory (avoiding the 20 ms SQLite WAL commit race and
  reclaiming finished `prepared_` tasks); and bounds per-signature VS×IL fanout
  (`DXMT_CS2_SHADER_OPT=0` disables).
- Raises dynamic buffer suballocation slabs to 16 KB (initial Apple Silicon VM
  page) and 64 KB (`DynamicBuffer` hot renames), giving 4 KB–32 KB constant,
  bone-matrix, particle, and UI buffers multi-slot suballocation instead of
  per-draw `MTLBuffer` allocations (`DXMT_SUBALLOC_SLAB_BYTES` overrides), and
  extends `DEFAULT` rename suballocation to non-output VB/IB/SRV buffers
  (`DXMT_DEFAULT_BUFFER_SUBALLOC=0` disables).
- Raises `DXMTPipelineCache` `StateCapacity` from 256 to 1,024 so larger startup
  prewarm budgets keep CS2's active PSO working set resident and archived.
- Eliminates per-draw CPU and Rosetta 2 overhead in `d3d11_context_impl.cpp`,
  `d3d11_context_imm.cpp`, `d3d11_multithread.hpp`, `dxmt_allocation.hpp`, and
  `winemetal_unix.c`: inlined single-thread lock fast path + thread-local TID
  cache; `tzcnt` bound-slot `MarkDynamicBufferDirty` (`DXMT_FAST_MAP_DIRTY=0`
  disables); zero-`QueryInterface` `RawShader`/`RawInputLayout` and state-object
  redundancy checks; direct-mapped 128-entry graphics / 32-entry compute L1 PSO
  caches (`DXMT_PSO_L1_CACHE=0` disables); adaptive mid-frame chunk splitting
  (`DXMT_AUTO_CHUNK_DRAWS`, default `900`); single-lock dynamic `UpdateSubresource1`
  and lock-free `Unmap` fast paths; inlined `Allocation::incRef`/`decRef` with
  256-entry `RefAddChunk` slabs; bump-allocated encoder argument-buffer sizes;
  `UseResource` batching (up to 64 resources/call), redundant Metal state
  filtering, `dlsym` caching, and skipped unused color attachments in `winemetal.so`.
- Fixes Deadlock / Source 2 swapchain replacement and fullscreen resolution
  changes in `d3d11_swapchain.cpp`: refcounts shared `WineMetalView` handles
  across replacement swapchains, passes swapchain `Width × Height` to
  `ConfigureMetalViewCanvas`, tracks `native_target_width_`/`native_target_height_`
  across `ResizeTarget` -> `ResizeBuffers(0, 0, ...)`, and synchronously updates
  Win32 `GetClientRect` so Panorama UI click targets stay aligned.

`dxmt-unified-memory-and-encoder-perf.patch` eliminates cross-game CPU, upload,
and Wine-to-Metal thunk bottlenecks across Counter-Strike 2 and Deadlock on
Apple Silicon:
- Switches `CommandQueue::staging_allocator`, `ResourceInitializer::gpu_command_heap_allocator`,
  `MTLD3D11CommandList::staging_allocator`, and `Buffer::allocate(GpuManaged)` from
  deprecated `WMTResourceStorageModeManaged` to `WMTResourceStorageModeShared` on
  unified-memory GPUs (cached via `isUnifiedMemoryDevice()`), preserving non-owning
  `[MTLBuffer contents]` in `StagingBufferBlockAllocator::Block::cpu_address` so
  `UpdateSubresource`, `UpdateTexture`, `CreateBuffer(pInitialData)`,
  `ResourceInitializer::initWithData`, and `initDepthStencilWithData` copy directly
  in memory instead of crossing Wine->Unix thunks and calling `didModifyRange:`
  per call, per strided row, or twice per depth-stencil pixel.
- Raises `kResourceInitializerChunks` from `2` to `32` so `upload_queue_` does not
  block inside Metal while holding `ResourceInitializer::mutex_` during multi-chunk
  frames with concurrent texture streaming (eliminating 10–85 ms `initializer_flush`
  and `CreateTexture2D` stalls).
- Collapses per-encoder Wine->Unix thunks in `ArgumentEncodingContext::flushCommands()`
  and `Presenter::encodeCommands()` by chaining `waitForFence`, buffer bindings,
  command body, and `updateFence` into a single `encodeCommands()` call per Render,
  Compute, Blit, Clear, Resolve, and Present encoder (including fixing `r1->cmd_tail`
  when `checkEncoderRelation` merges a non-empty render pass into an empty one),
  and removes the redundant nested `MakeAutoreleasePool()` in `SwitchToRenderEncoder`.
- Packs `is_array` into `TextureViewKey` (`index:27`, `is_array:1`) so
  `Texture::checkViewUseArray` returns lock-free on the common path instead of
  taking `dxmt::shared_mutex` for every texture SRV/UAV of every draw call.
- Caches per-field rasterizer state, blend color, single viewport, and single
  scissor rect in `winemetal_unix.c::_MTLRenderCommandEncoder_encodeCommands`
  (invalidated on `ExecuteCommandsInBuffer`), and skips redundant `status()`/`logs()`
  Unix thunks on successful command buffers in `WaitForFinishThread`.
- Eliminates per-call `Rc` atomic refcount churn in `encodeConstantBuffers`
  (`auto &argbuf = cbuf.buffer;`) and in immediate-context `Map`/`Unmap`/
  `UpdateSubresource1` via non-owning `GetDynamicBufferPtr`, and aligns
  `incRef`/`decRef` memory ordering (`relaxed`/`acq_rel`) on `Buffer`,
  `DynamicBuffer`, `DynamicLinearTexture`, `Texture`, `TextureView`,
  `RenamableTexturePool`, and `StagingResource`.
- Eliminates Apple Silicon TBDR DRAM load/store traffic:
  - Fixes `checkEncoderRelation` clobbering `r1->depth.store_action` and
    `r1->stencil.store_action` when merging two render passes, preserving
    `WMTStoreActionDontCare` already computed on `r1`.
  - Extends `StoreActionDontCare` and `StoreAndMultisampleResolve ->
    MultisampleResolve` downgrades to color attachments before `Clear` AND across
    `Render -> Render` boundaries when the following pass immediately overwrites
    matching color/depth/stencil attachments via full-attachment
    `WMTLoadActionClear` (including clears already absorbed into `r1`).
  - Switches `Texture::allocate(GpuManaged)` to `WMTResourceStorageModeShared`
    for non-depth single-sample textures on unified memory, and allocates
    `DynamicTexture` without `pInitialData` as `GpuPrivate` to enable Apple
    Silicon lossless texture compression.
- Eliminates remaining CPU, Rosetta 2, and Wine-to-Metal encoding overhead:
  - Guards `MTLD3D11SwapChain::UpdateStatistics()` behind `#ifdef DXMT_DEBUG` so
    Release builds stop running 6+ per-frame `std::format` heap allocations into
    no-op `HUDState` stubs.
  - Replaces `CommandList`'s virtual `invoke`/`~CommandBase` dispatch with direct
    function pointers and a separate intrusive destructor list for non-trivial
    lambdas (skipping ~80%+ trivial commands in `reset()`), and constrains
    `~moveonly_list()` with C++20 `requires` so trivial arrays stay trivially
    destructible.
  - Inlines `GenericAccessTracker::accessShared`, `accessSharedPreRaster`, and
    `accessSharedFragment` fast paths in `dxmt_deptrack.hpp` and skips redundant
    `FenceSet::contains()` checks in `FenceLocalityCheck::collectAndSimplifyWaits`.
  - Passes already-resolved `BufferAllocation *` / `TextureView &` directly to
    `makeResident()` in `ArgumentEncodingContext`, combines `encodeConstantBuffers`
    + `encodeShaderResources` into one `EmitST` when both are dirty, removes the
    virtual COM `GetDesc()` in `SetConstantBuffer`, fast-skips clean `dirty_state`
    (and `IsScissorEnabled()`) in `PreDraw`, and emits inline single-viewport and
    single-scissor commands without `AllocateCommandData`.
  - Adds single-thunk full-pass submission (`MTLCommandBuffer_encodeRenderPass`,
    `MTLCommandBuffer_encodeComputePass`, `MTLCommandBuffer_encodeBlitPass`) at
    Unix call indices 149–151 in `winemetal` (cutting remaining per-pass
    Wine->Unix thunks in half across Render, Compute, Blit, Clear, Resolve,
    Present, and MetalFX scaler fence bridges; empty blit passes with no commands
    or fences skip encoder creation altogether), reuses a thread-local
    `MTLRenderPassDescriptor` (clearing all strong attachment/buffer references
    immediately after encoder creation), and caches class-keyed direct Obj-C
    `IMP`s across hot Render and Compute encoder methods (`set*Buffer*`,
    `setPSO`, `setDSSO`, `setStencilReferenceValue:`, `useResource*`, `draw*`,
    `dispatch*`, `waitForFence:`, `updateFence:`, `memoryBarrierWithScope:`,
    `endEncoding`).
  - Batches multi-slot `SetConstantBuffer`, `SetShaderResource`, `SetSamplers`,
    and `SetVertexBuffers` calls into a single `EmitST` (with trivially
    destructible fast paths for null-unbind / offset-only batches), removes
    atomic `Rc` churn in `MarkDynamicBufferDirty` (`SRV->buffer_`), `bindSampler`
    (`Rc &&`), `DynamicBuffer::immediateName()` (`const Rc &`), and `SOSetTargets`
    (dropping an unused `Rc<Buffer>` capture and guarding redundant null unbinds),
    enlarges L1 PSO caches (`128 -> 512` graphics, `32 -> 128` compute), and
    gates unused Release-build `FrameStatistics::compute()` and per-chunk
    `clock::now()` calls behind `#ifdef DXMT_DEBUG` while preserving frame
    pacing and telemetry timers.

## Wine

These apply to the `sources/wine` subtree of the
[CodeWeavers Wine 26.3.0 source archive](https://media.codeweavers.com/pub/crossover/source/crossover-sources-26.3.0.tar.gz),
in this order, with `wine-portable-directory-boolean.patch` and Soju's
`ncrypt-persisted-keys.patch` after the second.

`wine-v1-canvas.patch` preserves the fullscreen and focus integration of the
Mac driver.

`wine-mouselook.patch` adds mouselook with raw mouse input for games listed in
`WINEMAC_MOUSELOOK`; the app lists `Overwatch.exe`. While such a game hides and
confines its cursor:
- the Mac pointer is frozen;
- mouse motion reaches Wine as raw mouse counts from Apple's Game Controller
  framework, at the mouse's full report rate, as on Windows;
- trackpads keep macOS pointer events.

`wine-server-registry-save.patch`: the Wine server writes its periodic registry
save from a forked copy of itself, so the game no longer pauses for about a
tenth of a second every 30 seconds. `WINESERVER_REGISTRY_LOG` names every change
to a saved key (off unless set).

`wine-ntdll-syscall-log.patch`: a DLL's Unix library is loaded without holding
Wine's virtual-memory lock, which removes the 150–400 ms freezes that hit during
matches. From 1.1, the programs named in `WINE_GAME_MODE` (Recall sets
`Overwatch.exe`) start from the engine's game app,
`lib/wine/game-mode/Overwatch.app`: a copy of Wine's loader in a bundle that
declares itself a game, which is what macOS needs to turn Game Mode on.
`scripts/game_mode_app.py` makes it. `WINE_SYSCALL_LOG` and `WINE_IO_ERROR_LOG`
are developer diagnostics (off unless set).

`wine-win32u-display-log.patch`: `WINE_DISPLAY_LOG` records each forced
display-device update with its reason and duration (off unless set).

`wine-winemac-activation.patch` applies to the Mac driver after the two driver
patches above:
- macOS announces the game as active again on every left click; the driver
  re-reads the display list only after the game had actually been inactive, so
  clicks no longer cost a frame;
- the fullscreen letterbox bars stay black, and on a 1x external monitor the
  drawable is capped at the monitor's own pixels;
- when the game moves or resizes its window in fullscreen, the driver answers
  with the fullscreen frame, so the pointer, the communication wheel and menu
  clicks stay lined up with what is drawn;
- the fullscreen canvas takes 720p, 900p, 4:3 (`1280×960`, `1440×1080`,
  `1600×1200`), 1080p, 1440p and 4K in 16:10 and 16:9 (up to 3840 × 2400), and
  each display lists those of them that fit it, so the game can choose them on
  a monitor that lacks the mode; setting the display itself to one still fails,
  and the canvas never changes the display's mode;
- exiting fullscreen restores `contentView` bounds and client frame to the
  current physical window frame instead of a stale pre-fullscreen rect,
  preventing top-left-quarter rendering when switching Fullscreen -> Borderless;
- it also takes any larger resolution that fits inside a display, such as an
  ultrawide or 5K monitor's own size (5120 × 2160, 5120 × 2880), which the game
  offers in its Video settings; the game had drawn those inside a 16:9 frame
  with black bars on all four sides;
- after you switch to another app from the game in fullscreen, the game stays
  minimized and out of fullscreen until you come back to it: on macOS its own
  requests to restore the window or re-enter fullscreen would bring it back to
  the front;
- with Korean account support on (`WINEMAC_SCREEN_READBACK=1`, set by the app),
  reading the screen back (BitBlt or StretchBlt from the screen) gives a black
  image instead of failing, so the anti-cheat in the Korean build of Overwatch
  no longer crashes the game when it takes a screenshot. No pixels are read;
  without the variable the call fails as before.
`WINEMAC_INPUT_STATS` writes an input report (off unless set).

`wine-coreaudio-underrun.patch`: replaces the periodic timer sleep in
`winecoreaudio.drv` with an event-driven `dispatch_semaphore_t` woken directly
from CoreAudio's real-time render (`ca_render_cb`) and capture (`ca_capture_cb`)
callbacks, raises `unix_timer_loop` to `QOS_CLASS_USER_INTERACTIVE` so shader
compiler threads cannot starve audio or voice-chat wakeups during gunfights,
adds low-water catch-up wakeups in `unix_release_render_buffer`
(`held_frames < bufsize_frames / 2` and `(bufsize - held) >= period`) to
eliminate 512-vs-480-frame CoreAudio/WASAPI drift without wakeup storms, scales
shared output/input ring buffers to `4×` the hardware I/O quantum, moves
`silence_buffer` `memset` outside `os_unfair_lock`, allocates capture
`cap_buffer`/`wrap_buffer` before `AudioOutputUnitStart` (fixing a startup
race/divide-by-zero), sizes `cap_bufsize_frames >= max(1024, resamp_period) * 6`
(fixing silent 20 ms WASAPI microphone capture deadlocks), lowers
`capture_resample` threshold to `1×` period when hardware and stream sample
rates match, fixes capture ring overflow wraparound in both `ca_capture_cb` and
`capture_resample` (fixing an upstream missing-modulo bug on `lcl_offs_frames`
that caused `unix_get_capture_buffer` to underflow `chunk_frames` and hand
`SDL3.dll` an out-of-bounds pointer on mic buffer stalls), guards
`capture_resample` against mutating `local_buffer` while `getbuf_last` is
active, adds allocation-failure guards for capture buffers, adds a transparent
`IEEE_FLOAT` soft-knee peak limiter (bit-exact below `0.85`, capped at `±0.95`
for inter-sample peak headroom, opt-out via `WINECOREAUDIO_NO_LIMITER=1`), and
adds 32-frame underrun de-click fade-out/fade-in ramps to prevent low-frequency
bass cracking (`WINECOREAUDIO_LEGACY_TIMING=1` restores upstream).

Menus, Battle.net and every other program keep the standard behavior.

Apply each patch once, in this order, first using `git apply --check`.
Do not combine them with historical candidate patch variants.
See [build status](../docs/BUILDING.md) and
[third-party notices](../THIRD_PARTY_NOTICES.md).
