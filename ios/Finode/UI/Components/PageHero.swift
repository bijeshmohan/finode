import SwiftUI

/// The top of an account's and an envelope's page: the figure straight on the page's paper under the title, with the
/// page's buttons beside it, then a quiet line or two and the months' bars. It has no card (the owner's choice, 2026-12-29:
/// the card took up to half of the screen; docs/developer/reference/ui-look.md, "The hero card").
struct PageHero<Buttons: View, Content: View>: View {
    let figure: String
    /// What the figure is, for VoiceOver: on the page the title and the line under it say so.
    let says: String
    var color: Color = Tokens.text
    /// Under the bars (an account's description).
    var notes: [String] = []
    @ViewBuilder let buttons: Buttons
    @ViewBuilder let content: Content

    var body: some View {
        // The section's header, not a row: iOS cuts a section's rows to the shape of a card, which took the corner off the
        // first letter of the last line.
        Section {} header: {
            VStack(alignment: .leading, spacing: 2) {
                RowStack(spacing: 8) {
                    HeroFigure(text: figure, color: color, size: 36)
                        .accessibilityLabel("\(says), \(figure)")
                        .frame(maxWidth: .infinity, alignment: .leading)
                    HStack(spacing: 8) { buttons }.fixedSize()
                }
                content
                ForEach(notes, id: \.self) { Text($0).font(.footnote).foregroundStyle(Tokens.muted).padding(.top, 8) }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .font(.body)
            .textCase(nil)
            .listRowInsets(EdgeInsets())
        }
    }
}

/// One piece of a quiet line: "₹8,000 filled", the figure in ink; or only words ("Spent so far").
struct Fact {
    private(set) var figure: String?
    let words: String
    private(set) var ink: Color = Tokens.text
    private(set) var quiet: Color = Tokens.muted

    init(_ figure: String, _ words: String, ink: Color = Tokens.text, quiet: Color = Tokens.muted) {
        self.figure = figure
        self.words = words
        self.ink = ink
        self.quiet = quiet
    }

    init(_ words: String) { self.words = words }

    /// A line breaks between two facts, not between a figure and its word.
    fileprivate var text: Text {
        let words = Text(words).foregroundStyle(quiet)
        guard let figure else { return words }
        return Text("\(Text(figure).font(.figure(.subheadline)).foregroundStyle(ink))\u{00A0}\(words)")
    }
}

/// "₹8,000 filled · ₹7,250 spent".
struct FactLine: View {
    let facts: [Fact]

    init(_ facts: [Fact]) { self.facts = facts }

    var body: some View {
        facts.dropFirst().reduce(facts.first?.text ?? Text("")) { line, fact in
            Text("\(line)\(Text(" · ").foregroundStyle(Tokens.muted))\(fact.text)")
        }
        .font(.subheadline)
        .fixedSize(horizontal: false, vertical: true)
    }
}
