"""Locate project state without depending on the conversation host, and name where the plugin keeps an
organisation's own files in a project (1.1.8). Standard library only: the hooks load it too."""
import os

# The directories init makes for the organisation, apart from CLAUDE.md and .claude/: what is bound to Feishu,
# the inboxes, the rules as text, the packages and their receipts, and the signed documents. Every path a script
# or a hook builds into them goes through HOME (os.path.join(root, HOME, "packages", ...)), so that where they
# sit is said once. runs/ is not among them: it is the sessions' workspace, made by their work, not by init.
HOME = ".solo-lab"
TOPS = ("feishu", "inbox", "org", "packages", "spec")


def runtime_dir(root):
    return os.path.join(root, ".claude", "solo-lab")


def project_root():
    if os.environ.get("CLAUDE_PROJECT_DIR"):
        return os.path.abspath(os.environ["CLAUDE_PROJECT_DIR"])
    here = os.path.abspath(os.getcwd())
    while True:
        if os.path.isfile(os.path.join(here, ".claude", "solo-lab", "manifest.json")):
            return here
        parent = os.path.dirname(here)
        if parent == here:
            return os.getcwd()
        here = parent


def old_places(sequences):
    """The plugin's own files where they sat until 1.1.7, at the project's root: these paths without HOME in front, as
    patterns, told by name so that a packages/, spec/ or org/ of the user's own is not taken for them. The drafts
    of each sequence, the receipts, the three signed documents and the four files of the rules. A session's history
    and the project's memory still name them, and guard.py turns a write there to its path under HOME.
    To be deleted, with the guard's check, together with init --migrate: once every project in use has been migrated."""
    return (["packages/drafts/%s/**" % s for s in sequences] + ["packages/sent/**"]
            + ["%s/%s" % (top, name) for top, names in OLD_FILES.items() for name in names])


# The files of fixed names the plugin kept in two of the five directories until 1.1.7: the signed documents and
# the rules as text. Said here once, for the guard (old_places) and for init --migrate; they go together.
OLD_FILES = {"spec": ("spec.md", "eval-protocol.md", "requirements.md"),
             "org": ("org.md", "grants.md", "decisions.md", "phases.md")}


def migrated(root):
    """Was the project moved here from the layout it had until 1.1.7? init --migrate leaves this file. Only such a
    project has sessions and memories that still name the old paths: the guard turns a write to them back there,
    and the check looks for what came back at the root. A project first set up in 1.1.8 has neither, and a
    spec/spec.md at its root is the user's own."""
    return os.path.isfile(os.path.join(root, ".claude", "state", "migrated.json"))
