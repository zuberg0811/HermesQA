# PROJECT

## COMP1682 – Final Year Project

**Title:** HermesQA: A Hybrid Static-Analysis and Multi-Role LLM Reviewer for GitHub Pull Requests

**Student name:** Phi Thanh Duong

**Student ID:** 001557417

**Instructor:** Tran Thi Thoa

**Source code:** https://github.com/zuberg0811/HermesQA

**Demonstration video:** https://gre.cloud.panopto.eu/Panopto/Pages/Viewer.aspx?id=0e2cda10-21cf-432e-9562-b51100a94e54

---


## TABLE OF CONTENT

- I. Abstract
- II. Introduction
- III. Literature Review
  1. Review of Domain
  2. Review of Technologies
  3. Review of Methodologies
  4. Choosing Solutions
- IV. Requirement Analysis
  1. Functional Requirements
  2. Non-Functional Requirements
  3. Similar Application Analysis
  4. Key Differentiating Features
  5. Conclusion of the Analysis
- V. Software Design
  1. Architecture
  2. GUI
  3. Data Management and Persistence
  4. UML
  5. Data Flow Diagrams
- VI. Software Implementation
  1. Development Environment
  2. Important Technical Problems and Solutions
  3. Testing Strategies and Execution
  4. Results and Discussion
- VII. Evaluation and Conclusion
  1. Evaluation of Results
  2. Legal, Social, Ethical and Professional Issues
  3. Lessons Learnt
  4. Future Work
  5. Conclusion
- VIII. References
- IX. Appendices
- Declaration of AI Use

## TABLE OF FIGURES

- Figure 1: Development cycle used in the project
- Figure 2: Overall pipeline (`docs/pipeline.png`)
- Figure 3: Detailed review flow in three lanes (`docs/pipeline_review_chi_tiet.png`)
- Figure 4: How the agents interact (`docs/pipeline_agents_interaction.png`)
- Figure 5: Bot comments on a real pull request
- Figure 6: GitHub check run produced by HermesQA
- Figure 7: "Check code" page, input panel
- Figure 8: "Check code" page, progress and results
- Figure 9: Dashboard overview
- Figure 10: Dashboard, per-agent scores
- Figure 11: Dashboard, run detail
- Figure 12: Component diagram
- Figure 13: Entity-relationship diagram
- Figure 14: Class diagram of the review core
- Figure 15: Sequence diagram of one pull-request review
- Figure 16: Sequence diagram of the feedback loop
- Figure 17: Context diagram (DFD level 0)
- Figure 18: DFD level 1, part A: the review path
- Figure 19: DFD level 1, part B: learning and monitoring
- Figure 20: DFD level 2 of process 4.0, multi-role LLM review
- Figure 21: DFD level 2 of process 7.0, learning from human feedback
- Figure 22: DFD level 2 of the "Check code" path
- Figure 23: Work breakdown structure (Appendix D)
- Figure 24: Use case diagram

## LIST OF ABBREVIATIONS

| Abbreviation | Meaning |
|---|---|
| AACR-Bench | Benchmark of real pull requests with engineer-confirmed review issues (Zhang et al., 2026) |
| API | Application Programming Interface |
| CI | Continuous Integration (here GitHub Actions) |
| CLI | Command-Line Interface (`app.cli`) |
| DFD | Data Flow Diagram |
| EOL | End of Life (of a runtime, image or dependency) |
| F1 | Harmonic mean of precision and recall |
| FN / FP / TP | False negative / false positive / true positive |
| FR / NFR | Functional / non-functional requirement |
| GDPR | General Data Protection Regulation (EU) 2016/679 |
| HMAC | Hash-based Message Authentication Code (webhook signature) |
| JSON | JavaScript Object Notation |
| JWT | JSON Web Token |
| LLM | Large Language Model |
| LSEP | Legal, Social, Ethical and Professional |
| PR | Pull request |
| QA | Quality Assurance (the QA role) |
| RQ | Redis Queue, the Python job queue used by the worker |
| SE | Software Engineer (the SE role) |
| UAT | User Acceptance Testing |
| UC / TC | Use case / test case |
| UML | Unified Modeling Language |
| WBS | Work Breakdown Structure |

---

# I. Abstract

Code review catches defects before they are merged, but it costs reviewer time and its quality varies. Static analysers are cheap and deterministic but see only what a rule can describe. Large language models (LLMs) can comment on logic, tests and design, but they miscount line numbers, repeat what a tool has already said, and sometimes describe code that is not in the change.

This project builds and evaluates HermesQA, a review bot for GitHub pull requests that uses both. A FastAPI service receives the webhook and queues a job. A worker clones the pull-request head and runs five static tools (Semgrep, Bandit, Gitleaks, Hadolint, Ruff) inside a Docker container with no network, plus a pure-Python scanner for expired keys and outdated code. A router chooses which of three LLM roles (software engineer, QA, DevOps) should read the change. Each role receives the diff, surrounding context, a file-type checklist and the static findings it must not repeat. The software, not the model, pins every LLM finding to a line by matching the code the model quoted, and a fact-check step may remove a finding only when the software can confirm the evidence for removal. Findings are then merged, filtered by confidence and severity, and posted as inline comments with a check run. Five learning layers use reviewer replies and reactions to adjust later reviews, with security findings protected from suppression.

On a set of 35 Python pull requests with one injected defect each, the combined configuration reached an F1 of 86.4% (precision 77.8%, recall 97.2%) with `claude-opus-5-5`, against 76.2% for the static tools alone and 79.1% for the LLM alone (`eval/out-claudecode-v2`, runs of 2 and 10 November 2026). On 18 multi-language pull requests the combined configuration reached 85.7%. On 15 real pull requests from AACR-Bench with 68 engineer-confirmed issues, the same model reached an F1 of 25.5% (27.3% when scored by a judge from a different model family), and a small model reached 2.6%. In a trial with 14 common defects planted in a sample repository (leaked keys, outdated dependencies and images, common security mistakes), 13 were reported; the one missed, a plain hard-coded password, was lost between the stages rather than missed by any tool. The gap between the injected set and real pull requests is the main finding of the evaluation: the injected set shows that the pipeline works and which stage contributes what, but it does not predict performance on real changes. No user acceptance test was carried out.

---

# II. Introduction

## Project context and motivation

Most software teams require a pull request to be reviewed before it is merged. The practice finds defects, spreads knowledge of the code and keeps a consistent style, but reviewers are a limited resource and a review often waits for hours before anyone opens it. Two kinds of automation have been used to take load off reviewers. Static analysers apply fixed rules; they are fast, repeatable and never invent a problem, but they cannot say that a new function has no test or that a retry loop swallows an error. LLM-based reviewers can say such things, but teams that try them report comments attached to the wrong line, the same remark repeated on every push, and confident statements about code that is not in the change.

HermesQA starts from the view that these two kinds of automation fail in different ways and can cover for each other, provided that software checks what the model says wherever a check is possible. The project name comes from the Hermes Agent convention of role skills written as Markdown files, which the role prompts follow; a command-line adapter for that agent exists in the code but was not exercised, because no compatible binary was available (functional check, 12 November 2026).

## Technical overview

HermesQA is a GitHub App. When a pull request is opened or updated, GitHub calls the webhook; the service verifies the HMAC signature and places a job on a Redis queue. The worker then:

1. clones the pull-request head at depth 1 and removes the access token from the clone;
2. reads the diff and the optional per-repository configuration file;
3. runs the static tools in a sandbox container and keeps only findings inside the changed hunks;
4. reads reviewer reactions left on its earlier comments;
5. selects roles from the kinds of file that changed and calls the LLM for each role, in batches that fit a character budget;
6. pins each LLM finding to a line by matching quoted code, and fact-checks it;
7. merges duplicates, adjusts confidence from past feedback, applies thresholds and a cap on the number of comments;
8. posts a review with inline comments, completes a check run, writes a Markdown report, stores the run, and lets the agent write up to three notes about the repository for next time.

The same LLM stage (`run_llm_review` in `app/review/pipeline.py`) is called by the worker, by the command-line tool and by the evaluation scripts, so that the path that is measured is the path that users take.

## Aims and objectives

The aim is to build a pull-request reviewer that combines deterministic static-analysis tools with role-specialised LLM agents, checks in software what the agents claim before anything is posted, and learns from reviewer feedback, and then to measure on both constructed and real pull requests what each part contributes.

Numeric targets were not fixed, because no baseline existed for this combination of tools and models. Each objective is instead tied to the evidence used to judge it. The seven objectives and their activity numbers are those of the project proposal and of the work breakdown structure in Appendix D.

| # | Objective | Main activities | Evidence in this report |
|---|---|---|---|
| 1 | Research the domain and similar systems | Literature on code review, static analysis, LLM review and LLM-as-a-judge; similar tools and benchmarks; choice of technologies; requirements | Chapter III; Chapter IV |
| 2 | Build a safe end-to-end GitHub review pipeline | GitHub App, webhook, queue and worker; sandboxed static tools; comments, check run and report; secret exclusion and redaction | Chapter V, 1.1–1.4; Chapter VI, 4.5 (real pull request) |
| 3 | Add role-based LLM agents whose output is checked by software | Roles, routing and checklists; anchoring by quoted code; fact-check with verified grounds; merging and thresholds | Chapter V, 1.2–1.3; Chapter VI, 2.2–2.4, 4.4 |
| 4 | Evaluate on constructed and real pull requests | Injected-defect sets; three configurations; AACR-Bench subset with an LLM judge; manual reading and a cross-family judge | Chapter VI, 4.1–4.4, 4.6–4.7 |
| 5 | Learn from reviewer feedback without weakening security findings | Replies and reactions; repository memory; confidence calibration; checklist proposals behind an evaluation gate | Chapter V, 1.5; Chapter VI, 4.5 |
| 6 | Provide front ends for specialists and non-specialists | Technical dashboard; "Check code" page; outdated-code scanner | Chapter V, 2; Chapter IV, FR-3; Chapter VI, 4.6 |
| 7 | Test, deploy and report | Unit and integration tests with CI; Docker Compose deployment; functional check; report and demonstration | Chapter VI, 1.4 and 3; this report |

## Report structure

Chapter III reviews the domain, the technologies and the method. Chapter IV states the requirements and compares the system with two alternatives. Chapter V describes the design. Chapter VI covers the implementation, the technical problems met and how they were solved, the tests, and the results. Chapter VII evaluates the results against the objectives and concludes.

---

# III. Literature Review


## 1. Review of Domain

### Modern code review

Modern code review is lightweight, tool-based and asynchronous: a change is proposed as a diff, reviewers comment on lines, and the author revises. Bacchelli and Bird (2013) studied the practice at Microsoft and found that although finding defects is the stated motivation, much of what review delivers is understanding and knowledge transfer, and that reviewers need to understand the change before they can find anything in it. Sadowski et al. (2018) describe review at Google as small, frequent changes with few reviewers and fast turnaround. Both studies imply that an automated reviewer is useful only if its comments are few, specific and placed on the right line; a reviewer that adds twenty vague remarks adds to the load it was meant to reduce.

### Static analysis in review

Static analysers have been integrated into review for many years. Johnson et al. (2013) interviewed developers about why they do not use such tools and found false positives and poorly presented warnings to be the main reasons. Beller et al. (2016) studied nine such tools in 122 open-source projects examined in depth and 168,214 examined at scale and found their use widespread but not universal, seldom enforced by a strict policy, and configured with only small deviations from the defaults that, once made, rarely change. The lesson for this project is practical: a warning on a line that the pull request did not change is noise to the author, however correct it is. Chapter VI shows that on real repositories 240 of 275 static warnings fell outside the changed hunks before a filter was added.

### Learning-based and LLM-based review

Before general-purpose LLMs, review automation was studied with models trained on review data. Tufano et al. (2022) used pre-trained transformers to generate review comments and revised code, and Li et al. (2022) pre-trained a model (CodeReviewer) on code changes and comments. General-purpose LLMs made this accessible without training, and industrial tools followed. The one studied most closely in this project is Alibaba's Open Code Review, together with its benchmark AACR-Bench (Alibaba, 2026; Zhang et al., 2026); its design is analysed in Chapter IV, section 3.

Two risks of LLM reviewers matter for the design. The first is unsupported output: a comment that sounds right but refers to code that is not there. The second is instruction injection: text in the material being reviewed can steer the model (Greshake et al., 2023). The second risk appeared in this project in a mild form, when the agent learned from a pull-request description that a directory "contains intentional violations" (Chapter VI, 4.5).

### Evaluating a reviewer

Evaluation of review tools uses either defects injected into clean code, which gives exact ground truth but simple defects, or comments made by real reviewers, which are realistic but incomplete and partly stylistic. When the ground truth is prose, matching a finding to an issue needs judgement, and an LLM is commonly used as the judge; Zheng et al. (2023) discuss the biases of that approach, including a model's tendency to favour its own output. This project uses both kinds of data and, for the second, judges from two model families.

## 2. Review of Technologies

### Service, queue and storage

| Concern | Choice | Reason |
|---|---|---|
| Webhook and web pages | FastAPI 0.115 on Uvicorn | Typed request models with Pydantic, one process serves the webhook, the demo API and both web pages |
| Job queue | Redis 7 with RQ 1.16 | A review takes from tens of seconds to minutes; the webhook must answer at once. RQ is a small dependency with plain Python functions as jobs |
| Persistence | PostgreSQL 16 through SQLAlchemy 2.0 | Four small tables; the tests use in-memory SQLite through the same models |
| GitHub access | GitHub App with short-lived installation tokens (PyJWT, httpx) | Scoped permissions per installation; no personal token stored |
| Diff parsing | `unidiff` | Gives hunks and line maps needed to decide where a comment may be placed |

### Static analysis tools

| Tool | Version in the sandbox image | Scope |
|---|---|---|
| Semgrep | 1.90.0, rule set baked into the image | Multi-language security and correctness patterns |
| Bandit | 1.7.10 | Python security |
| Ruff | 0.6.9 | Python lint |
| Hadolint | 2.12.0 | Dockerfile |
| Gitleaks | 8.21.2 | Secrets |
| `stale` (own code) | part of the application | Expired keys and certificates, end-of-life images and runtimes, deprecated APIs |

Versions are those pinned in `runner/Dockerfile`. The rule set is copied into the image at build time because the container has no network when it runs.

### Language-model access

The agent layer talks to any OpenAI-compatible endpoint, to the Anthropic SDK, or to a command-line agent, through one protocol with a single method (`run(role, prompt) -> AgentOutput`). Providers are declared side by side as profiles (`LLM_<NAME>_BASE_URL`, `_API_KEY`, `_MODEL`) and selected with one setting, so the same prompts, checklists and checks can be measured with different models. Two models were used:

- `gemini-3.1-flash-lite` on a free tier, as the small, cheap model and later as the judge from a different family;
- `claude-opus-5-5`, reached through `claude-server/`, a small Node 22 service that exposes an OpenAI-compatible endpoint and calls the model through the Claude Agent SDK with the locally logged-in account, with tools disabled.

### Isolation

The code in a pull request is untrusted. Docker is used to run the static tools in a container with no network, all Linux capabilities dropped, `no-new-privileges`, limits of 2 CPUs, 2 GB of memory and 256 processes, and the source mounted read-only (`app/sandbox.py`). The code under review is never executed.

## 3. Review of Methodologies

The project did not follow a fixed plan-then-build sequence. The review pipeline has many interacting stages, and the effect of a change in one stage (for example the rule for merging duplicate findings) could not be predicted without running it. The working method was therefore a short cycle:

```mermaid
flowchart LR
  A[Build or change one stage] --> B[Run the evaluation suite]
  B --> C[Read false positives and false negatives by hand]
  C --> D[Decide one change]
  D --> A
  B --> E[Record result with model, configuration, directory]
```

*Figure 1: Development cycle used in the project.*

This is iterative development in the usual sense (Sommerville, 2016) with the evaluation suite acting as the acceptance test of every iteration. Three rules were adopted during the project because of specific failures:

- A number is reported with its model, configuration and result directory, and figures from different fixtures are not compared directly.
- A fix counts only when a test goes through the path the product uses; a unit test of an isolated function is not enough (Chapter VI, 2.1).
- Bad results are reported. The first real-pull-request pilot found 1 to 2 of 68 issues, and that figure is in this report.

## 4. Choosing Solutions

| Decision | Alternatives considered | Choice and reason |
|---|---|---|
| Who decides the line of a comment | The model's line number; matching quoted code | Quoted code. The model must copy one to three lines verbatim and the software finds them in the diff. Models count lines badly and copy text well |
| How to check LLM findings | No check; ask the model to "keep only real problems"; evidence-based removal | Evidence-based removal. The rewrite style lost one true finding and added five false ones in measurement (Chapter VI, 2.3) |
| One reviewer or several roles | One general prompt; three roles | Three roles, chosen per pull request by file type, so that a test-only change is not reviewed by the software-engineer role and a Dockerfile change reaches the DevOps role |
| Static tools | LLM only (as in Open Code Review); static plus LLM | Static plus LLM. The static tools found 12 of 13 injected security defects at no token cost (`eval/out-claudecode-custom`) |
| Where static tools run | On the worker host; in a container | In a container with no network, because the input is untrusted |
| How feedback changes behaviour | Put notes in the prompt only; also adjust confidence in software | Both. A note in the prompt depends on the model honouring it; the confidence adjustment does not |
| Demo front end | Firebase hosting, authentication and Firestore; pages served by FastAPI | FastAPI. The Firebase version was built on 9 October and removed on 12 November: it added a second deployment and credentials for little gain |

---

# IV. Requirement Analysis

## 1. Functional Requirements

The requirements below are those the delivered system implements; each names the module that realises it.

**FR-1 Webhook intake.** The system shall accept GitHub `pull_request` and `pull_request_review_comment` events, reject any request whose HMAC SHA-256 signature does not match, and enqueue a job without doing review work in the request (`app/main.py`).

**FR-2 Static analysis in a sandbox.** The system shall run Semgrep, Bandit, Gitleaks, Hadolint and Ruff on the changed files inside an isolated container, report any tool that failed to run, and keep only findings inside the changed hunks (`app/sandbox.py`, `app/review/static_tools.py`, `scope_static_to_diff`).

**FR-3 Expired-key and outdated-code scan.** The system shall detect hard-coded tokens and certificates that have expired or are about to, end-of-life base images, runtimes and CI runners, abandoned dependencies and deprecated API calls, without Docker or an LLM (`app/review/stale.py`).

**FR-4 Role routing.** The system shall choose among the SE, QA and DevOps roles from the kinds of file changed, restricted to the roles enabled in the repository configuration (`app/review/router.py`).

**FR-5 LLM review.** For each role the system shall send the diff, surrounding context, the checklist for the file types involved, the static findings for those files and the relevant repository notes, in batches within a character budget; a file too large for the budget shall be cut with a note in the report, never silently (`app/review/pipeline.py`, `selection.py`).

**FR-6 Secret protection.** Files on secret or generated paths shall not be sent to the LLM, and lines that Gitleaks marks shall be redacted in what is sent (`selection.select_for_llm`, `diff_utils.render_patch`).

**FR-7 Anchoring.** Each LLM finding shall be placed by matching the code it quotes against the diff; a finding about a file outside the batch shall be dropped (`diff_utils.anchor_finding`).

**FR-8 Fact-check.** A finding may be removed only on one of two grounds, that the code it describes does not exist, or that the problem is handled on a different line, and only when the software confirms the evidence; security and bug findings of severity high or critical shall never be removed (`agent.fact_check`, `agent.is_protected`).

**FR-9 Post-processing.** The system shall merge duplicate findings, apply confidence and severity thresholds with a stricter confidence threshold for the QA role, cap inline comments per pull request, and derive a conclusion (`app/review/postprocess.py`).

**FR-10 Publishing.** The system shall post one review with inline comments, complete a check run, write a Markdown report and store the run; a comment already posted on the same pull request shall not be posted again (`app/github_app.py`, `postprocess.fingerprint`, `memory.save_posted`).

**FR-11 Learning from feedback.** The system shall record reviewer replies and thumbs-up or thumbs-down reactions against the finding they concern, write notes to repository memory, lower the confidence of a kind of finding rejected repeatedly in the same area, and never lower security or high-severity bug findings (`app/feedback.py`, `app/review/calibrate.py`).

**FR-12 Agent notes.** After posting, the agent shall be able to write up to three notes about the repository for later reviews, with a cap per repository and no "do not report" notes about security (`app/review/reflect.py`).

**FR-13 Checklist overlay with a gate.** The system shall be able to propose new "do not report" lines for a checklist from accumulated evidence, and adopt them only if an evaluation run shows that precision does not fall and recall does not fall by more than a set margin (`app/review/learn_rules.py`, `tools/learn_rules.py`).

**FR-14 Per-repository configuration.** A `.hermesqa.yml` file in the reviewed repository shall be able to set roles, ignore patterns, conventions, the comment cap and whether a critical finding blocks the merge (`ReviewConfig`).

**FR-15 Offline command line.** The system shall review the difference between two refs of a local repository without GitHub, and shall analyse the files of the requested head even when another commit is checked out (`app/cli.py`).

**FR-16 "Check code" page.** A user without technical background shall be able to submit a public GitHub link (repository, pull request, branch or commit), pasted code or a pasted diff, watch progress in plain language, read results grouped by severity and kind, download the report and reopen earlier runs (`app/demo.py`, `app/demo_sources.py`, `app/web/static/`).

**FR-17 Technical dashboard.** The system shall show evaluation scores per configuration and per agent, and a log of each run with per-role calls, findings kept and removed, and tokens (`app/web/router.py`, `app/runlog.py`).

### Use case model

