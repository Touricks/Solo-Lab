# Why task packages are the way they are

The kinds of packages, where they go and the handoff rules are as the rules file of the plugin, `orgspec/rules.json`, has them, and the names as in `orgspec/terms.en.json`. This text says why they are divided like this and how each kind is written.

## What the receiver has to do settles what it says

| Package | Direction | What the receiver does | What it is mainly about | What not to write |
| --- | --- | --- | --- | --- |
| Request package | coordinator → task session of the same team (assigned: the receiver hands in a plan first); coordinator → the coordinator of another team (cross-team) | Hand in a plan first and carry it out once it is agreed; decide whether to take it on, and how | The goals, acceptance criteria that can be checked one by one, the resources and the deadline, the decisions that constrain the receiver, what to deliver; the authority and its limits only for the task session of the same team | What is the receiver's own business: no exact method, and for another team not how it works inside |
| Delivery doc | The other way round from the Request package | Decide what to do next; confirm that it is understood, or accept the delivery | The conclusion first, a check against the acceptance criteria one by one, the sources of the material and the run IDs (failed ones too), what was decided within its authority (each with the reason and the cost to undo); a delivery for an assigned request also has where things stand, the mechanism and its limits, what changed in the judgement and what is still open; a cross-team delivery says where it deviates; what could not be done comes with the reason and a suggestion | Judgements outside the scope of the assignment; a listing of raw data |
| Decision package | The coordinator of any team → the researcher | Settle it | The background, what was decided and concluded before, the options and their costs, the irreversible actions of each option, the options not listed, where the constraints come from, the recommendation, whether it can be undone and the default action, the actions on hold until decided, the work already done for one option, who carries it out, what the researcher has to do once it is decided; one that asks for a signature says which step of which project task is signed | The detailed process |

One sender writes different things to different receivers. Take Product-coordinator:

- The request package for Product task session, of the relation Assigned: the research question, the frame of the requirements doc, the criteria it has to cover, what may be decided alone. The task session that takes it on writes its plan, organises the research and drafts by it, so it has to say how far the work goes until it is done and what may be decided without asking.
- The request package for Alg-coordinator, of the relation Cross-team: the few criteria in the requirements doc that bind the spec, the success thresholds and the stop conditions. Alg-coordinator only has to know these constraints, not the research plan inside the Product team.
- The decision package for the researcher: the version of the requirements doc that is to be signed, the options and the recommendation.

Inside one team the two directions differ as well. The request package that Product-coordinator assigns to its task session is an agreement: what to do, how far, and what may be decided alone. The delivery from the task session to the coordinator is a state: what the conclusion is, what changed in the judgement, and what the coordinator has to decide.

## Evidence goes into the delivery, official scores come from the Quality team

A model's check of its own work is often of no use, and another agent that reviews the conclusion afterwards pushes it toward the cautious side. So the gate is on the measurement: the eval set and the thresholds are settled before there are results, and frozen once the researcher has signed; official scores come only from the Quality team, on the frozen eval set; a conclusion is held only against the signed thresholds; and every run goes into the ledger, the failed ones too.

For the packages this means:

- There is no package that hands a conclusion to the Quality team for review. When official scores are needed, the coordinator of the team asks Quality-coordinator for them with a cross-team request package, and Quality-coordinator gives the scores and the run ID of each scoring in the delivery.
- The evidence goes into the section “Evidence and sources” of the delivery: where the material comes from, and the result and the run ID of each variant, the failed ones too. A score that is cited says whether it is a development score or an official score; what the experimenting side runs itself are development scores, only for debugging.
- The researcher signs by a decision package. Its data file says what they approve (`signs`) and for which project task (`source_task`). Before the step “Sign off” is confirmed, the script checks that this decision is made, that it was approved, and that it belongs to this task. Going back to an earlier step takes no decision, see “Going back” in `solo-lab:ledger`.

## The relation settles how much the sender of a request settles

The two relations of a request package differ in one thing only: how much the sender has settled for the receiver. The more sections are filled in, the less is left for the receiver to settle. In an assigned request the method is left empty: the task session that takes it on writes it as a plan and carries it out only once the sender has agreed. A cross-team request does not settle the authority and the limits either; the other team does that itself. Each team has only two ranks: the one that used to stand between them, settled the method and watched the work is gone, and what it did falls to the step “Agree on plan”.

