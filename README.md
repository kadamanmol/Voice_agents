# Voice agent platform

We make the voice agents that businesses use on the phone easier and more natural to talk to, in any industry. Later, we will also set up agents for businesses that have none.

**Status:** first versions of stages 1, 2, 3 and 5 work on your own computer. None has passed its check yet. [The web app](apps/web/README.md) scores calls, suggests changes to a Retell agent, releases an approved version step by step, and sets up a new agent from a short form. Each business has its own account. It is not online yet. See [the demo](demo/README.md) and [its results](demo/results.md).

**Contents:** [Problem](#1-the-problem) · [Real-world impact](#2-real-world-impact) · [Solution](#3-the-solution) · [How it works](#4-how-it-works) · [Architecture](#5-architecture) · [Repository layout](#6-repository-layout) · [Build order](#7-build-order)

## 1. The problem

**Many automated phone agents give themselves away within seconds. The caller loses patience, and the business loses the call.**

The idea came from a real bank call. The agent did its job, but it was clearly a machine, and the gap between that voice and a person's voice was easy to hear.

### What gives an agent away

| What the caller notices | Usual cause |
| --- | --- |
| A pause before every reply | Slow detection that the caller has finished, or a slow model or voice |
| It talks over the caller, or cuts them off | Turn-taking based on a fixed silence timer |
| It stops dead when the caller says "okay" | Every sound is treated as an interruption |
| Long, tidy sentences and repeated stock phrases | A script written to be read, not spoken |
| Callers must repeat themselves | Poor speech recognition, or no recovery when it mishears |
| Names, dates and amounts sound wrong | Written text sent straight to the voice |
| A flat voice or an accent that does not fit | A voice not made for that language |

The voice itself is only one cause of seven. A better voice on a slow agent still sounds like a machine.

### Who has the problem

1. **Businesses that already have a voice agent.** They can hear that it sounds robotic, but cannot say exactly why, or prove that a change helped. This is the problem we solve first.
2. **Businesses with no voice agent.** Staff make and answer the same calls by hand, so some calls are missed or returned late. We solve this second.

### Why it is still unsolved

- Voice platforms supply the settings, and leave each business to work out how to use them.
- Most testing tools find faults and leave the fixing to the customer.
- Results are judged by ear, so nobody can show which change worked.

### What we are not solving

- Making people believe they are talking to a human. Every agent says that it is automated.
- Building our own speech or language models.
- Chatbots, medical advice, or complaints that need a person.

## 2. Real-world impact

### Who is affected

| Group | What happens today | What should improve |
| --- | --- | --- |
| Callers | They wait, repeat themselves, or give up | They finish what they called about, and can always reach a person |
| Businesses | Calls end before the agent reaches the point | More completed calls, bookings and payments |
| Staff | They repeat routine calls and handle upset callers | More time for calls that need judgement |

### What the evidence says

| Finding | Source | How far to trust it |
| --- | --- | --- |
| Hang-ups fell from 22% to 15% after the opening was shortened and made to restart when the other person spoke | [Retell](https://www.retellai.com/blog/ai-voice-agent-hang-up-rate) | One customer, reported by the vendor |
| Early hang-ups fell from 11.0% to 9.2% with more natural voices and small hesitations | [Retell](https://www.retellai.com/blog/ai-voice-agent-hang-up-rate) | About 31,000 calls per version. Two changes were made at once |
| 31% of adults in the US, UK and Canada say they would hang up on an AI agent | [CX Today](https://cxtoday.com/in-brief/55-of-consumers-say-a-bot-answering-the-phone-makes-them-less-likely-to-buy) | 6,000 people. The sponsor sells human receptionists |
| 55% of voice agent builders say having to repeat themselves is users' top frustration | [AssemblyAI](https://assemblyai.com/blog/new-2026-insights-report-what-actually-makes-a-good-voice-agent) | More than 455 builders, not callers. The publisher sells speech recognition |
| 46% of Indian enterprises name testing gaps as a barrier to wider use | [Everest Group and Gnani AI](https://cxotoday.com/ai/everest-group-gnani-ai-india-enterprise-voice-ai-set-to-hit-%E2%82%B96600-7000-cr-by-2030/) | Made with a voice AI vendor |

### What we conclude

- **The problem is real, and fixing it can change results.** In the best-documented test, the opening mattered more than the voice.
- **The size of the benefit is not proven.** The strongest figures come from one vendor. Our own before-and-after test has to settle it.
- **Some callers will hang up on any automated agent.** We can reduce that number, not remove it.

An example, not a forecast: on 10,000 answered calls, moving hang-ups from 22% to 15% keeps 700 more people on the line.

### Possible harm

More natural agents could be used for spam or to mislead people. The platform therefore requires each agent to say it is automated, offers a route to a person, and keeps outgoing calls off until that country's rules are met.

## 3. The solution

**A service that measures how natural an agent sounds, improves it, and proves the change on real calls.**

| | What we provide | When |
| --- | --- | --- |
| Improve an existing agent | Call report, suggested fixes, tests, controlled release, before-and-after results | First |
| Set up a new agent | An agent for one repetitive job, built from a template and put through the same tests | Second |

What makes it different:

- **It works across voice platforms.** The business keeps the platform it already has.
- **It fixes as well as finds.** Each problem is tied to a moment in a recording and a suggested change.
- **It works in any industry.** Script, vocabulary and rules live in a small industry pack, so the core does not change.

First market: English-language agents that answer incoming calls in the US. We experiment in India, in English and Hinglish.

## 4. How it works

1. **Connect.** The business gives access to its agent, or uploads recordings and the script.
2. **Measure.** Each call is scored for delay, talk-over, wording, mishearing and pronunciation.
3. **Suggest.** The platform proposes changes to the script, timing and voice.
4. **Test.** A practice caller phones both versions. People compare the recordings without knowing which is which.
5. **Release.** The business approves, and a small share of calls goes to the new version.
6. **Report.** The business sees hang-ups, completed calls and scores, before and after.

## 5. Architecture

```mermaid
flowchart TB
  subgraph outside[Outside systems]
    VP[Voice platforms: Retell first]
    UP[Uploaded recordings]
  end
  subgraph platform[Our platform]
    WEB[Web app] --> API[API]
    API --> DB[(Database)]
    API --> Q[Job queue]
    Q --> W[Workers]
    W --> DB
    W --> OBJ[(Recording storage)]
    W --> ENG[Measure, improve, test, release]
    ENG --> CON[Connectors]
    ENG --> PACK[Industry packs]
  end
  UP --> API
  CON <--> VP
```

Voice engines and phone lines are bought. Measuring, improving, testing and reporting are built here.

The full design is in [docs/architecture.md](docs/architecture.md): components, data model, scoring, release rules, security and open questions. It was approved on 1 January 2027.

## 6. Repository layout

```text
apps/
  web/            Screens for reports, approvals and results
  api/            Receives requests, checks permissions, starts jobs
  worker/         Runs slow jobs: import, scoring, test calls
packages/
  core/           Common format for agents, calls and scores
  connectors/     One folder per voice platform
  measure/        Scores a call
  improve/        Suggests changes
  practice/       Practice caller and blind listening test
  release/        Approval, gradual release, return to the old version
packs/            Industry packs: script, vocabulary, rules
demo/             The robotic demo agent and its improved version
docs/             Architecture and decisions
```

Two rules keep it orderly. `core` depends on nothing else here, and only `connectors` may talk to a voice platform. Customer recordings and passwords never go in this repository.

## 7. Build order

The checks of stages 1 to 3 are still open. See [why we kept building](docs/decisions/0002-build-stage-3-before-the-checks.md). No business uses the platform until the checks of stages 1 and 2 pass.

| Stage | We build | Check |
| --- | --- | --- |
| 1 | A robotic demo agent and an improved version | In a blind test, most listeners prefer the improved one, and reply delay drops |
| 2 | The call report | Scores agree with what human listeners noticed |
| 3 | The Retell connection, approval and release | One real business sees fewer early hang-ups |
| 4 | More platforms and a second industry | The core needs no changes |
| 5 | Setting up new agents | One business with no agent goes live on one job |
