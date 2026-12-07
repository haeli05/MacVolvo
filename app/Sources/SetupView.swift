import Combine
import SwiftUI
import AppKit

struct SetupView: View {
    @Bindable var model:AppModel
    @Environment(\.colorScheme) private var scheme
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var showLaunchSplash = true

    private var activeGameAccent:Color {
        model.selectedGame == .deadlock ? LauncherStyle.deadlockAccent : LauncherStyle.cs2Accent
    }

    var body:some View {
        GeometryReader { geometry in
            ScrollView {
                VStack(spacing:0) {
                    topBar
                        .padding(.horizontal,28)
                        .padding(.top,16)

                    if model.screen == .ready || model.screen == .running {
                        GamePicker(model:model)
                        VStack(spacing:12) {
                            if model.lowStorage { storageWarning }
                            if !model.firstMatchTipDismissed { FirstMatchTip { model.firstMatchTipDismissed=true } }
                            if !model.notice.isEmpty { LauncherNotice(text:model.notice) }
                        }
                        .padding(.horizontal,28)
                        .padding(.top,14)
                    } else {
                        VStack(spacing:16) {
                            if model.screen == .welcome {
                                VStack(spacing:8) {
                                    Text("Counter-Strike 2 & Deadlock on Apple Silicon")
                                        .font(LauncherStyle.font(24,.bold))
                                        .tracking(-0.4)
                                        .multilineTextAlignment(.center)
                                    Text(subtitle)
                                        .font(LauncherStyle.font(14))
                                        .foregroundStyle(.secondary)
                                        .multilineTextAlignment(.center)
                                }
                            } else {
                                LauncherHeading(title:model.title,subtitle:subtitle,compact:true)
                            }

                            details

                            if !model.notice.isEmpty { LauncherNotice(text:model.notice) }
                            if model.screen == .launching && model.graphics.phase != nil { GraphicsDetails(progress:model.graphics) }
                        }
                        .frame(maxWidth:LauncherStyle.contentWidth)
                        .padding(.horizontal,28)
                        .padding(.top,20)
                    }

                    Spacer(minLength:20)

                    VStack(spacing:12) {
                        actions
                        if model.screen == .ready || model.screen == .running {
                            PerformanceTip()
                        }
                    }
                    .padding(.horizontal,28)
                    .padding(.bottom,22)
                }
                .frame(maxWidth:.infinity)
                .frame(minHeight:geometry.size.height)
            }
            .scrollIndicators(.hidden)
        }
        .background { LauncherBackground() }
        .font(LauncherStyle.font(14)).tint(LauncherStyle.accent)
        .animation(reduceMotion ? nil : .easeInOut(duration:0.20),value:model.screen)
        .sheet(item:$model.sheet) { sheet in
            switch sheet {
            case .settings: SettingsSheet(model:model)
            case .help: HelpSheet(model:model)
            case .about: AboutSheet(model:model)
            case .uninstall: UninstallSheet(model:model).interactiveDismissDisabled(model.uninstall == .working)
            case .update: UpdateSheet(model:model).interactiveDismissDisabled(model.update == .installing)
                .onDisappear { model.updateSheetClosed() }
            case .whatsNew: WhatsNewSheet()
            case .share: ShareSheet()
            }
        }
        .task { model.startup() }
        .overlay {
            if showLaunchSplash && !model.isPreview {
                LaunchSplashOverlay { showLaunchSplash = false }
            }
        }
    }

    // Compact editorial header bar: Large live Fraunces MacVolvo wordmark + version pill on left, utility icon actions on right.
    private var topBar:some View {
        HStack(spacing:12) {
            HStack(alignment:.firstTextBaseline,spacing:10) {
                Text(Brand.name)
                    .font(LauncherStyle.font(28,.bold))
                    .tracking(-0.7)
                    .foregroundStyle(.primary)
                VersionStatus(model:model)
            }
            Spacer(minLength:8)
            HStack(spacing:6) {
                if model.screen != .moveApp && model.screen != .checking {
                    TopBarIconButton(symbol:"square.and.arrow.up",help:"Share \(Brand.name) with friends",accent:true) {
                        model.sheet = .share
                    }
                }
                TopBarIconButton(symbol:"gearshape",help:"Settings") {
                    model.sheet = .settings
                }.disabled(model.screen == .moveApp)
                TopBarIconButton(symbol:"questionmark.circle",help:"Help & FAQ") {
                    model.makeReport();model.sheet = .help
                }
                TopBarIconButton(symbol:"info.circle",help:"About \(Brand.name)") {
                    model.sheet = .about
                }
            }
        }
        .padding(.bottom,14)
        .overlay(alignment:.bottom) {
            Rectangle().fill(LauncherStyle.hairline(scheme)).frame(height:1)
        }
    }

