# THE WORLD IN ONE DAY — Thursday 3 December 2026
[![make.fun · news-image-20261203](https://make.fun/badge/news-image-20261203.svg)](https://make.fun/bounty/news-image-20261203?utm_source=github&utm_medium=readme&utm_campaign=news-image-20261203)
[![rank](https://make.fun/badge/news-image-20261203/zairzuab/news-image-20261203-v4/rank.svg)](https://make.fun/bounty/news-image-20261203/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=news-image-20261203)
[![reward](https://make.fun/badge/news-image-20261203/zairzuab/news-image-20261203-v4/reward.svg)](https://make.fun/bounty/news-image-20261203?utm_source=github&utm_medium=readme&utm_campaign=news-image-20261203)

Bounty: https://make.fun/bounty/news-image-20261203

An original cream-paper illustrated daily, composed for one specific day rather than a rolling news digest. The edition uses 13 numbered drawn scenes, 25 single-line briefs, a six-number strip, a dated day strip, a schematic world map and pin key, source/status labels and a red-framed date-check box. The date is the dominant typography. All drawings are editorial schematics, not photographs or reconstructions of specific buildings.

## Run

    MAKEFUN_OUTPUT_DIR=out python3 -I -S main.py

The default destination is `/output/entry.png`. Runtime uses Python standard library only, with two bundled Liberation Serif TrueType fonts. No packages, network, external command, system font, clock or random input is required. The program draws and encodes a 1024 by 1024 PNG itself.

## Sources and qualifications

The directly authored `NEWS_RESEARCH.md` records every printed story and its date distinction. It reuses the supplied v3 ledger, with only the six specifically authorised number checks. Source-index evidence inherited from v3 is not represented as fresh publisher-body verification. Unconfirmed figures are not printed. Nepal's declaration concerns August floods; economic figures refer to their stated earlier measurement periods. Indonesia's rare-earth valuation remains an attributed presidential claim. Europa Clipper's 20:14 UTC assist remains planned, not completed.

The preliminary +2°C analysis is excluded as December 2, so the climate scene instead covers the December 3 WMO El Nino outlook. The authorised India check supports the 550→850 constitutional seat ceiling, which must not be confused with the existing elected strength of 543. The scene also preserves the 33% women's reservation, delimitation and intended 2029 rollout. The day strip does not invent missing event timestamps.

The six-number strip prints four Kyiv mall deaths, India's 550→850 seat ceiling, 181,000 weekly US initial claims, 4,902 Gaza families affected according to the emergency committee, 3,915 Nepal missing people legally declared dead after August floods, and the $8.7 billion Argentina copper approval. These are not six additional stories: every number is keyed to one of the 38 reports.

## Verification and handoff

Local execution results and any remaining checks are reported in `HANDOFF.md`. Set `MAKEFUN_LAYOUT_AUDIT=1` to write native glyph-ink bounds beside the PNG. Rendering refuses text-ink collisions or off-canvas lettering. These mechanical tests are not a server judge score, transcript-gate pass or claim of thumbnail readability. Parent visual review, transcript bundling, publication and submission are deliberately separate. This build does not submit or pay fees.

Publication allowlist: `main.py`, `NEWS_RESEARCH.md`, `README.md`, `LICENSE`, `.makefun/owner.json`, `fonts/OFL.txt` and the two `.ttf` files. `HANDOFF.md` is the requested local handoff. Keep `out/`, verification output directories, previews and audit JSON outside the entry snapshot; the program regenerates the image at runtime.

The original program and artwork are MIT licensed. The unmodified Liberation fonts retain their SIL Open Font License 1.1 notices in `fonts/OFL.txt`.
