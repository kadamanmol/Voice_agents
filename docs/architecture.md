# Detailed architecture

**Status:** approved on 1 January 2027. Stages 1, 2, 3 and 5 are built in a first version. Their checks are still open.

The platform improves existing voice agents first and sets up new ones second. Both use the same core.

## 1. What the design must do

1. Work with any industry and more than one voice platform.
2. Show the exact moment in a call where a problem happens.
3. Never change a live agent without a person's approval.
4. Return to the old version quickly when results get worse.
5. Keep each business's data separate, and delete recordings on time.

## 2. Components

| Component | Job | Does not do |
| --- | --- | --- |
| `apps/web` | Shows reports, suggestions, approvals and results | Hold business rules |
| `apps/api` | Checks who is asking, stores requests, starts jobs | Run slow work |
| `apps/worker` | Imports calls, scores them, runs test calls | Talk to users |
| `packages/core` | Defines agents, calls, scores and changes | Depend on other packages |
| `packages/connectors` | Translates each voice platform to the common format | Decide what to change |
| `packages/measure` | Turns a call into scores and marked moments | Change an agent |
| `packages/improve` | Turns scores into suggested changes | Publish a change |
| `packages/practice` | Makes practice calls and runs the blind listening test | Call real customers |
| `packages/setup` | Writes the script and settings of a new agent from a form and a pack | Publish an agent |
| `packages/release` | Handles approval, gradual release and return to the old version | Skip approval |
| `packs` | Holds script, vocabulary and rules for an industry | Contain code |

## 3. Improving one agent

```mermaid
sequenceDiagram
  actor B as Business
  participant P as Our platform
  participant V as Voice platform
  B->>P: Connect agent and set a goal
  P->>V: Read script, settings and recent calls
  P->>P: Score calls and mark problem moments
  P->>B: Show report and suggested changes
  P->>V: Create a new version, not live
  P->>V: Make practice calls to old and new versions
  P->>B: Show test results
  B->>P: Approve
  P->>V: Send a small share of calls to the new version
  P->>P: Compare results
  alt Results are better
    P->>V: Increase the share
  else Results are worse
    P->>V: Return all calls to the old version
  end
```

## 4. Common format and connectors

Each connector provides the same five actions: read an agent, list calls, fetch a recording, create a version, and set the share of calls. A connector also states which actions its platform supports. Where one is missing, the platform gives a report and the business makes the change.

