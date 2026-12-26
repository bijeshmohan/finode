package app.finode.ui.accounts

import androidx.compose.foundation.layout.size
import androidx.compose.material3.Icon
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import app.finode.R
import app.finode.ui.components.FinIcon
import app.finode.ui.components.LocalTokens

/** The budget's colour and the rest's (the owner's choice, 2026-12-14): the blue tile ink for Cash and Credit, the slate
 * (grey) one for Reserve and Loan. */
@Composable
fun budgetColour(inBudget: Boolean): Color {
    val t = LocalTokens.current
    return t.tints[if (inBudget) "blue" else "slate"]?.second ?: t.muted
}

/** An account type's Material Symbol (res/drawable/ic_type_*), bare, in the budget's colour or the rest's. The server
 * names the type by its icon in the shared set (category-icons.json `types`); here each becomes the platform's own. */
@Composable
fun TypeIcon(icon: String, inBudget: Boolean, size: Dp = 22.dp, tint: Color = budgetColour(inBudget)) {
    val drawable = when (icon) {
        "banknote" -> R.drawable.ic_type_cash
        "credit-card" -> R.drawable.ic_type_credit
        "trending-up" -> R.drawable.ic_type_reserve
        "landmark" -> R.drawable.ic_type_loan
        else -> null
    }
    if (drawable == null) {
        FinIcon(icon, size = size, tint = tint)
    } else {
        Icon(painterResource(drawable), contentDescription = null, tint = tint, modifier = Modifier.size(size))
    }
}
