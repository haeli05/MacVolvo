import SwiftUI
import AppKit
import UniformTypeIdentifiers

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

struct DetectedSteamGame: Identifiable, Hashable {
    let appID: String
    let name: String
    var id: String { appID }
}

struct CustomMastGame: Identifiable, Codable, Hashable {
    let id: UUID
    let name: String
    let path: String

    init(id: UUID = UUID(), name: String, path: String) {
        self.id = id
        self.name = name
        self.path = path
    }
}

@MainActor
final class MastLauncherModel: ObservableObject {
    @Published var caps: MastCapabilitiesInfo?
    @Published var prepared: MastPreparedSteam?
    @Published var customGames: [CustomMastGame] = []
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
    private static let customGamesKey = "MacVolvo.CustomMastGames.v1"

    init() {
        if let data = UserDefaults.standard.data(forKey: Self.customGamesKey),
           let decoded = try? JSONDecoder().decode([CustomMastGame].self, from: data) {
            customGames = decoded
        }
    }

    private func saveCustomGames() {
        if let data = try? JSONEncoder().encode(customGames) {
            UserDefaults.standard.set(data, forKey: Self.customGamesKey)
        }
    }

    var steamInstalled: Bool {
        prepared?.steamInstalled ?? false
    }

    var hasSharedLibrary: Bool {
        (prepared?.sharedDrivePath?.isEmpty == false)
    }

