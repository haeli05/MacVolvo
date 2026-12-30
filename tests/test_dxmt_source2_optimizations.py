#!/usr/bin/env python3
"""Unit tests and microbenchmarks for DXMT Source 2 deferred-context & residency optimizations."""
import hashlib
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
PATCH_PATH = ROOT / 'patches/dxmt-source2-deferred-and-residency-opt.patch'
BUILD_SCRIPT = ROOT / 'scripts/build_portable_dxmt.py'
DXMT_SOURCE = ROOT / 'runtime/source/dxmt'

DXMT_PATCH_CHAIN = [
    'patches/dxmt-v1-private.patch',
    'patches/dxmt-v1-performance.patch',
    'patches/dxmt-portable-metal.patch',
    'patches/dxmt-metalfx-upscaling.patch',
    'patches/dxmt-default-cb-suballoc.patch',
    'patches/dxmt-cs2-combat-optimizations.patch',
    'patches/dxmt-unified-memory-and-encoder-perf.patch',
    'patches/dxmt-swap-device-context-state.patch',
    'patches/dxmt-residency-and-freeze-fixes.patch',
    'patches/dxmt-winemetal-main-thread-order.patch',
    'patches/dxmt-source2-deferred-and-residency-opt.patch',
]


class TestDXMTSource2Optimizations(unittest.TestCase):
    def test_patch_sha256_and_clean_apply(self):
        self.assertTrue(PATCH_PATH.is_file(), f'Missing patch: {PATCH_PATH}')
        actual_sha = hashlib.sha256(PATCH_PATH.read_bytes()).hexdigest()
        script_text = BUILD_SCRIPT.read_text()
        m = re.search(
            r"source2_opt=ROOT/'patches/dxmt-source2-deferred-and-residency-opt\.patch'\s+"
            r"if hashlib\.sha256\(source2_opt\.read_bytes\(\)\)\.hexdigest\(\)!='([0-9a-f]{64})'",
            script_text,
        )
        self.assertIsNotNone(m, 'build_portable_dxmt.py must pin source2_opt patch SHA-256')
        self.assertEqual(actual_sha, m.group(1))
        self.assertIn("'source2_deferred_residency_opt_patch_sha256'", script_text)

        if not (DXMT_SOURCE / '.git').exists():
            self.skipTest('runtime/source/dxmt git repo not present')

        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / 'dxmt'
            subprocess.run(
                ['git', 'clone', '--no-checkout', str(DXMT_SOURCE), str(repo)],
                check=True,
                capture_output=True,
            )
            subprocess.run(
                ['git', '-C', str(repo), 'checkout', '--detach', 'c5dc3a0dfe9108e667da43de871324bd298c9c02'],
                check=True,
                capture_output=True,
            )
            for rel in DXMT_PATCH_CHAIN:
                res = subprocess.run(
                    ['git', 'apply', str(ROOT / rel)],
                    cwd=repo,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(res.returncode, 0, f'Patch {rel} failed to apply: {res.stderr}')

    def test_generation_ptr_map_correctness_and_benchmark(self):
        cpp = r'''
#include <cassert>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <unordered_map>
#include <utility>
#include <vector>

#define unlikely(x) __builtin_expect(!!(x), 0)

template <typename KeyPtr, typename Value>
class GenerationPtrMap {
  struct Slot {
    KeyPtr key = nullptr;
    uint32_t gen = 0;
    Value value{};
  };

  std::vector<Slot> slots_;
  size_t size_ = 0;
  uint32_t current_gen_ = 1;

  static size_t
  hash_ptr(KeyPtr k) noexcept {
    uintptr_t x = reinterpret_cast<uintptr_t>(k);
    x = (x >> 4) * 11400714819323198485ull;
    return static_cast<size_t>(x ^ (x >> 32));
  }

  void
  rehash(size_t new_cap) {
    std::vector<Slot> next(new_cap);
    const size_t mask = new_cap - 1;
    for (const auto &s : slots_) {
      if (s.gen == current_gen_ && s.key != nullptr) {
        size_t idx = hash_ptr(s.key) & mask;
        while (next[idx].gen == 1)
          idx = (idx + 1) & mask;
        next[idx] = {s.key, 1, s.value};
      }
    }
    slots_ = std::move(next);
    current_gen_ = 1;
  }

public:
  Value *
  find_ptr(KeyPtr k) noexcept {
    if (size_ == 0 || !k)
      return nullptr;
    const size_t mask = slots_.size() - 1;
    size_t idx = hash_ptr(k) & mask;
    for (;;) {
      auto &s = slots_[idx];
      if (s.gen != current_gen_)
        return nullptr;
      if (s.key == k)
        return &s.value;
      idx = (idx + 1) & mask;
    }
  }

  std::pair<Value *, bool>
  insert_or_find(KeyPtr k, const Value &initial) {
    if (slots_.empty()) {
      slots_.resize(64);
    } else if (size_ > 0) {
      const size_t mask = slots_.size() - 1;
      size_t idx = hash_ptr(k) & mask;
      for (;;) {
        auto &s = slots_[idx];
        if (s.gen != current_gen_)
          break;
        if (s.key == k)
          return {&s.value, false};
        idx = (idx + 1) & mask;
      }
    }
    if ((size_ + 1) * 10 > slots_.size() * 7)
      rehash(slots_.size() * 2);
    const size_t mask = slots_.size() - 1;
    size_t idx = hash_ptr(k) & mask;
    while (slots_[idx].gen == current_gen_)
      idx = (idx + 1) & mask;
    slots_[idx] = {k, current_gen_, initial};
    ++size_;
    return {&slots_[idx].value, true};
  }

  void
  clear() noexcept {
    if (size_ == 0)
      return;
    size_ = 0;
    if (unlikely(++current_gen_ == 0)) {
      for (auto &s : slots_)
        s.gen = 0;
      current_gen_ = 1;
    }
  }

  size_t size() const noexcept { return size_; }
  size_t capacity() const noexcept { return slots_.size(); }
  void force_gen_for_test(uint32_t g) noexcept {
    for (auto &s : slots_) {
      if (s.gen == current_gen_) s.gen = g;
    }
    current_gen_ = g;
  }
};

struct Val {
  void *alloc;
  uint32_t id;
  uint32_t sub;
};

int main() {
  GenerationPtrMap<void *, Val> m;
  assert(m.find_ptr(reinterpret_cast<void *>(0x1000)) == nullptr);
  assert(m.find_ptr(nullptr) == nullptr);

  // Insertions, updates, and growth past 64 -> 128 -> 256 -> 512.
  std::vector<void *> keys;
  for (uintptr_t i = 1; i <= 300; i++) {
    void *k = reinterpret_cast<void *>(0x100000 + i * 64);
    keys.push_back(k);
    auto [p, ins] = m.insert_or_find(k, Val{k, uint32_t(i), 0});
    assert(ins && p->id == i);
    auto [p2, ins2] = m.insert_or_find(k, Val{nullptr, 999, 999});
    assert(!ins2 && p2 == p && p2->id == i);
    p2->sub = uint32_t(i * 3);
  }
  assert(m.size() == 300);
  assert(m.capacity() >= 512);
  for (size_t i = 0; i < keys.size(); i++) {
    auto *v = m.find_ptr(keys[i]);
    assert(v != nullptr && v->id == i + 1 && v->sub == (i + 1) * 3);
  }

  // O(1) clear retains capacity and invalidates all prior entries.
  size_t cap_before = m.capacity();
  m.clear();
  assert(m.size() == 0 && m.capacity() == cap_before);
  for (void *k : keys) {
    assert(m.find_ptr(k) == nullptr);
  }

  // Generation 32-bit wraparound test.
  void *kwrap = reinterpret_cast<void *>(0x200040);
  m.insert_or_find(kwrap, Val{kwrap, 42, 7});
  m.force_gen_for_test(0xffffffffu);
  assert(m.find_ptr(kwrap) != nullptr && m.find_ptr(kwrap)->id == 42);
  m.clear(); // wraps 0xffffffff -> 0 -> resets all slots to 0 and gen to 1
  assert(m.find_ptr(kwrap) == nullptr);
  auto [pw, insw] = m.insert_or_find(kwrap, Val{kwrap, 99, 1});
  assert(insw && pw->id == 99);
  m.clear();

  // Microbenchmark: 1,000 simulated command lists x 48 dynamic buffers x 8 maps/buffer.
  constexpr int kCmdLists = 1000;
  constexpr int kBuffers = 48;
  std::vector<void *> bufs(kBuffers);
  for (int i = 0; i < kBuffers; i++)
    bufs[i] = reinterpret_cast<void *>(0x7f0000000000ull + size_t(i + 1) * 128);

  GenerationPtrMap<void *, Val> fast_map;
  uint64_t sink1 = 0;
  auto t0 = std::chrono::steady_clock::now();
  for (int cl = 0; cl < kCmdLists; cl++) {
    for (int i = 0; i < kBuffers; i++) {
      auto [p, ins] = fast_map.insert_or_find(bufs[i], Val{bufs[i], uint32_t(i), 0});
      p->sub = 1;
      for (int r = 0; r < 7; r++) {
        auto *f = fast_map.find_ptr(bufs[i]);
        f->sub++;
        sink1 += f->sub;
      }
    }
    fast_map.clear();
  }
  auto t1 = std::chrono::steady_clock::now();

  std::unordered_map<void *, Val> std_map;
  uint64_t sink2 = 0;
  auto t2 = std::chrono::steady_clock::now();
  for (int cl = 0; cl < kCmdLists; cl++) {
    for (int i = 0; i < kBuffers; i++) {
      auto [it, ins] = std_map.emplace(bufs[i], Val{bufs[i], uint32_t(i), 0});
      it->second.sub = 1;
      for (int r = 0; r < 7; r++) {
        auto fit = std_map.find(bufs[i]);
        fit->second.sub++;
        sink2 += fit->second.sub;
      }
    }
    std_map.clear();
  }
  auto t3 = std::chrono::steady_clock::now();

  assert(sink1 == sink2);
  double us_fast = std::chrono::duration<double, std::micro>(t1 - t0).count();
  double us_std = std::chrono::duration<double, std::micro>(t3 - t2).count();
  std::printf("GEN_MAP_US=%.1f STD_MAP_US=%.1f SPEEDUP=%.2fx\n", us_fast, us_std, us_std / us_fast);
  return 0;
}
'''
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / 'test_gen_map.cpp'
            exe = Path(td) / 'test_gen_map'
            src.write_text(cpp)
            subprocess.run(['/usr/bin/clang++', '-std=c++20', '-O2', str(src), '-o', str(exe)], check=True)
            out = subprocess.check_output([str(exe)], text=True).strip()
            self.assertIn('SPEEDUP=', out)
            print(f'\n[GenerationPtrMap] {out}')

    def test_bitmask_clear_state_and_binding_set_reset_equivalence(self):
        cpp = r'''
#include <array>
#include <cassert>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <random>

struct DummyRc {
  uintptr_t ptr = 0;
  bool operator==(const DummyRc &) const = default;
};

struct VBuf { DummyRc buffer; unsigned offset = 0; unsigned stride = 0; bool operator==(const VBuf &) const = default; };
struct CBuf { DummyRc buffer; unsigned offset = 0; bool operator==(const CBuf &) const = default; };
struct Samp { DummyRc sampler; bool operator==(const Samp &) const = default; };
struct ResView { uint64_t viewId = 0; uint64_t altViewId = 0; DummyRc buffer; DummyRc texture; uint64_t slice = 0; bool operator==(const ResView &) const = default; };
struct UAVView { uint64_t viewId = 0; uint64_t altViewId = 0; DummyRc buffer; DummyRc texture; DummyRc counter; uint64_t slice = 0; bool operator==(const UAVView &) const = default; };
struct SOBuf { DummyRc buffer; uint64_t offset = 0; DummyRc counter; bool operator==(const SOBuf &) const = default; };

struct EncState {
  std::array<VBuf, 32> vbuf{};
  DummyRc ibuf{};
  std::array<CBuf, 84> cbuf{};
  std::array<Samp, 96> sampler{};
  std::array<ResView, 768> resview{};
  std::array<UAVView, 64> om_uav{};
  std::array<UAVView, 64> cs_uav{};
  std::array<SOBuf, 4> so{};

  uint32_t vbuf_mask = 0;
  uint64_t cbuf_mask[2] = {};
  uint64_t sampler_mask[2] = {};
  uint64_t resview_mask[12] = {};
  uint64_t om_uav_mask = 0;
  uint64_t cs_uav_mask = 0;
  uint32_t so_mask = 0;

  void bindVB(unsigned s, uintptr_t p, unsigned off, unsigned st) { vbuf[s] = {{p}, off, st}; vbuf_mask |= (1u << s); }
  void bindCB(unsigned idx, uintptr_t p, unsigned off) { cbuf[idx] = {{p}, off}; cbuf_mask[idx >> 6] |= (1ull << (idx & 63)); }
  void bindSamp(unsigned idx, uintptr_t p) { sampler[idx] = {{p}}; sampler_mask[idx >> 6] |= (1ull << (idx & 63)); }
  void bindRV(unsigned idx, uintptr_t p, uint64_t vid) { resview[idx] = {vid, 0, {p}, {}, 123}; resview_mask[idx >> 6] |= (1ull << (idx & 63)); }
  void bindOmUav(unsigned s, uintptr_t p) { om_uav[s] = {1, 0, {p}, {}, {p + 1}, 5}; om_uav_mask |= (1ull << s); }
  void bindCsUav(unsigned s, uintptr_t p) { cs_uav[s] = {2, 0, {}, {p}, {}, 0}; cs_uav_mask |= (1ull << s); }
  void bindSO(unsigned s, uintptr_t p, uint64_t off) { so[s] = {{p}, off, {p + 2}}; so_mask |= (1u << s); }

  void clearFast() {
    for (uint32_t m = vbuf_mask; m;) { unsigned s = __builtin_ctz(m); m &= m - 1; vbuf[s] = {}; }
    vbuf_mask = 0;
    if (ibuf.ptr) ibuf = {};
    for (unsigned q = 0; q < 2; q++) {
      for (uint64_t m = cbuf_mask[q]; m;) { unsigned b = __builtin_ctzll(m); m &= m - 1; cbuf[q * 64 + b] = {}; }
      cbuf_mask[q] = 0;
    }
    for (unsigned q = 0; q < 2; q++) {
      for (uint64_t m = sampler_mask[q]; m;) { unsigned b = __builtin_ctzll(m); m &= m - 1; sampler[q * 64 + b] = {}; }
      sampler_mask[q] = 0;
    }
    for (unsigned q = 0; q < 12; q++) {
      for (uint64_t m = resview_mask[q]; m;) { unsigned b = __builtin_ctzll(m); m &= m - 1; resview[q * 64 + b] = {}; }
      resview_mask[q] = 0;
    }
    for (uint64_t m = om_uav_mask; m;) { unsigned b = __builtin_ctzll(m); m &= m - 1; om_uav[b] = {}; }
    om_uav_mask = 0;
    for (uint64_t m = cs_uav_mask; m;) { unsigned b = __builtin_ctzll(m); m &= m - 1; cs_uav[b] = {}; }
    cs_uav_mask = 0;
    for (uint32_t m = so_mask; m;) { unsigned s = __builtin_ctz(m); m &= m - 1; so[s] = {}; }
    so_mask = 0;
  }

  void clearFull() {
    vbuf = {{}};
    ibuf = {};
    cbuf = {{}};
    sampler = {{}};
    resview = {{}};
    om_uav = {{}};
    cs_uav = {{}};
    so = {{}};
    vbuf_mask = 0;
    cbuf_mask[0] = cbuf_mask[1] = 0;
    sampler_mask[0] = sampler_mask[1] = 0;
    std::memset(resview_mask, 0, sizeof(resview_mask));
    om_uav_mask = 0;
    cs_uav_mask = 0;
    so_mask = 0;
  }

  bool equalArrays(const EncState &o) const {
    return vbuf == o.vbuf && ibuf == o.ibuf && cbuf == o.cbuf && sampler == o.sampler &&
           resview == o.resview && om_uav == o.om_uav && cs_uav == o.cs_uav && so == o.so;
  }
};

int main() {
  std::mt19937_64 rng(0xC52DEAD10C4ull);
  EncState a{}, b{}, zero{};

  // Randomized equivalence test across 200 iterations.
  for (int iter = 0; iter < 200; iter++) {
    int n = 1 + int(rng() % 24);
    for (int i = 0; i < n; i++) {
      unsigned vb = rng() % 32; a.bindVB(vb, 0x100 + i, i * 4, 16); b.bindVB(vb, 0x100 + i, i * 4, 16);
      unsigned cb = rng() % 84; a.bindCB(cb, 0x200 + i, i * 16); b.bindCB(cb, 0x200 + i, i * 16);
      unsigned sp = rng() % 96; a.bindSamp(sp, 0x300 + i); b.bindSamp(sp, 0x300 + i);
      unsigned rv = rng() % 768; a.bindRV(rv, 0x400 + i, i + 1); b.bindRV(rv, 0x400 + i, i + 1);
      unsigned ou = rng() % 64; a.bindOmUav(ou, 0x500 + i); b.bindOmUav(ou, 0x500 + i);
      unsigned cu = rng() % 64; a.bindCsUav(cu, 0x600 + i); b.bindCsUav(cu, 0x600 + i);
      unsigned so = rng() % 4; a.bindSO(so, 0x700 + i, i * 8); b.bindSO(so, 0x700 + i, i * 8);
    }
    a.ibuf = {0x999}; b.ibuf = {0x999};
    a.clearFast();
    b.clearFull();
    assert(a.equalArrays(b));
    assert(a.equalArrays(zero));
  }

  // Benchmark: 5,000 command lists with typical ~20 bound slots.
  constexpr int kIters = 5000;
  auto t0 = std::chrono::steady_clock::now();
  for (int it = 0; it < kIters; it++) {
    for (unsigned s = 0; s < 4; s++) a.bindVB(s, 0x100 + s, 0, 32);
    for (unsigned s = 0; s < 6; s++) a.bindCB(s, 0x200 + s, 0);
    for (unsigned s = 0; s < 4; s++) a.bindSamp(16 + s, 0x300 + s);
    for (unsigned s = 0; s < 8; s++) a.bindRV(128 + s, 0x400 + s, s + 1);
    a.clearFast();
  }
  auto t1 = std::chrono::steady_clock::now();

  auto t2 = std::chrono::steady_clock::now();
  for (int it = 0; it < kIters; it++) {
    for (unsigned s = 0; s < 4; s++) b.bindVB(s, 0x100 + s, 0, 32);
    for (unsigned s = 0; s < 6; s++) b.bindCB(s, 0x200 + s, 0);
    for (unsigned s = 0; s < 4; s++) b.bindSamp(16 + s, 0x300 + s);
    for (unsigned s = 0; s < 8; s++) b.bindRV(128 + s, 0x400 + s, s + 1);
    b.clearFull();
  }
  auto t3 = std::chrono::steady_clock::now();

  double us_fast = std::chrono::duration<double, std::micro>(t1 - t0).count();
  double us_full = std::chrono::duration<double, std::micro>(t3 - t2).count();
  std::printf("CLEAR_FAST_US=%.1f CLEAR_FULL_US=%.1f SPEEDUP=%.2fx\n", us_fast, us_full, us_full / us_fast);
  return 0;
}
'''
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / 'test_clear_state.cpp'
            exe = Path(td) / 'test_clear_state'
            src.write_text(cpp)
            subprocess.run(['/usr/bin/clang++', '-std=c++20', '-O2', str(src), '-o', str(exe)], check=True)
            out = subprocess.check_output([str(exe)], text=True).strip()
            self.assertIn('SPEEDUP=', out)
            print(f'\n[Bitmask clearState] {out}')

    def test_winemetal_useresource_coalescer_invariants(self):
        c_code = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

typedef uint64_t obj_handle_t;
enum {
  U_READ = 1,
  U_WRITE = 2,
  S_VERTEX = 1,
  S_FRAGMENT = 2,
  S_OBJECT = 8,
};

enum EventKind { EV_USE_ONE, EV_USE_MANY, EV_DRAW, EV_BARRIER, EV_FENCE, EV_ICB, EV_END };
struct Event {
  enum EventKind kind;
  uint32_t count;
  uint8_t usage;
  uint8_t stages;
  obj_handle_t first_res;
};

static struct Event g_events[512];
static int g_ev_count = 0;

static void record_one(obj_handle_t r, uint8_t u, uint8_t s) {
  g_events[g_ev_count++] = (struct Event){EV_USE_ONE, 1, u, s, r};
}
static void record_many(const obj_handle_t *arr, uint32_t cnt, uint8_t u, uint8_t s) {
  g_events[g_ev_count++] = (struct Event){EV_USE_MANY, cnt, u, s, arr[0]};
}

enum CmdKind { CMD_USE, CMD_DRAW, CMD_BARRIER, CMD_FENCE, CMD_ICB, CMD_END };
struct Cmd {
  enum CmdKind kind;
  obj_handle_t res;
  uint8_t usage;
  uint8_t stages;
};

static void run_render_sim(const struct Cmd *cmds, int n, bool end_on_finish) {
  struct { obj_handle_t res; uint8_t usage; uint8_t stages; } res_seen[256] = {{0}};
  obj_handle_t ur_vs[64], ur_fs[64], ur_vs_fs[64];
  uint32_t ur_vs_c = 0, ur_fs_c = 0, ur_vs_fs_c = 0;

#define FLUSH_B(arr, cnt, u, s) do { \
    if ((cnt) == 1) { record_one((arr)[0], (u), (s)); (cnt) = 0; } \
    else if ((cnt) > 1) { record_many((arr), (cnt), (u), (s)); (cnt) = 0; } \
  } while (0)
#define FLUSH_ALL() do { \
    FLUSH_B(ur_vs, ur_vs_c, U_READ, S_VERTEX); \
    FLUSH_B(ur_fs, ur_fs_c, U_READ, S_FRAGMENT); \
    FLUSH_B(ur_vs_fs, ur_vs_fs_c, U_READ, S_VERTEX | S_FRAGMENT); \
  } while (0)

  for (int i = 0; i < n; i++) {
    const struct Cmd *c = &cmds[i];
    switch (c->kind) {
    case CMD_USE: {
      if (c->res == 0) break;
      uint32_t idx = (uint32_t)((((uintptr_t)c->res >> 4) ^ ((uintptr_t)c->res >> 13)) & 255u);
      if (res_seen[idx].res == c->res) {
        if ((res_seen[idx].usage & c->usage) == c->usage && (res_seen[idx].stages & c->stages) == c->stages)
          break;
        res_seen[idx].usage |= c->usage;
        res_seen[idx].stages |= c->stages;
      } else {
        res_seen[idx].res = c->res;
        res_seen[idx].usage = c->usage;
        res_seen[idx].stages = c->stages;
      }
      if (c->usage == U_READ && c->stages == S_VERTEX) {
        ur_vs[ur_vs_c++] = c->res;
        if (ur_vs_c == 64) FLUSH_B(ur_vs, ur_vs_c, U_READ, S_VERTEX);
      } else if (c->usage == U_READ && c->stages == S_FRAGMENT) {
        ur_fs[ur_fs_c++] = c->res;
        if (ur_fs_c == 64) FLUSH_B(ur_fs, ur_fs_c, U_READ, S_FRAGMENT);
      } else if (c->usage == U_READ && c->stages == (S_VERTEX | S_FRAGMENT)) {
        ur_vs_fs[ur_vs_fs_c++] = c->res;
        if (ur_vs_fs_c == 64) FLUSH_B(ur_vs_fs, ur_vs_fs_c, U_READ, S_VERTEX | S_FRAGMENT);
      } else {
        record_one(c->res, c->usage, c->stages);
      }
      break;
    }
    case CMD_DRAW: FLUSH_ALL(); g_events[g_ev_count++] = (struct Event){EV_DRAW, 0, 0, 0, 0}; break;
    case CMD_BARRIER: FLUSH_ALL(); g_events[g_ev_count++] = (struct Event){EV_BARRIER, 0, 0, 0, 0}; break;
    case CMD_FENCE: FLUSH_ALL(); g_events[g_ev_count++] = (struct Event){EV_FENCE, 0, 0, 0, 0}; break;
    case CMD_ICB:
      FLUSH_ALL();
      memset(res_seen, 0, sizeof(res_seen));
      g_events[g_ev_count++] = (struct Event){EV_ICB, 0, 0, 0, 0};
      break;
    case CMD_END:
      FLUSH_ALL();
      g_events[g_ev_count++] = (struct Event){EV_END, 0, 0, 0, 0};
      return;
    }
  }
  FLUSH_ALL();
  if (end_on_finish) g_events[g_ev_count++] = (struct Event){EV_END, 0, 0, 0, 0};
