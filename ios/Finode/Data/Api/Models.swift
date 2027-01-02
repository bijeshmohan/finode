import Foundation

// The parts of the JSON API (shared/api/openapi.json, docs/developer/api.md) this app reads and sends. Keys are
// snake_case on the wire (the coders convert them). Amounts are strings end to end, never Double. Fields the app does
// not read are ignored, so the server can add to a view without breaking the app.

struct TokenPair: Codable, Equatable {
    let accessToken: String
    let refreshToken: String
    let expiresIn: Int
}

struct SignInBody: Encodable { let email: String; let password: String }
/// The second step of signing in: `pending` comes with the refusal that asks for the code.
struct SignInCodeBody: Encodable { let pending: String; let code: String }
struct TwoStepRead: Decodable { let on: Bool }
/// The key for an authenticator app, as text and as a link that opens one.
struct TwoStepSetup: Decodable { let factorId: String; let secret: String; let uri: String }
struct TwoStepBody: Encodable { let factorId: String?; let code: String }
/// `session` takes the place of the one the phone had, which can't be renewed any more.
struct TwoStepChanged: Decodable { let on: Bool; let session: TokenPair? }
struct RefreshBody: Encodable { let refreshToken: String }

struct SessionRead: Decodable { let email: String?; let today: String }
struct ProfileRead: Decodable {
    let defaultCurrency: String?
    let firstName: String?
    var lastName: String? = nil
    var accountTypeOrder: [String] = []
}

/// A change to the profile: only what is set is sent (a blank name clears it).
struct ProfileUpdate: Codable, Equatable {
    var firstName: String? = nil
    var lastName: String? = nil
    var defaultCurrency: String? = nil
    var accountTypeOrder: [String]? = nil
}

struct CurrencyRead: Decodable, Identifiable {
    let code: String
    let name: String
    let decimals: Int
    var symbol: String? = nil
    var id: String { code }
}

struct Glance: Decodable {
    let hasBudget: Bool
    let left: String
    let spent: String
    let of: String
    let percent: Int
    let pace: Int?
}

/// The month at a glance, for the widgets: Home itself is put off for the first release (2026-12-23).
struct HomeView: Decodable {
    let month: String
    let spent: String
    let glance: Glance
}

struct LinePart: Decodable {
    let joint: String
    let text: String
}

struct TransactionRow: Decodable, Identifiable {
    let id: String
    let date: String
    let title: String
    let amount: String
    let kind: String
    let line: [LinePart]
    let icon: String?
    /// The colour picked for its category; nil: the icon's own (2026-12-13).
    let tint: String?
}

/// One bar of a page's months: the month ("YYYY-MM") and its figure (services/pages/month_bars.py).
struct MonthBar: Decodable, Equatable {
    let month: String
    let amount: String
}

struct TransactionsView: Decodable {
    let month: String
    let isCurrent: Bool
    var rows: [TransactionRow]
    let total: Int
    let summary: FilterSummary?
    let upcoming: [UpcomingRow]
    let upcomingTotal: String?
    let applied: [AppliedFilter]
    /// What each day spent, for the days with more than one entry (a page holds whole days). Optional so a copy saved
    /// on the phone before it came still reads.
    var days: [DayTotal]? = nil
    /// For a month with nothing in it: the nearest day that has an entry, before it if there is one (2026-12-25).
    var nearest: String? = nil
    /// Every month from the first with an entry to this one, oldest first, each with what was spent in it.
    /// Optional so a copy saved on the phone before it came still reads.
    var months: [MonthBar]? = nil
}

/// What a day of a list spent: the figure at the right of its heading.
struct DayTotal: Decodable {
    let date: String
    let spent: String
}

/// How many entries a filter found and, when they all go one way, what they come to ("spent" or "earned").
struct FilterSummary: Decodable {
    let count: Int
    let total: String?
    let word: String
}

/// A filter that is set: `key` account, category, merchant or tag; `label` what the line says.
struct AppliedFilter: Decodable, Identifiable {
    let key: String
    let label: String
    let name: String
    var id: String { key }
}

struct FilterChoice: Decodable, Identifiable {
    let id: String
    let name: String
    let sub: String
}

/// The Filter sheet's choices: accounts, categories and payees (most used first).
struct FilterOptions: Decodable {
    let accounts: [FilterChoice]
    let categories: [FilterChoice]
    let merchants: [String]
}

/// The Transactions filters: an account or category id, an exact payee, a tag.
struct ListFilter: Equatable, Hashable {
    var account: String? = nil
    var category: String? = nil
    var merchant: String? = nil
    var tag: String? = nil
    var count: Int { [account, category, merchant, tag].compactMap { $0 }.count }
}

