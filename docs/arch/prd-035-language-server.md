---
name: "prd-035-language-server"
description: "A language server that gives editors and coding agents the diagnostics of lorecraft check on governed documents and skills as they are edited, then the fixes rules carry as code actions, without a run of the whole check per change."
type: "prd"
status: "draft"
---

# Language Server

## Problem

A writer or a coding agent editing a governed document or skill learns what is wrong with it only by saving and
running `lorecraft check`, which judges the whole workspace from the disk. The feedback arrives after the edit,
not during it. An agent pays for a full check after each repair, and it cannot tell whether a result describes the
text it just wrote. Lorecraft already has a single model for this kind of mode, a workspace analysed one revision at a time
([adr-001](adr-001-snapshot-model.md)). [prd-014](prd-014-resilient-model-loading.md) also stated how such a mode
treats a spec that fails to load, and left the mode itself for later. This PRD states that mode as a product.

## Goals

- An editor or a coding agent that speaks the Language Server Protocol gets the diagnostics of the governed
  document or skill it edits, updated as it edits, with no command run.
- The server's diagnostics for a revision are those `lorecraft check` reports on a disk that holds the same text.
- An agent can tell which version of a document it edited a set of diagnostics judges.
- Once diagnostics ship, a rule that carries a fix offers it as a code action.
- An edit is answered fast enough to keep up with typing, and a restarted server is ready without a long wait.

## Non-Goals

- Linting general source files. The server governs only what the lint engine governs: documents under a corpus,
  specs, skills and their resources. Anything else is someone else's tool.
- Completion, hover, go-to-definition, formatting and other language features. Diagnostics are what writers and agents lack
  today. The other features can follow once those are established.
- Rules of its own. A judgement only the server made would make it disagree with the check (FR-003).
- Defining what a fix is. How a rule carries a fix and marks whether it is safe unattended belongs to the
  design of diagnostics, which [adr-010](adr-010-diagnostics.md) defers. This PRD only says how the server offers one.
- More than one client on one workspace. The problem is one writer or one agent at a time. Two clients sharing a
  server can be specified when someone needs it.
- Deciding the process, the transport, the protocol library and how results are kept between revisions. Those are
  decisions about how the server is built, and they belong to the decision record that answers this PRD.

## User Stories

### US-1: See diagnostics while editing (P1)

As a writer editing a governed document, I want its diagnostics to appear and clear as I type, so that I fix a
mistake while I am still looking at it.

**Independent test:** Open a governed document that lacks a required section in a client connected to the server,
then add the section without saving.

```gherkin
Scenario: A missing section is reported on open
  Given a governed document that lacks a section its spec requires
  When the writer opens it in a connected editor
  Then the editor shows the same missing-section diagnostic that lorecraft check reports for it
```

```gherkin
Scenario: A fix clears the diagnostic before saving
  Given an open document showing a missing-section diagnostic
  When the writer types the section into the unsaved buffer
  Then the diagnostic disappears without the file being saved
```

### US-2: Diagnostics an agent can trust (P1)

As a coding agent repairing a document, I want each set of diagnostics tied to the version of my edit it judges,
so that I never act on a result for text I have since replaced.

**Independent test:** From a client with no editor, send three edits to one document in quick succession, change
nothing else in the workspace, and read the diagnostics published for it.

```gherkin
Scenario: Superseded edits are not reported
  Given an agent connected to the server with no editor
  When it sends three edits to a document faster than they can be judged
  Then the last diagnostics published for the document judge the third edit
  And they name the version of the text they judge
```

### US-3: Changes made outside the editor (P1)

As a writer who switches branches or edits a spec in another tool, I want the diagnostics of my open documents to
follow the disk, so that they describe the workspace as it now is.

**Independent test:** With a governed document open, change its spec on disk from another process.

```gherkin
Scenario: A spec changed on disk
  Given an open document that satisfies its spec
  When another process changes the spec on disk to require a new section
  Then the document shows a missing-section diagnostic without being edited
```

