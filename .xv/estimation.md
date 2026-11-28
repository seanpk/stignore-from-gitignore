# Estimation guide

One row per harness and model per closed slice. The forecaster appends the rows
when a slice closes; nobody edits a row in place. Anyone may revert a row by
deleting it. `xv record guide-verify` refuses an edited or reordered row.

A forecast uses only rows with the same harness and model.

| slice | closed | harness | model | forecast tokens | actual tokens | gap | forecast usd | actual usd | wall s | shape forecast | shape actual | why |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-11-27-verify | 2026-11-27 | claude | haiku |  | 9486 | no forecast | None | 0.00 | 9 | narrow | narrow | No history meant a null forecast and a $3 first budget; four scenario amendments and send-backs (test-writer 5 passes, maker 4, inspector 4 incl. one stalled at $0.11 left) pushed rounds from 2 to about 4 and the budget up three times to $7.50. |
| 2026-11-27-verify | 2026-11-27 | claude | opus |  | 295990 | no forecast | None | 4.01 | 691 | narrow | narrow | No history meant a null forecast and a $3 first budget; four scenario amendments and send-backs (test-writer 5 passes, maker 4, inspector 4 incl. one stalled at $0.11 left) pushed rounds from 2 to about 4 and the budget up three times to $7.50. |
| 2026-11-27-verify | 2026-11-27 | claude | sonnet |  | 421055 | no forecast | None | 2.51 | 2132 | narrow | narrow | No history meant a null forecast and a $3 first budget; four scenario amendments and send-backs (test-writer 5 passes, maker 4, inspector 4 incl. one stalled at $0.11 left) pushed rounds from 2 to about 4 and the budget up three times to $7.50. |
