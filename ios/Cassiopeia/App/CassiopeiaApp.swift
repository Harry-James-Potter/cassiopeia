import SwiftUI

@main
struct CassiopeiaApp: App {
    @State private var model = AppModel()

    var body: some Scene {
        WindowGroup {
            RootView()
                .environment(model)
                .environment(\.tokens, model.tokens)
                .tint(model.tokens.tint)
                .preferredColorScheme(model.settings.appearance.scheme)
        }
    }
}
