import Foundation

// The parts of the JSON API (frontend/openapi.json, docs/developer/api.md) this app reads and sends. Keys are
// snake_case on the wire (the coders convert them). Amounts are strings end to end, never Double. Fields the app does
// not read are ignored, so the server can add to a view without breaking the app.

struct TokenPair: Codable, Equatable {
    let accessToken: String
    let refreshToken: String
    let expiresIn: Int
}

struct SignInBody: Encodable { let email: String; let password: String }
struct RefreshBody: Encodable { let refreshToken: String }

struct SessionRead: Decodable { let email: String?; let today: String }
struct ProfileRead: Decodable {
    let defaultCurrency: String?
    let firstName: String?
    var lastName: String? = nil
    var accountTypeOrder: [String] = []
}

/// A change to the profile: only what is set is sent (a blank name clears it).
struct ProfileUpdate: Encodable {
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

struct Step: Decodable, Identifiable {
    let key: String
    let title: String
    let done: Bool
    let hint: String?
    var id: String { key }
}

struct HomeView: Decodable {
    let greeting: String
    let month: String
    let isCurrent: Bool
    let spent: String
    let glance: Glance
    let steps: [Step]?
    let stepsDone: Int
    let stepsTotal: Int
    // Home's tiles (2026-12-13: the blend of directions A and B). Optional, so a Home saved for offline use before
    // them still opens.
    let daysLeft: Int?
    let perDay: String?
    let pace: HomePace?
    let soon: HomeSoon?
    let `where`: [HomeShare]?
    let watch: [HomeWatch]?
    let insight: HomeInsight?
    let worth: HomeWorth?
}

/// The pace chart: what was spent by the end of each day, in thousandths of the chart's height (the server scales them).
struct HomePace: Decodable {
    let thisMonth: [Int]
    let lastMonth: [Int]
    let budget: Int?
    let lastMonthName: String
    let lastByNow: String
    let versusLast: String
}

/// A row of Next 7 days: an entry dated ahead, a rule's next time, or a card's bill.
struct HomeSoonRow: Decodable, Identifiable {
    let date: String
    let title: String
    let amount: String
    let kind: String
    let icon: String
    let tint: String?
    let line: [LinePart]
    let bill: Bool
    let accountId: String?
    var id: String { "\(date)-\(title)-\(amount)" }
}

struct HomeSoon: Decodable {
    let rows: [HomeSoonRow]
    let goingOut: String
    let cashAfter: String
}

/// A part of Where it went (Other has no id); `part` is its share in thousandths.
struct HomeShare: Decodable, Identifiable {
    let categoryId: String?
    let name: String
    let icon: String
    let tint: String?
    let amount: String
    let part: Int
    var id: String { categoryId ?? "other" }
}

/// A category worth a look: overspent (`left` below zero) or nearly out.
struct HomeWatch: Decodable, Identifiable {
    let categoryId: String
    let name: String
    let icon: String
    let tint: String?
    let spent: String
    let of: String
    let left: String
    var id: String { categoryId }
}

struct HomeInsight: Decodable {
    let categoryId: String
    let name: String
    let icon: String
    let tint: String?
    let difference: String
    let less: Bool
    let lastMonthName: String
}

struct HomeWorth: Decodable {
    let total: String
    let change: String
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

struct TransactionsView: Decodable {
    let month: String
    let isCurrent: Bool
    let rows: [TransactionRow]
    let total: Int
    let summary: FilterSummary?
    let upcoming: [UpcomingRow]
    let upcomingTotal: String?
    let applied: [AppliedFilter]
    /// What each day spent, for the days with more than one entry (a page holds whole days). Optional so a copy saved
    /// on the phone before it came still reads.
    var days: [DayTotal]? = nil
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
    var personPage: String? = nil
    /// The entry a new one is related to (a refund of a purchase).
    var related: DetailRow? = nil
    /// The person an expense or an income names after "@".
    var payeePerson: PersonRef? = nil
    /// Money with a person kept outside the budget (their Outside account).
    var outside: Bool? = nil
}

/// One row of an entry as the Add screen starts it: an account, a category or a person, with its amount.
struct FormRow: Decodable, Equatable {
    var choice: String? = nil
    var amount: String? = nil
    var categoryId: String? = nil
    var postedOn: String? = nil
}

struct EntryRow: Encodable, Equatable {
    /// An account or a category id; none for the one line of an entry that stays outside the budget (interest added
    /// to a loan), which posts to plain Expenses or Income.
    let choice: String?
    let side: String
    let amount: String
    var categoryId: String? = nil
    /// The day the account posts this line, when it is not the entry's own.
    var postedOn: String? = nil
}

struct EntryForm: Encodable {
    let kind: String
    let date: String
    let payee: String?
    let comment: String?
    var rows: [EntryRow] = []
    var tags: [String] = []
    var relatedId: String? = nil
    /// The person an expense or an income names after "@": a gift to or from them, nothing owed.
    var payeeContact: String? = nil
    /// A bill shared with people: its amount and how it is shared, with no rows.
    var total: String? = nil
    var share: Share? = nil
    /// A loan or borrowing with a person kept outside the budget; the person's row then says what it was for when the
    /// other side is a Cash or Credit account.
    var outside: Bool = false
}

/// A person on a shared bill (`value`: their share by the method) or a shared income (`theirs`: their part).
struct SharePerson: Encodable, Equatable {
    let contactId: String
    var value: String? = nil
    var theirs: String? = nil
    /// What they paid of a bill, or received of an income for you.
    var paid: String? = nil
    var received: String? = nil
}

/// A bill (`kind` expense: you paid all of it from `accountId`, shared by `method`) or an income (`kind` income: all of
/// it paid into `accountId`, part of it theirs) shared with people.
struct Share: Encodable, Equatable {
    let kind: String
    let categoryId: String
    let accountId: String
    var method: String? = nil
    var selfValue: String? = nil
    /// What you paid of a bill; none is whatever the others did not.
    var selfPaid: String? = nil
    let people: [SharePerson]
}

struct SharePreviewAsk: Encodable { let total: String; let date: String; let payee: String; let share: Share }

struct ShareLine: Decodable { let isSelf: Bool; let name: String; let shareAmount: String }

struct ExpensePreview: Decodable {
    let userShare: String
    let shares: [ShareLine]
    var owed: [OwedLine] = []
    /// What of the bill no one has paid yet (negative when the payments are more than the bill).
    var unfunded: String = "0"
}

struct OwedLine: Decodable { let name: String; let direction: String; let amount: String }

struct IncomePart: Decodable { let name: String; let amount: String }

struct IncomePreview: Decodable { let yourIncome: String; let theirs: [IncomePart]; var receivedBy: [IncomePart] = [] }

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
    var pinned: Bool? = nil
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
    var inBudget: String? = nil
    var outsideBudget: String? = nil
    let pinned: [AccountCard]
    let kinds: [KindRow]
    let hasClosed: Bool
}

/// A line of the sum behind net worth: Cash, Reserve, People owe you, less Credit, Loan, You owe people.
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
    let details: String?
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

/// One month of a Cash account: where it started and ended, money in and out.
struct AccountMonth: Decodable {
    let month: String
    let current: Bool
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
    let billSoon: Bool
    let canSetDays: Bool
    let canPin: Bool
    let pinned: Bool
    let canEdit: Bool
    let upcoming: [UpcomingRow]
    let upcomingTotal: String?
    let entries: [RegisterRow]
    let hasMore: Bool
    let nextOffset: Int
}

struct CategoryBudget: Decodable {
    let assigned: String
    let activity: String
    let available: String
    let of: String?
    let percent: Int
    let over: Bool
}

struct CategoryView: Decodable {
    let id: String
    let builtIn: Bool
    let closedOn: String?
    let canDelete: Bool
    let name: String
    let kind: String
    let month: String
    let total: String
    let budget: CategoryBudget?
    let entries: [RegisterRow]
}

struct PersonRow: Decodable, Identifiable {
    let id: String
    let name: String
    let net: String
    let sub: String
}

struct PeopleView: Decodable {
    let label: String
    let difference: String
    let waiting: Int
    let rows: [PersonRow]
    /// Which people are listed: all, owed (they owe you), owe (you owe them) or archived.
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

struct LinkState: Decodable { let state: String; var expiresAt: String? = nil }

struct Proposal: Decodable, Identifiable {
    let id: String
    let fromName: String
    let description: String
    let share: String
    let paid: String
}

struct PersonView: Decodable {
    let id: String
    let name: String
    let net: String
    let link: LinkState?
    let activity: [ActivityRow]
    let waiting: [Proposal]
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

/// Something still owed with a person: what it was, what is left of it, and (when part was paid back) of what.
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

/// One entry with a person, as its sheet shows it: what can be done with it.
struct PersonEntryView: Decodable {
    let transactionId: String
    let title: String
    let date: String
    let amount: String
    let notes: [String]
    let canEdit: Bool
    let canReverse: Bool
    /// A bill shared with this person alone, while linked: can_send or sent.
    var send: String? = nil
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
struct OpeningBalance: Encodable {
    let direction: String
    let amount: String
    let date: String
    var description: String = ""
    /// Owed outside the budget: it does not count in Unallocated.
    var outside: Bool = false
}

struct OpeningFormView: Decodable {
    let personName: String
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
    let personName: String
    /// Who owes whom now; none when nothing is owed either way.
    var direction: String? = nil
    let owed: String
    let date: String
    let categories: [PickGroup]
    /// What is owed outside the budget: let go outside it, with no category.
    var outside: Bool? = nil
}

struct Forgive: Encodable {
    let direction: String
    let amount: String
    /// None outside the budget, where no category is taken.
    let categoryId: String?
    let date: String
    var description: String? = nil
    var outside: Bool = false
}

/// A new one-time invite: `path` is the address to send, on finode's own address.
struct InviteRead: Decodable { let token: String; let path: String; let expiresAt: String }

struct Unlink: Encodable { let block: Bool }

struct ProposalSend: Encodable { let transactionId: String }

struct ContactDeleted: Decodable { let outcome: String }

/// An invite someone sent you: who, until when, and your own people it could be linked with.
struct InviteView: Decodable {
    let inviterName: String
    let expiresAt: String
    let people: [PersonRef]
}

struct InviteToken: Encodable { let token: String }

/// Linking the sender with one of your people (`contactId`) or a new one (`name`): exactly one.
struct InviteAnswer: Encodable {
    let token: String
    var contactId: String? = nil
    var name: String? = nil
}

struct TodoBill: Decodable, Identifiable {
    let accountId: String
    let name: String
    let bill: String
    let dueDate: String
    let daysToDue: Int
    var id: String { accountId }
}

struct TodoRule: Decodable, Identifiable {
    let recurringId: String
    let name: String
    let error: String
    var id: String { recurringId }
}

struct TodoView: Decodable {
    let cardBills: [TodoBill]
    let failingRules: [TodoRule]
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
}

struct DetailRow: Decodable {
    let id: String
    let title: String
    let amount: String
    let kind: String
    let date: String
    let icon: String
    var recurring: Bool? = nil
}

struct PersonRef: Decodable, Equatable { let id: String; let name: String }

struct PayeeSuggestions: Decodable { var names: [String] = []; var people: [PersonRef] = [] }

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
    var person: PersonRef? = nil
    var withNames: [String]? = nil
    var source: String? = nil
    var addedBy: String? = nil
    var changedBy: String? = nil
    /// Its two parts (2026-12-20): categories (what the money was for) and envelopes (which part of the budget paid).
    var categories: CategorySplit? = nil
    var envelopes: EnvelopeSplit? = nil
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
}

struct EnvelopePart: Decodable, Identifiable {
    let envelopeId: String
    let name: String
    let icon: String
    var tint: String? = nil
    let amount: String
    var id: String { envelopeId }
}

/// One part of a split as it is sent: a category's or an envelope's id with its amount.
struct SplitPart: Encodable {
    let id: String
    let amount: String
}

struct CategorySplitBody: Encodable {
    let parts: [CategoryPartBody]
}

struct CategoryPartBody: Encodable {
    let categoryId: String
    let amount: String
}

struct EnvelopeSplitBody: Encodable {
    let parts: [EnvelopePartBody]
}

struct EnvelopePartBody: Encodable {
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
    let icon: String
    var tint: String? = nil
    var details: String? = nil
}

struct NewEnvelope: Encodable {
    let name: String
    let icon: String
    var tint: String? = nil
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
struct AccountUpdate: Encodable {
    var name: String? = nil
    var details: String? = nil
    var balance: String? = nil
    var pinned: Bool? = nil
    var statementDay: Int? = nil
    var dueDay: Int? = nil
    var billRounding: String? = nil
}

struct CategoryFormView: Decodable {
    let editing: Bool
    let kind: String
    let name: String
    let details: String?
    let icon: String?
    let iconFixed: Bool
    /// The colour picked (nil: the icon's own) and the eight the form offers (2026-12-13).
    let tint: String?
    let tints: [String]?
}

struct CategoryUpdate: Encodable {
    var name: String? = nil
    var details: String? = nil
    var icon: String? = nil
    /// Sent when `sendsTint`, as null too: null goes back to the icon's own colour; left out keeps the colour.
    var tint: String? = nil
    var sendsTint = false

