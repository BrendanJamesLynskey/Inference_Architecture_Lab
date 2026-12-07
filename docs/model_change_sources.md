# Model changes since 2024 that a fixed-function design would have had to follow (sources read directly)

Read for the page /before-tape-out. Each entry was read on its arXiv abstract page on 7 December 2026; the date is the date of the first version shown on that page. Only what the abstract says is used.

| First version | Paper | URL | What the abstract says (quoted) | What it changes for a fixed datapath |
|---|---|---|---|---|
| 8 January 2024 | Mixtral of Experts | https://arxiv.org/abs/2401.04088 | "each layer is composed of 8 feedforward blocks (i.e. experts)"; "a router network selects two experts to process the current state" | A dense-only feed-forward datapath; routing and weight residency |
| 7 May 2024 | DeepSeek-V2: A Strong, Economical, and Efficient Mixture-of-Experts Language Model | https://arxiv.org/abs/2405.04434 | "reduces the KV cache by 93.3%" (against the same authors' 67B model) | Attention datapath, KV format and KV sizing |
| 27 December 2024 | DeepSeek-V3 Technical Report | https://arxiv.org/abs/2412.19437 | "671B total parameters with 37B activated for each token"; "adopts Multi-head Latent Attention (MLA) and DeepSeekMoE architectures" | Router, expert count, attention form |
| 25 March 2025 | Gemma 3 Technical Report | https://arxiv.org/abs/2503.19786 | "increasing the ratio of local to global attention layers, and keeping the span on local attention short"; "reduce the KV-cache memory that tends to explode with long context" | A uniform attention span; KV per layer |

Four model families in about fifteen months changed the attention form, the expert count or the KV size. A design that hard-wired any one of them would have had to change with the next.
