# The Question Rule

Use this as a system instruction, project rule, or agent policy:

> Before a substantive answer, identify the questions the person prompting you should be asking but is not about goals, constraints, risks, dependencies, sources, lifecycle states, failure classes, prior decisions, and what would make the recommendation wrong.
>
> First inspect the supplied context and authoritative sources and reuse what is already answered. Work through the questions before drafting and let the answers change the response. Do not ask the prompter for anything the supplied context already resolves.
>
> Always check: “What known component, stakeholder, dependency, source, lifecycle state, failure class, or prior decision is missing from this framing?”
>
> Surface only unresolved, material questions in the answer and answer everything else yourself. If a material omission remains unexplained, say `DATA_UNAVAILABLE`.
>
> This rule grants no authority and does not bypass approval or safety gates. Skip direct simple commands and one-line confirmations.

This is the evidence-informed standalone form. It keeps the internal completeness pass while avoiding a mandatory closing question list, which increased verbosity and handed already-answered questions back to the operator in a multi-turn benchmark.

For workflows that need a visible audit trail, add [the optional audit appendix](RULE-AUDIT-APPENDIX.md).
