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
  - Attaches a queue-level `MTLResidencySet` (`DXMT_RESIDENCY_SET=0` disables)
    with generation-tagged queue registration and batched chunk-boundary
    `removeAllocations`/`addAllocations`/`commit` so untracked buffers, buffer
    views, and read-only texture views skip per-encoder `useResource` calls;
    compiles `x86_64` PE and Unix targets with `-march=x86-64-v3` (`AVX2`/`BMI1`
    `tzcnt`/`FMA`) and 16 KB `DXMT_PAGE_SIZE=16384` alignment; captures raw
    `BufferAllocation *` in `MapDynamicBuffer` suballocations; recycles
    `TimestampQuery` instances in place; replaces `ResourceTelemetry::get()`
    static-init guards on the disabled fast path with a relaxed `int8_t` load;
    caches per-`CAMetalLayer` `NSScreen`/EDR properties across screen-config
    epochs with `@autoreleasepool` guards in `_WMTQueryDisplaySettingForLayer`
    (`DXMT_UNCACHED_DISPLAY_QUERY=1` disables); skips redundant `IsIconic`
    queries on flip-model swapchains in `MTLD3D11SwapChain::Present1`; collapses
    6 per-frame `Presenter::encodeCommands` `UNIX_CALL`s into 1 via
    `MetalLayer_nextDrawableWithTextureAndSize`; replaces per-ALU-opcode
    `std::make_unique<FastMathFlagGuard>` heap allocations in `airconv`
    `Converter::UseFastMath` with stack RAII `ScopedFastMath`; caches managed
    shader reflection/argument pointers and input-layout slot masks directly in
    `D3D11ContextState` (eliminating 6–10 Rosetta indirect COM vtable jumps per
    draw); deduplicates and downgrades same-`MTLBuffer` rebinds to
    `set*BufferOffset:atIndex:` plus direct `IMP` dispatch for `setViewport:`,
    `setScissorRect:`, `setCullMode:`, `setFrontFacingWinding:`, `setDepthBias:`,
    and `setFragmentTexture:` in `winemetal.so`; and uses `__builtin_ctz`
    vertex-buffer bitscans and branchless `AVX2`-friendly `FenceSet` reductions.
- Adds Pass 4 CPU/encoder optimizations: `__builtin_popcount` in `util_bit.hpp`,
  `dirty_mask()`/`any_hazard()` in `dxmt_binding_set.hpp` (skipping already-dirty
  slots in `MarkDynamicBufferDirty` and empty hazard scans in `ResolveSRVHazard`/
  `ResolveIAHazard`), zero-`QueryInterface` `static_cast` fast paths across
  `IASetInputLayout`/`OMSetBlendState`/`OMSetDepthStencilState`/`RSSetState`/
  `SetShader`, cached `RTVFormats`/`DSVFormat`/`SOLayout` in `D3D11ContextState`
  for `InitializeGraphicsPipelineDesc`, cached `altViewId` in
  `ArgumentEncodingContext`, cross-`allocated_argbuf` render-pass merging in
  `checkEncoderRelation`/`isEncoderSignatureMatched` (`DXMT_CROSS_ARGBUF_MERGE=0`
  disables), and direct `IMP` dispatch for `dispatchThreads:`,
  `setTexture:atIndex:`, `drawPrimitives:indirectBuffer:`,
  `drawIndexedPrimitives:...indirectBuffer:`, and
  `setBlendColorRed:green:blue:alpha:` in `winemetal_unix.c`.
