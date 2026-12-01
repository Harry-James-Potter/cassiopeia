import unittest
from email.message import EmailMessage

from cassiopeia.sources.email_alerts import Mailbox, candidates_from_message
from cassiopeia.sources.portals import find_listing_urls, match_listing

ALERT_HTML = """<html><head><style>td{color:red}</style></head><body><table>
<tr><td><a href="https://click.mail-tracker.example/c/abc123"><img src="https://img.example/1.jpg" alt=""></a></td></tr>
<tr><td><a href="https://www.leboncoin.fr/ad/ventes_immobilieres/3123456789?utm_source=alerte&amp;utm_medium=email">Maison 6 pièces 160 m²</a><br>389&nbsp;000&nbsp;€<br>Vertou 44120</td></tr>
<tr><td><a href="https://www.seloger.com/annonces/achat/maison/nantes-44/beaujoire/234567890.htm?cmp=alert">Maison - 7 pièces - 180 m²</a><br>495 000 €<br>Nantes (44300)<br>Grand sous-sol complet de 100 m² avec atelier.</td></tr>
<tr><td><a href="https://www.leboncoin.fr/compte/alertes">Gérer mes alertes</a> · <a href="https://click.mail-tracker.example/u/zzz">Se désinscrire</a></td></tr>
</table></body></html>"""


def alert_email(html=ALERT_HTML):
    msg = EmailMessage()
    msg["From"] = "leboncoin <noreply@leboncoin.fr>"
    msg["Subject"] = "2 nouvelles annonces"
    msg["Date"] = "Sun, 29 Nov 2026 20:00:00 +0100"
    msg.set_content("Version texte")
    msg.add_alternative(html, subtype="html")
    return msg


class Portals(unittest.TestCase):
    def test_known_listing_urls(self):
        self.assertEqual(match_listing("https://www.leboncoin.fr/ad/ventes_immobilieres/3136080704?x=1"),
                         ("leboncoin", "https://www.leboncoin.fr/ad/ventes_immobilieres/3136080704", "3136080704"))
        self.assertEqual(match_listing("https://www.leboncoin.fr/ventes_immobilieres/2453786102.htm")[2], "2453786102")
        self.assertEqual(match_listing("https://www.pap.fr/annonces/maison-vertou-44120-r432100123")[2], "432100123")
        bienici = match_listing("https://www.bienici.com/annonce/vente/nantes/maison/6pieces/ag440414-123456789?q=1")
        self.assertEqual(bienici[2], "ag440414-123456789")

    def test_non_listing_links(self):
        self.assertIsNone(match_listing("https://www.leboncoin.fr/recherche?category=9"))
        self.assertIsNone(match_listing("https://www.leboncoin.fr/compte/alertes"))
        self.assertIsNone(match_listing("https://example.com/annonce/123456"))

    def test_escaped_urls_in_a_redirect_page(self):
        body = '<script>window.location="https:\\/\\/www.seloger.com\\/annonces\\/achat\\/maison\\/x\\/123456789.htm"</script>'
        self.assertEqual(find_listing_urls(body)[0][0], "seloger")


class AlertEmails(unittest.TestCase):
    def test_cards_become_candidates(self):
        resolved = []

        def resolve(url):
            resolved.append(url)
            if url.endswith("/c/abc123"):
                return "https://www.leboncoin.fr/ad/ventes_immobilieres/3123456789", ""
            return url, ""

        cands = candidates_from_message(alert_email(), resolve=resolve)
        self.assertEqual([(c.source, c.source_id) for c in cands],
                         [("leboncoin", "3123456789"), ("seloger", "234567890")])
        lbc, slg = cands
        self.assertEqual(lbc.title, "Maison 6 pièces 160 m²")
        self.assertIn("389 000 €", lbc.snippet)
        self.assertIn("Vertou 44120", lbc.snippet)
        self.assertNotIn("495", lbc.snippet)
        self.assertIn("sous-sol complet de 100 m²", slg.snippet)
        self.assertNotIn("désinscrire", slg.snippet)
        self.assertEqual(resolved, ["https://click.mail-tracker.example/c/abc123"])  # unsubscribe link left alone
        self.assertTrue(lbc.received_at.startswith("2026-11-29T19:00"))

    def test_plain_text_alert(self):
        msg = EmailMessage()
        msg.set_content("Nouvelle annonce : Longère avec grange 420 000 €\n"
                        "https://www.pap.fr/annonces/maison-clisson-44190-r432100999\n")
        cands = candidates_from_message(msg)
        self.assertEqual(len(cands), 1)
        self.assertEqual(cands[0].source, "pap")


class FakeIMAP:
    def __init__(self, messages, uidvalidity=7):
        self.messages, self.uidvalidity, self.searches = messages, uidvalidity, []

    def __call__(self, host, port):
        return self

    def login(self, user, password):
        return "OK", [b""]

    def select(self, folder, readonly=False):
        return "OK", [str(len(self.messages)).encode()]

    def response(self, code):
        return code, [str(self.uidvalidity).encode()]

    def uid(self, command, *args):
        if command == "SEARCH":
            self.searches.append(args)
            return "OK", [" ".join(str(u) for u in sorted(self.messages)).encode()]
        uid = int(args[0])
        return "OK", [(b"1 (UID %d BODY[] {100}" % uid, self.messages[uid]), b")"]

    def logout(self):
        return "BYE", [b""]


class MailboxState(unittest.TestCase):
    def test_only_new_messages_after_commit(self):
        import tempfile
        from pathlib import Path

        raw = alert_email().as_bytes()
        imap = FakeIMAP({11: raw, 12: raw})
        with tempfile.TemporaryDirectory() as tmp:
            box = Mailbox("imap.example", "me", "pw", state_path=Path(tmp) / "state.json", imap_factory=imap)
            self.assertEqual([uid for uid, _ in box.fetch_new()], [11, 12])
            self.assertEqual(imap.searches[0][1], "SINCE")
            box.commit()
            self.assertEqual(box.fetch_new(), [])        # the server still lists 11 and 12, both skipped
            self.assertEqual(imap.searches[1][1], "UID 13:*")


if __name__ == "__main__":
    unittest.main()
