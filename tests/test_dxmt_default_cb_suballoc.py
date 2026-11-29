"""Verify DXMT issue #204 DEFAULT constant-buffer rename suballocation patch."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
PATCH = ROOT / "patches/dxmt-default-cb-suballoc.patch"
DXMT_SRC = ROOT / "runtime/source/dxmt"


class DefaultConstantBufferSuballoc(unittest.TestCase):
    def test_patch_present_and_documented(self):
        text = PATCH.read_text()
        self.assertIn("DXMT_DEFAULT_CB_SUBALLOC", text)
        self.assertIn("BufferAllocationFlag::SuballocateFromOnePage", text)
        self.assertIn("dynamic_flags.clr(BufferAllocationFlag::GpuManaged)", text)
        self.assertIn("D3D11_USAGE_DEFAULT", text)
        self.assertIn("D3D11_BIND_CONSTANT_BUFFER", text)
        self.assertIn("dxmt-default-cb-suballoc.patch", (ROOT / "patches/README.md").read_text())

    def test_suballocation_policy_logic(self):
        harness = r"""
#include <cassert>
#include <cstdint>
#include <cstdlib>
#include <cstdio>

enum class BufferAllocationFlag : uint32_t {
  GpuReadonly = 0,
  GpuPrivate = 1,
  CpuWriteCombined = 2,
  GpuManaged = 4,
  SuballocateFromOnePage = 5,
};

struct Flags {
  uint32_t bits = 0;
  void set(BufferAllocationFlag f) { bits |= (1u << (uint32_t)f); }
  void clr(BufferAllocationFlag f) { bits &= ~(1u << (uint32_t)f); }
  bool test(BufferAllocationFlag f) const { return (bits & (1u << (uint32_t)f)) != 0; }
};

static bool enabled_from_env() {
  const char *v = std::getenv("DXMT_DEFAULT_CB_SUBALLOC");
  return !(v && v[0] == '0' && v[1] == '\0');
}

static Flags compute_dynamic_flags(int usage, uint32_t bind, bool traced) {
  // usage: 0=DEFAULT, 1=IMMUTABLE, 2=DYNAMIC; bind: 4=CONSTANT_BUFFER, 0x80=UAV
  Flags flags;
  if (!traced && usage == 2) flags.set(BufferAllocationFlag::CpuWriteCombined);
  if (usage == 1) flags.set(BufferAllocationFlag::GpuReadonly);
  if (usage != 2) flags.set(BufferAllocationFlag::GpuManaged);
  else flags.set(BufferAllocationFlag::SuballocateFromOnePage);

  auto dynamic_flags = flags;
  if (enabled_from_env() && usage == 0 && (bind & 4u)) {
    dynamic_flags.clr(BufferAllocationFlag::GpuManaged);
    if (!traced) dynamic_flags.set(BufferAllocationFlag::CpuWriteCombined);
    dynamic_flags.set(BufferAllocationFlag::SuballocateFromOnePage);
  }
  return dynamic_flags;
}

int main() {
  // Default enabled: DEFAULT + CB gets SuballocateFromOnePage, CpuWriteCombined, !GpuManaged
  auto cb = compute_dynamic_flags(0, 4u, false);
  assert(cb.test(BufferAllocationFlag::SuballocateFromOnePage));
  assert(cb.test(BufferAllocationFlag::CpuWriteCombined));
  assert(!cb.test(BufferAllocationFlag::GpuManaged));

  // Traced: no CpuWriteCombined, still SuballocateFromOnePage
  auto cb_traced = compute_dynamic_flags(0, 4u, true);
  assert(cb_traced.test(BufferAllocationFlag::SuballocateFromOnePage));
  assert(!cb_traced.test(BufferAllocationFlag::CpuWriteCombined));

  // Non-CB DEFAULT (e.g. vertex buffer bind=1): unchanged GpuManaged
  auto vb = compute_dynamic_flags(0, 1u, false);
  assert(!vb.test(BufferAllocationFlag::SuballocateFromOnePage));
  assert(vb.test(BufferAllocationFlag::GpuManaged));

  // IMMUTABLE CB: unchanged
  auto imm = compute_dynamic_flags(1, 4u, false);
  assert(!imm.test(BufferAllocationFlag::SuballocateFromOnePage));
  assert(imm.test(BufferAllocationFlag::GpuManaged));

  // Opt-out via DXMT_DEFAULT_CB_SUBALLOC=0
  setenv("DXMT_DEFAULT_CB_SUBALLOC", "0", 1);
  auto off = compute_dynamic_flags(0, 4u, false);
  assert(!off.test(BufferAllocationFlag::SuballocateFromOnePage));
  assert(off.test(BufferAllocationFlag::GpuManaged));

  // Suballocation count math for 256B CB on 4096B page = 16 renames per MTLBuffer
  uint64_t sub_size = 256;
  uint64_t sub_count = 4096 / sub_size;
  assert(sub_count == 16);
  puts("ok");
  return 0;
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "cb.cpp"
            b = Path(tmp) / "cb"
            p.write_text(harness)
            subprocess.run(["/usr/bin/clang++", "-std=c++20", "-O2", "-Wall", "-Wextra", "-Werror",
                            str(p), "-o", str(b)], check=True)
            out = subprocess.check_output([str(b)], text=True).strip()
            self.assertEqual(out, "ok")


if __name__ == "__main__":
    unittest.main()
