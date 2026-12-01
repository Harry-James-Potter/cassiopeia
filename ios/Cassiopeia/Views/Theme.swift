import SwiftUI
import UIKit

/// The colours of one signature, each adapting to Light and Dark. The accent only ever means something: a requirement
/// met, a new or fresh listing. `tint` is for controls that are on. The night is the sky at the top.
struct Tokens {
    let paper: Color
    let card: Color
    let ink: Color
    let ink2: Color
    let ink3: Color
    let nightTop: Color
    let night: Color
    let nightAccent: Color
    let nightAccentInk: Color
    let nightRed: Color
    let accent: Color
    let accentInk: Color
    let onAccent: Color
    let bad: Color
    let good: Color
    let tint: Color
}

/// Three colour signatures (You › Colours). Verdigris is the default.
enum Palette: String, CaseIterable, Identifiable, Codable {
    case verdigris, sapphire, amber

    var id: String { rawValue }
    var title: String { rawValue.capitalized }

    var note: String {
        switch self {
        case .verdigris: return "Petrol night and the patina of Paris roofs and brass telescopes."
        case .sapphire: return "One blue, like a star atlas."
        case .amber: return "The first look: navy and amber."
        }
    }

    /// The two colours of its swatch.
    var swatch: (night: Color, accent: Color) {
        switch self {
        case .verdigris: return (Color(hex: 0x0D2A2F), Color(hex: 0x5FC9B5))
        case .sapphire: return (Color(hex: 0x142E6B), Color(hex: 0x9DBDFF))
        case .amber: return (Color(hex: 0x0E1A33), Color(hex: 0xE3A21A))
        }
    }

    var tokens: Tokens {
        switch self {
        case .verdigris:
            return Tokens(paper: Color(light: 0xEFF3F2, dark: 0x061214), card: Color(light: 0xFFFFFF, dark: 0x0E2023),
                          ink: Color(light: 0x0F2A2F, dark: 0xE3EEEC), ink2: Color(light: 0x4B6367, dark: 0x9FB4B1),
                          ink3: Color(light: 0x8C9EA1, dark: 0x5E7673), nightTop: Color(light: 0x113339, dark: 0x0A2226),
                          night: Color(light: 0x0D2A2F, dark: 0x051517), nightAccent: Color(hex: 0x5FC9B5),
                          nightAccentInk: Color(hex: 0x86DCCB), nightRed: Color(hex: 0xFF9183),
                          accent: Color(light: 0x23917F, dark: 0x4FC2AD), accentInk: Color(light: 0x136A5C, dark: 0x7DD7C6),
                          onAccent: Color(light: 0xFFFFFF, dark: 0x062520), bad: Color(light: 0xC0463A, dark: 0xFF8A7C),
                          good: Color(light: 0x136A5C, dark: 0x7DD7C6), tint: Color(light: 0x2D6A8C, dark: 0x7DB6D6))
        case .sapphire:
            return Tokens(paper: Color(light: 0xF0F3FA, dark: 0x060B19), card: Color(light: 0xFFFFFF, dark: 0x0F182F),
                          ink: Color(light: 0x0F1C3D, dark: 0xE8EDF9), ink2: Color(light: 0x4A5778, dark: 0xA2AECB),
                          ink3: Color(light: 0x8D97B0, dark: 0x5F6B8B), nightTop: Color(light: 0x183680, dark: 0x0D1F4D),
                          night: Color(light: 0x142E6B, dark: 0x081536), nightAccent: Color(hex: 0x9DBDFF),
                          nightAccentInk: Color(hex: 0xBCD2FF), nightRed: Color(hex: 0xFF9A90),
                          accent: Color(light: 0x2659D1, dark: 0x7FA5FF), accentInk: Color(light: 0x1D47AE, dark: 0xA3BFFF),
                          onAccent: Color(light: 0xFFFFFF, dark: 0x0A1736), bad: Color(light: 0xC8392E, dark: 0xFF8A80),
                          good: Color(light: 0x1C7655, dark: 0x62CC9F), tint: Color(light: 0x2659D1, dark: 0x7FA5FF))
        case .amber:
            return Tokens(paper: Color(light: 0xF1F3F8, dark: 0x060A17), card: Color(light: 0xFFFFFF, dark: 0x111A2F),
                          ink: Color(light: 0x13213F, dark: 0xE9EEF8), ink2: Color(light: 0x56658A, dark: 0xA3B0C9),
                          ink3: Color(light: 0x98A3B8, dark: 0x5E6B88), nightTop: Color(light: 0x101D3B, dark: 0x101D3B),
                          night: Color(light: 0x0E1A33, dark: 0x050A18), nightAccent: Color(hex: 0xE3A21A),
                          nightAccentInk: Color(hex: 0xF2C668), nightRed: Color(hex: 0xFF8A80),
                          accent: Color(hex: 0xE3A21A), accentInk: Color(light: 0x885800, dark: 0xF3C76C),
                          onAccent: Color(hex: 0x13213F), bad: Color(light: 0xD2302B, dark: 0xFF6B5F),
                          good: Color(light: 0x1C7655, dark: 0x62CC9F), tint: Color(light: 0x2F6FDE, dark: 0x6E9BFF))
        }
    }
}

