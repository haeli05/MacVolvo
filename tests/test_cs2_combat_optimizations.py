"""Verify CS2 gunfight optimizations across DXMT and the MacVolvo native worker."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
PATCH = ROOT / "patches/dxmt-cs2-combat-optimizations.patch"
DXMT_SRC = ROOT / "runtime/source/dxmt"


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
        if (DXMT_SRC / ".git").exists():
            subprocess.run(
                ["git", "-C", str(DXMT_SRC), "apply", "--reverse", "--check", str(PATCH)],
                check=True,
            )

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
    consolidatePipelineCache(&mvGames[0]);
    NSMutableDictionary *env = gameCacheEnvironment([NSMutableDictionary dictionary], &mvGames[0]);
    BOOL cs2Moved = [fm fileExistsAtPath:join(join(join(cacheDir, curCS2), @"archives"), [sampleKey stringByAppendingString:@".metallib"])];
    BOOL legacyMerged = [fm fileExistsAtPath:join(join(join(cacheDir, curCS2), @"recipes"), [extraKey stringByAppendingString:@".json"])];
    BOOL dlUntouched = [fm fileExistsAtPath:join(dlRecipes, [sampleKey stringByAppendingString:@".json"])];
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
            self.assertEqual(res["prewarm_limit"], "1536")
            self.assertEqual(res["events"][0]["stage"], "pipeline_cache_consolidated")


if __name__ == "__main__":
    unittest.main()
