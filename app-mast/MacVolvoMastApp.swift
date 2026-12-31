import SwiftUI
import AppKit

enum MastGame: String, CaseIterable, Identifiable {
    case cs2 = "730"
    case deadlock = "1422450"

    var id: String { rawValue }
    var title: String { self == .cs2 ? "Counter-Strike 2" : "Deadlock" }
    var subtitle: String {
        "Direct3D 11 · Source 2 · Mast + Mullion"
    }
    var accent: Color {
        self == .cs2 ? Color(red: 0.90, green: 0.68, blue: 0.28)
                     : Color(red: 0.86, green: 0.37, blue: 0.27)
    }
}

@MainActor
final class MastLauncherModel: ObservableObject {
    @Published var caps: MastCapabilitiesInfo?
    @Published var prepared: MastPreparedSteam?
    @Published var isPreparing = false
    @Published var isInstallingSteam = false
    @Published var isRunning = false
    @Published var activeTitle: String?
    @Published var metalHUD: Bool = false
    @Published var fastGS: Bool = true
    @Published var fastMullion: Bool = true
    @Published var statusLine: String = "Preparing Mast container…"
    @Published var errorMessage: String?
    @Published var eventLines: [String] = []

    private let bridge = MastBridge()

    var steamInstalled: Bool {
        prepared?.steamInstalled ?? false
    }

    var hasSharedLibrary: Bool {
        (prepared?.sharedDrivePath?.isEmpty == false)
    }

    func bootstrap() {
        isPreparing = true
        errorMessage = nil
        statusLine = "Checking Mast capabilities & Steam container…"
        Task {
            if Microphone.undecided {
                await Microphone.ask()
            }
        }
        DispatchQueue.global(qos: .userInitiated).async {
            let caps = MastBridge.queryCapabilities()
            var prep: MastPreparedSteam?
            var errMsg: String?
            do {
                prep = try MastBridge.prepareSharedSteam()
            } catch {
                errMsg = error.localizedDescription
            }
            DispatchQueue.main.async {
                self.caps = caps
                self.prepared = prep
                self.isPreparing = false
                if let prep {
                    if !prep.steamInstalled {
                        self.statusLine = "Steam not installed yet — click Install Steam to begin."
                    } else if let shared = prep.sharedDrivePath, !shared.isEmpty {
                        let count = prep.detectedAppIDs.count
                        self.statusLine = "Ready · Shared v1 library at \(shared) (\(count) apps detected)"
                    } else {
                        let count = prep.detectedAppIDs.count
                        self.statusLine = "Ready · Mast container (\(count) apps detected)"
                    }
                } else {
                    self.errorMessage = errMsg ?? "Failed to prepare Mast Steam container."
                    self.statusLine = "Setup error"
                }
            }
        }
    }

    func installSteam() {
        guard !isInstallingSteam, !isRunning else { return }
        isInstallingSteam = true
        errorMessage = nil
        statusLine = "Downloading SteamSetup.exe from Valve…"
        appendLog("Downloading official SteamSetup.exe…")

        let url = URL(string: "https://cdn.akamai.steamstatic.com/client/installer/SteamSetup.exe")!
        Task {
            do {
                let (tmpURL, response) = try await URLSession.shared.download(from: url)
                if let http = response as? HTTPURLResponse, !(200...299).contains(http.statusCode) {
                    throw NSError(domain: "app.macvolvo.launcher", code: http.statusCode,
                                  userInfo: [NSLocalizedDescriptionKey: "Steam download failed (HTTP \(http.statusCode))."])
                }
                let dataHead = try FileHandle(forReadingFrom: tmpURL).read(upToCount: 2) ?? Data()
                guard dataHead.count == 2, dataHead[0] == 0x4D, dataHead[1] == 0x5A else {
                    throw NSError(domain: "app.macvolvo.launcher", code: 3,
                                  userInfo: [NSLocalizedDescriptionKey: "Downloaded SteamSetup.exe is not a valid Windows executable."])
                }
                let appSupport = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first!
                let mastRoot = appSupport.appendingPathComponent("MacVolvo Mast", isDirectory: true)
                try FileManager.default.createDirectory(at: mastRoot, withIntermediateDirectories: true)
                let dest = mastRoot.appendingPathComponent("SteamSetup.exe")
                if FileManager.default.fileExists(atPath: dest.path) {
                    try FileManager.default.removeItem(at: dest)
                }
                try FileManager.default.moveItem(at: tmpURL, to: dest)

                self.isInstallingSteam = false
                self.statusLine = "Running Steam installer in Mast…"
                self.appendLog("Launching SteamSetup.exe — finish installing Steam, then close Steam to refresh.")
                try self.bridge.launchSteamInstaller(atPath: dest.path) { [weak self] kind, code, detail in
                    guard let self else { return }
                    let msg = detail.map { "\(kind) (code \(code)): \($0)" } ?? "\(kind) (code \(code))"
                    self.appendLog(msg)
                    if kind == "exit" {
                        self.isRunning = false
                        self.activeTitle = nil
                        self.bootstrap()
                    }
                }
                self.isRunning = true
                self.activeTitle = "Steam Installer"
            } catch {
                self.isInstallingSteam = false
                self.errorMessage = error.localizedDescription
                self.statusLine = "Steam install failed"
            }
        }
    }

