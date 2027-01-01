# Handoff template (any session → the session whose work it is)

The researcher says something to you that is the work of another session. Write down what was said and hand it over, so that they do not have to say it again. A handoff is no task package: it is not uploaded and not registered.

1. Fill in the template below and save it in your own drafts folder as `handoff-<YYYYMMDD-HHMM>-<receiver>.md`. The entry, the router and the researcher's own session use `.solo-lab/packages/drafts/pmo/`.
2. Run the command. Add `--work-item <ID>` when it is about a work item.

   ```bash
   python3.12 -I .claude/solo-lab/bin/notify.py handoff <role or session name> --topic '<one sentence>' --file <the file>
   ```

3. The command prints what to tell the researcher, with a link to the session. Pass it on in their language and keep the link as it is. In the entry it also prints a message: send it to the session first, so that it begins.
4. For work that is in no project task write so under Settled, with where it stands and the documents there are. A skill the researcher named goes there too.

## Template

```markdown
# Handoff: <what it is about, in one sentence>

- From: <your session name>
- To: <the receiver's session name>
- Related: <work item IDs, documents and files; None if there are none>

## What the researcher said
<Their words, copied in the order they were said, not translated. Words of the advisor that they pass on: say so.>

## What it is for
<What the researcher wants of it, what they care about, and what they said they cannot judge, in their words, earlier ones too. None if they never said.>

## Settled
<What they decided here, one line each, with the reason they gave; for one that is recorded as a rule, its number. None if nothing is settled.>

## Open
<What still has to be asked or decided, one line each. None if nothing is open.>

## My understanding
<What you take it to mean, which earlier arrangement it changes and which work in hand has to stop. Mark every guess as a guess. The entry leaves open how it is done, on what, by which measure and from which threshold on.>
```

## Rules

- Copy the researcher's words. What you make of them goes under My understanding only.
- What they care about goes along with every handoff. The coordinator who has the task puts it into its goal, and asks for the direction when it goes against the success criteria.
- Record a rule before you hand the matter on (“Rules, and why they are there” in `CLAUDE.md`).
- Write under Settled only what the researcher said yes to. A proposal of yours that they did not answer is open.
- Keep it to what the receiver needs. Give the path or the link of long material instead of copying it.