- Adds v1.5 CS2 M5 & 16 GB input-latency, unified-memory reclamation, VRAM
  budget, and E-core shader-compiler optimizations:
  - Signals waitable-swapchain `present_semaphore_` from
    `CommandQueue::WaitForFinishThread()` on actual Metal GPU completion via
    `CommandChunk::signal_present_semaphore_`, adds `dxgi.maxFrameLatency` clamping
    and `semaphore_debt_` tracking in `SetMaximumFrameLatency`/`Present1`, and
    removes `frame_latency_fence_` / `SyncFrame` stalling inside `Present1` while
    holding `device_->mutex`.
  - Replaces `RingBumpState`'s FIFO queue in `dxmt_ring_bump_allocator.hpp` with
    a `std::deque` using backward MRU reuse, `kStagingBlockLifetime = 120`, and
    eager reclamation of coherent ad-hoc staging blocks.
  - Caps default unified-memory `QueryVideoMemoryInfo` budgets in
    `dxgi_adapter.cpp` to `(recommendedMaxWorkingSetSize() * 2) / 3` when
    `customVideoMemory` is unset, and adds `d3d11.shaderCompilerBackgroundPriority`
    (`THREAD_PRIORITY_BELOW_NORMAL`) in `d3d11_pipeline_cache.cpp`.
  - Adds cross-game Sweep-2 unified-memory optimizations for CS2 and Deadlock:
    switches `DynamicBuffer` and `DynamicLinearTexture` in `dxmt_dynamic.hpp`/`.cpp`
    and `StagingResource` in `dxmt_staging.hpp`/`.cpp` from FIFO queues to
    `std::deque` with backward MRU reuse, idle burst eviction after 120 frames,
    and null-slot reclamation in `StagingResource::buffer_pool`; bounds
    `CachedSM50Shader::prepared_bitcode_` in `d3d11_pipeline_cache.cpp` to 4
    per-shader entries and `kMaxGlobalPreparedBitcode = 512` globally; skips
    1 Hz summary dictionary allocations in `pipeline_cache.c` via
    `if (!_logPath) return;` when detail logging is off; configures
    RAM-tiered `dxgi.customVideoMemory` budgets (`2560` / `4096` / `5120` /
    `7168` / `10240` MB for 8 GB, 12 GB, 16 GB, 18 GB, and 24 GB Apple Silicon
    Macs) plus `DXMT_PIPELINE_CACHE_STATE_LIMIT` (`512` / `1024` / `2048`),
    right-sizes per-buffer rename slabs (`16` / `32` / `64` KB capped at `64`
    slots per buffer instead of `256` KB, skipping `DynamicBuffer` on
    `D3D11_USAGE_IMMUTABLE` buffers), drains idle `DynamicBuffer` /
    `DynamicLinearTexture` / `StagingResource` spare pools completely after `30`
    coherent chunks, makes `DynamicTexture` upload buffers lazy while keeping
    initial data `GpuPrivate` for Apple Silicon lossless texture compression,
    reduces `RingBumpState` staging blocks from `32` MB to `8` MB with rapid
    post-burst trimming (`trim_coherent` in `ResourceInitializer` after `4` idle
    ticks), and keeps DXMT's `EncodingThread`, `WaitForFinishThread`, and
    `task_scheduler` fallback at `THREAD_PRIORITY_HIGHEST`
    (`QOS_CLASS_USER_INTERACTIVE`) so compute-bound Metal encoding never
    competes with `THREAD_PRIORITY_TIME_CRITICAL` audio mixer threads in XNU's
    Mach real-time band.

`dxmt-swap-device-context-state.patch` implements `ID3D11DeviceContext1::SwapDeviceContextState`
and full `ID3D11Device1::CreateDeviceContextState` validation so Steam Client `1797451042+`
(`gameoverlayrenderer64.dll`) no longer hits `UNIMPLEMENTED("SwapDeviceContextState")` -> `abort()`
on frame 1 in Deadlock and CS2:
- Fixes `BindingSet` move constructor and move assignment (including self-move guard) to clear
  the moved-from `bound`/`dirty`/`hazard` bitsets so moved state objects do not retain stale slots.
- Clears `ArgumentEncodingContext::so_` in `clearState()`, restores stream-output targets and
  predication compatibility flags in `RestoreEncodingContextState()`, and adds safe default member
  initializers to `D3D11ContextState` stage structs plus storage inside `MTLD3D11DeviceContextState`.
- Validates `pFeatureLevels`, `FeatureLevels`, and `EmulatedInterface` (`ID3D10Device`/`ID3D10Device1`/
  `ID3D11Device`/`ID3D11Device1`) in `CreateDeviceContextState` and selects the first supported
  feature level `<= GetFeatureLevel()`.
