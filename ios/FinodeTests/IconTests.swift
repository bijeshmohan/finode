import SwiftUI
import XCTest
@testable import Finode

final class IconTests: XCTestCase {
    func testEveryCategoryIconDrawsInsideItsBox() throws {
        let url = try XCTUnwrap(Bundle.main.url(forResource: "category-icons", withExtension: "json"), "the icon set is bundled")
        let json = try XCTUnwrap(JSONSerialization.jsonObject(with: Data(contentsOf: url)) as? [String: Any])
        let paths = try XCTUnwrap(json["paths"] as? [String: String])
        XCTAssertFalse(paths.isEmpty)
        for name in paths.keys {
            let box = IconBook.path(name).boundingRect
            XCTAssertFalse(box.isEmpty, "\(name) draws nothing")
            XCTAssertTrue(CGRect(x: -1, y: -1, width: 26, height: 26).contains(box), "\(name) spills out: \(box)")
        }
    }

    func testAnArcIsDrawnThroughItsEnds() {
        // A half circle of radius 5 from (2, 12) to (12, 12), sweeping over the top.
        let box = PathData.parse("M2 12a5 5 0 0 1 10 0").boundingRect
        XCTAssertEqual(box.minX, 2, accuracy: 0.01)
        XCTAssertEqual(box.maxX, 12, accuracy: 0.01)
        XCTAssertEqual(box.minY, 7, accuracy: 0.05)
    }

    func testAnArcsFlagsMayStandCloseTogetherAndAnUnknownLetterIsPassedOver() {
        let close = PathData.parse("M2 12a5 5 0 0110 0").boundingRect, apart = PathData.parse("M2 12a5 5 0 0 1 10 0").boundingRect
        XCTAssertEqual(close, apart)
        XCTAssertEqual(PathData.parse("M2 2B5 5L10 10").boundingRect, CGRect(x: 2, y: 2, width: 8, height: 8))
    }

    func testAnAccountTypeHasItsIcon() {
        XCTAssertFalse(IconBook.path("assets.cash").boundingRect.isEmpty)
    }

    func testEachKindHasItsColouredMarkInTheMenu() {
        for kind in Kind.allCases {
            XCTAssertNotNil(UIImage(systemName: kind.symbol + ".circle.fill"), "\(kind) has no round symbol")
            for scheme in [ColorScheme.light, .dark] {
                let mark = kind.menuMark(scheme)
                XCTAssertFalse(mark.isSymbolImage, "The menu would paint \(kind) in the text's colour")
                XCTAssertEqual(mark.renderingMode, .alwaysOriginal, "The menu would paint \(kind) in the text's colour")
            }
        }
    }
}