struct PickOption: Decodable, Identifiable, Equatable {
    let id: String
    let label: String
    let balance: String?
    /// A category's icon and picked colour; none for an account.
    var icon: String? = nil
    var tint: String? = nil
}

struct PickGroup: Decodable, Equatable {
    let title: String
    let options: [PickOption]
}

struct EntryFormView: Decodable {
    let date: String
    let groups: [PickGroup]
    var kind: String? = nil
    var total: String? = nil
    var payee: String? = nil
    var comment: String? = nil
    var tags: [String]? = nil
    var fromRows: [FormRow]? = nil
    var toRows: [FormRow]? = nil
    var mode: String? = nil
    var contactPage: String? = nil
    /// The entry a new one is related to (a refund of a purchase).
    var related: DetailRow? = nil
    /// The person an expense or an income names after "@".
    var payeeContact: ContactRef? = nil
    /// Money with a contact kept outside the budget (their Outside account).
    var outside: Bool? = nil
    /// The envelopes it can come from, A to Z, and the ones it starts with (an edited or repeated entry's).
    var envelopes: [PickOption]? = nil
    var envelopeRows: [EnvelopePartBody]? = nil
    /// How a bill or an income is shared, for its kind (`mode` split).
    var expenseShare: Share? = Share(kind: "expense", method: "equal", contacts: [])
    var incomeShare: Share? = Share(kind: "income", contacts: [])
    var usualAccounts: UsualAccounts? = nil
}

/// The accounts the person usually picks for each kind of entry, most used first: offered in one tap, none chosen.
struct UsualAccounts: Decodable, Equatable {
    var expense: [String] = []
    var income: [String] = []
    var transferFrom: [String] = []
    var transferTo: [String] = []
}

/// One row of an entry as the Add screen starts it: an account, a category or a contact, with its amount.
struct FormRow: Decodable, Equatable {
    var choice: String? = nil
    var amount: String? = nil
    var categoryId: String? = nil
    var postedOn: String? = nil
}

struct EntryRow: Codable, Equatable {
    /// An account or a category id; none for the one line of an entry that stays outside the budget (interest added
    /// to a loan), which posts to plain Expenses or Income.
    let choice: String?
    let side: String
    let amount: String
    var categoryId: String? = nil
    /// The day the account posts this line, when it is not the entry's own.
    var postedOn: String? = nil
}

struct EntryForm: Codable, Equatable {
    let kind: String
    let date: String
    let payee: String?
    let comment: String?
    var rows: [EntryRow] = []
    var tags: [String] = []
    var relatedId: String? = nil
    /// The person an expense or an income names after "@": a gift to or from them, nothing owed.
    var payeeContact: String? = nil
    /// Shared with contacts: its amount and how it is shared. A bill's rows are the accounts it was paid from; an income
    /// has none.
    var total: String? = nil
    var share: Share? = nil
    /// A loan or borrowing with a contact kept outside the budget; the contact's row then says what it was for when the
    /// other side is a Cash or Credit account.
    var outside: Bool = false
    /// How what left the budget (or came back into it) is split across envelopes. Nil: not said (a new entry waits to be
    /// sorted, a changed one keeps its split); empty: in none.
    var envelopes: [EnvelopePartBody]? = nil
}

extension EntryForm {
    /// Read back from the phone's own file: a field a later version adds must not make an older entry unreadable.
    init(from decoder: Decoder) throws {
        let box = try decoder.container(keyedBy: CodingKeys.self)
        self.init(
            kind: try box.decode(String.self, forKey: .kind), date: try box.decode(String.self, forKey: .date),
            payee: try box.decodeIfPresent(String.self, forKey: .payee), comment: try box.decodeIfPresent(String.self, forKey: .comment),
            rows: try box.decodeIfPresent([EntryRow].self, forKey: .rows) ?? [], tags: try box.decodeIfPresent([String].self, forKey: .tags) ?? [],
            relatedId: try box.decodeIfPresent(String.self, forKey: .relatedId), payeeContact: try box.decodeIfPresent(String.self, forKey: .payeeContact),
            total: try box.decodeIfPresent(String.self, forKey: .total), share: try box.decodeIfPresent(Share.self, forKey: .share),
            outside: try box.decodeIfPresent(Bool.self, forKey: .outside) ?? false,
            envelopes: try box.decodeIfPresent([EnvelopePartBody].self, forKey: .envelopes))
    }
}

