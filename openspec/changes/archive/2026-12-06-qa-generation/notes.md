# qa-generation: pilot notes

All pilots ran `dndllm qa pilot` on the same 50-document seeded sample (both systems, spread over
D&D entity types and Cosmere chapters), with `ministral-3-text:8b` in the PCC Ollama container on
the RTX 5070 Laptop. Numbers were read from the summary and from counts over the stored replies;
no book text was copied out of `data/`.

## Ollama address

`http://ollama.pcc.localhost` returns Bad Gateway through Traefik and the container publishes no
port, so `configs/qa.yaml` uses the container IP (`http://172.18.0.10:11434`). It changes if the
container is recreated. Commands that reach it must run outside the agent sandbox.

## Template pairs (D&D, no GPU)

- 33,317 pairs: 29,071 train, 4,246 quiz.
- Dropped: 594 value not in text, 408 unparsed fields.
- Most remaining misses are right to drop: God entries never state the pantheon (376), and OCR
  damage in the source text (misread letters and digits in a size, a score, a duration or a list).
- Fixed after the first count: God alignments are written as codes ("NE"), weights as "2lb.".

## Model pairs: four prompt versions

| Version | Change | Kept (all) | Missing quote | Invented number in question | Unsupported fact | s/doc | Full run |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | neutral textbook questions | 132 | 18 | - | 1 | 5.8 | 28.8 h |
| 2 | player voice | 121 | 22 | - | 8 | 6.9 | 34.1 h |
| 3 | "mix the shapes" + question number check | 118 | 15 | 8 | 10 | 6.7 | 33.5 h |
| 4 | one assigned shape per pair | 133 | 16 | 2 | 0 | 4.8 | 23.7 h |

Kept counts include about 37 template pairs from the sample's D&D documents. The quote check also
learned to accept "..."-shortened quotes and to ignore markup asterisks (after version 1: of 18
missing quotes, 3 were fair and about 6 near-verbatim; near-verbatim stays dropped).

Question shapes compared with the sibling repo's 138 evaluation prompts (style only):

| Shape | Eval set | v3 | v4 asked | v4 written |
| --- | --- | --- | --- | --- |
| Plain What / How / Which | 49% | 11% | 52% | 50% |
| My character / I | 22% | 53% | 23% | 23% |
| What happens / If / When | ~15% | 9% | 14% | 16% |
| Can I / Can a | ~2% | 2% | 11% | 11% |
| Game master | 1.5% | 23% | 0% | 0% |

Version 4 followed its assigned shape in 112 of 114 pairs.

## Speed

About 51 output tokens/s, 4.8 s per document; the full run is estimated at about 24 hours of GPU
time. The build resumes from stored replies, so it can run in pieces.
