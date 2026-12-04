import SwiftUI
import AVKit

/// "How to use Sevbify", the same as Android. On the first start only a small card above the player offers it
/// (Watch the video / Quick tour / Maybe later); answering it in any way means it never comes back by itself.
/// Settings → About → How to use Sevbify opens it any time. The guide has the how-to video and the Quick tour: swipe
/// or tap Next; each page is one thing most people use and where to find it. The pictures are drawn symbols, so they
/// never show anyone else's music.
final class Tour: ObservableObject {
    static let shared = Tour()
    @Published var open = false
    @Published var fromSettings = false
    @Published var welcome = false               // the small card on the first start
    @Published var startWithVideo = true

    struct Page { let symbol: String; let colour: Color; let title: String; let text: String }
    let pages: [Page] = [
        Page(symbol: "headphones", colour: Color(red: 0.12, green: 0.84, blue: 0.38), title: "Welcome to Sevbify",
             text: "Free music with no account, no ads and no tracking. Your library, playlists and downloads stay on this iPhone."),
        Page(symbol: "magnifyingglass", colour: Color(red: 0.31, green: 0.55, blue: 1), title: "Search and play",
             text: "Search finds songs, artists, albums and podcasts. Tap any song to play it in full."),
        Page(symbol: "plus.circle", colour: Color(red: 0.91, green: 0.12, blue: 0.39), title: "Save what you like",
             text: "Tap ⊕ in the player to add a song to Liked Songs, or ••• for more: add to a playlist or the queue, song radio, hide."),
        Page(symbol: "music.note.list", colour: Color(red: 1, green: 0.6, blue: 0), title: "Playlists and folders",
             text: "Your Library → + makes a playlist; ••• → Move to folder groups them. Import brings in a Spotify, Apple Music or Deezer playlist from its link."),
        Page(symbol: "arrow.down.circle", colour: Color(red: 0, green: 0.75, blue: 0.65), title: "Download for offline",
             text: "Tap ↓ on a song or playlist to keep it on this iPhone. Smart downloads (Settings) can do it for songs you play a lot."),
        Page(symbol: "mic", colour: Color(red: 0.61, green: 0.15, blue: 0.69), title: "Podcasts",
             text: "Your Library → Podcasts: follow shows and save episodes to Your Episodes. Sevbify remembers where you stopped."),
        Page(symbol: "play.rectangle", colour: Color(red: 0.25, green: 0.32, blue: 0.71), title: "Now Playing",
             text: "Tap the mini player: lyrics, Canvas loops, the queue, sleep timer. Scroll down for the artist, credits and what's next."),
        Page(symbol: "person.2", colour: Color(red: 1, green: 0.32, blue: 0.32), title: "Share and Blend",
             text: "Share a playlist as a link a friend can add or merge into theirs. Blend mixes your taste with a friend's. No server: the link is the playlist."),
        Page(symbol: "desktopcomputer", colour: Color(red: 0.38, green: 0.49, blue: 0.55), title: "Your computer",
             text: "Settings → Your computer → Pair. Send songs across, see what the computer plays and control it, on your own Wi-Fi."),
        Page(symbol: "slider.vertical.3", colour: Color(red: 0.55, green: 0.76, blue: 0.29), title: "Your sound",
             text: "Settings: equaliser, volume levelling and mono audio."),
        Page(symbol: "lock", colour: Color(red: 0.12, green: 0.84, blue: 0.38), title: "Private by design",
             text: "Nothing is sent to anyone. You can open this guide again from Settings → About."),
    ]

    @MainActor func showOnFirstStart() { if !Library.shared.settings.tourSeen { withAnimation(.easeOut) { welcome = true } } }
    @MainActor func answerWelcome(_ choice: String) {
        withAnimation(.easeOut) { welcome = false }
        Library.shared.settings.tourSeen = true
        if choice != "later" { startWithVideo = choice == "video"; fromSettings = false; open = true }
    }
    func showAgain() { fromSettings = true; startWithVideo = true; open = true }
}

/// The first start's small card, just above the mini player: nothing is covered and it can be ignored.
struct WelcomeCard: View {
    @ObservedObject var tour = Tour.shared

    var body: some View {
        if tour.welcome {
            VStack(alignment: .leading, spacing: 10) {
                HStack(spacing: 10) {
                    Image("Logo").resizable().scaledToFill().frame(width: 28, height: 28).clipShape(Circle())
                    Text("Welcome to Sevbify").font(.headline)
                    Spacer()
                    Button { tour.answerWelcome("later") } label: {
                        Image(systemName: "xmark").font(.system(size: 14, weight: .semibold)).foregroundColor(C.dim)
                            .frame(width: 32, height: 32)
                    }
                    .accessibilityLabel("Maybe later")
                }
                Text("New here? See how it all works in about a minute.").font(.subheadline).foregroundColor(C.dim)
                HStack(spacing: 8) {
                    Button { tour.answerWelcome("video") } label: {
                        Text("▶  Watch the video").font(.subheadline.bold()).foregroundColor(.black)
                            .lineLimit(1).fixedSize()
                            .padding(.horizontal, 14).padding(.vertical, 9).background(Capsule().fill(C.green))
                    }
                    Button { tour.answerWelcome("tour") } label: {
                        Text("Quick tour").font(.subheadline.bold()).foregroundColor(.white)
                            .lineLimit(1).fixedSize()
                            .padding(.horizontal, 14).padding(.vertical, 8)
                            .overlay(Capsule().stroke(Color(white: 0.45), lineWidth: 1))
                    }
                    Spacer()
                    Button("Maybe later") { tour.answerWelcome("later") }.font(.subheadline.bold()).foregroundColor(C.dim)
                        .lineLimit(1).minimumScaleFactor(0.8)
                }
            }
            .padding(.leading, 16).padding(.trailing, 8).padding(.vertical, 12)
            .background(RoundedRectangle(cornerRadius: 12).fill(Color(white: 0.165)))
            .padding(.horizontal, 8).padding(.vertical, 6)
            .transition(.move(edge: .bottom).combined(with: .opacity))
        }
    }
}