/// A person on a shared bill (`value`: their share by the method) or a shared income (`theirs`: their part, `received`:
/// what they received of it for you).
struct ShareContact: Codable, Equatable {
    let contactId: String
    var value: String? = nil
    var theirs: String? = nil
    var received: String? = nil
}

/// A bill (`kind` expense: you paid all of it, from the accounts in the entry's rows, shared by `method`) or an income
/// (`kind` income, from `categoryId`: all of it paid into `accountId`, part of it theirs) shared with contacts.
struct Share: Codable, Equatable {
    let kind: String
    var categoryId: String? = nil
    var accountId: String? = nil
    var method: String? = nil
    var selfValue: String? = nil
    let contacts: [ShareContact]
}

struct SharePreviewAsk: Encodable { let total: String; let date: String; let payee: String; let share: Share }

/// One share of a bill: yours (`contactId` nil) or a contact's.
struct ShareLine: Decodable { let isSelf: Bool; let contactId: String?; let name: String; let shareAmount: String }

struct ExpensePreview: Decodable {
    let userShare: String
    let shares: [ShareLine]
    /// What the others owe you for it, together.
    let othersOwe: String
}

struct IncomePart: Decodable { let name: String; let amount: String }

struct IncomePreview: Decodable { let yourIncome: String; let theirs: [IncomePart]; let receivedBy: [IncomePart] }

struct SharePreview: Decodable { let kind: String; let expense: ExpensePreview?; let income: IncomePreview? }

struct EntrySaved: Decodable { let transactionId: String; let recorded: String }

/// An account on the Accounts page.
struct AccountCard: Decodable, Identifiable {
    let id: String
    let name: String
    let icon: String?
    let balance: String
    let owed: Bool
    let closed: Bool
    /// Cash and Credit are the budget (drawn blue), Reserve and Loan not (grey); nil in a copy saved before 2026-12-14.
    var inBudget: Bool? = nil
}

struct KindRow: Decodable, Identifiable {
    let type: String
    let name: String
    let icon: String
    var inBudget: Bool? = nil
    let total: String
    let owed: Bool
    /// The part of the total on contacts' accounts of this type; nil in a copy saved before 2026-12-22.
    var contacts: String? = nil
    let allClosed: Bool
    let cards: [AccountCard]
    var id: String { type }
}

struct AccountsView: Decodable {
    let netWorth: String
    let netWorthLines: [NetWorthLine]
    let inAccounts: String
    let owedOnCards: String
    /// The key under net worth (2026-12-14): the budget's accounts, Reserve and Loan's; nil in an older saved copy.
    let inBudget: String
    let outsideBudget: String
    let kinds: [KindRow]
    let hasClosed: Bool
}

/// A line of the sum behind net worth: Cash and Reserve, less Credit and Loan (contacts' accounts count with their type).
struct NetWorthLine: Decodable, Identifiable {
    let key: String
    let name: String
    let amount: String
    let owed: Bool
    var id: String { key }
}

struct CategoryRowRead: Decodable, Identifiable {
    let id: String
    let name: String
    let icon: String
    /// The colour picked for its category; nil: the icon's own (2026-12-13).
    let tint: String?
    let builtIn: Bool
}

struct CategoriesView: Decodable {
    let tab: String
    let rows: [CategoryRowRead]
}

struct RegisterRow: Decodable, Identifiable {
    let id: String
    let date: String
    let title: String
    let sub: String
    let amount: String
    let balance: String?
    let inflow: Bool
    let outflow: Bool
    let icon: String?
    /// The colour picked for its category; nil: the icon's own (2026-12-13).
    let tint: String?
}

struct CardBill: Decodable {
    let bill: String
    let dueDate: String
    let daysToDue: Int
    let statementDate: String
    let owedTotal: String
    let paidSince: String
    let roundedBy: String
}

/// One billing cycle of a card, from the day after a statement to the next statement day (`end`, which names it).
struct CardCycle: Decodable {
    let start: String
    let end: String
    let current: Bool
    let latestStatement: Bool
    let spent: String
    let paid: String
    let statementBalance: String?
    let dueDate: String?
    let previous: String?
    let next: String?
    /// Every cycle, newest first, for the cycle menu (nil from a server older than the menu).
    let cycles: [CycleChoice]?
}

/// One of a card's cycles as the cycle menu lists it.
struct CycleChoice: Decodable {
    let start: String
    let end: String
    let current: Bool
    let spent: String
    let statementBalance: String?
}

