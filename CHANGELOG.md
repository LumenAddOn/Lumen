# What's new

## Unreleased

- **8BitDo controllers work in every mode.** In D-input mode an 8BitDo reports its buttons in its own order and its D-pad as a hat switch, so the buttons did the wrong things and the D-pad did nothing; Lumen now reads it into the usual layout, in Anki's main window and when you teach a button. The 8BitDo Receivers and Adapters, the SN30 Pro for Xbox and the Ultimate family are told apart, and X-input pads Anki's browser doesn't map on Linux are read too. A controller Lumen doesn't know isn't guessed at any more: teach it with **Set up…**.
- **Buttons you already taught keep working.** The first time Lumen sees your controller after the update, buttons you taught it before move onto the same physical buttons, once. The usual buttons you never changed take their new, correct places. **More → Controller buttons → Reset** brings the usual ones back any time.
- **Buttons are named by where they sit.** Most 8BitDo pads have Nintendo's letters, with B at the bottom and A on the right, so "A Next" pointed at the wrong button. The Physical remote window now says "bottom button Next, right button Again" and so on, and shows the controller it can see.
- **The controller keeps working after a click in Anki's top or bottom bar.** It used to stop until you clicked the card. It now listens whenever the main window is in front (and never answers a card hidden behind another window, Party mode's included), catches quicker taps, and counts the press that wakes a controller up. It also works on the finished-deck page with Anki's own look.
- **Keyboard mode and Flathub get a hint.** An 8BitDo in keyboard mode sends letters, not controller buttons: the Physical remote window says so when it gets one. On Linux, Anki from Flathub shows the one command that lets it see controllers.
- **Add to Claude: Claude's desktop app connects in one click.** Connect AI apps used to give every app a message to paste, but Claude's desktop app can't call a server on your computer from its chat, so it couldn't use it. Profile → Connect AI apps now has **Add to Claude**: Claude opens, you press Install, and Claude can use your Anki. The extension holds no key; it reads a small file Lumen keeps while Connect AI apps is on, so it keeps working through restarts and new keys. If your organisation manages Claude and Install is grayed out, its admin can add `lumen-for-claude.mcpb` from the release page for everyone. Claude Code gets a one-line command, and every other app still gets the message.
- **Smaller fixes.** Teaching a controller button with **Add a button…** turns the controller on, as Set up did; **More → Controller buttons → Reset** brings back the usual buttons; with Contanki installed, Set up no longer learns controller buttons it can't use, and removing Contanki brings your controller setting back.

## 1.1.1

- **Anki's own look, with Lumen's tools.** *Tools → Lumen → Look* (also in Customize → Appearance, and "look" in ⌘K) has three choices: **Lumen's look**; **Anki's own look, with Lumen's tools**, which shows your decks, a deck's page and your cards exactly as Anki draws them and keeps ⌘K, your assistant and its chat, the finish games, and **Explain**, **Remote**, **Focus** and the study **Timer** in Anki's own top bar; or **Anki's own look only**. If you had turned off *Restyle Anki's interface*, you're on Anki's own look only, as before.
- **Explain matches Anki's own look.** With Anki's own look, the Explain bubble and the strip beside it follow Anki's light or dark mode instead of Lumen's theme, and Focus no longer holds the screen still for a moment when there's no picture to soften.
- **Keys work again after a long task on a Mac.** When the loading card for a long task (checking the database, importing) closed, a Mac could leave no window with the keyboard, so Space and every other key did nothing until you clicked. The keyboard now goes straight back to Anki.
- **Cram is marked as new and in development.** Its description in the Schedule window starts with a small label saying so, since it may change in later versions.

## 1.1.0

**Upgrading from 1.0.0?** Quit Anki, then double-click the new `lumen.ankiaddon`: Anki opens and installs it before the old version starts. Your settings and keys stay. (On Windows, installing while 1.0.0 is running can fail; *Troubleshooting* in the full guide has the fix.)

### The big ones