    private var subtitle:String {
        switch model.screen {
        case .welcome: return "Set up Steam, then install Counter-Strike 2 or Deadlock."
        case .moveApp:
            if let copy=model.installedCopy { return "Version \(copy.version) is in your Applications folder. Open it from there; this disk image is ejected for you." }
            return "\(Brand.name) runs from your Applications folder. It copies itself there, ejects this disk image and opens again."
        case .checking: return "Checking your installation and available storage."
        case .readyToInstall: return model.clientInstalled ? "Finish preparing your installation. Your game files and sign-in will be kept." : "Install the game components and Steam. It takes a few minutes."
        case .preparing: return model.stage.isEmpty ? "Preparing your game environment." : model.stage
        case .launching: return model.stage == "Opening Steam" ? "Waiting for its window to appear." : model.stage
        case .installer: return "Steam’s installer is finishing. Choose Continue when it’s done."
        case .running: return "Choose Play to return to your game, or Open Steam for your Library."
        case .ready: return model.gameInstalled ? "Choose a game. Steam opens and starts it for you." : "Open Steam, sign in, then install Counter-Strike 2 or Deadlock from your Library."
        case .driveMissing: return "Your games are installed on “\(model.driveName)”. Connect the drive and this app picks up where it left off."
        case .failure: return model.failure.message
        }
    }

    @ViewBuilder private var details:some View {
        switch model.screen {
        case .welcome:
            LauncherPanel {
                VStack(alignment:.leading,spacing:12) {
                    Text("Requirements").font(LauncherStyle.font(14,.semibold))
                    VStack(alignment:.leading,spacing:8) {
                        requirement("Mac", "Apple Silicon · macOS 26.5 or later")
                        requirement("Memory", "16 GB recommended")
                        requirement("Storage", "About 70 GB free per game, on this Mac or an external SSD")
                        requirement("Also", "Steam account, internet and Rosetta")
                    }
                    Divider()
                    VStack(alignment:.leading,spacing:4) {
                        Text("Recommended · tested setup").font(LauncherStyle.font(13,.semibold))
                        Text("Tested on Apple Silicon (M2 Max & M5). Other Apple Silicon Macs may perform differently.")
                            .font(LauncherStyle.font(13)).foregroundStyle(.secondary).fixedSize(horizontal:false,vertical:true)
                    }
                }
            }
        case .moveApp:
            if model.busy {
                HStack(spacing:12) {
                    ProgressView().controlSize(.small).accessibilityLabel("Moving")
                    Text(model.stage).foregroundStyle(.secondary)
                }
            } else if model.installedCopy == nil && !model.moveReplaces.isEmpty {
                LauncherNotice(text:"This replaces \(model.moveReplaces.joined(separator:" and ")), which moves to the Trash. Your games, settings and Steam sign-in are kept.")
            }
        case .checking:
            ProgressView().controlSize(.small).accessibilityLabel("Checking your Mac")
        case .preparing:
            HStack(spacing:12) {
                ProgressView().controlSize(.small).accessibilityLabel("Setup in progress")
                if model.downloadedBytes>0 {
                    Text(ByteCountFormatter.string(fromByteCount:Int64(model.downloadedBytes),countStyle:.file)+" downloaded")
                        .monospacedDigit().foregroundStyle(.secondary)
                }
            }
        case .launching:
            TimelineView(.periodic(from:model.launchStarted,by:1)) { context in
                let seconds=max(0,Int(context.date.timeIntervalSince(model.launchStarted)))
                VStack(spacing:16) {
                    HStack(spacing:12) {
                        ProgressView().controlSize(.small).accessibilityLabel("Opening Steam")
                        Text("\(seconds / 60):\(String(format:"%02d",seconds % 60)) elapsed")
                            .font(LauncherStyle.font(14,.medium)).monospacedDigit().foregroundStyle(.secondary)
                    }
                    if seconds >= 30 {
                        Text("Taking longer than usual. Check the Dock for a Steam window.")
                            .font(LauncherStyle.font(13)).foregroundStyle(.secondary).multilineTextAlignment(.center)
                    }
                    PerformanceTip()
                    if !model.firstMatchTipDismissed { FirstMatchTip { model.firstMatchTipDismissed=true } }
                }
            }
        case .readyToInstall:
            VStack(spacing:14) {
                if model.canChangeLocation { locationPanel }
                if model.lowStorage { storageWarning }
                else if !model.gameInstalled && !model.canChangeLocation { Text("A new installation needs about 70 GB of free space per game.").foregroundStyle(.secondary).font(LauncherStyle.font(13)) }
                if model.lowMemory && !model.gameInstalled { memoryWarning }
            }
        case .installer:
            LauncherNotice(text:"If a Steam window opened during setup, close it. Then choose Continue here. This app reopens Steam with the right display settings, and you can sign in there.")
        case .failure:
            if model.failure.code == "rosetta_required" {
                Text("macOS will guide you through Apple’s installation.").font(LauncherStyle.font(13)).foregroundStyle(.secondary)
            }
        case .ready, .running:
            VStack(spacing:14) {
                GamePicker(model:model)
                if model.lowStorage { storageWarning }
                if !model.firstMatchTipDismissed { FirstMatchTip { model.firstMatchTipDismissed=true } }
            }
        case .driveMissing: EmptyView()
        }
    }

