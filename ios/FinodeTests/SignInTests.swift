import XCTest
@testable import Finode

/// The server, as a list of answers by path.
private final class Answers: URLProtocol {
    nonisolated(unsafe) static var given: [String: (Int, String)] = [:]
    nonisolated(unsafe) static var asked: [(path: String, body: [String: Any])] = []

    override class func canInit(with request: URLRequest) -> Bool { true }
    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }
    override func stopLoading() {}

    override func startLoading() {
        let path = request.url!.path
        Answers.asked.append((path, Answers.sent(request)))
        let (status, body) = Answers.given[path] ?? (404, "{}")
        client?.urlProtocol(self, didReceive: HTTPURLResponse(url: request.url!, statusCode: status, httpVersion: nil, headerFields: nil)!, cacheStoragePolicy: .notAllowed)
        client?.urlProtocol(self, didLoad: Data(body.utf8))
        client?.urlProtocolDidFinishLoading(self)
    }

    /// URLSession hands a body over as a stream.
    private static func sent(_ request: URLRequest) -> [String: Any] {
        guard let stream = request.httpBodyStream else { return [:] }
        stream.open()
        defer { stream.close() }
        var data = Data(), some = [UInt8](repeating: 0, count: 4096)
        while case let read = stream.read(&some, maxLength: some.count), read > 0 { data.append(contentsOf: some[0..<read]) }
        return (try? JSONSerialization.jsonObject(with: data) as? [String: Any]) ?? [:]
    }
}

/// Signing in with two-step sign-in, and an app too old for the server (2026-12-30).
@MainActor
final class SignInTests: XCTestCase {
    private let changes = Changes()

    private func api() -> Api {
        let network = URLSessionConfiguration.ephemeral
        network.protocolClasses = [Answers.self]
        return Api(base: URL(string: "http://finode.test")!, changes: changes, booksFile: noBooks(), network: network, onSession: { _ in })
    }

    override func setUp() {
        Answers.given = [:]
        Answers.asked = []
    }

    private func refusal(_ work: () async throws -> Void) async -> ApiError? {
        do { try await work() } catch { return error as? ApiError }
        return nil
    }

    func testThePasswordAloneAsksForTheCodeWhichGoesWithWhatTheServerGave() async {
        let api = api()
        Answers.given["/api/auth/token"] = (403, #"{"detail": {"message": "Enter the code.", "code": "code-needed", "pending": "half"}}"#)
        let first = await refusal { _ = try await api.signIn(email: "asha@example.com", password: "secret") }
        XCTAssertEqual(first?.code, "code-needed")

        Answers.given["/api/auth/token/code"] = (400, #"{"detail": {"message": "That code is wrong.", "code": "code-wrong"}}"#)
        let wrong = await refusal { _ = try await api.giveCode("111111") }
        XCTAssertEqual(wrong?.message, "That code is wrong.")
        XCTAssertEqual(Answers.asked.last?.body["pending"] as? String, "half")
        XCTAssertEqual(Answers.asked.last?.body["code"] as? String, "111111")

        // The right one goes on to the books, with a server that takes only newer apps: nothing is signed in.
        Answers.given["/api/auth/token/code"] = (200, #"{"access_token": "a", "refresh_token": "r", "expires_in": 3600}"#)
        Answers.given["/api/sync"] = (426, #"{"detail": {"message": "Update finode to go on syncing.", "code": "app-too-old", "update_url": "https://example.com/finode"}}"#)
        let old = await refusal { _ = try await api.giveCode("123456") }
        XCTAssertEqual(old?.message, "Update finode to go on syncing.")
        let shown = expectation(description: "the screens are told")
        DispatchQueue.main.async { shown.fulfill() }
        await fulfillment(of: [shown])
        XCTAssertEqual(changes.old, OldVersion(update: URL(string: "https://example.com/finode")))
    }

    func testACodeWithNoSignInWaitingStartsOver() async {
        let api = api()
        let refused = await refusal { _ = try await api.giveCode("123456") }
        XCTAssertEqual(refused?.code, "session-ended")
        XCTAssertTrue(Answers.asked.isEmpty)
    }

    func testOnlyDigitsAreTakenAndNoMoreThanFit() {
        XCTAssertEqual(CodeField.digits("123 456"), "123456")
        XCTAssertEqual(CodeField.digits("12a34567"), "123456")
        XCTAssertEqual(CodeField.digits("١٢٣"), "")
    }

    func testABackupIsPutAsideOrNothingGoesOn() throws {
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        XCTAssertThrowsError(try putAside(Data("books".utf8), as: "a.json", in: folder)) {
            XCTAssertTrue($0.localizedDescription.hasPrefix("finode couldn’t save the backup on this phone, so nothing was changed."))
        }
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        try putAside(Data("books".utf8), as: "a.json", in: folder)
        XCTAssertEqual(try Data(contentsOf: folder.appendingPathComponent("a.json")), Data("books".utf8))
    }

    func testTheSyncLineSaysWhatWaitsAndWhatNeedsThePerson() {
        func line(waiting: Int = 0, stuck: Int = 0, online: Bool = true) -> String {
            syncLine(synced: true, own: false, email: "asha@example.com", waiting: waiting, stuck: stuck, online: online)
        }
        XCTAssertEqual(line(), "Up to date. Signed in as asha@example.com.")
        XCTAssertEqual(line(online: false), "Up to date when you were last online. Signed in as asha@example.com.")
        XCTAssertEqual([line(waiting: 1), line(waiting: 2)].map { $0.prefix { $0 != "." } }, ["1 change waits to sync", "2 changes wait to sync"])
        XCTAssertEqual([line(waiting: 2, stuck: 1), line(stuck: 2)].map { $0.prefix { $0 != "." } }, ["1 change needs you", "2 changes need you"])
    }

    func testTheSyncLineSaysToUpdate() {
        XCTAssertEqual(syncLine(synced: true, own: false, email: nil, waiting: 2, stuck: 0, online: true, old: true), "Update finode to go on syncing.")
    }
}