- **Party mode: study games with your class.** Your Anki shows the game on the big screen and everyone plays on their own phone's browser, on the same Wi-Fi: a **Quiz** (multiple choice, true or false and typed answers), a **Clozle race**, a **Match race**, an **Arcade battle** (Snake, Glide or Breakout, everyone at once) or a **Snake arena** (one arena, a snake per phone). Start it with **Start a party** in Games on the home screen, or *Tools → Lumen → Party mode…*. No app or account, and nobody's cards change.
- **Contest my answer.** Marked wrong but sure you were right? Tap **Contest my answer** and everyone else votes; if more approve than reject, you get the points. Typed answers are checked the way your teacher would: "mitral valve" counts for "Mitral", "1 in 4" for "25%", "7 days" for "Treat for 7 days", and units, ranges, abbreviations and small typos are fine. An opposite (hypokalemia for hyperkalemia) or a flow turned around ("left to right shunt" for "Right-to-left shunt") never passes, and one wrong name in a list ("IL-8" among "IL-1, IL-6 and TNF-alpha") costs only that one.
- **Phone remote.** Scan a QR code and your phone's browser becomes a remote: tap the card for the answer, then swipe it or press big Again, Hard, Good and Easy buttons. Turn it on with **Remote** at the top left of the top bar; it works only on your own Wi-Fi, with no app or account.
- **A first-time tour on your phone.** The first time it connects, your phone shows how the remote works in five short pages (its Settings → **How the remote works** shows it again). The phone shows just the deck's own name, fits a slightly long card on one screen, and keeps the search and code box above the keyboard, upright or sideways; the window on the computer closes by itself once you start studying, from the phone or in Anki.
- **Your assistant understands everyday requests, no AI needed.** Type the way you'd say it, in the chat or ⌘K / Ctrl+K: "suspend the cards I keep failing in renal", "push my overdue cardio stuff to next week", "flag this red and bury it", "set new cards to 50/day for anking". It reads abbreviations, small typos, dates, "don't" and "except", asks when it isn't sure, and every change still shows you a card first and is one Undo away. It knows which day you mean ("the cards I missed on Monday", "flag what I failed today so I can look at them on Friday") and names the day a reschedule lands on ("Make 5 cards due on Friday 4 Dec"), "turn on Focus without the timer" never starts one, and "scratch that, suspend my leeches" just does the new request.
- **Focus.** One click on **Focus** (the moon at the top left, right of Remote) and your assistant goes quiet: no chatter while you review, no celebration or games when you finish a deck. With a picture theme, the picture behind your decks and cards goes soft, like frosted glass.
- **Smoother and lighter.** No white flash when you start studying in a dark theme, no light band at the bottom as the buttons change, and going back to your decks the screen settles in from above. The startup animation is one scene across the whole window, the top and bottom bars included, and hands over to your home screen without a dark flash (with Focus on too). When Explain opens or closes, your decks, a deck's page and the card you're studying reflow beside it as it slides (a long card included) and take their new width without a flicker. Turning Focus on or off frosts and clears the top bar, the bottom bar and the page together. At rest Lumen now uses almost no CPU: your assistant moves less while idle and rests after 20 seconds without the mouse.

### Also new

- **Cram for an exam.** Pick the decks your exam covers, the exam day and how much a day; Lumen shows you the cards you're most likely to forget by then, even ones not due for months. Your schedule doesn't change while you cram (needs Anki 23.12 or newer).
- **Let FSRS learn from my practice.** The day after your exam, Lumen can count each card you knew in your last week of cramming as one review, so it comes back later than planned, never sooner. On by default for FSRS users on Anki 25.07 or newer, and you can undo it until Anki syncs.
- **Postpone is now Schedule.** One window with three tabs: Postpone, Catch up and Cram. Find it on the home screen, on each deck's study page and ⚙ menu, in *Tools → Lumen* and in ⌘K.
- **Physical remote.** Review with a game controller (Xbox, PlayStation, 8BitDo) or a Bluetooth remote, clicker or page turner. Open it from **Remote** at the top left: a controller works as it is, and **Set up…** walks a remote through its buttons one at a time.
- **Explain is a glass bubble.** It floats inside the window's right edge and the card makes room for it; drag its edge to resize it. If it doesn't show properly on your computer, Lumen switches to a plain side panel by itself (Profile → Explain → Explain panel).
- **Explain just the words you selected.** Select words on a card, right-click and choose **Explain "…"**. Ctrl+Shift+L (⇧⌘L on a Mac) with words selected does the same.
- **OpenEvidence in Explain.** Add the medical search that answers from the literature, with citations, as one of your Explain sites. It's free for verified healthcare professionals.
- **Google gets the whole card.** Explain card on Google opens Google's AI Mode with the whole card and "Why is this true, and how does it work?". If AI Mode doesn't load, Explain shows a regular search instead and says so. Prefer a classic search? Choose **Search (key words)** in Profile → Explain → Google.
- **Explain on a deck's study page.** The header button reads **Explain deck** there and asks about that deck. On the home screen it says to start studying first.
- **Connect AI apps.** Claude Code, the Claude desktop app, Cursor and similar apps on your computer can use your Anki through Lumen: turn it on in Profile, press **Copy** and paste the message into the app. Lumen asks in Anki before each change, and every change is one Undo.
- **A new welcome tour and look around.** Five quick choices, and the look around now shows Remote, Focus and Party mode on the real screen; in a small window it glides your home screen to your decks and back, so the whole list is lit. Replay either from *Tools → Lumen* or ⌘K.

