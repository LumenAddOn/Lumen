**Lumen settings.** Almost everything here is easier to change in **Profile** (click your picture, an emoji or your first letter, at the top right of Anki) or under *Tools → Lumen*. This list is for reference. Defaults are in brackets, like (`true`).

Your settings are kept when you update Lumen. A copy is also saved next to your Anki profiles, in a `lumen` folder: your settings in `settings.json` and your API keys in `keys.json` (owner-only, encrypted for your Windows account on Windows). Both are put back automatically if you remove Lumen and install it again.

Some settings are only added here once you change them in Lumen: `greeting_animation`, `home_widgets`, `explain_sites`, `side_w`, `explain_trust`, `pomodoro_enabled` and `pomodoro`. Until then they use the defaults below; you can also add them yourself.

**Look**
- `theme`: `pines` (Misty pines, a forest photo: the default), `system` (Follow Anki: light or dark), `glass`, `midnight`, `sakura`, `forest`, `fjord`, `ember`, or `custom` (Your picture, chosen in Customize → Appearance). The names match *Tools → Lumen → Theme*.
- `motion`: animation speed: `relaxed` (default), `standard` or `snappy`.
- `bar_position`: where the top bar's capsule sits: `left`, `centre` (default) or `right`. On the left or right it's always the compact dock: just its icons, with Remote, Focus, Timer, Explain and your picture on the same capsule. You can also drag it there. Also in Customize → Appearance → Top bar, in the top bar's More menu, and on a right-click on the top bar.
- `bar_compact`: the compact dock in the centre too, instead of the full bar (`false`).
- `boot_intro`: the startup animation when Anki opens (`true`).
- `greeting_animation`: the home screen's greeting types itself out (`true`). Customize → Appearance → Typed greeting.
- `home_widgets`: which cards your home screen shows, as `{"today": true, "streak": true, "retention": true, "due": true, "time": false, "forecast": true, "heatmap": true}` (those are the defaults). Easier with **Customize** on the home screen.
- `restyle_ui`: Lumen's look on Anki's screens (`true`). Off is Anki's own look, and `lumen_tools` says whether Lumen's tools stay on it. Easier in *Tools → Lumen → Look* or Customize → Appearance → Look.
- `lumen_tools`: with `restyle_ui` off, keep Lumen's tools on Anki's own screens: ⌘K, your assistant and its chat, and Explain, Remote, Focus and the study timer in Anki's own top bar (`false`). This is *Anki's own look, with Lumen's tools*; off is *Anki's own look only*.
- `restyle_browser`: restyle the Browse window (`true`). Styling only; everything works as before.
- `theme_cards`: tint the card page to the theme (`true`). Turn it off if your note types have their own colours.
- `anki_deck_list`: `true` shows Anki's original deck page instead of Lumen's home screen (`false`).
- `hide_other_heatmaps`: hide the separate "Review Heatmap" add-on's widget so the heatmap isn't shown twice (`false`).

**Your study assistant**
- `assistant`: how your assistant looks and its name: `{"avatar": …, "name": "…"}`. The looks are `"pip"` (Pip, the default), `"drift"` (Drift), `"lotus"` (Lotus), `"ember"` (Ember), `"dew"` (Dew), `"orb"` (Nova), `"pulse"` (Echo), `"nebula"` (Atlas), `"mercury"` (Mercury), `"aura"` (Aura) and `"flux"` (Flux). An empty name uses the look's own name.
- `mascot_enabled`: show your assistant on every screen (`true`). When `false` it stays on your decks page only.
- `buddy_personality`: how much it moves while you study: `lively` (hops and cheers), `balanced` (smiles and nods; default) or `quiet` (stays still; big moments become a note).
- `buddy_talk_every`: it says how your session is going every this many cards (`20`); `0` keeps it quiet while you review.
- `focus_mode`: Focus (`false`). While it's on your assistant never starts talking or reacting on its own (no lines every few cards, no streak or milestone notes, no cheering) and finishing a deck shows the quiet "all caught up" page instead of the celebration and games. With a picture theme, the picture behind your decks and cards goes soft. It still answers when you open its chat or ask it something, Explain works as always, and Games on the home screen opens a game whenever you want one. Turn it on or off with **Focus** at the top left of the top bar (right of Remote), *Tools → Lumen → Focus mode*, Profile → Your study assistant → Focus, or ⌘K; a change made here shows at once too.
- `mascot_reacts_to_answers`: older switch; `false` makes your assistant quiet (`true`).
- `pip_keep_chat`: keep the chat open when you click elsewhere or change screens (`false`).
- `pip_forget_seconds`: once its chat has been closed this long, it starts fresh (`60`).
- `profile.pip_rules`: house rules your assistant always follows (empty; also in Profile).

