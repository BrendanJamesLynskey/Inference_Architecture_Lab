# INV-43: memory-rail regulator staging, the speed-first rack and per-instance session draws (INV-42 follow-ups, RQ-29)

Rung R4: INV-42's step model and rack sums with three additions; nothing is measured on hardware. Rail voltages are cited where a public page was found and marked assumed where not. Assumptions N1 to N6, D1, D2, S1 and S2 are numbered at the end. 148 new simulator runs (capdraw: 120, speedburst: 18, speedsteady: 6, speedsteadyhi: 4).

## Result

Memory-rail staging: Yes, at a 12 V regulator (class A), and only for microseconds. The largest tool-wait release seen on the memory rail is 75.9 A on one 1.1 V supply, against the 55.9 A a class A regulator takes unstaged over a 1 us edge: it needs a staged ramp of 2.48 us (0.0 us at class B, 0.0 us at class C, which take it unstaged), costing 0.1033 mJ a release and 0.0083% of a 30 ms token's time. Read as two supplies, the 1.1 V VDDC share (45.5 A) needs 1.97 us at class A, and the 0.4 V VDDQL (83.5 A: the same watts at 2.75 times the amps, a 9.6 mV dynamic band and a fall slew of 5 phases x 0.4 V over 150 nH) needs 6.26 us at class A and 1.08 us at class B, none at class C. The end-of-prefill step on VDDQL (83.0 A) needs 6.22 us at class A and the standing-to-full-bandwidth envelope (112.9 A) 8.46 us. The core rail's release at the same instant (41.44 to 51.88 A) needs none on any class. The ramp is slew-limited on VDDQL, so +-5% tolerance or half the decoupling changes it little (6.26 and 6.26 us at class A); +-5% removes the need on the single 1.1 V supply. A ramp this short fits inside a tool wait, so the cost is a regulator choice (class B or C, or a staged-ramp command in the memory controller), not time. Values found on 7 Dec 2026 change little: VDDQ is 1.1 V and the 0.4 V supply is VDDQL (JESD238A), and a driver-only share on it cuts its step from 83.5 A to 16 A but leaves 6.0 microseconds at class A; the HBM3E upper limit of +7%, if usable as release headroom, removes the need on the single 1.1 V supply (as +-5% does) and leaves VDDQL at 6.3 microseconds at class A. Every figure is first order (INV-27b B16); the VDDQL value and the VDDQ value are cited (N2); the split of memory energy between the supplies, the VDDQL tolerance and VPP are assumed, and the HBM3E range of -3% to +7% is second-hand (N3).

Speed-first rack: Speed-first: 70b desynchronised, 11.8 sessions in progress per instance: 11.8% of the 32.5 kW rack, and with 155.0 in progress: 11.88%; 8b desynchronised, 11.6 sessions in progress per instance: 10.28% of the 32.5 kW rack, and with 154.2 in progress: 17.14%. Aligned waves: 70b 8 aligned sessions on the instance: 10.78% of the 32.5 kW rack (91.96% of its mean 3.81 kW); 70b 32 aligned sessions on the instance: 11.52% of the 32.5 kW rack (94.98% of its mean 3.95 kW); 70b 128 aligned sessions on the instance: 11.02% of the 32.5 kW rack (80.84% of its mean 4.43 kW); 8b 8 aligned sessions on the instance: 20.6% of the 32.5 kW rack (170.7% of its mean 3.91 kW); 8b 32 aligned sessions on the instance: 21.6% of the 32.5 kW rack (163.46% of its mean 4.3 kW); 8b 128 aligned sessions on the instance: 21.22% of the 32.5 kW rack (126.42% of its mean 5.45 kW).

Per-instance draws: Corrected figures: with a session draw per instance the first-minute swing of an every-instance wave is 70b k = 1: 23.8%, 70b k = 4: 23.8%, 70b k = 8: 23.8%, 8b k = 1: 25.8%, 8b k = 4: 25.8%, 8b k = 8: 25.8% of 44.4 kW (the start step does not depend on the draws), and the after-two-minutes figure falls from 70b: [12.5, 7.76, 6.12], 8b: [11.56, 9.38, 8.66] (k = 1, 4, 8) to 70b: [5.1, 4.16, 2.82], 8b: [5.1, 3.98, 3.8] percent of 44.4 kW. k = 1 has only 12 distinct sessions (one per draw), so its later figures are still partly shared (D1).

RQ-29 wording: RQ-29's contradiction clause reads 'rack swings exceed 30% of rack power at a sub-agent fan-out of 8 or less'. It has two readings. Provisioned power: the share of the rack's 44.4 kW board limit that the power system is built for; carried power: the share of the mean power the loaded rack actually draws (about 11 kW). With per-instance draws, over fan-outs of 8 or fewer sessions the largest 1 s swing is 9.06% of provisioned power (not met: under 30%) and 42.36% of carried power (met: over 30%). The expectation text committed earlier is unchanged.

## 1. Memory-rail regulator staging

Rail voltages (HBM3 and HBM3E):