/// One month of an account that shows no billing cycle: where it started and ended, money in and out. What is owed
/// (`owed`: a loan, a card without its bill days) counts what was added to it as in, and what was repaid as out.
struct AccountMonth: Decodable {
    let month: String
    let current: Bool
    let owed: Bool
    let opening: String
    let closing: String
    let moneyIn: String
    let moneyOut: String
    let next: String?
}

/// An entry dated ahead, as the upcoming card lists it.
struct UpcomingRow: Decodable, Identifiable {
    let id: String
    let date: String
    let title: String
    let line: [LinePart]
    let amount: String
    let kind: String
    let icon: String
    /// The colour picked for its category; nil: the icon's own (2026-12-13).
    let tint: String?
}

struct AccountView: Decodable {
    let id: String
    let name: String
    let details: String?
    let badge: String?
    let balance: String
    let sub: String
    let bill: CardBill?
    let cycle: CardCycle?
    let month: AccountMonth?
    /// How many entries up to today the page has in all (its cycle's or its month's).
    let total: Int
    let billSoon: Bool
    let canSetDays: Bool
    let canEdit: Bool
    let upcoming: [UpcomingRow]
    let upcomingTotal: String?
    var entries: [RegisterRow]
    var hasMore: Bool
    var nextOffset: Int
    /// For a month or a cycle with nothing in it: the nearest day, up to today, that has an entry, before it if there is one; nil
    /// when there never was one (2026-12-27).
    var nearest: String? = nil
    /// Every month from the first with an entry to this one, oldest first, each with the balance it ended on (a card's bars are its cycles).
    /// Optional so a copy saved on the phone before it came still reads.
    var months: [MonthBar]? = nil
}

struct CategoryView: Decodable {
    let id: String
    let builtIn: Bool
    let closedOn: String?
    let canDelete: Bool
    let name: String
    let icon: String
    /// The colour picked for it; nil: the icon's own.
    let tint: String?
    let kind: String
    let month: String
    let total: String
    let entries: [RegisterRow]
    /// For a month with nothing in it: the nearest day, up to today, that has an entry, before it if there is one; nil
    /// when there never was one (2026-12-27).
    var nearest: String? = nil
    /// Every month from the first with an entry to this one, oldest first, each with what it came to.
    /// Optional so a copy saved on the phone before it came still reads.
    var months: [MonthBar]? = nil
}

struct ContactRow: Decodable, Identifiable {
    let id: String
    let name: String
    let net: String
    let sub: String
}

struct ContactsView: Decodable {
    let label: String
    let difference: String
    let rows: [ContactRow]
    /// Which contacts are listed: all, owed (they owe you), owe (you owe them) or archived.
    let show: String
    let shows: [ShowChoice]
    let hasArchived: Bool
    /// Whether there is anyone not archived.
    let everyone: Bool
}

struct ShowChoice: Decodable, Hashable { let key: String; let name: String }

struct ActivityRow: Decodable, Identifiable {
    let transactionId: String
    let title: String
    let date: String
    let sub: String?
    let amount: String
    let income: Bool
    /// Done with what is owed outside the budget.
    var outside: Bool? = nil
    var id: String { transactionId }
}

struct ContactView: Decodable {
    let id: String
    let name: String
    let net: String
    let activity: [ActivityRow]
    var phone: String? = nil
    var email: String? = nil
    var notes: String? = nil
    let archived: Bool
    let receivable: String
    let payable: String
    /// What is owed outside the budget (a large loan), and each side on its own (above zero they owe you).
    var receivableOutside: String? = nil
    var payableOutside: String? = nil
    var insideNet: String? = nil
    var outsideNet: String? = nil
    let open: [OpenRow]
    /// How many older entries are not listed.
    let moreActivity: Int
}

/// Something still owed with a contact: what it was, what is left of it, and (when part was paid back) of what.
struct OpenRow: Decodable, Identifiable {
    let transactionId: String
    let name: String
    let date: String
    var who: String? = nil
    var settled: String? = nil
    let original: String
    let outstanding: String
    let receivable: Bool
    /// Owed outside the budget rather than inside it.
    var outside: Bool? = nil
    var id: String { transactionId }
}

/// One entry with a contact, as its sheet shows it: what can be done with it.
struct ContactEntryView: Decodable {
    let transactionId: String
    let title: String
    let date: String
    let amount: String
    let notes: [String]
    let canEdit: Bool
    let canReverse: Bool
}

/// A person's details; on a new person, what they already owed (`opening`). Blank details are cleared.
struct ContactWrite: Encodable {
    let name: String
    let phone: String
    let email: String
    let notes: String
    var opening: OpeningBalance? = nil
}