**Your assistant's AI** (lets it understand anything you ask; everyday requests work without it, and Explain never needs it). Set it up in Profile, not here.
- `brain`: the AI service your assistant uses: `groq`, `chatgpt_plan` (your ChatGPT plan, signed in), `gemini`, `openrouter`, `local` (Ollama / LM Studio on this computer), `claude`, `chatgpt` (OpenAI API key) or `grok`. Empty until one passes its check (`""`).
- `groq_api_key`, `gemini_key`, `openrouter_api_key`, `anthropic_api_key`, `openai_api_key`, `xai_api_key`: leave empty. Keys typed here are moved into Lumen's private key store the next time Anki starts (so they don't show in this editor). ChatGPT sign-ins are never stored here.
- `brain_fallback`: when your free AI service is busy, let your assistant use your other free services for a while (`true`). Never your ChatGPT plan, a pay-as-you-go key, or the cloud instead of your own computer.
- `local_base`: leave empty. Only for an Ollama or LM Studio address on this computer other than the usual one.
- `gemini_model`: `auto` (default: Flash-Lite, fast), or a model name such as `gemini-flash-latest`. If a model is busy, others are tried automatically.
- `pip_models`: model choice per service, e.g. `{"groq": "fast", "claude": "sonnet", "chatgpt_plan": "auto"}` (`{}`). For Ollama you can also pin a model with `"local_model": "qwen3.5:9b"` (the name exactly as `ollama list` shows it; LM Studio uses the first model it lists).
- `gemini_base`: leave empty. Only for pointing Gemini requests at your own relay server.

**Connect AI apps** (set it up in Profile → Connect AI apps)
- `ai_apps`: let AI apps on this computer use Anki through Lumen (any app that can run commands or make web requests, like Claude Code, the Claude desktop app when it can run commands, or Cursor, given the message from Profile → Connect AI apps) (`false`).
- `ai_apps_changes`: let connected apps make changes (tag, move, suspend, add cards and more) (`false`). Off means they can only look.
- `ai_apps_ask`: with changes on, show each change in Anki first and wait for Allow (`true`).
- `ai_apps_port`: the port on this computer apps connect to (it's in the message). `0` (the default) picks Lumen's usual one, 28462 to 28471. Never 8765 (AnkiConnect uses it).

**Explain** (Google, ChatGPT, Claude and OpenEvidence websites beside your cards, with your own account; no key)
- `explain_sites`: the sites you use, e.g. `["claude", "google", "openevidence"]` (chosen in the welcome tour or Profile → Explain; not set means Google, ChatGPT and Claude).
- `side_tab`: your main site, which Explain opens every time: `claude`, `chatgpt`, `google` (default) or `openevidence`.
- `side_w`: how wide the Explain bubble is, in pixels (not set means `400`, or `460` with four sites; 320 to 760). Set by dragging its left edge; double-click the edge to go back to the usual width.
- `explain_trust`: sites you said you're already signed into (from the sidebar's ⋯ menu), in case a site changes how Lumen spots a sign-in. (OpenEvidence's sign-in isn't tracked, so it's never needed there.)
- `profile.about` (`"I'm a medical student."`), `profile.depth` (`simple` / `framework` / `mechanistic`; default `framework`), `source_rules` (`""`): what "Explain card" asks for. An empty `source_rules` uses the built-in accredited-sources text.
- `profile.ai_site`: kept from earlier versions; nothing reads it now.
- `gemini_phrase`: let your assistant word the question for each card, if it has AI turned on (`true`). OpenEvidence always gets its short question as written.
- `explain_wait_seconds`: how long to wait for that before using your settings as written (`1`).
- `google_mode`: what Explain sends to Google (Profile → Explain → Google). `"ai"` (the default) opens Google's AI Mode with the whole card as a question: the card as one statement (every cloze filled in, a cloze's Extra field left out, up to 1500 characters) and "Why is this true, and how does it work?". `"search"` is a classic Google search for the key words around the card's answer (classic search reads only about 32 words). It also applies to explaining a selection, the ⌘K bar's "Explain …" and the questions your assistant sends to Explain. If AI Mode doesn't load (it isn't offered everywhere, or Google sends Anki's browser elsewhere), Explain notices within a few seconds, shows a regular search for the key words instead and says so once; it keeps to Search for the rest of that session.
- `side_panel`: how Explain shows the sites (Profile → Explain → Explain panel). `"bubble"` (the default) is the floating glass bubble; `"classic"` is a plain side panel beside your cards, with no animation and nothing layered over the web pages. If the bubble isn't visibly on screen within a moment of opening (or anything on its way fails), Lumen switches to `"classic"` by itself and keeps the reason in `side_panel_auto` (Profile shows it).

