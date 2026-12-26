package app.finode.ui.settings

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.provider.OpenableColumns
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.IconButton
import androidx.compose.material3.ListItemDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.RadioButton
import androidx.compose.material3.SegmentedListItem
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.core.content.FileProvider
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LifecycleEventEffect
import app.finode.BuildConfig
import app.finode.data.api.Api
import app.finode.data.api.ApiError
import app.finode.data.api.ProfileRead
import app.finode.data.api.ProfileUpdate
import app.finode.ui.components.ActionButtons
import app.finode.ui.components.ActionSheet
import app.finode.ui.components.Appearance
import app.finode.ui.components.Books
import app.finode.ui.components.Done
import app.finode.ui.components.GroupButton
import app.finode.ui.components.IconTile
import app.finode.ui.components.Loaded
import app.finode.ui.components.LocalTokens
import app.finode.ui.components.Look
import app.finode.ui.components.Open
import app.finode.ui.components.Page
import app.finode.ui.components.PieceColumn
import app.finode.ui.components.SaveButton
import app.finode.ui.components.SectionHeading
import app.finode.ui.components.SheetData
import app.finode.ui.components.pieceColors
import app.finode.ui.components.pieceShapes
import app.finode.ui.components.rememberSaving
import app.finode.ui.entry.FilledField
import java.io.File
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/** The four account types by their stored keys, as the person sees them. */
val TYPE_LABELS = mapOf(
    "assets.cash" to "Cash",
    "liabilities.cards" to "Credit",
    "assets.investment" to "Reserve",
    "liabilities.loan" to "Loan",
)

private enum class SettingSheet { NAME, CURRENCY, LOOK, ORDER }

/** A file chosen to import or restore, with what the server says it would do. */
private data class Incoming(val restore: Boolean, val name: String, val bytes: ByteArray, val summary: List<String>, val errors: List<String>)

/**
 * Settings, as on the web: the person (name), preferences (currency, look, order of account types),
 * tags, the app lock, your data (export, backup, import, restore), and what stays on the web (AI assistants, erase,
 * delete my account), which opens in the browser.
 */