    var otherSteamGames: [DetectedSteamGame] {
        guard let map = prepared?.detectedAppNames else { return [] }
        let featured: Set<String> = [MastGame.cs2.rawValue, MastGame.deadlock.rawValue]
        return map
            .filter { !featured.contains($0.key) }
            .map { DetectedSteamGame(appID: $0.key, name: $0.value) }
            .sorted { $0.name.localizedCaseInsensitiveCompare($1.name) == .orderedAscending }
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
                        self.statusLine = "Steam not installed yet — click Install Steam or add a .exe."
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
        Task { [weak self] in
            guard let self else { return }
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

    func pickAndAddExe(runImmediately: Bool) {
        let panel = NSOpenPanel()
        panel.title = runImmediately ? "Run Windows Executable or Installer" : "Add Windows Game (.exe)"
        panel.prompt = runImmediately ? "Run" : "Add"
        panel.canChooseFiles = true
        panel.canChooseDirectories = false
        panel.allowsMultipleSelection = false
        if let exeType = UTType(filenameExtension: "exe") {
            panel.allowedContentTypes = [exeType]
        }
        guard panel.runModal() == .OK, let url = panel.url else { return }
        let path = url.path
        let name = url.deletingPathExtension().lastPathComponent
        if !runImmediately {
            if !customGames.contains(where: { $0.path == path }) {
                customGames.append(CustomMastGame(name: name, path: path))
                saveCustomGames()
                appendLog("Added custom game: \(name)")
            }
        } else {
            launchExecutable(name: name, path: path)
        }
    }

    func removeCustomGame(_ game: CustomMastGame) {
        customGames.removeAll { $0.id == game.id }
        saveCustomGames()
    }

    func resyncLibrary() {
        guard let prepared else { bootstrap(); return }
        do {
            try MastBridge.resyncLibraryManifests(forPrepared: prepared)
            bootstrap()
            appendLog("Refreshed Steam library.")
        } catch {
            errorMessage = error.localizedDescription
        }
    }

    func launch(game: MastGame?) {
        launchSteamApp(appID: game?.rawValue, title: game?.title ?? "Steam")
    }

    func launchSteamApp(appID: String?, title: String) {
        guard let prepared, prepared.steamInstalled else {
            if prepared != nil { installSteam() } else { bootstrap() }
            return
        }
        errorMessage = nil
        appendLog("Launching \(title) via Mast (Mullion, Fast GS: \(fastGS ? "on" : "off"), Mullion Perf: \(fastMullion ? "on" : "off"), HUD: \(metalHUD ? "on" : "off"))…")
        do {
            try bridge.launchPrepared(
                prepared,
                appID: appID,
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
            statusLine = "Running \(title) under Mast \(caps?.version ?? "1.1.0")"
        } catch {
            errorMessage = error.localizedDescription
            statusLine = "Launch failed"
        }
    }

    func launchExecutable(name: String, path: String) {
        guard !isRunning else { return }
        errorMessage = nil
        appendLog("Launching \(name) via Mast (\(URL(fileURLWithPath: path).lastPathComponent))…")
        do {
            try bridge.launchExecutable(
                atPath: path,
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
            activeTitle = name
            statusLine = "Running \(name) under Mast \(caps?.version ?? "1.1.0")"
        } catch {
            errorMessage = error.localizedDescription
            statusLine = "Launch failed"
        }
    }

    func stop() {
        appendLog("Stopping Mast & game processes…")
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
            .padding(.vertical, 18)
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

struct CompactGameRow: View {
    let title: String
    let subtitle: String
    let badge: String
    let disabled: Bool
    let onLaunch: () -> Void
    let onRemove: (() -> Void)?
    @State private var hovering = false

    var body: some View {
        HStack(spacing: 12) {
            Button(action: onLaunch) {
                HStack(spacing: 12) {
                    VStack(alignment: .leading, spacing: 3) {
                        HStack(spacing: 8) {
                            Text(title)
                                .font(.system(size: 15, weight: .semibold))
                                .foregroundStyle(.white)
                                .lineLimit(1)
                            Text(badge)
                                .font(.system(size: 10, weight: .semibold, design: .monospaced))
                                .foregroundStyle(Color.white.opacity(0.62))
                                .padding(.horizontal, 7)
                                .padding(.vertical, 2)
                                .background(Color.white.opacity(0.09), in: Capsule())
                        }
                        Text(subtitle)
                            .font(.system(size: 11.5))
                            .foregroundStyle(Color.white.opacity(0.45))
                            .lineLimit(1)
                            .truncationMode(.middle)
                    }
                    Spacer()
                    Text("PLAY")
                        .font(.system(size: 12, weight: .bold, design: .monospaced))
                        .tracking(0.8)
                        .foregroundStyle(hovering ? Color(red: 0.06, green: 0.06, blue: 0.08) : Color(red: 0.89, green: 0.68, blue: 0.32))
                        .padding(.horizontal, 12)
                        .padding(.vertical, 6)
                        .background(
                            hovering ? Color(red: 0.89, green: 0.68, blue: 0.32) : Color(red: 0.89, green: 0.68, blue: 0.32).opacity(0.14),
                            in: RoundedRectangle(cornerRadius: 6)
                        )
                }
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .disabled(disabled)

            if let onRemove {
                Button(action: onRemove) {
                    Image(systemName: "xmark")
                        .font(.system(size: 11, weight: .semibold))
                        .foregroundStyle(Color.white.opacity(0.45))
                        .padding(6)
                }
                .buttonStyle(.plain)
                .help("Remove from list")
            }
        }
        .padding(.horizontal, 14)
        .padding(.vertical, 11)
        .background(hovering ? Color.white.opacity(0.08) : Color.white.opacity(0.04), in: RoundedRectangle(cornerRadius: 9))
        .opacity(disabled ? 0.45 : 1.0)
        .onHover { hovering = $0 }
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
        .frame(width: 700)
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
                Text("v2.1 · MAST")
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
            .padding(.top, 20)
            .padding(.bottom, 16)

            // Featured Source 2 full-bleed rows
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

            // Other Steam games & custom .exe games
            VStack(alignment: .leading, spacing: 12) {
                HStack(spacing: 10) {
                    VStack(alignment: .leading, spacing: 2) {
                        Text("Other Windows Games")
                            .font(MastFonts.display(18, bold: true))
                            .foregroundStyle(.white)
                        Text("Auto-detected Steam titles plus any standalone Windows game or launcher (.exe)")
                            .font(.system(size: 11.5))
                            .foregroundStyle(Color.white.opacity(0.5))
                    }
                    Spacer()
                    Button("+ Add .exe") {
                        model.pickAndAddExe(runImmediately: false)
                    }
                    .buttonStyle(.bordered)
                    .controlSize(.regular)
                    .disabled(model.isRunning)

                    Button("Run Installer…") {
                        model.pickAndAddExe(runImmediately: true)
                    }
                    .buttonStyle(.bordered)
                    .controlSize(.regular)
                    .disabled(model.isRunning)
                }

                Group {
                    if model.otherSteamGames.isEmpty && model.customGames.isEmpty {
                        VStack(spacing: 10) {
                            Spacer()
                            Image(systemName: "gamecontroller")
                                .font(.system(size: 28, weight: .light))
                                .foregroundStyle(Color.white.opacity(0.35))
                            Text("No other Windows games added yet")
                                .font(.system(size: 14, weight: .semibold))
                                .foregroundStyle(Color.white.opacity(0.78))
                            Text("Install any game through Open Steam, or add/run any Windows .exe installer (GOG, Battle.net, Epic, standalone games) directly with Mast 1.1.")
                                .font(.system(size: 12))
                                .foregroundStyle(Color.white.opacity(0.48))
                                .multilineTextAlignment(.center)
                                .frame(maxWidth: 460)
                            HStack(spacing: 10) {
                                Button("+ Add Windows Game (.exe)") {
                                    model.pickAndAddExe(runImmediately: false)
                                }
                                .buttonStyle(.borderedProminent)
                                .tint(Color(red: 0.89, green: 0.68, blue: 0.32))
                                .disabled(model.isRunning)

                                Button("Run Installer (.exe)…") {
                                    model.pickAndAddExe(runImmediately: true)
                                }
                                .buttonStyle(.bordered)
                                .disabled(model.isRunning)
                            }
                            .padding(.top, 4)
                            Spacer()
                        }
                        .frame(maxWidth: .infinity)
                        .frame(minHeight: 240)
                    } else {
                        ScrollView {
                            VStack(spacing: 8) {
                                ForEach(model.otherSteamGames) { app in
                                    CompactGameRow(
                                        title: app.name,
                                        subtitle: "Steam Library · Mast + Mullion",
                                        badge: "Steam · \(app.appID)",
                                        disabled: model.isPreparing || model.isInstallingSteam || model.isRunning || !model.steamInstalled,
                                        onLaunch: { model.launchSteamApp(appID: app.appID, title: app.name) },
                                        onRemove: nil
                                    )
                                }
                                ForEach(model.customGames) { custom in
                                    CompactGameRow(
                                        title: custom.name,
                                        subtitle: custom.path,
                                        badge: "Custom .exe",
                                        disabled: model.isRunning,
                                        onLaunch: { model.launchExecutable(name: custom.name, path: custom.path) },
                                        onRemove: { model.removeCustomGame(custom) }
                                    )
                                }
                            }
                            .padding(10)
                        }
                        .frame(minHeight: 240, maxHeight: 320)
                    }
                }
                .background(Color.black.opacity(0.28), in: RoundedRectangle(cornerRadius: 12))
                .overlay(
                    RoundedRectangle(cornerRadius: 12)
                        .stroke(Color.white.opacity(0.08), lineWidth: 1)
                )
            }
            .padding(.horizontal, 28)
            .padding(.top, 18)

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
                    Button(model.hasSharedLibrary ? "Sync Library" : "Refresh") { model.resyncLibrary() }
                        .buttonStyle(.link)
                        .font(.system(size: 12))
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
            .padding(.vertical, 16)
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
