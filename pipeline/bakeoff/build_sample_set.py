"""Build the bake-off's labelled SAMPLE set: 50 Bengaluru-style posts, written for testing.

These are not real posts. Real ones need official API access we don't have yet (a Reddit app,
partner Instagram tokens, listing feeds), and the brief rules out scraping. The posts copy the
shapes real ones take: captions that say "details on the poster", relative dates ("this Saturday"),
Hinglish, recaps and questions that are not events, and the same event posted on several platforms.
Venues are made up (public parks aside), so nothing here describes a real business.

Writes data/posts.jsonl and data/posters/*.png (posters are drawn here, so OCR has real pixels).

    python bakeoff/build_sample_set.py
"""

from __future__ import annotations

import json
import random
from pathlib import Path

HERE = Path(__file__).parent
DATA = HERE / "data"

# fmt: off
# (id, platform, posted_at, caption, poster lines or None, label or None for not-an-event, duplicate group)
# label: (title, category, starts_at, venue, locality, price_inr)
POSTS = [
    # ---- Events with everything in the caption
    ("p01", "instagram", "2026-12-24T11:00:00+05:30",
     "Indie night with The Lumens 🎸 this Saturday at The Lumen Room, Indiranagar. Doors 8 PM. Tickets ₹500 at the door.",
     None, ("Indie night with The Lumens", "Music", "2026-12-26T20:00:00+05:30", "The Lumen Room", "Indiranagar", 500), "g1"),
    ("p02", "reddit", "2026-12-24T13:20:00+05:30",
     "The Lumens are playing Lumen Room (Indiranagar) on Sat 26 Dec, 8pm. ₹500 entry. Anyone going?",
     None, ("The Lumens live", "Music", "2026-12-26T20:00:00+05:30", "The Lumen Room", "Indiranagar", 500), "g1"),
    ("p03", "listing", "2026-12-23T09:00:00+05:30",
     "Indie Night ft. The Lumens\nWhen: Saturday 26 Dec 2026, 8:00 PM\nWhere: The Lumen Room, Indiranagar\nTickets from Rs 500",
     None, ("Indie Night ft. The Lumens", "Music", "2026-12-26T20:00:00+05:30", "The Lumen Room", "Indiranagar", 500), "g1"),
    ("p04", "instagram", "2026-12-22T18:30:00+05:30",
     "Sunday sunrise 5K 🌅 We start 6 AM sharp at Cubbon Park bandstand. Free, all paces welcome! #runclub #bangalore",
     None, ("Sunday sunrise 5K", "Outdoors", "2026-12-27T06:00:00+05:30", "Cubbon Park", "Cubbon Park", 0), "g2"),
    ("p05", "reddit", "2026-12-25T21:00:00+05:30",
     "PSA for runners: free 5K at Cubbon Park tomorrow 6am, the bandstand group. No sign up needed.",
     None, ("Free 5K at Cubbon Park", "Outdoors", "2026-12-26T06:00:00+05:30", "Cubbon Park", "Cubbon Park", 0), None),
    ("p06", "listing", "2026-12-20T10:00:00+05:30",
     "Wheel-throwing pottery for beginners\nWhen: Sunday 27 Dec 2026, 11:00 AM to 1:30 PM\nWhere: Kiln & Co, Koramangala\nTickets from Rs 1800\nAll clay and firing included.",
     None, ("Wheel-throwing pottery for beginners", "Art", "2026-12-27T11:00:00+05:30", "Kiln & Co", "Koramangala", 1800), "g3"),
    ("p07", "instagram", "2026-12-21T16:00:00+05:30",
     "Pottery for beginners this Sunday 11 AM 🏺 at our Koramangala studio (Kiln & Co). ₹1800, clay + firing included. DM to book!",
     None, ("Pottery for beginners", "Art", "2026-12-27T11:00:00+05:30", "Kiln & Co", "Koramangala", 1800), "g3"),
    ("p08", "instagram", "2026-12-23T12:00:00+05:30",
     "Malnad food pop-up 🍛 Fri 25 Dec, 12 to 4 PM at Banyan Courtyard, Jayanagar. Akki rotti, kadubu, pork curry. Pay as you eat.",
     None, ("Malnad food pop-up", "Food", "2026-12-25T12:00:00+05:30", "Banyan Courtyard", "Jayanagar", None), None),
    ("p09", "reddit", "2026-12-24T09:10:00+05:30",
     "Quiz night at Hops Republic, Whitefield, tonight 7:30. Teams of up to 4, ₹300 per head. Last week was a blast.",
     None, ("Quiz night at Hops Republic", "Meetups", "2026-12-24T19:30:00+05:30", "Hops Republic", "Whitefield", 300), None),
    ("p10", "instagram", "2026-12-24T15:00:00+05:30",
     "Christmas eve jazz trio 🎷 tonight from 9 PM at Terrace 9, HSR Layout. No cover charge.",
     None, ("Christmas eve jazz trio", "Music", "2026-12-24T21:00:00+05:30", "Terrace 9", "HSR Layout", 0), "g4"),
    ("p11", "x", "2026-12-24T17:45:00+05:30",
     "Jazz trio at Terrace 9 HSR tonight, 9pm onwards, free entry 🎄",
     None, ("Jazz trio at Terrace 9", "Music", "2026-12-24T21:00:00+05:30", "Terrace 9", "HSR Layout", 0), "g4"),
    ("p12", "listing", "2026-12-19T10:00:00+05:30",
     "Stand-up comedy: Year-End Roast\nWhen: Wednesday 30 Dec 2026, 8:30 PM\nWhere: Red Door Studio, Church Street\nTickets from Rs 399",
     None, ("Stand-up comedy: Year-End Roast", "Art", "2026-12-30T20:30:00+05:30", "Red Door Studio", "Church Street", 399), "g5"),
    ("p13", "instagram", "2026-12-26T19:00:00+05:30",
     "Year-end roast 🎤 Wed 30th, 8:30pm at Red Door Studio, Church St. Last few seats at ₹399!",
     None, ("Year-end roast", "Art", "2026-12-30T20:30:00+05:30", "Red Door Studio", "Church Street", 399), "g5"),
    ("p14", "reddit", "2026-12-22T20:00:00+05:30",
     "Kannada-English language exchange meetup this Thursday 6:30pm at Second Shelf Café, Malleshwaram. Free, just buy a coffee.",
     None, ("Kannada-English language exchange", "Meetups", "2026-12-24T18:30:00+05:30", "Second Shelf Café", "Malleshwaram", 0), None),
    ("p15", "instagram", "2026-12-24T10:30:00+05:30",
     "Board game night kal raat 8 baje 🎲 Moss & Mortar, Basavanagudi. ₹250 includes chai and unlimited games.",
     None, ("Board game night", "Meetups", "2026-12-25T20:00:00+05:30", "Moss & Mortar", "Basavanagudi", 250), None),
    ("p16", "listing", "2026-12-21T08:00:00+05:30",
     "Birdwatching walk at Lalbagh\nWhen: Sunday 27 Dec 2026, 6:30 AM\nWhere: Lalbagh West Gate, Basavanagudi\nTickets from Rs 200",
     None, ("Birdwatching walk at Lalbagh", "Outdoors", "2026-12-27T06:30:00+05:30", "Lalbagh West Gate", "Basavanagudi", 200), None),
    ("p17", "instagram", "2026-12-23T19:00:00+05:30",
     "New Year's Eve techno 🔊 31.12 from 10 PM at Ferment Lab, Koramangala. Early bird ₹1200 till Sunday, ₹1500 after.",
     None, ("New Year's Eve techno", "Music", "2026-12-31T22:00:00+05:30", "Ferment Lab", "Koramangala", 1200), "g6"),
    ("p18", "reddit", "2026-12-27T12:00:00+05:30",
     "Is anyone else going to the NYE techno thing at Ferment Lab, Koramangala? 31st, 10pm, tickets 1500 now.",
     None, ("NYE techno at Ferment Lab", "Music", "2026-12-31T22:00:00+05:30", "Ferment Lab", "Koramangala", 1500), "g6"),
    ("p19", "instagram", "2026-12-24T08:00:00+05:30",
     "Plum cake bake sale 🍰 tomorrow 10 AM till sold out, Copperpot Kitchen, Frazer Town. Proceeds to the animal shelter.",
     None, ("Plum cake bake sale", "Food", "2026-12-25T10:00:00+05:30", "Copperpot Kitchen", "Frazer Town", None), None),
    # ---- Events whose details are mostly on the poster
    ("p20", "instagram", "2026-12-23T14:00:00+05:30", "This Saturday!! Details on the poster 👇 #livemusic",
     ["THE QUIET OWL PRESENTS", "ACOUSTIC SESSIONS", "SAT 26 DEC  |  7:30 PM", "THE QUIET OWL, JP NAGAR", "ENTRY ₹350"],
     ("Acoustic Sessions", "Music", "2026-12-26T19:30:00+05:30", "The Quiet Owl", "JP Nagar", 350), None),
    ("p21", "instagram", "2026-12-22T11:00:00+05:30", "Save the date 🗓️ swipe for details",
     ["ZINE MAKING", "WORKSHOP", "SUNDAY 27 DECEMBER", "3 PM - 6 PM", "GALLERY AMBAR", "LAVELLE ROAD", "RS 900 / MATERIALS INCLUDED"],
     ("Zine making workshop", "Art", "2026-12-27T15:00:00+05:30", "Gallery Ambar", "Lavelle Road", 900), None),
    ("p22", "instagram", "2026-12-24T09:00:00+05:30", "Tonight 🔥🔥",
     ["HIP HOP CYPHER", "OPEN TO ALL MCs", "24.12  9PM", "@ THE LUMEN ROOM", "INDIRANAGAR", "FREE ENTRY"],
     ("Hip hop cypher", "Music", "2026-12-24T21:00:00+05:30", "The Lumen Room", "Indiranagar", 0), None),
    ("p23", "x", "2026-12-21T13:00:00+05:30", "Our next ride 🚴 poster below",
     ["NANDI HILLS", "SUNRISE RIDE", "SUN 27 DEC", "MEET 4:30 AM", "HEBBAL FLYOVER", "FREE - BRING YOUR OWN CYCLE"],
     ("Nandi Hills sunrise ride", "Outdoors", "2026-12-27T04:30:00+05:30", "Hebbal Flyover", "Hebbal", 0), None),
    ("p24", "instagram", "2026-12-25T18:00:00+05:30", "Our first supper club of the year ✨ link in bio",
     ["SUPPER CLUB", "COASTAL KARNATAKA", "SATURDAY 2 JANUARY", "8 PM", "COPPERPOT KITCHEN", "FRAZER TOWN", "₹2,400 PER GUEST"],
     ("Supper club: Coastal Karnataka", "Food", "2027-01-02T20:00:00+05:30", "Copperpot Kitchen", "Frazer Town", 2400), None),
    ("p25", "instagram", "2026-12-24T12:30:00+05:30", "Come jam with us 🎶",
     ["OPEN MIC NIGHT", "POETRY + MUSIC", "TUE 29 DEC  8PM", "SECOND SHELF CAFE", "MALLESHWARAM", "SIGN UPS AT 7:30  ·  FREE"],
     ("Open mic night", "Art", "2026-12-29T20:00:00+05:30", "Second Shelf Café", "Malleshwaram", 0), None),
    ("p26", "instagram", "2026-12-20T17:00:00+05:30", "Exhibition opening 🖼️",
     ["CITY OF LAKES", "PHOTOGRAPHS 1970-2020", "OPENING: MON 28 DEC, 6:30 PM", "GALLERY AMBAR · LAVELLE ROAD", "FREE"],
     ("City of Lakes photography exhibition", "Art", "2026-12-28T18:30:00+05:30", "Gallery Ambar", "Lavelle Road", 0), None),
    ("p27", "reddit", "2026-12-23T22:00:00+05:30", "Saw this poster at a café, sharing for the frisbee folks",
     ["ULTIMATE FRISBEE", "PICKUP GAMES", "SATURDAY 26/12", "7 AM", "PLAYCOURT 22, BELLANDUR", "₹150"],
     ("Ultimate frisbee pickup games", "Outdoors", "2026-12-26T07:00:00+05:30", "Playcourt 22", "Bellandur", 150), None),
    ("p28", "instagram", "2026-12-26T10:00:00+05:30", "Founders, this one's for you",
     ["BUILD IN PUBLIC", "FOUNDERS MEETUP", "THURSDAY 31 DEC · 5 PM", "HOPS REPUBLIC, WHITEFIELD", "FREE · RSVP"],
     ("Build in public founders meetup", "Meetups", "2026-12-31T17:00:00+05:30", "Hops Republic", "Whitefield", 0), None),
    ("p29", "instagram", "2026-12-24T16:00:00+05:30", "Poster ⬇️ see you there",
     ["BIRYANI TRAIL", "FOOD WALK", "SUN 27 DEC · 12 NOON", "START: SHIVAJINAGAR BUS STAND", "₹950 INCL. TASTINGS"],
     ("Biryani trail food walk", "Food", "2026-12-27T12:00:00+05:30", "Shivajinagar Bus Stand", "Shivajinagar", 950), None),
    ("p30", "instagram", "2026-12-22T09:00:00+05:30", "Bas ek din aur 🎭",
     ["THEATRE", "THE LAST TRAIN TO MYSURU", "WED 23 DEC  7:30 PM", "RED DOOR STUDIO", "CHURCH STREET", "TICKETS ₹450"],
     ("The Last Train to Mysuru (theatre)", "Art", "2026-12-23T19:30:00+05:30", "Red Door Studio", "Church Street", 450), None),
    ("p31", "x", "2026-12-24T18:00:00+05:30", "Poster for Sunday's swap 👇",
     ["BOOK SWAP", "BRING 3, TAKE 3", "SUNDAY 27 DEC 4PM", "MOSS & MORTAR", "BASAVANAGUDI"],
     ("Book swap", "Meetups", "2026-12-27T16:00:00+05:30", "Moss & Mortar", "Basavanagudi", None), None),
    ("p32", "instagram", "2026-12-23T20:00:00+05:30", "Details on the flyer, see you Saturday night ✌️",
     ["DJ NIRA", "B2B", "DJ KOSHA", "SAT 26.12  10PM", "FERMENT LAB, KORAMANGALA", "COVER ₹800"],
     ("DJ Nira b2b DJ Kosha", "Music", "2026-12-26T22:00:00+05:30", "Ferment Lab", "Koramangala", 800), None),
    ("p33", "listing", "2026-12-20T09:00:00+05:30",
     "Lakeside cleanup and picnic\nWhen: Sunday 3 Jan 2027, 7:00 AM\nWhere: Sankey Tank, Sadashivanagar\nEntry: free",
     None, ("Lakeside cleanup and picnic", "Outdoors", "2027-01-03T07:00:00+05:30", "Sankey Tank", "Sadashivanagar", 0), None),
    ("p34", "instagram", "2026-12-24T13:00:00+05:30", "Kids' Christmas craft morning 🎄 tomorrow",
     ["CHRISTMAS CRAFTS FOR KIDS", "FRI 25 DEC · 10:30 AM", "BANYAN COURTYARD, JAYANAGAR", "₹500 PER CHILD"],
     ("Christmas crafts for kids", "Art", "2026-12-25T10:30:00+05:30", "Banyan Courtyard", "Jayanagar", 500), None),
    # ---- Not events
    ("n01", "instagram", "2026-12-24T10:00:00+05:30",
     "What a night that was 🙌 thank you for coming out to The Lumen Room last night, see you at the next one!", None, None, None),
    ("n02", "reddit", "2026-12-23T19:00:00+05:30",
     "Any recommendations for a quiet café in Indiranagar to work from? Need wifi and plug points.", None, None, None),
    ("n03", "reddit", "2026-12-24T08:30:00+05:30",
     "Traffic on ORR near Bellandur is insane today, took me 90 minutes. Rant over.", None, None, None),
    ("n04", "instagram", "2026-12-22T12:00:00+05:30",
     "Our new winter menu is here ☕ come try the jaggery latte at Second Shelf Café, open 8 AM to 10 PM daily.", None, None, None),
    ("n05", "x", "2026-12-24T11:00:00+05:30",
     "Use code XMAS20 for 20% off all pottery kits this week only 🏺 shop link in bio", None, None, None),
    ("n06", "instagram", "2026-12-21T15:00:00+05:30",
     "Run club every Saturday 6 AM at Cubbon Park 🏃 come whenever, no sign ups.", None, None, None),
    ("n07", "reddit", "2026-12-22T21:00:00+05:30",
     "Lost my black umbrella at the Jayanagar metro station yesterday evening, if anyone finds it please DM.", None, None, None),
    ("n08", "instagram", "2026-12-23T10:00:00+05:30",
     "Recap of last weekend's food walk 🍢 swipe for the best bites from Shivajinagar!", None, None, None),
    ("n09", "reddit", "2026-12-24T14:00:00+05:30",
     "We're hiring a barista at Terrace 9 in HSR Layout, full time, apply by DM.", None, None, None),
    ("n10", "instagram", "2026-12-24T12:00:00+05:30", "Merry Christmas from all of us 🎄 closed on 25th, back on 26th!",
     ["MERRY", "CHRISTMAS", "FROM THE KILN & CO FAMILY"], None, None),
    ("n11", "x", "2026-12-24T19:00:00+05:30",
     "Bengaluru weather today is perfect, 22 degrees and sunny. Best city in December.", None, None, None),
    ("n12", "instagram", "2026-12-23T17:00:00+05:30", "Behind the scenes of our photo shoot 📸",
     ["BTS", "WINTER LOOKBOOK 2026"], None, None),
    ("n13", "reddit", "2026-12-24T16:30:00+05:30",
     "Which is better for live music, Indiranagar or Koramangala? Moving to Bangalore next month.", None, None, None),
    ("n14", "instagram", "2026-12-20T13:00:00+05:30",
     "Thanks to everyone who came to the zine workshop on Sunday 🧡 photos up now.", None, None, None),
    ("n15", "x", "2026-12-24T09:30:00+05:30",
     "Selling 2 tickets to a sold out show, DM if interested. Not sure of the date yet, will update.", None, None, None),
    ("n16", "instagram", "2026-12-22T19:30:00+05:30", "Happy hour daily 5 to 8 PM 🍻",
     ["HAPPY HOUR", "EVERY DAY 5-8 PM", "HOPS REPUBLIC"], None, None),
]
# fmt: on