The functional requirements above are grouped below into eight use cases. Figure 24 shows who uses each one; the tables that follow describe the four main use cases step by step.

```mermaid
flowchart LR
  AUTH["Actor: PR author"]
  REV["Actor: Reviewer"]
  OWN["Actor: Repository owner / maintainer"]
  WEB["Actor: Web user"]
  subgraph SYS["HermesQA"]
    UC1(["UC1 Review a pull request automatically"])
    UC2(["UC2 Give feedback on a bot comment"])
    UC3(["UC3 Install the app and configure a repository"])
    UC4(["UC4 Check code from a link, diff or snippet"])
    UC5(["UC5 View scores and run logs"])
    UC6(["UC6 Review a local branch from the command line"])
    UC7(["UC7 Propose and gate checklist lines"])
    UC8(["UC8 Evaluate the reviewer on a data set"])
  end
  GH["System: GitHub"]
  LLM["System: LLM provider"]
  AUTH --- UC1
  REV --- UC2
  OWN --- UC3
  OWN --- UC5
  OWN --- UC6
  OWN --- UC7
  OWN --- UC8
  WEB --- UC4
  UC1 --- GH
  UC2 --- GH
  UC1 --- LLM
  UC4 --- LLM
  UC7 --- LLM
```

*Figure 24: Use case diagram.*

| Use case | Primary actor | Requirements | Entry point |
|---|---|---|---|
| UC1 Review a pull request automatically | PR author (through GitHub) | FR-1 to FR-10, FR-12 | GitHub webhook |
| UC2 Give feedback on a bot comment | Reviewer (through GitHub) | FR-11 | Reply or reaction on GitHub |
| UC3 Install the app and configure a repository | Repository owner | FR-14 | GitHub App installation, `.hermesqa.yml` |
| UC4 Check code from a link, diff or snippet | Web user | FR-16 | "Check code" page (`/`) |
| UC5 View scores and run logs | Maintainer | FR-17 | Dashboard (`/dashboard`) |
| UC6 Review a local branch from the command line | Maintainer | FR-15 | `python -m app.cli` |
| UC7 Propose and gate checklist lines | Maintainer | FR-13 | `tools/learn_rules.py` |
| UC8 Evaluate the reviewer on a data set | Maintainer | FR-15 | `eval/run_eval.py`, `eval/score.py` |

**UC1 Review a pull request automatically**

| Item | Description |
|---|---|
| Actors | PR author (primary, through GitHub); GitHub and the LLM provider (systems) |
| Trigger | A pull request is opened, reopened, marked ready for review, or receives a new push |
| Preconditions | The app is installed on the repository; the API, worker, Redis and PostgreSQL are running |
| Main flow | 1. GitHub sends a signed webhook. 2. The API verifies the signature and queues a review job. 3. The worker creates a check run, clones the head commit and reads `.hermesqa.yml`. 4. The static tools run in the sandbox; warnings outside the changed lines are dropped. 5. Roles are chosen from the changed files; secret files are excluded and flagged lines redacted. 6. Each role reviews its batches; findings are anchored by quoted code and fact-checked. 7. Findings are merged, calibrated and filtered; findings already posted are held back. 8. The worker posts one review with inline comments and completes the check run. 9. The agent writes up to three notes for later reviews |
| Alternative flows | 3a. No reviewable file: the check run completes with "success" and nothing is posted. 6a. A role fails (overload, invalid JSON): it is rerun once after the others; if it fails again, the review continues without it and says so. Any unexpected error: the check run completes as "neutral" with the error message |
| Postconditions | Comments and the check run are visible on the pull request; the run is stored in `review_runs` and `posted_comments` and in the run log |

**UC2 Give feedback on a bot comment**

| Item | Description |
|---|---|
| Actors | Reviewer (primary, through GitHub); GitHub (system) |
| Trigger | The reviewer replies to a bot comment, or reacts with thumbs up or thumbs down |
| Preconditions | The comment was posted by HermesQA and carries its fingerprint marker |
| Main flow (reply) | 1. GitHub sends a review-comment webhook. 2. A feedback job classifies the reply as accept or reject by keywords. 3. The finding is found by comment id or fingerprint. 4. The response is stored once in `feedback` and a note is written to `repo_memory` |
| Alternative flow (reaction) | GitHub sends no webhook for reactions, so reactions are read at the start of the next review of the same pull request (UC1, step 3) and stored in the same way |
| Exceptions | A reply written by a bot, or one that matches neither keyword list, is ignored |
| Postconditions | Later reviews of the repository receive the note (layer 3); a kind of finding rejected often enough has its confidence halved (layer 5) |

**UC4 Check code from a link, diff or snippet**

| Item | Description |
|---|---|
| Actor | Web user (not necessarily a developer) |
| Trigger | The user submits a public GitHub link, a pasted diff or a pasted snippet on the "Check code" page |
| Preconditions | The API is running and a model is reachable |
| Main flow | 1. The page sends the request. 2. The server checks the rate limit, validates the input and takes the single-run lock. 3. It prepares the source: for a link, the pull-request diff against its merge base from GitHub; for pasted code, a "new file" diff. 4. The review runs in a subprocess; each step is shown as a plain sentence. 5. The results are shown grouped by severity and kind, with a downloadable Markdown report |
| Alternative flows | 2a. Too many runs in the hour: HTTP 429 with the waiting time. 2b. Invalid link or text too long: HTTP 422 with a plain-language reason. 2c. Another run in progress: HTTP 409. 4a. Time limit exceeded: the job ends as failed with a message |
| Postconditions | The job, its findings and its report are kept in `data/demo_jobs/` and can be reopened from the history list; nothing is posted to GitHub |

**UC7 Propose and gate checklist lines**

| Item | Description |
|---|---|
| Actor | Maintainer; LLM provider (system) |
| Trigger | The maintainer runs `tools/learn_rules.py propose`, then `gate` |
| Preconditions | Rejections and agent notes exist in the database; a baseline evaluation result exists for the same model and configuration |
| Main flow | 1. `propose` collects rejections and notes as evidence and asks the model for at most five "do not report" lines. 2. Lines that touch security, repeat the checklist or are too long are filtered out; the rest are saved as a candidate. 3. `gate` runs the evaluation with the candidate and compares it with the baseline. 4. If precision does not fall and recall does not fall beyond the limit, the candidate is copied into the checklist overlay and recorded in `HISTORY.md` |
| Alternative flow | 4a. The gate fails: the candidate is not adopted and the checklist is unchanged |
| Postconditions | Either the overlay contains the new lines, which every later review uses, or nothing changed |

## 2. Non-Functional Requirements

| # | Requirement | How it is met | Evidence |
|---|---|---|---|
| NFR-1 Security of execution | Untrusted code is never run; analysis has no network | Container with `network_mode="none"`, `cap_drop=["ALL"]`, `no-new-privileges`, read-only source, CPU, memory and process limits | `app/sandbox.py` |
| NFR-2 Confidentiality | Secrets in the repository do not reach the model; the access token does not remain on disk | Secret-path exclusion, Gitleaks-line redaction, remote removed after clone | `selection.py`, `worker._clone` |
| NFR-3 Authenticity | Only GitHub can trigger a review | HMAC SHA-256 check; wrong or missing signature returns 401, correct returns 200 | Functional check, 12 Nov, item 7 |
| NFR-4 Robustness | One failing role or tool must not fail the review | Per-role try/except, a single rerun of failed roles, tool status reporting; learning steps wrapped so that they cannot break a review | `pipeline.py`, `worker.py` |
| NFR-5 Responsiveness | The webhook answers at once; a review completes in minutes | Queue and worker. Measured: 149 s per pull request for the combined configuration on the Python set; 88 s average over 19 public pull requests with static tools off | `eval/out-claudecode-v2`; 20-PR report |
| NFR-6 Low noise | Few, placed, non-repeated comments | Confidence threshold 0.6 (QA 0.7), minimum severity medium, at most 15 inline comments, fingerprints | `app/config.py` defaults |
| NFR-7 Measurability | The measured path is the product path | One shared LLM stage for worker, CLI and evaluation | `pipeline.py` |
| NFR-8 Portability of the model | Changing provider needs no code change | Profiles and a one-method backend protocol | `config.py`, `agent.py` |
| NFR-9 Maintainability | Automated tests and CI | 202 tests passing locally on 12 Nov; GitHub Actions jobs `pytest` and `docker` (images built, sandbox tests on the real image) green on 29 Nov | Functional check, section 6; `.github/workflows/test.yml` |

## 3. Similar Application Analysis

### 3.1 Similar Application 1: Open Code Review (Alibaba)

The facts in this subsection are those recorded in the project's own survey of 5 October 2026 (`docs/DE_XUAT_CAI_TIEN_TU_OPEN_CODE_REVIEW.md`, `docs/BAO_CAO_TUAN_2026-10-07.md`) from the tool's repository, its paper and its dataset. They were re-checked on 29 November 2026: the repository (Go, Apache-2.0) through the GitHub API, and the size of AACR-Bench (200 pull requests in 10 languages; 1,505 expert-verified issues among 2,145 comments) from the dataset file itself.

**Overview.** Open Code Review is an LLM-based pull-request reviewer written in Go and released under Apache-2.0 after internal use at Alibaba. It is accompanied by AACR-Bench, a benchmark of 200 real pull requests in 10 languages with 1,505 issues confirmed by engineers.

**What it does well.**

- It locates a comment by the code the model quotes, not by a line number from the model.
- Its filter keeps a finding by default and allows removal only on stated grounds, and never for severe security problems.
- Its language rules include a "do not report" list of remarks that are true but useless.
- File selection is deterministic, with default exclusions and secret paths that are never sent to the model.
- It is evaluated on real pull requests, and the authors publish low figures: their best agent is reported at 39.9% precision and 10.1% recall.

**Limitations relative to this project's goals.**

- No static tools: every defect, including those a fixed rule finds cheaply and without error, depends on the model.
- The filter is itself a model, with no mechanical check of its evidence. This project met exactly that failure: a judge model rejected a correct finding about `== None` and cited the flagged line itself as proof that the case was "already handled".
- The agent may read files freely, which suits an internal setting but not untrusted public pull requests.
- A single role.

**What was taken from it.** Seven changes were adopted on 5 October 2026 (commit `d2c5a0b`): anchoring by quoted code, evidence-based fact-check, file-type checklists with "do not report" sections, batching instead of silent truncation, default exclusions and secret blocking, comment fingerprints, and evaluation with a false-positive judge and real pull requests. Their measured effect is in Chapter VI.

### 3.2 Similar Application 2: a static-analysis-only pipeline

**Overview.** The conventional alternative is to run linters and security scanners in continuous integration and report their warnings on the pull request. HermesQA contains this alternative as its `static` configuration: Semgrep, Bandit, Gitleaks, Hadolint and Ruff with no LLM. It can therefore be compared on the same data.

**Measured behaviour** (`eval/out-claudecode-custom`, 35 Python cases, 15 October 2026):

| Category | Caught by `static` | Caught by `llm` |
|---|---|---|
| security | 12 / 13 | 12 / 13 |
| devops | 4 / 8 | 8 / 8 |
| bug | 4 / 7 | 7 / 7 |
| style | 1 / 3 | 3 / 3 |
| performance | 0 / 1 | 1 / 1 |
| test | 0 / 4 | 4 / 4 |

**Limitations.** The static pipeline is as good as the LLM on security patterns and costs no tokens, but it found none of the test-related defects and about half of the bug and DevOps defects. On real repositories most of its warnings concerned lines the pull request had not touched. It was also the slowest stage: about 107 s per pull request in that run, most of it Semgrep loading rules (later reduced; Chapter VI, 2.8).

### 3.3 Other tools

Commercial AI reviewers, such as GitHub Copilot code review and CodeRabbit, are offered as paid services. They were not used in this project and are therefore not compared here: their internals are closed, so the contribution of each stage could not be measured, and no results of theirs on the data sets used in Chapter VI were available. The comparison in this chapter is limited to systems whose behaviour could be observed directly.

## 4. Key Differentiating Features

- **Hybrid by construction.** Static findings are produced first and given to the LLM as "already reported", and findings from both sources are merged by position under explicit rules (Chapter VI, 2.4).
- **Software checks the model.** Line placement, scope, fact-check evidence and "missing test" claims are each verified by code, not by a second opinion from the model.
- **Three roles with a router.** Roles are selected per pull request and have separate prompts, checklists and confidence thresholds.
- **Sandboxed analysis of untrusted code.**
- **Five learning layers with guards.** Human feedback, agent notes, memory selected per file batch and role, a gated checklist overlay, and confidence calibration; security findings cannot be taught away.
- **One measured path.** Evaluation, CLI and worker call the same function.

## 5. Conclusion of the Analysis

Open Code Review solves placement, filtering and operation well and those ideas were adopted. A static-only pipeline is strong on security patterns and blind elsewhere. HermesQA's position is the combination, with the added principle that anything the model asserts which software can check, software checks. Whether the combination is in fact better than its parts is an empirical question, answered in Chapter VI: yes on injected defects, no on the real-pull-request benchmark.

---

# V. Software Design

## 1. Architecture

### 1.1 Overview

![Figure 2: Overall pipeline](../pipeline.png)

*Figure 2: Overall pipeline: inputs, the eight worker steps, LLM back ends, outputs and the five learning loops.*

The system has four layers.

| Layer | Components | Responsibility |
|---|---|---|
| Entry | `app/main.py` (webhook, pages), `app/demo.py` (demo API), `app/cli.py` | Accept a request, validate it, start a review |
| Orchestration | `app/worker.py`, Redis/RQ | Run the eight steps for one pull request; isolate failures |
| Review core | `app/review/*` | Diff handling, static collection, routing, LLM stage, post-processing, reporting, learning |
| Integration and storage | `app/github_app.py`, `app/sandbox.py`, `app/memory.py`, `app/runlog.py` | GitHub API, Docker, PostgreSQL, run logs |

```mermaid
flowchart LR
  GH[GitHub] -- webhook --> API[FastAPI api]
  U[Browser] -- "/ and /dashboard" --> API
  API -- enqueue --> R[(Redis)]
  R --> W[RQ worker]
  W -- docker run, no network --> S[Sandbox: semgrep, bandit, gitleaks, hadolint, ruff]
  W -- OpenAI-compatible --> L[LLM back end]
  W --> P[(PostgreSQL)]
  W -- review + check run --> GH
  CLI[app.cli] --> CORE[app.review core]
  W --> CORE
  API -- demo job --> CLI
  EV[eval scripts] --> CLI
```

*Figure 12: Component diagram.*

### 1.2 The review flow in detail

![Figure 3: Detailed review flow](../pipeline_review_chi_tiet.png)

*Figure 3: Detailed review flow in three lanes: routing; LLM review and verification; filtering and selection of comments.*

The LLM stage has six steps; the deterministic ones are done by software, not by the model:

1. select the files to send (exclude secret and generated paths);
2. redact lines that Gitleaks marked;
3. split files by role and into batches by character budget (60,000 characters per call, 30,000 per file by default);
4. call the LLM for each batch with the checklist for the file types in it;
5. drop findings outside the batch and anchor the rest by quoted code;
6. fact-check: the model states a ground for removal and the software verifies it.

A role that fails (provider overload, malformed JSON) does not fail the review. It is recorded, and rerun once after the other roles have finished.

### 1.3 Roles and routing

![Figure 4: How the agents interact](../pipeline_agents_interaction.png)

*Figure 4: How the agents interact. Part A is one review, part B the link between reviews of the same repository, part C the maintenance tools. Each numbered arrow is a message that software receives from one agent, checks, and only then hands to the next (source: `docs/pipeline_agents_interaction.html`, English version of the diagram of 26 November 2026; a per-stage view of the same flow, in Vietnamese, is in `docs/pipeline_agents_khau.png`).*

An "agent" in HermesQA is a system prompt run on the shared model; there are seven. Five run on every pull request: the SE, QA and DevOps roles, the fact-check agent and the reflection agent. Two run only when the maintainer starts them: the checklist proposer (`tools/learn_rules.py`) and the evaluation judge. No agent calls another directly. Every hand-over passes either through deterministic Python code, which checks it first (anchoring, the evidence check of the fact-check, merging, thresholds), or through repository memory, which carries notes and feedback to the next review. The human reviewer remains the final authority.

| Changed files | Roles selected |
|---|---|
| Source code other than tests | SE and QA |
| Test files only | QA |
| Dockerfile, CI workflow, compose, Kubernetes, Terraform, dependency manifests | DevOps (in addition) |
| Anything else (documentation, configuration) | SE |

Each role's system prompt is a Markdown skill file (`app/skills/<Role>/SKILL.md`). Checklists live in `app/skills/rules/` (Python, JavaScript/TypeScript, Go, Java, Dockerfile, dependencies, CI, tests, default) and are attached according to the files in the batch.

### 1.4 Security design

- The pull-request code is never executed. Only static tools read it, inside a container with no network, no capabilities and resource limits.
- The static tools may read files that contain secrets; the LLM may not. Secret paths are excluded and flagged lines redacted before any prompt is built.
- The GitHub token is a short-lived installation token and is removed from the clone's remote immediately after fetching.
- The webhook verifies an HMAC SHA-256 signature.
- Learning cannot disable security findings: reject notes about security are advisory only, the agent may not write "do not report" notes about security, proposed checklist lines that touch security are filtered out, and calibration never lowers security or high-severity bug findings.

### 1.5 Learning layers

| Layer | Trigger | Mechanism | LLM needed |
|---|---|---|---|
| 1 Human feedback | Reply to a bot comment, or thumbs up/down | Classified as accept or reject and stored with the finding's fingerprint; a note is written to repository memory | No |
| 2 Agent notes | After each review | One extra call in which the agent looks back at what was kept and what the fact-check removed, and writes 0 to 3 notes | Yes |
| 3 Memory selection | Every LLM call | Notes ranked for the batch: same file, same directory, repository-wide; human notes first; at most 20 lines | No |
| 4 Checklist overlay | Run by the maintainer | Proposed "do not report" lines adopted only if an evaluation gate passes | Yes (propose), evaluation (gate) |
| 5 Confidence calibration | Every review | A rule-and-directory key rejected at least twice and in at least 67% of its feedback has its confidence halved before thresholds apply | No |

## 2. GUI

HermesQA has three user-facing surfaces: the pull request on GitHub, the "Check code" page and the technical dashboard. The two web pages share one style sheet and script with a light and dark theme and need no build step.

### 2.1 GitHub pull request

Each inline comment shows a severity marker, the category, a title, an explanation, an optional suggested fix, the role and confidence, and an invitation to react or reply. A hidden HTML marker carries the finding's fingerprint so that later feedback can be tied to it. The review body summarises each role and lists findings that could not be placed inline. A check run carries the conclusion: `failure` only when a critical finding exists and the repository opted to block on critical, `neutral` when there is a critical or high finding, otherwise `success`.

![Figure 5: Bot comments on a real pull request](figures/fig05_pr_comments.png)

