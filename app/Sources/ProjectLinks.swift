import SwiftUI
import AppKit

// Offline vector from GitHub's official favicon. See GITHUB-MARK-NOTICE.txt.
private struct GitHubMark:Shape {
    func path(in rect:CGRect)->Path {
        var p=Path()
        p.move(to:CGPoint(x:16,y:0))
        p.addCurve(to:CGPoint(x:0,y:16),control1:CGPoint(x:7.16,y:0),control2:CGPoint(x:0,y:7.16))
        p.addCurve(to:CGPoint(x:10.94,y:31.18),control1:CGPoint(x:0,y:23.08),control2:CGPoint(x:4.58,y:29.06))
        p.addCurve(to:CGPoint(x:12.04,y:30.42),control1:CGPoint(x:11.74,y:31.32),control2:CGPoint(x:12.04,y:30.84))
        p.addCurve(to:CGPoint(x:12.02,y:27.44),control1:CGPoint(x:12.04,y:30.04),control2:CGPoint(x:12.02,y:28.78))
        p.addCurve(to:CGPoint(x:6.64,y:25.56),control1:CGPoint(x:8,y:28.18),control2:CGPoint(x:6.96,y:26.46))
        p.addCurve(to:CGPoint(x:5,y:23.3),control1:CGPoint(x:6.46,y:25.1),control2:CGPoint(x:5.68,y:23.68))
        p.addCurve(to:CGPoint(x:4.98,y:22.24),control1:CGPoint(x:4.44,y:23),control2:CGPoint(x:3.64,y:22.26))
        p.addCurve(to:CGPoint(x:7.44,y:23.88),control1:CGPoint(x:6.24,y:22.22),control2:CGPoint(x:7.14,y:23.4))
        p.addCurve(to:CGPoint(x:12.1,y:25.2),control1:CGPoint(x:8.88,y:26.3),control2:CGPoint(x:11.18,y:25.62))
        p.addCurve(to:CGPoint(x:13.12,y:23.06),control1:CGPoint(x:12.24,y:24.16),control2:CGPoint(x:12.66,y:23.46))
        p.addCurve(to:CGPoint(x:5.84,y:15.16),control1:CGPoint(x:9.56,y:22.66),control2:CGPoint(x:5.84,y:21.28))
        p.addCurve(to:CGPoint(x:7.48,y:10.86),control1:CGPoint(x:5.84,y:13.42),control2:CGPoint(x:6.46,y:11.98))
        p.addCurve(to:CGPoint(x:7.64,y:6.62),control1:CGPoint(x:7.32,y:10.46),control2:CGPoint(x:6.76,y:8.82))
        p.addCurve(to:CGPoint(x:12.04,y:8.26),control1:CGPoint(x:7.64,y:6.62),control2:CGPoint(x:8.98,y:6.2))
        p.addCurve(to:CGPoint(x:16.04,y:7.72),control1:CGPoint(x:13.32,y:7.9),control2:CGPoint(x:14.68,y:7.72))
        p.addCurve(to:CGPoint(x:20.04,y:8.26),control1:CGPoint(x:17.4,y:7.72),control2:CGPoint(x:18.76,y:7.9))
        p.addCurve(to:CGPoint(x:24.44,y:6.62),control1:CGPoint(x:23.1,y:6.18),control2:CGPoint(x:24.44,y:6.62))
        p.addCurve(to:CGPoint(x:24.6,y:10.86),control1:CGPoint(x:25.32,y:8.82),control2:CGPoint(x:24.76,y:10.46))
        p.addCurve(to:CGPoint(x:26.24,y:15.16),control1:CGPoint(x:25.62,y:11.98),control2:CGPoint(x:26.24,y:13.4))
        p.addCurve(to:CGPoint(x:18.94,y:23.06),control1:CGPoint(x:26.24,y:21.3),control2:CGPoint(x:22.5,y:22.66))
        p.addCurve(to:CGPoint(x:20.02,y:26.02),control1:CGPoint(x:19.52,y:23.56),control2:CGPoint(x:20.02,y:24.52))
        p.addCurve(to:CGPoint(x:20,y:30.42),control1:CGPoint(x:20.02,y:28.16),control2:CGPoint(x:20,y:29.88))
        p.addCurve(to:CGPoint(x:21.1,y:31.18),control1:CGPoint(x:20,y:30.84),control2:CGPoint(x:20.3,y:31.34))
        p.addCurve(to:CGPoint(x:32,y:16),control1:CGPoint(x:27.42,y:29.06),control2:CGPoint(x:32,y:23.06))
        p.addCurve(to:CGPoint(x:16,y:0),control1:CGPoint(x:32,y:7.16),control2:CGPoint(x:24.84,y:0))
        p.addLine(to:CGPoint(x:p.currentPoint!.x,y:0))
        p.closeSubpath()
        let scale=min(rect.width,rect.height)/32
        return p.applying(CGAffineTransform(scaleX:scale,y:scale))
    }
}
struct RepositoryLink:View {
    var compact=false
    var body:some View {
        Link(destination:Brand.repository) {
            HStack(spacing:10) {
                GitHubMark().fill(.white).frame(width:20,height:20).accessibilityHidden(true)
                Text(Brand.repositoryPath).font(LauncherStyle.font(14,.semibold))
                Image(systemName:"arrow.up.right").font(.system(size:11,weight:.semibold)).accessibilityHidden(true)
            }.foregroundStyle(.white).padding(.horizontal,compact ? 16 : 0)
                .frame(maxWidth:compact ? nil : .infinity,minHeight:compact ? 38 : 46)
                .background(.black,in:Capsule())
                .overlay { Capsule().strokeBorder(.white.opacity(0.18),lineWidth:1) }
                .contentShape(Capsule())
        }.buttonStyle(.plain).environment(\.colorScheme,.light).accessibilityLabel("\(Brand.name) on GitHub")
            .help("Open the project repository in your browser")
    }
}

