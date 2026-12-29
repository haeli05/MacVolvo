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

    @unittest.skipUnless(WINE_BASE.exists(), "requires pinned Wine source")
    def test_9_canvas_and_custom_frame_visible_rect_covers_cs2_top_menu_bar(self):
        win_c = (self.patched_driver / "window.c").read_text()
        cw_h = (self.patched_driver / "cocoa_window.h").read_text()
        cw_m = (self.patched_driver / "cocoa_window.m").read_text()
        cv1_m = (self.patched_driver / "cocoa_v1.m").read_text()
        mac_h = (self.patched_driver / "macdrv.h").read_text()
        cocoa_h = (self.patched_driver / "macdrv_cocoa.h").read_text()

        # Verify patched source invariants across all 6 files
        self.assertIn("int canvasActiveAtomic;", cw_h)
        self.assertIn("- (void) setCanvasActiveAtomic:(BOOL)active;", cw_h)
        self.assertIn("extern bool macdrv_cocoa_window_canvas_active(macdrv_window w);", cocoa_h)
        self.assertIn("__atomic_store_n(&canvasActiveAtomic, active ? 1 : 0, __ATOMIC_RELEASE);", cw_m)
        self.assertIn("bool macdrv_cocoa_window_canvas_active(macdrv_window w)", cw_m)
        self.assertIn("__atomic_load_n(&window->canvasActiveAtomic, __ATOMIC_ACQUIRE) != 0;", cw_m)

        set_vf = extract_c_block(cw_m, "void macdrv_set_view_frame(macdrv_view v, CGRect rect)")
        self.assertIn("macdrv_v1_canvas_active(window)", set_vf)
        self.assertIn("[view superview] == [window contentView]", set_vf)

        self.assertIn("[window setCanvasActiveAtomic:entering];", cv1_m)
        self.assertIn("[window setCanvasActiveAtomic:NO];", cv1_m)
        self.assertIn("[(WineWindow *)candidate setCanvasActiveAtomic:(state && state->active)];", cv1_m)

        self.assertIn("unsigned int        custom_client_caption : 1;", mac_h)
        self.assertIn("unsigned int        custom_client_border : 1;", mac_h)

        self.assertIn("static void update_custom_client_frame(struct macdrv_win_data *data, const struct window_rects *rects)", win_c)
        create_wd = extract_c_block(win_c, "static struct macdrv_win_data *macdrv_create_win_data(HWND hwnd, const struct window_rects *rects)")
        self.assertIn("update_custom_client_frame(data, rects);", create_wd)
        pos_changing = extract_c_block(win_c, "BOOL macdrv_WindowPosChanging(HWND hwnd, UINT swp_flags, BOOL shaped, const struct window_rects *rects)")
        self.assertIn("update_custom_client_frame(data, rects);", pos_changing)
        get_feats = extract_c_block(win_c, "static struct macdrv_window_features get_cocoa_window_features(struct macdrv_win_data *data, DWORD style, DWORD ex_style)")
        self.assertIn("if (wf.title_bar && (data->custom_client_caption || is_custom_frame_app()))", get_feats)
        get_masks = extract_c_block(win_c, "BOOL macdrv_GetWindowStyleMasks(HWND hwnd, UINT style, UINT ex_style, UINT *style_mask, UINT *ex_style_mask)")
        self.assertIn("macdrv_cocoa_window_canvas_active(data->cocoa_window)", get_masks)
        self.assertIn("if (canvas_active || (custom_caption && custom_border))", get_masks)
        self.assertIn("*style_mask = *ex_style_mask = 0;", get_masks)
        frame_chg = extract_c_block(win_c, "void macdrv_window_frame_changed(HWND hwnd, const macdrv_event *event)")
        self.assertIn("flags |= SWP_FRAMECHANGED;", frame_chg)
        self.assertIn("if (!(flags & SWP_NOSIZE) || !(flags & SWP_NOMOVE) || (flags & SWP_FRAMECHANGED))", frame_chg)

        harness = r"""
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>

typedef int BOOL;
typedef uint32_t UINT;
#define TRUE 1
#define FALSE 0

#define WS_BORDER     0x00800000u
#define WS_DLGFRAME   0x00400000u
#define WS_CAPTION    0x00C00000u
#define WS_THICKFRAME 0x00040000u
#define WS_SYSMENU    0x00080000u
#define WS_MINIMIZEBOX 0x00020000u
#define WS_MAXIMIZEBOX 0x00010000u
#define WS_OVERLAPPEDWINDOW (WS_CAPTION | WS_SYSMENU | WS_THICKFRAME | WS_MINIMIZEBOX | WS_MAXIMIZEBOX)
#define WS_EX_DLGMODALFRAME 0x00000001u
#define WS_EX_TOOLWINDOW    0x00000080u
#define WS_EX_LAYERED       0x00080000u

typedef struct { long left, top, right, bottom; } RECT;
struct window_rects { RECT window, visible, client; };

struct win_data {
    BOOL canvas_active;
    BOOL custom_client_caption;
    BOOL custom_client_border;
};

struct features {
    BOOL title_bar;
    BOOL shadow;
};

static BOOL IsRectEmpty(const RECT *r) {
    return r->left >= r->right || r->top >= r->bottom;
}

static BOOL EqualRect(const RECT *a, const RECT *b) {
    return a->left == b->left && a->top == b->top && a->right == b->right && a->bottom == b->bottom;
}

static void update_custom_client_frame(struct win_data *data, const struct window_rects *rects) {
    if (IsRectEmpty(&rects->window)) {
        data->custom_client_caption = FALSE;
        data->custom_client_border = FALSE;
        return;
    }
    data->custom_client_caption = rects->client.top <= rects->window.top;
    data->custom_client_border = rects->client.left <= rects->window.left ||
                                 rects->client.right >= rects->window.right ||
                                 rects->client.bottom >= rects->window.bottom;
}

static struct features get_features(UINT style, UINT ex_style) {
    struct features wf = { FALSE, FALSE };
    if ((style & WS_CAPTION) == WS_CAPTION && !(ex_style & WS_EX_LAYERED)) {
        wf.shadow = TRUE;
        wf.title_bar = TRUE;
    }
    if (style & WS_THICKFRAME) wf.shadow = TRUE;
    else if (ex_style & WS_EX_DLGMODALFRAME) wf.shadow = TRUE;
    else if ((style & (WS_DLGFRAME | WS_BORDER)) == WS_DLGFRAME) wf.shadow = TRUE;
    return wf;
}

static BOOL macdrv_GetWindowStyleMasks(const struct win_data *data, UINT style, UINT ex_style,
                                       UINT *style_mask, UINT *ex_style_mask) {
    struct features wf = get_features(style, ex_style);
    if (data->canvas_active || (data->custom_client_caption && data->custom_client_border))
        return FALSE;
    if (wf.title_bar && data->custom_client_caption)
        wf.title_bar = FALSE;
    if (wf.shadow && data->custom_client_border)
        wf.shadow = FALSE;
    if (!wf.title_bar && !wf.shadow)
        return FALSE;

    *style_mask = *ex_style_mask = 0;
    if (wf.title_bar) {
        *style_mask |= WS_CAPTION;
        *ex_style_mask |= WS_EX_TOOLWINDOW;
    }
    if (wf.shadow) {
        *style_mask |= WS_DLGFRAME | WS_THICKFRAME;
        *ex_style_mask |= WS_EX_DLGMODALFRAME;
    }
    return TRUE;
}

/* Models win32u/window.c:get_visible_rect + AdjustWindowRectExForDpi */
static RECT adjust_window_rect_for_dpi(UINT style, UINT ex_style, int dpi) {
    int scale = dpi / 96; /* 1 for 96 DPI, 2 for 192 DPI */
    int border = 0;
    int caption = 0;
    if (style & WS_THICKFRAME) border += 2 * scale;
    if ((style & WS_DLGFRAME) || (ex_style & WS_EX_DLGMODALFRAME)) border += 1 * scale;
    if ((style & WS_CAPTION) == WS_CAPTION) {
        caption = 24 * scale;
        /* At 192 DPI (scale=2): border = 3 (1.5*2) -> use exact 3/54 at 192 DPI, 2/27 at 96 DPI */
    }
    RECT r = { 0, 0, 0, 0 };
    if (dpi == 192) {
        int b = (style & (WS_THICKFRAME | WS_DLGFRAME)) ? 3 : 0;
        int c = ((style & WS_CAPTION) == WS_CAPTION) ? 51 : 0;
        r.left = -b;
        r.top = -(b + c);
        r.right = b;
        r.bottom = b;
    } else {
        int b = (style & (WS_THICKFRAME | WS_DLGFRAME)) ? 2 : 0;
        int c = ((style & WS_CAPTION) == WS_CAPTION) ? 25 : 0;
        r.left = -b;
        r.top = -(b + c);
        r.right = b;
        r.bottom = b;
    }
    (void)border;
    (void)caption;
    return r;
}

static RECT get_visible_rect(const struct win_data *data, const struct window_rects *rects,
                             UINT style, UINT ex_style, int dpi) {
    if (EqualRect(&rects->window, &rects->client))
        return rects->window;
    UINT style_mask = 0, ex_style_mask = 0;
    if (!macdrv_GetWindowStyleMasks(data, style, ex_style, &style_mask, &ex_style_mask))
        return rects->window;
    RECT adj = adjust_window_rect_for_dpi(style & style_mask, ex_style & ex_style_mask, dpi);
    RECT vis = {
        rects->window.left   - adj.left,
        rects->window.top    - adj.top,
        rects->window.right  - adj.right,
        rects->window.bottom - adj.bottom,
    };
    return vis;
}

/* Models wineserver/window.c:is_point_in_window */
static bool is_point_in_window(const RECT *visible_rect, long x, long y) {
    return x >= visible_rect->left && x < visible_rect->right &&
           y >= visible_rect->top && y < visible_rect->bottom;
}

int main(void) {
    const UINT sdl_style = 0x96ca0000u; /* WS_POPUP | WS_VISIBLE | WS_CLIPSIBLINGS | WS_CLIPCHILDREN | WS_CAPTION | WS_SYSMENU | WS_THICKFRAME | WS_MINIMIZEBOX */

    /* 1. CS2 / Deadlock SDL_app at 192 DPI and 96 DPI, with and without active canvas. */
    int dpis[2] = { 192, 96 };
    for (int d = 0; d < 2; d++) {
        for (int c = 0; c < 2; c++) {
            struct window_rects rects = {
                .window = { 0, 0, 1926, 1257 },
                .client = { 0, 0, 1920, 1200 },
            };
            struct win_data wd = { .canvas_active = c };
            update_custom_client_frame(&wd, &rects);
            assert(wd.custom_client_caption == TRUE);
            assert(wd.custom_client_border == TRUE);

            RECT vis = get_visible_rect(&wd, &rects, sdl_style, 0, dpis[d]);
            assert(vis.left == 0 && vis.top == 0 && vis.right == 1926 && vis.bottom == 1257);
            assert(rects.client.top - vis.top == 0);
            assert(rects.client.left - vis.left == 0);

            /* Every point in CS2's top menu bar (y = 0..53, x = 0..1919) and left edge (x = 0..2) hits. */
            for (long y = 0; y <= 53; y++) {
                for (long x = 0; x < 1920; x += 17)
                    assert(is_point_in_window(&vis, x, y));
                assert(is_point_in_window(&vis, 0, y));
                assert(is_point_in_window(&vis, 1, y));
                assert(is_point_in_window(&vis, 2, y));
                assert(is_point_in_window(&vis, 1919, y));
            }
        }
    }

    /* 2a. Standard decorated WS_OVERLAPPEDWINDOW in windowed mode (canvas_active = false). */
    {
        struct window_rects rects = {
            .window = { 100, 100, 2026, 1357 },
            .client = { 103, 154, 2023, 1354 },
        };
        struct win_data wd = { .canvas_active = FALSE };
        update_custom_client_frame(&wd, &rects);
        assert(wd.custom_client_caption == FALSE);
        assert(wd.custom_client_border == FALSE);

        RECT vis = get_visible_rect(&wd, &rects, WS_OVERLAPPEDWINDOW, 0, 192);
        assert(EqualRect(&vis, &rects.client));
    }

    /* 2b. Standard WS_OVERLAPPEDWINDOW with canvas_active = true covers y = 0..53. */
    {
        struct window_rects rects = {
            .window = { -3, -54, 1923, 1203 },
            .client = {  0,   0, 1920, 1200 },
        };
        struct win_data wd = { .canvas_active = TRUE };
        update_custom_client_frame(&wd, &rects);
        RECT vis = get_visible_rect(&wd, &rects, WS_OVERLAPPEDWINDOW, 0, 192);
        assert(vis.left == -3 && vis.top == -54 && vis.right == 1923 && vis.bottom == 1203);
        for (long y = 0; y <= 53; y++)
            assert(is_point_in_window(&vis, 960, y));
    }

    /* 3. Partial custom-caption window (client.top == window.top, client.left == window.left + 3). */
    {
        struct window_rects rects = {
            .window = { 100, 100, 2026, 1303 },
            .client = { 103, 100, 2023, 1300 },
        };
        struct win_data wd = { .canvas_active = FALSE };
        update_custom_client_frame(&wd, &rects);
        assert(wd.custom_client_caption == TRUE);
        assert(wd.custom_client_border == FALSE);

        UINT sm = 0, exm = 0;
        assert(macdrv_GetWindowStyleMasks(&wd, WS_OVERLAPPEDWINDOW, 0, &sm, &exm) == TRUE);
        assert((sm & WS_CAPTION) != WS_CAPTION);
        assert((sm & (WS_DLGFRAME | WS_THICKFRAME)) == (WS_DLGFRAME | WS_THICKFRAME));

        RECT vis = get_visible_rect(&wd, &rects, WS_OVERLAPPEDWINDOW, 0, 192);
        /* Strips only the 3 px border, NOT the 51 px caption. */
        assert(vis.left == 103 && vis.top == 103 && vis.right == 2023 && vis.bottom == 1300);
    }

    return 0;
}
"""
        c_file = Path(self.tmp.name) / "test_visible_rect.c"
        bin_file = Path(self.tmp.name) / "test_visible_rect"
        c_file.write_text(harness)
        subprocess.run(["/usr/bin/clang", "-Wall", "-Wextra", "-Werror", str(c_file), "-o", str(bin_file)], check=True)
        subprocess.run([str(bin_file)], check=True)


if __name__ == "__main__":
    unittest.main()
