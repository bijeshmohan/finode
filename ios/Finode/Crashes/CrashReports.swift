import MetricKit
import UIKit

/// What finode tells its server after it crashed: which part of the code failed, the app's version and the phone's
/// model. Never what was entered, nor whose phone it is.
struct CrashReport: Codable, Equatable {
    var app = "ios"
    let version: String
    let system: String
    let device: String?
    let error: String
    let places: [String]
}

/// Crash reports, made from what iOS itself says of a crash (MetricKit): no library, and nothing is sent until the
/// person allows it. Off by default; after the first crash finode asks once, and the answer sets the switch in Settings.
/// Until then, and while there is no network, a report waits on this phone.
@MainActor
final class CrashReports: ObservableObject {
    static let shared = CrashReports()
    static let key = "crashReports"
    static let askedKey = "crashReportsAsked"
    private static let waitingKey = "crashReportsWaiting"
    private static let most = 3

    @Published private(set) var waiting: [CrashReport]
    private let store: UserDefaults
    private var watcher: AnyObject?

    init(store: UserDefaults = .standard) {
        self.store = store
        waiting = store.data(forKey: Self.waitingKey).flatMap { try? JSONDecoder().decode([CrashReport].self, from: $0) } ?? []
    }

    var on: Bool { store.bool(forKey: Self.key) }
    /// Whether to ask now: finode crashed, and the person has never said yes or no.
    var asks: Bool { !waiting.isEmpty && !on && !store.bool(forKey: Self.askedKey) }

    /// Listens for what iOS says of the last run, from the app's start.
    func watch() {
        guard watcher == nil else { return }
        if #available(iOS 27, *) {
            watcher = CrashListener { report in CrashReports.shared.keep([report]) }
        } else {
            // no test can run this: the tests run on a newer iOS
            watcher = OldCrashListener { reports in CrashReports.shared.keep(reports) }
        }
    }

    func keep(_ reports: [CrashReport]) {
        guard !reports.isEmpty, on || !store.bool(forKey: Self.askedKey) else { return }
        set(Array((waiting + reports).suffix(Self.most)))
    }

    /// The person's answer, to the question or with the switch: they are not asked again.
    func choose(_ yes: Bool) {
        objectWillChange.send()
        store.set(yes, forKey: Self.key)
        store.set(true, forKey: Self.askedKey)
        if !yes { set([]) }
    }

    /// Sends what waits, if the person allows it. Without a network it goes on waiting; what the server refuses is dropped.
    func send(_ deliver: (CrashReport) async throws -> Void) async {
        while on, let report = waiting.first {
            do {
                try await deliver(report)
            } catch let error as ApiError where !error.offline && (400..<500).contains(error.status) && error.status != 401 {
            } catch {
                return
            }
            // The person may have turned it off meanwhile, which empties the list.
            if waiting.first == report { set(Array(waiting.dropFirst())) }
        }
    }

    private func set(_ reports: [CrashReport]) {
        waiting = reports
        store.set(try? JSONEncoder().encode(reports), forKey: Self.waitingKey)
    }
}

extension CrashReport {
    /// One frame of a stack: a program's name, its build's id, and how far into it. The Mac that built finode turns it
    /// into a line of code (ios/README.md, "Reading a crash report").
    struct Frame {
        let binary: String?
        let build: String?
        let offset: UInt64
        var place: String { "\(plain(binary ?? "-", allowing: ".-"))@\(build ?? "-")+\(offset)" }
    }

    private static let signals = [4: "SIGILL", 5: "SIGTRAP", 6: "SIGABRT", 8: "SIGFPE", 9: "SIGKILL", 10: "SIGBUS", 11: "SIGSEGV"]
    private static let most = 60

