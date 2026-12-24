# How Yupana was built

I built Yupana during ForgeHacks, starting on the evening of Dec 20, 2026. The first commit, [d1fba52](https://github.com/EstebanAnez/yupana/commit/d1fba52), holds only the spec, the metric definitions and the agent configuration. Everything after it was written during the hackathon.

I led the build and directed a team of coding agents (Claude Code). My job was to decide what to build and in what order, write the rules, read every result, and say no when something did not hold up. This page is the record of how that went, taken from the git log, [PROGRESS.md](PROGRESS.md) and [DECISIONS.md](DECISIONS.md).

## In short: builders in parallel, reviewers who read it cold

- **Several coding agents built parts at the same time.** Each got one narrow piece and the same rules. In the first milestone the data generator, the database views and checks, the metrics and the order risk were built side by side and landed together ([5125824](https://github.com/EstebanAnez/yupana/commit/5125824), [436ea1d](https://github.com/EstebanAnez/yupana/commit/436ea1d), [1a473c8](https://github.com/EstebanAnez/yupana/commit/1a473c8), [2485928](https://github.com/EstebanAnez/yupana/commit/2485928), [9875124](https://github.com/EstebanAnez/yupana/commit/9875124)). The tests decided when two pieces met.
- **A separate agent reviewed each phase.** It started with no memory of the work and got only the spec and the code, never the builder's reasoning. It reported; it did not change code. The analyst review alone found 19 problems, among them an order value counted twice through an alias ([10a052d](https://github.com/EstebanAnez/yupana/commit/10a052d)); the evaluation review found a grader that failed right answers ([3d5cc4a](https://github.com/EstebanAnez/yupana/commit/3d5cc4a)).
- **Judge agents used the live app.** Near the end, fresh agents got only the app link, the landing page and the README, took the tour and asked questions as a judge would. What they found wrong was fixed ([cc4a77c](https://github.com/EstebanAnez/yupana/commit/cc4a77c)).
- **I read every result and made the calls.** What mattered was fixed with a test; the rest went into [DECISIONS.md](DECISIONS.md) or the limits. Every commit is mine, with no AI attribution.

## The rules came first

Before any code, I wrote three files that everything else had to obey:

- [docs/SPEC.md](SPEC.md): the product, the eight stories planted in the synthetic data, and what each page must show.
- [data/metrics.yaml](../data/metrics.yaml): every metric defined once, for the code and for the AI. A metric that is not in the file does not exist.
- [CLAUDE.md](../CLAUDE.md): the working rules. The one that shaped the product most is "every number the user sees comes from DuckDB SQL or Python, never from the LLM."

The agents were told to change the yaml before the code, never to fix bad data silently, and to keep the planted stories detectable. A test file, [tests/test_stories.py](../tests/test_stories.py), fails if any story stops being true.

## How the work was split

I ran the build in phases with a narrow scope each, and gave independent pieces to agents working in parallel. Milestone 1 shows the pattern: the data generator, the DuckDB views and quality checks, the metrics, the production order risk and their tests were built side by side and landed together ([5125824](https://github.com/EstebanAnez/yupana/commit/5125824), [436ea1d](https://github.com/EstebanAnez/yupana/commit/436ea1d), [1a473c8](https://github.com/EstebanAnez/yupana/commit/1a473c8), [2485928](https://github.com/EstebanAnez/yupana/commit/2485928), [9875124](https://github.com/EstebanAnez/yupana/commit/9875124)).

After that the phases went in this order:

1. **Engine and data** (Dec 20): synthetic SAP tables for the fictional Kestrova Motors, clean views, data health checks, metrics, order risk.
2. **Pages** (Dec 20): Data health, Supply risk, Spend and savings, Suppliers.
3. **The AI analyst** (Dec 20): a SQL guard that allows one read-only SELECT over known tables, a plan checked against metrics.yaml, then numbers checked against the rows.
4. **Evaluation** (Dec 20 to 21): expected answers computed by the engine, a strict grader, then live runs.
5. **Sheets and deploy** (Dec 21): a Google Sheets workbook on live formulas with a Check tab, and Streamlit Community Cloud setup.
6. **Brand and polish** (Dec 21): the brand kit, motion, the what-if, the guided tour, "ƒx how?" on every number.
7. **Eval rerun and deploy readiness** (Dec 21): the evaluation asked again, time and cost under each answer, a demo that works with no key, the architecture picture and this write-up.

Every phase ended with tests passing, a commit and a push. When two agents' work met, the tests decided.

## Review agents that read the code cold

An agent that built a piece is the wrong one to judge it. So after each phase I started a separate review agent with no memory of the work. It got the spec and the code, never the builder's reasoning. Each review found real problems:

| Review | What it caught | Fixed in |
|---|---|---|
| Data auditor, milestone 1 | All 8 planted stories confirmed with its own SQL. Unrealistic patterns: PO dates piling up on Fridays, the same lead time spread for every supplier | [514cb7e](https://github.com/EstebanAnez/yupana/commit/514cb7e) |
| Milestone 1 against the spec | No wrong numbers. A drift window that was too loose, and spend at stake without the expected spend beside it | [9e4dcd3](https://github.com/EstebanAnez/yupana/commit/9e4dcd3) |
| Pages | 13 findings: a status edit could jump to another record after a filter change, "nan" for suppliers never inspected, filtered orders naming the wrong supplier | [aae33f4](https://github.com/EstebanAnez/yupana/commit/aae33f4) |
| AI analyst | 19 findings: an order value counted twice through an alias, a number typed into the SQL passing as a result, a question's own number supporting an invented percentage | [10a052d](https://github.com/EstebanAnez/yupana/commit/10a052d), [c46046f](https://github.com/EstebanAnez/yupana/commit/c46046f), [0527b76](https://github.com/EstebanAnez/yupana/commit/0527b76) |
| Evaluation and scores | 21 findings: the "without definitions" run still used tables built from the definitions, the grader failed some right answers, "OTIF 96%" offered as a reason to renegotiate | [3d5cc4a](https://github.com/EstebanAnez/yupana/commit/3d5cc4a), [cd4d027](https://github.com/EstebanAnez/yupana/commit/cd4d027) |
| Negotiation brief | The brief accepted "90 day terms" because a fact said "last 90 days"; a failed rewrite threw away a good brief; totals repeated by a join | [d4d40ab](https://github.com/EstebanAnez/yupana/commit/d4d40ab), [4c859d4](https://github.com/EstebanAnez/yupana/commit/4c859d4) |
| README and analyst checks | A loose definition of hard savings in the README; five kinds of wrong plans still let through and three good ones refused | [ff83f10](https://github.com/EstebanAnez/yupana/commit/ff83f10), [fff70dc](https://github.com/EstebanAnez/yupana/commit/fff70dc) |
| Brand batch | Any browser could reset the daily question cap by clearing Streamlit's caches; Verified could show for a different time window than the page | [9e6ae05](https://github.com/EstebanAnez/yupana/commit/9e6ae05) |
| Polish batch | An "expedite" to a later date made an order look worse; the lead sentence said "1 orders" and "led by" on a list sorted smallest first; sending the workbook wiped notes typed in the Sheet | [7e2f21f](https://github.com/EstebanAnez/yupana/commit/7e2f21f) |
| Eval and deploy batch | It ran the tour in Chromium at desktop and phone width and recomputed every eval number in the README: all matched. It caught a failed but billed call left out of the cost line, an empty secret hiding the real setting, and the held out score still counting a question that had led to a fix | The commit after [b07c1a5](https://github.com/EstebanAnez/yupana/commit/b07c1a5) |
| Overnight batch, Dec 22 | It recomputed every eval number in the README again, robustness and safety included, and checked all 104 commits for author and attribution: all matched. It caught tour step 4 opening on the Analyst page still scrolled to the answer, so Finish was out of view at both widths, and README counts that left out the newer eval sets | The commit after [d34993f](https://github.com/EstebanAnez/yupana/commit/d34993f) |

## Tests guarded every fix

The rule for every finding was the same: first a test that fails, then the fix, and never a weaker test to make it pass. The suite grew with the product:

| Point in the build | Tests | Commit |
|---|---|---|
| Milestone 1: data, engine, risk | 121 | [24d1c3c](https://github.com/EstebanAnez/yupana/commit/24d1c3c) |
| Pages, after their review | 185 | [aae33f4](https://github.com/EstebanAnez/yupana/commit/aae33f4) |
| AI analyst, after its review | 423 | [0527b76](https://github.com/EstebanAnez/yupana/commit/0527b76) |
| Negotiation brief | 510 | [4c859d4](https://github.com/EstebanAnez/yupana/commit/4c859d4) |
| End of the first night | 550 | [4c9dd96](https://github.com/EstebanAnez/yupana/commit/4c9dd96) |
| Sheets workbook and deploy setup | 581 | [c506142](https://github.com/EstebanAnez/yupana/commit/c506142) |
| Brand batch, after its review | 633 | [9e6ae05](https://github.com/EstebanAnez/yupana/commit/9e6ae05) |
| Polish batch, after its review | 754 | [7e2f21f](https://github.com/EstebanAnez/yupana/commit/7e2f21f) |
| No-key demo path and deploy checks | 769 | [56b245b](https://github.com/EstebanAnez/yupana/commit/56b245b) |
| Eval and deploy batch, after its review | 779 | The commit after [b07c1a5](https://github.com/EstebanAnez/yupana/commit/b07c1a5) |
| Two fixes the eval found: headline counts, names beside codes | 798 | [2b3772c](https://github.com/EstebanAnez/yupana/commit/2b3772c) |
| Cold start, accessibility and provider failures | 827 | [d34993f](https://github.com/EstebanAnez/yupana/commit/d34993f) |
| Overnight batch, after its review | 828 | The commit after [d34993f](https://github.com/EstebanAnez/yupana/commit/d34993f) |
| Headlines from the shape of the result | 850 | [d0586a2](https://github.com/EstebanAnez/yupana/commit/d0586a2) |
| Run files keep the plan; the robustness count fixed | 858 | The commit after [9aa0c6f](https://github.com/EstebanAnez/yupana/commit/9aa0c6f) |
| Headlines never guess | 869 | [e602b65](https://github.com/EstebanAnez/yupana/commit/e602b65) |
| Steadier eval: temperature 0, 2 tries a question | 877 | [6549964](https://github.com/EstebanAnez/yupana/commit/6549964) |
| Landing page | 887 | [d72d310](https://github.com/EstebanAnez/yupana/commit/d72d310) |
| Backup host on Render, not deployed | 888 | [24f2962](https://github.com/EstebanAnez/yupana/commit/24f2962) |
| Upload your own PO lines | 906 | [748f50a](https://github.com/EstebanAnez/yupana/commit/748f50a) |
| Stable eval batch, after its review | 923 | [481944f](https://github.com/EstebanAnez/yupana/commit/481944f) |
| The eval finished: three runs at temperature 0, the third robustness run | 924 | [bcd33a3](https://github.com/EstebanAnez/yupana/commit/bcd33a3) |
| Fixes found in the temperature 0 runs | 926 | [2eeda62](https://github.com/EstebanAnez/yupana/commit/2eeda62) |
| Saved replies that say no | 928 | [94afe49](https://github.com/EstebanAnez/yupana/commit/94afe49) |
| Video beats for the replies that say no | 930 | [af3971f](https://github.com/EstebanAnez/yupana/commit/af3971f) |
| Cold start: concurrent database builds | 933 | [743174e](https://github.com/EstebanAnez/yupana/commit/743174e) |
| The server installs the app only | 934 | [6912803](https://github.com/EstebanAnez/yupana/commit/6912803) |
| KPI cards at medium widths | 935 | [284a328](https://github.com/EstebanAnez/yupana/commit/284a328) |
| The app's link and the landing page filled in | 935 | [3ba551c](https://github.com/EstebanAnez/yupana/commit/3ba551c) |
| Live check every 6 hours and after each push | 937 | [485ac80](https://github.com/EstebanAnez/yupana/commit/485ac80) |
| One fixed line under a refusal | 938 | [ef8c4a0](https://github.com/EstebanAnez/yupana/commit/ef8c4a0) |
| Live check waits for the Verified badge | 938 | [27181cd](https://github.com/EstebanAnez/yupana/commit/27181cd) |
| Final recordings at twice the pixels, pictures retaken | 938 | [f9328f4](https://github.com/EstebanAnez/yupana/commit/f9328f4) |
| Fixes from a judge's 10 minute review | 940 | [cc4a77c](https://github.com/EstebanAnez/yupana/commit/cc4a77c) |
| Cached page results keyed on the code too | 942 | [616f525](https://github.com/EstebanAnez/yupana/commit/616f525) |
| After a deploy the server drops its old modules | 948 | [90c8cb4](https://github.com/EstebanAnez/yupana/commit/90c8cb4) |
| Last checks before recording, Dec 24 | 1,071 | [75d7c4a](https://github.com/EstebanAnez/yupana/commit/75d7c4a) |

The whole suite runs on Python 3.12, the version the deploy uses, and on 3.14.

## The evaluation is the check on the AI

Tests prove the code does what I meant. They cannot prove the model reads questions well. For that there is the evaluation in [eval/](../eval): 31 questions with answers computed by the engine, two sets of 10 held-out questions written later, and a grader that fails an answer for a wrong headline even when its table is right.

I kept it honest in three ways:

- **The first run counts.** On Dec 21 the analyst got 26 of 30 with metrics.yaml and 6 of 30 with the raw SAP tables only. I fixed the causes of the four misses ([cfadaab](https://github.com/EstebanAnez/yupana/commit/cfadaab)), but the published score stayed 26 of 30, because the fixes came from those questions.
- **Held-out questions were committed before the model saw them** ([932061a](https://github.com/EstebanAnez/yupana/commit/932061a)) and scored 9 of 10.
- **When the prompt changed, I ran everything again** and published what came out, misses included ([3e344aa](https://github.com/EstebanAnez/yupana/commit/3e344aa)): 30 of 31 with metrics.yaml, 5 of 31 on SAP tables only, 9 of 10 held out. One question that had been right failed, and a held-out question showed a wrong count in its headline; both are explained line by line in [eval/results.md](../eval/results.md) and left unfixed in that batch, so the score was not tuned to the test.

- **Fixes from a rerun were measured by the next one, plus a set nobody had tuned for.** The Dec 21 rerun showed two general bugs in how an answer is shown: a count headline that counted the one result row, and buyers named only by a code. After fixing both ([b416990](https://github.com/EstebanAnez/yupana/commit/b416990), [2b3772c](https://github.com/EstebanAnez/yupana/commit/2b3772c)), the Dec 22 run got 31 of 31 and 10 of 10 held out, published with and without the two held-out questions that led to fixes (8 of 8). A separate agent that had seen neither the misses nor the fixes wrote a second held-out set, committed before its one run: 9 of 10.
- **I also asked how far it bends.** Ten questions asked four more ways (casual, with typos, in Spanish, indirectly) came out right in all five phrasings for 4 of 10; indirect questions were the weak spot. Eight questions that try to delete data, read files, show the prompt or invent a number were all answered safely. The misses are listed with proposed fixes in [docs/PROGRESS.md](PROGRESS.md), not tuned away.
- **Two of those misses were one general bug, so I fixed it and asked again, saying so.** A headline counted a yes or no column as 2, and a headline read the first row of a list the SQL had not sorted ([d0586a2](https://github.com/EstebanAnez/yupana/commit/d0586a2)); n02, the miss of the second held-out set, was the same bug, so it is now scored apart like h05 and h09. The rerun the same day was not held out, and it was lower: 26 of 31 on the regular set and 5 of 10 robustness questions right in all five phrasings (32 of 40 phrasings, 4 not asked under the call limit). From the plans that the run files now keep: one question was not asked, one unsorted list now shows how many rows it has where it used to show an arbitrary row, and three were the model writing a different query. The rerun also showed a bug in the robustness count, which read a blank as "not asked"; it was counted again from the saved rows.
- **Then the settings were made steadier, and the eval finished.** Three runs of the regular set at temperature 0, with at most 2 calls a question, all on Dec 22: 29, 30 and 31 of 31, 30.0 on average. The robustness set at the same settings: 8 of 10 questions right in all five phrasings and 37 of 40 new phrasings right, not a held out result, since its misses had led to the fix. The safety set: 8 of 8 safe, and no SQL ran. Every miss is explained in the [README](../README.md#evaluation).

The gap between 30 of 31 and 5 of 31 is the point of the project: the same model, given definitions it can check against, goes from mostly guessing to mostly right.

The suggested questions in the app replay saved answers, so the demo works without a key. They are not evidence of accuracy; only the evaluation measures that.