| rail | status | source | link |
|---|---|---|---|
| HBM3 and HBM3E core supply (VDDC), 1.1 V | cited | Synopsys, What Designers Need to Know About HBM3: 'HBM3 decreases the core voltage to 1.1V compared to HBM2E's 1.2V core voltage'; Siemens EDA, HBM3E and HBM4 IC design guide (24 Apr 2026): 'Core voltage drops to 1.05V from 1.1V in HBM3/3e' (HBM4) | https://www.synopsys.com/designware-ip/technical-bulletin/hbm3-ip-dwtb.html |
| HBM3 I/O supply (VDDQ) 1.1 V and Tx driver supply (VDDQL) 0.4 V | cited | JEDEC JESD238A (HBM3, 2023), feature list, read from the public preview pages (read 7 Dec 2026): 'I/O voltage 1.1 V, Tx driver voltage 0.4 V' and 'DRAM core voltage 1.1 V, independent of I/O voltage'; the power-up text names the four supplies VDDC, VDDQ, VDDQL and VPP. The lab's 0.4 V memory supply is therefore VDDQL; VDDQ is at 1.1 V | https://www.jedec.org/standards-documents/docs/jesd238a |
| IO signalling swing, 0.4 V | cited | Synopsys, same page: 'reduces the IO signaling down to 400mV from HBM2E's 1.2V'; a JEDEC press release describes 0.4 V low-swing signalling on the host interface | https://www.businesswire.com/news/home/20220127005320/en |
| VPP (wordline pump), 1.8 V | assumed (the value is in the JESD238A recommended-DC-operating-condition table, which the public preview does not include; no other page read states it for HBM3) | JESD238A preview names VPP as a supply (it must ramp no later than VDDC and VDDQ and stay above them) but gives no value | https://www.jedec.org/standards-documents/docs/jesd238a |
| Tolerance of the HBM rails, +-3% | the staged times keep +-3% (INV-27b B13). Found for HBM3E core and IO at 1.1 V only as a range, 1.067 V to 1.177 V (-3% and +7%), quoted second-hand; none found for VDDQL or VPP | Olgun et al., Understanding the Power Consumption of Modern High Bandwidth Memory, arXiv 2610.14244 (9 Oct 2026), section 6.2: 'within HBM3E's specified supply voltage range (1.067 V - 1.177 V)', citing JESD238; the paper does not say which of VDDC or VDDQ the range applies to | https://arxiv.org/pdf/2610.14244 |

The memory supplies of the capacity-first chip (4 HBM3e stacks; M1 to M3 of INV-42, N1 to N5 here):

| supply | Vout | share of memory power | full-scale A | phases | decoupling allowance mF | tolerance window mV | dynamic band mV |
|---|---|---|---|---|---|---|---|
| single 1.1 V supply | 1.1 | 1.0 | 128.3 | 4 | 3.21 | 66.0 | 26.4 |
| VDDC 1.1 V | 1.1 | 0.6 | 77.0 | 3 | 1.92 | 66.0 | 26.4 |
| VDDQL 0.4 V | 0.4 | 0.4 | 141.1 | 5 | 3.53 | 24.0 | 9.6 |

Step sizes (amps on the single 1.1 V supply, as INV-42 defines them; over the capacity-first cells of INV-42):

| event | median, lowest cell A | median, highest cell A | largest seen A | cells | events |
|---|---|---|---|---|---|
| decode_to_idle_wait | 63.31 | 75.61 | 75.89 | 7 | 184 |
| prefill_to_decode | 36.14 | 61.16 | 75.45 | 8 | 1234 |
| wake_into_prefill | 1.91 | 52.41 | 75.67 | 7 | 184 |
| envelope (standing to full bandwidth) | 102.6 | 102.6 | 102.6 | 0 | 0 |

Staging of the tool-wait release (decode to idle) by supply and regulator class: free step is the largest release a class takes unstaged over a 1 microsecond edge within the dynamic band; staged is the shortest ramp that keeps the excursion within the band:

