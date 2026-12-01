# Domain Docs

How the engineering skills should consume the Alfie domain documentation from the Home Repo.

## Before exploring, read these

- **`GLOSSARY-MAP.md`** at this repo's root: it points at one `GLOSSARY.md` per context. Read each one relevant to the topic.
- **`<repo>/docs/adr/`**: the ADRs of the repo you're about to work in.
- **`docs/adr/`** at this repo's root: decisions that span more than one repo.

If any of these files don't exist, **proceed silently**. Don't flag their absence; don't suggest creating them upfront. The `/domain-modeling` skill (reached via `/grill-with-docs` and `/improve-codebase-architecture`) creates them lazily when terms or decisions actually get resolved.

## File structure

This repo is multi-context. Each context is a child repo:

```
/
├── GLOSSARY-MAP.md
├── GLOSSARY.md                        ← terms no single context owns (created lazily)
├── docs/adr/                          ← decisions spanning repos (created lazily)
├── Alfie-iOS/
│   ├── GLOSSARY.md
│   └── docs/adr/
├── Alfie-Android/
│   ├── GLOSSARY.md
│   └── docs/adr/
├── Alfie-Web/
│   ├── GLOSSARY.md
│   └── docs/adr/
├── Alfie-BFF/
│   ├── GLOSSARY.md
│   └── docs/adr/
└── Alfie-Mobile-Design-Tokens/
    └── docs/adr/                      ← no glossary yet
```

A change to a context's glossary or ADRs is a change to that child repo: branch and PR there.

## Use the glossary's vocabulary

When your output names a domain concept (in an issue title, a refactor proposal, a hypothesis, a test name), use the term as defined in the owning context's `GLOSSARY.md`. Don't drift to synonyms the glossary explicitly avoids.

If the concept you need isn't in any glossary yet, that's a signal: either you're inventing language the project doesn't use (reconsider) or there's a real gap (note it for `/domain-modeling`).

## Flag ADR conflicts

If your output contradicts an existing ADR, surface it explicitly rather than silently overriding:

> _Contradicts Alfie-iOS ADR-0002 (resolve barcodes through the BFF), but worth reopening because…_
