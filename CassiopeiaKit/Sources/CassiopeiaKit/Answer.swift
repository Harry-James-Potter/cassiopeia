import Foundation

/// An answer from Ask, cut into paragraphs and bullets of plain text, bold text and links to listings ([listing-id]).
public struct AnswerText: Equatable {
    public enum Run: Equatable {
        case text(String)
        case bold(String)
        /// A listing the answer points at, by id.
        case cite(String)
    }

    public enum Block: Equatable {
        case paragraph([Run])
        case bullets([[Run]])
    }

    public var blocks: [Block]

    /// Reads the server's answer. `known` limits citations to listings the answer came with; other [marks] stay text.
    public init(_ text: String, known: Set<String>) {
        var blocks: [Block] = []
        var bullets: [[Run]] = []
        func flush() {
            if !bullets.isEmpty { blocks.append(.bullets(bullets)); bullets = [] }
        }
        for rawLine in Words.tidy(text).components(separatedBy: "\n") {
            let line = rawLine.trimmingCharacters(in: .whitespaces)
            if let body = AnswerText.bulletBody(line) {
                bullets.append(AnswerText.runs(body, known: known))
                continue
            }
            flush()
            if !line.isEmpty { blocks.append(.paragraph(AnswerText.runs(line, known: known))) }
        }
        flush()
        self.blocks = blocks
    }

    /// The listing ids cited, in order, once each.
    public var citations: [String] {
        var seen: [String] = []
        func visit(_ runs: [Run]) {
            for r in runs { if case .cite(let id) = r, !seen.contains(id) { seen.append(id) } }
        }
        for b in blocks {
            switch b {
            case .paragraph(let runs): visit(runs)
            case .bullets(let items): items.forEach(visit)
            }
        }
        return seen
    }

    /// "- text", "• text", "* text" or "1. text" → "text"
    static func bulletBody(_ line: String) -> String? {
        for mark in ["- ", "• ", "* "] where line.hasPrefix(mark) {
            return String(line.dropFirst(mark.count))
        }
        let digits = line.prefix { $0.isNumber }
        if !digits.isEmpty, line.dropFirst(digits.count).hasPrefix(". ") {
            return String(line.dropFirst(digits.count + 2))
        }
        return nil
    }

    /// Splits **bold** and [id] out of a line.
    static func runs(_ line: String, known: Set<String>) -> [Run] {
        var out: [Run] = []
        var plain = ""
        var bold = false
        var i = line.startIndex
        func push() {
            guard !plain.isEmpty else { return }
            out.append(bold ? .bold(plain) : .text(plain))
            plain = ""
        }
        while i < line.endIndex {
            if line[i...].hasPrefix("**") {
                push()
                bold.toggle()
                i = line.index(i, offsetBy: 2)
                continue
            }
            if line[i] == "[", let close = line[i...].firstIndex(of: "]") {
                let id = String(line[line.index(after: i)..<close])
                if known.contains(id) {
                    push()
                    out.append(.cite(id))
                    i = line.index(after: close)
                    continue
                }
            }
            plain.append(line[i])
            i = line.index(after: i)
        }
        push()
        return out
    }
}