*Figure 5: Bot comments on a real pull request (PR #1 of `zuberg0811/HermesQA`, "Files changed" view). Each comment carries severity, category, the merged evidence from other tools at the same location, a suggested fix, source and confidence. Under the first comment, the author's reply "không phải lỗi, cố ý" ("not a bug, intentional") is the kind of feedback that process 7.0 records.*

![Figure 6: Check run](figures/fig06_check_run.png)

*Figure 6: GitHub check run produced by HermesQA on the fourth push to PR #1. The summary shows one role (SE) that timed out without failing the review, the count of findings, and that three findings from the previous review were still valid and not posted again; the details panel holds the full Markdown report.*

### 2.2 "Check code" page (`/`)

Written for people who are not developers. The input panel accepts a public GitHub link, pasted code or a pasted diff, and offers built-in examples. While a job runs, progress is shown as plain sentences. Results are grouped by severity (critical, should fix, could fix, suggestion) and by kind (security, logic error, testing and so on), with the location described in words. The report can be downloaded as Markdown and earlier runs reopened. Limits: a configurable number of runs per hour per IP address (default 3; 10 in the Docker deployment used for the project), one run at a time (HTTP 409 when busy), a diff of at most 400,000 characters and pasted text of at most 200,000.

![Figure 7: Check code page, input](figures/fig07_home_input.png)

*Figure 7: "Check code" page, input panel, with the three input modes (GitHub link, pasted code, pasted diff) and the list of earlier checks. The interface is in Vietnamese, the language of its intended users.*

![Figure 8: Check code page, results](figures/fig08_home_result.png)

*Figure 8: "Check code" page after a finished check of scikit-learn PR #35369: the progress steps in plain language, the count by severity, filters by kind, and the first finding with location, explanation and suggested fix.*

### 2.3 Technical dashboard (`/dashboard`)

| Tab | Content |
|---|---|
| Overview | Current precision, recall and F1 on each evaluation set, a table of all configurations, the ten most recent runs |
| Agents | What each role does; precision per role and per static tool on the evaluation set; per-role statistics over all runs (raw findings, kept, removed by verification, tokens) |
| Runs | The log of each review: calls per role, findings produced, kept and removed with reasons, files skipped |

Scores on the dashboard are recomputed with the same function as the scoring script, so they always agree with the result files.

![Figure 9: Dashboard overview](figures/fig09_dashboard.png)

*Figure 9: Dashboard overview: F1 of each configuration on the two current evaluation sets, the table of precision and recall recomputed from `eval/out*`, and the most recent runs.*

![Figure 10: Dashboard agents](figures/fig10_agents.png)

*Figure 10: Dashboard, per-agent scores: precision of each role and each static tool on the evaluation sets, per configuration.*

![Figure 11: Dashboard run detail](figures/fig11_run.png)

*Figure 11: Dashboard, run detail of the same scikit-learn review: findings kept and removed, tokens, the timeline of steps per role, and each role's calls and summary.*

## 3. Data Management and Persistence

### 3.1 Relational store

PostgreSQL holds four tables, defined in `app/memory.py`. Missing columns are added at start-up, and one column type was migrated during the project (section VI, 2.6).

```mermaid
erDiagram
  REVIEW_RUNS {
    int id PK
    string repo
    int pr_number
    string head_sha
    json roles
    json findings
    string conclusion
    datetime created_at
  }
  POSTED_COMMENTS {
    int id PK
    string repo
    int pr_number
    string fingerprint
    string head_sha
    bigint comment_id
    string file
    string category
    string title
    string source
    string severity
    string role
    datetime created_at
  }
  FEEDBACK {
    int id PK
    string repo
    int pr_number
    string fingerprint
    bigint comment_id
    string kind
    string channel
    string author
    text body
    datetime created_at
  }
  REPO_MEMORY {
    int id PK
    string repo
    text note
    string source
    string kind
    string fingerprint
    string file
    string category
    datetime created_at
  }
  POSTED_COMMENTS ||--o{ FEEDBACK : "fingerprint"
  FEEDBACK ||--o| REPO_MEMORY : "produces note"
```

*Figure 13: Entity-relationship diagram. The link between tables is the finding fingerprint, not a foreign key.*

| Table | Purpose | Notable fields |
|---|---|---|
| `review_runs` | One row per completed review | roles, findings (JSON), conclusion |
| `posted_comments` | What was posted, so that it is not posted again and so that feedback can be traced | `fingerprint`, `comment_id` (BIGINT) |
| `feedback` | Each raw human response, recorded once | `kind` (accept or reject), `channel` (reply or reaction) |
| `repo_memory` | Notes fed to later reviews | `source` (feedback, agent or manual), `kind`, `file`, `category` |

### 3.2 The finding model

A finding (`app/review/schemas.py`) carries `file`, `line`, `severity` (critical, high, medium, low), `category`, a list of secondary `categories` kept when findings are merged, `title`, `explanation`, `suggested_fix`, `confidence` (0 to 1), `role`, `source` (llm or a tool name), `existing_code` (the lines the model quoted), `anchor` (how it was placed) and `fingerprint`.

The fingerprint is a hash of file, kind and the content of the code line, not the line number, which shifts between pushes, and not the model's title, which is worded differently on each run. Static findings add the rule identifier.

### 3.3 File-based data

| Location | Content |
|---|---|
| `data/runs/` | One JSON document per run for the dashboard, created at the start with status `running` and updated per step |
| `data/demo_jobs/` | Jobs of the "Check code" page |
| `data/rules_candidates/` | Proposed checklist lines awaiting the gate |
| `eval/out*/` | Findings, timing and tokens per case and configuration, with `results.md` |
| `eval/ground_truth*.json` | File, line and accepted categories of each injected defect |

## 4. UML

### 4.1 Class diagram of the review core

```mermaid
classDiagram
  class Finding {
    +str file
    +int line
    +Severity severity
    +str category
    +list categories
    +str title
    +str explanation
    +str suggested_fix
    +float confidence
    +str role
    +str source
    +str existing_code
    +str anchor
    +str fingerprint
  }
  class AgentOutput {
    +str summary
    +list~Finding~ findings
  }
  class ReviewConfig {
    +list roles
    +list ignore
    +str conventions
    +int max_comments
    +bool block_on_critical
  }
  class AgentBackend {
    <<protocol>>
    +run(role, prompt) AgentOutput
  }
  class OpenAICompatBackend
  class AnthropicBackend
  class HermesCLIBackend
  class LLMReview {
    +list~Finding~ findings
    +dict summaries
    +list failed_roles
    +list skipped
    +list removed
    +Counter stats
    +meta() dict
  }
  class ChangedFile {
    +str path
    +dict new_lines
    +set added_lines
  }
  AgentBackend <|.. OpenAICompatBackend
  AgentBackend <|.. AnthropicBackend
  AgentBackend <|.. HermesCLIBackend
  AgentOutput o-- Finding
  LLMReview o-- Finding
  LLMReview ..> AgentBackend : run_llm_review uses
  LLMReview ..> ChangedFile
```

*Figure 14: Class diagram of the review core.*

### 4.2 Sequence of one pull-request review

```mermaid
sequenceDiagram
  participant GH as GitHub
  participant API as FastAPI
  participant Q as Redis/RQ
  participant W as Worker
  participant SB as Sandbox
  participant LLM as LLM back end
  participant DB as PostgreSQL
  GH->>API: pull_request webhook (signed)
  API->>API: verify HMAC
  API->>Q: enqueue review job
  API-->>GH: 200
  Q->>W: review_pull_request
  W->>GH: create check run, get diff
  W->>SB: run static tools (no network)
  SB-->>W: tool outputs
  W->>W: scope to hunks, stale scan
  W->>GH: read reactions on earlier comments
  W->>DB: store feedback, load memory
  loop each selected role, each batch
    W->>LLM: review prompt
    LLM-->>W: findings (JSON)
    W->>W: drop out of scope, anchor by quoted code
    W->>LLM: fact-check prompt
    LLM-->>W: removal grounds
    W->>W: verify grounds, keep or remove
  end
  W->>W: dedupe, calibrate, thresholds, cap, fingerprints
  W->>GH: post review, complete check run
  W->>DB: save posted comments and run
  W->>LLM: reflect (0 to 3 notes)
  W->>DB: save agent notes
```

*Figure 15: Sequence diagram of one pull-request review.*

### 4.3 Sequence of the feedback loop

```mermaid
sequenceDiagram
  participant R as Reviewer
  participant GH as GitHub
  participant API as FastAPI
  participant W as Worker
  participant DB as PostgreSQL
  R->>GH: reply to a bot comment
  GH->>API: pull_request_review_comment webhook
  API->>W: ingest_feedback job
  W->>DB: find posted comment by id or fingerprint
  W->>W: classify reply as accept or reject
  W->>DB: insert feedback, add repo_memory note
  R->>GH: thumbs down on another comment
  Note over GH,W: no webhook exists for reactions
  R->>GH: push a new commit
  GH->>API: pull_request webhook
  API->>W: review job
  W->>GH: list reactions on earlier comments
  W->>DB: insert feedback, add note
  W->>W: calibrate confidence from feedback profile
```

*Figure 16: Sequence diagram of the feedback loop.*

## 5. Data Flow Diagrams

The UML diagrams above describe the structure of the code and the order of calls. The data flow diagrams (DFDs) in this section describe something different: what data enters the system, where it is transformed, where it is stored, and what leaves. They are drawn top-down, from a context diagram (level 0) to one level-1 diagram for the whole system and three level-2 diagrams for the processes that carry most of the logic.

**Notation.** The diagrams follow the Yourdon–DeMarco convention, adapted to the rendering tool:

| Symbol | Meaning |
|---|---|
| Rectangle | External entity: a person or system outside HermesQA that sends or receives data |
| Rounded box with a number (1.0, 4.3 …) | Process: transforms incoming data into outgoing data |
| Cylinder labelled D1 … D10 | Data store: data at rest, in PostgreSQL, Redis or files |
| Labelled arrow | Data flow: names the data that moves, not the action |

Each level-2 diagram is balanced against its parent: the flows that enter and leave a level-2 diagram are the same as those that enter and leave the corresponding process in level 1.

### 5.1 Context diagram (level 0)

```mermaid
flowchart LR
  GH["GitHub<br/>(repositories, PR authors, reviewers)"]
  WU["Web user<br/>(Check code page)"]
  MT["Maintainer<br/>(CLI, dashboard, learning tools)"]
  LLM["LLM provider"]
  P0(["0<br/>HermesQA"])

  GH -- "signed webhook events" --> P0
  GH -- "source at head commit, PR diff,<br/>reactions, public PR metadata" --> P0
  P0 -- "check run, review with inline comments" --> GH
  WU -- "GitHub link, pasted code or pasted diff" --> P0
  P0 -- "progress, grouped findings,<br/>Markdown report" --> WU
  MT -- "CLI review request,<br/>evaluation and learning commands" --> P0
  P0 -- "dashboard scores, run logs,<br/>candidate checklist lines" --> MT
  P0 -- "redacted code batches, checklists,<br/>memory notes" --> LLM
  LLM -- "findings, removal grounds,<br/>notes (JSON)" --> P0
```

*Figure 17: Context diagram (DFD level 0).*

The context diagram treats HermesQA as a single process and shows its four external entities.

| External entity | Data sent to HermesQA | Data received from HermesQA |
|---|---|---|
| GitHub | Webhook events for opened and updated pull requests and for replies to bot comments, signed with HMAC SHA-256; the repository at the head commit; the pull-request diff; reactions on earlier bot comments; for the web page, the metadata and diff of a public pull request | A check run with a conclusion, and one review containing inline comments and a summary |
| Web user | A public GitHub link, a pasted code snippet or a pasted diff | Progress messages, findings grouped by severity and kind, a downloadable Markdown report |
| Maintainer | A local review request through `app.cli`, evaluation runs, the `propose` and `gate` commands of learning layer 4 | Scores and run details on the dashboard, result files, candidate checklist lines for approval |
| LLM provider | (none on its own initiative) | Prompts containing code batches with secrets removed, the role's checklist and selected memory notes |

PR authors and reviewers do not talk to HermesQA directly. Everything they do (opening a pull request, pushing, replying, reacting) reaches the system through GitHub, so they are grouped inside the GitHub entity. The LLM provider is outside the system boundary because it is a third-party service: the most important property of this diagram is what does **not** flow to it, namely files on the secret list, lines marked by Gitleaks and the GitHub token (section V, 1.4).

### 5.2 Level-1 diagram

The level-1 diagram opens process 0 into ten processes and ten data stores. To keep it legible it is drawn in two parts that use the same numbering and the same stores: part A is the review path, which runs for every pull request and every web request; part B is the learning and monitoring path. A dashed box marks a flow that continues in the other part. An entity drawn twice in one part (marked with \*) is the same entity, repeated only to avoid crossing lines.

```mermaid
flowchart TB
  GH["GitHub"]
  WU["Web user"]
  P1(["1.0<br/>Accept and<br/>validate request"])
  D1[("D1 Job queue (Redis)")]
  D2[("D2 Demo jobs")]
  P2(["2.0<br/>Acquire code<br/>and diff"])
  P3(["3.0<br/>Static analysis"])
  P4(["4.0<br/>Multi-role<br/>LLM review"])
  D8[("D8 Skills and checklists")]
  D5[("D5 repo_memory")]
  LLM["LLM provider"]
  P5(["5.0<br/>Filter and decide"])
  D4[("D4 feedback")]
  D3[("D3 posted_comments")]
  P6(["6.0<br/>Publish results"])
  D6[("D6 review_runs")]
  D7[("D7 Run logs")]
  GH2["GitHub *"]
  WU2["Web user *"]
  C8["to 8.0 (part B)"]:::conn
  C7["to 7.0 (part B)"]:::conn

  GH -- "signed webhook" --> P1
  WU -- "link, code or diff" --> P1
  P1 -- "review job, feedback job" --> D1
  D1 -- "feedback job" --> C7
  P1 -- "queued job" --> D2
  P1 -- "job id or rejection" --> WU2
  D1 -- "review job" --> P2
  GH -- "repository at head, PR diff" --> P2
  P2 -- "checkout, changed paths" --> P3
  P2 -- "hunks, repo config" --> P4
  P3 -- "static findings, secret lines" --> P4
  P3 -- "static findings in hunks" --> P5
  D8 -- "role prompt, checklists" --> P4
  D5 -- "ranked notes" --> P4
  P4 -- "prompts" --> LLM
  LLM -- "findings, removal grounds" --> P4
  P4 -- "verified LLM findings" --> P5
  P4 -- "removed findings" --> C8
  D4 -- "feedback profile" --> P5
  D3 -- "fingerprints already posted" --> P5
  P5 -- "comments, overflow, conclusion" --> P6
  P6 -- "review, check run" --> GH2
  P6 -- "posted findings" --> D3
  P6 -- "run summary" --> D6
  P6 -- "step events, counts, tokens" --> D7
  P6 -- "findings, report" --> D2
  D2 -- "progress, results" --> WU2
  P6 -- "kept findings" --> C8

  classDef conn fill:#ffffff,stroke-dasharray:5 5
```

*Figure 18: DFD level 1, part A: the review path.*

```mermaid
flowchart LR
  F46["from 4.0 and 6.0 (part A)"]:::conn
  GH["GitHub"]
  MT["Maintainer"]
  P7(["7.0<br/>Learn from<br/>human feedback"])
  P8(["8.0<br/>Agent reflection"])
  P9(["9.0<br/>Propose and gate<br/>checklist lines"])
  P10(["10.0<br/>Monitor and<br/>evaluate"])
  LLM["LLM provider"]
  D1[("D1 Job queue (Redis)")]
  D3[("D3 posted_comments")]
  D4[("D4 feedback")]
  D5[("D5 repo_memory")]
  D7[("D7 Run logs")]
  D8[("D8 Skills and checklists")]
  D9[("D9 Evaluation sets and results")]
  D10[("D10 Rule candidates")]
  MT2["Maintainer *"]

  D1 -- "reply text, parent id" --> P7
  GH -- "reactions, parent comment" --> P7
  D3 -- "posted finding" --> P7
  P7 -- "comment ids" --> D3
  P7 -- "accept or reject" --> D4
  P7 -- "feedback note" --> D5

  F46 -- "kept and removed findings" --> P8
  P8 -- "reflection prompt" --> LLM
  LLM -- "0 to 3 notes" --> P8
  P8 -- "agent notes" --> D5

  MT -- "propose or gate command" --> P9
  D4 -- "rejections" --> P9
  D5 -- "notes" --> P9
  P9 -- "proposal prompt" --> LLM
  LLM -- "proposed lines" --> P9
  P9 -- "candidate overlay" --> D10
  D10 -- "candidate overlay" --> P9
  D9 -- "baseline and gate scores" --> P9
  P9 -- "adopted overlay (gate passed)" --> D8

  MT -- "dashboard request" --> P10
  D7 -- "run logs" --> P10
  D9 -- "results per configuration" --> P10
  P10 -- "scores, run detail" --> MT2

  classDef conn fill:#ffffff,stroke-dasharray:5 5
```

*Figure 19: DFD level 1, part B: learning and monitoring.*

**Processes.**

| No. | Process | Input → output | Implemented in |
|---|---|---|---|
| 1.0 | Accept and validate request | A webhook is accepted only with a valid HMAC signature and turned into a review job or a feedback job. A web request is accepted only if it passes the rate limit, the size limits and the single-run lock, and becomes a job record | `app/main.py`, `app/demo.py` |
| 2.0 | Acquire code and diff | Clones the repository at the head commit with a short-lived token, which is removed from the remote immediately; reads `.hermesqa.yml`; parses the diff and drops binary, deleted and ignored files | `app/worker.py`, `app/review/diff_utils.py` |
| 3.0 | Static analysis | Runs Semgrep, Bandit, Gitleaks, Hadolint and Ruff in a sandbox with no network, adds the expired-key and outdated-code scan, keeps only findings inside the changed hunks | `app/sandbox.py`, `app/review/stale.py`, `app/review/pipeline.py` |
| 4.0 | Multi-role LLM review | Turns the diff, the static findings, the checklists and the memory notes into verified LLM findings (detailed in 5.3) | `app/review/pipeline.py`, `app/review/agent.py` |
| 5.0 | Filter and decide | Merges static and LLM findings, lowers confidence for kinds the repository has rejected (layer 5), applies thresholds and the comment cap, separates findings already posted, computes the conclusion | `app/review/postprocess.py`, `app/review/calibrate.py` |
| 6.0 | Publish results | Posts the review and completes the check run, records what was posted and the run; for the web page and the CLI, writes findings and a Markdown report instead of posting | `app/github_app.py`, `app/review/report.py`, `app/memory.py`, `app/runlog.py` |
| 7.0 | Learn from human feedback | Turns replies and reactions into accept or reject records and memory notes (layer 1, detailed in 5.4) | `app/feedback.py` |
| 8.0 | Agent reflection | After publishing, asks the model to compare what was kept with what the fact-check removed and to write at most three notes (layer 2) | `app/review/reflect.py` |
| 9.0 | Propose and gate checklist lines | Collects rejections and notes as evidence, asks the model for at most five "do not report" lines, runs the evaluation with the candidate, and copies it into the checklist overlay only if precision does not fall and recall does not fall beyond the limit (layer 4) | `tools/learn_rules.py`, `app/review/learn_rules.py` |
| 10.0 | Monitor and evaluate | Reads run logs and evaluation results and recomputes precision, recall and F1 with the same function as the scoring script | `app/web/router.py` (`/dashboard`), `eval/` |

**Data stores.**

| Store | Holds | Written by | Read by |
|---|---|---|---|
| D1 Job queue (Redis) | Review and feedback jobs waiting for the worker | 1.0 | 2.0, 7.0 |
| D2 Demo jobs (`data/demo_jobs/`) | One JSON file per web request: status, steps, findings, report | 1.0, 6.0 (and the progress parser, 5.5) | the web page |
| D3 `posted_comments` | Fingerprint and GitHub comment id of every posted finding | 6.0, 7.0 (comment ids) | 5.0, 7.0 |
| D4 `feedback` | Each human response, recorded once, with kind and channel | 7.0 | 5.0, 9.0 |
| D5 `repo_memory` | Notes from feedback, from the agent and from the maintainer | 7.0, 8.0 | 4.0, 9.0 |
| D6 `review_runs` | One row per completed review: roles, findings, conclusion | 6.0 | history; not read by the review path |
| D7 Run logs (`data/runs/`) | One JSON document per run, updated after each step | 2.0–6.0 (drawn from 6.0 for clarity) | 10.0 |
| D8 Skills and checklists (`app/skills/`) | Role prompts, checklists per file type, the adopted "do not report" overlay | 9.0 (overlay only, after the gate) | 4.0 |
| D9 Evaluation (`eval/`) | Ground truth of injected defects, benchmark cases, results per configuration | evaluation scripts | 9.0, 10.0 |
| D10 Rule candidates (`data/rules_candidates/`) | Proposed overlay lines waiting for the gate | 9.0 | 9.0 (gate step) |

**Reading the diagram.** Part A (1.0 to 6.0) is the review path, which runs for every pull request. Part B (7.0 to 10.0) is the learning and monitoring path. The two parts meet in four stores: D3 lets feedback be traced to the finding it is about; D4 and D5 carry what was learnt back into the next review (into 5.0 and 4.0 respectively); D8 is the only place where learning changes the instructions given to the model, and only 9.0 writes to it, after an evaluation has passed. No learning flow goes directly into the prompts without passing through a store, which is why every learnt effect can be inspected and reverted.

The same processes 2.0 to 6.0 also serve the CLI and the evaluation scripts. In that case the job does not come from D1 but from the command line, the diff comes from `git diff base...head` on a local repository, nothing is posted to GitHub, and memory notes come from a file instead of D5 when the `--memory-file` option is used.

### 5.3 Level-2 diagram: process 4.0, multi-role LLM review

```mermaid
flowchart TB
  IN1["from 2.0: hunks, repo config"]
  IN2["from 3.0: static findings, secret lines"]
  D8[("D8 Skills and checklists")]
  D5[("D5 repo_memory")]
  LLM["LLM provider"]
  OUT5["to 5.0"]
  OUT8["to 8.0"]

  P41(["4.1<br/>Route files<br/>to roles"])
  P42(["4.2<br/>Select files<br/>to send"])
  P43(["4.3<br/>Redact<br/>flagged lines"])
  P44(["4.4<br/>Batch by role<br/>and budget"])
  P45(["4.5<br/>Build prompt<br/>and call model"])
  P46(["4.6<br/>Scope and<br/>anchor findings"])
  P47(["4.7<br/>Fact-check and<br/>verify grounds"])
  P48(["4.8<br/>Rerun failed<br/>role once"])

  IN1 -- "changed files, configured roles" --> P41
  P41 -- "selected roles (SE, QA, DevOps)" --> P42
  IN1 -- "file contents, hunks" --> P42
  P42 -- "skipped files and reasons" --> OUT5
  P42 -- "files allowed to be sent" --> P43
  IN2 -- "lines marked by Gitleaks" --> P43
  P43 -- "redacted patches" --> P44
  P44 -- "batches (60,000 chars per call)" --> P45
  D8 -- "role prompt, checklists for file types" --> P45
  D5 -- "notes ranked for this batch (max 20)" --> P45
  IN2 -- "static summary for batch files" --> P45
  IN1 -- "conventions from .hermesqa.yml" --> P45
  P45 -- "review prompt" --> LLM
  LLM -- "raw findings (JSON)" --> P45
  P45 -- "raw findings" --> P46
  P45 -- "failed role (overload, bad JSON)" --> P48
  P48 -- "retry request" --> P45
  P46 -- "anchored findings" --> P47
  P47 -- "fact-check prompt" --> LLM
  LLM -- "removal grounds" --> P47
  P47 -- "verified findings" --> OUT5
  P47 -- "removed findings with reasons" --> OUT8
```

*Figure 20: DFD level 2 of process 4.0, multi-role LLM review.*

| No. | Process | What happens to the data | Why it matters |
|---|---|---|---|
| 4.1 | Route files to roles | The changed paths are matched against the routing table in section V, 1.3 (source → SE and QA, tests → QA, infrastructure → DevOps in addition, others → SE); roles listed in `.hermesqa.yml` override the default | Only the roles relevant to the change are paid for |
| 4.2 | Select files to send | Secret files (keys, `.env`, certificates) and generated files (lock files, minified bundles) are removed from the set and listed as skipped | These files never reach the provider; the report says which were skipped and why |
| 4.3 | Redact flagged lines | Lines that Gitleaks marked as secrets are replaced in the patch before the prompt is built | A secret inside an ordinary source file is also kept from the provider |
| 4.4 | Batch by role and budget | Files are grouped per role into batches of at most 60,000 characters per call and 30,000 per file | Large pull requests are reviewed in several calls; a single file above the limit is cut and the cut is recorded, so the report states what was not reviewed |
| 4.5 | Build prompt and call model | The prompt combines the role's skill file, the checklists for the file types in the batch, the memory notes ranked for these files (same file, then same directory, then repository-wide; human notes first), a summary of static findings and the repository conventions | Each batch gets context about itself, not the twenty most recent notes |
| 4.6 | Scope and anchor findings | Findings about files outside the batch are dropped; the rest are placed on a line by searching for the code the model quoted, not by trusting the line number it gave | Solves the line-number problem described in section VI, 2.2 |
| 4.7 | Fact-check and verify grounds | A second call asks the model which findings should be removed, allowing only two grounds: (A) the code the finding describes does not exist in the diff or context, or (B) a specific line, quoted verbatim, directly contradicts the finding. Software then checks the ground: for A, that the quoted code is really absent; for B, that the evidence line exists and is not the flagged line itself. Security findings and bugs of high severity or above are never removed | A finding is removed only for a reason that can be verified; removed findings are kept with their reason for the run log and for 8.0 |
| 4.8 | Rerun failed role once | A role that failed because the provider was overloaded or returned invalid JSON is recorded and rerun once after the other roles have finished | One failed role does not fail the whole review |

### 5.4 Level-2 diagram: process 7.0, learning from human feedback

```mermaid
flowchart TB
  D1[("D1 Job queue")]
  GH["GitHub"]
  P6["from 6.0: review posted"]
  D3[("D3 posted_comments")]
  D4[("D4 feedback")]
  D5[("D5 repo_memory")]
  P5["to 5.0: calibration"]

  P71(["7.1<br/>Link comment ids"])
  P72(["7.2<br/>Classify reply"])
  P73(["7.3<br/>Resolve parent<br/>comment"])
  P74(["7.4<br/>Read and classify<br/>reactions"])
  P75(["7.5<br/>Record feedback<br/>and write note"])

  P6 -- "review id" --> P71
  GH -- "inline comments with hidden fingerprint" --> P71
  P71 -- "comment id per fingerprint" --> D3

  D1 -- "reply text, author, parent id" --> P72
  P72 -- "accept or reject (bots and unclear replies ignored)" --> P73
  D3 -- "posted finding by comment id" --> P73
  GH -- "parent comment body (fallback)" --> P73
  P73 -- "finding + kind + quote" --> P75

  GH -- "thumbs up / thumbs down on bot comments" --> P74
  D3 -- "posted finding by fingerprint" --> P74
  P74 -- "finding + kind" --> P75

  P75 -- "feedback row (once per comment and channel)" --> D4
  P75 -- "note: accepted or rejected, with file and category" --> D5
  D4 -- "rejections per rule and directory" --> P5
```

*Figure 21: DFD level 2 of process 7.0, learning from human feedback.*

| No. | Process | What happens to the data |
|---|---|---|
| 7.1 | Link comment ids | Right after a review is posted, the inline comments are listed from GitHub; the fingerprint carried in each comment's hidden marker is matched to the row in D3 and the GitHub comment id is stored. This is what lets a later reply be traced back to the finding it answers |
| 7.2 | Classify reply | A reply to a bot comment arrives as a feedback job. Replies written by bots are ignored. The text is classified as accept or reject by keyword rules, without an LLM; a reply that matches neither is ignored rather than guessed |
| 7.3 | Resolve parent comment | The finding is found in D3 by comment id; if the id was not linked, the parent comment is fetched from GitHub and the fingerprint is read from its marker |
| 7.4 | Read and classify reactions | GitHub sends no webhook for reactions, so at the start of the next review of the same pull request the worker lists the bot's comments and reads their thumbs up and thumbs down |
| 7.5 | Record feedback and write note | Each response is stored once in D4 and turned into a short note in D5 that names the file, the category and, for replies, a quote. Notes about security findings are advisory only and cannot tell the agent to stop reporting them |

The two outputs of 7.0 take effect in different places. The notes in D5 are read by process 4.5 during the next review, so the model sees them (layer 3). The rows in D4 are read by process 5.0, which halves the confidence of a rule-and-directory key rejected at least twice and in at least 67% of its feedback, without asking the model (layer 5). Security and high-severity bug findings are never lowered.

### 5.5 Level-2 diagram: the "Check code" path (processes 1.0, 2.0 and 6.0 for a web request)

```mermaid
flowchart TB
  WU["Web user"]
  GH["GitHub (public API and git)"]
  D2[("D2 Demo jobs")]
  D7[("D7 Run logs")]

  P11(["1.1<br/>Identify user and<br/>check rate limit"])
  P12(["1.2<br/>Validate input"])
  P13(["1.3<br/>Take single-run lock<br/>and create job"])
  P21(["2.1<br/>Prepare source"])
  P22(["2.2<br/>Run CLI review<br/>(2.0 to 5.0)"])
  P61(["6.1<br/>Parse progress"])
  P62(["6.2<br/>Collect results"])

  WU -- "link, code or diff" --> P11
  P11 -- "429 with retry time" --> WU
  P11 -- "request + user id (from IP)" --> P12
  P12 -- "422 with plain-language reason" --> WU
  P12 -- "validated request" --> P13
  P13 -- "409 when busy" --> WU
  P13 -- "queued job" --> D2
  P13 -- "job id" --> WU
  P13 -- "source spec" --> P21
  GH -- "PR head and base, merge base,<br/>depth-1 fetch" --> P21
  P21 -- "temporary repository + diff file" --> P22
  P22 -- "log lines" --> P61
  P61 -- "steps and current step" --> D2
  P22 -- "step events" --> D7
  P22 -- "findings.json, report.md" --> P62
  P62 -- "status, findings, report" --> D2
  D2 -- "progress, results, report download" --> WU
```

*Figure 22: DFD level 2 of the "Check code" path.*

| No. | Process | What happens to the data |
|---|---|---|
| 1.1 | Identify user and check rate limit | The user is identified by IP address; more than the allowed number of runs per hour (default 3) returns HTTP 429 with the waiting time |
| 1.2 | Validate input | A link must match the GitHub URL pattern (repository, pull request, branch or commit) and branch names must be safe to pass to git; pasted text must be non-empty and at most 200,000 characters. Errors return HTTP 422 with a message written for a non-developer |
| 1.3 | Take single-run lock and create job | Only one review runs at a time (HTTP 409 otherwise). A job record is written to D2 and its id returned, so the page can poll for progress |
| 2.1 | Prepare source | For a link, the pull-request metadata is read from the GitHub API and the code is fetched with depth 1; the diff is computed against the merge base, not between two shallow fetches. A pasted diff is used as is; pasted code becomes a "new file" diff. Diffs above 400,000 characters are refused. User code is never executed |
| 2.2 | Run CLI review | `app.cli` runs in a subprocess with a timeout and performs processes 2.0 to 5.0 of figure 18 on the prepared input. It does not post to GitHub and does not read or write the PostgreSQL stores |
| 6.1 | Parse progress | Each log line from the subprocess is translated into a plain sentence and written to the job, which is what the page displays while the review runs |
| 6.2 | Collect results | When the subprocess ends, `findings.json` (first 100 findings) and `report.md` are copied into the job record; the temporary directories are deleted |

### 5.6 What the data flow diagrams show

Three properties of the design are easier to see in the DFDs than in the code.

1. **Trust boundaries.** Data crosses the system boundary to the LLM provider in only three processes (4.5 and 4.7, 8.0, 9.0), and in every case after 4.2 and 4.3 have removed secret files and flagged lines. Source code from a pull request flows into 3.0, where it is read by tools but never executed.
2. **Learning goes through stores.** Every learning layer writes to a store (D4, D5 or D8) and the review path reads from it. Nothing learnt changes the review path in memory only, so every effect can be inspected in the database or in `app/skills/rules/learned/` and removed.
3. **One review path, three entry points.** The webhook, the web page and the CLI differ only in processes 1.0, 2.0 and 6.0. Processes 3.0 to 5.0 are the same code for all three, which is why results measured through the CLI in the evaluation (section VI, 4) apply to the product (see also section VI, 2.1).

---

# VI. Software Implementation

## 1. Development Environment

### 1.1 Hardware

| Component | Specification | Role |
|---|---|---|
| Machine | Lenovo laptop, model 83D5 | Single machine for development, the local stack and every evaluation run |
| Processor | AMD Ryzen 7 8745H, 8 cores / 16 threads, with Radeon 780M integrated graphics | Runs the API, worker, Redis, PostgreSQL and the sandbox containers; no GPU is used, since all models are reached over the network |
| Memory | 24 GB (4 × 6 GB, 7,500 MT/s), of which about 19.8 GB is available to Windows; the rest is reserved for the integrated graphics | Enough for Docker Desktop, the four services and a 2 GB sandbox at the same time |
| Storage | 1 TB NVMe SSD (SK hynix) | Repository, Docker images, AACR-Bench repositories and evaluation outputs |
| Operating system | Windows 11 Home (build 26300) | Host for development, Docker Desktop and all evaluation runs |

The sandbox container is limited to 2 CPUs and 2 GB of memory regardless of the host.

### 1.2 Software

| Item | Version | Source |
|---|---|---|
| Python (host virtual environment) | 3.13 | Functional check, 12 Nov 2026 |
| Python (application image, sandbox image, CI) | 3.12 | Dockerfiles, CI workflow |
| Docker | 29.8 | Functional check |
| FastAPI / Uvicorn | 0.115.0 / 0.30.6 | `requirements.txt` |
| Pydantic / pydantic-settings | 2.9.2 / 2.5.2 | `requirements.txt` |
| Redis client / RQ | 5.0.8 / 1.16.2 | `requirements.txt` |
| SQLAlchemy / psycopg | 2.0.35 / 3.2.3 | `requirements.txt` |
| httpx / PyJWT / docker SDK / unidiff | 0.28.1 / 2.9.2 / 7.1.0 / 0.7.5 | `requirements.txt` |
| Redis / PostgreSQL servers | 7 / 16 (alpine images) | `docker-compose.yml` |
| Node (local model server) | 22 | `claude-server/README.md` |
| Static tools | Semgrep 1.90.0, Ruff 0.6.9, Bandit 1.7.10, Hadolint 2.12.0, Gitleaks 8.21.2 | `runner/Dockerfile` |

### 1.3 Code base

On 12 November 2026 the application package `app/` held about 5,900 lines of Python in 31 files and `tests/` about 3,000 lines in 17 test files (line counts by `wc -l`). The repository history has 51 commits between 23 September and 19 November 2026.

### 1.4 Deployment

`docker compose up --build` starts four services: `api` (Uvicorn on port 8000), `worker` (RQ, with the Docker socket mounted so that it can start sandbox containers), `redis` and `postgres`. The model server runs on the host on port 3100 and the containers reach it at `host.docker.internal`. For development the webhook is exposed through a tunnel started by hand; its address changes on each start. Continuous integration on GitHub Actions runs on every push to `main` and on every pull request, in two jobs (`.github/workflows/test.yml`, commit `a4a0143`, 19 November 2026). The `pytest` job runs the whole suite except the sandbox tests, which skip themselves because no sandbox image has been built there. The `docker` job builds the application image, checks that it can import the API, the worker and the CLI, builds the sandbox image under the tag the worker expects, and then runs the sandbox tests against that image with the real Semgrep, Bandit, Gitleaks, Hadolint and Ruff; no test may be skipped in that job. Since `docker compose up --build` is the project's only deployment step, this job also checks that deployment builds.

## 2. Important Technical Problems and Solutions

Each problem below is stated with its cause, the solution and the trade-off it accepted. The code that implements the main solutions is reproduced, with explanations, in Appendix F.

### 2.1 Problem 1: tools and fixes that fail silently

**Problem.** Two early defects had the same shape. Ruff had never run successfully inside the sandbox, and nothing reported it (commit `45fa31b`). Later, a filter for Bandit rule B101 (`assert` in test files) had its own unit test, the test passed, and a real run still showed 11 identical false alarms: the filter was never called on the real path, because the edit that wired it in had failed to match a file with CRLF line endings and the script reported no error. At that time the CLI and the worker each had their own copy of the pipeline steps, so a change could be wired into one and forgotten in the other.

**Solution.** (1) `static_tools.tool_status` records for every tool whether it ran, and the worker logs an error for any tool in state `failed`; the report lists tool status. (2) The LLM part of the pipeline was moved into one function, `run_llm_review`, used by the worker, the CLI and the evaluation. (3) Tests were added that run the real sandbox container and the real collection path.

**Trade-off.** The integration tests need Docker and a built sandbox image. Until 19 November they ran only locally; since then a separate CI job builds both images and runs them (section 1.4). That job takes several minutes longer than the unit tests.

### 2.2 Problem 2: the model cannot be trusted with line numbers

**Problem.** GitHub accepts an inline comment only on a line inside a diff hunk, and a comment on the wrong line is worse than none. LLMs miscount lines in a diff.

**Solution.** The model must return `existing_code`, one to three lines copied verbatim from the diff. `diff_utils.resolve_anchor` finds them: exact match first, then with diff markers stripped, then the longest line, preferring added lines. A finding about a file that is not in the batch is dropped as out of scope. Paths with stray prefixes (`a/`, `b/`, `./`) are normalised when the match is unique.

**Result.** In the first measurement after the change, 39 of 39 findings were anchored, and F1 scored at a line tolerance of 0 equalled F1 at the usual tolerance of 3, where one finding had previously been lost (weekly report, 7 October 2026). With Claude on 15 October, all 35 true positives of the LLM configuration were on the exact line (`eval/out-claudecode-custom`, `results_tol0.md`).

### 2.3 Problem 3: asking the model to verify itself made results worse

**Problem.** The first verification step asked the model to "keep only findings that are real problems" and rewrite them. Measured against no verification, it lost one true finding and added five false ones.

**Solution.** Verification was redesigned as a fact-check whose default is to keep. The model may propose removal only on ground A (the code described does not exist) or ground B (the problem is handled elsewhere), and for B it must quote the line that proves it. The software then checks the evidence. Security and bug findings of severity high or critical are never removed.

A further failure appeared in measurement: the judge rejected a correct finding about `== None` on the ground that the code "already handles it", quoting as evidence the flagged line itself. A mechanical rule was added: evidence for ground B must be a line other than the one flagged.

**Result** (`eval/out-v3`, 35 Python cases, `gemini-3.1-flash-lite`, 7 October 2026):

| Verification mode | TP | FP | FN | Precision | Recall | F1 | Tokens per PR |
|---|---|---|---|---|---|---|---|
| Fact-check (default) | 34 | 6 | 2 | 85.0% | 94.4% | 89.5% | 6,355 |
| None | 34 | 6 | 2 | 85.0% | 94.4% | 89.5% | 4,532 |
| Old self-verify | 33 | 11 | 3 | 75.0% | 91.7% | 82.5% | 8,656 |

**Honest reading.** The fact-check is safe, in that it removed no true finding, but on injected defects it also removed almost nothing: 0 of 58 verification calls removed a finding with Claude in the `llm` configuration and 0 of 40 in `both`; with Gemini 0 of 59 and 1 of 59. It costs about 40% more tokens than no verification. The cause is the data set, where each defect has clear evidence in the diff. Its value can only show on real pull requests, and that has not been measured separately.

### 2.4 Problem 4: merging static and LLM findings

**Problem.** The central idea of the project, combining static tools with the LLM, at first scored below the LLM alone (F1 66.0% against 70.1% for the pipeline of 5 October). The cause was duplicates: the same defect reported by a tool and by a role, or by two tools with two labels, each counted once as true and again as false.

**Solution.** The merge rule in `postprocess._is_duplicate` was reached by measurement. Two rules were tried and rejected because each lost two or three true findings: merging by position regardless of source merged two different LLM roles' findings, and letting the more severe finding lead allowed the LLM's inflated severity for "missing test" to override a static finding. The rule kept is:

- two static findings merge only when they are on exactly the same line, whatever their category;
- two LLM findings within two lines merge when they have the same category or categories of the same family (bug, maintainability, style, security); `test` and `performance` never merge into another label;
- a static finding absorbs an LLM finding within two lines provided the LLM finding is not more severe;
- the static finding leads the cluster, and the absorbed finding's text and category are attached.

**Result.** Merging all static findings on one line raised the combined F1 from 81.4% to 87.2% with Gemini (7 October), at the cost of one true finding whose label was hidden by the cluster's lead label. That cost was later removed: Semgrep rules about infrastructure were relabelled `devops` instead of `bug`, and merged findings keep secondary labels in `categories`, which the scorer accepts. With Claude the combined F1 on the Python set moved from 80.5% (15 October) to 85.4% when rescored offline (30 October) and 86.4% when rerun (2 November).

### 2.5 Problem 5: static warnings about code nobody changed

**Problem.** On the real-pull-request pilot, 240 of 275 static findings were on lines outside the changed hunks. They are not the business of the pull request and GitHub refuses comments there.

**Solution.** `scope_static_to_diff` keeps a static finding only if its line is in a hunk of the diff. The sandbox also scans only the changed files and loads only the Semgrep rules for the languages present.

**Result.** On the Python set the static configuration's false positives fell from 9 to 5 with the same 21 true positives (`eval/out-claudecode-custom` against the run of 7 October).

### 2.6 Problem 6: learning from reviewers on real GitHub

**Problem.** Feedback arrives in two ways with different mechanics. A reply to a comment triggers a webhook. A reaction triggers nothing. Feedback must be tied to the finding it concerns, and a note in the prompt may simply be ignored by the model.

**Solution.** Each comment carries a hidden fingerprint marker. Replies are classified as accept or reject from their wording and stored at once. Reactions are read at the next push, before the LLM is called. In addition to the note, `calibrate` halves the confidence of a finding whose rule-and-directory key has at least two rejections making up at least 67% of its feedback, so that it falls below the posting threshold without relying on the model. Protected findings are never lowered.

**Result.** On pull request #1 of the project repository (2 November 2026): one thumbs-down changed nothing; after a second thumbs-down on the same rule in the same directory, confidence went from 95% to 47%, below the 60% threshold, and the two patterns were no longer posted, while a division-by-zero defect found by the LLM in the same file still was. A rejection of a security finding (`disabled-cert-validation`) was recorded as advisory and not lowered.

**Defect found only by the real test.** GitHub comment identifiers now exceed 2^31. The `comment_id` column was a 32-bit integer in PostgreSQL and the first round failed to link comments. The unit tests had not shown it because SQLite integers are 64-bit. The column was changed to BIGINT with a migration (commit `42606ef`).

### 2.7 Problem 7: the QA role as the main source of false positives

**Problem.** In every model and configuration the QA role had the lowest precision: 44% to 48% on the Python set against 76% to 100% for the SE role (evaluation of 14 and 15 October). Most of its false positives were "no test for the new function", often true but outside the ground truth, and sometimes untrue because the repository already had a test.

**Solution** (12 November 2026). `testcheck.TestIndex` scans the repository's test files once per run. The QA prompt receives evidence of which new symbols are already mentioned in tests, and after the model answers, the software removes "missing test" claims for functions that the test files mention. The QA role must also reach a confidence of 0.7 instead of 0.6. Six test-related cases were added to the evaluation set, bringing it to 41.

**Result** (`eval/out-v4-claude`, `llm` configuration, Claude, 12 November): on the ten test-related cases the QA role caught 10 of 10 with no false report. Overall F1 was 79.6% on 41 cases and 78.7% on the original 35, inside the 75.6% to 79.5% range of the four earlier Claude runs, so the change did not reduce the overall result. The 15 QA findings still counted as false positives on the other 31 cases are "missing test" remarks for functions that really have no test in the sample repository.

### 2.8 Problem 8: sandbox time

**Problem.** A static scan took about 350 s per pull request at first.

**Solution and result.** Scanning only changed files and loading only the rules for the languages in the diff brought this to 70–120 s (`eval/README.md`). On 12 November, merging each language's Semgrep rules into one YAML file at image build time reduced Semgrep from 123 s to 35 s and a whole static pass from 128 s to 41 s, with identical findings (31 of 31 on the project's own `app/` directory).