private struct TokensKey: EnvironmentKey {
    static let defaultValue: Tokens = Palette.verdigris.tokens
}

extension EnvironmentValues {
    var tokens: Tokens {
        get { self[TokensKey.self] }
        set { self[TokensKey.self] = newValue }
    }
}

/// Light, Dark or Automatic (You › Appearance).
enum Appearance: String, CaseIterable, Identifiable, Codable {
    case automatic, light, dark

    var id: String { rawValue }
    var title: String { rawValue.capitalized }

    var scheme: ColorScheme? {
        switch self {
        case .light: return .light
        case .dark: return .dark
        case .automatic: return nil
        }
    }
}

extension Color {
    init(hex: UInt32) {
        self.init(.sRGB, red: Double((hex >> 16) & 0xFF) / 255, green: Double((hex >> 8) & 0xFF) / 255,
                  blue: Double(hex & 0xFF) / 255, opacity: 1)
    }

    init(light: UInt32, dark: UInt32) {
        self.init(uiColor: UIColor { $0.userInterfaceStyle == .dark ? UIColor(hex: dark) : UIColor(hex: light) })
    }

    /// "#AFCBE6" (the demo photos' colours).
    init?(css: String) {
        let t = css.trimmingCharacters(in: CharacterSet(charactersIn: "# "))
        guard t.count == 6, let v = UInt32(t, radix: 16) else { return nil }
        self.init(hex: v)
    }
}

extension UIColor {
    convenience init(hex: UInt32) {
        self.init(red: CGFloat((hex >> 16) & 0xFF) / 255, green: CGFloat((hex >> 8) & 0xFF) / 255,
                  blue: CGFloat(hex & 0xFF) / 255, alpha: 1)
    }
}

extension View {
    /// Liquid Glass in a capsule on iOS 26, a material before.
    @ViewBuilder func glassCapsule() -> some View {
        #if compiler(>=6.2)
        if #available(iOS 26.0, *) {
            self.glassEffect(.regular.interactive(), in: Capsule())
        } else {
            self.background(.regularMaterial, in: Capsule())
        }
        #else
        self.background(.regularMaterial, in: Capsule())
        #endif
    }

    /// Liquid Glass in a circle on iOS 26, a material before.
    @ViewBuilder func glassCircle() -> some View {
        #if compiler(>=6.2)
        if #available(iOS 26.0, *) {
            self.glassEffect(.regular.interactive(), in: Circle())
        } else {
            self.background(.regularMaterial, in: Circle())
        }
        #else
        self.background(.regularMaterial, in: Circle())
        #endif
    }

    /// A card on the page.
    func card(_ t: Tokens, radius: CGFloat = 20) -> some View {
        background(t.card, in: RoundedRectangle(cornerRadius: radius, style: .continuous))
    }
}

/// The main action: a capsule filled with ink (light on dark in Dark).
struct PrimaryButtonStyle: ButtonStyle {
    let t: Tokens
    @Environment(\.isEnabled) private var isEnabled

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.headline)
            .foregroundStyle(t.card)
            .frame(maxWidth: .infinity, minHeight: 50)
            .padding(.horizontal, 16)
            .background(t.ink.opacity(isEnabled ? (configuration.isPressed ? 0.8 : 1) : 0.35), in: Capsule())
            .contentShape(Capsule())
    }
}

/// A round control of glass, for the action bar.
struct GlassCircleButtonStyle: ButtonStyle {
    var tint: Color

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.system(size: 19, weight: .semibold))
            .foregroundStyle(tint)
            .frame(width: 50, height: 50)
            .glassCircle()
            .opacity(configuration.isPressed ? 0.7 : 1)
            .contentShape(Circle())
    }
}

/// The CASSIOPEIA wordmark: capitals spaced 0.38 em, as in the opening.
struct Wordmark: View {
    var size: CGFloat = 15

    var body: some View {
        Text("CASSIOPEIA")
            .font(.system(size: size, weight: .semibold))
            .tracking(size * 0.38)
            .padding(.leading, size * 0.38)
            .accessibilityLabel("Cassiopeia")
    }
}

/// A section's heading on a listing's page.
struct SectionTitle: View {
    let text: String
    @Environment(\.tokens) private var t

    var body: some View {
        Text(text)
            .font(.title3.weight(.bold))
            .foregroundStyle(t.ink)
            .frame(maxWidth: .infinity, alignment: .leading)
            .accessibilityAddTraits(.isHeader)
    }
}
