# New York Knicks research

[Browse the studies on NSL Analytics](https://www.nslanalytics.com/knicks/)

These 30 exploratory studies cover 29 Knicks games through December 23, 2026. Each brief starts with a coaching question, shows the evidence against the first impression and identifies a practical next check. None establishes that a change will improve results.

[Study 000 · How reliable are the game logs?](https://www.nslanalytics.com/knicks/000/)

## Player development

- [PD03 · Should Anunoby change his finish at the rim?](https://www.nslanalytics.com/knicks/pd03/)
- [PD01 · Does Bridges shoot fewer threes after a miss?](https://www.nslanalytics.com/knicks/pd01/)
- [PD02 · Should Towns shoot immediately after an offensive rebound?](https://www.nslanalytics.com/knicks/pd02/)
- [PD04 · Does Hart help teammates rebound?](https://www.nslanalytics.com/knicks/pd04/)
- [PD05 · How well does Brunson escape a trap?](https://www.nslanalytics.com/knicks/pd05/)
- [PD06 · Should Towns reset after missing a free throw?](https://www.nslanalytics.com/knicks/pd06/)
- [PD07 · Should Brunson take fewer floaters?](https://www.nslanalytics.com/knicks/pd07/)
- [PD08 · Should the Knicks call a play to get Bridges a touch?](https://www.nslanalytics.com/knicks/pd08/)
- [PD09 · Should Anunoby attack after a steal?](https://www.nslanalytics.com/knicks/pd09/)
- [PD10 · Should Hart look for a return pass?](https://www.nslanalytics.com/knicks/pd10/)
- [PD11 · Should Brunson spend more time on passing or ball control?](https://www.nslanalytics.com/knicks/pd11/)
- [PD12 · Where can Towns cut down on offensive fouls?](https://www.nslanalytics.com/knicks/pd12/)
- [PD13 · Where should Hart take his next 100 practice threes?](https://www.nslanalytics.com/knicks/pd13/)
- [PD14 · Which shooting fouls should Anunoby review first?](https://www.nslanalytics.com/knicks/pd14/)
- [PD15 · Does Bridges need a warm-up before checking back in?](https://www.nslanalytics.com/knicks/pd15/)

## Team strategy

- [TS06 · Should the Knicks answer a three with a three?](https://www.nslanalytics.com/knicks/ts06/)
- [TS01 · After an offensive rebound, shoot or pass?](https://www.nslanalytics.com/knicks/ts01/)
- [TS02 · Should the first play after a substitution change?](https://www.nslanalytics.com/knicks/ts02/)
- [TS03 · Should the Knicks retreat sooner after a second miss?](https://www.nslanalytics.com/knicks/ts03/)
- [TS04 · Are the Knicks repeating the same play too often?](https://www.nslanalytics.com/knicks/ts04/)
- [TS05 · Who covers the break when a cutter misses?](https://www.nslanalytics.com/knicks/ts05/)
- [TS07 · Who gets the ball after a block?](https://www.nslanalytics.com/knicks/ts07/)
- [TS08 · How often do the Knicks give the ball back after a steal?](https://www.nslanalytics.com/knicks/ts08/)
- [TS09 · When does a two-for-one buy another shot?](https://www.nslanalytics.com/knicks/ts09/)
- [TS10 · When should the Knicks call timeout to stop a run?](https://www.nslanalytics.com/knicks/ts10/)
- [TS11 · Do free-throw box-outs need their own drill?](https://www.nslanalytics.com/knicks/ts11/)
- [TS12 · When should the bench flag the team foul count?](https://www.nslanalytics.com/knicks/ts12/)
- [TS13 · Who should play when Brunson sits?](https://www.nslanalytics.com/knicks/ts13/)
- [TS14 · Which shooters belong on the scouting card?](https://www.nslanalytics.com/knicks/ts14/)
- [TS15 · Who should receive the inbound when a foul is likely?](https://www.nslanalytics.com/knicks/ts15/)

## Analysis and tests

The [analysis directory](lekhi-knicks/Research/Data/) contains the scoring audit, league comparisons, sensitivity checks and tests. The three study groups use `league_review.py`, `second_series.py` and `third_series.py`. Run `python3 -B -m unittest discover` from that directory with NumPy available. Reproducing the analyses requires the frozen local inputs. The game logs, film and working notes stay outside this repository.