| What the sender settles | Assigned (coordinator → task session) | Cross-team (coordinator → another team's coordinator) |
| --- | --- | --- |
| Goals, acceptance criteria, resources and deadline, inherited decisions, what to deliver | Settled | Settled |
| Authority and limits | Settled: what it may settle by itself, and what it has to report | Not settled, the other side settles it |
| Standards of this team | Settled | Not settled, the other side uses its own standards |
| Method | Not settled: the receiver writes it as a plan and carries it out only once the sender agrees | Not settled |
| Confirming that it is taken on | Not needed: agreeing to the plan is the start of the work | Needed |
| Work item | Created (Same-team request) | Created (Cross-team request) |
| Who may send it | The coordinator of the team | The coordinator of the team |

So the two relations share one template. Nobody writes down which one it is: it follows from the teams in `from` and `to`, and decides which sections are written and which are dropped. If each relation were a package of its own, every new one would take two more templates, one for the request and one for the delivery, and the same section would go by another name in each.

The delivery mirrors the request: as much as was left open when the work was assigned, so much the delivery accounts for. In both relations it lists the decisions made within authority, each with its reason and its cost to undo; small things a team settles itself do not go into Feishu Project, and the router puts them into the status block of the project task. In the relation Assigned it also says why the conclusion holds, what changed in the judgement, what the coordinator has to decide, and where it departed from the plan; in the relation Cross-team, what changed in the judgement, the deviations and the limits of use.

Whether a request has to be taken on explicitly is a switch in the section “Delivery” of the request package (“Confirm before starting”). For a cross-team one it is always yes, because the other team may turn it down, or may read the request by its own standards. It is no package: the coordinator it goes to asks the scribe to confirm “Pick up”, with one line when there is something to say, and tells the sender. An assigned one needs nothing extra: the plan that the task session hands in has a section “How I understand the request”, and when the sender agrees to the plan, that is the start.

The decision package is a kind of its own, because the researcher needs something else than a request or a delivery gives: only the background that serves the decision, the options and their cost, and a recommendation. The detailed course of things goes into the references.

A decision package also says how the matter ends. What can be undone goes by the default action and is recorded. What cannot be undone waits for the researcher: a change of permissions or of the system, something that leaves the organization, data that is destroyed, and money or the conditions of a paid run where undoing them costs more than the threshold. So does a choice between several directions that all make sense. That is why the data file has `reversible`, `undo_cost` and `default` for the whole decision, and `irreversible` for each option. The author judges by the criteria whether it can be undone. The list of irreversible actions is the least that has to be called irreversible, and only what falls under criteria 1 and 4 alone goes by what it costs to undo. The upload holds these keys against each other. That a decision changes the scope, or leaves the researcher several directions to choose from, no script can tell: there it is up to the author to let it wait.

Once a matter waits for the researcher, no session decides it in their place: `frozen` says what nobody does until then. No hook stops these actions, and what a command may do is up to the session's own permission check, so it is every session that has to keep to it (each session of the pool sees a line on what is on hold in every turn). Other things can settle a matter before it reaches the researcher: work already done for one option, options that were left out, a constraint nobody asked them about. The sections “Work already done for one option”, “Options not listed” and “Where the constraints come from” put these in front of them.

## Three layers

A task package is built in the three layers of memory.

- The layer of understanding: the paragraph “In short”. By it the receiver first sees what this is and which session it is for, then how it bears on its own present goal and whether to start anything. Each kind of package writes it differently: an assigned request says what the receiver is to bring about and why now, a cross-team request the request and the reason, a delivery the conclusion first, a decision package what the researcher is to decide.
- The layer of structure: the sections that the kind of package and the relation fix. A delivery in either relation has the section “What changed in the judgement”, which records what is seen differently once the work is done.
- The layer of facts: “References”, with links and numbers only, such as run IDs, work items, documents, and the versions of data and eval sets. It records knowledge that can be organised and searched, and does not copy the knowledge itself.

## The structure does not change

A kind of package in one relation always has the same sections. One that applies and has nothing to say says None; it is not dropped. The ones the template says to drop go as a whole, and none is added. A section has the same name in both relations. So the receiver finds the same thing in the same place each time. No script reads the sections: what a script needs is in the data file.

## Write only the present state

The “Status block” of a main document has three parts: “Now”, “Recent changes” and “Risks”. Each handoff replaces the whole of it, so it says only how things stand. In “Recent changes” the latest is told in most detail, and what is further back in few words. The history goes into “Activity log”, which is only added to. Whoever takes over reads the status block and does not have to go through the history.

Name the sessions, the data and the versions, in a status block as in “In short” of a package or “Goal” of a charter: “Alg-google-auth”, “experiment spec v2”, “eval set v1 (14 days)”, “node #142”. When a message has no work item ID, the router tells by the name of the work item, its fields and its status block which task it belongs to.

## The data file

A package is two files: the text, for people, and beside it a `.json` with what the scripts need, the data file. No script takes a value out of the text.

- **What is in it.** Who hands it to whom (`from`, `to`, `answers`), what it belongs to and what it came out of (`source_task`, `raised_by`), and whatever a command acts on: in a delivery what was decided within authority (`made`), in a decision how it ends (`reversible`, `default`, `executor`, `options`, `frozen`, `signs` and the others). The template of each package has a table of its keys.
- **Why it is apart from the text.** To find a value in a text, a script has to know what the line is called and how people put it. One word changed, by an author, on the web page or in a translation, and it finds nothing, or the wrong thing. A key is checked before the upload, and every command reads it the same way. The text is then free to say things the way its reader understands them best.
- **Each thing is written once.** The script writes the title and the lines at the top of the document from the data file, so people see what the scripts go by. Written into the text as well, the same thing would soon be there in two versions. Where text and data file say different things, the data file counts.
- **What is not in it.** Goals, acceptance criteria, reasons, evidence, the recommendation: whatever only people act on stays in the text. So does the day by which a request is to be delivered. `wanted_by` of a decision is only what its sender would like: nothing happens when that day passes.

## “It could not be done” is a delivery too

When acceptance looks only at whether it was done, an agent tends to hand in some result at any price. So a delivery has the section “If it could not be done”, which says what was tried, where it got stuck, which resource or condition is missing, and what it suggests. An “it could not be done” that says this clearly is a delivery that passes.
