package app.finode.ui.components

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import app.finode.ui.entry.FilledField

/** A name, a note unless [startDetails] is null, and one of finode's icons and a colour unless [iconFixed]: the form
 * of a category, which has no note, and of an envelope, which has only that. [save] gets the trimmed name and note, the icon and the colour. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
internal fun NameIconFields(
    startName: String,
    startDetails: String?,
    startIcon: String?,
    startTint: String?,
    iconFixed: Boolean,
    tints: List<String>,
    button: String,
    save: suspend (String, String, String?, String?) -> Unit,
) {
    val t = LocalTokens.current
    var name by rememberSaveable { mutableStateOf(startName) }
    var details by rememberSaveable { mutableStateOf(startDetails ?: "") }
    var icon by rememberSaveable { mutableStateOf(startIcon) }
    var tint by rememberSaveable { mutableStateOf(startTint) }
    val saving = rememberSaving()
    FilledField(name, { name = it }, label = { Text("Name") }, singleLine = true, modifier = Modifier.fillMaxWidth())
    if (startDetails != null) FilledField(details, { details = it }, label = { Text("Note") }, modifier = Modifier.fillMaxWidth())
    SaveButton(button, saving) {
        when {
            name.isBlank() -> saving.problem = "Give it a name"
            icon == null && !iconFixed -> saving.problem = "Choose an icon"
            else -> saving.run { save(name.trim(), details.trim(), icon, tint) }
        }
    }
    if (iconFixed) return
    // The colour (2026-12-13, the owner's choice): the chosen icon in each tint, after Automatic (the icon's own).
    Text("Colour", color = t.muted, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.padding(top = 4.dp))
    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        (listOf<String?>(null) + tints).forEach { each ->
            val on = each == tint
            Box(
                Modifier
                    .size(48.dp)
                    .clip(CircleShape)
                    .border(2.dp, if (on) t.text else Color.Transparent, CircleShape)
                    .clickable(onClickLabel = each?.replaceFirstChar { it.uppercase() } ?: "Automatic") { tint = each },
                contentAlignment = Alignment.Center,
            ) {
                IconTile(icon ?: "tag", size = 38.dp, tint = each)
                if (each == null) {
                    Text(
                        "Auto",
                        color = t.muted,
                        style = MaterialTheme.typography.labelSmall,
                        fontWeight = FontWeight.SemiBold,
                        modifier = Modifier.align(Alignment.BottomCenter).clip(CircleShape).background(t.surface).padding(horizontal = 3.dp),
                    )
                }
            }
        }
    }
    IconBook.groups.forEach { (group, icons) ->
        Text(group, color = t.muted, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.padding(top = 4.dp))
        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            icons.forEach { each ->
                val on = each == icon
                Box(
                    Modifier
                        .size(48.dp)
                        .clip(RoundedCornerShape(if (on) 24.dp else 14.dp))
                        .background(if (on) t.text else t.container)
                        .border(1.dp, if (on) t.text else t.container, RoundedCornerShape(if (on) 24.dp else 14.dp))
                        .clickable(onClickLabel = each) { icon = each },
                    contentAlignment = Alignment.Center,
                ) { FinIcon(each, size = 22.dp, tint = if (on) t.onInk else t.text) }
            }
        }
    }
}
