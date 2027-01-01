import Foundation

/// The amount after a change on the number pad: digits and one point, no more decimals than the currency has
/// (`places`). One too long to be real stays as it was. A pad whose point is a comma types one at the end, where no comma of the grouping ever stands.
func typedInto(_ before: String, _ typed: String, places: Int) -> String {
    let clean = cleanAmount(typed.hasSuffix(",") ? typed.dropLast() + "." : typed, places: places)
    return clean.count <= 13 ? clean : before
}

/// The amount as typed, grouped, with what was typed after the point kept as it is; empty while nothing is typed.
func typedFigure(_ amount: String, _ grouping: Grouping) -> String {
    if amount.isEmpty { return "" }
    let parts = amount.split(separator: ".", omittingEmptySubsequences: false)
    let whole = formatMoney(parts[0].isEmpty ? "0" : String(parts[0]), grouping)
    return parts.count > 1 ? whole + "." + parts[1] : whole
}