### 2.9 Problem 9: obtaining the correct diff of a public pull request

**Problem.** In the first trial on public pull requests, a one-file Flask change was refused as a 625,000-character diff, and a three-file Django change ran for 905 s, used 1.1 million tokens and produced 21 comments about code that was not part of the pull request. The demo computed `git diff base head` between two shallow fetches, which pulls in everything the base branch gained after the pull-request branch diverged.

**Solution.** The diff is now downloaded from GitHub (`.../pull/N.diff` or a three-dot compare), which is the diff against the merge base as shown on the "Files changed" tab; `git diff` remains only as a fallback on network error (commit `20c5180`).

**Result.** The Flask pull request ran in 41 s with one correct comment; the Django one in 70 s with 48 thousand input tokens and no comment, which is correct for a documentation-only change.

### 2.10 Problem 10: provider overload

**Problem.** In the feedback experiment the small model's endpoint returned 503 or timed out in three of four rounds, so the SE and QA roles did not run.

**Solution.** The client retries on overload with a growing wait (25 s times the attempt, twice by default). A role that still fails is rerun once after the other roles finish. The evaluation judge retries up to six times and does not cache a verdict when more than half of the votes are missing; otherwise one failed vote would be stored permanently as "no match".

### 2.11 Summary

| Problem | Solution | Measured effect |
|---|---|---|
| Silent tool or fix failure | Tool status; one shared pipeline; tests through the real path | 11 identical false alarms removed |
| Wrong line numbers | Anchoring by quoted code | 39/39 anchored; exact-line F1 equals tolerant F1 |
| Self-verification harmful | Evidence-based fact-check with mechanical check | F1 82.5% to 89.5% against old self-verify; no true finding lost |
| Duplicate findings across sources | Source-aware merge rules, secondary labels | Combined F1 66.0% to 87.2% (Gemini); 80.5% to 86.4% (Claude) |
| Static noise outside hunks | Scope to hunks | Static false positives 9 to 5 |
| Feedback ignored by the model | Confidence calibration in software | 95% to 47% after two rejections |
| QA false "missing test" | Test index and software filter | 10/10 test cases, 0 false reports |
| Slow sandbox | Scope scan; merged rules | 350 s to 41 s per pass |
| Wrong diff for public PRs | Merge-base diff from GitHub | 905 s to 70 s on the same PR |
| Provider overload | Retries at call and role level | No failed role on 19 public PRs |

