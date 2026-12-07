import SwiftUI
import AppKit

// Shared visual vocabulary — Occult-Noir Editorial aesthetic.
// Display headings, game titles, and buttons (semibold and up, or 17 pt and up) are set
// in Fraunces (SIL OFL 1.1, Resources/Fonts); smaller UI copy stays in SF Pro for crisp
// macOS legibility.
enum LauncherStyle {
    // Burnished antique brass accent (warm amber-gold in dark mode, deep bronze in light).
    static let accent=Color(nsColor:NSColor(name:nil) { appearance in
        appearance.bestMatch(from:[.darkAqua,.aqua]) == .darkAqua
            ? NSColor(calibratedRed:0.89,green:0.68,blue:0.32,alpha:1)
            : NSColor(calibratedRed:0.68,green:0.46,blue:0.14,alpha:1)
    })
    static let cs2Accent=Color(nsColor:NSColor(name:nil) { appearance in
        appearance.bestMatch(from:[.darkAqua,.aqua]) == .darkAqua
            ? NSColor(calibratedRed:0.90,green:0.68,blue:0.28,alpha:1)
            : NSColor(calibratedRed:0.72,green:0.49,blue:0.12,alpha:1)
    })
    static let deadlockAccent=Color(nsColor:NSColor(name:nil) { appearance in
        appearance.bestMatch(from:[.darkAqua,.aqua]) == .darkAqua
            ? NSColor(calibratedRed:0.86,green:0.37,blue:0.27,alpha:1)
            : NSColor(calibratedRed:0.72,green:0.25,blue:0.18,alpha:1)
    })
    static let ink=Color(nsColor:NSColor(name:nil) { appearance in
        appearance.bestMatch(from:[.darkAqua,.aqua]) == .darkAqua
            ? NSColor(calibratedRed:0.06,green:0.06,blue:0.08,alpha:1)
            : .white
    })
    static let contentWidth:CGFloat=580
    static let radius:CGFloat=12
    static let controlRadius:CGFloat=10

    private static let displayFonts:Bool={
        guard let folder=Bundle.main.resourceURL?.appendingPathComponent("Fonts"),
              let files=try? FileManager.default.contentsOfDirectory(at:folder,includingPropertiesForKeys:nil) else { return false }
        for file in files where file.pathExtension == "ttf" { CTFontManagerRegisterFontsForURL(file as CFURL,.process,nil) }
        return NSFont(name:"Fraunces-Bold",size:12) != nil
    }()

    static func font(_ size:CGFloat, _ weight:Font.Weight = .regular) -> Font {
        let display=weight == .semibold || weight == .bold || weight == .heavy || weight == .black || size >= 17
        guard display && displayFonts else { return .system(size:size,weight:weight) }
        let face=weight == .heavy || weight == .black ? "Fraunces-9ptBlack"
            : weight == .bold ? "Fraunces-Bold"
            : weight == .semibold ? "Fraunces-SemiBold" : "Fraunces-Regular"
        return .custom(face,fixedSize:size)
    }

    static func ground(_ scheme:ColorScheme) -> Color {
        scheme == .dark ? Color(red:0.055,green:0.058,blue:0.075) : Color(red:0.965,green:0.957,blue:0.941)
    }
    static func surface(_ scheme:ColorScheme) -> Color {
        scheme == .dark ? Color(red:0.095,green:0.102,blue:0.130) : .white
    }
    static func elevated(_ scheme:ColorScheme) -> Color {
        scheme == .dark ? Color(red:0.130,green:0.140,blue:0.178) : Color(red:0.935,green:0.925,blue:0.905)
    }
    static func hairline(_ scheme:ColorScheme) -> Color {
        scheme == .dark ? Color.white.opacity(0.09) : Color.black.opacity(0.09)
    }
}

struct LauncherBackground: View {
    @Environment(\.colorScheme) private var scheme
    var body:some View {
        ZStack {
            LauncherStyle.ground(scheme)
            RadialGradient(
                colors:[
                    LauncherStyle.accent.opacity(scheme == .dark ? 0.11 : 0.08),
                    LauncherStyle.deadlockAccent.opacity(scheme == .dark ? 0.04 : 0.02),
                    .clear
                ],
                center:.init(x:0.5,y:0.0),
                startRadius:20,
                endRadius:460
            )
        }
        .ignoresSafeArea().allowsHitTesting(false).accessibilityHidden(true)
    }
}

struct AppArtwork: View {
    var size:CGFloat=112
    var badge:String?
    private var artwork:NSImage {
        Bundle.main.url(forResource:"AppIcon",withExtension:"icns").flatMap { NSImage(contentsOf:$0) }
            ?? NSImage(named:NSImage.applicationIconName) ?? NSImage()
    }
    var body:some View {
        Image(nsImage:artwork).resizable().interpolation(.high).frame(width:size,height:size)
            .overlay(alignment:.bottomTrailing) {
                if let badge {
                    Image(systemName:badge).font(.system(size:20,weight:.semibold))
                        .foregroundStyle(LauncherStyle.ink).frame(width:40,height:40)
                        .background(LauncherStyle.accent,in:Circle()).offset(x:6,y:4)
                }
            }.accessibilityHidden(true)
    }
}

struct LauncherHeading: View {
    let title:String
    let subtitle:String
    var compact=false
    var body:some View {
        VStack(spacing:8) {
            Text(title).font(LauncherStyle.font(compact ? 24 : 30,.bold))
                .tracking(-0.5).foregroundStyle(.primary).accessibilityAddTraits(.isHeader)
            if !subtitle.isEmpty {
                Text(subtitle).font(LauncherStyle.font(14)).lineSpacing(3).foregroundStyle(.secondary)
            }
        }.multilineTextAlignment(.center).fixedSize(horizontal:false,vertical:true)
    }
}

