# v2 non-campaign experiment (16 Dec 2026, not in the paper)
Test sets are the paper's exact domain and temporal test splits. All extra data is used for training only.
- Silver positives: 1,744 non-campaign domains with 1–2 usurped labels and at least 50% of their links marked. Negatives: 714 extra deviated and dead domains.
- Snapshot fallback: when the latest archived homepage is empty or an error, use the latest capture that returned HTML (applied to 709 rows).
- Model choice is made on out-of-fold F1 over gold training rows only. Paired bootstrap against the paper's STACK is in compare.json.

| Split | Paper STACK F1 | v2 F1 | Change (95% CI) | Non-campaign recall |
|---|---|---|---|---|
| domain | .864 | .881 | +.014 (-.001 to +.030) | .63 to .72 |
| temporal | .808 | .839 | +.031 (+.010 to +.052) | .67 to .70 |

The fallback alone gives +.023 on the temporal split (CI +.006 to +.041).
In the misses that remain, about 40% look like the original owner's page and about 35% have no usable snapshot. The ceiling is set by the labels and the evidence, not by the model.
