# Focus sessions

When the entry and the router pass on every word of a deep discussion, each round goes “researcher → entry → router → the coordinator → back”, which is slow and loses details. So the researcher may open the session of a coordinator and tell it directly what to do, or talk things through with the coordinator that accepts the present step of a project task. It is the session of that coordinator itself, which the researcher opens in the sidebar.

Who accepts the present step: see `ledger.py next <project task ID>`. The project tasks that are not archived are listed by `ledger.py query tasks`; the two flows side by side are in `.solo-lab/org/phases.md`.

## Open, talk, close

| Step | What the router does | What the researcher does | What the focus session does |
| --- | --- | --- | --- |
| Open | Finds a line about it in its inbox, which `focus open` left | Opens the session and speaks | Runs `notify.py focus open --topic '...'`, with `--work-item <ID>` when it is about one. The command tells the router, and of a task session its coordinator as well; the session sends nothing itself. The reply of this turn already ends with the line on the state |
| Talk | By the rules does not assign this coordinator any work; leaves new information with `notify.py send` | Discusses it directly | Reads the ledger and the status block to catch up; may ask the researcher directly; may assign work to the task sessions of its team. Ends each reply to the researcher with the line on the state |
| Close | When its 【Notice #ID】 comes, notifies the sessions concerned by R6 and changes the status block. When it forgot to close, runs `notify.py focus close <session name>`. When the hook says that its mark is lifted and that messages in its inbox are unread, sends it a 【Notice】 to see to them | Makes sure that the decision text in the decision package is right | Writes what was settled as a decision package (channel: Started by the researcher, with the decision text written in full on the spot), uploads it itself, asks the scribe to register it and to confirm the step “Decide”, then tells the router with 【Notice #ID】. When it is done, or the researcher says “we are done” or the like, runs `notify.py focus close`, says in the reply that the mark is lifted, and goes on with the messages that waited in the inbox |

## Tell the researcher the state in each reply

While the mark is on, tasks that other sessions send this coordinator go only into its inbox and do not wake it. The researcher cannot see the mark: once they have the reply they go on in another session, and what should follow stops in the inbox of this coordinator. So a session with the mark ends each reply to something the researcher typed with one line on the state.

- The script makes the line, the session does not write it itself: before you reply, run `python3.12 -I .claude/solo-lab/bin/notify.py focus note` and put the line it prints at the very end of the reply, in the language of the researcher, with nothing left out. The hook reminds you in each turn in which the researcher types. A turn that another session woke has no such line.
- The line says four things. The session is now “in use by the researcher”. Tasks from other sessions go only into the inbox and do not wake it, and how many wait there now. It ends by itself after 30 idle minutes, with the time that would be from now, and it also ends when the researcher speaks in another session while this one is idle. To end it at once, say “we are done”. When no messages wait, the part in brackets is left out.

  ```text
  This session is in use by the researcher: tasks that other sessions send go only into its inbox and do not wake me (2 messages are waiting). This ends by itself once I have been idle for 30 minutes, which would be at 15:57; it also ends when you speak in another session while I am idle. To end it now, say “we are done”.
  ```

- The researcher says “we are done” or the like: run `notify.py focus close`. It prints what to tell the researcher (the mark is lifted, other sessions can wake this one again) and lists the messages that still wait in the inbox: go on with them in this turn. Replies after that have no line on the state any more.
- A session without the mark that runs `notify.py focus note` gets "… is not marked “in use by the researcher”; no reminder of the status goes into the reply." Do as it says.
- The researcher comes back to a session whose mark was lifted and goes on talking: the hook says "The mark “in use by the researcher” is lifted …" and has it run notify.py focus open again first; once it is open again, the replies end with the line as before.

## When the mark is lifted, and who wakes the session then

The mark means “the researcher is still in this session”. Besides the session running `notify.py focus close` itself, there are two cases in which it is lifted:

- The session has been idle for 30 minutes.
- The researcher speaks in another session while this one is idle: they are not here any more. While it is still busy with what the researcher asked for, it stays.

Who finds out: whenever any session of the pool begins a turn, the hook checks whether the marks of the other sessions are to be lifted. It need not wait for the next turn of the marked session. `pool.py show` clears those that were idle for 30 minutes as well.

When messages in its inbox are still unread as the mark is lifted, they wait until somebody wakes the session. So the hook puts it on the list of those to be woken, which `pool.py show` prints as "- To be woken: …":

- In the next turn of the router the hook has the router send it a 【Notice】 and ask it to see to the messages in its inbox.
- When the mark is lifted in a turn of the entry or of a coordinator (the researcher is speaking there), the hook has that session send the router a 【Notice】 in this turn and ask the router to wake it.
- The messages need not be sent again: in the turn in which it is woken, the hook adds all that is unread in its inbox to the context.

## Why the router has to know

- The router has to know that the researcher is using this coordinator, or it passes the words of the researcher on to it once more, and the same thing is changed in two places at a time. Once it has run `notify.py focus open`, `pool.py show` says "in use by the researcher"; the output of `route.py classify` marks it as well, and the router then leaves it what it needs to know and sends no other message.
- When the router gets the line, it leaves the session, with `notify.py send`, the new information it has about that team, so that it does not do again what others have done.
- The entry need not be told: it answers the researcher by the status blocks and `pool.py show`, and both have it.

## Hand something over to another session

The researcher tells you something that is the work of another line. `CLAUDE.md` lists which session does what.

1. Say whose it is. When they say to stay, or name a skill, do it here. The entry does it only when they say in plain words that it is to do it itself; a skill they name goes into the file.
2. Write what was said from the template `.claude/solo-lab/templates/handoff.md`: their words, what is settled, what is open.
3. Run the command below. It puts a line into the inbox of that session and one into the inbox of the router, and prints the link of the session. When no session has claimed that role it writes nothing and says so: tell the researcher that the session has to be opened first, and by which session.

   ```bash
   python3.12 -I .claude/solo-lab/bin/notify.py handoff <role or session name> --topic '<what it is about>' --file <the handoff file> [--work-item <ID>]
   ```

4. The entry sends that session the 【Notice】 the command prints, which has it begin, and the researcher stays with the entry. Any other session gives the researcher the link: they open that session and send one message, and nothing has to be said again. When they say that it should do it and that they will not go there, it also sends a 【Notice】 with the path of the file, which asks it to begin.

The session that takes it over reads the file before it answers. `notify.py focus list` keeps the handoffs of the last 7 days, so that the entry can say who has a thing in hand.

## Signing in a focus session

The researcher often signs in the session they are talking to, the thresholds of a formal experiment for example. Write that into a decision package as well, with `"channel": "researcher"`, `signs`, the project task in `source_task` and their words in `decided_text`, and say that they said it here. The scribe registers it and confirms “Decide”; the approval is on the project task then, and the step can be confirmed.

## Exceptions

- Something of another line comes up in the talk. When the researcher wants to talk it over or have it made, hand it over, as in the section above. When you need it from that team for your own work, it is a cross-team request: write the package, upload it and give it to the router.
- The researcher talks with two coordinators at the same time: that is fine as long as they are of different teams.
- The researcher closes the window right after talking and did not have the coordinator write a decision package: at the next start of its session the entry first asks the researcher what was settled, and hands their words to the router, which asks that coordinator to write the decision package afterwards (channel: Started by the researcher).
- The coordinator of a focus session needs something decided and the researcher does not settle it on the spot: write it as a decision package whose channel is Decision queue, upload it and have it registered, and give it to the router with 【Decision needed #ID】; it goes into the decision queue.