## 3. Testing Strategies and Execution

### 3.1 Automated tests

The suite uses pytest. On 12 November 2026 at 17:30 it reported 202 tests passed, with 1 warning, in 1 minute 47 seconds, including 9 tests that start the real sandbox container (functional check, section 6). The GitHub Actions job `pytest` was green on the last commit pushed at that time (`b96aeaf`, 9 November). The commits from 12 November onwards were pushed on 29 November, and the `docker` job added on 19 November then ran on GitHub for the first time. `pytest` passed, but `docker` failed: 7 of the 9 sandbox tests reported every tool as "missing", meaning no result file had been written (run 46180219777). The cause was a permission problem that the development machine could not show. The sandbox drops all Linux capabilities, so root inside the container loses the right to bypass file permissions; the test directories, created with `tempfile.mkdtemp`, have mode 0700 and belong to the runner's user (uid 1001); root could therefore neither read `/src` nor write `/out`. On Windows, Docker Desktop's bind mounts ignore Unix permissions, so the same tests had passed locally. The fix runs the container as the uid and gid of the calling process instead of root, which is also the safer setting; the production worker runs as root inside its own container and is unaffected (commit `1ab2fcf`). After the fix both jobs passed (run 46180857941, 29 November 2026), and the 9 sandbox tests also passed again locally on Windows. The episode is a direct argument for the `docker` job: it found a defect that would have broken the CLI on any Linux machine.

| Test file | Subject |
|---|---|
| `test_pipeline.py` | Diff parsing and routing, placing a comment on a commentable line, merge rules across sources and roles, the Bandit noise filter on the real collection path |
| `test_improvements.py` | Anchoring by quoted code, fact-check grounds and protected findings, checklists by file type, batching and recorded truncation, secret exclusion and redaction, hunk scope for static findings, fingerprints |
| `test_category_labels.py` | Semgrep infrastructure rules labelled `devops`; secondary labels kept on merge |
| `test_sandbox_integration.py` | Real container: each tool runs and returns expected findings |
| `test_stale.py` | Expired keys, end-of-life versions, deprecated APIs |
| `test_feedback.py`, `test_calibrate.py` | Reply and reaction handling; confidence calibration and protection |
| `test_reflect.py`, `test_memory_select.py`, `test_memory_file.py` | Agent notes; memory ranking; memory from file |
| `test_learn_rules.py` | Checklist proposal filters and gate decision |
| `test_qa_improvements.py` | Test index; removal of unfounded "missing test" claims; role threshold |
| `test_llm_profiles.py` | Provider profiles |
| `test_cli_worktree.py` | Temporary worktree when the requested head is not checked out |
| `test_demo.py`, `test_demo_sources.py`, `test_web.py` | Demo API limits and inputs; GitHub link handling; pages |

Tests use an in-memory SQLite database and fake LLM back ends, so no test calls a model.

### 3.2 Evaluation suite

| Set | Content | Ground truth |
|---|---|---|
| Python injected | A clean sample repository with one branch per case, each adding one defect. 35 cases until 12 November, 41 after (10 of them test-related) | File, line and accepted categories, generated with the data set |
| Multi-language injected | 18 cases in JavaScript, TypeScript, Java and Go | Same form |
| AACR-Bench subset | 15 real Python pull requests of at most 210 changed lines, 68 issues | Comments confirmed by engineers |

Configurations: `static` (tools only), `llm` (roles only, with fact-check), `both`. For evaluation the severity threshold is set to low and the confidence threshold to 0, because the suite measures detection; the posting policy is a separate matter.

Scoring on the injected sets: a finding is a true positive if it matches an unmatched ground-truth entry in the same file, within 3 lines, with an accepted category (primary or secondary). Each entry can be matched once, so a duplicate report counts as a false positive. A correct remark that is not the injected defect also counts as a false positive, so precision is a lower bound.

Scoring on AACR-Bench: an LLM judge with three votes decides whether a finding matches a confirmed issue; "strict" requires the line to be within 3, "loose" only the same issue.

Additional instruments: scoring at line tolerance 0; a false-positive judge that classifies each false positive as "correct but outside the ground truth" or "factually wrong", run with a model from a different family; a second identical run to measure run-to-run variation.

### 3.3 Functional check

On 12 November 2026 every function was exercised by hand or script and recorded (`docs/KIEM_TRA_CHUC_NANG_2026-11-12.md`). Seventeen items passed in the morning; four did not and were fixed the same day:

| Defect found | Fix |
|---|---|
| CLI with a head other than the checked-out commit analysed the files on disk, giving silently wrong static and stale results | Temporary Git worktree for the requested head, removed afterwards |
| Demo with an abbreviated commit hash failed | Expand the hash through the GitHub API before fetching |
| Docker deployment had no evaluation data or sample repositories | Mount `eval/` into the container |
| Run logs and demo jobs lost on rebuild; image older than the code | Mount `data/`; rebuild the image |

Not re-tested that day: the end-to-end path on a new real pull request (last exercised 2 November), the Hermes command-line back end (no binary available), the Anthropic SDK back end (no key), and a full evaluation run of `static` and `both` on the 41-case set with the new fixtures.

The functional check is summarised below as test cases. Results are those of the full re-check at 17:30 on 12 November 2026, after the morning's defects had been fixed, unless another date is given (source: `docs/KIEM_TRA_CHUC_NANG_2026-11-12.md`).

| ID | Feature | Procedure | Expected result | Actual result | Status |
|---|---|---|---|---|---|
| TC-01 | Automated test suite | `pytest -q`, including the 9 sandbox tests | All tests pass | 202 passed, 1 warning, 1 min 47 s | Pass |
| TC-02 | Continuous integration | Push to GitHub; GitHub Actions workflow `tests` | Jobs `pytest` and `docker` green | `pytest` green on 12 Nov; both jobs green on 29 Nov after the sandbox permission fix (section 3.1) | Pass |
| TC-03 | Webhook signature | POST a ping with a wrong, a missing and a correct signature | 401, 401, 200 | 401, 401, 200 `pong` | Pass |
| TC-04 | GitHub App authentication | Sign a JWT with the private key; call `/app`; request an installation token | App found; token issued | 200, app `hermesqabot` with write access to checks and pull requests; token 201 | Pass |
| TC-05 | Static sandbox | `case/md5-password` with LLM roles disabled | Five tools run; Bandit B324 on the MD5 line | Runner exit 0, all five tools ran, B324 on line 8, no tool failed | Pass |
| TC-06 | Static analysis on a branch that is not checked out | Working tree on `main`, `--head` set to a case branch | Same findings as with the branch checked out | B324 found; the AWS key found by Gitleaks and Semgrep; 41–42 s per pull request | Pass (after fix of defect 1) |
| TC-07 | Outdated-code and expired-key scan | Diff with known patterns in `conf.py` and `ci.yml` | Every pattern reported | 6 of 6 patterns reported, none swallowed by merging | Pass (after merge fix) |
| TC-08 | LLM review through the CLI | Cases `sqli-fstring`, `test-no-assert`, `new-endpoint-no-test` with Claude | Defects reported at the right line | 2, 1 and 3 findings at the right place; no failed role; 24–70 s | Pass |
| TC-09 | Anchoring and fact-check | Inspect the run metadata of TC-08 | Findings anchored by code; no wrong removal | Anchored by code 2 of 2; removed by fact-check 0; no failed role | Pass |
| TC-10 | Memory from file and agent notes | CLI with `--memory-file` and `--reflect-out` | Note loaded and applied; reflection step runs | Note loaded, the targeted finding suppressed, reflection ran | Pass |
| TC-11 | Web pages | Request `/`, `/dashboard`, static assets and `/docs` | HTTP 200 | 200 for all; dashboard reads 21 result directories | Pass |
| TC-12 | "Check code" with four input sources | Pasted code, pasted diff, sample repository, GitHub link with a short commit hash, on the Docker deployment | Every job reaches "done" | 59 s, 100 s, 56 s and 69 s, all "done"; run logs written to the host | Pass (short hash after fix of defect 2) |
| TC-13 | Database | Query PostgreSQL | Tables filled by the real pull request of 2 November | `review_runs` 4, `repo_memory` 8, `feedback` 6 | Pass |
| TC-14 | Worker and queue | `docker ps`, `redis-cli` | One worker alive; queue drained | 1 worker; queue length 0 | Pass |
| TC-15 | Reproducible scoring | `eval/score.py` on copies of the result directories | Same numbers as the reports | Static 76.2, LLM 79.1, both 86.4 (Python); both 85.7 (multi-language) | Pass |
| TC-16 | Model server | `/v1/models` and a chat completion | HTTP 200 and a valid answer | Correct answer | Pass |
| TC-17 | Helper tools | `tools/md2pdf.py`, `tools/learn_rules.py show`, `tools/publish_eval.py` | Each runs without error | All ran; evaluation figures reproduced | Pass |

All 17 test cases passed in the afternoon re-check. The four defects found in the morning (listed above) were fixed and re-tested the same day. Not covered on 12 November: a new end-to-end run on a real pull request (last carried out on 2 November), the Hermes command-line and Anthropic SDK back ends, and a full 41-case evaluation run.

### 3.4 User acceptance testing

No user acceptance test or usability survey was carried out; given the time left after the evaluation work, it was left out of scope. The "Check code" page was exercised by the author and by scripted requests only. The closest evidence of use by a real reviewer is the feedback experiment on pull request #1, in which the author acted as reviewer. A user test with a task script and a standard questionnaire is listed as future work (Chapter VII, 4).

### 3.5 Requirements traceability

The table links each functional requirement of Chapter IV to the code that implements it, the automated tests that exercise it and any further evidence. Test files are in `tests/`; test cases TC-xx are those of section 3.3.

| Requirement | Implemented in | Automated tests | Further evidence |
|---|---|---|---|
| FR-1 Webhook intake | `app/main.py` | none | TC-03; real pull request #1 (Chapter VI, 4.5) |
| FR-2 Static analysis in a sandbox | `app/sandbox.py`, `runner/` | `test_sandbox_integration.py`, `test_improvements.py` | TC-05, TC-06; CI job `docker` |
| FR-3 Expired-key and outdated-code scan | `app/review/stale.py` | `test_stale.py` | TC-07; Appendix E, pull request 4 |
| FR-4 Role routing | `app/review/router.py` | `test_pipeline.py`, `test_improvements.py` | Listing F.4 |
| FR-5 LLM review | `app/review/pipeline.py`, `app/review/agent.py`, `app/review/selection.py` | `test_pipeline.py`, `test_improvements.py`, `test_qa_improvements.py`, `test_llm_profiles.py` | TC-08; Chapter VI, 4.1–4.3 |
| FR-6 Secret protection | `app/review/selection.py`, `app/review/diff_utils.py` | `test_improvements.py` | Trial of 20 November (Chapter VI, 4.7); Listing F.5 |
| FR-7 Anchoring | `app/review/diff_utils.py` | `test_improvements.py` | TC-09; Listing F.6 |
| FR-8 Fact-check | `app/review/agent.py` | `test_improvements.py`, `test_pipeline.py` | TC-09; Chapter VI, 4.4; Listing F.7 |
| FR-9 Post-processing | `app/review/postprocess.py` | `test_pipeline.py`, `test_improvements.py`, `test_category_labels.py`, `test_qa_improvements.py` | Chapter VI, 2.4 |
| FR-10 Publishing | `app/github_app.py`, `app/review/report.py`, `app/memory.py` | `test_improvements.py` (report, already-posted check) | Four rounds on pull request #1; Figures 5 and 6 |
| FR-11 Learning from feedback | `app/feedback.py`, `app/review/calibrate.py` | `test_feedback.py`, `test_calibrate.py` | Feedback experiment of 2 November; Listings F.9, F.10 |
| FR-12 Agent notes | `app/review/reflect.py`, `app/memory.py` | `test_reflect.py`, `test_memory_file.py`, `test_memory_select.py` | TC-10; Listing F.11 |
| FR-13 Checklist overlay with a gate | `app/review/learn_rules.py`, `tools/learn_rules.py` | `test_learn_rules.py` | Gate run of 10 November (Chapter VI, 4.5) |
| FR-14 Per-repository configuration | `app/worker.py`, `app/review/schemas.py` | none | No dedicated check; the file is read at the start of every review, and the defaults apply when it is absent |
| FR-15 Offline command line | `app/cli.py` | `test_cli_worktree.py`, `test_memory_file.py` | TC-06, TC-08; every evaluation run goes through the CLI |
| FR-16 "Check code" page | `app/demo.py`, `app/demo_sources.py`, `app/web/static/` | `test_demo.py`, `test_demo_sources.py` | TC-12; Appendix E |
| FR-17 Technical dashboard | `app/web/router.py`, `app/web/data.py`, `app/runlog.py` | `test_web.py` | TC-11; Figures 9–11 |

Fifteen of the seventeen requirements have automated tests. FR-1 is covered by the functional check of the signature (TC-03) and by use on a real pull request, and FR-14 has no dedicated check; both would be the first candidates for new unit tests.

## 4. Results and Discussion

### 4.1 Injected defects, Python set

`claude-opus-5-5` through the local server, custom system prompt (role skill only), effort medium. 35 cases, 36 defects.

| Configuration | Date | TP | FP | FN | Precision | Recall | F1 | Seconds per PR | Tokens per PR | Directory |
|---|---|---|---|---|---|---|---|---|---|---|
| `static` | 15 Oct | 21 | 5 | 15 | 80.8% | 58.3% | 67.7% | 106.9 | 0 | `out-claudecode-custom` |
| `llm` | 14 Oct | 35 | 17 | 1 | 67.3% | 97.2% | 79.5% | 35.5 | 14,163 | `out-claudecode-custom` |
| `both` | 15 Oct | 33 | 13 | 3 | 71.7% | 91.7% | 80.5% | 176.5 | 12,837 | `out-claudecode-custom` |
| `static` | 2 Nov | 24 | 3 | 12 | 88.9% | 66.7% | 76.2% | 123.9 | 0 | `out-claudecode-v2` |
| `llm` | 10 Nov | 34 | 16 | 2 | 68.0% | 94.4% | 79.1% | 43.5 | 17,132 | `out-claudecode-v2` |
| `both` | 2 Nov | 35 | 10 | 1 | 77.8% | 97.2% | 86.4% | 149.3 | 15,261 | `out-claudecode-v2` |

The November rows include the two label fixes of 30 October; counts are those in `eval/out-claudecode-v2/results.md`.

Reference with `gemini-3.1-flash-lite` on the same 35 cases (`out-v3-rescored`, 7 October; `out-v3-relabel` after the label fix): `static` 63.6%, `llm` 89.5% (precision 85.0%, recall 94.4%), `both` 87.2%, rising to 89.7% after the label fix.

With the 41-case set and the QA changes (`out-v4-claude`, `llm`, 12 November): TP 41, FP 20, FN 1; precision 67.2%, recall 97.6%, F1 79.6%; 39 s and 16.9 thousand tokens per pull request. This row has different fixtures from the rows above and is not directly comparable with them.

**Discussion.**

- With Claude the combined configuration is the best of the three, by about 7 F1 points over the LLM alone after the label fixes. With the small model the LLM alone was already precise, and the combination overtook it only after the label fix (89.7% against 89.5%), a difference smaller than run-to-run variation.
- Adding static findings makes the LLM say less: 57 raw findings against 81 in the first Claude run, because the prompt tells it not to repeat what the tools reported. The QA role's false "missing test" count fell from 13 to 6.
- The static tools alone miss everything that is not a pattern: 0 of 4 test defects, 4 of 7 bug defects.
- Precision by label understates quality. A judge from a different model family (three votes) classified all 16 false positives of the `llm` run of 10 November as correct about the code: 5 "missing test" remarks and 11 real problems other than the injected one. An earlier judgement with a small judge had been more lenient than a larger judge on one sampled item, which is why the judge was changed to a different family.
- Run-to-run variation is real. Four Claude runs of the `llm` configuration on the 35 cases ranged from 75.6% to 79.5% F1. Differences of one or two points between single runs should not be read as effects.

### 4.2 Injected defects, multi-language set

18 cases, Claude.

| Configuration | Date | TP | FP | FN | Precision | Recall | F1 | Seconds per PR |
|---|---|---|---|---|---|---|---|---|
| `llm` | 15 Oct | 16 | 9 | 2 | 64.0% | 88.9% | 74.4% | 40.2 |
| `both` | 15 Oct | 16 | 12 | 2 | 57.1% | 88.9% | 69.6% | 115.1 |
| `both` | 2 Nov | 18 | 6 | 0 | 75.0% | 100% | 85.7% | 118 |

Both misses on 15 October were label disagreements: the model reported the right line but with a category outside the accepted list. Secondary labels recovered them on 2 November. How much of the fall in false positives from 12 to 6 is due to the label fix and how much to variation between runs cannot be separated from one run each. On this set the static tools add no recall, since everything they find the LLM also finds; they add about 75 s per pull request.

### 4.3 Real pull requests: AACR-Bench subset

15 Python pull requests, 68 confirmed issues, three-vote judge, strict matching unless stated.

| Review model | Configuration | Findings | TP | Precision | Recall | F1 | TP (loose) |
|---|---|---|---|---|---|---|---|
| Gemini flash-lite | `llm` | 8 | 1 | 12.5% | 1.5% | 2.6% | 1 |
| Gemini flash-lite | `both` | 286 | 2 | 0.7% | 2.9% | 1.1% | 2 |
| Claude Opus 5.5 | `llm` | 42 | 14 | 33.3% | 20.6% | 25.5% | 17 |
| Claude Opus 5.5 | `both` | 62 | 15 | 24.2% | 22.1% | 23.1% | 18 |

Source: `eval/aacr/out` (Gemini, 7 October) and `eval/aacr/out-claudecode` (Claude, 2 November), each judged by its own model.

**Cross-family judging.** Scoring Claude's findings with the Gemini judge gave 15 true positives for `llm` (F1 27.3%) and 16 for `both` (24.6%); scoring Gemini's findings with the Claude judge gave 1 and 3. The judge changed the count by at most one in every cell, and not in favour of its own family. The gap between the two review models is therefore not an artefact of who judged.

**By context level** (Claude, `llm`): 1 of 21 issues that need only the diff, 8 of 29 that need the file, 5 of 18 that need the repository.

**Manual reading of the 21 diff-level issues.** Fourteen are style, documentation or naming remarks (a typo in a comment, two spaces before `noqa`, a suggestion to use the walrus operator), which HermesQA does not post by design: its minimum severity is medium and its checklists exclude style advice. Seven are real logic errors, of which the bot caught one and missed six: a stray comma in a `.format` call, two dictionary accesses without `.get`, a filter string that begins with `" AND"` when empty, and two issues about a cache decorator. These six are the true weakness. They are all single-line slips, while the findings the model did produce in the same files concerned larger control-flow problems.

**Outside-label findings.** Of 24 Claude findings that matched no confirmed issue, the cross-family judge classified 23 as correct about the code and 1 as wrong.

**Discussion.**

- The injected sets do not separate models: there the two models are a few points apart. On real pull requests the small model finds almost nothing and the large one finds about a fifth of the confirmed issues.
- Static tools do not help on this benchmark. They add 20 findings and 1 true positive and lower F1 by 2.4 points, the opposite of the injected sets. Most confirmed issues (47 of 68) are logic problems that need file or repository context.
- A recall of about 20% means the tool cannot replace a human reviewer. For comparison, the authors of the benchmark report 39.9% precision and 10.1% recall for their best agent on the full benchmark (as recorded in the project survey); that figure is on 200 pull requests in 10 languages with a different pipeline and model, and is not directly comparable with a 15-pull-request Python subset.

### 4.4 What the verification stages removed

| Stage | Observation | Source |
|---|---|---|
| Out-of-scope filter and anchoring | All true positives placed on the exact line | `results_tol0.md` |
| Fact-check | 0 of 58 and 0 of 40 calls removed a finding (Claude); 0 of 59 and 1 of 59 (Gemini) | `_meta` files, evaluation report section 6 |
| Test check | 10 of 10 test cases caught, no false "missing test" | `out-v4-claude` |
| Hunk scope for static tools | False positives 9 to 5 | `out-claudecode-custom` |

### 4.5 Learning layers on real data

**Layers 1, 2 and 5 on a real pull request** (2 November 2026, `docs/THU_NGHIEM_PHAN_HOI_2026-11-02.md`). Four rounds on pull request #1, which adds example files with deliberate defects:

