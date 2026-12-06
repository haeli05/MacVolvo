import AppKit
import AVFoundation
import SwiftUI

/// Plays `volvo.mp3` on launch and fades in `gaben.jpg` across the duration of the sound.
@MainActor final class LaunchSplashController: NSObject, AVAudioPlayerDelegate {
    private var player: AVAudioPlayer?
    private var onFinished: (() -> Void)?

    /// Starts `volvo.mp3` and returns its duration in seconds (nil if unavailable).
    func start(onFinished: @escaping () -> Void) -> TimeInterval? {
        self.onFinished = onFinished
        guard let url = Bundle.main.url(forResource: "volvo", withExtension: "mp3") else {
            return nil
        }
        do {
            let audio = try AVAudioPlayer(contentsOf: url)
            audio.delegate = self
            audio.prepareToPlay()
            let duration = audio.duration
            player = audio
            if audio.play() {
                return duration > 0 ? duration : 11.5
            }
        } catch {}
        player = nil
        return nil
    }

    func stop() {
        onFinished = nil
        player?.stop()
        player = nil
    }

    nonisolated func audioPlayerDidFinishPlaying(_ player: AVAudioPlayer, successfully flag: Bool) {
        Task { @MainActor [weak self] in
            guard let self else { return }
            let callback = self.onFinished
            self.onFinished = nil
            self.player = nil
            callback?()
        }
    }
}

struct LaunchSplashOverlay: View {
    let onDismiss: () -> Void
    @State private var controller = LaunchSplashController()
    @State private var imageOpacity: Double = 0
    @State private var overlayOpacity: Double = 1
    @State private var dismissing = false
    @State private var fadeDuration: TimeInterval = 11.5

    private static let splashImage: NSImage? = {
        guard let url = Bundle.main.url(forResource: "gaben", withExtension: "jpg") else { return nil }
        return NSImage(contentsOf: url)
    }()

    var body: some View {
        ZStack {
            Color.black
            if let image = Self.splashImage {
                Image(nsImage: image)
                    .resizable()
                    .aspectRatio(contentMode: .fill)
                    .frame(minWidth: 0, maxWidth: .infinity, minHeight: 0, maxHeight: .infinity)
                    .clipped()
                    .opacity(imageOpacity)
            }
        }
        .ignoresSafeArea()
        .opacity(overlayOpacity)
        .contentShape(Rectangle())
        .onTapGesture { finish(immediate: true) }
        .onAppear {
            guard Self.splashImage != nil else {
                onDismiss()
                return
            }
            let duration = controller.start {
                finish(immediate: false)
            }
            let total = duration ?? 3.0
            fadeDuration = max(0.5, total / 2.0)
            withAnimation(.linear(duration: fadeDuration)) {
                imageOpacity = 1
            }
            // Fallback timer in case audio playback is interrupted or hardware is unavailable.
            Task { @MainActor in
                try? await Task.sleep(for: .seconds(total + 0.5))
                finish(immediate: false)
            }
        }
        .onDisappear {
            controller.stop()
        }
    }

    private func finish(immediate: Bool) {
        guard !dismissing else { return }
        dismissing = true
        controller.stop()
        let outDuration = immediate ? 0.25 : 0.45
        withAnimation(.easeOut(duration: outDuration)) {
            overlayOpacity = 0
        }
        Task { @MainActor in
            try? await Task.sleep(for: .seconds(outDuration))
            onDismiss()
        }
    }
}
