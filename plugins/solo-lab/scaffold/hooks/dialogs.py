"""What guard.py's confirmation box says to the researcher: what the command does, and to approve it only if they want
it done. What a refused session reads stays in guard.py; neither is shown to the other. %s is filled in by guard.py,
never with a session's name."""

ASK = {
    "work_item": "This command writes to the Feishu project directly (%s), which the scribe normally does. Approve it only if you mean to write it yourself.",
    "docs": "This command writes a document in the knowledge base of the project, or its local draft (docs.py %s). Approve it only if you want it written.",
    "wiki": "This command bypasses the document script and changes, moves or deletes %s in the knowledge base of the project (%s). Approve it only if you want that done.",
    "message": "This command sends, changes or recalls a Feishu message, or changes a group chat (%s). Approve it only if you want that done.",
    "may_send": "It cannot be told whether this lark-cli command sends a message or an email (not spelled out in it: %s). Approve it only if it does what you want.",
    "mail_send": "This command sends an email in your name. Approve it only if you want it sent.",
    "mail_out": "This command sends an email in your name to others, or shares one into a group chat. Approve it only if you want it sent.",
    "mail_rule": "This command changes a rule of your mailbox, and the rule stays in force. Approve it only if you want it changed.",
    "release": "This command releases the claim of a session, which then no longer has its role. Approve it only if you want that done.",
    "claim_desk": "This command claims a role, but the desktop session ID of this session cannot be seen, so --desk %s cannot be checked. Approve it only if you want that done.",
    "identity": "This command changes or clears the session ID, and the scripts can then no longer tell which session is running. Approve it only if you want that done.",
    "git": "This command switches the branch or changes the code in the directory (%s). It runs in the shared project directory, or it cannot be told which directory it runs in: "
           "changes other sessions have not committed yet may be lost or mixed up. Approve it only if you want that done.",
    "protocol": "This edit changes a file the eval protocol uses (an eval script, the eval set or an interface), which is normally read-only. Approve it only if you agree to the change.",
}

# The words that go into them: a target in the project's knowledge base, by its kind in guard.wiki_marks; what stands for
# the words xargs passes on; and what stands between two of a list.
WHERE = {"document": "the document %s", "above": "the node %s (the parent of %s)", "node": "the node “%s”", "space": "the knowledge space (space_id %s)"}
XARGS = "the words xargs passes on"
SEP = ", "