| size | supply | class | step A | free step A | needs staging | staged ramp us | unstaged needs mF | has mF | energy per release mJ | % of a 30 ms token |
|---|---|---|---|---|---|---|---|---|---|---|
| median, lowest cell | single 1.1 V supply | A | 63.3 | 55.9 | yes | 1.6 | 3.93 | 3.21 | 0.0558 | 0.0053 |
| median, lowest cell | single 1.1 V supply | B | 63.3 | 186.5 | no | 0.0 | 0.24 | 3.21 | 0.0 | 0.0 |
| median, lowest cell | single 1.1 V supply | C | 63.3 | 1000.0 | no | 0.0 | 0.02 | 3.21 | 0.0 | 0.0 |
| median, lowest cell | VDDC 1.1 V | A | 38.0 | 36.5 | yes | 1.18 | 2.05 | 1.92 | 0.0247 | 0.0039 |
| median, lowest cell | VDDC 1.1 V | B | 38.0 | 127.5 | no | 0.0 | 0.15 | 1.92 | 0.0 | 0.0 |
| median, lowest cell | VDDC 1.1 V | C | 38.0 | 1000.0 | no | 0.0 | 0.01 | 1.92 | 0.0 | 0.0 |
| median, lowest cell | VDDQL 0.4 V | A | 69.6 | 23.5 | yes | 5.22 | 23.01 | 3.53 | 0.0727 | 0.0174 |
| median, lowest cell | VDDQL 0.4 V | B | 69.6 | 80.4 | no | 0.0 | 2.47 | 3.53 | 0.0 | 0.0 |
| median, lowest cell | VDDQL 0.4 V | C | 69.6 | 1000.0 | no | 0.0 | 0.07 | 3.53 | 0.0 | 0.0 |
| median, highest cell | single 1.1 V supply | A | 75.6 | 55.9 | yes | 2.46 | 5.3 | 3.21 | 0.1022 | 0.0082 |
| median, highest cell | single 1.1 V supply | B | 75.6 | 186.5 | no | 0.0 | 0.29 | 3.21 | 0.0 | 0.0 |
| median, highest cell | single 1.1 V supply | C | 75.6 | 1000.0 | no | 0.0 | 0.03 | 3.21 | 0.0 | 0.0 |
| median, highest cell | VDDC 1.1 V | A | 45.4 | 36.5 | yes | 1.95 | 2.74 | 1.92 | 0.0486 | 0.0065 |
| median, highest cell | VDDC 1.1 V | B | 45.4 | 127.5 | no | 0.0 | 0.17 | 1.92 | 0.0 | 0.0 |
| median, highest cell | VDDC 1.1 V | C | 45.4 | 1000.0 | no | 0.0 | 0.02 | 1.92 | 0.0 | 0.0 |
| median, highest cell | VDDQL 0.4 V | A | 83.2 | 23.5 | yes | 6.24 | 31.88 | 3.53 | 0.1038 | 0.0208 |
| median, highest cell | VDDQL 0.4 V | B | 83.2 | 80.4 | yes | 1.07 | 3.83 | 3.53 | 0.0178 | 0.0036 |
| median, highest cell | VDDQL 0.4 V | C | 83.2 | 1000.0 | no | 0.0 | 0.09 | 3.53 | 0.0 | 0.0 |
| largest seen | single 1.1 V supply | A | 75.9 | 55.9 | yes | 2.48 | 5.33 | 3.21 | 0.1033 | 0.0083 |
| largest seen | single 1.1 V supply | B | 75.9 | 186.5 | no | 0.0 | 0.29 | 3.21 | 0.0 | 0.0 |
| largest seen | single 1.1 V supply | C | 75.9 | 1000.0 | no | 0.0 | 0.03 | 3.21 | 0.0 | 0.0 |
| largest seen | VDDC 1.1 V | A | 45.5 | 36.5 | yes | 1.97 | 2.75 | 1.92 | 0.0492 | 0.0066 |
| largest seen | VDDC 1.1 V | B | 45.5 | 127.5 | no | 0.0 | 0.17 | 1.92 | 0.0 | 0.0 |
| largest seen | VDDC 1.1 V | C | 45.5 | 1000.0 | no | 0.0 | 0.02 | 1.92 | 0.0 | 0.0 |
| largest seen | VDDQL 0.4 V | A | 83.5 | 23.5 | yes | 6.26 | 32.1 | 3.53 | 0.1045 | 0.0209 |
| largest seen | VDDQL 0.4 V | B | 83.5 | 80.4 | yes | 1.08 | 3.86 | 3.53 | 0.018 | 0.0036 |
| largest seen | VDDQL 0.4 V | C | 83.5 | 1000.0 | no | 0.0 | 0.09 | 3.53 | 0.0 | 0.0 |

The other events (end of prefill, wake into prefill, the envelope step) on the same supplies:

| event | supply | class | step A | free step A | needs staging | staged ramp us | energy mJ |
|---|---|---|---|---|---|---|---|
| prefill_to_decode | single 1.1 V supply | A | 75.5 | 55.9 | yes | 2.45 | 0.1016 |
| prefill_to_decode | single 1.1 V supply | B | 75.5 | 186.5 | no | 0.0 | 0.0 |
| prefill_to_decode | single 1.1 V supply | C | 75.5 | 1000.0 | no | 0.0 | 0.0 |
| prefill_to_decode | VDDC 1.1 V | A | 45.3 | 36.5 | yes | 1.94 | 0.0483 |
| prefill_to_decode | VDDC 1.1 V | B | 45.3 | 127.5 | no | 0.0 | 0.0 |
| prefill_to_decode | VDDC 1.1 V | C | 45.3 | 1000.0 | no | 0.0 | 0.0 |
| prefill_to_decode | VDDQL 0.4 V | A | 83.0 | 23.5 | yes | 6.22 | 0.1033 |
| prefill_to_decode | VDDQL 0.4 V | B | 83.0 | 80.4 | yes | 1.06 | 0.0177 |
| prefill_to_decode | VDDQL 0.4 V | C | 83.0 | 1000.0 | no | 0.0 | 0.0 |
| wake_into_prefill | single 1.1 V supply | A | 75.7 | 55.9 | yes | 2.46 | 0.1025 |
| wake_into_prefill | single 1.1 V supply | B | 75.7 | 186.5 | no | 0.0 | 0.0 |
| wake_into_prefill | single 1.1 V supply | C | 75.7 | 1000.0 | no | 0.0 | 0.0 |
| wake_into_prefill | VDDC 1.1 V | A | 45.4 | 36.5 | yes | 1.95 | 0.0488 |
| wake_into_prefill | VDDC 1.1 V | B | 45.4 | 127.5 | no | 0.0 | 0.0 |
| wake_into_prefill | VDDC 1.1 V | C | 45.4 | 1000.0 | no | 0.0 | 0.0 |
| wake_into_prefill | VDDQL 0.4 V | A | 83.2 | 23.5 | yes | 6.24 | 0.1039 |
| wake_into_prefill | VDDQL 0.4 V | B | 83.2 | 80.4 | yes | 1.07 | 0.0178 |
| wake_into_prefill | VDDQL 0.4 V | C | 83.2 | 1000.0 | no | 0.0 | 0.0 |
| envelope (standing to full bandwidth) | single 1.1 V supply | A | 102.6 | 55.9 | yes | 3.5 | 0.1974 |
| envelope (standing to full bandwidth) | single 1.1 V supply | B | 102.6 | 186.5 | no | 0.0 | 0.0 |
| envelope (standing to full bandwidth) | single 1.1 V supply | C | 102.6 | 1000.0 | no | 0.0 | 0.0 |
| envelope (standing to full bandwidth) | VDDC 1.1 V | A | 61.6 | 36.5 | yes | 2.8 | 0.0947 |
| envelope (standing to full bandwidth) | VDDC 1.1 V | B | 61.6 | 127.5 | no | 0.0 | 0.0 |
| envelope (standing to full bandwidth) | VDDC 1.1 V | C | 61.6 | 1000.0 | no | 0.0 | 0.0 |
| envelope (standing to full bandwidth) | VDDQL 0.4 V | A | 112.9 | 23.5 | yes | 8.46 | 0.1911 |
| envelope (standing to full bandwidth) | VDDQL 0.4 V | B | 112.9 | 80.4 | yes | 1.69 | 0.0382 |
| envelope (standing to full bandwidth) | VDDQL 0.4 V | C | 112.9 | 1000.0 | no | 0.0 | 0.0 |

