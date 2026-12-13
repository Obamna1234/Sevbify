// swift-tools-version:5.9
// Not the app: the app is built by Xcode from project.yml. This only lets the phone's own rules
// (Logic/, which uses nothing but Foundation and is also compiled into the app) be tested on any computer, without a simulator:
//     swift test --package-path ios
// The iPhone build runs it before building the app.
import PackageDescription

let package = Package(
    name: "SevbifyLogic",
    targets: [
        .target(name: "SevbifyLogic", path: "Logic"),
        .testTarget(name: "SevbifyLogicTests", dependencies: ["SevbifyLogic"], path: "LogicTests"),
    ]
)
