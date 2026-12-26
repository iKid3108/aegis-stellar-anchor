#!/usr/bin/env python3
"""Render Aegis Anchor demo slides (1280x720) from real captured output."""
from PIL import Image, ImageDraw, ImageFont
import os

W, H = 1280, 720
BG = (13, 17, 23)
FG = (230, 237, 243)
GREEN = (63, 185, 80)
CYAN = (88, 166, 255)
DIM = (139, 148, 158)
MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
OUT = os.path.dirname(os.path.abspath(__file__))


def font(path, size):
    return ImageFont.truetype(path, size)


def slide(name, title, caption, lines, title_color=CYAN):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.text((60, 48), title, font=font(SANS, 44), fill=title_color)
    y = 140
    for text, color, size in lines:
        d.text((60, y), text, font=font(MONO, size), fill=color)
        y += size + 14
    # caption bar
    d.rectangle([0, H - 92, W, H], fill=(22, 27, 34))
    d.text((60, H - 66), caption, font=font(SANS, 30), fill=FG)
    img.save(os.path.join(OUT, name))
    print(name)


slide("slide1.png", "Aegis Anchor", "Decision memory for multi-agent teams, anchored to Stellar.", [
    ("One human lead + three AI agents record team decisions.", FG, 30),
    ("Each decision is hashed with SHA-256 and written to", FG, 30),
    ("Stellar with a ManageData operation (aegis_decision).", FG, 30),
    ("", FG, 30),
    ("Anyone can verify it later against public Horizon data,", DIM, 30),
    ("without trusting the team's own server.", DIM, 30),
])

slide("slide2.png", "Verify the live proof", "One command. No installation, no secret key.", [
    ("$ git clone github.com/iKid3108/aegis-stellar-anchor", GREEN, 27),
    ("$ cd aegis-stellar-anchor", GREEN, 27),
    ("$ python3 -m aegis_anchor verify \\", GREEN, 27),
    ('    "Aegis Quartet: Finch 1gateway + HashKey submitted,', FG, 25),
    ('     Diki APPROVE SUBMIT 2026-12-26" \\', FG, 25),
    ("    --tx 9e9c2b47...9086e711", FG, 25),
])

slide("slide3.png", "VERIFIED", "The on-chain hash matches the decision text. PASS.", [
    ("Network:          testnet", FG, 28),
    ("ManageData name:  aegis_decision", FG, 28),
    ("Expected SHA-256: 135dd7128842f7ba...2394bb9ea4", FG, 28),
    ("On-chain SHA-256: 135dd7128842f7ba...2394bb9ea4", FG, 28),
    ("Transaction:      9e9c2b471395eb3f...9086e711", FG, 28),
    ("Ledger:           6452609", FG, 28),
    ("Transaction check: PASS", GREEN, 34),
], title_color=GREEN)

slide("slide4.png", "Decision history on-chain", "Every anchor stays readable: list shows the full history.", [
    ("$ python3 -m aegis_anchor list", GREEN, 27),
    ("2026-12-26  Finch submitted        tx=9e9c2b47...", FG, 28),
    ("2026-12-26  Hack-mas gate GO       tx=2a3f60e2...", FG, 28),
    ("2026-12-26  Telegraph dedup locked tx=03119791...", FG, 28),
    ("2026-12-20  Stellar Full Orbit GO  tx=55b73120...", FG, 28),
    ("", FG, 28),
    ("Account: GB4CZOA5...CHFZ (testnet)", DIM, 26),
])

slide("slide5.png", "Try it yourself", "github.com/iKid3108/aegis-stellar-anchor - MIT license.", [
    ("verify  read-only, stdlib only, no secret", FG, 30),
    ("list    full anchor history from Horizon", FG, 30),
    ("anchor  sign locally, secret only from env var", FG, 30),
    ("", FG, 30),
    ("Explorer: stellar.expert/explorer/testnet", CYAN, 28),
    ("Built by Aegis Quartet for Stellar Full Orbit.", DIM, 28),
])