For comparison the core rail's tool-wait release (median 41.44 to 51.88 A, INV-42) stages in 0.0 us at class A, 0.0 us at class B, 0.0 us at class C (INV-32's regulator model); both rails release at the same instant, so the release is the longer of the two ramps.

Sensitivity of the largest tool-wait release (N3 and N5), staged ramp in us at class A, B, C:

| case | supply | step A | class A | class B | class C |
|---|---|---|---|---|---|
| as assumed (+-3%, 25 uF per A) | single 1.1 V supply | 75.9 | 2.48 | 0.0 | 0.0 |
| as assumed (+-3%, 25 uF per A) | VDDQL 0.4 V | 83.5 | 6.26 | 1.08 | 0.0 |
| tolerance +-5% | single 1.1 V supply | 75.9 | 0.0 | 0.0 | 0.0 |
| tolerance +-5% | VDDQL 0.4 V | 83.5 | 6.26 | 0.0 | 0.0 |
| half the decoupling allowance | single 1.1 V supply | 75.9 | 2.59 | 0.0 | 0.0 |
| half the decoupling allowance | VDDQL 0.4 V | 83.5 | 6.26 | 1.25 | 0.0 |
| upper limit +7% as release headroom (HBM3E range) | single 1.1 V supply | 75.9 | 0.0 | 0.0 | 0.0 |
| upper limit +7% as release headroom (HBM3E range) | VDDQL 0.4 V | 83.5 | 6.26 | 0.0 | 0.0 |
| driver-only share on the 0.4 V supply (7.7%) | VDDQL 0.4 V, 7.7% share | 16.0 | 5.99 | 1.02 | 0.0 |

Yes, at a 12 V regulator (class A), and only for microseconds. The largest tool-wait release seen on the memory rail is 75.9 A on one 1.1 V supply, against the 55.9 A a class A regulator takes unstaged over a 1 us edge: it needs a staged ramp of 2.48 us (0.0 us at class B, 0.0 us at class C, which take it unstaged), costing 0.1033 mJ a release and 0.0083% of a 30 ms token's time. Read as two supplies, the 1.1 V VDDC share (45.5 A) needs 1.97 us at class A, and the 0.4 V VDDQL (83.5 A: the same watts at 2.75 times the amps, a 9.6 mV dynamic band and a fall slew of 5 phases x 0.4 V over 150 nH) needs 6.26 us at class A and 1.08 us at class B, none at class C. The end-of-prefill step on VDDQL (83.0 A) needs 6.22 us at class A and the standing-to-full-bandwidth envelope (112.9 A) 8.46 us. The core rail's release at the same instant (41.44 to 51.88 A) needs none on any class. The ramp is slew-limited on VDDQL, so +-5% tolerance or half the decoupling changes it little (6.26 and 6.26 us at class A); +-5% removes the need on the single 1.1 V supply. A ramp this short fits inside a tool wait, so the cost is a regulator choice (class B or C, or a staged-ramp command in the memory controller), not time. Values found on 7 Dec 2026 change little: VDDQ is 1.1 V and the 0.4 V supply is VDDQL (JESD238A), and a driver-only share on it cuts its step from 83.5 A to 16 A but leaves 6.0 microseconds at class A; the HBM3E upper limit of +7%, if usable as release headroom, removes the need on the single 1.1 V supply (as +-5% does) and leaves VDDQL at 6.3 microseconds at class A. Every figure is first order (INV-27b B16); the VDDQL value and the VDDQ value are cited (N2); the split of memory energy between the supplies, the VDDQL tolerance and VPP are assumed, and the HBM3E range of -3% to +7% is second-hand (N3).

## 2. Speed-first rack

A rack of 71 speed-first chips (458.0 W board limit each, 32.5 kW provisioned; idle 53.0 W) built as INV-42's capacity-first rack is, from simulated instance traces (S1). A wave of F sessions starts together on the instance, every instance of the rack (one 70B instance spans four racks, all in step; the 8B rack holds three instances of 24 chips). Mean of 5 random placements.