**Studying**
- `daily_goal`: reviews per day, for the goal ring and the "goal reached" moment (`150`).
- `retention_span`: what the home screen's Retention card covers: `1` (today), `7` or `30` days (`30`). Switch it right on the card.
- `moments`: study moments: goal and milestone notes, runs of right answers, session summaries, and your assistant's celebration and summary when you finish a deck (`true`). With this and `celebrate_on_finish` both off, nothing pops up when a deck is done.
- `celebrate_on_finish`: games after you finish a deck: Clozle from your cards, plus an emoji Match, Glide, Snake and Breakout, drawn in your assistant's own world (`true`). Off: no game pops up when a deck is done; Games on the home screen still opens them any time. The game's own **Don't show games after finishing** turns this off too.
- `review_progress`: while you review, a small bar at the bottom instead of the card counts: blue for new cards, red for learning, green for reviews, grey for done; point at it for the numbers (`false`).
- `yield_badge`: show how high-yield a card is, from its tags (AnKing's `^HighYield::1-HighYield` and `2-RelativelyHighYield`, or your own: high, moderate or low yield, in any spelling) (`true`).
- `press_glow`: **Show what you pressed**: when you answer Again, Hard, Good or Easy (a key: 1 to 4, Space, Enter; a remote; your phone; or a click), a small bubble in that button's colour pops up from it with just its name, such as "Good" or "Hard", and fades away (`true`). Show answer gets no bubble. It never slows the answer down, and with Reduce motion it fades in and out without moving. The switch is in Customize → While you study and in the Physical remote window under More; both change the same setting.
- `break_ivl_factor`: for the Schedule window's *Postpone* tab with "Stretch intervals a little too" on: how much of each move is added to a card's interval, from `0` (never) to `1` (`0.33`, about a third: a week's postpone adds 2 days).
- `postpone_nudge_dismissed`: the Anki day (Anki's own day number, which starts at its "next day starts at" hour, not midnight) when you closed the home screen's "reviews are overdue" banner, or last postponed or caught up (`""`). It stays hidden for the rest of that day; clear it to see the banner again today. The banner shows when at least 40 reviews are overdue, and at least 1.5 times your usual day.
- `cram_intro_seen`: you pressed **Got it** on the short note shown with your first cram card (`false`). Set it back to `false` to see the note again.
- Your crams themselves (decks, exam day, how much a day, and whether FSRS learns from your practice) aren't here: they're saved in each Anki profile's collection and sync with it, so set them in the Schedule window's *Cram* tab.
- `pomodoro_enabled`: the study timer (`false`). Customize → Study timer.
- `pomodoro`: its settings: `{"work": 25, "short": 5, "long": 15, "every": 4, "auto_breaks": true, "auto_work": false, "guard": true}` (those are the defaults): study block, short and long break in minutes, a long break every this many blocks, start breaks by themselves, start the next block by itself, and **Keep me on track**.
- `profile.name`, `profile.resources`, `profile.emoji`: your name (for the greeting), what you study from, and the emoji shown as your picture (empty means your name's first letter).

**Windows**
- `sync_pill`: show syncing as a pill in the corner instead of Anki's popup (`true`).
- `loader_avatar`: show Anki's loading windows as a frosted card where your assistant plays its own loading scene (`true`).
- `browser_fast_scroll`: while you move quickly through Browse, load only the card you stop on (`true`).

**Physical remote** (the Physical remote window: **Remote** at the top left of the top bar, then **Physical remote**, or *Tools → Lumen → Physical remote…*; everything here is off until you turn it on)
- `remote.enabled`: remote buttons (`false`). Off means Lumen leaves every key alone. Your first button, or turning on a game controller, turns this on. *Tools → Lumen → Pause remotes* switches them off for a while without changing this.
- `remote.preset`: kept from earlier versions, where you chose a kind of remote: `clicker`, `shutter`, `8bitdo`, `gamepad`, `media`, `other`, or `""` (the default). The window no longer asks.
- `remote.pad_v`: how controller buttons are numbered (`0`). Lumen sets it to `2` once your buttons from before 1.1.2 have moved to today's numbers (the first time it sees your controller); leave it alone.
- `remote.gamepad`: game controllers (`false`). Turning it on in the window also adds the usual controller buttons if there are none yet. Off in effect while the Contanki add-on is installed, so a press doesn't answer twice (your setting comes back if you remove Contanki).
- `remote.wheel`: answer with the mouse wheel (`false`). It scrolls first; one more step down at the bottom of the card shows the answer or answers Good. Wheel up does nothing unless you assign it.
- `remote.finale_games`: let a remote's Next and Good open the games when you finish a deck (`false`). Off: they go back to your decks.
- `remote.bindings`: your buttons, up to 24, each `{"input": {"kind": "key" | "pad" | "mouse" | "wheel", "code": …, "label": …}, "action": …}` (`[]`). Key codes are Qt's portable key names (`"PgDown"`, `"F13"`, `"Shift+V"`), pad codes are the controller's standard button number by position (0 bottom, 1 right, 2 left, 3 top, 12 to 15 the D-pad, 16 Home; an 8BitDo in D-input mode is read into these too) or, for a controller Lumen doesn't know the layout of, 32 plus its own button number, mouse codes are `back`, `forward` or `middle`, and wheel codes are `down` or `up`. Anki's keys that work on every screen (such as D, S, A, B, T, Y, /, F, F1 and Ctrl+Z) are never kept, and unknown actions are dropped. Easier to set in the Physical remote window with **Set up…**, where you press each button once.

**Phone remote** (**Remote** at the top left of the top bar, then **Phone remote**, or *Tools → Lumen → Phone remote…*; off until you turn it on there, and never on when Anki opens)
- `phone.show_card`: show the card on your phone, with its pictures; sound plays on the computer (`false`). Others on the same Wi-Fi could read it, so leave it off on shared networks. Only `true` turns it on: a missing or odd value counts as off.
- `phone.auto_stop_min`: turn the phone remote off after this many minutes without the phone: `5`, `15`, `30` or `60` (`15`).
- `phone.iface`, `phone.port`: the network and port it used last, so a Home Screen icon keeps working (`""`, `0`). Lumen fills these in; clear them to let it choose again. The port is always 28480 to 28489.
- `phone.firewall_told`: you've seen the note about your computer's firewall (`false`).
- Phones you chose to remember are kept for 30 days in Lumen's private store, not here. **Forget all phones** is under More in the Phone remote window. Whether a phone has seen its first-time tour is kept on the phone itself.

**Party mode** (*Tools → Lumen → Party mode…*, or **Start a party** in Games: study games with friends' phones on the same Wi-Fi. Nothing listens until the Party window is open, and nobody's cards change)
- `party.mode`: the game you picked last: `"quiz"` (Quiz, the default), `"clozle"` (Clozle race), `"match"` (Match race), `"arcade"` (Arcade battle) or `"arena"` (Snake arena).
- `party.rounds`: questions per Quiz: `10`, `20` or `30` (`10`).
- `party.race_rounds`: words in a Clozle race, or boards in a Match race: `3`, `5` or `8` (`5`).
- `party.arcade_rounds`: rounds of Arcade battle or Snake arena: `1`, `3` or `5` (`3`).
- `party.arcade_game`: the game in Arcade battle: `"snake"`, `"glide"`, `"breakout"`, or `"mix"` (a different game each round; the default).
- `party.pace`: time per question, word, board or round: `"quick"`, `"normal"` or `"relaxed"` (`"normal"`). Typed answers get a bit more time than Pick one.
- `party.include_new`: also use cards you haven't studied yet (`false`).
- `party.approve`: ask before letting each player in (`false`).
- `party.iface`, `party.port`: the network and port it used last (`""`, `0`). Lumen fills these in. The port is always 28490 to 28499.
- `party.firewall_told`: you've seen the note about your computer's firewall (`false`).
- `party.last_deck`: the deck or folder you played last (`0`). Lumen fills this in.

**Updates** (Profile → Updates has a button to check now)
- `update_check`: look for a new version of Lumen every Saturday, or the next time Anki is open if a Saturday was missed (`true`). Nothing is ever installed until you press **Update** in the window that asks.

**Remembered for you** (no need to edit): `fav_decks`, `fav_tags`, `dash_panels`, `decknav_mode`, `decknav_at`, `deck_chooser_open`, `sidebar_pane`, `last_greeting`, `game_best` and `game_level` (your best score and level in each game), `last_game_played` (the game the Games picker opens on), `last_game` and `last_celebration_line` (so the next game and line differ from the last), `custom_bg`, `side_panel_auto`, `onboarded` (set it to `false` to see the welcome tour again), `coached` (your assistant has shown you around, or you chose Not now), `update_last_check`, `update_since`, `update_found` and `update_skip` (when Lumen last looked for an update, when it started looking, the update it found, and a version you chose to skip), `deck_sort` (how the home deck list and Choose Deck are ordered: `"name"` or `"custom"`), `deck_order` (your Custom order: `{"<parent deck id>" or "root": [deck ids in order]}`), `folder_decks` (folders you made with + New that are still empty: Anki draws an empty deck as a plain deck, so Lumen remembers which ones you meant as folders), `postpone_caught_up` (the Anki day of your last Postpone or Catch up and what it covered, so the Schedule buttons don't send you straight back to Catch up that day), `phone.card_reset_v1` (Lumen 1.1.0 switched `phone.show_card` off once, the first time it started, so from then on your own choice sticks; set it back to `false` to have it switched off again on the next start).