    /// Nil when iOS gave no stack. The reason in words is left out on purpose: it can repeat what was entered.
    @MainActor
    init?(version: String, build: String, device: String, signal: Int?, frames: [Frame]) {
        guard !frames.isEmpty else { return nil }
        // The two ends of a long stack say the most: where it failed, and what it was doing.
        let kept = frames.count <= Self.most ? frames : Array(frames.prefix(Self.most / 2) + frames.suffix(Self.most / 2))
        self.init(
            version: String(plain("\(version) (\(build))", allowing: " .()-").prefix(60)),
            system: "iOS \(UIDevice.current.systemVersion)",
            device: device.isEmpty ? nil : String(plain(device, allowing: " .,-").prefix(60)),
            error: signal.map { Self.signals[$0] ?? "signal\($0)" } ?? "crash",
            places: kept.map { String($0.place.prefix(200)) })
    }

    /// The frames of the thread that crashed, from `MXCallStackTree`'s JSON (iOS 26).
    static func frames(json: Data) -> [Frame] {
        struct Tree: Decodable { let callStacks: [Stack] }
        struct Stack: Decodable {
            let threadAttributed: Bool?
            let callStackRootFrames: [Node]
        }
        struct Node: Decodable {
            let binaryName: String?
            let binaryUUID: String?
            let offsetIntoBinaryTextSegment: UInt64?
            let subFrames: [Node]?
        }
        guard let stacks = try? JSONDecoder().decode(Tree.self, from: json).callStacks else { return [] }
        let stack = stacks.first { $0.threadAttributed == true } ?? stacks.first
        var found: [Frame] = []
        var next = stack?.callStackRootFrames.first
        while let node = next {
            found.append(Frame(binary: node.binaryName, build: node.binaryUUID, offset: node.offsetIntoBinaryTextSegment ?? 0))
            next = node.subFrames?.first
        }
        return found
    }
}

/// Letters, digits and what is named; anything else becomes "_".
private func plain(_ text: String, allowing: String) -> String {
    String(text.map { ($0.isASCII && ($0.isLetter || $0.isNumber)) || $0 == "_" || allowing.contains($0) ? $0 : "_" })
}

/// iOS 27 and later.
@available(iOS 27, *)
private final class CrashListener {
    private let manager = MetricManager()
    private var task: Task<Void, Never>?

    init(_ found: @escaping @MainActor (CrashReport) -> Void) {
        let manager = manager
        task = Task { @MainActor in
            // no test can run this: only iOS tells of a crash, a day later and to an app it installed
            for await report in manager.diagnosticReports {
                guard case let .crash(crash) = report.result else { continue }
                let about = report.environment
                let tree = crash.callStackTree
                let thread = tree.callStackThreads.first { $0.threadAttributed == true } ?? tree.callStackThreads.first
                var frames: [CrashReport.Frame] = []
                var next = thread?.rootFrames.first
                while let frame = next {
                    frames.append(.init(
                        binary: frame.binaryName(from: tree), build: frame.binaryUUID?.uuidString,
                        offset: frame.offsetIntoBinaryTextSegment ?? 0))
                    next = frame.subFrames.first
                }
                let made = CrashReport(
                    version: "\(about.applicationVersion)", build: "\(about.applicationBuildVersion)",
                    device: "\(about.deviceType)", signal: crash.signal, frames: frames)
                if let made { found(made) }
            }
        }
    }

    deinit { task?.cancel() } // no test can run this: it listens for as long as finode runs
}

/// iOS 26, which has only the older part of MetricKit. To delete once finode asks for iOS 27.
// no test can run this: the tests run on a newer iOS
private final class OldCrashListener: NSObject, MXMetricManagerSubscriber {
    private let found: @MainActor ([CrashReport]) -> Void

    init(_ found: @escaping @MainActor ([CrashReport]) -> Void) {
        self.found = found
        super.init()
        MXMetricManager.shared.add(self)
    }

    func didReceive(_ payloads: [MXDiagnosticPayload]) {
        let crashes = payloads.flatMap { $0.crashDiagnostics ?? [] }.map {
            (version: $0.applicationVersion, build: $0.metaData.applicationBuildVersion, device: $0.metaData.deviceType,
             signal: $0.signal?.intValue, frames: CrashReport.frames(json: $0.callStackTree.jsonRepresentation()))
        }
        let found = found
        Task { @MainActor in
            found(crashes.compactMap {
                CrashReport(version: $0.version, build: $0.build, device: $0.device, signal: $0.signal, frames: $0.frames)
            })
        }
    }
}