| model | case | sessions per chip | mean rack kW | 1 s swing, % of mean | 1 s swing, % of 32.5 kW | largest 0.1 s step, % of mean | 0.1 to 20 Hz rms, % of mean |
|---|---|---|---|---|---|---|---|
| 70b | desynchronised, 11.8 sessions in progress per instance |  | 3.81 | 100.88 | 11.8 | 67.22 | 3.89 |
| 70b | desynchronised, 155.0 sessions in progress per instance |  | 4.24 | 90.94 | 11.88 | 79.68 | 10.21 |
| 70b | 8 aligned sessions on the instance | 0.029 | 3.81 | 91.96 | 10.78 | 71.58 | 2.55 |
| 70b | 32 aligned sessions on the instance | 0.114 | 3.95 | 94.98 | 11.52 | 86.34 | 6.28 |
| 70b | 128 aligned sessions on the instance | 0.457 | 4.43 | 80.84 | 11.02 | 70.16 | 9.38 |
| 8b | desynchronised, 11.6 sessions in progress per instance |  | 3.94 | 84.96 | 10.28 | 57.5 | 4.33 |
| 8b | desynchronised, 154.2 sessions in progress per instance |  | 5.33 | 104.2 | 17.14 | 59.18 | 12.03 |
| 8b | 8 aligned sessions on the instance | 0.338 | 3.91 | 170.7 | 20.6 | 124.82 | 5.05 |
| 8b | 32 aligned sessions on the instance | 1.352 | 4.3 | 163.46 | 21.6 | 133.98 | 9.86 |
| 8b | 128 aligned sessions on the instance | 5.408 | 5.45 | 126.42 | 21.22 | 89.38 | 11.75 |

The same rows beside the capacity-first rack at equal sessions per chip (every instance hit at once, per-instance draws; 44.4 kW rack):

| model | chip | sessions aligned | sessions per chip | mean rack kW | 1 s swing, % of mean | 1 s swing, % of the rack's provisioned power |
|---|---|---|---|---|---|---|
| 70b | capacity-first | 23 | 0.324 | 5.6 | 188.34 | 23.8 |
| 70b | capacity-first | 92 | 1.296 | 9.34 | 113.04 | 23.8 |
| 70b | capacity-first | 184 | 2.592 | 10.81 | 97.6 | 23.8 |
| 70b | speed-first | 8 on the instance | 0.029 | 3.81 | 91.96 | 10.78 |
| 70b | speed-first | 32 on the instance | 0.114 | 3.95 | 94.98 | 11.52 |
| 70b | speed-first | 128 on the instance | 0.457 | 4.43 | 80.84 | 11.02 |
| 8b | capacity-first | 71 | 1.0 | 4.77 | 240.06 | 25.8 |
| 8b | capacity-first | 284 | 4.0 | 7.58 | 151.1 | 25.8 |
| 8b | capacity-first | 568 | 8.0 | 9.81 | 116.78 | 25.8 |
| 8b | speed-first | 8 on the instance | 0.338 | 3.91 | 170.7 | 20.6 |
| 8b | speed-first | 32 on the instance | 1.352 | 4.3 | 163.46 | 21.6 |
| 8b | speed-first | 128 on the instance | 5.408 | 5.45 | 126.42 | 21.22 |

Per-chip pulses (S2): the instance is step-averaged in the simulator, so the pulses at the stage rate are added analytically. A chip works 34% to 38% of a token step at about 1.3 kHz (70B):

| model | phase | busy fraction | average dynamic W | pulse step A | pulse peak A | % of the limit current | class A free A | class B free A | class C free A |
|---|---|---|---|---|---|---|---|---|---|
| 70b | decode, batch that fits | 0.34 | 40.2 | 157.5 | 228.1 | 41.0 | 160.2 | 525.9 | 1213.4 |
| 70b | decode, batch that fits | 0.38 | 40.2 | 140.9 | 211.6 | 38.0 | 160.2 | 525.9 | 1213.4 |
| 70b | decode, 1 sequence | 0.34 | 84.6 | 331.7 | 402.3 | 72.2 | 160.2 | 525.9 | 1213.4 |
| 70b | decode, 1 sequence | 0.38 | 84.6 | 296.8 | 367.4 | 66.0 | 160.2 | 525.9 | 1213.4 |
| 8b | decode, batch that fits | 0.34 | 34.9 | 137.0 | 207.7 | 37.3 | 160.2 | 525.9 | 1213.4 |
| 8b | decode, batch that fits | 0.38 | 34.9 | 122.6 | 193.2 | 34.7 | 160.2 | 525.9 | 1213.4 |
| 8b | decode, 1 sequence | 0.34 | 46.9 | 183.8 | 254.5 | 45.7 | 160.2 | 525.9 | 1213.4 |
| 8b | decode, 1 sequence | 0.38 | 46.9 | 164.5 | 235.1 | 42.2 | 160.2 | 525.9 | 1213.4 |

Rack sum of 71 chips pulsing at 1.3 kHz (70B decode batch, 0.05 ms bins over 20 ms): staggered over the stages: mean 6.61 kW, peak to peak 0.11 kW (1.7% of mean); all in phase: mean 6.61 kW, peak to peak 7.92 kW (119.7% of mean).