/// What a person already owed before finode: `receivable` they owe you, `payable` you owe them.
struct OpeningBalance: Codable, Equatable {
    let direction: String
    let amount: String
    let date: String
    var description: String = ""
    /// Owed outside the budget: it does not count in Unallocated.
    var outside: Bool = false

    init(direction: String, amount: String, date: String, description: String = "", outside: Bool = false) {
        (self.direction, self.amount, self.date) = (direction, amount, date)
        (self.description, self.outside) = (description, outside)
    }

    init(from decoder: Decoder) throws {
        let box = try decoder.container(keyedBy: CodingKeys.self)
        self.init(direction: try box.decode(String.self, forKey: .direction), amount: try box.decode(String.self, forKey: .amount),
                  date: try box.decode(String.self, forKey: .date), description: try box.decodeIfPresent(String.self, forKey: .description) ?? "",
                  outside: try box.decodeIfPresent(Bool.self, forKey: .outside) ?? false)
    }
}

struct OpeningFormView: Decodable {
    let contactName: String
    let editing: Bool
    let direction: String
    var amount: String? = nil
    let date: String
    let description: String
    /// What was already paid back (editing only): the amount can't go below it and the direction can't change.
    var paid: String? = nil
    /// Owed outside the budget (chosen when it is made; it stays so).
    var outside: Bool? = nil
}

struct ForgiveFormView: Decodable {
    let contactName: String
    /// Who owes whom now; none when nothing is owed either way.
    var direction: String? = nil
    let owed: String
    let date: String
    let categories: [PickGroup]
    /// What is owed outside the budget: let go outside it, with no category.
    var outside: Bool? = nil
}

struct Forgive: Codable, Equatable {
    let direction: String
    let amount: String
    /// None outside the budget, where no category is taken.
    let categoryId: String?
    let date: String
    var description: String? = nil
    var outside: Bool = false

    init(direction: String, amount: String, categoryId: String?, date: String, description: String? = nil, outside: Bool = false) {
        (self.direction, self.amount, self.categoryId) = (direction, amount, categoryId)
        (self.date, self.description, self.outside) = (date, description, outside)
    }

    init(from decoder: Decoder) throws {
        let box = try decoder.container(keyedBy: CodingKeys.self)
        self.init(direction: try box.decode(String.self, forKey: .direction), amount: try box.decode(String.self, forKey: .amount),
                  categoryId: try box.decodeIfPresent(String.self, forKey: .categoryId), date: try box.decode(String.self, forKey: .date),
                  description: try box.decodeIfPresent(String.self, forKey: .description), outside: try box.decodeIfPresent(Bool.self, forKey: .outside) ?? false)
    }
}

struct ContactDeleted: Decodable { let outcome: String }

struct TodoBill: Decodable, Identifiable {
    let accountId: String
    let name: String
    let bill: String
    let dueDate: String
    let daysToDue: Int
    var id: String { accountId }
}

struct TodoView: Decodable {
    let cardBills: [TodoBill]
    /// The bill that comes after the ones due now, for when nothing needs the person (2026-12-25).
    var nextBill: TodoBill? = nil
}

struct ComingRow: Decodable {
    let title: String
    let amount: String
    let kind: String
    let icon: String
    /// The colour picked for its category; nil: the icon's own (2026-12-13).
    let tint: String?
    let line: [LinePart]
    let transactionId: String?
}

struct ComingDay: Decodable, Identifiable {
    let date: String
    let rows: [ComingRow]
    var id: String { date }
}

struct ComingUpView: Decodable { let days: [ComingDay] }

struct DetailLine: Decodable {
    let name: String
    let amount: String
    var postedOn: String? = nil
    /// The account behind it, its mark, whose it is and whether it is in the budget; none for a category's line.
    var accountId: String? = nil
    var icon: String? = nil
    var contactId: String? = nil
    var inBudget: Bool? = nil
}

struct DetailRow: Decodable {
    let id: String
    let title: String
    let amount: String
    let kind: String
    let date: String
    let icon: String
    var tint: String? = nil
}

struct ContactRef: Decodable, Equatable { let id: String; let name: String }

struct PayeeSuggestions: Decodable { var names: [String] = []; var contacts: [ContactRef] = [] }