    private enum LocationChoice: Hashable { case standard, current, other }
    private var locationPanel:some View {
        let choice=Binding<LocationChoice>(
            get: { InstallLocation.isStandard(model.root) ? .standard : .current },
            set: { value in
                switch value {
                case .standard: model.useLocation(InstallLocation.standard)
                case .other: DispatchQueue.main.async { model.chooseOtherLocation() }
                case .current: break
                }
            })
        return LauncherPanel {
            VStack(alignment:.leading,spacing:8) {
                HStack(spacing:12) {
                    Text("Install location").font(LauncherStyle.font(13)).foregroundStyle(.secondary)
                    Spacer(minLength:8)
                    Picker("Install location",selection:choice) {
                        Label(InstallLocation.title(InstallLocation.standard),systemImage:"internaldrive").tag(LocationChoice.standard)
                        if !InstallLocation.isStandard(model.root) {
                            Label(InstallLocation.title(model.root),systemImage:InstallLocation.isInternal(model.root) ? "folder" : "externaldrive").tag(LocationChoice.current)
                        }
                        Divider()
                        Text("Choose Another Location…").tag(LocationChoice.other)
                    }.labelsHidden().pickerStyle(.menu).fixedSize().disabled(model.busy)
                        .help(model.root.path)
                }
                Text("Needs about 70 GB per game · \(ByteCountFormatter.string(fromByteCount:Int64(model.freeBytes),countStyle:.file)) available")
                    .font(LauncherStyle.font(13)).foregroundStyle(.secondary).monospacedDigit()
            }
        }
    }

    private var storageWarning:some View {
        let free=ByteCountFormatter.string(fromByteCount:Int64(model.freeBytes),countStyle:.file)
        let drive=InstallLocation.isStandard(model.root) ? "Your Mac has" : "“\(model.driveName)” has"
        let fix=InstallLocation.isInternal(model.root) ? "Free up space in System Settings › General › Storage" : "Free up space on the drive"
        return LauncherNotice(text:"\(drive) \(free) free. We recommend about 70 GB for each game and their updates. You can continue, but the download may stop if storage runs out. \(fix)\(model.canChangeLocation ? ", or choose another install location." : ".")",symbol:"exclamationmark.triangle")
    }

    private var memoryWarning:some View {
        LauncherNotice(text:"Your Mac has \(model.memoryBytes>>30) GB of memory. We recommend 16 GB. You can continue, but games may load slowly or stutter. Quitting other apps before you play helps.",symbol:"exclamationmark.triangle")
    }

    private func requirement(_ title:String,_ value:String)->some View {
        HStack(alignment:.top,spacing:12) {
            Text(title).foregroundStyle(.secondary).frame(width:64,alignment:.leading)
            Text(value).frame(maxWidth:.infinity,alignment:.leading)
        }.font(LauncherStyle.font(13)).fixedSize(horizontal:false,vertical:true)
    }

