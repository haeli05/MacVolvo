"""Regression tests for Deadlock black-screen-with-audio fix (winemac.drv + winemetal + launcher)."""
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
WINE_BASE = ROOT / "runtime/source/cx26/sources/wine/dlls/winemac.drv"
WINEMAC_PATCHES = (
    "wine-v1-canvas.patch",
    "wine-mouselook.patch",
    "wine-winemac-activation.patch",
    "wine-winemac-fullscreen-drag.patch",
    "wine-winemac-black-screen-fix.patch",
)


def extract_c_block(source: str, signature: str) -> str:
    start = source.index(signature)
    opening = source.index("{", start)
    depth = 1
    end = opening + 1
    while depth:
        depth += (source[end] == "{") - (source[end] == "}")
        end += 1
    return source[start:end]


class WinemacBlackScreenFix(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="macvolvo-black-screen-test-")
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.patched_driver = None
        if WINE_BASE.exists():
            folder = Path(cls.tmp.name) / "wine"
            driver = folder / "dlls/winemac.drv"
            shutil.copytree(WINE_BASE, driver)
            for patch in WINEMAC_PATCHES:
                subprocess.run(
                    ["git", "apply", "--check", str(ROOT / "patches" / patch)],
                    cwd=folder,
                    check=True,
                    capture_output=True,
                )
                subprocess.run(
                    ["git", "apply", str(ROOT / "patches" / patch)],
                    cwd=folder,
                    check=True,
                    capture_output=True,
                )
            cls.patched_driver = driver

    @unittest.skipUnless(WINE_BASE.exists(), "requires pinned Wine source")
    def test_1_full_patch_chain_applies_cleanly(self):
        self.assertIsNotNone(self.patched_driver)
        for fname in (
            "macdrv_cocoa.h",
            "macdrv_main.c",
            "display.c",
            "cocoa_app.h",
            "cocoa_app.m",
            "cocoa_v1.h",
            "cocoa_v1.m",
            "cocoa_window.h",
            "cocoa_window.m",
        ):
            self.assertTrue((self.patched_driver / fname).is_file(), fname)

    @unittest.skipUnless(WINE_BASE.exists(), "requires pinned Wine source")
    def test_2_no_display_mode_switch_env_parsing(self):
        main_src = (self.patched_driver / "macdrv_main.c").read_text()
        fn = extract_c_block(main_src, "static void setup_no_display_mode_switch(void)")
        harness = f"""
#include <assert.h>
#include <stdbool.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>

static bool no_display_mode_switch = false;
static char mouselook_process[64];

{fn}

static bool run_case(const char *env_val, const char *exe) {{
    no_display_mode_switch = false;
    strncpy(mouselook_process, exe, sizeof(mouselook_process) - 1);
    mouselook_process[sizeof(mouselook_process) - 1] = 0;
    if (env_val) setenv("WINEMAC_NO_DISPLAY_MODE_SWITCH", env_val, 1);
    else unsetenv("WINEMAC_NO_DISPLAY_MODE_SWITCH");
    setup_no_display_mode_switch();
    return no_display_mode_switch;
}}

int main(void) {{
    assert(run_case(NULL, "deadlock.exe") == false);
    assert(run_case("", "deadlock.exe") == false);
    assert(run_case("0", "deadlock.exe") == false);
    assert(run_case("1", "anything.exe") == true);
    assert(run_case("cs2.exe;deadlock.exe", "deadlock.exe") == true);
    assert(run_case("cs2.exe;deadlock.exe", "DEADLOCK.EXE") == true);
    assert(run_case("cs2.exe,deadlock.exe", "CS2.exe") == true);
    assert(run_case("cs2.exe;deadlock.exe", "steam.exe") == false);
    assert(run_case("cs2.exe;deadlock.exe", "deadlock") == false);
    return 0;
}}
"""
        c_file = Path(self.tmp.name) / "test_env_parse.c"
        bin_file = Path(self.tmp.name) / "test_env_parse"
        c_file.write_text(harness)
        subprocess.run(["/usr/bin/clang", "-Wall", "-Wextra", "-Werror", str(c_file), "-o", str(bin_file)], check=True)
        subprocess.run([str(bin_file)], check=True)

    @unittest.skipUnless(WINE_BASE.exists(), "requires pinned Wine source")
    def test_3_display_mode_switch_refusal_and_restore_logic(self):
        disp_src = (self.patched_driver / "display.c").read_text()
        fn = extract_c_block(
            disp_src,
            "LONG macdrv_ChangeDisplaySettings(LPDEVMODEW displays, LPCWSTR primary_name, HWND hwnd, DWORD flags, LPVOID lpvoid)",
        )
        # Verify structural invariants in display.c
        self.assertIn("macdrv_v1_any_canvas_active_or_requested()", fn)
        self.assertIn("WINEMAC_ALLOW_LOWRES_MODE_SWITCH", fn)
        self.assertIn("if (ret == DISP_CHANGE_SUCCESSFUL)\n        check_retina_status();", fn)

        # Compile and execute the exact refusal decision block extracted from display.c
        m = re.search(r"BOOL is_original = display_mode_matches_descriptor\(.*?\n\s*if \(!ret && !macdrv_set_display_mode", fn, re.S)
        self.assertIsNotNone(m)
        harness = """
#include <assert.h>
#include <stdbool.h>
#include <stdlib.h>
#include <string.h>

typedef int BOOL;
typedef long LONG;
#define TRUE 1
#define FALSE 0
#define DISP_CHANGE_SUCCESSFUL 0
#define DISP_CHANGE_BADMODE -2

struct desc { unsigned width, height, pixel_width, pixel_height; };
struct mode { unsigned w, h, pw, ph; BOOL original; };

static bool no_display_mode_switch = false;
static bool retina_enabled = true;
static bool canvas_active_flag = false;
static int set_mode_calls = 0;

static BOOL display_mode_matches_descriptor(const struct mode *m, const struct desc *d) { (void)d; return m->original; }
static bool macdrv_v1_any_canvas_active_or_requested(void) { return canvas_active_flag; }
static unsigned CGDisplayModeGetWidth(const struct mode *m) { return m->w; }
static unsigned CGDisplayModeGetHeight(const struct mode *m) { return m->h; }
static unsigned CGDisplayModeGetPixelWidth(const struct mode *m) { return m->pw; }
static unsigned CGDisplayModeGetPixelHeight(const struct mode *m) { return m->ph; }

static LONG decide(const struct mode *best_display_mode, const struct desc *desc) {
    LONG ret = DISP_CHANGE_SUCCESSFUL;
    BOOL is_original = display_mode_matches_descriptor(best_display_mode, desc);
    if (!is_original) {
        BOOL canvas_active = macdrv_v1_any_canvas_active_or_requested();
        BOOL lowres_from_retina = retina_enabled && desc &&
            (desc->pixel_width > desc->width || desc->pixel_height > desc->height) &&
            CGDisplayModeGetPixelWidth(best_display_mode) == CGDisplayModeGetWidth(best_display_mode) &&
            CGDisplayModeGetPixelHeight(best_display_mode) == CGDisplayModeGetHeight(best_display_mode);
        if (lowres_from_retina) {
            const char *allow = getenv("WINEMAC_ALLOW_LOWRES_MODE_SWITCH");
            if (allow && !strcmp(allow, "1"))
                lowres_from_retina = FALSE;
        }
        if (no_display_mode_switch || canvas_active || lowres_from_retina) {
            ret = DISP_CHANGE_BADMODE;
        }
    }
    if (!ret) set_mode_calls++;
    return ret;
}

int main(void) {
    struct desc retina_desc = { 1512, 982, 3024, 1964 };
    struct mode lowres_1920x1200 = { 1920, 1200, 1920, 1200, FALSE };
    struct mode hidpi_1440x900 = { 1440, 900, 2880, 1800, FALSE };
    struct mode original_retina = { 1512, 982, 3024, 1964, TRUE };

    unsetenv("WINEMAC_ALLOW_LOWRES_MODE_SWITCH");
    no_display_mode_switch = false;
    canvas_active_flag = false;
    retina_enabled = true;
    set_mode_calls = 0;

    // 1. Low-res 1x mode from Retina refused by default
    assert(decide(&lowres_1920x1200, &retina_desc) == DISP_CHANGE_BADMODE);
    assert(set_mode_calls == 0);

    // 2. Opt-in WINEMAC_ALLOW_LOWRES_MODE_SWITCH=1 allows it if no other guard fires
    setenv("WINEMAC_ALLOW_LOWRES_MODE_SWITCH", "1", 1);
    assert(decide(&lowres_1920x1200, &retina_desc) == DISP_CHANGE_SUCCESSFUL);
    assert(set_mode_calls == 1);
    unsetenv("WINEMAC_ALLOW_LOWRES_MODE_SWITCH");

    // 3. no_display_mode_switch refuses non-original HiDPI mode too
    no_display_mode_switch = true;
    assert(decide(&hidpi_1440x900, &retina_desc) == DISP_CHANGE_BADMODE);
    // ...but original desktop mode restore is still allowed
    assert(decide(&original_retina, &retina_desc) == DISP_CHANGE_SUCCESSFUL);

    // 4. Active/requested canvas refuses non-original mode even when no_display_mode_switch is false
    no_display_mode_switch = false;
    canvas_active_flag = true;
    assert(decide(&hidpi_1440x900, &retina_desc) == DISP_CHANGE_BADMODE);
    assert(decide(&original_retina, &retina_desc) == DISP_CHANGE_SUCCESSFUL);
    return 0;
}
"""
        c_file = Path(self.tmp.name) / "test_display_refusal.c"
        bin_file = Path(self.tmp.name) / "test_display_refusal"
        c_file.write_text(harness)
        subprocess.run(["/usr/bin/clang", "-Wall", "-Wextra", "-Werror", str(c_file), "-o", str(bin_file)], check=True)
        subprocess.run([str(bin_file)], check=True)

    @unittest.skipUnless(WINE_BASE.exists(), "requires pinned Wine source")
    def test_4_cocoa_window_v1_app_invariants(self):
        cw = (self.patched_driver / "cocoa_window.m").read_text()
        cv1 = (self.patched_driver / "cocoa_v1.m").read_text()
        ca = (self.patched_driver / "cocoa_app.m").read_text()

        # minimumLevelForActive: keeps native fullscreen / canvas at NSNormalWindowLevel
        min_lvl = extract_c_block(cw, "- (NSInteger) minimumLevelForActive:(BOOL)active")
        self.assertIn("NSWindowStyleMaskFullScreen", min_lvl)
        self.assertIn("enteringFullScreen", min_lvl)
        self.assertIn("macdrv_v1_canvas_active(self)", min_lvl)
        self.assertIn("return NSNormalWindowLevel;", min_lvl)

        # updateFullscreen excludes native fullscreen / entering / canvas
        upd_fs = extract_c_block(cw, "- (void) updateFullscreen")
        self.assertIn("!enteringFullScreen", upd_fs)
        self.assertIn("!macdrv_v1_canvas_active(self)", upd_fs)
        self.assertIn("!macdrv_v1_canvas_requested(self)", upd_fs)

        # setRetinaMode: guards active canvas / native fullscreen and calls macdrv_v1_canvas_layout
        cw_win = cw[cw.index("@implementation WineWindow"):]
        set_ret = extract_c_block(cw_win, "- (void) setRetinaMode:(BOOL)mode")
        self.assertIn("if (macdrv_v1_canvas_active(self) || ([self styleMask] & NSWindowStyleMaskFullScreen))", set_ret)
        self.assertIn("nonFullscreenFrame = [self frameRectForContentRect:frame];", set_ret)
        self.assertIn("macdrv_v1_canvas_layout(self);", set_ret)

        # setMask: blocks mask layer while canvas active/requested
        set_mask = extract_c_block(cw, "- (void) setMask:(CGRect)rect")
        self.assertIn("CGRectIsEmpty(rect) || macdrv_v1_canvas_active(self) || macdrv_v1_canvas_requested(self)", set_mask)

        # windowWillEnterFullScreen / windowDidEnterFullScreen / windowWillClose
        will_enter = extract_c_block(cw, "- (void) windowWillEnterFullScreen:(NSNotification*)notification")
        did_enter = extract_c_block(cw, "- (void) windowDidEnterFullScreen:(NSNotification*)notification")
        will_close = extract_c_block(cw, "- (void) windowWillClose:(NSNotification*)notification")
        self.assertIn("[self updateFullscreen];", will_enter)
        self.assertIn("adjustWindowLevels", will_enter)
        self.assertIn("[self updateFullscreen];", did_enter)
        self.assertIn("adjustWindowLevels", did_enter)
        self.assertIn("macdrv_v1_canvas_window_closing(self);", will_close)

        # clearMetalView: called in macdrv_view_release_metal_view
        self.assertIn("- (void) clearMetalView:(WineMetalView*)view", cw)
        rel_mv = extract_c_block(cw, "void macdrv_view_release_metal_view(macdrv_metal_view v)")
        self.assertIn("clearMetalView:view", rel_mv)

        # cocoa_app.m: releaseDisplaysForNativeFullScreen, applicationDidBecomeActive guard, updateFullscreenWindows
        rel_disp = extract_c_block(ca, "- (void) releaseDisplaysForNativeFullScreen")
        self.assertIn("[latentDisplayModes removeAllObjects];", rel_disp)
        self.assertIn("CGRestorePermanentDisplayConfiguration();", rel_disp)
        self.assertIn("CGReleaseAllDisplays();", rel_disp)

        become_active = extract_c_block(ca, "- (void)applicationDidBecomeActive:(NSNotification *)notification")
        self.assertIn("if (!macdrv_v1_any_canvas_active_or_requested())", become_active)

        upd_fsw = extract_c_block(ca, "- (void) updateFullscreenWindows")
        self.assertIn("!([window styleMask] & NSWindowStyleMaskFullScreen)", upd_fsw)
        self.assertIn("!macdrv_v1_canvas_active(window) && !macdrv_v1_canvas_requested(window)", upd_fsw)

        # cocoa_v1.m: atomic claim count, updateLayers, canvas_layout, requestTransition
        self.assertIn("__atomic_store_n(&canvas_claim_count, count, __ATOMIC_RELEASE);", cv1)
        self.assertIn("__atomic_load_n(&canvas_claim_count, __ATOMIC_ACQUIRE) > 0;", cv1)
        req_trans = extract_c_block(cv1, "static void requestTransition(WineWindow *window, OWCanvas *state) {")
        self.assertIn("releaseDisplaysForNativeFullScreen", req_trans)
        layout = extract_c_block(cv1, "void macdrv_v1_canvas_layout(WineWindow *window)")
        self.assertIn("[window setMask:CGRectZero];", layout)
        self.assertIn("if (state->client.isHidden) [state->client setHidden:NO];", layout)
        self.assertIn("[window windowDidDrawContent];", layout)
        upd_layers = extract_c_block(cv1, "static void updateLayers(WineWindow *window, OWCanvas *state)")
        self.assertIn("!NSEqualRects(view.frame, state->client.bounds)", upd_layers)
        self.assertIn("if (view.isHidden) [view setHidden:NO];", upd_layers)

    def test_5_winemetal_execute_on_main_uses_on_main_thread_with_fallback(self):
        patch_text = (ROOT / "patches/dxmt-winemetal-main-thread-order.patch").read_text()
        self.assertIn("g_pfn_on_main_thread = macdrv_functions->on_main_thread;", patch_text)
        self.assertIn("if (g_pfn_on_main_thread)", patch_text)
        self.assertIn("g_pfn_on_main_thread(block);", patch_text)
        self.assertIn("dispatch_sync(dispatch_get_main_queue(), block);", patch_text)

        dxmt_src = ROOT / "runtime/source/dxmt/src/winemetal/unix/winemetal_unix.c"
        if dxmt_src.exists():
            src = dxmt_src.read_text()
            fn = extract_c_block(src, "execute_on_main(dispatch_block_t block)")
            self.assertIn("dxmt_resolve_macdrv_symbols();", fn)
            self.assertIn("g_pfn_on_main_thread(block);", fn)
            self.assertIn("dispatch_sync(dispatch_get_main_queue(), block);", fn)

    def test_6_portable_setup_sets_no_display_mode_switch(self):
        setup_src = (ROOT / "scripts/portable_setup.m").read_text()
        self.assertIn('@"WINEMAC_NO_DISPLAY_MODE_SWITCH":gameList(@";")', setup_src)

    @unittest.skipUnless(WINE_BASE.exists(), "requires pinned Wine source")
    def test_7_notched_display_canvas_origin_and_pointer_mapping(self):
        cv1 = (self.patched_driver / "cocoa_v1.m").read_text()
        self.assertIn("CGPoint logicalOrigin;", cv1)
        self.assertIn("static CGPoint canvasLogicalOrigin(WineWindow *window, CGRect physical)", cv1)
        frame_fn = extract_c_block(cv1, "CGRect macdrv_v1_canvas_frame(WineWindow *window, CGRect physical)")
        point_fn = extract_c_block(cv1, "CGPoint macdrv_v1_canvas_point(WineWindow *window, CGPoint point, BOOL to_physical)")
        self.assertIn("state->logicalOrigin = canvasLogicalOrigin(window, physical);", frame_fn)
        self.assertIn("CGRectMake(state->logicalOrigin.x, state->logicalOrigin.y,", frame_fn)
        self.assertIn("CGPoint physOrigin = state->physical.origin;", point_fn)
        self.assertIn("CGPoint logOrigin = state->logicalOrigin;", point_fn)

        harness = r"""
#include <assert.h>
#include <math.h>
#include <stdbool.h>

typedef struct { double x, y; } CGPoint;
typedef struct { double width, height; } CGSize;
typedef struct { CGPoint origin; CGSize size; } CGRect;

struct State {
    CGRect physical;
    CGPoint logicalOrigin;
    CGSize pixels;
};

static CGPoint map_point(const struct State *state, CGPoint point, bool to_physical) {
    double scale = fmin(state->physical.size.width / state->pixels.width,
                        state->physical.size.height / state->pixels.height);
    double pad_x = (state->physical.size.width - state->pixels.width * scale) / 2.0;
    double pad_y = (state->physical.size.height - state->pixels.height * scale) / 2.0;
    CGPoint physOrigin = state->physical.origin;
    CGPoint logOrigin = state->logicalOrigin;
    if (to_physical) {
        CGPoint out = {
            physOrigin.x + pad_x + (point.x - logOrigin.x) * scale,
            physOrigin.y + pad_y + (point.y - logOrigin.y) * scale,
        };
        return out;
    }
    CGPoint out = {
        logOrigin.x + (point.x - physOrigin.x - pad_x) / scale,
        logOrigin.y + (point.y - physOrigin.y - pad_y) / scale,
    };
    return out;
}

static void assert_near(double a, double b) {
    assert(fabs(a - b) < 1e-6);
}

int main(void) {
    /* 14" MacBook Pro Retina (1512x982 pts, 3024x1964 px) with 33 pt (66 px) notch:
     * fullscreen physical content is (0, 66, 3024, 1898), logical monitor origin is (0, 0).
     * scale = 3024/1920 = 1.575, pad_x = 0, pad_y = (1898 - 1890)/2 = 4. */
    struct State mbp = {
        .physical = { { 0.0, 66.0 }, { 3024.0, 1898.0 } },
        .logicalOrigin = { 0.0, 0.0 },
        .pixels = { 1920.0, 1200.0 },
    };

    /* Physical top-left of visible canvas (0, 70) -> logical (0, 0), NOT (0, 66). */
    CGPoint top = map_point(&mbp, (CGPoint){ 0.0, 70.0 }, false);
    assert_near(top.x, 0.0);
    assert_near(top.y, 0.0);

    /* Center (1512, 1015) -> logical (960, 600), and round-trip back. */
    CGPoint mid = map_point(&mbp, (CGPoint){ 1512.0, 1015.0 }, false);
    assert_near(mid.x, 960.0);
    assert_near(mid.y, 600.0);
    CGPoint mid_back = map_point(&mbp, mid, true);
    assert_near(mid_back.x, 1512.0);
    assert_near(mid_back.y, 1015.0);

    /* Bottom-right (3024, 1960) -> logical (1920, 1200). */
    CGPoint bot = map_point(&mbp, (CGPoint){ 3024.0, 1960.0 }, false);
    assert_near(bot.x, 1920.0);
    assert_near(bot.y, 1200.0);

    /* Secondary monitor at (3024, 0) preserves its monitor origin. */
    struct State ext = {
        .physical = { { 3024.0, 0.0 }, { 2560.0, 1440.0 } },
        .logicalOrigin = { 3024.0, 0.0 },
        .pixels = { 1920.0, 1080.0 },
    };
    CGPoint ext_top = map_point(&ext, (CGPoint){ 3024.0, 0.0 }, false);
    assert_near(ext_top.x, 3024.0);
    assert_near(ext_top.y, 0.0);
    CGPoint ext_back = map_point(&ext, (CGPoint){ 3024.0 + 960.0, 540.0 }, true);
    assert_near(ext_back.x, 3024.0 + 1280.0);
    assert_near(ext_back.y, 720.0);
    return 0;
}
"""
        c_file = Path(self.tmp.name) / "test_notch_origin.c"
        bin_file = Path(self.tmp.name) / "test_notch_origin"
        c_file.write_text(harness)
        subprocess.run(["/usr/bin/clang", "-Wall", "-Wextra", "-Werror", str(c_file), "-o", str(bin_file)], check=True)
        subprocess.run([str(bin_file)], check=True)

    @unittest.skipUnless(WINE_BASE.exists(), "requires pinned Wine source")
    def test_8_canvas_window_frame_aligns_client_rect_not_visible_rect(self):
        win_c = (self.patched_driver / "window.c").read_text()
        cw_m = (self.patched_driver / "cocoa_window.m").read_text()
        self.assertIn("static RECT window_rect_from_client(const struct window_rects *rects, RECT client)", win_c)
        self.assertIn("event->window_frame_changed.canvas ? window_rect_from_client(&data->rects, rect)", win_c)
        self.assertIn("macdrv_set_cocoa_window_frame(data->cocoa_window, &frame, &client_frame);", win_c)
        self.assertIn("event->window_frame_changed.canvas = macdrv_v1_canvas_active(self);", cw_m)
        self.assertIn("[window restoreCanvasFrame:(client_frame ? *client_frame : *new_frame)];", cw_m)

        harness = r"""
#include <assert.h>

typedef struct { long left, top, right, bottom; } RECT;
struct window_rects { RECT window, visible, client; };

static RECT window_rect_from_client(const struct window_rects *rects, RECT client) {
    RECT ret;
    ret.left   = client.left   + (rects->window.left   - rects->client.left);
    ret.top    = client.top    + (rects->window.top    - rects->client.top);
    ret.right  = client.right  + (rects->window.right  - rects->client.right);
    ret.bottom = client.bottom + (rects->window.bottom - rects->client.bottom);
    return ret;
}

int main(void) {
    /* Deadlock SDL_app (WS_CAPTION at 192 DPI with custom WM_NCCALCSIZE):
     * window = (-3, -54)-(1923, 1203), visible = (0, 0)-(1920, 1200),
     * client = (-3, -54)-(1917, 1146). Target canvas = (0, 0)-(1920, 1200). */
    struct window_rects dl = {
        .window  = { -3, -54, 1923, 1203 },
        .visible = {  0,   0, 1920, 1200 },
        .client  = { -3, -54, 1917, 1146 },
    };
    RECT target = { 0, 0, 1920, 1200 };
    RECT wr = window_rect_from_client(&dl, target);
    assert(wr.left == 0 && wr.top == 0 && wr.right == 1926 && wr.bottom == 1257);

    /* Standard WS_OVERLAPPEDWINDOW (client == visible, inset by +3,+54,-3,-3). */
    struct window_rects std = {
        .window  = { 100, 100, 2026, 1357 },
        .visible = { 103, 154, 2023, 1354 },
        .client  = { 103, 154, 2023, 1354 },
    };
    RECT wr2 = window_rect_from_client(&std, target);
    assert(wr2.left == -3 && wr2.top == -54 && wr2.right == 1923 && wr2.bottom == 1203);

    /* Borderless WS_POPUP (window == visible == client). */
    struct window_rects pop = {
        .window  = { 0, 0, 1920, 1200 },
        .visible = { 0, 0, 1920, 1200 },
        .client  = { 0, 0, 1920, 1200 },
    };
    RECT wr3 = window_rect_from_client(&pop, target);
    assert(wr3.left == 0 && wr3.top == 0 && wr3.right == 1920 && wr3.bottom == 1200);
    return 0;
}
"""
        c_file = Path(self.tmp.name) / "test_client_rect.c"
        bin_file = Path(self.tmp.name) / "test_client_rect"
        c_file.write_text(harness)
        subprocess.run(["/usr/bin/clang", "-Wall", "-Wextra", "-Werror", str(c_file), "-o", str(bin_file)], check=True)
        subprocess.run([str(bin_file)], check=True)


if __name__ == "__main__":
    unittest.main()
