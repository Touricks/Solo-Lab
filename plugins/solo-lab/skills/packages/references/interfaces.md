# Interfaces between teams

Cross-team task packages are handed over only between coordinators. The tables below list the main interfaces the seven teams have agreed on. A handoff that is not in them is written in the relation Cross-team of `../assets/request.md`, and the one that takes it on confirms it at the step “Pick up” of the cross-team request.

## Cross-team request packages and deliveries

| Raised by, coordinator | Taken on by, coordinator | What the request package hands over | What the delivery hands back | When, typically |
| --- | --- | --- | --- | --- |
| Product | Algorithm | The criteria in the requirements doc that bind the spec, the success thresholds, the stop conditions | The signed spec, criterion by criterion; or where they conflict | When the requirements doc is final, before the signature at step 5 |
| Algorithm | Quality | The eval set to build, what the eval protocol has to meet | The version of the eval set, and the eval protocol | Step 3 of a formal experiment, “Design experiment” |
| Algorithm | Quality | The hypothesis, the thresholds and the noise estimate in the spec that are to be checked | The result of the threshold check | Step 3 of a formal experiment, “Design experiment”, before the signature |
| Engineering | Quality | The results that need official scores, with the development score and the run ID of each variant, the failed ones too | The official scores and the run ID of each scoring | Step 9 of a formal experiment, “Official run”, when a round of experiments is done |
| Algorithm | Engineering | The search procedure, the format of the run records, the number of repeats | An experiment procedure that can be replayed, a sample of the run records; where the implementation departs from the spec | Once the spec is signed and the experiment plan is settled |
| Algorithm | Infrastructure | The constraints the runtime environment has to enforce: the eval protocol is read-only, what the metering of experiment resources covers, the test set cannot be seen from the outer loop | Resources and environment that are ready; the results of testing that the constraints work | After the spec or the eval protocol is signed or changed |
| Engineering | Infrastructure | Resources, mounts and tools that are to be added | An environment that is ready | When the implementation needs something new |
| Quality | The team where the problem was found | The problems an audit found and what has to follow, such as a revision of the spec | What was revised, and what is done about the results it affects | When the audit of the eval set and the scoring scripts finds a problem |
| Comms | PMO | The queries of the ledger and the fields the material needs | The queries and fields that are in effect | When a template of the material changes |
| Infrastructure | PMO | The fields of the work items the precheck has to read | The fields that are in effect | When the list of the precheck changes |
| Any team | PMO | A new field, a new template, a new query of the ledger | The changes that are in effect | When the way the team works changes |

## The interfaces of the Quality team

The gate is on the measurement: the eval set and the thresholds are settled before there are results, and official scores come only from the Quality team. In the flow of a formal experiment it takes on three cross-team request packages, and it does audits of its own.

| When | Who sends the request package | What the Quality team does | What it delivers |
| --- | --- | --- | --- |
| Step 3, “Design experiment” | Alg-coordinator | Builds and freezes the eval set, divided into the development set and the official set; writes the eval protocol | The version of the eval set, and the eval protocol |
| Step 3, “Design experiment” | Alg-coordinator | Checks the hypothesis and the thresholds in the spec | The result of the threshold check |
| Step 9, “Official run” | RnD-coordinator | Runs the official scores on the frozen eval set | The official scores and the run ID of each scoring |
| At any time | The Quality team itself | Audits the eval set and the scoring scripts, looking for data leaks and for holes in the scoring scripts | When it finds a problem, a cross-team request package to the coordinator of the team where the problem is |

- Only the Quality team holds the official set, and it runs only once in each round. The experimenting side touches only the development set; what it runs itself are development scores, only for debugging, and they do not go into a conclusion.
- The conclusion is written by the acceptor of the step “Conclude” against the signed thresholds: Supported, Not supported or Inconclusive, one of the three. The Quality team gives the scores and does not review the conclusions of other teams one by one.
- Only the Quality team may change the read-only paths of the eval protocol, and the researcher has to confirm the change. When the eval protocol or the standards of evidence have to change, Quality-coordinator writes a decision package for the researcher to sign.
- When the Quality team and another team disagree, Quality-coordinator writes a decision package for the researcher to rule on.

## The interfaces of PMO and Comms

| | PMO | Comms |
| --- | --- | --- |
| What it sees to | The flow of work, the ledger, the decision queue | Material for readers other than the researcher: weekly reports, monthly reports, decision memos, polishing papers and material for collaborators; write a cross-reference for each letter of the advisor |
| Readers | The researcher and the sessions of the organisation | Readers other than the researcher, such as the advisor and collaborators |
| Does it write content | None of the three sessions, the entry, the router and the scribe, writes content. Task packages, material and conclusions are written by the teams, which upload them as Feishu documents themselves; the scribe only makes work items | It writes material; the researcher signs each piece before it goes out, by a decision package |

- Whether something belongs to Comms depends only on the reader: when the reader is the researcher or a session of the organisation, it does not.
- The words of the advisor are copied by the entry for the router and are not registered as a work item. The router gives them to Comms-coordinator for one Advisor cross-reference, which goes into “Working notes” of the project task it bears on most. The cross-reference only sets out facts. The router passes the words and its link on to the coordinators of the teams concerned and tells the entry. Earlier promises to the advisor are recorded in the earlier cross-references.
- Material for outside has no fixed time. The researcher asks Comms-coordinator for it, or the entry, which hands it over with `notify.py handoff`, and Comms-coordinator opens a general task for it. No package goes from the PMO to Comms.
- Comms only reads the ledger and does not send other teams request packages to ask for conclusions. When a conclusion that is to go into the material has no official score yet, it reports that in the delivery.

## Handoffs without a task package

- The resources and tools that are declared: the task session that takes the work on writes them in its plan. Once the plan is agreed to, RnD-coordinator asks the scribe to write them into the work item, and Infrastructure reads them in the precheck. Which field to use is in `.solo-lab/feishu/space.md`; when the space has no such field, ask the scribe to add a comment with the session tag.
- The record of the precheck before a start: Infrastructure writes it as a comment on the work item.
- Confirming and rolling back a step: the acceptor of the step sends the scribe a registration request.
- Information: the researcher goes straight to the session whose work it is. What they say in the entry and others have to know, the entry writes into a file, the words first and a restatement after them, and the router passes it to the sessions it is for. Work of another line is handed to its session with `notify.py handoff`. A new direction goes to Product-coordinator, or to the coordinator the researcher names. Progress, deliveries and what needs a decision go to the router, which keeps the status blocks.
- Instructions of the researcher: the entry notes the words and writes its restatement, and the router passes them to the coordinator of the team concerned, which writes the package and has it registered as a work item.
- The words of the advisor: the entry copies them for the router and they are not registered as a work item. The router has Comms-coordinator write the Advisor cross-reference, then passes it on with the words to the coordinators of the teams concerned; what has to be done, that coordinator writes as a package.

## A rule is not passed on through the one it binds

A rule that binds a team is not passed on through that team. Engineering is bound by the eval protocol and by the experiment resources, so Alg-coordinator gives these two constraints to Infra-coordinator directly.