    func resyncLibrary() {
        guard let prepared else { bootstrap(); return }
        do {
            try MastBridge.resyncLibraryManifests(forPrepared: prepared)
            if let shared = prepared.sharedDrivePath {
                statusLine = "Synced libraryfolders.vdf with MacVolvo Steam (\(shared))"
            } else {
                statusLine = "Refreshed Steam container"
            }
            appendLog("Synced libraryfolders.vdf.")
        } catch {
            errorMessage = error.localizedDescription
        }
    }

    func launch(game: MastGame?) {
        guard let prepared, prepared.steamInstalled else {
            if prepared != nil { installSteam() } else { bootstrap() }
            return
        }
        errorMessage = nil
        let title = game?.title ?? "Steam"
        appendLog("Launching \(title) via Mast (Mullion, Fast GS: \(fastGS ? "on" : "off"), Mullion Perf: \(fastMullion ? "on" : "off"), HUD: \(metalHUD ? "on" : "off"))…")
        do {
            try bridge.launchPrepared(
                prepared,
                appID: game?.rawValue,
                bridge: "Mullion",
                metalHUD: metalHUD,
                fastGS: fastGS,
                fastMullion: fastMullion,
                eventHandler: { [weak self] kind, code, detail in
                    guard let self else { return }
                    let msg = detail.map { "\(kind) (code \(code)): \($0)" } ?? "\(kind) (code \(code))"
                    self.appendLog(msg)
                    if kind == "exit" {
                        self.isRunning = false
                        self.activeTitle = nil
                        self.statusLine = "Exited (code \(code))"
                    }
                }
            )
            isRunning = true
            activeTitle = title
            statusLine = "Running \(title) under Mast \(caps?.version ?? "1.0.40")"
        } catch {
            errorMessage = error.localizedDescription
            statusLine = "Launch failed"
        }
    }

    func stop() {
        appendLog("Stopping Mast & Steam processes…")
        let containerPath = prepared?.containerPath
        bridge.terminateRunning()
        DispatchQueue.global(qos: .userInitiated).async {
            if let containerPath {
                MastBridge.terminateContainerProcesses(atPath: containerPath)
            }
            DispatchQueue.main.async {
                self.isRunning = false
                self.activeTitle = nil
                self.statusLine = "Stopped"
            }
        }
    }

    func shutdownSynchronously() {
        bridge.terminateRunning()
        if let containerPath = prepared?.containerPath {
            MastBridge.terminateContainerProcesses(atPath: containerPath)
        }
    }

    func openLogsFolder() {
        let url = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Logs/Mast")
        try? FileManager.default.createDirectory(at: url, withIntermediateDirectories: true)
        NSWorkspace.shared.open(url)
    }

    func openContainerFolder() {
        guard let path = prepared?.containerPath else { return }
        NSWorkspace.shared.open(URL(fileURLWithPath: path))
    }

    func hasApp(_ game: MastGame) -> Bool {
        guard let ids = prepared?.detectedAppIDs else { return false }
        return ids.contains { $0.stringValue == game.rawValue }
    }

