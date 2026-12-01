import CassiopeiaKit
import SwiftUI

/// You: where the listings come from (the demo or your server), the appearance and colours, and about the app.
struct YouTab: View {
    @Environment(AppModel.self) private var model
    @Environment(\.tokens) private var t
    @State private var address = ""
    @State private var code = ""
    @State private var connecting = false
    @State private var result: String? = nil

    var body: some View {
        @Bindable var model = model
        NavigationStack {
            Form {
                Section {
                    Picker("Listings from", selection: Binding(get: { model.settings.source }, set: { s in
                        if s == .demo { model.useDemo() } else { model.settings.source = .server }
                    })) {
                        Text("The demo").tag(AppSettings.Source.demo)
                        Text("Your server").tag(AppSettings.Source.server)
                    }
                    .pickerStyle(.segmented)
                    if model.settings.source == .server {
                        TextField("Address, like 192.168.1.20:8080", text: $address)
                            .keyboardType(.URL)
                            .textInputAutocapitalization(.never)
                            .autocorrectionDisabled()
                        SecureField("Access code", text: $code)
                        Button {
                            connecting = true
                            result = nil
                            Task {
                                let failure = await model.connect(address: address, code: code)
                                result = failure ?? "Connected. Your listings are here."
                                connecting = false
                            }
                        } label: {
                            HStack {
                                Text("Connect")
                                if connecting { Spacer(); ProgressView() }
                            }
                        }
                        .disabled(connecting || address.isEmpty)
                        if let result {
                            Text(result).font(.footnote).foregroundStyle(result.hasPrefix("Connected") ? t.good : t.bad)
                        }
                    }
                } header: {
                    Text("Listings")
                } footer: {
                    Text(model.settings.source == .demo
                         ? "Sample listings around Nantes, so you can try everything. Your server watches the portals for you; its access code is shown by: docker compose logs web."
                         : "The address of your Cassiopeia server and its access code (shown by: docker compose logs web). On your home network, or https on the internet.")
                }

                Section("Appearance") {
                    Picker("Appearance", selection: $model.settings.appearance) {
                        ForEach(Appearance.allCases) { a in
                            Text(a.title).tag(a)
                        }
                    }
                    .pickerStyle(.segmented)
                    .labelsHidden()
                }

                Section {
                    HStack(spacing: 0) {
                        ForEach(Palette.allCases) { p in
                            Button {
                                model.settings.palette = p
                            } label: {
                                VStack(spacing: 8) {
                                    PaletteSwatch(palette: p, selected: model.settings.palette == p)
                                    Text(p.title)
                                        .font(.subheadline.weight(.semibold))
                                        .foregroundStyle(model.settings.palette == p ? t.ink : t.ink2)
                                }
                                .frame(maxWidth: .infinity)
                            }
                            .buttonStyle(.plain)
                            .accessibilityAddTraits(model.settings.palette == p ? [.isButton, .isSelected] : .isButton)
                        }
                    }
                    .padding(.vertical, 6)
                } header: {
                    Text("Colours")
                } footer: {
                    Text(model.settings.palette.note)
                }

                if model.isDemo {
                    Section {
                        Button("Reset the demo") { model.resetDemo() }
                    }
                }

                Section {
                    Button("Play the opening again") {
                        model.showOpening = true
                    }
                }

                Section {
                    VStack(spacing: 10) {
                        ZStack {
                            NightBackground(seed: "about")
                            BrandMark(width: 64)
                        }
                        .frame(width: 112, height: 80)
                        .clipShape(RoundedRectangle(cornerRadius: 20, style: .continuous))
                        Wordmark(size: 14).foregroundStyle(t.ink)
                        Text("Version \(version)").font(.footnote).foregroundStyle(t.ink3)
                        Text("Named after Cassiopeia, the W in the northern sky. Seen from France it never sets: like the app's watch on the market, it is there every night of the year.")
                            .font(.footnote)
                            .foregroundStyle(t.ink2)
                            .multilineTextAlignment(.center)
                    }
                    .frame(maxWidth: .infinity)
                    .listRowBackground(Color.clear)
                }
            }
            .navigationTitle("You")
            .onAppear {
                address = model.settings.serverAddress
                code = model.accessCode
            }
        }
    }

    private var version: String {
        let v = Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "1.0"
        let b = Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") as? String ?? "1"
        return "\(v) (\(b))"
    }
}

/// A colour signature's swatch: its night with three stars in its accent.
struct PaletteSwatch: View {
    let palette: Palette
    let selected: Bool
    @Environment(\.tokens) private var t

    var body: some View {
        let c = palette.swatch
        Canvas { ctx, size in
            let s = size.width / 52
            ctx.fill(Path(ellipseIn: CGRect(origin: .zero, size: size)), with: .color(c.night))
            let pts = [CGPoint(x: 13, y: 32), CGPoint(x: 24, y: 22), CGPoint(x: 33, y: 27), CGPoint(x: 40, y: 17)].map {
                CGPoint(x: $0.x * s, y: $0.y * s)
            }
            var line = Path()
            line.addLines(pts)
            ctx.stroke(line, with: .color(c.accent.opacity(0.55)), lineWidth: 1.2)
            for (i, p) in pts.enumerated() {
                let r: CGFloat = (i == 3 ? 3.2 : 2.6) * s
                let dot = Path(ellipseIn: CGRect(x: p.x - r, y: p.y - r, width: 2 * r, height: 2 * r))
                if i == 2 {
                    ctx.fill(dot, with: .color(c.night))
                    ctx.stroke(dot, with: .color(.white.opacity(0.8)), lineWidth: 1.2)
                } else {
                    ctx.fill(dot, with: .color(c.accent))
                }
            }
        }
        .frame(width: 52, height: 52)
        .overlay(Circle().strokeBorder(selected ? t.ink : .clear, lineWidth: 2).padding(-4))
        .padding(4)
        .accessibilityLabel(palette.title)
    }
}