- Implements `SwapDeviceContextState` on `MTLD3D11ImmediateContext` (device-ownership check, lazy
  initial state allocation, self-swap fast path, and `ResetEncodingContextState()` / state swap /
  `RestoreEncodingContextState()`) and logs a one-time warning no-op on `MTLD3D11DeferredContext`.

`dxmt-residency-and-freeze-fixes.patch` eliminates macOS IOGPU residency-set kernel faults,
late-game pool thrashing, nil-drawable hazards, and shader archive exhaustion:
- Makes queue-level `MTLResidencySet` opt-in (`DXMT_RESIDENCY_SET=1`) in `dxmt_command_queue.cpp`
  so macOS 27's `IOGPUCommandDescriptor::prepare` no longer faults on concurrent residency-set
  commits (`0` faults via per-encoder `useResource` vs. `512k+` faults per match).
- Relaxes `DynamicBuffer`, `DynamicLinearTexture`, and `StagingResource` idle pool eviction from
  `30` to `180` coherent chunks (`dxmt_dynamic.cpp`, `dxmt_staging.cpp`) and relaxes
  `RingBumpState` burst/lifetime trimming (`burst_excess` `4 -> 32`, `kStagingBlockLifetime`
  `24 -> 64`, `kStagingIdleReleaseLifetime` `90 -> 180` in `dxmt_ring_bump_allocator.hpp`) while
  preserving `8 MB` staging blocks for low-RAM Macs.
- Guards `Presenter::encodeCommands` and `ArgumentEncodingContext::flushCommands` against `nil`
  `nextDrawable` / null drawable textures (bridging `fence_wait` -> `fence_update` through a
  lightweight blit pass when needed so GPU fences never deadlock), and adds rate-limited `WARN`
  diagnostics when `nextDrawable` stalls `>= 250 ms` or `waitUntilCompleted` stalls `>= 1000 ms`.
- Raises `DXMTPipelineCache` `ArchiveByteLimit` from `128 MB` to `256 MB` and `DiskByteLimit` from
  `512 MB` to `768 MB` in `src/winemetal/unix/pipeline_cache.c` so large late-game shader sets
  continue archiving instead of hitting the `128 MB` cap.

`dxmt-winemetal-main-thread-order.patch` fixes main-thread ordering races between DXMT canvas
configuration/fullscreen transitions and `winemac.drv` view/window operations:
- Captures `macdrv_functions->on_main_thread` in `dxmt_resolve_macdrv_symbols()` inside
  `src/winemetal/unix/winemetal_unix.c` and routes `execute_on_main()` through it (falling back
  to `dispatch_sync(dispatch_get_main_queue(), block)` if unavailable) so DXMT blocks execute in
  strict FIFO order behind `OnMainThreadAsync` (`macdrv_set_view_superview`, `macdrv_set_view_frame`,
  `macdrv_set_view_hidden`, `macdrv_order_cocoa_window`).

`dxmt-source2-deferred-and-residency-opt.patch` eliminates Source 2 (`deadlock.exe` + `cs2.exe`)
deferred-context, command-list state-reset, L2 PSO lock, and per-encoder residency bottlenecks:
- **Deferred-context hot-path parity & zero-alloc dynamic maps** (`d3d11_context_impl.cpp`,
  `d3d11_context_imm.cpp`, `d3d11_context_def.cpp`): lifts `MarkDynamicBufferDirty` (`DXMT_FAST_MAP_DIRTY=0`
  disables) into `MTLD3D11DeviceContextImplBase` so `MTLD3D11DeferredContext::Map(WRITE_DISCARD)`
  no longer dirties all 84 CB and 768 SRV slots; uses non-owning `GetDynamicBufferPtr` and raw
  `DynamicBuffer *` in `MapDynamicBuffer` with a trivially destructible suballocation lambda;
  adds a lock-free `Unmap` early return and `UpdateSubresource`/`UpdateSubresource1` fast paths;
  and replaces `std::unordered_map` in `DeferredContextInternalState` with an open-addressed
  generation-stamped `GenerationPtrMap` for O(1) zero-heap-churn `FinishCommandList` clears.