| Round | Reviewer action | Bot behaviour |
|---|---|---|
| 1 | Opens the pull request | Posts 5 inline comments; agent writes 1 note |
| 2 | Replies "not a problem" to one comment; thumbs-down on two; thumbs-up on one | Reply recorded within about 2 seconds; three reactions read at the push; 4 feedback rows |
| 3 | Adds a file repeating two patterns | Posts 2 comments (one rejection each, below the threshold of two) |
| 4 | Thumbs-down on both; adds a third file repeating them | Confidence 95% to 47%; the two patterns are not posted; a division-by-zero finding is |

Two observations qualify the result. The fingerprint that prevents reposting also hides the effect of learning within one file, which is why the experiment needed new files and four rounds. And the note the agent wrote in round 1, that the `examples/` directory "contains demo files that deliberately violate security rules", was taken from the pull-request description: the agent learned what the author intended, which also shows that a pull-request description can teach the bot to overlook things.

**Layers 2 and 3: memory on and off** (10 November 2026). Four pull requests of one repository from AACR-Bench were reviewed in order, each receiving the notes the agent wrote after the previous one; the control was the same four without memory.

| Arm (4 PRs, 27 confirmed issues) | Findings | TP, Gemini judge | TP, Claude judge | Input tokens |
|---|---|---|---|---|
| No memory, run of 2 Nov | 17 | 6 | 5 | 194k |
| No memory, rerun of 10 Nov | 17 | 8 | 6 | 196k |
| With memory | 22 | 9 | 8 | 209k |

The memory arm has one or two more true positives than the same-day control, but the two no-memory runs differ from each other by two, so the difference is within run-to-run variation. More importantly, all four notes concerned directories that the next pull request did not touch. The experiment therefore shows that irrelevant notes do not harm a review, at a cost of 6.7% more input tokens and one extra call; it does not demonstrate a benefit.

**Layer 4: the checklist gate** (2 and 10 November 2026). Given the six real feedback rows, and later 12 pieces of evidence from three sources, the proposer suggested no new line both times, because only one remark in all the evidence had actually been judged wrong. To exercise the gate, a hand-written candidate ("do not report a missing unit test for a new function or endpoint when the pull request does not touch the tests directory") was evaluated on the 17 cases not used as evidence:

| | Precision | Recall | F1 |
|---|---|---|---|
| Baseline | 61.5% | 94.1% | 74.4% |
| With candidate | 58.3% | 82.4% | 68.3% |

The gate rejected it. The candidate did reduce test-category findings from 4 to 1, but one of the removed findings was the true positive of the case whose injected defect is a missing test. The learned-rules directory therefore remains empty. The weakness exposed is not the gate but the lack of evidence: no pattern of repeated rejection exists outside a demo directory.

### 4.6 Trial on 20 public pull requests

On 12 November 2026, twenty public pull requests in several languages were submitted through the "Check code" page as a user would, with the three roles on Claude, static tools off and the stale scanner on. There is no ground truth; the "reading" column of the source document is the author's judgement.

| Measure | Value |
|---|---|
| Completed | 19 of 20 (one failed at `git checkout` on a Windows path longer than 260 characters) |
| Roles that failed | 0 on 19 |
| Time | 88 s average (16 s to 315 s) |
| Input tokens | 34 thousand average (209 thousand for a 34-file change) |
| Comments | 20 on 19 pull requests; 9 pull requests with none |
| By source | QA 11, SE 6, DevOps 2, stale 2 |
| Severity | No critical; 1 high |

Examples judged correct by reading: a CI workflow change that dropped a fallback so that some jobs ran the wrong environment; an unpinned dependency in a workflow that runs with secrets; a documentation example whose command would fail after an option was removed. Documentation-only and dependency-bump pull requests correctly received no comments. Weaknesses seen: two identical stale findings on adjacent lines, and one small pull request that took 315 s because the model server was busy.

### 4.7 Trial on common defects

The evaluation sets measure single injected defects; they say little about the mistakes most often found in everyday pull requests, such as a committed key or an outdated base image. On 20 November 2026 a sample repository was given a clean `main` branch and a `feat` branch that plants 14 such defects in four files: `DEBUG = True`, a hard-coded database password, a GitHub token and a JWT in the expected formats (both fake, the JWT with an expiry of 1 January 2025), `yaml.load` without a loader, MD5 for passwords, SQL built by concatenation, a password written to the log, `datetime.utcnow()`, an unpinned `requests`, the abandoned `pycrypto`, a `python:3.8-slim` base image and a Dockerfile with its `USER` line removed. HermesQA ran in its full GitHub configuration (five static tools in the sandbox, the stale scanner, the three roles and the fact-check) through the CLI with `claude-opus-5-5` (`docs/DANH_GIA_LOI_CO_BAN_2026-11-20.docx`).

| Planted defect | Reported | Reported by |
|---|---|---|
| `DEBUG = True` | Yes (medium) | SE role |
| Hard-coded database password | **No** | Bandit B105 found it; filtered out (see below) |
| GitHub token | Yes (critical) | Gitleaks, Semgrep, Bandit |
| JWT in code | Yes (critical) | Gitleaks, Semgrep |
| JWT already expired | Yes, merged into the comment above | Stale scanner `KEY-JWT` ("expired 688 days ago") |
| `yaml.load` without a loader | Yes (medium) | Bandit; SE role added that it crashes with PyYAML 6 or later |
| MD5 for passwords | Yes (high) | Bandit, Semgrep |
| SQL injection | Yes (high) | Semgrep, Bandit |
| Password written to the log | Yes (critical) | Semgrep |
| `datetime.utcnow()` deprecated | Yes, merged on the same line | Stale scanner `PY-UTCNOW` |
| `requests` unpinned | Yes, merged on the same file | DevOps role |
| `pycrypto` abandoned, with known vulnerabilities | Yes (high) | Stale scanner `DEP-ABANDONED`, DevOps role |
| Python 3.8 image past end of life | Yes (medium) | Stale scanner `EOL-IMAGE` |
| `USER` removed, container runs as root | Yes (high) | Semgrep, DevOps role |

Thirteen of 14 planted defects were reported. Four further problems that had not been planted were also reported: a login function that returns the user without checking the password (SE role), `pycrypto` failing to build on a slim image without a compiler (DevOps role), `open()` without an encoding (Semgrep) and new functions without tests (QA role). The run used three review calls and three fact-check calls, about 49 thousand input tokens; the fact-check removed nothing. Twenty-six raw findings were merged by position into 11 comments. Gitleaks marked two lines, which were redacted before any prompt was built, so the model never saw the key values.

**Why the password was missed.** No single component failed; the miss comes from how the stages combine. Gitleaks did not report the string because it has no token format and too little entropy. Bandit did report it (B105, `hardcoded_password_string`) but rates that rule low. The SE role received the static summary and was told not to repeat what the tools had reported, so it did not report the password itself. Post-processing then dropped the Bandit finding because only findings of medium severity or higher are posted (`min_severity_to_comment`, Appendix C). The fix proposed in the source document, not yet made, is to raise Bandit's hard-coded-password rules (B105, B106, B107) to high in `app/review/static_tools.py`, or to exempt secret findings from the severity threshold, and to add a matching case to the evaluation set.

**Discussion.**

- This is the only measurement of the stale scanner in a full run; it has unit tests (`tests/test_stale.py`) but no case in the evaluation sets. In this trial it supplied four of the 13 detections, all without a model call.
- The trial confirms the evaluation's picture by group: on the injected sets the security group was caught in 12 of 13 cases, infrastructure in 8 of 8 and plain bugs in 7 of 7 (`docs/EVAL_CLAUDECODE_2026-10-15.md`).
- The severity threshold, chosen to reduce noise, creates a gap when an LLM role is told to defer to a tool whose finding is then filtered. Any rule of the form "do not repeat the tools" needs the tools' findings to survive the same filters.
- There is no lookup of known vulnerabilities by version (no pip-audit, npm audit or OSV, and the sandbox has no network). A maintained library pinned to a vulnerable version is reported only if the model happens to know it; the list of abandoned libraries has about 40 hand-written entries.
- This is one hand-built repository with defects chosen by the author, so it shows coverage of known categories, not a detection rate.

### 4.8 Operation and cost

In the evaluation of 15 October, 230 requests to Claude completed with no error, timeout or retry, the longest taking 32 s; the list-price equivalent was about 7.76 USD, although the runs used account quota. Machine time for that evaluation was about 5 hours. Tokens per pull request with Claude were about 2.2 times those of the small model and time about twice. Removing the general agent preset from the system prompt and sending only the role skill reduced tokens per pull request from 23,217 to 14,163 and raised F1 from 75.6% to 79.5% in single runs (`out-claudecode` against `out-claudecode-custom`).

---

# VII. Evaluation and Conclusion

## 1. Evaluation of Results

### 1.1 Against the objectives

| # | Objective | Assessment | Basis |
|---|---|---|---|
| 1 | Research the domain and similar systems | Met | Literature review in four areas; two similar applications analysed from evidence in the repository; functional and non-functional requirements |
| 2 | Safe end-to-end GitHub review pipeline | Met; security by design, not penetration-tested | Four review rounds on a real pull request with inline comments and check runs; code is read by tools but never executed; secret files excluded and two key lines redacted before the prompt in the trial of 20 November; no independent security test was done |
| 3 | LLM agents whose output is checked by software | Largely met; the fact-check contributed little | All true positives placed on the exact line; 16 of 16 and 23 of 24 findings outside the labels judged correct by a judge from a different model family; the fact-check itself removed almost nothing |
| 4 | Evaluation on constructed and real pull requests | Met; the combination wins on injected defects but not on real pull requests; the real sample is small | F1 86.4% against 79.1% (LLM) and 76.2% (static) on the Python set; 23.1% against 25.5% on the AACR-Bench subset; 15 real pull requests with ground truth and 20 without |
| 5 | Learning from feedback with security protected | Mechanism shown; benefit shown only for calibration | Calibration changed behaviour on a real pull request; memory showed no measurable gain; the checklist overlay learned nothing that passed the gate; no layer can lower a security finding |
| 6 | Front ends for specialists and non-specialists | Built and functionally checked; not tested with users | Dashboard and "Check code" page in the functional check of 12 November; 20 public pull requests reviewed through the page; no user acceptance test |
| 7 | Test, deploy and report | Met | 202 automated tests; CI jobs `pytest` and `docker` green on 29 November after a sandbox permission defect found by CI was fixed; Docker Compose deployment; functional check record; this report; demonstration video and slides (Appendix A) |

### 1.2 Strengths

- Each stage has a measured contribution, including stages that turned out to contribute little.
- The model's output is checked by software wherever a check exists, and the checks did not cost recall.
- The same pipeline is used for product and measurement.
- Negative results are kept: the gap between injected and real data, the fact-check that removes nothing, the memory experiment that shows no gain, the gate that correctly rejects.

### 1.3 Limitations

- **Recall on real pull requests is about 20%**, and single-line logic slips are a specific blind spot.
- **The injected sets are easy and the checklists were written after seeing them.** The fall in false positives from the checklists (27 to 6 for the LLM alone, 61 to 8 combined, with the small model) carries a risk of fitting the test.
- **Small samples and single runs.** 35 to 41, 18 and 15 pull requests; most comparisons rest on one run per configuration, against run-to-run variation of several F1 points.
- **Judged by a model.** The real-pull-request scores depend on LLM judges; cross-family agreement reduces but does not remove this.
- **The 20-pull-request trial has no ground truth** and was read by the author.
- **A plain hard-coded password is not posted.** The tool that finds it rates it low, the LLM role defers to the tool, and the posting threshold drops it (Chapter VI, 4.7). Not yet fixed.
- **No vulnerability lookup by version.** Outdated dependencies are recognised only from a hand-written list of about 40 abandoned libraries or from the model's own knowledge; the stale scanner has no case in the evaluation sets.
- **No user acceptance test.**
- **Prompt injection through the pull-request description** is possible in principle and was observed in a benign form.
- **Deployment is a single developer machine**: the webhook is reached through a manual tunnel, the demo runs one review at a time, and the model server uses a personal login that is not suitable for serving other users.
- **Two back ends are untested** (Hermes command line, Anthropic SDK).
- **Reactions are read only at the next push.**

## 2. Legal, Social, Ethical and Professional Issues

The project proposal listed the issues that apply to a bot that reads other people's code, sends part of it to an external model and posts comments under its own name, each with a planned measure. The tables below record, for each issue, what the delivered system actually does. "Done" means the measure is in the code or was carried out; "Partly" is stated where only part of the plan was carried out, with the reason.

### 2.1 Legal

| Issue | Measure in the delivered system | Status |
|---|---|---|
| Personal data and confidential code. Diffs and pull-request text can contain names, credentials and business logic; sending them to a model provider is a transfer to a third party, regulated in Vietnam by Decree 13/2023/ND-CP and, for EU contributors, by the GDPR (Government of Vietnam, 2023; European Parliament and Council of the European Union, 2016) | Only the changed hunks, nearby context and the pull request's title and description are sent; commit authors' e-mail addresses are not. Secret files are excluded and lines flagged by Gitleaks are redacted before any prompt is built (Chapter V, 5.3). The database keeps findings, fingerprints and, for feedback, the reviewer's GitHub login and reply text (at most 2,000 characters), not whole files. The bot reviews only repositories where the owner installed it | Done for the measures listed. No formal data-protection impact assessment was made; a deployment beyond this project would need one. The free tier of Gemini, used for comparison and as a second judge, received only public code and the project's own sample repository |
| Licences of third-party tools and rules. Semgrep is LGPL-2.1, Hadolint GPL-3.0, Bandit Apache-2.0, Ruff and Gitleaks MIT; the community Semgrep rules are under the Semgrep Rules License v1.0, which restricts their use in competing commercial services (Semgrep, n.d.) | Every tool runs as a separate program inside the sandbox image; none is linked into HermesQA. Versions are pinned in `runner/Dockerfile`. The project is academic and non-commercial | Done. The rule set would have to be reviewed before any commercial use |
| Terms of service. The GitHub API, the model providers and the AACR-Bench data set have terms, rate limits and usage conditions (GitHub, n.d.) | The GitHub App asks only for read and write on pull requests and checks and read on contents and metadata; installation tokens are short-lived and removed from the clone's remote immediately after fetching; model calls retry with back-off on overload; AACR-Bench (Apache-2.0) is cited and used only for evaluation | Done |
| Copyright of reviewed code. Evaluation on public pull requests reads code owned by others | The 20 public pull requests and the AACR-Bench repositories were reviewed locally or through the "Check code" page, which never posts to GitHub; no comment was placed on anyone else's repository. This report quotes only the few lines needed to discuss a result | Done |

### 2.2 Social

| Issue | Measure in the delivered system | Status |
|---|---|---|
| Over-reliance on automation. Reviewers may take a bot's silence as approval and stop reading carefully (Parasuraman and Manzey, 2010) | The bot never approves a pull request: it posts a comment review, or requests changes only when a repository has opted to block on critical findings, which is off by default. The report states the measured limits openly, including the low recall on real pull requests (Chapter VI, 4.3) | Done |
| Noise and discouragement of contributors. Bots that post many comments annoy maintainers and can put off newcomers (Wessel et al., 2018) | At most 15 comments per pull request; only findings of medium severity or above with confidence of at least 0.6; a finding already posted is never posted again; kinds of finding that reviewers keep rejecting have their confidence lowered automatically (layer 5) | Done |
| Accessibility for non-specialists. Students and junior developers may not understand tool output | The "Check code" page explains each finding in plain language, with its location described in words and a suggested fix | Partly: built and functionally checked, but not tested with users |

### 2.3 Ethical

| Issue | Measure in the delivered system | Status |
|---|---|---|
| Honest evaluation. It is easy to report a high score on examples one has written oneself | Results on real pull requests are reported next to those on injected defects; unfavourable results are kept (the combination loses on AACR-Bench; memory brought no measurable gain); the LLM judge was checked against a judge from another model family; every number cites its source | Done |
| Transparency of automated comments. Readers should know that a comment comes from a machine and how sure it is | Comments come from the bot account `hermesqabot`, which GitHub marks as a bot, and show the source tool or role, the severity and the confidence (Figure 5) | Done |
| Manipulation of the agent. Text in a pull request can try to instruct the model, a form of indirect prompt injection (Greshake et al., 2023) | Software, not the model, decides where a comment goes and whether a removal is justified; security findings and bugs of high severity cannot be removed by the fact-check; no learning layer can disable a security finding, and the agent may not write notes that mute security checks | Partly: the design limits what an injected instruction can achieve, but no dedicated prompt-injection test was run |
| Use of AI in the project itself | AI assistants were used for parts of the code and of the writing; this is stated in the Declaration of AI Use. Commit messages and the dated reports in `docs/` record what was changed and how it was checked | Done |

### 2.4 Professional

| Issue | Measure in the delivered system | Status |
|---|---|---|
| Codes of conduct. The BCS Code of Conduct and the ACM Code of Ethics require competence, honesty about one's work and regard for the public interest, including security (BCS, n.d.; ACM, 2018) | Claims are limited to what was measured; section 1.3 of this chapter lists what the tool cannot find; security findings are protected from every automatic reduction | Done |
| Handling of credentials. The project uses a GitHub App private key, a webhook secret and model access | `.env` and `secrets/` are excluded from version control and the private key is kept outside the repository. On 29 November GitHub push protection blocked a push because a test fixture contained a realistic fake AWS key, which shows the safeguard working; the fixture was then marked as test data | Partly: the proposal also planned to scan the project's own repository with Gitleaks in CI, which was not added |
| Engineering practice. A reviewer that is itself poorly engineered would not be credible | Version control with descriptive commits; automated tests that go through the real product path; CI with a job that runs the sandbox tests on the built image; reproducible evaluation commands and dated result reports | Done |
| Time management. The project ran alongside other modules with their own deadlines | Work was planned by week with optional items marked to be dropped first (Appendix D); progress was recorded in dated reports | Partly: only one weekly report (7 October) was written; later progress is recorded in experiment reports and in the commit history |

## 3. Lessons Learnt

- **A passing unit test does not show that the function is called.** The filter that was tested and never wired in cost a day and changed how tests were written.
- **Read the false positives.** Every substantial improvement came from reading individual findings, not from the summary table: the duplicate labels, the circular fact-check, the reversed diff.
- **Check the data before trusting a result.** In the benchmark, the field named `pr_source_commit` was the target branch; the first pilot reviewed reversed diffs, one of 153,000 lines for a 22-line change. It was caught by comparing line counts with the data set.
- **Do not ask a model to improve its own answer without evidence.** Self-verification made results worse; a narrow, checkable question did no harm.
- **An easy benchmark hides the differences that matter.** The decision about which model to use could not have been made from the injected sets.
- **Real services find real defects.** The 32-bit comment identifier and the wrong public-pull-request diff appeared only when the system ran against GitHub.
- **Filters interact.** Each stage was sensible alone: the tool's severity, the instruction not to repeat tools, the posting threshold. Together they dropped a hard-coded password that two of them had seen. Stages have to be tested together on concrete defects, not only one by one.
- **Long runs need operational care.** A laptop that sleeps produces a 28,834-second "timeout"; a small script that keeps Windows awake during evaluations (`tools/keep_awake.py`) was added for this.

## 4. Future Work

1. **Single-line logic checks.** Add to the Python checklist the patterns missed on the diff-level issues (extra arguments, dictionary access without a default, concatenation with an empty condition, cache keys), and accept the change only through the evaluation gate.
2. **Secrets past the severity threshold.** Raise Bandit B105–B107 to high or exempt secret findings from the threshold, and add a hard-coded-password case to the evaluation set.
3. **Vulnerability lookup by version** (OSV or pip-audit with an offline database), since the sandbox has no network; and evaluation cases for the stale scanner.
4. **Repeated runs.** Run each configuration several times and report means and spread.
5. **A larger real-pull-request sample** and other languages from the benchmark.
6. **User testing** of the "Check code" page with a task script and a standard usability questionnaire.
7. **Hardening against injection**: treat pull-request title and description as untrusted data when the agent writes notes.
8. **Merge static findings with the same rule in the same hunk.**
9. **Real feedback from several repositories**, without which the checklist overlay has nothing to learn from.
10. **Deployment** on a server with a fixed webhook address and an API key for the model, and support for GitLab and Bitbucket.
11. **Suggestion blocks** that the author can apply with one click.

## 5. Conclusion

HermesQA is a working pull-request reviewer that runs static tools in a sandbox, routes a change to role-specialised LLM agents, places and checks their findings in software, and adjusts to reviewer feedback. On constructed pull requests the combination of tools and agents was better than either alone, with nearly every injected defect found and with the "false positives" that remained mostly being correct remarks outside the answer key. On real pull requests it found about a fifth of the issues that engineers had confirmed, the static tools added nothing, and the choice of model mattered far more than any stage of the pipeline.

The system is therefore best described as an assistant that removes a class of mechanical findings from a reviewer's load and occasionally catches a real logic error, not as a replacement for review. The more durable result of the project is the method: one pipeline for product and measurement, checks in software for whatever the model asserts that software can check, and an evaluation that was allowed to show where the system does not work.

---

# VIII. References

> Style: Cite Them Right Harvard. Bibliographic details of every entry below were checked on 29 November 2026 against the publisher's DOI record (Crossref), arXiv, the NeurIPS proceedings, GitHub, Hugging Face or the publisher's catalogue. "et al." is used for works with four or more authors.

ACM (2018) *ACM Code of Ethics and Professional Conduct*. New York: Association for Computing Machinery. Available at: https://www.acm.org/code-of-ethics (Accessed: 29 November 2026).

Alibaba (2026) *Open Code Review* [Computer program]. Apache-2.0. Available at: https://github.com/alibaba/open-code-review (Accessed: 29 November 2026).

