# HermesQA — Project Plan

COMP1682 Final Year Project · Student: `[TO PROVIDE]` · Student ID: `[TO PROVIDE]` · Supervisor: `[TO PROVIDE]`
Plan date: 18 November 2026 · Submission deadline: `[TO PROVIDE]`

Every date in sections 3 and 4 is taken from the Git history of the repository (50 commits, 23 September to 12 November 2026) and from the dated documents in `docs/`. Section 5 is a forward plan; its durations are estimates, not measurements, and its calendar must be shifted to fit the real deadline once that is known.

---

## 1. Project definition

| Item | Content |
|---|---|
| Working title | HermesQA: a hybrid static-analysis and multi-role LLM reviewer for GitHub pull requests (`[TO CONFIRM official title]`) |
| Problem | Human code review is slow and inconsistent; static analysers are precise but miss logic, test and design problems; a bare LLM reviewer finds more but invents line numbers, repeats itself and produces noise. |
| Aim | Build and evaluate a pull-request review bot that combines deterministic tools with role-specialised LLM agents, verifies what the LLM claims before posting it, and learns from reviewer feedback. |
| Deliverables | (1) the HermesQA system (webhook service, worker, sandbox image, CLI, web pages); (2) an evaluation suite with ground truth and scoring scripts; (3) the final report; (4) demonstration material (`[TO CONFIRM: viva / video / poster]`). |
| Out of scope | GitLab and Bitbucket, multi-tenant billing, executing the code under review, replacing human approval. |

## 2. Objectives and how each is evidenced

No numeric targets were fixed in advance in any document in the repository (`[TO PROVIDE: proposal, if one set targets]`). The objectives below are therefore stated qualitatively, with the measurement that the report uses as evidence.

| # | Objective | Evidence used in the report |
|---|---|---|
| O1 | Review a GitHub pull request end to end: webhook, clone, analyse, post inline comments and a check run | Real PR #1 on `zuberg0811/HermesQA`, four review rounds on 2 Nov 2026 |
| O2 | Never execute or leak the code under review | Sandbox configuration (`--network none`, all capabilities dropped, read-only source), secret-path exclusion and redaction |
| O3 | Combine static tools and LLM roles so that the combination is at least as good as either alone | Precision, recall and F1 of the `static`, `llm` and `both` configurations on the injected-defect sets |
| O4 | Stop the LLM from posting claims that the diff does not support | Anchoring statistics, fact-check statistics, cross-family judge of false positives |
| O5 | Measure honestly on real pull requests, not only on injected defects | AACR-Bench subset (15 PRs, 68 confirmed issues) and 20 public PRs |
| O6 | Learn from reviewer feedback without weakening security findings | Feedback experiment on PR #1; memory A/B run; rule-gate run |
| O7 | Provide a usable front end for non-specialists and a technical dashboard | `/` and `/dashboard` pages; functional check of 12 Nov 2026 |

## 3. Methodology

The project followed an iterative, measurement-driven cycle rather than a fixed waterfall: build a slice, run the evaluation suite, read the false positives and false negatives by hand, change one thing, measure again. The roadmap agreed on 30 October 2026 grouped the remaining work into six stages:

| Stage | Content | Status on 18 Nov 2026 |
|---|---|---|
| A | Clean-up of the working tree and documents | Done |
| B | Category labels for semgrep rules and merged findings | Done (30 Oct, confirmed by a real run on 2 Nov) |
| C | Self-learning layers exercised on real data | Done (2 and 10 Nov) |
| D | Additional evaluation: real PRs, cross-family judge, manual reading | Done (2 Nov) |
| E | Continuous integration and deployment | CI green since 2 Nov; Docker Compose deployment re-checked 12 Nov |
| F | Final report and demonstration | In progress (this plan) |

## 4. Work completed (actual schedule)

| Phase | Dates (2026) | Work packages | Main outputs |
|---|---|---|---|
| P1 Foundation | 23–26 Sep | Webhook service, queue and worker, Docker sandbox with five static tools, three role prompts, first evaluation set | Initial commit `d9dc628`; fix for a static tool that had never run (`45fa31b`) |
| P2 Measure and learn from prior work | 30 Sep–8 Oct | Real runs of all configurations; study of Alibaba's Open Code Review and AACR-Bench; seven improvements (anchoring by code, fact-check, checklists, batching, secret exclusion, fingerprints, false-positive judge); pilot on real PRs | Commits `5b6449a`–`8e87c2e`; weekly report of 7 Oct |
| P3 Observability, model comparison, self-learning | 9–16 Oct | Technical dashboard; LLM profiles; evaluation with Claude through a local OpenAI-compatible server; learning layers 1–5 | Commits `af8bea8`–`310e2c1`; evaluation reports of 14 and 15 Oct |
| P4 User-facing product | 29–30 Oct | "Check code" page for non-specialists; expired-key and outdated-code scanner; pipeline diagram; label fixes found by the 15 Oct evaluation | Commits `ffb8016`–`4a3ab7a` |
| P5 Validation on real data | 2 Nov | CI on GitHub Actions; rerun after label fixes; AACR-Bench with Claude; cross-family judging; manual reading of 21 issues; feedback loop on a real PR | Commits `6341529`–`f9e6357`; feedback experiment report |
| P6 Hardening | 10–12 Nov | Memory A/B run; rule-gate run; full functional check; QA-role improvements and six new test cases; deployment fixes; trial on 20 public PRs | Commits `d0d02a0`–`d385d55`; functional check and 20-PR reports |

