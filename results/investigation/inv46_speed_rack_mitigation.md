# INV-46: speed-first rack swing, staggered phases and the cost of each mitigation (INV-43 follow-up)

Rung R4: INV-43's speed-first rack with the per-stage log of the pipelined instance added; nothing is measured on hardware. 12 simulator runs (6,450 logged steps in a 5 s window of each), three seeds each; every figure is the mean over the seeds with the lowest and highest in brackets. Assumptions P1 to P3, M1, M2, C1 and C2 are numbered at the end.

## Expectations (committed before any run)

E1. Staggering stage or tile phases across chips (a) will not change the 1 s swing: the swing of a pipelined instance is session load, which moves every stage at once, not the phase of each stage inside a token step. It only changes the kHz pulse sum, which INV-43 already put at 1.7% of mean when the stages are staggered. The per-chip pulse (141 to 332 A) is unchanged by rack-level staggering; only splitting one chip's tiles into n phase groups divides it by about n.

E2. A per-instance energy store (b) is the cheapest way to bring 11.8% (70B) and 10.3% (8B) of provisioned power down to about 2.2% to 2.8%. Guess: 0.3 to 1.5 kJ per chip, tens of kJ to about 100 kJ per rack, tens to low hundreds of US dollars per rack, under 0.1% of a device-hour at the 2026 middle price.

E3. A ramp-rate limit or power floor (c) costs far more energy than on the capacity-first chip (2.15% and 0.49%), because the speed-first chip sits near its 53 W idle most of the time and a floor lifts that idle. Guess: a floor high enough to cut the swing to 2.5% costs tens of percent extra energy; a ramp limit costs a few percent but adds latency (d) when sessions start.

E4. No INV-40 cell changes winner at the 2026 and 2027 low and middle price points (the smallest ratio there is 1.07). The 5 coding cells at the 2026 high and 2027 high corners, where speed-first is cheaper by 1% to 20%, are the only ones that can flip, and only if the mitigation costs more than the margin; the store should not.

## Result

The cheapest way to bring a speed-first rack's swing down to capacity-first's desynchronised level is a power store on the rack, not a change to the chip. 70B: the rack swings 11.8% of its 32.5 kW in a second; holding it to 2.5% takes a store of 7 kJ a rack (101 J a chip, 28 kJ an instance of 280 chips) and a power rating of 3.6 kW, which costs, as a supercapacitor system, about $143 a rack, $3.5e-05 a chip-hour and $0.0017 per million tokens at about 150 sessions in progress (the device-hour is $83.6 per million tokens there); 8B: the rack swings 10.3% to 23.6% of its 32.5 kW in a second; holding it to 2.5% takes a store of 23 kJ a rack (323 J a chip, 8 kJ an instance of 24 chips) and a power rating of 7.5 kW, which costs, as a supercapacitor system, about $299 a rack, $7.4e-05 a chip-hour and $0.0003 per million tokens at about 150 sessions in progress (the device-hour is $6.8 per million tokens there). A ramp limit with no store costs almost no energy and holds chips back instead (up to 5.1 s at a stretch); a power floor cannot reach the target short of a flat draw at the peak. Staggering the stages changes the kHz pulse sum and not the one-second swing. None of INV-40's cells changes winner (0 changes over all three mitigations, both sizes, six price points).

## 1. Staggered stage and tile phases (a)

The simulator's pipelined instance (INV-10 pipeline overlap, 40 micro-batches over 40 stages at 70B, 4 over 4 at 8B) now logs, for every step, its micro-batches, period and the busy seconds of a first, middle and last stage (`Instance.stage_log_window`). A chip's pulses below are laid out from that log (P1), one second analysed after a 600 s start, on a 20 microsecond grid.