def draw_poster(lines: list[str], path: Path, seed: int) -> None:
    from PIL import Image, ImageDraw, ImageFilter, ImageFont

    rnd = random.Random(seed)
    w, h = 800, 1000
    bgs = [(14, 17, 22), (40, 20, 60), (120, 30, 30), (20, 60, 50), (230, 220, 200)]
    bg = rnd.choice(bgs)
    fg = (20, 20, 20) if sum(bg) > 400 else rnd.choice([(255, 255, 255), (215, 247, 91), (255, 200, 120)])
    img = Image.new("RGB", (w, h), bg)
    d = ImageDraw.Draw(img)
    for _ in range(6):  # some shapes behind the text, as real posters have
        x, y = rnd.randint(0, w), rnd.randint(0, h)
        r = rnd.randint(40, 220)
        shade = tuple(min(255, max(0, c + rnd.randint(-40, 40))) for c in bg)
        d.ellipse([x - r, y - r, x + r, y + r], fill=shade)
    fonts = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed-Bold.ttf",
    ]
    font_path = rnd.choice([f for f in fonts if Path(f).exists()] or [None])
    y = 120
    for i, line in enumerate(lines):
        size = 64 if i < 2 else 40
        font = ImageFont.truetype(font_path, size) if font_path else ImageFont.load_default()
        tw = d.textlength(line, font=font)
        while tw > w - 60 and size > 18:
            size -= 4
            font = ImageFont.truetype(font_path, size) if font_path else ImageFont.load_default()
            tw = d.textlength(line, font=font)
        d.text(((w - tw) / 2, y), line, font=font, fill=fg)
        y += size + rnd.randint(30, 60)
    img = img.rotate(rnd.uniform(-3, 3), expand=False, fillcolor=bg).filter(ImageFilter.GaussianBlur(0.6))
    img.save(path, optimize=True)


def main() -> None:
    (DATA / "posters").mkdir(parents=True, exist_ok=True)
    with open(DATA / "posts.jsonl", "w") as f:
        for i, (pid, platform, posted, caption, poster, label, group) in enumerate(POSTS):
            images = []
            if poster:
                p = DATA / "posters" / f"{pid}.png"
                draw_poster(poster, p, seed=i)
                images.append(f"posters/{pid}.png")
            rec = {
                "id": pid,
                "platform": platform,
                "posted_at": posted,
                "text": caption,
                "images": images,
                "poster_text_truth": "\n".join(poster) if poster else None,
                "label": {"is_event": label is not None}
                | (
                    dict(
                        zip(
                            ("title", "category", "starts_at", "venue_name", "locality", "price_inr"),
                            label,
                            strict=True,
                        )
                    )
                    if label
                    else {}
                ),
                "duplicate_group": group,
                "sample": True,
            }
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(f"wrote {len(POSTS)} posts to {DATA / 'posts.jsonl'}")


if __name__ == "__main__":
    main()