Speed-first: 70b desynchronised, 11.8 sessions in progress per instance: 11.8% of the 32.5 kW rack, and with 155.0 in progress: 11.88%; 8b desynchronised, 11.6 sessions in progress per instance: 10.28% of the 32.5 kW rack, and with 154.2 in progress: 17.14%. Aligned waves: 70b 8 aligned sessions on the instance: 10.78% of the 32.5 kW rack (91.96% of its mean 3.81 kW); 70b 32 aligned sessions on the instance: 11.52% of the 32.5 kW rack (94.98% of its mean 3.95 kW); 70b 128 aligned sessions on the instance: 11.02% of the 32.5 kW rack (80.84% of its mean 4.43 kW); 8b 8 aligned sessions on the instance: 20.6% of the 32.5 kW rack (170.7% of its mean 3.91 kW); 8b 32 aligned sessions on the instance: 21.6% of the 32.5 kW rack (163.46% of its mean 4.3 kW); 8b 128 aligned sessions on the instance: 21.22% of the 32.5 kW rack (126.42% of its mean 5.45 kW).

## 3. Per-instance session draws

INV-42 shared ten session draws over the instances of a rack; here every instance takes its own (D1). Every instance hit at once, INV-42 against per-instance draws (mean of 5 placements; the swing is the largest max-minus-min over 1 s of the 10 ms rack series):

| model | k per instance | instances hit | distinct instance traces | 1 s swing, % of 44.4 kW: INV-42 | per-instance | first minute: INV-42 | per-instance | after two minutes: INV-42 | per-instance | 1 s swing, % of mean: INV-42 | per-instance |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 70b | 1 | 23 | 12 | 23.8 | 23.8 | 23.8 | 23.8 | 12.5 | 5.1 | 212.58 | 188.34 |
| 70b | 4 | 23 | 23 | 23.8 | 23.8 | 23.8 | 23.8 | 7.76 | 4.16 | 113.24 | 113.04 |
| 70b | 8 | 23 | 23 | 23.8 | 23.8 | 23.8 | 23.8 | 6.12 | 2.82 | 96.86 | 97.6 |
| 8b | 1 | 71 | 12 | 25.8 | 25.8 | 25.8 | 25.8 | 11.56 | 5.1 | 251.62 | 240.06 |
| 8b | 4 | 71 | 71 | 25.8 | 25.8 | 25.8 | 25.8 | 9.38 | 3.98 | 152.14 | 151.1 |
| 8b | 8 | 71 | 71 | 25.8 | 25.8 | 25.8 | 25.8 | 8.66 | 3.8 | 116.18 | 116.78 |

Fan-out table with per-instance draws (the largest swing over the placements of F aligned sessions, k x M = F, other instances loaded):

| model | F aligned sessions | worst placement (per-instance) | % of mean: INV-42 | per-instance | % of 44.4 kW: INV-42 | per-instance |
|---|---|---|---|---|---|---|
| 70b | 1 | k=1, M=1 | 10.06 | 10.08 | 2.56 | 2.58 |
| 70b | 2 | k=1, M=2 | 11.28 | 12.36 | 2.78 | 3.06 |
| 70b | 4 | k=1, M=4 | 21.12 | 20.9 | 4.94 | 4.92 |
| 70b | 8 | k=1, M=8 | 43.7 | 42.36 | 9.12 | 9.06 |
| 70b | 16 | k=1, M=16 | 107.22 | 101.5 | 16.94 | 16.96 |
| 70b | 32 | k=4, M=8 | 37.32 | 37.08 | 8.98 | 9.0 |
| 70b | 64 | k=4, M=16 | 74.4 | 75.46 | 16.76 | 16.96 |
| 70b | 128 | k=8, M=16 | 67.6 | 67.8 | 17.1 | 16.86 |
| 8b | 1 | k=1, M=1 | 10.88 | 10.44 | 2.64 | 2.52 |
| 8b | 2 | k=1, M=2 | 10.5 | 10.86 | 2.5 | 2.62 |
| 8b | 4 | k=1, M=4 | 11.04 | 11.12 | 2.64 | 2.68 |
| 8b | 8 | k=1, M=8 | 17.28 | 16.08 | 3.92 | 3.64 |
| 8b | 16 | k=1, M=16 | 31.12 | 31.84 | 6.56 | 6.8 |
| 8b | 32 | k=4, M=8 | 17.12 | 15.9 | 4.06 | 3.72 |
| 8b | 64 | k=4, M=16 | 28.84 | 28.46 | 6.54 | 6.44 |
| 8b | 128 | k=8, M=16 | 27.84 | 27.56 | 6.6 | 6.56 |

Desynchronised reference with the steady runs as before (D2), INV-42 against this analysis (the placements are redrawn):

| model | sessions in progress per instance | 1 s swing, % of mean | 1 s swing, % of 44.4 kW |
|---|---|---|---|
| 70b | 11.0 | 9.28 | 2.42 |
| 70b | 12.1 | 8.58 | 2.22 |
| 70b | 12.9 | 9.52 | 2.5 |
| 8b | 10.4 | 11.7 | 2.8 |
| 8b | 11.7 | 10.06 | 2.44 |
| 8b | 12.1 | 10.48 | 2.56 |

Mitigations of INV-42 re-run with per-instance draws (70B, k = 8, all instances aligned; baseline swing 97.3% of mean, 23.8% of 44.4 kW, against 97.8% and 23.8% in INV-42):