| Platform | Order | Documented today |
| --- | --- | --- |
| Uploaded recordings | First | No live changes, report only |
| Retell | First live connection | [Separate audio for each speaker, word timings and delay by stage](https://docs.retellai.com/api-references/get-call); [voice and turn-taking settings](https://docs.retellai.com/api-references/get-agent.md) |
| Vapi | Later | [Stereo recording and delay per turn](https://docs.vapi.ai/api-reference/calls/update); [settings can be updated](https://docs.vapi.ai/api-reference/assistants/update) |
| ElevenLabs | Later | [Splits calls between versions by percentage](https://elevenlabs.io/docs/eleven-agents/operate/versioning.md) |
| Bolna | Later, for India | [Recording, transcript and time to first audio](https://www.bolna.ai/docs/api-reference/executions/get_execution.md) |

**Confirmed for Retell:** each phone number can [split its calls between agent versions by weight](https://docs.retellai.com/api-references/update-phone-number.md). A number set to the newest version would use a new version as soon as it is made, so we refuse to make one until the number has a fixed version.

## 5. Data model

```mermaid
erDiagram
  BUSINESS ||--o{ AGENT : owns
  BUSINESS ||--o{ USER : has
  AGENT ||--o{ VERSION : has
  VERSION ||--o{ CALL : handles
  CALL ||--o{ TURN : contains
  CALL ||--o{ FINDING : shows
  VERSION ||--o{ SUGGESTION : receives
  SUGGESTION }o--o{ FINDING : answers
  VERSION ||--o{ TEST_RUN : passes
  VERSION ||--o{ RELEASE : goes_live_by
  RELEASE }o--|| USER : approved_by
```

- Every record carries its business's ID, and every query filters on it.
- A version never changes after it is created. An edit makes a new version, so results always match one exact setup.
- A finding stores the call, the start and end time, the problem type and the evidence.

## 6. Scoring

Scores come from separate audio for each speaker wherever possible. With mixed audio, talk-over scores are marked as less certain.

| Measure | How it is worked out | Starting target |
| --- | --- | --- |
| Reply delay | Agent's first sound minus the end of the caller's speech | Middle value 1.2 seconds or less; slowest 1 in 20, 2.5 seconds or less |
| Caller cut off | Agent starts before the caller has finished | At most 1 in 50 turns |
| Stops for "okay" | Agent goes silent after a short acknowledgement | At most 1 in 20 times |
| Spoken-style wording | Sentence length, questions per turn, repeated stock phrases | Set in stage 2 |
| Caller repeats | Caller says the same thing again, or asks for a person | Set in stage 2 |
| Names, dates and amounts | Spoken audio compared with the expected value | Correct every time |
| Early hang-up | Caller ends the call in the first seconds | Lower than the old version |

The targets are starting suggestions, not published standards. A language model may judge wording, but only after its scores agree with human listeners.

There is no single "human score" at first. One number would hide which problem to fix.

## 7. Release rules

A version can go live only when all of these are true:

- It says it is automated, and never claims to be a person.
- It offers a route to a person.
- It is no worse than the old version on every target above.
- A named person at the business has approved it.

**How many calls we need.** Small improvements need many calls to prove. These are estimates for 95% confidence and 80% power:

| Change in hang-ups | Answered calls needed for each version |
| --- | --- |
| 22% to 15% | About 480 |
| 11.0% to 9.2% | About 4,400 |

A business with few calls therefore gets test results and listener preference, not a claim about hang-ups.

## 8. Security, privacy and calling rules

- **Notice.** The call notice must say that outside AI tools analyse the call. A US lawsuit is [testing this point](https://www.fisherphillips.com/en/insights/insights/ai-call-monitoring-lawsuits-are-heating-up).
- **Use of recordings.** Only to improve that business's own agent. Never to train shared models.
- **Deletion.** Recordings are deleted after 30 days by default, unless a law or contract needs longer.
- **Access.** Platform keys are encrypted, never shown again after entry, and limited to one business.
- **Record of actions.** Every approval, release and recording playback is logged.
- **Country rules.** Each country has its own settings for consent, hours and declarations. Outgoing calls stay off until they are complete.

A lawyer should review the notice and contract before the first US pilot.

## 9. When something fails

| Failure | What happens |
| --- | --- |
| Voice platform is unreachable | The job retries, then shows the business a clear error. Live calls are unaffected, because they do not pass through us |
| Scoring fails on a call | That call is skipped and counted in the report |
| New version performs worse | Calls return to the old version, and the business is told |
| Agent was edited outside our platform | The release stops, and we import the agent again |

## 10. Technology

| Part | Choice | Why |
| --- | --- | --- |
| API, workers and scoring | Python with FastAPI | Strong audio and speech libraries |
| Web app | TypeScript with Next.js | Common, easy to hire for |
| Database and job queue | PostgreSQL for both at first | One system to run. Add a separate queue only when needed |
| Recordings | S3-compatible storage | Cheap, with automatic deletion |
| Practice caller | LiveKit Agents | [Open source and handles phone calls](https://github.com/livekit/agents) |
| Login | A hosted service | Safer than building our own |

Start as one API and one worker, not many small services. The folders already keep the parts separate.

## 11. Decided on approval

| Question | Decision |
| --- | --- |
| First live voice platform | Retell |
| Demo scenario | Appointment booking |
| Demo languages | English and Hinglish |
| Technology | As in section 10 |
| Where US customer data is stored | In the US |
| How long recordings are kept | 30 days |

Later changes go in [decisions](decisions/README.md).
