import Foundation

/// An action on the person's accounts, categories, envelopes and tags themselves. It says only what they changed, and
/// whoever says it last is right, so none of these clashes with what was done elsewhere.
enum BooksAction: Equatable {
    /// What is in a new account on `date` is recorded as the entry `entryId` against Opening Balances, which is made under
    /// the name `openingId` when the books have none yet.
    case addAccount(id: String, date: String, entryId: String, openingId: String, account: NewAccount)
    /// A balance in `change` is what is in it on `date`.
    case changeAccount(id: String, date: String, entryId: String, openingId: String, change: AccountUpdate)
    case closeAccount(id: String, date: String)
    case reopenAccount(id: String)
    case deleteAccount(id: String)
    case addCategory(id: String, category: NewCategory)
    case changeCategory(id: String, change: CategoryUpdate)
    /// Deletes an unused category, or closes one with history.
    case removeCategory(id: String, date: String)
    case reopenCategory(id: String)
    case addEnvelope(id: String, envelope: NewEnvelope)
    case changeEnvelope(id: String, change: CategoryUpdate)
    /// Deletes an envelope nothing went through, or closes one with history: what is in it goes back to Unallocated, as
    /// the move `moveId`.
    case removeEnvelope(id: String, date: String, moveId: String)
    case mergeEnvelope(id: String, into: String)
    /// Tags go by their names: one made on this phone has another id on the server.
    case renameTag(tag: String, name: String)
    case deleteTag(tag: String)
    /// The person's own settings: their name, the currency, the order of the account types. What is nil stays.
    case settings(ProfileUpdate)

    var id: String {
        switch self {
        case .addAccount(let id, _, _, _, _), .changeAccount(let id, _, _, _, _), .closeAccount(let id, _), .reopenAccount(let id), .deleteAccount(let id),
             .addCategory(let id, _), .changeCategory(let id, _), .removeCategory(let id, _), .reopenCategory(let id),
             .addEnvelope(let id, _), .changeEnvelope(let id, _), .removeEnvelope(let id, _, _), .mergeEnvelope(let id, _): return id
        case .renameTag(let tag, _), .deleteTag(let tag): return "tag:\(tag)"
        case .settings: return "settings"
        }
    }

    /// Whether it adds what it is about: until the server has it, nothing there goes by that id.
    var adds: Bool {
        switch self {
        case .addAccount, .addCategory, .addEnvelope: return true
        default: return false
        }
    }
}

extension BooksAction: Codable {
    private enum Keys: String, CodingKey { case what = "do", id, date, entryId, openingId, account, change, category, ownTint, envelope, moveId, into, tag, name }

    init(from decoder: Decoder) throws {
        let box = try decoder.container(keyedBy: Keys.self)
        func text(_ key: Keys) throws -> String { try box.decode(String.self, forKey: key) }
        // What the worked examples leave out: only a phone says it.
        let opening = try box.decodeIfPresent(String.self, forKey: .openingId) ?? ""
        let what = try text(.what)
        switch what {
        case "add_account":
            self = .addAccount(id: try text(.id), date: try text(.date), entryId: try text(.entryId), openingId: opening, account: try box.decode(NewAccount.self, forKey: .account))
        case "change_account":
            self = .changeAccount(id: try text(.id), date: try text(.date), entryId: try text(.entryId), openingId: opening, change: try box.decode(AccountUpdate.self, forKey: .change))
        case "close_account": self = .closeAccount(id: try text(.id), date: try text(.date))
        case "reopen_account": self = .reopenAccount(id: try text(.id))
        case "delete_account": self = .deleteAccount(id: try text(.id))
        case "add_category": self = .addCategory(id: try text(.id), category: try box.decode(NewCategory.self, forKey: .category))
        case "change_category":
            var change = try box.decode(CategoryUpdate.self, forKey: .change)
            if try box.decodeIfPresent(Bool.self, forKey: .ownTint) == true { change.sendsTint = true }
            self = .changeCategory(id: try text(.id), change: change)
        case "remove_category": self = .removeCategory(id: try text(.id), date: try text(.date))
        case "reopen_category": self = .reopenCategory(id: try text(.id))
        case "add_envelope": self = .addEnvelope(id: try text(.id), envelope: try box.decode(NewEnvelope.self, forKey: .envelope))
        case "change_envelope": self = .changeEnvelope(id: try text(.id), change: try box.decode(CategoryUpdate.self, forKey: .change))
        case "remove_envelope": self = .removeEnvelope(id: try text(.id), date: try text(.date), moveId: try text(.moveId))
        case "merge_envelope": self = .mergeEnvelope(id: try text(.id), into: try text(.into))
        case "rename_tag": self = .renameTag(tag: try text(.tag), name: try text(.name))
        case "settings": self = .settings(try box.decode(ProfileUpdate.self, forKey: .change))
        case "delete_tag": self = .deleteTag(tag: try text(.tag))
        default: throw DecodingError.dataCorruptedError(forKey: .what, in: box, debugDescription: "'\(what)' is not an action")
        }
    }

    func encode(to encoder: Encoder) throws {
        var box = encoder.container(keyedBy: Keys.self)
        func name(_ what: String, id: Bool = true) throws {
            try box.encode(what, forKey: .what)
            if id { try box.encode(self.id, forKey: .id) }
        }
        switch self {
        case .addAccount(_, let date, let entryId, let openingId, let account):
            try name("add_account")
            try box.encode(date, forKey: .date)
            try box.encode(entryId, forKey: .entryId)
            try box.encode(openingId, forKey: .openingId)
            try box.encode(account, forKey: .account)
        case .changeAccount(_, let date, let entryId, let openingId, let change):
            try name("change_account")
            try box.encode(date, forKey: .date)
            try box.encode(entryId, forKey: .entryId)
            try box.encode(openingId, forKey: .openingId)
            try box.encode(change, forKey: .change)
        case .closeAccount(_, let date):
            try name("close_account")
            try box.encode(date, forKey: .date)
        case .reopenAccount: try name("reopen_account")
        case .deleteAccount: try name("delete_account")
        case .addCategory(_, let category):
            try name("add_category")
            try box.encode(category, forKey: .category)
        case .changeCategory(_, let change):
            try name("change_category")
            try box.encode(change, forKey: .change)
            // Back to its icon's own colour.
            if change.sendsTint, change.tint == nil { try box.encode(true, forKey: .ownTint) }
        case .removeCategory(_, let date):
            try name("remove_category")
            try box.encode(date, forKey: .date)
        case .reopenCategory: try name("reopen_category")
        case .addEnvelope(_, let envelope):
            try name("add_envelope")
            try box.encode(envelope, forKey: .envelope)
        case .changeEnvelope(_, let change):
            try name("change_envelope")
            try box.encode(change, forKey: .change)
        case .removeEnvelope(_, let date, let moveId):
            try name("remove_envelope")
            try box.encode(date, forKey: .date)
            try box.encode(moveId, forKey: .moveId)
        case .mergeEnvelope(_, let into):
            try name("merge_envelope")
            try box.encode(into, forKey: .into)
        case .renameTag(let tag, let new):
            try name("rename_tag", id: false)
            try box.encode(tag, forKey: .tag)
            try box.encode(new, forKey: .name)
        case .deleteTag(let tag):
            try name("delete_tag", id: false)
            try box.encode(tag, forKey: .tag)
        case .settings(let change):
            try name("settings", id: false)
            try box.encode(change, forKey: .change)
        }
    }
}