    private func appendLog(_ line: String) {
        let df = DateFormatter()
        df.dateFormat = "HH:mm:ss"
        eventLines.append("[\(df.string(from: Date()))] \(line)")
        if eventLines.count > 40 {
            eventLines.removeFirst(eventLines.count - 40)
        }
    }
}

enum MastFonts {
    private static let loaded: Bool = {
        guard let folder = Bundle.main.resourceURL?.appendingPathComponent("Fonts"),
              let files = try? FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil) else {
            return false
        }
        for file in files where file.pathExtension == "ttf" {
            CTFontManagerRegisterFontsForURL(file as CFURL, .process, nil)
        }
        return NSFont(name: "Fraunces-Bold", size: 12) != nil
    }()

    static func display(_ size: CGFloat, bold: Bool = true) -> Font {
        guard loaded else { return .system(size: size, weight: bold ? .bold : .semibold) }
        return .custom(bold ? "Fraunces-Bold" : "Fraunces-SemiBold", fixedSize: size)
    }
}

struct FullBleedGameRow: View {
    let game: MastGame
    let installed: Bool
    let disabled: Bool
    let action: () -> Void
    @State private var hovering = false

    var body: some View {
        Button(action: action) {
            HStack(spacing: 16) {
                VStack(alignment: .leading, spacing: 4) {
                    Text(game.title)
                        .font(MastFonts.display(26, bold: true))
                        .foregroundStyle(hovering ? Color(red: 0.06, green: 0.06, blue: 0.08) : .white)
                    Text(installed ? game.subtitle : "Install from Steam Library to play")
                        .font(.system(size: 12, weight: .medium))
                        .foregroundStyle(hovering ? Color.black.opacity(0.72) : Color.white.opacity(0.55))
                }
                Spacer()
                Text(installed ? "PLAY" : "OPEN")
                    .font(MastFonts.display(15, bold: true))
                    .tracking(1.2)
                    .foregroundStyle(hovering ? Color(red: 0.06, green: 0.06, blue: 0.08) : game.accent)
            }
            .padding(.horizontal, 28)
            .padding(.vertical, 24)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(hovering ? game.accent : Color(red: 0.085, green: 0.09, blue: 0.115))
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .disabled(disabled)
        .opacity(disabled ? 0.45 : 1.0)
        .onHover { inside in
            withAnimation(.easeOut(duration: 0.14)) { hovering = inside }
        }
    }
}

struct ContentView: View {
    @ObservedObject var model: MastLauncherModel
    @State private var showSplash = true

    var body: some View {
        ZStack {
            mainContent
            if showSplash {
                LaunchSplashOverlay {
                    showSplash = false
                }
                .transition(.opacity)
                .zIndex(10)
            }
        }
        .frame(width: 640)
        .background(Color(red: 0.055, green: 0.058, blue: 0.075))
        .preferredColorScheme(.dark)
        .onAppear { model.bootstrap() }
    }