struct TransactionDetails: Decodable {
    let row: DetailRow
    let fromLabel: String
    let fromLines: [DetailLine]
    let toLabel: String
    let toLines: [DetailLine]
    let comment: String?
    let tags: [String]
    var relatedTo: DetailRow? = nil
    var related: [DetailRow]? = nil
    var contact: ContactRef? = nil
    /// Whether an entry made with a contact is still changed here (a loan, a bill shared); the rest is on their page.
    var loanLike: Bool? = nil
    var withNames: [String]? = nil
    var source: String? = nil
    var addedBy: String? = nil
    var changedBy: String? = nil
    /// Its two parts (2026-12-20): categories (what the money was for) and envelopes (which part of the budget paid).
    var categories: CategorySplit? = nil
    var envelopes: EnvelopeSplit? = nil
    /// A bill shared with contacts (2026-12-22): your share, and what each of them still owes. Its categories and envelopes
    /// split only your share.
    var sharedWith: SharedWith? = nil
}

struct SharedWith: Decodable {
    let yourShare: String
    let stillOwed: String
    let contacts: [SharedContact]
}

struct SharedContact: Decodable {
    let contactId: String
    let name: String
    let share: String
    /// "receivable" (they owe you) or "payable".
    let direction: String
    let outstanding: String
    /// The day the last of it was paid back, once nothing is owed.
    var settledOn: String? = nil
}

/// How an entry's expense or income is split across categories; `left` still waits on the root. `kind` "none": a
/// transfer, which takes no category.
struct CategorySplit: Decodable {
    let kind: String
    let total: String
    let split: String
    let left: String
    let parts: [CategoryPart]
    let editable: Bool
    var reason: String? = nil
}

struct CategoryPart: Decodable, Identifiable {
    let categoryId: String
    let name: String
    let icon: String
    var tint: String? = nil
    let amount: String
    var id: String { categoryId }
}

/// How the money an entry moved across the budget's edge is split across envelopes. `direction` "out": it left the
/// budget; "in": it came in (Unallocated unless envelopes are named); "none": nothing crossed.
struct EnvelopeSplit: Decodable {
    let direction: String
    let flow: String
    let split: String
    let left: String
    let parts: [EnvelopePart]
    /// What came out of Credit Dues when nothing crossed the edge (a card's bill paid).
    var dues: String? = nil
}

struct EnvelopePart: Decodable {
    let envelopeId: String
    let name: String
    let amount: String
    /// What it holds today.
    var balance: String? = nil
}

/// One part of a split as it is sent: a category's or an envelope's id with its amount.
struct SplitPart: Encodable {
    let id: String
    let amount: String
}

struct CategorySplitBody: Encodable {
    let parts: [CategoryPartBody]
}

struct CategoryPartBody: Codable, Equatable {
    let categoryId: String
    let amount: String
}

struct EnvelopeSplitBody: Encodable {
    let parts: [EnvelopePartBody]
}

struct EnvelopePartBody: Codable, Equatable {
    let envelopeId: String
    let amount: String
}

/// To sort (2026-12-20): entries not all in envelopes or not all categorised, newest first.
struct ToSortView: Decodable {
    let count: Int
    let envelopeTotal: String
    let uncategorised: Int
    let entries: [ToSortEntry]
}

struct ToSortEntry: Decodable, Identifiable {
    let row: TransactionRow
    let envelopeLeft: String
    let categoryLeft: String
    let kind: String
    var id: String { row.id }
}

/// A category as `/api/categories/` lists it (the choices of a split).
struct CategoryRead: Decodable, Identifiable {
    let id: String
    let name: String
    let kind: String
    let icon: String
    var tint: String? = nil
    var systemKey: String? = nil
    var closedOn: String? = nil
}

/// An envelope's own fields (its form).
struct EnvelopeInfo: Decodable {
    let id: String
    let name: String
    var details: String? = nil
}

struct NewEnvelope: Codable, Equatable {
    let name: String
    var details: String? = nil
}

// MARK: - Actions

struct AccountTypeChoice: Decodable, Identifiable {
    let key: String
    let name: String
    let icon: String
    var id: String { key }
}

struct AccountFormView: Decodable {
    let types: [AccountTypeChoice]
    var editing = false
    var name = ""
    var details: String? = nil
    var balance: String? = nil
    var type: String? = nil
    var statementDay: Int? = nil
    var dueDay: Int? = nil
    var billRounding = "none"
}

/// A change to an account: only what is set is sent. `balance` is recorded as an adjustment.
struct AccountUpdate: Codable, Equatable {
    var name: String? = nil
    var details: String? = nil
    var balance: String? = nil
    var statementDay: Int? = nil
    var dueDay: Int? = nil
    var billRounding: String? = nil
}