    private enum CodingKeys: String, CodingKey { case name, details, icon, tint }

    func encode(to encoder: Encoder) throws {
        var c = encoder.container(keyedBy: CodingKeys.self)
        try c.encodeIfPresent(name, forKey: .name)
        try c.encodeIfPresent(details, forKey: .details)
        try c.encodeIfPresent(icon, forKey: .icon)
        if sendsTint { try c.encode(tint, forKey: .tint) }
    }
}

struct CategoryDeleted: Decodable { let outcome: String }

struct NewAccount: Encodable {
    let name: String
    let type: String
    var details: String? = nil
    let balance: String
    let statementDay: Int?
    let dueDay: Int?
}

/// `kind` is `spending` or `earning`; `icon` one of the category icons.
struct NewCategory: Encodable {
    let name: String
    let kind: String
    let icon: String
    var tint: String? = nil
    var details: String? = nil
}

struct ProposalFormView: Decodable {
    let proposal: Proposal
    let categories: [PickGroup]
    let accounts: [PickGroup]
}

struct AcceptBill: Encodable { let proposalId: String; let categoryId: String; let accountId: String? }

struct DeclineBill: Encodable { let proposalId: String }

struct Settle: Encodable { let direction: String; let amount: String; let accountId: String }

// MARK: - Sign-up

struct AuthOptions: Decodable {
    let signupEnabled: Bool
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

struct TokenSignUpResult: Decodable { let signedIn: Bool; let session: TokenPair? }

// MARK: Recurring

struct RuleRow: Decodable, Identifiable, Equatable {
    let id: String
    let title: String
    let amount: String
    /// "Every month", "Every 2 weeks"
    let schedule: String
    /// active, paused, ended or error
    let status: String
    let nextDate: String
    var lastError: String? = nil
}

struct RecurringView: Decodable {
    var live: [RuleRow] = []
    var stopped: [RuleRow] = []
}

/// A rule made from the Add screen's rows: `frequency` daily, weekly, monthly or yearly, from `startDate`.
struct RecurringForm: Encodable {
    let payee: String
    let comment: String
    let tags: [String]
    let rows: [EntryRow]
    let frequency: String
    var every: Int = 1
    let startDate: String
    var endDate: String? = nil
}

/// One of the schedules a rule can have: `value` monthly, `name` "month" ("Every month", "Every 2 months").
struct FrequencyChoice: Decodable, Hashable { let value: String; let name: String }

/// Where the recurring form starts: a blank rule or a rule's rows and schedule, and for a rule being edited where it
/// stands.
struct RecurringFormView: Decodable {
    let kind: String
    var total: String? = nil
    let payee: String
    let comment: String
    let tags: [String]
    let fromRows: [FormRow]
    let toRows: [FormRow]
    let groups: [PickGroup]
    let frequency: String
    let every: Int
    let startDate: String
    var endDate: String? = nil
    let frequencies: [FrequencyChoice]
    var status: String? = nil
    var schedule: String? = nil
    var nextDate: String? = nil
    var lastError: String? = nil

