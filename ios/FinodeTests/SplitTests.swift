import XCTest
@testable import Finode

final class SplitTests: XCTestCase {
    func testWhatIsLeftIsTheTotalLessTheLines() {
        XCTAssertEqual(leftToAllocate("1000", [SplitLine(category: "food", amount: "600"), SplitLine(category: "fuel", amount: "149.50")]), "250.5")
        XCTAssertEqual(leftToAllocate("100.00", [SplitLine(category: "food", amount: "60"), SplitLine(category: "fuel", amount: "40.00")]), "0")
        XCTAssertEqual(leftToAllocate("100", [SplitLine(category: "food", amount: "105")]), "-5")
        XCTAssertEqual(leftToAllocate("100", [SplitLine()]), "100")
    }
}