struct CategoryFormView: Decodable {
    let editing: Bool
    let kind: String
    let name: String
    let icon: String?
    let iconFixed: Bool
    /// The colour picked; nil: the icon's own.
    let tint: String?
}

struct CategoryUpdate: Codable, Equatable {
    var name: String? = nil
    var details: String? = nil
    var icon: String? = nil
    /// Sent when `sendsTint`, as null too: null goes back to the icon's own colour; left out keeps the colour.
    var tint: String? = nil
    var sendsTint = false

    private enum CodingKeys: String, CodingKey { case name, details, icon, tint }

    init(name: String? = nil, details: String? = nil, icon: String? = nil, tint: String? = nil, sendsTint: Bool = false) {
        (self.name, self.details, self.icon, self.tint, self.sendsTint) = (name, details, icon, tint, sendsTint)
    }

    /// Read back from the phone's own file.
    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        name = try c.decodeIfPresent(String.self, forKey: .name)
        details = try c.decodeIfPresent(String.self, forKey: .details)
        icon = try c.decodeIfPresent(String.self, forKey: .icon)
        tint = try c.decodeIfPresent(String.self, forKey: .tint)
        sendsTint = c.contains(.tint)
    }

    func encode(to encoder: Encoder) throws {
        var c = encoder.container(keyedBy: CodingKeys.self)
        try c.encodeIfPresent(name, forKey: .name)
        try c.encodeIfPresent(details, forKey: .details)
        try c.encodeIfPresent(icon, forKey: .icon)
        if sendsTint { try c.encode(tint, forKey: .tint) }
    }
}

struct CategoryDeleted: Decodable { let outcome: String }

struct NewAccount: Codable, Equatable {
    let name: String
    let type: String
    var details: String? = nil
    let balance: String
    let statementDay: Int?
    let dueDay: Int?
}

/// `kind` is `spending` or `earning`; `icon` one of the category icons.
struct NewCategory: Codable, Equatable {
    let name: String
    let kind: String
    let icon: String
    var tint: String? = nil
}

// MARK: - Sign-up

struct AuthOptions: Decodable {
    let signupEnabled: Bool
    /// Anyone may sign up: no invite code, and a code is emailed that finishes it (nil from an older server).
    var signupOpen: Bool?
    var resetEnabled: Bool = false
    let testNotice: Bool
}

struct SignUpBody: Encodable {
    let email: String
    let password: String
    let confirmPassword: String
    let inviteCode: String
    let accept: Bool
}

struct TokenSignUpResult: Decodable { let signedIn: Bool; let session: TokenPair?; let checkEmail: Bool? }

struct SignUpCodeBody: Encodable { let email: String }

struct SignUpConfirmBody: Encodable { let email: String; let code: String; let password: String }

/// What signing up came to.
enum SignUpOutcome { case signedIn, signInNext, codeEmailed }

/// The body of a call that sends nothing (`{}`).
struct NoBody: Encodable {}

// MARK: Tags

struct TagRead: Decodable, Identifiable {
    let tag: String
    let uses: Int
    let lastUsed: String
    var id: String { tag }
}

struct TagRename: Encodable { let name: String }

// MARK: Import and restore: what a file would do (dry run) or did; errors mean nothing is saved

struct ImportSummary: Decodable {
    var errors: [String] = []
    var warnings: [String] = []
    var newAccounts: [String] = []
    var newCategories: [String] = []
    var transactions = 0
    var dateFrom: String? = nil
    var dateTo: String? = nil
}

struct RestoreSummary: Decodable {
    var errors: [String] = []
    var accounts = 0
    var categories = 0
    var contacts = 0
    var transactions = 0
    var recurringLeftOut = 0
    var tags = 0
    var dateFrom: String? = nil
}

// MARK: - Envelopes

/// One envelope (classic envelopes, docs/developer/reference/budget.md): a part of the budget seen as an account
/// outside the ledger. What is in it now, and its last fill or spend.
struct EnvelopeRowRead: Decodable, Identifiable, Equatable {
    let envelopeId: String
    let name: String
    let balance: String
    let short: Bool
    /// What moving in would make it not short ("0.00" when it is not).
    var toCover: String? = nil
    /// Credit Dues only: what is owed on Credit accounts, which it should hold.
    var owed: String? = nil
    var lastKind: String? = nil
    var lastAmount: String? = nil
    var lastDate: String? = nil
    var id: String { envelopeId }
}