Aone (Alibaba) (2026) *aacr-bench* [Dataset]. Apache-2.0. Available at: https://huggingface.co/datasets/Alibaba-Aone/aacr-bench (Accessed: 29 November 2026).

Bacchelli, A. and Bird, C. (2013) 'Expectations, outcomes, and challenges of modern code review', in *2013 35th International Conference on Software Engineering (ICSE)*. IEEE, pp. 712–721. doi: 10.1109/ICSE.2013.6606617.

BCS (n.d.) *BCS Code of Conduct*. Swindon: BCS, The Chartered Institute for IT. Available at: https://www.bcs.org/membership-and-registrations/become-a-member/bcs-code-of-conduct/ (Accessed: 29 November 2026).

Beller, M., Bholanath, R., McIntosh, S. and Zaidman, A. (2016) 'Analyzing the state of static analysis: a large-scale evaluation in open source software', in *2016 IEEE 23rd International Conference on Software Analysis, Evolution, and Reengineering (SANER)*. IEEE, pp. 470–481. doi: 10.1109/SANER.2016.105.

European Parliament and Council of the European Union (2016) 'Regulation (EU) 2016/679 of the European Parliament and of the Council of 27 April 2016 (General Data Protection Regulation)', *Official Journal of the European Union*, L 119, pp. 1–88.

GitHub (n.d.) *GitHub Docs: About creating GitHub Apps; Webhook events and payloads; REST API endpoints for check runs*. Available at: https://docs.github.com (Accessed: 29 November 2026).

Government of Vietnam (2023) *Decree No. 13/2023/ND-CP of 17 April 2023 on Personal Data Protection*. Hanoi.

Greshake, K., Abdelnabi, S., Mishra, S., Endres, C., Holz, T. and Fritz, M. (2023) 'Not what you've signed up for: compromising real-world LLM-integrated applications with indirect prompt injection', in *Proceedings of the 16th ACM Workshop on Artificial Intelligence and Security (AISec '23)*. New York: ACM, pp. 79–90. doi: 10.1145/3605764.3623985.

Johnson, B., Song, Y., Murphy-Hill, E. and Bowdidge, R. (2013) 'Why don't software developers use static analysis tools to find bugs?', in *2013 35th International Conference on Software Engineering (ICSE)*. IEEE, pp. 672–681. doi: 10.1109/ICSE.2013.6606613.

Li, Z. et al. (2022) 'Automating code review activities by large-scale pre-training', in *Proceedings of the 30th ACM Joint European Software Engineering Conference and Symposium on the Foundations of Software Engineering (ESEC/FSE 2022)*. New York: ACM, pp. 1035–1047. doi: 10.1145/3540250.3549081.

Parasuraman, R. and Manzey, D.H. (2010) 'Complacency and bias in human use of automation: an attentional integration', *Human Factors*, 52(3), pp. 381–410. doi: 10.1177/0018720810376055.