### Smaller improvements

- **See what you pressed.** When you answer, a small bubble in that button's colour rises from it with its name ("Good"). Turn it off with **Show what you pressed** in Customize → While you study.
- **The top bar fits any window.** As the window narrows, buttons show just their icons and the least used move into a **More** (⋯) menu. Drag the bar to a side (or right-click it) for a compact dock.
- **Type "yes" to confirm.** A change waiting for you takes a typed "yes" (or "no"), or a click on **Do it**. In the main window only your own click or typing confirms, so a shared deck's card can never confirm a change for you, or put a request in the chat as if you'd typed it.
- **Several requests at once.** "Unsuspend my renal leeches and then make a filtered deck of them" gets one card per change, in order, and "undo that" puts back everything your last request changed. With AI connected, your assistant also gets your real deck and tag names first, and keeps doing what it understands when the AI service is busy.
- **New in ⌘K:** **Customize**, **Welcome tour** and **Updates**, and theme names match the menu ("Theme: Misty pines", "Theme: Follow Anki"). Typing a menu item's name runs that item ("Show your assistant on every screen", "Profile & Insights", "Play a study game"), and "hide my assistant" hides it.
- **⌘K / Ctrl+K puts the deck you type first.** Type a deck's or tag's name and press Enter and it opens, even if you're quick. Letters with the vowels left out work too ("brws" for Browse cards), and Esc closes the bar from anywhere in it.
- **Clozle plays on small decks too**, even a deck with one card: each word once, then your score.
- **Turn off games right where they appear.** **Don't show games after finishing** sits under the game's title. The setting is now called **Games after you finish a deck**.
- **Tools → Lumen is tidier.** Its items are grouped, "Explain sidebar" is now just **Explain**, and its checkmarks always match your settings.
- **Do it and Undo work from the keyboard.** In the ⌘K bar or the chat, Tab to **Do it** or **Undo** and press Enter or Space. Undo says **Undo ✓** only once the change is really undone; if it can't, the button stays and your assistant says why.
- **Find Updates by asking.** Type "updates" in ⌘K / Ctrl+K, or ask your assistant "check for updates" or "what version am I on", and Profile opens at Updates.
- **Your assistant knows the menu's theme names.** "Follow Anki" switches to Follow Anki, and "use my picture" opens Customize, where you choose your picture (it used to switch to Misty pines).
- **Focus in Profile too.** Profile → Your study assistant has a Focus switch, and while Focus is on, the settings it quiets say so, with a **Turn off** link.
- **Not ready for AI?** **Not now** on the chat's Connect AI card puts it away until Anki restarts, and in a small window the chat keeps clear of your card's question.
- **Profile in a friendlier order:** you, Explain, your study assistant, its AI, Connect AI apps, Updates. The window's title says where you are: Profile, Customize or Insights.
- **See where the keyboard is.** Tab through Lumen's pages and windows and every button, switch and chip shows a clear ring. The round assistant button in Profile, Browse, Add and Stats is a Tab stop too, and screen readers name it "Ask" plus your assistant's name. Increase Contrast adds edges; Windows High Contrast uses its own colours.
- **Calmer windows.** Profile, the remotes, your assistant's own window, Schedule and Party use a plain colour from your picture instead of repeating it.
- **Mac shortcuts look like a Mac's:** ⇧⌘L, ⌘K and ⌘V in Lumen's tips.
- **Thin scrollbars in your theme's colours**, and a card or page only scrolls when it's taller than the window.
- **Updates.** Profile → Updates says plainly how to update a copy installed from a file, and an Anki folder kept in iCloud Drive or Dropbox no longer stops update checks.
- **Explain's sign-ins live next to your Anki profiles** in every copy now (early copies of 1.0.0 kept them inside Lumen's folder), so later updates install cleanly on Windows.
- **Anki's Qt5 download:** Lumen now says plainly that it needs Anki's standard download, instead of failing in odd ways.
- **Cards fade in a little quicker**, without the small upward slide.

