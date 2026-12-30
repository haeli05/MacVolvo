#!/usr/bin/env python3
"""Reconstruct and build the accepted DXMT patch against freshly built Wine tools."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import shutil

import sign_pe

ROOT=Path(__file__).resolve().parents[1]
BASE='c5dc3a0dfe9108e667da43de871324bd298c9c02'
HEADERS='9df86f2341616ef1888ae59919feaa6d4fad693d'
# NVIDIA's NVAPI headers (MIT), a submodule of the base, for DXMT's NVAPI stand-in.
NVAPI='d08488fcc82eef313b0464db37d2955709691e94'
# MetalFX upscaling (1.3): DXMT's DLSS stand-in is signed with Recall's own certificate.
SIGNING=ROOT/'runtime/signing/recall-nvngx'


def run(*args,**kwargs):return subprocess.run([str(a) for a in args],check=True,**kwargs)


def build(work,tools,jobs,signing=SIGNING):
    source=work/'dxmt-source';builddir=work/'dxmt-build';install=work/'dxmt-install'
    if not source.exists():run('git','clone','--no-checkout','https://github.com/NerRobDog/dxmt',source)
    current=subprocess.check_output(['git','-C',str(source),'rev-parse','HEAD'],text=True).strip()
    if current!=BASE:run('git','-C',source,'checkout','--detach',BASE)
    run('git','-C',source,'submodule','update','--init','--recursive')
    current=subprocess.check_output(['git','-C',str(source/'include/native/directx'),'rev-parse','HEAD'],text=True).strip()
    if current!=HEADERS:raise ValueError('DirectX header identity mismatch')
    current=subprocess.check_output(['git','-C',str(source/'external/nvapi'),'rev-parse','HEAD'],text=True).strip()
    if current!=NVAPI:raise ValueError('NVAPI header identity mismatch')
    if not (signing/sign_pe.KEY).is_file():raise ValueError(f'No signing certificate in {signing} (scripts/sign_pe.py create-certificate)')
    patch=ROOT/'patches/dxmt-v1-private.patch'
    if hashlib.sha256(patch.read_bytes()).hexdigest()!='5afcbde9512381c37e975450d08f7fd3cef1e8755739f1f5b4ae8f1563de5199':raise ValueError('Accepted renderer patch changed')
    check=subprocess.run(['git','apply','--check',str(patch)],cwd=source,capture_output=True)
    if check.returncode==0:run('git','apply',patch,cwd=source)
    else:run('git','apply','--reverse','--check',patch,cwd=source)
    # v1.0: the play-tested performance work (DXMT replay branch e873a90) on top.
    performance=ROOT/'patches/dxmt-v1-performance.patch'
    if hashlib.sha256(performance.read_bytes()).hexdigest()!='b119feb670a3e2ffe656159118e99a75abc5b9a8097e77096c512a01b81861f2':raise ValueError('Accepted performance patch changed')
    check=subprocess.run(['git','apply','--check',str(performance)],cwd=source,capture_output=True)
    if check.returncode==0:run('git','apply',performance,cwd=source)
    else:run('git','apply','--reverse','--check',performance,cwd=source)
    portable_patch=ROOT/'patches/dxmt-portable-metal.patch'
    check=subprocess.run(['git','apply','--check',str(portable_patch)],cwd=source,capture_output=True)
    if check.returncode==0:run('git','apply',portable_patch,cwd=source)
    else:run('git','apply','--reverse','--check',portable_patch,cwd=source)
    # 1.3: DLSS on MetalFX. Direct3D 12 entry points and NVIDIA's failure codes in the DLSS
    # stand-in, and a d3d12.dll whose device only answers NVIDIA Streamline's setup questions.
    # MetalFX writes the DLSS output with shader-write usage (the 1.2 compression keeps it from
    # render targets the game never writes as UAVs); jittered motion vectors lose the jitter change
    # (a pass macOS compiles at run time); the chosen mode is the floor of the dynamic range; and the
    # stand-in logs what the game passes. Sharpening after MetalFX (d3d11.metalfxSharpness, Recall's
    # Sharpening setting) is a contrast-adaptive pass, also compiled at run time.
    metalfx=ROOT/'patches/dxmt-metalfx-upscaling.patch'
    if hashlib.sha256(metalfx.read_bytes()).hexdigest()!='87ab3e3a74a1c140653d6d66cda6576049472c8999afab68bccc866e48028b17':raise ValueError('Accepted MetalFX patch changed')
    check=subprocess.run(['git','apply','--check',str(metalfx)],cwd=source,capture_output=True)
    if check.returncode==0:run('git','apply',metalfx,cwd=source)
    else:run('git','apply','--reverse','--check',metalfx,cwd=source)
    # DXMT issue #204: suballocate small DEFAULT constant-buffer renames from a shared page.
    cb_suballoc=ROOT/'patches/dxmt-default-cb-suballoc.patch'
    if hashlib.sha256(cb_suballoc.read_bytes()).hexdigest()!='6eaac267f0c96cf2b3c2ca157c8cff12fc31464b96b83ab6b8cf0d0c044ab3a9':raise ValueError('DEFAULT CB suballoc patch changed')
    check=subprocess.run(['git','apply','--check',str(cb_suballoc)],cwd=source,capture_output=True)
    if check.returncode==0:run('git','apply',cb_suballoc,cwd=source)
    else:run('git','apply','--reverse','--check',cb_suballoc,cwd=source)
    # CS2 combat optimizations: CPU-spike pacing backoff, single-parse shader IR + CS prepare +
    # in-memory AIR handover, 16/64 KB suballocation slabs + DEFAULT buffer renames, 1024 PSO cache.
    cs2_combat=ROOT/'patches/dxmt-cs2-combat-optimizations.patch'
    if hashlib.sha256(cs2_combat.read_bytes()).hexdigest()!='d9cf32b0632308204948669438479d60ea781383e4b803e584f3db9c9bf896e5':raise ValueError('CS2 combat optimizations patch changed')
    check=subprocess.run(['git','apply','--check',str(cs2_combat)],cwd=source,capture_output=True)
    if check.returncode==0:run('git','apply',cs2_combat,cwd=source)
    else:run('git','apply','--reverse','--check',cs2_combat,cwd=source)
    # Cross-game unified-memory, TBDR, & encoder performance optimizations (CS2 + Deadlock).
    unified_perf=ROOT/'patches/dxmt-unified-memory-and-encoder-perf.patch'
    if hashlib.sha256(unified_perf.read_bytes()).hexdigest()!='68b4fca68a827774f28e6188b520a9829c92c85305c5f3ee5460fb4c06a38f8b':raise ValueError('Unified-memory & encoder perf patch changed')
    check=subprocess.run(['git','apply','--check',str(unified_perf)],cwd=source,capture_output=True)
    if check.returncode==0:run('git','apply',unified_perf,cwd=source)
    else:run('git','apply','--reverse','--check',unified_perf,cwd=source)
    # Steam Overlay (build 1797451042+): implement ID3D11DeviceContext1::SwapDeviceContextState.
    swap_ctx_state=ROOT/'patches/dxmt-swap-device-context-state.patch'
    if hashlib.sha256(swap_ctx_state.read_bytes()).hexdigest()!='f8f38ca024cf3e5e4472ca58c4972567924be07a08b37facbb80dba847256386':raise ValueError('SwapDeviceContextState patch changed')
    check=subprocess.run(['git','apply','--check',str(swap_ctx_state)],cwd=source,capture_output=True)
    if check.returncode==0:run('git','apply',swap_ctx_state,cwd=source)
    else:run('git','apply','--reverse','--check',swap_ctx_state,cwd=source)
    # Late-game freeze & IOGPU residency-set fixes: opt-in MTLResidencySet, relaxed pool eviction,
    # nil-drawable & fence-bridge guard, slow-stall warnings, and 256 MB / 768 MB pipeline archive caps.
    residency_freeze=ROOT/'patches/dxmt-residency-and-freeze-fixes.patch'
    if hashlib.sha256(residency_freeze.read_bytes()).hexdigest()!='1fba4ed19fdc3e4c6befbbcdc0281dda0318c7926f93ccbda49276d2e5ef5dba':raise ValueError('Residency & freeze fixes patch changed')
    check=subprocess.run(['git','apply','--check',str(residency_freeze)],cwd=source,capture_output=True)
    if check.returncode==0:run('git','apply',residency_freeze,cwd=source)
    else:run('git','apply','--reverse','--check',residency_freeze,cwd=source)
    # Route winemetal execute_on_main through winemac.drv's OnMainThread FIFO so
    # canvas setup and fullscreen transitions stay strictly ordered with view/window ops.
    main_thread_order=ROOT/'patches/dxmt-winemetal-main-thread-order.patch'
    if hashlib.sha256(main_thread_order.read_bytes()).hexdigest()!='219afd720369cc2668186891a6a378bb4d399b98ab8282f8469b3a12fa8b9e88':raise ValueError('Winemetal main-thread order patch changed')
    check=subprocess.run(['git','apply','--check',str(main_thread_order)],cwd=source,capture_output=True)
    if check.returncode==0:run('git','apply',main_thread_order,cwd=source)
    else:run('git','apply','--reverse','--check',main_thread_order,cwd=source)
    # Source 2 (Deadlock + CS2) deferred-context hot-path parity, O(bound) state/clearState
    # reset, shared-lock L2 PSO cache lookups, and per-encoder useResources coalescing.
    source2_opt=ROOT/'patches/dxmt-source2-deferred-and-residency-opt.patch'
    if hashlib.sha256(source2_opt.read_bytes()).hexdigest()!='3169961ba6e2892cc7c3390c9cf4154b685abda9ae5a5b39dedcd31c545fb158':raise ValueError('Source 2 deferred/residency opt patch changed')
    check=subprocess.run(['git','apply','--check',str(source2_opt)],cwd=source,capture_output=True)
    if check.returncode==0:run('git','apply',source2_opt,cwd=source)
    else:run('git','apply','--reverse','--check',source2_opt,cwd=source)
    wrapper=source/'portable_metal.py'
    shutil.copy2(ROOT/'scripts/portable_metal.py',wrapper);wrapper.chmod(0o755)
    env=os.environ.copy();env.pop('DESTDIR',None)
    env['PATH']=':'.join([str(tools/'llvm-mingw-20251216-ucrt-macos-universal/bin'),str(tools/'python/bin'),'/usr/bin','/bin','/usr/sbin','/sbin'])
    meson=tools/'python/bin/meson'
    setup=[meson,'setup',builddir,source,'--cross-file',source/'build-win64.txt','--buildtype=release',
           '--prefix',install,'--strip','-Dnative_llvm_path='+str(tools/'clang+llvm-15.0.7-x86_64-apple-darwin21.0'),
           '-Dwine_build_path='+str(work/'wine-build'),'-Denable_tests=false','-Denable_nvapi=true',
           '-Denable_nvngx=true','-Denable_d3d12=false']
    if (builddir/'meson-private/coredata.dat').exists():setup.append('--reconfigure')
    run(*setup,env=env)
    run(meson,'compile','-C',builddir,'-j',jobs,env=env)
    run(meson,'install','-C',builddir,'--no-rebuild',env=env)
    # NVIDIA's NGX loader loads only a signed core DLL; signing follows winebuild --builtin.
    nvngx=install/'x86_64-windows/nvngx.dll'
    sign_pe.sign(signing,nvngx,nvngx)
    if not sign_pe.check(nvngx,signing):raise ValueError('nvngx.dll signature check failed')
    files={str(p.relative_to(install)):hashlib.sha256(p.read_bytes()).hexdigest()
           for p in install.rglob('*') if p.is_file()}
    (work/'dxmt-build-proof.json').write_text(json.dumps({'base':BASE,'headers':HEADERS,
        'patch_sha256':hashlib.sha256(patch.read_bytes()).hexdigest(),'files':files,
        'performance_patch_sha256':hashlib.sha256(performance.read_bytes()).hexdigest(),
        'metalfx_patch_sha256':hashlib.sha256(metalfx.read_bytes()).hexdigest(),'nvapi':NVAPI,
        'unified_perf_patch_sha256':hashlib.sha256(unified_perf.read_bytes()).hexdigest(),
        'swap_context_state_patch_sha256':hashlib.sha256(swap_ctx_state.read_bytes()).hexdigest(),
        'residency_freeze_fixes_patch_sha256':hashlib.sha256(residency_freeze.read_bytes()).hexdigest(),
        'winemetal_main_thread_order_patch_sha256':hashlib.sha256(main_thread_order.read_bytes()).hexdigest(),
        'source2_deferred_residency_opt_patch_sha256':hashlib.sha256(source2_opt.read_bytes()).hexdigest(),
        'nvngx_certificate_sha256':hashlib.sha256((signing/sign_pe.LEAF).read_bytes()).hexdigest(),
        'portable_metal_patch_sha256':hashlib.sha256(portable_patch.read_bytes()).hexdigest(),
        'portable_metal_wrapper_sha256':hashlib.sha256(wrapper.read_bytes()).hexdigest(),
        'developer_dir':env.get('DEVELOPER_DIR','xcode-select'),'sdkroot':env.get('SDKROOT','default'),
        'metal_cache':'used' if env.get('DXMT_METAL_CACHE') else 'none',
        'wine_build_tools':'fresh Phase 2 source build'},indent=2)+'\n')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--workspace',type=Path,required=True)
    p.add_argument('--toolchains',type=Path,default=ROOT/'runtime/toolchains');p.add_argument('--jobs',type=int,choices=range(1,5),default=2)
    a=p.parse_args();build(a.workspace.resolve(),a.toolchains.resolve(),a.jobs)