```gherkin
Scenario: A spec broken while it is being written
  Given an open document governed by a namespace spec
  When the namespace spec is saved with an error
  Then the writer is told that the spec failed to load
  And the document's diagnostics are labelled as not judged against the spec as saved
```

The second scenario holds under either policy FR-008 leaves open: a partial result, or a result against the last
version of the spec that loaded. Which label the writer sees depends on that decision, and where the load failure
reaches the writer depends on FR-019.

### US-4: Apply a rule's fix (P2)

As a writer or an agent, I want a diagnostic whose rule carries a fix to offer that fix as a code action, so that I
apply it without retyping what the rule already knows.

**Independent test:** Open a document with a diagnostic whose rule carries a fix, and apply the action offered.

```gherkin
Scenario: A fix is offered and applied
  Given an open document with a diagnostic whose rule carries a fix
  When the writer asks for code actions at the diagnostic
  Then the fix is offered under the diagnostic's code
  And applying it clears the diagnostic
```

```gherkin
Scenario: A fix that is not safe unattended
  Given a diagnostic whose fix is marked unsafe to apply unattended
  When an agent asks for code actions at it
  Then the action offered is marked as needing review
```

## Requirements

- **FR-001:** WHEN a client opens or edits a document, THE SYSTEM SHALL judge the document's unsaved text in place
  of its content on disk, until the client closes it.
- **FR-002:** WHEN the text of an open document or a file on disk under the workspace changes, THE SYSTEM SHALL
  publish for the changed document, if it is open, a set naming its latest version, even when that set is empty or
  equal to the one published before it, and for every other open document whose set changes, the new set naming
  that document's version.
- **FR-003:** THE SYSTEM SHALL report for each open document the diagnostics `lorecraft check`, at the levels of
  FR-015, reports for it on a disk whose files hold the revision's text, with the same code, severity, message,
  location, secondary locations, notes and help, except for a document that a spec which failed to load governs,
  which FR-008 covers, and the diagnostic FR-021 adds.
- **FR-004:** THE SYSTEM SHALL publish diagnostics only for documents, specs, skills and skill resources that
  `lorecraft check` would judge, and an empty set for any other file a client opens.
- **FR-005:** WHEN a document's last diagnostic is resolved, THE SYSTEM SHALL publish an empty set for it, unless
  FR-021 applies to it.
- **FR-006:** THE SYSTEM SHALL tie each published set of diagnostics to the version of the document text it judges.
- **FR-007:** WHEN a newer version of a document arrives before an older one is judged, THE SYSTEM SHALL publish no
  diagnostics for the older version.
- **FR-008:** WHERE a spec governing a document failed to load, THE SYSTEM SHALL check the document against the
  governing specs that loaded, label the result partial and name each spec that failed as
  [prd-014](prd-014-resilient-model-loading.md) FR-012 requires, in the way FR-021 states, and report the load
  failure as FR-019 states
  [NEEDS CLARIFICATION: is this the policy, or does the server keep checking against the last version of the spec
  that loaded, labelled as prd-014 FR-013 requires?].
- **FR-009:** IF the workspace root cannot be found, or the documentation root or the spec directory cannot be
  listed, THEN THE SYSTEM SHALL report the reason to the client, show it on every open document as FR-021 states,
  and keep serving, then publish diagnostics once the cause is fixed.
- **FR-010:** WHERE a diagnostic's rule carries a fix, THE SYSTEM SHALL offer the fix as a code action at the
  diagnostic, naming the diagnostic's code [NEEDS CLARIFICATION: owner decision, does this release give at least
  one rule a fix, so that a code action can be offered at all?].
- **FR-011:** WHERE a fix is marked unsafe to apply unattended, THE SYSTEM SHALL offer it so that a client can tell
  it apart from a fix that is safe to apply unattended.
