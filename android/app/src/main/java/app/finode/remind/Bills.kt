package app.finode.remind

// What a card-bill reminder says. The server works out every bill and its due day (/api/views/todo); this only words
// the ones near enough to remind about.

/** A bill as the to-do list has it: the card, what is due, and how many days are left (below zero: overdue). */
data class DueBill(val accountId: String, val card: String, val amount: String, val daysToDue: Int)

data class BillNote(val accountId: String, val title: String, val text: String)

/** How many days ahead a bill is first reminded about. */
const val REMIND_DAYS = 2

/** The reminders for today: each bill due within [REMIND_DAYS] days or overdue, with its [money] already formatted. */
fun billNotes(bills: List<DueBill>, money: (String) -> String): List<BillNote> =
    bills.filter { it.daysToDue <= REMIND_DAYS }.map { b ->
        val title = when {
            b.daysToDue < 0 -> "The ${b.card} bill is overdue"
            b.daysToDue == 0 -> "The ${b.card} bill is due today"
            b.daysToDue == 1 -> "The ${b.card} bill is due tomorrow"
            else -> "The ${b.card} bill is due in ${b.daysToDue} days"
        }
        BillNote(b.accountId, title, "${money(b.amount)} to pay. Open finode to pay it.")
    }
