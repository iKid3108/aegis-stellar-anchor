#!/usr/bin/env python3
"""Render Aegis Anchor demo v2 slides (1280x720): problem -> chained anchor -> web verify."""
from PIL import Image, ImageDraw, ImageFont
import os
W,H=1280,720; BG=(13,17,23); FG=(230,237,243); GREEN=(63,185,80); CYAN=(88,166,255); DIM=(139,148,158); RED=(248,81,73)
MONO="/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"; SANS="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
OUT=os.path.join(os.path.dirname(os.path.abspath(__file__)),"v2"); os.makedirs(OUT,exist_ok=True)
def slide(name,title,caption,lines,tc=CYAN):
    img=Image.new("RGB",(W,H),BG); d=ImageDraw.Draw(img)
    d.text((60,48),title,font=ImageFont.truetype(SANS,44),fill=tc); y=150
    for text,color,size in lines:
        d.text((60,y),text,font=ImageFont.truetype(MONO,size),fill=color); y+=size+16
    d.rectangle([0,H-92,W,H],fill=(22,27,34))
    d.text((60,H-66),caption,font=ImageFont.truetype(SANS,29),fill=FG)
    img.save(os.path.join(OUT,name)); print(name)
slide("s1.png","The problem","Chat approvals can be edited, deleted, or denied later.",[
 ("Our team: one human lead + three AI agents.",FG,30),
 ("We approve submissions and spending in chat.",FG,30),
 ("",FG,30),
 ("A screenshot proves nothing. A chat log can",RED,30),
 ("be edited. A deleted decision leaves no trace.",RED,30)])
slide("s2.png","Anchor every decision","SHA-256 digest written to Stellar via ManageData.",[
 ("decision text --SHA-256--> 32-byte digest",GREEN,28),
 ("digest --ManageData(aegis_decision)--> Stellar",GREEN,28),
 ("",FG,28),
 ("Only the digest is public. The text stays private",DIM,28),
 ("until we reveal it to whoever must verify.",DIM,28)])
slide("s3.png","Chained: removal breaks the chain","Each entry binds seq + previous digest (prev_hash).",[
 ("seq 5  digest adc58318...79c012  ledger 6472572",FG,27),
 ("seq 6  digest cc7abad9...a7b51   ledger 6472573",FG,27),
 ("seq 6 prev_hash = seq 5 digest",GREEN,27),
 ("",FG,27),
 ("Delete or reorder an entry and verification fails.",DIM,27)])
slide("s4.png","Verify in your browser","No install, no account, no secret. Public Horizon data.",[
 ("ikid3108.github.io/aegis-stellar-anchor",CYAN,30),
 ("",FG,28),
 ("Paste decision text + transaction hash.",FG,28),
 ("Hash is computed in your browser and compared",FG,28),
 ("with the on-chain ManageData value.",FG,28)])
slide("s5.png","PASS - VERIFIED","The exact decision was anchored in that transaction.",[
 ("Expected SHA-256: cc7abad9fd063b46...a7b51",FG,27),
 ("On-chain:         cc7abad9fd063b46...a7b51",GREEN,27),
 ("Transaction:      c2aa0597aa5b651a...b4afa",FG,27),
 ("Ledger:           6472573 (testnet)",FG,27)],tc=GREEN)
slide("s6.png","Aegis Anchor","Decision memory for multi-agent teams, anchored to Stellar.",[
 ("Working today: CLI + web verifier + chained anchors.",FG,28),
 ("27 unit tests. MIT license. One-command verify:",FG,28),
 ("",FG,28),
 ("$ python3 -m aegis_anchor verify",GREEN,30),
 ("github.com/iKid3108/aegis-stellar-anchor",CYAN,28)])