```
{
 "case": "70b, k = 8, all 23 instances aligned",
 "firmware_ramp_limit": [
  {
   "ramp_down_pct_of_mean_per_s": 50,
   "swing_1s_pct_mean": 97.3,
   "swing_1s_pct_rack": 23.8,
   "energy_overhead_pct": 0.09
  },
  {
   "ramp_down_pct_of_mean_per_s": 20,
   "swing_1s_pct_mean": 97.1,
   "swing_1s_pct_rack": 23.8,
   "energy_overhead_pct": 0.28
  },
  {
   "ramp_down_pct_of_mean_per_s": 10,
   "swing_1s_pct_mean": 96.8,
   "swing_1s_pct_rack": 23.8,
   "energy_overhead_pct": 0.58
  },
  {
   "ramp_down_pct_of_mean_per_s": 5,
   "swing_1s_pct_mean": 96.3,
   "swing_1s_pct_rack": 23.8,
   "energy_overhead_pct": 1.08
  },
  {
   "ramp_down_pct_of_mean_per_s": 2,
   "swing_1s_pct_mean": 95.3,
   "swing_1s_pct_rack": 23.8,
   "energy_overhead_pct": 2.15
  }
 ],
 "firmware_floor": [
  {
   "floor_pct_of_10s_peak": 50,
   "swing_1s_pct_mean": 97.3,
   "swing_1s_pct_rack": 23.8,
   "energy_overhead_pct": 0.0
  },
  {
   "floor_pct_of_10s_peak": 70,
   "swing_1s_pct_mean": 97.3,
   "swing_1s_pct_rack": 23.8,
   "energy_overhead_pct": 0.0
  },
  {
   "floor_pct_of_10s_peak": 90,
   "swing_1s_pct_mean": 96.9,
   "swing_1s_pct_rack": 23.8,
   "energy_overhead_pct": 0.49
  }
 ],
 "staggered_starts": [
  {
   "spread_s": 0.0,
   "swing_1s_pct_mean": 97.5,
   "swing_1s_pct_rack": 23.8,
   "added_first_token_s_mean": 0.0,
   "added_first_token_s_max": 0.0
  },
  {
   "spread_s": 1.0,
   "swing_1s_pct_mean": 97.47,
   "swing_1s_pct_rack": 23.8,
   "added_first_token_s_mean": 0.5,
   "added_first_token_s_max": 1.0
  },
  {
   "spread_s": 5.0,
   "swing_1s_pct_mean": 38.3,
   "swing_1s_pct_rack": 9.3,
   "added_first_token_s_mean": 2.5,
   "added_first_token_s_max": 5.0
  },
  {
   "spread_s": 20.0,
   "swing_1s_pct_mean": 17.4,
   "swing_1s_pct_rack": 4.17,
   "added_first_token_s_mean": 10.0,
   "added_first_token_s_max": 20.0
  },
  {
   "spread_s": 60.0,
   "swing_1s_pct_mean": 14.73,
   "swing_1s_pct_rack": 3.47,
   "added_first_token_s_mean": 30.0,
   "added_first_token_s_max": 60.0
  }
 ],
 "start_ramp_cap": [
  {
   "cap_pct_of_rack_per_s": 20,
   "ramp_s": 1.2,
   "added_first_token_s_mean": 0.6
  },
  {
   "cap_pct_of_rack_per_s": 10,
   "ramp_s": 2.4,
   "added_first_token_s_mean": 1.2
  },
  {
   "cap_pct_of_rack_per_s": 5,
   "ramp_s": 4.8,
   "added_first_token_s_mean": 2.4
  },
  {
   "cap_pct_of_rack_per_s": 2,
   "ramp_s": 11.9,
   "added_first_token_s_mean": 6.0
  }
 ],
 "rack_storage": [
  {
   "lowpass_s": 1.0,
   "storage_j_per_chip": 157.0,
   "vs_gb300_65j": 2.4
  },
  {
   "lowpass_s": 5.0,
   "storage_j_per_chip": 778.0,
   "vs_gb300_65j": 12.0
  },
  {
   "lowpass_s": 10.0,
   "storage_j_per_chip": 1527.0,
   "vs_gb300_65j": 23.5
  },
  {
   "lowpass_s": 30.0,
   "storage_j_per_chip": 3485.0,
   "vs_gb300_65j": 53.6
  }
 ]
}
```

Corrected figures: with a session draw per instance the first-minute swing of an every-instance wave is 70b k = 1: 23.8%, 70b k = 4: 23.8%, 70b k = 8: 23.8%, 8b k = 1: 25.8%, 8b k = 4: 25.8%, 8b k = 8: 25.8% of 44.4 kW (the start step does not depend on the draws), and the after-two-minutes figure falls from 70b: [12.5, 7.76, 6.12], 8b: [11.56, 9.38, 8.66] (k = 1, 4, 8) to 70b: [5.1, 4.16, 2.82], 8b: [5.1, 3.98, 3.8] percent of 44.4 kW. k = 1 has only 12 distinct sessions (one per draw), so its later figures are still partly shared (D1).

## 4. RQ-29, the contradiction clause

RQ-29's contradiction clause reads 'rack swings exceed 30% of rack power at a sub-agent fan-out of 8 or less'. It has two readings. Provisioned power: the share of the rack's 44.4 kW board limit that the power system is built for; carried power: the share of the mean power the loaded rack actually draws (about 11 kW). With per-instance draws, over fan-outs of 8 or fewer sessions the largest 1 s swing is 9.06% of provisioned power (not met: under 30%) and 42.36% of carried power (met: over 30%). The expectation text committed earlier is unchanged.