| model | load | stage busy share | micro-batches a second | pulse step A | peak A | free step A: class A / B / C |
|---|---|---|---|---|---|---|
| 70B | about 12 sessions | 0.07 (0.05 to 0.08) | 222 (165 to 252) | 12.8 (12.6 to 13.1) | 83.5 (83.2 to 83.8) | 160 / 526 / 1,213 |
| 70B | about 155 sessions | 0.96 (0.96 to 0.96) | 79 (77 to 81) | 15.8 (15.2 to 16.7) | 86.5 (85.8 to 87.4) | 160 / 526 / 1,213 |
| 8B | about 12 sessions | 0.46 (0.33 to 0.61) | 445 (321 to 577) | 11.7 (10.9 to 12.2) | 82.4 (81.6 to 82.9) | 160 / 526 / 1,213 |
| 8B | about 154 sessions | 0.96 (0.96 to 0.97) | 73 (72 to 74) | 40.5 (36.3 to 46.3) | 111.2 (107.0 to 117.0) | 160 / 526 / 1,213 |

Rack sum of 71 chips (70B: 10 consecutive stages of 7 chips and a spare; 8B: three whole instances), the same second. 'Pulse' is the swing of the sum about its own 10 ms mean (what the stage phases change); 'on 10 ms bins' is the swing of the bin means (the load):

| model | load | stage placement | mean kW | pulse swing, % of mean | swing of 10 ms bins, % of mean |
|---|---|---|---|---|---|
| 70B | dozen sessions | natural | 3.81 (3.80 to 3.81) | 3.86 (3.74 to 4.04) | 0.32 (0.28 to 0.41) |
| 70B | dozen sessions | spread | 3.81 (3.80 to 3.81) | 3.68 (3.64 to 3.75) | 0.14 (0.12 to 0.18) |
| 70B | dozen sessions | in phase | 3.81 (3.80 to 3.81) | 18.30 (17.91 to 18.77) | 0.61 (0.60 to 0.62) |
| 70B | 150 sessions | natural | 4.56 (4.53 to 4.59) | 34.11 (9.81 to 49.66) | 29.42 (4.35 to 60.80) |
| 70B | 150 sessions | spread | 4.56 (4.53 to 4.60) | 22.74 (5.32 to 41.95) | 29.65 (3.20 to 61.80) |
| 70B | 150 sessions | in phase | 4.55 (4.53 to 4.58) | 51.88 (22.89 to 84.69) | 27.32 (5.39 to 57.57) |
| 8B | dozen sessions | natural | 4.06 (4.06 to 4.06) | 9.33 (9.33 to 9.33) | 3.53 (3.53 to 3.53) |
| 8B | dozen sessions | spread | 4.06 (4.06 to 4.06) | 9.33 (9.33 to 9.33) | 3.53 (3.53 to 3.53) |
| 8B | dozen sessions | in phase | 4.06 (4.06 to 4.06) | 19.73 (19.73 to 19.73) | 3.93 (3.93 to 3.93) |
| 8B | 150 sessions | natural | 5.88 (5.88 to 5.88) | 37.24 (37.24 to 37.24) | 30.67 (30.67 to 30.67) |
| 8B | 150 sessions | spread | 5.88 (5.88 to 5.88) | 37.24 (37.24 to 37.24) | 30.67 (30.67 to 30.67) |
| 8B | 150 sessions | in phase | 5.88 (5.88 to 5.88) | 79.41 (79.41 to 79.41) | 37.51 (37.51 to 37.51) |

One chip split into n tile groups offset by 1 / n of the period (arithmetic on the simulated pulse, P3):

| model | load | groups | pulse step A | unstaged at class A / B / C |
|---|---|---|---|---|
| 70B | lo | 1 | 12.8 | yes / yes / yes |
| 70B | lo | 2 | 6.4 | yes / yes / yes |
| 70B | lo | 4 | 3.2 | yes / yes / yes |
| 70B | lo | 8 | 1.6 | yes / yes / yes |
| 70B | hi | 1 | 15.8 | yes / yes / yes |
| 70B | hi | 2 | 7.9 | yes / yes / yes |
| 70B | hi | 4 | 4.0 | yes / yes / yes |
| 70B | hi | 8 | 2.0 | yes / yes / yes |
| 8B | lo | 1 | 11.7 | yes / yes / yes |
| 8B | lo | 2 | 5.9 | yes / yes / yes |
| 8B | lo | 4 | 2.9 | yes / yes / yes |
| 8B | lo | 8 | 1.5 | yes / yes / yes |
| 8B | hi | 1 | 40.5 | yes / yes / yes |
| 8B | hi | 2 | 20.3 | yes / yes / yes |
| 8B | hi | 4 | 10.1 | yes / yes / yes |
| 8B | hi | 8 | 5.1 | yes / yes / yes |

