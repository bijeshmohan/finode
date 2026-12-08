import XCTest
@testable import Finode

final class SplitTests: XCTestCase {
    func testWhatIsLeftIsTheTotalLessTheLines() {
        XCTAssertEqual(leftToAllocate("1000", [SplitLine(category: "food", amount: "600"), SplitLine(category: "fuel", amount: "149.50")]), "250.5")
        XCTAssertEqual(leftToAllocate("100.00", [SplitLine(category: "food", amount: "60"), SplitLine(category: "fuel", amount: "40.00")]), "0")
        XCTAssertEqual(leftToAllocate("100", [SplitLine(category: "food", amount: "105")]), "-5")
        XCTAssertEqual(leftToAllocate("100", [SplitLine()]), "100")
    }

    func testASplitIsOneLineOutAndOneLinePerCategory() {
        let d = splitDraft("100", from: "bank", [SplitLine(category: "food", amount: "60"), SplitLine(category: "fuel", amount: "40"), SplitLine()])
        XCTAssertEqual(d, .ready([EntryRow(choice: "bank", side: "credit", amount: "100"),
                                  EntryRow(choice: "food", side: "debit", amount: "60"),
                                  EntryRow(choice: "fuel", side: "debit", amount: "40")]))
    }

    func testASplitMustAllocateAllOfItAndNoMore() {
        XCTAssertEqual(splitDraft("100", from: "bank", [SplitLine(category: "a", amount: "60"), SplitLine(category: "b", amount: "30")]),
                       .missing("Allocate the rest of the amount"))
        XCTAssertEqual(splitDraft("100", from: "bank", [SplitLine(category: "a", amount: "60"), SplitLine(category: "b", amount: "50")]),
                       .missing("The lines add up to more than the amount"))
        XCTAssertEqual(splitDraft("100", from: "bank", [SplitLine(category: "a", amount: "60"), SplitLine(category: nil, amount: "40")]),
                       .missing("Choose a category for each line"))
        XCTAssertEqual(splitDraft("100", from: "bank", [SplitLine(category: "a", amount: "100")]),
                       .missing("Give at least two categories an amount"))
    }
}
