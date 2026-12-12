# Elitebet ingestion, Ben Eberle

Grandstand take-home: pull odds from Elitebet into their Match / Odd shape. Repo is small: python run.py, a few modules under src/elitebet/, and a committed extract sample under docs/.

## Access

I started in Colorado and Cloudflare blocked me before the site would load. I turned on Proton VPN with an Australian exit and then Chrome could reach Elitebet. After the page loads I copy the session cookie out of DevTools into a .cookie file in the repo. cookie.example is just a placeholder with fake values. The real cookie stays out of git.

That is enough to use the site like a normal user. To see what the page actually calls, I left the VPN on, opened Chrome DevTools, went to the Network tab, turned on Preserve log, and filtered to Fetch/XHR. Then I clicked through the UI on purpose: Sports, pick Ice Hockey or Basketball, open a competition, open a game, expand a player market if one showed up. Each click added rows to the list. I matched the new row to what I had just done instead of guessing from a giant dump on first load.

For each interesting name I clicked the request. I read the full URL and whether it was POST or GET. I read request headers, including cookie and x-api-key on www. I read the request payload. For betapi calls the payload is readable JSON. For www calls it is a small JSON object with payload, iv, tag, and tm, not the inner fields yet. On the response side, betapi comes back as normal JSON. www comes back the same envelope shape and the browser decrypts it in the app. I copied encrypted bodies into a scratch decrypt script once I had the AES key from the Next.js _app bundle. That let me read the plaintext the UI was using: sportcode, sportgroup, eventid, and so on. I logged those in an investigation note as I went.

## What the site sends

Two hosts show up in that workflow. betapi.elitebet.com.au returns plain JSON for catalog style calls: getAllSports and getSportAZ for the sport list, getSportGroups when you land on a sport and it loads competitions. www.elitebet.com.au handles the encrypted round and event calls: GetRoundMatches when you open a comp fixture list, GetEventMatch when an event page loads its shell and main lines, GetEventComp when you expand a submarket that has its own prices. Player props were the gotcha. They are not a second GetEventMatch. Names in DevTools match those POST paths under /api/sports/ or the betapi sport paths.

client.py is just replay of what I saw. Same URLs, same JSON bodies on the wire. For betapi I send the JSON body as-is with the headers the browser used: content-type, xapigto, device, and cookie. For www I build the plaintext dict from what decrypt showed. I run it through the same AES-GCM helper as the bundle in decoder.py. I post payload plus iv plus tag plus tm and put the base64 IV in x-api-key. Responses that come back encrypted get decrypted before Pydantic in schemas.py sees them. normalize.py maps the decrypted sportevent and sportmarket shapes into Match and Odd. It drops Same Game Multi when sgm is true. It fixes the 9999 total line sentinel. I did not invent parallel APIs. If DevTools did not show a call for a click, I did not fake one.

## Listing games

run.py events takes a league flag. That can be a sport code, a sport name, or a single competition like NBA. I resolve the sport from getAllSports plus getSportAZ, load competition groups from getSportGroups, then GetRoundMatches per group. NBA uses sportcode Basketball and sportgroup NBA. NHL ice hockey uses Ice_Hockey and American_NHL, not Basketball plus NHL. Same flag works for NHL, RGUN, sport names, or a single comp like NBA. Unknown input errors instead of guessing.

## One game

GetEventMatch with submarketgroup true for main productmenu lines. Extra markets use GetEventComp when the shell lists submarket ids. Those calls use an integer eventid and empty clientid. Prices sit in sportmarket.competitors with fixedwin. I skip Same Game Multi where sgm is true. Pydantic validates at the boundary, like Zod on my TS side. Output models stay Grandstand dataclasses. I used Cursor as a helper while building this but checked the wire myself.

## Sample

docs/sample-league-matches.json is eight upcoming NBA round matches I pulled live with events. Each row has Match fields and the main lines from the fixture list. docs/sample-output.json is one full game, Milwaukee Bucks at Memphis Grizzlies, event 4333005. That extract has main lines, quarter and half winners, margin and HT/FT markets, and player points rebounds assists and threes props from GetEventComp. Same Game Multi lines are not in either file. Both are real pulls from December 2026, not mocked.

python run.py sports
python run.py events --league NBA
python run.py odds 4333005 --json