#!/usr/bin/env python3
"""Build MacVolvo.app v2.0 — powered by metalsharp/mast (Rosetta 2 + Mullion).

Embeds mast.framework (from Mast-1.0.40-x86_64.dmg), links directly against it via
MastBridge.m + MacVolvoMastApp.swift, mounts existing MacVolvo v1.x Steam libraries
via mast_container_grant() with zero redownload (or installs Steam cleanly for new
users), and patches mast-host-own*.app with com.apple.security.device.audio-input so
in-game voice chat works under Hardened Runtime.
"""
import argparse
from pathlib import Path
import plistlib
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
APP_NAME = 'MacVolvo'
BUNDLE_ID = 'app.macvolvo.launcher'
APP_VERSION = '2.0.0'
APP_BUILD = '27'
ENTITLEMENTS = {
    'com.apple.security.device.audio-input': True,
    'com.apple.security.cs.disable-library-validation': True,
}
HELPER_ENTITLEMENTS = {
    'com.apple.security.cs.allow-jit': True,
    'com.apple.security.cs.allow-unsigned-executable-memory': True,
    'com.apple.security.device.audio-input': True,
}
MICROPHONE_USAGE = 'Voice chat in Counter-Strike 2 and Deadlock uses your microphone.'


def run(*args):
    print('+', ' '.join(str(a) for a in args), flush=True)
    subprocess.run([str(a) for a in args], check=True)


