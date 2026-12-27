package app.finode.ui.envelopes

import androidx.compose.runtime.Composable
import app.finode.data.api.Api
import app.finode.data.api.CategoryUpdate
import app.finode.data.api.EnvelopeInfo
import app.finode.data.api.NewEnvelope
import app.finode.ui.components.ActionSheet
import app.finode.ui.components.Done
import app.finode.ui.components.NameIconFields
import app.finode.ui.components.SheetData

/** An envelope's form (2026-12-19: envelopes are apart from categories): a name and a
 * note, with no icon and no colour (2026-12-23). Opened without an id it adds one. */
@Composable
fun EnvelopeFormSheet(api: Api, onDismiss: () -> Unit, done: Done, envelopeId: String? = null, startName: String = "") {
    ActionSheet(if (envelopeId != null) "Edit envelope" else "New envelope", onDismiss) {
        SheetData("envelope-form-$envelopeId", load = { envelopeId?.let { api.envelopeInfo(it) } ?: EnvelopeInfo() }) { info: EnvelopeInfo ->
            NameIconFields(
                info.name.ifEmpty { startName }, info.details ?: "", startIcon = null, startTint = null, iconFixed = true, tints = emptyList(),
                button = if (envelopeId != null) "Save changes" else "Add envelope",
            ) { name, note, _, _ ->
                if (envelopeId != null) {
                    api.updateEnvelope(envelopeId, CategoryUpdate(name.takeIf { it != info.name }, note.takeIf { it != (info.details ?: "") }))
                    onDismiss()
                    done("Envelope saved")
                } else {
                    api.newEnvelope(NewEnvelope(name, details = note.ifEmpty { null }))
                    onDismiss()
                    done("Envelope added")
                }
            }
        }
    }
}