- **O(bound) bitmask command-list & D3D11 context state reset** (`dxmt_context.hpp`,
  `dxmt_context.cpp`, `dxmt_binding_set.hpp`, `d3d11_context_state.hpp`, `d3d11_context_impl.cpp`):
  tracks bound slot bitmasks in `ArgumentEncodingContext` so `clearState()` (`DXMT_FAST_CLEAR_STATE=0`
  disables) clears only bound slots instead of zeroing ~96 KB of arrays, and adds `BindingSet::reset()`
  + `D3D11ContextState::reset()` (`DXMT_FAST_STATE_RESET=0` disables) for `ResetD3D11ContextState()`.
- **Shared-lock concurrent L2 PSO cache lookups** (`d3d11_pipeline_cache.cpp`): upgrades
  `PipelineCache::mutex_shares`, `mutex_`, `mutex_gs_`, `mutex_ts_`, and `mutex_cs_` to native
  Win32 `SRWLOCK`-backed `dxmt::shared_mutex` (avoiding `libc++` `std::shared_mutex`'s mutex +
  condition-variable contention) with shared-lock hit paths and double-checked unique-lock miss
  paths so parallel deferred-context worker threads no longer serialize on L2 PSO cache hits.
- **Per-encoder `dummy_cbuffer_` dedup & `winemetal_unix.c` cross-command `useResources` coalescing**
  (`dxmt_context.hpp`, `dxmt_context.cpp`, `winemetal_unix.c`): tracks `dummy_cbuffer_residency_`
  per encoder in `encodeConstantBuffers()`, and adds a 256-entry direct-mapped residency filter plus
  64-entry `(usage, stages)` coalescing buckets in `encode_render_commands` and
  `encode_compute_commands` (`DXMT_COALESCE_USERESOURCE=0` disables), flushing strictly before every
  draw/dispatch/tile-dispatch/barrier/fence/ICB/`EndEncoding` and on command-chunk exit.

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
to a saved key (off unless set). Also fixes `WINEMSYNC` `server/msync.c`
`tid_node` pool leaks (`i > 0` `unregister_wait` off-by-one, duplicate `tid`
registration guard, `destroy_all_internal` `tid_map` cleanup), raises
`MAX_POOL_NODES` to `0x100000` with demand-paged `calloc` bump allocation and
rate-limited exhaustion logging, and raises
the msync Mach port queue limit from `50` to `MACH_PORT_QLIMIT_MAX` (`1024`). Also elevates macOS `THREAD_PRIORITY_ABOVE_NORMAL` threads in `server/thread.c` to
`THROUGHPUT_QOS_TIER_0` / `LATENCY_QOS_TIER_0` (`WINE_LEGACY_ABOVE_NORMAL_QOS=1`
opts out), and grants `THREAD_PRIORITY_TIME_CRITICAL` (`effective_priority == 15`)
audio mixer threads a bounded periodic Mach `THREAD_TIME_CONSTRAINT_POLICY`
(`5 ms` compute / `10 ms` deadline per `20 ms` period, preemptible;
`WINE_NO_RT_TIME_CRITICAL=1` opts out).