/// The Envelopes page: Unallocated, the short envelopes (each with Cover), then the others, fullest first.
struct EnvelopesView: Decodable {
    let unallocated: String
    let cash: String
    let inEnvelopes: String
    let shortTotal: String
    /// Nothing was ever put in an envelope: a short welcome.
    let showIntro: Bool
    let hasBudgetAccounts: Bool
    let short: [EnvelopeRowRead]
    let rows: [EnvelopeRowRead]
    /// finode's own Credit Dues: what is owed on Credit accounts. None without a Credit account.
    var credit: EnvelopeRowRead? = nil
    /// Entries to sort (2026-12-20): not all in envelopes, or with a part on no category.
    var toSort: Int? = nil
    /// What of their money that left the budget is in no envelope.
    var toFileTotal: String? = nil
}

/// A line of an envelope's register, with what was in the envelope after it. `amount` is signed: what it did to the
/// envelope. A fill or move has its other envelope (none: Unallocated); a spend or refund its entry and payee.
struct EnvelopeLine: Decodable, Equatable {
    let date: String
    let kind: String
    let amount: String
    let balance: String
    var moveId: String? = nil
    var otherEnvelopeId: String? = nil
    var otherName: String? = nil
    var note: String? = nil
    var transactionId: String? = nil
    var payee: String? = nil

    /// What the line says, in the register.
    var title: String {
        let other = otherName ?? "Unallocated"
        switch kind {
        case "fill": return "Filled from Unallocated"
        case "take_back": return "Back to Unallocated"
        case "move_in": return "Moved from \(other)"
        case "move_out": return "Moved to \(other)"
        case "refund": return payee ?? note ?? "Refund"
        case "reserved": return payee ?? note ?? "Spent on credit"
        case "repaid": return payee ?? note ?? "Repaid"
        default: return payee ?? note ?? "Spent"
        }
    }
}

/// One month of an envelope (2026-12-25). What is in it carries on: a month starts with what the last one left. For
/// Credit Dues, filled is what was kept for new debts and spent what was repaid.
struct EnvelopeMonth: Decodable {
    let month: String
    let current: Bool
    let opening: String
    let closing: String
    let filled: String
    let spent: String
    let movedOut: String
}

/// One envelope's page: its row as it stands today, the month shown and that month's lines (newest first), and every
/// other open envelope, for the Move sheet.
struct EnvelopeView: Decodable {
    let envelope: EnvelopeRowRead
    let month: EnvelopeMonth
    let closed: Bool
    /// finode's own (Credit Dues): money moves in and out of it, but it is never renamed, merged or deleted.
    var system: Bool? = nil
    let lines: [EnvelopeLine]
    let others: [EnvelopeRowRead]
    /// Credit Dues, for this envelope's Move sheet (none on its own page).
    var credit: EnvelopeRowRead? = nil
    /// For a month with nothing in it: the nearest day, up to today, that has an entry, before it if there is one; nil
    /// when there never was one (2026-12-27).
    var nearest: String? = nil
    /// Every month from the first with an entry to this one, oldest first, each with what was spent from the envelope.
    /// Optional so a copy saved on the phone before it came still reads.
    var months: [MonthBar]? = nil
}

/// Money into an envelope from Unallocated (no `from`), between two, or back to Unallocated (no `to`). Taking more
/// than an envelope holds makes it short: only with `allowShort`.
struct EnvelopeMoveBody: Encodable {
    var fromEnvelopeId: String?
    var toEnvelopeId: String?
    let amount: String
    var allowShort = false
}

/// The Fill envelopes sheet: several envelopes at once from Unallocated, envelope id to amount.
struct EnvelopeFillBody: Encodable {
    let fills: [String: String]
}

/// The envelope that takes over another.
struct EnvelopeMergeBody: Encodable {
    let into: String
}

/// What merging an envelope into another did or, asked first (a dry run), would do.
struct EnvelopeMerge: Decodable, Equatable {
    let source: String
    let into: String
    /// What the merged envelope holds, what the other holds, and what the other holds with both.
    let balanceMoved: String
    let intoBalance: String
    let balanceAfter: String
    let entriesMoved: Int
    let fillsMoved: Int

    /// What happens, before it is done.
    var says: String {
        let entries = entriesMoved == 1 ? "1 entry" : "\(entriesMoved) entries"
        let fills = fillsMoved == 1 ? "1 fill or move" : "\(fillsMoved) fills and moves"
        return "\(into) takes over \(entries) and \(fills) from \(source), and \(source) is deleted. "
            + "Unallocated and your accounts stay as they are. This can’t be undone."
    }
}

/// Deleting an envelope: `deleted` when it was never used, else `closed`.
struct EnvelopeDeleted: Decodable {
    let outcome: String
}
