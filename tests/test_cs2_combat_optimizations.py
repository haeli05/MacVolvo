"""Verify CS2 gunfight optimizations across DXMT and the MacVolvo native worker."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
PATCH = ROOT / "patches/dxmt-cs2-combat-optimizations.patch"
UNIFIED_PATCH = ROOT / "patches/dxmt-unified-memory-and-encoder-perf.patch"
SWAP_PATCH = ROOT / "patches/dxmt-swap-device-context-state.patch"
RESIDENCY_FREEZE_PATCH = ROOT / "patches/dxmt-residency-and-freeze-fixes.patch"
WINEMAC_DRAG_PATCH = ROOT / "patches/wine-winemac-fullscreen-drag.patch"
WINE_TCP_TABLE_PATCH = ROOT / "patches/wine-tcp-table-fixes.patch"
DXMT_SRC = ROOT / "runtime/source/dxmt"
WINE_SRC = ROOT / "runtime/source/cx26/sources/wine"


class CS2CombatOptimizations(unittest.TestCase):
    def test_patch_present_documented_and_applies(self):
        text = PATCH.read_text()
        for token in (
            "DXMT_PACING_FAST_BACKOFF",
            "DXMT_CS2_SHADER_OPT",
            "DXMT_DEFAULT_BUFFER_SUBALLOC",
            "DXMT_SUBALLOC_SLAB_BYTES",
            "SuballocateFromLargePage",
            "store_prepared_variant",
            "StateCapacity = 2048",
        ):
            self.assertIn(token, text)
        self.assertIn("dxmt-cs2-combat-optimizations.patch", (ROOT / "patches/README.md").read_text())
        self.assertIn("dxmt-cs2-combat-optimizations.patch", (ROOT / "scripts/build_portable_dxmt.py").read_text())
        digest = hashlib.sha256(PATCH.read_bytes()).hexdigest()
        self.assertIn(digest, (ROOT / "scripts/build_portable_dxmt.py").read_text())

        unified_text = UNIFIED_PATCH.read_text()
        for token in (
            "isUnifiedMemoryDevice",
            "unifiedStagingOptions",
            "kResourceInitializerChunks = 32",
            "GetDynamicBufferPtr",
            "uint64_t is_array    : 1",
            "has_rasterizer",
        ):
            self.assertIn(token, unified_text)
        self.assertIn("dxmt-unified-memory-and-encoder-perf.patch", (ROOT / "patches/README.md").read_text())
        self.assertIn("dxmt-unified-memory-and-encoder-perf.patch", (ROOT / "scripts/build_portable_dxmt.py").read_text())
        unified_digest = hashlib.sha256(UNIFIED_PATCH.read_bytes()).hexdigest()
        self.assertIn(unified_digest, (ROOT / "scripts/build_portable_dxmt.py").read_text())

        swap_text = SWAP_PATCH.read_text()
        for token in (
            "SwapDeviceContextState called on a deferred context",
            "GetContextState()",
            "state_object_",
            "move.bound.clearAll()",
            "so_ = {{}}",
            "EmulatedInterface != __uuidof(ID3D11Device1)",
        ):
            self.assertIn(token, swap_text)
        self.assertIn("dxmt-swap-device-context-state.patch", (ROOT / "patches/README.md").read_text())
        self.assertIn("dxmt-swap-device-context-state.patch", (ROOT / "scripts/build_portable_dxmt.py").read_text())
        swap_digest = hashlib.sha256(SWAP_PATCH.read_bytes()).hexdigest()
        self.assertIn(swap_digest, (ROOT / "scripts/build_portable_dxmt.py").read_text())

        residency_text = RESIDENCY_FREEZE_PATCH.read_text()
        for token in (
            'DXMT_RESIDENCY_SET") != "1"',
            "Presenter: nextDrawable stalled ",
            "CommandQueue: GPU waitUntilCompleted stalled ",
            "ArchiveByteLimit = 256u * 1024u * 1024u",
            "DiskByteLimit = 768u * 1024u * 1024u",
            "> 180)",
        ):
            self.assertIn(token, residency_text)
        self.assertIn("dxmt-residency-and-freeze-fixes.patch", (ROOT / "patches/README.md").read_text())
        self.assertIn("dxmt-residency-and-freeze-fixes.patch", (ROOT / "scripts/build_portable_dxmt.py").read_text())
        residency_digest = hashlib.sha256(RESIDENCY_FREEZE_PATCH.read_bytes()).hexdigest()
        self.assertIn(residency_digest, (ROOT / "scripts/build_portable_dxmt.py").read_text())

        if (DXMT_SRC / ".git").exists():
            source2_opt_patch = ROOT / "patches/dxmt-source2-deferred-and-residency-opt.patch"
            main_thread_order_patch = ROOT / "patches/dxmt-winemetal-main-thread-order.patch"
            with tempfile.TemporaryDirectory() as tmp:
                tdir = Path(tmp)
                subprocess.run(["git", "init", "-q"], cwd=tdir, check=True)
                touched = set()
                for p in (source2_opt_patch, main_thread_order_patch, RESIDENCY_FREEZE_PATCH, SWAP_PATCH, UNIFIED_PATCH, PATCH):
                    for line in p.read_text().splitlines():
                        if line.startswith("+++ b/"):
                            touched.add(line[6:])
                for rel in sorted(touched):
                    src = DXMT_SRC / rel
                    if src.exists():
                        dst = tdir / rel
                        dst.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(src, dst)
                subprocess.run(["git", "apply", "--reverse", str(source2_opt_patch)], cwd=tdir, check=True)
                subprocess.run(["git", "apply", "--reverse", str(main_thread_order_patch)], cwd=tdir, check=True)
                subprocess.run(["git", "apply", "--reverse", str(RESIDENCY_FREEZE_PATCH)], cwd=tdir, check=True)
                subprocess.run(["git", "apply", "--reverse", str(SWAP_PATCH)], cwd=tdir, check=True)
                subprocess.run(["git", "apply", "--reverse", str(UNIFIED_PATCH)], cwd=tdir, check=True)
                subprocess.run(["git", "apply", "--reverse", "--check", str(PATCH)], cwd=tdir, check=True)
                subprocess.run(["git", "apply", str(UNIFIED_PATCH)], cwd=tdir, check=True)
                subprocess.run(["git", "apply", str(SWAP_PATCH)], cwd=tdir, check=True)
                subprocess.run(["git", "apply", str(RESIDENCY_FREEZE_PATCH)], cwd=tdir, check=True)
                subprocess.run(["git", "apply", str(main_thread_order_patch)], cwd=tdir, check=True)
                subprocess.run(["git", "apply", str(source2_opt_patch)], cwd=tdir, check=True)

    def test_winemac_fullscreen_drag_patch_pinned_and_applies(self):
        text = WINEMAC_DRAG_PATCH.read_text()
        for token in (
            "performWindowDragWithEvent:",
            "macdrv_v1_canvas_active(self)",
            "[window setMovable:NO];",
            "[window setMovableByWindowBackground:NO];",
            "[window adjustFeaturesForState];",
            "![window isMovable]",
        ):
            self.assertIn(token, text)
        self.assertIn("wine-winemac-fullscreen-drag.patch", (ROOT / "patches/README.md").read_text())
        runtime_py = (ROOT / "scripts/build_portable_runtime.py").read_text()
        self.assertIn("wine-winemac-fullscreen-drag.patch", runtime_py)
        digest = hashlib.sha256(WINEMAC_DRAG_PATCH.read_bytes()).hexdigest()
        self.assertIn(digest, runtime_py)

        if (WINE_SRC / "dlls/winemac.drv").is_dir():
            with tempfile.TemporaryDirectory() as tmp:
                tdir = Path(tmp)
                shutil.copytree(WINE_SRC / "dlls/winemac.drv", tdir / "dlls/winemac.drv")
                subprocess.run(["git", "init", "-q"], cwd=tdir, check=True)
                for p in (
                    ROOT / "patches/wine-v1-canvas.patch",
                    ROOT / "patches/wine-mouselook.patch",
                    ROOT / "patches/wine-winemac-activation.patch",
                    WINEMAC_DRAG_PATCH,
                ):
                    subprocess.run(["git", "apply", "--check", str(p)], cwd=tdir, check=True)
                    subprocess.run(["git", "apply", str(p)], cwd=tdir, check=True)
                subprocess.run(["git", "apply", "--reverse", "--check", str(WINEMAC_DRAG_PATCH)], cwd=tdir, check=True)

    def test_wine_tcp_table_fixes_patch_pinned_and_applies(self):
        text = WINE_TCP_TABLE_PATCH.read_text()
        for token in (
            "refresh_sock_addr",
            "is_v4mapped_addr",
            "!cur->ifa_addr",
            "free( addr_scopes )",
            "struct enum_tcp_connection_info info = { 0 };",
            "MIB_TCP_STATE_CLOSED",
        ):
            self.assertIn(token, text)
        self.assertIn("wine-tcp-table-fixes.patch", (ROOT / "patches/README.md").read_text())
        runtime_py = (ROOT / "scripts/build_portable_runtime.py").read_text()
        self.assertIn("wine-tcp-table-fixes.patch", runtime_py)
        digest = hashlib.sha256(WINE_TCP_TABLE_PATCH.read_bytes()).hexdigest()
        self.assertIn(digest, runtime_py)

        if (WINE_SRC / "server/sock.c").is_file():
            with tempfile.TemporaryDirectory() as tmp:
                tdir = Path(tmp)
                for rel in (
                    "server/sock.c",
                    "dlls/nsiproxy.sys/tcp.c",
                    "dlls/nsiproxy.sys/udp.c",
                ):
                    dst = tdir / rel
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(WINE_SRC / rel, dst)
                subprocess.run(["git", "init", "-q"], cwd=tdir, check=True)
                subprocess.run(["git", "apply", "--check", str(WINE_TCP_TABLE_PATCH)], cwd=tdir, check=True)
                subprocess.run(["git", "apply", str(WINE_TCP_TABLE_PATCH)], cwd=tdir, check=True)
                subprocess.run(["git", "apply", "--reverse", "--check", str(WINE_TCP_TABLE_PATCH)], cwd=tdir, check=True)

    def test_pacing_mode3_gunfight_backoff_and_suballoc_slabs(self):
        harness = r"""