@Composable
fun SettingsScreen(
    api: Api,
    books: Books,
    email: String?,
    modifier: Modifier,
    open: Open,
    onBack: () -> Unit,
    onProfileChanged: () -> Unit,
    done: Done,
    onSignOut: () -> Unit,
) {
    val t = LocalTokens.current
    val context = LocalContext.current
    var reread by remember { mutableIntStateOf(0) }
    var sheet by remember { mutableStateOf<SettingSheet?>(null) }
    var incoming by remember { mutableStateOf<Incoming?>(null) }
    var restoring by remember { mutableStateOf(false) }
    val saving = rememberSaving()
    val scope = rememberCoroutineScope()

    fun changed(message: String) {
        reread++
        onProfileChanged()
        done(message)
    }

    fun share(path: String, query: Map<String, String?>, mime: String) = saving.run {
        val (name, bytes) = api.download(path, query)
        shareFile(context, name, bytes, mime)
    }

    val picker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri == null) return@rememberLauncherForActivityResult
        val restore = restoring
        scope.launch {
            try {
                val (name, bytes) = withContext(Dispatchers.IO) { readFile(context, uri) }
                incoming = if (restore) {
                    val s = api.restoreFile(name, bytes, dryRun = true)
                    Incoming(true, name, bytes, restoreLines(s), s.errors)
                } else {
                    val s = api.importFile(name, bytes, dryRun = true)
                    Incoming(false, name, bytes, importLines(s), s.errors)
                }
            } catch (e: ApiError) {
                saving.problem = e.message
            }
        }
    }

    fun web(path: String, row: String? = null) =
        context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(api.web(path, row))))

    // Back from the page where the account can be deleted: if it was, nothing of it stays on the phone.
    var deleting by rememberSaveable { mutableStateOf(false) }
    LifecycleEventEffect(Lifecycle.Event.ON_RESUME) {
        if (deleting) {
            deleting = false
            scope.launch { api.leaveIfDeleted() }
        }
    }

    Loaded(reread, load = { api.profile() }, modifier = modifier) { p: ProfileRead ->
        Page(modifier, "Settings", onBack = onBack) {
            Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState())) {
                Group {
                    val name = listOfNotNull(p.firstName, p.lastName).joinToString(" ")
                    SettingRow("user", "Name", name.ifEmpty { "Add" }, first = true, last = false) { sheet = SettingSheet.NAME }
                    SettingRow("link", "Signed in as", email ?: "", first = false, last = true)
                }
                GroupHeading("Preferences")
                Group {
                    SettingRow("tag", "Currency", p.currency ?: "", first = true, last = false) { sheet = SettingSheet.CURRENCY }
                    SettingRow("gear", "Appearance", Look.appearance.label, first = false, last = false) { sheet = SettingSheet.LOOK }
                    SettingRow("accounts", "Order of account types", "", first = false, last = true) { sheet = SettingSheet.ORDER }
                }
                Group(Modifier.padding(top = 12.dp)) {
                    SettingRow("user", "People", "", first = true, last = true) { open("people") }
                }
                LockSetting()
                BillReminderSetting()
                CrashReportSetting()
                GroupHeading("Your data")
                Group {
                    SettingRow("copy", "Export as CSV", "", first = true, last = false) {
                        share("/api/export", mapOf("format" to "csv"), "text/csv")
                    }
                    SettingRow("copy", "Export as a ledger file", "", first = false, last = false) {
                        share("/api/export", mapOf("format" to "ledger"), "text/plain")
                    }
                    SettingRow("key", "Back up everything", "", first = false, last = false) {
                        share("/api/backup", emptyMap(), "application/json")
                    }
                    SettingRow("plus", "Import a file", "", first = false, last = false) {
                        restoring = false
                        picker.launch(arrayOf("*/*"))
                    }
                    SettingRow("repeat", "Restore a backup", "", first = false, last = true) {
                        restoring = true
                        picker.launch(arrayOf("application/json", "*/*"))
                    }
                }
                Text(
                    "Import and restore need empty books. Sharing a file sends it where you choose.",
                    color = t.muted,
                    style = MaterialTheme.typography.bodyMedium,
                    modifier = Modifier.padding(horizontal = 16.dp, vertical = 6.dp),
                )
                saving.problem?.let { Text(it, color = t.danger, modifier = Modifier.padding(horizontal = 16.dp)) }
                GroupHeading("On the web")
                Group {
                    SettingRow("robot", "AI assistants", "", first = true, last = false) { web("/profile/assistants") }
                    SettingRow("trash", "Delete your account", "", first = false, last = true) {
                        deleting = true
                        web("/profile/data", "delete-account")
                    }
                }
                Text(
                    "These open finode in your browser, where you are asked to sign in. You can also erase your books there and keep " +
                        "your account.",
                    color = t.muted,
                    style = MaterialTheme.typography.bodyMedium,
                    modifier = Modifier.padding(horizontal = 16.dp, vertical = 6.dp),
                )
                GroupHeading("About")
                Group {
                    SettingRow("info", "Help", "", first = true, last = false) { web("/help") }
                    SettingRow("user", "Privacy policy", "", first = false, last = false) { web("/privacy") }
                    SettingRow("check", "Version", "${BuildConfig.VERSION_NAME} (${BuildConfig.VERSION_CODE})", first = false, last = true)
                }
                Box(Modifier.padding(16.dp)) { ActionButtons(listOf(GroupButton("Sign out", onClick = onSignOut))) }
                Spacer(Modifier.height(24.dp))
            }
        }

        when (sheet) {
            SettingSheet.NAME -> NameSheet(api, p, { sheet = null }) { changed("Name saved") }
            SettingSheet.CURRENCY -> CurrencySheet(api, p, { sheet = null }) { changed("Currency changed") }
            SettingSheet.LOOK -> AppearanceSheet { sheet = null }
            SettingSheet.ORDER -> TypeOrderSheet(api, p, { sheet = null }) { changed("Order saved") }
            null -> {}
        }
    }

    incoming?.let { file -> IncomingSheet(api, file, { incoming = null }) { message -> incoming = null; changed(message) } }
}