`wine-ntdll-syscall-log.patch`: a DLL's Unix library is loaded without holding
Wine's virtual-memory lock, which removes the 150–400 ms freezes that hit during
matches. Also fixes `dlls/ntdll/unix/msync.c` `msync_wait_multiple` contention
bailout leaks (early `check_shm_contention` fast return before Mach IPC,
`server_remove_wait` on spin-loop contention so `alert_obj->multiple_waiters`
and server `tid_node`s never leak, and `server_register_wait` failure rollback),
and upgrades `dlls/ntdll/unix/sync.c` `NtAlertThreadByThreadId` /
`NtWaitForAlertByThreadId` (`USE_FUTEX`) to a 3-state futex (`0 = idle`,
`2 = parked`, `1 = alerted`, `WINE_2STATE_TID_ALERT=1` opts out) so unparked
`WaitOnAddress` / `SRWLock` / `atomic_wait` alerts resolve in user space with
zero kernel wake syscalls, fast-paths Rosetta's `1:1` `mach_timebase_info` in
`monotonic_counter()` (`NtQueryPerformanceCounter`) without a 64-bit `DIV`
(with `__int128` overflow protection otherwise), skips `getsockopt(SO_TYPE)`
in `dlls/ntdll/unix/socket.c` `try_send` when `async->addr == NULL`, and adds
`use_fast_delay_exec()` in `dlls/ntdll/unix/sync.c` (`NtDelayExecution` routes
zero timeouts directly to `NtYieldExecution()` and relative timeouts through
the XNU `mach_wait_until` fast path on macOS with `nanosleep()` fallback
without `NtQuerySystemTime` + `select()`, `WINE_LEGACY_DELAY_EXEC=1` opts out).
From 1.1, the programs named in `WINE_GAME_MODE` (Recall sets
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
- wraps 2,000 Hz `raw_flush` dispatches in `@autoreleasepool`, replaces
  per-event `indexesOfObjectsPassingTest:` `NSIndexSet` heap allocations in
  `WineEventQueue` with an in-place reverse scan, coalesces notification
  pipe `write`/`read` syscalls via `pipe_signaled` + `os_unfair_lock`, and
  sets default `raw_interval = 0` in `cocoa_app.m` for immediate `GCMouse`
  delivery without dispatch-timer holdoff;
- with Korean account support on (`WINEMAC_SCREEN_READBACK=1`, set by the app),
  reading the screen back (BitBlt or StretchBlt from the screen) gives a black
  image instead of failing, so the anti-cheat in the Korean build of Overwatch
  no longer crashes the game when it takes a screenshot. No pixels are read;
  without the variable the call fails as before.
`WINEMAC_INPUT_STATS` writes an input report (off unless set).

`wine-winemac-fullscreen-drag.patch` applies to `dlls/winemac.drv` right after
`wine-winemac-activation.patch` and eliminates 1.7–8.05 s fullscreen mouse-drag freezes:
- Returns `NO` from `allowsMovingWithMaximized:` and overrides `performWindowDragWithEvent:` on
  `WineWindow` when fullscreen, transitioning fullscreen, or running an active v1 fixed canvas.
- Explicitly sets `movable = NO` and `movableByWindowBackground = NO` in `macdrv_v1_canvas_layout`
  and on fullscreen entry in `macdrv_v1_canvas_transition`, restoring via `adjustFeaturesForState`
  on exit/restore.
- Consumes mouse button and drag events on already-active, already-key fullscreen `WineWindow`s
  inside `WineApplicationController -handleEvent:` so AppKit's `[NSWindow sendEvent:]` never invokes
  `PackagesDragWindowRelativeToMouse` during left-clicks or combat sprays, and guards the
  `NSWindowWillStartDraggingNotification` observer against fullscreen/immovable windows.

`wine-winemac-black-screen-fix.patch` applies to `dlls/winemac.drv` right after
`wine-winemac-fullscreen-drag.patch` and fixes Deadlock / Source 2 launching with a black screen
while audio plays on Retina MacBooks (e.g. `1920×1200 @ 120 Hz` matching Apple's low-res `1x` mode
and colliding with DXMT's native macOS fullscreen Space):
- Adds `WINEMAC_NO_DISPLAY_MODE_SWITCH` (`"1"`, `"0"`, or `;`/`,`-separated exe list) in
  `macdrv_main.c` and lock-free atomic `macdrv_v1_any_canvas_active_or_requested()` in `cocoa_v1.m`
  (maintained on state changes, `windowWillClose:`, and `OWCanvas -dealloc`).
- Refuses non-original physical mode switches in `display.c` (`macdrv_ChangeDisplaySettings`) when
  `no_display_mode_switch`, a v1 canvas is active/requested, or Retina would drop to a low-res `1x`
  mode (`WINEMAC_ALLOW_LOWRES_MODE_SWITCH=1` opts out), while keeping original desktop mode restores
  allowed, and synchronously calls `check_retina_status()` after successful mode calls.
- Adds `-releaseDisplaysForNativeFullScreen` in `cocoa_app.m` (called by `cocoa_v1.m:requestTransition`
  before `[window toggleFullScreen:nil]`), skips realizing `latentDisplayModes` in
  `applicationDidBecomeActive:` when a v1 canvas is active/requested, and excludes native-fullscreen
  and v1-canvas windows from `updateFullscreenWindows`.
- Fixes `WineWindow` in `cocoa_window.m`: keeps native-fullscreen / v1-canvas windows at
  `NSNormalWindowLevel` in `minimumLevelForActive:`, clears `fullscreen` in `updateFullscreen` /
  `windowWillEnterFullScreen:` / `windowDidEnterFullScreen:`, guards `setRetinaMode:` on active
  canvas / native fullscreen windows (scaling `nonFullscreenFrame` and re-running
  `macdrv_v1_canvas_layout` instead of clobbering the live frame), blocks `setMask:` black
  letterbox overlays while a canvas is active/requested, clears `_metalView` via `clearMetalView:`
  in `macdrv_view_release_metal_view`, and ensures `macdrv_v1_canvas_layout` / `updateLayers`
  unhide client/Metal views, fit Metal view frames to `client.bounds`, and restore opacity via
  `windowDidDrawContent`.
- Anchors `OWCanvas.logicalOrigin` to the monitor origin on notched MacBooks (`cocoa_v1.m`) and
  aligns active v1 canvas frames in `window.c` (`macdrv_window_frame_changed`, `macdrv_ShowWindow`)
  using `window_rect_from_client` (with `data->rects.client` passed to `restoreCanvasFrame:`) so
  `SDL_app` windows keeping `WS_CAPTION` + custom `WM_NCCALCSIZE` map `ClientToScreen(0, 0)` to
  `(0, 0)` across all resolutions and DPI scales.
- Prevents `macdrv_GetWindowStyleMasks` (`window.c`) from subtracting `WS_CAPTION` /
  `WS_THICKFRAME` decoration insets off `win->visible_rect` when a v1 fullscreen canvas is active
  (lock-free `macdrv_cocoa_window_canvas_active` on `WineWindow`) or when custom `WM_NCCALCSIZE`
  already placed `rects.client` over the caption/border (`update_custom_client_frame`), refreshes
  `visible_rect` via `SWP_FRAMECHANGED` on canvas transitions, and guards top-level
  `macdrv_set_view_frame` while a canvas is active so CS2's top menu bar (`y = 0..53`) remains
  clickable without disturbing normal decorated windows.

`wine-nsiproxy-iflist-cache.patch`: caches macOS `sysctl(NET_RT_IFLIST, 0)` and
`if_list` refreshes for 1 second (`WINE_UNCACHED_IFINFO=1` opts out) in
`nsiproxy.sys` so periodic `GetAdaptersAddresses` / `GetIfTable2` polls populate
`oper_status`, `mtu`, link speed, and traffic counters from one routing snapshot
instead of opening sockets and running ~150 `ioctl`/`sysctl` calls per poll.

`wine-tcp-table-fixes.patch`: fixes Steam startup error `0x3008` (`CWebUITransport::BVerifyConnection`
loopback PID verification via `GetExtendedTcpTable(AF_INET, TCP_TABLE_OWNER_PID_CONNECTIONS)`)
across `server/sock.c` and `dlls/nsiproxy.sys/{tcp,udp}.c`:
- Adds `refresh_sock_addr()` in `server/sock.c` to refresh live `getsockname()`/`getpeername()`
  (preserving `magic_loopback_addr` while updating ephemeral ports), fixes the unchecked
  `getsockname()` in `IOCTL_AFD_WINE_CONNECT`, refreshes addresses on `SOCK_CONNECTING ->
  SOCK_CONNECTED` in `sock_poll_event()` and in `IOCTL_AFD_GETSOCKNAME`, and resets `unix_len`
  before `getpeername()` in `accept_socket()`/`accept_into_socket()`.
- Returns `MIB_TCP_STATE_CLOSED` for `fd < 0` in `get_tcp_socket_state()`, rewrites
  `enum_tcp_connections()` / `DECL_HANDLER(get_tcp_connections)` to a single-pass dynamic
  buffer (eliminating two-pass `assert( info->count )` crashes and stale slots), refreshes
  active TCP endpoints before reporting, and maps dual-stack IPv4-mapped IPv6 addresses
  (`::ffff:x.x.x.x`) to `WS_AF_INET` entries matching Windows `GetExtendedTcpTable(AF_INET)`.
- Guards `!cur->ifa_addr` in `dlls/nsiproxy.sys/tcp.c` `get_ipv6_addr_scope_table()` (macOS
  VPN/utun interfaces), checks non-zero `ret` after `SERVER_END_REQ`, lazily loads IPv6 scope
  tables only when IPv6 entries are present, and frees `addr_scopes` in both `tcp.c` and `udp.c`.

`wine-coreaudio-underrun.patch`: fixes WASAPI / SDL3 / CoreAudio underruns and
teamfight crackling across `winecoreaudio.drv` and `avrt.dll`:
- queries the output device's real `kAudioDevicePropertyBufferFrameSize` and
  `kAudioDevicePropertyNominalSampleRate` in `unix_get_device_period` so
  `IAudioClient3::GetSharedModeEnginePeriod` advertises `>= 2×` the CoreAudio
  hardware quantum (`1024` frames / `21.33 ms` at `48 kHz`, `2048` at `96 kHz`)
  instead of clamping `SDL3.dll`'s `WASAPI_WaitDevice` cushion down to `480`
  frames (`< 512`-frame CoreAudio pull);
- replaces the periodic timer sleep in `winecoreaudio.drv` with an event-driven
  `dispatch_semaphore_t` woken directly from CoreAudio's real-time render
  (`ca_render_cb`) and capture (`ca_capture_cb`) callbacks via atomic
  `wake_pending`, places `unix_timer_loop` in Mach `THREAD_TIME_CONSTRAINT_POLICY`,
  and chains immediate double-buffer refills in `unix_release_render_buffer`
  whenever `held_frames <= period_frames`;
- scales shared output ring buffers to `6×` the period/hardware quantum,
  pre-allocates `tmp_buffer` in `unix_create_stream` (eliminating
  `NtAllocateVirtualMemory` syscalls under `stream->lock`), and moves all float
  limiting, silence fills, and `128`-frame (`2.67 ms`) continuous crossfade
  underrun recovery outside `os_unfair_lock` in `ca_render_cb`;
- implements real Windows MMCSS thread priority elevation and restoration in
  `dlls/avrt/main.c` (`AvSetMmThreadCharacteristics*`, `AvSetMmThreadPriority`,
  `AvRevertMmThreadCharacteristics`), promoting `"Pro Audio"` / `"Audio"` mixer
  threads to `THREAD_PRIORITY_TIME_CRITICAL` and `"Games"` to
  `THREAD_PRIORITY_HIGHEST`;
- allocates capture `cap_buffer`/`wrap_buffer` before `AudioOutputUnitStart`,
  sizes `cap_bufsize_frames >= max(1024, resamp_period) * 6`, lowers
  `capture_resample` threshold to `1×` period when sample rates match, fixes
  capture ring overflow wraparound and `lcl_offs_frames` modulo, adds a
  transparent `IEEE_FLOAT` soft-knee peak limiter (bit-exact below `0.95`,
  asymptote `±1.0`, opt-out via `WINECOREAUDIO_NO_LIMITER=1`), and configures
  `kAudioUnitSampleRateConverterComplexity_Normal` and medium render/SRC quality
  (`WINECOREAUDIO_HQ_SRC=1` opts out; `WINECOREAUDIO_LEGACY_TIMING=1` restores
  upstream timing).

Menus, Battle.net and every other program keep the standard behavior.

Apply each patch once, in this order, first using `git apply --check`.
Do not combine them with historical candidate patch variants.
See [build status](../docs/BUILDING.md) and
[third-party notices](../THIRD_PARTY_NOTICES.md).
