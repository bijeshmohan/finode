import Foundation

// Where the Add screen starts: from what the server (or the phone's own books) says an entry is. An expense, an income
// or a transfer is changed here whatever it is split into; a bill shared with people, an entry a person's page looks
// after and a general entry are changed where they can be shown whole.

enum EditStart: Equatable {
    case ready(EntryCard)
    /// Why this entry is not edited here: `person` (their page looks after it), `shared` or `other`.
    case elsewhere(String)
}

func editStart(_ form: EntryFormView) -> EditStart {
    if form.personPage != nil { return .elsewhere("person") }
    if form.mode == "split" { return .elsewhere("shared") }
    guard Kind(rawValue: form.kind ?? "") != nil else { return .elsewhere("other") }
    return .ready(started(form))
}

/// The form's rows and envelopes as the card shows them. An unknown kind (every account offered, on the web) is an expense.
func started(_ form: EntryFormView) -> EntryCard {
    let known = Set(form.groups.flatMap { $0.options.map(\.id) })
    var card = EntryCard(kind: Kind(rawValue: form.kind ?? "") ?? .expense)
    card.total = typedAmount(form.total ?? form.fromRows?.first?.amount ?? form.toRows?.first?.amount)
    card.from = startRows(form.fromRows ?? [], offers: known.contains)
    card.to = startRows(form.toRows ?? [], offers: known.contains)
    for part in [Part.from, .to] {
        for i in card[part].indices where card[part][i].postsOn == form.date { card[part][i].postsOn = nil }
    }
    // The envelopes may cover only some of what they could: they start against all of it.
    let covers = layOut(card, form.groups).whole[.envelopes]
    let envelopes = Set((form.envelopes ?? []).map(\.id))
    card.envelopes = startRows((form.envelopeRows ?? []).map { FormRow(choice: $0.envelopeId, amount: $0.amount) }, whole: covers,
                               offers: envelopes.contains)
    return card
}