@Composable
private fun Group(modifier: Modifier = Modifier, content: @Composable () -> Unit) {
    Column(modifier.padding(horizontal = 16.dp), verticalArrangement = Arrangement.spacedBy(ListItemDefaults.SegmentedGap)) { content() }
}

@Composable
private fun GroupHeading(text: String) {
    SectionHeading(text, Modifier.padding(horizontal = 16.dp))
}

@Composable
private fun NameSheet(api: Api, p: ProfileRead, onDismiss: () -> Unit, saved: () -> Unit) {
    var first by remember { mutableStateOf(p.firstName ?: "") }
    var last by remember { mutableStateOf(p.lastName ?: "") }
    val saving = rememberSaving()
    ActionSheet("Your name", onDismiss) {
        FilledField(first, { first = it.take(40) }, label = { Text("First name") }, singleLine = true, modifier = Modifier.fillMaxWidth())
        FilledField(last, { last = it.take(40) }, label = { Text("Last name") }, singleLine = true, modifier = Modifier.fillMaxWidth())
        SaveButton("Save", saving) {
            saving.run {
                api.updateProfile(ProfileUpdate(firstName = first.trim(), lastName = last.trim()))
                onDismiss()
                saved()
            }
        }
    }
}

@Composable
private fun CurrencySheet(api: Api, p: ProfileRead, onDismiss: () -> Unit, saved: () -> Unit) {
    val t = LocalTokens.current
    val saving = rememberSaving()
    ActionSheet("Currency", onDismiss) {
        Text("Changing it relabels every amount; nothing is converted.", color = t.muted, style = MaterialTheme.typography.bodyMedium)
        saving.problem?.let { Text(it, color = t.danger) }
        SheetData("currencies", load = { api.currencies() }) { list ->
            PieceColumn(list) { c ->
                ChoiceRow("${c.code} · ${c.name}", selected = c.code == p.currency) {
                    if (c.code != p.currency) {
                        saving.run {
                            api.updateProfile(ProfileUpdate(currency = c.code))
                            onDismiss()
                            saved()
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun AppearanceSheet(onDismiss: () -> Unit) {
    val context = LocalContext.current
    ActionSheet("Appearance", onDismiss) {
        PieceColumn(Appearance.entries) { a ->
            ChoiceRow(if (a == Appearance.AUTO) "Automatic (as the phone)" else a.label, selected = Look.appearance == a) {
                Look.set(context, a)
                onDismiss()
            }
        }
    }
}

/** The four types with move-up and move-down buttons; each move is saved at once, as on the web. */
@Composable
private fun TypeOrderSheet(api: Api, p: ProfileRead, onDismiss: () -> Unit, saved: () -> Unit) {
    val t = LocalTokens.current
    var order by remember { mutableStateOf(p.accountTypeOrder.ifEmpty { TYPE_LABELS.keys.toList() }) }
    val saving = rememberSaving()
    fun move(from: Int, to: Int) {
        val next = order.toMutableList().apply { add(to, removeAt(from)) }
        saving.run {
            api.updateProfile(ProfileUpdate(accountTypeOrder = next))
            order = next
            saved()
        }
    }
    ActionSheet("Order of account types", onDismiss) {
        Text("Accounts and the pickers list the types in this order.", color = t.muted, style = MaterialTheme.typography.bodyMedium)
        order.forEachIndexed { i, key ->
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                IconTile(key)
                Text(TYPE_LABELS[key] ?: key, color = t.text, style = MaterialTheme.typography.bodyLarge, modifier = Modifier.weight(1f).padding(start = 12.dp))
                IconButton(enabled = i > 0 && !saving.busy, onClick = { move(i, i - 1) }) { Text("↑", style = MaterialTheme.typography.titleLarge) }
                IconButton(enabled = i < order.size - 1 && !saving.busy, onClick = { move(i, i + 1) }) { Text("↓", style = MaterialTheme.typography.titleLarge) }
            }
        }
        saving.problem?.let { Text(it, color = t.danger) }
    }
}

/** What an import or a restore would do, then the go-ahead; errors mean nothing can be saved. */
@Composable
private fun IncomingSheet(api: Api, file: Incoming, onDismiss: () -> Unit, saved: (String) -> Unit) {
    val t = LocalTokens.current
    val saving = rememberSaving()
    ActionSheet(if (file.restore) "Restore ${file.name}" else "Import ${file.name}", onDismiss) {
        if (file.errors.isNotEmpty()) {
            Text("This file can't be ${if (file.restore) "restored" else "imported"}:", color = t.text)
            file.errors.forEach { Text("• $it", color = t.danger, style = MaterialTheme.typography.bodyMedium) }
        } else {
            file.summary.forEach { Text(it, color = t.text, style = MaterialTheme.typography.bodyLarge) }
            SaveButton(if (file.restore) "Restore" else "Import", saving) {
                saving.run {
                    if (file.restore) {
                        val s = api.restoreFile(file.name, file.bytes, dryRun = false)
                        if (s.errors.isNotEmpty()) throw ApiError(s.errors.first())
                        saved("Restored ${s.transactions} entries")
                    } else {
                        val s = api.importFile(file.name, file.bytes, dryRun = false)
                        if (s.errors.isNotEmpty()) throw ApiError(s.errors.first())
                        saved("Imported ${s.transactions} entries")
                    }
                }
            }
        }
    }
}

/** One of a few choices, as Material's list draws them: a radio button in a [Piece]. */
@Composable
private fun ChoiceRow(label: String, selected: Boolean, onClick: () -> Unit) {
    SegmentedListItem(
        selected = selected,
        onClick = onClick,
        shapes = pieceShapes(),
        colors = pieceColors(),
        leadingContent = { RadioButton(selected = selected, onClick = null) },
    ) { Text(label) }
}

private fun importLines(s: app.finode.data.api.ImportSummary): List<String> = buildList {
    add("${s.transactions} entries" + if (s.dateFrom != null && s.dateTo != null) ", ${s.dateFrom} to ${s.dateTo}" else "")
    if (s.newAccounts.isNotEmpty()) add("New accounts: ${s.newAccounts.joinToString(", ")}")
    if (s.newCategories.isNotEmpty()) add("New categories: ${s.newCategories.joinToString(", ")}")
    s.warnings.forEach { add(it) }
}

private fun restoreLines(s: app.finode.data.api.RestoreSummary): List<String> = listOfNotNull(
    "${s.accounts} accounts, ${s.categories} categories, ${s.contacts} people",
    "${s.transactions} entries, ${s.tags} tags" + (s.dateFrom?.let { ", from $it" } ?: ""),
    if (s.recurringLeftOut > 0) "${s.recurringLeftOut} recurring left out: finode no longer keeps them" else null,
)

private fun readFile(context: Context, uri: Uri): Pair<String, ByteArray> {
    val resolver = context.contentResolver
    val name = resolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { c ->
        if (c.moveToFirst()) c.getString(0) else null
    } ?: "file"
    val bytes = resolver.openInputStream(uri)?.use { it.readBytes() } ?: throw ApiError("Can't read that file.")
    return name to bytes
}

/** Writes a downloaded file to the app's cache and offers it to the share sheet (Files, Drive, mail…). */
private fun shareFile(context: Context, name: String, bytes: ByteArray, mime: String) {
    val dir = File(context.cacheDir, "exports").apply { mkdirs() }
    val file = File(dir, name).apply { writeBytes(bytes) }
    val uri = FileProvider.getUriForFile(context, "${context.packageName}.files", file)
    val send = Intent(Intent.ACTION_SEND).apply {
        type = mime
        putExtra(Intent.EXTRA_STREAM, uri)
        addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
    }
    context.startActivity(Intent.createChooser(send, name))
}