- **FR-012:** WHEN any document is edited, a spec included, THE SYSTEM SHALL publish the edited document's
  diagnostics within the time NFR-001 sets, both in a workspace holding the number of other documents NFR-001 sets and in one holding ten times as many [NEEDS CLARIFICATION: required in this release, or a follow-up?].
- **FR-013:** WHEN an edit changes a document's prose and leaves its frontmatter, headings and links equal, THE
  SYSTEM SHALL, within the time NFR-001 sets, have published the diagnostics of every open document the revision
  affects, or have none left to republish, both when the number of documents NFR-001 sets link to the edited
  document and when ten times as many do, with the same documents open [NEEDS CLARIFICATION: required in this release, or
  a follow-up?].
- **FR-014:** WHEN the server starts on a workspace unchanged since an earlier server process last served it, THE
  SYSTEM SHALL be ready, publishing the first diagnostics for a document already open in the client, within a
  warm-start time shorter than the time NFR-002 sets, on a workspace of the size NFR-002 sets [NEEDS
  CLARIFICATION: required in this release, or a follow-up? If required, what warm-start time?].
- **FR-015:** THE SYSTEM SHALL apply each rule's default level until a configuration file for levels exists, and
  then the levels it sets [NEEDS CLARIFICATION: may a client also pass levels when it starts the server, with the
  meaning of the `-A`, `-W` and `-D` flags?].
- **FR-016:** WHEN a client closes a document, THE SYSTEM SHALL publish an empty set for it, and nothing more for it
  until it is opened again [NEEDS CLARIFICATION: or does the server publish the
  diagnostics of every governed document in the workspace, open or not?].
- **FR-017:** IF a code action is chosen after the text it was offered for has changed, THEN THE SYSTEM SHALL leave
  the document unchanged.
- **FR-018:** THE SYSTEM SHALL show a diagnostic located at a line over that whole line, and a diagnostic located at
  the whole subject over the document's first line [NEEDS CLARIFICATION: is that what a client should see?].
- **FR-019:** WHEN a spec fails to load, THE SYSTEM SHALL report the failure to the client once, as a message giving
  the spec's path and the code and message `lorecraft check` reports for that failure, whether or not the spec is
  open, and report it again only after the spec has loaded in between [NEEDS CLARIFICATION: or, for a spec that is
  not open, only through the diagnostic FR-021 adds to the open documents it governs; or as diagnostics on the spec's
  file even when it is not open, an exception to FR-016; or, owner decision, for a spec that is open, as diagnostics
  on the spec and no message? FR-020 follows whichever is chosen].
- **FR-020:** WHEN a spec whose load failure FR-019 reported loads again, THE SYSTEM SHALL tell the client it has
  recovered, giving the same spec path as the report of the failure.
- **FR-021:** WHILE a spec governing an open document fails to load, or a cause FR-009 names persists, THE SYSTEM
  SHALL include in every set it publishes for that document, a document opened after the failure included, one
  diagnostic per failed spec or cause, on the document's first line as FR-018 places a whole-subject location,
  naming the spec or the cause in text, with the load-failure code [prd-014](prd-014-resilient-model-loading.md)
  FR-007 assigns to that failure and a severity of its own, so that such a set is never empty; while a cause FR-009
  names persists, this holds for every open file and overrides FR-004. This repeats a load failure on each open
  document it affects, an exception for the server to prd-014 FR-006, which reports each load failure once, at its
  origin [NEEDS CLARIFICATION: owner decision, does the server take this exception to prd-014 FR-006, or keep FR-006
  intact, so that this diagnostic carries no load-failure code and NFR-005 has to name the code it carries? Is this
  what a client sees? Which code does a cause FR-009 names carry, since a check run stops on it with an error and
  gives it no code? One diagnostic per failed spec or cause, or one naming them all? Which severity: at error, an
  agent that stops only on a document with no errors keeps repairing a document it cannot fix; at a lower one, a
  writer may miss that the document was not fully judged?].