/// How to use Sevbify, full screen: the video, or the Quick tour's pages. ✕ closes it any time.
struct FeatureTourView: View {
    @ObservedObject var tour = Tour.shared
    @State private var index = 0
    @State private var video = Tour.shared.startWithVideo

    @MainActor private func close() { tour.open = false }

    var body: some View {
        let pages = tour.pages
        VStack(alignment: .leading, spacing: 12) {
            HStack {
                Text("How to use Sevbify").font(.title2.bold())
                Spacer()
                Button { close() } label: {
                    Image(systemName: "xmark").font(.system(size: 17, weight: .semibold)).foregroundColor(C.text)
                        .frame(width: 36, height: 36)
                }
                .accessibilityLabel("Close")
            }
            HStack(spacing: 8) {                  // the video, or the Quick tour
                ForEach([true, false], id: \.self) { v in
                    Button { video = v } label: {
                        Text(v ? "Video" : "Quick tour").font(.subheadline.bold()).foregroundColor(video == v ? .black : .white)
                            .padding(.horizontal, 16).padding(.vertical, 7)
                            .background(Capsule().fill(video == v ? Color.white : Color.white.opacity(0.13)))
                    }
                }
            }
            if video {
                HowToVideo()
            } else {
            TabView(selection: $index) {
                ForEach(pages.indices, id: \.self) { i in
                    VStack(alignment: .leading, spacing: 14) {
                        Spacer(minLength: 0)
                        ZStack {
                            RoundedRectangle(cornerRadius: 24)
                                .fill(LinearGradient(colors: [pages[i].colour, pages[i].colour.opacity(0.35), C.elevated],
                                                     startPoint: .topLeading, endPoint: .bottomTrailing))
                            Image(systemName: pages[i].symbol).font(.system(size: 84, weight: .semibold)).foregroundColor(.white)
                        }
                        .aspectRatio(1.3, contentMode: .fit)
                        Text(pages[i].title).font(.title.bold())
                        Text(pages[i].text).font(.body).foregroundColor(C.dim).fixedSize(horizontal: false, vertical: true)
                        Spacer(minLength: 0)
                    }
                    .padding(.horizontal, 4)
                    .tag(i)
                }
            }
            .tabViewStyle(.page(indexDisplayMode: .never))
            HStack(spacing: 6) {               // page dots: the current one stretches
                Spacer()
                ForEach(pages.indices, id: \.self) { i in
                    Capsule().fill(i == index ? C.green : C.dim.opacity(0.5))
                        .frame(width: i == index ? 22 : 8, height: 8)
                }
                Spacer()
            }
            .animation(.easeInOut(duration: 0.25), value: index)
            HStack {
                Spacer()
                if index > 0 { Button("Back") { withAnimation(.easeInOut) { index -= 1 } }.foregroundColor(C.text).padding(.trailing, 8) }
                Button(index == pages.count - 1 ? "Start listening" : "Next") {
                    if index == pages.count - 1 { close() } else { withAnimation(.easeInOut) { index += 1 } }
                }
                .padding(.horizontal, 22).padding(.vertical, 10)
                .background(C.green).foregroundColor(.black).clipShape(Capsule()).font(.body.bold())
            }
            }
        }
        .padding(20)
        .background(C.bg.ignoresSafeArea())
        .preferredColorScheme(.dark)
        .onDisappear { if tour.open { close() } }
    }
}


/// The how-to video for iPhone (howto.mp4 in the app): iOS's own video controls (play/pause and the timeline; they
/// fade away while it plays, tap to bring them back), and mute below; the iPhone's buttons set the volume.
/// Your music pauses while it plays; leaving the app or closing the guide pauses / ends it.
struct HowToVideo: View {
    @State private var player: AVPlayer? = Bundle.main.url(forResource: "howto", withExtension: "mp4").map { AVPlayer(url: $0) }
    @State private var muted = false
    @Environment(\.scenePhase) private var phase

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Spacer(minLength: 0)
            if let p = player {
                VideoPlayer(player: p)
                    .aspectRatio(16 / 9, contentMode: .fit)
                    .clipShape(RoundedRectangle(cornerRadius: 12))
                HStack {
                    Text("Tap the video for play, pause and the timeline.").font(.caption).foregroundColor(C.dim)
                    Spacer()
                    Button { muted.toggle(); p.isMuted = muted } label: {
                        Image(systemName: muted ? "speaker.slash.fill" : "speaker.wave.2.fill").foregroundColor(C.text)
                            .frame(width: 36, height: 36)
                    }
                    .accessibilityLabel(muted ? "Unmute" : "Mute")
                }
            } else {
                Text("The video isn't in this copy of the app. Choose Quick tour.").foregroundColor(C.dim)
            }
            Spacer(minLength: 0)
        }
        .onAppear {
            Player.shared.pause()                         // your music doesn't play over the video
            player?.isMuted = muted
            player?.play()
        }
        .onDisappear { player?.pause(); player?.seek(to: .zero) }
        .onChange(of: phase) { ph in if ph != .active { player?.pause() } }
    }
}