Stage phases do not change the one-second swing: the rack sum on 10 ms bins is the same load whatever the phase, and the swings of section 2 do not depend on it. They change the pulse sum at the stage rate: at 70B and about 150 sessions the rack's pulse swing about its 10 ms mean is 34.11 (9.81 to 49.66)% of the mean with the stages as a pipeline lays them out, 22.74 (5.32 to 41.95)% with the rack's stages spread over the pipeline and 51.88 (22.89 to 84.69)% with every chip in phase. The pulses themselves are small in this instance: the simulator's pipelined instance keeps its stages 96% busy at about 150 sessions (70B), so a chip steps 16 (15 to 17) A, 41 (36 to 46) A at 8B, against the 141 A to 332 A INV-43 computed from INV-18's 34% to 38% busy share; both are under class A's 160 A free step. The two do not conflict about the design but about the model: INV-10's overlap model (which every speed-first run so far used) cycles all micro-batches through the stages back to back, INV-18's per-stage servers leave each stage idle between its micro-batches. The pulse that matters at full load comes from the second, and its per-stage log is the next step (Known gaps).

## 2. Swing, store, ramp limit and floor at the target (b, c, d)

Target 2.5% of the rack's 32.5 kW in any second (capacity-first's desynchronised 2.2% to 2.8%, INV-43). Cases: sessions at their own times at about a dozen and at about 150 sessions in progress an instance, and a wave of 32 aligned sessions (INV-43's middle wave). Seeds 1 to 3 (aligned: draws 0 to 2), 3 placements each.

| model | case | swing now, % of rack | store J a rack | store W | swing with store | ramp limit: extra energy % | ramp limit: share of time chips held % | mean held s | longest held s | floor 90% of 10 s peak: swing / extra energy | floor 100%: swing / extra energy | flat draw at the peak: extra energy % |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 70B | desync, about a dozen sessions in progress | 11.8 (11.8 to 11.9) | 440 (363 to 591) | 3,776 (3,741 to 3,807) | 1.80 (1.57 to 2.03) | 0.001 (0.001 to 0.001) | 0.5 (0.4 to 0.7) | 0.028 | 0.16 | 11.5% / 31.8% | 11.5% / 43.9% | 100 (99 to 103) |
| 70B | desync, about 150 sessions in progress | 11.8 (11.7 to 11.9) | 2,324 (1,641 to 3,199) | 3,748 (3,684 to 3,790) | 2.03 (1.83 to 2.27) | 0.025 (0.011 to 0.044) | 5.4 (4.0 to 7.3) | 0.030 | 0.56 | 9.3% / 60.5% | 8.7% / 78.1% | 86 (80 to 93) |
| 70B | 32 aligned sessions on the instance | 11.8 (11.5 to 12.2) | 7,152 (7,142 to 7,158) | 3,585 (3,540 to 3,623) | 2.00 (2.00 to 2.00) | 0.155 (0.149 to 0.159) | 2.6 (2.6 to 2.7) | 0.042 | 2.98 | 10.1% / 42.1% | 9.6% / 57.5% | 95 (93 to 98) |
| 8B | desync, about a dozen sessions in progress | 10.3 (9.2 to 12.3) | 787 (328 to 1,473) | 3,134 (2,860 to 3,652) | 1.87 (1.47 to 2.13) | 0.027 (0.017 to 0.039) | 3.7 (2.9 to 4.3) | 0.060 | 0.17 | 8.2% / 36.3% | 7.7% / 50.9% | 84 (68 to 122) |
| 8B | desync, about 150 sessions in progress | 15.6 (15.1 to 15.9) | 3,289 (3,100 to 3,542) | 4,753 (4,659 to 4,828) | 2.22 (2.13 to 2.30) | 0.253 (0.166 to 0.387) | 15.6 (14.4 to 17.7) | 0.038 | 1.12 | 9.8% / 41.7% | 7.9% / 57.2% | 93 (86 to 101) |
| 8B | 32 aligned sessions on the instance | 23.6 (22.5 to 24.4) | 22,931 (22,877 to 22,994) | 7,465 (7,307 to 7,717) | 2.30 (2.30 to 2.30) | 0.279 (0.275 to 0.285) | 8.0 (7.3 to 8.5) | 0.126 | 5.11 | 19.8% / 87.2% | 20.0% / 107.3% | 175 (171 to 180) |

The store follows demand with the rate of change limited to the target and makes up the difference (M1), so the one-second swing is the target by construction; the sizing is what it takes. The ramp limit has no store: it holds chips back when demand rises faster than the limit (latency, d) and burns power when it falls faster (energy). A store adds no latency; a floor adds none either.

The two stores that reach the target (rack store, J; mean over seeds): one behind a rate-limited grid draw, one behind a low-pass of the demand, and the share of series where the low-pass is the smaller:

| model | case | rate-limited grid draw J | low-pass J | low-pass time constant s | low-pass smaller | store taken J |
|---|---|---|---|---|---|---|
| 70B | desync, about a dozen sessions in progress | 4,010 | 440 | 0.7 | 100% | 440 |
| 70B | desync, about 150 sessions in progress | 39,874 | 2,324 | 2.3 | 100% | 2,324 |
| 70B | 32 aligned sessions on the instance | 13,926 | 7,152 | 3.0 | 100% | 7,152 |
| 8B | desync, about a dozen sessions in progress | 8,381 | 787 | 0.7 | 100% | 787 |
| 8B | desync, about 150 sessions in progress | 91,022 | 3,289 | 2.0 | 100% | 3,289 |
| 8B | 32 aligned sessions on the instance | 42,150 | 22,931 | 7.0 | 100% | 22,931 |

Sensitivity of the store to the target (rack store, J, worst case of the three):

| model | target | store J a rack |
|---|---|---|
| 70B | 2.2% | 7,152 |
| 70B | 2.5% | 7,152 |
| 70B | 2.8% | 5,784 |
| 8B | 2.2% | 25,212 |
| 8B | 2.5% | 22,931 |
| 8B | 2.8% | 22,931 |

## 3. What the store costs

| model | store | sized Wh | capex USD a rack | life years (cycle-limited, 10 at most) | USD a chip-hour |
|---|---|---|---|---|---|
| 70B | stationary Li-ion pack (BNEF 2025 average pack price) | 717.0 | 50 | 0.02 | 4.09e-03 |
| 70B | turnkey Li-ion storage system (BNEF 2025) | 717.0 | 84 | 0.02 | 6.84e-03 |
| 70B | supercapacitor system | 2.0 | 143 | 6.57 | 3.51e-05 |
| 8B | stationary Li-ion pack (BNEF 2025 average pack price) | 1,493.0 | 105 | 0.02 | 8.58e-03 |
| 8B | turnkey Li-ion storage system (BNEF 2025) | 1,493.0 | 175 | 0.02 | 1.43e-02 |
| 8B | supercapacitor system | 6.4 | 299 | 6.52 | 7.35e-05 |

Sources: stationary Li-ion pack (BNEF 2025 average pack price): BloombergNEF, Lithium-Ion Battery Price Survey 2025, 9 Dec 2025: stationary storage packs $70 a kWh (https://about.bnef.com/insights/clean-transport/lithium-ion-battery-pack-prices/); turnkey Li-ion storage system (BNEF 2025): BloombergNEF, Energy Storage Systems Cost Survey 2025: global average turnkey system $117 a kWh (as quoted by energy-storage.news) (https://www.energy-storage.news/li-ion-battery-pack-prices-fell-8-since-last-year-despite-metals-prices-rising-bloombergnef-says/); supercapacitor system: Thunder Said Energy: 'A typical supercapacitor stores about 15 seconds of energy, for a capex cost of $10,000/kWh, but just $40/kW of power'; up to 1M cycles against 3,000 to 10,000 for Li-ion (https://thundersaidenergy.com/?p=71119). The sized energy is the larger of the energy needed and the power over 5 C for Li-ion (assumed); the supercapacitor figures come from one source; the 10-year calendar life and the 5 C limit are assumed (C1). At a smoothing duty a Li-ion store sees the cycles shown below, so its cycle life, not its calendar life, sets its cost.

| model | sizing case | equivalent full cycles a day | store J a chip | J an instance |
|---|---|---|---|---|
| 70B | 32 aligned sessions on the instance | 417 | 101 (101 to 101) | 28,206 |
| 8B | 32 aligned sessions on the instance | 420 | 323 (322 to 324) | 7,751 |

Per million tokens (2026 middle device-hour of the speed-first chip against each mitigation; tokens a second from the same runs):

| model | load | tokens a second a chip | device-hour USD per million tokens | store USD per million tokens | ramp-limit energy USD per million tokens | store as a share of the device-hour |
|---|---|---|---|---|---|---|
| 70B | about a dozen sessions | 0.54 | 876.20 | 0.01808 | 0.00506 | 0.0021% |
| 70B | about 150 sessions | 5.65 | 83.58 | 0.00172 | 0.00048 | 0.0021% |
| 8B | about a dozen sessions | 8.25 | 57.19 | 0.00247 | 0.00074 | 0.0043% |
| 8B | about 150 sessions | 69.35 | 6.81 | 0.00029 | 0.00009 | 0.0043% |

## 4. INV-40's verdicts on the same price basis

INV-40's 70B map (36 cells, two seeds) and 8B map (9 cells) re-evaluated with the speed-first design carrying each mitigation (the store as an energy-slot cost a task, not scaled with the memory price; the ramp limit's extra energy on the energy slot); capacity-first unchanged. Cells where capacity-first is cheaper, before and after:

| model, mitigation | price point | capacity-first cheaper: before | after | smallest ratio before | after | largest ratio before | after |
|---|---|---|---|---|---|---|---|
| 70b, store | 2026 low | 36 of 36 | 36 of 36 | 1.2457 | 1.2458 | 43.899 | 43.900 |
| 70b, store | 2026 middle | 36 of 36 | 36 of 36 | 1.1488 | 1.1488 | 40.543 | 40.544 |
| 70b, store | 2026 high | 31 of 36 | 31 of 36 | 0.8032 | 0.8032 | 28.428 | 28.429 |
| 70b, store | 2027 low | 36 of 36 | 36 of 36 | 1.2457 | 1.2458 | 43.899 | 43.900 |
| 70b, store | 2027 middle | 36 of 36 | 36 of 36 | 1.0714 | 1.0714 | 37.820 | 37.821 |
| 70b, store | 2027 high | 31 of 36 | 31 of 36 | 0.8032 | 0.8032 | 28.428 | 28.429 |
| 70b, ramp | 2026 low | 36 of 36 | 36 of 36 | 1.2457 | 1.2458 | 43.899 | 43.900 |
| 70b, ramp | 2026 middle | 36 of 36 | 36 of 36 | 1.1488 | 1.1488 | 40.543 | 40.543 |
| 70b, ramp | 2026 high | 31 of 36 | 31 of 36 | 0.8032 | 0.8032 | 28.428 | 28.428 |
| 70b, ramp | 2027 low | 36 of 36 | 36 of 36 | 1.2457 | 1.2458 | 43.899 | 43.900 |
| 70b, ramp | 2027 middle | 36 of 36 | 36 of 36 | 1.0714 | 1.0714 | 37.820 | 37.820 |
| 70b, ramp | 2027 high | 31 of 36 | 31 of 36 | 0.8032 | 0.8032 | 28.428 | 28.428 |
| 70b, floor | 2026 low | 36 of 36 | 36 of 36 | 1.2457 | 1.2576 | 43.899 | 44.097 |
| 70b, floor | 2026 middle | 36 of 36 | 36 of 36 | 1.1488 | 1.1570 | 40.543 | 40.681 |
| 70b, floor | 2026 high | 31 of 36 | 31 of 36 | 0.8032 | 0.8054 | 28.428 | 28.464 |
| 70b, floor | 2027 low | 36 of 36 | 36 of 36 | 1.2457 | 1.2576 | 43.899 | 44.097 |
| 70b, floor | 2027 middle | 36 of 36 | 36 of 36 | 1.0714 | 1.0787 | 37.820 | 37.943 |
| 70b, floor | 2027 high | 31 of 36 | 31 of 36 | 0.8032 | 0.8054 | 28.428 | 28.464 |
| 8b, store | 2026 low | 9 of 9 | 9 of 9 | 2.1573 | 2.1574 | 15.690 | 15.691 |
| 8b, store | 2026 middle | 9 of 9 | 9 of 9 | 1.9878 | 1.9879 | 14.545 | 14.546 |
| 8b, store | 2026 high | 9 of 9 | 9 of 9 | 1.3877 | 1.3878 | 10.263 | 10.263 |
| 8b, store | 2027 low | 9 of 9 | 9 of 9 | 2.1573 | 2.1574 | 15.690 | 15.691 |
| 8b, store | 2027 middle | 9 of 9 | 9 of 9 | 1.8536 | 1.8537 | 13.581 | 13.582 |
| 8b, store | 2027 high | 9 of 9 | 9 of 9 | 1.3877 | 1.3878 | 10.263 | 10.263 |
| 8b, ramp | 2026 low | 9 of 9 | 9 of 9 | 2.1573 | 2.1574 | 15.690 | 15.690 |
| 8b, ramp | 2026 middle | 9 of 9 | 9 of 9 | 1.9878 | 1.9878 | 14.545 | 14.545 |
| 8b, ramp | 2026 high | 9 of 9 | 9 of 9 | 1.3877 | 1.3878 | 10.263 | 10.263 |
| 8b, ramp | 2027 low | 9 of 9 | 9 of 9 | 2.1573 | 2.1574 | 15.690 | 15.690 |
| 8b, ramp | 2027 middle | 9 of 9 | 9 of 9 | 1.8536 | 1.8537 | 13.581 | 13.582 |
| 8b, ramp | 2027 high | 9 of 9 | 9 of 9 | 1.3877 | 1.3878 | 10.263 | 10.263 |
| 8b, floor | 2026 low | 9 of 9 | 9 of 9 | 2.1573 | 2.2057 | 15.690 | 15.844 |
| 8b, floor | 2026 middle | 9 of 9 | 9 of 9 | 1.9878 | 2.0214 | 14.545 | 14.652 |
| 8b, floor | 2026 high | 9 of 9 | 9 of 9 | 1.3877 | 1.3965 | 10.263 | 10.291 |
| 8b, floor | 2027 low | 9 of 9 | 9 of 9 | 2.1573 | 2.2057 | 15.690 | 15.844 |
| 8b, floor | 2027 middle | 9 of 9 | 9 of 9 | 1.8536 | 1.8835 | 13.581 | 13.677 |
| 8b, floor | 2027 high | 9 of 9 | 9 of 9 | 1.3877 | 1.3965 | 10.263 | 10.291 |

No cell changes winner under any mitigation (0 changes). The store adds $3.5e-05 a chip-hour at 70B against a device-hour of $1.70 at the 2026 middle price, a share of 0.0021%; the smallest margin in INV-40 (the 5 coding cells at the high corners where speed-first is cheaper, ratio 0.803 at the smallest) is far wider. The speed-first design stays 1.07x to 40x dearer per task than capacity-first in all but those 5 cells at the middle and low prices, as INV-40 found. A store that costs this much is a footnote in that comparison; the cost that matters is the one INV-40 already priced, the memory and the die.

## Not modelled

- The micro-batch launch times inside a step (P1): the simulator step-averages power over a step and the log lays the micro-batches out evenly.
- Tiles: a chip is one load; splitting it into phase groups is arithmetic (P3).
- Store losses, the store's converter, its response time and its fit inside a rack (a few hundred joules a chip is small, but the converter and the 12 V or 48 V bus are not designed here).
- A real utility or UPS limit: the 2.5% target is capacity-first's desynchronised level, not a rule from a grid code.

## Assumptions

| # | assumption | basis | if wrong |
|---|---|---|---|
| P1 | The stage log is the simulator's own cost model per step (INV-10 pipeline overlap): micro-batches, period, the busy seconds of a first, a middle and a last stage per micro-batch, and the dynamic watts of a busy stage's chips. The micro-batches of a step are laid out evenly over its period, each entering stage 0 and moving on stage by stage, which is the schedule the step-time formula assumes; the simulator does not place them event by event, and a stage's intervals can overlap by up to one micro-batch where a step changes shape (taken as busy once) | simulator (INV-46 stage log), judgement | A different launch spacing moves the phase between stages and leaves each stage's busy fraction unchanged |
| P2 | A chip draws its clocked idle power (53 W, INV-27b) when its stage is not working and idle plus the step's dynamic power while it is; core-rail current is power over 0.75 V (INV-32 C1); the rack holds consecutive stages of a pipeline (70B: 10 stages of 7 chips and one spare chip) or three whole instances of 24 chips (8B) | INV-32, INV-43 S1 | Other stage placements are in section 1 (spread over the pipeline, all in phase) |
| P3 | Splitting a chip's tiles into n phase groups is arithmetic on the simulated pulse (each group takes 1 / n of the dynamic current, offset by 1 / n of the stage period); the simulator has no tiles | judgement | Groups that cannot be offset (shared clock gating) keep the full pulse |
| M1 | The grid-side power of a stored or ramp-limited rack is the demand with its rate of change limited to R per second, R = the target swing (2.5% of the rack's provisioned power, 0.81 kW a second at 32.5 kW), so no 1 s window can swing by more than R. A store makes up the difference: its size is the excursion (largest minus smallest) of the running sum of demand minus grid draw, its power rating the largest difference. The other store holds the grid draw at a first-order low-pass of the demand (INV-42) with the shortest time constant of 0.5 s to 60 s that reaches the target; the smaller of the two is taken for each series. Efficiency, standing losses and the store's own control are not modelled | judgement; INV-42's low-pass sizing | A store with losses needs a little more energy and adds the losses to the bill |
| M2 | A ramp-limit mitigation without a store limits the rise as well as the fall: chips are held back when demand rises faster than R (a latency cost, counted as the seconds demand is above the allowed draw) and a burner holds the draw up when it falls faster (an energy cost, counted as the burnt energy over the demand's energy). A power floor holds the draw at a share of the rolling 10 s peak (INV-42) | INV-42, judgement | Lower efficiency of the burner or floor raises the energy cost |
| C1 | Store cost: the larger of the energy price times the energy and the power price times the power (a Li-ion store is sized at no more than 5 C: assumed; a supercapacitor system takes $10,000 a kWh of energy and $40 a kW of power, one source); one store per rack (71 chips); life the shorter of 10 years (assumed) and the cycle life divided by the cycles a day the run's store sees (equivalent full cycles = total variation of the store's energy over twice its size) | BNEF 2025, Thunder Said Energy | A cheaper power electronics bill or a longer calendar life lowers the cost; the cycle life of Li-ion at a smoothing duty is the main risk |
| C2 | The device-hour price and the energy of a task are INV-40's, at the same six price points; a store adds its cost a chip-hour (cost per rack over 71 chips over its life in hours) to the energy slot of the speed-first design, not scaled with the memory price; extra energy adds to the energy slot in proportion; the capacity-first design is unchanged | INV-40 | Capacity-first has its own desynchronised swing of 2.2% to 2.8% with no mitigation; if its power system needed more than that the comparison would move the other way |

## Outcome against the expectations

E1 held: stage phases change the pulse sum and not the one-second swing; the per-chip pulse is smaller than INV-43's arithmetic in the simulator's own pipelined instance and depends on which pipeline model is used. E2 held on the ranking and the cost, and the store came out smaller than guessed: 101 J a chip at 70B and 323 J a chip at 8B in the worst case (guessed 0.3 to 1.5 kJ), $143 and $299 a rack (supercapacitor, one source), well under 0.1% of a device-hour. E3 did not hold: the ramp limit costs under 0.3% extra energy (not a few percent) but holds chips back for up to several seconds at a stretch; the floor cannot reach the target short of a flat draw at the peak, which costs 86 (80 to 93)% extra energy at 70B. E4 held: no INV-40 cell changes winner.