- **NFR-001:** THE SYSTEM SHALL publish the diagnostics for an edit to one document within a time to be set, in a
  workspace holding a number of other documents to be set [NEEDS CLARIFICATION: what latency, on a workspace of
  what size?].
- **NFR-002:** THE SYSTEM SHALL be ready on a restart, publishing the first diagnostics for a document already open
  in the client, within a time to be set, on a workspace of a size to be set that also bounds FR-014 [NEEDS
  CLARIFICATION: what time, and on a workspace of what size?].
- **NFR-003:** THE SYSTEM SHALL publish identical diagnostics for the same revision, whatever the order of the
  edits that produced it.
- **NFR-004:** THE SYSTEM SHALL serve a client that has no editor, so that an agent can use it unattended.
- **NFR-005:** THE SYSTEM SHALL carry each diagnostic's severity and code as values of their own, beside a message
  unchanged from the check's, so that a client can convey severity without relying on colour.

## Edge Cases

- **A document is deleted on disk while it is open.** Its unsaved text is still judged until the client closes
  it, and then its diagnostics are cleared (FR-001, FR-016).
- **A client opens a file outside every corpus.** It gets an empty set, never an error (FR-004).
- **The server stops or crashes.** A client that starts it again gets the diagnostics of the current revision.
  Nothing from the stopped process is shown as current.
- **A spec changes on disk while an agent waits on a document.** A new set for the same version of the document
  replaces the earlier one. The version tells an agent which of its edits a set judges, not that the workspace
  around it changed (US-2, US-3).

## Key Entities

- **Revision:** The workspace's disk content with every open document's unsaved text in place of its file, and
  the diagnostics judged from it ([adr-001](adr-001-snapshot-model.md)).
- **Document version:** The client's count for one open document's text. A set of diagnostics names the version
  it judges.
- **Code action:** A fix a rule carries, offered at its diagnostic, with whether it is safe to apply unattended
  ([adr-010](adr-010-diagnostics.md)).
- **Affected document:** An open document whose set of diagnostics a revision changes. Only these get a new set,
  besides the document whose text changed (FR-002, FR-013).
- **Partial result:** As [prd-014](prd-014-resilient-model-loading.md) defines it.

## Success Criteria

- **SC-001:** On every governed document of this repository opened in a client, with no spec failing to load, the
  diagnostics shown equal those `lorecraft check` reports for the same content.
- **SC-002:** A writer fixes a reported violation and sees it cleared without saving or running a command.
- **SC-003:** An agent that sends a burst of edits never receives diagnostics for a version older than one it has
  already received diagnostics for.
- **SC-004:** A spec changed on disk updates the diagnostics of every open document it governs without any of them
  being edited.
- **SC-005:** Every code action offered, once applied, clears the diagnostic it was offered at.
- **SC-006:** An edit and a restart each meet the times NFR-001 and NFR-002 set.
- **SC-007:** An open document is never shown with an empty set while a spec that governs it fails to load, or
  while a cause FR-009 names persists.

## Assumptions

- Clients speak the Language Server Protocol. The server speaks to editors and agents through it alone.
- A check run and the server read the same rules and the same specs, so the only differences between them are the
  ones these requirements state: FR-008 judges a document under a failed spec differently, FR-009 keeps serving where
  a check run stops, FR-015 takes no command-line levels, FR-016 publishes only for open documents, FR-018 shows a
  location in its own way, and FR-021 adds a diagnostic the check does not report, repeating a load failure on each
  open document it affects as an exception to prd-014 FR-006.

## Open Questions

- **FR-008:** Does the server check against the specs that loaded and label the result partial (proposed), or keep
  checking against the last version of a spec that loaded?
- **FR-010:** **Owner decision:** does this release give at least one rule a fix? Fixes are deferred in
  [adr-010](adr-010-diagnostics.md), so without one US-4 ships with nothing to offer.
