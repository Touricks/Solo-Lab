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