    @ViewBuilder private var actions:some View {
        switch model.screen {
        case .welcome:
            LauncherPrimaryAction(title:"Get Started",fullWidth:true,action:model.check).keyboardShortcut(.defaultAction).disabled(model.busy)
        case .moveApp:
            HStack(spacing:12) {
                if model.installedCopy != nil {
                    LauncherPrimaryAction(title:"Open \(Brand.name)",fullWidth:true,action:model.openInstalledCopy).keyboardShortcut(.defaultAction).disabled(model.busy)
                } else {
                    LauncherPrimaryAction(title:"Move to Applications",fullWidth:true,action:model.moveToApplications).keyboardShortcut(.defaultAction).disabled(model.busy)
                }
                Button("Quit") { model.quit() }.buttonStyle(.borderless).padding(.horizontal,10).disabled(model.busy)
            }
        case .readyToInstall:
            LauncherPrimaryAction(title:model.clientInstalled ? "Finish Setup" : "Install Steam",fullWidth:true,action:model.setup).keyboardShortcut(.defaultAction).disabled(model.busy)
        case .checking: EmptyView()
        case .preparing:
            if model.canCancel { Button("Pause Setup",action:model.cancel).buttonStyle(.bordered).buttonBorderShape(.roundedRectangle(radius:LauncherStyle.controlRadius)).controlSize(.large).keyboardShortcut(.cancelAction) }
        case .launching:
            LauncherCancelAction(title:"Cancel",action:model.cancelLaunch).keyboardShortcut(.cancelAction).disabled(!model.canCancel)
        case .installer:
            LauncherPrimaryAction(title:"Continue",fullWidth:true,action:model.finishInstaller).keyboardShortcut(.defaultAction).disabled(model.busy)
        case .ready, .running:
            if model.installedGames.contains(model.selectedGame) {
                HStack(spacing:12) {
                    LauncherPrimaryAction(title:"Play \(model.selectedGame.title)",fill:activeGameAccent,fullWidth:true,action:model.play)
                        .keyboardShortcut(.defaultAction).disabled(model.busy)
                    ClientAction(title:"Open Steam",secondary:true,action:model.launch).disabled(model.busy)
                }
            } else {
                ClientAction(title:"Open Steam",fullWidth:true,action:model.launch).keyboardShortcut(.defaultAction).disabled(model.busy)
            }
        case .driveMissing:
            VStack(spacing:10) {
                LauncherPrimaryAction(title:"Try Again",fullWidth:true,action:model.recheck).keyboardShortcut(.defaultAction).disabled(model.busy)
                Button("Set Up on This Mac Instead",action:model.useThisMac).buttonStyle(.borderless).disabled(model.busy)
            }
        case .failure:
            if model.failure.code == "rosetta_required" {
                VStack(spacing:10) {
                    LauncherPrimaryAction(title:"Install Rosetta",fullWidth:true,action:model.installRosetta).keyboardShortcut(.defaultAction).disabled(model.busy)
                    Button("Check Again",action:retry).buttonStyle(.borderless).disabled(model.busy)
                }
            } else {
                LauncherPrimaryAction(title:model.failure.code == "cancelled" ? "Resume Setup" : "Try Again",fullWidth:true,action:retry).keyboardShortcut(.defaultAction).disabled(model.busy)
            }
        }
    }

    private func retry() {
        if model.failure.code == "close_installer_client" { model.finishInstaller() }
        else if ["run_from_installed_app","app_move_failed","app_name_taken"].contains(model.failure.code) { model.moveToApplications() }
        else if model.failure.code == "install_location_unavailable" { model.recheck() }
        else if model.clientInstalled && model.state["prepared_runtime"] as? String != model.release?.runtimeVersion { model.setup() }
        else if model.clientInstalled { model.launch() }
        else if model.state["active_runtime"] != nil { model.setup() }
        else { model.check() }
    }
}

private struct TopBarIconButton: View {
    let symbol:String
    let help:String
    var accent=false
    let action:()->Void
    @Environment(\.colorScheme) private var scheme
    @Environment(\.isEnabled) private var enabled
    @State private var hovering=false
    var body:some View {
        Button(action:action) {
            Image(systemName:symbol)
                .font(.system(size:14,weight:.medium))
                .foregroundStyle(accent ? LauncherStyle.accent : (enabled ? Color.primary : Color.secondary))
                .frame(width:32,height:32)
                .background(
                    (accent ? LauncherStyle.accent.opacity(hovering ? 0.18 : 0.10) : LauncherStyle.surface(scheme).opacity(hovering ? 1 : 0.7)),
                    in:RoundedRectangle(cornerRadius:8,style:.continuous)
                )
                .overlay {
                    RoundedRectangle(cornerRadius:8,style:.continuous)
                        .strokeBorder(accent ? LauncherStyle.accent.opacity(hovering ? 0.45 : 0.25) : LauncherStyle.hairline(scheme),lineWidth:1)
                }
                .contentShape(RoundedRectangle(cornerRadius:8,style:.continuous))
        }
        .buttonStyle(.plain)
        .help(help)
        .accessibilityLabel(help)
        .onHover { hovering=$0 }
    }
}