- **FR-012, FR-013, FR-014:** **Owner decision:** is incremental computation required in this release, or a
  follow-up to a server that judges each revision whole? The issue's terms map to these bounds. Advancing from
  one revision to the next, and carrying over the results a change left valid, are what FR-012 observes. Early
  cutoff is what FR-013 observes. Persisted results are what FR-014 observes. How each is met is left to the
  decision record. **Proposal, not accepted:** FR-012 and FR-013 are required, because without them an edit costs
  a whole check and NFR-001 is unlikely to hold on a large workspace. FR-014 may come later. All three mechanisms
  are deferred in [adr-005](adr-005-incremental.md), so requiring any of them takes that deferral up.
- **FR-015:** **Proposal:** default levels only until the configuration file exists. Should a client also be able to
  pass levels at startup?
- **FR-016:** **Proposal:** open documents only. Should every governed document get diagnostics?
- **FR-018:** **Proposal:** a line location covers the whole line, and a whole-subject location covers the first
  line. Ranged locations are deferred in [adr-010](adr-010-diagnostics.md).
- **FR-019:** **Proposal:** a load failure reaches the client once, as a message giving the spec's path and the
  code and message `lorecraft check` reports for it, and FR-020 reports its recovery with the same path. The
  alternatives, for a spec that is not open, are the FR-021 diagnostic on the open documents it governs alone, or
  diagnostics on the spec's file even when it is not open, which makes an exception to FR-016. **Owner decision:**
  for a spec that is open, should the failure show as diagnostics on the spec, with no message, so that typing
  through an invalid state does not raise a stream of messages? FR-020 follows whichever option is chosen.
- **FR-021:** **Proposal:** an open document whose result is partial, or that a cause of FR-009 affects, never gets
  an empty set. It carries one diagnostic per failed spec or cause, on its first line, naming the spec or the cause
  in text, with the load-failure code prd-014 FR-007 assigns, for as long as the failure lasts, so neither a writer
  nor an agent reads the document as clean. Open: the code for a cause of FR-009, which a check run reports with no
  code; whether one diagnostic per failure or one naming all; and the severity, where error keeps an agent repairing
  what it cannot fix and a lower one lets a writer miss that the document was not fully judged.
  **Owner decision:** FR-021 as written repeats a load failure, under its load-failure code, on every open
  document it affects, which narrows [prd-014](prd-014-resilient-model-loading.md) FR-006 (each load failure
  reported once, at its origin) for the server. The alternative keeps FR-006 intact: the FR-021 diagnostic carries
  no load-failure code, and NFR-005 then has to name the code it does carry, which reopens the code question for
  failed specs as well as for the causes of FR-009. Neither is chosen here.
- **NFR-001:** What latency for an edit, and on a workspace of what size? The size is the N that FR-012 and FR-013
  compare with 10N. A measurement against this repository is a candidate baseline.
- **NFR-002:** What restart time, and on a workspace of what size? The size bounds FR-014 too. The two times
  differ: NFR-002's is the time to judge the workspace whole on any restart, and FR-014's warm-start time is
  shorter, for a workspace unchanged since an earlier process served it. If FR-014 waits, only NFR-002's time
  applies.

## References

- [prd-008](prd-008-structured-checks.md) - Foundation: The diagnostics, codes and levels the server reports as
  the check does
- [prd-014](prd-014-resilient-model-loading.md) - Foundation: The LSP-style mode's partial results under a spec that
  failed to load
- [adr-001](adr-001-snapshot-model.md) - Foundation: Revisions of the workspace, including unsaved text as an input
- [adr-005](adr-005-incremental.md) - Foundation: Carry-over, early cutoff and persisted results, all deferred
  there
- [adr-010](adr-010-diagnostics.md) - Foundation: What a diagnostic holds, and fixes and ranged locations, deferred
  there
- [adr-031](adr-031-cli-level-flags.md) - Foundation: The level flags a check run takes