// Loaded once, offline; progress timer updates never decode these assets again.
private enum ProjectArtwork {
    static let wordmark=load("Wordmark","png")
    static let wordmarkDark=load("WordmarkDark","png")
    private static func load(_ name:String,_ type:String)->NSImage {
        Bundle.main.url(forResource:name,withExtension:type).flatMap { NSImage(contentsOf:$0) } ?? NSImage()
    }
}
/// The MacVolvo lockup (mark and name) in its light- and dark-appearance versions; the
/// mark is the square at its leading edge. A badge marks a state, as on the app icon
/// (a failure, a paused setup, a missing drive).
struct Wordmark:View {
    var height:CGFloat
    var badge:String?
    @Environment(\.colorScheme) private var scheme
    var body:some View {
        Image(nsImage:scheme == .dark ? ProjectArtwork.wordmarkDark : ProjectArtwork.wordmark)
            .renderingMode(.template).resizable().interpolation(.high)
            .scaledToFit().frame(height:height).foregroundStyle(.primary)
            .overlay(alignment:.leading) {
                if let badge {
                    Color.clear.frame(width:height,height:height).overlay(alignment:.bottomTrailing) {
                        Image(systemName:badge).font(.system(size:height*0.2,weight:.semibold))
                            .foregroundStyle(LauncherStyle.ink).frame(width:height*0.4,height:height*0.4)
                            .background(LauncherStyle.accent,in:Circle())
                            .overlay { Circle().strokeBorder(.background,lineWidth:2) }
                            .offset(x:height*0.08,y:height*0.04)
                    }
                }
            }
            .accessibilityElement().accessibilityLabel(Brand.name).accessibilityAddTraits(.isHeader)
    }
}
/// "by @haeli05", in About; opens the author's GitHub.
struct AuthorLink:View {
    var body:some View {
        Link(destination:Brand.authorPage) {
            HStack(spacing:5) {
                Text("by").foregroundStyle(.secondary)
                Text(Brand.author).foregroundStyle(LauncherStyle.accent)
            }.font(LauncherStyle.font(13,.semibold)).tracking(0.6)
        }.buttonStyle(.plain).pointerStyle(.link).help("haeli05 on GitHub")
    }
}
struct SponsorLink:View {
    var compact=false
    var body:some View {
        Link(destination:Brand.sponsor) {
            HStack(spacing:8) {
                Image(systemName:"heart.fill").font(.system(size:13,weight:.semibold)).foregroundStyle(.pink).accessibilityHidden(true)
                Text("Sponsor on GitHub").font(LauncherStyle.font(13,.semibold))
                Image(systemName:"arrow.up.right").font(.system(size:10,weight:.semibold)).accessibilityHidden(true)
            }.foregroundStyle(.primary).padding(.horizontal,14)
                .frame(maxWidth:compact ? nil : .infinity,minHeight:compact ? 34 : 40)
                .background(.primary.opacity(0.08),in:Capsule())
                .overlay { Capsule().strokeBorder(.primary.opacity(0.14),lineWidth:1) }
                .contentShape(Capsule())
        }.buttonStyle(.plain).accessibilityLabel("Sponsor \(Brand.name) on GitHub")
            .help("Support \(Brand.name) via GitHub Sponsors")
    }
}
struct SupportPanel:View {
    @State private var copied=false
    var body:some View {
        LauncherPanel {
            VStack(alignment:.leading,spacing:10) {
                HStack {
                    Text("Support \(Brand.name)").font(LauncherStyle.font(15,.semibold)).accessibilityAddTraits(.isHeader)
                    Spacer()
                    SponsorLink(compact:true)
                }
                Text("If \(Brand.name) saves you time, you can support development via GitHub Sponsors or any ETH / EVM token:")
                    .font(LauncherStyle.font(12.5)).foregroundStyle(.secondary).fixedSize(horizontal:false,vertical:true)
                HStack(spacing:8) {
                    Text(Brand.ethAddress).font(.system(size:11.5,weight:.medium,design:.monospaced))
                        .foregroundStyle(.secondary).textSelection(.enabled).lineLimit(1).truncationMode(.middle)
                    Spacer(minLength:4)
                    Button(copied ? "Copied" : "Copy ETH") {
                        NSPasteboard.general.clearContents()
                        NSPasteboard.general.setString(Brand.ethAddress,forType:.string)
                        copied=true
                    }.buttonStyle(.bordered).buttonBorderShape(.capsule).controlSize(.small)
                        .help("Copy ETH / EVM donation address to clipboard")
                }
            }
        }
    }
}
/// The project MacVolvo is built on, credited in About.
struct UpstreamLink:View {
    var body:some View {
        Link(destination:Brand.upstream) {
            HStack(spacing:4) {
                Text("Based on Recall by Joshua Asher Nelson")
                Image(systemName:"arrow.up.right").font(.system(size:8,weight:.semibold)).accessibilityHidden(true)
            }.font(LauncherStyle.font(12,.medium))
        }.buttonStyle(.plain).foregroundStyle(.secondary).help("Open Recall’s repository in your browser")
    }
}
enum SocialShare {
    static let repository=Brand.repository
    static let text="Play Counter-Strike 2 and Deadlock natively on Apple Silicon Mac for free with MacVolvo (faster than CrossOver, low input lag)"
    static let message="\(text): \(repository.absoluteString)"
    static let xURL=queryURL("https://twitter.com/intent/tweet",items:[("text",message)])
    static let whatsappURL=queryURL("https://wa.me/",items:[("text",message)])
    static let telegramURL=queryURL("https://t.me/share/url",items:[("url",repository.absoluteString),("text",text)])
    static let redditURL=queryURL("https://www.reddit.com/submit",items:[("url",repository.absoluteString),("title",text)])
    private static func queryURL(_ base:String,items:[(String,String)])->URL {
        var components=URLComponents(string:base)!
        components.queryItems=items.map { URLQueryItem(name:$0.0,value:$0.1) }
        return components.url ?? repository
    }
}
struct ShareMacVolvoButton:View {
    var compact=false
    let action:()->Void
    @State private var hovering=false
    var body:some View {
        Button(action:action) {
            HStack(spacing:9) {
                Image(systemName:"square.and.arrow.up.fill").font(.system(size:compact ? 13 : 15,weight:.semibold)).accessibilityHidden(true)
                Text(compact ? "Share" : "Share MacVolvo with Friends")
                    .font(LauncherStyle.font(compact ? 13 : 15,.semibold))
            }.foregroundStyle(LauncherStyle.ink)
                .padding(.horizontal,compact ? 14 : 18)
                .frame(maxWidth:compact ? nil : .infinity,minHeight:compact ? 36 : 44)
                .background(LauncherStyle.accent.opacity(hovering ? 0.9 : 1),in:RoundedRectangle(cornerRadius:10,style:.continuous))
                .overlay { RoundedRectangle(cornerRadius:10,style:.continuous).strokeBorder(.primary.opacity(0.16),lineWidth:1) }
                .contentShape(RoundedRectangle(cornerRadius:10,style:.continuous))
        }.buttonStyle(.plain)
            .onHover { hovering=$0 }
            .accessibilityLabel("Share \(Brand.name) with friends")
            .help("Share \(Brand.name) on X, Reddit, WhatsApp, Telegram, Discord, or macOS Share")
    }
}
private struct ShareAnchorView:NSViewRepresentable {
    @Binding var view:NSView?
    func makeNSView(context:Context)->NSView {
        let anchor=NSView(frame:.zero)
        DispatchQueue.main.async { view=anchor }
        return anchor
    }
    func updateNSView(_ nsView:NSView,context:Context) {
        if view !== nsView { DispatchQueue.main.async { view=nsView } }
    }
}
struct ShareSheet:View {
    @Environment(\.dismiss) private var dismiss
    @State private var copied=false
    @State private var shareAnchor:NSView?
    var body:some View {
        VStack(spacing:22) {
            SheetHero(symbol:"square.and.arrow.up.circle.fill",title:"Share \(Brand.name) with Friends",
                      subtitle:"Help more Mac players find \(Brand.name) — free & open source on GitHub.")
            LauncherPanel {
                VStack(alignment:.leading,spacing:14) {
                    HStack(alignment:.top,spacing:10) {
                        Image(systemName:"megaphone.fill").font(.system(size:14,weight:.semibold))
                            .foregroundStyle(LauncherStyle.accent).padding(.top,2).accessibilityHidden(true)
                        Text(WhatsNew.announcement).font(LauncherStyle.font(13,.medium))
                            .lineSpacing(3).fixedSize(horizontal:false,vertical:true)
                    }
                    Divider()
                    LazyVGrid(columns:[GridItem(.flexible(),spacing:10),GridItem(.flexible(),spacing:10)],spacing:10) {
                        socialLink("X / Twitter",symbol:"at.circle.fill",destination:SocialShare.xURL)
                        socialLink("WhatsApp",symbol:"message.fill",destination:SocialShare.whatsappURL)
                        socialLink("Telegram",symbol:"paperplane.fill",destination:SocialShare.telegramURL)
                        socialLink("Reddit",symbol:"globe",destination:SocialShare.redditURL)
                        actionTile(copied ? "Copied!" : "Copy for Discord / Link",
                                   symbol:copied ? "checkmark.circle.fill" : "doc.on.doc.fill") {
                            NSPasteboard.general.clearContents()
                            NSPasteboard.general.setString(SocialShare.message,forType:.string)
                            copied=true
                        }
                        actionTile("macOS Share Menu…",symbol:"square.and.arrow.up") {
                            if let target=shareAnchor ?? NSApp.keyWindow?.contentView {
                                let picker=NSSharingServicePicker(items:[SocialShare.message,SocialShare.repository])
                                picker.show(relativeTo:target.bounds,of:target,preferredEdge:.minY)
                            }
                        }.background { ShareAnchorView(view:$shareAnchor) }
                    }
                }
            }
            RepositoryLink()
            HStack {
                Spacer()
                Button("Done") { dismiss() }.buttonStyle(.bordered).buttonBorderShape(.capsule)
                    .controlSize(.large).keyboardShortcut(.defaultAction)
            }
        }.font(LauncherStyle.font(14)).padding(32).frame(width:520)
            .tint(.primary).background { LauncherBackground() }
    }
    private func socialLink(_ title:String,symbol:String,destination:URL)->some View {
        Link(destination:destination) {
            tileLabel(title,symbol:symbol,trailing:"arrow.up.right")
        }.buttonStyle(.plain)
    }
    private func actionTile(_ title:String,symbol:String,action:@escaping ()->Void)->some View {
        Button(action:action) {
            tileLabel(title,symbol:symbol,trailing:nil)
        }.buttonStyle(.plain)
    }
    private func tileLabel(_ title:String,symbol:String,trailing:String?)->some View {
        HStack(spacing:8) {
            Image(systemName:symbol).font(.system(size:14,weight:.semibold))
                .foregroundStyle(LauncherStyle.accent).accessibilityHidden(true)
            Text(title).font(LauncherStyle.font(13,.semibold)).lineLimit(1)
            Spacer(minLength:4)
            if let trailing {
                Image(systemName:trailing).font(.system(size:10,weight:.semibold))
                    .foregroundStyle(.secondary).accessibilityHidden(true)
            }
        }.padding(.horizontal,14).frame(maxWidth:.infinity,minHeight:42,alignment:.leading)
            .background(.primary.opacity(0.08),in:RoundedRectangle(cornerRadius:12,style:.continuous))
            .overlay { RoundedRectangle(cornerRadius:12,style:.continuous).strokeBorder(.primary.opacity(0.14),lineWidth:1) }
            .contentShape(RoundedRectangle(cornerRadius:12,style:.continuous))
    }
}