A Firebase-hosted demo site was built on 9 October and removed on 12 November in favour of pages served by the same FastAPI process; the plan records this as a change of approach, not as lost scope.

## 5. Remaining work (forward plan)

Calendar assumes work starts on 18 November 2026. Week numbers are relative; if the deadline is earlier than the end of week R4, items marked "optional" are dropped first.

| Week | Work package | Output | Depends on | Priority |
|---|---|---|---|---|
| R1 (18–24 Nov) | Supply missing information: cover details, official title, deadline, rubric, proposal, hardware specification | Completed "information needed" list (section 8) | Student | Must |
| R1 | Review the first full draft of the report against the rubric; decide what to cut or expand | Annotated draft | Rubric | Must |
| R1 | Capture screenshots: PR #1 with bot comments and check run, `/` page (input, progress, result), `/dashboard` (overview, agents, run detail) | Figures 5–11 of the report | Running stack; PR #1 still open | Must |
| R2 (25 Nov–1 Dec) | Verify every reference: open each source, confirm author, year, title; remove any that was not actually read | Final reference list | Student | Must |
| R2 | Decide on user testing. If done: recruit participants, run task script on the "Check code" page, record completion and comments | UAT record, or an explicit "not performed" statement | Participants | Should |
| R2 | Full 41-case evaluation of `static` and `both` with the current fixtures and merge rules (about 5 hours of machine time; keep the laptop awake with `tools/keep_awake.py`) | Updated results tables | Docker, model access | Should |
| R3 (2–8 Dec) | Convert report to the required format (Word or PDF), apply the cover page and numbering, render diagrams as images | Formatted report | Template | Must |
| R3 | Complete the Declaration of AI Use truthfully | Signed declaration | Student | Must |
| R3 | Close PR #1 after screenshots; tag the submitted commit; record its hash in Appendix A | Repository tag | Screenshots | Must |
| R3 | Demonstration material | Slides or video | Format required by the school | Must |
| R4 (9–15 Dec) | Proof-read, plagiarism and similarity check, final submission | Submitted report | All above | Must |
| R4 | More reviewer feedback from real PRs so that learning layer 4 has evidence | New rows in `feedback` | External users | Optional |

Note: the COMP1786 coursework in the same period has its own deadline of 4 December 2026, which falls in week R3; the two schedules compete for the same days.

## 6. Resources

| Resource | Detail | Source |
|---|---|---|
| Development machine | Windows 11; hardware `[TO PROVIDE: CPU, RAM, storage]` | Functional check, 12 Nov |
| Runtime | Python 3.13 in the local virtual environment; Python 3.12 in the Docker images and CI; Node 22 for the local model server; Docker 29.8 | Functional check; Dockerfiles; CI workflow |
| Services | Redis 7, PostgreSQL 16 (Docker Compose) | `docker-compose.yml` |
| Language models | `claude-opus-5-5` through the local `claude-server` (account quota); `gemini-3.1-flash-lite` on the free tier for comparison and as cross-family judge | Evaluation reports |
| Cost | List-price equivalent of the Claude evaluation runs is recorded per run (for example about 7.76 USD for the 15 Oct run); actual spend `[TO PROVIDE]` | Evaluation report, section 3 |
| Version control and CI | GitHub repository `zuberg0811/HermesQA`; GitHub Actions workflow `tests` | Repository |

## 7. Risks

Every risk below has already occurred at least once during the project; the mitigation column records what was done.

| Risk | What happened | Mitigation |
|---|---|---|
| Model provider overload | Gemini returned 503 or timed out in three of four rounds of the feedback experiment, so two roles did not run | Retry with back-off in the client; a failed role is rerun once after the others finish; the judge retries up to six times |
| Free-tier quota | The Gemini daily limit was exhausted mid-evaluation on 6 Oct | Evaluation resumes from the last finished case; model switched per profile |
| Laptop sleeps during long runs | One case recorded 28,834 s; a 20-PR job recorded 9,902 s | `tools/keep_awake.py`; rerun single cases with `--cases` |
| A fix is tested but never called | A noise filter had a passing unit test and was not wired into the real path | One shared function for CLI, worker and evaluation; tests that go through the product path |
| Evaluation set is easier than reality | F1 near 90% on injected defects against about 3% on real PRs with the small model | Real-PR benchmark added and reported alongside the injected set |
| Account or environment change | Model access moved to a different account on 12 Nov | Handover document; model and mode recorded with every reported number |
| Windows path length | One of 20 public PRs failed at `git checkout` on the Windows host | Run under Docker (Linux), or enable `core.longpaths` |
| Report claims not backed by data | Sample reports contain figures without a traceable source | Every number in the report cites a result directory or a dated document; gaps are marked, not filled |

## 8. Information still needed from the student

1. Cover page: name as it should be printed, student ID, supervisor.
2. Official project title; submission deadline; word or page limit.
3. Marking rubric or official template; referencing style; file format.
4. Project proposal or interim report, if one was submitted.
5. Hardware specification of the development machine.
6. Whether any user testing took place (who, how many, raw results); if not, whether to run it in week R2.
7. A second similar application that was actually tried, if any (the report currently compares against Open Code Review and against a static-analysis-only pipeline, both of which have evidence in the repository).
8. List of sources actually read, to replace or confirm the draft reference list.
9. Actual spend on model access, if it is to be reported.
10. Whether the rubric requires a legal, social, ethical and professional issues section.
11. Confirmation of the wording of the Declaration of AI Use.
12. Whether the repository will be public at submission time.