struct LauncherPanel<Content:View>: View {
    @Environment(\.colorScheme) private var scheme
    var inset:CGFloat=16
    @ViewBuilder let content:Content
    var body:some View {
        content.padding(inset).frame(maxWidth:.infinity,alignment:.leading)
            .background(LauncherStyle.surface(scheme),in:RoundedRectangle(cornerRadius:LauncherStyle.radius,style:.continuous))
            .overlay { RoundedRectangle(cornerRadius:LauncherStyle.radius,style:.continuous).strokeBorder(LauncherStyle.hairline(scheme),lineWidth:1) }
    }
}

struct LauncherPrimaryAction: View {
    let title:String
    var fill:Color=LauncherStyle.accent
    var fullWidth=false
    let action:()->Void
    var body:some View {
        Button(action:action) { Text(title).font(LauncherStyle.font(15,.bold)) }
            .buttonStyle(LauncherActionStyle(fill:fill,fullWidth:fullWidth))
    }
}

/// "Open Steam": neutral game-controller button.
struct ClientAction: View {
    let title:String
    var secondary=false
    var fullWidth=false
    let action:()->Void
    var body:some View {
        Button(action:action) {
            HStack(spacing:8) {
                Image(systemName:"gamecontroller.fill").font(.system(size:14,weight:.semibold)).accessibilityHidden(true)
                Text(title).font(LauncherStyle.font(14,.semibold))
            }
        }.buttonStyle(secondary
            ? LauncherActionStyle(fill:Color.primary.opacity(0.08),text:.primary,bordered:true,fullWidth:fullWidth)
            : LauncherActionStyle(fullWidth:fullWidth))
    }
}

/// Stops what the launcher is doing (the launching screen's Cancel).
struct LauncherCancelAction: View {
    let title:String
    let action:()->Void
    var body:some View {
        Button(action:action) { Text(title).font(LauncherStyle.font(14,.semibold)) }
            .buttonStyle(LauncherActionStyle(fill:Color.primary.opacity(0.09),text:.primary,bordered:true))
    }
}

private struct LauncherActionStyle: ButtonStyle {
    var fill=LauncherStyle.accent
    var text=LauncherStyle.ink
    var bordered=false
    var fullWidth=false
    func makeBody(configuration:Configuration)->some View {
        LauncherActionBody(configuration:configuration,fill:fill,text:text,bordered:bordered,fullWidth:fullWidth)
    }
}

private struct LauncherActionBody: View {
    let configuration:ButtonStyleConfiguration
    let fill:Color
    let text:Color
    let bordered:Bool
    let fullWidth:Bool
    @Environment(\.isEnabled) private var enabled
    @Environment(\.isFocused) private var focused
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var hovering=false
    var body:some View {
        let shape=RoundedRectangle(cornerRadius:LauncherStyle.controlRadius,style:.continuous)
        configuration.label
            .frame(minWidth:fullWidth ? nil : 168,maxWidth:fullWidth ? .infinity : nil,minHeight:44)
            .padding(.horizontal,18)
            .foregroundStyle(enabled ? text : Color.secondary)
            .background(enabled ? fill.opacity(hovering ? 0.90 : 1.0) : Color.secondary.opacity(0.12),in:shape)
            .contentShape(shape)
            .overlay {
                if focused {
                    shape.strokeBorder(Color.primary.opacity(0.8),lineWidth:2).padding(2)
                } else if bordered {
                    shape.strokeBorder(Color.primary.opacity(hovering ? 0.22 : 0.12),lineWidth:1)
                }
            }
            .opacity(configuration.isPressed ? 0.84 : 1)
            .scaleEffect(configuration.isPressed && !reduceMotion ? 0.985 : 1)
            .animation(reduceMotion ? nil : .easeOut(duration:0.14),value:configuration.isPressed)
            .onHover { hovering=$0 }
    }
}

struct LauncherNotice: View {
    let text:String
    var symbol="info.circle"
    /// A button under the text that does what it asks.
    var action:(title:String, run:()->Void)?=nil
    var body:some View {
        Label {
            VStack(alignment:.leading,spacing:10) {
                Text(text).lineSpacing(3).fixedSize(horizontal:false,vertical:true)
                if let action {
                    Button(action.title,action:action.run).buttonStyle(.bordered).buttonBorderShape(.roundedRectangle(radius:8)).foregroundStyle(.primary)
                }
            }
        } icon: { Image(systemName:symbol).foregroundStyle(LauncherStyle.accent) }
            .font(LauncherStyle.font(13)).foregroundStyle(.secondary)
            .padding(14).frame(maxWidth:.infinity,alignment:.leading)
            .background(LauncherStyle.accent.opacity(0.09),in:RoundedRectangle(cornerRadius:LauncherStyle.radius,style:.continuous))
            .overlay { RoundedRectangle(cornerRadius:LauncherStyle.radius,style:.continuous).strokeBorder(LauncherStyle.accent.opacity(0.18),lineWidth:1) }
    }
}

struct SheetHero: View {
    let symbol:String
    let title:String
    let subtitle:String
    var body:some View {
        VStack(spacing:16) {
            Image(systemName:symbol).font(.system(size:26,weight:.medium))
                .foregroundStyle(LauncherStyle.accent).frame(width:58,height:58)
                .background(LauncherStyle.accent.opacity(0.13),in:RoundedRectangle(cornerRadius:14,style:.continuous))
                .overlay { RoundedRectangle(cornerRadius:14,style:.continuous).strokeBorder(LauncherStyle.accent.opacity(0.24),lineWidth:1) }
                .accessibilityHidden(true)
            LauncherHeading(title:title,subtitle:subtitle,compact:true)
        }
    }
}