Sadowski, C., Söderberg, E., Church, L., Sipko, M. and Bacchelli, A. (2018) 'Modern code review: a case study at Google', in *Proceedings of the 40th International Conference on Software Engineering: Software Engineering in Practice (ICSE-SEIP '18)*. New York: ACM, pp. 181–190. doi: 10.1145/3183519.3183525.

Semgrep (n.d.) *Semgrep* (LGPL-2.1) and *semgrep-rules* (Semgrep Rules License v1.0). Available at: https://github.com/semgrep/semgrep and https://github.com/semgrep/semgrep-rules (Accessed: 29 November 2026).

Sommerville, I. (2016) *Software Engineering*. 10th edn, Global edn. Harlow: Pearson.

Tufano, R., Masiero, S., Mastropaolo, A., Pascarella, L., Poshyvanyk, D. and Bavota, G. (2022) 'Using pre-trained models to boost code review automation', in *Proceedings of the 44th International Conference on Software Engineering (ICSE '22)*. New York: ACM, pp. 2291–2302. doi: 10.1145/3510003.3510621.

Wessel, M., de Souza, B.M., Steinmacher, I., Wiese, I.S., Polato, I., Chaves, A.P. and Gerosa, M.A. (2018) 'The power of bots: characterizing and understanding open source software bots', *Proceedings of the ACM on Human-Computer Interaction*, 2(CSCW), Article 182, pp. 1–19. doi: 10.1145/3274451.

Zhang, L. et al. (2026) 'AACR-Bench: evaluating automatic code review with holistic repository-level context', *arXiv preprint*, arXiv:2601.19494. doi: 10.48550/arXiv.2601.19494.

Zheng, L. et al. (2023) 'Judging LLM-as-a-judge with MT-Bench and Chatbot Arena', in *Advances in Neural Information Processing Systems 36 (NeurIPS 2023), Datasets and Benchmarks Track*, pp. 46595–46623. doi: 10.52202/075280-2020.

Tool documentation (all accessed 29 November 2026): FastAPI (https://fastapi.tiangolo.com); Semgrep (https://semgrep.dev/docs); Bandit (https://bandit.readthedocs.io); Ruff (https://docs.astral.sh/ruff); Hadolint (https://github.com/hadolint/hadolint); Gitleaks (https://github.com/gitleaks/gitleaks); RQ (https://python-rq.org); Docker (https://docs.docker.com).

---

# IX. Appendices

## Appendix A: Repository and reproducibility

Repository: https://github.com/zuberg0811/HermesQA (public). The submitted version is the commit tagged `v1.0-submission`.

Demonstration video (Panopto, University of Greenwich): https://gre.cloud.panopto.eu/Panopto/Pages/Viewer.aspx?id=0e2cda10-21cf-432e-9562-b51100a94e54

Commands used to produce the results (from `eval/README.md` and the evaluation reports):

```bash
python eval/make_dataset.py                                   # sample repository and ground truth
python eval/run_eval.py --configs static,both --profile claudecode --out eval/out-claudecode-v2
python eval/score.py --out eval/out-claudecode-v2             # add --tolerance 0 for exact-line scoring
python eval/run_eval.py --truth eval/ground_truth_multi.json --configs both --profile claudecode --out eval/out-multi-claudecode-v2
LLM_PROFILE=claudecode python eval/aacr_eval.py --steps run,score --configs llm,both --out out-claudecode
python eval/aacr_eval.py --steps score --judge-tag gemini --review-model <model>   # cross-family judge
python tools/learn_rules.py gate --doc python.md --baseline eval/out-claudecode-v2 --out eval/out-learned --config llm --profile claudecode --cases <ids>
pytest -q
```

Result directories under `eval/out*` are excluded from version control; the result tables are reproduced in the dated documents listed in Appendix B.

## Appendix B: Source documents for the figures in this report

| Document | Content used |
|---|---|
| `docs/BAO_CAO_TUAN_2026-10-07.md` | Survey of Open Code Review; first results with the small model; verification-mode comparison; real-pull-request pilot |
| `docs/EVAL_CLAUDECODE_2026-10-14.md` | System-prompt and effort ablation; per-role precision |
| `docs/EVAL_CLAUDECODE_2026-10-15.md` | Three configurations on both injected sets; label fixes; rerun; AACR-Bench with Claude; cross-family judge; manual reading; memory A/B; rule gate |
| `docs/THU_NGHIEM_PHAN_HOI_2026-11-02.md` | Feedback loop on a real pull request |
| `docs/KIEM_TRA_CHUC_NANG_2026-11-12.md` | Functional check; test counts; environment versions |
| `docs/KET_QUA_20_PR_2026-11-12.md` | Trial on 20 public pull requests; 41-case baseline |
| `docs/DANH_GIA_LOI_CO_BAN_2026-11-20.docx` | Trial on 14 common defects; why the hard-coded password was missed; coverage of the stale scanner |
| `docs/DANH_GIA_PHAT_HIEN_LOI_2026-11-20.docx` | Summary of detection results by group; how the agents hand over work |
| `docs/pipeline_agents_interaction.html` / `.png` | Figure 4 (English version of `docs/pipeline_agents_tuong_tac.png`); per-stage view in `docs/pipeline_agents_khau.png` |
| `.github/workflows/test.yml` | The two CI jobs |
| `docs/WEB_DEMO.md`, `README.md`, `eval/README.md` | Design of the web pages, configuration, evaluation method |

## Appendix C: Default policy settings

| Setting | Default | Meaning |
|---|---|---|
| `max_comments_per_pr` | 15 | Cap on inline comments |
| `min_confidence` | 0.6 | Minimum confidence to post |
| `min_confidence_by_role` | QA = 0.7 | Stricter threshold for the QA role |
| `min_severity_to_comment` | medium | Minimum severity to post |
| `block_on_critical` | false | Whether a critical finding fails the check |
| `verify_mode` | factcheck | Verification mode (factcheck, legacy, off) |
| `max_prompt_chars` / `max_file_chars` | 60,000 / 30,000 | Batch and file budgets |
| `feedback_min_rejects` / `feedback_reject_ratio` / `feedback_confidence_factor` | 2 / 0.67 / 0.5 | Calibration |
| `agent_memory_max_notes` | 30 | Cap on agent notes per repository |
| `stale_warn_days` / `stale_scope` | 30 / diff | Expiry warning window; scope of the outdated-code scan |
| `llm_retry_wait` / `llm_retry_attempts` / `role_retry_wait` | 25 s / 2 / 20 s | Retries on provider overload |

Source: `app/config.py`.

## Appendix D: Project plan

![Figure 23: Work breakdown structure](figures/wbs.png)

*Figure 23: Work breakdown structure. Layer 0 is the project, layer 1 the seven objectives of Chapter II and layer 2 their activities.*

The table below sets each objective against the dates on which its work was actually done, taken from the commit history and the dated reports. The full plan, including the remaining work and the risks met, is in `docs/report/PROJECT_PLAN.md`.

| # | Objective | When the work was done (2026) |
|---|---|---|
| 1 | Research the domain and similar systems | 23 Sep–8 Oct; study of Open Code Review and AACR-Bench 30 Sep–8 Oct |
| 2 | Safe end-to-end GitHub review pipeline | 23–26 Sep (first version); secret exclusion and redaction 5 Oct |
| 3 | LLM agents whose output is checked by software | 5–8 Oct (anchoring, fact-check, checklists, batching); QA role revised 12 Nov |
| 4 | Evaluation on constructed and real pull requests | 26 Sep onwards; AACR-Bench and cross-family judge 2 Nov; 20 public pull requests 12 Nov; common defects 20 Nov |
| 5 | Learning from feedback | 9–16 Oct (five layers); real pull request 2 Nov; memory A/B run and rule gate 10–12 Nov |
| 6 | Front ends | Dashboard 9–16 Oct; "Check code" page and outdated-code scanner 29–30 Oct |
| 7 | Test, deploy and report | CI 2 Nov; functional check 12 Nov; `docker` CI job 19 Nov, green 29 Nov; report 18–29 Nov |

### Risks met during the project

Every risk below occurred at least once; the last column records what was done about it.

| Risk | What happened | Mitigation |
|---|---|---|
| Model provider overload | Gemini returned 503 or timed out in three of four rounds of the feedback experiment, so two roles did not run | Retry with back-off in the client; a failed role is rerun once after the others finish; the judge retries up to six times |
| Free-tier quota | The Gemini daily limit was exhausted mid-evaluation on 6 October | The evaluation resumes from the last finished case; the model is switched per profile |
| Laptop sleeps during long runs | One case recorded 28,834 s; a 20-pull-request job recorded 9,902 s | `tools/keep_awake.py`; single cases rerun with `--cases` |
| A fix is tested but never called | A noise filter had a passing unit test and was not wired into the real path | One shared function for CLI, worker and evaluation; tests that go through the product path |
| Evaluation set easier than reality | F1 near 90% on injected defects against about 3% on real pull requests with the small model | Real-pull-request benchmark added and reported alongside the injected set |
| Account or environment change | Model access moved to a different account on 12 November | Handover document; model and mode recorded with every reported number |
| Windows path length | One of 20 public pull requests failed at `git checkout` on the Windows host | Run under Docker (Linux), or enable `core.longpaths` |
| Report claims not backed by data | Sample reports contain figures without a traceable source | Every number in the report cites a result directory or a dated document |
| Environment-specific defects | Sandbox tests passed on Windows but failed on the Linux CI runner (29 November) | A CI job that runs the sandbox tests on the built image; container now runs as the calling user |

## Appendix E: The 20 public pull requests

The 20 pull requests were reviewed on 12 November 2026 through the "Check code" page with `claude-opus-5-5`; the Docker static tools were skipped, the outdated-code scan ran (source: `docs/KET_QUA_20_PR_2026-11-12.md`; links in `docs/LINK_GIT_TEST.docx`). The last column is the author's judgement after reading the diff. Nothing was posted to these repositories.

| # | Pull request | Size | Seconds | Findings | Judgement after reading the diff |
|---|---|---|---|---|---|
| 1 | pallets/flask #5665 | 1 file, 26 lines (CI workflow) | 41 | DevOps, high: the `matrix.tox` fallback was dropped, so the PyPy, min and dev jobs run the wrong tox environment | Correct: the diff removes the fallback |
| 2 | fastapi/fastapi #14863 | 2 files, 41 lines | 75 | QA, medium: `Request[...]` is tested only on an endpoint; WebSocket generics and sub-dependencies are not | Reasonable |
| 3 | django/django #22240 | 3 files, 150 lines (docs) | 70 | none | Correct: documentation of `Signer` only |
| 4 | pandas-dev/pandas #72060 | 4 files, 110 lines | 129 | QA, medium: the "argument validation" test checks only parse errors; stale scan ×2: comparison with the past date 2025-01-01 | QA correct; stale findings technically right but the date is intentional test data, and the two adjacent findings should have been merged |
| 5 | scikit-learn/scikit-learn #35369 | 2 files, 130 lines (workflow) | 98 | QA: no test for the classification threshold; DevOps: PyGithub unpinned in a `pull_request_target` job that has secrets | Both reasonable; the DevOps finding is a real security issue |
| 6 | psf/requests #7619 | pre-commit bump | 16 | none | Correct: nothing to report |
| 7 | pypa/pip #14326 | 3 files, 52 lines | 95 | none | Minor miss: URL-quoting logic changed, but with a test, so acceptable |
| 8 | facebook/react #38133 | 2 files, 344 lines | 132 | QA, medium: no test for the new `badInput` branch in `trackHydrated` | Reasonable |
| 9 | vuejs/core #15684 | 1 file, 12 lines (test) | 20 | none | Correct |
| 10 | vitejs/vite #24080 | 2 files, 17 lines | 315 | none | Correct; 315 s for 17 lines is unusually slow (model server busy, SE role retried) |
| 11 | expressjs/express #7593 | docs | 18 | none | Correct |
| 12 | juice-shop/juice-shop #3568 | 34 files, 2,187 lines | 246 | SE ×2 (guest basket bypasses the quantity limit; review reported as saved before the request completes), QA ×3 (assertion that always passes, missing assertion on `reload`, missing edge case for the `q` getter) | All five supported by the diff; the heaviest pull request and the best result |
| 13 | gin-gonic/gin #4931 | docs in code | 27 | none | Correct |
| 14 | gofiber/fiber #4876 | 2 files, 79 lines | 93 | QA: no edge-case test for `parseConstraintInt`; SE: a sentinel error hides the original error | Reasonable |
| 15 | spring-projects/spring-boot #52766 | docs | failed | `git checkout` could not create a directory (path longer than 260 characters on Windows) | Host environment error; the Docker (Linux) deployment does not have this limit |
| 16 | tokio-rs/tokio #8779 | 3 files, 106 lines | 102 | QA: the test hard-codes 512 to fill the completion queue without asserting the precondition | Reasonable |
| 17 | redis/redis #16211 | 2 files, 12 lines (C) | 67 | QA: the `quicklistRepr` bug fix has no regression test | Correct |
| 18 | docker/compose #14484 | dependency bump | 20 | none | Correct |
| 19 | traefik/traefik #14270 | docs | 39 | SE, medium: the `-b` flag kept after the password was removed makes `htpasswd` print a usage error | Correct: a real error in a documentation example |
| 20 | flutter/flutter #196227 | 2 files, 36 lines (shader) | 64 | none | Acceptable |

Summary: 19 of 20 completed; 20 findings on 19 pull requests, 9 pull requests with none; mean 88 s per pull request (16–315 s); mean input of about 34,000 tokens (209,000 for the 34-file Juice Shop change).

## Appendix F: Key source code

This appendix reproduces the parts of the code that carry the main design decisions of Chapters V and VI, in the order in which a pull request passes through them. Each listing is followed by a short explanation of what it does and why it is written that way. The code is copied from the repository at the submitted commit. Omitted lines are marked `...`. Docstrings and comments, which are written in Vietnamese in the repository, are translated into English here; the code is otherwise unchanged.

| Listing | File | Purpose | Discussed in |
|---|---|---|---|
| F.1 | `app/main.py` | Verify that a webhook really comes from GitHub | Chapter V, 1.4 |
| F.2 | `app/sandbox.py` | Run the static tools in an isolated container | Chapter V, 1.4; Chapter VI, 3.1 |
| F.3 | `app/review/pipeline.py` | Keep only static warnings on changed lines | Chapter VI, 2.5 |
| F.4 | `app/review/router.py` | Choose which roles review a pull request | Chapter V, 1.3 |
| F.5 | `app/review/selection.py` | Keep secret and generated files away from the model | Chapter V, 1.4 and 5.3 |
| F.6 | `app/review/diff_utils.py` | Place a comment by the code the model quoted | Chapter VI, 2.2 |
| F.7 | `app/review/agent.py` | Check the model's reason before removing a finding | Chapter VI, 2.3 |
| F.8 | `app/review/postprocess.py` | Fingerprint of a finding and the check-run conclusion | Chapter V, 3.2 |
| F.9 | `app/feedback.py` | Classify a reviewer's reply as accept or reject | Chapter V, 5.4 |
| F.10 | `app/review/calibrate.py` | Lower confidence for kinds of finding that reviewers reject | Chapter V, 1.5 |
| F.11 | `app/memory.py` | Choose the memory notes relevant to a batch of files | Chapter V, 1.5 |

### F.1 Webhook signature verification

```python
def verify_signature(body: bytes, signature: str | None) -> None:
    if not signature or not signature.startswith("sha256="):
        raise HTTPException(401, "Missing signature")
    expected = hmac.new(settings.github_webhook_secret.encode(), body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature.split("=", 1)[1]):
        raise HTTPException(401, "Bad signature")
```

*Listing F.1: `app/main.py`, verification of the webhook signature.*

GitHub signs every webhook with HMAC SHA-256 using a secret shared only with the app. The function recomputes the signature over the raw request body and rejects the request with HTTP 401 if the header is missing or does not match. `hmac.compare_digest` compares in constant time, so an attacker cannot guess the signature byte by byte from response times. No job is queued for a request that fails this check.

### F.2 Running the static tools in a sandbox

```python
def _container_user() -> str:
    """uid:gid for the container. On POSIX, use the uid:gid of the calling process: the container
    drops every capability (cap_drop ALL), so root inside it cannot bypass file permissions and cannot
    read or write another user's 0700 directory. ... Windows (Docker Desktop) has no getuid and its
    bind mounts ignore permissions."""
    if hasattr(os, "getuid"):
        return f"{os.getuid()}:{os.getgid()}"
    return "0"


def run_static_analysis(repo_dir: str, out_dir: str, timeout: int = 600, targets: list[str] | None = None) -> str:
    ...
    client = docker.from_env()
    container = client.containers.run(
        settings.runner_image,
        detach=True,
        network_mode="none",                 # untrusted code in the PR cannot reach the outside
        read_only=False,
        mem_limit="2g",
        nano_cpus=2_000_000_000,             # 2 CPUs
        pids_limit=256,
        security_opt=["no-new-privileges"],
        cap_drop=["ALL"],
        volumes={
            os.path.abspath(repo_dir): {"bind": "/src", "mode": "ro"},
            os.path.abspath(out_dir): {"bind": "/out", "mode": "rw"},
        },
        user=_container_user(),
        environment={"HOME": "/tmp"},        # a uid not in /etc/passwd gets HOME "/", which is not writable
    )
    try:
        res = container.wait(timeout=timeout)
        logs = container.logs().decode(errors="replace")
        log.info("runner exit=%s\n%s", res.get("StatusCode"), logs[-2000:])
        return logs
    finally:
        try:
            container.remove(force=True)
        except Exception:
            pass
```

*Listing F.2: `app/sandbox.py`, the sandbox container.*

The code of a pull request is read by Semgrep, Bandit, Gitleaks, Hadolint and Ruff but never executed. The container has no network, so even a malicious file cannot send anything out; it has no Linux capabilities, cannot gain new privileges, and is limited to 2 GB of memory, 2 CPUs and 256 processes. The source is mounted read-only and only `/out` is writable, for the tools' JSON reports. The container is removed in a `finally` block whether the scan succeeds or not. `_container_user` is the fix for the CI failure of 29 November described in Chapter VI, 3.1.

### F.3 Keeping only warnings on changed lines

```python
def scope_static_to_diff(static: list[Finding], files: list[ChangedFile]) -> list[Finding]:
    """Keep only static findings INSIDE a hunk of the diff (added lines or the context around them).

    Static tools scan whole files, so on real repositories most warnings fall on code that did not
    change (AACR pilot: 240 of 275 static findings outside the hunks). They are not this PR's
    business, and GitHub also refuses review comments on lines outside a hunk."""
    by_path = {f.path: f for f in files}
    kept = []
    for s in static:
        cf = by_path.get(s.file)
        if cf is not None and s.line in cf.new_lines:
            kept.append(s)
    dropped = len(static) - len(kept)
    if dropped:
        log.info("dropped %d static findings outside the hunks of the diff", dropped)
    return kept
```

*Listing F.3: `app/review/pipeline.py`, scoping static findings to the diff.*

`cf.new_lines` holds the line numbers, in the new version of each file, that appear in the diff. A static warning is kept only if its line is one of them. This single filter removed most of the noise that static tools produced on real repositories.

### F.4 Choosing the roles

```python
def select_roles(files: list[ChangedFile], enabled: list[str]) -> list[str]:
    paths = [f.path for f in files if not f.is_deleted]
    has_code = any(is_code(p) and not is_test(p) for p in paths)
    has_test = any(is_code(p) and is_test(p) for p in paths)
    has_devops = any(is_devops(p) for p in paths)
    roles = []
    if has_code:
        roles += ["SE", "QA"]          # QA also needs to see the code to spot missing tests and edge cases
    elif has_test:
        roles.append("QA")             # a PR that only changes tests is QA's job, not SE's
    if has_devops:
        roles.append("DevOps")
    if not roles and paths:           # other changes (docs, config): a quick look by SE only
        roles.append("SE")
    return [r for r in roles if r in enabled]
```

*Listing F.4: `app/review/router.py`, routing a pull request to roles.*

The routing is deterministic and costs nothing: a documentation change is read by one role, a Dockerfile change adds the DevOps role, and a change to source code is read by both SE and QA. The last line respects the roles that a repository enabled in its `.hermesqa.yml`.

### F.5 Keeping secrets away from the model

```python
def is_secret_path(path: str) -> bool:
    parts = _parts(path)
    base = parts[-1]
    if base in _SECRET_TEMPLATES:          # .env.example and similar contain no real values
        return False
    if any(d in _SECRET_DIRS for d in parts[:-1]):      # .ssh, secrets, .aws, .gnupg
        return True
    return any(fnmatch.fnmatch(base, pat) for pat in _SECRET_NAMES)   # .env, *.pem, *.key, id_rsa, ...


def select_for_llm(files: list[ChangedFile]) -> tuple[list[ChangedFile], list[Skipped]]:
    """Return (files sent to the LLM, files excluded with a reason). Gate order:
    binary/deleted -> secret -> generated. The secret gate comes before any user setting:
    there is no way to switch it back on."""
    kept, skipped = [], []
    for f in files:
        if f.is_binary:
            skipped.append(Skipped(f.path, "binary"))
        elif f.is_deleted:
            skipped.append(Skipped(f.path, "deleted"))
        elif is_secret_path(f.path):
            skipped.append(Skipped(f.path, "secret"))
        elif is_generated_path(f.path):
            skipped.append(Skipped(f.path, "generated"))
        else:
            kept.append(f)
    return kept, skipped
```

*Listing F.5: `app/review/selection.py`, choosing which files may be sent to the model.*

This is the first gate of process 4.2 in Figure 20. Files that may hold credentials are never put in a prompt; Gitleaks still scans them inside the sandbox, where there is no network. Lock files and generated code are skipped because they cost tokens without adding anything to review. Every skipped file is listed with its reason, so the report states what was not reviewed.

### F.6 Placing a comment by the quoted code

```python
def resolve_anchor(cf: ChangedFile, existing_code: str, hint_line: int = 0) -> int | None:
    """Find the line where `existing_code` (copied by the LLM from the diff) is, by string matching.

    Why: the LLM understands code well but COUNTS LINES badly. Making it copy the code and letting
    software find the position is far more robust than trusting the number it gives.
    Order of attempts:
      1. match the whole snippet in order, ignoring whitespace differences and blank lines;
      2. retry after removing leading +/- (the LLM often copies the diff markers);
      3. match the longest line of the snippet as a substring (the LLM often cuts lines short).
    Several matches -> prefer '+' lines, then the line closest to `hint_line`.
    No match -> None; the caller falls back to the LLM's line number."""
    if not existing_code or not cf.new_lines:
        return None
    seq = [(n, _norm(c)) for n, c in sorted(cf.new_lines.items()) if _norm(c)]
    raw = [l for l in existing_code.splitlines() if l.strip()]
    if not raw:
        return None
    variants = [[_norm(l) for l in raw]]
    stripped = [_norm(l.lstrip()[1:]) if l.lstrip()[:1] in "+-" else _norm(l) for l in raw]
    stripped = [t for t in stripped if t]
    if stripped and stripped != variants[0]:
        variants.append(stripped)

    hits: list[int] = []
    for target in variants:
        hits = _match_runs(seq, target)
        if hits:
            break
    if not hits:
        longest = max(variants[-1], key=len)
        if len(longest) >= 8:
            hits = [n for n, c in seq if longest in c]
    if not hits:
        return None
    preferred = [h for h in hits if h in cf.added_only] or hits
    return min(preferred, key=lambda n: abs(n - hint_line)) if hint_line else preferred[0]
```

*Listing F.6: `app/review/diff_utils.py`, anchoring a finding to a line.*

This function is the solution to the problem in Chapter VI, 2.2. The model must return the code it is commenting on (`existing_code`); software then searches the diff for it. Three increasingly tolerant attempts handle the usual copying errors, and ties are broken in favour of added lines and of the line the model suggested. In the evaluation, every true positive ended up on the exact line.

### F.7 Verifying a removal proposed by the fact-check

```python
def is_protected(f: Finding) -> bool:
    """Group that the verification step never removes: security findings and bugs of high severity
    or above. This is where a wrong removal is most costly."""
    return f.category in ("security", "bug") and SEVERITY_RANK[f.severity] >= SEVERITY_RANK["high"]


def _removal_proven(f: Finding, item: dict, files_ctx: list[dict], files_by_path: dict[str, ChangedFile]) -> tuple[bool, str]:
    """Software re-checks the model's "evidence" before allowing a removal. Returns (remove?, reason)."""
    if is_protected(f):
        return False, "protected group"
    ground = str(item.get("ground", "")).strip().upper()[:1]
    if ground == "A":                       # A: the code the finding describes does not exist
        cf = files_by_path.get(f.file)
        if cf is None:
            return True, "file not in the diff"
        if not f.existing_code.strip():
            return False, "the finding has no existing_code, so its absence cannot be proven"
        if resolve_anchor(cf, f.existing_code, f.line) is not None:
            return False, "existing_code IS in the diff"
        ...
        return True, "existing_code does not appear in the file's diff or context"
    if ground == "B":                       # B: a quoted line directly contradicts the finding
        ev = _norm(str(item.get("evidence", "")))
        ...
        if len(ev) < 6:
            return False, "evidence too short or empty"
        own_lines = [_norm(l) for l in f.existing_code.splitlines()] if f.existing_code else []
        if any(ev == l or (ev in l) or (l and l in ev) for l in own_lines if len(l) >= 6):
            return False, "the evidence is the flagged line itself (not a place where it is handled)"
        for c in files_ctx:
            if any(ev in l for l in _code_lines(c)):
                return True, "the evidence line really is in the diff or context"
        return False, "the evidence line is NOT in the diff or context (invented by the model)"
    return False, "invalid ground"
```

*Listing F.7: `app/review/agent.py`, software check of a removal ground.*

In the fact-check the model may only propose removing a finding, and only on one of two grounds. This function decides whether the proposal is accepted. Ground A is accepted only if the quoted code really is absent; ground B only if the quoted evidence line exists and is not the flagged line itself, a form of circular reasoning that the small model used to remove true positives. Protected findings are never removed. This is what "the model is an untrusted component" means in practice (Chapter VI, 2.3).

### F.8 Fingerprint of a finding and the check-run conclusion

```python
def fingerprint(f: Finding) -> str:
    """Fingerprint that is stable between runs, so that the next push does not repost an old comment.

    Not the line number (it shifts when code is added above) and not the LLM's title (worded
    differently on every run). Uses: file + kind + CONTENT of the code line. Static tools have stable
    rule ids, so the rule id is added to keep two rules on the same line apart."""
    code = " ".join(f.existing_code.split())
    if f.source == "llm":
        raw = f"{f.file}|llm|{f.category}|{code or ' '.join(f.title.lower().split())}"
    else:
        raw = f"{f.file}|{f.source}|{f.title}|{code or f.line}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def conclusion(findings: list[Finding], block_on_critical: bool) -> str:
    has_crit = any(f.severity == "critical" for f in findings)
    if has_crit and block_on_critical:
        return "failure"
    if has_crit or any(f.severity == "high" for f in findings):
        return "neutral"
    return "success"
```

*Listing F.8: `app/review/postprocess.py`, fingerprint and conclusion.*

The fingerprint links a finding across pushes and to the reviewer's feedback: it is written into a hidden marker in each comment and stored in `posted_comments`, so a comment already made is not posted again and a later reply can be traced to the finding. `conclusion` sets the check run: it fails only when a critical finding exists and the repository opted to block, which keeps the bot from stopping merges by default (Chapter VII, 2.2).

### F.9 Classifying a reviewer's reply

```python
_REJECT = [
    "👎", ":-1:", "-1", "false positive", "fp", "not a bug", "not an issue", "ignore", "wontfix", "won't fix",
    "by design", "intended", "intentional", "no fix", "nit", "noise",
    "không phải lỗi", "ko phải lỗi", "không phải vấn đề", "bỏ qua", "bo qua", "chấp nhận", "chap nhan",
    "cố ý", "co y", "đúng ý", "sai rồi", "báo nhầm", "bao nham", "không cần sửa", "ko cần sửa", "không đúng",
]
_ACCEPT = [
    "👍", ":+1:", "+1", "good catch", "nice catch", "fixed", "will fix", "fixing", "agreed", "agree", "correct",
    "valid", "true",
    "đúng rồi", "dung roi", "đúng", "chuẩn", "chuan", "đã sửa", "da sua", "sẽ sửa", "se sua", "cảm ơn", "cam on", "ok", "oke",
]


def _tokens(text: str) -> str:
    return " " + " ".join(text.lower().split()) + " "


def classify(text: str) -> str | None:
    """'reject' | 'accept' | None. Match whole phrases surrounded by spaces so that 'fp' does not match 'fpdf'."""
    t = _tokens(text or "")
    if not t.strip():
        return None
    for kw in _REJECT:
        if f" {kw} " in t or (len(kw) > 3 and kw in t):
            return "reject"
    for kw in _ACCEPT:
        if f" {kw} " in t or (len(kw) > 3 and kw in t):
            return "accept"
    return None
```

*Listing F.9: `app/feedback.py`, keyword classification of replies.*

Learning layer 1 needs no model: a reply is matched against English and Vietnamese phrases (with and without diacritics), and rejections are checked first because a negative phrase can contain a positive one (the Vietnamese "không đúng", "not right", contains "đúng", "right"). A reply that matches neither list returns `None` and is ignored rather than guessed. The reply "không phải lỗi, cố ý" in Figure 5 is classified as a rejection by this function.

### F.10 Lowering confidence from feedback

```python
def calibrate(findings: list[Finding], profile: Profile, min_rejects: int = 2, reject_ratio: float = 0.67,
              factor: float = 0.5) -> list[dict]:
    """Lower, in place, the confidence of findings of a kind that was rejected often. Returns the
    list of adjustments (for the log and the report)."""
    adjustments: list[dict] = []
    if not profile or not findings:
        return adjustments
    for f in findings:
        if is_protected(f):
            continue
        hit = profile.lookup(f)
        if not hit:
            continue
        key, c = hit
        total = c["reject"] + c["accept"]
        if c["reject"] < min_rejects or total == 0 or c["reject"] / total < reject_ratio:
            continue
        before = f.confidence
        f.confidence = round(before * factor, 2)
        ...
        adjustments.append({"file": f.file, "line": f.line, "title": f.title, "key": key,
                            "reject": c["reject"], "accept": c["accept"], "before": before, "after": f.confidence})
    ...
    return adjustments
```

*Listing F.10: `app/review/calibrate.py`, confidence calibration (learning layer 5).*

The profile counts accepts and rejects per key, where a key is a rule (or, for LLM findings, a category) combined with the top-level directory of the file. If a key has at least two rejections and at least 67% of its feedback is negative, the confidence of matching findings is halved, so they usually fall below the posting threshold of 0.6. The rule is applied by software before the thresholds, without asking the model to "remember", and protected findings are skipped. This was the only learning layer with a measured effect on a real pull request (Chapter VI, 4.5).

### F.11 Choosing the memory notes for a batch

```python
def _path_score(note_file: str, paths: list[str]) -> int:
    """3 = same file, 2 = same directory / prefix, 1 = general note (no file), 0 = another file."""
    nf = (note_file or "").replace("\\", "/").strip().rstrip("/")
    if not nf:
        return 1
    for p in paths:
        p = p.replace("\\", "/")
        if p == nf:
            return 3
        if p.startswith(nf + "/") or nf.startswith(p.rsplit("/", 1)[0] + "/") or p.split("/")[0] == nf.split("/")[0]:
            return 2
    return 0


def rank_memory(rows: list[dict], paths: list[str], role: str = "", limit: int = 20) -> list[dict]:
    """The pure ranking part (no database access) of select_memory; `rows` newest first. Kept
    separate so that the CLI and the evaluation, which load memory from a FILE, rank it exactly as
    the worker does."""
    if not rows:
        return []
    want = _ROLE_CATEGORIES.get(role, set())
    scored = []
    for i, r in enumerate(rows):            # smaller i = newer
        ps = _path_score(r.get("file", ""), paths)
        scored.append((ps, 1 if r.get("source") == "feedback" else 0, 1 if r.get("category") in want else 0, -i, r))
    scored.sort(key=lambda t: t[:4], reverse=True)
    return [t[4] for t in scored[:limit]]
```

*Listing F.11: `app/memory.py`, ranking memory notes (learning layer 3).*

Each LLM call receives at most 20 notes. They are sorted by four keys in turn: how close the note's file is to the files in the batch, whether the note was taught by a human reviewer (preferred over notes the agent wrote itself), whether its category matters to the current role, and how recent it is. A note about an unrelated file is used only when there is room left.

## Appendix G: Installation and user guide

This guide shows how to run HermesQA in its three modes: the command line, the full GitHub App, and the web pages. Commands are for a Linux or macOS shell; on Windows the same steps work in PowerShell with `.venv\Scripts\python.exe` in place of `python`.

### G.1 Requirements

| Item | Version used | Needed for |
|---|---|---|
| Python | 3.12 (Docker images, CI) or 3.13 (local) | All modes |
| Docker | 29.8 | Static tools in the sandbox; the deployed stack |
| Git | any recent | Cloning reviewed repositories |
| Model access | an OpenAI-compatible endpoint (for example Gemini), an Anthropic key, or the local `claude-server` | LLM roles |
| GitHub account | | The GitHub App mode only |

### G.2 Common setup

```bash
git clone https://github.com/zuberg0811/HermesQA.git && cd HermesQA
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env                              # then edit the values below
docker build -t hermesqa-runner:latest runner/    # sandbox image with the five static tools
```

| Variable in `.env` | Meaning |
|---|---|
| `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` | Default OpenAI-compatible model |
| `LLM_PROFILE` | Optional: `claudecode` sends every role to the local `claude-server` |
| `GITHUB_APP_ID`, `GITHUB_WEBHOOK_SECRET`, `GITHUB_PRIVATE_KEY_PATH` | GitHub App credentials (GitHub App mode only) |
| `MAX_COMMENTS_PER_PR`, `MIN_CONFIDENCE`, `MIN_SEVERITY_TO_COMMENT`, `BLOCK_ON_CRITICAL` | Posting policy (defaults in Appendix C) |
| `DEMO_MAX_PER_HOUR`, `DEMO_TIMEOUT` | Limits of the "Check code" page |

### G.3 Mode 1: command line

Reviews the difference between two branches of any local repository and writes a Markdown report; nothing is posted.

```bash
python -m app.cli --repo ../my-project --base main --head feature-x --out report.md --json findings.json
python -m app.cli ... --skip-static          # without Docker: LLM roles and the outdated-code scan only
python -m app.cli ... --roles ""             # static tools and the outdated-code scan only, no model
```

### G.4 Mode 2: GitHub App

1. On GitHub, open Settings, Developer settings, GitHub Apps, New GitHub App.
2. Set the webhook URL to `https://<host>/webhook/github` and the webhook secret to the value of `GITHUB_WEBHOOK_SECRET`.
3. Grant the permissions: Pull requests read and write, Checks read and write, Contents read, Metadata read.
4. Subscribe to the events Pull request and Pull request review comment.
5. Generate a private key and save it as `secrets/github-app.pem`; put the app id in `.env`.
6. For local development, expose port 8000 with a tunnel (for example `ngrok http 8000`).
7. Start the stack and install the app on a repository:

```bash
docker compose up --build        # api (port 8000), worker, redis, postgres
```

8. Open or update a pull request: the review appears within one to three minutes, with inline comments and a check run.
9. Optional: copy `.hermesqa.yml.example` to `.hermesqa.yml` at the root of the reviewed repository to choose roles, ignored paths, conventions, the comment cap and whether a critical finding blocks merging.
10. To teach the bot, reply to a comment ("not a bug", "intended", "fixed", "agreed" or their Vietnamese equivalents) or react with thumbs up or thumbs down.

### G.5 Mode 3: web pages

The pages are served by the same API, both in the Docker stack and when it is started alone:

```bash
python -m uvicorn app.main:app --port 8000
```

- `http://localhost:8000/`: the "Check code" page, whose interface is in Vietnamese. Choose "Link GitHub", "Dán code" (paste code) or "Dán diff" (paste diff), enter the input and press "Kiểm tra code" (check code); progress and results appear below, and the report can be downloaded as Markdown. "Thử với ví dụ có sẵn" (try a built-in example) runs a sample case.
- `http://localhost:8000/dashboard`: scores per configuration and per agent, and the log of every run.

### G.6 Optional: Claude without an API key

`claude-server/` is a small Node server that exposes an OpenAI-compatible endpoint backed by a logged-in Claude Code account:

```bash
claude login
cd claude-server && npm install && npm start      # http://localhost:3100/v1
```

Set `LLM_PROFILE=claudecode` in `.env`; with Docker, start the server before `docker compose up`.

### G.7 Tests and evaluation

```bash
pytest -q                                          # unit and integration tests (sandbox tests need Docker)
python eval/make_dataset.py                        # sample repository and ground truth
python eval/run_eval.py --configs static,llm,both  # then: python eval/score.py
```

---

# Declaration of AI Use

**Student name / ID:** Phi Thanh Duong / 001557417 · **Module:** COMP1682 Final Year Project · **Assessment:** Final report and software product

**AI tools used:**

- Claude (Anthropic), model Claude Opus 5.5, through the Claude Code extension in Visual Studio Code, as a development and writing assistant;
- `claude-opus-5-5` and `gemini-3.1-flash-lite` (Google) as components of the product and as judges in the evaluation. This second use is the subject of the project and is described throughout the report.

**Dates of use:** 23/09/2026 – 29/11/2026

## E1 – How AI was used

All 56 commits in the repository carry a co-author line for the AI assistant, because the assistant wrote or edited code in every one of them under my direction.

| # | Part of the work | What the AI tool did | What I did |
|---|---|---|---|
| 1 | Project idea and scope | Discussed the design of a hybrid static-analysis and LLM reviewer and the study of Alibaba's Open Code Review | Conceived the whole idea of HermesQA: a GitHub App that combines static tools with SE, QA and DevOps roles, checks the model's claims in software and learns from reviewer feedback; defined the scope and the product |
| 2 | Source code, tests and CI (Chapter VI) | Wrote and modified the application code, the sandbox image, the tests and the GitHub Actions workflow; diagnosed failures such as the CI sandbox permission defect of 29 November | Designed the architecture and directed the build of the complete system, change by change; set up and ran the GitHub App, Docker stack and model access; tested each feature and reviewed every change before it was committed |
| 3 | Evaluation (Chapter VI, 4) | Built the injected-defect data sets and scoring scripts, ran the evaluations through Claude Code, read false positives and wrote the dated result reports | Decided which experiments to run, chose the data sets and configurations, and judged which results to keep and report |
| 4 | Literature and references (Chapter III, References) | Drafted the literature review; checked every reference against its DOI record, arXiv, the publisher or GitHub on 29 November 2026 and corrected the entries | Selected the topics and sources for the review and checked that each source supports what the report says about it |
| 5 | Design documents and figures (Chapter V) | Drew the pipeline, agent, UML and data flow diagrams; captured the screenshots of the web pages and of the pull request | Decided what each figure should show and checked it against the running system |
| 6 | Project proposal and plan | Drafted the project proposal, the work breakdown structure and `PROJECT_PLAN.md` | Set the objectives, the plan and the schedule, and approved the final proposal |
| 7 | This report | Generated the first draft from the repository's code, Git history and dated result documents; revised it section by section | Decided the structure and the content of every chapter, reviewed each section and corrected it where it did not match what was done |

## E2 – Verification

- Every number in the report cites a result directory under `eval/` or a dated document under `docs/`, so that it can be traced to a run rather than to text written by the assistant.
- References were checked against their DOI records and publisher pages. Two entries were corrected as a result: AACR-Bench is now cited by its authors (Zhang et al., 2026) rather than as "Alibaba", and pages and DOIs were added where they had been missing. The year of Sommerville's 10th edition, which Pearson lists differently by region, was taken from the Global Edition used (2016).
- Code written by the assistant was accepted only after the test suite passed; on 29 November both CI jobs passed on GitHub.
- I read each section of the report and confirmed that it describes what was done.

## E3 – Prompts

The conversations with the AI assistant are kept and can be provided on request. Commit messages and the dated documents in `docs/` record what each piece of work changed and how it was checked.

## E4 – Statement

I confirm that this declaration accurately describes my use of AI tools, and that I have reviewed and take responsibility for all submitted content, including the code and text that were generated with AI assistance.

Signature: ____________  Date: ____________
