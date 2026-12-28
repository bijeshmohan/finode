import Foundation

/// A change made on this phone, from the moment it is made until the copy of the books has come back with it. `key` names
/// it to the server, which makes it once however often it is sent.
struct Waiting: Codable, Equatable, Identifiable {
    var key: String
    var action: Action
    /// When it was made, and the day that was.
    var made: Date
    var today: String
    /// The server has it, as of this revision. It stays on the pages until the copy has come that far.
    var saved: Int?
    /// The server would not make it: the person decides.
    var stuck: Stuck?
    var id: String { key }
}

extension Waiting {
    private static let oldActions = ["add", "change", "archive", "restore", "remove"].map { ("\($0)_person", "\($0)_contact") }

    /// A change as it was written down on this phone, in today's words: until 2026-12-27 a contact was called a person.
    /// What waited when the app was updated would otherwise be unreadable, and so lost.
    static func read(_ body: Data) throws -> Waiting {
        if let one = try? Api.decoder.decode(Waiting.self, from: body) { return one }
        guard var waiting = try JSONSerialization.jsonObject(with: body) as? [String: Any], var action = waiting["action"] as? [String: Any]
        else { return try Api.decoder.decode(Waiting.self, from: body) }
        if let what = action["do"] as? String, let now = oldActions.first(where: { $0.0 == what })?.1 { action["do"] = now }
        for (old, now) in [("person", "contact"), ("person_id", "contact_id")] {
            if let value = action.removeValue(forKey: old) { action[now] = value }
        }
        if var form = action["form"] as? [String: Any], var share = form["share"] as? [String: Any] {
            if let who = share.removeValue(forKey: "people") { share["contacts"] = who }
            form["share"] = share
            action["form"] = form
        }
        waiting["action"] = action
        return try Api.decoder.decode(Waiting.self, from: JSONSerialization.data(withJSONObject: waiting))
    }
}

struct Stuck: Codable, Equatable {
    /// Refused: the rules say no. Clash: the entry was changed somewhere else meanwhile. Gone: what it changes was deleted
    /// (or merged into another) there.
    enum Why: String, Codable { case refused, clash, gone }
    var why: Why
    var reason: String?
}

/// One change, as `POST /api/sync` takes it, and what became of it.
struct SyncSend: Codable, Equatable {
    let epoch: String
    let key: String
    let action: Action
}

struct SyncSent: Codable, Equatable {
    let status: String
    var revision: Int?
    var reason: String?
    /// Where the books stood just before it was made: from there to `revision` is this change and nothing else.
    var before: Int?
}

extension Array where Element == Waiting {
    /// What the pages show: everything but what is stuck, what was done after it to the same thing, and what names
    /// something that is not there because of it (spending from an account that could not be added).
    var live: [Waiting] {
        var held: Set<String> = []
        var missing: Set<String> = []
        return filter {
            let action = $0.action
            if $0.stuck != nil || action.names.contains(where: missing.contains) { held.insert(action.id) }
            if action.adds, held.contains(action.id) { missing.insert(action.id) }
            return !held.contains(action.id)
        }
    }

    /// What is to be sent, oldest first.
    var unsent: [Waiting] { live.filter { $0.saved == nil } }
    var stuck: [Waiting] { filter { $0.stuck != nil } }

    /// The server's answer to one of them.
    func answered(_ key: String, _ answer: SyncSent) -> [Waiting] {
        guard let sent = first(where: { $0.key == key }) else { return self }
        if answer.status == "done" {
            let revision = answer.revision ?? 0
            return map { one in
                var next = one
                if one.key == key {
                    next.saved = revision
                } else if one.action.id == sent.action.id, one.saved == nil, let based = one.action.basedOn {
                    // What was done next to the same entry was done to what this one made of it.
                    next.action = one.action.based(on: Swift.max(based, revision))
                } else if one.saved == nil, let based = one.action.basedOn, let before = answer.before, before <= based, based < revision {
                    // One change may touch many entries (an envelope merged, a tag renamed): that is no clash either.
                    next.action = one.action.based(on: revision)
                }
                return next
            }
        }
        guard let why = Stuck.Why(rawValue: answer.status) else { return self }
        return map { one in
            var next = one
            if one.key == key { next.stuck = Stuck(why: why, reason: answer.reason) }
            return next
        }
    }

    /// What still waits once the copy has come to `mark`. When the books `startedAnew` (erased, or put back from a
    /// backup), the revisions a change was based on mean nothing any more, so the person decides on what they did to an
    /// entry; `entries` are those there now.
    func after(_ mark: Mark, startedAnew entries: Set<String>? = nil) -> [Waiting] {
        guard let entries else { return filter { one in one.saved.map { $0 > mark.revision } ?? true } }
        return compactMap { one in
            if one.saved != nil { return nil }
            if one.stuck != nil || one.action.basedOn == nil { return one }
            let recordedHere = contains { other in
                if case .record(let id, _) = other.action { return id == one.action.id && other.saved == nil }
                return false
            }
            var next = one
            if entries.contains(one.action.id) {
                next.stuck = Stuck(why: .clash)
            } else if !recordedHere {
                // An entry recorded on this phone and changed before it was sent is still to come; any other is gone.
                if case .delete = one.action { return nil }
                next.stuck = Stuck(why: .gone)
            }
            return next
        }
    }

    /// Without what is stuck on an entry (an account, an envelope…), and what was done after it to the same one. What only
    /// names it is sent then: the server says why it cannot be, and the person decides on each.
    func without(_ id: String) -> [Waiting] {
        let live = Set(live.map(\.key))
        return filter { $0.action.id != id || live.contains($0.key) }
    }

    /// The person wants theirs after all: it is sent again, now knowing what the server has.
    func again(_ key: String, revision: Int) -> [Waiting] {
        map { one in
            guard one.key == key, let stuck = one.stuck else { return one }
            var next = one
            next.stuck = nil
            if stuck.why == .clash { next.action = one.action.based(on: revision) }
            if stuck.why == .gone, case .change(let id, _, let form) = one.action { next.action = .record(id: id, form: form) }
            return next
        }
    }
}

extension Rows {
    /// The books with what is waiting made on top. One the books no longer allow (an account closed on the web since)
    /// shows nothing until the server has said why.
    func with(_ waiting: [Waiting]) -> Rows {
        waiting.live.reduce(self) { rows, one in (try? rows.with(one.action, now: one.made, today: one.today)) ?? rows }
    }
}
