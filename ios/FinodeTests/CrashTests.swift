import XCTest
@testable import Finode

/// What finode tells of a crash, and that it tells nothing until the person says so.
@MainActor
final class CrashTests: XCTestCase {
    private let suite = "crash-tests"
    private var store: UserDefaults!

    override func setUp() async throws {
        store = UserDefaults(suiteName: suite)
        store.removePersistentDomain(forName: suite)
    }

    override func tearDown() async throws { store.removePersistentDomain(forName: suite) }

    private func report(_ error: String = "SIGTRAP") -> CrashReport {
        CrashReport(version: "1.0.0 (1)", system: "iOS 27.1", device: "iPhone17,3", error: error, places: ["Finode@A-1+104"])
    }

    /// backend/finode/observability/requests.py, X-Finode-Client.
    func testTheVersionIsOneTheServersLogTakes() {
        XCTAssertNotNil(appVersion.wholeMatch(of: /[\w.()+-][\w .()+-]{0,59}/), appVersion)
    }

    func testAsksOnceAfterTheFirstCrash() {
        let crashes = CrashReports(store: store)
        XCTAssertFalse(crashes.asks)
        crashes.keep([report()])
        XCTAssertTrue(crashes.asks)
        XCTAssertTrue(CrashReports(store: store).asks, "still unanswered the next time finode opens")
        crashes.choose(false)
        XCTAssertFalse(crashes.asks)
        crashes.keep([report()])
        XCTAssertFalse(crashes.asks)
        XCTAssertTrue(crashes.waiting.isEmpty, "nothing is kept once the answer is no")
    }

    func testSendsOnlyOnceAllowed() async {
        let crashes = CrashReports(store: store)
        var sent: [CrashReport] = []
        crashes.keep([report()])
        await crashes.send { sent.append($0) }
        XCTAssertTrue(sent.isEmpty)
        crashes.choose(true)
        await crashes.send { sent.append($0) }
        XCTAssertEqual(sent, [report()])
        XCTAssertTrue(CrashReports(store: store).waiting.isEmpty)
    }

    func testWaitsForANetworkAndDropsWhatIsRefused() async {
        let crashes = CrashReports(store: store)
        crashes.choose(true)
        crashes.keep([report()])
        await crashes.send { _ in throw ApiError(message: "", offline: true) }
        XCTAssertEqual(crashes.waiting.count, 1)
        await crashes.send { _ in throw ApiError(message: "", status: 503) }
        XCTAssertEqual(crashes.waiting.count, 1)
        await crashes.send { _ in throw ApiError(message: "", status: 429) }
        XCTAssertTrue(crashes.waiting.isEmpty)
    }

    func testReadsTheThreadThatCrashed() {
        let json = """
        {"callStackPerThread": true, "callStacks": [
          {"threadAttributed": false, "callStackRootFrames": [{"binaryName": "other", "offsetIntoBinaryTextSegment": 1}]},
          {"threadAttributed": true, "callStackRootFrames": [
            {"binaryName": "Finode", "binaryUUID": "70B89F27-1634-3580-A695-57CDB41D7743", "address": 7170766264,
             "offsetIntoBinaryTextSegment": 123, "sampleCount": 1,
             "subFrames": [{"binaryName": "UI Kit", "offsetIntoBinaryTextSegment": 45}]}]}]}
        """
        let frames = CrashReport.frames(json: Data(json.utf8))
        XCTAssertEqual(frames.map(\.place), ["Finode@70B89F27-1634-3580-A695-57CDB41D7743+123", "UI_Kit@-+45"])
        let made = CrashReport(version: "1.0.0", build: "12", device: "iPhone17,3", signal: 5, frames: frames)
        XCTAssertEqual(made?.error, "SIGTRAP")
        XCTAssertEqual(made?.version, "1.0.0 (12)")
        XCTAssertNil(CrashReport(version: "1.0.0", build: "12", device: "", signal: 5, frames: []))
    }

    func testALongStackKeepsBothEnds() {
        let frames = (0..<200).map { CrashReport.Frame(binary: "Finode", build: nil, offset: UInt64($0)) }
        let places = CrashReport(version: "1", build: "1", device: "", signal: nil, frames: frames)?.places
        XCTAssertEqual(places?.count, 60)
        XCTAssertEqual(places?.first, "Finode@-+0")
        XCTAssertEqual(places?.last, "Finode@-+199")
    }
}
