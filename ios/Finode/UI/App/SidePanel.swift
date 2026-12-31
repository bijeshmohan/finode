import SwiftUI

/// Opens the side panel, from the ≡ at the top left of a main page.
struct OpenMenu { let run: () -> Void }

extension EnvironmentValues {
    @Entry var openMenu = OpenMenu {}
}

/// The ≡ at the top left of a main page, where a page opened from another has its Back.
struct MenuButton: View {
    @Environment(\.openMenu) private var openMenu
    var body: some View {
        Button { openMenu.run() } label: { Image(systemName: "equal") }.accessibilityLabel("Menu")
    }
}

/// A panel that the whole page slides aside for, the tab bar with it (the owner's choice, 2026-12-27). iOS has no part
/// for this on an iPhone, so the slide is ours; what is in it is the system's. It opens from the ≡ or, while `swipes`, with
/// a swipe from the left edge, and closes with a tap on the page or a swipe back. With Reduce Motion nothing slides.
struct SidePanel<Panel: View, Content: View>: View {
    @Binding var open: Bool
    /// Only on a main page: on one opened from another, the same swipe goes back.
    let swipes: Bool
    @ViewBuilder let panel: Panel
    @ViewBuilder let page: Content
    @State private var screen: CGFloat = 0
    @GestureState(resetTransaction: Transaction(animation: .snappy)) private var drag: CGFloat = 0
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    private var width: CGFloat { min(screen * 0.79, 340) }
    /// How far aside the page is.
    private var aside: CGFloat { min(max((open ? width : 0) + (reduceMotion ? 0 : drag), 0), width) }
    /// The same from 0 (closed) to 1 (open).
    private var progress: CGFloat { width > 0 ? aside / width : 0 }

    var body: some View {
        ZStack(alignment: .leading) {
            Tokens.bg.ignoresSafeArea()
            panel
                .frame(width: width)
                .accessibilityHidden(!open)
            page
                .accessibilityHidden(open)
                .overlay { cover }
                .overlay { PageEdge(progress: progress).ignoresSafeArea() }
                .overlay(alignment: .leading) {
                    if swipes && !open {
                        Color.clear.frame(width: 18).contentShape(Rectangle()).ignoresSafeArea()
                            .gesture(slide)
                            .accessibilityHidden(true)
                    }
                }
                .offset(x: aside)
        }
        .onGeometryChange(for: CGFloat.self) { $0.size.width } action: { screen = $0 }
    }

    /// Fades the page while the panel is open, and takes the tap that closes it.
    private var cover: some View {
        Tokens.bg.opacity(progress * 0.45)
            .contentShape(Rectangle())
            .ignoresSafeArea()
            .onTapGesture { set(false) }
            .gesture(slide)
            .allowsHitTesting(open)
            .accessibilityElement()
            .accessibilityLabel("Close menu")
            .accessibilityAddTraits(.isButton)
            .accessibilityAction { set(false) }
            .accessibilityAction(.escape) { set(false) }
            .accessibilityHidden(!open)
    }

    private var slide: some Gesture {
        DragGesture(minimumDistance: 8, coordinateSpace: .global)
            .updating($drag) { value, drag, _ in drag = value.translation.width }
            .onEnded { value in
                // Where the finger was heading decides, so a short flick is enough.
                set((open ? width : 0) + value.predictedEndTranslation.width > width / 2)
            }
    }

    private func set(_ now: Bool) {
        withAnimation(reduceMotion ? nil : .snappy) { open = now }
    }
}

/// The page's rounded edge and its shadow (a thin line in the dark, where a shadow does not show). It is drawn over the page
/// rather than cut out of it: glass under a mask stops being glass.
private struct PageEdge: View {
    let progress: CGFloat
    private var edge: RoundedRectangle { RoundedRectangle(cornerRadius: 44, style: .continuous) }

    var body: some View {
        ZStack {
            Rectangle().fill(Tokens.bg)
            edge.fill(Tokens.bg).shadow(color: .black.opacity(0.2), radius: 17, x: -6)
            edge.blendMode(.destinationOut)
        }
        .compositingGroup()
        .overlay { edge.strokeBorder(Color.gray.opacity(0.4), lineWidth: 0.5) }
        .opacity(min(progress * 4, 1))
        .allowsHitTesting(false)
        .accessibilityHidden(true)
    }
}

/// Where the panel leads: the tabs, then the pages with no tab of their own.
enum Place: Hashable {
    case tab(AppTab), contacts, tags

    static let tabs: [Place] = [.tab(.budgets), .tab(.accounts), .tab(.transactions), .tab(.categories)]
    static let more: [Place] = [.contacts, .tags]

    var name: String {
        switch self {
        case .tab(let tab): tab.name
        case .contacts: "Contacts"
        case .tags: "Tags"
        }
    }

    var symbol: String {
        switch self {
        case .tab(let tab): tab.symbol
        case .contacts: "person.2"
        case .tags: "number"
        }
    }
}

/// What the side panel holds: the places under their two headings, the one on screen marked, and Settings at the foot.
struct PlacesPanel: View {
    let current: Place
    let go: (Place) -> Void
    let settings: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            // It scrolls only where larger text needs it: a second scrolling list on screen would take the tap on the
            // clock that brings the page back to its top.
            ViewThatFits(in: .vertical) {
                places
                ScrollView { places }
            }
            Spacer(minLength: 12)
            // The gear alone (the owner's choice, 2026-12-27).
            Button(action: settings) { Image(systemName: "gearshape") }
                .buttonStyle(.glass)
                .buttonBorderShape(.circle)
                .controlSize(.large)
                .accessibilityLabel("Settings")
                .padding(.horizontal, 20)
                .padding(.bottom, 12)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .leading)
        .foregroundStyle(Tokens.text)
    }

    private var places: some View {
        VStack(alignment: .leading, spacing: 0) {
            Text("finode").font(.title2.bold()).padding(.horizontal, 20).padding(.vertical, 12)
                .accessibilityAddTraits(.isHeader)
            group("Tabs", Place.tabs)
            Divider().padding(.horizontal, 20).padding(.vertical, 12)
            group("More", Place.more)
        }
    }

    @ViewBuilder private func group(_ heading: String, _ places: [Place]) -> some View {
        Text(heading).font(.footnote.weight(.medium)).foregroundStyle(Tokens.muted)
            .padding(.horizontal, 20).padding(.vertical, 8)
            .accessibilityAddTraits(.isHeader)
        ForEach(places, id: \.self) { place in
            let here = place == current
            Button { go(place) } label: {
                HStack(spacing: 14) {
                    Image(systemName: place.symbol).frame(width: 28)
                    Text(place.name)
                }
                .frame(maxWidth: .infinity, minHeight: 46, alignment: .leading)
                .padding(.horizontal, 10)
                .background(here ? Tokens.surface2 : .clear, in: Capsule())
                .contentShape(Capsule())
            }
            .buttonStyle(.plain)
            .padding(.horizontal, 10)
            .accessibilityAddTraits(here ? .isSelected : [])
        }
    }
}