    private var mainContent: some View {
        VStack(spacing: 0) {
            // Top bar
            HStack(alignment: .center, spacing: 12) {
                Text("MacVolvo")
                    .font(MastFonts.display(30, bold: true))
                    .foregroundStyle(.white)
                Text("v2.0 · MAST")
                    .font(.system(size: 11, weight: .bold, design: .monospaced))
                    .foregroundStyle(Color(red: 0.06, green: 0.06, blue: 0.08))
                    .padding(.horizontal, 8)
                    .padding(.vertical, 4)
                    .background(Color(red: 0.89, green: 0.68, blue: 0.32), in: Capsule())
                Spacer()
                if let caps = model.caps {
                    Text("Mast \(caps.version) · \(caps.pages4K ? "4K" : "16K") · \(caps.x86Ordering ? "TSO" : "no-TSO")")
                        .font(.system(size: 11, weight: .medium, design: .monospaced))
                        .foregroundStyle(Color.white.opacity(0.6))
                }
            }
            .padding(.horizontal, 28)
            .padding(.top, 22)
            .padding(.bottom, 18)

            // Full-bleed horizontal game bars (no outer side margins)
            VStack(spacing: 1) {
                ForEach(MastGame.allCases) { game in
                    FullBleedGameRow(
                        game: game,
                        installed: model.hasApp(game),
                        disabled: model.isPreparing || model.isInstallingSteam || model.isRunning || !model.steamInstalled
                    ) {
                        model.launch(game: game)
                    }
                }
            }
            .background(Color.white.opacity(0.08))

            // Controls bar
            VStack(alignment: .leading, spacing: 12) {
                HStack(spacing: 14) {
                    Toggle("Fast GS", isOn: $model.fastGS)
                        .toggleStyle(.checkbox)
                        .help("MAST_INTEL_GS=shared (4–6× faster Win32/D3D11 calls under Rosetta 2)")
                        .disabled(model.isRunning)

                    Toggle("Mullion Perf", isOn: $model.fastMullion)
                        .toggleStyle(.checkbox)
                        .help("Multi-thread shader compiler, async PSO, prewarm, 512 MB cache, uncapped FPS")
                        .disabled(model.isRunning)

                    Toggle("Metal HUD", isOn: $model.metalHUD)
                        .toggleStyle(.checkbox)
                        .disabled(model.isRunning)

                    Spacer()

                    if model.isRunning {
                        Button("Stop \(model.activeTitle ?? "Mast")") {
                            model.stop()
                        }
                        .buttonStyle(.borderedProminent)
                        .tint(Color(red: 0.86, green: 0.37, blue: 0.27))
                    } else if !model.steamInstalled {
                        Button(model.isInstallingSteam ? "Downloading…" : "Install Steam") {
                            model.installSteam()
                        }
                        .buttonStyle(.borderedProminent)
                        .tint(Color(red: 0.89, green: 0.68, blue: 0.32))
                        .disabled(model.isPreparing || model.isInstallingSteam)
                    } else {
                        Button("Open Steam") {
                            model.launch(game: nil)
                        }
                        .buttonStyle(.bordered)
                        .disabled(model.isPreparing || model.prepared == nil)
                    }
                }

                HStack(spacing: 12) {
                    Text(model.statusLine)
                        .font(.system(size: 12))
                        .foregroundStyle(Color.white.opacity(0.72))
                        .lineLimit(1)
                    Spacer()
                    if model.hasSharedLibrary {
                        Button("Sync Library") { model.resyncLibrary() }
                            .buttonStyle(.link)
                            .font(.system(size: 12))
                    }
                    Button("Container") { model.openContainerFolder() }
                        .buttonStyle(.link)
                        .font(.system(size: 12))
                    Button("Mast Logs") { model.openLogsFolder() }
                        .buttonStyle(.link)
                        .font(.system(size: 12))
                }

                if let err = model.errorMessage {
                    Text(err)
                        .font(.system(size: 12, weight: .medium))
                        .foregroundStyle(Color(red: 1.0, green: 0.45, blue: 0.4))
                        .textSelection(.enabled)
                }

                if !model.eventLines.isEmpty {
                    ScrollView {
                        VStack(alignment: .leading, spacing: 3) {
                            ForEach(Array(model.eventLines.enumerated()), id: \.offset) { _, line in
                                Text(line)
                                    .font(.system(size: 11, design: .monospaced))
                                    .foregroundStyle(Color.white.opacity(0.65))
                                    .frame(maxWidth: .infinity, alignment: .leading)
                            }
                        }
                    }
                    .frame(height: 84)
                    .padding(8)
                    .background(Color.black.opacity(0.35), in: RoundedRectangle(cornerRadius: 8))
                }
            }
            .padding(.horizontal, 28)
            .padding(.vertical, 18)
        }
    }
}

final class MastAppDelegate: NSObject, NSApplicationDelegate {
    weak var model: MastLauncherModel?

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool {
        true
    }

    func applicationWillTerminate(_ notification: Notification) {
        MainActor.assumeIsolated {
            model?.shutdownSynchronously()
        }
    }
}

@main
struct MacVolvoMastApp: App {
    @NSApplicationDelegateAdaptor(MastAppDelegate.self) private var appDelegate
    @StateObject private var model = MastLauncherModel()

    var body: some Scene {
        WindowGroup("MacVolvo") {
            ContentView(model: model)
                .onAppear {
                    appDelegate.model = model
                }
        }
        .windowResizability(.contentSize)
    }
}
