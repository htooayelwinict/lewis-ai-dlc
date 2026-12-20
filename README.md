# Lewis AI-DLC v1.2

An AI-assisted software development lifecycle for getting a working feature into a verified build quickly. It covers new products, ports and changes to existing systems.

**The repair rule is simple.** Two failed fixes to the same behavior end the patch cycle. A handoff never resets the count.

[Agent template](WORKFLOW.md) · [Engineering practices](PRACTICES.md) · [Worked examples](EXAMPLES.md)

## Start in one minute

1. Copy [WORKFLOW.md](WORKFLOW.md) into the agent's task context. Fill in the five fields in the brief.
2. Pick the path below. Start with one user action and a result you can observe.
3. Run the flow, keep its evidence and get independent review. Carry the same task record across sessions.

| If you're working on | Start here | Prove it with |
| --- | --- | --- |
| A new product or port | Connect one useful flow through the real components. | Run the flow, check the result, then add regression coverage. For a port, compare with the original. |
| An existing product | Capture the baseline and what must stay unchanged. Reproduce defects before fixing them. | Compare the before and after behavior on the same input and check for regressions. |

## When a fix fails

| What happened | What happens next |
| --- | --- |
| The first fix failed | Write down which assumption failed. A second fix requires new evidence. |
| The second fix failed, two fixes undo each other, or a review finding recurs | Stop patching. Alert the owner and get an independent diagnosis. |
| The evidence shows that the design is at fault | Replace the faulty design once within scope and run all affected checks together. |
| The replacement fails or there is no justified way forward | Escalate the affected issue with its evidence. Continue independent work. |

The limit applies to failed fixes. Running a diagnostic check or verifying a change does not count as a fix. This is a written protocol. The repository does not install a runtime that enforces the limit.

## What counts as done

The integrated revision passes the real user flow and the required checks. The reviewer has checked the change and the team has resolved the findings. Report deployment separately. Release only with authorization and verify the result afterward.

## Design influences

The two-fix limit is a design choice for this workflow. Measure its effect on your own delivery time and regressions.

- For adjusting effort to the task and capturing expected behavior, see [AWS AI-DLC profiles](https://github.com/awslabs/aidlc-workflows/blob/main/docs/guide/workflow-profiles.md), [GitHub Spec Kit](https://github.com/github/spec-kit) and [Kiro Bugfix Specs](https://kiro.dev/docs/specs/bugfix-specs/).
- For stopping unproductive work, see [AWS build and test](https://github.com/awslabs/aidlc-workflows/blob/main/docs/reference/04-stages/construction.md), [OpenAI's repair loop guide](https://developers.openai.com/cookbook/examples/codex/build_iterative_repair_loops_with_codex) and [Claude Code best practices](https://code.claude.com/docs/en/best-practices).
- For real application checks, see [Anthropic's long-running agents](https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents) and [OpenAI's harness engineering](https://openai.com/index/harness-engineering/).
- For delivery feedback, see [DORA on small batches](https://dora.dev/capabilities/working-in-small-batches/), [test automation](https://dora.dev/capabilities/test-automation/) and [GitHub branch protection](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches).
