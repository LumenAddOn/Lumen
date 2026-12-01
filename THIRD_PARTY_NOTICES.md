# Third-party notices

Lumen's own code, styles, icons, artwork and documentation are released under the [MIT License](LICENSE). The one exception is the Misty pines photo, which is under the Unsplash License (see [Images](#images)).
Lumen bundles **no third-party code**. It does ship one third-party word list (see [Word list](#word-list)).

## Used at runtime, not included

Lumen runs inside Anki and uses what Anki already ships. None of these are copied into Lumen.

| Component | License | How Lumen uses it |
|---|---|---|
| [Anki](https://github.com/ankitects/anki) (`aqt`, `anki`) | AGPL-3.0-or-later | The application Lumen extends, through its add-on API |
| [PyQt6 / Qt](https://www.riverbankcomputing.com/software/pyqt/) | GPL-3.0 / LGPL-3.0 (as shipped with Anki) | Windows and web views, through Anki |
| [Requests](https://github.com/psf/requests) | Apache-2.0 | HTTPS calls to the AI service you choose, through Anki's bundled copy |

The MIT License is compatible with these licenses: Lumen's files stay MIT, and Anki running with Lumen is covered by Anki's own AGPL license.

## Word list

- **Clozle's English word list** (`web/data/words.txt`) is built from [SCOWL](http://wordlist.aspell.net/) (Spell Checker Oriented Word Lists) by Kevin Atkinson and contributors, levels 10 to 70 of its English, American, British and Canadian lists, trimmed to lowercase words of 4 to 9 letters. SCOWL is under a permissive licence that allows use, copying, changes and sale as long as its copyright and permission notice ship with the lists. The full notice is in `web/data/SCOWL-COPYRIGHT.txt`, next to the list. The word list itself is not under the MIT License.
- The lists were taken from the [wordlist-english](https://github.com/jacksonrayhamilton/wordlist-english) package (version 1.2.1) by Jackson Ray Hamilton (MIT License), which packages SCOWL's lists. Only its word data was used, none of its code. The package states its MIT License in its `package.json` and ships no separate license file, so the standard MIT text with its author's name is given below.

  > MIT License
  >
  > Copyright (c) Jackson Ray Hamilton
  >
  > Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:
  >
  > The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.
  >
  > THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

## Images

- **Misty pines** background (`web/bg/pines.jpg`, `docs/assets/pines.jpg`, `site/public/assets/pines.jpg`): photo by Kyle Glenn on [Unsplash](https://unsplash.com/photos/green-leafed-pine-trees-SrASYZZpyjw), used under the [Unsplash License](https://unsplash.com/license). The license allows free use, including commercial use and changes, with no permission needed. It does not allow selling the photo unaltered on its own or using it to build a competing photo service. Lumen does neither, so the photo can ship alongside Lumen's MIT-licensed code. The photo itself is not under the MIT License. Lumen credits it in the app too: in Customize → Appearance and in the welcome tour, wherever the theme is chosen.
- **Screenshots** in `docs/assets/` show Lumen running in Anki and are part of this project.

## Ideas and inspiration

- *Postpone* (now the Postpone tab of the Schedule window) was inspired by Arthur Milchior's "Postpone card's review" add-on for Anki. Lumen's version is an independent implementation and shares no code with it.
- *Remote* (clickers, controllers and other remotes) took ideas from these, and shares no code with any of them:
  - [Contanki](https://github.com/roxgib/anki-contanki) by roxgib (AGPL-3.0): game controllers through the browser Gamepad API in Anki's window, and an on-screen list of what each button does.
  - [Review Hotmouse](https://github.com/BlueGreenMagick/Review-Hotmouse) by BlueGreenMagick (Yoonchae Lee) (MIT License): answering with mouse buttons and the wheel, with a pause so one scroll answers one card.
  - *AnJoy* by Glutanimate (license not verified): an early controller add-on and its "test your controller first" idea.
  - Glutanimate's Anki remote for the *Unified Remote* app (license not verified): phones and remotes sending Anki's own keys.
  - [AnkiJoy](https://github.com/FooSoft/ankijoy) by Alex Yatskov (FooSoft) (GPL-3.0 or later): an early gamepad plugin.
  - AnkiMobile's and AnkiDroid's controller and key settings, and community guides such as emleddin's 8BitDo key tables, for what remotes send.
- *Phone remote* took ideas from these, and shares no code with any of them:
  - [Ankimote](https://github.com/TheDabblingDuck/ankimote) by TheDabblingDuck (MIT License), with forks by akavi1 and Shige: a phone remote in the browser over the same Wi-Fi with a QR code, swipe answering, and the hotspot and Bluetooth tethering tips.
  - *Anki Clicker*, a phone app with a companion Anki add-on (App Store listing credits Nic Dogwiler; license not verified): pairing by QR code and swipe-to-rate.
  - [Notosaurus](https://github.com/cchabanois/notosaurus) by cchabanois (AGPL-3.0): QR pairing over plain HTTP, being honest about what Wi-Fi neighbours can see, and keeping settings on the computer.
  - *Flashcard Guru Remote* by jyehn, *Oli for Anki*, *Local Anki Server* by Shige (licenses not verified), and *Anki Phone Remote* by ArafatRais (no license stated): QR pairing, the phone hotspot fallback, a short list of allowed actions, and a PIN for shared networks.
- *Party mode* took ideas from classroom quiz games such as *Kahoot!*, *Quizizz* and *Blooket* (a shared screen, a room code, points for speed and streaks, a podium) and from *Jackbox Games*' phone-as-controller party games (join from a phone's browser with a nickname). It shares no code with any of them.
- *OpenEvidence in Explain* took its idea from the "Open Evidence" add-on for Anki (AnkiWeb 1084724567; license not verified), which shows OpenEvidence in a sidebar beside your cards. Lumen's version is an independent implementation, shares no code with it, and uses its own plain icon, not OpenEvidence's logo.
- No code was copied from any of the projects above, whatever their license: Lumen's Remote, Phone remote and OpenEvidence in Explain are independent implementations written for Lumen, and every project is credited by name for its ideas only.

## Open standards

- **Connect AI apps** speaks the [Model Context Protocol](https://modelcontextprotocol.io) (MCP), an open standard for connecting AI apps to tools, written from its public specification. Lumen includes no code from the MCP SDKs or tools, or from other Anki add-ons that connect apps to Anki (such as AnkiConnect), and it doesn't use AnkiConnect's port.
- **Phone remote** draws its QR codes with Lumen's own encoder, written from the QR code standard (ISO/IEC 18004), and was checked during development against [Project Nayuki's QR Code generator](https://github.com/nayuki/QR-Code-generator) (MIT License), which Lumen doesn't include. Its pairing uses HMAC (RFC 2104) with SHA-256 (FIPS 180-4), also written from the specifications.
- **Game controllers** use the W3C Gamepad API built into Anki's web view.

## Trademarks

Lumen is an independent project. It is not affiliated with or endorsed by Anki or AnkiWeb, or by any AI provider, website or study resource it mentions (including OpenAI/ChatGPT, Anthropic/Claude, Google/Gemini, OpenEvidence, Groq, OpenRouter, Ollama, LM Studio, Cursor, AnkiConnect, AnKing, UWorld, AMBOSS, Boards & Beyond, First Aid, Pathoma, Sketchy, Bootcamp, Physeo, Pixorize, OnlineMedEd, AnkiMobile, AnkiDroid, 8BitDo, Xbox, PlayStation, Nintendo, iPhone and Android). Their names and marks belong to their owners and are used only to describe compatibility.
