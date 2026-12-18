# Install one platform

Use Python 3.10+ and an authenticated host. No pip packages are needed. Assistants should show the host and destination first, then obtain approval for changes. Never request credentials in chat.

```sh
git clone https://github.com/co-dream/mission.git
cd mission
python -B installer/install.py doctor
python -B installer/install.py setup
```

The wizard installs a single host. Repeat only for additional hosts you want. To use defaults instead of the wizard, run only the matching line.

```sh
python -B installer/install.py install codex
python -B installer/install.py install cc
python -B installer/install.py install gemini
```

| Host | Destination | Alias |
|---|---|---|
| codex | CODEX_HOME/skills or ~/.codex/skills | codex-mission |
| cc | CLAUDE_CONFIG_DIR/skills or ~/.claude/skills | cc-mission |
| gemini | ~/.gemini/config/skills | gemini-mission |

Each gets its own mission directory plus the alias. Use the same profile for setup and runtime. Unmanaged copies, local edits and shared Codex conflicts are protected.

## pstack

Use [official pstack](https://github.com/cursor/plugins/tree/main/pstack) separately. Review [its installation instructions](https://github.com/cursor/plugins/blob/main/pstack/README.md#install).

### Claude Code

Run inside Claude Code, choose user scope and review the plugin.

```text
/plugin marketplace add cursor/plugins
/plugin install pstack@cursor-plugins
```

Restart, use `/pstack:setup-pstack` if needed, then `/mission`. Check the active profile with `python -B installer/install.py doctor cc`. Confirm the plugin is enabled in the host too.

### Codex or Antigravity

Use a detected compatible adapter or obtain a separate official checkout. Run from the Mission checkout. Review the revision before use.

```sh
git clone --depth 1 --filter=blob:none --sparse https://github.com/cursor/plugins.git ../mission-pstack
git -C ../mission-pstack sparse-checkout set pstack
git -C ../mission-pstack rev-parse HEAD
```

Run only the matching line.

```sh
python -B core/scripts/preferences.py codex --pstack ../mission-pstack/pstack
python -B core/scripts/preferences.py gemini --pstack ../mission-pstack/pstack
```

Keep this folder available. Guide mode reads upstream instructions and maps them to authorized host tools. This does not install Cursor tools. Unavailable required features must stop.

### Verify

Restart your host. Run `python -B installer/install.py doctor`. Check your host only. Installed means both managed folders passed integrity checks. The pstack field should show a version. CLI detection checks PATH only. Run the [first example](docs/getting-started.md) in a new session.

## Maintenance

Example for codex. Substitute cc or gemini. Finish active tasks first.

```sh
git fetch origin
git log --oneline HEAD..origin/main
git diff HEAD..origin/main
git merge --ff-only origin/main
python -B installer/install.py update codex
python -B installer/install.py doctor codex
```

Keep the backup ID printed on update or uninstall. Restore with `python -B installer/install.py restore codex --backup BACKUP_ID`. Uninstall with `python -B installer/install.py uninstall codex`. Restart the host. Uninstall moves only managed folders to a private backup in .mission-packages/HOST beside the skills directory. Settings and learning data remain.

Update pstack separately with `claude plugin update pstack@cursor-plugins` after review, or inspect and fast-forward the official guide checkout. Re-run doctor. See [troubleshooting](docs/troubleshooting.md).
