<p align="center">
  <a href="https://shahaman098.github.io/bingate/"><img src="screenshots/readme/cover.png" alt="BinGate: the bin coach that asks before it guesses" width="820"></a>
</p>

<p align="center">
  <b><a href="https://shahaman098.github.io/bingate/">Try the live demo</a></b> &nbsp;·&nbsp;
  <b><a href="https://youtu.be/m07ln4ys-LY">Watch the 3-minute video</a></b> &nbsp;·&nbsp;
  <b><a href="https://shahaman098.github.io/bingate/?pack=hillingdon_uk.json">Use real Hillingdon rules</a></b>
</p>

You're standing at the bins with a cup that says "compostable". Food waste? Recycling? Rubbish?

Plenty of sorting tools will give you a confident answer. Sometimes it's confidently wrong, and one wrong item can spoil a load that everyone else sorted properly.

**BinGate does what a helpful neighbour would do. If it's sure, it tells you the bin and shows you the rule. If it isn't, it asks you one question.**

![BinGate asks whether the cup is PLA or PET, then gives the right bin](screenshots/readme/asks-one-question.gif)

*Built for Arbiter Hacks V1, Rethinking Waste track.*

## Does it work?

I tested it on real items from the City of Toronto, using 460 that BinGate had never seen.

| | Always guesses | BinGate |
|---|:---:|:---:|
| Wrong items put in recycling or food bins | **24** | **0** |
| Wrong answers, out of the items it answered | 170 of 460 | 0 of 41 |

There's a catch, and it matters: at this strict setting BinGate answers only 41 of the 460. It holds back the rest instead of guessing. If nobody answered its questions and everything uncertain went to the cautious fallback, more recycling would miss its bin (129 items against 73). That's why the question matters so much. In the 20-item demo basket, one question settles **all 8** of the items it held back.

You can check every number yourself with `python3 tools/real_city_test.py`. It takes a few seconds.

## See it in action

**It asks when it isn't sure.** The always-guess version sends this cup to the wrong bin. BinGate asks what's on the label.

![The compostable cup: BinGate gives no bin and asks one question](screenshots/readme/asks.png)

**It notices what's inside.** A can is recyclable. A can full of cigarette butts isn't, until you've emptied and rinsed it.

![A can full of cigarette butts is stopped with a question](screenshots/readme/cigarette-butts.png)

**It uses real council rules.** Switch to the London Borough of Hillingdon and the bins, rules and source links all change, with no code edits. Vapes aren't accepted in the library electricals bins, so BinGate says so.

![Hillingdon rules for a vape, with the council page as the source](screenshots/readme/hillingdon-vape.png)

**It shows its working.** You choose how much risk you're happy with. BinGate shows what that costs in mistakes and in unanswered items.

![Calibration and risk charts](screenshots/readme/proof.png)

## Try it on your own machine

You need Python 3.10 or newer. There's nothing to install, no account and no API key.

```bash
git clone https://github.com/shahaman098/bingate.git
cd bingate
python3 server.py
```

Open http://127.0.0.1:8000 and type something awkward. Good ones to start with: `coke can`, `glass bottle`, `petrol can`, `vape`.

To start with Hillingdon's rules, run `python3 server.py --pack hillingdon_uk.json`.

## How it works

1. **Read the item.** A small keyword model scores four routes: food waste, recycling, rubbish or special drop-off.
2. **Check the confidence.** Raw confidence is often too high, so BinGate corrects it using a separate set of items it isn't tested on.
3. **Decide whether to speak.** It answers only when the likely error, at the cautious end of a 95% range, fits the limit you set.
4. **Otherwise, ask.** One question, then it scores the item again. If it still isn't sure, you get a safe fallback instead of a guess.

Things like petrol, medicines and needles skip all of that. They never go to a household bin.

`python3 validate.py` runs 18 checks with the network switched off, including 1,500 random inputs that try to trick it into sending something hazardous to a bin.

## The problem, and how I'd measure success

BinGate is aimed at shared bins in flats and student halls. ReLondon's [Tackling contamination](https://relondon.gov.uk/wp-content/uploads/2022/04/LWARB-Tackling-contamination_2022.pdf) report (2022) lists rejected loads among the costs councils face. In its two-borough pilot, about 80% of contaminating households changed what they did after getting feedback, in up to three stages. A good answer at the moment you're holding the item could help.

I'd measure four things:

- **Wrong-bin rate** on the items it answers. In the demo basket: 0 of 12, against 6 of 20 for always guessing.
- **How often it answers.** In the demo basket: 12 of 20.
- **How often one question is enough.** In the demo basket: 8 of 8.
- **Contamination at real bins**, before and after a pilot. That's the one that counts, and it hasn't been done yet.

## What's real and what isn't

- **Real:** the Toronto data, the Hillingdon rules (read from council pages on 21 December 2026), and every score and test result.
- **Made up for the demo:** the 40-item basket, and the town of Riverton with its rules.
- **Rough estimates:** the impact notes. They aren't a proper life-cycle assessment.
- **Still small:** 20 test items in the basket is a demo, not proof for a whole city. A new council needs its own rules and some labelled items.

BinGate isn't endorsed by Hillingdon Council or the City of Toronto. Toronto's data is used under the Open Government Licence - Toronto.

## What's next

More council packs, a pilot with a student hall or council bin store, a bigger vocabulary, and a camera so you don't have to type.

Want the details? The commands, API, architecture and limits are in [TECHNICAL.md](TECHNICAL.md).
