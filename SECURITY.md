# Security

Lumen handles API keys and sign-ins for AI services, so it's built to keep them safe:

- Keys and sign-ins are stored only on your computer, in a private owner-only file (encrypted for your account on Windows). They're never written to Anki's add-on settings, synced, or included in a package.
- A key is sent only to the service it belongs to, over HTTPS.
- Keys can be pasted only in Lumen's own windows (Profile, your assistant's window, or the welcome tour, which uses a one-time code), never through a card or deck's HTML.
- Connect AI apps is off until you turn it on. It listens only on your own computer (127.0.0.1), needs a private key (it's in the message you give an AI app, and **Make New Key** replaces it), refuses web pages, and stops when you close your profile. Nothing is installed in any app. The key is stored like your other keys, and the page shows it only when you press **Show Key**.
- In the main window, where a shared deck's cards run their own scripts, a change your study assistant proposes goes ahead only after your own click on its **Do it** button or your own typed "yes", and the ⌘K bar's rows only run right after your own click or Enter. Lumen checks for real input from your mouse or keyboard, which a page's script can't fake, so a card's script can't confirm a change for you.
- The Phone remote and Party mode listen only on your private home or school network, never the internet, and only while you have them on (the remote) or the Party window open (a party). Phones pair by QR code or a one-time code; Phone remote requests are signed, and party players get a token of their own. A player you remove can't rejoin that party from the same device or network address, even from a new tab or under a new name (with *Ask before letting people in* on, you decide). Neither has analytics.
- Updates are installed only after you press **Update**, and only if the download is a genuine Lumen package, newer than yours, from this repository's releases (and matches its published SHA-256).

## Reporting a problem

If you find a security issue, please don't open a public issue. Use **Security → Report a vulnerability** on this repository (GitHub's private reporting), and include what you found and how to reproduce it.
