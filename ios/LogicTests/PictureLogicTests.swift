import XCTest
@testable import SevbifyLogic

/// Picture links may only lead to the open internet (see PictureLogic). Android: NetGuardTest.kt; PC: tests/test_settle_link.py.
final class PictureLogicTests: XCTestCase {
    func testOrdinaryPictureLinksAreAskedFor() {
        for s in ["https://i.scdn.co/image/abc", "https://is1-ssl.mzstatic.com/image/thumb/a.jpg", "https://megaphone.imgix.net/p/c.png?w=600",
                  "https://e-cdns-images.dzcdn.net/images/cover/1/500x500.jpg", "https://CDN.Example.co.uk/a.jpg", "https://a-b.example.com:8443/x.jpg", "https://my_bucket.s3.amazonaws.com/c.jpg", "https://xn--mnchen-3ya.example/c.jpg"] {
            XCTAssertTrue(PictureLogic.isOutsideLink(URL(string: s)!), s)
        }
    }

    func testALinkToADeviceAtHomeIsNot() {
        for s in ["https://192.168.1.1/a.jpg", "https://10.0.0.2/a.jpg", "https://127.0.0.1/a.jpg", "https://[::1]/a.jpg", "https://[fe80::1]/a.jpg",
                  "https://localhost/a.jpg", "https://router/a.jpg", "https://printer.local/a.jpg", "https://nas.lan/a.jpg", "https://fritz.box/a.jpg",
                  "https://my.home.arpa/a.jpg", "https://2130706433/a.jpg", "https://0x7f.0.0.1/a.jpg", "https://127.1/a.jpg", "https://1.2.3.4/a.jpg",
                  "https://169.254.169.254/latest", "https://example.com./a.jpg", "https://a.internal/a.jpg"] {
            if let u = URL(string: s) { XCTAssertFalse(PictureLogic.isOutsideLink(u), s) }
        }
    }

    func testOnlyHttpsAndNoSignInPart() {
        XCTAssertFalse(PictureLogic.isOutsideLink(URL(string: "http://example.com/a.jpg")!))
        XCTAssertFalse(PictureLogic.isOutsideLink(URL(string: "ftp://example.com/a.jpg")!))
        XCTAssertFalse(PictureLogic.isOutsideLink(URL(string: "file:///etc/hosts")!))
        XCTAssertFalse(PictureLogic.isOutsideLink(URL(string: "https://user:pw@example.com/a.jpg")!))
        XCTAssertFalse(PictureLogic.isOutsideLink(URL(string: "https://example.com@192.168.1.1/a.jpg")!))
    }
}