#include <algorithm>
#include <array>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstdlib>

struct PacingModel {
  static constexpr unsigned kSlackRing = 96;
  std::array<int64_t, kSlackRing> pacing_slack_us_{};
  unsigned pacing_slack_count_ = 0;
  int64_t pacing_target_us_ = 1000;
  int64_t pacing_max_us_ = 8000;
  int64_t pacing_sleep_us_ = 0;
  int64_t pacing_last_sleep_us_ = 0;

  int64_t step(int64_t wait_us, int64_t late_us, bool fast_backoff) {
    int64_t clamped_late_us = std::max<int64_t>(late_us, 0);
    int64_t slack = wait_us > 0 ? wait_us + pacing_last_sleep_us_ : pacing_last_sleep_us_ - clamped_late_us;
    if (wait_us > 25000 || (fast_backoff && slack < 0)) {
      pacing_slack_count_ = 0;
    } else {
      pacing_slack_us_[pacing_slack_count_++ % kSlackRing] = slack;
    }
    if (pacing_slack_count_ < 32) {
      pacing_sleep_us_ = 0;
      pacing_last_sleep_us_ = 0;
      return 0;
    }
    if (fast_backoff && wait_us == 0 && clamped_late_us > 0) {
      if (slack <= pacing_target_us_) {
        pacing_sleep_us_ = 0;
      } else {
        pacing_sleep_us_ = std::clamp<int64_t>(slack - pacing_target_us_, 0, pacing_max_us_);
      }
      pacing_last_sleep_us_ = pacing_sleep_us_;
      return pacing_sleep_us_;
    }
    unsigned n = std::min<unsigned>(pacing_slack_count_, kSlackRing);
    std::array<int64_t, kSlackRing> sorted{};
    std::copy_n(pacing_slack_us_.begin(), n, sorted.begin());
    std::nth_element(sorted.begin(), sorted.begin() + n / 10, sorted.begin() + n);
    int64_t target_sleep_us = std::clamp<int64_t>(sorted[n / 10] - pacing_target_us_, 0, pacing_max_us_);
    if (fast_backoff)
      target_sleep_us = std::min<int64_t>(target_sleep_us, pacing_last_sleep_us_ + 500);
    pacing_sleep_us_ = target_sleep_us;
    pacing_last_sleep_us_ = pacing_sleep_us_;
    return pacing_sleep_us_;
  }
};

static uint32_t suballoc_count(uint64_t length, bool large_slab) {
  uint64_t slab = large_slab ? 65536ull : 16384ull;
  uint64_t info_len = std::max<uint64_t>(length, 256ull);
  uint64_t aligned = (info_len + 15ull) & ~15ull;
  if (aligned * 2 <= slab)
    return (uint32_t)(slab / aligned);
  return 1u;
}

