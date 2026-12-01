import CassiopeiaKit
import SwiftUI

/// Four tabs (Listings, Watches, You, and Ask apart as on iOS 26), the opening on top at launch, the reject and add sheets,
/// and the toast.
struct RootView: View {
    @Environment(AppModel.self) private var model
    @Environment(\.tokens) private var t
    @Environment(\.scenePhase) private var scenePhase

    var body: some View {
        @Bindable var model = model
        ZStack {
            TabView(selection: $model.tab) {
                Tab("Listings", systemImage: "house", value: AppTab.listings) {
                    ListingsTab()
                }
                Tab("Watches", systemImage: "binoculars", value: AppTab.watches) {
                    WatchesTab()
                }
                Tab("You", systemImage: "person.crop.circle", value: AppTab.you) {
                    YouTab()
                }
                Tab("Ask", systemImage: "sparkle", value: AppTab.ask, role: .search) {
                    AskTab()
                }
            }
            .overlay(alignment: .bottom) {
                if let toast = model.toast {
                    ToastView(toast: toast)
                        .padding(.horizontal, 16)
                        .padding(.bottom, 96)
                        .transition(.move(edge: .bottom).combined(with: .opacity))
                }
            }
            .animation(.spring(response: 0.35, dampingFraction: 0.85), value: model.toast?.id)

            if model.showOpening {
                OpeningView(hold: model.holdOpening) { model.showOpening = false }
                    .transition(.opacity)
                    .zIndex(1)
            }
        }
        .sheet(item: $model.rejecting) { listing in
            RejectSheet(listing: listing)
                .presentationDetents([.medium, .large])
        }
        .sheet(isPresented: $model.adding) {
            AddListingSheet()
                .presentationDetents([.medium])
        }
        .task { await model.start() }
        .onChange(of: model.settings) { _, _ in model.saveSettings() }
        .onChange(of: scenePhase) { _, phase in
            if phase == .background { model.noteVisit() }
        }
    }
}

/// A short message near the bottom, with Undo when it can be undone.
struct ToastView: View {
    let toast: Toast
    @Environment(AppModel.self) private var model
    @Environment(\.tokens) private var t

    var body: some View {
        HStack(spacing: 12) {
            Text(toast.text)
                .font(.subheadline.weight(.semibold))
                .foregroundStyle(.white)
                .lineLimit(2)
            Spacer(minLength: 0)
            if let undo = toast.undo {
                Button("Undo") {
                    model.toast = nil
                    undo()
                }
                .font(.subheadline.weight(.bold))
                .foregroundStyle(t.nightAccentInk)
            }
        }
        .padding(.horizontal, 18)
        .padding(.vertical, 13)
        .background(t.night.opacity(0.95), in: RoundedRectangle(cornerRadius: 22, style: .continuous))
        .shadow(color: .black.opacity(0.2), radius: 16, y: 6)
        .task(id: toast.id) {
            try? await Task.sleep(for: .seconds(4))
            if model.toast?.id == toast.id { model.toast = nil }
        }
    }
}
