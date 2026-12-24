# Recall reading, version 2

Forty instruction files of the pilot repositories (one per repository, 25 to 160 lines, taken in turn
from each file type) were read end to end and compared with what grammar 1.1 extracts. None of them had
been read in the pilot or in `recall-v1/`, and none was used to correct the grammar. The reader was a
language model, the one that built the pipeline. No person read them.

- `draw.py`: how the files were drawn (seeded).
- `recall_sheet.txt`: the files, line by line, with the extracted claims.
- `missed.jsonl`: every claim the reading found that was not extracted, with its form; and every
  extracted item that is not a claim about the repository.
- `score.py`, `results.json`: the counts.

| Kind | Found | Missed | Recall of grammar 1.1 (95% Wilson interval) |
|---|---|---|---|
| path | 394 | 63 | 86.2% (82.8 to 89.1) |
| command | 33 | 17 | 66.0% (52.2 to 77.6) |
| version | 14 | 17 | 45.2% (29.2 to 62.2) |

The intervals treat claims as independent; claims of one file are not, so the true uncertainty is
larger. Sixteen of the seventeen missed commands belong to task runners the grammar does not read (`rake`
and `mise`). The largest group of missed paths, 22, are directory trees drawn by indentation alone. 76
extracted items were not claims about the repository; that error is measured properly by the labelling
packet.

These gaps were not closed: the grammar was frozen before this reading.