#undef FLUSH_ALL
#undef FLUSH_B
}

int main(void) {
  // 1. Duplicate elimination, stage upgrade (VS -> VS|FS), usage upgrade (Read -> Read|Write),
  //    barrier/fence/ICB flush & filter reset, and chunk-exit flush with end_on_finish=false.
  struct Cmd seq[] = {
    {CMD_USE, 0x1000, U_READ, S_VERTEX},
    {CMD_USE, 0x1000, U_READ, S_VERTEX},               // duplicate -> dropped
    {CMD_USE, 0x2000, U_READ, S_FRAGMENT},
    {CMD_USE, 0x3000, U_READ, S_VERTEX},
    {CMD_USE, 0x1000, U_READ, S_VERTEX | S_FRAGMENT},  // stage upgrade -> emitted
    {CMD_USE, 0x1000, U_READ, S_FRAGMENT},             // already covered -> dropped
    {CMD_USE, 0x2000, U_READ | U_WRITE, S_FRAGMENT},   // usage upgrade -> immediate emit
    {CMD_DRAW, 0, 0, 0},
    {CMD_USE, 0x1000, U_READ, S_VERTEX},               // still seen -> dropped
    {CMD_ICB, 0, 0, 0},                                // resets filter!
    {CMD_USE, 0x1000, U_READ, S_VERTEX},               // must emit again after ICB!
    {CMD_BARRIER, 0, 0, 0},
    {CMD_USE, 0x4000, U_READ, S_FRAGMENT},             // flushed on chunk exit (end_on_finish=false)
  };
  g_ev_count = 0;
  run_render_sim(seq, (int)(sizeof(seq) / sizeof(seq[0])), false);
  // Expected order:
  // 0: EV_USE_ONE (0x2000, R|W, FS) [immediate]
  // 1: EV_USE_MANY (2: 0x1000, 0x3000, R, VS) [pre-draw flush]
  // 2: EV_USE_ONE (0x2000, R, FS) [pre-draw flush]
  // 3: EV_USE_ONE (0x1000, R, VS|FS) [pre-draw flush]
  // 4: EV_DRAW
  // 5: EV_ICB
  // 6: EV_USE_ONE (0x1000, R, VS) [pre-barrier flush after ICB reset]
  // 7: EV_BARRIER
  // 8: EV_USE_ONE (0x4000, R, FS) [chunk exit flush even when end_on_finish=false]
  assert(g_ev_count == 9);
  assert(g_events[0].kind == EV_USE_ONE && g_events[0].first_res == 0x2000 && g_events[0].usage == (U_READ | U_WRITE));
  assert(g_events[1].kind == EV_USE_MANY && g_events[1].count == 2 && g_events[1].stages == S_VERTEX);
  assert(g_events[2].kind == EV_USE_ONE && g_events[2].first_res == 0x2000 && g_events[2].stages == S_FRAGMENT);
  assert(g_events[3].kind == EV_USE_ONE && g_events[3].first_res == 0x1000 && g_events[3].stages == (S_VERTEX | S_FRAGMENT));
  assert(g_events[4].kind == EV_DRAW);
  assert(g_events[5].kind == EV_ICB);
  assert(g_events[6].kind == EV_USE_ONE && g_events[6].first_res == 0x1000);
  assert(g_events[7].kind == EV_BARRIER);
  assert(g_events[8].kind == EV_USE_ONE && g_events[8].first_res == 0x4000);

  // 2. 64-element bucket overflow test: 70 distinct FS resources before 1 draw -> 64 + 6.
  struct Cmd overflow[71];
  for (int i = 0; i < 70; i++) {
    overflow[i] = (struct Cmd){CMD_USE, 0x100000ull + (uint64_t)i * 64, U_READ, S_FRAGMENT};
  }
  overflow[70] = (struct Cmd){CMD_DRAW, 0, 0, 0};
  g_ev_count = 0;
  run_render_sim(overflow, 71, true);
  assert(g_ev_count == 4);
  assert(g_events[0].kind == EV_USE_MANY && g_events[0].count == 64);
  assert(g_events[1].kind == EV_USE_MANY && g_events[1].count == 6);
  assert(g_events[2].kind == EV_DRAW);
  assert(g_events[3].kind == EV_END);

  printf("COALESCER_OK events_seq=%d events_overflow=%d\n", 9, g_ev_count);
  return 0;
}
'''
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / 'test_coalescer.c'
            exe = Path(td) / 'test_coalescer'
            src.write_text(c_code)
            subprocess.run(['/usr/bin/clang', '-O2', str(src), '-o', str(exe)], check=True)
            out = subprocess.check_output([str(exe)], text=True).strip()
            self.assertIn('COALESCER_OK', out)
            print(f'\n[UseResource Coalescer] {out}')


if __name__ == '__main__':
    unittest.main()