### Fixes

- No line above the bottom bar: it looks like the top bar, and long lists taper into it.
- A smooth start: no flat grey-green frame before the startup intro.
- With a picture theme, part of the top bar no longer turns dark while you review.
- On a plain theme you can select and copy the first line of every card again (AnKing's tag bar sat on top of it). Note types' own bars stay at the window's edge.
- Your assistant glides from where it was to its spot instead of popping up in the top-left corner and bouncing past the window's edge, and it sits exactly in its seat again.
- Remotes that send Space, Enter or 1 to 4 keep working on the study page, while the chat is open and when you finish a deck, and the Schedule window ignores an Enter pressed just as it opens.
- Anki 23.10: no empty card box blinking before the first card.
- No black box flashing in the Browse window while a note loads, or the first time Explain opens a site.
- Your assistant no longer blinks out when you move between your decks, a deck's page and the cards, and after a while on one screen it carries on from its corner instead of dropping in from the top again. In Focus it simply stays in its corner.
- ⌘K during a finish's celebration or over the games brings the bar up on top, and what you type goes into it, not the game. A letter typed right after ⌘K never sets off one of Anki's one-key shortcuts.
- Going from a review straight to another deck no longer celebrates that deck with your session's numbers.
- The whole window dims together when the ⌘K bar or the games are open, top and bottom bars included.
- Showing or hiding your assistant from ⌘K now applies to every screen, not only the main one.
- The update question is readable when it opens over Profile, and Profile → Updates says plainly what to do on a copy installed from a file.
- No grey line above Show Answer under the small capsule at the bottom of a card, and the capsule takes the new light or dark look at once when you change theme mid-card.
- In Browse, your assistant's round button sits at the bottom of the sidebar, so it no longer hides sidebar rows. Hide the sidebar and the button goes with it.
- What your assistant says beside the greeting on your decks page is full size and easy to read (it was tiny).
- The Focus note stays up long enough to read, and the Focus button's tip says when the picture behind your decks goes soft.
- The Activity heatmap's month names no longer run together ("JunJul").
- Your usual reviews a day (home screen, Insights, Catch up) no longer count practice answers, and the review forecast is more accurate.

## 1.0.0

The first public release.

- **AI built into Anki.** Ask your study assistant in plain English to find and open any card, deck or tag, get around Anki, and get things done: build decks, move, tag, suspend or unsuspend, make filtered decks, or ask "what am I weak at?". Works with a free or paid AI service, or one on your own computer. Every change asks first and can be undone.
- **Explain** opens ChatGPT, Claude or Google beside your cards with your own account, so you can search up answers right inside Anki. Your assistant sends knowledge questions there too. No API key needed.
- **⌘K / Ctrl+K search** finds decks, tags, cards and actions as you type, even without AI.
- **A clean, refreshing interface.** Every screen redesigned, with a home screen showing your goal ring, streak, retention (today, 7 or 30 days) and what's due tomorrow.
- **Misty pines**, seven themes, or your own photo, chosen in the welcome tour and shown during the startup animation too.
- **Your study assistant**, in eleven looks, shows you around after setup.
- **Study games** when you finish a deck: Clozle made from your own cards, Glide, Match, Snake and Breakout.
- **Postpone:** push reviews back before a trip, or catch up by spreading a backlog over a few days, most urgent first. A button on the home screen, a quiet link on each deck's study page, and a gentle banner when reviews pile up.
- **Deck order your way:** numbers sort by value (9 before 10), here and in Choose Deck. Pick **Custom order** from Sort and drag decks into place, or use Alt+↑ and Alt+↓.
- **Glass tooltips:** hover hints use the same frosted glass as the rest of Lumen.
- **Review extras:** a small progress bar and a high-yield badge read from your tags.
- **Insights**, a heatmap, a study timer, study moments and a session summary.
- **Updates:** Profile shows your version. 1.0.0 can't check for a new version by itself, so 1.1.0 is installed by hand; from 1.1.0 on, Lumen checks every Saturday and asks before installing anything.