    /// The rule's rows as the Add screen starts from them.
    var asEntryForm: EntryFormView {
        EntryFormView(date: startDate, groups: groups, kind: kind, total: total, payee: payee, comment: comment, tags: tags,
                      fromRows: fromRows, toRows: toRows)
    }
}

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
    var recurring = 0
    var tags = 0
    var dateFrom: String? = nil
}

// MARK: - Envelopes

/// One envelope (classic envelopes, docs/developer/envelopes.md): a spending category seen as an account outside the
/// ledger. What is in it now, its last fill or spend for the second line, and how far its bar runs (what is left of
/// the last fill, 0 to 100; none when never filled).
struct EnvelopeRowRead: Decodable, Identifiable, Equatable {
    let envelopeId: String
    let name: String
    let icon: String
    var tint: String? = nil
    let balance: String
    let short: Bool
    var lastKind: String? = nil
    var lastAmount: String? = nil
    var lastDate: String? = nil
    var percent: Int? = nil
    var id: String { envelopeId }
}

/// The Envelopes page: Unallocated as the hero, the short envelopes (each with Cover), then the others.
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
        default: return payee ?? note ?? "Spent"
        }
    }
}

/// One envelope's page: its row, this month's fills, spending and moves out, the register (newest first) and every
/// other open envelope, for the Move sheet.
struct EnvelopeView: Decodable {
    let envelope: EnvelopeRowRead
    let filledThisMonth: String
    let spentThisMonth: String
    let movedOutThisMonth: String
    let closed: Bool
    let lines: [EnvelopeLine]
    let others: [EnvelopeRowRead]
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

/// Deleting an envelope: `deleted` when it was never used, else `closed`.
struct EnvelopeDeleted: Decodable {
    let outcome: String
}