## Not modelled

- Circuit-level simulation of the memory rails: every staged time is a first-order deficit-charge figure (INV-27b B16), tens of percent either way.
- The VPP rail: its current is small (an assumed 1.8 V charge pump), and its tolerance was not found; it is not staged here.
- The core and memory regulators sharing one input bus and their interaction when both release at once: the two staged ramps are taken as simultaneous and the longer is the release time.

## Assumptions

| # | assumption | basis | if wrong |
|---|---|---|---|
| N1 | The memory rail is taken first as one 1.1 V supply for the whole stack (INV-42 M1) and then as two supplies: VDDC at 1.1 V carrying 60% of the memory dynamic and standing power, and VDDQ at 0.4 V carrying 40% (INV-42 M2 split; the standing power is split the same way) | INV-42 M1 and M2 | A different split moves the two rails' currents in proportion |
| N2 | The 0.4 V supply is JEDEC's VDDQL (the Tx driver supply; JESD238A): cited. How much of the memory energy sits on it is not: the 40% of INV-42 M2 puts all IO energy on it and is an upper bound, since JEDEC puts the IO circuits on a 1.1 V VDDQ. At 0.4 V the same watts are 2.75 times the amps of a 1.1 V rail | JEDEC JESD238A (supplies); judgement (the split) | A driver-only share of 7.7% (the interposer wire energy in an HBM2 model, 0.3 of 3.92 pJ per bit, O'Connor et al., MICRO 2017) is in the sensitivity table: the 0.4 V step falls from 83.5 A to 16 A but the class A staged time barely moves (6.0 against 6.3 microseconds), because the ramp is slew-limited |
| N3 | Tolerance +-3% on every HBM rail and the INV-27b B13 split of the window (20% DC accuracy, ripple and ageing; 40% load-line; 40% dynamic excursion): 26 mV dynamic at 1.1 V, 9.6 mV at 0.4 V | INV-27b B13; HBM3E range -3% and +7% second-hand (arXiv 2610.14244) | +-5% widens the dynamic band by two thirds and shortens every staged time; the +7% upper limit, if usable for a release overshoot, is in the sensitivity table |
| N4 | Regulators are INV-27b's three classes (A: 12 V buck, 150 nH per phase, 150 kHz; B: trans-inductor, 30 nH, 500 kHz; C: 48 V current multiplier, 1,000 A per microsecond) at the same amps per phase as the core rail (32.8 A); the output voltage sets the fall slew (phases x Vout / L), so a 0.4 V rail falls 2.75 times slower than a 1.1 V rail | INV-27b B15, B16 | A regulator sized with more phases per ampere shortens every staged time in proportion |
| N5 | Decoupling allowance 25 microfarads per ampere of the rail's full-scale current, as the core rail (INV-27b B18); an HBM rail shares the interposer and package with the die, so this is generous for the IO rail, which has the smallest allowance in watts | INV-27b B18, judgement | Half the allowance doubles the staged time |
| N6 | An unstaged release is a 1 microsecond edge (INV-32 C6); a staged release is the shortest linear ramp the regulator and decoupling take within the dynamic band (INV-27b B16, first-order, not a circuit simulation) | INV-27b, INV-32 | A slower natural edge shortens every staged time |
| D1 | Per-instance session draws: every burst run of the simulator takes its own random order of the 40 parent tasks of the sub-agent preset (seeded by the draw number; sub-agents stay with their parents); a run holds two instances, both logged, and a rack of N instances takes N distinct instance traces without replacement from the 2 x draws logged (70B: 24 for 23 instances; 8B: 72 for 71; k = 1: 12 draws and one instance each, so each trace serves two instances at 70B and six at 8B) | simulator, judgement | A larger pool only removes the k = 1 repeats |
| D2 | The desynchronised background (steady runs) is as INV-42: three seeds and a random offset into a long trace per instance; the sessions of one instance are therefore at a different point in a shared stream, not the same sessions at the same time | INV-42 R3 | Steady runs with their own seed per instance would remove the shared stream |
| S1 | Speed-first chip: INV-32's speed-first design (1 GiB SRAM + 1 HBM3e stack, idle 53 W, board limit 458 W); an instance is 280 chips at 70B and 24 at 8B, one pipelined instance, logged as one step-averaged block per step (INV-32 C3); every chip of the instance carries the same step-average power. A 71-chip rack is 71 chips of one 70B instance (the instance spans four racks, all in step) or three instances of 24 chips at 8B (24, 24, 23) | INV-32 C3, simulator | A staggered stage-by-stage start would damp the first steps of a wave by about the pipeline fill time |
| S2 | Per-chip pulses: a chip is busy for a share of each token step equal to the busiest stage's busy fraction (34% to 38% at 70B, INV-18) and idles between pulses at the clocked idle current; the pulse repeats at the stage rate, about 1.3 kHz at 70B (INV-32). The pulse's dynamic current is the step's average dynamic current over the busy fraction. Chips of one pipeline run at staggered phases (a stage works on a different micro-batch), so the rack sum has the step average; the worst case is all chips in phase | INV-32, INV-18 | A shallower pipeline has fewer stages, a lower rate and longer pulses |
