# Benchmark: does a playbook help a model?

`python3 bench/run.py --model haiku --repeats 2` asks one model the same 10 engineering questions under five
conditions and scores each answer against a rubric (the share of expected points it mentions). The model runs with no
tools, no hooks and no user instructions, so only the prompt differs. See the top of `run.py` for the conditions.
Rubrics in `tasks.json` were written from general engineering knowledge before any playbook was generated.

## Result (Claude Haiku, 2 repeats, public engine, 2026-12-01)

| Condition | Mean rubric coverage | vs. no playbook |
| :--- | :---: | :--- |
| none (task only) | 0.78 | baseline |
| brief (what the prompt hook injects) | 0.78 | +0.00; better on 5 tasks, worse on 3 |
| explicit (`--detail explicit`) | 0.73 | -0.04 |
| oracle (hand-picked best skill, brief playbook) | 0.78 | +0.01 |
| fulltext (hand-picked best skill, raw text) | 0.80 | +0.03 |

Raw answers: `results/haiku-2026-12-01.json`.

## What this says, honestly

- **No measurable benefit on this set.** Differences of a few hundredths are inside the noise of 10 tasks x 2 runs.
  The claim "a small model does better with `plan`" is **not supported** by this benchmark.
- **The model already knows these topics.** Haiku scores 0.78 with no help. Common engineering questions leave little
  room; skills should matter more for tool-specific, version-specific or house-style tasks. This set does not test that.
- **Retrieval is a weak link for long natural-language prompts.** For several tasks the public engine picked an
  unrelated skill (for example a Twilio skill for a Stripe question), yet short keyword queries find the right one
  (`search "stripe webhook"`). Fixing stopwords and punctuation in queries helped, but did not close the gap.
- **Perfect retrieval did not help either (oracle, fulltext).** So retrieval alone does not explain the flat result.
- **The brief playbook is often a pointer, not content.** Skills without a step list yield only an outline of headings,
  which a model cannot act on unless it reads the referenced lines.
- Rubrics are keyword-based: they measure coverage of expected points, not correctness.

## When the answer needs skill-specific knowledge (`bench/tasks_skill.json`)

Four questions whose good answer depends on points one named skill makes (verification before completion, Stripe
Checkout rules, key hygiene). The rubric items are that skill's claims, so this tests whether the skill's knowledge
reaches the model, not general ability. Haiku, 4 repeats, hand-picked skill (retrieval is not involved):

| Condition | Mean rubric coverage |
| :--- | :---: |
| none (task only) | 0.34 |
| playbook extracted by `plan` (brief) | 0.59 |
| the skill's own text (first 6,000 characters) | 0.75 |

- **The knowledge does transfer**: giving the model the skill lifts the score a lot (0.34 to 0.75), on all four tasks.
  This is the first evidence that the idea works. Caveat: the rubric comes from the skill's own wording, so a gain
  here is partly by construction; it shows the mechanism, not real-world value.
- **The extracted playbook keeps about 60% of that gain** (0.25 of 0.41). Where a skill has no step list, the playbook
  is only a pointer, and a model without tools cannot follow pointers.
- A later extraction change (sub-headings under a Rules section become key points; they are no longer mistaken for
  AVOID/VERIFY sections) made the playbook cleaner but did not move the score (0.60 before, 0.59 after, n=16 per cell).
  The Stripe task stayed at 0.29: its decisive points sit in the details of rules 1, 4 and 5, and a 320-token playbook
  lists only the first three rule titles.
- **With tool access the pointers pay off.** Same four tasks, same playbook, but the model may run
  `playbook-relay show ... --lines A:B` (and nothing else): 0.68, against 0.59 without the tool and 0.75 with the whole
  skill text. The Stripe task went from 0.29 to 0.75. The run does not record tool calls, so which answers actually
  read a section is not verified; it was run as `--runner` with `Bash(playbook-relay show:*)` as the only allowed
  command (`results/haiku-skill-agentic-2026-12-01.json`).

## Retrieval and confidence (`python3 bench/retrieval.py`, no model calls)

25 on-topic prompts (the 10 above plus 15 more, English and Vietnamese) and 3 off-topic ones, with a human-written
pattern of which skills fit. "Precision" is the share of injected playbooks that fit the task.

| Engine | Top-1 fits | Hook at medium or high: precision, fitting skills kept | Hook at high only |
| :--- | :---: | :---: | :---: |
| Public | 9/25 | 0.41, 9/9 | 0.60, 6/9 |
| With a private ranking overlay | 16/25 | 0.59, 10/16 | 0.86, 6/16 |

The public numbers moved by one case after a stopword fix (10/25 became 9/25): with 25 cases, treat differences of that size as noise.

- Off-topic prompts (pizza, poem, trivia) were never injected.
- Raw score is a poor confidence signal: several fitting skills scored "low" and several wrong ones scored "high".
  That is why the hook now injects only at `high` by default. It still misses many fitting skills; it trades coverage
  for precision. `PLAYBOOK_RELAY_HOOK_MIN=medium` reverses the trade.
- A cheap lexical check (are the query's distinctive words in the chosen skill?) did not separate right from wrong on
  these 25 cases, so no rule was added; fitting one to 25 examples would only overfit. Better query understanding
  (embeddings, or letting the AI write a keyword query for `plan`) is the next real step.
- Short keyword queries work much better than whole sentences. With hand-written keywords for the same cases
  (`python3 bench/retrieval.py --keywords`):

  | Engine | Top-1 fits | Hook at medium or high | Hook at high only |
  | :--- | :---: | :---: | :---: |
  | Public | 20/25 (was 9) | precision 0.83, 19/20 kept | 0.93, 13/20 |
  | With a private ranking overlay | 21/25 (was 16) | 0.89, 16/21 | 1.00, 10/21 |

  The keywords were written by hand by someone who knew the target domains, so a real AI will do somewhat worse.
  Letting the engine distil the sentence itself (keep only words that occur in skill names or are rare) was tried:
  9/25 became 10 to 13 depending on thresholds, and protecting rare words made it worse. That spread is tuning noise on
  25 cases, so it was not adopted.
  The direction is clear. The MCP `plan` tool, the CLI help and the installed instructions therefore ask the AI to
  pass 3-6 topic keywords, not the user's sentence. The prompt hook cannot do this: it only sees the raw prompt.

## Next experiments that would be informative

1. Skill-specific tasks written without reading the skill first (the set above was written from the skills' text).
2. A weaker model, and a stronger one, to see where the effect appears.
3. Record the tool calls in agentic runs, and repeat them with more tasks.
4. More tasks and repeats, then a paired significance test.
