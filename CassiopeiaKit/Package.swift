// swift-tools-version: 5.9
// CassiopeiaKit: what the Cassiopeia iPhone app knows without its screens: listings and watches as the server sends them,
// scores, words, the server's API, the sky's geometry and the demo data. It builds and tests on macOS, iOS and Linux.
import PackageDescription

let package = Package(
    name: "CassiopeiaKit",
    platforms: [.iOS(.v17), .macOS(.v14)],
    products: [
        .library(name: "CassiopeiaKit", targets: ["CassiopeiaKit"])
    ],
    targets: [
        .target(name: "CassiopeiaKit", resources: [.process("Resources")]),
        .testTarget(name: "CassiopeiaKitTests", dependencies: ["CassiopeiaKit"])
    ]
)
