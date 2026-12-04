# ViDoRe V3 HR text-only diagnostic (December 3, 2026)

This is a partial, non-official evaluation of the current ME4 pipeline on a Raspberry Pi 5 (Ubuntu 26.04.1 aarch64, Python 3.13.18). It is not a `crb` official run and must not be compared as if it were the benchmark's full multimodal result.

- Source: [ViDoRe V3 HR](https://huggingface.co/datasets/vidore/vidore_v3_hr), CC BY 4.0; credit Loison et al., *ViDoRe V3* (2026), https://arxiv.org/abs/2601.08620. Dataset revision reported by Hugging Face: `0cdf0979f2c5a0fd3e335e6373b9da48a9fe3bc3`. Download time: 2026-12-03 02:29:59 UTC. The fetched local JSON SHA-256 is `edf8434a0d1cb6ba971f0ec0d61073ff97cc17c4d380ea864cb404fb1086270c`. The viewer and converted Parquet endpoints are not pinned to this revision; preserve that downloaded file to reproduce this exact run.
- Corpus: 1,110 page records; 12 had no extractable Markdown. No page images or OCR were used. The existing ZIP ingester indexed batches of at most 400 Markdown pages; their temporary SQLite indexes were merged. The default user index was untouched. The resulting index contained 3,829 chunks.
- Retrieval: first 20 English query IDs with at least one positively labeled page; this is a convenience sample, not random or stratified. Each retrieval scored all chunks with the current production lexical ranker, mapped chunks to pages, deduplicated, and returned up to ten distinct pages. Mean nDCG@10 **36.43/100**, mean Recall@10 **47.59/100**, n=20. The scoring uses linear graded gain and the benchmark's page-level metric definition. Production answering normally uses eight chunks, so retrieval's page top ten is not the identical context selection.
- Answer diagnostic: the first three questions used the real `answer_question` pipeline and configured OpenAI text model. All three produced cited answers; citation overlap with the positively labeled page sets was 1/2, 0/4, and 2/3 cited pages, respectively. None contained the complete normalized reference verbatim; this is a strict substring check, **not accuracy**. A manual comparison found query 2's central explanation agrees with its reference, query 0 omitted the reference's central gap comparison, and query 1 gave a different set of reasons. This informal review did not verify every claim and is not an official judge score.
- No OpenRouter judge, official CRB adapter, token proxy, CRAG, image-based retrieval, confidence interval, or full 318-query HR evaluation was run. The current project's explicit web search is not CRB's offline five-page CRAG `web` mode. OpenAI answer cost was not measured via the benchmark proxy. Do not forward an OpenAI key to an OpenRouter-only proxy.

A standalone evaluator is in `benchmarks/vidore_hr.py`. Commands and notes appear in SETUP.md. Output and dataset are kept in ignored `data/benchmarks/` on the Pi; the model-review JSON includes public benchmark question and answer text and should be handled according to the dataset licence.

## Computer Science retrieval sample

The same text-only, non-official method was applied to [ViDoRe V3 Computer Science](https://huggingface.co/datasets/vidore/vidore_v3_computer_science), CC BY 4.0, Loison et al. The dataset revision reported was `d5cc75883d92e294f0c0fc2662551c9708a06ebc`; fetched 2026-12-03 03:34:31 UTC; downloaded JSON SHA-256 `6007343d55567dc2475b5c0d9f7f69182a0c2940e262b56a7270210d1578f0c7`. Converted endpoints are not pinned; preserve the snapshot. Of 1,360 pages, two had empty Markdown; 3,665 text chunks were indexed. For the first 20 English queries with positive qrels, mean nDCG@10 was **60.35/100** and Recall@10 **67.51/100**. No answer-model calls or judged accuracy were run on this dataset.

## Held-out compound-query regression check (December 4)

On the local Mac, `benchmarks.compound_eval` compared the original ranker against the experimental clause interleaving on English ViDoRe questions containing “and” followed by a question word. These questions are separate from the fictional demo files; they are small convenience samples, not official benchmark scores. Both systems were limited to eight chunks, then deduplicated to pages for nDCG@8 and Recall@8.

| Dataset | Questions | Baseline nDCG@8 / Recall@8 | Experimental nDCG@8 / Recall@8 |
|---|---:|---:|---:|
| HR | 19 | 54.24 / 51.41 | 43.37 / 42.39 |
| Computer Science | 18 | 55.74 / 52.49 | 52.96 / 49.78 |

The experimental method improved the known demo example in one Pi provider test but regressed on both held-out samples. It is therefore disabled by default locally and on the Pi; `ME4_COMPOUND_RETRIEVAL=1` opts in for further evaluation. The initial public commit predates this regression result; this revision makes the safer opt-in change.

## Development/test mixture diagnostic

To examine whether keeping more baseline results helps, `python -m benchmarks.compound_mixture data/benchmarks/vidore_hr_text.json data/benchmarks/vidore_cs_text.json` compared five mixtures using the same public snapshots and eligible questions as above. Sorted questions were assigned alternately to development and test, and pooled development nDCG@8 selected the mixture; ties favor more baseline slots. The baseline used all eight slots; alternatives kept 0, 4, 6 or 7 baseline chunks before filling from clause results. No provider calls were made.

Across 19 pooled development questions the baseline scored nDCG@8 **60.13** and Recall@8 **56.65**, higher nDCG than every tested mixture (the best mixture scored 58.83 / 54.02). The procedure therefore selected the baseline. On the separate nine-question HR test subset, baseline and selected system both scored **51.85 / 48.64**; on the nine-question Computer Science test subset, both scored **47.20 / 45.29**. These are small, previously inspected convenience samples; the test set only checks the selection procedure and cannot prove generalization. No improvement over the baseline was demonstrated, and the experimental interleaving remains opt-in.