def build(output: Path, mast_framework: Path, identity: str | None = None):
    if not (mast_framework / 'Versions/Current/mast').exists():
        raise SystemExit(f'mast.framework not found at {mast_framework}')
    if output.exists():
        shutil.rmtree(output)

    contents = output / 'Contents'
    macos = contents / 'MacOS'
    frameworks = contents / 'Frameworks'
    resources = contents / 'Resources'
    for d in (macos, frameworks, resources):
        d.mkdir(parents=True, exist_ok=True)

    # Detect framework architecture (x86_64 for Rosetta 2 build, arm64 for native JIT build).
    archs = subprocess.check_output(
        ['/usr/bin/lipo', '-archs', str(mast_framework / 'Versions/Current/mast')],
        text=True,
    ).split()
    arch = 'x86_64' if 'x86_64' in archs and 'arm64' not in archs else 'arm64'
    min_macos = '15.0' if arch == 'x86_64' else '27.0'

    # Embed mast.framework preserving symlinks and original signatures.
    embedded_fw = frameworks / 'mast.framework'
    run('/usr/bin/ditto', mast_framework, embedded_fw)

    # Compile Objective-C MastBridge.m and Swift UI against mast.framework headers.
    with tempfile.TemporaryDirectory(prefix='macvolvo-v2-build-') as tmp:
        tmp_path = Path(tmp)
        bridge_obj = tmp_path / 'MastBridge.o'
        run(
            '/usr/bin/clang',
            '-fobjc-arc',
            '-O2',
            '-ffile-prefix-map=' + str(ROOT) + '=/macvolvo-source',
            '-arch', arch,
            '-mmacosx-version-min=' + min_macos,
            '-F', str(frameworks),
            '-I', str(embedded_fw / 'Headers'),
            '-c', str(ROOT / 'app-mast/MastBridge.m'),
            '-o', str(bridge_obj),
        )
        run(
            '/usr/bin/swiftc',
            '-file-prefix-map', str(ROOT) + '=/macvolvo-source',
            '-O',
            '-target', f'{arch}-apple-macos{min_macos}',
            '-parse-as-library',
            '-import-objc-header', str(ROOT / 'app-mast/MastBridge.h'),
            '-F', str(frameworks),
            '-framework', 'mast',
            '-Xlinker', '-rpath', '-Xlinker', '@executable_path/../Frameworks',
            str(ROOT / 'app-mast/MacVolvoMastApp.swift'),
            str(ROOT / 'app/Sources/LaunchSplash.swift'),
            str(ROOT / 'app/Sources/Microphone.swift'),
            str(bridge_obj),
            '-o', str(macos / APP_NAME),
        )

        # Copy Fraunces fonts, launch splash media, licenses, and AppIcon.icns.
        shutil.copytree(ROOT / 'app/Resources/Fonts', resources / 'Fonts')
        for media in ('gaben.jpg', 'volvo.mp3'):
            shutil.copy2(ROOT / 'app/Resources' / media, resources / media)
        for doc, dest_name in (
            ('LICENSE', 'PROJECT-LICENSE.txt'),
            ('NOTICE', 'NOTICE.txt'),
            ('THIRD_PARTY_NOTICES.md', 'THIRD-PARTY-NOTICES.txt'),
        ):
            shutil.copy2(ROOT / doc, resources / dest_name)
        iconset = tmp_path / 'AppIcon.iconset'
        run('/usr/bin/swift', str(ROOT / 'scripts/app_icon.swift'), str(ROOT / 'app/Resources/AppIcon.png'), str(iconset))
        run('/usr/bin/iconutil', '-c', 'icns', str(iconset), '-o', str(resources / 'AppIcon.icns'))

    (contents / 'Info.plist').write_bytes(plistlib.dumps({
        'CFBundleIdentifier': BUNDLE_ID,
        'CFBundleExecutable': APP_NAME,
        'CFBundleName': APP_NAME,
        'CFBundleDisplayName': APP_NAME,
        'CFBundlePackageType': 'APPL',
        'CFBundleShortVersionString': APP_VERSION,
        'CFBundleVersion': APP_BUILD,
        'CFBundleIconFile': 'AppIcon',
        'LSMinimumSystemVersion': min_macos,
        'NSHighResolutionCapable': True,
        'LSMultipleInstancesProhibited': True,
        'NSPrincipalClass': 'NSApplication',
        'NSMicrophoneUsageDescription': MICROPHONE_USAGE,
        'NSHumanReadableCopyright': 'MacVolvo v2 — powered by metalsharp/mast (AGPL-3.0). Not affiliated with Valve, Volvo or Apple.',
    }))

    if identity:
        timestamp = ['--timestamp'] if identity != '-' else []
        with tempfile.TemporaryDirectory() as folder:
            entitlements = Path(folder) / 'app.entitlements'
            entitlements.write_bytes(plistlib.dumps(ENTITLEMENTS))
            helper_ent = Path(folder) / 'helper.entitlements'
            helper_ent.write_bytes(plistlib.dumps(HELPER_ENTITLEMENTS))

            # Fix upstream Mast 1.0.40 missing audio-input entitlement on mast-host-own*.app (#158)
            # and re-seal mast.framework so deep verification and Apple notarization pass.
            helpers_dir = embedded_fw / 'Versions/A/Helpers'
            for helper_name in ('mast-host-own.app', 'mast-host-own-game.app'):
                helper_app = helpers_dir / helper_name
                if helper_app.exists():
                    run(
                        '/usr/bin/codesign',
                        '--force',
                        '--options', 'runtime',
                        *timestamp,
                        '--entitlements', str(helper_ent),
                        '--sign', identity,
                        str(helper_app),
                    )
            run(
                '/usr/bin/codesign',
                '--force',
                '--options', 'runtime',
                *timestamp,
                '--sign', identity,
                str(embedded_fw),
            )
            run(
                '/usr/bin/codesign',
                '--force',
                '--options', 'runtime',
                *timestamp,
                '--entitlements', str(entitlements),
                '--sign', identity,
                str(output),
            )
        run('/usr/bin/codesign', '--verify', '--deep', '--strict', str(output))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, default=ROOT / 'runtime/build/native-app/MacVolvo-2.0.0-b27/MacVolvo.app')
    p.add_argument('--mast-framework', type=Path, default=ROOT / 'runtime/build/mast-1.0.40-x86_64/mast.framework')
    p.add_argument('--identity', default='27C427FEB8320E86B333843F1852151E0F1139D4')
    a = p.parse_args()
    build(a.output.resolve(), a.mast_framework.resolve(), a.identity)


if __name__ == '__main__':
    main()