int main() {
  PacingModel legacy, optimized;
  // 96 GPU-bound corridor frames with 6 ms slack (5 ms target sleep).
  for (int i = 0; i < 96; i++) {
    legacy.step(6000 - legacy.pacing_last_sleep_us_, 0, false);
    optimized.step(6000 - optimized.pacing_last_sleep_us_, 0, true);
  }
  assert(legacy.pacing_sleep_us_ == 5000);
  assert(optimized.pacing_sleep_us_ == 5000);

  // Gunfight erupts: 9 CPU-bound frames arriving 6 ms after GPU fence signaled.
  int64_t legacy_fight_sleep = 0;
  int64_t optimized_fight_sleep = 0;
  for (int i = 0; i < 9; i++) {
    legacy_fight_sleep += legacy.step(0, 6000, false);
    optimized_fight_sleep += optimized.step(0, 6000, true);
  }
  // Control proves old 10th-percentile ring injected 45 ms of forced sleep across the 9 fight frames.
  assert(legacy_fight_sleep == 45000);
  // Optimized backoff cuts forced sleep to 0 immediately on frame 1 of the gunfight.
  assert(optimized_fight_sleep == 0);

  // Suballocation slab counts: 4 KB CB/VB gets 4 initial slots and 16 rename slots (was 1);
  // 16 KB bone-matrix CB gets 4 rename slots (was 1); 256 B CB gets 256 rename slots (was 16).
  assert(suballoc_count(4096, false) == 4);
  assert(suballoc_count(4096, true) == 16);
  assert(suballoc_count(16384, true) == 4);
  assert(suballoc_count(32768, true) == 2);
  assert(suballoc_count(256, true) == 256);
  assert(suballoc_count(49152, true) == 1);
  puts("ok");
  return 0;
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "pacing_suballoc.cpp"
            exe = Path(tmp) / "pacing_suballoc"
            src.write_text(harness)
            subprocess.run(
                ["/usr/bin/clang++", "-std=c++20", "-O2", "-Wall", "-Wextra", "-Werror", str(src), "-o", str(exe)],
                check=True,
            )
            self.assertEqual(subprocess.check_output([str(exe)], text=True).strip(), "ok")

    def test_worker_reboot_pipeline_consolidation_isolates_games(self):
        worker_src = (ROOT / "scripts/portable_setup.m").read_text()
        start = worker_src.index("static NSString *gameCacheNamespace(")
        end = worker_src.index("/* Steam can be running silently in the tray")
        extracted = worker_src[start:end]
        harness = r"""#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <CommonCrypto/CommonDigest.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <unistd.h>
typedef struct { NSString *key; } MVGame;
static const MVGame mvGames[] = {{@"cs2"}, {@"deadlock"}};
static const NSUInteger mvGameCount = 2;
static NSFileManager *fm;
static NSString *root;
static NSMutableArray *events;
static NSString *join(NSString *a, NSString *b) { return [a stringByAppendingPathComponent:b]; }
static NSString *gamePath(const MVGame *g) { return join(root, g->key); }
static uint64_t freeBytes(void) { return 16ULL << 30; }
static void event(NSString *stage, NSDictionary *details) {
    [events addObject:@{@"stage": stage, @"details": details ?: @{}}];
}
""" + extracted + r"""
int main(int argc, const char **argv) { @autoreleasepool {
    if (argc != 2) return 2;
    fm = NSFileManager.defaultManager;
    root = @(argv[1]);
    events = [NSMutableArray array];
    NSString *osVer = @"Version 27.2.1 (Build 26B131)";
    NSString *gpu = @"Apple M2 Max";
    uint64_t curID = 4294969216ULL;
    NSString *oldCS2 = mvPipelineIdentityHash(@"macvolvo-cs2-v1", osVer, curID - 137, gpu);
    NSString *oldLegacyCS2 = mvPipelineIdentityHash(@"macvolvo-v1", osVer, curID - 251, gpu);
    NSString *oldDeadlock = mvPipelineIdentityHash(@"macvolvo-deadlock-v1", osVer, curID - 137, gpu);
    NSString *curCS2 = mvPipelineIdentityHash(@"macvolvo-cs2-v1", osVer, curID, gpu);
    NSString *cacheDir = join(root, @"cache/pipelines");
    NSString *cs2Recipes = join(join(cacheDir, oldCS2), @"recipes");
    NSString *cs2Archives = join(join(cacheDir, oldCS2), @"archives");
    NSString *legacyRecipes = join(join(cacheDir, oldLegacyCS2), @"recipes");
    NSString *dlRecipes = join(join(cacheDir, oldDeadlock), @"recipes");
    [fm createDirectoryAtPath:cs2Recipes withIntermediateDirectories:YES attributes:nil error:nil];
    [fm createDirectoryAtPath:cs2Archives withIntermediateDirectories:YES attributes:nil error:nil];
    [fm createDirectoryAtPath:legacyRecipes withIntermediateDirectories:YES attributes:nil error:nil];
    [fm createDirectoryAtPath:dlRecipes withIntermediateDirectories:YES attributes:nil error:nil];
    NSString *sampleKey = @"0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef";
    NSString *extraKey = @"fedcba9876543210fedcba9876543210fedcba9876543210fedcba9876543210";
    [@"{\"recipe\":{\"vertex\":{}},\"cost_us\":42000}" writeToFile:join(cs2Recipes, [sampleKey stringByAppendingString:@".json"]) atomically:YES encoding:NSUTF8StringEncoding error:nil];
    [@"archive-bytes" writeToFile:join(cs2Archives, [sampleKey stringByAppendingString:@".metallib"]) atomically:YES encoding:NSUTF8StringEncoding error:nil];
    [@"{\"recipe\":{\"vertex\":{}},\"cost_us\":31000}" writeToFile:join(legacyRecipes, [extraKey stringByAppendingString:@".json"]) atomically:YES encoding:NSUTF8StringEncoding error:nil];
    [@"{\"recipe\":{\"vertex\":{}},\"cost_us\":15000}" writeToFile:join(dlRecipes, [sampleKey stringByAppendingString:@".json"]) atomically:YES encoding:NSUTF8StringEncoding error:nil];
    consolidatePipelineCacheWithIdentity(&mvGames[0], osVer, curID, gpu);
    NSMutableDictionary *env = gameCacheEnvironment([NSMutableDictionary dictionary], &mvGames[0]);
    BOOL cs2Moved = [fm fileExistsAtPath:join(join(join(cacheDir, curCS2), @"archives"), [sampleKey stringByAppendingString:@".metallib"])];
    BOOL legacyMerged = [fm fileExistsAtPath:join(join(join(cacheDir, curCS2), @"recipes"), [extraKey stringByAppendingString:@".json"])];
    BOOL dlUntouched = [fm fileExistsAtPath:join(dlRecipes, [sampleKey stringByAppendingString:@".json"])];
    consolidatePipelineCache(&mvGames[0]);
    NSDictionary *out = @{
        @"cs2_moved": @(cs2Moved),
        @"legacy_merged": @(legacyMerged),
        @"deadlock_untouched": @(dlUntouched),
        @"namespace": env[@"DXMT_PIPELINE_CACHE_NAMESPACE"] ?: @"",
        @"prewarm_limit": env[@"DXMT_PIPELINE_CACHE_PREWARM_LIMIT"] ?: @"",
        @"events": events,
    };
    NSData *json = [NSJSONSerialization dataWithJSONObject:out options:0 error:nil];
    fwrite(json.bytes, 1, json.length, stdout);
    return 0;
}}
"""
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "consolidate_probe.m"
            exe = Path(tmp) / "consolidate_probe"
            data_root = Path(tmp) / "root"
            data_root.mkdir()
            src.write_text(harness)
            subprocess.run(
                [
                    "/usr/bin/clang", "-O2", "-fobjc-arc", "-Wall", "-Wextra", "-Werror",
                    str(src), "-framework", "Foundation", "-framework", "Metal", "-o", str(exe),
                ],
                check=True,
            )
            raw = subprocess.check_output([str(exe), str(data_root)], text=True).strip()
            res = json.loads(raw)
            self.assertTrue(res["cs2_moved"])
            self.assertTrue(res["legacy_merged"])
            self.assertTrue(res["deadlock_untouched"])
            self.assertEqual(res["namespace"], "macvolvo-cs2-v1")
            mem_bytes = int(subprocess.check_output(["/usr/sbin/sysctl", "-n", "hw.memsize"], text=True).strip())
            expected_prewarm = "384" if mem_bytes <= (9 << 30) else ("768" if mem_bytes <= (17 << 30) else "1536")
            self.assertEqual(res["prewarm_limit"], expected_prewarm)
            env8 = dict(os.environ, MV_TEST_PHYSICAL_MEMORY_GB="8")
            res8 = json.loads(subprocess.check_output([str(exe), str(data_root)], env=env8, text=True).strip())
            self.assertEqual(res8["prewarm_limit"], "384")
            self.assertEqual(res["events"][0]["stage"], "pipeline_cache_consolidated")

    def test_unified_perf_view_key_encoder_merge_and_state_cache(self):
        harness = r"""
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <vector>

struct TextureViewDescriptor {
  uint32_t format          : 24;
  uint32_t type            : 8;
  uint32_t firstMiplevel   : 4;
  uint32_t miplevelCount   : 4;
  uint32_t firstArraySlice : 12;
  uint32_t arraySize       : 12;
};

struct TextureViewKey {
  union {
    struct {
      uint64_t index       : 27;
      uint64_t is_array    : 1;
      uint64_t mip_count   : 4;
      uint64_t mip_start   : 4;
      uint64_t array_start : 12;
      uint64_t mip_end     : 4;
      uint64_t array_end   : 12;
    };
    uint64_t impl_;
  };
  TextureViewKey(const TextureViewDescriptor &d, unsigned idx, unsigned total_mips) {
    static constexpr uint32_t kArrayTypeMask = 0b0101001010u;
    mip_start = d.firstMiplevel;
    array_start = d.firstArraySlice;
    mip_end = d.firstMiplevel + d.miplevelCount;
    array_end = d.firstArraySlice + d.arraySize;
    mip_count = total_mips;
    index = idx;
    is_array = ((1u << uint32_t(d.type)) & kArrayTypeMask) != 0;
  }
};
static_assert(sizeof(TextureViewKey) == 8);

struct Cmd {
  uint16_t type;
  uint32_t tag;
  Cmd *next = nullptr;
};

struct Enc {
  Cmd cmd_head{0, 0, nullptr};
  Cmd *cmd_tail = &cmd_head;
  void push(Cmd *c) {
    c->next = nullptr;
    cmd_tail->next = c;
    cmd_tail = c;
  }
};

static void merge_render(Enc &r0, Enc &r1) {
  if (r0.cmd_tail != &r0.cmd_head) {
    if (r1.cmd_tail == &r1.cmd_head) {
      r1.cmd_tail = r0.cmd_tail;
    }
    r0.cmd_tail->next = r1.cmd_head.next;
    r1.cmd_head.next = r0.cmd_head.next;
    r0.cmd_head.next = nullptr;
    r0.cmd_tail = &r0.cmd_head;
  }
}

struct StateCache {
  bool has_rasterizer = false;
  uint8_t fill = 0, cull = 0, clip = 0, wind = 0;
  float bias[3] = {0, 0, 0};
  int fill_calls = 0, cull_calls = 0, clip_calls = 0, bias_calls = 0, wind_calls = 0;

  void apply_rasterizer(uint8_t f, uint8_t c, uint8_t cl, uint8_t w, float db, float ss, float dbc) {
    float nb[3] = {db, ss, dbc};
    if (!has_rasterizer) {
      has_rasterizer = true;
      fill = f; cull = c; clip = cl; wind = w;
      std::memcpy(bias, nb, sizeof(nb));
      fill_calls++; cull_calls++; clip_calls++; bias_calls++; wind_calls++;
      return;
    }
    if (fill != f) { fill = f; fill_calls++; }
    if (cull != c) { cull = c; cull_calls++; }
    if (clip != cl) { clip = cl; clip_calls++; }
    if (std::memcmp(bias, nb, sizeof(nb)) != 0) { std::memcpy(bias, nb, sizeof(nb)); bias_calls++; }
    if (wind != w) { wind = w; wind_calls++; }
  }
  void invalidate() { has_rasterizer = false; }
};

int main() {
  // 1. Verify TextureViewKey::is_array across every WMTTextureType (0..9).
  static constexpr uint32_t kMask = 0b0101001010u;
  for (uint32_t t = 0; t <= 9; t++) {
    TextureViewDescriptor d{70, t, 2, 3, 4, 6};
    TextureViewKey k(d, 123456, 8);
    assert(k.index == 123456);
    assert(k.is_array == (((1u << t) & kMask) != 0));
    assert(k.mip_start == 2 && k.mip_end == 5 && k.mip_count == 8);
    assert(k.array_start == 4 && k.array_end == 10);
  }

  // 2. Verify render merge preserves cmd_tail even when r1 is empty, so batched updateFence is never dropped.
  {
    Enc r0, r1;
    Cmd c1{1, 101}, c2{1, 102}, pre{2, 1}, post{3, 999};
    r0.push(&c1);
    r0.push(&c2);
    merge_render(r0, r1);
    assert(r1.cmd_tail == &c2);
    Cmd prefix_head{0, 0, nullptr};
    Cmd *prefix_tail = &prefix_head;
    prefix_tail->next = &pre; prefix_tail = &pre;
    Cmd *final_tail = prefix_tail;
    if (r1.cmd_head.next) {
      prefix_tail->next = r1.cmd_head.next;
      final_tail = r1.cmd_tail;
    }
    final_tail->next = &post;
    std::vector<uint32_t> order;
    for (Cmd *p = prefix_head.next; p; p = p->next) order.push_back(p->tag);
    assert((order == std::vector<uint32_t>{1, 101, 102, 999}));
  }

  // 3. Verify render merge when both r0 and r1 are non-empty.
  {
    Enc r0, r1;
    Cmd c1{1, 10}, c2{1, 20}, post{3, 30};
    r0.push(&c1);
    r1.push(&c2);
    merge_render(r0, r1);
    assert(r1.cmd_tail == &c2);
    r1.cmd_tail->next = &post;
    std::vector<uint32_t> order;
    for (Cmd *p = r1.cmd_head.next; p; p = p->next) order.push_back(p->tag);
    assert((order == std::vector<uint32_t>{10, 20, 30}));
  }

  // 4. Verify Metal state cache deduplication and ICB invalidation.
  {
    StateCache sc;
    sc.apply_rasterizer(0, 2, 0, 0, 0.0f, 0.0f, 0.0f);
    assert(sc.fill_calls == 1 && sc.cull_calls == 1 && sc.clip_calls == 1 && sc.bias_calls == 1 && sc.wind_calls == 1);
    sc.apply_rasterizer(0, 2, 0, 0, 0.0f, 0.0f, 0.0f);
    assert(sc.fill_calls == 1 && sc.cull_calls == 1 && sc.clip_calls == 1 && sc.bias_calls == 1 && sc.wind_calls == 1);
    sc.apply_rasterizer(0, 0, 0, 0, 0.0f, 0.0f, 0.0f);
    assert(sc.cull_calls == 2 && sc.fill_calls == 1 && sc.bias_calls == 1);
    sc.apply_rasterizer(0, 0, 0, 0, 1.0f, 2.0f, 0.0f);
    assert(sc.bias_calls == 2 && sc.cull_calls == 2);
    sc.invalidate();
    sc.apply_rasterizer(0, 0, 0, 0, 1.0f, 2.0f, 0.0f);
    assert(sc.fill_calls == 2 && sc.cull_calls == 3 && sc.clip_calls == 2 && sc.bias_calls == 3 && sc.wind_calls == 2);
  }
  puts("ok");
  return 0;
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "unified_perf_checks.cpp"
            exe = Path(tmp) / "unified_perf_checks"
            src.write_text(harness)
            subprocess.run(
                ["/usr/bin/clang++", "-std=c++20", "-O2", "-Wall", "-Wextra", "-Werror", str(src), "-o", str(exe)],
                check=True,
            )
            self.assertEqual(subprocess.check_output([str(exe)], text=True).strip(), "ok")

    def test_pass2_command_list_deptrack_and_tbdr_discard_rules(self):
        dxmt_src = ROOT / "runtime/source/dxmt/src"
        self.assertTrue((dxmt_src / "dxmt/dxmt_command_list.hpp").is_file())
        self.assertTrue((dxmt_src / "dxmt/dxmt_deptrack.hpp").is_file())
        harness = r"""
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <type_traits>
#include <vector>

#include "dxmt_command_list.hpp"
#include "dxmt_deptrack.hpp"

struct TestCtx {
  int sum = 0;
  std::vector<int> trace;
};

struct TrackedObj {
  int *dtors;
  int id;
  TrackedObj(int *d, int i) : dtors(d), id(i) {}
  TrackedObj(const TrackedObj &) = delete;
  TrackedObj(TrackedObj &&o) noexcept : dtors(o.dtors), id(o.id) { o.dtors = nullptr; }
  ~TrackedObj() {
    if (dtors) (*dtors)++;
  }
};

template <typename T>
struct MiniMoveOnlyList {
  T *ptr;
  size_t n;
  ~MiniMoveOnlyList() requires std::is_trivially_destructible_v<T> = default;
  ~MiniMoveOnlyList() requires (!std::is_trivially_destructible_v<T>) {
    for (size_t i = 0; i < n; i++) ptr[i].~T();
  }
};
static_assert(std::is_trivially_destructible_v<MiniMoveOnlyList<uint64_t>>);
static_assert(!std::is_trivially_destructible_v<MiniMoveOnlyList<TrackedObj>>);

struct DiscardBits {
  uint64_t discarded_mask = 0;
  uint64_t discarded_stencil_mask = 0;

  void mark(unsigned a0, unsigned a1, unsigned m0, unsigned m1, unsigned mc, bool cd, bool st) {
    uint64_t bits = 0;
    for (unsigned s = a0; s < a1; s++) {
      unsigned base = s * mc;
      if (base >= 64) break;
      for (unsigned l = m0; l < m1; l++)
        if (base + l < 64) bits |= (1ull << (base + l));
    }
    if (cd) discarded_mask |= bits;
    if (st) discarded_stencil_mask |= bits;
  }
  void clear(unsigned a0, unsigned a1, unsigned m0, unsigned m1, unsigned mc) {
    uint64_t bits = 0;
    for (unsigned s = a0; s < a1; s++) {
      unsigned base = s * mc;
      if (base >= 64) break;
      for (unsigned l = m0; l < m1; l++)
        if (base + l < 64) bits |= (1ull << (base + l));
    }
    discarded_mask &= ~bits;
    discarded_stencil_mask &= ~bits;
  }
  bool consume(unsigned a0, unsigned a1, unsigned m0, unsigned m1, unsigned mc, bool st) {
    uint64_t &ref = st ? discarded_stencil_mask : discarded_mask;
    if (!ref) return false;
    uint64_t bits = 0;
    bool all_tracked = true;
    for (unsigned s = a0; s < a1; s++) {
      unsigned base = s * mc;
      for (unsigned l = m0; l < m1; l++) {
        if (base + l < 64) bits |= (1ull << (base + l));
        else all_tracked = false;
      }
    }
    bool ok = all_tracked && bits != 0 && ((ref & bits) == bits);
    ref &= ~bits;
    return ok;
  }
};

enum StoreAct { Store, DontCare, MsaaResolve, StoreAndMsaaResolve };
enum LoadAct { Load, ClearLoad, DontCareLoad };

static void downgrade(StoreAct &s) {
  if (s == Store) s = DontCare;
  else if (s == StoreAndMsaaResolve) s = MsaaResolve;
}

int main() {
  // 1. Test real dxmt::CommandList: trivial skip, non-trivial dtor, multi-execute, append (including empty).
  {
    alignas(16) unsigned char arena[4096];
    size_t off = 0;
    auto alloc = [&](size_t sz) -> void * {
      size_t aligned = (off + 15) & ~size_t(15);
      off = aligned + sz;
      assert(off <= sizeof(arena));
      return arena + aligned;
    };

    int dtor_count = 0;
    {
      dxmt::CommandList<TestCtx> list;
      auto fn1 = [](TestCtx &c) { c.sum += 1; c.trace.push_back(1); };
      static_assert(std::is_trivially_destructible_v<decltype(fn1)>);
      list.emit(fn1, alloc(list.calculateCommandSize<decltype(fn1)>()));

      auto fn2 = [obj = TrackedObj(&dtor_count, 2)](TestCtx &c) { c.sum += obj.id; c.trace.push_back(2); };
      static_assert(!std::is_trivially_destructible_v<decltype(fn2)>);
      list.emit(std::move(fn2), alloc(list.calculateCommandSize<decltype(fn2)>()));

      dxmt::CommandList<TestCtx> empty_list;
      list.append(std::move(empty_list));

      dxmt::CommandList<TestCtx> tail_list;
      auto fn3 = [](TestCtx &c) { c.sum += 4; c.trace.push_back(3); };
      tail_list.emit(fn3, alloc(tail_list.calculateCommandSize<decltype(fn3)>()));
      auto fn4 = [obj = TrackedObj(&dtor_count, 8)](TestCtx &c) { c.sum += obj.id; c.trace.push_back(4); };
      tail_list.emit(std::move(fn4), alloc(tail_list.calculateCommandSize<decltype(fn4)>()));
      list.append(std::move(tail_list));

      TestCtx ctx;
      list.execute(ctx);
      assert(ctx.sum == 15);
      assert((ctx.trace == std::vector<int>{1, 2, 3, 4}));
      assert(dtor_count == 0); // Must not destroy on execute (DeferredContext multi-execute).

      list.execute(ctx);
      assert(ctx.sum == 30);
      assert(dtor_count == 0);

      list.reset();
      assert(dtor_count == 2);
      // Re-executing after reset is a safe no-op.
      list.execute(ctx);
      assert(ctx.sum == 30);
    }
    assert(dtor_count == 2);
  }

  // 2. Test real dxmt::GenericAccessTracker inline fast paths & FenceLocalityCheck.
  {
    dxmt::GenericAccessTracker tracker;
    dxmt::FenceSet wait_v, wait_f;
    dxmt::EncoderBarrierState bar{};
    // Exclusive write at encoder 256 (compute/blit)
    tracker.accessExclusive(256, wait_f, bar, false);
    // Repeated fragment reads at encoder 258 (vertex=257, fragment=258)
    tracker.accessSharedFragment(258, wait_f, bar);
    assert(wait_f.test(256));
    dxmt::FenceSet wait_f2;
    tracker.accessSharedFragment(258, wait_f2, bar); // fast-path hit
    assert(wait_f2.empty());
    // Pre-raster read in same render pass (id=257, while shared_ last is 258 = id+1)
    tracker.accessSharedPreRaster(257, wait_v, bar);
    assert(wait_v.test(256));
    dxmt::FenceSet wait_v2;
    tracker.accessSharedPreRaster(257, wait_v2, bar); // fast-path hit
    assert(wait_v2.empty());

    // FenceLocalityCheck transitive reduction: 260 waits on 258 & 256, 258 already waited on 256 -> only 258 minimal.
    dxmt::FenceLocalityCheck loc;
    (void)loc.collectAndSimplifyWaits({}, 256);
    auto m258 = loc.collectAndSimplifyWaits(dxmt::FenceSet(256), 258);
    assert(m258.test(256));
    dxmt::FenceSet both;
    both.set(256);
    both.set(258);
    auto m260 = loc.collectAndSimplifyWaits(both, 260);
    assert(m260.test(258));
    assert(!m260.test(256));
  }

  // 3. Test DiscardBits forward LoadActionDontCare & intervening access invalidation.
  {
    DiscardBits db;
    db.mark(0, 1, 0, 1, 1, true, false); // depth-only discard
    assert(db.consume(0, 1, 0, 1, 1, true) == false);  // stencil untouched
    assert(db.consume(0, 1, 0, 1, 1, false) == true);  // depth consumed
    assert(db.consume(0, 1, 0, 1, 1, false) == false); // one-shot

    db.mark(0, 1, 0, 1, 1, true, true);
    db.clear(0, 1, 0, 1, 1); // intervening blit/SRV/clear clears discard
    assert(db.consume(0, 1, 0, 1, 1, false) == false);
    assert(db.consume(0, 1, 0, 1, 1, true) == false);

    // Out-of-range (>64 subresources) safely returns false.
    db.mark(0, 70, 0, 1, 1, true, false);
    assert(db.consume(0, 70, 0, 1, 1, false) == false);
  }

  // 4. Test TBDR store-action downgrades (color + MSAA resolve + Render->Render after merged Clear).
  {
    StoreAct c_store = Store;
    StoreAct msaa_store = StoreAndMsaaResolve;
    downgrade(c_store);
    downgrade(msaa_store);
    assert(c_store == DontCare);
    assert(msaa_store == MsaaResolve);
  }

  puts("ok");
  return 0;
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "pass2_checks.cpp"
            exe = Path(tmp) / "pass2_checks"
            src.write_text(harness)
            subprocess.run(
                [
                    "/usr/bin/clang++", "-std=c++20", "-O2", "-Wall", "-Wextra", "-Werror",
                    f"-I{dxmt_src / 'dxmt'}",
                    f"-I{dxmt_src / 'util'}",
                    str(src),
                    str(dxmt_src / "dxmt/dxmt_deptrack.cpp"),
                    "-o", str(exe),
                ],
                check=True,
            )
            self.assertEqual(subprocess.check_output([str(exe)], text=True).strip(), "ok")

    def test_pass3_single_thunk_abi_and_encoder_safety(self):
        dxmt_src = ROOT / "runtime/source/dxmt/src"
        winemetal_h = (dxmt_src / "winemetal/winemetal.h").read_text()
        thunks_c = (dxmt_src / "winemetal/winemetal_thunks.c").read_text()
        unix_c = (dxmt_src / "winemetal/unix/winemetal_unix.c").read_text()
        ctx_imm = (dxmt_src / "d3d11/d3d11_context_imm.cpp").read_text()
        ctx_impl = (dxmt_src / "d3d11/d3d11_context_impl.cpp").read_text()
        dxmt_ctx_cpp = (dxmt_src / "dxmt/dxmt_context.cpp").read_text()
        dxmt_ctx_hpp = (dxmt_src / "dxmt/dxmt_context.hpp").read_text()

        # Verify single-thunk pass API declarations and exact Unix call table alignment (149..152).
        for sym, code in (
            ("MTLCommandBuffer_encodeRenderPass", 149),
            ("MTLCommandBuffer_encodeComputePass", 150),
            ("MTLCommandBuffer_encodeBlitPass", 151),
            ("MetalLayer_nextDrawableWithTextureAndSize", 152),
        ):
            self.assertIn(sym, winemetal_h)
            self.assertRegex(thunks_c, rf"{sym}\([\s\S]*?UNIX_CALL\({code},\s*&params\)")
        for table in ("__wine_unix_call_funcs", "__wine_unix_call_wow64_funcs"):
            m = re.search(rf"const void \*{table}\[\] = \{{(.*?)\}};", unix_c, re.S)
            self.assertIsNotNone(m, table)
            entries = [
                line.strip().rstrip(",")
                for line in m.group(1).splitlines()
                if line.strip() and not line.strip().startswith("//")
            ]
            self.assertEqual(len(entries), 153, f"{table} entry count mismatch")
            self.assertEqual(entries[149], "&_MTLCommandBuffer_encodeRenderPass")
            self.assertEqual(entries[150], "&_MTLCommandBuffer_encodeComputePass")
            self.assertEqual(entries[151], "&_MTLCommandBuffer_encodeBlitPass")
            self.assertEqual(entries[152], "&_MetalLayer_nextDrawableWithTextureAndSize")

        # Verify zero-atomic SRV buffer pointer check (lifted into d3d11_context_impl.cpp) and enlarged L1 PSO caches.
        self.assertIn("stage.SRVs.at(slot).SRV->buffer_ == raw_buffer", ctx_impl)
        self.assertNotIn("stage.SRVs.at(slot).SRV->buffer().ptr() == raw_buffer", ctx_impl)
        self.assertNotIn("stage.SRVs.at(slot).SRV->buffer().ptr() == raw_buffer", ctx_imm)
        self.assertIn("kGraphicsPsoL1Size = 512;", ctx_impl)
        self.assertIn("kComputePsoL1Size = 128;", ctx_impl)

        # Regression guard (Deadlock graphics + resolution break): Flags<T>::any() with 0 args
        # evaluates (m_bits & 0) != 0 == false; PreDraw must gate on !dirty_state.isClear().
        self.assertIn("if (unlikely(!dirty_state.isClear()))", ctx_impl)
        self.assertNotIn("dirty_state.any()", ctx_impl)

        # Regression guard (Deadlock TBDR corruption): DiscardView/DiscardResource must not emit
        # fence-less EncoderType::Discard or LoadActionDontCare, Compute/Blit encoders must not be
        # reordered/merged across passes, and Render->Render store-action downgrade must only fire
        # on full hardware WMTLoadActionClear.
        self.assertNotIn("EncoderType::Discard", dxmt_ctx_hpp)
        self.assertNotIn("EncoderType::Discard", dxmt_ctx_cpp)
        self.assertNotIn("discardTexture(", ctx_impl)
        self.assertNotIn("intervening_updates", dxmt_ctx_cpp)
        self.assertIn("if (encoders[j]->type != EncoderType::Clear && encoders[j]->type != EncoderType::Render)", dxmt_ctx_cpp)
        self.assertNotIn("c1.load_action == WMTLoadActionDontCare", dxmt_ctx_cpp)
        self.assertNotIn("r1->depth.load_action == WMTLoadActionDontCare", dxmt_ctx_cpp)
        self.assertNotIn("r1->stencil.load_action == WMTLoadActionDontCare", dxmt_ctx_cpp)

    def test_pass4_native_gameplay_optimizations(self):
        dxmt_root = ROOT / "runtime/source/dxmt"
        dxmt_src = dxmt_root / "src"
        meson_txt = (dxmt_root / "meson.build").read_text()
        cmdq_hpp = (dxmt_src / "dxmt/dxmt_command_queue.hpp").read_text()
        cmdq_cpp = (dxmt_src / "dxmt/dxmt_command_queue.cpp").read_text()
        res_hpp = (dxmt_src / "dxmt/dxmt_residency.hpp").read_text()
        ctx_imm = (dxmt_src / "d3d11/d3d11_context_imm.cpp").read_text()
        query_cpp = (dxmt_src / "d3d11/d3d11_query.cpp").read_text()
        occ_hpp = (dxmt_src / "dxmt/dxmt_occlusion_query.hpp").read_text()
        rlog_hpp = (dxmt_src / "dxmt/dxmt_resource_log.hpp").read_text()
        unix_c = (dxmt_src / "winemetal/unix/winemetal_unix.c").read_text()

        # 1. DXMT ResidencySet, member init order, remove-before-add ordering, x86-64-v3, 16KB pages, Map & Query.
        self.assertIn("-DDXMT_PAGE_SIZE=16384", meson_txt)
        self.assertIn("-march=x86-64-v3", meson_txt)
        self.assertIn("[set requestResidency];", unix_c)
        self.assertIn("uint32_t residency_queue_id = 0;", res_hpp)
        self.assertLess(
            cmdq_hpp.index("pending_residency_removes_;"),
            cmdq_hpp.index("uint32_t residency_queue_id_ = 0;"),
            "pending_residency_removes_ must be declared before residency_queue_id_ to avoid init-order UB",
        )
        self.assertLess(
            cmdq_cpp.index("residency_set_.removeAllocations("),
            cmdq_cpp.index("residency_set_.addAllocations("),
            "flushResidencySet must remove stale allocations before adding live allocations",
        )
        self.assertIn("BufferAllocation *raw_alloc = dynamic->immediateName().ptr();", ctx_imm)
        self.assertIn("query_->reset();", query_cpp)
        self.assertIn("std::atomic<uint64_t> cached_value_{~0ull};", occ_hpp)
        self.assertIn("g_resource_telemetry_state.load(std::memory_order_relaxed)", rlog_hpp)

        # 2. Wine msync & CoreAudio patches + pinned SHA-256 verification in build scripts.
        server_patch = (ROOT / "patches/wine-server-registry-save.patch").read_text()
        ntdll_patch = (ROOT / "patches/wine-ntdll-syscall-log.patch").read_text()
        audio_patch = (ROOT / "patches/wine-coreaudio-underrun.patch").read_text()
        self.assertIn("if (i > 0) unregister_wait( &receive_message, tid, i );", server_patch)
        self.assertIn("#define MAX_POOL_NODES 0x100000", server_patch)
        self.assertIn("limits.mpl_qlimit = MACH_PORT_QLIMIT_MAX;", server_patch)
        self.assertIn("server_remove_wait( msgh_id, objs, objs_shm, alert_obj, alert_obj_shm, count );", ntdll_patch)
        self.assertIn("kAudioUnitSampleRateConverterComplexity_Normal", audio_patch)
        self.assertIn("kRenderQuality_Medium", audio_patch)

        # 3. Launcher webhelper priority/throttling, log pruning, and scrollable update sheets.
        wrapper_c = (ROOT / "scripts/webhelper_wrapper.c").read_text()
        setup_m = (ROOT / "scripts/portable_setup.m").read_text()
        sheets_swift = (ROOT / "app/Sources/UtilitySheets.swift").read_text()
        self.assertIn("CREATE_SUSPENDED | BELOW_NORMAL_PRIORITY_CLASS", wrapper_c)
        self.assertIn("ThrottleDisplayNoneAndVisibilityHiddenCrossOriginIframes", setup_m)
        self.assertIn("pruneLogs(void)", setup_m)
        self.assertIn("private var maxNotesHeight:CGFloat", sheets_swift)
        self.assertIn("private var maxItemsHeight:CGFloat", sheets_swift)

        # 4. Pass 2 optimizations: 3-state futex tid_alert, Present screen-epoch cache, 1-thunk nextDrawable, lazy IsIconic, ScopedFastMath, README v1.4.
        swapchain_cpp = (dxmt_src / "d3d11/d3d11_swapchain.cpp").read_text()
        presenter_cpp = (dxmt_src / "dxmt/dxmt_presenter.cpp").read_text()
        conv_hpp = (dxmt_src / "airconv/nt/dxbc_converter_base.hpp").read_text()
        conv_cpp = (dxmt_src / "airconv/nt/dxbc_converter_base.cpp").read_text()
        readme_md = (ROOT / "README.md").read_text()
        self.assertIn("use_3state_tid_alert()", ntdll_patch)
        self.assertIn("if (InterlockedExchange( futex, 1 ) == 2)", ntdll_patch)
        self.assertIn("g_layer_screen_cache", unix_c)
        self.assertNotIn("NSWindowDidMoveNotification", unix_c)
        self.assertIn("layer_.nextDrawable(drawable_texture, dst_width, dst_height)", presenter_cpp)
        self.assertIn("const bool check_minimized =", swapchain_cpp)
        self.assertIn("class [[nodiscard]] ScopedFastMath", conv_hpp)
        self.assertNotIn("std::make_unique<llvm::IRBuilder<>::FastMathFlagGuard>", conv_cpp)
        self.assertIn("[v1.7 release notes](docs/releases/v1.7.md)", readme_md)
        self.assertNotIn("v1.2 release notes", readme_md)

        # 5. Pass 3 optimizations: cached D3D11 shader/layout reflection, MTLBuffer slot dedup, QPC 1:1 fast path,
        # conditional getsockopt(SO_TYPE), 2000Hz WineEventQueue pipe coalescing, and nsiproxy NET_RT_IFLIST cache.
        state_hpp = (dxmt_src / "d3d11/d3d11_context_state.hpp").read_text()
        deptrack_hpp = (dxmt_src / "dxmt/dxmt_deptrack.hpp").read_text()
        winemac_patch = (ROOT / "patches/wine-winemac-activation.patch").read_text()
        nsiproxy_patch = (ROOT / "patches/wine-nsiproxy-iflist-cache.patch").read_text()
        self.assertIn("const MTL_SHADER_REFLECTION *Reflection = nullptr;", state_hpp)
        self.assertIn("uint32_t InputSlotMask = 0;", state_hpp)
        self.assertIn("current_vb_buf[body->index] == body->buffer", unix_c)
        self.assertIn("current_fb_buf[body->index] == body->buffer", unix_c)
        self.assertIn("fn_set_vp(encoder, @selector(setViewport:), u.dst);", unix_c)
        self.assertIn("diff |= (~storage_[i] & set.storage_[i]);", deptrack_hpp)
        self.assertIn("return mach_continuous_time() / 100;", ntdll_patch)
        self.assertIn("if (async->addr)", ntdll_patch)
        self.assertIn("pipe_signaled", winemac_patch)
        self.assertIn("refresh_iflist_cache", nsiproxy_patch)

        # 6. Pass 4 FPS optimizations: cross-argbuf merge, cached altViewId, cached OM formats & SOLayout,
        # hazard fast-skip, fast NtDelayExecution, interactive ABOVE_NORMAL QoS, and dxgi.presentPacing off for all games.
        dxmt_ctx_hpp = (dxmt_src / "dxmt/dxmt_context.hpp").read_text()
        dxmt_ctx_cpp = (dxmt_src / "dxmt/dxmt_context.cpp").read_text()
        binding_hpp = (dxmt_src / "dxmt/dxmt_binding_set.hpp").read_text()
        ctx_impl = (dxmt_src / "d3d11/d3d11_context_impl.cpp").read_text()
        portable_steam_h = (ROOT / "scripts/portable_steam.h").read_text()
        self.assertIn("DXMT_CROSS_ARGBUF_MERGE", dxmt_ctx_cpp)
        self.assertIn("altViewId", dxmt_ctx_hpp)
        self.assertIn("altViewId", dxmt_ctx_cpp)
        self.assertIn("RTVFormats", state_hpp)
        self.assertIn("RTVFormats", ctx_impl)
        self.assertIn("SOLayout", state_hpp)
        self.assertIn("any_hazard", binding_hpp)
        self.assertIn("any_hazard", ctx_impl)
        self.assertIn("use_fast_delay_exec", ntdll_patch)
        self.assertIn("use_interactive_above_normal_qos", server_patch)
        self.assertIn('else if([key isEqual:@"dxgi.presentPacing"])', portable_steam_h)

        # 7. v1.5 CS2 M5 16GB optimizations & social Share UI.
        ring_hpp = (dxmt_src / "dxmt/dxmt_ring_bump_allocator.hpp").read_text()
        pipeline_cpp = (dxmt_src / "d3d11/d3d11_pipeline_cache.cpp").read_text()
        whats_new_swift = (ROOT / "app/Sources/WhatsNew.swift").read_text()
        links_swift = (ROOT / "app/Sources/ProjectLinks.swift").read_text()
        setup_view_swift = (ROOT / "app/Sources/SetupView.swift").read_text()
        self.assertIn("signal_present_semaphore_", cmdq_hpp)
        self.assertIn("signal_present_semaphore_", cmdq_cpp)
        self.assertIn("signal_present_semaphore_", swapchain_cpp)
        self.assertIn("blocks.pop_front()", ring_hpp)
        self.assertIn("shaderCompilerBackgroundPriority", pipeline_cpp)
        self.assertIn("shaderCompilerBackgroundPriority", portable_steam_h)
        self.assertIn("dxgi.customVideoMemory = 2560", portable_steam_h)
        self.assertIn("dxgi.customVideoMemory = 4096", portable_steam_h)
        self.assertIn("dxgi.customVideoMemory = 5120", portable_steam_h)
        self.assertIn("banned on r/macgaming", whats_new_swift)
        self.assertIn("WhatsNew.announcement", links_swift)
        self.assertIn("WhatsNew.announcement", sheets_swift)
        self.assertIn("ShareMacVolvoButton", links_swift)
        self.assertIn("model.sheet = .share", setup_view_swift)
        self.assertIn("ShareMacVolvoButton", sheets_swift)

        # 8. Sweep-2 cross-game Unified Memory optimizations (CS2 & Deadlock).
        dynamic_hpp = (dxmt_src / "dxmt/dxmt_dynamic.hpp").read_text()
        dynamic_cpp = (dxmt_src / "dxmt/dxmt_dynamic.cpp").read_text()
        staging_hpp = (dxmt_src / "dxmt/dxmt_staging.hpp").read_text()
        staging_cpp = (dxmt_src / "dxmt/dxmt_staging.cpp").read_text()
        pipeline_cache_c = (dxmt_src / "winemetal/unix/pipeline_cache.c").read_text()
        self.assertIn("std::deque<QueueEntry> pool_;", dynamic_hpp)
        self.assertIn("pool_.pop_front();", dynamic_cpp)
        self.assertIn("std::deque<QueueEntry> pool_;", staging_hpp)
        self.assertIn("buffer_pool[pool_.front().id] = nullptr;", staging_cpp)
        self.assertIn("kMaxGlobalPreparedBitcode = 512;", pipeline_cpp)
        self.assertIn("if (!_logPath) return;", pipeline_cache_c)
        self.assertIn("dxgi.customVideoMemory = 7168", portable_steam_h)
        self.assertIn("dxgi.customVideoMemory = 10240", portable_steam_h)

    def test_swap_device_context_state_and_binding_set_move(self):
        dxmt_src = ROOT / "runtime/source/dxmt/src"
        self.assertTrue((dxmt_src / "dxmt/dxmt_binding_set.hpp").is_file())
        self.assertNotIn('UNIMPLEMENTED("SwapDeviceContextState")', (dxmt_src / "d3d11/d3d11_context_impl.cpp").read_text())
        harness = r"""
#include <array>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <memory>
#include <utility>
#include <vector>

#include "dxmt_binding_set.hpp"

struct SlotElem {
  int id = 0;
  int offset = 0;
};

template <> struct dxmt::redundant_binding_trait<SlotElem> {
  static bool is_redundant(const SlotElem &l, const SlotElem &r) {
    return l.id == r.id && l.offset == r.offset;
  }
};

struct MiniContextState {
  dxmt::BindingSet<SlotElem, 16> vbs;
  int topology = 0;
  int blend_ref = 0;
};

struct MiniDeviceStateObject {
  int device_id;
  MiniContextState state{};
  explicit MiniDeviceStateObject(int dev) : device_id(dev) {}
};

struct MiniImmediateContext {
  int device_id = 1;
  MiniContextState state{};
  std::shared_ptr<MiniDeviceStateObject> state_object;
  int resets = 0;
  int restores = 0;

  void SwapDeviceContextState(std::shared_ptr<MiniDeviceStateObject> new_state,
                              std::shared_ptr<MiniDeviceStateObject> *ppPreviousState) {
    if (ppPreviousState) *ppPreviousState = nullptr;
    if (!new_state || new_state->device_id != device_id)
      return;
    auto old_state = state_object;
    if (!old_state)
      old_state = std::make_shared<MiniDeviceStateObject>(device_id);
    if (ppPreviousState)
      *ppPreviousState = old_state;
    state_object = new_state;
    if (old_state == new_state)
      return;
    resets++;
    old_state->state = std::move(state);
    state = std::move(new_state->state);
    new_state->state = {};
    restores++;
  }
};

struct MiniDeferredContext {
  int warn_count = 0;
  bool warned = false;
  void SwapDeviceContextState(std::shared_ptr<MiniDeviceStateObject>,
                              std::shared_ptr<MiniDeviceStateObject> *ppPreviousState) {
    if (ppPreviousState) *ppPreviousState = nullptr;
    if (!warned) {
      warned = true;
      warn_count++;
    }
  }
};

enum FeatureLevel : uint32_t {
  FL_9_1 = 0x9100, FL_9_2 = 0x9200, FL_9_3 = 0x9300,
  FL_10_0 = 0xa000, FL_10_1 = 0xa100, FL_11_0 = 0xb000, FL_11_1 = 0xb100,
  FL_12_0 = 0xc000, FL_BAD = 0xdead
};

static int select_feature_level(const FeatureLevel *levels, size_t count, FeatureLevel max_level, FeatureLevel *chosen_out) {
  if (!levels || count == 0) return -1;
  FeatureLevel chosen = FL_9_1;
  bool found = false;
  for (size_t i = 0; i < count; i++) {
    FeatureLevel lvl = levels[i];
    switch (lvl) {
    case FL_9_1: case FL_9_2: case FL_9_3:
    case FL_10_0: case FL_10_1: case FL_11_0: case FL_11_1:
      if (lvl <= max_level) { chosen = lvl; found = true; }
      break;
    default:
      break;
    }
    if (found) break;
  }
  if (!found) return -1;
  if (chosen_out) *chosen_out = chosen;
  return 0;
}

int main() {
  // 1. Real dxmt::BindingSet move constructor, move assignment, and self-move safety.
  {
    dxmt::BindingSet<SlotElem, 16> a;
    bool repl = false;
    a.bind(2, SlotElem{42, 16}, repl, true);
    assert(repl && a.test_bound(2) && a.test_dirty(2) && a.any_hazard());
    a.clear_dirty();
    assert(!a.any_dirty());

    dxmt::BindingSet<SlotElem, 16> b(std::move(a));
    assert(b.test_bound(2) && b.test_dirty(2) && b.any_hazard() && b[2].id == 42);
    assert(!a.any_bound() && !a.any_dirty() && !a.any_hazard());

    dxmt::BindingSet<SlotElem, 16> c;
    c = std::move(b);
    assert(c.test_bound(2) && c.test_dirty(2) && c.any_hazard() && c[2].id == 42);
    assert(!b.any_bound() && !b.any_dirty() && !b.any_hazard());

    auto *self_ptr = &c;
    c = std::move(*self_ptr);
    assert(c.test_bound(2) && c[2].id == 42);
  }

  // 2. Immediate context SwapDeviceContextState: swap to overlay state, restore game state, self-swap, null/foreign guards.
  {
    MiniImmediateContext ctx;
    bool repl = false;
    ctx.state.vbs.bind(0, SlotElem{100, 32}, repl, true);
    ctx.state.topology = 4;

    auto overlay_state = std::make_shared<MiniDeviceStateObject>(1);
    std::shared_ptr<MiniDeviceStateObject> saved_game_state;

    // Null pState is a safe no-op and zeroes ppPreviousState.
    saved_game_state = overlay_state;
    ctx.SwapDeviceContextState(nullptr, &saved_game_state);
    assert(saved_game_state == nullptr && ctx.resets == 0 && ctx.state.topology == 4);

    // Foreign-device state is rejected safely.
    auto foreign_state = std::make_shared<MiniDeviceStateObject>(2);
    ctx.SwapDeviceContextState(foreign_state, &saved_game_state);
    assert(saved_game_state == nullptr && ctx.resets == 0 && ctx.state.topology == 4);

    // Swap into fresh overlay state.
    ctx.SwapDeviceContextState(overlay_state, &saved_game_state);
    assert(saved_game_state != nullptr && saved_game_state != overlay_state);
    assert(ctx.resets == 1 && ctx.restores == 1);
    assert(ctx.state.topology == 0 && !ctx.state.vbs.any_bound());
    assert(saved_game_state->state.topology == 4 && saved_game_state->state.vbs.test_bound(0));

    // Overlay mutates its own bindings.
    ctx.state.vbs.bind(1, SlotElem{200, 64}, repl, false);
    ctx.state.topology = 5;

    // Self-swap returns same object without resetting/restoring.
    std::shared_ptr<MiniDeviceStateObject> prev_same;
    ctx.SwapDeviceContextState(overlay_state, &prev_same);
    assert(prev_same == overlay_state && ctx.resets == 1 && ctx.restores == 1 && ctx.state.topology == 5);

    // Restore original game state.
    std::shared_ptr<MiniDeviceStateObject> returned_overlay;
    ctx.SwapDeviceContextState(saved_game_state, &returned_overlay);
    assert(returned_overlay == overlay_state && ctx.resets == 2 && ctx.restores == 2);
    assert(ctx.state.topology == 4 && ctx.state.vbs.test_bound(0) && ctx.state.vbs[0].id == 100);
    assert(!ctx.state.vbs.test_bound(1));
    assert(overlay_state->state.topology == 5 && overlay_state->state.vbs.test_bound(1));
  }

  // 3. Deferred context SwapDeviceContextState: no-op, zeroes output, warns once.
  {
    MiniDeferredContext def;
    auto dummy = std::make_shared<MiniDeviceStateObject>(1);
    auto out = dummy;
    def.SwapDeviceContextState(dummy, &out);
    assert(out == nullptr && def.warn_count == 1);
    def.SwapDeviceContextState(dummy, &out);
    assert(out == nullptr && def.warn_count == 1);
  }

  // 4. CreateDeviceContextState feature-level selection.
  {
    FeatureLevel chosen = FL_9_1;
    assert(select_feature_level(nullptr, 1, FL_11_1, &chosen) == -1);
    const FeatureLevel empty_arr[] = {FL_11_1};
    assert(select_feature_level(empty_arr, 0, FL_11_1, &chosen) == -1);
    const FeatureLevel unsupported[] = {FL_12_0, FL_BAD};
    assert(select_feature_level(unsupported, 2, FL_11_1, &chosen) == -1);
    const FeatureLevel mixed[] = {FL_12_0, FL_11_1, FL_11_0};
    assert(select_feature_level(mixed, 3, FL_11_0, &chosen) == 0 && chosen == FL_11_0);
    assert(select_feature_level(mixed, 3, FL_11_1, &chosen) == 0 && chosen == FL_11_1);
  }

  puts("ok");
  return 0;
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "swap_ctx_state_checks.cpp"
            exe = Path(tmp) / "swap_ctx_state_checks"
            src.write_text(harness)
            subprocess.run(
                [
                    "/usr/bin/clang++", "-std=c++20", "-O2", "-Wall", "-Wextra", "-Werror",
                    f"-I{dxmt_src / 'dxmt'}",
                    f"-I{dxmt_src / 'util'}",
                    str(src),
                    "-o", str(exe),
                ],
                check=True,
            )
            self.assertEqual(subprocess.check_output([str(exe)], text=True).strip(), "ok")


if __name__ == "__main__":
    unittest.main()