// Compact version pill beside the top-bar wordmark.
struct VersionStatus: View {
    @Bindable var model:AppModel
    @Environment(\.colorScheme) private var scheme
    var body:some View {
        HStack(spacing:6) {
            Button { model.sheet = .whatsNew } label: {
                Text("v\(UpdateCheck.installed)")
                    .font(.system(size:11,weight:.semibold,design:.monospaced))
                    .foregroundStyle(.secondary)
                    .padding(.horizontal,7).padding(.vertical,3)
                    .background(LauncherStyle.surface(scheme),in:RoundedRectangle(cornerRadius:6,style:.continuous))
                    .overlay { RoundedRectangle(cornerRadius:6,style:.continuous).strokeBorder(LauncherStyle.hairline(scheme),lineWidth:1) }
            }
            .buttonStyle(.plain)
            .help("See what’s new in \(Brand.name) \(UpdateCheck.installed)")

            switch model.update {
            case .available(let item):
                Button { model.sheet = .update } label: {
                    HStack(spacing:4) {
                        Image(systemName:"arrow.down.circle.fill").font(.system(size:11))
                        Text("Update \(item.version)").font(.system(size:11,weight:.semibold))
                    }
                    .foregroundStyle(LauncherStyle.ink)
                    .padding(.horizontal,8).padding(.vertical,3)
                    .background(LauncherStyle.accent,in:RoundedRectangle(cornerRadius:6,style:.continuous))
                }
                .buttonStyle(.plain)
                .help("See what’s new and install the update")
            case .downloading, .installing:
                Button("Updating…") { model.sheet = .update }
                    .font(.system(size:11,weight:.medium))
                    .buttonStyle(.borderless)
                    .foregroundStyle(LauncherStyle.accent)
            default: EmptyView()
            }
        }
    }
}

struct PerformanceTip: View {
    var body:some View {
        Label("Close background apps while playing for the smoothest frame pacing.",systemImage:"bolt.fill")
            .font(LauncherStyle.font(12)).foregroundStyle(.secondary).multilineTextAlignment(.center)
            .fixedSize(horizontal:false,vertical:true)
    }
}

struct FirstMatchTip: View {
    let dismiss:()->Void
    var body:some View {
        HStack(alignment:.top,spacing:10) {
            Label {
                Text("Your first matches can stutter briefly while your Mac compiles the game’s Metal shaders. Prepared shaders are cached for future sessions.")
                    .lineSpacing(2).fixedSize(horizontal:false,vertical:true)
            } icon: { Image(systemName:"sparkles").foregroundStyle(LauncherStyle.accent) }
            Spacer(minLength:0)
            Button(action:dismiss) { Image(systemName:"xmark").font(.system(size:10,weight:.bold)).frame(width:20,height:20).contentShape(Rectangle()) }
                .buttonStyle(.borderless).foregroundStyle(.secondary).help("Dismiss this tip").accessibilityLabel("Dismiss tip")
        }.font(LauncherStyle.font(12)).foregroundStyle(.secondary)
            .padding(12).frame(maxWidth:.infinity,alignment:.leading)
            .background(LauncherStyle.accent.opacity(0.08),in:RoundedRectangle(cornerRadius:LauncherStyle.radius,style:.continuous))
            .overlay { RoundedRectangle(cornerRadius:LauncherStyle.radius,style:.continuous).strokeBorder(LauncherStyle.accent.opacity(0.18),lineWidth:1) }
    }
}

// True edge-to-edge full-width horizontal game bands with zero margin/borders and smooth hover color floods.
struct GamePicker: View {
    @Bindable var model:AppModel
    @State private var main=MainDisplay.current
    private let tick=Timer.publish(every:15,on:.main,in:.common).autoconnect()

