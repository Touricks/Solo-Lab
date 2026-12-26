# Making the project space from the template

For step 4 of the initialisation. Make it only when `space.py feishu --target <project directory> --live` reports "There is no Feishu project space called “…”, and nothing was bound. Make one from the template: …; then run this command again."; when the name finds one, use that one; when it finds two or more, stop.

The script does not make a project space: the only meegle command about spaces is the search command `project search`. So this step is done in the interface, and it is the only one of the initialisation that is.

This step comes after the researcher was asked in step 3 to trust the directory and before the pool opens, and they may not have clicked yet: whenever you stop below for an answer of the researcher (to scan a code, to say that they made the space themselves, to ask about a dialog you do not know, to pick one of several spaces of the same name), put the sentence that reminds of the trust dialog into your reply; it is in “Do not stop after writing” of the skill.

## Where the template comes from

The error has the link and how to go about it: "open the template …, choose to use it, name the space “…”, keep the views ticked under the instance data, and leave the rest as the page has it"

The link is `feishu.template_url` of the task file. When that is not there, it is the link of the reference template in the contract file, `template.url` in `orgspec/contract.json` of the plugin. The link is recorded only in this one place, the contract file; the skills and documents do not repeat it.

## Which tool to use

Take the first of these that works:

1. The browser that comes with Claude.
2. The Chrome extension.
3. The Feishu desktop client with computer use. Computer use cannot click in browser windows, so the two web tools come before it.
4. None of them works: give the researcher the link and the name of the space, and ask them to open the link and make the space themselves, and to say so when it is made.

When the browser is not logged in to Feishu Project, the page asks for a login. Ask the researcher to scan the code once in that browser; the session types no account and no password.

## Steps

1. Open the link of the template.
2. Click the button to use the template; the dialog to create a space comes up.
3. Fill in `feishu.meegle_space` of the task file as the space name; by default it is the project name. The page fills in the space domain itself; do not change it.
4. Under the instance data the views are ticked by default, and they stay ticked: only so does the view “Decisions to make” of the template come into the new space, with its place among the pinned items. The work item instances are empty and need not be ticked. For the rest use the defaults of the page.
5. Click the button to create the space, and wait until the page says that the space was created, which takes about three minutes. Do not close the page meanwhile.

While you do this, keep to the following:

- Do only this one thing, using the template. Do not change the template or the configuration of the new space, and do not make other views: views come over only with the template.
- Only make, never delete. A space made with the wrong name stays, and you tell the researcher; only they in person can delete a space.
- When an upgrade notice, a payment dialog, a permission request or a dialog you do not know comes up, stop and ask the researcher.
- Make a space of a name only once. Search for the space once more before you click to use the template, and when it is there already do not make it again.
- Look at the page again before each click; do not reuse the position of the last one.

The time of this step goes into `project_space`. Waiting for the researcher to scan a login code or to allow something in the browser is recorded apart, as `prompts`.

## How to check it once it is made

Run the preview again:

```bash
python3.12 -I "$PLUGIN/scripts/space.py" feishu --target <project directory> --live
```

| Output | Meaning | What to do |
| --- | --- | --- |
| "Contract check (contract_version …): …" "passed" (the version is 5) | The space is made and meets the contract | Go on with step 5 |
| Still "There is no Feishu project space called “…”, and nothing was bound. Make one from the template: …; then run this command again." | It was not made, or its name is another one | Look on the page what the new space is called. When the name differs, copy `.solo-lab/task.json` to a place outside the project directory, change `feishu.meegle_space` to the real name or the simple_name, run `init --task <changed file> --apply`, and preview again |
| "“…” finds … Feishu project spaces, and it has to be exactly one" | More than one space has this name | Stop and list the candidates for the researcher. Once they have picked one, write its simple_name or project_key into `feishu.meegle_space` as in the row above, run `init --task <changed file> --apply`, and preview again |
| "Contract check (contract_version …): …" "… problems, see “Problems to solve” in .solo-lab/feishu/binding.md" | The space that was made does not match the contract | Stop and give the table “Problems to solve” to the researcher, who passes it on to the template maintainer. Do not add what is missing on the web page |

When step 5 binds it, `.solo-lab/feishu/ids.json` records that the initialisation made this space (`meegle.created_by_init`), and by that the check of step 8 reports "Feishu project space: writable, …". This holds only for the very name that was not found the time before: when the space was made with another name and the task file was changed, it is not recorded, and the check prints a reminder.

In `.solo-lab/feishu/binding.md`, which the preview prints, the table “Binding” should have all five types bound: Project task, Same-team request, Cross-team request, Decision, Researcher to-do. A researcher to-do uses the defect type that is built into the space; it goes through a state flow and has no nodes to read. The section “Reminders” has six times "… has no work item yet, so its steps cannot be read; read the space again once the first one is registered": a new space has no work items, so this is as it should be.

## Not verified

| Assumption | When it does not hold |
| --- | --- |
| In a space made from the template the identifiers of types, roles and nodes are the same as in the template | Each binding reads this space as it is now, and goes by identifiers first and by names second. When the identifiers differ it binds by name, and only when the names do not match either is a mapping needed |
| An account of another company can open the template link and make the same space from it | That company builds its own template by the building manual in the plugin repository (the directory of the Feishu project template under `docs/`), and `feishu.template_url` of the task file points to it |

Building and changing the template is for the template maintainer. The manual is in the plugin repository, in the directory of the Feishu project template under `docs/`, and is not installed with the plugin.
