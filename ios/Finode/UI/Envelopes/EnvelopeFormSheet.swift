import SwiftUI

/// An envelope's form (2026-12-19: envelopes are apart from categories): a name and
/// a note, with no icon and no colour (2026-12-23). Opened without an id it adds one.
struct EnvelopeFormSheet: View {
    let api: Api
    var envelopeId: String? = nil
    var startName = ""
    let done: () -> Void

    var body: some View {
        ActionSheet {
            Loaded(key: "envelope-form-\(envelopeId ?? "")", fresh: true, load: {
                if let envelopeId { return try await api.envelopeInfo(envelopeId) }
                return EnvelopeInfo(id: "", name: startName, details: nil)
            }) { (info: EnvelopeInfo) in
                NameIconForm(
                    title: envelopeId != nil ? "Edit envelope" : "New envelope",
                    button: envelopeId != nil ? "Save changes" : "Add envelope",
                    name: info.name, details: info.details ?? "", icon: nil, tint: nil,
                    iconFixed: true,
                    save: { name, note, _, _, _ in
                        if let envelopeId {
                            try await api.updateEnvelope(envelopeId, CategoryUpdate(name: name == info.name ? nil : name, details: note == (info.details ?? "") ? nil : note))
                        } else {
                            try await api.newEnvelope(NewEnvelope(name: name, details: note.isEmpty ? nil : note))
                        }
                    },
                    done: done)
            }
        }
    }
}
