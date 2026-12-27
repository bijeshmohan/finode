import Foundation

/// An action on someone, or on what is owed between them and the person. Money lent, borrowed and shared is an entry's
/// form (`Action.record`, `Action.change`), and undoing any of it is `Action.delete`.
enum PeopleAction: Equatable {
    /// Someone new; what they already owed is an `open` after it.
    case add(id: String, person: NewPerson)
    case change(id: String, change: PersonChange)
    case archive(id: String)
    case restore(id: String)
    /// Deletes someone nothing was ever done with, or archives them.
    case remove(id: String)
    /// What was owed before finode, as the entry `id` (`openingId`: see `BooksAction.addAccount`).
    case open(id: String, personId: String, openingId: String, opening: OpeningBalance)
    case changeOpening(id: String, basedOn: Int, change: OpeningChange)
    /// What is owed is paid back, the oldest first, as the entry `id`.
    case settle(id: String, personId: String, settlement: Settlement)
    /// What is owed is let go, as the entry `id`.
    case forgive(id: String, personId: String, forgive: Forgive)

    var id: String {
        switch self {
        case .add(let id, _), .change(let id, _), .archive(let id), .restore(let id), .remove(let id), .open(let id, _, _, _),
             .changeOpening(let id, _, _), .settle(let id, _, _), .forgive(let id, _, _): return id
        }
    }

    /// Whether it adds what it is about: until the server has it, nothing there goes by that id.
    var adds: Bool {
        switch self {
        case .add, .open, .settle, .forgive: return true
        case .change, .archive, .restore, .remove, .changeOpening: return false
        }
    }

    /// The revision the person was looking at, for what changes an entry.
    var basedOn: Int? {
        if case .changeOpening(_, let revision, _) = self { return revision }
        return nil
    }

    /// What else it names.
    var names: [String] {
        switch self {
        case .open(_, let person, _, _): return [person]
        case .settle(_, let person, let settlement): return [person, settlement.accountId]
        case .forgive(_, let person, let forgive): return [person] + [forgive.categoryId].compactMap { $0 }
        case .add, .change, .archive, .restore, .remove, .changeOpening: return []
        }
    }
}

struct NewPerson: Codable, Equatable {
    let name: String
    var email: String? = nil
    var phone: String? = nil
    var notes: String? = nil
}

/// What the person changed of someone: an empty detail clears it, nil leaves it.
struct PersonChange: Codable, Equatable {
    var name: String? = nil
    var email: String? = nil
    var phone: String? = nil
    var notes: String? = nil
}

struct OpeningChange: Codable, Equatable {
    var direction: String? = nil
    var amount: String? = nil
    var date: String? = nil
    var description: String? = nil
}

/// Money that pays back what is owed: `received` when they pay the person, `sent` when the person pays them. Never more
/// than is owed: what is more is recorded as an entry with them.
struct Settlement: Codable, Equatable {
    let direction: String
    let amount: String
    let date: String
    let accountId: String
    var description: String? = nil
    var outside: Bool? = nil
}

extension PeopleAction: Codable {
    private enum Keys: String, CodingKey { case what = "do", id, basedOn, person, change, personId, openingId, opening, settlement, forgive }
    static let known: Set<String> = ["add_person", "change_person", "archive_person", "restore_person", "remove_person",
                                     "open_balance", "change_opening", "settle", "forgive"]

    init(from decoder: Decoder) throws {
        let box = try decoder.container(keyedBy: Keys.self)
        let what = try box.decode(String.self, forKey: .what)
        let id = try box.decode(String.self, forKey: .id)
        func person() throws -> String { try box.decode(String.self, forKey: .personId) }
        switch what {
        case "add_person": self = .add(id: id, person: try box.decode(NewPerson.self, forKey: .person))
        case "change_person": self = .change(id: id, change: try box.decode(PersonChange.self, forKey: .change))
        case "archive_person": self = .archive(id: id)
        case "restore_person": self = .restore(id: id)
        case "remove_person": self = .remove(id: id)
        case "open_balance":
            // What the worked examples leave out: only a phone says it.
            let opening = try box.decodeIfPresent(String.self, forKey: .openingId) ?? ""
            self = .open(id: id, personId: try person(), openingId: opening, opening: try box.decode(OpeningBalance.self, forKey: .opening))
        case "change_opening":
            let revision = try box.decodeIfPresent(Int.self, forKey: .basedOn) ?? 0
            self = .changeOpening(id: id, basedOn: revision, change: try box.decode(OpeningChange.self, forKey: .change))
        case "settle": self = .settle(id: id, personId: try person(), settlement: try box.decode(Settlement.self, forKey: .settlement))
        case "forgive": self = .forgive(id: id, personId: try person(), forgive: try box.decode(Forgive.self, forKey: .forgive))
        default: throw DecodingError.dataCorruptedError(forKey: .what, in: box, debugDescription: "'\(what)' is not an action")
        }
    }

    func encode(to encoder: Encoder) throws {
        var box = encoder.container(keyedBy: Keys.self)
        try box.encode(id, forKey: .id)
        switch self {
        case .add(_, let person):
            try box.encode("add_person", forKey: .what)
            try box.encode(person, forKey: .person)
        case .change(_, let change):
            try box.encode("change_person", forKey: .what)
            try box.encode(change, forKey: .change)
        case .archive: try box.encode("archive_person", forKey: .what)
        case .restore: try box.encode("restore_person", forKey: .what)
        case .remove: try box.encode("remove_person", forKey: .what)
        case .open(_, let person, let openingId, let opening):
            try box.encode("open_balance", forKey: .what)
            try box.encode(person, forKey: .personId)
            try box.encode(openingId, forKey: .openingId)
            try box.encode(opening, forKey: .opening)
        case .changeOpening(_, let revision, let change):
            try box.encode("change_opening", forKey: .what)
            try box.encode(revision, forKey: .basedOn)
            try box.encode(change, forKey: .change)
        case .settle(_, let person, let settlement):
            try box.encode("settle", forKey: .what)
            try box.encode(person, forKey: .personId)
            try box.encode(settlement, forKey: .settlement)
        case .forgive(_, let person, let forgive):
            try box.encode("forgive", forKey: .what)
            try box.encode(person, forKey: .personId)
            try box.encode(forgive, forKey: .forgive)
        }
    }
}