    var body:some View {
        VStack(spacing:0) {
            ForEach(AppModel.Game.allCases) { game in
                GameRowBar(model:model,game:game,main:main)
            }
            if !model.installedGames.contains(model.selectedGame) {
                LauncherNotice(text:"\(model.selectedGame.title) isn’t installed yet. Open Steam, find it in your Library (or Store) and click Install. It appears here automatically once installed.",symbol:"arrow.down.circle")
                    .padding(.horizontal,28)
                    .padding(.top,14)
            }
        }
        .frame(maxWidth:.infinity)
        .onReceive(tick) { _ in model.refreshGames() }
        .onReceive(NotificationCenter.default.publisher(for:NSApplication.didChangeScreenParametersNotification)) { _ in main=MainDisplay.current }
    }
}

private struct GameRowBar: View {
    @Bindable var model:AppModel
    let game:AppModel.Game
    let main:MainDisplay?
    @Environment(\.colorScheme) private var scheme
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var hovering=false

    private var tint:Color {
        game == .deadlock ? LauncherStyle.deadlockAccent : LauncherStyle.cs2Accent
    }
    private var selected:Bool { model.selectedGame == game }
    private var installed:Bool { model.installedGames.contains(game) }

    var body:some View {
        let activeTint=hovering || selected
        let fillOpacity:Double = hovering ? (scheme == .dark ? 0.30 : 0.18) : (selected ? (scheme == .dark ? 0.14 : 0.08) : 0)

        HStack(spacing:16) {
            Button { model.selectedGame=game } label: {
                HStack(spacing:14) {
                    Rectangle()
                        .fill(activeTint ? tint : Color.clear)
                        .frame(width:4,height:44)

                    VStack(alignment:.leading,spacing:5) {
                        HStack(spacing:8) {
                            Text(game.title)
                                .font(LauncherStyle.font(22,.bold))
                                .tracking(-0.3)
                                .foregroundStyle(hovering ? tint : .primary)
                                .lineLimit(1)
                            if selected {
                                Image(systemName:"checkmark.circle.fill")
                                    .font(.system(size:14,weight:.semibold))
                                    .foregroundStyle(tint)
                            }
                        }

                        HStack(spacing:8) {
                            HStack(spacing:5) {
                                Circle()
                                    .fill(installed ? tint : Color.secondary.opacity(0.45))
                                    .frame(width:6,height:6)
                                Text(installed ? "Installed" : "Not installed")
                                    .font(.system(size:11,weight:.semibold))
                                    .foregroundStyle(installed ? tint : .secondary)
                            }
                            Text("· Source 2 · DX11/Metal")
                                .font(.system(size:11,weight:.medium,design:.monospaced))
                                .foregroundStyle(.secondary)
                        }
                    }
                    Spacer(minLength:8)
                }
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .disabled(model.busy)
            .accessibilityLabel("\(game.title), \(installed ? "installed" : "not installed")")
            .accessibilityAddTraits(selected ? .isSelected : [])

            VStack(alignment:.trailing,spacing:6) {
                LaunchResolutionPicker(
                    gameName:game.title,
                    resolution:model.resolution(for:game),
                    main:main,
                    disabled:model.busy || model.running == .game
                ) { model.chooseResolution($0,for:game) }
                    .font(LauncherStyle.font(12))

                Toggle("Fullscreen",isOn:Binding(get:{ model.fullscreen(game) },set:{ model.setFullscreen(game,$0) }))
                    .toggleStyle(.switch).controlSize(.small).font(LauncherStyle.font(12))
                    .disabled(model.busy || model.running == .game)
                    .accessibilityLabel("\(game.title) fullscreen")
            }
            .fixedSize()
        }
        .padding(.horizontal,28)
        .padding(.vertical,18)
        .frame(maxWidth:.infinity)
        .background {
            ZStack {
                LauncherStyle.surface(scheme).opacity(selected || hovering ? 0.95 : 0.45)
                if fillOpacity > 0 {
                    LinearGradient(
                        colors:[tint.opacity(fillOpacity),tint.opacity(fillOpacity * 0.25)],
                        startPoint:.leading,endPoint:.trailing
                    )
                }
            }
        }
        .contentShape(Rectangle())
        .animation(reduceMotion ? nil : .easeOut(duration:0.15),value:hovering)
        .animation(reduceMotion ? nil : .easeOut(duration:0.15),value:selected)
        .onHover { hovering=$0 }
    }
}
